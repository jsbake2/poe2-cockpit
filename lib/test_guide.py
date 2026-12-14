"""Tests for turning a written guide into a build.

    python -m lib.test_guide

The important ones are connectivity and the real guide: a plan whose notables
are not joined to the class start is not a tree anyone can click, and every
guide actually shipped in data/guides/ has to resolve completely against the
patch it declares -- otherwise the build quietly describes something else.

Skipped where the data they need has not been fetched (tree version, gems),
so a fresh checkout still runs the suite.
"""

from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from lib import buildfile, gems, guide, store, tree, treeplan
else:
    from . import buildfile, gems, guide, store, tree, treeplan

TREE_VERSION = "1_0"
# Past here a build is doing map/endgame content, not campaign levelling.
ENDGAME_LEVEL = 65


def check(name, got, want):
    if got != want:
        raise AssertionError(f"{name}: got {got!r}, want {want!r}")


def _have_tree() -> bool:
    return TREE_VERSION in tree.available_versions()


def test_points_at_level():
    check("level 1", treeplan.points_at_level(1, 24), 24)
    check("level 100", treeplan.points_at_level(100, 24), 123)
    check("clamped", treeplan.points_at_level(9999, 24), 123)
    check("no quest points", treeplan.points_at_level(10, 0), 9)


def test_resolve_names():
    if not _have_tree():
        print("  (skipped name resolution: no 1_0 tree)")
        return
    res = treeplan.resolve_names(["Engineering Enigma", "Weak Points"], TREE_VERSION)
    check("found one", sorted(res["found"]), ["Engineering Enigma"])
    check("missed one", [m["name"] for m in res["missing"]], ["Weak Points"])
    # A name from another patch must be reported, not silently skipped.
    if not res["missing"][0]["suggestions"]:
        raise AssertionError("a missing notable should come with suggestions")
    asc = treeplan.resolve_names(["Expert Planning"], TREE_VERSION,
                                 ascendancy="Infiltrator")
    check("ascendancy notable", len(asc["found"]), 1)


def test_plan_is_connected_and_legal():
    if not _have_tree():
        print("  (skipped planning: no 1_0 tree)")
        return
    stages = [
        {"label": "1-20", "level_to": 20,
         "notables": ["Engineering Enigma", "Catalytic Trigger"],
         "ascendancy_notables": ["Expert Planning"]},
        {"label": "21-60", "level_to": 60, "notables": ["Clever Construction"]},
    ]
    plan = treeplan.plan(stages, class_name="Shadow", version=TREE_VERSION,
                         ascendancy="Infiltrator")
    check("no missing names", plan["missing"], [])
    check("nothing unreachable", plan["unreachable"], [])
    check("start node", plan["start_node"], treeplan.class_start("Shadow", TREE_VERSION))

    raw = treeplan._raw_nodes(TREE_VERSION)
    layout = tree.load_layout(tree.tree_path_for(TREE_VERSION))
    adj: dict[int, set[int]] = {}
    for e in layout["edges"]:
        adj.setdefault(e["a"], set()).add(e["b"])
        adj.setdefault(e["b"], set()).add(e["a"])

    for stage in plan["stages"]:
        alloc = set(stage["nodes"])
        main = {n for n in alloc if not raw[n].get("ascendancyName")}
        # Walk the allocation itself: a plan is only clickable if every node is
        # joined to the class start through other allocated nodes.
        seen = {plan["start_node"]}
        q = deque(seen)
        while q:
            for nxt in adj.get(q.popleft(), ()):
                if nxt in main and nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        if seen != main:
            raise AssertionError(
                f"{stage['label']}: {len(main - seen)} node(s) not connected "
                f"to the class start")
        # Later stages keep what earlier ones took.
        check(f"{stage['label']} cumulative",
              set(plan["stages"][0]["nodes"]) <= alloc, True)
        # No other class's start node was used as a shortcut.
        foreign = [n for n in main
                   if raw[n].get("classesStart") and n != plan["start_node"]]
        check(f"{stage['label']} no foreign starts", foreign, [])
        if stage["points_spent"] > stage["points_available"]:
            raise AssertionError(f"{stage['label']} is over budget in a test plan")


