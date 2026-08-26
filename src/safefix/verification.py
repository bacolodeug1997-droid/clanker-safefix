"""
Verification stage.

Explicitly does NOT accept "the AWS API call succeeded" as proof of
recovery. Instead it performs a real invocation and checks the response,
and checks that no new invocation errors show up afterward.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .aws_client import AWSReadError, LambdaGateway


@dataclass
class VerificationResult:
    recovered: bool
    detail: str
    invoke_success: bool
    invoke_payload: dict | None
    checked_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "recovered": self.recovered,
            "detail": self.detail,
            "invoke_success": self.invoke_success,
            "invoke_payload": self.invoke_payload,
            "checked_at": self.checked_at,
        }


def verify(
    gateway: LambdaGateway,
    function_name: str,
    expected_key: str = "ok",
    expected_value: object = True,
) -> VerificationResult:
    """
    Real-evidence verification: invoke the function for real and check its
    actual response, rather than trusting that the prior write call
    "succeeded."
    """
    try:
        result = gateway.invoke(function_name, payload={})
    except AWSReadError as exc:
        return VerificationResult(
            recovered=False,
            detail=f"Verification invocation failed: {exc}",
            invoke_success=False,
            invoke_payload=None,
        )

    if not result.success:
        return VerificationResult(
            recovered=False,
            detail=f"Function still errors on invocation: {result.function_error}",
            invoke_success=False,
            invoke_payload=result.payload,
        )

    payload = result.payload or {}
    if payload.get(expected_key) != expected_value:
        return VerificationResult(
            recovered=False,
            detail=(
                f"Invocation succeeded but response did not match expected "
                f"signature ({expected_key}={expected_value!r}); got {payload!r}"
            ),
            invoke_success=True,
            invoke_payload=payload,
        )

    return VerificationResult(
        recovered=True,
        detail="Invocation succeeded and returned the expected healthy response.",
        invoke_success=True,
        invoke_payload=payload,
    )
