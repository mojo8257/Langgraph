from __future__ import annotations

from langgraph.graph import END, StateGraph

from ..schemas.state import DevState
from ..nodes.spec import (
    spec_bootstrap,
    identify_gaps,
    ask_clarify,
    prepare_freeze_destination,
    advance_after_destination,
)


def _route(state: DevState) -> str:
    destination = state.get("destination") or {}
    clarify = state.get("clarify") or {}

    if destination.get("current") is not None:
        return "advance_after_destination"

    if list(clarify.get("open_questions") or []):
        return "ask_clarify"

    return "prepare_freeze_destination"


def build_spec_graph():
    """SpecGraph v1（增量实现）：
    - 初始化 intake/clarify/destination 的最小结构
    - 澄清缺口（interrupt）
    - 生成 spec_write 动作走审批总线
    - destination.current 就绪后推进到 execution
    """
    g = StateGraph(DevState)

    g.add_node("spec_bootstrap", spec_bootstrap)
    g.add_node("identify_gaps", identify_gaps)
    g.add_node("ask_clarify", ask_clarify)
    g.add_node("prepare_freeze_destination", prepare_freeze_destination)
    g.add_node("advance_after_destination", advance_after_destination)

    g.set_entry_point("spec_bootstrap")
    g.add_edge("spec_bootstrap", "identify_gaps")

    g.add_conditional_edges(
        "identify_gaps",
        _route,
        {
            "ask_clarify": "ask_clarify",
            "prepare_freeze_destination": "prepare_freeze_destination",
            "advance_after_destination": "advance_after_destination",
        },
    )

    # 澄清完回到 identify_gaps（可能需要多轮）
    g.add_edge("ask_clarify", "identify_gaps")

    # 生成冻结动作后，尝试推进（若 pending_actions 已生成，主图会转去 ApprovalBus；回来后再次进入 SpecGraph）
    g.add_edge("prepare_freeze_destination", "advance_after_destination")

    g.add_edge("advance_after_destination", END)

    return g.compile(name="SpecGraph")
