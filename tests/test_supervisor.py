"""The crash-restart supervisor: small (no GTK loaded), restarts the dock after a crash,
and takes the dock down with it when stopped."""
import os
import signal
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cache = tempfile.mkdtemp()
env = {k: v for k, v in os.environ.items() if k not in ('WAVEDOCK_SUPERVISED', 'WAVEDOCK_NO_SUPERVISOR')}
env.update(WAVEDOCK_CONFIG_DIR=tempfile.mkdtemp(), XDG_CACHE_HOME=cache)
results = []


def check(label, ok, detail=''):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  [supervisor] {label}" + (f'  ({detail})' if detail and not ok else ''))


def children(pid):
    try:
        return [int(c) for t in os.listdir(f'/proc/{pid}/task')
                for c in open(f'/proc/{pid}/task/{t}/children').read().split()]
    except OSError:
        return []


def rss_mb(pid):
    for line in open(f'/proc/{pid}/status'):
        if line.startswith('VmRSS'):
            return int(line.split()[1]) / 1024
    return 0


def has_gtk(pid):
    return 'libgtk-3' in open(f'/proc/{pid}/maps').read()


def wait_child(pid, not_this=None, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        kids = [c for c in children(pid) if c != not_this]
        if kids:
            return kids[0]
        time.sleep(0.1)
    return None


sup = subprocess.Popen([sys.executable, os.path.join(ROOT, 'wavedock.py')], env=env, cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)    # started from the project
try:
    child = wait_child(sup.pid)
    time.sleep(2.5)                                   # let the dock finish starting
    check('starts the dock as a child process', child is not None and os.path.exists(f'/proc/{child}'))
    mb = rss_mb(sup.pid)
    check('supervisor does not load GTK', not has_gtk(sup.pid))
    check('supervisor stays small (< 20 MB)', mb < 20, f'{mb:.1f} MB')
    check('the dock itself does load GTK', child is not None and has_gtk(child))
    home = os.path.realpath(os.path.expanduser('~'))
    check('dock runs from the home folder, wherever it was started',
          child is not None and os.path.realpath(f'/proc/{child}/cwd') == home
          and os.path.realpath(f'/proc/{sup.pid}/cwd') == home, os.path.realpath(f'/proc/{child}/cwd'))
    os.kill(child, signal.SIGSEGV)                    # simulate a hard crash
    new = wait_child(sup.pid, not_this=child)
    check('dock is restarted after a crash', new is not None and new != child)
    time.sleep(1)
    log = open(os.path.join(cache, 'wavedock', 'wavedock.log')).read()
    check('crash and restart are logged', 'restarting' in log and log.count('started (pid') >= 2)
    sup.terminate()
    sup.wait(timeout=10)
    time.sleep(0.5)
    check('stopping the supervisor stops the dock', new is not None and not os.path.exists(f'/proc/{new}'))
finally:
    if sup.poll() is None:
        sup.kill()
sys.exit(0 if all(results) else 1)