def test_gem_lookup():
    if not gems.available():
        print("  (skipped gem lookup: no gem data)")
        return
    # The tier numeral is part of the name; guides drop it constantly.
    check("tier fallback", gems.find("Ice Bite")["name"], "Ice Bite I")
    check("exact tier", gems.find("Ice Bite II")["name"], "Ice Bite II")
    # Only `gameId` may reach a .build: the table key is a legacy path.
    check("martial tempo id", gems.game_id("Rapid Attacks I"),
          "Metadata/Items/Gems/SupportGemMartialTempo")
    check("not a 1.0 gem", gems.find("Cold Penetration"), None)
    if "Elemental Penetration" not in gems.suggest("Cold Penetration"):
        raise AssertionError("suggestions should offer the gem that replaced it")
    found, missing = gems.resolve(["Cluster Trap", "Nonsense Gem"])
    check("resolve found", [g["name"] for g in found], ["Cluster Trap"])
    check("resolve missing", missing, ["Nonsense Gem"])


def test_build_from_spec():
    if not _have_tree() or not gems.available():
        print("  (skipped spec build: data not fetched)")
        return
    spec = {
        "id": "test-guide", "label": "Test — Guide", "class": "Shadow",
        "ascendancy": "Infiltrator", "tree_version": TREE_VERSION,
        "stages": [
            {"label": "1-20 (A1)", "level_to": 20,
             "notables": ["Engineering Enigma"],
             "skills": [{"label": "Traps", "gems": ["Freezing Trap", "Ice Bite",
                                                    "Cold Penetration"]}],
             "gear": {"Weapon 1": {"base": "Clay Trap", "mods": ["Phys"]},
                      "Nonexistent Slot": {"base": "x"}}},
            {"label": "21-60 (A2)", "level_to": 60,
             "notables": ["Clever Construction"],
             "skills": [{"label": "Traps", "gems": ["Cluster Trap"]}],
             "gear": {"Weapon 1": {"unique": "Goldrim"}}},
        ],
    }
    made = guide.build_from_spec(spec, imported_by="tester")
    b, rep = made["build"], made["report"]
    check("variants", [v.id for v in b.build_variants], ["v1", "v2"])
    check("labels keep their bands", [v.label for v in b.build_variants],
          ["1-20 (A1)", "21-60 (A2)"])
    check("class", (b.character_class, b.ascendancy), ("Shadow", "Infiltrator"))
    check("guide id recorded", b.source_guide, "test-guide")
    check("tree version", b.build_variants[0].tree.version, TREE_VERSION)
    check("gem renamed", [(g["from"], g["to"]) for g in rep["renamed_gems"]],
          [("Ice Bite", "Ice Bite I")])
    check("unknown gem reported", [g["name"] for g in rep["unknown_gems"]],
          ["Cold Penetration"])
    check("unknown slot reported", [s["slot"] for s in rep["unknown_slots"]],
          ["Nonexistent Slot"])
    check("unique kept as a unique", b.build_variants[1].items["Weapon 1"].rarity,
          "unique")
    # The stage labels are what the progression exporter reads.
    check("band parses", buildfile.parse_level_range(b.build_variants[0].label),
          (1, 20))

    # ... and the whole point: it exports as a levelling .build.
    out = buildfile.export_progression(b)
    errs = buildfile.validate(out["doc"])
    check("valid .build", errs, [])
    doc = out["doc"]
    check("ascendancy id", doc["ascendancy"], "Shadow2")
    ids = [s["id"] for s in doc["skills"]]
    if "Metadata/Items/Gems/SkillGemFreezingTrap" not in ids:
        raise AssertionError("gem names did not resolve to metadata paths")
    if any(str(p.get("id") if isinstance(p, dict) else p).isdigit()
           for p in doc["passives"]):
        raise AssertionError("a numeric node id leaked into the .build")
    # Freezing Trap is dropped in the last stage, so its advice must expire.
    fz = next(s for s in doc["skills"]
              if s["id"].endswith("SkillGemFreezingTrap"))
    check("dropped skill expires", fz["level_interval"], [1, 20])


