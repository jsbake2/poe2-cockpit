"""Export a stored build as a PoE2 `.build` file for the in-game Build Planner.

The Build Planner (patch 0.5+) reads JSON `.build` files from
`Documents/My Games/Path of Exile 2/BuildPlanner/` and paints the route toward
a build's target passives, flags the recommended gems in the crafting window,
and hangs gear hints off the inventory slots. It is read-only: the game follows
a build, it cannot author one. Spec: https://www.pathofexile.com/developer/docs/game

Three things make this a translation rather than a dump:

  * Passives are keyed by the game's own PassiveSkills string ids
    ("projectiles18", "AscendancyDruid1Notable2"), not the numeric ids PoB and
    this app use. The mapping lives in our own tree files, per version --
    see tree.string_ids_for(). Export against the version the build declares,
    because the numeric ids mean different nodes on a different tree.
  * Gems are keyed by BaseItemTypes metadata paths
    ("Metadata/Items/Gem/SkillGemWolfShred"), which cannot be derived from the
    display name: "Shred" is SkillGemWolfShred, and the directory is sometimes
    "Gem/" and sometimes "Gems/" with no rule behind it. So they are read
    straight out of the build's own PoB XML, which carries the exact gemId.
  * The store keeps gems as display names only, so this module parses the
    saved PoB code itself rather than reading store.StoredSkill.

What the format cannot carry, and we therefore report instead of fudging:
socketed jewels, flask/charm specifics beyond a text hint, and any stat
numbers. `inventory_slots` entries are *hints shown on hover*, not items.
"""

from __future__ import annotations

import glob
import json
import os
import re
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

from . import gems, pob, tree

# PoB slot name -> (.build inventory_id, slot_x). The inventory_id vocabulary
# is an Inventories table id; the game accepts a small fixed set. Armour ids
# are suffixed ("Helm1"), rings are the only category that increments, and
# every flask is "Flask1" / every charm "Charm1" with slot_x telling them apart.
#
# The weapon ids follow PoE1's Inventories table: Weapon1 + Offhand1 are
# weapon set I, Weapon2 + Offhand2 the weapon-swap set. So PoB's "Weapon 2"
# (its off-hand) is Offhand1, NOT Weapon2 -- putting it on Weapon2 would hang
# the off-hand hint on the swap main hand. Verified against the ten
# game-accepted .build files in the local BuildPlanner directory, all of which
# use Offhand1/Offhand2; the published third-party JSON Schema for this format
# asserts the opposite ("there is no 'Offhand'; the game never uses it") and is
# simply wrong, so trust the fixtures over the schema here.
SLOT_MAP: dict[str, tuple[str, int]] = {
    "Weapon 1": ("Weapon1", 0),
    "Weapon 2": ("Offhand1", 0),
    "Weapon 1 Swap": ("Weapon2", 0),
    "Weapon 2 Swap": ("Offhand2", 0),
    "Helmet": ("Helm1", 0),
    "Body Armour": ("BodyArmour1", 0),
    "Gloves": ("Gloves1", 0),
    "Boots": ("Boots1", 0),
    "Amulet": ("Amulet1", 0),
    "Belt": ("Belt1", 0),
    "Ring 1": ("Ring1", 0),
    "Ring 2": ("Ring2", 0),
}
# Slots that repeat into one inventory_id, distinguished by slot_x.
_INDEXED = {"Flask": "Flask1", "Charm": "Charm1"}
# Recognised but genuinely unrepresentable: the format has no socket or jewel
# slots, so a socketed jewel's hint has nowhere to go.
_DROPPED = re.compile(r"^Jewel\b|^Abyssal\b|^Socket\b", re.I)

MAX_LEVEL = 100
# Mod lines per gear hint. The real guide files on disk sit at a median of 3
# and a maximum of 6; a hover tooltip stops being readable long before 19.
MAX_HINT_MODS = 6
# PoB's placeholder for an affix it has not resolved to game text.
_POB_AFFIX_RE = re.compile(r"^\s*(?:Prefix|Suffix)\s*:", re.I)


def _plain(text: str) -> str:
    """Free text safe to drop into additional_text.

    additional_text supports markup of the form `<b>{bold}` / `<red>{red}`, so
    a stray brace or angle bracket in an item mod would be parsed as markup and
    could swallow the rest of the hint. Item text never needs markup, so strip
    the four characters that could start it rather than try to escape them.
    """
    text = unicodedata.normalize("NFC", str(text or ""))
    text = text.replace("<", "(").replace(">", ")")
    text = text.replace("{", "(").replace("}", ")")
    return " ".join(text.split())


