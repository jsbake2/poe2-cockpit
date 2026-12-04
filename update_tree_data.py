#!/usr/bin/env python3
"""Fetch passive-tree data for a game version from Path of Building Community.

Node ids are only stable within a game version — across a patch the tree is
renumbered, so a build imported on 1.0 rendered against 0_4 data shows whole
branches as missing or unreachable. The cockpit keeps one tree file per version
in data/tree/ and picks the one matching each build's declared treeVersion.

Upgrading to a new game tree is therefore a data drop, not a code change:

    python update_tree_data.py            # what upstream has vs what we have
    python update_tree_data.py 1_0        # fetch that version
    python update_tree_data.py --all      # fetch everything missing

No restart needed — the version scan is live and layouts are cached per file.
Hard-refresh the browser so it drops any layout it cached for that version.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

REPO = "PathOfBuildingCommunity/PathOfBuilding-PoE2"
BRANCH = "dev"
API_DIR = f"https://api.github.com/repos/{REPO}/contents/src/TreeData?ref={BRANCH}"
RAW = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/src/TreeData/{{ver}}/tree.json"

TREE_DIR = Path(__file__).resolve().parent / "data" / "tree"
# Generic client name on purpose: never put the user or their project in a
# User-Agent going to a third party.
HEADERS = {"User-Agent": "poe2-cockpit-tree-updater"}


def _get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def upstream_versions() -> list[str]:
    """Version directories published upstream, e.g. ['0_1', ..., '0_5', '1_0']."""
    try:
        entries = json.loads(_get(API_DIR).decode("utf-8"))
    except (urllib.error.URLError, ValueError) as e:
        print(f"could not list upstream versions: {e}", file=sys.stderr)
        return []
    if not isinstance(entries, list):
        print(f"unexpected response from GitHub: {str(entries)[:200]}", file=sys.stderr)
        return []
    return sorted(
        (e["name"] for e in entries
         if e.get("type") == "dir" and e.get("name", "")[:1].isdigit()),
        key=lambda v: tuple(int(x) for x in v.split("_") if x.isdigit()),
    )


def local_versions() -> list[str]:
    return sorted(
        (p.stem[len("tree_"):] for p in TREE_DIR.glob("tree_*.json")),
        key=lambda v: tuple(int(x) for x in v.split("_") if x.isdigit()),
    )


def fetch(version: str) -> bool:
    """Download one version into data/tree/, validating before it replaces anything."""
    url = RAW.format(ver=version)
    print(f"  {version}: fetching {url}")
    try:
        body = _get(url)
    except urllib.error.HTTPError as e:
        print(f"  {version}: HTTP {e.code} — is that version published yet?", file=sys.stderr)
        return False
    except urllib.error.URLError as e:
        print(f"  {version}: {e}", file=sys.stderr)
        return False

    # Validate before touching the real file: a truncated or HTML error page
    # must never land on top of working tree data.
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        print(f"  {version}: not valid JSON ({e})", file=sys.stderr)
        return False
    # "nodes"/"constants" are objects, "groups" is an array (lib/tree.py indexes
    # it positionally); anything else means we did not get real tree data.
    for key, want in (("nodes", dict), ("groups", list), ("constants", dict)):
        if not isinstance(data.get(key), want):
            print(f"  {version}: missing or malformed {key!r} "
                  f"(expected {want.__name__})", file=sys.stderr)
            return False
    if not any(k.isdigit() for k in data["nodes"]):
        print(f"  {version}: no numeric node ids", file=sys.stderr)
        return False

    TREE_DIR.mkdir(parents=True, exist_ok=True)
    dest = TREE_DIR / f"tree_{version}.json"
    with tempfile.NamedTemporaryFile("wb", dir=TREE_DIR, delete=False) as tmp:
        tmp.write(body)
        tmp_path = Path(tmp.name)
    tmp_path.replace(dest)
    print(f"  {version}: wrote {dest} ({len(body):,} bytes, "
          f"{len(data['nodes']):,} nodes, {len(data['groups']):,} groups)")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("versions", nargs="*", help="versions to fetch, e.g. 1_0")
    ap.add_argument("--all", action="store_true", help="fetch every version we don't have")
    args = ap.parse_args()

    have = local_versions()
    want = [v.strip().replace(".", "_") for v in args.versions if v.strip()]

    if not want and not args.all:
        up = upstream_versions()
        print(f"local:    {', '.join(have) or '(none)'}")
        print(f"upstream: {', '.join(up) or '(unavailable)'}")
        missing = [v for v in up if v not in have]
        print(f"missing:  {', '.join(missing) or '(none — up to date)'}")
        if missing:
            print(f"\nfetch with: python {Path(__file__).name} {' '.join(missing)}")
        return 0

    if args.all:
        want = [v for v in upstream_versions() if v not in have] or want
        if not want:
            print("nothing to fetch — already up to date")
            return 0

    print(f"fetching: {', '.join(want)}")
    ok = sum(1 for v in want if fetch(v))
    print(f"\n{ok}/{len(want)} fetched — live immediately. "
          f"Hard-refresh the browser to drop any cached layout.")
    return 0 if ok == len(want) else 1


if __name__ == "__main__":
    sys.exit(main())
