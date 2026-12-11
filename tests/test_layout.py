"""Zoom math: the dock's edges must not wobble while the pointer moves inside it."""
from harness import DockTest

t = DockTest('layout', pinned=[])


def setup(d):
    t.spawn_windows('appa', 1)
    t.spawn_windows('appb', 1)
    t.spawn_windows('appc', 1)
    t.spawn_windows('appd', 1)
    t.spawn_windows('appe', 1)


def sweep(d):
    t.check('5 test apps on the dock', len([i for i in d.items if i.xids]) >= 5, [i.key for i in d.items])
    d.hover = 1.0
    L0 = d._layout()
    a, b = int(L0.rest_left), int(L0.rest_left + L0.rest_total)
    prev = None
    mid_edge = icon_jump = 0.0
    R = d.cfg['zoom_range'] * (d.S + d.G)
    for x in range(a, b):
        d.cursor_x = x
        L = d._layout()
        if prev is not None:
            if a + R < x < b - R:
                mid_edge = max(mid_edge, abs(L.left - prev.left), abs(L.left + L.total - prev.left - prev.total))
            for (_, x1, _), (_, x2, _) in zip(prev.slots, L.slots):
                icon_jump = max(icon_jump, abs(x2 - x1))
        prev = L
    t.check('dock edges stay still while the wave is inside', mid_edge < 0.01, mid_edge)
    t.check('icons move smoothly (< 1px per 1px of pointer)', icon_jump < 1.0, icon_jump)
    peak = max(w for _, _, w in d._layout().slots)
    t.check('icon under the pointer is magnified', peak > d.S * 1.3, peak)
    d.hover = 0.0


t.step(2500, setup)
t.step(100, sweep)
t.run()
