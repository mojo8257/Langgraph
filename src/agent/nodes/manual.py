from __future__ import annotations

import time
from typing import Dict, Any

from langgraph.types import interrupt

from ..schemas.state import DevState


def enter_manual(state: DevState) -> Dict:
    """进入 MANUAL（只设置状态；真正交互在 manual_prompt）。"""
    audit = list(state.get("audit") or [])
    now = time.strftime("%Y-%m-%d %H:%M:%S")

    audit.append(
        {
            "at": now,
            "kind": "enter_manual",
            "actor": "system",
            "reason": state.get("enter_reason") or "triggered",
        }
    )

    return {
        "mode": "MANUAL",
        "return_to": state.get("return_to") or state.get("stage") or "main",
        "audit": audit,
    }


def manual_prompt(state: DevState) -> Dict:
    """MANUAL 模式的交互点：必须 interrupt 等待人工输入。"""
    payload = {
        "type": "manual_prompt",
        "stage": state.get("stage") or "manual",
        "node": "manual_prompt",
        "message": "MANUAL mode. Provide commands or proposed_actions. Only manual_exit can leave.",
        "data": {
            "enter_reason": state.get("enter_reason"),
            "fail_streak": state.get("fail_streak", 0),
            "architecture_conflict": state.get("architecture_conflict", False),
            "scope_conflict": state.get("scope_conflict", False),
            "pending_actions_count": len(state.get("pending_actions") or []),
            "execution_constraints": state.get("execution_constraints") or [],
        },
    }

    user_input = interrupt(payload)  # resume payload from UI/Studio
    # 允许各种形态，先原样存起来，后续再增强解析
    return {"manual_last_input": user_input if isinstance(user_input, dict) else {"raw": user_input}}


def manual_router(state: DevState) -> Dict:
    """解析 manual_last_input：
    - {type:'manual_exit'} -> 退出 MANUAL
    - {type:'manual_actions', proposed_actions:[...]} -> 把 actions 放入 pending_actions
    - {type:'manual_note', text:'...'} -> 记录备注（不产生动作）
    """
    inp = state.get("manual_last_input") or {}
    t = inp.get("type")

    # 1) 退出（唯一退出方式）
    if t == "manual_exit":
        audit = list(state.get("audit") or [])
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        audit.append({"at": now, "kind": "exit_manual", "actor": "user"})
        return {
            "mode": "NORMAL",
            "enter_reason": None,
            "return_to": None,
            "manual_note": None,
            "fail_streak": 0,
            "architecture_conflict": False,
            "scope_conflict": False,
            "conflict_notes": None,
            "audit": audit,
        }

    # 2) 提交动作（供前端表单/按钮使用）
    if t == "manual_actions":
        proposed = list(inp.get("proposed_actions") or [])
        pending = list(state.get("pending_actions") or [])
        pending.extend(proposed)
        return {"pending_actions": pending}

    # 3) 记录备注
    if t == "manual_note":
        return {"manual_note": str(inp.get("text") or "")}

    # 默认：不做任何修改，继续留在 MANUAL
    return {}
