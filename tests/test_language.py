"""Settings and menus in another language: every page opens, nothing is left in English. WAVEDOCK_TEST_LANG picks it."""
import os
import sys
from types import SimpleNamespace

LANG = os.environ.setdefault('WAVEDOCK_TEST_LANG', 'vi_VN.UTF-8')
from harness import DockTest, wd  # noqa: E402
from gi.repository import Gdk, Gtk  # noqa: E402

t = DockTest('language', pinned=['wavedock:trash', 'wavedock:desktop'], hide_mode='never', theme='translucent', border=True)
SHOTS = os.environ.get('WAVEDOCK_TEST_SHOTS')
SAME = {'WaveDock', 'Super', 'Super + Alt', 'Ctrl + Alt', 'Ctrl + Super', 'Dock', 'Squircle'}


def walk(w):
    yield w
    if isinstance(w, Gtk.Container):
        for child in w.get_children():
            yield from walk(child)


def english(widget):
    """Texts on show that the table knows and that are still in English."""
    known = {e[0] for e in wd.i18n.entries() if e[0] != e[wd.i18n.LANGUAGES.index(LANG[:2])]}
    said = [x.get_text() for x in walk(widget) if isinstance(x, Gtk.Label)]
    said += [x.get_tooltip_text() or '' for x in walk(widget)]
    for x in walk(widget):
        if isinstance(x, Gtk.ComboBoxText):
            said += [row[0] for row in x.get_model()]
    return sorted({s for s in said if s in known and s not in SAME})


def settings(d):
    d.open_settings()


def pages(d):
    win = d.settings_win
    t.check('language is ' + LANG[:2], wd.i18n._language == LANG[:2], wd.i18n._language)
    t.check('window title is translated', win.get_title() != 'WaveDock Settings', win.get_title())
    t.check('no English left in Settings', not english(win), english(win))


def page(i):
    def show(d):
        d.settings_win.nb.set_current_page(i)
    return show


def shot(i):
    def take(d):
        if SHOTS:
            win = d.settings_win
            a = win.get_allocation()
            Gdk.pixbuf_get_from_window(win.get_window(), 0, 0, a.width, a.height).savev(
                f'{SHOTS}/wd-{LANG[:2]}-{i}.png', 'png', [], [])
    return take


def menu(d):
    seen = []
    real = Gtk.Menu.popup_at_rect
    Gtk.Menu.popup_at_rect = lambda m, *_a: seen.append(m)
    try:
        for it in [None] + list(d.items):
            d._popup_menu(it, SimpleNamespace(x=5, y=5))
    except Exception as e:  # noqa: BLE001
        t.check('menus open', False, repr(e))
    Gtk.Menu.popup_at_rect = real
    left = sorted({s for m in seen for s in english(m)})
    t.check('no English left in the menus', len(seen) > 2 and not left, (len(seen), left))


t.step(1500, settings)
t.step(100, pages)
for n in range(5):
    t.step(350, page(n))
    t.step(50, shot(n))
t.step(100, menu)
t.run()
