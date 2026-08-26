import unittest

from safefix.diagnosis import diagnose
from safefix.evidence import Evidence
from safefix.plan import PlanAction, PlanValidationError, RemediationPlan, generate_plan, validate_plan


def _conclusive_evidence() -> Evidence:
    return Evidence(
        function_name="safefix-demo",
        region="us-east-1",
        collected_at=0.0,
        config_env_vars={},
        invoke_success=False,
        invoke_payload={"errorMessage": "'SAFEFIX_EXPECTED'"},
        invoke_function_error="Unhandled",
        log_lines=["KeyError: 'SAFEFIX_EXPECTED'"],
    )


class TestPlanGeneration(unittest.TestCase):
    def test_generate_plan_succeeds_from_conclusive_diagnosis(self):
        evidence = _conclusive_evidence()
        diagnosis = diagnose(evidence, "SAFEFIX_EXPECTED", "healthy-value")
        plan = generate_plan(evidence, diagnosis, "SAFEFIX_EXPECTED", "healthy-value")
        self.assertEqual(len(plan.actions), 1)
        self.assertEqual(plan.actions[0].action, "update_environment_variable")
        self.assertEqual(plan.actions[0].parameters, {"key": "SAFEFIX_EXPECTED", "value": "healthy-value"})

    def test_generate_plan_refuses_on_inconclusive_diagnosis(self):
        evidence = Evidence(
            function_name="safefix-demo",
            region="us-east-1",
            collected_at=0.0,
            config_env_vars={"SAFEFIX_EXPECTED": "healthy-value"},
            invoke_success=True,
            invoke_payload={"ok": True},
            invoke_function_error=None,
            log_lines=[],
        )
        diagnosis = diagnose(evidence, "SAFEFIX_EXPECTED", "healthy-value")
        with self.assertRaises(PlanValidationError):
            generate_plan(evidence, diagnosis, "SAFEFIX_EXPECTED", "healthy-value")


class TestPlanValidation(unittest.TestCase):
    def _valid_plan(self) -> RemediationPlan:
        return RemediationPlan(
            incident_id="safefix-test",
            target_type="lambda",
            function_name="safefix-demo",
            region="us-east-1",
            diagnosis_summary="test",
            evidence_refs=["test evidence"],
            actions=[PlanAction("update_environment_variable", {"key": "K", "value": "V"}, "reason")],
            risk="low",
            rollback="n/a",
            verification=["invoke"],
        )

    def test_valid_plan_passes(self):
        validate_plan(self._valid_plan())  # should not raise

    def test_disallowed_action_is_rejected(self):
        plan = self._valid_plan()
        plan.actions = [PlanAction("delete_function", {}, "malicious or buggy")]
        with self.assertRaises(PlanValidationError):
            validate_plan(plan)

    def test_shell_style_action_is_rejected(self):
        plan = self._valid_plan()
        plan.actions = [PlanAction("run_shell_command", {"cmd": "rm -rf /"}, "nope")]
        with self.assertRaises(PlanValidationError):
            validate_plan(plan)

    def test_multiple_actions_rejected_in_mvp(self):
        plan = self._valid_plan()
        plan.actions = plan.actions * 2
        with self.assertRaises(PlanValidationError):
            validate_plan(plan)

    def test_missing_parameters_rejected(self):
        plan = self._valid_plan()
        plan.actions = [PlanAction("update_environment_variable", {"key": "K"}, "missing value")]
        with self.assertRaises(PlanValidationError):
            validate_plan(plan)

    def test_wrong_target_type_rejected(self):
        plan = self._valid_plan()
        plan.target_type = "ec2_instance"
        with self.assertRaises(PlanValidationError):
            validate_plan(plan)


if __name__ == "__main__":
    unittest.main()
