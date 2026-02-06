from __future__ import annotations

from typing import List, Optional

from typing_extensions import TypedDict

from .types import (
    Action,
    ApprovalDecision,
    ClarifyState,
    DestinationState,
    IntakeState,
    Plan,
    RepoSnapshot,
    RunSnapshot,
    Task,
    VerificationResult,
)


class DevState(TypedDict, total=False):
    # basic input/mode/stage
    input_text: str
    mode: str  # NORMAL | MANUAL
    stage: str  # approval_only | spec | execution | idle

    # approval bus
    approval_batch_id: str
    approved_action_ids: List[str]
    pending_actions: List[Action]
    gated_actions: List[Action]
    auto_actions: List[Action]

    # execution governance
    execution_constraints: List[str]
    fail_streak: int
    architecture_conflict: bool
    scope_conflict: bool

    # audit & snapshots
    audit: List[dict]
    run_snapshot: Optional[RunSnapshot]
    repo_snapshot: Optional[RepoSnapshot]
    last_approval_decision: Optional[ApprovalDecision]
    rejected: List[dict]

    # ----------------------------
    # SpecGraph v1 state
    # ----------------------------
    intake: Optional[IntakeState]
    clarify: Optional[ClarifyState]
    destination: Optional[DestinationState]

    # ----------------------------
    # Execution planning (placeholder for later)
    # ----------------------------
    plan: Optional[Plan]
    tasks: List[Task]
    current_task_id: Optional[str]
    verification_results: List[VerificationResult]

    # seed/guards
    seed_done: bool
    pending_actions_count: int