# The game shows `description` in a small panel, and none of the game-accepted
# files we have carries more than a line or two. A build's stored notes can run
# to pages (guide text, ladder cross-checks, crafting), so the file gets the
# opening and the cockpit keeps the rest.
MAX_DESCRIPTION = 600


def _description(text: str) -> str:
    flat = _plain(text)
    if len(flat) <= MAX_DESCRIPTION:
        return flat
    cut = flat[:MAX_DESCRIPTION]
    stop = max(cut.rfind(". "), cut.rfind("! "))
    return (cut[:stop + 1] if stop > MAX_DESCRIPTION // 2 else cut.rstrip() + "...")


def _item_hint(item, max_mods: int = MAX_HINT_MODS) -> tuple[str, str]:
    """(unique_name, additional_text) for one stored item.

    A unique is named so the planner can point at the exact item; anything else
    becomes a text hint listing the base and the mods that mattered, which is
    the shape real guide files use.

    Only explicit mods go in, and only the first few. The hint is a hover
    tooltip, so length is a real cost: the game-accepted guide files on this
    machine run to a median of 3 mod lines and never exceed 6, while dumping
    every mod on an endgame chest gives 19 -- including `rune` entries, which
    are the effects of socketed runes rather than mods you would shop for, and
    whose names ("Soul Core of Ticaba") are not item text at all.
    """
    name = _plain(getattr(item, "name", "") or "")
    base = _plain(getattr(item, "base", "") or "")
    rarity = (getattr(item, "rarity", "") or "").lower()
    if rarity == "unique" and name:
        return name, ""
    mods = list(getattr(item, "mods", None) or [])

    def kind(m) -> str:
        return (m.get("kind", "") if isinstance(m, dict) else "") or "explicit"

    def text_of(m) -> str:
        return str(m.get("text", "") if isinstance(m, dict) else m or "")

    chosen = [m for m in mods if kind(m) == "explicit"] or mods
    # PoB stores an unfinished or crafted item's affixes as its own internal
    # mod ids ("Prefix: (range:1)SpellDamageGainedAsFire3"), which is not game
    # text and reads as gibberish on a hover. Real mod text never begins with
    # "Prefix:" or "Suffix:", so dropping those lines is safe; if an item has
    # nothing else, the hint falls back to just its base name, which is still
    # usable advice.
    readable = [m for m in chosen if not _POB_AFFIX_RE.match(text_of(m))]
    chosen = readable or []
    lines = [base or name or "item"]
    for i, mod in enumerate(chosen[:max(0, max_mods)], 1):
        txt = _plain(mod.get("text", "") if isinstance(mod, dict) else mod)
        if txt:
            lines.append(f"{i}. {txt}")
    if len(chosen) > max_mods > 0:
        lines.append(f"(+{len(chosen) - max_mods} more)")
    return "", "\n".join(lines)


def _spec_for(root: ET.Element, tree_spec_id: str) -> ET.Element | None:
    tree_el = root.find("Tree")
    if tree_el is None:
        return None
    return pob._active_child(tree_el, "Spec", "id",
                             override_id=tree_spec_id or None)


def _weapon_sets(spec: ET.Element | None) -> dict[int, int]:
    """{node id: weapon set} for nodes allocated in only one weapon set.

    PoE2 lets a passive belong to weapon set I or II. PoB records those as two
    disjoint subsets of the main allocation; the .build format carries it as
    `weapon_set` on the passive, so this survives the round trip.
    """
    out: dict[int, int] = {}
    if spec is None:
        return out
    for idx, tag in ((1, "WeaponSet1"), (2, "WeaponSet2")):
        el = spec.find(tag)
        if el is None:
            continue
        for part in (el.get("nodes", "") or "").split(","):
            if part.strip().isdigit():
                out[int(part)] = idx
    return out


def _skills_from_xml(root: ET.Element, skill_set_id: str) -> tuple[list[dict], dict]:
    """Socket groups -> .build `skills`, keyed by the gemIds PoB stored.

    Active vs support is decided by the metadata path ("/SkillGem" against
    "/SupportGem"), not by position in the group: PoB happily stores a support
    first, and a group can hold more than one active gem.
    """
    notes = {"disabled_groups": 0, "gems_without_id": 0, "extra_actives": 0}
    skills_el = root.find("Skills")
    if skills_el is None:
        return [], notes
    skillset = pob._active_child(skills_el, "SkillSet", "id",
                                 override_id=skill_set_id or None) or skills_el

    order: list[str] = []
    by_id: dict[str, dict] = {}
    for group in skillset.findall("Skill"):
        if (group.get("enabled", "true") or "").lower() == "false":
            notes["disabled_groups"] += 1
            continue
        actives: list[str] = []
        supports: list[str] = []
        for gem in group.findall("Gem"):
            gid = (gem.get("gemId") or "").strip()
            if not gid.startswith("Metadata/Items/Gem"):
                if gem.get("nameSpec"):
                    notes["gems_without_id"] += 1
                continue
            if "/SupportGem" in gid:
                supports.append(gid)
            else:
                actives.append(gid)
        if not actives:
            # Supports with no active gem in the group have nothing to hang off.
            notes["gems_without_id"] += len(supports)
            continue
        notes["extra_actives"] += max(0, len(actives) - 1)
        for pos, gid in enumerate(actives):
            entry = by_id.get(gid)
            if entry is None:
                entry = {"id": gid, "support_skills": []}
                by_id[gid] = entry
                order.append(gid)
            # Only the first active in a group owns that group's supports; a
            # second active gem is its own skill and its links are unknowable.
            if pos == 0:
                for s in supports:
                    if s not in entry["support_skills"]:
                        entry["support_skills"].append(s)

    out = []
    for gid in order:
        e = by_id[gid]
        out.append({"id": gid} if not e["support_skills"] else e)
    return out, notes


def _skills_from_stored(skills) -> tuple[list[dict], dict]:
    """Stored gem *names* -> .build `skills`, via the game's gem data.

    The metadata path a .build needs cannot be derived from a display name, so
    this is a lookup, not a transformation: anything the gem data does not know
    is counted as unresolved rather than guessed at. Within a group the active
    gem is the first one whose type is not Support, which is how guides write
    them and how the game sockets them.
    """
    notes = {"disabled_groups": 0, "gems_without_id": 0, "extra_actives": 0}
    order: list[str] = []
    by_id: dict[str, dict] = {}
    for group in skills or []:
        if not getattr(group, "enabled", True):
            notes["disabled_groups"] += 1
            continue
        actives: list[str] = []
        supports: list[str] = []
        for name in (getattr(group, "gems", None) or []):
            g = gems.find(name)
            if not g or not g.get("game_id"):
                notes["gems_without_id"] += 1
                continue
            (supports if g.get("type") == "Support" else actives).append(g["game_id"])
        if not actives:
            notes["gems_without_id"] += len(supports)
            continue
        notes["extra_actives"] += max(0, len(actives) - 1)
        for pos, gid in enumerate(actives):
            entry = by_id.get(gid)
            if entry is None:
                entry = {"id": gid, "support_skills": []}
                by_id[gid] = entry
                order.append(gid)
            if pos == 0:
                for s in supports:
                    if s not in entry["support_skills"]:
                        entry["support_skills"].append(s)
    out = []
    for gid in order:
        e = by_id[gid]
        out.append({"id": gid} if not e["support_skills"] else e)
    return out, notes


def _inventory_from_items(items: dict) -> tuple[list[dict], list[str]]:
    """Stored items -> .build `inventory_slots`, plus the slots we had to drop."""
    rows: list[dict] = []
    dropped: list[str] = []
    for slot, item in sorted(items.items()):
        slot = (slot or "").strip()
        if not slot:
            continue
        if _DROPPED.search(slot):
            dropped.append(slot)
            continue
        inv, slot_x = SLOT_MAP.get(slot, ("", 0))
        if not inv:
            m = re.match(r"^(Flask|Charm)\s*(\d+)$", slot, re.I)
            if m and m.group(1).title() in _INDEXED:
                inv = _INDEXED[m.group(1).title()]
                slot_x = max(0, int(m.group(2)) - 1)
            else:
                dropped.append(slot)
                continue
        unique_name, extra = _item_hint(item)
        row = {"inventory_id": inv, "slot_x": slot_x, "slot_y": 0}
        if unique_name:
            row["unique_name"] = unique_name
        if extra:
            row["additional_text"] = extra
        rows.append(row)
    return rows, dropped


def export(build, *, variant_id: str = "", author: str = "", link: str = "",
           description: str = "", version: str = "",
           include_items: bool = True, include_skills: bool = True) -> dict:
    """Build a `.build` document from a stored build.

    Returns {"doc": <the .build dict>, "report": {...}, "name": str}. The report
    names everything that did not survive the translation, so a caller can show
    it instead of implying the export was lossless.
    """
    variants = list(getattr(build, "build_variants", None) or [])
    want = variant_id or getattr(build, "active_build_variant_id", "") or ""
    variant = next((v for v in variants if v.id == want), None)
    if variant is None and variants:
        variant = variants[0]

    src_tree = getattr(variant, "tree", None) or getattr(build, "tree", None)
    items = dict(getattr(variant, "items", None) or getattr(build, "items", None) or {})

    declared = tree.normalize_version(getattr(src_tree, "version", "") or "")
    used_version = version or declared
    sids = tree.string_ids_for(used_version)
    rendered = tree.resolve_version(used_version)

    nodes = [int(n) for n in (getattr(src_tree, "nodes_planned", None)
                              or getattr(src_tree, "nodes", None) or [])]

    root = None
    if getattr(build, "pob_code", ""):
        try:
            root = pob.decode_pob_code(build.pob_code)
        except Exception:
            root = None

    spec = _spec_for(root, getattr(variant, "tree_spec_id", "") or "") if root is not None else None
    wsets = _weapon_sets(spec)

    node_notes = dict(getattr(src_tree, "node_notes", None) or {})
    passives: list = []
    unresolved: list[int] = []
    for nid in nodes:
        sid = sids.get(nid)
        if not sid:
            unresolved.append(nid)
            continue
        wset = wsets.get(nid)
        note = _plain(node_notes.get(str(nid), ""))
        # GGG's own example files use the bare-string shorthand wherever there
        # is nothing else to say, so match that and keep the file readable.
        if wset or note:
            entry = {"id": sid}
            if wset:
                entry["weapon_set"] = wset
            if note:
                entry["additional_text"] = note
            passives.append(entry)
        else:
            passives.append(sid)

    skills, skill_notes = ([], {"disabled_groups": 0, "gems_without_id": 0,
                                "extra_actives": 0})
    if include_skills and root is not None:
        skills, skill_notes = _skills_from_xml(
            root, getattr(variant, "skill_set_id", "") or "")
    elif include_skills:
        # No PoB XML: a build entered from a written guide (lib/guide.py) has
        # gem names and nothing else, so resolve them through the game's own
        # gem data instead of skipping the skills section entirely.
        skills, skill_notes = _skills_from_stored(
            getattr(variant, "skills", None) or getattr(build, "skills", None) or [])

    inventory, dropped_slots = ([], [])
    if include_items:
        inventory, dropped_slots = _inventory_from_items(items)

    asc_name = (getattr(src_tree, "ascendancy", "")
                or getattr(build, "ascendancy", "") or "")
    asc_id = ""
    if spec is not None:
        asc_id = (spec.get("ascendancyInternalId") or "").strip()
    if not asc_id and asc_name:
        asc_id = tree.ascendancy_ids_for(used_version).get(asc_name, "")

    label = getattr(build, "label", "") or "Build"
    vlabel = getattr(variant, "label", "") or ""
    name = _plain(label if (not vlabel or vlabel == label) else f"{label} — {vlabel}")

    doc: dict = {"name": name or "Build"}
    if author:
        doc["author"] = _plain(author)
    if link:
        doc["link"] = str(link).strip()
    desc = description or getattr(build, "notes", "") or ""
    if desc:
        doc["description"] = _description(desc)
    if asc_id:
        doc["ascendancy"] = asc_id
    if passives:
        doc["passives"] = passives
    if skills:
        doc["skills"] = skills
    if inventory:
        doc["inventory_slots"] = inventory

    report = {
        "build_id": getattr(build, "id", ""),
        "variant_id": getattr(variant, "id", "") or "",
        "variant_label": vlabel,
        "declared_version": declared,
        "export_version": tree.normalize_version(used_version),
        "rendered_version": rendered,
        "exact_tree": (not tree.normalize_version(used_version)
                       or tree.normalize_version(used_version) == rendered),
        "ascendancy": asc_name,
        "ascendancy_id": asc_id,
        "passives": len(passives),
        "passives_requested": len(nodes),
        "unresolved_passives": unresolved,
        "weapon_set_passives": sum(1 for p in passives if isinstance(p, dict)),
        "skills": len(skills),
        "supports": sum(len(s.get("support_skills", [])) for s in skills),
        "inventory_slots": len(inventory),
        "dropped_slots": dropped_slots,
        "had_pob_code": root is not None,
        **skill_notes,
    }
    return {"doc": doc, "report": report, "name": name}


def to_json(doc: dict) -> str:
    """Serialise for the game: UTF-8, newline-terminated, stable key order."""
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def filename_for(name: str) -> str:
    """A safe `.build` filename for a build name."""
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "", unicodedata.normalize("NFC", name or ""))
    stem = re.sub(r"\s+", " ", stem).strip(" .-") or "build"
    return f"{stem[:80]}.build"


