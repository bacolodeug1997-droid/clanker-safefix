"""
Remediation plan: schema, generation, and validation.

This module defines the ONLY vocabulary the runner is allowed to act on.
`ALLOWED_ACTIONS` is the single source of truth for the whitelist — the
runner re-imports this same constant rather than trusting a copy, so there
is exactly one place in the codebase where "what SafeFix is allowed to do"
is defined.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from .diagnosis import Diagnosis
from .evidence import Evidence

# Single source of truth for what the runner may ever execute.
ALLOWED_ACTIONS = {"update_environment_variable"}


class PlanValidationError(Exception):
    """Raised whenever a plan (freshly generated OR received for execution) is invalid."""


@dataclass
class PlanAction:
    action: str
    parameters: dict
    reason: str

    def to_dict(self) -> dict:
        return {"action": self.action, "parameters": self.parameters, "reason": self.reason}


@dataclass
class RemediationPlan:
    incident_id: str
    target_type: str
    function_name: str
    region: str
    diagnosis_summary: str
    evidence_refs: list[str]
    actions: list[PlanAction]
    risk: str
    rollback: str
    verification: list[str]
    status: str = "awaiting_approval"  # awaiting_approval | approved | rejected | applied | failed
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "target": {"type": self.target_type, "function_name": self.function_name, "region": self.region},
            "diagnosis": {"summary": self.diagnosis_summary, "evidence": self.evidence_refs},
            "actions": [a.to_dict() for a in self.actions],
            "risk": self.risk,
            "rollback": self.rollback,
            "verification": self.verification,
            "status": self.status,
            "created_at": self.created_at,
        }

    def human_summary(self) -> str:
        lines = [
            f"Incident: {self.incident_id}",
            f"Target:   {self.target_type} '{self.function_name}' ({self.region})",
            f"Cause:    {self.diagnosis_summary}",
            "Evidence:",
        ]
        lines += [f"  - {e}" for e in self.evidence_refs]
        lines.append("Proposed action(s):")
        for a in self.actions:
            lines.append(f"  - {a.action}({a.parameters})  # {a.reason}")
        lines.append(f"Risk:     {self.risk}")
        lines.append(f"Rollback: {self.rollback}")
        return "\n".join(lines)


def generate_plan(
    evidence: Evidence,
    diagnosis: Diagnosis,
    required_env_key: str,
    known_correct_value: str,
) -> RemediationPlan:
    """
    Build a RemediationPlan from a CONCLUSIVE diagnosis only.

    Raises PlanValidationError if diagnosis is inconclusive — SafeFix does
    not propose an action it cannot justify with evidence.
    """
    if not diagnosis.conclusive or diagnosis.root_cause_key is None:
        raise PlanValidationError(
            "Refusing to generate a plan from an inconclusive diagnosis: "
            f"{diagnosis.summary}"
        )

    plan = RemediationPlan(
        incident_id=f"safefix-{uuid.uuid4().hex[:12]}",
        target_type="lambda",
        function_name=evidence.function_name,
        region=evidence.region,
        diagnosis_summary=diagnosis.summary,
        evidence_refs=diagnosis.evidence_refs,
        actions=[
            PlanAction(
                action="update_environment_variable",
                parameters={"key": required_env_key, "value": known_correct_value},
                reason=f"Restore '{required_env_key}' to its known-correct configured value.",
            )
        ],
        risk="low — single non-destructive configuration write, reversible, scoped to one function",
        rollback=f"Re-run trigger to unset '{required_env_key}', or manually restore the prior value.",
        verification=[
            "invoke function and confirm success response",
            "confirm no new invocation errors after apply",
        ],
    )
    validate_plan(plan)
    return plan


def validate_plan(plan: RemediationPlan) -> None:
    """
    Schema + whitelist validation. Called both right after generation AND
    again independently by the runner immediately before execution — the
    runner must never trust a plan solely because it was already validated
    once upstream.
    """
    if not plan.incident_id:
        raise PlanValidationError("Plan missing incident_id.")
    if plan.target_type != "lambda":
        raise PlanValidationError(f"Unsupported target type: {plan.target_type!r}")
    if not plan.function_name:
        raise PlanValidationError("Plan missing function_name.")
    if not plan.actions:
        raise PlanValidationError("Plan has no actions.")
    if len(plan.actions) != 1:
        raise PlanValidationError(
            f"MVP plans must contain exactly one action; got {len(plan.actions)}."
        )

    action = plan.actions[0]
    if action.action not in ALLOWED_ACTIONS:
        raise PlanValidationError(
            f"Action {action.action!r} is not in the allowed action whitelist {ALLOWED_ACTIONS}."
        )
    if action.action == "update_environment_variable":
        params = action.parameters
        if "key" not in params or "value" not in params:
            raise PlanValidationError(
                "update_environment_variable requires 'key' and 'value' parameters."
            )
        if not isinstance(params["key"], str) or not isinstance(params["value"], str):
            raise PlanValidationError("update_environment_variable 'key'/'value' must be strings.")
