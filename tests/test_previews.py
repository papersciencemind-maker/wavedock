"""Window previews open after resting on an icon, stay while hovered, close on leave."""
from harness import DockTest

t = DockTest('previews', previews=True, preview_delay=500, hide_delay=300)
st = {}


def setup(d):
    t.spawn_windows('previewapp', 3, minimize=[2])


def reveal(d):
    st['it'] = t.item('previewapp')
    t.check('3 windows grouped on one icon', st['it'] is not None and len(st['it'].xids) == 3)
    t.warp(*t.edge_point(st['it']))


def onicon(d):
    t.check('dock revealed', d.shown)
    d.preview.hide_preview()
    d._dwell_item = None
    t.warp(*t.icon_root_point(st['it']))


def quick(d):
    t.check('no preview before the delay', not d.preview.get_visible())


def dwell(d):
    pv = d.preview
    t.check('preview opens after resting', pv.get_visible() and len(pv.cards) == 3)
    t.check('live thumbnails + minimized marker',
            sum(c['thumb'] is not None for c in pv.cards) >= 2 and sum(c['minimized'] for c in pv.cards) == 1)
    if pv.rect:
        r = pv.rect
        t.warp(r[0] + r[2] / 2, r[1] + r[3] / 2)


def inside(d):
    t.check('preview and dock stay open while hovering the preview', d.preview.get_visible() and d.shown)
    t.warp(d.mon.x + 40, d.mon.y + 300)


def gone(d):
    t.check('preview closes after leaving', not d.preview.get_visible())


t.step(2500, setup)
t.step(400, reveal)
t.step(150, onicon)
t.step(600, quick)
t.step(700, dwell)
t.step(800, inside)
t.step(1200, gone)
t.run()
