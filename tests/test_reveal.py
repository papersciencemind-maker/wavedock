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


def settle_start(d):
    # dodge mode: a window that covered the dock goes away while its animation still runs
    st['calls'].clear()
    t.warp(d.mon.x + d.mon.width / 2, d.mon.y + d.mon.height / 2)
    st['check'] = d._check_overlap
    d._check_overlap = lambda: True          # the test decides what covers the dock
    d.cfg.set('hide_mode', 'dodge', save=False)
    d._overlap = True
    d.shown = False
    d.show_v = 0.0


def settle_go(d):
    d._overlap = False
    d._screen_changing()
    st['t0'] = d.settle_time()


def settle_early(d):
    t.check('dodge waits for window animations before appearing (blur on)', not d.shown and not st['calls'],
            (d.shown, st['calls'], round(d.settle_left(), 3), d._blur_on(), d.force_show, d.peek_until))


def settle_late(d):
    c = st['calls']
    t.check('then appears and reads the settled screen once', d.shown and len(c) == 1 and c[0] < 0.02, c)
    d.cfg.set('hide_mode', 'always', save=False)
    d._check_overlap = st['check']


def blur_seen(d):
    c = st['calls']
    t.check('screen is read when the dock appears, before it is drawn', d.shown and len(c) == 1 and c[0] < 0.02, c)
    t.check('blurred backdrop is ready', d._backdrop is not None)
    t.warp(d.mon.x + d.mon.width / 2, d.mon.y + d.mon.height / 2)


t.steps.insert(0, (setup, 2000))
t.step(400, blur_hook)
t.step(400, blur_reveal)
t.step(400, blur_seen)
t.step(300, settle_start)
t.step(200, settle_go)
t.step(700, settle_early)
t.step(10, settle_late)
t.run()
