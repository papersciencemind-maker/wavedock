"""Regression test for the 1.0 crash: thousands of windows opening and closing quickly
must not kill the dock (it used to segfault when it released a closed window)."""
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = dict(os.environ, WAVEDOCK_CONFIG_DIR=tempfile.mkdtemp(), XDG_CACHE_HOME=tempfile.mkdtemp(), WAVEDOCK_NO_SUPERVISOR='1')
dock = subprocess.Popen([sys.executable, os.path.join(ROOT, 'wavedock.py')], env=env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
time.sleep(2.5)
spawner = r'''
import gi, random, sys
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
random.seed(7); wins = []; n = [0]
def step():
    if n[0] >= 1500:
        Gtk.main_quit(); return False
    n[0] += 1
    if wins and random.random() < 0.55:
        wins.pop(random.randrange(len(wins))).destroy()
    else:
        GLib.set_prgname("stress%d" % random.randint(0, 3))
        w = Gtk.Window(title="w%d" % n[0]); w.set_default_size(120, 80); w.show_all(); wins.append(w)
        if random.random() < 0.3: w.iconify()
    return True
GLib.timeout_add(20, step); Gtk.main()
'''
subprocess.run([sys.executable, '-c', spawner], stderr=subprocess.DEVNULL, timeout=150)
time.sleep(1)
alive = dock.poll() is None
dock.terminate()
_, err = dock.communicate(timeout=10)
warnings = err.count('hash_table != NULL')
ok = alive and warnings == 0
print(f"{'PASS' if alive else 'FAIL'}  [stress] dock survives 1500 rapid window opens/closes"
      + ('' if alive else f'  (exit code {dock.returncode})'))
print(f"{'PASS' if warnings == 0 else 'FAIL'}  [stress] no freed-window warnings ({warnings})")
sys.exit(0 if ok else 1)
