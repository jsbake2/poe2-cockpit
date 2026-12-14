#!/usr/bin/env python3
"""Export a stored build as a `.build` file for PoE2's in-game Build Planner.

The game watches Documents/My Games/Path of Exile 2/BuildPlanner/ and loads
changes live, so --install is the whole workflow: no restart, no import step.

    python export_build.py                     # list builds
    python export_build.py titan               # write ./Warrior Titan.build
    python export_build.py titan --install     # write into the game directory
    python export_build.py --all --install     # every enabled build
    python export_build.py titan -v v2         # a specific variant
    python export_build.py witch --progression # one file for the whole run
    python export_build.py --check some.build  # validate a file we didn't write

With --progression, a build whose variant labels state level ranges ("1-16
(A1)", "42-60", "60+") becomes a single file that changes what it recommends as
you level, using the format's level_interval. That is what the field is for, and
it beats a static snapshot during a campaign run.

A build is matched by id, or by any unique case-insensitive substring of its
label. Passive ids are version-specific, so the export uses the tree version
the build declares; --tree-version overrides that for a build you have already
re-verified against a newer tree.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import buildfile, store, tree  # noqa: E402


def _find(builds: dict, needle: str) -> list:
    if needle in builds:
        return [builds[needle]]
    n = needle.lower()
    return [b for b in builds.values() if n in (b.label or "").lower()]


def _summarise(rep: dict) -> list[str]:
    """Lines describing what did and did not survive the translation."""
    out = []
    if rep.get("progression"):
        out.append(f"stages        {len(rep['stages'])} level bands")
        for st in rep["stages"]:
            lo, hi = st["band"]
            out.append(f"  {lo:>3}-{hi:<3}     {st['label']} ({st['passives']} passives)")
        for x in rep.get("skipped_variants") or []:
            out.append(f"  not a stage  {x['label']} (alternative to the final stage)")
        out.append(f"passives      {rep['passives']} total, "
                   f"{rep['banded_passives']} level-banded")
    else:
        out.append(f"passives      {rep['passives']}/{rep['passives_requested']}"
                   f"  ({rep['weapon_set_passives']} weapon-set specific)")
    out += [f"skills        {rep['skills']} active, {rep['supports']} supports",
            f"slot hints    {rep['inventory_slots']}"]
    if rep["ascendancy_id"]:
        out.append(f"ascendancy    {rep['ascendancy']} -> {rep['ascendancy_id']}")
    else:
        out.append("ascendancy    none (the planner will not preselect one)")
    v = rep["export_version"] or "(unversioned)"
    note = "" if rep["exact_tree"] else f" -- rendered against {rep['rendered_version']}"
    out.append(f"tree version  {v}{note}")
    if rep["unresolved_passives"]:
        ids = ", ".join(str(i) for i in rep["unresolved_passives"][:8])
        out.append(f"DROPPED       {len(rep['unresolved_passives'])} passives with no id "
                   f"in this tree: {ids}")
    if rep["dropped_slots"]:
        out.append(f"DROPPED       slots the format cannot carry: "
                   f"{', '.join(rep['dropped_slots'])}")
    if rep["extra_actives"]:
        out.append(f"note          {rep['extra_actives']} socket group(s) held more than "
                   f"one active gem; only the first keeps that group's supports")
    if rep["disabled_groups"]:
        out.append(f"note          skipped {rep['disabled_groups']} disabled socket group(s)")
    if not rep["had_pob_code"]:
        # A guide build (lib/guide.py) has gem names rather than a PoB export,
        # which the exporter resolves through the game's gem data -- so "no PoB
        # code" only costs the weapon-set split, not the skills.
        out.append("note          no PoB code: gems resolved by name, and no "
                   "weapon-set split is available"
                   if rep["skills"] else
                   "note          no PoB code stored, so no skills could be exported")
    return out


def _write(doc: dict, rep: dict, args, name: str) -> int:
    errs = buildfile.validate(doc)
    fname = buildfile.filename_for(name)
    print(f"\n{name}  ->  {fname}")
    for line in _summarise(rep):
        print(f"  {line}")
    if errs:
        print("\n  INVALID -- not written:", file=sys.stderr)
        for e in errs[:10]:
            print(f"    {e}", file=sys.stderr)
        return 1

    if args.install:
        dirs = ([Path(args.dir).expanduser()] if args.dir
                else buildfile.buildplanner_dirs())
        if not dirs:
            print("\n  could not find a BuildPlanner directory. Pass --dir, or set "
                  f"{buildfile.BUILDPLANNER_ENV}.", file=sys.stderr)
            return 1
        try:
            r = buildfile.install(doc, dirs[0], name=fname)
        except (OSError, ValueError) as e:
            print(f"\n  install failed: {e}", file=sys.stderr)
            return 1
        print(f"  {'replaced' if r['replaced'] else 'installed'}: {r['path']} "
              f"({r['bytes']:,} bytes)")
    else:
        out = Path(args.dir or ".").expanduser() / fname
        out.write_text(buildfile.to_json(doc), encoding="utf-8")
        print(f"  wrote: {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("build", nargs="?", help="build id, or part of its label")
    ap.add_argument("-v", "--variant", default="", help="variant id (default: active)")
    ap.add_argument("--all", action="store_true", help="export every enabled build")
    ap.add_argument("--progression", action="store_true",
                    help="one level-banded file covering every labelled variant")
    ap.add_argument("--endgame-variant", default="",
                    help="with --progression: which unbanded variant is the final stage")
    ap.add_argument("--stages", action="store_true",
                    help="show the level bands --progression would use, and stop")
    ap.add_argument("--install", action="store_true",
                    help="write into the game's BuildPlanner directory")
    ap.add_argument("--dir", default="", help="output or BuildPlanner directory")
    ap.add_argument("--tree-version", default="",
                    help="export against this tree instead of the declared one")
    ap.add_argument("--author", default="", help="author field (omitted by default)")
    ap.add_argument("--link", default="", help="link field, e.g. the guide URL")
    ap.add_argument("--no-items", action="store_true", help="omit gear hints")
    ap.add_argument("--no-skills", action="store_true", help="omit gem hints")
    ap.add_argument("--check", metavar="FILE", help="validate an existing .build file")
    args = ap.parse_args()

    if args.check:
        try:
            doc = json.loads(Path(args.check).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"{args.check}: {e}", file=sys.stderr)
            return 1
        errs = buildfile.validate(doc)
        if errs:
            print(f"{args.check}: {len(errs)} problem(s)")
            for e in errs:
                print(f"  {e}")
            return 1
        n = len(doc.get("passives") or [])
        print(f"{args.check}: valid ({doc.get('name','?')}, {n} passives)")
        return 0

    s = store.load()
    builds = s.builds
    if not args.build and not args.all:
        dirs = buildfile.buildplanner_dirs()
        print(f"tree versions: {', '.join(tree.available_versions())} "
              f"(latest {tree.latest_version()})")
        print(f"BuildPlanner:  {dirs[0] if dirs else '(not found -- use --dir)'}")
        print()
        for b in builds.values():
            t = b.tree
            flag = " [disabled]" if getattr(b, "disabled", False) else ""
            vs = [v.id for v in (b.build_variants or [])]
            print(f"  {b.id:14} {b.label}{flag}")
            print(f"  {'':14} tree {tree.normalize_version(t.version or '') or '(none)'}"
                  f", variants: {', '.join(vs) or '(none)'}")
        print(f"\nexport with: python {Path(__file__).name} <id-or-label> --install")
        return 0

    targets = list(builds.values()) if args.all else _find(builds, args.build)
    if not targets:
        print(f"no build matching {args.build!r}", file=sys.stderr)
        return 1
    if len(targets) > 1 and not args.all:
        print(f"{args.build!r} matches {len(targets)} builds — be more specific:",
              file=sys.stderr)
        for b in targets:
            print(f"  {b.id}  {b.label}", file=sys.stderr)
        return 1
    if args.all:
        targets = [b for b in targets if not getattr(b, "disabled", False)]
        if not targets:
            print("every build is disabled — nothing to export", file=sys.stderr)
            return 1

    if args.stages:
        for b in targets:
            plan = buildfile.plan_progression(b, endgame_variant=args.endgame_variant)
            print(f"\n{b.label}")
            for st in plan["stages"]:
                lo, hi = st["band"]
                print(f"  levels {lo:>3}-{hi:<3}  {st['id']:4} {st['label']}")
            for x in plan["skipped"]:
                print(f"  (alternative, not a stage)  {x['id']:4} {x['label']}")
            if not plan["usable"]:
                print(f"  no progression file: {plan['why']}")
        return 0

    rc = 0
    for b in targets:
        if args.progression:
            try:
                r = buildfile.export_progression(
                    b, author=args.author, link=args.link,
                    version=args.tree_version,
                    endgame_variant=args.endgame_variant,
                    include_items=not args.no_items,
                    include_skills=not args.no_skills)
            except ValueError as e:
                print(f"\n{b.label}: {e}", file=sys.stderr)
                rc |= 1
                continue
        else:
            r = buildfile.export(b, variant_id=args.variant, author=args.author,
                                 link=args.link, version=args.tree_version,
                                 include_items=not args.no_items,
                                 include_skills=not args.no_skills)
        rc |= _write(r["doc"], r["report"], args, r["name"])
    return rc


if __name__ == "__main__":
    sys.exit(main())
