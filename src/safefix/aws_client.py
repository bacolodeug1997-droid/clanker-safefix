"""
AWS gateway.

`LambdaGateway` is the interface every other module (evidence, runner,
verification) depends on. Production code uses `Boto3LambdaGateway`; tests
use a hand-written fake that implements the same interface — this is why
none of the unit tests in this repo require boto3 to be installed.

boto3 is imported lazily (inside __init__) so importing this module never
fails just because boto3 isn't installed yet (e.g. during early dev / CI
steps that only run unit tests against fakes).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class AWSReadError(Exception):
    """Raised when a read (investigation/verification) call fails.

    Deliberately a distinct type from write failures: per the safety model,
    a failed *read* must be reported honestly, never papered over with a
    guessed value.
    """


class AWSWriteError(Exception):
    """Raised when the runner's single whitelisted write call fails."""


@dataclass
class InvokeResult:
    success: bool
    status_code: int | None
    payload: dict | None
    function_error: str | None  # e.g. "Unhandled" if the function raised
    raw_log_tail: str | None  # base64-decoded tail of the invocation log, if requested


class LambdaGateway(Protocol):
    """Everything the rest of SafeFix needs from AWS. Kept intentionally small."""

    def get_function_configuration(self, function_name: str) -> dict:
        """Return the live function configuration, including Environment.Variables."""
        ...

    def invoke(self, function_name: str, payload: dict) -> InvokeResult:
        """Synchronously invoke the function and return a structured result."""
        ...

    def get_recent_log_events(self, function_name: str, lookback_seconds: int) -> list[str]:
        """Return recent CloudWatch log lines for the function, newest last."""
        ...

    def update_environment_variable(self, function_name: str, key: str, value: str) -> dict:
        """The ONLY write call this gateway exposes. Returns the raw AWS response."""
        ...


class Boto3LambdaGateway:
    """Real AWS-backed implementation. Requires `boto3` and valid AWS credentials."""

    def __init__(self, region: str):
        import boto3  # lazy import — keeps unit tests boto3-free

        self._lambda = boto3.client("lambda", region_name=region)
        self._logs = boto3.client("logs", region_name=region)
        self.region = region

    def get_function_configuration(self, function_name: str) -> dict:
        try:
            return self._lambda.get_function_configuration(FunctionName=function_name)
        except Exception as exc:  # noqa: BLE001 - intentionally broad, re-raised as our type
            raise AWSReadError(f"Failed to read configuration for {function_name}: {exc}") from exc

    def invoke(self, function_name: str, payload: dict) -> InvokeResult:
        import base64
        import json

        try:
            resp = self._lambda.invoke(
                FunctionName=function_name,
                InvocationType="RequestResponse",
                LogType="Tail",
                Payload=json.dumps(payload).encode("utf-8"),
            )
        except Exception as exc:  # noqa: BLE001
            raise AWSReadError(f"Failed to invoke {function_name}: {exc}") from exc

        raw_payload = resp["Payload"].read()
        try:
            parsed_payload = json.loads(raw_payload) if raw_payload else None
        except json.JSONDecodeError:
            parsed_payload = {"_raw": raw_payload.decode("utf-8", errors="replace")}

        log_tail = None
        if "LogResult" in resp:
            log_tail = base64.b64decode(resp["LogResult"]).decode("utf-8", errors="replace")

        function_error = resp.get("FunctionError")
        return InvokeResult(
            success=function_error is None,
            status_code=resp.get("StatusCode"),
            payload=parsed_payload,
            function_error=function_error,
            raw_log_tail=log_tail,
        )

    def get_recent_log_events(self, function_name: str, lookback_seconds: int) -> list[str]:
        import time

        log_group = f"/aws/lambda/{function_name}"
        start_time_ms = int((time.time() - lookback_seconds) * 1000)
        try:
            resp = self._logs.filter_log_events(
                logGroupName=log_group,
                startTime=start_time_ms,
            )
        except Exception as exc:  # noqa: BLE001
            raise AWSReadError(f"Failed to read logs for {log_group}: {exc}") from exc

        return [event["message"] for event in resp.get("events", [])]

    def update_environment_variable(self, function_name: str, key: str, value: str) -> dict:
        current = self.get_function_configuration(function_name)
        current_env = current.get("Environment", {}).get("Variables", {})
        new_env = dict(current_env)
        new_env[key] = value
        try:
            return self._lambda.update_function_configuration(
                FunctionName=function_name,
                Environment={"Variables": new_env},
            )
        except Exception as exc:  # noqa: BLE001
            raise AWSWriteError(
                f"Failed to update environment variable {key} on {function_name}: {exc}"
            ) from exc
