"""Turn a Mobalytics PoE2 build page into a guide spec.

Mobalytics embeds the whole build in the page as structured data: for every
variant (usually one per act plus an endgame one) the exact passive node ids,
the gem links and the equipment. That is better than a PoB link, which most of
these pages no longer carry, and far better than retyping a guide -- the tree
comes across node for node instead of being re-planned from notable names.

The page is someone else's content: it is parsed as data, never executed.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from . import gems, tree

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (poe2-companion)"

_STATE_MARK = "window.__PRELOADED_STATE__="
URL_RE = re.compile(r"^https://mobalytics\.gg/poe-2/builds/([a-z0-9][a-z0-9-]{2,100})/?$")

# Level bands for the usual variant titles. The campaign bands are the levels a
# character typically leaves each act at; a build page does not state them.
BANDS = {"act 1": (1, 15), "act 2": (16, 30), "act 3": (31, 42), "act 4": (43, 52),
         "act 5": (53, 58), "act 6": (59, 64), "endgame": (65, 100)}

_SLOTS = {"helmet": "Helmet", "body": "Body Armour", "gloves": "Gloves",
          "boots": "Boots", "amulet": "Amulet", "belt": "Belt",
          "leftRing": "Ring 1", "rightRing": "Ring 2",
          "flask1": "Flask 1", "flask2": "Flask 2",
          "charm1": "Charm 1", "charm2": "Charm 2"}
_HANDS = {("mainHand", "set1"): "Weapon 1", ("offHand", "set1"): "Weapon 2",
          ("mainHand", "set2"): "Weapon 1 Swap", ("offHand", "set2"): "Weapon 2 Swap"}


class MobalyticsError(ValueError):
    """The page is not a build we can read."""


def slug_from_url(url: str) -> str:
    m = URL_RE.match(url.strip().split("?")[0].split("#")[0])
    if not m:
        raise MobalyticsError("expected https://mobalytics.gg/poe-2/builds/<slug>")
    return m.group(1)


def _document(html: str) -> dict:
    i = html.find(_STATE_MARK)
    if i < 0:
        raise MobalyticsError("no build data in the page (layout changed?)")
    try:
        state, _ = json.JSONDecoder().raw_decode(html[i + len(_STATE_MARK):])
        for q in state["poe2State"]["apollo"]["graphqlV2"]["queries"]:
            for d in (q.get("state") or {}).get("data") or []:
                if not isinstance(d, dict):
                    continue
                doc = (((d.get("game") or {}).get("documents") or {})
                       .get("userGeneratedDocumentBySlug") or {}).get("data")
                if doc and (doc.get("data") or {}).get("buildVariants"):
                    return doc
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise MobalyticsError(f"could not read the page's build data: {e}") from None
    raise MobalyticsError("the page has no build variants")


def _text(node: Any) -> str:
    """Flatten Mobalytics' rich text to plain lines."""
    if isinstance(node, list):
        return "".join(_text(n) for n in node)
    if not isinstance(node, dict):
        return ""
    if "root" in node:
        return _text(node["root"])
    if "value" in node and "children" not in node:
        return _text(node["value"])
    own = str(node.get("text") or node.get("label") or "")
    inner = own + _text(node.get("children") or [])
    if node.get("type") in ("paragraph", "heading", "listitem", "list"):
        return inner.strip() + "\n" if inner.strip() else ""
    return inner


def _gem_names() -> dict[str, str]:
    out: dict[str, str] = {}
    for g in gems._index().values():
        slug = re.sub(r"[^a-z0-9]+", "-", g["name"].lower().replace("'", "")).strip("-")
        out.setdefault(slug, g["name"])
    return out


def _gem_name(slug: str, names: dict[str, str]) -> str:
    return names.get(slug) or " ".join(w.capitalize() for w in slug.split("-"))


def _item(entry: dict | None) -> dict | None:
    if not entry:
        return None
    it = entry.get("commonItem") or entry.get("uniqueItem")
    if not it or not it.get("name"):
        return None
    mods = [str(d.get("description") or "").strip()
            for d in it.get("explicitDescriptions") or []]
    for r in entry.get("runes") or []:
        name = (r or {}).get("name") or ((r or {}).get("commonItem") or {}).get("name")
        if name:
            mods.append(f"Rune: {name}")
    out: dict = {"mods": [m for m in mods if m]}
    out["unique" if it.get("isUnique") else "base"] = it["name"]
    return out


