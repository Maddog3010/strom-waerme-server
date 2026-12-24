#!/usr/bin/env bash
# Legt die unterschriebene Kanal-Datei auf den Zweig „kanal“. Der Zweig hat immer nur einen Stand.
set -euo pipefail
K="$1"; V="$(cat VERSION)"
case "$K" in beta|stabil) ;; *) echo "beta oder stabil" >&2; exit 1 ;; esac
O="$(mktemp -d)"
if git ls-remote --exit-code --heads origin kanal >/dev/null; then      # der andere Kanal bleibt, wie er ist
  git fetch -q origin kanal
  git --work-tree="$O" checkout -q FETCH_HEAD -- .
  git reset -q
fi
cp "dist/$K.json" "$O/$K.json"
cp "dist/strom-waerme-$V-$K.swupdate" "$O/$K.swupdate"
[ -z "${HA_APP:-}" ] || python3 -m werkzeuge.ha_app "$K" "$O"          # die App für Home Assistant, erst jetzt ist das Abbild da
export GIT_INDEX_FILE="$O/.index"
git --work-tree="$O" add -f "$O"/*.json "$O"/*.swupdate
[ ! -e "$O/repository.yaml" ] || git --work-tree="$O" add -f "$O"/repository.yaml "$O"/strom_waerme*
C="$(git -c user.name=strom-waerme -c user.email=noreply@github.com commit-tree "$(git write-tree)" -m "$K: $V")"
git push -qf origin "$C:refs/heads/kanal"
echo "$K steht auf $V"
