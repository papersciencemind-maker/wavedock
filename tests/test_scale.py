"""Another display scale (System Settings > Display): the dock has to be on the edge of the screen again, and what
it takes from the screen has to be whole. GTK sends no 'size-changed' for it, and keeps the root window's old size."""
import struct
import sys

from harness import DockTest, Gdk, GLib, wd

try:
    from Xlib import X, display
    from Xlib.protocol import event
except ImportError:
    print('  skipped: needs python3-xlib')
    sys.exit(0)

xd = display.Display()
screen = xd.screen()
owner = screen.root.create_window(0, 0, 1, 1, 0, screen.root_depth)
serial = 0


def scale(n):
    """Be the settings daemon: give GTK this window scale."""
    global serial
    serial += 1
    name = b'Gdk/WindowScalingFactor'
    entry = struct.pack('<BBH', 0, 0, len(name)) + name + b'\0' * (-len(name) % 4) + struct.pack('<Ii', serial, n)
    kind = xd.intern_atom('_XSETTINGS_SETTINGS')
    owner.change_property(kind, kind, 8, struct.pack('<BBBBII', 0, 0, 0, 0, serial, 1) + entry)
    xd.sync()


scale(1)
name = xd.intern_atom('_XSETTINGS_S0')
owner.set_selection_owner(name, X.CurrentTime)
screen.root.send_event(event.ClientMessage(window=screen.root, client_type=xd.intern_atom('MANAGER'),
                                           data=(32, [X.CurrentTime, name, owner.id, 0, 0])),
                       event_mask=X.StructureNotifyMask)
xd.sync()

t = DockTest('scale', hide_mode='never')
W, H = screen.width_in_pixels, screen.height_in_pixels


def placed(what):
    def look(d):
        k = d.get_scale_factor()
        g = xd.create_resource_object('window', d.get_window().get_xid()).get_geometry()
        at = xd.create_resource_object('window', d.get_window().get_xid()).translate_coords(screen.root, 0, 0)
        x, y = -at.x, -at.y
        t.check(f'{what}: as wide as the screen', (x, g.width) == (0, W), f'x {x}, width {g.width} of {W}, scale {k}')
        t.check(f'{what}: at the bottom', y + g.height == H, f'ends at {y + g.height} of {H}')
        pic = wd.grab_screen(W // k - 40, H // k - 40, 40, 40)
        t.check(f'{what}: takes the far corner of the screen', pic and (pic.get_width(), pic.get_height()) == (40 * k, 40 * k),
                pic and f'{pic.get_width()}x{pic.get_height()}')
    return look


t.step(900, lambda d: None)
t.step(100, placed('at 100%'))
t.step(1200, lambda d: scale(2))
t.step(100, placed('at 200%'))
t.step(1200, lambda d: scale(1))
t.step(100, placed('back at 100%'))
t.run()
