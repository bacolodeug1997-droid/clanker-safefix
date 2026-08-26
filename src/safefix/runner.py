"""
Controlled runner.

This is the ONLY module in the codebase that calls an AWS *write* API.
Before executing anything it independently re-checks, in order:

  1. The approval decision says approved=True.
  2. The approval decision's incident_id matches the plan's incident_id
     (a decision cannot be silently reused across a different plan).
  3. This incident_id has not already been applied (replay protection,
     via EventStore.is_already_applied).
  4. The plan re-validates against the schema + action whitelist RIGHT NOW
     (never trusts that validation already happened upstream).
  5. The target function actually exists and matches the plan's
     function_name via a FRESH live lookup — this is the "resolve from
     real runtime outputs, not hallucinated IDs" boundary. If the plan
     somehow referenced a function that doesn't exist, execution aborts
     here with no partial effect.

Only after all five checks pass does it call the gateway's single
whitelisted write method.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .approval import ApprovalDecision
from .aws_client import AWSReadError, AWSWriteError, LambdaGateway
from .event_log import EventStore
from .plan import PlanValidationError, RemediationPlan, validate_plan


class RunnerRefusal(Exception):
    """Raised when the runner refuses to execute — always fails closed."""


@dataclass
class RunResult:
    incident_id: str
    status: str  # "applied" | "failed" | "refused"
    detail: str
    aws_response: dict | None = None
    executed_at: float | None = None

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "status": self.status,
            "detail": self.detail,
            "aws_response": self.aws_response,
            "executed_at": self.executed_at,
        }


class Runner:
    """Owns AWS write credentials via the injected gateway. Nothing else does."""

    def __init__(self, gateway: LambdaGateway, event_store: EventStore):
        self._gateway = gateway
        self._event_store = event_store

    def execute(self, plan: RemediationPlan, decision: ApprovalDecision) -> RunResult:
        if not decision.approved:
            raise RunnerRefusal("Refusing to execute: approval decision is not approved.")

        if decision.incident_id != plan.incident_id:
            raise RunnerRefusal(
                "Refusing to execute: approval decision incident_id "
                f"({decision.incident_id!r}) does not match plan incident_id "
                f"({plan.incident_id!r})."
            )

        if self._event_store.is_already_applied(plan.incident_id):
            raise RunnerRefusal(
                f"Refusing to execute: incident {plan.incident_id!r} has already "
                "been applied (replay protection)."
            )

        try:
            validate_plan(plan)
        except PlanValidationError as exc:
            raise RunnerRefusal(f"Refusing to execute: plan failed re-validation: {exc}") from exc

        # Fresh live lookup — never trust the plan's claim about the target alone.
        try:
            live_config = self._gateway.get_function_configuration(plan.function_name)
        except AWSReadError as exc:
            raise RunnerRefusal(
                f"Refusing to execute: could not confirm target function "
                f"{plan.function_name!r} exists via a live lookup: {exc}"
            ) from exc

        live_name = live_config.get("FunctionName")
        if live_name != plan.function_name:
            raise RunnerRefusal(
                f"Refusing to execute: live lookup returned FunctionName "
                f"{live_name!r}, which does not match plan target "
                f"{plan.function_name!r}."
            )

        action = plan.actions[0]  # validate_plan already guarantees exactly one
        if action.action != "update_environment_variable":
            # Belt-and-suspenders: validate_plan already enforces the whitelist,
            # but the runner checks again right before the AWS call.
            raise RunnerRefusal(f"Refusing to execute: unsupported action {action.action!r}.")

        key = action.parameters["key"]
        value = action.parameters["value"]

        try:
            aws_response = self._gateway.update_environment_variable(
                plan.function_name, key, value
            )
        except AWSWriteError as exc:
            return RunResult(
                incident_id=plan.incident_id,
                status="failed",
                detail=str(exc),
                executed_at=time.time(),
            )

        return RunResult(
            incident_id=plan.incident_id,
            status="applied",
            detail=f"Set {key}={value!r} on {plan.function_name}.",
            aws_response={"ResponseMetadata": aws_response.get("ResponseMetadata", {})},
            executed_at=time.time(),
        )
