"""PoE2 passive tree loader and layout computation.

Reads the raw tree JSON published by Path of Building Community (src/TreeData/0_X/tree.json),
precomputes absolute (x, y) positions for every node from group/orbit/orbitIndex, and returns
a client-friendly shape with deduplicated connections.
"""

from __future__ import annotations

import functools
import json
import math
import re
from pathlib import Path

TREE_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "tree"

# Tree data is versioned by game patch: PoB publishes src/TreeData/<ver>/tree.json
# and we keep each one as data/tree/tree_<ver>.json. Node ids are only stable
# WITHIN a version -- across a patch they are renumbered, so a build must be
# rendered against the tree it was built on or whole branches appear to vanish.
# Every build records the treeVersion its PoB declared; see resolve_version().
#
# Adding support for a new game tree (1.0 and beyond) is a data drop, not a
# code change: run `python update_tree_data.py 1_0`. No restart needed --
# available_versions() rescans and load_layout caches per file path.
DEFAULT_TREE_VERSION = "0_4"
DEFAULT_TREE = TREE_DATA_DIR / f"tree_{DEFAULT_TREE_VERSION}.json"

_TREE_FILE_RE = re.compile(r"^tree_([0-9]+(?:_[0-9]+)*)\.json$")


def _version_key(ver: str) -> tuple:
    """Sortable form of '0_4' / '1_0' so 1_0 ranks above 0_5."""
    try:
        return tuple(int(x) for x in str(ver).split("_"))
    except (TypeError, ValueError):
        return (0,)


def normalize_version(ver) -> str:
    """Accept '0.4', '0_4', 'v1.0' and friends; return '0_4' / '1_0' or ''."""
    s = re.sub(r"[^0-9_]", "", str(ver or "").strip().replace(".", "_"))
    return s.strip("_")


def available_versions() -> list[str]:
    """Tree versions present in data/tree, oldest first.

    Deliberately not cached: dropping a new tree_*.json in and restarting the
    service is the whole upgrade path, and a directory scan is cheap next to
    parsing a 2 MB tree.
    """
    out = []
    for p in TREE_DATA_DIR.glob("tree_*.json"):
        m = _TREE_FILE_RE.match(p.name)
        if m:
            out.append(m.group(1))
    return sorted(out, key=_version_key)


def latest_version() -> str:
    vs = available_versions()
    return vs[-1] if vs else DEFAULT_TREE_VERSION


def resolve_version(requested) -> str:
    """Pick which tree data to render a build with.

    Exact match wins. Failing that prefer the newest tree that is NOT newer
    than the build: ids are renumbered going forward, so an older tree is a
    much better approximation than a later one. Callers compare the result
    against what they asked for to tell the user when it is not exact.
    """
    versions = available_versions()
    if not versions:
        return DEFAULT_TREE_VERSION
    want = normalize_version(requested)
    if want in versions:
        return want
    if want:
        older = [v for v in versions if _version_key(v) <= _version_key(want)]
        if older:
            return older[-1]
        return versions[0]
    return DEFAULT_TREE_VERSION if DEFAULT_TREE_VERSION in versions else versions[-1]


def tree_path_for(requested) -> str:
    return str(TREE_DATA_DIR / f"tree_{resolve_version(requested)}.json")


