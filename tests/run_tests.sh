#!/bin/sh
# Runs every tests/test_*.py inside a private virtual X server with a real window manager.
# Usage: tests/run_tests.sh [test_name ...]
# Needs: xvfb (Xvfb, xvfb-run), metacity, dbus (dbus-run-session), python3-gi, gir1.2-wnck-3.0
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -z "$WAVEDOCK_IN_XVFB" ]; then
    export WAVEDOCK_IN_XVFB=1
    exec xvfb-run -a -s "-screen 0 1920x1080x24" dbus-run-session -- "$0" "$@"
fi
export XDG_SESSION_TYPE=x11 NO_AT_BRIDGE=1 GTK_USE_PORTAL=0 WAVEDOCK_NO_SUPERVISOR=1
metacity --replace >/dev/null 2>&1 &
WM=$!
sleep 2
TESTS="$*"
[ -n "$TESTS" ] || TESTS="$(cd "$HERE" && ls test_*.py | sed 's/\.py$//')"
FAILED=""
for t in $TESTS; do
    echo "== $t"
    if ! timeout 180 python3 "$HERE/$t.py" 2>"$HERE/.last_$t.log"; then
        FAILED="$FAILED $t"
        echo "   (stderr in tests/.last_$t.log)"
    fi
done
kill $WM 2>/dev/null
if [ -n "$FAILED" ]; then echo "FAILED:$FAILED"; exit 1; fi
echo "ALL TESTS PASSED"
