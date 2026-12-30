"""1.2 features: badges/progress, attention, optional items, folder stacks, drag & drop,
--activate, light/dark colours and the Settings window."""
import os
import tempfile

# a private applications dir with a test app, before GIO reads the environment
_data = tempfile.mkdtemp(prefix='wavedock-data-')
os.makedirs(os.path.join(_data, 'applications'))
for name in ('wdtest', 'wdother'):
    with open(os.path.join(_data, 'applications', f'{name}.desktop'), 'w') as f:
        f.write(f'[Desktop Entry]\nType=Application\nName={name}\nExec=true %U\nIcon=folder\n')
os.environ['XDG_DATA_HOME'] = _data

from harness import DockTest, wd  # noqa: E402
from gi.repository import GLib, Gio, Gtk, Gdk  # noqa: E402
import cairo  # noqa: E402

folder = tempfile.mkdtemp(prefix='stack-')
for i in range(7):
    open(os.path.join(folder, f'file{i}.txt'), 'w').write('x')

t = DockTest('features', hide_mode='never', pinned=[
    'wdtest.desktop', 'wavedock:separator:1', 'wavedock:trash', 'wavedock:desktop',
    'wavedock:folder:' + folder])
st = {}


def render(d, name):
    """Draw the dock to an offscreen surface (exercises every drawing path)."""
    import time
    end = time.monotonic() + 2
    while d._blank and time.monotonic() < end:     # let a pending screen read finish first
        Gtk.main_iteration_do(False)
        time.sleep(0.005)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(d.get_allocated_width()), int(d.get_allocated_height()))
    cr = cairo.Context(surf)
    d._on_draw(d, cr)
    out = os.environ.get('WAVEDOCK_RENDER_DIR')
    if out:
        os.makedirs(out, exist_ok=True)
        surf.write_to_png(os.path.join(out, f'{name}.png'))
    return surf


def items(d):
    kinds = [it.kind for it in d.items]
    t.check('optional items appear in order', kinds == ['app', 'separator', 'trash', 'desktop', 'folder'], kinds)
    L = d._layout()
    widths = {o.kind: w for o, x0, w in L.slots}
    t.check('separator is narrower than icons', widths['separator'] < widths['app'] * 0.6, widths)
    # badges & progress through the real D-Bus signal
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    props = {'count': GLib.Variant('x', 7), 'count-visible': GLib.Variant('b', True),
             'progress': GLib.Variant('d', 0.4), 'progress-visible': GLib.Variant('b', True)}
    bus.emit_signal(None, '/com/canonical/unity/launcherentry/1', 'com.canonical.Unity.LauncherEntry',
                    'Update', GLib.Variant('(sa{sv})', ('application://wdtest.desktop', props)))
    bus.flush_sync(None)


def badges(d):
    e = d.entries.get('wdtest.desktop') or {}
    t.check('unread count received over D-Bus', e.get('count') == 7 and e.get('count-visible'), e)
    t.check('progress received over D-Bus', abs(e.get('progress', 0) - 0.4) < 1e-6, e)
    render(d, 'badges-dark')
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    bus.emit_signal(None, '/x', 'com.canonical.Unity.LauncherEntry', 'Update',
                    GLib.Variant('(sa{sv})', ('application://wdtest.desktop', {'urgent': GLib.Variant('b', True)})))
    bus.flush_sync(None)


def urgent(d):
    it = next(i for i in d.items if i.key == 'wdtest.desktop')
    t.check('urgent flag starts the attention animation', it.attention)
    d.cfg.set('color_scheme', 'light', save=False)
    t.check('light scheme is honoured', not d.is_dark())
    d.cfg.set('accent', '#ff8800', save=False)
    t.check('custom accent colour is used', all(abs(a - b) < 0.01 for a, b in zip(d._accent(), (1, 0.533, 0))))
    render(d, 'badges-light')
    d.cfg.set('color_scheme', 'dark', save=False)
    t.check('dark scheme is honoured', d.is_dark())
    # folder stack
    fold = next(i for i in d.items if i.kind == 'folder')
    d.activate_item(fold, 0)


