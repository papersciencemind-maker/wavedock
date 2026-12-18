"""Always-hide: strict edge trigger, stay-open, hide on leave — on every screen edge."""
from harness import DockTest

t = DockTest('reveal', hide_mode='always', hide_delay=300)
st = {}

for side in ('bottom', 'left', 'right'):
    def place(d, side=side):
        d.cfg.set('position', side, save=False)
        t.warp(d.mon.x + d.mon.width / 2, d.mon.y + d.mon.height / 2)

    def near(d, side=side):
        t.check(f'{side}: hidden at start', not d.shown)
        x, y = t.edge_point()
        dx, dy = {'left': (3, 0), 'right': (-3, 0)}.get(side, (0, -3))
        t.warp(x + dx, y + dy)

    def touch(d, side=side):
        t.check(f'{side}: 3px from the edge does NOT reveal', not d.shown)
        t.warp(*t.edge_point())

    def on_icons(d, side=side):
        t.check(f'{side}: touching the edge reveals', d.shown)
        L = d._layout()
        base = d.H - d.margin - d.ind_h
        wx, wy = d._map_pt(L.rest_left + L.rest_total / 2, base - 10)
        t.warp(d.win_x + wx, d.win_y + wy)

    def away(d, side=side):
        t.check(f'{side}: stays open while over the icons', d.shown)
        t.check(f'{side}: icons magnify under the pointer', d.hover > 0.5)
        t.warp(d.mon.x + d.mon.width / 2, d.mon.y + d.mon.height / 2)

    def gone(d, side=side):
        t.check(f'{side}: hides after the pointer leaves', not d.shown)

    t.step(400, place)
    t.step(300, near)
    t.step(300, touch)
    t.step(300, on_icons)
    t.step(800, away)
    t.step(100, gone)


def setup(d):
    t.spawn_windows('revealapp', 2)


def blur_hook(d):
    # capture must happen at the moment of reveal, before any of the dock is drawn
    calls = []
    real = d._capture_backdrop
    d._capture_backdrop = lambda: (calls.append(d.show_v), real())[1]
    st['calls'] = calls
    d.cfg.set('position', 'bottom', save=False)
    d.cfg.set('theme', 'translucent', save=False)
    d.cfg.set('blur', True, save=False)


def blur_reveal(d):
    t.warp(*t.edge_point())


def blur_seen(d):
    c = st['calls']
    t.check('screen is read when the dock appears, before it is drawn', d.shown and len(c) == 1 and c[0] < 0.02, c)
    t.check('blurred backdrop is ready', d._backdrop is not None)
    t.warp(d.mon.x + d.mon.width / 2, d.mon.y + d.mon.height / 2)


t.steps.insert(0, (setup, 2000))
t.step(400, blur_hook)
t.step(400, blur_reveal)
t.step(400, blur_seen)
t.run()
