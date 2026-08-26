import os
import shutil
import tempfile
import unittest

from safefix.approval import ApprovalDecision
from safefix.event_log import EventStore, IncidentRecord
from safefix.plan import PlanAction, RemediationPlan
from safefix.runner import Runner, RunnerRefusal

from .fakes import FakeGateway


def _plan(incident_id="safefix-test", function_name="safefix-demo", action=None) -> RemediationPlan:
    return RemediationPlan(
        incident_id=incident_id,
        target_type="lambda",
        function_name=function_name,
        region="us-east-1",
        diagnosis_summary="test",
        evidence_refs=["ref"],
        actions=[action or PlanAction("update_environment_variable", {"key": "SAFEFIX_EXPECTED", "value": "healthy-value"}, "restore")],
        risk="low",
        rollback="n/a",
        verification=["invoke"],
    )


class TestRunnerSafety(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.store = EventStore(state_dir=self.tmp_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _approved(self, incident_id="safefix-test"):
        return ApprovalDecision(incident_id=incident_id, approved=True, decided_at=0.0, token="tok")

    # --- Test 6/7: reject vs approve paths -----------------------------
    def test_rejected_decision_never_calls_gateway_write(self):
        gateway = FakeGateway()
        runner = Runner(gateway, self.store)
        decision = ApprovalDecision(incident_id="safefix-test", approved=False, decided_at=0.0, token="tok")
        with self.assertRaises(RunnerRefusal):
            runner.execute(_plan(), decision)
        self.assertEqual(gateway.write_calls, [])

    def test_approved_decision_executes_exactly_one_write(self):
        gateway = FakeGateway()
        runner = Runner(gateway, self.store)
        result = runner.execute(_plan(), self._approved())
        self.assertEqual(result.status, "applied")
        self.assertEqual(len(gateway.write_calls), 1)
        self.assertEqual(gateway.write_calls[0], ("safefix-demo", "SAFEFIX_EXPECTED", "healthy-value"))

    # --- Test 11: unauthorized/disallowed action ------------------------
    def test_disallowed_action_never_reaches_gateway(self):
        gateway = FakeGateway()
        runner = Runner(gateway, self.store)
        bad_plan = _plan(action=PlanAction("delete_function", {}, "should never run"))
        with self.assertRaises(RunnerRefusal):
            runner.execute(bad_plan, self._approved())
        self.assertEqual(gateway.write_calls, [])

    # --- Test 12: invalid / nonexistent resource -------------------------
    def test_nonexistent_function_is_refused(self):
        gateway = FakeGateway(function_name="safefix-demo")
        runner = Runner(gateway, self.store)
        bad_plan = _plan(function_name="does-not-exist")
        with self.assertRaises(RunnerRefusal):
            runner.execute(bad_plan, self._approved(incident_id=bad_plan.incident_id))
        self.assertEqual(gateway.write_calls, [])

    # --- Test 13: hallucinated resource ID protection ---------------------
    def test_live_lookup_mismatch_is_refused_even_if_plan_claims_match(self):
        gateway = FakeGateway(function_name="safefix-demo")

        # Simulate a plan that claims a target the live lookup won't actually confirm
        # by pointing the gateway's "real" function at a different name than the plan.
        class MismatchGateway(FakeGateway):
            def get_function_configuration(self, function_name):
                # Always returns a *different* FunctionName than requested,
                # simulating a hallucinated/incorrect resource reference.
                return {"FunctionName": "some-other-function", "Environment": {"Variables": {}}}

        mismatch_gateway = MismatchGateway(function_name="safefix-demo")
        runner = Runner(mismatch_gateway, self.store)
        with self.assertRaises(RunnerRefusal):
            runner.execute(_plan(), self._approved())
        self.assertEqual(mismatch_gateway.write_calls, [])

    # --- Approval/plan incident_id mismatch -------------------------------
    def test_approval_incident_id_must_match_plan(self):
        gateway = FakeGateway()
        runner = Runner(gateway, self.store)
        mismatched_decision = ApprovalDecision(
            incident_id="different-incident", approved=True, decided_at=0.0, token="tok"
        )
        with self.assertRaises(RunnerRefusal):
            runner.execute(_plan(incident_id="safefix-test"), mismatched_decision)
        self.assertEqual(gateway.write_calls, [])

    # --- Replay protection -------------------------------------------------
    def test_replay_of_already_applied_incident_is_refused(self):
        gateway = FakeGateway()
        runner = Runner(gateway, self.store)
        plan = _plan(incident_id="safefix-replay-test")
        decision = self._approved(incident_id="safefix-replay-test")

        # First execution succeeds and is recorded as applied.
        result = runner.execute(plan, decision)
        self.assertEqual(result.status, "applied")
        record = IncidentRecord(
            incident_id=plan.incident_id,
            evidence={},
            diagnosis={},
            plan=plan.to_dict(),
            run_result=result.to_dict(),
        )
        self.store.save(record)

        # Second attempt with the same incident_id must be refused.
        with self.assertRaises(RunnerRefusal):
            runner.execute(plan, decision)
        # Only the first execution's write call should be present.
        self.assertEqual(len(gateway.write_calls), 1)


if __name__ == "__main__":
    unittest.main()