def stack(d):
    t.check('folder stack opens with the newest files', d.stack.get_visible() and len(d.stack.entries) == 7,
            len(d.stack.entries))
    d.stack.hide_stack()
    # drag & drop: a .desktop file onto the dock pins it at the drop position
    L = d._layout()
    x0, w = next((x0, w) for o, x0, w in L.slots if o.kind == 'separator')
    uri = Gio.File.new_for_path(os.path.join(_data, 'applications', 'wdother.desktop')).get_uri()
    ok = d.handle_drop([uri], x0 + w / 2, d.H - d.margin - d.ind_h - 10)
    t.check('dropped .desktop file is pinned at the drop spot',
            ok and d.cfg['pinned'][:2] == ['wdtest.desktop', 'wdother.desktop'], d.cfg['pinned'])
    # file onto the trash
    victim = os.path.join(folder, 'file0.txt')
    tr = next(o for o in d.items if o.kind == 'trash')
    for o, x0, w in d._layout().slots:
        if o is tr:
            d.handle_drop([Gio.File.new_for_path(victim).get_uri()], x0 + w / 2, d.H - d.margin - d.ind_h - 10)
    t.check('file dropped on the Trash is moved to the trash', not os.path.exists(victim))
    # --activate N on the show-desktop item (separators are not counted)
    before = d.screen.get_showing_desktop()
    d.activate_nth(4)
    st['before'] = before


def activated(d):
    t.check('--activate N acts like clicking the N-th item',
            d.screen.get_showing_desktop() != st['before'])
    d.screen.toggle_showing_desktop(False)
    d.open_settings()
    win = d.settings_win
    for page in ('behavior', 'appearance', 'items', 'shortcuts', 'about'):
        win.show_page(page)
        while Gtk.events_pending():
            Gtk.main_iteration()
    t.check('settings window opens on every tab', win is not None and win.nb.get_n_pages() == 5)
    rows = len(win.pin_list.get_children())
    t.check('settings lists every dock item', rows == len(d.cfg['pinned']), rows)
    win._add_special('separator')
    t.check('"Add Item → Separator" adds a second separator',
            sum(p.startswith('wavedock:separator') for p in d.cfg['pinned']) == 2, d.cfg['pinned'])
    d.cfg.set('position', 'left', save=False)


def left(d):
    render(d, 'left')
    t.check('vertical dock draws without errors', True)
    t.check('update version compare', wd.version_tuple('1.10.0') > wd.version_tuple('1.9.2'))


def pixel(d):
    # colour of the top border line, in the middle of the dock
    surf = render(d, 'border')
    L = d._layout()
    x = int(L.left + L.total / 2)
    buf, stride = surf.get_data(), surf.get_stride()
    best = (0, 0, 0)
    for yy in range(int(L.pill_y) - 1, int(L.pill_y) + 2):
        b, g, r, a = buf[yy * stride + x * 4: yy * stride + x * 4 + 4]
        best = max(best, (r, g, b))
    return best


def bg_opacity(d):
    def probe():
        # alpha of the background (just inside the left end) and colour of the top border line
        surf, L = render(d, 'bg'), d._layout()
        buf, stride = surf.get_data(), surf.get_stride()
        y = int(L.pill_y + d.pill_h / 2) * stride + int(L.left + 5) * 4
        return buf[y + 3] / 255, pixel(d)
    for k, v in (('theme', 'translucent'), ('blur', False), ('border', True), ('border_color', '#ff0000'),
                 ('border_opacity', 1.0)):
        d.cfg.set(k, v, save=False)
    res = {}
    for v in (0.0, 0.42, 1.0):
        d.cfg.set('translucent_opacity', v, save=False)
        res[v] = probe()
        os.environ.get('WAVEDOCK_RENDER_DIR') and render(d, f'bg-{int(v * 100)}')
    t.check('translucent opacity: 0% clear, 100% solid',
            res[0.0][0] < 0.01 and 0.4 < res[0.42][0] < 0.65 and res[1.0][0] > 0.99, res)
    t.check('translucent opacity leaves the border alone', all(r[1][0] > 240 for r in res.values()), res)
    d.cfg.set('theme', 'matte', save=False)
    d.cfg.set('translucent_opacity', 0.0, save=False)
    t.check('translucent opacity does not affect Solid, which nothing shows through', probe()[0] > 0.99)


