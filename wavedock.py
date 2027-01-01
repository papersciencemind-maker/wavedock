#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Jim
"""
WaveDock — a fluid, workspace-aware dock for Linux Mint Cinnamon (X11).

  * Parabolic "wave" magnification with a container that breathes with it
  * Clear / frosted / solid surfaces
  * Strict per-workspace isolation: only this workspace's windows count
  * Click on an app that only runs elsewhere -> new window HERE
  * Always-hide overlay, revealed only by touching the bottom screen edge
  * Live settings window (right-click the dock -> Dock Settings...)

Run:      python3 wavedock.py              (start the dock)
          python3 wavedock.py --settings   (open settings in the running dock)
          python3 wavedock.py --quit       (stop the running dock)
"""
import json
import math
import os
import re
import shlex
import shutil
import signal
import sys
import time

# --------------------------------------------------------------------------- crash-restart supervisor
# Plain `wavedock` hands over to supervisor.py (next to this file), which runs the dock as a child
# and restarts it after a crash. Handing over with exec happens before GTK is loaded and frees
# everything this process used, so the always-running supervisor stays small.

LOG_DIR = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'wavedock')
LOG_FILE = os.path.join(LOG_DIR, 'wavedock.log')
SUPERVISOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'supervisor.py')


def _open_log():
    os.makedirs(LOG_DIR, exist_ok=True)
    try:
        if os.path.getsize(LOG_FILE) > 1_000_000:          # keep it small
            os.replace(LOG_FILE, LOG_FILE + '.old')
    except OSError:
        pass
    return open(LOG_FILE, 'a', buffering=1)


def _supervision():
    """(is this the supervised dock process, should this process start the supervisor)"""
    # The supervisor marks its child with its own pid. Checking the parent pid means a marker
    # inherited by some other program (older versions leaked it to launched apps) is ignored.
    mark = os.environ.get('WAVEDOCK_SUPERVISED', '')
    supervised = mark.isdigit() and int(mark) > 1 and int(mark) == os.getppid()   # 1.1 leaked '1'
    become = (sys.argv[1:] in ([], ['--settings'], ['-s']) and not supervised
              and not os.environ.get('WAVEDOCK_NO_SUPERVISOR') and os.path.exists(SUPERVISOR))
    return supervised, become


def _go_home():
    """Apps started from the dock open in the dock's current folder (a terminal shows it), so
    the dock must sit in the home folder, wherever it was started from."""
    try:
        os.chdir(os.path.expanduser('~'))
    except OSError:
        pass


def _exec_supervisor():
    _go_home()
    os.execv(sys.executable, [sys.executable, SUPERVISOR, os.path.abspath(__file__)] + sys.argv[1:])


if __name__ == '__main__' and _supervision()[1]:
    _exec_supervisor()


import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkX11', '3.0')
gi.require_version('Wnck', '3.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Pango', '1.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gtk, Gdk, GdkX11, GLib, Gio, GdkPixbuf, Wnck, Pango, PangoCairo  # noqa: E402
import cairo  # noqa: E402

import wavedock_i18n as i18n  # noqa: E402
from wavedock_i18n import tr  # noqa: E402
import colorpick  # noqa: E402
import liquid  # noqa: E402
import wallpaper  # noqa: E402

colorpick.tr = tr

__version__ = '1.11.0'
APP_NAME = 'WaveDock'
APP_ID = 'io.github.wavedock'
PRGNAME = 'wavedock'
CONFIG_DIR = os.environ.get('WAVEDOCK_CONFIG_DIR') or os.path.join(GLib.get_user_config_dir(), 'wavedock')
CONFIG_FILE = os.path.join(CONFIG_DIR, 'config.json')
AUTOSTART_FILE = os.path.join(GLib.get_user_config_dir(), 'autostart', 'wavedock.desktop')

# the names are the ones every app of the family uses for the same look; the keys stay as they were
THEMES = [('transparent', 'Clear'), ('liquid', 'Liquid Glass'), ('translucent', 'Frosted'), ('matte', 'Solid')]

DEFAULTS = {
    'hide_mode': 'always',   # always | dodge (hide when a window covers it) | never
    'position': 'bottom',    # bottom | left | right
    'monitor': '',           # connector name (e.g. eDP-1); '' = primary monitor; 'all' = one on each
    'hide_delay': 350,       # ms the pointer must be gone before hiding
    'reveal_delay': 0,       # ms the pointer must rest on the bottom edge before revealing
    'theme': 'transparent',
    'icon_size': 48,
    'gap': 8,
    'zoom_enabled': True,
    'zoom': 1.7,             # magnification of the icon under the cursor
    'zoom_range': 2.6,       # wave half-width, in icons
    'show_labels': True,
    'badges': True,          # unread counts / progress bars sent by apps
    'attention': True,       # bounce + glow when a window needs attention
    'attention_reveal': False,  # briefly show the hidden dock when an app needs attention
    'color_scheme': 'auto',  # auto (follow Mint) | dark | light
    'accent': '',            # '' = system accent colour, else '#rrggbb'
    'translucent_opacity': 0.42,  # background of the Frosted look, 0..1 (not the border)
    'blur': True,            # Frosted: blur what is behind the dock
    'blur_strength': 3,      # 1 (light) .. 5 (strong)
    **{'liquid_' + k: v for k, v in liquid.MIST.items()},     # the settings of Liquid Glass, 0..100
    'liquid_follow': None,   # the look set in MacMint Settings instead; None: until one of them is changed here
    'liquid_seen': 0,        # see liquid.py
    'liquid_motion': True,   # the glass swells round the icons and comes up on a spring
    'corners': 'squircle',   # squircle | round: corner shape of the background and border
    'border': True,          # outline around the dock's background (Frosted, Solid)
    'border_transparent': False,  # outline around the icons in the Clear look
    'border_color': '',      # '' = same as the accent colour, else '#rrggbb'
    'border_opacity': 0.24,  # 0..1
    'border_width': 1.0,     # px
    'shortcuts': False,      # <mod>1..9 open/switch to dock items (opt-in)
    'shortcut_mod': '<Super>',
    'check_updates': True,   # ask GitHub once a day whether a newer release exists
    'last_update_check': 0,
    'notified_version': '',
    'previews': True,        # window thumbnails when resting on an icon
    'preview_delay': 500,    # ms of resting before the preview opens
    'bottom_margin': 6,
    'pinned': None,          # list of desktop ids; None = first run (import)
}

SKIP_EXECS = {'env', 'sh', 'bash', 'dash', 'flatpak', 'snap', 'python', 'python3', 'java',
              'gtk-launch', 'gio', 'xdg-open', 'sudo', 'pkexec', 'wine', 'electron'}


def log(*a):
    print('wavedock:', *a, file=sys.stderr)


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def approach(v, target, tau, dt):
    """Frame-rate independent exponential ease towards target."""
    if tau <= 0:
        return target
    nv = target + (v - target) * math.exp(-dt / tau)
    return target if abs(nv - target) < 0.002 else nv


class Spring:
    """A value on a spring: it follows its target, runs a little past it and settles, as a drop of water does."""

    def __init__(self, v=0.0):
        self.v, self.speed = v, 0.0

    def step(self, target, dt, pull, damp):
        """pull: how quickly (radians a second); damp: 1 stops dead at the target, less swings past it. -> still moving?"""
        while dt > 0:
            h = min(dt, 0.004)
            self.speed += (pull * pull * (target - self.v) - 2 * damp * pull * self.speed) * h
            self.v += self.speed * h
            dt -= h
        if abs(target - self.v) < 0.002 and abs(self.speed) < 0.02:
            self.v, self.speed = target, 0.0
            return False
        return True


def swell(hump, thick, x, y, w, h, grow=0, r=None, power=4.0):
    """The outline of a pill of glass that swells round the magnified icons, as points; the same stretch as in glass.js
    (reach). It lies along the bottom, x, y, w, h without the hump; grow: that much further out; r, power: its corners."""
    pts = []
    r = min(w, h) / 2 if r is None else min(r, w / 2, h / 2)
    curve = [(math.sin(i * math.pi / 48) ** (2 / power), math.cos(i * math.pi / 48) ** (2 / power)) for i in range(24)] + [(1.0, 0.0)]
    n = max(2, int((w - 2 * r) / 5))
    for u, v in curve:
        pts.append((x + w - r + u * r, y + r - v * r))
    for u, v in curve:
        pts.append((x + w - r + v * r, y + h - r + u * r))
    for u, v in curve:
        pts.append((x + r - u * r, y + h - r + v * r))
    for u, v in curve:
        pts.append((x + r - v * r, y + r - u * r))
    pts += [(x + r + (w - 2 * r) * i / n, y) for i in range(1, n)]
    middle, foot, out = x + w / 2, y + h, []
    for px, py in pts:
        t = clamp((abs(px - middle - hump['x']) - hump['flat']) / hump['w'], 0, 1)
        out.append((px, foot - (foot - py) * (1 + hump['h'] * 0.5 * (1 + math.cos(math.pi * t)) / thick)))
    if grow:
        cx = sum(p[0] for p in out) / len(out)
        out = [(px + (grow if px > cx else -grow) * min(1, abs(px - cx) / max(1, w / 2 - r)), py + (grow if py > foot - thick / 2 else -grow))
               for px, py in out]
    return out


def desktop_info(app_id):
    try:
        return Gio.DesktopAppInfo.new(app_id)
    except (TypeError, GLib.Error):
        return None


def plug_name(screen, i):
    """Connector name of monitor i (e.g. 'HDMI-1'); GDK has no non-deprecated way to get it."""
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        return screen.get_monitor_plug_name(i)


def grab_root(x, y, w, h, scale):
    """The same, asked from the X server itself: after a change of the display scale GTK keeps the old size
    of the root window for good, and would cut the picture off there."""
    try:
        from Xlib import X, display
        d = display.Display()
        try:
            root = d.screen().root
            size = root.get_geometry()
            x, y, w, h = max(0, x * scale), max(0, y * scale), w * scale, h * scale
            w, h = min(w, size.width - x), min(h, size.height - y)
            data = bytearray(root.get_image(x, y, w, h, X.ZPixmap, 0xffffffff).data)
        finally:
            d.close()
        return Gdk.pixbuf_get_from_surface(
            cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, w, h, w * 4), 0, 0, w, h)
    except Exception:
        return None


def grab_screen(x, y, w, h):
    """What is on screen in this rectangle (root coordinates), as the compositor shows it."""
    root = Gdk.get_default_root_window()
    disp = Gdk.Display.get_default()
    if root.get_width() != Gdk.Screen.get_default().get_width():
        return grab_root(int(x), int(y), int(w), int(h), root.get_scale_factor())
    disp.error_trap_push()
    try:
        return Gdk.pixbuf_get_from_window(root, int(x), int(y), int(w), int(h))
    except Exception:
        return None
    finally:
        disp.error_trap_pop_ignored()


BLUR_RADII = {1: 6, 2: 12, 3: 20, 4: 32, 5: 48}     # blur strength -> blur radius in screen pixels


def _box_pass(src, r, horizontal):
    """One box-blur pass: the running average of 2r+1 shifted copies (edges repeat)."""
    w, h = src.get_width(), src.get_height()
    dst = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(dst)
    for i, off in enumerate(range(-r, r + 1)):
        cr.set_source_surface(src, off if horizontal else 0, 0 if horizontal else off)
        cr.get_source().set_extend(cairo.EXTEND_PAD)
        cr.paint_with_alpha(1.0 / (i + 1))
    return dst


def blur_pixbuf(pb, radius):
    """Smooth (near-Gaussian) blur of about `radius` screen pixels. The picture is first shrunk
    so the blur needs only a few samples, blurred with three box passes each way (which together
    make a Gaussian curve), and returned small: draw it scaled back up with a smooth filter."""
    f = max(1.0, radius / 4.0)
    sw, sh = max(4, int(round(pb.get_width() / f))), max(4, int(round(pb.get_height() / f)))
    small = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR)
    small.saturate_and_pixelate(small, 1.25, False)     # a little extra colour, like frosted glass
    surf = Gdk.cairo_surface_create_from_pixbuf(small, 1, None)
    r = 2 if radius >= 4 else 1
    for _ in range(3):
        surf = _box_pass(surf, r, True)
        surf = _box_pass(surf, r, False)
    return surf


