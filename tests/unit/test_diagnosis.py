import unittest

from safefix.diagnosis import diagnose
from safefix.evidence import Evidence


class TestDiagnosis(unittest.TestCase):
    def test_conclusive_when_key_missing_and_error_references_it(self):
        evidence = Evidence(
            function_name="safefix-demo",
            region="us-east-1",
            collected_at=0.0,
            config_env_vars={},  # SAFEFIX_EXPECTED missing
            invoke_success=False,
            invoke_payload={"errorMessage": "'SAFEFIX_EXPECTED'", "errorType": "KeyError"},
            invoke_function_error="Unhandled",
            log_lines=["KeyError: 'SAFEFIX_EXPECTED'"],
        )
        result = diagnose(evidence, "SAFEFIX_EXPECTED", "healthy-value")
        self.assertTrue(result.conclusive)
        self.assertEqual(result.root_cause_key, "SAFEFIX_EXPECTED")
        self.assertTrue(len(result.evidence_refs) >= 2)

    def test_inconclusive_when_invocation_succeeds(self):
        evidence = Evidence(
            function_name="safefix-demo",
            region="us-east-1",
            collected_at=0.0,
            config_env_vars={},
            invoke_success=True,
            invoke_payload={"ok": True},
            invoke_function_error=None,
            log_lines=[],
        )
        result = diagnose(evidence, "SAFEFIX_EXPECTED", "healthy-value")
        self.assertFalse(result.conclusive)
        self.assertIsNone(result.root_cause_key)

    def test_inconclusive_when_key_present_but_invocation_fails_for_unrelated_reason(self):
        evidence = Evidence(
            function_name="safefix-demo",
            region="us-east-1",
            collected_at=0.0,
            config_env_vars={"SAFEFIX_EXPECTED": "healthy-value"},
            invoke_success=False,
            invoke_payload={"errorMessage": "some unrelated failure"},
            invoke_function_error="Unhandled",
            log_lines=["ZeroDivisionError: division by zero"],
        )
        result = diagnose(evidence, "SAFEFIX_EXPECTED", "healthy-value")
        # Key is present and correct, and the error text never mentions the key,
        # so SafeFix must refuse to blame SAFEFIX_EXPECTED.
        self.assertFalse(result.conclusive)

    def test_conclusive_when_value_present_but_wrong(self):
        evidence = Evidence(
            function_name="safefix-demo",
            region="us-east-1",
            collected_at=0.0,
            config_env_vars={"SAFEFIX_EXPECTED": "wrong-value"},
            invoke_success=False,
            invoke_payload={"errorMessage": "unexpected value for SAFEFIX_EXPECTED"},
            invoke_function_error="Unhandled",
            log_lines=["ValueError: unexpected value for SAFEFIX_EXPECTED"],
        )
        result = diagnose(evidence, "SAFEFIX_EXPECTED", "healthy-value")
        self.assertTrue(result.conclusive)


if __name__ == "__main__":
    unittest.main()
