"""Hold the workspace session lock for a host that cannot take OS file locks.

The process prints one JSON line, ``{"locked": true}`` once the lock is held or
``{"locked": false, "message": ...}`` (exit 3) if another programmer owns it.
It then waits until stdin reaches EOF. The OS releases the lock whenever the
process ends, so a crashed host never leaves a stale lock behind.
"""
import argparse
import json
from pathlib import Path
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', type=Path, required=True, metavar='WORKSPACE')
    args = parser.parse_args(argv)
    from ..toolchain.buildsystem.model import BuildError
    from ..toolchain.hardware_locks import session_lock
    lock = session_lock(args.session)
    try:
        lock.__enter__()
    except (BuildError, OSError) as exc:
        print(json.dumps({'locked': False, 'message': str(exc)}), flush=True)
        return 3
    try:
        print(json.dumps({'locked': True}), flush=True)
        while sys.stdin.buffer.read(65536):
            pass
    finally:
        lock.__exit__(None, None, None)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
