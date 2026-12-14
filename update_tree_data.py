#!/usr/bin/env python3
"""Fetch passive-tree data for a game version from Path of Building Community.

Node ids are only stable within a game version — across a patch the tree is
renumbered, so a build imported on 1.0 rendered against 0_4 data shows whole
branches as missing or unreachable. The cockpit keeps one tree file per version
in data/tree/ and picks the one matching each build's declared treeVersion.

Upgrading to a new game tree is therefore a data drop, not a code change:

    python update_tree_data.py            # what upstream has vs what we have
    python update_tree_data.py 1_0        # fetch that version
    python update_tree_data.py --all      # fetch everything missing
    python update_tree_data.py --gems     # gem data (names -> metadata paths)

1_0 ships upstream as Lua only, with no tree.json beside it; that is converted
on the way in (lib/luatable), so release day does not wait for upstream to
publish the JSON.

No restart needed — the version scan is live and layouts are cached per file.
Hard-refresh the browser so it drops any layout it cached for that version.

The cockpit's "Update tree data" button runs exactly this, via lib/dataupdate.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import dataupdate  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("versions", nargs="*", help="versions to fetch, e.g. 1_0")
    ap.add_argument("--all", action="store_true", help="fetch every version we don't have")
    ap.add_argument("--gems", action="store_true",
                    help="fetch gem data (needed to import a written guide)")
    args = ap.parse_args()

    if args.gems:
        try:
            g = dataupdate.gem_fetch()
        except dataupdate.UpdateError as e:
            print(e, file=sys.stderr)
            return 1
        print(f"gems: wrote {g['path']} ({g['gems']:,} gems — "
              f"{g['actives']:,} skills, {g['supports']:,} supports, "
              f"{g['bytes']:,} bytes)")
        if not args.versions and not args.all:
            return 0

    status = dataupdate.tree_status()
    want = [v.strip().replace(".", "_") for v in args.versions if v.strip()]

    if not want and not args.all:
        print(f"local:    {', '.join(status['local']) or '(none)'}")
        print(f"upstream: {', '.join(status['upstream']) or '(unavailable)'}")
        print(f"missing:  {', '.join(status['missing']) or '(none — up to date)'}")
        g = dataupdate.gem_status()
        print(f"gems:     {g['count']:,} ({g['fetched_at'][:10]})" if g["have"]
              else "gems:     (none — fetch with --gems)")
        if status["error"]:
            print(f"\n{status['error']}", file=sys.stderr)
        elif status["missing"]:
            print(f"\nfetch with: python {Path(__file__).name} "
                  f"{' '.join(status['missing'])}")
        return 0

    if args.all:
        want = status["missing"] or want
        if not want:
            print("nothing to fetch — already up to date")
            return 0

    print(f"fetching: {', '.join(want)}")
    ok = 0
    for v in want:
        try:
            r = dataupdate.tree_fetch(v)
        except dataupdate.UpdateError as e:
            print(f"  {v}: {e}", file=sys.stderr)
            continue
        ok += 1
        print(f"  {r['version']}: wrote {r['path']} ({r['bytes']:,} bytes, "
              f"{r['nodes']:,} nodes, {r['groups']:,} groups, "
              f"{r['string_ids']:,} string ids) from {r['source']}")
    print(f"\n{ok}/{len(want)} fetched — live immediately. "
          f"Hard-refresh the browser to drop any cached layout.")
    return 0 if ok == len(want) else 1


if __name__ == "__main__":
    sys.exit(main())
