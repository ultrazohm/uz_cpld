"""Process locks on Linux and Windows; lock files are never deleted while in use."""
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import sys

# Bound at import: OS lock primitives must follow the real host even when
# tests patch sys.platform to exercise other code paths.
_WINDOWS = sys.platform == 'win32'


@contextmanager
def _windows_lock(fd, exclusive, blocking):
    import ctypes as C
    from ctypes import wintypes as W
    import msvcrt

    class Overlapped(C.Structure):
        _fields_ = [('Internal', C.c_size_t), ('InternalHigh', C.c_size_t),
                    ('Offset', W.DWORD), ('OffsetHigh', W.DWORD), ('hEvent', W.HANDLE)]

    kernel = C.WinDLL('kernel32', use_last_error=True)
    kernel.LockFileEx.argtypes = [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, W.DWORD, C.POINTER(Overlapped)]
    kernel.LockFileEx.restype = W.BOOL
    kernel.UnlockFileEx.argtypes = [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, C.POINTER(Overlapped)]
    kernel.UnlockFileEx.restype = W.BOOL
    handle, overlapped = msvcrt.get_osfhandle(fd), Overlapped()
    flags = (2 if exclusive else 0) | (0 if blocking else 1)
    if not kernel.LockFileEx(handle, flags, 0, 1, 0, C.byref(overlapped)):
        error = C.get_last_error()
        if error == 33:  # ERROR_LOCK_VIOLATION
            raise BlockingIOError(errno.EAGAIN, 'Lock is held by another operation')
        raise C.WinError(error)
    try:
        yield
    finally:
        if not kernel.UnlockFileEx(handle, 0, 1, 0, C.byref(overlapped)):
            raise C.WinError(C.get_last_error())


@contextmanager
def _lock(fd, exclusive, blocking):
    if _WINDOWS:
        with _windows_lock(fd, exclusive, blocking):
            yield
    else:
        import fcntl
        flags = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        fcntl.flock(fd, flags | (0 if blocking else fcntl.LOCK_NB))
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def file_lock(path: Path, *, exclusive=True, blocking=False):
    if path.is_symlink():
        raise OSError(f'Lock file must not be a symlink: {path}')
    fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        with _lock(fd, exclusive, blocking):
            yield
    finally:
        os.close(fd)


def lock_directory():
    """Per-user lock directory shared by every host of this user.

    Never derived from TMP/TEMP: hosts such as the VS Code extension redirect
    temporary directories, which would silently split cross-process locks.
    The VS Code extension computes the same path; change both together.
    """
    from cpld_toolchain import settings
    path = settings.user_directory('data') / 'locks'
    path.mkdir(parents=True, exist_ok=True)
    return path


HARDWARE_LOCK = 'uz-hardware.lock'
SESSION_LOCK = '.programmer-session.lock'
_hardware_depth = 0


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
    from cpld_toolchain.toolchain.buildsystem.model import BuildError
    lock = file_lock(lock_directory() / HARDWARE_LOCK)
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
    from functools import wraps

    @wraps(function)
    def wrapper(*args, **kwargs):
        with hardware_lock():
            return function(*args, **kwargs)
    return wrapper


@contextmanager
def session_lock(workspace: Path):
    """One interactive programmer (Tk, browser or VS Code tab) per workspace."""
    from cpld_toolchain.toolchain.buildsystem.model import BuildError
    workspace = Path(workspace).expanduser().resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    lock = file_lock(workspace / SESSION_LOCK)
    try:
        lock.__enter__()
    except BlockingIOError as exc:
        raise BuildError('The CPLD programmer is already open for this workspace '
                         '(VS Code tab or standalone app). Close it first.') from exc
    try:
        yield
    finally:
        lock.__exit__(None, None, None)


@contextmanager
def directory_lock(path: Path, *, exclusive=True, blocking=False):
    """Preserve POSIX directory locks; Windows uses a persistent file inside it."""
    if path.is_symlink():
        raise OSError(f'Lock directory must not be a symlink: {path}')
    if sys.platform == 'win32':
        with file_lock(path / '.cpld.lock', exclusive=exclusive, blocking=blocking):
            yield
    else:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            with _lock(fd, exclusive, blocking):
                yield
        finally:
            os.close(fd)
