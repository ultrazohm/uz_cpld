"""Programmer locks shared with other UltraZohm hosts (VS Code extension).

Kept separate from locking.py: locking.py is a fingerprinted firmware build input
(buildsystem.workflow.hashes), so changing it invalidates reviewed build waivers.
"""
from contextlib import contextmanager
from functools import wraps
import os
from pathlib import Path
import sys

from .locking import _windows_lock

# Bound at import: OS lock primitives must follow the real host even when
# tests patch sys.platform to exercise other code paths.
_WINDOWS = sys.platform == 'win32'

HARDWARE_LOCK = 'uz-hardware.lock'
SESSION_LOCK = '.programmer-session.lock'
_hardware_depth = 0


def lock_directory():
    """Per-user lock directory shared by every host of this user.

    Never derived from TMP/TEMP: hosts such as the VS Code extension redirect
    temporary directories, which would silently split cross-process locks.
    The VS Code extension computes the same path (hardware-lock.py); change both together.
    """
    from cpld_toolchain import settings
    path = settings.user_directory('data') / 'locks'
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def exclusive_lock(path: Path):
    """Non-blocking exclusive lock on byte 0; BlockingIOError if held elsewhere."""
    if path.is_symlink():
        raise OSError(f'Lock file must not be a symlink: {path}')
    fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        if _WINDOWS:
            with _windows_lock(fd, True, False):
                yield
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


@contextmanager
def hardware_lock():
    """Exclusive UltraZohm JTAG/USB ownership for one complete operation.

    Shared by file name with other UltraZohm tools (VS Code Flash/Debug).
    Reentrant within this process so nested operations do not conflict.
    """
    global _hardware_depth
    if _hardware_depth:
        _hardware_depth += 1
        try:
            yield
        finally:
            _hardware_depth -= 1
        return
    from .buildsystem.model import BuildError
    lock = exclusive_lock(lock_directory() / HARDWARE_LOCK)
    try:
        lock.__enter__()
    except BlockingIOError as exc:
        raise BuildError('UltraZohm hardware is in use by another operation (CPLD programmer or '
                         'VS Code Flash/Debug). Finish it, then retry.') from exc
    _hardware_depth = 1
    try:
        yield
    finally:
        _hardware_depth = 0
        lock.__exit__(None, None, None)


def hardware_operation(function):
    """Hold hardware_lock() for the complete call."""
    @wraps(function)
    def wrapper(*args, **kwargs):
        with hardware_lock():
            return function(*args, **kwargs)
    return wrapper


@contextmanager
def session_lock(workspace: Path):
    """One interactive programmer (Tk, browser or VS Code tab) per workspace."""
    from .buildsystem.model import BuildError
    workspace = Path(workspace).expanduser().resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    lock = exclusive_lock(workspace / SESSION_LOCK)
    try:
        lock.__enter__()
    except BlockingIOError as exc:
        raise BuildError('The CPLD programmer is already open for this workspace '
                         '(VS Code tab or standalone app). Close it first.') from exc
    try:
        yield
    finally:
        lock.__exit__(None, None, None)