@functools.lru_cache(maxsize=4)
def load_raw(tree_path: str = str(DEFAULT_TREE)) -> dict:
    with open(tree_path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_layout_for(requested) -> dict:
    """Layout for the tree version a build declares (see resolve_version)."""
    return load_layout(tree_path_for(requested))


def _classify(node: dict) -> str:
    """Bucket a node for styling.

    Checked against what this tree JSON actually carries. "isMastery" and
    "classStartIndex" appear on zero nodes here -- the old checks for them
    never fired, so masteries rendered as plain small passives and the
    class-start list came back empty. Masteries are flagged "isOnlyImage"
    (348 nodes, matching the 349 named "... Mastery").
    """
    if node.get("isJewelSocket"):
        return "jewel"
    if node.get("isKeystone"):
        return "keystone"
    if node.get("isAscendancyStart"):
        return "ascendancy_start"
    if node.get("isOnlyImage"):
        return "mastery"
    if node.get("isNotable"):
        return "notable"
    if node.get("isAttribute"):
        return "attribute"
    return "small"


def group_index(raw: dict) -> dict[int, int]:
    """Map node id -> index into raw["groups"].

    Do NOT use a node's own "group" field: in this tree JSON it is 1-based
    while "groups" is a 0-based array, so every node reads back its
    *neighbouring* group's centre. That put all 4701 nodes at the wrong
    coordinates and left connections unable to meet up. Each group lists the
    nodes it owns, so invert that instead of hard-coding the off-by-one.
    """
    out: dict[int, int] = {}
    for gi, g in enumerate(raw.get("groups") or []):
        if not isinstance(g, dict):
            continue
        for nid in (g.get("nodes") or []):
            try:
                out.setdefault(int(nid), gi)
            except (TypeError, ValueError):
                continue
    return out


def _node_pos(node: dict, gid: int | None, groups: list, constants: dict) -> tuple[float, float]:
    if gid is None or not isinstance(gid, int) or not (0 <= gid < len(groups)):
        return 0.0, 0.0
    g = groups[gid] or {}
    if not isinstance(g, dict):
        return 0.0, 0.0
    gx, gy = g.get("x", 0), g.get("y", 0)
    orbit = node.get("orbit", 0) or 0
    oi = node.get("orbitIndex", 0) or 0
    radii = constants.get("orbitRadii") or []
    angles_by_orbit = constants.get("orbitAnglesByOrbit") or []
    r = radii[orbit] if orbit < len(radii) else 0
    if orbit < len(angles_by_orbit) and oi < len(angles_by_orbit[orbit]):
        theta = angles_by_orbit[orbit][oi]
    else:
        per = constants.get("skillsPerOrbit", [])
        n = per[orbit] if orbit < len(per) else 1
        theta = (2 * math.pi * oi / n) if n else 0
    x = gx + r * math.sin(theta)
    y = gy - r * math.cos(theta)
    return x, y


def _arc_path(gx: float, gy: float, r: float,
              a1: float, a2: float) -> str:
    """Build an SVG path for an orbit arc from angle a1 to a2 (same group, same radius)."""
    # Points on the orbit circle using PoB's up-is-zero convention
    x1 = gx + r * math.sin(a1)
    y1 = gy - r * math.cos(a1)
    x2 = gx + r * math.sin(a2)
    y2 = gy - r * math.cos(a2)
    # Pick short-arc direction
    delta = (a2 - a1) % (2 * math.pi)
    sweep = 1 if delta <= math.pi else 0
    large = 0  # always short arc since we pick sweep accordingly
    return f"M{x1:.1f},{y1:.1f} A{r:.1f},{r:.1f} 0 {large} {sweep} {x2:.1f},{y2:.1f}"


def _line_path(x1: float, y1: float, x2: float, y2: float) -> str:
    return f"M{x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f}"


def _edge_path(a: int, b: int, nodes_out: dict, gmap: dict, groups: list,
               tol: float = 1.5) -> str:
    """SVG path for the link between two nodes.

    A connection's own "orbit" field is not usable geometry here (it agrees
    with the endpoints' actual radius in only 74 of 1608 cases), so decide
    from the computed positions instead: two nodes in the same group and at
    the same distance from its centre are joined by an arc along that circle;
    everything else is a straight line.
    """
    pa, pb = nodes_out[a], nodes_out[b]
    ga = gmap.get(a)
    if ga is not None and ga == gmap.get(b) and 0 <= ga < len(groups):
        g = groups[ga]
        if isinstance(g, dict):
            gx, gy = g.get("x", 0), g.get("y", 0)
            ra = math.hypot(pa["x"] - gx, pa["y"] - gy)
            rb = math.hypot(pb["x"] - gx, pb["y"] - gy)
            if ra > 1.0 and abs(ra - rb) <= tol:
                # PoB's convention is up-is-zero, clockwise: x = gx + r*sin0,
                # y = gy - r*cos0. Recover each angle from the point itself.
                a1 = math.atan2(pa["x"] - gx, -(pa["y"] - gy))
                a2 = math.atan2(pb["x"] - gx, -(pb["y"] - gy))
                return _arc_path(gx, gy, (ra + rb) / 2.0, a1, a2)
    return _line_path(pa["x"], pa["y"], pb["x"], pb["y"])


def _version_of_path(tree_path: str) -> str:
    m = _TREE_FILE_RE.match(tree_path.rsplit("/", 1)[-1])
    return m.group(1) if m else DEFAULT_TREE_VERSION


@functools.lru_cache(maxsize=4)
def load_layout(tree_path: str = str(DEFAULT_TREE)) -> dict:
    """Return a client-optimized tree: nodes with (x, y) + kind + stats, edges as SVG paths."""
    raw = load_raw(tree_path)
    groups = raw.get("groups") or []
    constants = raw.get("constants") or {}
    radii = constants.get("orbitRadii") or []
    angles_by_orbit = constants.get("orbitAnglesByOrbit") or []

    # Include all passive nodes (including ascendancy — they are part of the
    # allocated path and need to render as connected).
    node_items = [(int(k), v) for k, v in raw["nodes"].items() if k.isdigit()]
    gmap = group_index(raw)
    deco = {nid: bool(n.get("isOnlyImage")) for nid, n in node_items}

    nodes_out: dict[int, dict] = {}
    node_meta: dict[int, dict] = {}  # raw node for edge computation
    for nid, n in node_items:
        x, y = _node_pos(n, gmap.get(nid), groups, constants)
        entry = {
            "id": nid,
            "x": x,
            "y": y,
            "name": n.get("name", ""),
            "stats": list(n.get("stats", []) or []),
            "kind": _classify(n),
        }
        if n.get("ascendancyName"):
            entry["asc"] = n["ascendancyName"]
        if deco.get(nid):
            entry["deco"] = True
        nodes_out[nid] = entry
        node_meta[nid] = n

    # Build edges, dedup by sorted (a, b). Keep every declared connection
    # whose other end is a real node: in PoE2 the cross-tree "Attribute
    # travel" edges and class-start edges are real traversals, not ghosts.
    seen: set[tuple[int, int]] = set()
    edges: list[dict] = []
    for nid, n in node_items:
        for c in (n.get("connections") or []):
            try:
                cid = int(c.get("id")) if isinstance(c, dict) else int(c)
            except (TypeError, ValueError):
                continue
            # A connection's "orbit" field is a drawing hint, never a filter.
            # Negative means the arc winds the other way; INT_MAX (2147483647)
            # means "no arc, draw it straight" -- it is NOT a non-edge marker.
            # Rejecting negatives threw away 777 real links; rejecting INT_MAX
            # threw away the 124 links that join the tree's outlying clusters
            # to the trunk, leaving the graph in 82 pieces instead of 1.
            # _edge_path() derives the real geometry from the node positions,
            # so the field is simply ignored here.
            if cid == nid or cid not in nodes_out:
                continue
            # Mastery entries are pure decoration here: all 348 are
            # "MasteryBackgroundGraphic" art with no stats and no allocatable
            # effect. Letting them carry edges makes orphaned passives look
            # connected, which hides genuine gaps, so skip them.
            if deco.get(nid) or deco.get(cid):
                continue
            a, b = (nid, cid) if nid < cid else (cid, nid)
            if (a, b) in seen:
                continue
            seen.add((a, b))
            edges.append({"a": a, "b": b,
                          "d": _edge_path(a, b, nodes_out, gmap, groups)})

    # Group backgrounds: for each group that has >1 non-ascendancy node, emit
    # a circle centered on group (x, y) with radius = max-used-orbit-radius.
    # Gives the tree visible cluster structure without needing PoB's DDS art.
    group_nodes: dict[int, list[tuple[int, int]]] = {}
    for nid, n in node_items:
        gid = gmap.get(nid)
        if gid is None:
            continue
        group_nodes.setdefault(gid, []).append((nid, n.get("orbit", 0) or 0))

    group_bgs: list[dict] = []
    for gid, entries in group_nodes.items():
        if len(entries) < 2:
            continue
        if not (0 <= gid < len(groups)):
            continue
        g = groups[gid]
        if not isinstance(g, dict):
            continue
        max_orbit = max(o for _, o in entries)
        if max_orbit <= 0:
            continue
        r = radii[max_orbit] if max_orbit < len(radii) else 0
        if r <= 0:
            continue
        group_bgs.append({
            "x": g.get("x", 0),
            "y": g.get("y", 0),
            "r": r + 40,  # slight padding around outermost orbit
        })

    xs = [n["x"] for n in nodes_out.values()]
    ys = [n["y"] for n in nodes_out.values()]
    bounds = {
        "min_x": min(xs) if xs else 0,
        "max_x": max(xs) if xs else 0,
        "min_y": min(ys) if ys else 0,
        "max_y": max(ys) if ys else 0,
    }
    # "classStartIndex" is absent from this data, so the old class_starts list
    # was always empty. Ascendancy starts are present (20 of them) and are what
    # the client needs to locate each ascendancy cluster.
    ascendancy_starts = [nid for nid, n in node_items if n.get("isAscendancyStart")]

    # The class-start node (MARAUDER, RANGER, WITCH, ...) is not flagged in
    # this data either, but every ascendancy start links back to exactly one,
    # so recover them from the edges. They are the roots a hand-built
    # allocation has to grow from.
    asc_set = set(ascendancy_starts)
    is_asc = {nid for nid, n in node_items if n.get("ascendancyName")}
    class_starts: list[int] = []
    asc_to_class: dict[int, int] = {}
    for e in edges:
        for a, b in ((e["a"], e["b"]), (e["b"], e["a"])):
            if a in asc_set and b not in is_asc:
                asc_to_class[a] = b
                if b not in class_starts:
                    class_starts.append(b)
    return {
        "version": _version_of_path(tree_path),
        "bounds": bounds,
        "nodes": list(nodes_out.values()),
        "edges": edges,
        "group_bgs": group_bgs,
        "ascendancy_starts": ascendancy_starts,
        "class_starts": class_starts,
        "asc_to_class": {str(k): v for k, v in asc_to_class.items()},
    }


# --- Socketed jewels -------------------------------------------------------
#
# Radius values come from PathOfBuilding-PoE2 src/Modules/Data.lua
# (data.jewelRadii["0_1"], which the version lookup also selects for tree 0_4)
# scaled by src/Data/Misc.lua gameConstants.PassiveTreeJewelDistanceMultiplier.
JEWEL_DISTANCE_MULTIPLIER = 1.2
_JEWEL_RADIUS_BASE = {
    "small": 1000,
    "medium": 1150,
    "large": 1300,
    "very large": 1500,
}

# "Passives in Radius of Resolute Technique can be Allocated without being
# connected to your tree" (From Nothing) and friends: these project their
# radius around the NAMED node, not around the socket the jewel sits in.
_RADIUS_OF_RE = re.compile(
    r"in Radius of ([A-Z][A-Za-z'’\- ]+?)"
    r"(?=\s+(?:can|are|also|is|have|has)\b|[,.]|$)"
)


def jewel_radius_units(label: str) -> int:
    """Tree units for a 'Radius: Large' style label, 0 if unknown."""
    base = _JEWEL_RADIUS_BASE.get((label or "").strip().lower())
    return int(round(base * JEWEL_DISTANCE_MULTIPLIER)) if base else 0


def _parse_item_block(raw: str) -> dict:
    lines = [ln.strip() for ln in (raw or "").splitlines() if ln.strip()]
    out = {"name": "", "base": "", "rarity": "", "radius": "", "mods": []}
    if not lines:
        return out
    idx = 0
    if lines[0].lower().startswith("rarity:"):
        out["rarity"] = lines[0].split(":", 1)[1].strip()
        idx = 1
    # Uniques and rares both carry a name line then a base-type line.
    if idx < len(lines):
        out["name"] = lines[idx]
        idx += 1
    if idx < len(lines) and ":" not in lines[idx]:
        out["base"] = lines[idx]
        idx += 1
    for ln in lines[idx:]:
        low = ln.lower()
        if low.startswith("radius:"):
            out["radius"] = ln.split(":", 1)[1].strip()
            continue
        # Skip PoB's bookkeeping lines; keep anything that reads as a mod.
        if re.match(r"^(unique id|item level|levelreq|implicits|sockets|"
                    r"quality|armour|evasion|energy shield|requires|"
                    r"crafted|prefix|suffix|selected variant|variant|"
                    r"league|source|rarity)\s*:", low):
            continue
        if low in ("corrupted", "mirrored", "split"):
            continue
        out["mods"].append(re.sub(r"\{[a-z_]+\}", "", ln).strip())
    return out


def parse_socketed_jewels(spec_el, items_el) -> list[dict]:
    """Jewels socketed into passive-tree nodes for one tree Spec.

    Returns one entry per socket that actually holds an item, carrying the
    radius it projects (in tree units) and, where the jewel names a node to
    centre on, that node's name in "radius_of".
    """
    if spec_el is None:
        return []
    sockets_el = spec_el.find("Sockets")
    if sockets_el is None:
        return []

    by_id: dict[str, str] = {}
    if items_el is not None:
        for it in items_el.findall("Item"):
            iid = (it.get("id") or "").strip()
            if iid:
                by_id[iid] = it.text or ""

    out: list[dict] = []
    for sock in sockets_el.findall("Socket"):
        try:
            nid = int(sock.get("nodeId", ""))
        except (TypeError, ValueError):
            continue
        iid = (sock.get("itemId") or "").strip()
        # itemId "0" means an empty socket.
        if not iid or iid == "0" or iid not in by_id:
            continue
        info = _parse_item_block(by_id[iid])
        radius_of = ""
        for m in info["mods"]:
            hit = _RADIUS_OF_RE.search(m)
            if hit:
                radius_of = hit.group(1).strip()
                break
        out.append({
            "node_id": nid,
            "item_id": iid,
            "name": info["name"],
            "base": info["base"],
            "rarity": info["rarity"],
            "radius": info["radius"],
            "radius_units": jewel_radius_units(info["radius"]),
            "radius_of": radius_of,
            "mods": info["mods"],
        })
    return out


# --- Allocation validity ---------------------------------------------------

def verify_allocation(node_ids, version: str = "",
                      jewels: list[dict] | None = None) -> dict:
    """Check an allocation against a tree version and report what is wrong.

    Used to decide whether a build imported on an older game tree still makes
    sense. Three distinct failures matter and they mean different things:

      * unknown ids   - the node does not exist in this tree at all. The build
                        was made on a different version; ids were renumbered.
      * unreachable   - the node exists but nothing connects it to the rest of
                        the allocation and no jewel grants it.
      * jewel-granted - disconnected but explained by a radius jewel
                        ("From Nothing" and friends), which is legitimate.
    """
    used = resolve_version(version)
    layout = load_layout(tree_path_for(version))
    nodes = {n["id"]: n for n in layout["nodes"]}
    by_name: dict[str, dict] = {}
    for n in layout["nodes"]:
        if n["name"] and n["name"] not in by_name:
            by_name.setdefault(n["name"], n)

    wanted = [int(i) for i in (node_ids or [])]
    unknown = [i for i in wanted if i not in nodes]
    alloc = {i for i in wanted if i in nodes}

    adj: dict[int, set[int]] = {}
    for e in layout["edges"]:
        adj.setdefault(e["a"], set()).add(e["b"])
        adj.setdefault(e["b"], set()).add(e["a"])

    granting = []
    for j in (jewels or []):
        if not j.get("radius_of") or not j.get("radius_units"):
            continue
        centre = by_name.get(j["radius_of"]) or nodes.get(j.get("node_id"))
        if centre:
            granting.append((centre["x"], centre["y"], j["radius_units"]))

    seen: set[int] = set()
    islands: list[list[int]] = []
    for a in alloc:
        if a in seen:
            continue
        stack, comp = [a], []
        seen.add(a)
        while stack:
            x = stack.pop()
            comp.append(x)
            for y in adj.get(x, ()):
                if y in alloc and y not in seen:
                    seen.add(y)
                    stack.append(y)
        islands.append(comp)
    islands.sort(key=len, reverse=True)

    granted, unreachable = [], []
    for comp in islands[1:]:
        # An ascendancy cluster is reached through its start, not by pathing.
        if any(nodes[i].get("asc") or nodes[i]["kind"] == "ascendancy_start"
               for i in comp):
            continue
        for i in comp:
            n = nodes[i]
            if any(math.hypot(n["x"] - gx, n["y"] - gy) <= r
                   for gx, gy, r in granting):
                granted.append({"id": i, "name": n["name"]})
            else:
                unreachable.append({"id": i, "name": n["name"], "kind": n["kind"]})

    requested = normalize_version(version)
    return {
        "tree_version": used,
        "requested_version": requested,
        "exact_tree": (not requested) or requested == used,
        "allocated": len(wanted),
        "unknown_ids": unknown,
        "islands": len(islands),
        "jewel_granted": granted,
        "unreachable": unreachable,
        "ok": not unknown and not unreachable,
    }


# --- Id maps for the in-game Build Planner ---------------------------------
#
# PoE2's .build format is keyed entirely by *string* ids from the game's own
# PassiveSkills table ("projectiles18", "AscendancyDruid1Notable2"), never by
# the numeric ids PoB and this app use internally. The mapping is already in
# the tree file -- every node carries "stringId" -- so exporting needs no new
# data source and stays correct across a tree drop.

@functools.lru_cache(maxsize=4)
def string_ids(tree_path: str = str(DEFAULT_TREE)) -> dict[int, str]:
    """{numeric node id: stringId} for one tree file."""
    raw = load_raw(tree_path)
    out: dict[int, str] = {}
    for k, n in raw["nodes"].items():
        if k.isdigit() and n.get("stringId"):
            out[int(k)] = n["stringId"]
    return out


def string_ids_for(requested) -> dict[int, str]:
    return string_ids(tree_path_for(requested))


@functools.lru_cache(maxsize=4)
def ascendancy_ids(tree_path: str = str(DEFAULT_TREE)) -> dict[str, str]:
    """{"Oracle": "Druid1", "Witchhunter": "Mercenary2", ...}

    Derived from the ascendancy nodes' own stringIds (AscendancyDruid1Small3 ->
    Druid1), which is the only trustworthy source: PoB's classes[].ascendancies
    list is in a different order than the game's numbering (Pathfinder is
    Ranger3 but sits second under Ranger), so counting that list mislabels
    roughly a third of the ascendancies.
    """
    raw = load_raw(tree_path)
    out: dict[str, str] = {}
    for k, n in raw["nodes"].items():
        name, sid = n.get("ascendancyName"), n.get("stringId") or ""
        if not name or name in out:
            continue
        m = re.match(r"Ascendancy([A-Za-z]+?\d+)", sid)
        if m:
            out[name] = m.group(1)
    return out


def ascendancy_ids_for(requested) -> dict[str, str]:
    return ascendancy_ids(tree_path_for(requested))
