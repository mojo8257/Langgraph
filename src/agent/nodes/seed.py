from __future__ import annotations

import time
import uuid
from typing import Dict

from ..schemas.state import DevState
from ..schemas.types import Action


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def seed_actions(state: DevState) -> Dict:
    """v1：用于跑通 Approval Bus 的最小入口。
    - 若外部传入 proposed_actions：直接落到 pending_actions
    - 否则 input_text == 'demo' 时生成 3 个 demo actions（含低风险与需审批）

    约束：
    - 一次 thread 只 seed 一次：通过 seed_done 避免重复生成（否则会造成“新 action id 不断出现”）
    - 非 demo 场景：不主动生成动作；仅标记 seed_done，让主图继续按 stage 走（approval_only 直接结束；execution 进入 ExecutionGraph）
    """
    pending = list(state.get("pending_actions") or [])
    proposed = list(state.get("proposed_actions") or [])

    # 只要已经有 pending，就不再 seed，避免重复生成导致循环
    if pending:
        return {"seed_done": True}

    if proposed:
        return {
            "pending_actions": proposed,
            "stage": state.get("stage") or "approval_only",
            "seed_done": True,
        }

    text = (state.get("input_text") or "").strip().lower()
    stage = state.get("stage") or "approval_only"

    if text != "demo":
        # 没给 actions：v1 不生成动作，只标记 seed_done
        return {"stage": stage, "pending_actions": [], "seed_done": True}

    now = time.strftime("%Y-%m-%d %H:%M:%S")
    demo: list[Action] = [
        {
            "action_id": _new_id("a"),
            "labels": ["low_risk"],
            "intent": "低风险：echo 测试链路",
            "scope": {"commands": ["echo approval-bus-demo"]},
            "cost_estimate": "low",
            "reversibility": "reversible",
            "rollback_plan": "",
            "diff_preview": "",
            "evidence": [{"kind": "note", "pointer": now, "excerpt": "demo"}],
        },
        {
            "action_id": _new_id("a"),
            "labels": ["repo_write"],
            "intent": "需审批：repo_write demo（当前仅审计，不实际写文件）",
            "scope": {"files_to_write": ["(demo)"], "commands": []},
            "cost_estimate": "medium",
            "reversibility": "reversible",
            "rollback_plan": "revert file changes",
            "diff_preview": "demo diff preview",
            "evidence": [{"kind": "note", "pointer": now, "excerpt": "demo repo_write"}],
        },
        {
            "action_id": _new_id("a"),
            "labels": ["high_cost"],
            "intent": "需审批：high_cost demo（当前仅审计，不实际执行长任务）",
            "scope": {"commands": ["echo high-cost-demo"]},
            "cost_estimate": "high",
            "reversibility": "reversible",
            "rollback_plan": "",
            "diff_preview": "",
            "evidence": [{"kind": "note", "pointer": now, "excerpt": "demo high_cost"}],
        },
    ]
    return {"pending_actions": demo, "stage": stage, "seed_done": True}
