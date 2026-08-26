import unittest

from safefix.verification import verify

from .fakes import FakeGateway


class TestVerification(unittest.TestCase):
    def test_recovered_when_invocation_matches_expected_response(self):
        gateway = FakeGateway(invoke_success=True, invoke_payload={"ok": True, "result": "healthy-value"})
        result = verify(gateway, "safefix-demo")
        self.assertTrue(result.recovered)

    def test_not_recovered_when_invocation_still_errors(self):
        gateway = FakeGateway(invoke_success=False, function_error="Unhandled", invoke_payload={"errorMessage": "still broken"})
        result = verify(gateway, "safefix-demo")
        self.assertFalse(result.recovered)

    def test_not_recovered_when_response_shape_unexpected_even_though_invoke_succeeded(self):
        # This is the "don't accept exit code 0 as proof" case: the invocation
        # itself didn't raise, but the actual response doesn't match what a
        # healthy function should return.
        gateway = FakeGateway(invoke_success=True, invoke_payload={"ok": False, "result": None})
        result = verify(gateway, "safefix-demo")
        self.assertFalse(result.recovered)

    def test_not_recovered_when_read_fails(self):
        gateway = FakeGateway(fail_reads=True)
        result = verify(gateway, "safefix-demo")
        self.assertFalse(result.recovered)


if __name__ == "__main__":
    unittest.main()
