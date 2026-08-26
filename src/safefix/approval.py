"""
Human approval / rejection.

[VERIFY CLANKER CAPABILITY]: if the Clanker Marketplace platform requires
its own approval UI/mechanism for published agents, that requirement is
unconfirmed and not implemented here. This module implements a simple
local/demo approval mechanism, which the build rules explicitly say is
acceptable "unless the actual Clanker Marketplace platform requires a
specific mechanism."

The approval decision is a distinct object from the plan itself — the
runner requires both, and checks that the decision's incident_id matches
the plan's incident_id, so a decision cannot be silently reused across
plans (see runner.py).
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

from .plan import RemediationPlan


@dataclass
class ApprovalDecision:
    incident_id: str
    approved: bool
    decided_at: float
    token: str  # unique per decision — the runner checks this, not just a bool

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "approved": self.approved,
            "decided_at": self.decided_at,
            "token": self.token,
        }


def request_approval_cli(plan: RemediationPlan) -> ApprovalDecision:
    """
    Present the plan to the human and block for an explicit approve/reject.

    Deliberately requires typing the exact word APPROVE (not just 'y') to
    reduce accidental approval, since this is the one gate the entire
    safety model depends on.
    """
    print("\n" + "=" * 60)
    print("⏸  WAITING FOR APPROVAL")
    print("=" * 60)
    print(plan.human_summary())
    print("=" * 60)
    response = input("Type APPROVE to apply this plan, or anything else to REJECT: ").strip()

    approved = response == "APPROVE"
    return ApprovalDecision(
        incident_id=plan.incident_id,
        approved=approved,
        decided_at=time.time(),
        token=uuid.uuid4().hex,
    )