# --- Validation ------------------------------------------------------------
#
# Worth having even though we generate the file ourselves: the game's file
# watcher gives no feedback beyond the build not appearing, so a bad field is
# invisible. These are the constraints from GGG's spec, checked locally.

_GEM_RE = re.compile(r"^Metadata/Items/Gems?/.+$")
_INV_IDS = {"Weapon1", "Weapon2", "Offhand1", "Offhand2", "Helm1",
            "BodyArmour1", "Gloves1", "Boots1", "Amulet1", "Belt1",
            "Ring1", "Ring2", "Charm1", "Flask1"}
_TOP_KEYS = {"name", "author", "link", "description", "ascendancy", "passives",
             "skills", "inventory_slots"}


def _check_interval(val, where: str, errs: list[str]) -> None:
    if isinstance(val, int):
        if not 0 <= val <= MAX_LEVEL:
            errs.append(f"{where}: level_interval {val} outside 0..{MAX_LEVEL}")
        return
    if (not isinstance(val, list) or len(val) != 2
            or not all(isinstance(x, int) for x in val)):
        errs.append(f"{where}: level_interval must be [min, max] or a single level")
        return
    lo, hi = val
    if not (0 <= lo <= MAX_LEVEL and 0 <= hi <= MAX_LEVEL):
        errs.append(f"{where}: level_interval {val} outside 0..{MAX_LEVEL}")
    elif lo > hi:
        errs.append(f"{where}: level_interval {val} is reversed")


