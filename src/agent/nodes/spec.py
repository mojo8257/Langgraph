from __future__ import annotations

import time
import uuid
import re
from typing import Any, Dict, List, Optional

from langgraph.types import interrupt

from ..schemas.state import DevState
from ..schemas.types import Action, InterruptPayload


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def spec_bootstrap(state: DevState) -> Dict[str, Any]:
    """初始化 SpecGraph 所需的最小字段（v1 增量实现）。
    目标：
    - intake.raw_request 从 input_text 填充
    - destination/clarify 结构存在（VersionedSpec 的最小形态）
    """
    intake = dict(state.get("intake") or {})
    if not intake.get("raw_request"):
        raw = (state.get("input_text") or "").strip()
        if raw:
            intake["raw_request"] = raw
            intake.setdefault("constraints", [])
            intake.setdefault("success_criteria", [])

    clarify = dict(state.get("clarify") or {})
    clarify.setdefault("qa_log", [])
    clarify.setdefault("open_questions", [])
    clarify.setdefault("understanding", "")

    destination = dict(state.get("destination") or {})
    destination.setdefault("current", None)
    destination.setdefault("versions", [])
    destination.setdefault("draft", None)

    # v1：若没有草稿，先用 raw_request 生成一个最小 draft（不做结构化解析）
    if destination.get("current") is None and destination.get("draft") is None:
        rr = intake.get("raw_request") or ""
        if rr:
            destination["draft"] = {
                "title": rr[:80],
                "must": [],
                "should": [],
                "could": [],
                "notes": rr,
            }

    # 确保默认 stage
    stage = state.get("stage") or "spec"

    return {
        "intake": intake,
        "clarify": clarify,
        "destination": destination,
        "stage": stage,
    }


def identify_gaps(state: DevState) -> Dict[str, Any]:
    """基于当前 destination.draft/current 生成 open_questions（最小可用版）。"""
    destination = dict(state.get("destination") or {})
    clarify = dict(state.get("clarify") or {})

    # 若已冻结 current，则无需澄清问题
    if destination.get("current") is not None:
        clarify["open_questions"] = []
        return {"clarify": clarify}

    draft = destination.get("draft") or {}
    questions: List[str] = []

    must = list(draft.get("must") or [])
    if not must:
        questions.append("请列出必须实现的要点（must），用项目符号即可。")

    # intake constraints / success_criteria
    intake = dict(state.get("intake") or {})
    constraints = list(intake.get("constraints") or [])
    if not constraints:
        questions.append("有哪些硬约束/限制（环境、权限、成本、性能等）？")

    success = list(intake.get("success_criteria") or [])
    if not success:
        questions.append("如何判断成功/验收通过？请给出可验证的标准。")

    clarify["open_questions"] = questions
    return {"clarify": clarify}


def _normalize_lines(value: Any) -> List[str]:
    """Normalize user-provided text/list into a clean list of non-empty lines."""
    if value is None:
        return []
    if isinstance(value, list):
        out: List[str] = []
        for item in value:
            if item is None:
                continue
            s = str(item).strip()
            if s:
                out.append(s)
        return out
    if isinstance(value, str):
        # splitlines keeps user bullet formatting reasonably well
        lines = [ln.strip() for ln in value.splitlines()]
        return [ln for ln in lines if ln]
    s = str(value).strip()
    return [s] if s else []


def _split_indexed_answers(text: str) -> Dict[int, str]:
    """Parse answers formatted as:
    0: ...
    1: ...
    2: ...
    Falls back to putting everything into 0 if no indices are found.
    """
    lines = text.splitlines()
    buckets: Dict[int, List[str]] = {0: [], 1: [], 2: []}
    current: Optional[int] = None
    found_any = False

    for raw in lines:
        line = raw.strip()
        if not line:
            continue

        m = re.match(r"^([012])\s*[\)\]:、\.-]\s*(.*)$", line)
        if m:
            found_any = True
            current = int(m.group(1))
            rest = (m.group(2) or "").strip()
            if rest:
                buckets[current].append(rest)
            continue

        # if we are inside a numbered section, keep appending there
        if current in (0, 1, 2):
            buckets[current].append(line)
        else:
            buckets[0].append(line)

    if not found_any:
        buckets[0] = [ln.strip() for ln in text.splitlines() if ln.strip()]

    return {k: "\n".join(v).strip() for k, v in buckets.items() if "\n".join(v).strip()}


