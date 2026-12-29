"""Tiny test harness: runs a WaveDock instance inside the (virtual) X session started by
run_tests.sh, drives it step by step, and prints PASS/FAIL lines."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
HERE = os.path.dirname(os.path.abspath(__file__))

_cfg_dir = tempfile.mkdtemp(prefix='wavedock-test-')
os.environ['WAVEDOCK_CONFIG_DIR'] = _cfg_dir
os.environ['XDG_CACHE_HOME'] = os.path.join(_cfg_dir, 'cache')
# not the real MacMint and FrameDeck settings: they change the dock's language and look
os.environ['XDG_CONFIG_HOME'] = os.path.join(_cfg_dir, 'config')
os.environ['LC_ALL'] = os.environ.get('WAVEDOCK_TEST_LANG', 'en_US.UTF-8')

import wavedock as wd  # noqa: E402
from gi.repository import GLib, Gdk  # noqa: E402


class DockTest:
    def __init__(self, name, **config):
        cfg = {'pinned': [], 'hide_mode': 'always', 'show_labels': True, 'check_updates': False}
        cfg.update(config)
        with open(os.path.join(_cfg_dir, 'config.json'), 'w') as f:
            json.dump(cfg, f)
        wd.APP_ID = 'io.github.wavedock.test.' + name
        self.name = name
        self.app = wd.WaveDockApp()
        self.steps = []
        self.results = []
        self.procs = []

    # --- helpers
    @property
    def dock(self):
        return self.app.dock

    def check(self, label, ok, detail=''):
        self.results.append((label, bool(ok), detail))

    def step(self, wait_ms, fn):
        """Run fn(dock), then wait wait_ms before the next step."""
        self.steps.append((fn, wait_ms))

    def warp(self, x, y):
        seat = Gdk.Display.get_default().get_default_seat()
        seat.get_pointer().warp(Gdk.Screen.get_default(), int(x), int(y))

    def spawn_windows(self, cls='testapp', n=3, minimize=(), extra=()):
        p = subprocess.Popen([sys.executable, os.path.join(HERE, 'testwins.py'), cls, str(n),
                              ','.join(map(str, minimize))] + list(extra))
        self.procs.append(p)
        return p

    def item(self, cls='testapp'):
        for it in self.dock.items:
            for w in it.windows:
                if (w.get_class_instance_name() or '') == cls:
                    return it
        return None

    def icon_root_point(self, it, inward=10):
        """Root coordinates of a point on the icon (inward px from its base)."""
        d = self.dock
        L = d._layout()
        for o, x0, w in L.slots:
            if o is it:
                base = d.H - d.margin - d.ind_h
                wx, wy = d._map_pt(x0 + w / 2, base - inward)
                return d.win_x + wx, d.win_y + wy
        return None

    def edge_point(self, it=None):
        d = self.dock
        m = d.mon
        L = d._layout()
        u = L.rest_left + L.rest_total / 2
        if it is not None:
            u = next(x0 + w / 2 for o, x0, w in L.slots if o is it)
        if d.side == 'left':
            return m.x, d.win_y + u
        if d.side == 'right':
            return m.x + m.width - 1, d.win_y + u
        return d.win_x + u, m.y + m.height - 1

    # --- run
    def run(self, start_ms=1500):
        def go(i):
            if i >= len(self.steps):
                self.finish()
                return False
            fn, wait = self.steps[i]
            try:
                fn(self.dock)
            except Exception as e:  # a crash in a step is a failure, not a hang
                import traceback
                traceback.print_exc()
                self.check(f'step {i} raised {type(e).__name__}: {e}', False)
                self.finish()
                return False
            GLib.timeout_add(wait, go, i + 1)
            return False
        GLib.timeout_add(start_ms, go, 0)
        GLib.timeout_add(120000, self._timeout)
        self.app.run(['wavedock-test'])
        failed = [r for r in self.results if not r[1]]
        for label, ok, detail in self.results:
            print(f"{'PASS' if ok else 'FAIL'}  [{self.name}] {label}" + (f'  ({detail})' if detail and not ok else ''))
        sys.exit(1 if failed or not self.results else 0)

    def _timeout(self):
        self.check('test finished within 120 s', False)
        self.finish()
        return False

    def finish(self):
        for p in self.procs:
            p.terminate()
        self.app.quit()
