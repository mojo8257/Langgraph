from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional

from ..schemas.state import DevState
from ..schemas.types import Action, Plan, Task


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _find_task(backlog: List[Task], task_id: str) -> Optional[Task]:
    for t in backlog:
        if t.get("task_id") == task_id:
            return t
    return None


def _has_runnable_tasks(backlog: List[Task]) -> bool:
    # v1：只把 todo 视为“可推进”
    for t in backlog:
        if t.get("status") == "todo":
            return True
    return False


def bootstrap_plan(state: DevState) -> Dict[str, Any]:
    """v1：把 input_text 转成一个最小 plan + backlog。
    只在 stage == execution 且 plan/backlog 为空时生效。
    """
    if (state.get("stage") or "approval_only") != "execution":
        return {}

    backlog = list(state.get("backlog") or [])
    plan = state.get("plan")

    if plan or backlog:
        return {}

    goal = (state.get("input_text") or "").strip()
    if not goal:
        # 没有目标，直接 idle，避免空转
        return {"stage": "idle"}

    plan_obj: Plan = {
        "plan_id": _new_id("plan"),
        "goal": goal,
        "created_at": _now(),
    }

    task: Task = {
        "task_id": _new_id("t"),
        "title": goal[:80],
        "status": "todo",
        "notes": "v1 bootstrap from input_text",
        "created_at": _now(),
        "updated_at": _now(),
    }

    return {"plan": plan_obj, "backlog": [task], "current_task_id": task["task_id"]}


def execution_planner(state: DevState) -> Dict[str, Any]:
    """ExecutionPlanner v1：
    - 仅消费 gated_actions（已批准动作），并写审计。
    - 不在这里做“规划/产出动作”，避免与 MANUAL/ApprovalBus 职责冲突。
    """
    gated = list(state.get("gated_actions") or [])
    if not gated:
        return {}

    audit = list(state.get("audit") or [])
    audit.append(
        {
            "event": "consume_gated_actions_placeholder",
            "at": _now(),
            "count": len(gated),
            "action_ids": [a.get("action_id") for a in gated],
        }
    )

    # v1：视为已“执行完成”，清空 gated_actions；真实执行器接入后替换这里
    return {"gated_actions": [], "audit": audit}


def verify_task(state: DevState) -> Dict[str, Any]:
    """根据 last_approval_decision 的结果，更新 backlog。
    - 若批准：把当前 task 标记 done
    - 若拒绝：把当前 task 标记 blocked，fail_streak++
    - fail_streak >= 5：切换到 MANUAL
    """
    backlog = list(state.get("backlog") or [])
    current_id = state.get("current_task_id")

    if not backlog or not current_id:
        return {}

    task = _find_task(backlog, current_id)
    if not task:
        return {}

    decision = state.get("last_approval_decision") or {}
    approved_ids = set(state.get("approved_action_ids") or [])
    rejected = list(state.get("rejected") or [])

    decision_approve = set(decision.get("approve") or [])
    decision_reject = set(decision.get("reject") or [])

    # 只在“最近一次决策”涉及到的 action 已经落入 approved/rejected 时，才认为完成
    if decision_approve and not decision_approve.issubset(approved_ids):
        return {}

    if decision_reject:
        rejected_ids = {r.get("id") for r in rejected if isinstance(r, dict)}
        if not decision_reject.issubset(rejected_ids):
            return {}

    # 已经有 pending/gated，就先别改任务状态（避免竞态/重复）
    if list(state.get("pending_actions") or []) or list(state.get("gated_actions") or []):
        return {}

    fail_streak = int(state.get("fail_streak") or 0)

    if decision_reject:
        task["status"] = "blocked"
        task["updated_at"] = _now()
        fail_streak += 1
        mode = "MANUAL" if fail_streak >= 5 else (state.get("mode") or "NORMAL")
        return {"backlog": backlog, "fail_streak": fail_streak, "mode": mode}

    if decision_approve:
        task["status"] = "done"
        task["updated_at"] = _now()
        return {"backlog": backlog, "fail_streak": 0}

    return {}


def task_selector(state: DevState) -> Dict[str, Any]:
    """选择下一个可执行任务（todo）。"""
    backlog = list(state.get("backlog") or [])
    if not backlog:
        return {"current_task_id": None}

    for t in backlog:
        if t.get("status") == "todo":
            return {"current_task_id": t.get("task_id")}

    return {"current_task_id": None}


def action_proposer(state: DevState) -> Dict[str, Any]:
    """v1：为当前任务生成一个需要审批的 action（repo_write 占位）。"""
    if list(state.get("pending_actions") or []):
        return {}

    backlog = list(state.get("backlog") or [])
    current_id = state.get("current_task_id")
    if not current_id:
        return {}

    task = _find_task(backlog, current_id)
    if not task or task.get("status") != "todo":
        return {}

    # v1 占位：总是产出一个需要审批的 repo_write 动作
    a: Action = {
        "action_id": _new_id("a"),
        "labels": ["repo_write"],
        "intent": f"v1: 完成任务 {current_id}: {task.get('title')}",
        "scope": {"files_to_write": ["(placeholder)"], "commands": []},
        "cost_estimate": "medium",
        "reversibility": "reversible",
        "rollback_plan": "revert file changes (future)",
        "diff_preview": "v1 placeholder diff preview",
        "evidence": [{"kind": "note", "pointer": _now(), "excerpt": "v1"}],
    }

    task["status"] = "waiting_approval"
    task["updated_at"] = _now()

    return {"pending_actions": [a], "backlog": backlog}


def execution_idle_guard(state: DevState) -> Dict[str, Any]:
    """无可推进时将 stage 置 idle，避免主图在 execution 上空转。"""
    if (state.get("stage") or "approval_only") != "execution":
        return {}

    if list(state.get("pending_actions") or []):
        return {}
    if list(state.get("gated_actions") or []):
        return {}

    backlog = list(state.get("backlog") or [])
    if _has_runnable_tasks(backlog):
        return {}

    # 没有 todo 任务 => idle
    return {"stage": "idle"}