def ask_clarify(state: DevState) -> Dict[str, Any]:
    """Ask user for missing info. On resume, persist answers into draft/intake so identify_gaps can advance."""
    clarify: ClarifyState = dict(state.get("spec_clarify") or {"open_questions": [], "answers": []})
    intake: IntakeState = dict(state.get("spec_intake") or {"context": "", "constraints": [], "success_criteria": []})
    destination: DestinationState = dict(state.get("destination") or {"draft": {"title": "TBD", "must": []}, "current": None})

    payload: InterruptPayload = {
        "type": "clarify_question",
        "stage": "spec",
        "node": "ask_clarify",
        "message": "需要补充信息以冻结需求，请回答以下问题。",
        "data": {
            "questions": list(clarify.get("open_questions") or []),
            "hint": (
                "建议用 JSON 提交："
                '{"title":"...", "must":["..."], "constraints":["..."], "success_criteria":["..."]}'
                "；也可用三段编号文本：0/1/2 分别对应 must/约束/验收。"
            ),
        },
    }

    user_input = interrupt(payload)

    # If user resumed with empty content, keep waiting.
    if user_input is None or (isinstance(user_input, str) and not user_input.strip()):
        return {"spec_clarify": clarify, "stage": "spec"}

    draft: DestinationDraft = dict(destination.get("draft") or {"title": "TBD", "must": []})

    must_val: Any = None
    constraints_val: Any = None
    success_val: Any = None
    title_val: Any = None
    extra_context: Any = None

    if isinstance(user_input, dict):
        title_val = user_input.get("title") or user_input.get("destination_title")
        must_val = user_input.get("must") or user_input.get("requirements") or user_input.get("must_have")
        constraints_val = user_input.get("constraints") or user_input.get("hard_constraints")
        success_val = user_input.get("success_criteria") or user_input.get("success") or user_input.get("acceptance")
        extra_context = user_input.get("context") or user_input.get("notes")
    else:
        # Free text: try parsing 0/1/2 answers
        text = str(user_input)
        parts = _split_indexed_answers(text)
        must_val = parts.get(0) or parts.get("0")
        constraints_val = parts.get(1) or parts.get("1")
        success_val = parts.get(2) or parts.get("2")
        # if nothing parsed, treat whole text as context + must fallback
        if not (must_val or constraints_val or success_val):
            must_val = text
            extra_context = text

    # Apply title
    if title_val and str(title_val).strip():
        draft["title"] = str(title_val).strip()

    # Apply must
    must_lines = _normalize_lines(must_val)
    if must_lines:
        existing = list(draft.get("must") or [])
        for ln in must_lines:
            if ln not in existing:
                existing.append(ln)
        draft["must"] = existing

    # Apply constraints
    cons_lines = _normalize_lines(constraints_val)
    if cons_lines:
        existing = list(intake.get("constraints") or [])
        for ln in cons_lines:
            if ln not in existing:
                existing.append(ln)
        intake["constraints"] = existing

    # Apply success criteria
    succ_lines = _normalize_lines(success_val)
    if succ_lines:
        existing = list(intake.get("success_criteria") or [])
        for ln in succ_lines:
            if ln not in existing:
                existing.append(ln)
        intake["success_criteria"] = existing

    # Store extra context (optional)
    ctx_lines = _normalize_lines(extra_context)
    if ctx_lines:
        ctx = intake.get("context") or ""
        if ctx and not ctx.endswith("\n"):
            ctx += "\n"
        ctx += "\n".join([f"[clarify] {ln}" for ln in ctx_lines])
        intake["context"] = ctx

    destination["draft"] = draft

    # Persist answer + clear open questions. identify_gaps will re-populate if still missing.
    answers = list(clarify.get("answers") or [])
    answers.append(
        {
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "content": user_input,
        }
    )
    clarify["answers"] = answers
    clarify["open_questions"] = []

    return {"spec_clarify": clarify, "spec_intake": intake, "destination": destination, "stage": "spec"}

def prepare_freeze_destination(state: DevState) -> Dict[str, Any]:
    """当澄清已结束且 current 尚未冻结时，生成 spec_write action 走审批总线。"""
    destination = dict(state.get("destination") or {})
    clarify = dict(state.get("clarify") or {})

    if destination.get("current") is not None:
        return {}

    # 若仍有未决问题，不生成动作
    if list(clarify.get("open_questions") or []):
        return {}

    # 若已存在待审批动作，不重复生成
    if list(state.get("pending_actions") or []):
        return {}

    draft = destination.get("draft")
    if not isinstance(draft, dict) or not draft:
        return {}

    a: Action = {
        "action_id": _new_id("spec"),
        "labels": ["spec_write"],
        "intent": "冻结需求（destination）",
        # v1：把 spec 内容放在 scope 里，ApprovalBus 执行时写入 versions/current
        "scope": {"spec_target": "destination", "spec_content": draft},
        "cost_estimate": "low",
        "reversibility": "reversible",
        "rollback_plan": "回滚到上一版 destination 版本（后续实现）",
        "diff_preview": "destination draft -> current (v1 placeholder)",
        "evidence": [{"kind": "note", "pointer": _now(), "excerpt": "freeze destination"}],
    }

    # 保持 stage=spec（ApprovalBus 返回后仍会回到 SpecGraph）
    return {"pending_actions": [a], "stage": state.get("stage") or "spec"}


def advance_after_destination(state: DevState) -> Dict[str, Any]:
    """当 destination.current 已存在（已冻结）时，推进到 execution。"""
    destination = dict(state.get("destination") or {})
    if destination.get("current") is None:
        return {}

    audit = list(state.get("audit") or [])
    audit.append({"at": _now(), "kind": "destination_ready", "actor": "system"})

    # v1：先直接进入 execution（后续会接 paradigm/options/choice）
    return {"stage": "execution", "audit": audit}