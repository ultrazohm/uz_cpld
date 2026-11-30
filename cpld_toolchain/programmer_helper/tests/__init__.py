"""Programmer helper tests.

Programming and identify paths take the per-user hardware lock. Keep it out of
the real user directory (CI homes may be read-only) unless a test overrides it.
"""
import atexit
import os
import shutil
import tempfile

if 'UZ_CPLD_DATA_DIR' not in os.environ:
    _data = tempfile.mkdtemp(prefix='uz-cpld-test-data-')
    atexit.register(shutil.rmtree, _data, True)
    os.environ['UZ_CPLD_DATA_DIR'] = _data
