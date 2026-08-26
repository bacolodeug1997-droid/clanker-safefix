"""
Hand-written fakes implementing safefix.aws_client.LambdaGateway's interface.

Using fakes instead of a mocking library keeps unit tests fast, explicit,
and free of any real-AWS or boto3 dependency — appropriate for testing
SafeFix's own logic (schema validation, whitelist enforcement, replay
protection, diagnosis reasoning) in isolation from AWS itself.
"""

from __future__ import annotations

from safefix.aws_client import AWSReadError, InvokeResult


class FakeGateway:
    def __init__(
        self,
        function_name: str = "safefix-demo",
        env_vars: dict | None = None,
        invoke_success: bool = True,
        invoke_payload: dict | None = None,
        function_error: str | None = None,
        log_lines: list[str] | None = None,
        fail_reads: bool = False,
    ):
        self.function_name = function_name
        self.env_vars = env_vars if env_vars is not None else {"SAFEFIX_EXPECTED": "healthy-value"}
        self.invoke_success = invoke_success
        self.invoke_payload = invoke_payload if invoke_payload is not None else {"ok": True, "result": "healthy-value"}
        self.function_error = function_error
        self.log_lines = log_lines if log_lines is not None else []
        self.fail_reads = fail_reads
        self.write_calls: list[tuple] = []

    def get_function_configuration(self, function_name: str) -> dict:
        if self.fail_reads:
            raise AWSReadError("simulated read failure")
        if function_name != self.function_name:
            raise AWSReadError(f"no such function: {function_name}")
        return {
            "FunctionName": self.function_name,
            "Environment": {"Variables": dict(self.env_vars)},
        }

    def invoke(self, function_name: str, payload: dict) -> InvokeResult:
        if self.fail_reads:
            raise AWSReadError("simulated read failure")
        return InvokeResult(
            success=self.invoke_success,
            status_code=200,
            payload=self.invoke_payload,
            function_error=self.function_error,
            raw_log_tail=None,
        )

    def get_recent_log_events(self, function_name: str, lookback_seconds: int) -> list[str]:
        if self.fail_reads:
            raise AWSReadError("simulated read failure")
        return list(self.log_lines)

    def update_environment_variable(self, function_name: str, key: str, value: str) -> dict:
        self.write_calls.append((function_name, key, value))
        self.env_vars[key] = value
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}
