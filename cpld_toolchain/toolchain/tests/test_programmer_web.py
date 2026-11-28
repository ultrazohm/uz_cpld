"""Distribution-facing discovery must work without a checkout or GUI runtime."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cpld_toolchain import settings, standalone
from cpld_toolchain.programmer_web import describe
from distribution import wheels


class WebPackageTests(unittest.TestCase):
    def test_discovery_has_no_workspace_side_effects(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, UZ_CPLD_DATA_DIR=tmp):
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream):
                self.assertEqual(standalone.main(['programmer_web', '--describe']), 0)
            info = json.loads(stream.getvalue())
            self.assertEqual(info['host_protocol'], 1)
            self.assertEqual(Path(info['workspace']), (settings.user_directory('data') / 'workspace').resolve())
            self.assertEqual(list(Path(tmp).iterdir()), [])
            for name in (info['entry'], 'app.js', 'style.css'):
                self.assertTrue((Path(info['asset_root']) / name).is_file())

    def test_staged_package_works_outside_checkout(self):
        with tempfile.TemporaryDirectory(prefix='web package ') as tmp:
            stage = Path(tmp).resolve() / 'installed'; stage.mkdir()
            wheels.stage_user(stage, '0.0.0.dev1', 'test')
            env = dict(os.environ, PYTHONPATH=str(stage), UZ_CPLD_DATA_DIR=str(Path(tmp) / 'data'))
            result = subprocess.run([sys.executable, '-m', 'cpld_toolchain.user', 'programmer_web', '--describe'],
                                    cwd=tmp, env=env, capture_output=True, text=True, check=True)
            info = json.loads(result.stdout)
            self.assertEqual(info['application_version'], '0.0.0.dev1')
            self.assertTrue(Path(info['asset_root']).is_relative_to(stage))
            for name in ('index.html', 'app.js', 'style.css'):
                self.assertTrue((Path(info['asset_root']) / name).is_file())
            for key, request in [('demo_worker_command', {'action': 'scan'}),
                                 ('worker_command', {'action': 'save', 'selection': {'release': 'original', 's3c': 'example'}})]:
                request['workspace'] = str(Path(tmp) / key)
                result = subprocess.run(info[key], input=json.dumps({'version': 1, 'id': key, 'request': request}),
                                        cwd=info['command_cwd'], env=env, capture_output=True, text=True, check=True)
                terminal = json.loads(result.stdout.splitlines()[-1])
                self.assertTrue(terminal['ok'], terminal)
                self.assertEqual(terminal['id'], key)
            self.assertFalse((Path(tmp) / 'demo_worker_command').exists())

    def test_frozen_descriptor_uses_cli_worker(self):
        with patch.object(sys, 'frozen', True, create=True):
            info = describe()
        self.assertEqual(info['worker_command'][-1], '--programmer-worker')
        self.assertEqual(info['demo_worker_command'][-1], '--programmer-demo-worker')
