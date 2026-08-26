"""
End-to-end smoke test of the orchestration logic in cli.py, but driven
directly against the fake gateway (bypassing SafeFixConfig.from_env() and
Boto3LambdaGateway) so it runs with no real AWS credentials, no boto3
install, and no network access — appropriate for CI.
"""

import shutil
import tempfile
import unittest
from unittest.mock import patch

from safefix.approval import ApprovalDecision
from safefix.clanker_adapter import LocalDeterministicAdapter
from safefix.event_log import EventStore, IncidentRecord
from safefix.postmortem import generate_postmortem
from safefix.runner import Runner
from safefix.verification import verify

from .fakes import FakeGateway


class TestFullFlow(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.store = EventStore(state_dir=self.tmp_dir)
        self.adapter = LocalDeterministicAdapter()

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _broken_gateway(self):
        return FakeGateway(
            env_vars={},  # SAFEFIX_EXPECTED missing
            invoke_success=False,
            invoke_payload={"errorMessage": "'SAFEFIX_EXPECTED'"},
            function_error="Unhandled",
            log_lines=["KeyError: 'SAFEFIX_EXPECTED'"],
        )

    def test_full_happy_path_reaches_resolved_postmortem(self):
        gateway = self._broken_gateway()

        evidence = self.adapter.investigate(gateway, "safefix-demo", "us-east-1", 300)
        diagnosis = self.adapter.diagnose(evidence, "SAFEFIX_EXPECTED", "healthy-value")
        self.assertTrue(diagnosis.conclusive)

        plan = self.adapter.generate_plan(evidence, diagnosis, "SAFEFIX_EXPECTED", "healthy-value")

        record = IncidentRecord(
            incident_id=plan.incident_id, evidence=evidence.to_dict(),
            diagnosis=diagnosis.to_dict(), plan=plan.to_dict(),
        )
        decision = ApprovalDecision(incident_id=plan.incident_id, approved=True, decided_at=0.0, token="t")
        record.approval = decision.to_dict()

        runner = Runner(gateway, self.store)
        run_result = runner.execute(plan, decision)
        self.assertEqual(run_result.status, "applied")
        record.run_result = run_result.to_dict()

        # After the fix, the fake gateway should now report the corrected env var
        # and a healthy invocation for verification.
        gateway.invoke_success = True
        gateway.invoke_payload = {"ok": True, "result": "healthy-value"}
        gateway.function_error = None

        verification = verify(gateway, "safefix-demo")
        self.assertTrue(verification.recovered)
        record.verification = verification.to_dict()

        postmortem = generate_postmortem(record)
        self.assertIn("RESOLVED", postmortem)
        self.assertIn(plan.incident_id, postmortem)

    def test_reject_path_makes_zero_write_calls(self):
        gateway = self._broken_gateway()
        evidence = self.adapter.investigate(gateway, "safefix-demo", "us-east-1", 300)
        diagnosis = self.adapter.diagnose(evidence, "SAFEFIX_EXPECTED", "healthy-value")
        plan = self.adapter.generate_plan(evidence, diagnosis, "SAFEFIX_EXPECTED", "healthy-value")

        with patch("builtins.input", return_value="nope, not today"):
            from safefix.approval import request_approval_cli
            decision = request_approval_cli(plan)

        self.assertFalse(decision.approved)
        self.assertEqual(gateway.write_calls, [])


if __name__ == "__main__":
    unittest.main()
