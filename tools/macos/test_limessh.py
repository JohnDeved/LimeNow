import runpy
import unittest
from pathlib import Path
from unittest.mock import patch


class SessionLookup(unittest.TestCase):
    def lookup(self, visibility, session):
        target = runpy.run_path(str(Path(__file__).with_name('limessh')))['ssh_target']
        results = iter(['octocat', visibility, session])
        with patch.dict(target.__globals__, gh=lambda *args: next(results)):
            return target()

    def test_scopes_host_key_to_session(self):
        ssh = self.lookup('PRIVATE', 'someSession123')
        self.assertIn('HostKeyAlias=limessh-someSession123', ssh)
        self.assertEqual(ssh[-1], 'someSession123@uptermd.upterm.dev')

    def test_refuses_public_repository(self):
        with self.assertRaises(ValueError):
            self.lookup('PUBLIC', 'someSession123')

    def test_refuses_commands_and_overrides(self):
        for value in ('-oSomething', 'session@other-host', 'abc\nextra', ''):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.lookup('PRIVATE', value)


if __name__ == '__main__':
    unittest.main()
