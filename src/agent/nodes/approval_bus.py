from __future__ import annotations

import json
import subprocess
import time
from typing import Dict, List, Tuple
import uuid

from langgraph.types import interrupt

from ..policies.policy import classify_low_risk, needs_human_approval
from ..schemas.state import DevState
from ..schemas.types import Action, ApprovalDecision, InterruptPayload, Rejection

from typing import Any, Dict, List, Tuple


def _parse_approval_resume(value: Any) -> Tuple[List[str], List[Dict]]:
    """
    Returns: (approved_ids, rejected_items)
    rejected_items: [{"id": "...", "reason": "..."}]
    """
    if value is None:
        return [], []

    # Case A: ["a_xxx", "a_yyy"]
    if isinstance(value, list):
        approved = [str(x) for x in value if x is not None]
        return approved, []

    # Case B/C: {"approved_action_ids":[...], "rejected":[...]}
    if isinstance(value, dict):
        approved_ids = value.get("approved_action_ids") or value.get("approved") or value.get("action_ids")
        if isinstance(approved_ids, list):
            approved = [str(x) for x in approved_ids if x is not None]
        elif isinstance(approved_ids, str):
            approved = [approved_ids]
        else:
            approved = []

        rejected = value.get("rejected") or []
        if isinstance(rejected, list):
            cleaned = []
            for r in rejected:
                if isinstance(r, dict) and r.get("id"):
                    cleaned.append({"id": str(r["id"]), "reason": str(r.get("reason") or "")})
            rejected = cleaned
        else:
            rejected = []

        return approved, rejected

    # Case D: "a_xxx"
    if isinstance(value, str):
        return [value], []

    return [], []


def _batch_id() -> str:
    return f"appr_{uuid.uuid4().hex[:10]}"


def ensure_defaults(state: DevState) -> Dict:
    return {
        "mode": state.get("mode") or "NORMAL",
        "fail_streak": state.get("fail_streak") or 0,
        "architecture_conflict": state.get("architecture_conflict") or False,
        "scope_conflict": state.get("scope_conflict") or False,
        "pending_actions": list(state.get("pending_actions") or []),
        "audit": list(state.get("audit") or []),
        "execution_constraints": list(state.get("execution_constraints") or []),
        "approved_action_ids": [],
        "rejected": [],
        "approval_batch_id": None,
        "last_approval_decision": None,
        "auto_actions": [],
        "gated_actions": [],

    }


def split_actions(state: DevState) -> Dict:
    pending = [classify_low_risk(a) for a in (state.get("pending_actions") or [])]
    auto_actions: List[Action] = []
    gated_actions: List[Action] = []
    for a in pending:
        if needs_human_approval(a):
            gated_actions.append(a)
        else:
            auto_actions.append(a)

    return {
        "pending_actions": pending,
        "auto_actions": auto_actions,   # transient
        "gated_actions": gated_actions, # transient
    }


def _run_commands(cmds: List[str], timeout_s: int = 120) -> Tuple[bool, str]:
    outputs: List[str] = []
    for c in cmds:
        try:
            p = subprocess.run(
                c,
                shell=True,
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout_s,
            )
            out = (p.stdout or "") + (p.stderr or "")
            outputs.append(f"$ {c}\n{out}".strip())
            if p.returncode != 0:
                return False, "\n\n".join(outputs)
        except Exception as e:
            outputs.append(f"$ {c}\nERROR: {e}")
            return False, "\n\n".join(outputs)
    return True, "\n\n".join(outputs)


def auto_execute_low_risk(state: DevState) -> Dict:
    auto_actions: List[Action] = list(state.get("auto_actions") or [])
    if not auto_actions:
        return {}

    audit = list(state.get("audit") or [])
    now = time.strftime("%Y-%m-%d %H:%M:%S")

    # v1：只执行 commands（且仅低风险 action 才会走到这里）
    all_cmds: List[str] = []
    for a in auto_actions:
        scope = a.get("scope") or {}
        all_cmds.extend(scope.get("commands") or [])

    ok, output = _run_commands(all_cmds, timeout_s=120)

    audit.append(
        {
            "at": now,
            "kind": "auto_executed",
            "actor": "system",
            "action_ids": [a.get("action_id") for a in auto_actions if a.get("action_id")],
            "result": "ok" if ok else "failed",
        }
    )

    run_snapshot = {
        "at": now,
        "recent_commands": all_cmds,
        "output_summary": output[:4000],
        "failure_excerpt": "" if ok else output[-1000:],
        "evidence": [{"kind": "run_log", "pointer": now, "excerpt": output[-300:]}],
    }

    return {"audit": audit, "run_snapshot": run_snapshot}


