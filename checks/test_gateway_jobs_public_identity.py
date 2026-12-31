"""Public identity checks: public sessions must stay isolated from owner scope."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gateway import public_access

class PublicIdentityTest(unittest.TestCase):
    def test_public_session_has_no_owner_scope(self):
        session = public_access.issue_public_session("user-1")
        self.assertEqual(session.scope, "public")
        self.assertNotIn("owner", session.scope)

if __name__ == "__main__":
    unittest.main()