def validate(doc) -> list[str]:
    """Problems that would make the game ignore or misread this file."""
    errs: list[str] = []
    if not isinstance(doc, dict):
        return ["top level must be a JSON object"]
    if not isinstance(doc.get("name"), str) or not doc["name"].strip():
        errs.append("name is required and must be a non-empty string")
    for k in sorted(set(doc) - _TOP_KEYS):
        errs.append(f"unknown top-level key {k!r}")
    for k in ("author", "link", "description", "ascendancy"):
        if k in doc and not isinstance(doc[k], str):
            errs.append(f"{k} must be a string")

    for i, p in enumerate(doc.get("passives") or []):
        where = f"passives[{i}]"
        if isinstance(p, str):
            if not p.strip():
                errs.append(f"{where}: empty passive id")
            continue
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not p["id"]:
            errs.append(f"{where}: needs a string 'id'")
            continue
        for k in sorted(set(p) - {"id", "level_interval", "weapon_set",
                                  "unique_name", "additional_text"}):
            errs.append(f"{where}: unknown key {k!r}")
        if "level_interval" in p:
            _check_interval(p["level_interval"], where, errs)
        ws = p.get("weapon_set")
        if ws is not None and (not isinstance(ws, int) or not 0 <= ws <= 2):
            errs.append(f"{where}: weapon_set must be 0, 1 or 2")

    for i, s in enumerate(doc.get("skills") or []):
        where = f"skills[{i}]"
        gid = s.get("id") if isinstance(s, dict) else s
        if not isinstance(gid, str) or not _GEM_RE.match(gid):
            errs.append(f"{where}: id must be a Metadata/Items/Gem(s)/... path, "
                        f"got {gid!r}")
        if not isinstance(s, dict):
            continue
        for k in sorted(set(s) - {"id", "level_interval", "additional_text",
                                  "support_skills"}):
            errs.append(f"{where}: unknown key {k!r}")
        if "level_interval" in s:
            _check_interval(s["level_interval"], where, errs)
        for j, sup in enumerate(s.get("support_skills") or []):
            w = f"{where}.support_skills[{j}]"
            gid = sup if isinstance(sup, str) else (sup or {}).get("id")
            if not isinstance(gid, str) or not _GEM_RE.match(gid or ""):
                errs.append(f"{w}: id must be a Metadata/Items/Gem(s)/... path, "
                            f"got {gid!r}")
            if isinstance(sup, dict):
                for k in sorted(set(sup) - {"id", "level_interval",
                                            "additional_text"}):
                    errs.append(f"{w}: unknown key {k!r}")
                if "level_interval" in sup:
                    _check_interval(sup["level_interval"], w, errs)

    for i, it in enumerate(doc.get("inventory_slots") or []):
        where = f"inventory_slots[{i}]"
        if not isinstance(it, dict):
            errs.append(f"{where}: must be an object")
            continue
        inv = it.get("inventory_id")
        if inv not in _INV_IDS:
            errs.append(f"{where}: inventory_id {inv!r} is not one of "
                        f"{', '.join(sorted(_INV_IDS))}")
        for k in sorted(set(it) - {"inventory_id", "slot_x", "slot_y",
                                   "level_interval", "unique_name",
                                   "additional_text"}):
            errs.append(f"{where}: unknown key {k!r}")
        for k in ("slot_x", "slot_y"):
            v = it.get(k)
            if v is not None and (not isinstance(v, int) or v < 0):
                errs.append(f"{where}: {k} must be a non-negative integer")
        if "level_interval" in it:
            _check_interval(it["level_interval"], where, errs)
    return errs


