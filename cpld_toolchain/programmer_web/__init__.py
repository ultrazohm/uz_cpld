"""Packaged programmer frontend and versioned host discovery."""
from pathlib import Path
import sys


def describe():
    from .. import __version__, settings
    # Resolve once and use this installation for every operation in the session.
    if getattr(sys, 'frozen', False):
        executable = str(Path(sys.executable).with_name('uz_cpld.exe' if sys.platform == 'win32' else 'uz_cpld'))
        application = [executable]
        worker = [executable, '--programmer-worker']
        demo_worker = [executable, '--programmer-demo-worker']
        hold = [executable, '--programmer-hold']
    else:
        application = [sys.executable, '-m', 'cpld_toolchain.user']
        worker = [sys.executable, '-u', '-m', 'cpld_toolchain.programmer', '--stdio']
        demo_worker = [sys.executable, '-u', '-m', 'cpld_toolchain.programmer_web', '--demo-worker']
        hold = [sys.executable, '-u', '-m', 'cpld_toolchain.programmer.hold']
    return dict(host_protocol=1, worker_protocol=1, application_version=__version__,
                asset_root=str(Path(__file__).resolve().parent / 'web'), entry='index.html',
                workspace=str((settings.user_directory('data') / 'workspace').resolve()),
                command_cwd=str(Path(__file__).resolve().parents[2]),
                application_command=application, worker_command=worker, demo_worker_command=demo_worker,
                # Optional in protocol 1: append ["--session", WORKSPACE]; see docs/programmer_web.rst.
                session_lock_command=hold)


def add_arguments(parser):
    parser.add_argument('--describe', action='store_true', help='Print JSON host metadata without starting a server')
    parser.add_argument('--demo', action='store_true', help='Simulate operations without hardware or workspace changes')
    parser.add_argument('--no-open', action='store_true', help='Print the URL without opening a browser')
    parser.add_argument('--desktop', action='store_true', help='Experimental optional pywebview window')
    parser.add_argument('--port', type=int, default=0)


def launch(args):
    import json
    if args.describe:
        print(json.dumps(describe()))
        return 0
    from .server import serve
    return serve(args)


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path)
    parser.add_argument('--demo-worker', action='store_true', help=argparse.SUPPRESS)
    add_arguments(parser)
    args = parser.parse_args(argv)
    if args.demo_worker:
        from .demo import operate
        from ..programmer.worker import serve
        return serve(operate)
    return launch(args)
