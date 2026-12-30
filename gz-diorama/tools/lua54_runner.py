#!/usr/bin/env python3
"""Portable Lua 5.4 script runner using system liblua5.4.so.0 via ctypes.

Allows executing Lua 5.4 scripts on hosts where the shared library
`liblua5.4.so.0` is installed even if the `lua5.4` CLI binary is absent.
Falls back to an available `lua5.4` executable if shared library loading fails.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import shutil
import subprocess
import sys


def _load_liblua() -> ctypes.CDLL | None:
    candidates = [
        "liblua5.4.so.0",
        "liblua5.4.so",
        "liblua-5.4.so",
        ctypes.util.find_library("lua5.4"),
    ]
    for name in candidates:
        if not name:
            continue
        try:
            return ctypes.CDLL(name)
        except OSError:
            continue
    return None


def run_lua_script(script_path: str, script_args: list[str]) -> int:
    lib = _load_liblua()
    if lib is None:
        exe = shutil.which("lua5.4") or shutil.which("lua")
        if not exe:
            sys.stderr.write(
                "Error: neither liblua5.4.so.0 nor a lua5.4 executable was found.\n"
            )
            return 127
        return subprocess.call([exe, script_path, *script_args])

    lib.luaL_newstate.restype = ctypes.c_void_p
    lib.luaL_openlibs.argtypes = [ctypes.c_void_p]
    lib.lua_createtable.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    lib.lua_pushstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.lua_rawseti.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_longlong]
    lib.lua_setglobal.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.luaL_loadfilex.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
    lib.luaL_loadfilex.restype = ctypes.c_int
    lib.lua_pcallk.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_longlong,
        ctypes.c_void_p,
    ]
    lib.lua_pcallk.restype = ctypes.c_int
    lib.lua_tolstring.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    lib.lua_tolstring.restype = ctypes.c_char_p
    lib.lua_close.argtypes = [ctypes.c_void_p]

    L = lib.luaL_newstate()
    if not L:
        sys.stderr.write("Error: luaL_newstate() failed.\n")
        return 1

    try:
        lib.luaL_openlibs(L)

        # Standard Lua `arg` global table: arg[0]=script, arg[1..N]=args
        lib.lua_createtable(L, len(script_args), 1)
        lib.lua_pushstring(L, script_path.encode("utf-8"))
        lib.lua_rawseti(L, -2, 0)
        for idx, value in enumerate(script_args, start=1):
            lib.lua_pushstring(L, value.encode("utf-8"))
            lib.lua_rawseti(L, -2, idx)
        lib.lua_setglobal(L, b"arg")

        rc = lib.luaL_loadfilex(L, script_path.encode("utf-8"), None)
        if rc == 0:
            # LUA_MULTRET == -1
            rc = lib.lua_pcallk(L, 0, -1, 0, 0, None)
        if rc != 0:
            err = lib.lua_tolstring(L, -1, None)
            msg = err.decode("utf-8", errors="replace") if err else f"Lua error (code {rc})"
            sys.stderr.write(msg + "\n")
            return 1
        return 0
    finally:
        lib.lua_close(L)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        sys.stderr.write(f"Usage: {os.path.basename(argv[0])} <script.lua> [args...]\n")
        return 2
    return run_lua_script(argv[1], argv[2:])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
