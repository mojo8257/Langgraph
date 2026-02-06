from __future__ import annotations

import re
from typing import List

from ..schemas.types import Action


DEFAULT_REQUIRE_APPROVAL_LABELS = {"spec_write", "repo_write", "high_cost", "irreversible"}

# 你已确认：本地测试/静态检查算 low_risk
DEFAULT_LOW_RISK_CMD_PREFIXES = [
    r"^echo\b",
    r"^pytest\b",
    r"^python\s+-m\s+pytest\b",
    r"^ruff\b",
    r"^python\s+-m\s+ruff\b",
    r"^mypy\b",
    r"^python\s+-m\s+mypy\b",
]


def _cmds(action: Action) -> List[str]:
    scope = action.get("scope") or {}
    return list(scope.get("commands") or [])


def classify_low_risk(action: Action) -> Action:
    """给 action 自动补 low_risk 标签（只基于 commands 做 v1 判定）。"""
    labels = set(action.get("labels") or [])
    cmds = _cmds(action)

    if not cmds:
        return action

    ok = True
    for c in cmds:
        if not any(re.match(p, c.strip()) for p in DEFAULT_LOW_RISK_CMD_PREFIXES):
            ok = False
            break

    if ok:
        labels.add("low_risk")

    out = dict(action)
    out["labels"] = sorted(labels)
    return out  # type: ignore[return-value]


def needs_human_approval(action: Action) -> bool:
    labels = set(action.get("labels") or [])
    # 任何强标签必须审批
    if labels & DEFAULT_REQUIRE_APPROVAL_LABELS:
        return True
    # low_risk 明确免审批
    if "low_risk" in labels:
        return False
    # 默认保守：其余也进审批（后续你可以逐步放开）
    return True
