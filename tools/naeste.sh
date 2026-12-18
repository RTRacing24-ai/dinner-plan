#!/bin/bash
# Publishes next week's plan as the "Næste uge" page of the Cloudflare version.
# Run by the Saturday plan task after it has pushed next week's plan to the branch "naeste"
# (main + the weekly edits). It merges "naeste" into a temporary copy of "cloudflare", so the page
# gets the Cloudflare code (login, tabs, …), saves that page as naeste.html + naeste.json on
# "cloudflare", runs the Cloudflare tests and pushes. main is not changed.
# On Monday night .github/workflows/promote-next.yml merges "naeste" into main and removes these files.
# Usage (from the repo checkout): tools/naeste.sh
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.."; pwd); cd "$REPO"
export GIT_AUTHOR_NAME="${GIT_AUTHOR_NAME:-Claude}" GIT_AUTHOR_EMAIL="${GIT_AUTHOR_EMAIL:-noreply@anthropic.com}"
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
# Explicit refspecs: a single-branch or shallow clone would otherwise not update origin/naeste and origin/cloudflare
[ -f "$(git rev-parse --git-dir)/shallow" ] && git fetch -q --unshallow origin main 2>/dev/null || true
git fetch -q origin +refs/heads/naeste:refs/remotes/origin/naeste +refs/heads/cloudflare:refs/remotes/origin/cloudflare
WT=$(mktemp -d /tmp/naeste-cf.XXXX); rm -rf "$WT"
git worktree add -q --detach "$WT" origin/cloudflare
trap 'cd "$REPO"; git worktree remove -f "$WT" 2>/dev/null || true' EXIT
cd "$WT"
git merge -q --no-commit --no-ff origin/naeste || { echo "FEJL: naeste kan ikke flettes ind i cloudflare"; exit 1; }
cp index.html /tmp/naeste-page.html
git merge --abort
cp /tmp/naeste-page.html naeste.html
python3 - <<'PY'
import re, json
s = open("naeste.html", encoding="utf-8").read()
w = int(re.search(r"const WEEK=(\d+)", s).group(1))
k = re.search(r'<p class="kicker">([^<]*)</p>', s)
json.dump({"week": w, "label": k.group(1).strip() if k else f"Uge {w}"}, open("naeste.json", "w", encoding="utf-8"), ensure_ascii=False)
print("naeste.json:", open("naeste.json", encoding="utf-8").read())
PY
tests/run_all.sh
git add naeste.html naeste.json
git diff --cached --quiet && { echo "Næste uge er allerede publiceret."; exit 0; }
W=$(python3 -c 'import json;print(json.load(open("naeste.json"))["week"])')
git commit -qm "Næste uge: uge $W"
for i in 1 2 3; do
  git -c push.negotiate=true push -q origin HEAD:cloudflare && { echo "OK: Næste uge (uge $W) er publiceret."; exit 0; }
  git fetch -q origin +refs/heads/cloudflare:refs/remotes/origin/cloudflare && git rebase -q origin/cloudflare
done
echo "FEJL: kunne ikke pushe til cloudflare"; exit 1
