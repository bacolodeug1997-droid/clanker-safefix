"""
Investigation stage.

Pulls live, real evidence from AWS: current function configuration, a test
invocation result, and recent log lines. If any read fails, this module
raises rather than substituting a guessed value — per the safety model,
a failed read must be reported honestly.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .aws_client import AWSReadError, LambdaGateway


class InvestigationError(Exception):
    """Raised when evidence cannot be gathered. Never caught to fabricate evidence."""


@dataclass
class Evidence:
    function_name: str
    region: str
    collected_at: float
    config_env_vars: dict
    invoke_success: bool
    invoke_payload: dict | None
    invoke_function_error: str | None
    log_lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "function_name": self.function_name,
            "region": self.region,
            "collected_at": self.collected_at,
            "config_env_vars": self.config_env_vars,
            "invoke_success": self.invoke_success,
            "invoke_payload": self.invoke_payload,
            "invoke_function_error": self.invoke_function_error,
            "log_lines": self.log_lines,
        }


def investigate(
    gateway: LambdaGateway,
    function_name: str,
    region: str,
    log_lookback_seconds: int = 300,
) -> Evidence:
    """
    Gather real evidence about the current state of `function_name`.

    Raises InvestigationError (wrapping the underlying AWSReadError) if any
    read call fails. Callers must not catch this to invent a diagnosis.
    """
    try:
        config = gateway.get_function_configuration(function_name)
    except AWSReadError as exc:
        raise InvestigationError(f"Could not read function configuration: {exc}") from exc

    env_vars = config.get("Environment", {}).get("Variables", {})

    try:
        invoke_result = gateway.invoke(function_name, payload={})
    except AWSReadError as exc:
        raise InvestigationError(f"Could not invoke function for diagnosis: {exc}") from exc

    try:
        log_lines = gateway.get_recent_log_events(function_name, log_lookback_seconds)
    except AWSReadError as exc:
        # Logs are supplementary evidence — a log-read failure shouldn't block
        # diagnosis if the invocation result alone is already conclusive, but
        # it must be visible, not silently swallowed.
        log_lines = [f"[log read failed: {exc}]"]

    return Evidence(
        function_name=function_name,
        region=region,
        collected_at=time.time(),
        config_env_vars=env_vars,
        invoke_success=invoke_result.success,
        invoke_payload=invoke_result.payload,
        invoke_function_error=invoke_result.function_error,
        log_lines=log_lines,
    )
