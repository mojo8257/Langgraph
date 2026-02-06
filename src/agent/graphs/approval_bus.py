from __future__ import annotations

from langgraph.graph import StateGraph

from ..schemas.state import DevState
from ..nodes.approval_bus import (
    ensure_defaults,
    split_actions,
    auto_execute_low_risk,
    request_approval,
    execute_approved,
)


def build_approval_bus_graph():
    g = StateGraph(DevState)
    g.add_node("ensure_defaults", ensure_defaults)
    g.add_node("split_actions", split_actions)
    g.add_node("auto_execute_low_risk", auto_execute_low_risk)
    g.add_node("request_approval", request_approval)
    g.add_node("execute_approved", execute_approved)

    g.add_edge("__start__", "ensure_defaults")
    g.add_edge("ensure_defaults", "split_actions")
    g.add_edge("split_actions", "auto_execute_low_risk")
    g.add_edge("auto_execute_low_risk", "request_approval")
    g.add_edge("request_approval", "execute_approved")
    g.add_edge("execute_approved", "__end__")

    return g.compile(name="ApprovalBus")
