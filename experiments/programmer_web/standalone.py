"""Checkout convenience wrapper; application implementation is packaged."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cpld_toolchain.programmer_web import main
from cpld_toolchain.programmer_web.server import Session, ThreadingHTTPServer, handler

if __name__ == '__main__':
    raise SystemExit(main())