def test_exact_nodes_are_used_as_written():
    """A spec that lists node ids is not re-planned, and bad ids are reported."""
    if not _have_tree() or not gems.available():
        print("  (skipped exact nodes: data not fetched)")
        return
    start = treeplan.class_start("Shadow", TREE_VERSION)
    plan = treeplan.plan([{"label": "x", "level_to": 20,
                           "notables": ["Engineering Enigma"]}],
                         class_name="Shadow", version=TREE_VERSION)
    nodes = plan["stages"][0]["nodes"]
    spec = {"id": "exact", "class": "Shadow", "ascendancy": "Infiltrator",
            "tree_version": TREE_VERSION, "extra_notes": "ours",
            "notes": "theirs",
            "stages": [{"label": "1-20 (A1)", "level_to": 20,
                        "nodes": nodes + [999999999]}]}
    made = guide.build_from_spec(spec)
    check("allocation kept", made["build"].build_variants[0].tree.nodes, nodes)
    check("bad id reported", [n["node"] for n in made["report"]["unknown_nodes"]],
          [999999999])
    check("points exclude the start node", made["report"]["stages"][0]["points_spent"],
          len([n for n in nodes if n != start]))
    check("our notes follow theirs", made["build"].notes, "theirs\n\nours")


def test_shipped_guides_resolve_completely():
    """Every guide in data/guides/ must resolve against its own patch."""
    found = guide.available()
    if not found:
        print("  (skipped shipped guides: none in data/guides)")
        return
    checked = 0
    for g in found:
        spec = guide.load_spec(g["path"])
        version = tree.normalize_version(spec.get("tree_version") or "")
        if version and version not in tree.available_versions():
            print(f"  (skipped {g['id']}: tree {version} not fetched)")
            continue
        if not gems.available():
            print(f"  (skipped {g['id']}: no gem data)")
            continue
        made = guide.build_from_spec(spec)
        rep = made["report"]
        for field in ("missing_notables", "unreachable_notables",
                      "unknown_gems", "unknown_slots", "unknown_nodes"):
            if rep[field]:
                raise AssertionError(f"{g['id']}: {field} -> {rep[field]}")
        for stage in rep["stages"]:
            if stage["over_budget"]:
                raise AssertionError(
                    f"{g['id']}: stage {stage['label']} needs "
                    f"{stage['points_spent']} points at level "
                    f"{stage['level_to']}, which has "
                    f"{stage['points_available']}")
        errs = buildfile.validate(buildfile.export_progression(made["build"])["doc"])
        if errs:
            raise AssertionError(f"{g['id']}: .build invalid -> {errs}")
        checked += 1
    if checked:
        print(f"  ({checked} shipped guide(s) resolved and exported clean)")


def test_shipped_guides_are_visible_in_the_ui():
    """A guide must be filed under a phase the user will actually look at.

    The build list filters on `phase`, and the cockpit opens on Endgame. A
    guide that levels you through the campaign AND into maps filed as
    "leveling" is in the store, served by the API, and invisible -- which is
    exactly how the first shipped guide went missing.
    """
    for g in guide.available():
        spec = guide.load_spec(g["path"])
        phase = str(spec.get("phase") or "leveling")
        if phase not in ("leveling", "endgame", "both"):
            raise AssertionError(f"{g['id']}: phase {phase!r} is not a filter the UI has")
        tops = [st.get("level_to") or 0 for st in spec.get("stages") or []]
        if tops and max(tops) >= ENDGAME_LEVEL and phase == "leveling":
            raise AssertionError(
                f"{g['id']}: stages run to level {max(tops)} but it is filed as "
                f"'leveling', so it never appears in the Endgame list")


def main() -> int:
    for fn in (test_points_at_level, test_resolve_names,
               test_plan_is_connected_and_legal, test_gem_lookup,
               test_build_from_spec, test_exact_nodes_are_used_as_written,
               test_shipped_guides_resolve_completely,
               test_shipped_guides_are_visible_in_the_ui):
        fn()
    print("lib.guide tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
