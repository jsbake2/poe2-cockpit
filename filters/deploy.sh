#!/usr/bin/env bash
# Push the built filter, its pristine counterpart, and the sounds to the cockpit
# server. Run this after build_filter.py; then hit "Build profit filter" in the
# cockpit and the poe2-filter-sync timer delivers to the Proton prefix.
#
#   ./deploy.sh                 # deploy the 4-VERY-STRICT pair
#   ./deploy.sh 2-SEMI-STRICT   # deploy a different strictness
#
# Three files land on the server, and it matters that they move together:
#
#   filters/base.filter    the customized filter — what the profit pipeline
#                          prepends its block onto, and what you play with.
#   FilterBlade.filter     the PRISTINE NeverSink export of the SAME version and
#                          SAME strictness. This is the A/B reference: select it
#                          in game to see what stock would have shown, with
#                          strictness held constant so the only difference you
#                          observe is our customization. Deploying a mismatched
#                          strictness here makes the comparison meaningless,
#                          which is why both come from the same run.
#   sounds/                the 19 .mp3 files.
#
# Historically these drifted — the reference sat at 0.9.1a for months while the
# custom filter moved on — because they were copied by hand at different times.
# That is the whole reason this script exists.

set -euo pipefail

STRICTNESS="${1:-4-VERY-STRICT}"
HOST="${POE2_HOST:-10.0.0.16}"
REMOTE="${POE2_REMOTE:-/home/jbaker/poe2}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

stock=$(ls -1 "$HERE"/stock/NeverSink-*-"$STRICTNESS".filter 2>/dev/null | sort -V | tail -1)
built=$(ls -1 "$HERE"/out/submarine-poe2-*-"$STRICTNESS".filter 2>/dev/null | sort -V | tail -1)

[ -n "$stock" ] || { echo "no pristine stock filter for $STRICTNESS in stock/" >&2; exit 1; }
[ -n "$built" ] || { echo "no built filter for $STRICTNESS in out/ — run build_filter.py" >&2; exit 1; }

# Refuse to ship a mismatched pair: the A/B comparison depends on both sides
# being the same upstream release.
ver_of() { grep -m1 '^# VERSION:' "$1" | awk '{print $3}'; }
sv=$(ver_of "$stock"); bv=$(ver_of "$built")
if [ "$sv" != "$bv" ]; then
    echo "version mismatch: stock is $sv but built is $bv." >&2
    echo "Re-run build_filter.py so both come from the same release." >&2
    exit 1
fi

echo "deploying $STRICTNESS @ NeverSink $sv to $HOST:$REMOTE"
echo "  custom    $(basename "$built")"
echo "  reference $(basename "$stock")"

rsync -a --checksum "$built"        "$HOST:$REMOTE/filters/base.filter"
rsync -a --checksum "$stock"        "$HOST:$REMOTE/FilterBlade.filter"
rsync -a --checksum "$HERE/sounds/" "$HOST:$REMOTE/sounds/"

echo
ssh "$HOST" "cd '$REMOTE' && \
  printf '  %-22s %s\n' base.filter \"\$(grep -m1 '^# VERSION:' filters/base.filter | awk '{print \$3}')\" && \
  printf '  %-22s %s\n' FilterBlade.filter \"\$(grep -m1 '^# VERSION:' FilterBlade.filter | awk '{print \$3}')\" && \
  printf '  %-22s %s files\n' sounds/ \"\$(ls sounds | wc -l)\""

echo
echo "Now hit 'Build profit filter' in the cockpit; the sync timer delivers within 10 min."
echo "(or: systemctl --user start poe2-filter-sync.service)"