def rounded_rect(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


# a quarter of the superellipse u^4 + v^4 = 1, from (0, 1) to (1, 0)
_SQUIRCLE = [(math.sqrt(math.sin(i * math.pi / 48)), math.sqrt(math.cos(i * math.pi / 48)))
             for i in range(24)] + [(1.0, 0.0)]


def squircle_rect(cr, x, y, w, h, r=None):
    """Rectangle whose ends curve continuously (superellipse) instead of switching from a
    straight line to an arc. The curve always takes up half the shorter side; r is ignored."""
    e = max(0.0, min(w, h) / 2)
    l, t, rt, b = x + e, y + e, x + w - e, y + h - e      # corner centres
    cr.new_sub_path()
    for u, v in _SQUIRCLE:
        cr.line_to(rt + u * e, t - v * e)
    for u, v in _SQUIRCLE:
        cr.line_to(rt + v * e, b + u * e)
    for u, v in _SQUIRCLE:
        cr.line_to(l - u * e, b + v * e)
    for u, v in _SQUIRCLE:
        cr.line_to(l - v * e, t - u * e)
    cr.close_path()


# --------------------------------------------------------------------------- config

def initial_pins():
    """First run: import Plank's launchers, else Cinnamon's menu favourites."""
    pins = []
    src = Gio.SettingsSchemaSource.get_default()
    try:
        schema = src.lookup('net.launchpad.plank.dock.settings', True) if src else None
        if schema:
            s = Gio.Settings.new_full(schema, None, '/net/launchpad/plank/docks/dock1/')
            ldir = os.path.expanduser('~/.config/plank/dock1/launchers')
            for item in s.get_strv('dock-items'):
                kf = GLib.KeyFile()
                kf.load_from_file(os.path.join(ldir, item), GLib.KeyFileFlags.NONE)
                uri = kf.get_string('PlankDockItemPreferences', 'Launcher')
                if uri.startswith('file://'):
                    pins.append(os.path.basename(GLib.filename_from_uri(uri)[0]))
    except Exception as e:  # plank missing or odd config — not fatal
        log('plank import skipped:', e)
    if not pins and src and src.lookup('org.cinnamon', True):
        try:
            pins = list(Gio.Settings.new('org.cinnamon').get_strv('favorite-apps'))
        except Exception:
            pass
    if not pins:
        pins = ['nemo.desktop', 'firefox.desktop', 'org.gnome.Terminal.desktop']
    out = []
    for p in pins:
        if p not in out and desktop_info(p):
            out.append(p)
    return out


class Config:
    def __init__(self):
        self.data = dict(DEFAULTS)
        self.first_run = False
        self._listeners = []
        self._save_id = 0
        try:
            with open(CONFIG_FILE) as f:
                loaded = json.load(f)
            if 'autohide' in loaded and 'hide_mode' not in loaded:      # 1.0/1.1 configs
                loaded['hide_mode'] = 'always' if loaded['autohide'] else 'never'
            loaded.pop('autohide', None)
            self.data.update(loaded)
        except FileNotFoundError:
            self.first_run = True
        except Exception as e:
            log('config unreadable, using defaults:', e)
        if not isinstance(self.data.get('pinned'), list):
            self.data['pinned'] = initial_pins()
            self.save_now()

    def __getitem__(self, k):
        return self.data[k]

    def set(self, k, v, save=True):
        if self.data.get(k) == v:
            return
        self.data[k] = list(v) if isinstance(v, list) else v
        for cb in list(self._listeners):
            cb(k)
        if save:
            self.save_later()

    def connect(self, cb):
        self._listeners.append(cb)

    def disconnect(self, cb):
        if cb in self._listeners:
            self._listeners.remove(cb)

    def save_later(self):
        if self._save_id:
            GLib.source_remove(self._save_id)
        self._save_id = GLib.timeout_add(400, self._save_cb)

    def _save_cb(self):
        self._save_id = 0
        self.save_now()
        return False

    def save_now(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            tmp = CONFIG_FILE + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(self.data, f, indent=2)
            os.replace(tmp, CONFIG_FILE)
        except OSError as e:
            log('could not save config:', e)


# --------------------------------------------------------------------------- apps

def proc_launch_hint(pid):
    """Desktop file GLib recorded when this exact process was launched (menu, dock...)."""
    try:
        with open(f'/proc/{pid}/environ', 'rb') as f:
            data = f.read()
    except OSError:
        return None
    env = {}
    for part in data.split(b'\0'):
        k, sep, v = part.partition(b'=')
        if sep and k in (b'GIO_LAUNCHED_DESKTOP_FILE', b'GIO_LAUNCHED_DESKTOP_FILE_PID',
                         b'BAMF_DESKTOP_FILE_HINT'):
            env[k] = v.decode(errors='replace')
    f = env.get(b'GIO_LAUNCHED_DESKTOP_FILE')
    if f and env.get(b'GIO_LAUNCHED_DESKTOP_FILE_PID') == str(pid):
        return f
    return env.get(b'BAMF_DESKTOP_FILE_HINT')


CHROMIUM_APP = re.compile(r'(?:[a-z]+-|_*crx_+)([a-p]{32})(?:-(.+))?$')      # chrome-<id>-Default, crx_<id>


def web_app_ids(cmd):
    """What a launcher's command says about the web app it opens in a Chromium browser:
    ((app id, profile) or None, window name for --app=<address> or None)."""
    app = re.search(r'--app-id=([a-p]{32})\b', cmd)
    if app:
        prof = re.search(r"""(["']?)--profile-directory=(?(1)([^"']+)|(["']?)(.+?)(?:\3(?=\s|$)))""", cmd)
        name = (prof.group(2) or prof.group(4)) if prof else 'Default'
        return (app.group(1), re.sub(r'\W', '_', name).lower()), None
    url = re.search(r"""--app=["']?https?://(?:[^/"'\s@]*@)?([^/:?#"'\s]+)(?::\d+)?([^?#"'\s]*)""", cmd)
    if url:                                   # Chromium: host_path, with what a file name cannot have as _
        return None, re.sub(r'["*/:<>?\\|~]', '_', url.group(1) + '_' + (url.group(2) or '/')).strip('_ ').lower()
    return None, None


class AppIndex:
    """Maps windows to the same .desktop entries (and therefore icons) the Cinnamon menu uses."""

    def __init__(self):
        self.on_changed = None
        self.rebuild()
        self._monitor = Gio.AppInfoMonitor.get()
        self._monitor.connect('changed', self._changed)

    def _changed(self, *a):
        self.rebuild()
        if self.on_changed:
            self.on_changed()

    def rebuild(self):
        self.by_id, self.by_wmclass, self.by_stem, self.by_suffix, self.by_exec = {}, {}, {}, {}, {}
        self.web_ids, self.web_urls = {}, {}
        infos = [i for i in Gio.AppInfo.get_all() if isinstance(i, Gio.DesktopAppInfo)]
        infos.sort(key=lambda i: not i.should_show())   # visible menu entries win ties
        for info in infos:
            aid = info.get_id()
            if not aid:
                continue
            self.by_id[aid] = info
            stem = (aid[:-8] if aid.endswith('.desktop') else aid).lower()
            self.by_stem.setdefault(stem, info)
            if '.' in stem:
                self.by_suffix.setdefault(stem.rsplit('.', 1)[1], info)
            wm = info.get_startup_wm_class()
            if wm:
                self.by_wmclass.setdefault(wm.lower(), info)
            app, url = web_app_ids(info.get_commandline() or '')
            if app:
                self.web_ids.setdefault(app, info)
            elif url:
                self.web_urls.setdefault(url, []).append(info)
            ex = info.get_executable()
            if ex:
                b = os.path.basename(ex).lower()
                if b not in SKIP_EXECS:
                    self.by_exec.setdefault(b, info)

    def get(self, app_id):
        return self.by_id.get(app_id) or desktop_info(app_id)

    def all_visible(self):
        return sorted((i for i in self.by_id.values() if i.should_show()),
                      key=lambda i: (i.get_display_name() or '').lower())

    def match_web_app(self, name, group):
        """The launcher of a web app's window in a Chromium browser. The window belongs to the browser's
        process and class; only its name says which app it is, and that name has changed over the years,
        so a launcher made by an older version may say another one in StartupWMClass."""
        m = CHROMIUM_APP.match(name)
        if m:
            app, profile = m.groups()
            if profile:
                info = self.by_stem.get(name)        # the file is called as the window, in every browser
                if info is None:                     # renamed: at least of the same browser
                    info = self.web_ids.get((app, re.sub(r'\W', '_', profile)))
                    if info and name.split('-')[0] not in info.get_commandline().lower():
                        info = None
                return info
            return self.web_ids.get((app, 'default')) or next(
                (i for (a, _p), i in self.web_ids.items() if a == app), None)
        found = self.web_urls.get(name, [])          # Web App Manager and the like: --app=<address>
        return max(found, default=None, key=lambda i: (
            (i.get_startup_wm_class() or '').lower() == group, group in (i.get_commandline() or '').lower()))

    def match_window(self, w):
        names = [n.lower() for n in (w.get_class_instance_name(), w.get_class_group_name()) if n]
        if names and names[0] not in self.by_wmclass:
            info = self.match_web_app(names[0], names[-1])
            if info:
                return info
        for n in names:                                   # 1. StartupWMClass (most precise)
            if n in self.by_wmclass:
                return self.by_wmclass[n]
        pid = w.get_pid()                                 # 2. how the process was launched
        if pid:
            hint = proc_launch_hint(pid)
            if hint:
                info = self.by_id.get(os.path.basename(hint))
                if info is None and os.path.exists(hint):
                    try:
                        info = Gio.DesktopAppInfo.new_from_filename(hint)
                    except TypeError:
                        info = None
                if info:
                    return info
        for table in (self.by_stem, self.by_exec, self.by_suffix):   # 3. name heuristics
            for n in names:
                for cand in (n, n.replace(' ', '-'), n.replace('_', '-')):
                    if cand in table:
                        return table[cand]
        return None


class LauncherEntries:
    """Listens for the com.canonical.Unity.LauncherEntry D-Bus signal that many apps
    (Telegram, Discord and other Electron apps, Chromium downloads, ...) use to publish an
    unread count, a progress bar or an 'urgent' flag for their launcher icon."""
    def __init__(self, on_change):
        self.on_change = on_change
        self.state = {}               # desktop id -> {'count','count-visible','progress',...,'sender'}
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self.bus = None
            return
        self.bus.signal_subscribe(None, 'com.canonical.Unity.LauncherEntry', 'Update', None, None,
                                  Gio.DBusSignalFlags.NONE, self._on_update)
        self.bus.signal_subscribe('org.freedesktop.DBus', 'org.freedesktop.DBus', 'NameOwnerChanged',
                                  '/org/freedesktop/DBus', None, Gio.DBusSignalFlags.NONE, self._on_owner)

    @staticmethod
    def app_id(uri):
        uri = uri or ''
        if uri.startswith('application://'):
            uri = uri[len('application://'):]
        return os.path.basename(uri)

    def _on_update(self, conn, sender, path, iface, signal, params):
        try:
            uri, props = params.unpack()
        except Exception:
            return
        aid = self.app_id(uri)
        if not aid:
            return
        st = self.state.setdefault(aid, {})
        st['sender'] = sender
        for k in ('count', 'count-visible', 'progress', 'progress-visible', 'urgent'):
            if k in props:
                st[k] = props[k]
        self.on_change(aid)

    def _on_owner(self, conn, sender, path, iface, signal, params):
        name, old, new = params.unpack()
        if new == '' and name.startswith(':'):
            gone = [a for a, st in self.state.items() if st.get('sender') == name]
            for a in gone:
                del self.state[a]
                self.on_change(a)

    def get(self, aid):
        return self.state.get(aid)


SUPERVISED = False      # True in the dock process that runs under the crash-restart supervisor


class quiet_stderr:
    """While launching an app, point fd 2 at /dev/null so the app does not inherit
    (and fill up) the dock's own log file."""
    def __enter__(self):
        self.saved = None
        if SUPERVISED:
            try:
                self.saved = os.dup(2)
                devnull = os.open(os.devnull, os.O_WRONLY)
                os.dup2(devnull, 2)
                os.close(devnull)
            except OSError:
                self.saved = None
        return self

    def __exit__(self, *exc):
        if self.saved is not None:
            os.dup2(self.saved, 2)
            os.close(self.saved)
        return False


def new_window_action(info):
    for a in info.list_actions() or []:
        if a.lower().replace('-', '').replace('_', '') in ('newwindow', 'newemptywindow', 'window'):
            return a
    return None


# --------------------------------------------------------------------------- items & icons

SPECIAL = 'wavedock:'          # prefix of non-app items in the pinned list


def special_kind(key):
    """'wavedock:trash' -> 'trash', 'wavedock:folder:/x' -> 'folder', apps -> 'app'."""
    if key.startswith(SPECIAL):
        return key[len(SPECIAL):].split(':', 1)[0]
    return 'app'


def folder_path(key):
    return key[len(SPECIAL + 'folder:'):]


class DockItem:
    def __init__(self, key, info):
        self.key = key
        self.info = info
        self.kind = special_kind(key)
        self.trash_count = 0
        self.pinned = False
        # X ids of task windows on the CURRENT workspace, in open order. We deliberately keep
        # ids, never Wnck.Window objects: libwnck frees a window as soon as it closes, and a
        # Python reference that outlives it makes GLib crash when it is finally released.
        self.xids = []
        self.presence = 0.0         # 0..1 appear/disappear animation
        self.target_presence = 1.0
        self.launch_start = 0.0     # >0 while bouncing
        self.attention = False      # a window of this app demands attention
        self.attention_start = 0.0
        self.pressed = False
        self._gicon = None

    @property
    def windows(self):
        """Live Wnck windows for this item (only use them within the current callback)."""
        out = []
        for x in self.xids:
            w = Wnck.Window.get(x)
            if w is not None:
                out.append(w)
        return out

    @property
    def name(self):
        if self.kind == 'trash':
            return tr('Trash')
        if self.kind == 'desktop':
            return tr('Show Desktop')
        if self.kind == 'separator':
            return tr('Separator')
        if self.kind == 'folder':
            return os.path.basename(folder_path(self.key).rstrip('/')) or folder_path(self.key)
        if self.info:
            return self.info.get_display_name() or self.info.get_name()
        wins = self.windows
        if wins:
            return wins[0].get_class_group_name() or wins[0].get_name()
        return self.key

    def gicon(self):
        if self._gicon is not None:
            return self._gicon
        if self.kind == 'trash':
            self._gicon = Gio.ThemedIcon.new('user-trash-full' if self.trash_count else 'user-trash')
            return self._gicon
        if self.kind == 'desktop':
            self._gicon = Gio.ThemedIcon.new_from_names(['user-desktop', 'desktop'])
            return self._gicon
        if self.kind == 'folder':
            g = None
            try:
                fi = Gio.File.new_for_path(folder_path(self.key)).query_info(
                    'standard::icon', Gio.FileQueryInfoFlags.NONE, None)
                g = fi.get_icon()
            except GLib.Error:
                pass
            self._gicon = g or Gio.ThemedIcon.new('folder')
            return self._gicon
        g = self.info.get_icon() if self.info else None
        wins = self.windows
        if g is None and wins:
            w = wins[0]
            theme = Gtk.IconTheme.get_default()
            for n in (w.get_class_instance_name(), w.get_class_group_name()):
                if n and theme.has_icon(n.lower()):
                    g = Gio.ThemedIcon.new(n.lower())
                    break
            if g is None:
                pb = w.get_icon()   # owned by the window: copy so it survives it
                g = pb.copy() if pb is not None else None   # GdkPixbuf is a GIcon
        self._gicon = g
        return g


class IconCache:
    """Icons are rasterised from the theme at the exact pixel size they are shown at
    (in small size buckets), so magnification never upscales a bitmap."""
    STEP = 4

    def __init__(self):
        self._cache = {}
        Gtk.IconTheme.get_default().connect('changed', lambda *a: self.clear())

    def clear(self):
        self._cache.clear()

    def forget(self, key):
        for k in [k for k in self._cache if k[0] == key]:
            del self._cache[k]

    def get(self, item, size, scale):
        k = (item.key, size, scale)
        if k not in self._cache:
            self._cache[k] = self._load(item, size, scale)
        return self._cache[k]

    @staticmethod
    def _load(item, size, scale):
        theme = Gtk.IconTheme.get_default()
        flags = Gtk.IconLookupFlags.FORCE_SIZE
        info = None
        g = item.gicon()
        if g is not None:
            try:
                info = theme.lookup_by_gicon_for_scale(g, size, scale, flags)
            except Exception:
                info = None
        if info is None:
            info = theme.lookup_icon_for_scale('application-x-executable', size, scale, flags)
        pb = None
        try:
            pb = info.load_icon() if info else None
        except GLib.Error:
            pb = None
        if pb is None:
            return None
        px = size * scale
        w, h = pb.get_width(), pb.get_height()
        if max(w, h) != px:
            f = px / max(w, h)
            pb = pb.scale_simple(max(1, round(w * f)), max(1, round(h * f)), GdkPixbuf.InterpType.HYPER)
            w, h = pb.get_width(), pb.get_height()
        surf = Gdk.cairo_surface_create_from_pixbuf(pb, scale, None)
        return surf, w / scale, h / scale


FRAME_EDGE = 10                  # how thick FrameDeck draws the screen frame


class FrameLook:
    """FrameDeck's screen frame (the Frame theme): when it is on and the dock is at the
    bottom, the dock is a tab of that frame, in its colours, and draws the frame's bottom
    line itself (so that the line does not cross the tab)."""

    def __init__(self, on_change):
        self.on_change = on_change
        self.look = None
        conf = GLib.get_user_config_dir()
        self.dir = os.path.join(conf, 'framedeck')
        self.flag = os.path.join(self.dir, 'dock')
        self.files = {'palette': os.path.join(self.dir, 'palette.json'),
                      'corners': os.path.join(conf, 'macmint', 'config.json'),
                      'screens': os.path.join(conf, 'macmint', 'screens.json')}
        schema = Gio.SettingsSchemaSource.get_default().lookup('org.cinnamon', True)
        self.cinnamon = Gio.Settings.new('org.cinnamon') if schema else None
        self.monitors = []
        if self.cinnamon is not None:
            self.cinnamon.connect('changed::enabled-extensions', self._changed)
            for path in self.files.values():
                m = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
                m.connect('changed', self._changed)
                self.monitors.append(m)
        self._pending = 0
        self.read()

    def _changed(self, *a):
        if not self._pending:
            self._pending = GLib.timeout_add(200, self._apply)

    def _apply(self):
        self._pending = 0
        before = self.look
        self.read()
        if before != self.look:
            self.on_change()
        return False

    def read(self):
        self.look = None
        if self.cinnamon is None or 'framedeck@macmint' not in self.cinnamon.get_strv('enabled-extensions'):
            return
        try:
            with open(self.files['palette']) as f:
                p = json.load(f)
            colours = {}
            for name in ('surface', 'soft', 'accent'):
                v = p[name]
                colours[name] = tuple(int(v[i:i + 2], 16) / 255 for i in (1, 3, 5))
            colours['dark'] = p['mode'] == 'dark'
        except (OSError, ValueError, KeyError, TypeError):
            return
        try:
            with open(self.files['corners']) as f:
                c = json.load(f)
        except (OSError, ValueError):
            c = {}
        colours['radius'] = clamp(float(c.get('corner_radius', 20)), 0, 25)
        colours['squircle'] = c.get('squircle', True) is not False
        colours['shadow'] = clamp(float(c.get('frame_shadow', 45)), 0, 100)
        try:
            with open(self.files['screens']) as f:
                colours['everywhere'] = json.load(f).get('frame_all', True) is not False
        except (OSError, ValueError, AttributeError):
            colours['everywhere'] = True
        self.look = colours

    def claim(self, mine, everywhere=False):
        """Tell the frame that the bottom line is the dock's (or no longer)."""
        try:
            if mine:
                os.makedirs(self.dir, exist_ok=True)
                with open(self.flag, 'w') as f:
                    f.write(f'{os.getpid()} all' if everywhere else str(os.getpid()))
            elif os.path.exists(self.flag):
                os.remove(self.flag)
        except OSError as e:
            log('frame flag:', e)


def frame_run(name):
    return os.path.join(GLib.get_user_runtime_dir(), 'framedeck', name)


def frame_casts():
    return os.path.exists(frame_run('casts'))


def frame_report(rect, screen=''):
    """screen: the name of an extra dock's screen; each dock leaves a file of its own."""
    name = 'wavedock' + ('-' + re.sub(r'[^A-Za-z0-9_-]', '_', screen) if screen else '')
    try:
        if rect is None:
            os.remove(frame_run(name + '.tab'))
            return
        os.makedirs(frame_run(''), mode=0o700, exist_ok=True)
        with open(frame_run(name + '.new'), 'w') as f:
            json.dump(dict(zip(('x', 'y', 'width', 'height'), rect), sides='b', pid=os.getpid()), f)
        os.replace(frame_run(name + '.new'), frame_run(name + '.tab'))
    except OSError:
        pass


def frame_quarter(p):
    return [(max(0.0, math.cos(math.pi / 2 * i / 16)) ** p,
             max(0.0, math.sin(math.pi / 2 * i / 16)) ** p) for i in range(17)]


class Layout:
    __slots__ = ('slots', 'left', 'total', 'rest_left', 'rest_total', 'top', 'pill_y')


# --------------------------------------------------------------------------- the dock

class Dock(Gtk.Window):
    def __init__(self, app, screen_name=''):
        super().__init__(application=app, type=Gtk.WindowType.TOPLEVEL)
        self.app = app
        # an extra dock for one more screen ("every monitor"): no shortcuts or settings of its own
        self.screen_name = screen_name
        self._gone = False
        self._screen_due = 0
        self.cfg = app.cfg
        self.apps = AppIndex()
        self.apps.on_changed = self._on_apps_changed
        self.icons = IconCache()

        self.items = []
        self.win_key = {}           # xid -> app key
        self.win_seq = {}           # xid -> open order
        self.app_seq = {}           # app key -> first-opened order (stable ordering)
        self._seq = 0
        self.pending = {}           # app key -> (monotonic, workspace number) for launches in flight

        # animation state
        self.shown = self.cfg['hide_mode'] == 'never'
        self._overlap = False       # dodge mode: a window covers the dock area
        self.show_v = 1.0 if self.shown else 0.0
        self.rise = Spring(self.show_v)     # Liquid Glass: how far the dock is out, and how far it swells round the icons
        self.hump = Spring(0.0)
        self._tag_text, self._tag_at = '', 0.0          # the name over the icon, and since when
        self.behind = wallpaper.Wallpaper(self.queue_draw)
        self._behind_dark = (0.0, None)
        self.hover = 0.0
        self.hover_target = 0.0
        self.cursor_x = None        # smoothed pointer x used by the wave
        self.cursor_target = None   # raw pointer x
        self.menu_open = False
        self.force_show = 0         # >0 while settings are open (live preview)
        self.peek_until = 0.0
        self._edge_since = None
        self._edge_armed = True
        self._leave_since = None
        self._tick_id = None
        self._last_t = None
        self._region_key = None
        self._region_rect = None
        self._L = None
        self._dirty_x = None
        self._rebuild_id = 0

        self.press_item = None
        self.press_x = 0
        self.press_active_xid = None
        self.dragging = None
        self.drag_remove = False
        self.dnd_active = False     # something is being dragged over the dock from outside
        self.drop_item = None       # item under the pointer during a drag-and-drop
        self._menu = None
        self.settings_win = None

        self._dwell_item = None
        self._dwell_since = 0.0
        self._preview_block = None
        self._preview_leave = None
        self.preview = PreviewPopup(self)
        self.entries = LauncherEntries(self._on_entry_changed)
        self._backdrop_raw = None          # screen behind the dock, captured when it appears
        self._backdrop = None              # the same, blurred: (cairo surface, x scale, y scale)
        self._blank = False                # draw nothing for a moment so the screen can be read
        self._slide = (0.0, 0.0)
        self._changed_at = 0.0             # when windows last started to animate (minimize, close...)
        self._settle_id = 0
        self._stale_refreshes = []         # times the watcher re-read the screen (to back off)
        self._fx = None
        _src = Gio.SettingsSchemaSource.get_default()
        if _src and _src.lookup('org.cinnamon', True):
            self._fx = Gio.Settings.new('org.cinnamon')
        src = Gio.SettingsSchemaSource.get_default()
        if src and src.lookup('org.cinnamon.desktop.background', True):
            self._bg_settings = Gio.Settings.new('org.cinnamon.desktop.background')
            self._bg_settings.connect('changed', lambda *a: GLib.timeout_add(700, self._refresh_once))
        self.stack = StackPopup(self)
        self.shortcuts = Shortcuts(self)
        self._trash_file = Gio.File.new_for_uri('trash:///')
        self._trash_count = 0
        try:
            self._trash_mon = self._trash_file.monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self._trash_mon.connect('changed', lambda *a: self._update_trash())
        except GLib.Error:
            self._trash_mon = None
        self._update_trash()
        self._scheme_settings = None
        src = Gio.SettingsSchemaSource.get_default()
        if src and src.lookup('org.x.apps.portal', True):
            self._scheme_settings = Gio.Settings.new('org.x.apps.portal')
            self._scheme_settings.connect('changed::color-scheme', lambda *a: self._on_theme_changed())
        Gtk.Settings.get_default().connect('notify::gtk-theme-name', lambda *a: self._on_theme_changed())

        self.frame = FrameLook(self._on_frame_changed)
        self._setup_window()
        self._compute_metrics()
        self._place_window()
        self._claim()

        Wnck.set_client_type(Wnck.ClientType.PAGER)
        Wnck.set_default_icon_size(128)
        self.screen = Wnck.Screen.get_default()
        self.screen.force_update()
        for w in self.screen.get_windows():
            self._register(w)
        self.screen.connect('window-opened', self._on_window_opened)
        self.screen.connect('window-closed', self._on_window_closed)
        self.screen.connect('active-window-changed', self._on_active_window_changed)
        self.screen.connect('active-workspace-changed', lambda *a: (self.rebuild(instant=True),
                                                                    self._screen_changing(),
                                                                    self._refresh_after_settle()))
        # anything that starts a window animation: the blur must not capture it half-way
        for sig in ('window-closed', 'active-window-changed', 'showing-desktop-changed'):
            self.screen.connect(sig, lambda *a: self._screen_changing())
        self.cfg.connect(self._on_cfg)

        self.rebuild(instant=True)
        if self.shown:
            self._capture_backdrop()       # not on screen yet, so this sees what is behind it
        self.show()
        self._apply_region(force=True)
        if self.cfg.first_run:
            self.peek_until = time.monotonic() + 2.5
        if not self.screen_name:
            self.shortcuts.apply()
        GLib.timeout_add(40, lambda: not self._gone and self._poll())
        GLib.timeout_add(250, lambda: not self._gone and self._check_overlap())
        GLib.timeout_add(700, lambda: not self._gone and (self._check_backdrop(), True)[1])
        self.ensure_tick()

    def _claim(self):
        if not self.screen_name:
            self.frame.claim(self._framed() is not None, self.cfg['monitor'] == 'all')

    # ----- window setup ---------------------------------------------------
    def _setup_window(self):
        self.glass = liquid.LiquidGlass(self._glass_changed)
        self.set_title(APP_NAME)
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_accept_focus(False)       # clicking the dock never steals focus
        self.set_focus_on_map(False)
        self.stick()
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        else:
            log('no compositing/RGBA visual — transparency unavailable')
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK |
                        Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect('draw', self._on_draw)
        self.connect('button-press-event', self._on_press)
        self.connect('button-release-event', self._on_release)
        self.connect('motion-notify-event', self._on_motion)
        self.connect('scroll-event', self._on_scroll)
        self.connect('leave-notify-event', lambda *a: self.ensure_tick())
        # drag & drop: files onto app icons / the Trash, .desktop files onto the dock to pin
        self.drag_dest_set(0, [Gtk.TargetEntry.new('text/uri-list', 0, 0)],
                           Gdk.DragAction.COPY | Gdk.DragAction.MOVE | Gdk.DragAction.LINK)
        self.connect('drag-motion', self._on_drag_motion)
        self.connect('drag-leave', self._on_drag_leave)
        self.connect('drag-drop', self._on_drag_drop)
        self.connect('drag-data-received', self._on_drag_data)
        disp = Gdk.Display.get_default()
        disp.connect('monitor-added', lambda *a: self._place_window())
        disp.connect('monitor-removed', lambda *a: self._place_window())
        self.get_screen().connect('size-changed', lambda *a: self._place_window())
        # Another display scale: the resolution changes first and the scale after it, which 'size-changed' does
        # not tell. Without these the dock stays where the old scale had it.
        self.get_screen().connect('monitors-changed', self._screen_changed)
        self.connect('notify::scale-factor', self._screen_changed)

    def _compute_metrics(self):
        c = self.cfg
        self.S = S = int(c['icon_size'])
        self.G = float(c['gap'])
        self.Z = float(c['zoom']) if c['zoom_enabled'] else 1.0
        self.pad_x = round(S * 0.22) + 2
        self.pad_top = round(S * 0.16)
        self.ind_h = max(8, round(S * 0.18))
        self.pill_h = S + self.pad_top + self.ind_h
        self.margin = FRAME_EDGE + 3 if self._framed() else int(c['bottom_margin'])
        # beside a dock on the left or right a name lies lengthways
        self.label_room = (260 if c['position'] in ('left', 'right') else 40) if c['show_labels'] else 4
        self.max_icon = int(math.ceil(S * self.Z))
        self.H = int(self.margin + self.pill_h + max(S * (self.Z - 1), S * 0.4) + self.label_room + 6)

    def _framed(self):
        """The Frame theme's colours and corners, or None when the dock looks as set."""
        frame = getattr(self, 'frame', None)
        look = frame.look if frame and self.cfg['position'] not in ('left', 'right') else None
        if look and self.screen_name and not look['everywhere']:
            return None           # that screen has no frame: the dock keeps its own look there
        return look

    def _on_frame_changed(self):
        self._claim()
        self._compute_metrics()
        self._place_window()
        self._on_theme_changed()
        self._check_overlap()
        self.ensure_tick()
        if getattr(self, 'settings_win', None):
            self.settings_win._sync_border()     # the frame decides some of what it lists

    def _monitor(self):
        disp = Gdk.Display.get_default()
        want = self.screen_name or self.cfg['monitor']
        if want and want != 'all':
            scr = Gdk.Screen.get_default()
            for i in range(disp.get_n_monitors()):
                if plug_name(scr, i) == want:
                    return disp.get_monitor(i)
        return disp.get_primary_monitor() or disp.get_monitor(0)

    # The dock is laid out in "logical" coordinates as if it sat on the bottom edge:
    # x runs along the dock (0..W), y runs across it with the screen edge at y = H.
    # These helpers turn that into real window coordinates for the left/right edges.
    def _map_rect(self, x, y, w, h):
        if self.side == 'left':
            return (self.H - y - h, x, h, w)
        if self.side == 'right':
            return (y, x, h, w)
        return (x, y, w, h)

    def _map_pt(self, x, y):
        if self.side == 'left':
            return (self.H - y, x)
        if self.side == 'right':
            return (y, x)
        return (x, y)

    def _to_logical(self, wx, wy):
        if self.side == 'left':
            return (wy, self.H - wx)
        if self.side == 'right':
            return (wy, wx)
        return (wx, wy)

    def _screen_changed(self, *_):
        if not self._screen_due:            # both come at once: place it when GTK is done with the change
            self._screen_due = GLib.timeout_add(60, self._screen_settled)

    def _screen_settled(self):
        self._screen_due = 0
        if not self._gone:
            self._place_window()
        return False

    def _place_window(self):
        self.side = self.cfg['position'] if self.cfg['position'] in ('bottom', 'left', 'right') else 'bottom'
        mon = self._monitor()
        if mon is None:          # no monitor right now; 'monitor-added' calls us again
            if getattr(self, 'mon', None) is not None:
                return
            g = Gdk.Rectangle()
            g.width, g.height = 1024, 768
        else:
            g = mon.get_geometry()
        self.mon = g
        if self.side == 'bottom':
            self.W = g.width
            ww, wh = g.width, self.H
            self.win_x, self.win_y = g.x, g.y + g.height - self.H
        else:
            self.W = g.height
            ww, wh = self.H, g.height
            self.win_x = g.x if self.side == 'left' else g.x + g.width - self.H
            self.win_y = g.y
        self.set_size_request(ww, wh)
        self._win_size = (ww, wh)
        self.resize(ww, wh)
        self.move(self.win_x, self.win_y)
        if hasattr(self, 'preview'):
            self.preview.hide_preview()
        self._region_key = None
        self._update_icon_geometry()
        if hasattr(self, '_backdrop'):
            self._backdrop_raw = self._backdrop = None
            self.refresh_backdrop()
        self.queue_draw()

    # ----- window tracking --------------------------------------------------
    @staticmethod
    def _is_task_window(w):
        if w.is_skip_tasklist():
            return False
        t = w.get_window_type()
        if t == Wnck.WindowType.NORMAL:
            return True
        return t in (Wnck.WindowType.DIALOG, Wnck.WindowType.UTILITY) and w.get_transient() is None

    def _key_for(self, w):
        xid = w.get_xid()
        k = self.win_key.get(xid)
        if k is None:
            info = self.apps.match_window(w)
            if info:
                k = info.get_id()
            else:
                k = 'wm:' + (w.get_class_group_name() or w.get_class_instance_name() or
                             w.get_name() or str(xid)).lower()
            self.win_key[xid] = k
        return k

    def _register(self, w):
        xid = w.get_xid()
        self._seq += 1
        self.win_seq[xid] = self._seq
        key = self._key_for(w)
        self.app_seq.setdefault(key, self._seq)
        w.connect('workspace-changed', self._on_window_workspace_changed)
        w.connect('state-changed', lambda *a: self.queue_rebuild())
        w.connect('class-changed', self._on_class_changed)
        w.connect('type-changed', lambda *a: self.queue_rebuild())
        return key

    def _on_window_opened(self, screen, w):
        key = self._register(w)
        p = self.pending.get(key)
        if p and time.monotonic() - p[0] < 15:
            # a window we launched: make sure it lands on the workspace we launched from
            self.pending.pop(key, None)
            self._fresh = getattr(self, '_fresh', {})
            self._fresh[w.get_xid()] = (time.monotonic() + 4, p[1])
            self._keep_on_ws(w)
            for it in self.items:
                if it.key == key:
                    it.launch_start = 0.0
        self.queue_rebuild()

    def _on_window_closed(self, screen, w):
        xid = w.get_xid()
        key = self.win_key.pop(xid, None)
        self.win_seq.pop(xid, None)
        if key and not any(self.win_key.get(o.get_xid()) == key for o in screen.get_windows()
                           if o.get_xid() != xid):
            self.app_seq.pop(key, None)
        self.queue_rebuild()

    def _on_class_changed(self, w):
        self.win_key.pop(w.get_xid(), None)
        self.queue_rebuild()

    def _on_window_workspace_changed(self, w):
        self._keep_on_ws(w)
        self.queue_rebuild()

    def _ws(self, num):
        """Workspace by number, looked up fresh (never keep Wnck objects around)."""
        if num is None:
            return None
        return self.screen.get_workspace(num)

    def _keep_on_ws(self, w):
        fresh = getattr(self, '_fresh', {})
        ent = fresh.get(w.get_xid())
        if not ent:
            return
        deadline, ws_num = ent
        if time.monotonic() > deadline:
            fresh.pop(w.get_xid(), None)
            return
        ws = self._ws(ws_num)
        cur = w.get_workspace()
        if ws is not None and cur is not None and cur.get_number() != ws_num and not w.is_pinned():
            w.move_to_workspace(ws)

    def _on_active_window_changed(self, screen, prev):
        w = screen.get_active_window()
        if w is not None:
            key = self.win_key.get(w.get_xid())
            p = self.pending.get(key) if key else None
            # A single-instance app answered our launch by raising its window on another
            # workspace. Bring that window here instead of dragging the user away.
            target = self._ws(p[1]) if p else None
            if p and time.monotonic() - p[0] < 8 and target is not None:
                ws = w.get_workspace()
                if ws is not None and ws.get_number() != p[1] and not w.is_pinned():
                    self.pending.pop(key, None)
                    t = self._ts()
                    w.move_to_workspace(target)
                    target.activate(t)
                    w.activate(t)
                    for it in self.items:
                        if it.key == key:
                            it.launch_start = 0.0
        self.queue_draw()

    def _on_apps_changed(self):
        self.win_key.clear()
        self.icons.clear()
        for it in self.items:
            it._gicon = None
            if it.info:
                it.info = self.apps.get(it.key) or it.info
        self.rebuild()

    def queue_rebuild(self):
        if not self._rebuild_id:
            self._rebuild_id = GLib.idle_add(self._rebuild_idle)

    def _rebuild_idle(self):
        self._rebuild_id = 0
        self.rebuild()
        return False

    def rebuild(self, instant=False):
        ws = self.screen.get_active_workspace()
        groups = {}
        for w in self.screen.get_windows():
            if not self._is_task_window(w):
                continue
            if ws is not None and not w.is_on_workspace(ws):
                continue
            groups.setdefault(self._key_for(w), []).append(w)
        for ws_list in groups.values():
            ws_list.sort(key=lambda w: self.win_seq.get(w.get_xid(), 0))

        pinned = [p for p in self.cfg['pinned'] if self._pin_valid(p)]
        others = sorted((k for k in groups if k not in pinned),
                        key=lambda k: self.app_seq.get(k, 1 << 30))
        desired = pinned + others
        desired_set = set(desired)
        old = {it.key: it for it in self.items}
        new_items = []
        for k in desired:
            it = old.get(k)
            if it is None:
                info = None if (k.startswith('wm:') or k.startswith(SPECIAL)) else self.apps.get(k)
                it = DockItem(k, info)
                if it.kind == 'trash':
                    it.trash_count = self._trash_count
                it.presence = 1.0 if instant else 0.0
            it.pinned = k in pinned
            wins = groups.get(k, [])
            it.xids = [w.get_xid() for w in wins]
            it.target_presence = 1.0
            self._set_attention(it, any(w.needs_attention() for w in wins))
            if instant:
                it.presence = 1.0
            if not it.xids and k in self.pending and time.monotonic() - self.pending[k][0] > 15:
                self.pending.pop(k, None)
            new_items.append(it)
        if not instant:
            for idx, it in enumerate(self.items):
                if it.key not in desired_set and it.presence > 0.01:
                    it.target_presence = 0.0
                    it.xids = []
                    new_items.insert(min(idx, len(new_items)), it)
        self.items = new_items
        if self.preview.get_visible():
            self.preview.sync()
        self._update_icon_geometry()
        self.queue_draw()
        self.ensure_tick()

    def _pin_valid(self, key):
        kind = special_kind(key)
        if kind == 'app':
            return self.apps.get(key) is not None
        if kind == 'folder':
            return os.path.isdir(folder_path(key))
        return kind in ('trash', 'desktop', 'separator')

    def _update_trash(self):
        try:
            fi = self._trash_file.query_info('trash::item-count', Gio.FileQueryInfoFlags.NONE, None)
            n = fi.get_attribute_uint32('trash::item-count')
        except GLib.Error:
            n = 0
        if (n > 0) != (self._trash_count > 0):
            self.icons.forget(SPECIAL + 'trash')
            for it in self.items:
                if it.kind == 'trash':
                    it._gicon = None
        self._trash_count = n
        for it in self.items:
            if it.kind == 'trash':
                it.trash_count = n
        self.queue_draw()

    # ----- badges & attention -----------------------------------------------------
    def _on_entry_changed(self, aid):
        for it in self.items:
            if it.key == aid:
                st = self.entries.get(aid) or {}
                win_attn = any(w.needs_attention() for w in it.windows) if it.xids else False
                self._set_attention(it, win_attn or bool(st.get('urgent')))
        self.queue_draw()

    def _set_attention(self, it, on):
        if not self.cfg['attention']:
            on = False
        if on == it.attention:
            return
        it.attention = on
        if on:
            it.attention_start = time.monotonic()
            if self.cfg['attention_reveal'] and not self.shown:
                self.peek_until = time.monotonic() + 3.0
            self.ensure_tick()
        self.queue_draw()

    # ----- colours -------------------------------------------------------------------
    def _on_theme_changed(self):
        self._dark_cache = None
        self.queue_draw()
        if self.preview.get_visible():
            self.preview.queue_draw()

    def is_dark(self):
        look = self._framed()
        if look:
            return look['dark']
        mode = self.cfg['color_scheme']
        if mode in ('dark', 'light'):
            return mode == 'dark'
        cached = getattr(self, '_dark_cache', None)
        if cached is not None:
            return cached
        dark = None
        if self._scheme_settings is not None:
            v = self._scheme_settings.get_string('color-scheme')
            if v == 'prefer-dark':
                dark = True
            elif v == 'prefer-light':
                dark = False
        if dark is None:   # judge by the GTK theme's background colour
            ok, c = self.get_style_context().lookup_color('theme_bg_color')
            dark = (0.299 * c.red + 0.587 * c.green + 0.114 * c.blue) < 0.5 if ok else True
        self._dark_cache = dark
        return dark

    def _update_icon_geometry(self):
        """Tell the WM where each app sits so minimise animations fly to its icon."""
        if not self.items or not hasattr(self, 'screen'):
            return
        S, G, P = self.S, self.G, self.pad_x
        live = [it for it in self.items if it.target_presence > 0]
        sizes = [S * (0.4 if it.kind == 'separator' else 1.0) for it in live]
        total = 2 * P + sum(sizes) + max(0, len(live) - 1) * G
        x = (self.W - total) / 2 + P
        y = self.H - self.margin - self.ind_h - S
        for it, sz in zip(live, sizes):
            if it.kind == 'separator':
                x += sz + G
                continue
            rx, ry, rw, rh = self._map_rect(x, y, S, S)
            for w in it.windows:
                try:
                    w.set_icon_geometry(int(self.win_x + rx), int(self.win_y + ry), int(rw), int(rh))
                except Exception:
                    pass
            x += S + G

    # ----- config ---------------------------------------------------------------
    def _on_cfg(self, key):
        if key == 'pinned':
            self.rebuild()
        elif key in ('icon_size', 'zoom', 'zoom_enabled', 'gap', 'bottom_margin', 'zoom_range',
                     'show_labels'):
            old_S, old_Z = self.S, self.Z
            self._compute_metrics()
            if (old_S, old_Z) != (self.S, self.Z):
                self.icons.clear()
            self._place_window()
        elif key in ('position', 'monitor'):
            self._claim()
            self._place_window()
            if key == 'monitor' and not self.screen_name:
                self.app.sync_docks()
        elif key in ('color_scheme', 'accent'):
            self._on_theme_changed()
        elif key.startswith('liquid_'):
            if key == 'liquid_motion':
                self.hump.v = self.hump.speed = 0.0
            self.queue_draw()
        elif key in ('blur', 'theme', 'translucent_opacity'):
            if self._blur_on() and self._backdrop_raw is None:
                self.refresh_backdrop()
        elif key == 'blur_strength':
            if self._backdrop_raw is None:
                self.refresh_backdrop()        # nothing captured yet: read the screen now
            else:
                self._blur_backdrop()
        elif key == 'attention':
            self.rebuild()
        elif key in ('shortcuts', 'shortcut_mod'):
            if not self.screen_name:
                self.shortcuts.apply()
        elif key == 'hide_mode':
            self._leave_since = None
            self._check_overlap()
        self.queue_draw()
        self.ensure_tick()

    # ----- helpers ---------------------------------------------------------------
    def _ts(self):
        t = Gtk.get_current_event_time()
        if not t:
            try:
                t = GdkX11.x11_get_server_time(self.get_window())
            except Exception:
                t = 0
        return t

    def _pointer(self):
        seat = Gdk.Display.get_default().get_default_seat()
        _, x, y = seat.get_pointer().get_position()
        return x, y

    def _active_xid(self):
        w = self.screen.get_active_window()
        return w.get_xid() if w else None

    # ----- layout (the wave) ---------------------------------------------------------
    def _layout(self):
        S, G, P = self.S, self.G, self.pad_x
        items = self.items
        spans = []                       # resting [start, end] of each icon
        x = P
        for i, it in enumerate(items):
            p = it.presence
            sz = S * (0.4 if it.kind == 'separator' else 1.0) * p
            if i:
                x += G * p
            spans.append((x, x + sz))
            x += sz
        rest_total = x + P
        rest_left = (self.W - rest_total) / 2

        # Zoom is a continuous magnification field centred on the cursor:
        #   m(t) = 1 + k*cos²(π/2 · |t-c|/R)   (for |t-c| < R)
        # Every resting point p moves to X(p) = p + ∫_c^p (m-1). Icons and gaps stretch
        # together, so positions vary smoothly with the cursor and, while the wave is
        # inside the dock, its outer edges stay perfectly still — no side-to-side shimmy.
        k = (self.Z - 1) * self.hover if self.Z > 1.001 else 0.0
        c = (self.cursor_x - rest_left) if (k > 0.0005 and self.cursor_x is not None and items) else None
        R = max(0.5, float(self.cfg['zoom_range'])) * (S + G)
        kR = R / (2 * math.pi)

        def X(pt):
            if c is None:
                return pt
            u = pt - c
            a = min(abs(u), R)
            f = a / 2 + kR * math.sin(math.pi * a / R)
            return pt + k * f if u >= 0 else pt - k * f

        x0z = X(0.0)
        left = rest_left + x0z
        total = X(rest_total) - x0z
        slots = []
        for it, (a, b) in zip(items, spans):
            xa = X(a)
            slots.append((it, rest_left + xa, X(b) - xa))

        L = Layout()
        base = self.H - self.margin - self.ind_h
        L.slots = slots
        L.left, L.total = left, total
        L.rest_left, L.rest_total = rest_left, rest_total
        L.top = min([base - w for _, _, w in slots] + [base - S])
        L.pill_y = self.H - self.margin - self.pill_h
        return L

    def item_at(self, x, y):
        L = self._L or self._layout()
        if y < L.top - 4:
            return None
        g = self.G / 2
        for it, x0, w in L.slots:
            if it.target_presence > 0 and x0 - g <= x < x0 + w + g:
                return it
        return None

    def _slot_of(self, item):
        L = self._L or self._layout()
        for it, x0, w in L.slots:
            if it is item:
                return x0, w
        return None

    # ----- input region & visibility state machine ---------------------------------
    def _apply_region(self, force=False):
        L = self._L or self._layout()
        x0 = int(math.floor(L.left)) - 2
        x1 = int(math.ceil(L.left + L.total)) + 2
        y0 = int(math.floor(L.top)) - 2
        self._region_rect = (x0, y0, x1, self.H)
        active = self.shown or self.dragging is not None
        key = (x0, y0, x1) if active else None
        if key == self._region_key and not force:
            return
        self._region_key = key
        if key is None:
            region = cairo.Region()                     # fully click-through
        else:
            rx, ry, rw, rh = self._map_rect(x0, y0, x1 - x0, self.H - y0)
            region = cairo.Region(cairo.RectangleInt(int(rx), int(ry), int(rw), int(rh)))
        self.input_shape_combine_region(region)

    def _poll(self):
        self._update_state(time.monotonic())
        return True

    def _update_state(self, now):
        px, py = self._pointer()
        x, y = self._to_logical(px - self.win_x, py - self.win_y)
        L = self._L or self._layout()
        S = self.S
        m = self.mon
        if self.side == 'bottom':
            on_monitor = m.x <= px < m.x + m.width
            touching = py >= m.y + m.height - 1
        else:
            on_monitor = m.y <= py < m.y + m.height
            touching = px <= m.x if self.side == 'left' else px >= m.x + m.width - 1
        at_edge = (on_monitor and touching and
                   L.rest_left - S <= x <= L.rest_left + L.rest_total + S)
        r = self._region_rect
        inside = bool(r and r[0] <= x < r[2] and r[1] <= y <= r[3] and on_monitor)
        inside = inside or (self.shown and at_edge)
        in_preview = self.preview.contains(px, py) or self.stack.contains(px, py)
        if not at_edge:
            self._edge_armed = True

        was_shown = self.shown
        mode = self.cfg['hide_mode']
        dodge_clear = mode == 'dodge' and not self._overlap
        if dodge_clear and not self.shown and self._blur_on() and self.settle_left(now) > 0:
            dodge_clear = False        # let the minimize/close animation finish before appearing
        keep = (mode == 'never' or dodge_clear or self.force_show > 0
                or self.menu_open or self.dragging is not None or self.dnd_active
                or now < self.peek_until)
        if keep:
            self.shown = True
            self._leave_since = None
        elif self.shown:
            if inside or in_preview:
                self._leave_since = None
            else:
                if self._leave_since is None:
                    self._leave_since = now
                if (now - self._leave_since) * 1000 >= self.cfg['hide_delay']:
                    self.shown = False
                    self._edge_armed = not at_edge
                    self._edge_since = None
        else:
            if at_edge and self._edge_armed:
                if self._edge_since is None:
                    self._edge_since = now
                if (now - self._edge_since) * 1000 >= self.cfg['reveal_delay']:
                    self.shown = True
                    self._leave_since = None
            else:
                self._edge_since = None

        changed = was_shown != self.shown
        if self.shown and not was_shown and self.show_v < 0.02:
            self._capture_backdrop()       # nothing of the dock is drawn yet
            self._refresh_after_settle()   # windows still animating: read it again once they stop
        self._update_stack(now, x, y, inside, in_preview)
        self._update_preview(now, x, y, self.shown and inside, in_preview)
        if not self.menu_open and not in_preview:     # wave stays frozen while in the preview
            hovering = self.shown and (inside or self.dragging is not None)
            ht = 1.0 if hovering else 0.0
            if ht != self.hover_target:
                self.hover_target = ht
                changed = True
            if hovering and x != self.cursor_target:
                self.cursor_target = x
                if self.cursor_x is None or self.hover < 0.05:
                    self.cursor_x = x          # entering: start the wave right under the pointer
                changed = True
        if changed:
            self._apply_region()
            self.ensure_tick()

    def _check_overlap(self):
        """Dodge mode: is any window on this workspace covering the dock's spot?"""
        hit = False
        if self.cfg['hide_mode'] == 'dodge' and hasattr(self, 'screen'):
            L = self._layout_rest()
            rx, ry, rw, rh = self._map_rect(L.rest_left, L.pill_y, L.rest_total, self.H - L.pill_y)
            rx, ry = rx + self.win_x, ry + self.win_y
            ws = self.screen.get_active_workspace()
            for w in self.screen.get_windows():
                if not self._is_task_window(w) or w.is_minimized():
                    continue
                if ws is not None and not w.is_visible_on_workspace(ws):
                    continue
                wx, wy, ww, wh = w.get_geometry()
                if wx < rx + rw and rx < wx + ww and wy < ry + rh and ry < wy + wh:
                    hit = True
                    break
        if hit != self._overlap:
            self._overlap = hit
            self.ensure_tick()
        return True

    def _layout_rest(self):
        saved = self.hover
        self.hover = 0.0
        try:
            return self._layout()
        finally:
            self.hover = saved

    # ----- window previews -----------------------------------------------------------
    def _update_preview(self, now, x, y, hovering, in_preview):
        pv = self.preview
        if (not self.cfg['previews'] or self.menu_open or self.dragging is not None
                or self.press_item is not None or not self.shown):
            if pv.get_visible():
                pv.hide_preview()
            self._dwell_item = None
            return
        if in_preview:
            self._preview_leave = None
            return
        it = self.item_at(x, y) if hovering else None
        if it is not self._dwell_item:
            self._dwell_item = it
            self._dwell_since = now
            if it is None or it.key != self._preview_block:
                self._preview_block = None
        if it is not None and it.xids and it.key != self._preview_block:
            self._preview_leave = None
            if pv.get_visible():
                if pv.item is not it:
                    self._show_preview(it)             # once open, previews follow the pointer
            elif (now - self._dwell_since) * 1000 >= self.cfg['preview_delay']:
                self._show_preview(it)
            return
        if pv.get_visible():
            if it is not None:                         # an icon without windows: close at once
                pv.hide_preview()
            elif self._preview_leave is None:
                self._preview_leave = now
            elif now - self._preview_leave > 0.35:     # grace to travel from icon to preview
                pv.hide_preview()
                self._preview_leave = None

    def _update_stack(self, now, x, y, inside, in_popup):
        st = self.stack
        if not st.get_visible():
            return
        if not self.shown or self.menu_open:
            st.hide_stack()
            return
        over_item = inside and self.item_at(x, y) is st.item
        if in_popup or over_item:
            self._stack_leave = None
        elif getattr(self, '_stack_leave', None) is None:
            self._stack_leave = now
        elif now - self._stack_leave > 0.6:
            st.hide_stack()
            self._stack_leave = None

    def _popup_anchor(self, it):
        slot = self._slot_of(it)
        if not slot:
            return None
        x0, w = slot
        base = self.H - self.margin - self.ind_h
        ax, ay = self._map_pt(x0 + w / 2, base - self.max_icon - 10)
        return self.win_x + ax, self.win_y + ay

    def _show_preview(self, it):
        if self.stack.get_visible():
            return
        slot = self._slot_of(it)
        if not slot:
            return
        x0, w = slot
        base = self.H - self.margin - self.ind_h
        ax, ay = self._map_pt(x0 + w / 2, base - self.max_icon - 10)
        self.preview.show_for(it, self.win_x + ax, self.win_y + ay, self.mon, self.side)
        self.queue_draw()

    # ----- animation loop ---------------------------------------------------------
    def ensure_tick(self):
        if self._tick_id is None:
            self._last_t = None
            self._tick_id = self.add_tick_callback(self._tick)

    def _tick(self, widget, clock):
        now = time.monotonic()
        dt = 1 / 60 if self._last_t is None else clamp(now - self._last_t, 0.001, 0.05)
        self._last_t = now
        self._update_state(now)

        busy = False
        target_show = 1.0 if self.shown else 0.0
        moving = self._liquid_now() and self.cfg['liquid_motion']
        if moving:
            busy = self.rise.step(target_show, dt, 23 if self.shown else 27, 0.7 if self.shown else 1.0)
            self.show_v = clamp(self.rise.v, 0.0, 1.0)
            busy = self.hump.step(self.S * (self.Z - 1) * self.hover, dt, 42, 0.55) or busy
        else:
            self.rise.v, self.rise.speed = self.show_v, 0.0
            self.hump.v = self.hump.speed = 0.0
        if not moving and self.show_v != target_show:
            self.show_v = approach(self.show_v, target_show, 0.075, dt)
            busy = True
        if self.hover != self.hover_target:
            self.hover = approach(self.hover, self.hover_target, 0.11, dt)
            busy = True
        if self.cursor_target is not None and self.cursor_x != self.cursor_target:
            # light glide so the wave follows the mouse fluidly instead of snapping per event
            nx = approach(self.cursor_x, self.cursor_target, 0.045, dt)
            self.cursor_x = self.cursor_target if abs(nx - self.cursor_target) < 0.15 else nx
            busy = True
        dead = False
        for it in self.items:
            if it.presence != it.target_presence:
                it.presence = approach(it.presence, it.target_presence, 0.09, dt)
                busy = True
                if it.target_presence == 0 and it.presence <= 0.01:
                    dead = True
            if it.launch_start:
                if now - it.launch_start > 5:
                    it.launch_start = 0.0
                busy = True
            if it.attention and now - it.attention_start < 6.0:
                busy = True
        if dead:
            self.items = [it for it in self.items if not (it.target_presence == 0 and it.presence <= 0.01)]
        if self.dragging is not None:
            busy = True

        if time.monotonic() - self._tag_at < 0.10:
            busy = True
        self._L = self._layout()
        self._apply_region()
        self.queue_draw()
        if not busy:
            self._tick_id = None
            return False
        return True

    # ----- drawing ---------------------------------------------------------------
    # ----- Liquid Glass, drawn by MacMint's Cinnamon extension ---------------------
    def _theme(self):
        """The look now: Solid instead of Liquid Glass while there is none (no MacMint, low battery)."""
        theme = self.cfg['theme']
        return 'matte' if theme == 'liquid' and not self.glass.ready else theme

    def _liquid_now(self):
        return self._theme() == 'liquid' and not self._framed()

    def _dark(self):
        """Light or dark, for what stands on the background. Liquid Glass shows what is behind it, so with automatic
        colours that decides: light glass over a dark picture would only be fog."""
        if not self._liquid_now() or self.cfg['color_scheme'] in ('dark', 'light'):
            return self.is_dark()
        when, dark = self._behind_dark
        if dark is None or time.monotonic() - when > 4:
            L, m = self._L or self._layout(), self.mon
            x, y, w, h = self._map_rect(L.rest_left, L.pill_y, L.rest_total, self.pill_h)
            light = self.behind.brightness((self.win_x + x, self.win_y + y, w, h), (m.x, m.y, m.width, m.height))
            dark = self.is_dark() if light is None else light < 0.45
            self._behind_dark = (time.monotonic(), dark)
        return dark

    def _glass_changed(self):
        self.queue_draw()
        if getattr(self, 'settings_win', None):
            self.settings_win._sync_border()

    def _liquid(self):
        """Its settings as liquid.py keeps them."""
        return {k: self.cfg['liquid_' + k] for k in (*liquid.MIST, 'follow', 'seen')}

    # ----- blur behind the Frosted background ---------------------------------------
    def _blur_on(self):
        return self.cfg['theme'] == 'translucent' and bool(self.cfg['blur'])

    def _capture_backdrop(self):
        if not self._blur_on():
            return
        ww, wh = getattr(self, '_win_size', (0, 0))
        if ww < 2 or wh < 2:
            return
        self._backdrop_raw = grab_screen(self.win_x, self.win_y, ww, wh)
        self._blur_backdrop()

    def _blur_backdrop(self):
        pb = self._backdrop_raw
        if pb is None:
            self._backdrop = None
        else:
            surf = blur_pixbuf(pb, BLUR_RADII[clamp(int(self.cfg['blur_strength']), 1, 5)])
            ww, wh = self._win_size
            self._backdrop = (surf, ww / surf.get_width(), wh / surf.get_height())
        self.queue_draw()

    def settle_time(self):
        """How long Cinnamon's window animations take (minimize, close, workspace switch)."""
        fx = self._fx
        if fx is None:
            return 0.45
        try:
            if not fx.get_boolean('desktop-effects'):
                return 0.1
            return {0: 0.75, 1: 0.45, 2: 0.3}.get(fx.get_int('window-effect-speed'), 0.45)
        except Exception:
            return 0.45

    def settle_left(self, now=None):
        now = time.monotonic() if now is None else now
        return self._changed_at + self.settle_time() - now

    def _screen_changing(self):
        self._changed_at = time.monotonic()

    def _refresh_after_settle(self):
        """Read the screen again once the current window animations are over."""
        left = self.settle_left()
        if left <= 0 or not self._blur_on():
            return
        if self._settle_id:
            GLib.source_remove(self._settle_id)

        def go():
            self._settle_id = 0
            if self.settle_left() > 0:                # something else started animating meanwhile
                self._refresh_after_settle()
            else:
                self.refresh_backdrop()
            return False
        self._settle_id = GLib.timeout_add(int(left * 1000) + 30, go)

    def refresh_backdrop(self):
        """Re-read what is behind the dock. While the dock is on screen it has to step aside
        for a moment (one blank frame) so it doesn't capture itself."""
        if not self._blur_on():
            return
        if not (self.shown or self.show_v > 0.001) or not self.get_mapped():
            self._backdrop_raw = self._backdrop = None   # captured at the next reveal
            return
        if self._blank:
            return
        self._blank = True
        self.queue_draw()
        GLib.timeout_add(120, self._finish_refresh)

    def _finish_refresh(self):
        self._capture_backdrop()
        self._blank = False
        self.queue_draw()
        return False

    def _backdrop_strip(self):
        """A thin strip just above the dock's background, where the dock draws nothing while it
        rests: (x, y, w, h) in window coordinates."""
        L = self._layout_rest()
        return tuple(int(v) for v in self._map_rect(L.rest_left + 8, L.pill_y - 12, max(1, L.rest_total - 16), 6))

    def backdrop_stale(self):
        """How different the screen just above the dock now is from the captured picture
        (0-255, average per colour), or None when it can't be told right now."""
        raw = self._backdrop_raw
        if raw is None or self._blank:
            return None
        x, y, w, h = self._backdrop_strip()
        if x < 0 or y < 0 or w < 2 or h < 1 or x + w > raw.get_width() or y + h > raw.get_height():
            return None
        now = grab_screen(self.win_x + x, self.win_y + y, w, h)
        if now is None or now.get_width() != w or now.get_height() != h:
            return None
        old = raw.new_subpixbuf(x, y, w, h)
        a, b = old.get_pixels(), now.get_pixels()
        na, nb, sa, sb = old.get_n_channels(), now.get_n_channels(), old.get_rowstride(), now.get_rowstride()
        total = n = 0
        for row in range(h):
            for col in range(0, w, 2):
                i, j = row * sa + col * na, row * sb + col * nb
                total += abs(a[i] - b[j]) + abs(a[i + 1] - b[j + 1]) + abs(a[i + 2] - b[j + 2])
                n += 3
        return total / max(1, n)

    def _check_backdrop(self):
        """Catch a picture taken while the screen was still changing (a window animating away,
        a late redraw): if the screen around the dock no longer matches it, read it again."""
        if not self._blur_on() or not self.shown or self.show_v < 0.99 or self._tick_id is not None:
            return
        if (self.hover > 0.01 or self.menu_open or self.dragging is not None or self.dnd_active
                or self.preview.get_visible() or self.settle_left() > 0 or self._settle_id):
            return
        now = time.monotonic()
        self._stale_refreshes = [t for t in self._stale_refreshes if now - t < 30]
        if len(self._stale_refreshes) >= 3:
            return                         # something behind keeps changing (a video?): leave it
        diff = self.backdrop_stale()
        if diff is not None and diff > 6:
            self._stale_refreshes.append(now)
            self.refresh_backdrop()

    def _refresh_once(self):
        self.refresh_backdrop()
        return False

    def _paint_backdrop(self, cr, shape, x, y, w, h, r):
        if not (self._blur_on() and self._backdrop):
            return
        surf, fx, fy = self._backdrop
        cr.save()
        shape(cr, x, y, w, h, r)
        cr.clip()
        cr.translate(-self._slide[0], -self._slide[1])   # the blur stays put while the dock slides
        cr.scale(fx, fy)
        cr.set_source_surface(surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.get_source().set_extend(cairo.EXTEND_PAD)
        cr.paint()
        cr.restore()

    def see_through(self):
        """True when the wallpaper, not the dock's background, decides what is readable.
        Marks are then white with a dark outline, which shows up on any wallpaper. (A blurred
        background is still the wallpaper, just softer, so the same rule applies.)"""
        if self._framed():
            return False
        theme = self._theme()
        return theme == 'transparent' or (
            theme == 'translucent' and float(self.cfg['translucent_opacity']) < 0.6)

    def border_rgb(self):
        rgba = Gdk.RGBA()
        if self.cfg['border_color'] and rgba.parse(self.cfg['border_color']):
            return (rgba.red, rgba.green, rgba.blue)
        return self._accent()

    def _accent(self):
        custom = self.cfg['accent']
        if not custom and self._framed():
            return self._framed()['accent']
        if custom:
            rgba = Gdk.RGBA()
            if rgba.parse(custom):
                return (rgba.red, rgba.green, rgba.blue)
        ok, c = self.get_style_context().lookup_color('theme_selected_bg_color')
        return (c.red, c.green, c.blue) if ok else (0.37, 0.62, 0.95)

    def _on_draw(self, widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        look = self._framed()
        if look:        # the frame's bottom line stays, with or without the dock
            r = math.ceil(look['radius'] * (1.5 if look['squircle'] else 1))
            cr.set_source_rgb(*look['soft'])
            cr.rectangle(FRAME_EDGE + r, self.H - FRAME_EDGE - 1, self.W - 2 * (FRAME_EDGE + r), 1)
        if (self.show_v <= 0.001 and not self.shown) or self._blank:
            self._report_tab()
            self.glass.hide(self)
            if look:
                cr.fill()
            return False
        L = self._L = self._layout()
        S = self.S
        e = self.show_v
        ease = 1 - (1 - e) ** 3
        swells = self._liquid_now() and self.cfg['liquid_motion']
        if swells:
            ease = self.rise.v
        slide = (1 - ease) * (self.margin + self.pill_h + S * (self.Z - 1) * self.hover + 10)
        sx, sy = {'left': (-slide, 0), 'right': (slide, 0)}.get(self.side, (0, slide))
        cr.new_path()
        cr.translate(sx, sy)
        self._slide = (sx, sy)

        theme = self._theme()
        self._pane = self._tag = None
        if look or theme != 'liquid' or not L.slots:
            self.glass.hide(self)
        if look:
            cr.translate(-sx, -sy)
            self._draw_frame_tab(cr, L, look, sy)
            cr.translate(sx, sy)
        elif L.slots and (theme != 'transparent' or self.cfg['border_transparent']):
            self._draw_pill(cr, L.left, L.pill_y, L.total, self.pill_h, theme)

        scale = self.get_scale_factor()
        base = self.H - self.margin - self.ind_h
        active_xid = self._active_xid()
        accent = self._accent()
        now = time.monotonic()
        hover_slot = None
        for it, x0, w in L.slots:
            if w <= 0.5:
                continue
            bounce = 0.0
            if it.launch_start:
                ph = (now - it.launch_start) / 0.62
                bounce = abs(math.sin(ph * math.pi)) * S * 0.32 * max(0.0, 1 - (now - it.launch_start) / 5)
            if it.attention:
                el = now - it.attention_start
                if el < 1.9:                                  # three quick bounces
                    bounce = max(bounce, abs(math.sin(el / 0.63 * math.pi)) * S * 0.4 * (1 - el / 2.2))
                pulse = 0.5 + 0.5 * math.cos(el * 2 * math.pi / 1.6) if el < 6.0 else 1.0
                self._draw_glow(cr, x0, base - w - bounce, w, accent, (0.30 + 0.30 * pulse) * it.presence)
            if it is self.drop_item:
                self._draw_glow(cr, x0, base - w - bounce, w, accent, 0.55)
            alpha = clamp(it.presence, 0, 1)
            if it is self.dragging and self.drag_remove:
                alpha *= 0.35
            if it.kind == 'separator':
                self._draw_separator(cr, x0 + w / 2, base, alpha)
                continue
            self._draw_icon(cr, it, x0, base - w - bounce, w, scale, alpha, 0.38 if it.pressed else 0.0)
            if self.cfg['badges'] and it.kind == 'app':
                self._draw_badges(cr, it, x0, base - w - bounce, w, accent, alpha)
            if it.kind == 'trash' and it.trash_count:
                pass   # the full-trash icon already tells the story
            wins = it.windows if it.xids else []
            if wins and it.target_presence > 0:
                focused = any(win.get_xid() == active_xid and not win.is_minimized() for win in wins)
                self._draw_indicator(cr, x0 + w / 2, base + self.ind_h / 2, len(wins), focused,
                                     accent, self.see_through(), alpha)
            if (self.cursor_x is not None and x0 - self.G / 2 <= self.cursor_x < x0 + w + self.G / 2
                    and it.target_presence > 0):
                hover_slot = (it, x0, w, bounce)

        if (self.cfg['show_labels'] and hover_slot and self.hover > 0.6 and not self.menu_open
                and self.dragging is None and not self.preview.get_visible()):
            it, x0, w, bounce = hover_slot
            self._draw_label(cr, it.name, x0 + w / 2, base - w - bounce - (8 + self.pad_top if swells else 8), (self.hover - 0.6) / 0.4)
        if self._pane:
            self.glass.show(self, **self._pane, label=self._tag)
        return False

    def _report_tab(self, x=None, y=0, width=0, height=0):
        """Where the dock's tab is, in screen pixels, for FrameDeck's shadow; nothing: it is gone."""
        rect = None
        if x is not None:
            scale = self.get_scale_factor()
            rect = tuple(int(round(v * scale)) for v in (self.win_x + x, self.win_y + y, width, height))
        if rect == getattr(self, '_told', None):
            return
        self._told = rect
        frame_report(rect, self.screen_name)

    def _draw_frame_tab(self, cr, L, look, slide):
        """The frame's bottom line, broken where the dock rises out of the frame."""
        r = look['radius'] * (1.5 if look['squircle'] else 1)
        q = frame_quarter(2 / 3 if look['squircle'] else 1)
        base = self.H - FRAME_EDGE
        x0, x1 = L.left - 4, L.left + L.total + 4
        top = min(base, L.pill_y - 2 + slide)        # the tab grows out of the frame, and sinks back
        f = min(r, (base - top) / 2)
        left = FRAME_EDGE + math.ceil(r)
        right = self.W - FRAME_EDGE - math.ceil(r)

        def edge():
            for c, s in q:                           # flaring out of the frame
                cr.line_to(x0 - f + f * s, base - f + f * c)
            for c, s in q:
                cr.line_to(x0 + f - f * c, top + f - f * s)
            for c, s in q:
                cr.line_to(x1 - f + f * s, top + f - f * c)
            for c, s in q:
                cr.line_to(x1 + f - f * c, base - f + f * s)

        cr.new_path()
        tab = bool(L.slots) and base - top > 1
        cast = frame_casts()                    # FrameDeck casts one shadow round the frame and its tabs
        if tab and cast:
            self._report_tab(x0, top, x1 - x0, base - top)
        else:
            self._report_tab()
        if tab and not cast:
            for i in range(14, 0, -1):               # an older FrameDeck: the shadow is ours to draw
                cr.new_path()
                cr.move_to(x0 - f, base)
                edge()
                cr.set_source_rgba(0, 0, 0, look['shadow'] / 100 * 0.5 / 14 * (1 - (i - 1) / 14))
                cr.set_line_width(2 * i)
                cr.stroke()
        if tab:
            cr.new_path()
            cr.move_to(x0 - f, base)
            edge()
            cr.line_to(x1 + f, self.H)
            cr.line_to(x0 - f, self.H)
            cr.close_path()
            cr.set_source_rgb(*look['surface'])
            cr.fill()
        cr.set_source_rgb(*look['soft'])
        cr.set_line_width(1)
        cr.move_to(left, base - 0.5)
        if tab:
            cr.line_to(x0 - f, base - 0.5)
            cr.save()
            cr.translate(0, -0.5)
            edge()
            cr.restore()
        cr.line_to(right, base - 0.5)
        cr.stroke()

    def _draw_liquid(self, cr):
        """The shadow of the glass, which Cinnamon draws under this window; and where that glass is. It swells round the
        icons that grow under the pointer, and is a little narrower while it is on its way out."""
        L, S, thick, shadow = self._L, self.S, self.pill_h, liquid.look(self._liquid())['shadow']
        thin = L.total * clamp(self.rise.speed * 0.004, -0.03, 0.03)
        x, y, w = L.left + thin / 2, L.pill_y, L.total - thin
        tall = max(0.0, self.hump.v)
        middle = self.cursor_x if self.cursor_x is not None else x + w / 2
        k = (self.Z - 1) * self.hover
        half = S * 0.45                                     # close round the wave of icons, corners included
        reach = max(0.5, float(self.cfg['zoom_range'])) * (S + self.G) * (1 + k / 2)
        hump = {'x': middle - (x + w / 2), 'h': tall, 'flat': half, 'w': reach}
        # full, soft ends, as a drop has; "rounded" keeps the tighter corners of the other looks
        r, power = (thick / 2, 2.6) if self.cfg['corners'] == 'squircle' else (min(thick / 2, S * 0.34), 2.0)
        cr.save()                                           # the shadow stays outside: the glass lies under this window
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)

        def path(grow, down=0):
            pts = [self._map_pt(px, py + down) for px, py in swell(hump, thick, x, y, w, thick, grow, r, power)]
            cr.move_to(*pts[0])
            for p in pts[1:]:
                cr.line_to(*p)
            cr.close_path()
        cr.new_path()
        cr.rectangle(-4000, -4000, 9000, 9000)
        path(0)
        cr.clip()
        for i in range(1, 13):
            path(i * 0.9, 2.5)
            cr.set_source_rgba(0, 0, 0, 0.034 * (1 - i / 14) * shadow / 30)
            cr.fill()
        cr.restore()
        rise = math.ceil(S * (self.Z - 1) * 1.12) if tall > 0.2 else 0
        gx, gy, gw, gh = self._map_rect(x, y - rise, w, thick + rise)
        # told once the label is known too: both are drawn by Cinnamon
        self._pane = dict(x=gx + self._slide[0], y=gy + self._slide[1], w=gw, h=gh, corner=r, dark=self._dark(),
                          mist=self._liquid(), power=power, gleam=1,
                          hump={**hump, 'rise': rise, 'turn': {'left': 1, 'right': 2}.get(self.side, 0)} if rise else None)

    def _draw_pill(self, cr, x, y, w, h, theme):
        r = min(h / 2, self.S * 0.34)
        x, y, w, h = self._map_rect(x, y, w, h)
        sdx, sdy = {'left': (-2, 0), 'right': (2, 0)}.get(self.side, (0, 2))
        shape = squircle_rect if self.cfg['corners'] == 'squircle' else rounded_rect

        def sheen():   # gradient from the inner side (away from the screen edge)
            if self.side == 'left':
                return cairo.LinearGradient(x + w, 0, x, 0)
            if self.side == 'right':
                return cairo.LinearGradient(x, 0, x + w, 0)
            return cairo.LinearGradient(0, y, 0, y + h)
        if theme == 'liquid':
            return self._draw_liquid(cr)
        if theme == 'matte':
            for i in range(1, 7):                          # soft depth
                shape(cr, x - i + sdx, y - i + sdy, w + 2 * i, h + 2 * i, r + i)
                cr.set_source_rgba(0, 0, 0, 0.028)
                cr.fill()
            shape(cr, x, y, w, h, r)
            dark = self.is_dark()
            if dark:
                cr.set_source_rgb(0.145, 0.153, 0.172)
            else:
                cr.set_source_rgb(0.93, 0.93, 0.945)
            cr.fill_preserve()
            g = sheen()
            g.add_color_stop_rgba(0, 1, 1, 1, 0.06)
            g.add_color_stop_rgba(1, 1, 1, 1, 0.0)
            cr.set_source(g)
            cr.fill()
        elif theme == 'translucent':                       # frosted look
            alpha = clamp(float(self.cfg['translucent_opacity']), 0, 1)
            k = min(1.0, alpha / 0.42)                     # shadow and sheen fade out with it
            for i in range(1, 5):
                shape(cr, x - i + sdx, y - i + sdy, w + 2 * i, h + 2 * i, r + i)
                cr.set_source_rgba(0, 0, 0, 0.022 * k)
                cr.fill()
            self._paint_backdrop(cr, shape, x, y, w, h, r)
            shape(cr, x, y, w, h, r)
            dark = self.is_dark()
            if dark:
                cr.set_source_rgba(0.13, 0.14, 0.17, alpha)
            else:
                cr.set_source_rgba(0.97, 0.97, 0.98, alpha)
            cr.fill_preserve()
            g = sheen()
            g.add_color_stop_rgba(0, 1, 1, 1, 0.16 * k)
            g.add_color_stop_rgba(0.5, 1, 1, 1, 0.05 * k)
            g.add_color_stop_rgba(1, 1, 1, 1, 0.03 * k)
            cr.set_source(g)
            cr.fill()
        # Clear has no background: only the outline is drawn, if it is turned on
        if self.cfg['border_transparent' if theme == 'transparent' else 'border']:
            lw = clamp(float(self.cfg['border_width']), 0.5, 8)
            shape(cr, x + lw / 2, y + lw / 2, w - lw, h - lw, max(0.0, r - lw / 2))  # stays inside the shape
            cr.set_source_rgba(*self.border_rgb(), clamp(float(self.cfg['border_opacity']), 0, 1))
            cr.set_line_width(lw)
            cr.stroke()

    def _draw_icon(self, cr, it, x, y, size, scale, alpha, dim):
        S = self.S
        x, y, _, _ = self._map_rect(x, y, size, size)
        if size <= S + 0.25:
            bucket = S
        else:
            bucket = min(self.max_icon, S + int(math.ceil((size - S) / IconCache.STEP)) * IconCache.STEP)
            bucket = max(bucket, int(math.ceil(size)))
        ent = self.icons.get(it, bucket, scale)
        if ent is None:
            return
        surf, w, h = ent
        f = size / bucket
        cr.save()
        ox, oy = x + (bucket - w) * f / 2, y + (bucket - h) * f / 2
        if abs(f - 1) < 0.001:                       # resting: snap to device pixels
            ox, oy = round(ox * scale) / scale, round(oy * scale) / scale
        cr.translate(ox, oy)
        if abs(f - 1) >= 0.001:
            cr.scale(f, f)
        cr.set_source_surface(surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        if alpha < 0.999:
            cr.paint_with_alpha(alpha)
        else:
            cr.paint()
        if dim:
            cr.set_source_rgba(0, 0, 0, dim * alpha)
            cr.mask_surface(surf, 0, 0)
        cr.restore()

    def _draw_glow(self, cr, x, y, size, accent, alpha):
        rx, ry, rw, rh = self._map_rect(x, y, size, size)
        cx, cy = rx + rw / 2, ry + rh / 2
        g = cairo.RadialGradient(cx, cy, size * 0.15, cx, cy, size * 0.75)
        g.add_color_stop_rgba(0, *accent, alpha)
        g.add_color_stop_rgba(1, *accent, 0)
        cr.set_source(g)
        cr.arc(cx, cy, size * 0.75, 0, 2 * math.pi)
        cr.fill()

    def _draw_separator(self, cr, cx, base, alpha):
        S = self.S
        x, y, w, h = self._map_rect(cx - 0.75, base - S * 0.85, 1.5, S * 0.7)
        if self.see_through():
            rounded_rect(cr, x - 1, y - 1, w + 2, h + 2, (min(w, h) + 2) / 2)
            cr.set_source_rgba(0, 0, 0, 0.35 * alpha)
            cr.fill()
        rounded_rect(cr, x, y, w, h, min(w, h) / 2)
        if self.see_through():
            cr.set_source_rgba(1, 1, 1, 0.75 * alpha)
        elif self._dark():
            cr.set_source_rgba(1, 1, 1, 0.28 * alpha)
        else:
            cr.set_source_rgba(0, 0, 0, 0.25 * alpha)
        cr.fill()

    def _draw_badges(self, cr, it, x, y, size, accent, alpha):
        st = self.entries.get(it.key)
        if not st:
            return
        ix, iy, iw, ih = self._map_rect(x, y, size, size)
        k = size / 48.0
        if st.get('progress-visible'):
            p = clamp(float(st.get('progress', 0.0)), 0.0, 1.0)
            bw, bh = iw * 0.78, max(4.0, 6 * k)
            bx, by = ix + (iw - bw) / 2, iy + ih - bh - 3 * k
            rounded_rect(cr, bx - 1, by - 1, bw + 2, bh + 2, (bh + 2) / 2)
            cr.set_source_rgba(0, 0, 0, 0.6 * alpha)
            cr.fill()
            if p > 0:
                rounded_rect(cr, bx, by, max(bh, bw * p), bh, bh / 2)
                cr.set_source_rgba(*accent, alpha)
                cr.fill()
        count = int(st.get('count', 0) or 0)
        if st.get('count-visible') and count > 0:
            text = str(count) if count < 1000 else '999+'
            layout = self.create_pango_layout(text)
            fd = Pango.FontDescription.from_string('Sans Bold')
            fd.set_absolute_size(max(8, 11 * k) * Pango.SCALE)
            layout.set_font_description(fd)
            tw, th = layout.get_pixel_size()
            bh = th + 4 * k
            bw = max(bh, tw + 9 * k)
            bx, by = ix + iw - bw * 0.8, iy - bh * 0.2
            rounded_rect(cr, bx, by, bw, bh, bh / 2)
            cr.set_source_rgba(0.91, 0.22, 0.24, alpha)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.9 * alpha)
            cr.set_line_width(max(1.0, 1.4 * k))
            cr.stroke()
            cr.move_to(bx + (bw - tw) / 2, by + (bh - th) / 2)
            cr.set_source_rgba(1, 1, 1, alpha)
            PangoCairo.show_layout(cr, layout)

    def _draw_indicator(self, cr, cx, cy, n, focused, accent, halo, alpha):
        r = max(2.0, self.S / 22)
        if focused:
            shapes = [(cx - r * 3, cy - r, r * 6, r * 2)]
            color = (*accent, 1.0)
        else:
            k = min(n, 3)
            sp = r * 3.2
            shapes = [(cx + (i - (k - 1) / 2) * sp - r, cy - r, 2 * r, 2 * r) for i in range(k)]
            color = (1, 1, 1, 0.9) if (halo or self._dark()) else (0.15, 0.15, 0.18, 0.85)
        shapes = [self._map_rect(*sh) for sh in shapes]
        if halo:   # keep indicators readable over any wallpaper without a background
            for x, y, w, h in shapes:
                rounded_rect(cr, x - 1.2, y - 1.2, w + 2.4, h + 2.4, (min(w, h) + 2.4) / 2)
            cr.set_source_rgba(0, 0, 0, 0.45 * alpha)
            cr.fill()
        for x, y, w, h in shapes:
            rounded_rect(cr, x, y, w, h, min(w, h) / 2)
        cr.set_source_rgba(color[0], color[1], color[2], color[3] * alpha)
        cr.fill()

    def _draw_label(self, cr, text, cx, bottom, alpha):
        alpha = clamp(alpha, 0, 1)
        layout = self.create_pango_layout(text)
        fd = Pango.FontDescription.from_string(Gtk.Settings.get_default().props.gtk_font_name or 'Sans 10')
        fd.set_weight(Pango.Weight.SEMIBOLD)
        layout.set_font_description(fd)
        tw, th = layout.get_pixel_size()
        bw, bh = tw + 22, th + 10
        ax, ay = self._map_pt(cx, bottom)
        if self.side == 'left':
            bx, by = ax, clamp(ay - bh / 2, 4, self.W - bh - 4)
        elif self.side == 'right':
            bx, by = ax - bw, clamp(ay - bh / 2, 4, self.W - bh - 4)
        else:
            bx, by = clamp(ax - bw / 2, 4, self.W - bw - 4), max(2, ay - bh)
        cr.save()
        dark = self._dark()
        if self._pane and self.glass.version >= 2:          # on a drop of the same glass; a new name comes up softly
            now = time.monotonic()
            if text != self._tag_text:
                self._tag_text, self._tag_at = text, now
            alpha *= clamp((now - self._tag_at) / 0.06, 0, 1)
            bx, by = round(bx), round(by)
            self._tag = {'x': bx + self._slide[0], 'y': by + self._slide[1], 'w': bw, 'h': bh, 'alpha': alpha}
            for i in range(1, 6):
                cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)      # its shadow stays outside
                rounded_rect(cr, bx - i, by - i + 1.5, bw + 2 * i, bh + 2 * i, bh / 2 + i)
                rounded_rect(cr, bx, by, bw, bh, bh / 2)
                cr.set_source_rgba(0, 0, 0, 0.03 * alpha)
                cr.fill()
        else:
            rounded_rect(cr, bx, by, bw, bh, bh / 2)
            cr.set_source_rgba(*((0.09, 0.09, 0.11) if dark else (0.98, 0.98, 0.99)), (0.86 if dark else 0.94) * alpha)
            cr.fill_preserve()
            cr.set_source_rgba(*((1, 1, 1) if dark else (0, 0, 0)), 0.12 * alpha)
            cr.set_line_width(1)
            cr.stroke()
        cr.move_to(round(bx + 11), round(by + 5))
        cr.set_source_rgba(*((1, 1, 1) if dark else (0.1, 0.1, 0.12)), alpha)
        PangoCairo.show_layout(cr, layout)
        cr.restore()

    # ----- mouse ------------------------------------------------------------------
    def _on_motion(self, w, ev):
        lx, ly = self._to_logical(ev.x, ev.y)
        if self.press_item is not None and ev.state & Gdk.ModifierType.BUTTON1_MASK:
            if self.dragging is None and self.press_item.pinned and abs(lx - self.press_x) > 8:
                self.dragging = self.press_item
                self.press_item.pressed = False
            if self.dragging is not None:
                self._drag_update(lx, ly)
        self.ensure_tick()
        return False

    def _drag_update(self, x, y):
        it = self.dragging
        L = self._L or self._layout()
        self.drag_remove = y < L.pill_y - self.S * 1.6
        pinned = list(self.cfg['pinned'])
        if it.key not in pinned:
            return
        centers = [(o.key, x0 + w / 2) for o, x0, w in L.slots if o.pinned and o.target_presence > 0]
        keys = [k for k, _ in centers]
        if it.key not in keys:
            return
        idx = sum(1 for k, c in centers if k != it.key and c < x)
        cur = keys.index(it.key)
        if idx != cur:
            keys.pop(cur)
            keys.insert(idx, it.key)
            rest = [k for k in pinned if k not in keys]
            self.cfg.set('pinned', keys + rest, save=False)

    def _on_press(self, w, ev):
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return True
        lx, ly = self._to_logical(ev.x, ev.y)
        it = self.item_at(lx, ly)
        if self.stack.get_visible() and it is not self.stack.item:
            self.stack.hide_stack()
        self.preview.hide_preview()
        self._preview_block = it.key if it else None
        self.press_item = it
        self.press_x = lx
        self.press_active_xid = self._active_xid()   # before anything can shift focus
        if ev.button == 3:
            self.press_item = None
            self._popup_menu(it, ev)
        elif it is not None and ev.button == 1:
            it.pressed = True
            self.queue_draw()
        return True

    def _on_release(self, w, ev):
        it = self.press_item
        self.press_item = None
        if self.dragging is not None:
            d = self.dragging
            self.dragging = None
            if self.drag_remove:
                self.cfg.set('pinned', [p for p in self.cfg['pinned'] if p != d.key])
            else:
                self.cfg.save_later()
            self.drag_remove = False
            self.ensure_tick()
            return True
        if it is None:
            return True
        it.pressed = False
        self.queue_draw()
        if it is not self.item_at(*self._to_logical(ev.x, ev.y)):
            return True
        if ev.button == 1:
            if ev.state & Gdk.ModifierType.CONTROL_MASK:
                self.launch(it, ev.time, force_new=True)
            else:
                self.activate_item(it, ev.time)
        elif ev.button == 2:
            self.launch(it, ev.time, force_new=True)
        return True

    def _on_scroll(self, w, ev):
        it = self.item_at(*self._to_logical(ev.x, ev.y))
        if not it or not it.windows:
            return True
        d = 0
        if ev.direction == Gdk.ScrollDirection.UP:
            d = -1
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            d = 1
        elif ev.direction == Gdk.ScrollDirection.SMOOTH:
            ok, dx, dy = ev.get_scroll_deltas()
            d = 1 if dy > 0.3 else -1 if dy < -0.3 else 0
        if d:
            wins = it.windows
            ax = self._active_xid()
            idx = next((i for i, win in enumerate(wins) if win.get_xid() == ax), -1)
            nxt = wins[(idx + d) % len(wins)] if idx >= 0 else wins[0]
            t = ev.time or self._ts()
            if nxt.is_minimized():
                nxt.unminimize(t)
            nxt.activate(t)
        return True

    # ----- drag & drop from other apps ------------------------------------------------
    def _on_drag_motion(self, w, ctx, x, y, t):
        self.dnd_active = True
        self._dnd_leave_id = 0
        lx, ly = self._to_logical(x, y)
        self.cursor_target = lx
        if self.cursor_x is None or self.hover < 0.05:
            self.cursor_x = lx
        self.hover_target = 1.0
        it = self.item_at(lx, ly)
        if it is not None and not (it.kind == 'trash' or (it.kind == 'app' and it.info is not None)):
            it = None
        if it is not self.drop_item:
            self.drop_item = it
            self.queue_draw()
        action = Gdk.DragAction.MOVE if (it is not None and it.kind == 'trash') else Gdk.DragAction.COPY
        Gdk.drag_status(ctx, action, t)
        self.ensure_tick()
        return True

    def _on_drag_leave(self, w, ctx, t):
        # 'leave' also fires right before a drop, so clear the state a moment later
        def clear():
            self.dnd_active = False
            self.drop_item = None
            self.queue_draw()
            self.ensure_tick()
            return False
        GLib.timeout_add(150, clear)

    def _on_drag_drop(self, w, ctx, x, y, t):
        target = w.drag_dest_find_target(ctx, None)
        if target is None:
            return False
        self._drop_pos = self._to_logical(x, y)
        w.drag_get_data(ctx, target, t)
        return True

    def _on_drag_data(self, w, ctx, x, y, data, info, t):
        uris = [u for u in (data.get_uris() or []) if u]
        lx, ly = getattr(self, '_drop_pos', self._to_logical(x, y))
        ok = self.handle_drop(uris, lx, ly, t)
        Gtk.drag_finish(ctx, ok, False, t)
        self.drop_item = None
        self.queue_draw()

    def handle_drop(self, uris, lx, ly, t=0):
        """What dropping these URIs at logical (lx, ly) does. Returns True if handled."""
        if not uris:
            return False
        it = self.item_at(lx, ly)
        desktops = [u for u in uris if u.endswith('.desktop')]
        if it is not None and it.kind == 'trash':
            for u in uris:
                try:
                    Gio.File.new_for_uri(u).trash(None)
                except GLib.Error as e:
                    log('could not move to trash:', u, e.message)
            self._update_trash()
            return True
        if desktops and len(desktops) == len(uris) and (it is None or it.kind != 'app'
                                                        or not it.info or it.pinned):
            # pin the dropped applications where they were dropped
            L = self._L or self._layout()
            pinned_centers = [x0 + w / 2 for o, x0, w in L.slots if o.pinned and o.target_presence > 0]
            index = sum(1 for c in pinned_centers if c < lx)
            done = False
            for u in desktops:
                path = Gio.File.new_for_uri(u).get_path() or ''
                aid = os.path.basename(path)
                info = self.apps.get(aid) if aid else None
                if info is None and path:
                    try:
                        info = Gio.DesktopAppInfo.new_from_filename(path)
                    except TypeError:
                        info = None
                if info is None or not info.get_id():
                    continue
                self.add_pinned(info.get_id(), index)
                index += 1
                done = True
            return done
        if it is not None and it.kind == 'app' and it.info is not None:
            self.launch(it, t, files=uris)
            return True
        return False

    # ----- actions ------------------------------------------------------------------
    def activate_item(self, it, t):
        if it.kind != 'app':
            self._activate_special(it, t)
            return
        wins = list(it.windows)                       # current workspace only
        if not wins:
            self.launch(it, t)                        # never jump to another workspace
            return
        t = t or self._ts()
        focused = any(w.get_xid() == self.press_active_xid and not w.is_minimized() for w in wins)
        if focused:
            for w in wins:
                if not w.is_minimized():
                    w.minimize()
            return
        stacked = [w for w in self.screen.get_windows_stacked() if w in wins] or wins
        visible = [w for w in stacked if not w.is_minimized()]
        if visible:
            visible[-1].activate(t)
        else:
            for w in stacked:
                w.unminimize(t)
            stacked[-1].activate(t)

    def launch(self, it, t, force_new=False, action=None, files=None):
        info = it.info
        if info is None:
            return
        t = t or self._ts()
        ws = self.screen.get_active_workspace()
        ctx = Gdk.Display.get_default().get_app_launch_context()
        ctx.set_timestamp(t)
        if ws is not None:
            ctx.set_desktop(ws.get_number())
        if info.get_icon():
            ctx.set_icon(info.get_icon())
        if action is None and not files:
            running_anywhere = any(self.win_key.get(w.get_xid()) == it.key for w in self.screen.get_windows())
            if running_anywhere or force_new:
                action = new_window_action(info)
        try:
            with quiet_stderr():
                if action:
                    info.launch_action(action, ctx)
                elif files:
                    info.launch_uris(files, ctx)
                else:
                    info.launch([], ctx)
        except GLib.Error as e:
            log('launch failed:', it.key, e.message)
            return
        self.pending[it.key] = (time.monotonic(), ws.get_number() if ws is not None else None)
        it.launch_start = time.monotonic()
        self.ensure_tick()

    def _activate_special(self, it, t):
        t = t or self._ts()
        if it.kind == 'trash':
            self.open_uri('trash:///', t)
        elif it.kind == 'desktop':
            self.screen.toggle_showing_desktop(not self.screen.get_showing_desktop())
        elif it.kind == 'folder':
            a = self._popup_anchor(it)
            if a:
                self.preview.hide_preview()
                self.stack.toggle_for(it, a[0], a[1], self.mon, self.side)

    def open_uri(self, uri, t=None):
        ctx = Gdk.Display.get_default().get_app_launch_context()
        ctx.set_timestamp(t or self._ts())
        ws = self.screen.get_active_workspace()
        if ws is not None:
            ctx.set_desktop(ws.get_number())
        try:
            with quiet_stderr():
                Gio.AppInfo.launch_default_for_uri(uri, ctx)
        except GLib.Error as e:
            log('could not open', uri, e.message)

    def empty_trash(self):
        dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.NONE,
                                text=tr('Empty all items from the Trash?'))
        dlg.format_secondary_text(tr('{} item(s) will be permanently deleted. This cannot be undone.').format(self._trash_count))
        dlg.add_button(tr('Cancel'), Gtk.ResponseType.CANCEL)
        btn = dlg.add_button(tr('Empty Trash'), Gtk.ResponseType.OK)
        btn.get_style_context().add_class('destructive-action')
        dlg.set_keep_above(True)
        dlg.set_position(Gtk.WindowPosition.CENTER)
        resp = dlg.run()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK:
            return
        import threading

        def work():
            try:
                en = self._trash_file.enumerate_children('standard::name', Gio.FileQueryInfoFlags.NONE, None)
                for fi in en:
                    try:
                        self._trash_file.get_child(fi.get_name()).delete(None)
                    except GLib.Error as e:
                        log('could not delete from trash:', fi.get_name(), e.message)
            except GLib.Error as e:
                log('could not empty trash:', e.message)
            GLib.idle_add(lambda: (self._update_trash(), False)[1])
        threading.Thread(target=work, daemon=True).start()

    def add_pinned(self, key, index=None):
        pinned = [p for p in self.cfg['pinned'] if p != key]
        if index is None or index > len(pinned):
            index = len(pinned)
        pinned.insert(index, key)
        self.cfg.set('pinned', pinned)

    def new_separator_key(self):
        n = 1
        while f'{SPECIAL}separator:{n}' in self.cfg['pinned']:
            n += 1
        return f'{SPECIAL}separator:{n}'

    def activate_xid(self, xid, t=None):
        w = Wnck.Window.get(xid)
        if w is None:
            return
        t = t or self._ts()
        if w.is_minimized():
            w.unminimize(t)
        w.activate(t)

    def close_windows(self, it):
        t = self._ts()
        for w in list(it.windows):
            w.close(t)

    def toggle_pin(self, it):
        pinned = list(self.cfg['pinned'])
        if it.key in pinned:
            pinned.remove(it.key)
        elif it.info:
            pinned.append(it.key)
        self.cfg.set('pinned', pinned)

    # ----- context menu ---------------------------------------------------------------
    def _popup_menu(self, it, ev):
        i18n.refresh()
        m = Gtk.Menu()
        m.set_reserve_toggle_size(False)

        def add(label, cb, sensitive=True):
            mi = Gtk.MenuItem.new_with_label(label)
            mi.set_sensitive(sensitive)
            if cb:
                mi.connect('activate', lambda *a: cb())
            m.append(mi)
            return mi

        def sep():
            m.append(Gtk.SeparatorMenuItem())

        if it is not None and it.kind != 'app':
            if it.kind == 'trash':
                add(tr('Open Trash'), lambda: self.open_uri('trash:///'))
                add(tr('Empty Trash…'), self.empty_trash, sensitive=self._trash_count > 0)
                sep()
            elif it.kind == 'folder':
                add(tr('Open Folder'), lambda: self.open_uri(Gio.File.new_for_path(folder_path(it.key)).get_uri()))
                sep()
            elif it.kind == 'desktop':
                add(tr('Show Desktop'), lambda: self._activate_special(it, self._ts()))
                sep()
            add(tr('Remove from Dock'), lambda: self.cfg.set('pinned', [p for p in self.cfg['pinned'] if p != it.key]))
            sep()
        elif it is not None:
            wins = it.windows
            if len(wins) > 1:
                for w in wins:
                    title = w.get_name() or it.name
                    if len(title) > 48:
                        title = title[:46] + '…'
                    add(title, lambda x=w.get_xid(): self.activate_xid(x))
                sep()
            if it.info:
                add(tr('New Window'), lambda: self.launch(it, self._ts(), force_new=True))
                nw = new_window_action(it.info)
                for a in it.info.list_actions() or []:
                    if a == nw:
                        continue
                    add(it.info.get_action_name(a), lambda a=a: self.launch(it, self._ts(), action=a))
                sep()
                add(tr('Unpin from Dock') if it.pinned else tr('Pin to Dock'), lambda: self.toggle_pin(it))
            if wins:
                n = len(wins)
                add(tr('Close Window') if n == 1 else tr('Close All {} Windows').format(n), lambda: self.close_windows(it))
            sep()
        if it is None:
            sub = Gtk.Menu()
            have = set(self.cfg['pinned'])
            for label, fn, ok in (
                    ('Application…', lambda: self.open_settings('items', add_app=True), True),
                    ('Trash', lambda: self.add_pinned(SPECIAL + 'trash'), SPECIAL + 'trash' not in have),
                    ('Show Desktop', lambda: self.add_pinned(SPECIAL + 'desktop'), SPECIAL + 'desktop' not in have),
                    ('Separator', lambda: self.add_pinned(self.new_separator_key()), True),
                    ('Folder…', lambda: self.open_settings('items', add_folder=True), True)):
                mi = Gtk.MenuItem.new_with_label(tr(label))
                mi.set_sensitive(ok)
                mi.connect('activate', lambda w, fn=fn: fn())
                sub.append(mi)
            top = Gtk.MenuItem.new_with_label(tr('Add to Dock'))
            top.set_submenu(sub)
            m.append(top)
            sep()
        add(tr('Dock Settings…'), self.open_settings)
        if it is None:
            add(tr('Quit WaveDock'), self.app.quit)

        def on_deactivate(menu):
            self.menu_open = False
            self._leave_since = None
            self.ensure_tick()
        m.connect('deactivate', on_deactivate)
        m.show_all()
        self._menu = m
        self.menu_open = True

        slot = self._slot_of(it) if it else None
        L = self._L or self._layout()
        if slot:
            x0, w = slot
            lr = (x0, self.H - self.margin - self.ind_h - w, max(1, w), 1)
        else:
            lr = (self._to_logical(ev.x, ev.y)[0], L.pill_y, 1, 1)
        rx, ry, rw, rh = self._map_rect(*lr)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(rx), int(ry), max(1, int(rw)), max(1, int(rh))
        anchor, menu_anchor = {'left': (Gdk.Gravity.EAST, Gdk.Gravity.WEST),
                               'right': (Gdk.Gravity.WEST, Gdk.Gravity.EAST)}.get(
                                   self.side, (Gdk.Gravity.NORTH, Gdk.Gravity.SOUTH))
        m.popup_at_rect(self.get_window(), rect, anchor, menu_anchor, ev)

    # ----- settings ------------------------------------------------------------------
    def activate_nth(self, n, t=0):
        """Keyboard shortcut / --activate N: act like a click on the n-th item (1-based)."""
        items = [it for it in self.items if it.target_presence > 0 and it.kind != 'separator']
        if not 1 <= n <= len(items):
            return
        self.press_active_xid = self._active_xid()
        if self.cfg['hide_mode'] != 'never' and not self.shown:
            self.peek_until = time.monotonic() + 0.9      # flash the dock as feedback
            self.ensure_tick()
        self.activate_item(items[n - 1], t or self._ts())

    def retire(self):
        """An extra dock whose screen is gone, or no longer wanted."""
        self._gone = True
        self.cfg.disconnect(self._on_cfg)
        self._report_tab()
        self.destroy()

    def open_settings(self, page=None, add_app=False, add_folder=False):
        if self.screen_name:
            return self.app.dock.open_settings(page, add_app, add_folder)
        if self.settings_win is None:
            self.settings_win = SettingsWindow(self)
            self.force_show += 1

            def gone(*a):
                self.settings_win = None
                self.force_show = max(0, self.force_show - 1)
                self._leave_since = None
                self.ensure_tick()
            self.settings_win.connect('destroy', gone)
        self.settings_win.present()
        if page:
            self.settings_win.show_page(page)
        if add_app:
            GLib.idle_add(lambda: (self.settings_win and self.settings_win._pick_app(), False)[1])
        if add_folder:
            GLib.idle_add(lambda: (self.settings_win and self.settings_win._pick_folder(), False)[1])
        self.ensure_tick()


# --------------------------------------------------------------------------- window previews

def capture_window(xid):
    """Snapshot of a window's current contents (works for covered windows thanks to the
    compositor; minimized windows are unmapped and return None)."""
    disp = Gdk.Display.get_default()
    disp.error_trap_push()
    pb = None
    try:
        gw = GdkX11.X11Window.foreign_new_for_display(disp, xid)
        if gw is not None:
            w, h = gw.get_width(), gw.get_height()
            if w > 1 and h > 1:
                pb = Gdk.pixbuf_get_from_window(gw, 0, 0, w, h)
    except Exception:
        pb = None
    finally:
        disp.error_trap_pop_ignored()
    return pb


class PreviewPopup(Gtk.Window):
    """Thumbnails of an app's windows on this workspace, shown above its dock icon."""
    TW, TH = 224, 140          # thumbnail box (logical px)
    PAD, GAP, TITLE_H, CARD_PAD = 10, 8, 26, 8

    def __init__(self, dock):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.dock = dock
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK |
                        Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect('draw', self._draw)
        self.connect('motion-notify-event', self._motion)
        self.connect('button-press-event', lambda *a: True)
        self.connect('button-release-event', self._release)
        self.connect('leave-notify-event', self._leave)
        self.item = None
        self.cards = []            # dicts: xid, title, thumb (pixbuf|None), minimized, active
        self.thumbs = {}           # xid -> last good scaled thumbnail
        self.hover = -1
        self.hover_close = False
        self.rect = None           # (x, y, w, h) in root coordinates
        self.k = 1.0               # shrink factor when many windows
        self._anchor = None
        self._refresh_id = 0

    # --- public
    def contains(self, x, y):
        r = self.rect
        if not (self.get_visible() and r):
            return False
        # include the small gap towards the icons so travelling to it doesn't close it
        side = self._anchor[3] if self._anchor else 'bottom'
        x0, y0, x1, y1 = r[0], r[1], r[0] + r[2], r[1] + r[3]
        if side == 'left':
            x0 -= 14
        elif side == 'right':
            x1 += 14
        else:
            y1 += 14
        return x0 <= x < x1 and y0 <= y < y1

    def show_for(self, item, ax, ay, mon, side='bottom'):
        self.item = item
        self._anchor = (ax, ay, mon, side)
        self.hover, self.hover_close = -1, False
        self._rebuild_cards(capture=True)
        if not self.cards:
            self.hide_preview()
            return
        self._place()
        self.show()
        self.queue_draw()
        if not self._refresh_id:
            self._refresh_id = GLib.timeout_add(1500, self._refresh)

    def hide_preview(self):
        if self._refresh_id:
            GLib.source_remove(self._refresh_id)
            self._refresh_id = 0
        self.item = None
        self.cards = []
        self.rect = None
        self.hover = -1
        if self.get_visible():
            self.hide()
            self.dock.queue_draw()

    def sync(self):
        """The app's windows changed (opened/closed/moved)."""
        if not self.item:
            return
        self._rebuild_cards(capture=False)
        if not self.cards:
            self.hide_preview()
        else:
            self._place()
            self.queue_draw()

    # --- internals
    def _refresh(self):
        if not self.get_visible() or self.item is None:
            self._refresh_id = 0
            return False
        self._rebuild_cards(capture=True)
        if not self.cards:
            self._refresh_id = 0
            self.hide_preview()
            return False
        self._place()
        self.queue_draw()
        return True

    def _rebuild_cards(self, capture):
        scale = self.get_scale_factor()
        active = self.dock.screen.get_active_window()
        active_xid = active.get_xid() if active else None
        cards = []
        for w in self.item.windows:
            xid = w.get_xid()
            mini = w.is_minimized()
            if capture and not mini:
                pb = capture_window(xid)
                if pb is not None:
                    bw, bh = self.TW * scale, self.TH * scale
                    f = min(bw / pb.get_width(), bh / pb.get_height(), 1.0)
                    self.thumbs[xid] = pb.scale_simple(max(1, int(pb.get_width() * f)),
                                                       max(1, int(pb.get_height() * f)),
                                                       GdkPixbuf.InterpType.BILINEAR)
            cards.append({'xid': xid, 'title': w.get_name() or self.item.name,
                          'thumb': self.thumbs.get(xid), 'minimized': mini,
                          'active': xid == active_xid and not mini})
        self.cards = cards
        live = {c['xid'] for c in cards}
        for x in [x for x in self.thumbs if x not in live and Wnck.Window.get(x) is None]:
            del self.thumbs[x]
        if self.hover >= len(cards):
            self.hover = -1

    def _card_size(self):
        k = self.k
        return (self.TW * k + 2 * self.CARD_PAD, self.TITLE_H + self.TH * k + self.CARD_PAD + 4)

    def _place(self):
        ax, ay, mon, side = self._anchor
        n = len(self.cards)
        self.k = 1.0
        full = 2 * self.PAD + n * (self.TW + 2 * self.CARD_PAD) + (n - 1) * self.GAP
        avail = mon.width - 24 if side == 'bottom' else mon.width - 260
        if full > avail:
            self.k = max(0.35, (avail - 2 * self.PAD - (n - 1) * self.GAP - n * 2 * self.CARD_PAD) / (n * self.TW))
        cw, ch = self._card_size()
        W = int(2 * self.PAD + n * cw + (n - 1) * self.GAP)
        H = int(2 * self.PAD + ch)
        if side == 'left':
            x = int(ax)
            y = int(clamp(ay - H / 2, mon.y + 8, mon.y + mon.height - H - 8))
        elif side == 'right':
            x = int(ax - W)
            y = int(clamp(ay - H / 2, mon.y + 8, mon.y + mon.height - H - 8))
        else:
            x = int(clamp(ax - W / 2, mon.x + 8, mon.x + mon.width - W - 8))
            y = int(max(mon.y + 8, ay - H))
        self.rect = (x, y, W, H)
        self.resize(W, H)
        self.move(x, y)

    def _hit(self, x, y):
        cw, ch = self._card_size()
        for i in range(len(self.cards)):
            x0 = self.PAD + i * (cw + self.GAP)
            y0 = self.PAD
            if x0 <= x < x0 + cw and y0 <= y < y0 + ch:
                bx, by = x0 + cw - 15, y0 + 13
                return i, (x - bx) ** 2 + (y - by) ** 2 <= 11 ** 2
        return -1, False

    def _motion(self, w, ev):
        h = self._hit(ev.x, ev.y)
        if h != (self.hover, self.hover_close):
            self.hover, self.hover_close = h
            self.queue_draw()
        return True

    def _leave(self, w, ev):
        if ev.detail != Gdk.NotifyType.INFERIOR:
            self.hover, self.hover_close = -1, False
            self.queue_draw()
        return True

    def _release(self, w, ev):
        i, on_close = self._hit(ev.x, ev.y)
        if i < 0:
            return True
        xid = self.cards[i]['xid']
        t = ev.time or self.dock._ts()
        win = Wnck.Window.get(xid)
        if win is None:
            self.sync()
            return True
        if on_close or ev.button == 2:
            win.close(t)
            GLib.timeout_add(300, lambda: (self.sync(), False)[1])
        elif ev.button == 1:
            item = self.item
            self.hide_preview()
            self.dock._preview_block = item.key if item else None
            self.dock.activate_xid(xid, t)
        return True

    def _draw(self, w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if not self.cards or not self.rect:
            return False
        W, H = self.rect[2], self.rect[3]
        dark = self.dock.is_dark()
        fg = (1, 1, 1) if dark else (0.1, 0.1, 0.12)
        rounded_rect(cr, 0.5, 0.5, W - 1, H - 1, 14)
        cr.set_source_rgba(*((0.105, 0.11, 0.125, 0.95) if dark else (0.97, 0.97, 0.98, 0.97)))
        cr.fill_preserve()
        cr.set_source_rgba(*fg, 0.10 if dark else 0.14)
        cr.set_line_width(1)
        cr.stroke()

        scale = self.get_scale_factor()
        accent = self.dock._accent()
        cw, ch = self._card_size()
        tw, th = self.TW * self.k, self.TH * self.k
        fd = Pango.FontDescription.from_string(Gtk.Settings.get_default().props.gtk_font_name or 'Sans 10')
        for i, c in enumerate(self.cards):
            x0 = self.PAD + i * (cw + self.GAP)
            y0 = self.PAD
            hov = i == self.hover
            if hov:
                rounded_rect(cr, x0, y0, cw, ch, 10)
                cr.set_source_rgba(*fg, 0.09 if dark else 0.07)
                cr.fill()
            # title
            layout = self.create_pango_layout(c['title'])
            layout.set_font_description(fd)
            layout.set_width(int((cw - 2 * self.CARD_PAD - (22 if hov else 0)) * Pango.SCALE))
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            cr.move_to(x0 + self.CARD_PAD, y0 + 5)
            cr.set_source_rgba(*fg, 0.92)
            PangoCairo.show_layout(cr, layout)
            # thumbnail
            bx, by = x0 + self.CARD_PAD, y0 + self.TITLE_H
            pb = c['thumb']
            alpha = 0.5 if c['minimized'] else 1.0
            if pb is not None:
                pw, ph = pb.get_width() / scale, pb.get_height() / scale
                f = min(tw / pw, th / ph, 1.0)
                dw, dh = pw * f, ph * f
                dx, dy = bx + (tw - dw) / 2, by + (th - dh) / 2
                cr.save()
                rounded_rect(cr, dx, dy, dw, dh, 6)
                cr.clip()
                cr.translate(dx, dy)
                cr.scale(f / scale, f / scale)
                Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
                cr.get_source().set_filter(cairo.FILTER_GOOD)
                cr.paint_with_alpha(alpha)
                cr.restore()
                rounded_rect(cr, dx + 0.5, dy + 0.5, dw - 1, dh - 1, 6)
                cr.set_source_rgba(1, 1, 1, 0.10)
                cr.stroke()
            else:                       # minimized and never seen: show the app icon
                rounded_rect(cr, bx, by, tw, th, 6)
                cr.set_source_rgba(*fg, 0.05)
                cr.fill()
                size = int(min(64, th * 0.55))
                ent = self.dock.icons.get(self.item, size, scale) if self.item else None
                if ent:
                    surf, iw, ih = ent
                    cr.set_source_surface(surf, bx + (tw - iw) / 2, by + (th - ih) / 2)
                    cr.paint_with_alpha(0.8)
            if c['minimized']:
                tag = self.create_pango_layout('Minimized')
                small = fd.copy()
                small.set_size(int(small.get_size() * 0.85))
                tag.set_font_description(small)
                lw, lh = tag.get_pixel_size()
                tx, ty = bx + (tw - lw - 14) / 2, by + th - lh - 12
                rounded_rect(cr, tx, ty, lw + 14, lh + 6, (lh + 6) / 2)
                cr.set_source_rgba(0, 0, 0, 0.55)
                cr.fill()
                cr.move_to(tx + 7, ty + 3)
                cr.set_source_rgba(1, 1, 1, 0.9)
                PangoCairo.show_layout(cr, tag)
            if c['active']:
                rounded_rect(cr, x0 + cw / 2 - 14, y0 + ch - 4, 28, 3, 1.5)
                cr.set_source_rgb(*accent)
                cr.fill()
            if hov:                     # close button
                bx2, by2 = x0 + cw - 15, y0 + 13
                cr.arc(bx2, by2, 9, 0, 2 * math.pi)
                if self.hover_close:
                    cr.set_source_rgba(0.9, 0.3, 0.3, 0.95)
                else:
                    cr.set_source_rgba(*fg, 0.16)
                cr.fill()
                cr.set_source_rgba(*((1, 1, 1) if (dark or self.hover_close) else fg), 0.95)
                cr.set_line_width(1.6)
                d = 3.6
                cr.move_to(bx2 - d, by2 - d)
                cr.line_to(bx2 + d, by2 + d)
                cr.move_to(bx2 + d, by2 - d)
                cr.line_to(bx2 - d, by2 + d)
                cr.stroke()
        return False


# --------------------------------------------------------------------------- folder stacks

class StackPopup(Gtk.Window):
    """Grid of the most recent files in a pinned folder (like a macOS stack)."""
    COLS, CELL_W, CELL_H, ICON, PAD, HEADER, FOOTER, MAXN = 5, 100, 96, 48, 12, 34, 36, 20

    def __init__(self, dock):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.dock = dock
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK |
                        Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect('draw', self._draw)
        self.connect('motion-notify-event', self._motion)
        self.connect('button-press-event', lambda *a: True)
        self.connect('button-release-event', self._release)
        self.connect('leave-notify-event', lambda *a: (setattr(self, 'hover', -1), self.queue_draw(), True)[2])
        self.item = None
        self.entries = []
        self.hover = -1             # cell index, or -2 for the "Open in Files" footer
        self.rect = None
        self._anchor = None

    def contains(self, x, y):
        r = self.rect
        if not (self.get_visible() and r):
            return False
        side = self._anchor[3] if self._anchor else 'bottom'
        x0, y0, x1, y1 = r[0], r[1], r[0] + r[2], r[1] + r[3]
        if side == 'left':
            x0 -= 14
        elif side == 'right':
            x1 += 14
        else:
            y1 += 14
        return x0 <= x < x1 and y0 <= y < y1

    def toggle_for(self, item, ax, ay, mon, side):
        if self.get_visible() and self.item is item:
            self.hide_stack()
        else:
            self.show_for(item, ax, ay, mon, side)

    def hide_stack(self):
        self.item = None
        self.entries = []
        self.rect = None
        self.hover = -1
        if self.get_visible():
            self.hide()

    def show_for(self, item, ax, ay, mon, side):
        self.item = item
        self._anchor = (ax, ay, mon, side)
        self.entries = self._load(folder_path(item.key))
        self._place()
        self.show()
        self.queue_draw()

    def _load(self, path):
        scale = self.get_scale_factor()
        theme = Gtk.IconTheme.get_default()
        out = []
        try:
            en = Gio.File.new_for_path(path).enumerate_children(
                'standard::name,standard::display-name,standard::icon,standard::is-hidden,'
                'standard::is-backup,time::modified,thumbnail::path', Gio.FileQueryInfoFlags.NONE, None)
            infos = [fi for fi in en if not fi.get_is_hidden() and not fi.get_is_backup()]
        except GLib.Error as e:
            log('cannot read folder', path, e.message)
            infos = []
        infos.sort(key=lambda fi: fi.get_attribute_uint64('time::modified'), reverse=True)
        for fi in infos[:self.MAXN]:
            pb = None
            thumb = fi.get_attribute_byte_string('thumbnail::path')
            if thumb:
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_size(thumb, self.ICON * scale, self.ICON * scale)
                except GLib.Error:
                    pb = None
            if pb is None and fi.get_icon() is not None:
                ii = theme.lookup_by_gicon_for_scale(fi.get_icon(), self.ICON, scale, Gtk.IconLookupFlags.FORCE_SIZE)
                try:
                    pb = ii.load_icon() if ii else None
                except GLib.Error:
                    pb = None
            out.append({'uri': Gio.File.new_for_path(os.path.join(path, fi.get_name())).get_uri(),
                        'name': fi.get_display_name(), 'pixbuf': pb})
        return out

    def _grid(self):
        n = max(1, len(self.entries))
        cols = min(self.COLS, n)
        rows = (n + cols - 1) // cols
        return cols, rows

    def _place(self):
        ax, ay, mon, side = self._anchor
        cols, rows = self._grid()
        W = 2 * self.PAD + cols * self.CELL_W
        W = max(W, 260)
        H = 2 * self.PAD + self.HEADER + rows * self.CELL_H + self.FOOTER
        if not self.entries:
            H = 2 * self.PAD + self.HEADER + 50 + self.FOOTER
        if side == 'left':
            x, y = ax, clamp(ay - H / 2, mon.y + 8, mon.y + mon.height - H - 8)
        elif side == 'right':
            x, y = ax - W, clamp(ay - H / 2, mon.y + 8, mon.y + mon.height - H - 8)
        else:
            x, y = clamp(ax - W / 2, mon.x + 8, mon.x + mon.width - W - 8), max(mon.y + 8, ay - H)
        self.rect = (int(x), int(y), int(W), int(H))
        self.resize(int(W), int(H))
        self.move(int(x), int(y))

    def _cell_origin(self, i):
        cols, _ = self._grid()
        W = self.rect[2]
        gx = (W - cols * self.CELL_W) / 2
        return gx + (i % cols) * self.CELL_W, self.PAD + self.HEADER + (i // cols) * self.CELL_H

    def _hit(self, x, y):
        if not self.rect:
            return -1
        if y >= self.rect[3] - self.PAD - self.FOOTER + 4:
            return -2
        for i in range(len(self.entries)):
            cx, cy = self._cell_origin(i)
            if cx <= x < cx + self.CELL_W and cy <= y < cy + self.CELL_H:
                return i
        return -1

    def _motion(self, w, ev):
        h = self._hit(ev.x, ev.y)
        if h != self.hover:
            self.hover = h
            self.queue_draw()
        return True

    def _release(self, w, ev):
        h = self._hit(ev.x, ev.y)
        item = self.item
        if h == -2 and item:
            self.hide_stack()
            self.dock.open_uri(Gio.File.new_for_path(folder_path(item.key)).get_uri(), ev.time)
        elif h >= 0:
            uri = self.entries[h]['uri']
            self.hide_stack()
            self.dock.open_uri(uri, ev.time)
        return True

    def _draw(self, w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if not self.rect or not self.item:
            return False
        W, H = self.rect[2], self.rect[3]
        dark = self.dock.is_dark()
        fg = (1, 1, 1) if dark else (0.1, 0.1, 0.12)
        rounded_rect(cr, 0.5, 0.5, W - 1, H - 1, 14)
        cr.set_source_rgba(*((0.105, 0.11, 0.125, 0.96) if dark else (0.97, 0.97, 0.98, 0.97)))
        cr.fill_preserve()
        cr.set_source_rgba(*fg, 0.12)
        cr.set_line_width(1)
        cr.stroke()
        font = Gtk.Settings.get_default().props.gtk_font_name or 'Sans 10'
        title = self.create_pango_layout(self.item.name)
        fd = Pango.FontDescription.from_string(font)
        fd.set_weight(Pango.Weight.BOLD)
        title.set_font_description(fd)
        title.set_width(int((W - 2 * self.PAD) * Pango.SCALE))
        title.set_ellipsize(Pango.EllipsizeMode.END)
        cr.move_to(self.PAD + 4, self.PAD + 4)
        cr.set_source_rgba(*fg, 0.95)
        PangoCairo.show_layout(cr, title)
        small = Pango.FontDescription.from_string(font)
        small.set_size(int(small.get_size() * 0.9))
        scale = self.get_scale_factor()
        if not self.entries:
            empty = self.create_pango_layout(tr('This folder is empty'))
            empty.set_font_description(small)
            ew, eh = empty.get_pixel_size()
            cr.move_to((W - ew) / 2, self.PAD + self.HEADER + 14)
            cr.set_source_rgba(*fg, 0.6)
            PangoCairo.show_layout(cr, empty)
        for i, e in enumerate(self.entries):
            cx, cy = self._cell_origin(i)
            if i == self.hover:
                rounded_rect(cr, cx + 3, cy, self.CELL_W - 6, self.CELL_H - 4, 10)
                cr.set_source_rgba(*fg, 0.10)
                cr.fill()
            pb = e['pixbuf']
            if pb is not None:
                pw, ph = pb.get_width() / scale, pb.get_height() / scale
                cr.save()
                cr.translate(cx + (self.CELL_W - pw) / 2, cy + 6 + (self.ICON - ph) / 2)
                cr.scale(1 / scale, 1 / scale)
                Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
                cr.paint()
                cr.restore()
            lay = self.create_pango_layout(e['name'])
            lay.set_font_description(small)
            lay.set_width(int((self.CELL_W - 10) * Pango.SCALE))
            lay.set_wrap(Pango.WrapMode.WORD_CHAR)
            lay.set_ellipsize(Pango.EllipsizeMode.END)
            lay.set_height(-2)
            lay.set_alignment(Pango.Alignment.CENTER)
            cr.move_to(cx + 5, cy + self.ICON + 12)
            cr.set_source_rgba(*fg, 0.9)
            PangoCairo.show_layout(cr, lay)
        # footer
        fy = H - self.PAD - self.FOOTER + 6
        if self.hover == -2:
            rounded_rect(cr, self.PAD, fy, W - 2 * self.PAD, self.FOOTER - 6, 8)
            cr.set_source_rgba(*fg, 0.10)
            cr.fill()
        foot = self.create_pango_layout(tr('Open in Files') + '  ›')
        foot.set_font_description(small)
        fw, fh = foot.get_pixel_size()
        cr.move_to((W - fw) / 2, fy + (self.FOOTER - 6 - fh) / 2)
        cr.set_source_rgba(*self.dock._accent(), 1.0)
        PangoCairo.show_layout(cr, foot)
        return False


# --------------------------------------------------------------------------- shortcuts

SHORTCUT_MODS = [('<Super>', 'Super'), ('<Super><Alt>', 'Super + Alt'),
                 ('<Primary><Alt>', 'Ctrl + Alt'), ('<Primary><Super>', 'Ctrl + Super')]


class Shortcuts:
    """Optional global hotkeys <mod>1..9 → the dock's 1st..9th item (needs libkeybinder)."""
    def __init__(self, dock):
        self.dock = dock
        self.bound = []
        self.failed = []
        self.kb = None
        try:
            gi.require_version('Keybinder', '3.0')
            from gi.repository import Keybinder
            Keybinder.init()
            self.kb = Keybinder
        except (ValueError, ImportError):
            self.kb = None

    @property
    def available(self):
        return self.kb is not None

    def apply(self):
        self.unbind_all()
        if not self.dock.cfg['shortcuts'] or self.kb is None:
            return
        mod = self.dock.cfg['shortcut_mod']
        for n in range(1, 10):
            key = f'{mod}{n}'
            try:
                ok = self.kb.bind(key, self._fire, n)
            except Exception:
                ok = False
            (self.bound if ok else self.failed).append(key)

    def unbind_all(self):
        for key in self.bound:
            try:
                self.kb.unbind(key)
            except Exception:
                pass
        self.bound, self.failed = [], []

    def _fire(self, keystring, n):
        self.dock.activate_nth(n, self.kb.get_current_event_time())


# --------------------------------------------------------------------------- update notice

REPO = 'papersciencemind-maker/wavedock'
RELEASES_API = f'https://api.github.com/repos/{REPO}/releases/latest'
RELEASES_PAGE = f'https://github.com/{REPO}/releases/latest'
HOMEPAGE = f'https://github.com/{REPO}'


def version_tuple(v):
    import re
    return tuple(int(x) for x in re.findall(r'\d+', v or '')[:3]) or (0,)


class UpdateChecker:
    """Once a day asks GitHub for the latest release (sends nothing but a plain request)."""
    def __init__(self, app):
        self.app = app
        self.latest = None
        self.status = ''
        self.busy = False
        self.listeners = []
        GLib.timeout_add_seconds(45, self._maybe_check)
        GLib.timeout_add_seconds(3 * 3600, self._maybe_check)

    def _maybe_check(self):
        cfg = self.app.cfg
        if cfg['check_updates'] and time.time() - float(cfg['last_update_check'] or 0) > 20 * 3600:
            self.check()
        return True

    def check(self):
        if self.busy:
            return
        self.busy = True
        self.status = tr('Checking…')
        self._notify_listeners()
        import threading
        import urllib.request

        def work():
            tag, err = None, None
            try:
                req = urllib.request.Request(RELEASES_API, headers={
                    'User-Agent': f'WaveDock/{__version__}', 'Accept': 'application/vnd.github+json'})
                with urllib.request.urlopen(req, timeout=15) as r:
                    tag = json.load(r).get('tag_name')
            except Exception as e:
                err = str(e)
            GLib.idle_add(self._done, tag, err)
        threading.Thread(target=work, daemon=True).start()

    def _done(self, tag, err):
        self.busy = False
        cfg = self.app.cfg
        if err or not tag:
            self.status = tr('Could not check for updates (offline?)')
        else:
            cfg.set('last_update_check', time.time())
            self.latest = tag.lstrip('v')
            if version_tuple(self.latest) > version_tuple(__version__):
                self.status = tr('WaveDock {} is available').format(self.latest)
                if cfg['notified_version'] != self.latest:
                    n = Gio.Notification.new(self.status)
                    n.set_body(tr('You have {}. Click to open the download page.').format(__version__))
                    n.set_default_action('app.open-releases')
                    n.add_button(tr('Download'), 'app.open-releases')
                    self.app.send_notification('wavedock-update', n)
                    cfg.set('notified_version', self.latest)
            else:
                self.status = tr('You have the latest version ({})').format(__version__)
        self._notify_listeners()
        return False

    def update_available(self):
        return bool(self.latest) and version_tuple(self.latest) > version_tuple(__version__)

    def _notify_listeners(self):
        for cb in list(self.listeners):
            cb()


def open_url(url):
    try:
        with quiet_stderr():
            Gio.AppInfo.launch_default_for_uri(url, None)
    except GLib.Error as e:
        log('could not open', url, e.message)


# --------------------------------------------------------------------------- settings window

def launcher_command():
    exe = shutil.which('wavedock')
    return exe or f'python3 {shlex.quote(os.path.abspath(__file__))}'


def autostart_enabled():
    try:
        kf = GLib.KeyFile()
        kf.load_from_file(AUTOSTART_FILE, GLib.KeyFileFlags.NONE)
        for key in ('Hidden', 'X-GNOME-Autostart-enabled'):
            try:
                v = kf.get_boolean('Desktop Entry', key)
                if (key == 'Hidden' and v) or (key != 'Hidden' and not v):
                    return False
            except GLib.Error:
                pass
        return True
    except GLib.Error:
        return False


def set_autostart(on):
    if on:
        os.makedirs(os.path.dirname(AUTOSTART_FILE), exist_ok=True)
        with open(AUTOSTART_FILE, 'w') as f:
            f.write('[Desktop Entry]\nType=Application\nName=WaveDock\n'
                    'Comment=Workspace-aware dock\n'
                    f'Exec={launcher_command()}\n'
                    'Icon=wavedock\nX-GNOME-Autostart-enabled=true\n'
                    'X-GNOME-Autostart-Delay=3\nNoDisplay=false\n')
    else:
        try:
            os.remove(AUTOSTART_FILE)
        except FileNotFoundError:
            pass



class SettingsWindow(Gtk.Window):
    def __init__(self, dock):
        i18n.refresh()
        super().__init__(title=tr('WaveDock Settings'))
        self.dock = dock
        self.cfg = dock.cfg
        self.set_application(dock.app)
        self.set_default_size(620, 700)
        self.set_position(Gtk.WindowPosition.CENTER)
        theme = Gtk.IconTheme.get_default()
        self.set_icon_name('wavedock' if theme.has_icon('wavedock') else 'preferences-system-windows')

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(outer)
        self.nb = Gtk.Notebook()
        self.nb.set_vexpand(True)
        outer.pack_start(self.nb, True, True, 0)
        self._pages = {}
        self._build_behavior()
        self._build_appearance()
        self._build_items()
        self._build_shortcuts()
        self._build_about()

        bar = Gtk.Box(spacing=8)
        for m in ('top', 'bottom', 'start', 'end'):
            getattr(bar, f'set_margin_{m}')(12)
        reset = Gtk.Button.new_with_label(tr('Restore Defaults'))
        reset.set_tooltip_text(tr('Reset every setting except your dock items'))
        reset.connect('clicked', lambda b: self._reset())
        close = Gtk.Button.new_with_label(tr('Close'))
        close.get_style_context().add_class('suggested-action')
        close.connect('clicked', lambda b: self.destroy())
        bar.pack_start(reset, False, False, 0)
        bar.pack_end(close, False, False, 0)
        outer.pack_start(Gtk.Separator(), False, False, 0)
        outer.pack_start(bar, False, False, 0)

        self._cfg_cb = self._on_cfg
        self.cfg.connect(self._cfg_cb)
        self._upd_cb = self._update_about
        dock.app.updates.listeners.append(self._upd_cb)

        def cleanup(*a):
            self.cfg.disconnect(self._cfg_cb)
            if self._upd_cb in dock.app.updates.listeners:
                dock.app.updates.listeners.remove(self._upd_cb)
        self.connect('destroy', cleanup)
        self.show_all()

    def show_page(self, name):
        if name in self._pages:
            self.nb.set_current_page(self._pages[name])

    # ----- builders
    def _page(self, name, title):
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        for m in ('top', 'bottom', 'start', 'end'):
            getattr(body, f'set_margin_{m}')(20)
        sw.add(body)
        self._pages[name] = self.nb.append_page(sw, Gtk.Label(label=tr(title)))
        return body

    def _section(self, body, title):
        lbl = Gtk.Label(xalign=0)
        lbl.set_markup(f'<b>{GLib.markup_escape_text(tr(title))}</b>')
        body.pack_start(lbl, False, False, 0)
        g = Gtk.Grid(column_spacing=16, row_spacing=10)
        g.set_margin_start(12)
        body.pack_start(g, False, False, 0)
        g._row = 0
        return g

    @staticmethod
    def _no_scroll(widget):
        """GTK changes combo boxes and sliders when the wheel turns over them, so scrolling
        the page silently changed settings. Let the wheel scroll the page instead."""
        def on_scroll(w, ev):
            w.stop_emission_by_name('scroll-event')
            return False          # carries on to the page's ScrolledWindow
        widget.connect('scroll-event', on_scroll)

    def _row(self, g, text, widget, tip=None):
        lbl = Gtk.Label(label=tr(text), xalign=0, hexpand=True)
        lbl.set_line_wrap(True)
        if tip:
            lbl.set_tooltip_text(tr(tip))
            widget.set_tooltip_text(tr(tip))
        g.attach(lbl, 0, g._row, 1, 1)
        g.attach(widget, 1, g._row, 1, 1)
        g._row += 1
        widget._row_label = lbl
        return widget

    @staticmethod
    def _show_row(widget, visible):
        """Show or hide a whole settings row (its label too). Hidden rows stay hidden when the
        window is first shown."""
        for w in (widget, getattr(widget, '_row_label', None)):
            if w is None:
                continue
            w.set_no_show_all(not visible)
            if visible:
                w.show_all()
            else:
                w.hide()

    def _hint(self, g, markup):
        lbl = Gtk.Label(xalign=0)
        lbl.set_line_wrap(True)
        lbl.set_max_width_chars(70)
        lbl.set_markup(f'<small>{tr(markup)}</small>')
        lbl.get_style_context().add_class('dim-label')
        g.attach(lbl, 0, g._row, 2, 1)
        g._row += 1
        return lbl

    def _switch(self, g, text, key, tip=None):
        s = Gtk.Switch(halign=Gtk.Align.END, valign=Gtk.Align.CENTER)
        s.set_active(bool(self.cfg[key]))
        s.connect('notify::active', lambda s, p: self.cfg.set(key, s.get_active()))
        return self._row(g, text, s, tip)

    def _combo(self, g, text, key, choices, tip=None):
        c = Gtk.ComboBoxText(halign=Gtk.Align.END)
        for cid, cname in choices:
            c.append(cid, tr(cname))
        c.set_active_id(self.cfg[key])
        self._no_scroll(c)
        c.connect('changed', lambda c: c.get_active_id() is not None and self.cfg.set(key, c.get_active_id()))
        return self._row(g, text, c, tip)

    def _scale(self, g, text, key, lo, hi, step, fmt, integer=False):
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        sc.set_size_request(260, -1)
        sc.set_value(self.cfg[key])
        sc.set_value_pos(Gtk.PositionType.RIGHT)
        self._no_scroll(sc)
        sc.connect('format-value', lambda s, v: fmt(v))

        def changed(s):
            v = s.get_value()
            self.cfg.set(key, int(round(v)) if integer else round(v, 2))
        sc.connect('value-changed', changed)
        return self._row(g, text, sc)

    def _color(self, g, text, key, auto_label, auto_rgb):
        """A colour button with an 'automatic' tick box; '' in the config means automatic."""
        box = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        auto = Gtk.CheckButton.new_with_label(tr(auto_label))
        btn = colorpick.ColorButton()
        rgba = Gdk.RGBA()
        if not (self.cfg[key] and rgba.parse(self.cfg[key])):
            rgba.red, rgba.green, rgba.blue = auto_rgb()
            rgba.alpha = 1.0
        btn.set_rgba(rgba)

        def refresh():           # while automatic, show the colour actually in use
            if not self.cfg[key]:
                c = Gdk.RGBA()
                c.red, c.green, c.blue = auto_rgb()
                c.alpha = 1.0
                btn.set_rgba(c)
        box.refresh = refresh
        auto.set_active(not self.cfg[key])
        btn.set_sensitive(bool(self.cfg[key]))

        def hexc():
            c = btn.get_rgba()
            return '#%02x%02x%02x' % tuple(int(round(v * 255)) for v in (c.red, c.green, c.blue))

        def toggled(w):
            btn.set_sensitive(not w.get_active())
            self.cfg.set(key, '' if w.get_active() else hexc())
            refresh()
        auto.connect('toggled', toggled)
        btn.connect('color-set', lambda b: self.cfg.set(key, hexc()))
        box.pack_start(auto, False, False, 0)
        box.pack_start(btn, False, False, 0)
        return self._row(g, text, box)

    def _build_behavior(self):
        body = self._page('behavior', 'Behavior')
        g = self._section(body, 'Visibility')
        self._combo(g, 'Hide the dock', 'hide_mode', [
            ('always', 'Always (reveal at the screen edge)'),
            ('dodge', 'When a window covers it'),
            ('never', 'Never (always visible)')])
        self._scale(g, 'Hide delay', 'hide_delay', 0, 2000, 50, lambda v: f'{int(v)} ms', integer=True)
        self._scale(g, 'Reveal delay', 'reveal_delay', 0, 1000, 25, lambda v: f'{int(v)} ms', integer=True)

        g = self._section(body, 'Position')
        self._combo(g, 'Screen edge', 'position', [('bottom', 'Bottom'), ('left', 'Left'), ('right', 'Right')])
        disp = Gdk.Display.get_default()
        scr = Gdk.Screen.get_default()
        mons = [('', 'Primary monitor'), ('all', 'Every monitor')]
        for i in range(disp.get_n_monitors()):
            plug = plug_name(scr, i) or tr('Monitor {}').format(i + 1)
            geo = disp.get_monitor(i).get_geometry()
            mons.append((plug, f'{plug} ({geo.width}×{geo.height})'))
        if self.cfg['monitor'] and self.cfg['monitor'] not in [m[0] for m in mons]:
            mons.append((self.cfg['monitor'], tr('{} (not connected)').format(self.cfg['monitor'])))
        self._combo(g, 'Monitor', 'monitor', mons)

        g = self._section(body, 'Windows & apps')
        self._switch(g, 'Window previews when resting on an icon', 'previews')
        self._scale(g, 'Preview delay', 'preview_delay', 100, 1500, 50, lambda v: f'{int(v)} ms', integer=True)
        self._switch(g, 'Bounce and glow when an app needs attention', 'attention')
        self._switch(g, 'Show the hidden dock when an app needs attention', 'attention_reveal')
        s = Gtk.Switch(halign=Gtk.Align.END, valign=Gtk.Align.CENTER)
        s.set_active(autostart_enabled())
        s.connect('notify::active', lambda s, p: set_autostart(s.get_active()))
        self._row(g, 'Start at login', s)

    def _build_appearance(self):
        body = self._page('appearance', 'Appearance')
        g = self._section(body, 'Style')
        framed = self._hint(g, 'The screen frame (MacMint’s Halo theme) decides the dock’s background, border and '
                               'distance from the edge. Those settings come back when the frame is off.')
        look = self._combo(g, 'Background', 'theme', THEMES)
        bg_op = self._scale(g, 'Background opacity', 'translucent_opacity', 0, 1, 0.01,
                            lambda v: f'{int(round(v * 100))}%')
        blur_sw = self._switch(g, 'Blur what is behind', 'blur',
                               tip='Shows a blurred picture of what was behind the dock when it appeared.')
        blur_st = self._scale(g, 'Blur strength', 'blur_strength', 1, 5, 1, lambda v: f'{int(v)}', integer=True)
        percent = lambda v: f'{int(v)}%'
        motion = self._switch(g, 'Liquid animation', 'liquid_motion',
                              tip='The glass swells round the icons under the pointer. Off: a still pane, the icons just grow.')
        follow = Gtk.Switch(halign=Gtk.Align.END, valign=Gtk.Align.CENTER, active=liquid.follows(self.dock._liquid()))
        self._row(g, 'Follow MacMint', follow, 'Uses the look set in MacMint Settings, Liquid Glass')

        def keep(on):
            now = liquid.chosen(on)
            for key in ('seen', 'follow'):          # in this order: an old "seen" would mean "follows" again
                self.cfg.set('liquid_' + key, now[key])

        def followed(switch, _p):
            if switch.get_active() != liquid.follows(self.dock._liquid()):
                keep(switch.get_active())
            sync()
        follow.connect('notify::active', followed)
        glass = [self._scale(g, title, 'liquid_' + key, 0, 100, 1, percent, integer=True) for key, title in liquid.TITLES]
        again = Gtk.Button(label=tr('Reset'), halign=Gtk.Align.END)
        again.connect('clicked', lambda *_: [s.set_value(liquid.MIST[k]) for s, (k, _t) in zip(glass, liquid.TITLES)])
        glass_reset = self._row(g, 'Liquid Glass settings', again)
        glass_note = self._hint(g, 'Liquid Glass needs MacMint and rests on a low battery: Solid is shown until then.')
        scheme = self._combo(g, 'Colors', 'color_scheme', [('auto', 'Follow system'), ('dark', 'Dark'), ('light', 'Light')])
        self._color(g, 'Accent color', 'accent', 'System', self.dock._accent)
        self._switch(g, 'Unread counts and progress bars on icons', 'badges')
        self._switch(g, 'Show app name on hover', 'show_labels')

        g = self._section(body, 'Shape & border')
        shape_part = body.get_children()[-2:]      # heading and rows
        shape = self._combo(g, 'Corner shape', 'corners', [('squircle', 'Squircle'), ('round', 'Rounded')])
        sw = self._switch(g, 'Show a border', 'border')                    # Frosted, Solid
        sw_t = self._switch(g, 'Show a border', 'border_transparent')      # Clear
        col = self._color(g, 'Border color', 'border_color', 'Same as accent', self.dock.border_rgb)
        op = self._scale(g, 'Border opacity', 'border_opacity', 0, 1, 0.01, lambda v: f'{int(round(v * 100))}%')
        bw = self._scale(g, 'Border thickness', 'border_width', 0.5, 6, 0.5,
                         lambda v: f'{v:g} px')
        self._rows = {'bg_opacity': bg_op, 'blur': blur_sw, 'blur_strength': blur_st, 'corners': shape,
                      'border': sw, 'border_transparent': sw_t, 'border_color': col,
                      'border_opacity': op, 'border_width': bw}

        def sync(key=None):
            if key == 'accent':
                col.refresh()
            if key in (None, 'border', 'border_transparent', 'theme', 'blur', 'position'):
                # only show what applies to the chosen background style
                theme = self.cfg['theme']
                transparent, translucent = theme == 'transparent', theme == 'translucent'
                on = bool(self.cfg['border_transparent' if transparent else 'border'])
                show = self._show_row
                own = not self.dock._framed()          # the frame draws the dock's background itself
                show(framed, not own)
                show(look, own)
                show(scheme, own)
                show(distance, own)
                show(bg_op, own and translucent)
                show(blur_sw, own and translucent)
                show(blur_st, own and translucent and bool(self.cfg['blur']))
                lq = own and theme == 'liquid'
                follow.set_active(liquid.follows(self.dock._liquid()))     # also "Apply to all" in MacMint Settings
                for w in (motion, follow):
                    show(w, lq)
                for w in (*glass, glass_reset):
                    show(w, lq and not follow.get_active())
                show(glass_note, lq and not self.dock.glass.ready)
                on = on and not lq                     # the glass has an edge of its own
                show(sw, not transparent and not lq)
                show(sw_t, transparent)
                show(shape, not transparent or on or lq)     # no background and no border: no shape
                for w in (col, op, bw):
                    show(w, on)
                for w in shape_part:
                    w.set_no_show_all(not own)
                    w.set_visible(own)
        self._sync_border = sync

        g = self._section(body, 'Size & zoom')
        self._scale(g, 'Icon size', 'icon_size', 24, 128, 2, lambda v: f'{int(v)} px', integer=True)
        self._scale(g, 'Icon spacing', 'gap', 0, 32, 1, lambda v: f'{int(v)} px', integer=True)
        self._switch(g, 'Magnify on hover', 'zoom_enabled')
        self._scale(g, 'Zoom intensity', 'zoom', 1.1, 3.0, 0.05, lambda v: f'{int(round(v * 100))}%')
        self._scale(g, 'Zoom width', 'zoom_range', 1.2, 5.0, 0.1, lambda v: tr('{} icons').format(f'{v:.1f}'))
        distance = self._scale(g, 'Distance from edge', 'bottom_margin', 0, 40, 1, lambda v: f'{int(v)} px', integer=True)
        sync()

    def _build_items(self):
        body = self._page('items', 'Dock Items')
        g = self._section(body, 'Items on the dock')
        self._hint(g, 'Order here is the order on the dock. You can also drag icons along the dock to '
                      'reorder them, drag one off the dock to remove it, or drop an application '
                      '(<tt>.desktop</tt> file) onto the dock to pin it.')
        frame = Gtk.Frame()
        self.pin_list = Gtk.ListBox()
        self.pin_list.set_selection_mode(Gtk.SelectionMode.NONE)
        frame.add(self.pin_list)
        g.attach(frame, 0, g._row, 2, 1)
        g._row += 1
        bb = Gtk.Box(spacing=6)
        b = Gtk.Button.new_with_label(tr('Add Application…'))
        b.connect('clicked', lambda b: self._pick_app())
        bb.pack_start(b, False, False, 0)
        mb = Gtk.MenuButton(label=tr('Add Item'))
        menu = Gtk.Menu()
        self._add_items = {}
        for kid, label in (('trash', 'Trash'), ('desktop', 'Show Desktop'), ('separator', 'Separator'),
                           ('folder', 'Folder Stack…')):
            mi = Gtk.MenuItem.new_with_label(tr(label))
            mi.connect('activate', lambda w, kid=kid: self._add_special(kid))
            menu.append(mi)
            self._add_items[kid] = mi
        menu.show_all()
        mb.set_popup(menu)
        bb.pack_start(mb, False, False, 0)
        g.attach(bb, 0, g._row, 2, 1)
        g._row += 1
        self._hint(g, '<b>Trash</b>: click to open, drop files on it to delete them, right-click to empty.  '
                      '<b>Show Desktop</b>: click to hide or bring back all windows.  '
                      '<b>Folder Stack</b>: click to see the newest files in a folder (for example Downloads).')
        self._fill_pins()

    def _build_shortcuts(self):
        body = self._page('shortcuts', 'Shortcuts')
        g = self._section(body, 'Keyboard shortcuts')
        sh = self.dock.shortcuts
        if not sh.available:
            self._hint(g, 'Shortcuts need the <b>keybinder</b> library. Install it with:\n'
                          '<tt>sudo apt install gir1.2-keybinder-3.0</tt>\nthen restart the dock.')
        self._hint(g, 'Press a key combination plus a number from 1 to 9 to open or switch to the 1st to 9th '
                      'item on the dock, just like clicking it. Off by default.')
        sw = self._switch(g, 'Enable shortcuts', 'shortcuts')
        sw.set_sensitive(sh.available)
        c = self._combo(g, 'Key combination', 'shortcut_mod', SHORTCUT_MODS)
        c.set_sensitive(sh.available)
        self.sc_status = self._hint(g, '')
        self._hint(g, 'Tip: without keybinder you can still bind <tt>wavedock --activate N</tt> to any '
                      'key yourself in <i>System Settings → Keyboard → Shortcuts → Custom Shortcuts</i>.')
        self._update_shortcut_status()

    def _build_about(self):
        body = self._page('about', 'About')
        g = self._section(body, f'{APP_NAME} {__version__}')
        self._hint(g, 'A fluid, workspace-aware dock for Linux Mint Cinnamon. Free software (GPL-3.0).')
        link = Gtk.LinkButton.new_with_label(HOMEPAGE, tr('Project page, help and bug reports'))
        link.set_halign(Gtk.Align.START)
        g.attach(link, 0, g._row, 2, 1)
        g._row += 1
        g = self._section(body, 'Updates')
        self._switch(g, 'Tell me when a new version is released', 'check_updates',
                     tip='Asks github.com once a day for the latest version number. Nothing about you is sent.')
        row = Gtk.Box(spacing=8)
        self.upd_label = Gtk.Label(xalign=0)
        self.upd_label.set_line_wrap(True)
        chk = Gtk.Button.new_with_label(tr('Check Now'))
        chk.connect('clicked', lambda b: self.dock.app.updates.check())
        self.upd_dl = Gtk.Button.new_with_label(tr('Download'))
        self.upd_dl.connect('clicked', lambda b: open_url(RELEASES_PAGE))
        row.pack_start(self.upd_label, True, True, 0)
        row.pack_end(self.upd_dl, False, False, 0)
        row.pack_end(chk, False, False, 0)
        g.attach(row, 0, g._row, 2, 1)
        g._row += 1
        g = self._section(body, 'Troubleshooting')
        self._hint(g, tr('If the dock ever crashes it restarts by itself. Its log is in {} — please attach it to bug reports.')
                   .format(f'<tt>{GLib.markup_escape_text(LOG_FILE)}</tt>'))
        q = Gtk.Button.new_with_label(tr('Quit WaveDock'))
        q.set_halign(Gtk.Align.START)
        q.connect('clicked', lambda b: self.dock.app.quit())
        g.attach(q, 0, g._row, 2, 1)
        g._row += 1
        self._update_about()

    # ----- state updates
    def _update_about(self):
        u = self.dock.app.updates
        self.upd_label.set_text(u.status or tr('Installed version: {}').format(__version__))
        self.upd_dl.set_visible(u.update_available())
        self.upd_dl.set_no_show_all(not u.update_available())

    def _update_shortcut_status(self):
        sh = self.dock.shortcuts
        if not self.cfg['shortcuts'] or not sh.available:
            self.sc_status.set_markup('')
        elif sh.failed:
            names = ', '.join(k.replace('<Super>', 'Super+').replace('<Alt>', 'Alt+')
                              .replace('<Primary>', 'Ctrl+') for k in sh.failed)
            self.sc_status.set_markup('<small>⚠ ' + tr('Already used by another program: {}. Pick another key combination.')
                                      .format(GLib.markup_escape_text(names)) + '</small>')
        else:
            self.sc_status.set_markup('<small>✓ ' + tr('Shortcuts are active.') + '</small>')

    def _on_cfg(self, key):
        self._sync_border(key)
        if key == 'pinned':
            self._fill_pins()
        elif key in ('shortcuts', 'shortcut_mod'):
            GLib.idle_add(lambda: (self._update_shortcut_status(), False)[1])

    def _fill_pins(self):
        for c in self.pin_list.get_children():
            self.pin_list.remove(c)
        pins = list(self.cfg['pinned'])
        have = set(pins)
        self._add_items['trash'].set_sensitive(SPECIAL + 'trash' not in have)
        self._add_items['desktop'].set_sensitive(SPECIAL + 'desktop' not in have)
        if not pins:
            row = Gtk.Label(label=tr('Nothing pinned yet'), margin=12)
            row.get_style_context().add_class('dim-label')
            self.pin_list.add(row)
        for i, pid in enumerate(pins):
            kind = special_kind(pid)
            box = Gtk.Box(spacing=10, margin=6)
            if kind == 'app':
                info = self.dock.apps.get(pid)
                gicon = info.get_icon() if info and info.get_icon() else Gio.ThemedIcon.new('application-x-executable')
                name = info.get_display_name() if info else tr('{} (not installed)').format(pid)
            else:
                tmp = DockItem(pid, None)
                gicon = tmp.gicon() or Gio.ThemedIcon.new('list-remove-symbolic')
                name = tmp.name
                if kind == 'separator':
                    gicon = Gio.ThemedIcon.new('view-more-horizontal-symbolic')
                elif kind == 'folder':
                    name = tr('{} — folder stack').format(tmp.name)
            img = Gtk.Image.new_from_gicon(gicon, Gtk.IconSize.DND)
            img.set_pixel_size(32)
            box.pack_start(img, False, False, 0)
            box.pack_start(Gtk.Label(label=name, xalign=0), True, True, 0)
            for icon, tip, fn, ok in (('go-up-symbolic', 'Move earlier', lambda i=i: self._move(i, -1), i > 0),
                                      ('go-down-symbolic', 'Move later', lambda i=i: self._move(i, 1),
                                       i < len(pins) - 1),
                                      ('list-remove-symbolic', 'Remove from dock', lambda p=pid: self._unpin(p), True)):
                b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
                b.set_tooltip_text(tr(tip))
                b.set_relief(Gtk.ReliefStyle.NONE)
                b.set_sensitive(ok)
                b.connect('clicked', lambda b, fn=fn: fn())
                box.pack_start(b, False, False, 0)
            self.pin_list.add(box)
        self.pin_list.show_all()

    def _move(self, i, d):
        pins = list(self.cfg['pinned'])
        j = i + d
        if 0 <= j < len(pins):
            pins[i], pins[j] = pins[j], pins[i]
            self.cfg.set('pinned', pins)

    def _unpin(self, pid):
        self.cfg.set('pinned', [p for p in self.cfg['pinned'] if p != pid])

    def _add_special(self, kind):
        if kind == 'folder':
            self._pick_folder()
        elif kind == 'separator':
            self.dock.add_pinned(self.dock.new_separator_key())
        else:
            self.dock.add_pinned(SPECIAL + kind)

    def _pick_folder(self):
        dlg = Gtk.FileChooserDialog(title=tr('Choose a Folder for the Stack'), transient_for=self,
                                    action=Gtk.FileChooserAction.SELECT_FOLDER)
        dlg.add_button(tr('Cancel'), Gtk.ResponseType.CANCEL)
        dlg.add_button(tr('Add'), Gtk.ResponseType.OK)
        downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        if downloads and os.path.isdir(downloads):
            dlg.set_current_folder(downloads)
        if dlg.run() == Gtk.ResponseType.OK and dlg.get_filename():
            self.dock.add_pinned(SPECIAL + 'folder:' + dlg.get_filename())
        dlg.destroy()

    def _reset(self):
        for k, v in DEFAULTS.items():
            if k not in ('pinned', 'last_update_check', 'notified_version'):
                self.cfg.set(k, v)
        dock = self.dock
        self.destroy()
        GLib.idle_add(lambda: (dock.open_settings(), False)[1])

    def _pick_app(self):
        dlg = Gtk.Dialog(title=tr('Add Application'), transient_for=self, modal=True)
        dlg.add_button(tr('Cancel'), Gtk.ResponseType.CANCEL)
        dlg.add_button(tr('Add'), Gtk.ResponseType.OK)
        dlg.set_default_size(420, 520)
        area = dlg.get_content_area()
        area.set_spacing(8)
        for m in ('top', 'start', 'end'):
            getattr(area, f'set_margin_{m}')(10)
        search = Gtk.SearchEntry()
        area.pack_start(search, False, False, 0)
        sw = Gtk.ScrolledWindow(vexpand=True)
        lb = Gtk.ListBox()
        sw.add(lb)
        area.pack_start(sw, True, True, 0)
        pinned = set(self.cfg['pinned'])
        for info in self.dock.apps.all_visible():
            if info.get_id() in pinned:
                continue
            box = Gtk.Box(spacing=10, margin=4)
            img = Gtk.Image.new_from_gicon(info.get_icon() or Gio.ThemedIcon.new('application-x-executable'),
                                           Gtk.IconSize.DND)
            img.set_pixel_size(28)
            box.pack_start(img, False, False, 0)
            box.pack_start(Gtk.Label(label=info.get_display_name(), xalign=0), True, True, 0)
            row = Gtk.ListBoxRow()
            row.add(box)
            row.app_id = info.get_id()
            row.search = (info.get_display_name() + ' ' + (info.get_description() or '') + ' ' +
                          info.get_id()).lower()
            lb.add(row)
        lb.set_filter_func(lambda row: search.get_text().lower() in row.search)
        search.connect('search-changed', lambda e: lb.invalidate_filter())
        lb.connect('row-activated', lambda l, r: dlg.response(Gtk.ResponseType.OK))
        dlg.show_all()
        resp = dlg.run()
        row = lb.get_selected_row()
        if resp == Gtk.ResponseType.OK and row is not None:
            self.dock.add_pinned(row.app_id)
        dlg.destroy()


# --------------------------------------------------------------------------- application

class WaveDockApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.dock = None
        self.extra = {}            # screen name -> its dock, with "every monitor"
        self.cfg = None
        self.add_main_option('settings', ord('s'), GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             'Open the settings window', None)
        self.add_main_option('version', ord('v'), GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             'Print the version and exit', None)
        self.add_main_option('quit', ord('q'), GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             'Quit the running dock', None)
        self.add_main_option('activate', ord('a'), GLib.OptionFlags.NONE, GLib.OptionArg.INT,
                             'Open or switch to the N-th dock item (like clicking it)', 'N')
        self.updates = None

    def sync_docks(self):
        """With "every monitor", one more dock on each screen besides the primary one."""
        disp, scr = Gdk.Display.get_default(), Gdk.Screen.get_default()
        primary = disp.get_primary_monitor() or disp.get_monitor(0)
        want = set()
        if self.cfg['monitor'] == 'all' and primary is not None:
            first = primary.get_geometry()
            for i in range(disp.get_n_monitors()):
                g = disp.get_monitor(i).get_geometry()
                if (g.x, g.y) != (first.x, first.y):
                    want.add(plug_name(scr, i))
        want.discard(None)
        want.discard('')
        for name in list(self.extra):
            if name not in want:
                self.extra.pop(name).retire()
        for name in want - set(self.extra):
            self.extra[name] = Dock(self, name)

    def do_command_line(self, cl):
        opts = cl.get_options_dict().end().unpack()
        if 'version' in opts:
            cl.print_literal(f'{APP_NAME} {__version__}\n')
            if self.dock is None:
                self.quit()
            return 0
        if 'quit' in opts:
            self.quit()
            return 0
        if self.dock is None:
            self.cfg = Config()
            if self.cfg.first_run and not os.path.exists(AUTOSTART_FILE):
                set_autostart(True)       # a dock should come back after login
            act = Gio.SimpleAction.new('open-releases', None)
            act.connect('activate', lambda *a: open_url(RELEASES_PAGE))
            self.add_action(act)
            self.updates = UpdateChecker(self)
            self.dock = Dock(self)
            screen = Gdk.Screen.get_default()
            screen.connect('monitors-changed', lambda *a: GLib.timeout_add(800, lambda: self.sync_docks() and False))
            self.sync_docks()
        if 'settings' in opts:
            self.dock.open_settings()
        if 'activate' in opts:
            self.dock.activate_nth(int(opts['activate']))
        return 0

    def do_shutdown(self):
        if self.cfg:
            self.cfg.save_now()
        dock = getattr(self, 'dock', None)
        if getattr(dock, 'frame', None):
            dock.frame.claim(False)
            frame_report(None)
            for name in getattr(self, 'extra', {}):
                frame_report(None, name)
        Gtk.Application.do_shutdown(self)


def main():
    global SUPERVISED
    _go_home()
    SUPERVISED, become = _supervision()
    os.environ.pop('WAVEDOCK_SUPERVISED', None)   # keep it out of the apps the dock starts
    if become:
        _exec_supervisor()
    if SUPERVISED:
        import faulthandler
        logf = _open_log()
        logf.write(f'{time.strftime("%F %T")} WaveDock {__version__} started (pid {os.getpid()})\n')
        faulthandler.enable(file=logf)            # Python stack of any hard crash
        if not sys.stderr.isatty():               # warnings & tracebacks go to the log too
            os.dup2(logf.fileno(), 2)
    GLib.set_prgname(PRGNAME)
    GLib.set_application_name(APP_NAME)
    if os.environ.get('XDG_SESSION_TYPE', 'x11') == 'wayland':
        log('needs an X11 session (Cinnamon on Xorg)')
    app = WaveDockApp()
    for sig in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda *a: (app.quit(), True)[1])
    return app.run(sys.argv)


if __name__ == '__main__':
    sys.exit(main())
