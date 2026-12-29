"""Opens N plain windows with a given WM class: testwins.py CLASS N [MINIMIZE_IDX,...] [--urgent I] [--cover-bottom] [--class C]"""
import sys
import gi
from gi.repository import GLib

cls, n = sys.argv[1], int(sys.argv[2])
GLib.set_prgname(cls)            # must happen before GTK starts: it sets the window class
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gtk  # noqa: E402

mini = {int(i) for i in sys.argv[3].split(',') if i} if len(sys.argv) > 3 else set()
args = sys.argv[4:]
if '--class' in args:                # the class of a browser, the name of one of its web apps
    Gdk.set_program_class(args[args.index('--class') + 1])
colors = [(0.85, 0.35, 0.3), (0.3, 0.6, 0.9), (0.4, 0.75, 0.4), (0.9, 0.7, 0.3)]
wins = []
for i in range(n):
    w = Gtk.Window(title=f'{cls} window {i + 1}')
    c = colors[i % len(colors)]
    da = Gtk.DrawingArea()
    da.connect('draw', lambda d, cr, c=c, i=i: (cr.set_source_rgb(*c), cr.paint(), cr.set_source_rgb(1, 1, 1),
                                                cr.set_font_size(48), cr.move_to(30, 100), cr.show_text(f'Window {i + 1}')))
    w.add(da)
    if '--cover-bottom' in args:
        w.set_default_size(1600, 900)
        w.move(100, 150)
    else:
        w.set_default_size(560, 360)
        w.move(120 + i * 60, 80 + i * 40)
    w.show_all()
    wins.append(w)
GLib.timeout_add(700, lambda: ([wins[i].iconify() for i in mini if i < n], False)[1])
if '--urgent' in args:
    idx = int(args[args.index('--urgent') + 1])
    GLib.timeout_add(1500, lambda: (wins[idx].set_urgency_hint(True), False)[1])
GLib.timeout_add(110000, Gtk.main_quit)
Gtk.main()
