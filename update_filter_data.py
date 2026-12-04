#!/usr/bin/env python3
"""Fetch pristine NeverSink filter exports into filters/stock/.

The filter pipeline layers our customization (filters/spec.py) on top of an
untouched NeverSink export. Re-syncing at a new release means dropping fresh
exports into filters/stock/ and re-running build_filter.py.

    python update_filter_data.py                 # local vs upstream releases
    python update_filter_data.py --latest        # fetch the newest release
    python update_filter_data.py 0.10.4a         # fetch a specific release
    python update_filter_data.py --latest --build   # fetch, then rebuild

Then:  cd filters && python3 build_filter.py && ./deploy.sh

NeverSink's filter version is NOT the game version, and their numbering is not
monotonic: 0.52.0 is from January 2025 while 0.10.4a is from October 2026 — they
renumbered downward. Sorting releases by version number therefore picks the
WRONG one. Everything here orders by commit date instead.

The cockpit's "Update loot filter" button runs exactly this, via lib/dataupdate.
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
    ap.add_argument("tag", nargs="?", help="release tag to fetch, e.g. 0.10.4a")
    ap.add_argument("--latest", action="store_true",
                    help="fetch the most recent release by commit date")
    ap.add_argument("-s", "--strictness", nargs="+",
                    help="strictness levels (default: whatever stock/ already has)")
    ap.add_argument("--build", action="store_true",
                    help="run build_filter.py afterwards")
    args = ap.parse_args()

    try:
        status = dataupdate.filter_status()
    except dataupdate.UpdateError as e:
        print(e, file=sys.stderr)
        return 1

    if not args.tag and not args.latest:
        print("local stock:")
        for tag, levels in (status["local"] or {"(none)": []}).items():
            print(f"  {tag:12} {', '.join(levels)}")
        print("\nupstream releases (oldest first — NOTE: version numbers are NOT "
              "chronological):")
        for r in status["releases"]:
            mark = "  <- you have this" if r["tag"] in status["local"] else ""
            print(f"  {r['date'][:10]}  {r['tag']}{mark}")
        if status["error"]:
            print(f"\n{status['error']}", file=sys.stderr)
        elif status["up_to_date"]:
            print(f"\nup to date on {status['latest_tag']}")
        else:
            print(f"\nnewest is {status['latest_tag']} "
                  f"({status['latest_date'][:10]}); fetch with: "
                  f"python {Path(__file__).name} --latest")
        return 0

    tag = args.tag or status["latest_tag"]
    if not tag:
        print("could not determine a release to fetch", file=sys.stderr)
        return 1
    if args.latest:
        print(f"newest release by commit date: {tag} ({status['latest_date'][:10]})")

    levels = args.strictness or status["strictness"]
    print(f"fetching {tag}: {', '.join(levels)}")
    try:
        r = dataupdate.filter_fetch(tag, levels)
    except dataupdate.UpdateError as e:
        print(e, file=sys.stderr)
        return 1

    for f in r["fetched"]:
        print(f"  {f['strictness']}: wrote {f['file']} "
              f"(VERSION {f['version']}, {f['rules']} rules, {f['bytes']:,} bytes)")
    for f in r["failed"]:
        print(f"  {f['strictness']}: {f['error']}", file=sys.stderr)

    if r["superseded"]:
        print("\nOlder exports are still in stock/ and build_filter.py globs the "
              "whole directory,\nso it will build them too and base.filter ends up "
              "ambiguous. Remove when ready:")
        for n in r["superseded"]:
            print(f"    rm filters/stock/{n}")

    if args.build and r["fetched"]:
        print("\nrebuilding...")
        b = dataupdate.filter_build()
        print(b["output"])
        if not b["ok"]:
            return 1
    else:
        print(f"\n{len(r['fetched'])}/{len(levels)} fetched. "
              f"Next: cd filters && python3 build_filter.py")
    return 0 if len(r["fetched"]) == len(levels) else 1


if __name__ == "__main__":
    sys.exit(main())
