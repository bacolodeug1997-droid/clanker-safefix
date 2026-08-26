"""
Clanker SafeFix — AI-Powered Lambda Incident Response Agent (MVP v0.1)

This package implements exactly one safe, human-gated remediation loop:

    INVESTIGATE -> DIAGNOSE -> PLAN -> HUMAN REVIEW -> APPLY -> VERIFY -> POSTMORTEM

Design rule enforced throughout this codebase: the reasoning layer (investigation,
diagnosis, plan generation) NEVER holds AWS write credentials and NEVER calls AWS
write APIs directly. Only `runner.Runner` holds write credentials, and it only
executes a single whitelisted action type after independent re-validation.

Anything that depends on an unverified Clanker Cloud capability is isolated behind
`clanker_adapter.ClankerAdapter` and clearly labeled. This package ships with a
working, Clanker-independent default (`LocalDeterministicAdapter`) so the MVP is
fully functional without depending on any unverified API.
"""

__version__ = "0.1.0"
