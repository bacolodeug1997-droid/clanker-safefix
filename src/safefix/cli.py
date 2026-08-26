"""
CLI orchestrator.

Runs the full staged flow:

    INCIDENT (assumed already triggered externally, see infrastructure/trigger_incident.sh)
      -> INVESTIGATE -> DIAGNOSE -> PLAN -> HUMAN REVIEW -> APPROVE/REJECT
      -> [APPLY -> VERIFY -> POSTMORTEM]   (only on approval)

Usage:
    python -m safefix.cli
"""

from __future__ import annotations

import sys

from .approval import request_approval_cli
from .aws_client import Boto3LambdaGateway
from .clanker_adapter import LocalDeterministicAdapter
from .config import ConfigError, SafeFixConfig
from .diagnosis import Diagnosis
from .event_log import EventStore, IncidentRecord
from .evidence import InvestigationError
from .plan import PlanValidationError
from .postmortem import generate_postmortem
from .runner import Runner, RunnerRefusal
from .verification import verify


def stage(label: str) -> None:
    print(f"\n{label}")
    print("-" * len(label))


def main() -> int:
    try:
        config = SafeFixConfig.from_env()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    gateway = Boto3LambdaGateway(region=config.region)
    event_store = EventStore(state_dir=config.state_dir)
    adapter = LocalDeterministicAdapter()

    stage("🔎 INVESTIGATION")
    try:
        evidence = adapter.investigate(
            gateway, config.function_name, config.region, config.log_lookback_seconds
        )
    except InvestigationError as exc:
        print(f"Investigation failed — reporting honestly rather than guessing: {exc}")
        return 1
    print(f"Current env vars: {list(evidence.config_env_vars.keys())}")
    print(f"Invoke success:   {evidence.invoke_success}")
    if not evidence.invoke_success:
        print(f"Function error:   {evidence.invoke_function_error}")

    stage("🧠 DIAGNOSIS")
    diagnosis: Diagnosis = adapter.diagnose(
        evidence, config.required_env_key, config.known_correct_value
    )
    print(diagnosis.summary)
    for ref in diagnosis.evidence_refs:
        print(f"  - {ref}")

    if not diagnosis.conclusive:
        print("\nNo confident root cause — stopping. SafeFix will not guess a remediation.")
        return 1

    stage("📋 PROPOSED PLAN")
    try:
        plan = adapter.generate_plan(
            evidence, diagnosis, config.required_env_key, config.known_correct_value
        )
    except PlanValidationError as exc:
        print(f"Plan generation/validation failed: {exc}")
        return 1
    print(plan.human_summary())

    record = IncidentRecord(
        incident_id=plan.incident_id,
        evidence=evidence.to_dict(),
        diagnosis=diagnosis.to_dict(),
        plan=plan.to_dict(),
    )
    record.mark("plan_generated")

    decision = request_approval_cli(plan)
    record.approval = decision.to_dict()

    if not decision.approved:
        record.mark("rejected")
        event_store.save(record)
        stage("🚫 REJECTED")
        print("No infrastructure change was made. Incident remains open.")
        return 0

    record.mark("approved")

    stage("🔧 APPLY")
    runner = Runner(gateway, event_store)
    try:
        run_result = runner.execute(plan, decision)
    except RunnerRefusal as exc:
        print(f"Runner refused to execute: {exc}")
        record.run_result = {"status": "refused", "detail": str(exc)}
        record.mark("apply_refused")
        event_store.save(record)
        return 1

    record.run_result = run_result.to_dict()
    record.mark(f"apply_{run_result.status}")
    print(run_result.detail)

    if run_result.status != "applied":
        event_store.save(record)
        return 1

    stage("🟢 VERIFY")
    verification = verify(gateway, config.function_name)
    record.verification = verification.to_dict()
    record.mark("verified" if verification.recovered else "verification_failed")
    print(verification.detail)
    print("RECOVERED" if verification.recovered else "NOT RECOVERED")

    event_store.save(record)

    stage("📄 POSTMORTEM")
    postmortem_text = generate_postmortem(record)
    print(postmortem_text)

    return 0 if verification.recovered else 1


if __name__ == "__main__":
    raise SystemExit(main())
