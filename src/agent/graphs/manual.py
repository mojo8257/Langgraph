from __future__ import annotations

from langgraph.graph import StateGraph

from ..schemas.state import DevState
from ..nodes.manual import enter_manual, manual_prompt, manual_router


def build_manual_graph():
    g = StateGraph(DevState)

    g.add_node("enter_manual", enter_manual)
    g.add_node("manual_prompt", manual_prompt)
    g.add_node("manual_router", manual_router)

    g.add_edge("__start__", "enter_manual")
    g.add_edge("enter_manual", "manual_prompt")
    g.add_edge("manual_prompt", "manual_router")
    g.add_edge("manual_router", "__end__")

    return g.compile(name="ManualGraph")
