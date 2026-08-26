"""
Demo Lambda for Clanker SafeFix.

Healthy state: SAFEFIX_EXPECTED is set to its configured correct value.
Incident state: SAFEFIX_EXPECTED is missing (deleted by trigger_incident.sh).

The handler deliberately does NOT catch the KeyError — letting it propagate
produces a real Lambda invocation error (FunctionError="Unhandled") with a
genuine traceback in CloudWatch Logs, which is exactly the real evidence
SafeFix's investigation stage reads. Nothing about the failure is staged
or faked at the application layer.
"""

import os


def handler(event, context):
    value = os.environ["SAFEFIX_EXPECTED"]  # raises KeyError if missing — intentional
    return {"ok": True, "result": value}
