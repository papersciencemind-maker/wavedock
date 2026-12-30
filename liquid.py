"""Liquid Glass behind this app's window. The app cannot see what is behind it, so MacMint's Cinnamon extension draws the
glass (org.macmint.Glass on the session bus) under what the app paints. Without it, or while it rests (low battery, high
contrast), `ready` is False and the app paints its solid look. The same file is used in WaveDock, GlassDeck and Media Deck."""
import json

from gi.repository import Gio, GLib

NAME, PATH = "org.macmint.Glass", "/org/macmint/Glass"
# the settings, 0 to 100, and where they start: the Mist style (as in MacMint's glass.js)
MIST = {"strength": 60, "blur": 45, "refraction": 60, "edge": 24, "softness": 48, "dispersion": 30, "rim": 60, "shadow": 30, "grain": 50}
TITLES = (("strength", "Layer strength"), ("blur", "Blur"), ("refraction", "Refraction"), ("edge", "Edge width"),
          ("softness", "Edge softness"), ("dispersion", "Dispersion"), ("rim", "Rim light"), ("shadow", "Shadow"), ("grain", "Grain"))


def clean(own):
    own = own if isinstance(own, dict) else {}
    return {k: int(max(0, min(100, own[k]))) if isinstance(own.get(k), (int, float)) and own[k] == own[k] else v
            for k, v in MIST.items()}


class LiquidGlass:
    def __init__(self, changed):
        """changed() is called when `ready` turns."""
        self.changed = changed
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

    def _look(self, new_owner=False):
        if new_owner:               # Cinnamon was restarted: it knows of no window
            self.told.clear()
        now = self.ready
        if now != self.was or new_owner:
            self.was = now
            self.changed()

    def show(self, window, x, y, w, h, corner, squircle=True, dark=False, alpha=1.0, mist=None, power=0, hump=None,
             enter=None, leave=False):
        """Glass behind this part of the window (its own pixels). corner: how long the rounding is along a side.
        hump: {x, h, flat, w, rise, turn}: where the glass swells round something (glass.js); enter, leave: see extension.js"""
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
        text = json.dumps({**more, "x": round(x * k), "y": round(y * k), "w": round(w * k), "h": round(h * k), "corner": round(corner * k, 1),
                           "squircle": bool(squircle), "unit": k, "dark": bool(dark), "power": power,
                           "alpha": round(alpha, 2), "mist": clean(mist)})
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
