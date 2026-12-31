import unittest

import auth


class AuthTests(unittest.TestCase):
    def test_demo_credentials(self):
        self.assertEqual(auth.authenticate("admin", "admin123").role, "admin")
        self.assertEqual(auth.authenticate("security", "security123").role, "security")
        self.assertIsNone(auth.authenticate("admin", "wrong"))

    def test_permissions(self):
        admin = auth.authenticate("admin", "admin123")
        security = auth.authenticate("security", "security123")
        auditor = auth.authenticate("auditor", "auditor123")
        self.assertTrue(auth.can(admin, "delete"))
        self.assertTrue(auth.can(security, "review"))
        self.assertFalse(auth.can(security, "delete"))
        self.assertFalse(auth.can(security, "audit"))
        self.assertTrue(auth.can(auditor, "audit"))
        self.assertFalse(auth.can(auditor, "recognize"))
        self.assertFalse(auth.can(auditor, "fairness"))


if __name__ == "__main__":
    unittest.main()
