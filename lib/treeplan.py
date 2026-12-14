"""Turn a list of notable names into an allocation you could actually click.

Written guides describe a tree as "take Engineering Enigma, then Specialty
Sapper" and leave the pathing to the reader. The cockpit needs node ids, and a
set of target notables on its own is a handful of disconnected islands — which
the in-game planner tolerates but the tree viewer flags, and which tells you
nothing about whether the plan fits in the points you will have.

So this does the connecting: a greedy nearest-first walk that grows one
connected allocation from the class's start node through every target, in
stages, reporting what each stage costs. Greedy is the right call here — exact
minimum-cost connection is the Steiner tree problem, and the difference on a
real tree is a point or two against a plan whose level bands are approximate
anyway. What matters is that the answer is connected, legal, and honest about
its size.

Three rules keep a path legal:
  * ascendancy nodes are never transit — they hang off their own start node and
    are paid for with trial points, so they are allocated directly;
  * another class's start node is not a shortcut through the middle of the tree;
  * mastery nodes attach to a cluster rather than being walked through.
"""

from __future__ import annotations

import difflib
from collections import deque

from . import tree as _tree

# A character gets one passive point per level after the first, plus quest
# rewards. 1.0 moved those rewards around (the Interlude ones are gone) and no
# published list covers Acts 5-6 yet, so the quest figure is the pre-1.0 total
# of 24 and is treated as an estimate everywhere it is used: plans report the
# budget they assumed instead of silently failing a stage.
QUEST_POINTS_ESTIMATE = 24
MAX_LEVEL = 100


def points_at_level(level: int, quest_points: int = QUEST_POINTS_ESTIMATE) -> int:
    """Passive points a character of this level has, quest rewards included."""
    level = max(1, min(MAX_LEVEL, int(level)))
    return (level - 1) + max(0, int(quest_points))


def _raw_nodes(version: str) -> dict[int, dict]:
    raw = _tree.load_raw(_tree.tree_path_for(version))
    return {int(k): v for k, v in raw["nodes"].items() if k.isdigit()}


def class_start(class_name: str, version: str = "") -> int | None:
    """The start node a class shares with its attribute partner, by name."""
    want = (class_name or "").strip().lower()
    for nid, n in _raw_nodes(version).items():
        if any(want == str(c).lower() for c in (n.get("classesStart") or [])):
            return nid
    return None


def resolve_names(names, version: str = "", *, ascendancy: str = "") -> dict:
    """Map notable names to node ids for one tree version.

    Guides are written from patch notes and other guides, so some of the names
    in them are from the previous patch or never existed. Reporting those with
    near-misses is the point of this function, not an afterthought: a silently
    dropped notable is a plan that quietly does something else.
    """
    nodes = _raw_nodes(version)
    by_name: dict[str, list[tuple[int, dict]]] = {}
    for nid, n in nodes.items():
        key = (n.get("name") or "").strip().lower()
        if key:
            by_name.setdefault(key, []).append((nid, n))

    found: dict[str, int] = {}
    missing: list[dict] = []
    for raw_name in names or []:
        name = str(raw_name).strip()
        hits = by_name.get(name.lower()) or []
        if not hits:
            missing.append({
                "name": name,
                "suggestions": difflib.get_close_matches(
                    name, [n.get("name") or "" for n in nodes.values()],
                    n=4, cutoff=0.6),
            })
            continue
        if len(hits) > 1 and ascendancy:
            # Prefer the ascendancy's own copy of a shared name when asked.
            preferred = [h for h in hits
                         if (h[1].get("ascendancyName") or "") == ascendancy]
            hits = preferred or hits
        found[name] = hits[0][0]
    return {"found": found, "missing": missing}


def _graph(version: str, class_name: str) -> tuple[dict[int, set[int]], dict[int, dict]]:
    layout = _tree.load_layout(_tree.tree_path_for(version))
    raw = _raw_nodes(version)
    mine = class_start(class_name, version)
    blocked: set[int] = set()
    for nid, n in raw.items():
        if n.get("ascendancyName"):
            blocked.add(nid)
        elif n.get("classesStart") and nid != mine:
            blocked.add(nid)
    for n in layout["nodes"]:
        if n["kind"] in ("mastery", "ascendancy_start") and n["id"] != mine:
            blocked.add(n["id"])

    adj: dict[int, set[int]] = {}
    for e in layout["edges"]:
        a, b = e["a"], e["b"]
        if a in blocked or b in blocked:
            continue
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    return adj, raw