def _gear(eq: dict) -> dict:
    gear: dict[str, dict] = {}
    for key, slot in _SLOTS.items():
        it = _item(eq.get(key))
        if it:
            gear[slot] = it
    for (hand, wset), slot in _HANDS.items():
        it = _item((eq.get(hand) or {}).get(wset))
        if it:
            gear[slot] = it
    return gear


def _nodes(tree: dict) -> list[int]:
    out: list[int] = []
    for part in ("mainTree", "ascendancyTree", "set1Tree", "set2Tree"):
        for slug in (tree.get(part) or {}).get("selectedSlugs") or []:
            m = re.fullmatch(r"node-(\d+)", str(slug))
            if m and int(m.group(1)) not in out:
                out.append(int(m.group(1)))
    return out


def _tree_classes() -> dict[str, list[str]]:
    raw = tree.load_raw(tree.tree_path_for(tree.latest_version()))
    return {c["name"]: [a["name"] for a in c.get("ascendancies") or []]
            for c in raw.get("classes") or [] if c.get("name") and c.get("ascendancies")}


def fetch(url: str) -> str:
    slug_from_url(url)                       # refuse anything that is not a build page
    r = httpx.get(url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=30)
    r.raise_for_status()
    return r.text


def spec_from_html(html: str, url: str) -> dict:
    slug = slug_from_url(url)
    doc = _document(html)
    data = doc["data"]
    names = _gem_names()
    widgets = {c.get("id"): c for c in doc.get("content") or []}

    titles: dict[str, dict] = {}
    for c in doc.get("content") or []:
        for cv in (c.get("data") or {}).get("childrenVariants") or []:
            titles[cv["id"]] = cv

    overview = ""
    for c in doc.get("content") or []:
        if "RichText" in c.get("__typename", ""):
            overview = _text(c["data"]).strip()
            if overview:
                break

    stages = []
    for v in data["buildVariants"]["values"]:
        cv = titles.get(v["id"]) or {}
        title = str(cv.get("title") or "Variant").strip()
        lo, hi = BANDS.get(title.lower(), (1, 100))
        notes = [_text(cv.get("description")).strip()]
        for wid in cv.get("childrenIds") or []:
            w = widgets.get(wid) or {}
            for k, val in (w.get("data") or {}).items():
                if k.startswith("description") and val:
                    body = _text(val).strip()
                    if body:
                        notes.append(f"{(w['data'].get('title') or '').upper()}\n{body}")
        skills = []
        for g in (v.get("skillGems") or {}).get("gems") or []:
            act = g.get("activeSkill") or {}
            if not act.get("name"):
                continue
            skills.append({"label": act["name"], "gems": [act["name"]] + [
                _gem_name(s["gemSlug"], names) for s in g.get("subSkills") or []
                if s.get("gemSlug")]})
        tree = v.get("passiveTree") or {}
        stages.append({
            "label": f"{lo}+ ({title})" if hi >= 100 else f"{lo}-{hi} ({title})",
            "level_to": hi,
            "main_skill": skills[0]["label"] if skills else "",
            "nodes": _nodes(tree),
            "attribute_nodes": {a["nodeSlug"].split("-")[-1]: a["attribute"]
                                for a in tree.get("attributeNodes") or []},
            "skills": skills,
            "gear": _gear(v.get("equipment") or {}),
            "notes": "\n\n".join(n for n in notes if n),
            "_order": (hi, lo),
        })
    stages.sort(key=lambda s: s.pop("_order"))

    raw_tags = doc.get("tags") or []
    if isinstance(raw_tags, dict):
        raw_tags = raw_tags.get("data") or []
    tags = {str(t.get("name") or "") for t in raw_tags if isinstance(t, dict)}
    cls = asc = ""
    for c, ascs in _tree_classes().items():
        if c in tags:
            cls = c
            asc = next((a for a in ascs if a in tags), "")
    title = re.sub(r"^\[[^\]]+\]\s*", "", str(data.get("name") or slug)).strip()
    videos = sorted(set(re.findall(r"https://youtu\.be/[A-Za-z0-9_-]{6,15}", overview)))
    return {
        "id": slug, "label": title, "class": cls, "ascendancy": asc,
        "tree_version": "1_0", "phase": "both",
        "source": {"site": "mobalytics", "url": url,
                   "author": ((doc.get("author") or {}).get("name") or ""),
                   "updated_at": str(doc.get("updatedAt") or "")},
        "notes": overview,
        "links": [{"url": url, "title": "Mobalytics guide"}]
                 + [{"url": u, "title": "Video guide"} for u in videos],
        "tags": sorted(t for t in tags if t),
        "stages": stages,
    }
