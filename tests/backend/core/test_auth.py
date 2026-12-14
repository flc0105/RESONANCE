import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path
from backend.security.auth import AuthStore, verify_password


class AuthStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output = io.StringIO()
        with contextlib.redirect_stdout(self.output):
            self.auth = AuthStore(self.tmp.name)
        self.initial = re.search(r'Initial password: (\S+)', self.output.getvalue())[1]

    def test_initial_password_and_persistence(self):
        state = self.auth.state()
        self.assertTrue(state['must_change'])
        self.assertTrue(verify_password(self.initial, state['password_hash']))
        self.assertFalse(verify_password('wrong', state['password_hash']))
        self.assertNotIn(self.initial.encode(), self.auth.path.read_bytes())
        self.assertEqual(self.auth.path.stat().st_mode & 0o777, 0o600)
        restarted = io.StringIO()
        with contextlib.redirect_stdout(restarted):
            auth = AuthStore(self.tmp.name)
        self.assertEqual(restarted.getvalue(), '')
        self.assertEqual(auth.state(), state)

    def test_change_and_revision(self):
        before = self.auth.state()
        for current, new in [('wrong','newpassword-123'), (self.initial,'short'), (self.initial,self.initial)]:
            with self.assertRaises(ValueError):
                self.auth.change(current, new)
        self.assertEqual(self.auth.state(), before)
        revision = self.auth.change(self.initial, '新的密码-strong-123')
        after = self.auth.state()
        self.assertEqual(after['revision'], revision)
        self.assertNotEqual(revision, before['revision'])
        self.assertFalse(after['must_change'])
        self.assertTrue(verify_password('新的密码-strong-123', after['password_hash']))
        self.assertFalse(verify_password(self.initial, after['password_hash']))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(AuthStore(self.tmp.name).state(), after)

    def test_password_minimum_eight(self):
        with self.assertRaises(ValueError):
            self.auth.change(self.initial, '1234567')
        self.auth.change(self.initial, '12345678')
        self.assertTrue(verify_password('12345678', self.auth.state()['password_hash']))

    def test_invalid_passwords(self):
        digest = self.auth.state()['password_hash']
        for invalid in [None, 4, {}, 'a'*1025, '\ud800']:
            self.assertFalse(verify_password(invalid, digest))


if __name__ == '__main__':
    unittest.main()
