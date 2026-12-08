import io
import runpy
import threading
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



class ChatStartup(unittest.TestCase):
    def setUp(self):
        self.client = runpy.run_path(str(Path(__file__).with_name('limessh')))

    def test_only_hides_expected_forwarding_refusals_while_loading(self):
        refused = b'channel 2: open failed: connect failed: dial tcp 127.0.0.1:18764: connectex: No connection could be made because the target machine actively refused it.\r\n'
        error = b'Permission denied (publickey).\n'
        lines = refused + error + b'Windows setup failed.\n'
        ready = threading.Event()
        for started in (False, True):
            with self.subTest(started=started):
                if started:
                    ready.set()
                out = io.BytesIO()
                self.client['forward_chat_errors'](io.BytesIO(lines), out, ready)
                self.assertEqual(out.getvalue(), lines if started else error + b'Windows setup failed.\n')

    def test_native_ui_has_separate_origin_from_cached_llama_ui(self):
        hosts = self.client['BROWSER_HOSTS']
        self.assertEqual(hosts['Glittering-Inferno-31B-Q8_0'], '127.0.0.1')
        self.assertEqual(hosts['Cyclone-Labs/Glittering-Inferno-31B'], 'localhost')


if __name__ == '__main__':
    unittest.main()