def corners(d):
    out = {}
    for shape in ('round', 'squircle'):
        d.cfg.set('corners', shape, save=False)
        for theme in ('translucent', 'matte'):
            d.cfg.set('theme', theme, save=False)
            d.cfg.set('translucent_opacity', 0.42, save=False)
            out[shape, theme] = bytes(render(d, f'corners-{shape}-{theme}').get_data())
            t.check(f'{shape} corners keep the {theme} border', pixel(d)[0] > 240)
    t.check('squircle and rounded corners differ', all(
        out['round', th] != out['squircle', th] for th in ('translucent', 'matte')))
    # the shape must fill exactly its box and be symmetrical
    s = cairo.ImageSurface(cairo.FORMAT_A8, 200, 64)
    c = cairo.Context(s)
    wd.squircle_rect(c, 0, 0, 200, 64)
    ext = c.path_extents()
    t.check('squircle fills its box', all(abs(a - b) < 0.01 for a, b in zip(ext, (0, 0, 200, 64))), ext)
    t.check('squircle is symmetrical', all(
        c.in_fill(x, y) == c.in_fill(200 - x, y) == c.in_fill(x, 64 - y)
        for x in (1.3, 3.3, 6.3, 12.3) for y in (1.3, 3.3, 6.3, 12.3)))


def dots(d):
    # the mark under a running, unfocused app must stand out on dark and on light wallpapers
    d.cfg.set('border', False, save=False)
    d.cfg.set('blur', False, save=False)       # the rule is the same with blur; this measures see-through
    real = d._active_xid
    d._active_xid = lambda: None
    old = d.cfg['color_scheme']
    worst, seps = {}, {}
    for scheme in ('light', 'dark'):
        d.cfg.set('color_scheme', scheme, save=False)
        for theme, op in (('transparent', 0.42), ('matte', 0.42), ('translucent', 0.0), ('translucent', 0.1),
                          ('translucent', 0.42), ('translucent', 0.6), ('translucent', 1.0)):
            d.cfg.set('theme', theme, save=False)
            d.cfg.set('translucent_opacity', op, save=False)
            surf, L = render(d, f'dots-{scheme}-{theme}-{int(op * 100)}'), d._layout()
            it, x0, w = next(s for s in L.slots if s[0].xids)
            cx, cy = int(x0 + w / 2), int(d.H - d.margin - d.ind_h / 2)
            for wall in (0, 255):
                buf, stride, vals = surf.get_data(), surf.get_stride(), []
                for yy in range(cy - 4, cy + 5):
                    for xx in range(cx - 12, cx + 13):
                        b, g, r, a = buf[yy * stride + xx * 4: yy * stride + xx * 4 + 4]
                        vals.append(g + wall * (255 - a) / 255)
                worst[scheme, theme, op, wall] = max(vals) - min(vals)
                sx, sw = next((x, w) for o, x, w in L.slots if o.kind == 'separator')
                yy, vals = int(d.H - d.margin - d.ind_h - d.S / 2), []
                for xx in range(int(sx + sw / 2) - 5, int(sx + sw / 2) + 6):
                    b, g, r, a = buf[yy * stride + xx * 4: yy * stride + xx * 4 + 4]
                    vals.append(g + wall * (255 - a) / 255)
                seps[scheme, theme, op, wall] = max(vals) - min(vals)
    d._active_xid = real
    d.cfg.set('color_scheme', old, save=False)
    bad = {k: round(v) for k, v in worst.items() if v < 70}
    t.check('running marks are visible in every theme, on any wallpaper', not bad, bad)
    bad = {k: round(v) for k, v in seps.items() if v < 25}
    t.check('separators are visible in every theme, on any wallpaper', not bad, bad)