def request_approval(state: DevState) -> Dict:
    gated_actions: List[Action] = list(state.get("gated_actions") or [])
    if not gated_actions:
        # 没有需要审批的动作，清空 transient，并结束
        return {
            "approved_action_ids": [],
            "rejected": [],
            "approval_batch_id": None,
            "last_approval_decision": None,
        }

    batch_id = _batch_id()

    payload: InterruptPayload = {
        "type": "approval_request",
        "stage": state.get("stage") or "approval_only",
        "node": "request_approval",
        "message": "Select actions to approve (batch). Unselected actions remain pending.",
        "data": {
            "batch_id": batch_id,
            "actions": [
                {
                    "action_id": a.get("action_id"),
                    "labels": a.get("labels") or [],
                    "intent": a.get("intent") or "",
                    "cost_estimate": a.get("cost_estimate") or "",
                    "diff_preview": a.get("diff_preview") or "",
                    "rollback_plan": a.get("rollback_plan") or "",
                }
                for a in gated_actions
            ],
        },
    }

    decision = interrupt(payload)  # resume payload from frontend/studio

    # 允许前端不带 type；v1 做宽松解析
    d = {}
    if isinstance(decision, dict):
        # 常见包裹层：{"resume": {...}} 或 {"value": {...}} 或 {"data": {...}}
        if isinstance(decision.get("resume"), dict):
            d = decision["resume"]
        elif isinstance(decision.get("value"), dict):
            d = decision["value"]
        elif isinstance(decision.get("data"), dict) and set(decision.keys()) <= {"data"}:
            d = decision["data"]
        else:
            d = decision
    elif isinstance(decision, str):
        # 有些运行时会把输入当字符串回传
        try:
            d = json.loads(decision)
        except Exception:
            d = {}
    else:
        d = {}

    # 兼容不同命名
    if "batchId" in d and "batch_id" not in d:
        d["batch_id"] = d["batchId"]
    if "approveIds" in d and "approve" not in d:
        d["approve"] = d["approveIds"]
    if "rejectIds" in d and "reject" not in d:
        # 允许 rejectIds 是 ["a1","a2"] 这种简写
        d["reject"] = [{"id": x, "reason": ""} for x in (d["rejectIds"] or [])]
    # 兼容不同命名
    if "batchId" in d and "batch_id" not in d:
        d["batch_id"] = d["batchId"]
    if "approveIds" in d and "approve" not in d:
        d["approve"] = d["approveIds"]
    if "rejectIds" in d and "reject" not in d:
        d["reject"] = [{"id": x, "reason": ""} for x in (d["rejectIds"] or [])]

    # ✅ 兼容 Studio/前端直接用 state 字段名提交
    if "approved_action_ids" in d and "approve" not in d:
        d["approve"] = d["approved_action_ids"]
    if "approvedActionIds" in d and "approve" not in d:
        d["approve"] = d["approvedActionIds"]
    if "rejected" in d and "reject" not in d:
        # rejected 允许是 [{"id": "...", "reason": "..."}, ...] 或 ["a1","a2"]
        if all(isinstance(x, str) for x in (d["rejected"] or [])):
            d["reject"] = [{"id": x, "reason": ""} for x in (d["rejected"] or [])]
        else:
            d["reject"] = d["rejected"]

    # ✅ 容错：approve 允许是字符串
    if isinstance(d.get("approve"), str):
        d["approve"] = [d["approve"]]


    # ---- filter by gated actions (安全) ----
    gated_ids = {a.get("action_id") for a in gated_actions if a.get("action_id")}

    approve_ids_raw = list(d.get("approve") or [])
    approve_ids = [x for x in approve_ids_raw if x in gated_ids]

    reject_items = list(d.get("reject") or [])
    rejected: List[Rejection] = []
    for it in reject_items:
        if isinstance(it, dict) and it.get("id") in gated_ids:
            rejected.append({"id": str(it["id"]), "reason": str(it.get("reason") or "")})

    # 以本次 batch_id 为准（避免 Studio/前端传错导致全丢）
    d["type"] = "approval_decision"
    d["batch_id"] = batch_id
    d["approve"] = approve_ids
    d["reject"] = rejected

    return {
        "approval_batch_id": batch_id,
        "last_approval_decision": d,   # 现在一定是规范化后的结构
        "approved_action_ids": approve_ids,
        "rejected": rejected,
    }


