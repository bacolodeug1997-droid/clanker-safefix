"""
Clanker integration boundary.

Per the build rules: do not invent Clanker SDKs, APIs, or CLI commands.
Everything Clanker-specific is isolated behind `ClankerAdapter` so the rest
of SafeFix never depends on an unverified capability directly.

CONFIRMED (from docs.clankercloud.ai as of this build):
  - Clanker Cloud exposes an MCP endpoint that external agents can connect
    to, read live infrastructure state, and propose changes for human
    review before execution.
  - Clanker has a "maker" pipeline that generates reviewable, versioned
    JSON execution plans, applied via a separate apply step.
  - Clanker supports external agent delegation via `--agent` on `ask`/`talk`.

[VERIFY CLANKER CAPABILITY] — NOT confirmed, and therefore NOT implemented
here:
  - Whether Clanker's maker pipeline supports a Lambda
    "update environment variable" action type today.
  - Whether Clanker's own apply step already provides the credential-owning
    "runner" boundary this codebase implements in `runner.py`, or whether
    that boundary must be built independently (this codebase assumes the
    latter, since it could not be confirmed).
  - Exact MCP tool names/schemas for Lambda config/log reads.
  - Any Clanker-native human-approval UI mechanism (this codebase uses a
    simple local CLI prompt instead — see approval.py).

Because none of the above could be verified against official documentation
at build time, `LocalDeterministicAdapter` below is the adapter actually
wired into the MVP. It performs investigation, diagnosis, and plan
generation using this codebase's own deterministic logic
(evidence.py / diagnosis.py / plan.py) — NOT via any Clanker API — so the
MVP is fully functional today without depending on an unverified capability.
`ClankerMCPAdapter` is left as a documented, unimplemented stub: wiring it
up is future work that requires confirming the items above first.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from .aws_client import LambdaGateway
from .diagnosis import Diagnosis, diagnose
from .evidence import Evidence, investigate
from .plan import RemediationPlan, generate_plan


class ClankerAdapter(ABC):
    """Interface every SafeFix orchestration step calls through."""

    @abstractmethod
    def investigate(
        self, gateway: LambdaGateway, function_name: str, region: str, log_lookback_seconds: int
    ) -> Evidence:
        ...

    @abstractmethod
    def diagnose(
        self, evidence: Evidence, required_env_key: str, known_correct_value: str
    ) -> Diagnosis:
        ...

    @abstractmethod
    def generate_plan(
        self,
        evidence: Evidence,
        diagnosis: Diagnosis,
        required_env_key: str,
        known_correct_value: str,
    ) -> RemediationPlan:
        ...


class LocalDeterministicAdapter(ClankerAdapter):
    """
    The default, Clanker-independent adapter actually used by the MVP.

    Every method here delegates to this codebase's own deterministic,
    evidence-grounded logic. No Clanker API is called. This keeps SafeFix
    fully working regardless of the [VERIFY CLANKER CAPABILITY] items above.
    """

    def investigate(
        self, gateway: LambdaGateway, function_name: str, region: str, log_lookback_seconds: int
    ) -> Evidence:
        return investigate(gateway, function_name, region, log_lookback_seconds)

    def diagnose(
        self, evidence: Evidence, required_env_key: str, known_correct_value: str
    ) -> Diagnosis:
        return diagnose(evidence, required_env_key, known_correct_value)

    def generate_plan(
        self,
        evidence: Evidence,
        diagnosis: Diagnosis,
        required_env_key: str,
        known_correct_value: str,
    ) -> RemediationPlan:
        return generate_plan(evidence, diagnosis, required_env_key, known_correct_value)


class ClankerMCPAdapter(ClankerAdapter):
    """
    [VERIFY CLANKER CAPABILITY] — NOT implemented.

    Intentionally left unimplemented rather than guessing at MCP tool names,
    request/response shapes, or a maker-pipeline action type for Lambda
    environment-variable updates. Wire this up once those specifics are
    confirmed against official Clanker documentation; until then,
    `LocalDeterministicAdapter` is what SafeFix actually runs on.
    """

    def investigate(self, *args, **kwargs) -> Evidence:  # noqa: D102
        raise NotImplementedError(
            "[VERIFY CLANKER CAPABILITY] ClankerMCPAdapter.investigate is not implemented — "
            "exact MCP tool names for Lambda config/log reads are unconfirmed."
        )

    def diagnose(self, *args, **kwargs) -> Diagnosis:  # noqa: D102
        raise NotImplementedError(
            "[VERIFY CLANKER CAPABILITY] ClankerMCPAdapter.diagnose is not implemented."
        )

    def generate_plan(self, *args, **kwargs) -> RemediationPlan:  # noqa: D102
        raise NotImplementedError(
            "[VERIFY CLANKER CAPABILITY] ClankerMCPAdapter.generate_plan is not implemented — "
            "Clanker maker-pipeline support for a Lambda env-var action type is unconfirmed."
        )
