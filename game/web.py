"""Browser (pygbag / WebAssembly) support helpers.

Everything here is a no-op on desktop. In the browser there is no writable
home directory that survives a reload, no threads and no "quit", so the game
asks this module instead of assuming a desktop OS.
"""

from __future__ import annotations

import sys

IS_WEB = sys.platform == "emscripten"
STORAGE_PREFIX = "graph_clash."


def _local_storage():
    if not IS_WEB:
        return None
    try:
        return __import__("platform").window.localStorage  # pygbag exposes the JS window here
    except Exception:
        return None


def storage_get(key: str):
    ls = _local_storage()
    if ls is None:
        return None
    try:
        value = ls.getItem(STORAGE_PREFIX + key)
    except Exception:
        return None
    return None if value is None else str(value)


def storage_set(key: str, value: str) -> bool:
    ls = _local_storage()
    if ls is None:
        return False
    try:
        ls.setItem(STORAGE_PREFIX + key, value)
        return True
    except Exception:
        return False


def log(message: str) -> None:
    """Diagnostics for the browser console (print() goes to pygbag's hidden terminal). No-op on desktop."""
    if not IS_WEB:
        return
    try:
        __import__("platform").window.console.log(message)
    except Exception:
        print(message)
