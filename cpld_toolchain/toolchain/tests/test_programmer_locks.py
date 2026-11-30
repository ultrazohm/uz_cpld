"""Cross-process programmer locks shared with non-Python hosts such as VS Code."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cpld_toolchain.toolchain import hardware_locks as locking
from cpld_toolchain.toolchain.buildsystem.model import BuildError

ROOT = Path(__file__).resolve().parents[3]


class ProgrammerLockTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.env = dict(os.environ, UZ_CPLD_DATA_DIR=str(self.root / 'data'), PYTHONPATH=str(ROOT))
        patcher = patch.dict(os.environ, {'UZ_CPLD_DATA_DIR': str(self.root / 'data')})
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def stop(child):
        if child.poll() is None:
            child.kill()
        child.wait(10)
        for stream in (child.stdin, child.stdout):
            if stream and not stream.closed:
                stream.close()

    def hold(self, workspace, **env):
        child = subprocess.Popen([sys.executable, '-u', '-m', 'cpld_toolchain.programmer.hold', '--session', str(workspace)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                 env=dict(self.env, **env), cwd=ROOT)
        self.addCleanup(self.stop, child)
        return child, json.loads(child.stdout.readline())

    def test_lock_directory_ignores_redirected_temporary_directories(self):
        with patch.dict(os.environ, {'TMPDIR': str(self.root / 'a'), 'TEMP': str(self.root / 'b'), 'TMP': str(self.root / 'c')}):
            self.assertEqual(locking.lock_directory(), self.root / 'data' / 'locks')

    def test_hardware_lock_excludes_other_processes_and_is_reentrant(self):
        script = ('import sys\nfrom cpld_toolchain.toolchain.hardware_locks import hardware_lock\n'
                  'with hardware_lock():\n    print("held", flush=True)\n    sys.stdin.read()\n')
        child = subprocess.Popen([sys.executable, '-c', script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 text=True, env=self.env, cwd=ROOT)
        self.addCleanup(self.stop, child)
        self.assertEqual(child.stdout.readline().strip(), 'held')
        with self.assertRaisesRegex(BuildError, 'in use by another operation'):
            with locking.hardware_lock():
                pass
        child.stdin.close()
        self.assertEqual(child.wait(10), 0)
        with locking.hardware_lock():
            with locking.hardware_lock():
                pass
            self.assertEqual(locking._hardware_depth, 1)
        self.assertEqual(locking._hardware_depth, 0)

    def test_hold_reports_contention_and_releases_on_stdin_eof(self):
        workspace = self.root / 'workspace'
        first, message = self.hold(workspace)
        self.assertEqual(message, {'locked': True})
        second, message = self.hold(workspace)
        self.assertFalse(message['locked'])
        self.assertIn('already open', message['message'])
        self.assertEqual(second.wait(10), 3)
        with self.assertRaises(BuildError):
            with locking.session_lock(workspace):
                pass
        first.stdin.close()
        self.assertEqual(first.wait(10), 0)
        with locking.session_lock(workspace):
            pass

    def test_hold_lock_is_released_when_holder_is_killed(self):
        workspace = self.root / 'workspace'
        first, message = self.hold(workspace)
        self.assertTrue(message['locked'])
        first.kill()
        first.wait(10)
        with locking.session_lock(workspace):
            pass

    def test_describe_advertises_session_lock_command(self):
        from cpld_toolchain.programmer_web import describe
        command = describe()['session_lock_command']
        self.assertEqual(command, [sys.executable, '-u', '-m', 'cpld_toolchain.programmer.hold'])
        result = subprocess.run([*command, '--session', str(self.root / 'workspace')], input='', capture_output=True,
                                text=True, env=self.env, cwd=describe()['command_cwd'], timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {'locked': True})


if __name__ == '__main__':
    unittest.main()
