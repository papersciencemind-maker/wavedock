#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Jim
"""WaveDock's crash-restart supervisor: runs the dock as a child process and brings it back if
it ever crashes. Kept in its own small file, with nothing but the Python standard library, so
this always-running helper needs only a few MB of memory.

Started by wavedock.py itself:  python3 supervisor.py /path/to/wavedock.py [--settings]
"""
import os
import signal
import subprocess
import sys
import time

LOG_DIR = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'wavedock')
LOG_FILE = os.path.join(LOG_DIR, 'wavedock.log')


def open_log():
    os.makedirs(LOG_DIR, exist_ok=True)
    try:
        if os.path.getsize(LOG_FILE) > 1_000_000:          # keep it small
            os.replace(LOG_FILE, LOG_FILE + '.old')
    except OSError:
        pass
    return open(LOG_FILE, 'a', buffering=1)


def supervise(dock, args):
    logf = open_log()
    env = dict(os.environ, WAVEDOCK_SUPERVISED=str(os.getpid()))   # the dock checks this is its parent
    crashes = []
    child = None

    def stop(sig, frame):
        if child and child.poll() is None:
            child.terminate()
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while True:
        child = subprocess.Popen([sys.executable, dock] + args, env=env)
        args = []                # after a crash, bring back just the dock
        rc = child.wait()
        if rc in (0, -signal.SIGTERM, -signal.SIGINT, -signal.SIGHUP, -signal.SIGKILL):
            return 0
        now = time.monotonic()
        crashes = [t for t in crashes if now - t < 120] + [now]
        logf.write(f'{time.strftime("%F %T")} dock exited with code {rc}; restarting\n')
        if len(crashes) >= 5:
            logf.write(f'{time.strftime("%F %T")} crashed 5 times in 2 minutes; giving up\n')
            return rc
        time.sleep(1)


if __name__ == '__main__':
    try:
        os.chdir(os.path.expanduser('~'))      # apps the dock starts open in this folder
    except OSError:
        pass
    sys.exit(supervise(os.path.abspath(sys.argv[1]), sys.argv[2:]))