# --- Installing into the game ----------------------------------------------
#
# The game watches its BuildPlanner directory and picks up changes live, so
# writing a file there is the whole install step -- no restart, no import.

BUILDPLANNER_ENV = "POE2_BUILDPLANNER_DIR"
_SUBPATH = "Documents/My Games/Path of Exile 2/BuildPlanner"
_PREFIX_GLOBS = (
    # Proton: the appid differs between the store build and a depot copy, so
    # glob it rather than hard-coding one.
    "/mnt/*/SteamLibrary/steamapps/compatdata/*/pfx/drive_c/users/steamuser",
    "~/.local/share/Steam/steamapps/compatdata/*/pfx/drive_c/users/steamuser",
    "~/.steam/steam/steamapps/compatdata/*/pfx/drive_c/users/steamuser",
    "~/Games/*/pfx/drive_c/users/steamuser",
)


def buildplanner_dirs() -> list[Path]:
    """Every BuildPlanner directory we can find, most likely first.

    $POE2_BUILDPLANNER_DIR wins outright. Otherwise: a native/Windows-style
    Documents path, then Proton prefixes. Only existing directories come back,
    so an empty list means the game is not installed where we can see it --
    which is the normal case on the cockpit's server.
    """
    out: list[Path] = []

    def add(p: "Path") -> None:
        if p.is_dir() and p not in out:
            out.append(p)

    env = os.environ.get(BUILDPLANNER_ENV, "").strip()
    if env:
        add(Path(env).expanduser())
    add(Path.home() / _SUBPATH)
    for pat in _PREFIX_GLOBS:
        for hit in sorted(glob.glob(str(Path(pat).expanduser()))):
            add(Path(hit) / _SUBPATH)
    return out


