#!/usr/bin/env python3
"""Add a written build guide to the cockpit as a real build.

A guide in data/guides/ is prose turned into data: notable names, gem names and
gear priorities per level band. This resolves all of it against the tree and
gem data for the patch the guide names, connects the notables into an
allocation you could actually click, and stores one build variant per band.

    python import_guide.py                        # guides on disk
    python import_guide.py trap-infiltrator       # check it, change nothing
    python import_guide.py trap-infiltrator --save
    python import_guide.py trap-infiltrator --save --buildfile

Checking is the default because the interesting output is the report: which
notables and gems the guide names that this patch does not have, and what each
stage costs against the points a character of that level actually has.

Needs gem data (python update_tree_data.py --gems) and the tree version the
guide declares (python update_tree_data.py 1_0).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import buildfile, gems, guide, store  # noqa: E402


def _print_report(rep: dict, plan: dict) -> None:
    print(f"tree {rep['tree_version']}  "
          f"(quest points assumed: {rep['quest_points_assumed']})")
    print(f"{'stage':18} {'to':>4} {'passives':>9} {'points':>12} "
          f"{'asc':>4} {'skills':>7} {'gear':>5}")
    for s in rep["stages"]:
        budget = f"{s['points_spent']}/{s['points_available']}"
        flag = "  OVER" if s["over_budget"] else ""
        print(f"{s['label'][:18]:18} {s['level_to']:>4} {s['passives']:>9} "
              f"{budget:>12} {s['ascendancy_nodes']:>4} {s['skills']:>7} "
              f"{s['gear_slots']:>5}{flag}")

    for s in plan["stages"]:
        over = s["over_budget"]
        if over:
            print(f"\n  {s['label']}: {over} point(s) more than a level "
                  f"{s['level_to']} character has. Either the band is "
                  f"optimistic or a notable belongs in a later stage.")

    if rep["missing_notables"]:
        print("\nnotables this tree does not have:")
        for m in rep["missing_notables"]:
            hint = f"  did you mean: {', '.join(m['suggestions'])}" if m["suggestions"] else ""
            print(f"  {m['stage']:18} {m['name']}{hint}")
    if rep["unreachable_notables"]:
        print("\nnotables nothing connects to:")
        for m in rep["unreachable_notables"]:
            print(f"  {m['stage']:18} {m['name']} ({m['id']})")
    if rep["unknown_gems"]:
        print("\ngems this patch does not have:")
        for g in rep["unknown_gems"]:
            hint = f"  did you mean: {', '.join(g['suggestions'])}" if g["suggestions"] else ""
            print(f"  {g['stage']:18} {g['skill']}: {g['name']}{hint}")
    if rep["renamed_gems"]:
        pairs = sorted({(g["from"], g["to"]) for g in rep["renamed_gems"]})
        print(f"\ngem names corrected to the game's spelling ({len(pairs)}):")
        for a, b in pairs:
            print(f"  {a} -> {b}")
    if rep["unknown_slots"]:
        print("\ngear slots not recognised:")
        for s in rep["unknown_slots"]:
            print(f"  {s['stage']:18} {s['slot']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("guide", nargs="?", help="guide id or path (data/guides/<id>.json)")
    ap.add_argument("--save", action="store_true",
                    help="write the build into the store (re-import updates in place)")
    ap.add_argument("--buildfile", action="store_true",
                    help="also export the progression .build after saving")
    ap.add_argument("--install", action="store_true",
                    help="with --buildfile, install it into the game's BuildPlanner")
    ap.add_argument("--user", default="jbaker", help="imported_by (default: jbaker)")
    args = ap.parse_args()

    if not args.guide:
        found = guide.available()
        if not found:
            print(f"no guides in {guide.GUIDE_DIR}")
            return 0
        for g in found:
            print(f"  {g['id']:24} {g['stages']} stages  {g['label']}")
        print(f"\ncheck one with: python {Path(__file__).name} {found[0]['id']}")
        return 0

    try:
        spec = guide.load_spec(args.guide)
    except guide.GuideError as e:
        print(e, file=sys.stderr)
        return 1

    if not gems.available():
        print("no gem data — run: python update_tree_data.py --gems", file=sys.stderr)
        return 1

    print(f"{spec.get('label', spec['id'])}  "
          f"[{spec.get('class')} / {spec.get('ascendancy')}]\n")
    try:
        made = (guide.upsert(spec, imported_by=args.user) if args.save
                else guide.build_from_spec(spec, imported_by=args.user))
    except guide.GuideError as e:
        print(e, file=sys.stderr)
        return 1

    _print_report(made["report"], made["plan"])
    b = made["build"]

    if not args.save:
        print(f"\nnothing written. Add --save to store it as "
              f"{len(b.build_variants)} variant(s).")
        return 0

    print(f"\n{'created' if made['created'] else 'updated'} build {b.id} "
          f"({len(b.build_variants)} variants, active {b.active_build_variant_id})")

    if args.buildfile:
        out = buildfile.export_progression(b)
        doc, rep = out["doc"], out["report"]
        errors = buildfile.validate(doc)
        print(f"\n.build: {len(doc.get('passives', []))} passives, "
              f"{len(doc.get('skills', []))} skills, "
              f"{len(doc.get('inventory_slots', []))} slot hints across "
              f"{len(rep.get('stages', []))} stages")
        if errors:
            print("  invalid: " + "; ".join(errors), file=sys.stderr)
            return 1
        if args.install:
            dirs = buildfile.buildplanner_dirs()
            if not dirs:
                print("  no BuildPlanner directory found on this machine",
                      file=sys.stderr)
                return 1
            path = buildfile.install(doc, dirs[0], name=out["name"])
            print(f"  installed {path}")
        else:
            print("  add --install to write it into the game's BuildPlanner")
    return 0


if __name__ == "__main__":
    sys.exit(main())
