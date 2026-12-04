"""Tests for lib.buildfile — the PoE2 `.build` exporter.

The payoff test is the last one: our validator has to accept every real
game-accepted .build file on this machine. Everything the game actually reads
is a fixture we did not write, so if the validator disagrees with one of those,
the validator is wrong.

Run: .venv/bin/python -m lib.test_buildfile
"""

from __future__ import annotations

import glob
import json
import tempfile
import zlib
import base64
from pathlib import Path

from . import buildfile, store, tree

# Two socket groups with real gemIds, a disabled group, a group whose gems have
# no gemId at all (older PoB exports), and weapon-set-specific passives.
XML = """<PathOfBuilding>
  <Build level="90" className="Druid" ascendClassName="Oracle"/>
  <Tree activeSpec="1">
    <Spec treeVersion="0_5" ascendancyInternalId="Druid1" nodes="{nodes}">
      <WeaponSet1 nodes="{w1}"/>
      <WeaponSet2 nodes="{w2}"/>
    </Spec>
  </Tree>
  <Skills activeSkillSet="1">
    <SkillSet id="1">
      <Skill enabled="true">
        <Gem gemId="Metadata/Items/Gem/SkillGemWolfShred" nameSpec="Shred"/>
        <Gem gemId="Metadata/Items/Gems/SupportGemPrimalArmamentTwo" nameSpec="X II"/>
      </Skill>
      <Skill enabled="true">
        <Gem gemId="Metadata/Items/Gems/SupportGemGlaciation" nameSpec="Freeze"/>
        <Gem gemId="Metadata/Items/Gems/SkillGemHeraldOfIce" nameSpec="Herald of Ice"/>
        <Gem gemId="Metadata/Items/Gem/SkillGemBerserk" nameSpec="Berserk"/>
      </Skill>
      <Skill enabled="false">
        <Gem gemId="Metadata/Items/Gem/SkillGemBarkskin" nameSpec="Barkskin"/>
      </Skill>
      <Skill enabled="true"><Gem nameSpec="Ancient Gem With No Id"/></Skill>
    </SkillSet>
  </Skills>
  <Items activeItemSet="1">
    <Item id="1">Rarity: UNIQUE
Headhunter
Heavy Belt
</Item>
    <ItemSet id="1"><Slot name="Belt" itemId="1"/></ItemSet>
  </Items>
</PathOfBuilding>"""


def encode(xml: str) -> str:
    return base64.urlsafe_b64encode(zlib.compress(xml.encode())).decode()


def _nodes(version: str, n: int = 12) -> list[int]:
    """Real node ids from a real tree, so stringIds actually resolve."""
    return sorted(tree.string_ids_for(version))[:n]


