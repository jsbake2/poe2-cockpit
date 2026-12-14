"""Fetching upstream data the cockpit depends on: passive trees and loot filters.

Both the command-line scripts (update_tree_data.py, update_filter_data.py) and
the cockpit's update buttons go through here, so there is one implementation of
"what does upstream have, and is what we have current".

Everything downloaded is validated before it can replace a working file, and
every write is atomic. A truncated download or a GitHub error page must never
land on top of data the renderer or the filter build depends on.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import gems as _gems
from . import luatable
from . import tree as _tree

ROOT = Path(__file__).resolve().parent.parent
TREE_DIR = ROOT / "data" / "tree"
FILTER_DIR = ROOT / "filters"
STOCK_DIR = FILTER_DIR / "stock"
GEMS_PATH = ROOT / "data" / "gems.json"

# Generic client name on purpose: never put the user or their project in a
# User-Agent going to a third party.
HEADERS = {"User-Agent": "poe2-cockpit-updater"}
GH_HEADERS = {**HEADERS, "Accept": "application/vnd.github+json"}

TREE_REPO = "PathOfBuildingCommunity/PathOfBuilding-PoE2"
TREE_RAW = f"https://raw.githubusercontent.com/{TREE_REPO}/dev/src/TreeData/{{ver}}/tree.json"
TREE_LUA = f"https://raw.githubusercontent.com/{TREE_REPO}/dev/src/TreeData/{{ver}}/tree.lua"
GEMS_LUA = f"https://raw.githubusercontent.com/{TREE_REPO}/dev/src/Data/Gems.lua"
TREE_API_DIR = f"https://api.github.com/repos/{TREE_REPO}/contents/src/TreeData?ref=dev"

FILTER_REPO = "NeverSinkDev/NeverSink-Filter-for-PoE2"
FILTER_API = f"https://api.github.com/repos/{FILTER_REPO}"
FILTER_RAW = f"https://raw.githubusercontent.com/{FILTER_REPO}/{{tag}}/{{fname}}"
FILTER_UPSTREAM_NAME = "NeverSink's filter 2 - {strictness}.filter"
DEFAULT_STRICTNESS = ["2-SEMI-STRICT", "4-VERY-STRICT"]

STOCK_RE = re.compile(r"^NeverSink-(?P<tag>.+?)-(?P<strictness>\d-[A-Z-]+)\.filter$")


def _utc_now() -> str:
    import time
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class UpdateError(RuntimeError):
    """A fetch failed or what came back was not usable. Nothing was written."""


def _get(url: str, headers: dict | None = None, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers=headers or HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise UpdateError(f"HTTP {e.code} fetching {url}") from e
    except urllib.error.URLError as e:
        raise UpdateError(f"{e.reason} fetching {url}") from e


def _write_atomic(dest: Path, body: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=dest.parent, delete=False) as tmp:
        tmp.write(body)
        tmp_path = Path(tmp.name)
    # NamedTemporaryFile creates 0600 and replace() keeps it; data files are
    # read by whichever user runs the service, so match the 0644 of everything
    # else in data/.
    tmp_path.chmod(0o644)
    tmp_path.replace(dest)


# --------------------------------------------------------------------------
# Passive tree data
# --------------------------------------------------------------------------
def tree_upstream_versions() -> list[str]:
    """Tree versions published upstream, oldest first."""
    try:
        entries = json.loads(_get(TREE_API_DIR, GH_HEADERS).decode("utf-8"))
    except (UpdateError, ValueError) as e:
        raise UpdateError(f"could not list upstream tree versions: {e}") from e
    if not isinstance(entries, list):
        raise UpdateError("unexpected response from GitHub listing tree versions")
    names = [e["name"] for e in entries
             if e.get("type") == "dir" and e.get("name", "")[:1].isdigit()]
    return sorted(names, key=_tree._version_key)


def tree_status() -> dict:
    local = _tree.available_versions()
    try:
        upstream = tree_upstream_versions()
        err = ""
    except UpdateError as e:
        upstream, err = [], str(e)
    # "missing" means versions NEWER than our newest, not every version we
    # never had. Upstream still publishes 0_1..0_3; offering to download trees
    # for game patches nobody plays is noise, and no stored build names them.
    newest_local = local[-1] if local else ""
    newer = [v for v in upstream if v not in local
             and (not newest_local
                  or _tree._version_key(v) > _tree._version_key(newest_local))]
    return {
        "local": local,
        "upstream": upstream,
        "missing": newer,
        "all_missing": [v for v in upstream if v not in local],
        "latest_upstream": upstream[-1] if upstream else "",
        "latest_local": _tree.latest_version(),
        "up_to_date": bool(upstream) and not newer,
        "error": err,
    }


def _groups_to_array(data: dict) -> None:
    """Rewrite a Lua-shaped `groups` table into the array tree.py indexes.

    Upstream's Lua writes groups as a 1-based table with a few holes in it,
    while its published tree.json is a dense 0-based array (lib/tree.py's
    group_index() relies on that offset). Holes become None, which the
    renderer already tolerates — `groups[gid] or {}`.
    """
    groups = data.get("groups")
    if not isinstance(groups, dict):
        return
    try:
        keys = [int(k) for k in groups]
    except (TypeError, ValueError):
        return
    if not keys or min(keys) < 1:
        return
    data["groups"] = [groups.get(str(i)) for i in range(1, max(keys) + 1)]


def _tree_from_lua(version: str) -> tuple[dict, bytes]:
    """Fetch tree.lua for a version and convert it to our JSON shape.

    1_0 shipped upstream as Lua only — PoB generates tree.json from it later,
    and release day should not wait for that. Converted trees are byte-for-byte
    usable in place of a downloaded one: on 0_5, where both exist, the
    conversion reproduces the published JSON apart from upstream's own drift
    (see lib/test_luatable.py).
    """
    text = _get(TREE_LUA.format(ver=urllib.parse.quote(version))).decode("utf-8")
    try:
        data = luatable.loads(text)
    except luatable.LuaParseError as e:
        raise UpdateError(f"tree {version}: could not parse tree.lua ({e})") from e
    if not isinstance(data, dict):
        raise UpdateError(f"tree {version}: tree.lua is not a table of tree data")
    _groups_to_array(data)
    return data, json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")


def tree_fetch(version: str) -> dict:
    """Download one tree version into data/tree/. Returns a summary."""
    version = _tree.normalize_version(version)
    if not version:
        raise UpdateError("no tree version given")
    source = "tree.json"
    try:
        body = _get(TREE_RAW.format(ver=urllib.parse.quote(version)))
    except UpdateError as json_err:
        # No tree.json for this version yet (1_0 launched Lua-only).
        try:
            data, body = _tree_from_lua(version)
        except UpdateError:
            raise json_err from None
        source = "tree.lua (converted)"
    else:
        data = None
    try:
        data = json.loads(body.decode("utf-8")) if data is None else data
    except (UnicodeDecodeError, ValueError) as e:
        raise UpdateError(f"tree {version}: not valid JSON ({e})") from e
    # "nodes"/"constants" are objects, "groups" is an array (tree.py indexes it
    # positionally); anything else means we did not get real tree data.
    for key, want in (("nodes", dict), ("groups", list), ("constants", dict)):
        if not isinstance(data.get(key), want):
            raise UpdateError(
                f"tree {version}: missing or malformed {key!r} "
                f"(expected {want.__name__}) — refusing to overwrite")
    if not any(k.isdigit() for k in data["nodes"]):
        raise UpdateError(f"tree {version}: no numeric node ids")

    _write_atomic(TREE_DIR / f"tree_{version}.json", body)
    _tree.load_raw.cache_clear()
    _tree.load_layout.cache_clear()
    string_ids = sum(1 for v in data["nodes"].values() if v.get("stringId"))
    return {
        "version": version,
        "source": source,
        "bytes": len(body),
        "nodes": len(data["nodes"]),
        "groups": len(data["groups"]),
        "string_ids": string_ids,
        "path": str(TREE_DIR / f"tree_{version}.json"),
    }


# --------------------------------------------------------------------------
# Gem data
# --------------------------------------------------------------------------
def gem_fetch() -> dict:
    """Download PoB's generated Gems.lua and write data/gems.json.

    Only the fields the cockpit needs are kept -- the upstream file is 685 KB
    of per-level scaling we have no use for. `gameId` is stored as `game_id`
    and the legacy table key is dropped: see lib/gems.py for why the two
    disagree and why only gameId may ever reach a .build file.

    Not versioned per game patch, because upstream keeps one current file.
    """
    text = _get(GEMS_LUA).decode("utf-8")
    try:
        raw = luatable.loads(text)
    except luatable.LuaParseError as e:
        raise UpdateError(f"could not parse Gems.lua ({e})") from e
    if not isinstance(raw, dict) or len(raw) < 200:
        raise UpdateError(
            f"Gems.lua did not parse to a gem table ({type(raw).__name__}, "
            f"{len(raw) if hasattr(raw, '__len__') else '?'} entries) "
            f"-- refusing to overwrite")

    gems: dict[str, dict] = {}
    collisions = 0
    for key, g in raw.items():
        if not isinstance(g, dict):
            continue
        name = (g.get("name") or "").strip()
        game_id = (g.get("gameId") or key or "").strip()
        if not name or not game_id:
            continue
        entry = {
            "name": name,
            "game_id": game_id,
            "type": g.get("gemType") or "",
            "tags": g.get("tagString") or "",
            "req_str": int(g.get("reqStr") or 0),
            "req_dex": int(g.get("reqDex") or 0),
            "req_int": int(g.get("reqInt") or 0),
            "max_level": int(g.get("naturalMaxLevel") or 0),
            "tier": g.get("Tier"),
        }
        if g.get("weaponRequirements"):
            entry["weapons"] = g["weaponRequirements"]
        if name in gems and gems[name] != entry:
            collisions += 1
            continue                     # first spelling wins, deterministically
        gems[name] = entry

    body = json.dumps(
        {"source": GEMS_LUA, "fetched_at": _utc_now(), "count": len(gems),
         "gems": gems},
        sort_keys=True, indent=1).encode("utf-8")
    _write_atomic(GEMS_PATH, body)
    _gems.load.cache_clear()
    _gems._index.cache_clear()
    supports = sum(1 for g in gems.values() if g["type"] == "Support")
    return {
        "path": str(GEMS_PATH),
        "bytes": len(body),
        "gems": len(gems),
        "supports": supports,
        "actives": len(gems) - supports,
        "duplicate_names": collisions,
    }


def gem_status() -> dict:
    data = _gems.load()
    return {
        "have": bool(data.get("gems")),
        "count": int(data.get("count") or 0),
        "fetched_at": data.get("fetched_at") or "",
        "path": str(GEMS_PATH),
    }


# --------------------------------------------------------------------------
# NeverSink filter exports
# --------------------------------------------------------------------------
def filter_releases() -> list[dict]:
    """[{tag, date}] oldest first, ordered by COMMIT DATE.

    NeverSink's filter version is not the game version and their numbering is
    not monotonic: 0.52.0 is from January 2025 while 0.10.4a is from October
    2026 — they renumbered downward. Sorting by version picks the wrong release,
    so this orders by commit date and callers must not re-sort.
    """
    tags = json.loads(_get(f"{FILTER_API}/tags?per_page=100", GH_HEADERS).decode("utf-8"))
    if not isinstance(tags, list):
        raise UpdateError("unexpected response from GitHub listing filter tags")
    out = []
    for t in tags:
        name, sha = t.get("name"), (t.get("commit") or {}).get("sha")
        if not name or not sha:
            continue
        try:
            c = json.loads(_get(f"{FILTER_API}/commits/{sha}", GH_HEADERS).decode("utf-8"))
            date = c["commit"]["committer"]["date"]
        except (UpdateError, ValueError, KeyError):
            date = ""
        out.append({"tag": name, "date": date})
    return sorted(out, key=lambda r: r["date"])


def filter_local_stock() -> dict[str, list[str]]:
    """{tag: [strictness, ...]} currently in filters/stock/."""
    out: dict[str, list[str]] = {}
    for p in sorted(STOCK_DIR.glob("*.filter")):
        m = STOCK_RE.match(p.name)
        if m:
            out.setdefault(m["tag"], []).append(m["strictness"])
    return out


def filter_workspace() -> dict:
    """Is the filter BUILD workspace present, or only the deployed artifact?

    The cockpit host normally holds just filters/base.filter (what deploy.sh
    pushes); spec.py, build_filter.py, stock/ and sounds/ live on the
    workstation. Fetching upstream exports works either way, but rebuilding the
    customised filter needs the workspace, so say which we have rather than
    failing obscurely at subprocess time.
    """
    builder = FILTER_DIR / "build_filter.py"
    spec = FILTER_DIR / "spec.py"
    return {
        "can_fetch": True,
        "can_build": builder.is_file() and spec.is_file(),
        "has_sounds": (FILTER_DIR / "sounds").is_dir(),
        "stock_dir": str(STOCK_DIR),
        "base_filter": (FILTER_DIR / "base.filter").is_file(),
    }


def filter_status() -> dict:
    have = filter_local_stock()
    try:
        releases = filter_releases()
        err = ""
    except (UpdateError, ValueError) as e:
        releases, err = [], str(e)
    latest = releases[-1] if releases else None
    return {
        "local": have,
        "local_tags": sorted(have),
        "releases": releases[-12:],          # recent history is enough for a UI
        "latest_tag": latest["tag"] if latest else "",
        "latest_date": latest["date"] if latest else "",
        "up_to_date": bool(latest) and latest["tag"] in have,
        "strictness": sorted({s for v in have.values() for s in v}) or DEFAULT_STRICTNESS,
        "workspace": filter_workspace(),
        "error": err,
    }


def filter_fetch(tag: str, strictness: list[str] | None = None) -> dict:
    """Download pristine NeverSink exports for `tag` into filters/stock/."""
    if not tag:
        raise UpdateError("no filter release tag given")
    levels = strictness or filter_status()["strictness"]
    fetched, failed = [], []
    for s in levels:
        fname = FILTER_UPSTREAM_NAME.format(strictness=s)
        url = FILTER_RAW.format(tag=urllib.parse.quote(tag),
                                fname=urllib.parse.quote(fname))
        try:
            body = _get(url)
            text = body.decode("utf-8")
        except (UpdateError, UnicodeDecodeError) as e:
            failed.append({"strictness": s, "error": str(e)})
            continue
        version = re.search(r"^#\s*VERSION:\s*(\S+)", text, re.M)
        rules = len(re.findall(r"^(?:Show|Hide)\b", text, re.M))
        if not version:
            failed.append({"strictness": s,
                           "error": "no '# VERSION:' header — not a NeverSink filter"})
            continue
        if rules < 50:
            failed.append({"strictness": s,
                           "error": f"only {rules} rules — looks truncated"})
            continue
        dest = STOCK_DIR / f"NeverSink-{tag}-{s}.filter"
        _write_atomic(dest, body)
        fetched.append({"strictness": s, "file": dest.name,
                        "version": version.group(1), "rules": rules,
                        "bytes": len(body)})

    superseded = [p.name for p in sorted(STOCK_DIR.glob("*.filter"))
                  if (m := STOCK_RE.match(p.name)) and m["tag"] != tag]
    return {"tag": tag, "fetched": fetched, "failed": failed,
            "superseded": superseded}


def filter_build(check_only: bool = False) -> dict:
    """Run filters/build_filter.py and return its audit.

    Shelled out rather than imported: build_filter.py is a standalone script
    with its own module-level paths, and the cockpit runs under a different
    working directory.
    """
    ws = filter_workspace()
    if not ws["can_build"]:
        return {"ok": False, "returncode": -1, "skipped": True,
                "output": (f"No filter build workspace here ({FILTER_DIR} has no "
                           f"build_filter.py / spec.py), so the customised filter "
                           f"was not rebuilt.\nFresh exports were still fetched into "
                           f"{STOCK_DIR}.\nRebuild on the workstation:\n"
                           f"    cd filters && python3 build_filter.py && ./deploy.sh")}
    cmd = [sys.executable, "build_filter.py"] + (["--check"] if check_only else [])
    try:
        p = subprocess.run(cmd, cwd=FILTER_DIR, capture_output=True,
                           text=True, timeout=180)
    except (OSError, subprocess.SubprocessError) as e:
        raise UpdateError(f"could not run build_filter.py: {e}") from e
    return {"ok": p.returncode == 0, "returncode": p.returncode,
            "output": (p.stdout or "") + (p.stderr or "")}
