"""Liquid Glass behind this app's window. The app cannot see what is behind it, so MacMint's Cinnamon extension draws the
glass (org.macmint.Glass on the session bus) under what the app paints. Without it, or while it rests (low battery, high
contrast), `ready` is False and the app paints its solid look. The same file is used in WaveDock, GlassDeck and Media Deck."""
import json
import os

from gi.repository import Gio, GLib

NAME, PATH = "org.macmint.Glass", "/org/macmint/Glass"
# the settings, 0 to 100, and where they start: the Mist style (as in MacMint's glass.js)
MIST = {"strength": 60, "blur": 45, "refraction": 60, "edge": 24, "softness": 48, "dispersion": 30, "rim": 60, "shadow": 30, "grain": 50}
TITLES = (("strength", "Layer strength"), ("blur", "Blur"), ("refraction", "Refraction"), ("edge", "Edge width"),
          ("softness", "Edge softness"), ("dispersion", "Dispersion"), ("rim", "Rim light"), ("shadow", "Shadow"), ("grain", "Grain"))


# Frosted, drawn by the same extension: a light blur under an even layer, without the bent edge. An extension that does not
# know "frost" yet (before 4) goes by the numbers
FROSTED = {"frost": True, "strength": 100, "blur": 60, "refraction": 0, "edge": 0, "softness": 48, "dispersion": 0, "rim": 0, "shadow": 30, "grain": 50}


def clean(own):
    own = own if isinstance(own, dict) else {}
    return {k: int(max(0, min(100, own[k]))) if isinstance(own.get(k), (int, float)) and own[k] == own[k] else v
            for k, v in MIST.items()}


# ---- the look set in MacMint Settings, Liquid Glass, for everything that follows it (as in MacMint's glass.js).
# An app keeps its own values beside "follow" (is MacMint's look used?) and "seen": the "applied" of MacMint's file when
# that was chosen. "Apply to all" raises `applied`, and whoever has not seen it yet follows again.
COMMON = os.path.join(GLib.get_user_config_dir(), "macmint", "glass.json")
_read = [None, {}, 0]           # when the file was written, its values, its "applied"