def install(doc: dict, dest_dir, name: str = "", overwrite: bool = True) -> dict:
    """Write a `.build` file into a BuildPlanner directory, atomically.

    Atomic because the game's file watcher is live: a partially written file
    could be read mid-write and parsed as broken. Writing to a temp file in the
    same directory and renaming means the watcher only ever sees a whole file.
    """
    dest_dir = Path(dest_dir).expanduser()
    if not dest_dir.is_dir():
        raise FileNotFoundError(f"no such BuildPlanner directory: {dest_dir}")
    errs = validate(doc)
    if errs:
        raise ValueError("refusing to install an invalid .build file: "
                         + "; ".join(errs[:3]))
    target = dest_dir / (name or filename_for(doc.get("name", "")))
    existed = target.exists()
    if existed and not overwrite:
        raise FileExistsError(f"{target} already exists")
    body = to_json(doc)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=dest_dir,
                                         prefix=target.name + ".", suffix=".tmp",
                                         delete=False) as fh:
            fh.write(body)
            tmp = Path(fh.name)
        # NamedTemporaryFile creates 0600 and os.replace keeps it; the game's
        # own files are 0644, so match them rather than leave an odd mode
        # behind in a directory the user browses.
        os.chmod(tmp, 0o644)
        os.replace(tmp, target)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return {"path": str(target), "bytes": len(body.encode("utf-8")),
            "replaced": existed}


# --- Progression export (one file for the whole levelling run) -------------
#
# The format's level_interval exists so a single .build can guide a character
# from act 1 to endgame: the game shows each hint only while the character's
# level is inside its band. A build whose variants are labelled with level
# ranges ("1-16 (A1)", "42-60 (A4+IL)") already carries everything needed to
# emit that, so a progression export turns a set of static snapshots into one
# file that changes what it recommends as you level.
#
# Without labelled ranges this is not guessable, and inventing bands would be
# worse than not offering them -- so it reports that instead.

_RANGE_RES = (
    # "1-16 (A1)", "14 - 29", "42-60 (A4+IL)"
    re.compile(r"(?<!\d)(\d{1,3})\s*[-–—]\s*(\d{1,3})(?!\d)"),
    # "Level 60+", "60+", "lvl 60 plus"
    re.compile(r"(?:lv|lvl|level)?\s*(\d{1,3})\s*\+"),
)


