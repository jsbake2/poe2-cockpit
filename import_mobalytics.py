#!/usr/bin/env python3
"""Import a Mobalytics PoE2 build page as a guide build.

    python import_mobalytics.py https://mobalytics.gg/poe-2/builds/<slug>          # report only
    python import_mobalytics.py https://mobalytics.gg/poe-2/builds/<slug> --save   # write + store

Writes data/guides/<slug>.json (the spec, kept so the build can be re-checked
against later patches) and, with --save, stores it as a build with one variant
per stage. A local HTML file can stand in for the URL with --html.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

from lib import guide, mobalytics

ROOT = Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("url")
    ap.add_argument("--html", help="read the page from this file instead of fetching it")
    ap.add_argument("--save", action="store_true", help="store the build")
    ap.add_argument("--user", default="jbaker")
    args = ap.parse_args()
    try:
        html = Path(args.html).read_text(encoding="utf-8") if args.html else mobalytics.fetch(args.url)
        spec = mobalytics.spec_from_html(html, args.url)
    except httpx.HTTPError as e:
        # Mobalytics refuses some networks outright (the server's, for one).
        print(f"error: could not fetch the page ({e}).\n"
              f"Save it from a browser and pass --html <file>.", file=sys.stderr)
        return 1
    except (mobalytics.MobalyticsError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    out = ROOT / "data" / "guides" / f"{spec['id']}.json"
    if out.exists():
        # Hand-written fields survive a re-import.
        old = json.loads(out.read_text(encoding="utf-8"))
        for k in ("extra_notes", "stage_extra_notes", "scanner_keywords"):
            if k in old:
                spec[k] = old[k]
    made = guide.upsert(spec, imported_by=args.user) if args.save else guide.build_from_spec(spec)
    rep = made["report"]
    out.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{spec['label']}  [{spec['class']} / {spec['ascendancy']}]  by {spec['source']['author']}")
    for st in rep["stages"]:
        flag = "  OVER BUDGET" if st["over_budget"] else ""
        print(f"  {st['label']:<18} to {st['level_to']:>3}  points {st['points_spent']:>3}/{st['points_available']:<3} "
              f"asc {st['ascendancy_nodes']}  skills {st['skills']}  gear {st['gear_slots']}{flag}")
    for key in ("unknown_nodes", "unknown_gems", "unknown_slots", "renamed_gems"):
        if rep.get(key):
            print(f"  {key}: {rep[key]}")
    print(f"spec written to {out.relative_to(ROOT)}")
    print(f"stored as build {made['build'].id}" if args.save else "not stored. Add --save to store it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
