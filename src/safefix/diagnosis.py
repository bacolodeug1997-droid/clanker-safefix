"""
Diagnosis stage.

Deliberately deterministic and evidence-grounded rather than a free-form LLM
call: this module only ever concludes a root cause when BOTH independent
pieces of evidence agree (the invocation actually failed referencing the
key, AND the key is actually absent/incorrect in the live configuration).
If the evidence doesn't clearly support one root cause, it returns an
inconclusive Diagnosis instead of guessing — matching the explicit
instruction not to hardcode "KeyError means X" unless the evidence
actually supports it.

[VERIFY CLANKER CAPABILITY]: whether Clanker's own agent/model layer can be
used here instead of (or in addition to) this deterministic engine is
covered by clanker_adapter.py. This module is the always-available,
Clanker-independent fallback that keeps the MVP functional regardless of
that answer.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .evidence import Evidence


@dataclass
class Diagnosis:
    conclusive: bool
    summary: str
    root_cause_key: str | None
    evidence_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "conclusive": self.conclusive,
            "summary": self.summary,
            "root_cause_key": self.root_cause_key,
            "evidence_refs": self.evidence_refs,
        }


def diagnose(evidence: Evidence, required_env_key: str, known_correct_value: str) -> Diagnosis:
    """
    Determine whether `required_env_key` missing/incorrect explains the
    observed failure, using only what's actually in `evidence`.
    """
    refs: list[str] = []

    current_value = evidence.config_env_vars.get(required_env_key)
    key_missing = current_value is None
    key_wrong = current_value is not None and current_value != known_correct_value

    if key_missing:
        refs.append(
            f"GetFunctionConfiguration: key '{required_env_key}' is absent from "
            f"Environment.Variables (observed keys: {sorted(evidence.config_env_vars.keys())})"
        )
    elif key_wrong:
        refs.append(
            f"GetFunctionConfiguration: key '{required_env_key}' is present but has an "
            f"unexpected value"
        )

    invocation_points_to_key = False
    if not evidence.invoke_success:
        refs.append(f"Invoke: function_error={evidence.invoke_function_error!r}")
        error_text = " ".join(
            filter(
                None,
                [
                    str(evidence.invoke_payload) if evidence.invoke_payload else "",
                    " ".join(evidence.log_lines),
                ],
            )
        )
        if required_env_key in error_text:
            invocation_points_to_key = True
            refs.append(
                f"Invoke/logs: error output explicitly references '{required_env_key}'"
            )

    if (key_missing or key_wrong) and (not evidence.invoke_success) and invocation_points_to_key:
        return Diagnosis(
            conclusive=True,
            summary=(
                f"Required environment variable '{required_env_key}' is "
                f"{'missing' if key_missing else 'set to an incorrect value'}, "
                f"and the invocation failure explicitly references it."
            ),
            root_cause_key=required_env_key,
            evidence_refs=refs,
        )

    # Evidence doesn't clearly line up — refuse to guess.
    refs.append(
        "Evidence does not conclusively link the invocation failure to "
        f"'{required_env_key}'; refusing to guess a root cause."
    )
    return Diagnosis(
        conclusive=False,
        summary="Inconclusive: available evidence does not clearly support a single root cause.",
        root_cause_key=None,
        evidence_refs=refs,
    )