def fake_screen(x, y, w, h):
    """Stand-in for the screen behind the dock: red on the left half, blue on the right."""
    from gi.repository import GdkPixbuf
    st['grabs'] = st.get('grabs', 0) + 1
    pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, w, h)
    pb.fill(0x0000ffff)
    pb.new_subpixbuf(0, 0, w // 2, h).fill(0xff0000ff)
    return pb


def blur_setup(d):
    st['real_grab'] = wd.grab_screen
    wd.grab_screen = fake_screen
    for k, v in (('theme', 'translucent'), ('translucent_opacity', 0.0), ('border', False),
                 ('blur', True), ('blur_strength', 3), ('position', 'bottom')):
        d.cfg.set(k, v, save=False)
    d._backdrop_raw = d._backdrop = None
    st['grabs'] = 0
    d.refresh_backdrop()        # dock is on screen: blank frame, then capture
    st['blank'] = d._blank


def row(d, step=20):
    d.hover = d.hover_target = 0.0
    surf, L = render(d, 'blur'), d._layout()
    buf, stride = surf.get_data(), surf.get_stride()
    y = int(L.pill_y + 3) * stride                # above the icons: only the background
    mid = int(d.W / 2)
    return [tuple(buf[y + x * 4: y + x * 4 + 3][::-1]) for x in range(mid - 160, mid + 161, step)]


def spread(d):
    """How many pixels wide the red-to-blue edge behind the dock is smeared."""
    return sum(1 for r, g, b in row(d, 1) if 25 < r < 230 and 25 < b < 230)


def blur_check(d):
    t.check('dock steps aside for one frame to read the screen', st['blank'] and not d._blank)
    t.check('screen behind the dock is captured once', st['grabs'] == 1, st['grabs'])
    px = row(d)
    t.check('blur shows what is behind the dock', px[0][0] > 180 > px[0][2] and px[-1][2] > 180 > px[-1][0], px)
    widths = {}
    for k in (1, 2, 3, 4):
        d.cfg.set('blur_strength', k, save=False)
        widths[k] = spread(d)
    t.check('edges behind the dock are blurred', widths[3] >= 30, widths)
    t.check('each blur strength step blurs more', widths[1] < widths[2] < widths[3] < widths[4], widths)
    t.check('changing strength does not re-read the screen', st['grabs'] == 1, st['grabs'])
    d.cfg.set('blur', False, save=False)
    off = row(d)
    t.check('blur can be turned off', all(p == (0, 0, 0) or max(p) < 60 for p in off), off)
    d.cfg.set('blur', True, save=False)
    d.cfg.set('theme', 'matte', save=False)
    t.check('blur only applies to Translucent', not d._blur_on())
    d.cfg.set('theme', 'translucent', save=False)
    wd.grab_screen = st['real_grab']
    real = wd.grab_screen(0, 0, 64, 32)
    t.check('reading the real screen works', real is not None and real.get_width() == 64)


def stale_idle(d):
    # earlier steps leave animations running (launch bounce...): wait for a dock at rest
    import time
    t.warp(d.mon.x + d.mon.width / 2, d.mon.y + d.mon.height / 3)   # pointer off the dock: no zoom
    end = time.monotonic() + 0.5
    while time.monotonic() < end:
        Gtk.main_iteration_do(False)
        time.sleep(0.01)
    end = time.monotonic() + 5
    while d._tick_id is not None and time.monotonic() < end:
        Gtk.main_iteration_do(False)
        time.sleep(0.01)
    st['busy'] = [(getattr(i, 'name', '?'), {k: v for k, v in vars(i).items()
                   if k in ('attention', 'bounce', 'launching', 'progress') and v}) for i in d.items]
    st['idle'] = d._tick_id is None


def stale_setup(d):
    # real screen this time; the picture is read with the dock stepped aside
    d.hover = d.hover_target = 0.0
    d._stale_refreshes = []
    d._changed_at = 0.0
    d.refresh_backdrop()


def stale_corrupt(d):
    st['fresh'] = d.backdrop_stale()
    d._backdrop_raw = d._backdrop_raw.copy()
    d._backdrop_raw.fill(0xff00ffff)              # as if a window was caught half-way
    st['seen'] = d.backdrop_stale()
    st['tick'] = d._tick_id
    d._check_backdrop()
    st['refreshing'] = d._blank


def stale_check(d):
    t.check('blur picture matches the screen right after it is read',
            st['fresh'] is not None and st['fresh'] < 3, (st['fresh'], st['idle'], [b for b in st['busy'] if b[1]], d.hover))
    t.check('a stale blur picture is noticed', st['seen'] is not None and st['seen'] > 50, st['seen'])
    t.check('a stale blur picture is read again', st['refreshing'], (st['refreshing'], st['tick']))
    after = d.backdrop_stale()
    t.check('after reading again it matches the screen', after is not None and after < 3, after)
    # something behind that never stops changing: give up after 3 tries
    n = 0
    for _ in range(5):
        d._blank = False
        d._backdrop_raw.fill(0xff00ffff)
        d._check_backdrop()
        n += bool(d._blank)
    d._blank = False
    t.check('stops re-reading when the screen keeps changing', n == 2, n)
    d._stale_refreshes = []
    d.refresh_backdrop()


def transparent_border(d):
    for k, v in (('theme', 'transparent'), ('border_color', '#ff0000'), ('border_opacity', 1.0),
                 ('border', True), ('border_transparent', False)):
        d.cfg.set(k, v, save=False)
    off = pixel(d)
    d.cfg.set('border_transparent', True, save=False)
    on = pixel(d)
    t.check('True Transparent has no border until it is turned on', off[0] < 40, off)
    t.check('True Transparent border can be turned on', on[0] > 240 and on[1] < 20, on)
    d.hover = d.hover_target = 0.0
    surf, L = render(d, 'transparent-border'), d._layout()
    buf, stride = surf.get_data(), surf.get_stride()
    y = int(L.pill_y + 3) * stride + int(L.left + L.total / 2) * 4      # inside, above the icons
    t.check('True Transparent border adds no background', buf[y + 3] == 0, buf[y + 3])
    d.cfg.set('border_transparent', False, save=False)
    d.cfg.set('theme', 'translucent', save=False)


def thickness(d):
    # rows of border colour straight above the middle of the dock
    for k, v in (('theme', 'matte'), ('border', True), ('border_color', '#ff0000'), ('border_opacity', 1.0)):
        d.cfg.set(k, v, save=False)
    d.hover = d.hover_target = 0.0
    out = {}
    for w in (1.0, 4.0):
        d.cfg.set('border_width', w, save=False)
        surf, L = render(d, f'width-{int(w)}'), d._layout()
        buf, stride, x = surf.get_data(), surf.get_stride(), int(L.left + L.total / 2)
        out[w] = sum(1 for y in range(int(L.pill_y) - 2, int(L.pill_y) + 10)
                     if buf[y * stride + x * 4 + 2] > 200 and buf[y * stride + x * 4 + 1] < 80)
    d.cfg.set('border_width', 1.0, save=False)
    t.check('border thickness setting works', out[1.0] in (1, 2) and out[4.0] in (4, 5), out)


def visible_rows(d):
    d.open_settings('appearance')
    win = d.settings_win

    def shown():
        while Gtk.events_pending():
            Gtk.main_iteration()
        return {k: w.get_visible() and w._row_label.get_visible() for k, w in win._rows.items()}
    d.cfg.set('theme', 'transparent', save=False)
    d.cfg.set('border_transparent', False, save=False)
    v = shown()
    t.check('True Transparent, no border: only its border switch is shown',
            v['border_transparent'] and not any(v[k] for k in v if k != 'border_transparent'), v)
    d.cfg.set('border_transparent', True, save=False)
    v = shown()
    t.check('True Transparent with border: border options appear',
            all(v[k] for k in ('corners', 'border_color', 'border_opacity', 'border_width'))
            and not any(v[k] for k in ('bg_opacity', 'blur', 'blur_strength', 'border')), v)
    d.cfg.set('theme', 'translucent', save=False)
    d.cfg.set('blur', False, save=False)
    v = shown()
    t.check('Translucent: opacity and blur shown, strength hidden while blur is off',
            v['bg_opacity'] and v['blur'] and not v['blur_strength'] and v['border'] and not v['border_transparent'], v)
    d.cfg.set('blur', True, save=False)
    d.cfg.set('theme', 'matte', save=False)
    v = shown()
    t.check('Matte: no translucent or blur options', not any(v[k] for k in ('bg_opacity', 'blur', 'blur_strength')), v)
    d.cfg.set('border_transparent', False, save=False)
    d.cfg.set('theme', 'translucent', save=False)        # window stays open for the scrolling test


def border_accent(d):
    d.cfg.set('border_color', '', save=False)
    for hexa, rgb in (('#00ff00', (0, 1, 0)), ('#0000ff', (0, 0, 1))):
        d.cfg.set('accent', hexa, save=False)
        t.check(f'automatic border follows accent {hexa}', d.border_rgb() == rgb, d.border_rgb())
    d.cfg.set('border_color', '#ff0000', save=False)
    t.check('own border colour overrides the accent', d.border_rgb() == (1, 0, 0), d.border_rgb())


def to_bottom(d):
    d.cfg.set('position', 'bottom', save=False)


def border(d):
    d.hover = 0.0
    for theme in ('translucent', 'matte'):
        d.cfg.set('theme', theme, save=False)
        d.cfg.set('border', True, save=False)
        d.cfg.set('border_color', '#ff0000', save=False)
        d.cfg.set('border_opacity', 1.0, save=False)
        full = pixel(d)
        d.cfg.set('border_opacity', 0.3, save=False)
        faint = pixel(d)
        os.environ.get('WAVEDOCK_RENDER_DIR') and render(d, 'border-' + theme)
        d.cfg.set('border', False, save=False)
        off = pixel(d)
        t.check(f'{theme}: border uses the chosen colour', full[0] > 240 and full[1] < 20, full)
        t.check(f'{theme}: border opacity works', off[0] < faint[0] < full[0], (off, faint, full))


def scrolling(d):
    # wheel over every combo box and slider: nothing may change
    win = d.settings_win
    before = dict(d.cfg.data)
    found = []

    def walk(w):
        if isinstance(w, (Gtk.ComboBox, Gtk.Scale)):
            found.append(w)
        if isinstance(w, Gtk.Container):
            w.forall(walk)
    walk(win)
    for w in found:
        for direction in (Gdk.ScrollDirection.DOWN, Gdk.ScrollDirection.UP, Gdk.ScrollDirection.UP):
            ev = Gdk.Event.new(Gdk.EventType.SCROLL)
            ev.window = win.get_window()
            ev.direction = direction
            ev.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
            w.event(ev)
    t.check('scrolling over settings never changes them', len(found) > 8 and dict(d.cfg.data) == before,
            {k: (before[k], v) for k, v in d.cfg.data.items() if before[k] != v})


def no_monitor(d):
    real, d._monitor = d._monitor, lambda: None
    d._place_window()                   # raised AttributeError in 1.2
    d._monitor = real
    d._place_window()
    t.check('survives having no monitor for a moment', d.mon.width > 0)


t.step(2000, items)
t.step(400, badges)
t.step(400, urgent)
t.step(400, stack)
t.step(500, activated)
t.step(600, left)
t.step(800, to_bottom)
t.step(300, border)
t.step(300, bg_opacity)
t.step(300, corners)
t.step(300, dots)
t.step(300, blur_setup)
t.step(400, blur_check)
t.step(10, stale_idle)
t.step(400, stale_setup)
t.step(400, stale_corrupt)
t.step(400, stale_check)
t.step(300, transparent_border)
t.step(300, thickness)
t.step(300, visible_rows)
t.step(300, border_accent)
t.step(300, scrolling)
t.step(300, no_monitor)
t.run()
