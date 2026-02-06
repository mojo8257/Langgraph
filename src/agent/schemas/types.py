from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from typing_extensions import TypedDict


class EvidenceRef(TypedDict, total=False):
    kind: str
    pointer: str
    excerpt: str


class RepoSnapshot(TypedDict, total=False):
    at: str
    branch: str
    status_summary: str
    diff_summary: str
    key_files: List[str]
    evidence: List[EvidenceRef]


class RunSnapshot(TypedDict, total=False):
    at: str
    recent_commands: List[str]
    output_summary: str
    failure_excerpt: str
    evidence: List[EvidenceRef]


class ActionScope(TypedDict, total=False):
    # file ops
    files_to_write: List[str]
    files_to_read: List[str]

    # command ops
    commands: List[str]

    # side effects
    external_effects: List[str]

    # spec_write (SpecGraph v1+)
    spec_target: str
    spec_content: Any


class Action(TypedDict, total=False):
    action_id: str
    labels: List[str]  # spec_write/repo_write/high_cost/irreversible/low_risk
    intent: str
    scope: ActionScope

    # governance
    cost_estimate: str
    reversibility: str
    rollback_plan: str

    # preview & evidence
    diff_preview: str
    evidence: List[EvidenceRef]


class Rejection(TypedDict, total=False):
    id: str
    reason: str


class ApprovalDecision(TypedDict, total=False):
    # interrupt resume payload
    type: Literal["approval_decision"]
    batch_id: str
    approve: List[str]
    reject: List[Rejection]


class Milestone(TypedDict, total=False):
    milestone_id: str
    title: str
    description: str
    depends_on: List[str]


class Plan(TypedDict, total=False):
    milestones: List[Milestone]


class Task(TypedDict, total=False):
    task_id: str
    title: str
    goal: str
    definition_of_done: List[str]
    references: List[str]
    dependencies: List[str]
    status: str
    cost_estimate: Optional[str]
    risk_notes: Optional[str]
    evidence_links: List[EvidenceRef]


class ArtifactRef(TypedDict, total=False):
    kind: str
    pointer: str
    summary: str


class VerificationResult(TypedDict, total=False):
    at: str
    task_id: str
    passed: bool
    notes: str
    evidence: List[EvidenceRef]


class InterruptPayload(TypedDict, total=False):
    type: str  # approval_request/manual_prompt/clarify_question/...
    stage: str
    node: str
    message: str
    data: Dict[str, Any]

# ----------------------------
# SpecGraph (Step 1) state types
# ----------------------------

class IntakeState(TypedDict, total=False):
    """Raw intake extracted from user request."""
    raw_request: str
    constraints: List[str]
    success_criteria: List[str]
    context: str


class ClarifyState(TypedDict, total=False):
    """Clarification questions + answers used to freeze Destination."""
    open_questions: List[str]
    answers: List[str]


class DestinationDraft(TypedDict, total=False):
    """Frozen requirement destination (draft or current)."""
    title: str
    must: List[str]
    should: List[str]
    could: List[str]
    wont: List[str]
    notes: str


class DestinationState(TypedDict, total=False):
    """Holds both the working draft and the frozen/current Destination."""
    current: Optional[DestinationDraft]
    draft: Optional[DestinationDraft]
    versions: List[Dict[str, Any]]
