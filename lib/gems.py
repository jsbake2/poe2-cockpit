"""Gem lookup: display name -> the game's own metadata path.

The in-game Build Planner keys skills by metadata path
("Metadata/Items/Gems/SkillGemShrapnelTrap"), which cannot be derived from a
display name: "Shred" is SkillGemWolfShred, and the directory is sometimes
`Gem/` and sometimes `Gems/` with no rule. Builds imported from Path of
Building carry the path on every <Gem>, so they never needed this -- but a
build entered from a written guide has nothing but names, so it does.

The data comes from PoB's generated Gems.lua (see lib/dataupdate.gem_fetch),
which is itself generated from the game's files. Two things in it matter and
are easy to get wrong:

  * the table KEY is a legacy path; `gameId` is the real one. They disagree for
    939 of 1243 gems in 1.0 -- SkillGemRapidAttacksSupport's actual id is
    SupportGemMartialTempo -- so only `gameId` is ever written to a .build.
  * support gems are tiered and the tier is part of the name: the gem is
    "Ice Bite I", never "Ice Bite". Guides drop the numeral constantly, so
    lookup falls back to the lowest tier rather than reporting a miss.
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
GEMS_PATH = DATA_DIR / "gems.json"

_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}
_TIER_SUFFIX = re.compile(r"\s+(i{1,3}|iv|v)$", re.I)


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", str(name or "").lower()).strip()


@functools.lru_cache(maxsize=1)
def load(path: str = str(GEMS_PATH)) -> dict:
    """The whole gem file, or an empty stub when it has not been fetched."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"gems": {}, "fetched_at": "", "count": 0}
    return data


def available() -> bool:
    return bool(load().get("gems"))


@functools.lru_cache(maxsize=1)
def _index(path: str = str(GEMS_PATH)) -> dict[str, dict]:
    """{normalised name: gem}, plus a tier-less alias per tiered gem."""
    gems = load(path).get("gems") or {}
    idx: dict[str, dict] = {}
    for name, g in gems.items():
        idx[_norm(name)] = g
    for name, g in gems.items():
        m = _TIER_SUFFIX.search(name)
        if not m:
            continue
        bare = _norm(name[:m.start()])
        prev = idx.get(bare)
        if prev is None or _tier_of(prev) > _tier_of(g):
            if bare not in {_norm(n) for n in gems}:   # never shadow a real gem
                idx[bare] = g
    return idx


def _tier_of(g: dict) -> int:
    m = _TIER_SUFFIX.search(g.get("name") or "")
    return _ROMAN.get(m.group(1).lower(), 9) if m else 0


def find(name: str) -> dict | None:
    """Look a gem up by display name. Tolerates a missing tier numeral."""
    return _index().get(_norm(name))


def game_id(name: str) -> str:
    g = find(name)
    return (g or {}).get("game_id", "")


def resolve(names) -> tuple[list[dict], list[str]]:
    """([gems found], [names that are not gems]) for a list of names."""
    found, missing = [], []
    for n in names or []:
        g = find(n)
        (found.append(g) if g else missing.append(str(n)))
    return found, missing


def suggest(name: str, limit: int = 5) -> list[str]:
    """Nearest gem names, for telling a user what they probably meant."""
    import difflib
    gems = load().get("gems") or {}
    return difflib.get_close_matches(str(name or ""), list(gems), n=limit, cutoff=0.6)


def requirements(names) -> dict[str, int]:
    """Highest attribute requirement across a set of gems.

    What a guide means by "needs an attribute roll on gear": the answer is the
    max over the gems actually socketed, not their sum.
    """
    found, _ = resolve(names)
    out = {"str": 0, "dex": 0, "int": 0}
    for g in found:
        for k in out:
            out[k] = max(out[k], int(g.get("req_" + k) or 0))
    return out
