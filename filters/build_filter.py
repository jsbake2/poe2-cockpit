#!/usr/bin/env python3
"""Apply the customization spec to a pristine NeverSink PoE2 export.

    python3 build_filter.py                      # build every filter in stock/
    python3 build_filter.py --check              # validate only, write nothing

Re-running after a new NeverSink release is the whole point: drop the new
pristine exports into `stock/`, run this, read the report. Everything the
report calls out under UNMATCHED is a rule whose base types upstream renamed
or removed, which is the failure mode that matters at league start.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from collections import Counter
from pathlib import Path

import nsfilter as ns
import spec

HERE = Path(__file__).resolve().parent
STOCK = HERE / "stock"
OUT = HERE / "out"

SECTION_ID = "[[0098]]"

# The strictness the profit pipeline actually builds on. Its output is also
# copied to filters/base.filter, a stable version-free path, so that neither
# data/state.json nor the server ever names a specific NeverSink release —
# a version-pinned source silently breaks the first time upstream ships a new
# one, which is exactly the wrong morning to discover it.
PRIMARY_STRICTNESS = "4-VERY-STRICT"
BEGIN = f"# {SECTION_ID} League mechanic palettes  (personal override - not FilterBlade generated)"


# --------------------------------------------------------------------------
# colour helpers (WCAG contrast + CIE Lab dE, same maths as the PoE1 audit)
# --------------------------------------------------------------------------
def _rgb(s: str) -> tuple[int, int, int]:
    p = s.split()
    return int(p[0]), int(p[1]), int(p[2])


def _lin(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb) -> float:
    r, g, b = (_lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg, bg) -> float:
    a, b = luminance(fg), luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


# --------------------------------------------------------------------------
# validation: every BaseType we name must exist upstream
# --------------------------------------------------------------------------
def collect_known(rules) -> tuple[set[str], set[str]]:
    bases, classes = set(), set()
    for r in rules:
        for directive, sink in (("BaseType", bases), ("Class", classes)):
            v = r.get(directive)
            if v:
                sink.update(re.findall(r'"([^"]+)"', v))
    return bases, classes


def collect_universe(sources) -> dict:
    """Every family, family->tier pair, BaseType and Class upstream publishes.

    Pooled across ALL stock filters deliberately. The strictness levels nest:
    4-VERY-STRICT is a subset of 2-SEMI-STRICT (64 tier pairs and 3 families
    exist only in the looser file), so checking a spec key against one file
    alone would reject keys that upstream merely filters out higher up the
    ladder. A key is "real" if any strictness publishes it.
    """
    families, pairs, bases, classes = set(), set(), set(), set()
    for src in sources:
        items, _ = ns.load(src)
        rules = ns.rules(items)
        b, c = collect_known(rules)
        bases |= b
        classes |= c
        for r in rules:
            if r.header.lstrip().startswith("#"):
                continue
            families.add(r.type_key)
            pairs.add((r.type_key, r.tier_key))
    return {"families": families, "pairs": pairs, "bases": bases,
            "classes": classes, "tiers": {t for _f, t in pairs}}


def verify_spec(universe: dict) -> list[str]:
    """Return a list of problems with spec.py, checked against upstream.

    Two kinds of spec entry can rot, and BOTH fail silently:

      * A BaseType or Class that upstream renames. The rule is still valid
        syntax, it simply never matches anything.
      * A `$type->`/`$tier->` family key that upstream renames. Every table
        keyed on one -- the sound ladder, the silences, the recolours, the
        hides -- turns into a no-op with no error anywhere.

    The second kind went unchecked for a long time and three leveling families
    had quietly stopped matching, so everything is verified here now.
    """
    bases, classes = universe["bases"], universe["classes"]
    families, pairs, tiers = universe["families"], universe["pairs"], universe["tiers"]
    problems = []

    def need_base(where, bt):
        if bt not in bases:
            problems.append(f"{where}: BaseType {bt!r} not present upstream")

    def need_class(where, cls):
        if cls not in classes:
            problems.append(f"{where}: Class {cls!r} not present upstream")

    def need_family(where, fam):
        if fam not in families:
            problems.append(f"{where}: family {fam!r} not present upstream")

    def need_pair(where, key):
        if tuple(key) not in pairs:
            problems.append(f"{where}: $type->{key[0]} $tier->{key[1]} not present upstream")

    for mech, tier, _snd, _shape, _size, bts, extra in spec.MECHANIC_RULES:
        for bt in bts:
            need_base(f"MECHANIC_RULES {mech} {tier}", bt)
        for cond in extra:
            if cond.startswith("Class"):
                for cls in re.findall(r'"([^"]+)"', cond):
                    need_class(f"MECHANIC_RULES {mech} {tier}", cls)
            elif cond.startswith("BaseType"):
                for bt in re.findall(r'"([^"]+)"', cond):
                    need_base(f"MECHANIC_RULES {mech} {tier}", bt)

    for label, conds, _style in spec.EXTRA_RULES:
        for cond in conds:
            if cond.startswith("Class"):
                for cls in re.findall(r'"([^"]+)"', cond):
                    need_class(f"EXTRA_RULES {label}", cls)
            elif cond.startswith("BaseType"):
                for bt in re.findall(r'"([^"]+)"', cond):
                    need_base(f"EXTRA_RULES {label}", bt)

    for bt in spec.SILENCED_BASES:
        need_base("SILENCED_BASES", bt)

    for fam in spec.HIDDEN_FAMILIES:
        need_family("HIDDEN_FAMILIES", fam)
    for fam in spec.SOUND_BY_FAMILY:
        need_family("SOUND_BY_FAMILY", fam)

    # These are matched with startswith(), so a prefix of a real family counts.
    for fam in spec.LEVELING_SILENT_FAMILIES:
        if not any(f.startswith(fam) for f in families):
            problems.append(
                f"LEVELING_SILENT_FAMILIES: {fam!r} matches no upstream family")

    for key in spec.HIDDEN_TIERS:
        need_pair("HIDDEN_TIERS", key)
    for key in spec.SILENCED_TIERS:
        need_pair("SILENCED_TIERS", key)
    for key in spec.LOUD_EXPLICIT:
        need_pair("LOUD_EXPLICIT", key)
    for key in spec.RECOLOR_TIERS:
        need_pair("RECOLOR_TIERS", key)

    # Bare tier names, checked against the family they are scoped to.
    waystone_tiers = {t for f, t in pairs if f.split("->")[0] == "waystones"}
    for label, group in (("WAYSTONE_BELL", spec.WAYSTONE_BELL),
                         ("WAYSTONE_SILENT", spec.WAYSTONE_SILENT),
                         ("WAYSTONE_SPECIAL", spec.WAYSTONE_SPECIAL)):
        for t in group:
            if t not in waystone_tiers:
                problems.append(f"{label}: tier {t!r} not present on any waystones rule")
    for t in spec.ALWAYS_LOUD_TIERS:
        if t not in tiers:
            problems.append(f"ALWAYS_LOUD_TIERS: tier {t!r} not present upstream")

    return problems


# --------------------------------------------------------------------------
# the override section
# --------------------------------------------------------------------------
def render_silences(rules: list[ns.Rule]) -> list[str]:
    """Emit silent copies of the bases in spec.SILENCED_BASES.

    Each base is looked up in the stock filter and its rule's styling copied
    verbatim, minus the alert. Cloning rather than inventing a style means these
    keep looking exactly like they do today — the request was to quiet them, not
    to hide them. Bases that share a source rule are grouped into one output
    rule so the styling stays consistent per group.
    """
    if not spec.SILENCED_BASES:
        return []
    groups: dict[int, list[str]] = {}
    source: dict[int, ns.Rule] = {}
    unmatched: list[str] = []
    for base in spec.SILENCED_BASES:
        for r in rules:
            if r.action != "Show" or r.header.lstrip().startswith("#"):
                continue
            bt = r.get("BaseType") or ""
            if f'"{base}"' in bt:
                groups.setdefault(id(r), []).append(base)
                source[id(r)] = r
                break
        else:
            unmatched.append(base)

    L = ["# -------- EXPLICIT SILENCES --------",
         "# Visible exactly as stock, but with the alert removed. Each of these",
         "# shares a tier with items that should still speak, so they cannot be",
         "# quieted by tier — hence a per-base rule above the tier rules.",
         ""]
    if unmatched:
        L.append(f"# NOT MATCHED UPSTREAM (check spelling): {', '.join(unmatched)}")
        L.append("")
    for key, bases in groups.items():
        src = source[key]
        L.append(f"Show # $type->silenced $tier->{src.type_key.replace('->', '_')}_{src.tier_key}")
        L.append("\tBaseType == " + " ".join(f'"{b}"' for b in sorted(bases)))
        for d in ("SetFontSize", "SetTextColor", "SetBorderColor",
                  "SetBackgroundColor", "MinimapIcon"):
            v = src.get(d)
            if v:
                L.append(f"\t{d} {v}")
        L.append("")
    return L


def render_section(rules: list[ns.Rule] | None = None) -> list[str]:
    L = [
        "#" + "=" * 111,
        BEGIN,
        "#" + "=" * 111,
        "# Sits above every tier rule so these items get a consistent per-mechanic palette regardless of which",
        "# generic currency/fragment tier FilterBlade filed them under. Filters are first-match-wins and the stock",
        "# rules are all still present below, merely unreachable for these bases -- so DELETING THIS WHOLE SECTION",
        "# RESTORES STOCK BEHAVIOUR with no other edits.",
        "#",
        "# Ported from the PoE1 submarine-end filter. Breach and Delirium keep their PoE1 colours exactly; Ritual,",
        "# Abyss, Expedition and Trials are new, and their colours were picked by measuring hue occupancy across",
        "# every background in the stock filter and scoring candidates by CIE Lab dE -- not by eye.",
        "#",
        "# The top tier of each mechanic INVERTS its palette (text and background swap), so the best drop in a",
        "# family reads as 'same family, but that one'.",
        "",
    ]
    for mech, tier, sound, shape, size, bts, extra in spec.MECHANIC_RULES:
        pal = spec.PALETTES[mech]
        text, bg = pal["text"], pal["bg"]
        if spec.INVERT_TOP_TIER and tier in spec.TOP_TIERS:
            text, bg = bg, text
        font = spec.FONT_TOP if sound in spec.TOP_END_SOUNDS else spec.FONT_LOUD
        L.append(f"Show # $type->{mech} $tier->{tier}")
        if bts:
            L.append("\tBaseType == " + " ".join(f'"{b}"' for b in bts))
        for cond in extra:
            L.append(f"\t{cond}")
        L.append(f"\tSetFontSize {font}")
        L.append(f"\tSetTextColor {text} 255")
        L.append(f"\tSetBorderColor {text} 255")
        L.append(f"\tSetBackgroundColor {bg} 255")
        L.append(f"\tPlayEffect {pal['beam']}")
        L.append(f"\tMinimapIcon {size} {pal['icon']} {shape}")
        L.append(f'\tCustomAlertSound "{sound}" {spec.VOLUME}')
        L.append("")
    for label, conds, st in spec.EXTRA_RULES:
        L.append("# -------- EXTRA --------")
        L.append(f"Show # $type->extra $tier->{label}")
        for c in conds:
            L.append(f"\t{c}")
        L.append(f"\tSetFontSize {st['font']}")
        L.append(f"\tSetTextColor {st['text']} 255")
        L.append(f"\tSetBorderColor {st['border']} 255")
        L.append(f"\tSetBackgroundColor {st['bg']} 255")
        L.append(f"\tMinimapIcon {st['icon']}")
        L.append("")

    if rules:
        L += render_silences(rules)
    return L


def insert_section(items: list) -> list:
    """Place the section immediately before the first rule in the file."""
    stock_rules = ns.rules(items)
    for i, it in enumerate(items):
        if isinstance(it, ns.Rule):
            block = ns.parse("\n".join(render_section(stock_rules)))
            return items[:i] + block + items[i:]
    raise RuntimeError("no rules found in filter")


# --------------------------------------------------------------------------
# transforms
# --------------------------------------------------------------------------
def _is_loud(fam: str, tier: str) -> bool:
    """Is this rule allowed to make any noise at all?

    Default is silence. A rule has to be the top of its ladder — s or a, or an
    explicitly listed entry for the families that do not use letters — to get
    past this. Making silence the default is the point: a new tier or a new
    upstream family arrives quiet rather than arriving loud and being found in
    game.
    """
    if (fam, tier) in spec.LOUD_EXPLICIT:
        return True
    if fam in spec.PALETTES:                 # our own [[0098]] mechanic rules
        return tier in spec.LOUD_MECHANIC_TIERS
    return tier in spec.LOUD_LETTER_TIERS


def assign_sound(r: ns.Rule) -> str | None:
    """Which .mp3 this rule should play, or None for silence."""
    fam, tier = r.type_key, r.tier_key

    if tier in spec.ALWAYS_LOUD_TIERS:
        return spec.SOUND_RESTEX

    if (fam, tier) in spec.SILENCED_TIERS:
        return None

    # The loudness gate. Anything that is not the top of its ladder is silent
    # before we even work out which file it would have played.
    if not _is_loud(fam, tier):
        return None

    if fam.split("->")[0] == "waystones":
        if tier in spec.WAYSTONE_BELL:
            return spec.SOUND_WAYSTONE_BELL
        if tier in spec.WAYSTONE_SILENT:
            return None
        if tier in spec.WAYSTONE_SPECIAL:
            return spec.SOUND_WAYSTONE_SPECIAL

    gold_key, gold_snd = spec.SOUND_GOLD_TOP
    if f"{fam}->{tier}" == gold_key or (fam == "gold" and tier == "stack3"):
        return gold_snd

    table = spec.SOUND_BY_FAMILY.get(fam)
    if table:
        if tier in table:
            return table[tier]
        if "*" in table:
            return table["*"]

    stock = r.get("PlayAlertSound") or r.get("PlayAlertSoundPositional")
    if stock:
        return spec.SOUND_BY_ALERT_ID.get(stock.split()[0])

    # Rules from our own override section already declare their sound; nothing
    # in the tables above claims them, so keep what they asked for rather than
    # treating them as silent.
    own = r.get("CustomAlertSound")
    if own:
        return own.split('"')[1]
    return None


def apply(items: list) -> Counter:
    stats = Counter()
    for r in ns.rules(items):
        if r.header.lstrip().startswith("#"):
            continue

        # --- hidden outright ------------------------------------------
        # Never flip a `Continue` decorator: it paints styling onto whatever
        # matches next rather than showing anything itself, so hiding it would
        # strip that styling from rules we still want.
        if (r.action == "Show" and not r.is_decorator
                and r.type_key in spec.HIDDEN_FAMILIES):
            r.header = r.header.replace("Show", "Hide", 1)
            r.action = "Hide"
            stats[f"hidden:{r.type_key}"] += 1
            continue

        if r.action == "Show" and (r.type_key, r.tier_key) in spec.HIDDEN_TIERS:
            r.header = r.header.replace("Show", "Hide", 1)
            r.action = "Hide"
            stats[f"hidden:{r.type_key}->{r.tier_key}"] += 1
            continue

        # --- gear thresholds ------------------------------------------
        # Gear only: `ut->rare` / `ut->magic` are the unidentified-gear
        # families. Anything below the floor is flipped to Hide, which leaves
        # tablets, runes, currency and fragments completely untouched.
        if r.action == "Show" and r.type_key in ("ut->rare", "ut->magic"):
            ut = r.get("UnidentifiedItemTier")
            m = re.search(r"(\d+)", ut) if ut else None
            if m:
                floor = (spec.MIN_UNID_TIER_RARE if r.type_key == "ut->rare"
                         else spec.MIN_UNID_TIER_MAGIC)
                if int(m.group(1)) < floor:
                    r.header = r.header.replace("Show", "Hide", 1)
                    r.action = "Hide"
                    stats[f"hidden:{r.type_key}"] += 1
                    continue

        # --- recolour in place ----------------------------------------
        pal = spec.RECOLOR_TIERS.get((r.type_key, r.tier_key))
        if pal and r.action == "Show":
            r.set("SetTextColor", f"{pal['text']} 255")
            r.set("SetBorderColor", f"{pal['text']} 255")
            r.set("SetBackgroundColor", f"{pal['bg']} 255")
            stats["recoloured"] += 1

        # --- sounds ---------------------------------------------------
        had_sound = r.has_sound
        want = assign_sound(r)
        # Never give a Hide rule an alert it did not already have. Upstream
        # hides low-tier trial keys and cheap currency on purpose; a family
        # wildcard would otherwise make them ring while staying invisible.
        if want and r.action == "Hide" and not had_sound:
            want = None
        if want:
            args = f'"{want}" {spec.VOLUME}'
            if r.has("PlayAlertSound"):
                r.rename("PlayAlertSound", "CustomAlertSound", args)
            elif r.has("PlayAlertSoundPositional"):
                r.rename("PlayAlertSoundPositional", "CustomAlertSound", args)
            elif not r.has("CustomAlertSound"):
                r.set("CustomAlertSound", args)
            else:
                r.set("CustomAlertSound", args)
            stats[f"sound:{want}"] += 1
        elif had_sound:
            r.remove("PlayAlertSound")
            r.remove("PlayAlertSoundPositional")
            r.remove("CustomAlertSound")
            stats["silenced"] += 1

        # --- leveling: keep the constant-drop families quiet ----------
        if any(r.type_key.startswith(f) for f in spec.LEVELING_SILENT_FAMILIES):
            if r.remove("CustomAlertSound"):
                stats["leveling_silenced"] += 1

        # --- font ladder ---------------------------------------------
        # Explicit silences are exempt: they cloned their size from the stock
        # rule on purpose. Letting the ladder demote them to the silent size
        # would shrink them too, and the ask was to quiet them, not bury them.
        if r.type_key == "silenced":
            continue
        if r.is_decorator or (r.action == "Hide" and r.is_bare):
            r.remove("SetFontSize")
            stats["font:none"] += 1
            continue
        if r.action == "Hide":
            continue                      # hidden rules keep upstream's size
        snd = r.get("CustomAlertSound")
        if snd:
            f = snd.split('"')[1]
            size = spec.FONT_TOP if f in spec.TOP_END_SOUNDS else spec.FONT_LOUD
        else:
            size = spec.FONT_QUIET
        if r.has("SetFontSize") or size != spec.FONT_QUIET:
            r.set("SetFontSize", str(size))
            stats[f"font:{size}"] += 1
    return stats


# --------------------------------------------------------------------------
# audits
# --------------------------------------------------------------------------
def audit_contrast(items: list) -> list[tuple[str, float, str, str]]:
    out = []
    for r in ns.rules(items):
        if r.action != "Show" or r.header.lstrip().startswith("#"):
            continue
        t, b = r.get("SetTextColor"), r.get("SetBackgroundColor")
        if not t or not b:
            continue
        try:
            c = contrast(_rgb(t), _rgb(b))
        except (ValueError, IndexError):
            continue
        if c < 4.5:
            out.append((f"{r.type_key} $tier->{r.tier_key}", c, t, b))
    out.sort(key=lambda x: x[1])
    return out


def audit_sounds(items: list, sound_dir: Path) -> tuple[Counter, list[str]]:
    used = Counter()
    for r in ns.rules(items):
        v = r.get("CustomAlertSound")
        if v:
            used[v.split('"')[1]] += 1
    missing = [f for f in used if not (sound_dir / f).exists()]
    return used, missing


def audit_fonts(items: list) -> Counter:
    c = Counter()
    for r in ns.rules(items):
        if r.header.lstrip().startswith("#"):
            continue
        c[r.font_size] += 1
    return c


# --------------------------------------------------------------------------
def build(src: Path, check_only: bool) -> int:
    items, crlf = ns.load(src)
    rules = ns.rules(items)

    print(f"\n{'=' * 78}\n{src.name}\n{'=' * 78}")
    print(f"  stock: {len(rules)} rules")

    items = insert_section(items)
    stats = apply(items)

    fonts = audit_fonts(items)
    print("  font ladder:  " + "  ".join(
        f"{k if k is not None else 'none'}={v}"
        for k, v in sorted(fonts.items(), key=lambda kv: (kv[0] is None, kv[0] or 0))))

    used, missing = audit_sounds(items, HERE / "sounds")
    print(f"  sounds:       {sum(used.values())} rules across {len(used)} files")
    for f, n in used.most_common():
        print(f"                  {f:22} {n:3}")
    if missing:
        print("  MISSING SOUND FILES (rules will fall back to the default drop sound):")
        for m in missing:
            print(f"    ! {m}")

    low = audit_contrast(items)
    print(f"  contrast:     {len(low)} Show rules under 4.5:1")
    for name, c, t, b in low[:12]:
        print(f"                  {c:5.2f}:1  {name:44} {t} on {b}")
    if len(low) > 12:
        print(f"                  ... and {len(low) - 12} more")

    if check_only:
        return 0

    OUT.mkdir(exist_ok=True)
    dest = OUT / src.name.replace("NeverSink-", "submarine-poe2-")
    text = ns.dumps(items, crlf)
    dest.write_text(text, encoding="utf-8")
    print(f"  -> {dest.relative_to(HERE.parent)}  ({dest.stat().st_size:,} bytes)")

    # Mirror the primary strictness to a version-free path that state.json and
    # deploy.sh can name without ever being edited again.
    if PRIMARY_STRICTNESS in src.name:
        stable = HERE / "base.filter"
        stable.write_text(text, encoding="utf-8")
        print(f"  -> {stable.relative_to(HERE.parent)}  (stable path for the profit pipeline)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="validate, write nothing")
    a = ap.parse_args()
    srcs = sorted(STOCK.glob("*.filter"))
    if not srcs:
        print(f"no stock filters in {STOCK}", file=sys.stderr)
        return 1

    # Validate the spec ONCE against every stock filter pooled together, before
    # writing anything. A dead BaseType or a renamed family key is silent in
    # game, so this is the check that keeps a no-op from shipping -- and it
    # gates all outputs, not just the one being built.
    universe = collect_universe(srcs)
    problems = verify_spec(universe)
    print(f"spec validation against {len(srcs)} stock filter(s): "
          f"{len(universe['families'])} families, {len(universe['pairs'])} tier pairs, "
          f"{len(universe['bases'])} base types")
    if problems:
        print(f"  SPEC VALIDATION FAILED ({len(problems)}) — these would be dead "
              f"rules or silent no-ops in game:")
        for p in problems:
            print(f"    ! {p}")
        print("\n  Nothing was written. Fix spec.py (upstream most likely renamed "
              "something) and re-run.")
        return 1
    print("  all spec BaseTypes, Classes and $type->/$tier-> keys present upstream")

    rc = 0
    for s in srcs:
        rc |= build(s, a.check)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
