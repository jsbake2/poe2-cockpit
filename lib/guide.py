"""Turn a written build guide into a stored build.

Every build in the cockpit until now arrived as a Path of Building export, so
the import path assumed one: PoB hands over node ids, gem metadata paths and
real items, and the store just copies them. A guide hands over prose — notable
names, gem names, "flat phys then attack speed" — which is the same build
described in the only form that exists while a patch is three days old and
nobody has published a PoB yet.

This converts one into the other, and the conversion is where the value is:
resolving names against the real tree and gem data proves whether the guide is
describing this patch's game. Names that do not resolve are reported, never
dropped -- a guide compiled from six sources will cite a notable from the last
patch, and the honest answer is to say which one.

A guide's stages become build variants labelled with their level band
("1-14 (A1)"), which is exactly what lib/buildfile's progression export reads:
one guide becomes one .build file that re-advises you as you level.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import buildfile, gems, store, tree, treeplan

GUIDE_DIR = Path(__file__).resolve().parent.parent / "data" / "guides"

# Gear hints are written per slot using the cockpit's own slot names, which are
# also what the .build exporter maps to inventory ids.
VALID_SLOTS = set(buildfile.SLOT_MAP) | {"Flask 1", "Flask 2", "Charm 1", "Charm 2", "Charm 3"}


class GuideError(ValueError):
    """The guide file is not usable as written."""


def load_spec(path) -> dict:
    p = Path(path)
    if not p.is_absolute() and not p.exists():
        p = GUIDE_DIR / p
        if p.suffix != ".json":
            p = p.with_suffix(".json")
    try:
        spec = json.loads(p.read_text(encoding="utf-8"))
    except OSError as e:
        raise GuideError(f"cannot read {p}: {e}") from e
    except ValueError as e:
        raise GuideError(f"{p} is not valid JSON: {e}") from e
    if not isinstance(spec, dict) or not spec.get("stages"):
        raise GuideError(f"{p}: a guide needs at least a 'stages' list")
    spec.setdefault("id", p.stem)
    return spec


def available() -> list[dict]:
    """Guides on disk: [{id, label, path, stages}]."""
    out = []
    for p in sorted(GUIDE_DIR.glob("*.json")):
        try:
            spec = load_spec(p)
        except GuideError:
            continue
        out.append({"id": spec.get("id", p.stem), "label": spec.get("label", p.stem),
                    "path": str(p), "stages": len(spec.get("stages") or [])})
    return out


def _canonical_skills(stage: dict, report: dict) -> list[store.StoredSkill]:
    """Gem names as the game spells them, with every miss reported.

    Guides drop support-gem tier numerals constantly ("Ice Bite" for "Ice Bite
    I"), so those are rewritten rather than reported -- but a name that is not
    a gem at all in this patch is a real finding: 1.0 has no "Cold Penetration".
    """
    skills: list[store.StoredSkill] = []
    for entry in stage.get("skills") or []:
        label = str(entry.get("label") or "").strip()
        names: list[str] = []
        for raw in entry.get("gems") or []:
            name = str(raw).strip()
            if not name:
                continue
            g = gems.find(name)
            if g is None:
                report["unknown_gems"].append({
                    "name": name, "stage": stage.get("label", ""),
                    "skill": label, "suggestions": gems.suggest(name)})
                continue
            if g["name"] != name:
                report["renamed_gems"].append({
                    "from": name, "to": g["name"], "stage": stage.get("label", "")})
            names.append(g["name"])
        if names or label:
            skills.append(store.StoredSkill(label=label or (names[0] if names else ""),
                                            gems=names))
    return skills


def _items(stage: dict, report: dict) -> dict[str, store.StoredItem]:
    items: dict[str, store.StoredItem] = {}
    for slot, want in (stage.get("gear") or {}).items():
        if slot not in VALID_SLOTS:
            report["unknown_slots"].append({"slot": slot, "stage": stage.get("label", "")})
            continue
        if isinstance(want, str):
            want = {"base": want}
        unique = str(want.get("unique") or "").strip()
        items[slot] = store.StoredItem(
            slot=slot,
            name=unique,
            base=str(want.get("base") or "").strip(),
            rarity="unique" if unique else (want.get("rarity") or "rare"),
            mods=[{"text": str(m), "kind": "explicit"} for m in (want.get("mods") or [])],
        )
    return items


def _with_extra(notes, extra) -> str:
    """A guide's own notes, then ours -- kept apart so a re-import of the
    source page cannot overwrite what was added by hand or from ladder data."""
    return "\n\n".join(str(x).strip() for x in (notes, extra) if x and str(x).strip())


def _exact_allocation(stage: dict, planned: dict, raw_nodes: dict, report: dict) -> dict:
    nodes, asc = [], []
    for n in stage["nodes"]:
        info = raw_nodes.get(int(n))
        if info is None:
            report["unknown_nodes"].append({"node": int(n), "stage": stage.get("label", "")})
            continue
        nodes.append(int(n))
        if info.get("ascendancyName"):
            asc.append(int(n))
    spent = sum(1 for n in nodes
                if not raw_nodes[n].get("ascendancyName")
                and not raw_nodes[n].get("classesStart"))
    out = dict(planned)
    out.update(nodes=nodes, ascendancy_nodes=asc, points_spent=spent,
               over_budget=spent > planned["points_available"])
    return out


def build_from_spec(spec: dict, *, imported_by: str = "", build_id: str = "") -> dict:
    """{"build": Build, "report": {...}} for one guide spec.

    The report is the point of the exercise, not a diagnostic: it says which
    notables and gems in the guide do not exist in this patch, what each stage
    costs against the points a character of that level has, and which gear
    slots were not understood.
    """
    class_name = str(spec.get("class") or "").strip()
    ascendancy = str(spec.get("ascendancy") or "").strip()
    version = tree.normalize_version(spec.get("tree_version") or "") or tree.latest_version()
    stages_in = list(spec.get("stages") or [])
    if not class_name:
        raise GuideError("guide has no 'class'")

    report: dict = {"unknown_gems": [], "renamed_gems": [], "unknown_slots": [],
                    "stages": [], "guide_id": spec.get("id", ""),
                    "tree_version": version}

    plan = treeplan.plan(
        [{"label": s.get("label", ""), "level_to": s.get("level_to") or 0,
          "notables": s.get("notables") or [],
          "ascendancy_notables": s.get("ascendancy_notables") or []}
         for s in stages_in],
        class_name=class_name, version=version, ascendancy=ascendancy,
    )
    report["missing_notables"] = plan["missing"]
    report["unreachable_notables"] = plan["unreachable"]
    report["quest_points_assumed"] = plan["quest_points_assumed"]

    raw_nodes = treeplan._raw_nodes(version)
    report["unknown_nodes"] = []
    variants: list[store.BuildVariant] = []
    for idx, (stage, planned) in enumerate(zip(stages_in, plan["stages"])):
        if stage.get("nodes"):
            # The guide gives the allocation node for node (a Mobalytics or
            # PoB-derived spec): use it as written instead of re-planning it.
            planned = _exact_allocation(stage, planned, raw_nodes, report)
        label = str(stage.get("label") or f"Stage {idx + 1}").strip()
        skills = _canonical_skills(stage, report)
        items = _items(stage, report)
        main_skill = str(stage.get("main_skill") or "").strip()
        if not main_skill and skills:
            main_skill = skills[0].gems[0] if skills[0].gems else skills[0].label
        variants.append(store.BuildVariant(
            id=f"v{idx + 1}",
            label=label,
            main_skill=main_skill,
            items=items,
            tree=store.StoredTree(
                class_name=class_name,
                ascendancy=ascendancy,
                version=version,
                nodes=list(planned["nodes"]),
                node_notes={str(k): str(v) for k, v in
                            (stage.get("node_notes") or {}).items()},
            ),
            skills=skills,
            notes=_with_extra(stage.get("notes"), (spec.get("stage_extra_notes") or {}).get(label)),
        ))
        report["stages"].append({
            "label": label,
            "level_to": planned["level_to"],
            "passives": len(planned["nodes"]),
            "points_spent": planned["points_spent"],
            "points_available": planned["points_available"],
            "over_budget": planned["over_budget"],
            "ascendancy_nodes": len(planned["ascendancy_nodes"]),
            "skills": len(skills),
            "gear_slots": len(items),
        })

    if not variants:
        raise GuideError("guide has no usable stages")

    active = str(spec.get("active_stage") or variants[-1].id)
    if not any(v.id == active for v in variants):
        active = variants[-1].id

    b = store.Build(
        id=build_id or store._new_id(),
        label=str(spec.get("label") or spec.get("id") or "Guide build"),
        phase=str(spec.get("phase") or "leveling"),
        character_class=class_name,
        ascendancy=ascendancy,
        notes=_with_extra(spec.get("notes"), spec.get("extra_notes")),
        imported_by=imported_by,
        source_guide=str(spec.get("id") or ""),
        build_variants=variants,
        active_build_variant_id=active,
        links=[{"id": store._new_id(), "url": str(l.get("url") or ""),
                "title": str(l.get("title") or ""), "added_at": store._now()}
               for l in (spec.get("links") or []) if l.get("url")],
        scanner_keywords=[str(k) for k in (spec.get("scanner_keywords") or [])],
    )
    store.apply_active_variant(b)
    return {"build": b, "report": report, "plan": plan}


def upsert(spec: dict, *, imported_by: str = "") -> dict:
    """Create or re-import a guide build, keeping its id and its links.

    Re-import matters more here than for PoB builds: a guide for a three-day-old
    patch gets edited as the tech settles, and replacing the build would drop
    the per-slot trade variants and acquired flags keyed to its id.
    """
    s = store.load()
    guide_id = str(spec.get("id") or "")
    existing = next((b for b in s.builds.values()
                     if getattr(b, "source_guide", "") == guide_id and guide_id), None)
    made = build_from_spec(spec, imported_by=imported_by,
                           build_id=existing.id if existing else "")
    b = made["build"]
    if existing is not None:
        b.imported_at = existing.imported_at
        b.imported_by = existing.imported_by or imported_by
        b.tree_viewer_url = existing.tree_viewer_url
        b.disabled, b.disabled_reason = existing.disabled, existing.disabled_reason
        seen = {(l.get("url") or "") for l in b.links}
        b.links += [l for l in existing.links if (l.get("url") or "") not in seen]
        if any(v.id == existing.active_build_variant_id for v in b.build_variants):
            b.active_build_variant_id = existing.active_build_variant_id
            store.apply_active_variant(b)
    s.builds[b.id] = b
    for user in ("jbaker", "matt"):
        s.active_builds.setdefault(user, b.id)
    store.save(s)
    made["created"] = existing is None
    return made
