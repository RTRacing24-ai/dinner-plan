#!/bin/bash
# Runs every test against the code in this checkout.
#   - Cloudflare version (login, admin, rights, price hunter, recipe editor, offline helper, security):
#     only when functions/_middleware.js exists, i.e. on the "cloudflare" branch.
#   - GitHub version, including the checks the Sunday plan task runs before it publishes.
# Needs: Node 22.13+ (uses node:sqlite as a stand-in for Cloudflare D1), Python 3 with Playwright + Chromium
#   pip install playwright && python3 -m playwright install chromium
# Usage: tests/run_all.sh        (from anywhere)
set -u
cd "$(dirname "$0")"
TESTS=$(pwd); REPO=$(cd ..; pwd); FAIL=0
PIDS=""
stop() { for p in $PIDS; do kill "$p" 2>/dev/null; wait "$p" 2>/dev/null; done; PIDS=""; sleep 0.4; }
trap stop EXIT

if [ -f "$REPO/functions/_middleware.js" ]; then
  for t in e2e e2e2 e2e3 rec sw sec next feat fix xtra imp shopdays; do
    stop
    POPUP=$([ "$t" = feat ] && echo 1) SHOPDAYS=$([ "$t" = shopdays ] && echo 1) WATCH="$TESTS/fixtures/watch.json" node --no-warnings "$TESTS/server.mjs" > "/tmp/madplan-test-server-$t.log" 2>&1 &
    PIDS=$!
    sleep 1.3
    out=$(timeout 280 python3 "$TESTS/$t.py" 2>&1)
    p=$(echo "$out" | grep -c "^PASS"); f=$(echo "$out" | grep -c "^FAIL ")
    tb=$(echo "$out" | grep -c "Traceback"); pe=$(echo "$out" | grep -E "errors:? \[[^]]" | head -1)
    echo "$t: $p passed, $f failed${pe:+ · $pe}"
    echo "$out" | grep "^FAIL " | sed 's/^/   /'
    [ "$tb" -gt 0 ] && { echo "$out" | tail -5 | sed 's/^/   /'; FAIL=1; }
    [ "$f" -gt 0 ] || [ -n "$pe" ] && FAIL=1
  done
else
  echo "(Cloudflare tests skipped: functions/_middleware.js is only on the cloudflare branch)"
fi

stop
python3 -m http.server 8799 --directory "$REPO" >/dev/null 2>&1 &
PIDS=$!
sleep 1
out=$(python3 "$TESTS/ghtask.py" 2>&1)
p=$(echo "$out" | grep -c "^PASS"); f=$(echo "$out" | grep -c "^FAIL ")
echo "github: $p passed, $f failed · $(echo "$out" | grep errors)"
echo "$out" | grep "^FAIL " | sed 's/^/   /'
[ "$f" -gt 0 ] && FAIL=1

[ $FAIL = 0 ] && echo "ALL OK" || echo "SOMETHING FAILED"
exit $FAIL
