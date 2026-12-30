"""How bright is the wallpaper under the card? The Clear style picks white or black letters from it,
because the theme (light or dark) says nothing about the picture behind."""
import os
import urllib.parse
import urllib.request

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio

SCHEMA = "org.cinnamon.desktop.background"


def fit(option, iw, ih, mw, mh):
    """-> (x, y, width, height) of an iw x ih picture on an mw x mh monitor."""
    if option == "stretched":
        return 0, 0, mw, mh
    if option == "centered":
        k = 1.0
    elif option == "scaled":
        k = min(mw / iw, mh / ih)
    else:                                       # zoom, spanned
        k = max(mw / iw, mh / ih)
    return (mw - iw * k) / 2, (mh - ih * k) / 2, iw * k, ih * k


class Wallpaper:
    def __init__(self, on_change):
        source = Gio.SettingsSchemaSource.get_default()
        self.settings = Gio.Settings.new(SCHEMA) if source and source.lookup(SCHEMA, True) else None
        self._picture = None            # ((path, time written), pixbuf)
        if self.settings:
            self.settings.connect("changed", lambda *_: on_change())
            self.many = "picture-uri-list" in self.settings.list_keys()

    def _where(self):
        """The picture's address and how it is laid out. Cinnamon 6.8 keeps one for each monitor and empties the old key."""
        try:
            if not self.many:           # asking for a key that is not there ends the program
                raise IndexError
            first = self.settings.get_value("picture-uri-list").unpack()[0]
            if first.get("picture-uri"):
                return first["picture-uri"], first.get("picture-options") or self.settings.get_string("picture-options")
        except (IndexError, AttributeError, TypeError):
            pass
        return self.settings.get_string("picture-uri"), self.settings.get_string("picture-options")

    def _load(self):
        uri = self._where()[0]
        path = urllib.request.url2pathname(urllib.parse.urlparse(uri).path)
        # under a video wallpaper this is one file, MacMint's still frame, written again for every video
        try:
            key = (path, os.path.getmtime(path))
        except OSError:
            key = (path, 0)
        if self._picture is None or self._picture[0] != key:
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_size(path, 640, 640)
            except Exception:
                pb = None
            self._picture = (key, pb)
        return self._picture[1]

    def brightness(self, card, monitor):
        """card and monitor are (x, y, width, height) on screen. -> 0..1, or None when it cannot be told."""
        if self.settings is None:
            return None
        option = self._where()[1]
        pb = None if option == "none" else self._load()
        if pb is None:
            return None
        cx, cy, cw, ch = card
        mx, my, mw, mh = monitor
        px, py, pw, ph = fit(option, pb.get_width(), pb.get_height(), mw, mh)
        data, stride, n = pb.get_pixels(), pb.get_rowstride(), pb.get_n_channels()
        total = count = 0
        for j in range(8):
            for i in range(16):
                sx = cx - mx + cw * (i + 0.5) / 16
                sy = cy - my + ch * (j + 0.5) / 8
                u, v = int((sx - px) / pw * pb.get_width()), int((sy - py) / ph * pb.get_height())
                if 0 <= u < pb.get_width() and 0 <= v < pb.get_height():
                    o = v * stride + u * n
                    total += 0.2126 * data[o] + 0.7152 * data[o + 1] + 0.0722 * data[o + 2]
                count += 1
        return total / count / 255