def main() -> None:
    ver = tree.latest_version()
    ids = _nodes(ver)
    sids = tree.string_ids_for(ver)
    xml = XML.format(nodes=",".join(map(str, ids)),
                     w1=",".join(map(str, ids[:3])),
                     w2=",".join(map(str, ids[3:5])))

    b = store.Build(id="t1", label="Werewolf", phase="endgame",
                    character_class="Druid", ascendancy="Oracle",
                    pob_code=encode(xml))
    b.tree = store.StoredTree(class_name="Druid", ascendancy="Oracle",
                              version=ver, nodes=list(ids))
    b.items = {"Belt": store.StoredItem(slot="Belt", name="Headhunter",
                                        base="Heavy Belt", rarity="Unique")}

    r = buildfile.export(b)
    doc, rep = r["doc"], r["report"]
    assert buildfile.validate(doc) == [], buildfile.validate(doc)

    # --- Passives are string ids, not numbers, and weapon sets survive.
    assert doc["ascendancy"] == "Druid1", doc["ascendancy"]
    assert len(doc["passives"]) == len(ids), rep
    flat = {p["id"] if isinstance(p, dict) else p for p in doc["passives"]}
    assert flat == {sids[i] for i in ids}, "passives must be stringIds"
    assert all(not str(p).isdigit() for p in flat), "numeric id leaked into export"
    wsets = {p["id"]: p["weapon_set"] for p in doc["passives"] if isinstance(p, dict)}
    assert wsets == {sids[i]: 1 for i in ids[:3]} | {sids[i]: 2 for i in ids[3:5]}, wsets
    assert rep["weapon_set_passives"] == 5, rep

    # --- Active vs support is decided by the metadata path, not position.
    by_id = {s["id"]: s for s in doc["skills"]}
    assert "Metadata/Items/Gem/SkillGemWolfShred" in by_id
    assert "Metadata/Items/Gems/SkillGemHeraldOfIce" in by_id
    # Support listed BEFORE the active gem still attaches to it.
    assert by_id["Metadata/Items/Gems/SkillGemHeraldOfIce"]["support_skills"] == \
        ["Metadata/Items/Gems/SupportGemGlaciation"], by_id
    # A second active in the same group is its own skill with no supports.
    assert by_id["Metadata/Items/Gem/SkillGemBerserk"] == \
        {"id": "Metadata/Items/Gem/SkillGemBerserk"}, by_id
    assert rep["extra_actives"] == 1, rep
    # Disabled groups are skipped; gems with no gemId are counted, not guessed.
    assert "Metadata/Items/Gem/SkillGemBarkskin" not in by_id
    assert rep["disabled_groups"] == 1 and rep["gems_without_id"] == 1, rep

    # --- Uniques are named; nothing else gets a unique_name.
    belt, = doc["inventory_slots"]
    assert belt == {"inventory_id": "Belt1", "slot_x": 0, "slot_y": 0,
                    "unique_name": "Headhunter"}, belt

    # --- Slot mapping: off-hand is Offhand1, the swap set is Weapon2/Offhand2.
    b.items = {n: store.StoredItem(slot=n, base=f"B{i}", rarity="Rare")
               for i, n in enumerate(["Weapon 1", "Weapon 2", "Weapon 1 Swap",
                                      "Weapon 2 Swap", "Flask 1", "Flask 2",
                                      "Charm 1", "Charm 3", "Jewel 1"])}
    rows = buildfile.export(b)["doc"]["inventory_slots"]
    got = {(x["inventory_id"], x["slot_x"]) for x in rows}
    assert got == {("Weapon1", 0), ("Offhand1", 0), ("Weapon2", 0),
                   ("Offhand2", 0), ("Flask1", 0), ("Flask1", 1),
                   ("Charm1", 0), ("Charm1", 2)}, got
    assert buildfile.export(b)["report"]["dropped_slots"] == ["Jewel 1"]

    # --- Gear hints stay short and skip rune text.
    many = store.StoredItem(slot="Body Armour", base="Soldier Cuirass",
                            rarity="Rare",
                            mods=[{"text": "Soul Core of Ticaba", "kind": "rune"}]
                            + [{"text": f"mod {i}", "kind": "explicit"}
                               for i in range(10)])
    b.items = {"Body Armour": many}
    txt = buildfile.export(b)["doc"]["inventory_slots"][0]["additional_text"]
    assert "Soul Core" not in txt, txt
    assert txt.count("\n") == buildfile.MAX_HINT_MODS + 1, txt
    assert "(+4 more)" in txt, txt

    # --- Markup characters in item text cannot break the hint.
    b.items = {"Helmet": store.StoredItem(slot="Helmet", base="A<b>{x}",
                                          rarity="Rare")}
    txt = buildfile.export(b)["doc"]["inventory_slots"][0]["additional_text"]
    assert not set("<>{}") & set(txt), txt

    # --- Exporting against the wrong tree is reported, never silently wrong.
    other = next((v for v in tree.available_versions() if v != ver), "")
    if other:
        rep2 = buildfile.export(b, version=other)["report"]
        assert rep2["export_version"] == other, rep2
        assert rep2["rendered_version"] == other, rep2
    b.tree.nodes = [999999999]
    rep3 = buildfile.export(b)["report"]
    assert rep3["unresolved_passives"] == [999999999], rep3
    assert "passives" not in buildfile.export(b)["doc"], "no bogus passive emitted"

    # --- Filenames are safe, install is atomic and refuses invalid docs.
    assert buildfile.filename_for("Werewolf — Oracle / 1.0") == \
        "Werewolf Oracle 1.0.build", buildfile.filename_for("Werewolf — Oracle / 1.0")
    assert buildfile.filename_for("   ") == "build.build"
    with tempfile.TemporaryDirectory() as td:
        res = buildfile.install({"name": "X", "passives": ["melee17"]}, td)
        assert Path(res["path"]).name == "X.build" and not res["replaced"]
        assert json.loads(Path(res["path"]).read_text())["name"] == "X"
        assert buildfile.install({"name": "X"}, td)["replaced"] is True
        try:
            buildfile.install({"nope": 1}, td)
            raise AssertionError("installed an invalid .build file")
        except ValueError:
            pass
        assert not list(Path(td).glob("*.tmp")), "temp file left behind"

    # --- PoB's unresolved affix placeholders are not game text.
    b.items = {"Weapon 1": store.StoredItem(
        slot="Weapon 1", base="Dueling Wand", rarity="Rare",
        mods=[{"text": "Prefix: (range:1)SpellDamageGainedAsFire3", "kind": "explicit"},
              {"text": "+12 to maximum Mana", "kind": "explicit"}])}
    txt = buildfile.export(b)["doc"]["inventory_slots"][0]["additional_text"]
    assert txt == "Dueling Wand\n1. +12 to maximum Mana", txt

    # --- Level bands come only from labels that state them.
    assert buildfile.parse_level_range("1-16 (A1)") == (1, 16)
    assert buildfile.parse_level_range("42-60 (A4+IL)") == (42, 60)
    assert buildfile.parse_level_range("Level 60+") == (60, 100)
    assert buildfile.parse_level_range("End Game (Cheap)") is None
    assert buildfile.parse_level_range("Default") is None
    assert buildfile.parse_level_range("") is None

    # --- Progression: one file, level-banded, built from labelled variants.
    b.tree.nodes = list(ids)
    b.items = {}
    def _variant(vid, label, nodes, weapon_base):
        v = store.BuildVariant(id=vid, label=label)
        v.tree = store.StoredTree(ascendancy="Oracle", version=ver, nodes=list(nodes))
        v.items = {"Weapon 1": store.StoredItem(slot="Weapon 1", base=weapon_base,
                                                rarity="Rare")}
        return v
    b.build_variants = [
        _variant("v1", "1-16 (A1)", ids[:4], "Driftwood Wand"),
        _variant("v2", "14-29 (A2)", ids[:7], "Driftwood Wand"),
        _variant("v3", "30-42 (A3)", ids[:10], "Attuned Wand"),
        _variant("v4", "End Game (Cheap)", ids, "Siphoning Wand"),
        _variant("v5", "End Game (Expensive)", ids, "Voltaic Wand"),
    ]
    b.active_build_variant_id = "v4"

    plan = buildfile.plan_progression(b)
    assert plan["usable"], plan
    assert [st["band"] for st in plan["stages"]] == \
        [(1, 16), (14, 29), (30, 42), (42, 100)], plan["stages"]
    # Two unbanded variants are alternatives: only the active one is a stage.
    assert [x["id"] for x in plan["skipped"]] == ["v5"], plan["skipped"]

    pr = buildfile.export_progression(b)
    doc, rep = pr["doc"], pr["report"]
    assert buildfile.validate(doc) == [], buildfile.validate(doc)
    assert rep["progression"] is True and len(rep["stages"]) == 4, rep
    assert rep["passives"] == len(ids), rep

    # The opening stage carries no band (it applies from level 0 anyway); a
    # banded passive runs from its stage to the cap. Note a first-stage passive
    # can still be a dict, because weapon_set rides along independently.
    opening = {sids[i] for i in ids[:4]}
    for p in doc["passives"]:
        pid = p if isinstance(p, str) else p["id"]
        iv = p.get("level_interval") if isinstance(p, dict) else None
        if iv is None:
            assert pid in opening, f"unbanded passive {pid} outside the first stage"
        else:
            assert iv[1] == 100, p
            assert pid not in opening, p
    bands = {p["id"]: p["level_interval"][0] for p in doc["passives"]
             if isinstance(p, dict) and "level_interval" in p}
    for i in ids[4:7]:
        assert bands[sids[i]] == 14, (sids[i], bands[sids[i]])
    for i in ids[7:10]:
        assert bands[sids[i]] == 30, (sids[i], bands[sids[i]])

    # Gear: identical advice across stages collapses into one widened band,
    # and the final stage's advice never expires before the level cap.
    w1 = [x for x in doc["inventory_slots"] if x["inventory_id"] == "Weapon1"]
    assert [x["additional_text"] for x in w1] == \
        ["Driftwood Wand", "Attuned Wand", "Siphoning Wand"], w1
    assert w1[0]["level_interval"] == [1, 29], w1[0]
    assert w1[1]["level_interval"] == [30, 42], w1[1]
    assert w1[2]["level_interval"] == [42, 100], w1[2]

    # A build with nothing to band says so rather than inventing stages.
    b.build_variants = [_variant("v1", "Default", ids, "Wand")]
    assert not buildfile.plan_progression(b)["usable"]
    try:
        buildfile.export_progression(b)
        raise AssertionError("built a progression file with no level bands")
    except ValueError as e:
        assert "level ranges" in str(e), e

    # --- The validator must agree with every file the game itself accepts.
    fixtures = sorted(glob.glob(str(Path(__file__).resolve().parent.parent
                                    / "test.build")))
    for d in buildfile.buildplanner_dirs():
        fixtures += sorted(glob.glob(str(d / "*.build")))
    checked = 0
    for f in fixtures:
        try:
            got = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        errs = buildfile.validate(got)
        assert not errs, f"validator rejects game-accepted {f}: {errs[:3]}"
        checked += 1
    print(f"lib.buildfile tests passed ({checked} real .build fixture(s) validated).")


if __name__ == "__main__":
    main()
