#!/usr/bin/env bash
# Legt die unterschriebene Kanal-Datei auf den Zweig „kanal“. Der Zweig hat immer nur einen Stand.
set -euo pipefail
K="$1"; V="$(cat VERSION)"
case "$K" in beta|stabil) ;; *) echo "beta oder stabil" >&2; exit 1 ;; esac
O="$(mktemp -d)"
git fetch -q origin kanal && git --work-tree="$O" checkout -q FETCH_HEAD -- . && git reset -q || true
cp "dist/$K.json" "$O/$K.json"
cp "dist/strom-waerme-$V-$K.swupdate" "$O/$K.swupdate"
export GIT_INDEX_FILE="$O/.index"
git --work-tree="$O" add -f "$O"/*.json "$O"/*.swupdate
C="$(git -c user.name=strom-waerme -c user.email=noreply@github.com commit-tree "$(git write-tree)" -m "$K: $V")"
git push -qf origin "$C:refs/heads/kanal"
echo "$K steht auf $V"