def common():
    """-> (values, applied)"""
    try:
        when = os.stat(COMMON).st_mtime_ns
    except OSError:
        when = 0
    if when != _read[0]:
        try:
            with open(COMMON, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            saved = {}
        saved = saved if isinstance(saved, dict) else {}
        applied = saved.get("applied")
        _read[:] = [when, clean(saved), applied if isinstance(applied, int) else 0]
    return dict(_read[1]), _read[2]


def follows(own):
    own = own if isinstance(own, dict) else {}
    seen = own.get("seen")
    if common()[1] > (seen if isinstance(seen, int) else 0):
        return True
    if isinstance(own.get("follow"), bool):
        return own["follow"]
    return clean(own) == MIST           # never touched


def look(own):
    """The values in force."""
    if isinstance(own, dict) and own.get("frost"):
        return dict(own)
    return common()[0] if follows(own) else clean(own)


def chosen(follow):
    """What to keep beside the values when the user picks one or the other."""
    return {"follow": bool(follow), "seen": common()[1]}


class LiquidGlass:
    def __init__(self, changed):
        """changed() is called when `ready` turns, and when MacMint's look is another."""
        self.changed = changed
        self.file = Gio.File.new_for_path(COMMON).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.file.connect("changed", lambda _m, _f, _g, event: event in (
            Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.RENAMED, Gio.FileMonitorEvent.CREATED,
            Gio.FileMonitorEvent.MOVED_IN) and self.changed())
        self.proxy = None
        self.told = {}              # window id -> what the extension was told last
        self.was = False
        Gio.DBusProxy.new_for_bus(Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None, NAME, PATH, NAME, None, self._got)

    def _got(self, _source, result):
        try:
            self.proxy = Gio.DBusProxy.new_for_bus_finish(result)
        except GLib.Error:
            return
        self.proxy.connect("notify::g-name-owner", lambda *_: self._look(True))
        self.proxy.connect("g-properties-changed", lambda *_: self._look())
        self._look()

    @property
    def there(self):
        """Is the extension running at all?"""
        return bool(self.proxy and self.proxy.get_name_owner())

    @property
    def ready(self):
        resting = self.proxy.get_cached_property("Resting") if self.there else None
        return resting is not None and not resting.get_string()

    @property
    def version(self):
        """What the extension can do: 2 knows gleam, tiles and label; 3 scene; 4 frost."""
        v = self.proxy.get_cached_property("Version") if self.there else None
        return v.get_uint32() if v is not None else 1

    def _look(self, new_owner=False):
        if new_owner:               # Cinnamon was restarted: it knows of no window
            self.told.clear()
        now = self.ready
        if now != self.was or new_owner:
            self.was = now
            self.changed()

    def show(self, window, x, y, w, h, corner, squircle=True, dark=False, alpha=1.0, mist=None, power=0, hump=None,
             enter=None, leave=False, gleam=0, tiles=None, tile_corner=0, clip=None, label=None, scene=None, whole=False):
        """Glass behind this part of the window (its own pixels). corner: how long the rounding is along a side.
        hump: {x, h, flat, w, rise, turn}: where the glass swells round something (glass.js); enter, leave: see extension.js
        gleam, tiles [(x, y, w, h)...], tile_corner, clip (from the glass's own corner), label {x, y, w, h, alpha}: from version 2
        scene {x, y, w, h, corner, panes: [{x, y, w, h, corner, power}...]}: a piece of wallpaper with glass on it, instead of
        the one pane; clip then says how much of the window may be drawn on: from version 3"""
        gdk = window.get_window()
        if not (self.ready and gdk and hasattr(gdk, "get_xid")):
            return
        k = window.get_scale_factor()
        more = {}
        if hump:
            more["hump"] = {name: v if name == "turn" else round(v * k, 1) for name, v in hump.items()}
        if enter:
            more["enter"] = enter
        if leave:
            more["leave"] = True
        if whole:                   # from version 3: enter and leave fade the window too, the app need not
            more["whole"] = True
        if gleam:
            more["gleam"] = gleam
        if tiles:
            more.update(tiles=[[round(v * k, 1) for v in t] for t in tiles], tile_corner=round(tile_corner * k, 1))
        if clip:
            more["clip"] = [round(v * k) for v in clip]
        if label:
            more["label"] = {name: round(v, 2) if name == "alpha" else round(v * k) for name, v in label.items()}
        if scene:
            grown = lambda o: {n: v if n == "power" else round(v * k, 1) for n, v in o.items() if n != "panes"}
            more["scene"] = {**grown(scene), "panes": [grown(o) for o in scene["panes"]]}
        text = json.dumps({**more, "x": round(x * k), "y": round(y * k), "w": round(w * k), "h": round(h * k), "corner": round(corner * k, 1),
                           "squircle": bool(squircle), "unit": k, "dark": bool(dark), "power": power,
                           "alpha": round(alpha, 2), "mist": look(mist)})
        if self.told.get(gdk.get_xid()) != text:
            self.told[gdk.get_xid()] = text
            self._call("Show", GLib.Variant("(us)", (gdk.get_xid(), text)))

    def hide(self, window):
        gdk = window.get_window()
        if gdk and hasattr(gdk, "get_xid") and self.told.pop(gdk.get_xid(), None) is not None:
            self._call("Hide", GLib.Variant("(u)", (gdk.get_xid(),)))

    def _call(self, method, args):
        if self.there:
            self.proxy.call(method, args, Gio.DBusCallFlags.NO_AUTO_START, 2000, None, self._done)

    @staticmethod
    def _done(proxy, result):
        try:
            proxy.call_finish(result)
        except GLib.Error:
            pass                    # Cinnamon has just gone: the next owner is told anew