def _shortest_path(adj: dict[int, set[int]], sources: set[int],
                   target: int) -> list[int] | None:
    """Fewest-nodes path from any allocated node to target, target last."""
    if target in sources:
        return []
    prev: dict[int, int] = {}
    seen = set(sources)
    q = deque(sources)
    while q:
        cur = q.popleft()
        for nxt in sorted(adj.get(cur, ())):     # sorted: deterministic output
            if nxt in seen:
                continue
            seen.add(nxt)
            prev[nxt] = cur
            if nxt == target:
                path = [nxt]
                while path[-1] in prev and prev[path[-1]] not in sources:
                    path.append(prev[path[-1]])
                return list(reversed(path))
            q.append(nxt)
    return None


def plan(stages, *, class_name: str, version: str = "", ascendancy: str = "",
         quest_points: int = QUEST_POINTS_ESTIMATE) -> dict:
    """Grow one connected allocation through staged lists of notables.

    `stages` is [{"label", "notables": [name...], "level_to": int,
                  "ascendancy_notables": [name...]}]. Each stage keeps
    everything the earlier ones took — that is what levelling is — so the
    returned `nodes` per stage is cumulative and directly usable as a build
    variant's allocation.
    """
    adj, raw = _graph(version, class_name)
    start = class_start(class_name, version)
    asc_start = None
    if ascendancy:
        asc_start = next((nid for nid, n in raw.items()
                          if n.get("ascendancyName") == ascendancy
                          and n.get("isAscendancyStart")), None)

    allocated: set[int] = set()
    if start is not None:
        allocated.add(start)
    out_stages: list[dict] = []
    all_missing: list[dict] = []
    unreachable: list[dict] = []

    for stage in stages or []:
        names = list(stage.get("notables") or [])
        res = resolve_names(names, version)
        all_missing.extend({**m, "stage": stage.get("label", "")}
                           for m in res["missing"])
        targets = {res["found"][n]: n for n in names if n in res["found"]}
        before = set(allocated)
        steps: list[dict] = []

        # Nearest target first: connecting the close ones can put the far ones
        # within reach, so this costs less than the written order.
        remaining = dict(targets)
        while remaining:
            best = None
            for nid in sorted(remaining):
                path = _shortest_path(adj, allocated, nid)
                if path is None:
                    continue
                if best is None or len(path) < len(best[1]):
                    best = (nid, path)
            if best is None:
                for nid, nm in sorted(remaining.items()):
                    unreachable.append({"id": nid, "name": nm,
                                        "stage": stage.get("label", "")})
                break
            nid, path = best
            allocated.update(path)
            steps.append({"id": nid, "name": remaining[nid],
                          "cost": len(path), "path": path})
            remaining.pop(nid)

        asc_res = resolve_names(stage.get("ascendancy_notables") or [], version,
                                ascendancy=ascendancy)
        all_missing.extend({**m, "stage": stage.get("label", "")}
                           for m in asc_res["missing"])
        asc_nodes = sorted(asc_res["found"].values())
        if asc_nodes and asc_start is not None:
            allocated.add(asc_start)
        allocated.update(asc_nodes)

        level_to = int(stage.get("level_to") or 0)
        budget = points_at_level(level_to, quest_points) if level_to else 0
        # The start node and the ascendancy cluster are not bought with passive
        # points, so they do not count against the budget.
        free = {start} | ({asc_start} if asc_start is not None else set())
        spend = len([n for n in allocated
                     if n not in free and not raw[n].get("ascendancyName")])
        out_stages.append({
            "label": stage.get("label", ""),
            "level_to": level_to,
            "nodes": sorted(allocated),
            "added": sorted(allocated - before),
            "ascendancy_nodes": asc_nodes,
            "steps": steps,
            "points_spent": spend,
            "points_available": budget,
            "over_budget": max(0, spend - budget) if budget else 0,
        })

    return {
        "class": class_name,
        "ascendancy": ascendancy,
        "tree_version": _tree.resolve_version(version),
        "start_node": start,
        "ascendancy_start": asc_start,
        "stages": out_stages,
        "nodes": sorted(allocated),
        "missing": all_missing,
        "unreachable": unreachable,
        "quest_points_assumed": quest_points,
    }