def parse_level_range(label: str) -> tuple[int, int] | None:
    """(lo, hi) from a variant label, or None when it states no levels."""
    text = str(label or "")
    m = _RANGE_RES[0].search(text)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
    else:
        m = _RANGE_RES[1].search(text)
        if not m:
            return None
        lo, hi = int(m.group(1)), MAX_LEVEL
    lo, hi = max(0, min(MAX_LEVEL, lo)), max(0, min(MAX_LEVEL, hi))
    if lo > hi:
        lo, hi = hi, lo
    return (lo, hi)


def plan_progression(build, endgame_variant: str = "") -> dict:
    """Work out the level band for each variant, before exporting anything.

    Returns {"stages": [{variant, label, band}], "skipped": [...], "why": str}.
    Stages are ordered by level. Variants whose labels state no range are
    alternatives rather than stages (an "End Game (Cheap)" beside an
    "End Game (Expensive)"), so exactly one of them becomes the final band and
    the rest are reported as skipped -- merging both would put two conflicting
    gear hints on the same slot at the same level.
    """
    variants = list(getattr(build, "build_variants", None) or [])
    banded, plain = [], []
    for v in variants:
        rng = parse_level_range(getattr(v, "label", ""))
        (banded if rng else plain).append((v, rng))
    banded.sort(key=lambda pair: pair[1])

    stages: list[dict] = []
    skipped: list[dict] = []
    for v, rng in banded:
        stages.append({"variant": v, "id": v.id,
                       "label": getattr(v, "label", ""), "band": rng})

    tail = None
    if plain:
        want = endgame_variant or (getattr(build, "active_build_variant_id", "") or "")
        tail = next((v for v, _ in plain if v.id == want), None) or plain[-1][0]
        lo = stages[-1]["band"][1] if stages else 0
        stages.append({"variant": tail, "id": tail.id,
                       "label": getattr(tail, "label", ""),
                       "band": (lo, MAX_LEVEL)})
        skipped = [{"id": v.id, "label": getattr(v, "label", "")}
                   for v, _ in plain if v is not tail]

    why = ""
    if len(stages) < 2:
        why = ("needs at least two variants, with level ranges in their labels "
               "(\"1-16 (A1)\", \"42-60\", \"60+\") -- this build has "
               f"{len(variants)} variant(s) and {len(banded)} with a stated range")
    return {"stages": stages, "skipped": skipped, "why": why,
            "usable": len(stages) >= 2}


