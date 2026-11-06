"""Browser (pygbag / WebAssembly) support helpers.

Everything here is a no-op on desktop. In the browser there is no writable
home directory that survives a reload, no threads and no "quit", so the game
asks this module instead of assuming a desktop OS.
"""

from __future__ import annotations

import sys

IS_WEB = sys.platform == "emscripten"
STORAGE_PREFIX = "graph_clash."
_memory_store: dict = {}  # used when the browser blocks localStorage (private mode, strict privacy settings)
storage_failed = False


def _query_flag(name: str) -> bool:
    if not IS_WEB:
        return False
    try:
        search = str(__import__("platform").window.location.search)
    except Exception:
        return False
    return f"{name}=1" in search


DEBUG = _query_flag("debug")  # add ?debug=1 to the page URL for [perf]/[turn]/[shot] console diagnostics


def _local_storage():
    if not IS_WEB:
        return None
    try:
        return __import__("platform").window.localStorage  # pygbag exposes the JS window here
    except Exception:
        return None


def storage_get(key: str):
    if key in _memory_store:
        return _memory_store[key]
    ls = _local_storage()
    if ls is None:
        return None
    try:
        value = ls.getItem(STORAGE_PREFIX + key)
    except Exception:
        return None
    return None if value is None else str(value)


def storage_set(key: str, value: str) -> bool:
    """Persist ``value``; falls back to memory (kept for this page visit) if the browser refuses."""
    global storage_failed
    if not IS_WEB:
        return False
    ls = _local_storage()
    try:
        if ls is None:
            raise RuntimeError("localStorage unavailable")
        ls.setItem(STORAGE_PREFIX + key, value)
        _memory_store.pop(key, None)
        return True
    except Exception:
        _memory_store[key] = value
        if not storage_failed:
            storage_failed = True
            error("[storage] browser storage is unavailable - settings will last only until the page is closed")
        return False


def log(message: str) -> None:
    """Debug diagnostics for the browser console (only with ?debug=1). No-op on desktop."""
    if DEBUG:
        _console(message)


def error(message: str) -> None:
    """Always shown in the browser console (print() goes to pygbag's hidden terminal). No-op on desktop."""
    if IS_WEB:
        _console(message)


def _console(message: str) -> None:
    try:
        __import__("platform").window.console.log(message)
    except Exception:
        print(message)
