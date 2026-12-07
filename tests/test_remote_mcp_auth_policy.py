import unittest

from backend.core.remote_mcp_auth import web_auth_required


class RemoteMCPAuthPolicyTests(unittest.TestCase):
    def test_railway_always_requires_web_auth(self):
        for setting in (None, "", "false", "0", "no", "off"):
            with self.subTest(setting=setting):
                self.assertTrue(web_auth_required(setting, is_railway=True))

    def test_local_auth_is_opt_in(self):
        self.assertFalse(web_auth_required(None, is_railway=False))
        self.assertFalse(web_auth_required("false", is_railway=False))
        for setting in ("true", "1", "yes", "on", " TRUE "):
            with self.subTest(setting=setting):
                self.assertTrue(web_auth_required(setting, is_railway=False))


if __name__ == "__main__":
    unittest.main()