def execute_approved(state: DevState) -> Dict:
    pending: List[Action] = list(state.get("pending_actions") or [])
    gated_actions: List[Action] = list(state.get("gated_actions") or [])
    auto_actions: List[Action] = list(state.get("auto_actions") or [])


    approve_ids = set(state.get("approved_action_ids") or [])
    rejected = {r.get("id"): (r.get("reason") or "") for r in (state.get("rejected") or [])}

    audit = list(state.get("audit") or [])
    constraints = list(state.get("execution_constraints") or [])

    approved_actions: List[Action] = [a for a in gated_actions if a.get("action_id") in approve_ids]

    # v1：repo_write/spec_write/high_cost/irreversible 的“执行”先只做：\n
    # - 若有 commands：执行 commands（用户已审批）\n
    # - 其余仅审计（后续 Step 3/4 做真实文件写入、spec 版本化写入等）\n
    now = time.strftime("%Y-%m-%d %H:%M:%S")

    # 对 spec_write：不执行 commands（其效果由结构化写入实现）
    cmds: List[str] = []
    for a in approved_actions:
        labels = set(a.get("labels") or [])
        if "spec_write" in labels:
            continue
        scope = a.get("scope") or {}
        cmds.extend(scope.get("commands") or [])

    exec_ok = True
    exec_out = ""
    if cmds:
        exec_ok, exec_out = _run_commands(cmds, timeout_s=600)

    audit.append(
        {
            "at": now,
            "kind": "executed",
            "actor": "system",
            "action_ids": [a.get("action_id") for a in approved_actions if a.get("action_id")],
            "result": "ok" if exec_ok else "failed",
        }
    )

    # --- spec_write: 写入 VersionedSpec（destination/paradigm/options/choice）---
    spec_updates: Dict[str, Any] = {}
    batch_id = state.get("approval_batch_id") or ""
    for a in approved_actions:
        labels = set(a.get("labels") or [])
        if "spec_write" not in labels:
            continue

        scope = a.get("scope") or {}
        target = scope.get("spec_target") or "destination"
        content = scope.get("spec_content") or scope.get("content") or {}

        # 确保容器存在
        container = dict(state.get(target) or {})
        container.setdefault("current", None)
        container.setdefault("versions", [])
        container.setdefault("draft", None)

        versions = list(container.get("versions") or [])
        versions.append(
            {
                "spec_id": a.get("action_id") or "",
                "created_at": now,
                "created_by": "system",
                "content": content,
                "reason": a.get("intent") or "",
                "approval_ref": batch_id or None,
            }
        )
        container["versions"] = versions
        container["current"] = content
        container["draft"] = None

        spec_updates[target] = container

        audit.append(
            {
                "at": now,
                "kind": "spec_write",
                "actor": "system",
                "target": target,
                "spec_id": a.get("action_id"),
            }
        )
    # 将 reject reason 固化为约束（v1：直接追加；Step 3 再细化为结构化 constraints）
    for aid, reason in rejected.items():
        if reason:
            constraints.append(f"reject[{aid}]: {reason}")

    # pending_actions 更新规则（批量勾选审批）：
    # - auto_actions：视为已处理，从 pending 中移除
    # - approved_actions：视为已处理，从 pending 中移除
    # - rejected_actions：视为已决策，从 pending 中移除（后续可触发替代 action 生成）
    # - 未勾选且未 reject 的 gated_actions：保留在 pending（等待下一次批量审批）
    auto_ids = {a.get("action_id") for a in auto_actions if a.get("action_id")}
    approved_ids = {a.get("action_id") for a in approved_actions if a.get("action_id")}
    rejected_ids = {k for k in rejected.keys() if k}

    keep: List[Action] = []
    for a in pending:
        aid = a.get("action_id")
        if not aid:
            continue
        if aid in auto_ids:
            continue
        if aid in approved_ids:
            continue
        if aid in rejected_ids:
            continue
        keep.append(a)

    # 清理 transient
    base_out = {
        "audit": audit,
        "execution_constraints": constraints,
        "pending_actions": keep,
        "auto_actions": [],
        "gated_actions": [],
    }

    # 合并 spec 写入（若有）
    if spec_updates:
        base_out.update(spec_updates)

    return base_out
