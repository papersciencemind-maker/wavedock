"""Dodge mode: visible while nothing covers it, hides when a window overlaps it."""
from harness import DockTest

t = DockTest('dodge', hide_mode='dodge', hide_delay=200)


def start(d):
    t.warp(d.mon.x + 200, d.mon.y + 200)


def empty(d):
    t.check('visible when no window covers the dock', d.shown)
    t.spawn_windows('bigwin', 1, extra=['--cover-bottom'])


def covered(d):
    t.check('hides when a window covers the dock area', not d.shown and d._overlap)
    t.warp(*t.edge_point())


def edge(d):
    t.check('edge still reveals it while covered', d.shown)


t.step(1000, start)
t.step(3000, empty)
t.step(400, covered)
t.step(10, edge)
t.run()
