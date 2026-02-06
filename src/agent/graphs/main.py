from __future__ import annotations

from langgraph.graph import END, StateGraph

from ..nodes.seed import seed_actions
from ..schemas.state import DevState

from .approval_bus import build_approval_bus_graph
from .execution import build_execution_graph
from .manual import build_manual_graph
from .spec import build_spec_graph


def check_manual_trigger(state: DevState) -> dict:
    """主图触发器：补齐最小默认值与阶段。
    约束（已确认）：
    - 进入 MANUAL 前不生成待审批动作；
    - 一旦有待审批动作必走审批；
    - MANUAL 只负责“人工决策并产出动作”，退出由 manual_exit 控制；
    """
    stage = state.get("stage")
    text = (state.get("input_text") or "").strip().lower()
    proposed = list(state.get("proposed_actions") or [])

    # 默认 stage：非 demo/外部注入 => 走 SpecGraph；demo/注入 => 走 seed + approval_only
    if not stage:
        if text == "demo" or proposed:
            stage = "approval_only"
        else:
            stage = "spec"

    updates: dict = {"stage": stage} if state.get("stage") != stage else {}

    # 若不是 demo/注入入口，则跳过 seed（seed_actions 只用于最小跑通审批链路）
    if not state.get("seed_done") and text != "demo" and not proposed:
        updates["seed_done"] = True

    return updates


def route(state: DevState) -> str:
    mode = state.get("mode") or "NORMAL"
    stage = state.get("stage") or "spec"

    pending_actions = list(state.get("pending_actions") or [])
    seed_done = bool(state.get("seed_done"))

    # 1) MANUAL：只要处于 MANUAL，就交给 manual 子图（退出由 manual_exit 控制）
    if mode == "MANUAL":
        return "manual"

    # 2) demo / 外部注入：仅第一次进入时 seed
    if not seed_done:
        return "seed_actions"

    # 3) 一旦有待审批动作，必走审批
    if pending_actions:
        return "approval_bus"

    # 4) spec 阶段：交给 SpecGraph（内部会生成 spec_write 动作走审批；冻结后推进到 execution）
    if stage in {"spec", "clarify", "paradigm", "options", "choice"}:
        return "spec"

    # 5) execution 阶段：交给 ExecutionGraph 自己决定（内部会在无可做时把 stage 置 idle）
    if stage == "execution":
        return "execution"

    # 6) 其余：无待审批则结束
    return END


def build_main_graph():
    g = StateGraph(DevState)

    g.add_node("check_manual_trigger", check_manual_trigger)
    g.add_node("seed_actions", seed_actions)

    g.add_node("spec", build_spec_graph())
    g.add_node("approval_bus", build_approval_bus_graph())
    g.add_node("manual", build_manual_graph())
    g.add_node("execution", build_execution_graph())

    g.set_entry_point("check_manual_trigger")

    g.add_conditional_edges(
        "check_manual_trigger",
        route,
        {
            "seed_actions": "seed_actions",
            "spec": "spec",
            "approval_bus": "approval_bus",
            "manual": "manual",
            "execution": "execution",
            END: END,
        },
    )

    g.add_edge("seed_actions", "check_manual_trigger")
    g.add_edge("spec", "check_manual_trigger")
    g.add_edge("approval_bus", "check_manual_trigger")
    g.add_edge("manual", "check_manual_trigger")
    g.add_edge("execution", "check_manual_trigger")

    return g.compile(name="MainGraph")
