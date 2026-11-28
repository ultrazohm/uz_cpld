"""Validate frontend assets and demo worker in the installed distribution."""
import json
from pathlib import Path
import subprocess


def verify(info, env, workspace):
    assert info['host_protocol'] == info['worker_protocol'] == 1
    assets = Path(info['asset_root'])
    for name in (info['entry'], 'app.js', 'style.css'):
        assert (assets / name).is_file(), f'Missing web asset: {name}'
    assert '__SCRIPT__' in (assets / info['entry']).read_text(encoding='utf-8')
    request = {'version': 1, 'id': 'distribution-web-smoke',
               'request': {'action': 'scan', 'workspace': str(workspace)}}
    result = subprocess.run(info['demo_worker_command'], cwd=info['command_cwd'], env=env,
                            input=json.dumps(request), capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    messages = [json.loads(line) for line in result.stdout.splitlines()]
    assert messages[-1]['ok'] and messages[-1]['id'] == request['id'], messages
    assert not workspace.exists(), 'Demo changed the workspace'
