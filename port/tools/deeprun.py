#!/usr/bin/env python3
"""Run a Python tool with a deep recursion limit on a 512 MiB thread stack.

Generation from Valken's playthrough seeds recurses past Python's default
limit ("regen_project: maximum recursion depth exceeded", 2026-12-20), so
tools/regen.sh starts the engine's regen_project.py through this.
Usage: deeprun.py SCRIPT ARGS...
"""
import runpy
import sys
import threading

threading.stack_size(512 * 1024 * 1024)
sys.setrecursionlimit(200000)
script = sys.argv[1]
sys.argv = sys.argv[1:]
status = [0]


def main():
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as exc:
        status[0] = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)


thread = threading.Thread(target=main)
thread.start()
thread.join()
sys.exit(status[0])