def export_progression(build, *, author: str = "", link: str = "",
                       description: str = "", version: str = "",
                       endgame_variant: str = "",
                       include_items: bool = True,
                       include_skills: bool = True) -> dict:
    """One `.build` covering every levelling stage, via level_interval.

    A passive, gem or gear hint is stamped with the band of the stage it first
    appears in, and runs until the stage it was last seen in -- to the level cap
    when that is the final stage. So anything the build keeps is simply always
    on, while anything a later stage drops expires on its own: the act-2 weapon
    advice stops showing once the act-4 advice applies, and a support gem that
    gets swapped for its tier-II version stops being advised the moment the
    replacement arrives. Nothing here can say "unsocket this", so not saying
    "keep it" is the whole mechanism.
    """
    plan = plan_progression(build, endgame_variant=endgame_variant)
    if not plan["usable"]:
        raise ValueError("cannot build a progression file: " + plan["why"])

    stages = plan["stages"]
    per_stage = []
    for st in stages:
        r = export(build, variant_id=st["id"], version=version,
                   include_items=include_items, include_skills=include_skills)
        per_stage.append((st, r))

    # Which stage last advised each thing: that is where its band ends. Without
    # this pass every entry would run to the level cap and a replaced gem would
    # be advised alongside its own replacement.
    last_stage: dict[tuple, int] = {}
    for idx, (st, r) in enumerate(per_stage):
        for p in (r["doc"].get("passives") or []):
            last_stage[("p", p["id"] if isinstance(p, dict) else p)] = idx
        for sk in (r["doc"].get("skills") or []):
            last_stage[("s", sk["id"])] = idx
            for sup in sk.get("support_skills") or []:
                sid = sup if isinstance(sup, str) else sup.get("id")
                last_stage[("g", sk["id"], sid)] = idx

    final_idx = len(stages) - 1

    def _upper(key: tuple) -> int:
        """Top of the band for something last advised in stage `key`."""
        idx = last_stage.get(key, final_idx)
        return MAX_LEVEL if idx >= final_idx else stages[idx]["band"][1]

    passives: list = []
    seen_p: set[str] = set()
    skills: list[dict] = []
    seen_s: dict[str, dict] = {}
    slots: list[dict] = []
    last_hint: dict[tuple, tuple] = {}

    for st, r in per_stage:
        lo, hi = st["band"]
        doc = r["doc"]
        first = st is stages[0]
        for p in (doc.get("passives") or []):
            pid = p["id"] if isinstance(p, dict) else p
            if pid in seen_p:
                continue
            seen_p.add(pid)
            entry = dict(p) if isinstance(p, dict) else {"id": pid}
            top = _upper(("p", pid))
            # The opening stage needs no band when the build keeps the node to
            # the cap: it applies from level 0 anyway, and omitting it keeps the
            # file closer to the hand-written shape.
            if not first or top < MAX_LEVEL:
                entry["level_interval"] = [lo, top]
            passives.append(pid if set(entry) == {"id"} else entry)

        for sk in (doc.get("skills") or []):
            prev = seen_s.get(sk["id"])
            if prev is None:
                entry = {"id": sk["id"]}
                top = _upper(("s", sk["id"]))
                if not first or top < MAX_LEVEL:
                    entry["level_interval"] = [lo, top]
                sups = []
                for sup in sk.get("support_skills") or []:
                    sid = sup if isinstance(sup, str) else sup.get("id")
                    stop = _upper(("g", sk["id"], sid))
                    sups.append(sid if (first and stop >= MAX_LEVEL)
                                else {"id": sid, "level_interval": [lo, stop]})
                if sups:
                    entry["support_skills"] = sups
                seen_s[sk["id"]] = entry
                skills.append(entry)
                continue
            # Supports picked up later are additions to the same skill; the
            # format has no per-support band we can key off the parent, so
            # band them individually.
            have = {s if isinstance(s, str) else s.get("id")
                    for s in prev.get("support_skills", [])}
            for sup in sk.get("support_skills", []):
                sid = sup if isinstance(sup, str) else sup.get("id")
                if sid not in have:
                    stop = _upper(("g", sk["id"], sid))
                    prev.setdefault("support_skills", []).append(
                        sid if (first and stop >= MAX_LEVEL)
                        else {"id": sid, "level_interval": [lo, stop]})

        for it in (doc.get("inventory_slots") or []):
            key = (it["inventory_id"], it.get("slot_x", 0), it.get("slot_y", 0))
            hint = (it.get("unique_name", ""), it.get("additional_text", ""))
            if last_hint.get(key) == hint:
                # Same recommendation as the previous stage: stretch the band
                # already on the slot rather than emit a duplicate entry.
                for row in reversed(slots):
                    if (row["inventory_id"], row.get("slot_x", 0),
                            row.get("slot_y", 0)) == key:
                        if "level_interval" in row:
                            row["level_interval"][1] = hi
                        break
                continue
            last_hint[key] = hint
            row = dict(it)
            row["level_interval"] = [lo, hi]
            slots.append(row)

    # The last stage's gear advice should not expire at its band's top.
    top = stages[-1]["band"][1]
    for row in slots:
        if row.get("level_interval", [0, 0])[1] >= top:
            row["level_interval"][1] = MAX_LEVEL

    head = per_stage[0][1]
    name = _plain(getattr(build, "label", "") or "Build")
    doc: dict = {"name": name or "Build"}
    if author:
        doc["author"] = _plain(author)
    if link:
        doc["link"] = str(link).strip()
    desc = description or getattr(build, "notes", "") or ""
    if desc:
        doc["description"] = _description(desc)
    if head["doc"].get("ascendancy"):
        doc["ascendancy"] = head["doc"]["ascendancy"]
    if passives:
        doc["passives"] = passives
    if skills:
        doc["skills"] = skills
    if slots:
        doc["inventory_slots"] = slots

    report = dict(head["report"])
    report.update({
        "progression": True,
        "stages": [{"id": st["id"], "label": st["label"],
                    "band": list(st["band"]),
                    "passives": st_r["report"]["passives"]}
                   for st, st_r in per_stage],
        "skipped_variants": plan["skipped"],
        "passives": len(passives),
        "passives_requested": sum(st_r["report"]["passives_requested"]
                                  for _, st_r in per_stage),
        "skills": len(skills),
        "supports": sum(len(s.get("support_skills", [])) for s in skills),
        "inventory_slots": len(slots),
        "banded_passives": sum(1 for p in passives
                               if isinstance(p, dict) and "level_interval" in p),
        "unresolved_passives": sorted({i for _, st_r in per_stage
                                       for i in st_r["report"]["unresolved_passives"]}),
        "dropped_slots": sorted({s for _, st_r in per_stage
                                 for s in st_r["report"]["dropped_slots"]}),
        "variant_id": "",
        "variant_label": f"{len(per_stage)} stages",
    })
    return {"doc": doc, "report": report, "name": name}
