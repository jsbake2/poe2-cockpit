"""Tests for the Lua data-table parser.

    python -m lib.test_luatable

The payoff test is the last one: parsing upstream's 0_5 tree.lua must reproduce
its published tree.json, which is the only real proof that a tree converted
from Lua (1_0 ships no JSON) is interchangeable with a downloaded one. It is
skipped unless tree.lua is present, since the repo stores only the JSON.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

if __package__ in (None, ""):                      # python lib/test_luatable.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from lib import dataupdate, luatable
else:
    from . import dataupdate, luatable

ROOT = Path(__file__).resolve().parent.parent


def check(name, got, want):
    if got != want:
        raise AssertionError(f"{name}: got {got!r}, want {want!r}")


def test_scalars():
    check("int", luatable.loads("{ a=1 }"), {"a": 1})
    check("negative float", luatable.loads("{ x=-15304.90389222 }"),
          {"x": -15304.90389222})
    check("exponent", luatable.loads("{ x=1e3 }"), {"x": 1000.0})
    check("bools", luatable.loads("{ t=true, f=false }"), {"t": True, "f": False})
    check("nil", luatable.loads("{ n=nil }"), {"n": None})
    check("return prefix", luatable.loads("return { a=1 }"), {"a": 1})


def test_strings():
    check("escapes", luatable.loads(r'{ s="a\"b\\c" }'), {"s": 'a"b\\c'})
    # The tree's flavour text uses \n escapes; Lua semantics say that is a
    # newline, which is also what renders correctly.
    check("newline", luatable.loads(r'{ s="one\ntwo" }'), {"s": "one\ntwo"})
    check("bracket key", luatable.loads('{ ["Art/2D.png"]={ w=1 } }'),
          {"Art/2D.png": {"w": 1}})


def test_arrays_and_objects():
    check("array", luatable.loads("{ [1]=10, [2]=20, [3]=30 }"), [10, 20, 30])
    check("positional array", luatable.loads("{ 10, 20 }"), [10, 20])
    check("empty", luatable.loads("{ }"), [])
    # Node ids are sparse and large: that must stay an object, or a 4,900-node
    # tree would become a 65,000-entry array.
    check("sparse stays object", luatable.loads("{ [55]={x=1}, [33722]={x=2} }"),
          {"55": {"x": 1}, "33722": {"x": 2}})
    check("nested", luatable.loads("{ a={ b={ [1]=1 } } }"), {"a": {"b": [1]}})
    check("trailing comma", luatable.loads("{ a=1, b=2, }"), {"a": 1, "b": 2})
    check("semicolons", luatable.loads("{ a=1; b=2 }"), {"a": 1, "b": 2})


def test_comments_and_errors():
    check("line comment", luatable.loads("-- hello\nreturn { a=1 }"), {"a": 1})
    for bad in ("{ a=1", "{ a= }", "{ } junk", "", "{ a=print(1) }"):
        try:
            luatable.loads(bad)
        except luatable.LuaParseError:
            continue
        raise AssertionError(f"expected a parse error for {bad!r}")


def test_groups_normalisation():
    """1-based with holes -> 0-based dense, which is what tree.py indexes."""
    data = {"groups": {"1": {"x": 1}, "2": {"x": 2}, "4": {"x": 4}}}
    dataupdate._groups_to_array(data)
    check("groups", data["groups"], [{"x": 1}, {"x": 2}, None, {"x": 4}])
    untouched = {"groups": [{"x": 1}]}
    dataupdate._groups_to_array(untouched)
    check("already an array", untouched["groups"], [{"x": 1}])


def test_converted_tree_is_well_formed():
    """Whatever produced data/tree/tree_1_0.json, it must look like a tree."""
    path = ROOT / "data" / "tree" / "tree_1_0.json"
    if not path.exists():
        print("  (skipped tree_1_0 shape check: not fetched)")
        return
    raw = json.loads(path.read_text(encoding="utf-8"))
    for key, want in (("nodes", dict), ("groups", list), ("constants", dict),
                      ("classes", list)):
        if not isinstance(raw.get(key), want):
            raise AssertionError(f"tree_1_0 {key} is {type(raw.get(key)).__name__}")
    nodes = {int(k): v for k, v in raw["nodes"].items() if k.isdigit()}
    if len(nodes) < 4000:
        raise AssertionError(f"tree_1_0 has only {len(nodes)} numeric nodes")
    if not all(n.get("stringId") for n in nodes.values()):
        raise AssertionError("tree_1_0 has nodes without a stringId")
    # Node group ids are 1-based into a 0-based array; an off-by-one here is
    # the difference between a rendered tree and a pile of nodes at the origin.
    worst = max(n["group"] for n in nodes.values() if isinstance(n.get("group"), int))
    if worst > len(raw["groups"]):
        raise AssertionError(f"group {worst} outside groups[{len(raw['groups'])}]")


def test_round_trip_against_published_json():
    lua_path = os.environ.get("POE2_TREE_LUA_0_5", "")
    ref_path = ROOT / "data" / "tree" / "tree_0_5.json"
    if not lua_path or not Path(lua_path).exists() or not ref_path.exists():
        print("  (skipped 0_5 round-trip: set POE2_TREE_LUA_0_5 to upstream's "
              "tree.lua to run it)")
        return
    got = luatable.loads(Path(lua_path).read_text(encoding="utf-8"))
    dataupdate._groups_to_array(got)
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    check("top-level keys", sorted(got), sorted(ref))
    for key in sorted(ref):
        if key == "nodes":
            continue
        if got[key] != ref[key]:
            raise AssertionError(f"0_5 round-trip differs at {key!r}")
    check("node ids", sorted(got["nodes"]), sorted(ref["nodes"]))
    # Upstream regenerates tree.lua more often than tree.json, so the two can
    # legitimately disagree on data that has since changed -- in 0_5 that is
    # attribute nodes gaining Pathfinder `options`, and flavour text, where
    # the published JSON carries a literal "\n" that Lua spells as a newline.
    drifted: dict[str, int] = {}
    for nid, a in got["nodes"].items():
        b = ref["nodes"][nid]
        for field in set(a) | set(b):
            if a.get(field) != b.get(field):
                drifted[field] = drifted.get(field, 0) + 1
    unexpected = {k: v for k, v in drifted.items()
                  if k not in ("options", "flavourText")}
    if unexpected:
        raise AssertionError(f"0_5 round-trip differs in {unexpected}")
    print(f"  (0_5 round-trip exact apart from upstream drift: {drifted})")


def main() -> int:
    for fn in (test_scalars, test_strings, test_arrays_and_objects,
               test_comments_and_errors, test_groups_normalisation,
               test_converted_tree_is_well_formed,
               test_round_trip_against_published_json):
        fn()
    print("lib.luatable tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
