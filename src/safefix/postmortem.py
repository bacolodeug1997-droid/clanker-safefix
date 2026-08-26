"""
Postmortem generation.

Formats an IncidentRecord into a short markdown report. No AI call — this
is plain templating over the structured record SafeFix already built
while handling the incident, which keeps it fast, deterministic, and
guaranteed-accurate to what actually happened.
"""

from __future__ import annotations

import datetime as _dt

from .event_log import IncidentRecord


def _fmt(ts: float | None) -> str:
    if ts is None:
        return "n/a"
    return _dt.datetime.fromtimestamp(ts, tz=_dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def generate_postmortem(record: IncidentRecord) -> str:
    plan = record.plan
    verification = record.verification or {}
    run_result = record.run_result or {}

    final_status = "RESOLVED" if verification.get("recovered") else "NOT RESOLVED"

    lines = [
        f"# Postmortem: {record.incident_id}",
        "",
        f"**Incident:** {plan.get('diagnosis', {}).get('summary', 'n/a')}",
        "**Impact:** Demo/sandbox Lambda function invocations failing "
        "(isolated environment; no production traffic affected).",
        f"**Root cause:** {plan.get('diagnosis', {}).get('summary', 'n/a')}",
        "",
        "**Evidence:**",
    ]
    for e in plan.get("diagnosis", {}).get("evidence", []):
        lines.append(f"- {e}")

    lines += [
        "",
        "**Remediation:**",
    ]
    for a in plan.get("actions", []):
        lines.append(f"- {a['action']}({a['parameters']}) — {a['reason']}")
    approval = record.approval or {}
    lines.append(
        f"  Approved: {approval.get('approved')} at {_fmt(approval.get('decided_at'))}"
    )
    lines.append(f"  Applied: {run_result.get('status', 'n/a')} — {run_result.get('detail', '')}")

    lines += [
        "",
        f"**Verification:** {verification.get('detail', 'n/a')}",
        "",
        "**Timeline:**",
    ]
    for event in record.timeline:
        lines.append(f"- {_fmt(event['at'])} — {event['event']}")

    lines += [
        "",
        f"**Final status:** {final_status}",
        "",
        "**Prevention recommendation:** Add a pre-deploy check that validates "
        "required environment variables are present before a Lambda "
        "configuration change is considered complete.",
    ]

    return "\n".join(lines)
