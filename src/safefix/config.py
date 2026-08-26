"""
Configuration for SafeFix.

Every value here is explicit, user-supplied configuration — none of it is
"discovered" or guessed by the agent. This matters for the no-hallucination
requirement: the agent is allowed to know what the *correct* value of
SAFEFIX_EXPECTED should be only because a human wrote it down here, not
because the model inferred it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True)
class SafeFixConfig:
    # AWS target — explicit configuration, not discovered.
    function_name: str
    region: str

    # The one environment variable this MVP's incident revolves around.
    required_env_key: str
    known_correct_value: str

    # How much recent log history (seconds) to pull during investigation/verification.
    log_lookback_seconds: int = 300

    # Where incident/audit records are persisted (for postmortems + replay protection).
    state_dir: str = ".safefix_state"

    @staticmethod
    def from_env() -> "SafeFixConfig":
        """
        Load configuration from environment variables (see .env.example).

        Deliberately fails loudly and specifically if something required is
        missing, rather than silently defaulting to a guessed value.
        """
        function_name = os.environ.get("SAFEFIX_FUNCTION_NAME")
        region = os.environ.get("SAFEFIX_AWS_REGION")
        required_env_key = os.environ.get("SAFEFIX_REQUIRED_ENV_KEY", "SAFEFIX_EXPECTED")
        known_correct_value = os.environ.get("SAFEFIX_KNOWN_CORRECT_VALUE")

        missing = [
            name
            for name, val in [
                ("SAFEFIX_FUNCTION_NAME", function_name),
                ("SAFEFIX_AWS_REGION", region),
                ("SAFEFIX_KNOWN_CORRECT_VALUE", known_correct_value),
            ]
            if not val
        ]
        if missing:
            raise ConfigError(
                "Missing required environment variables: "
                + ", ".join(missing)
                + ". Copy .env.example to .env and fill these in before running SafeFix."
            )

        return SafeFixConfig(
            function_name=function_name,
            region=region,
            required_env_key=required_env_key,
            known_correct_value=known_correct_value,
            log_lookback_seconds=int(os.environ.get("SAFEFIX_LOG_LOOKBACK_SECONDS", "300")),
            state_dir=os.environ.get("SAFEFIX_STATE_DIR", ".safefix_state"),
        )
