from __future__ import annotations

from langgraph.graph import StateGraph

from ..nodes.execution import (
    action_proposer,
    bootstrap_plan,
    execution_idle_guard,
    execution_planner,
    task_selector,
    verify_task,
)
from ..schemas.state import DevState


def build_execution_graph():
    """ExecutionGraph v1：
    - bootstrap_plan: 如果 backlog/plan 为空，用 input_text 生成一个最小任务（后续替换为真实 Planner）
    - execution_planner: 消费 gated_actions（已批准动作）
    - verify_task: 根据 approve/reject 更新任务状态、fail_streak，必要时切入 MANUAL
    - task_selector: 选择下一个可执行任务（todo）
    - action_proposer: 为当前任务生成待审批动作（pending_actions）
    - execution_idle_guard: 无可做时把 stage 置 idle，防止主图空转
    """
    g = StateGraph(DevState)

    g.add_node("bootstrap_plan", bootstrap_plan)
    g.add_node("execution_planner", execution_planner)
    g.add_node("verify_task", verify_task)
    g.add_node("task_selector", task_selector)
    g.add_node("action_proposer", action_proposer)
    g.add_node("execution_idle_guard", execution_idle_guard)

    g.set_entry_point("bootstrap_plan")

    g.add_edge("bootstrap_plan", "execution_planner")
    g.add_edge("execution_planner", "verify_task")
    g.add_edge("verify_task", "task_selector")
    g.add_edge("task_selector", "action_proposer")
    g.add_edge("action_proposer", "execution_idle_guard")
    g.set_finish_point("execution_idle_guard")

    return g.compile(name="ExecutionGraph")
