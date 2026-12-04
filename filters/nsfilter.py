"""Parser / serializer for NeverSink-generated PoE and PoE2 loot filters.

The file is a flat sequence of two things: rule blocks (`Show` / `Hide` /
`Minimal` plus their indented directives) and everything else (section banners,
FilterBlade waypoint comments, blank lines, commented-out rules).

Indentation is *not* meaningful to the game — the PoE1 filter in `Poe-filter/`
puts `CustomAlertSound` at column 0 — so blocks are delimited by the action
keyword alone, and any line whose first token is a known directive belongs to
the block above it.

Round-trip guarantee: `dumps(parse(text)) == text` for every stock filter we
ship. The merge script relies on that, because anything it does not explicitly
rewrite must survive byte-identical.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

ACTIONS = ("Show", "Hide", "Minimal")

# Directives that may legally follow an action keyword. Anything else at the
# start of a line ends the block.
DIRECTIVES = {
    # conditions
    "AreaLevel", "BaseArmour", "BaseDefencePercentile", "BaseEnergyShield",
    "BaseEvasion", "BaseType", "BaseWard", "Class", "Corrupted",
    "CorruptedMods", "DropLevel", "EnchantmentPassiveNode",
    "EnchantmentPassiveNum", "GemLevel", "HasEaterOfWorldsImplicit",
    "HasEnchantment", "HasExplicitMod", "HasImplicitMod", "HasInfluence",
    "HasSearingExarchImplicit", "Height", "Identified", "ItemLevel",
    "LinkedSockets", "Mirrored", "Quality", "Rarity", "Replica", "Scourged",
    "Sockets", "StackSize", "SynthesisedItem", "TransfiguredGem", "Width",
    "WaystoneTier", "MapTier", "ZanaMemory", "UberBlightedMap", "BlightedMap",
    "AlternateQuality", "AnyEnchantment", "ArchnemesisMod", "ElderItem",
    "ElderMap", "FracturedItem", "Influenced", "ShapedMap", "ShaperItem",
    "HasSocketable", "HasTrialRelic", "Sanctum", "Transfigured",
    "SocketGroup", "GemQualityType", "HasSearingExarchImplicitMod",
    "StackSizeThreshold", "ItemCategory", "Rune", "SoulCore",
    # actions
    "CustomAlertSound", "CustomAlertSoundOptional", "DisableDropSound",
    "DisableDropSoundIfAlertSound", "EnableDropSound",
    "EnableDropSoundIfAlertSound", "MinimapIcon", "PlayAlertSound",
    "PlayAlertSoundPositional", "PlayEffect", "SetBackgroundColor",
    "SetBorderColor", "SetFontSize", "SetTextColor", "Continue",
}

_TYPE_RE = re.compile(r"\$type->([A-Za-z0-9_>-]+)")
_TIER_RE = re.compile(r"\$tier->([A-Za-z0-9_>-]+)")


@dataclass
class Rule:
    """One `Show`/`Hide`/`Minimal` block."""

    action: str                       # "Show" | "Hide" | "Minimal"
    header: str                       # full header line, verbatim
    lines: list[str] = field(default_factory=list)   # directive lines, verbatim
    indent: str = "\t"                # indent observed on this block's directives

    # -- identity -----------------------------------------------------------
    @property
    def type_key(self) -> str:
        m = _TYPE_RE.search(self.header)
        return m.group(1) if m else ""

    @property
    def tier_key(self) -> str:
        m = _TIER_RE.search(self.header)
        return m.group(1) if m else ""

    @property
    def key(self) -> str:
        """`$type->x $tier->y`, FilterBlade's stable cross-release rule id."""
        return f"{self.type_key}|{self.tier_key}"

    # -- directive access ---------------------------------------------------
    def _split(self, line: str) -> tuple[str, str]:
        s = line.strip()
        head = s.split(" ", 1)[0] if s else ""
        rest = s[len(head):].strip()
        return head, rest

    def get(self, directive: str) -> str | None:
        """Argument text of the first matching directive, or None."""
        for ln in self.lines:
            head, rest = self._split(ln)
            if head == directive:
                return rest
        return None

    def has(self, directive: str) -> bool:
        return self.get(directive) is not None

    def set(self, directive: str, args: str) -> None:
        """Replace the directive's args in place, or append if absent."""
        for i, ln in enumerate(self.lines):
            head, _ = self._split(ln)
            if head == directive:
                self.lines[i] = f"{self.indent}{directive} {args}".rstrip()
                return
        self.lines.append(f"{self.indent}{directive} {args}".rstrip())

    def remove(self, directive: str) -> int:
        before = len(self.lines)
        self.lines = [ln for ln in self.lines if self._split(ln)[0] != directive]
        return before - len(self.lines)

    def rename(self, old: str, new: str, args: str) -> bool:
        """Swap one directive for another, preserving position."""
        for i, ln in enumerate(self.lines):
            head, _ = self._split(ln)
            if head == old:
                self.lines[i] = f"{self.indent}{new} {args}".rstrip()
                return True
        return False

    # -- convenience --------------------------------------------------------
    @property
    def font_size(self) -> int | None:
        v = self.get("SetFontSize")
        try:
            return int(v) if v else None
        except ValueError:
            return None

    @property
    def has_sound(self) -> bool:
        return (self.has("PlayAlertSound") or self.has("PlayAlertSoundPositional")
                or self.has("CustomAlertSound") or self.has("CustomAlertSoundOptional"))

    @property
    def is_decorator(self) -> bool:
        """A `Continue` rule paints styling onto whatever matches next; it must
        never be given a font size of its own."""
        return self.has("Continue")

    @property
    def is_bare(self) -> bool:
        """A rule with no styling directives at all (e.g. a plain `Hide`)."""
        return not any(
            self._split(ln)[0].startswith(("Set", "Play", "Custom", "Minimap"))
            for ln in self.lines
        )

    def text(self) -> str:
        return "\n".join([self.header] + self.lines)


@dataclass
class Chunk:
    """A verbatim run of non-rule lines (banners, comments, blanks)."""

    lines: list[str] = field(default_factory=list)

    def text(self) -> str:
        return "\n".join(self.lines)


def parse(text: str) -> list:
    """Return an ordered list of Chunk and Rule objects."""
    # Normalise for processing; line endings are restored by dumps().
    raw = text.replace("\r\n", "\n").split("\n")
    out: list = []
    buf: list[str] = []
    cur: Rule | None = None

    def flush_buf():
        nonlocal buf
        if buf:
            out.append(Chunk(buf))
            buf = []

    for line in raw:
        stripped = line.strip()
        first = stripped.split(" ", 1)[0] if stripped else ""

        # A new rule block starts on a bare action keyword at column 0.
        if line[:1] not in (" ", "\t") and first in ACTIONS and not stripped.startswith("#"):
            flush_buf()
            cur = Rule(action=first, header=line)
            out.append(cur)
            continue

        # Continuation of the current block. Any indented non-comment line
        # belongs to the rule above it — NeverSink indents every directive, and
        # keying off a known-keyword list instead would silently split a block
        # the moment upstream introduces a new condition (WaystoneTier and
        # UnidentifiedItemTier both arrived that way). Unindented lines are
        # still accepted when the keyword is known, because the PoE1 filter
        # writes `CustomAlertSound` at column 0.
        if cur is not None and stripped and not stripped.startswith("#"):
            indented = line[:1] in (" ", "\t")
            if indented or first in DIRECTIVES:
                if indented:
                    cur.indent = line[: len(line) - len(line.lstrip())]
                cur.lines.append(line)
                continue

        # Anything else closes the block and goes back to verbatim mode.
        cur = None
        buf.append(line)

    flush_buf()
    return out


def dumps(items: list, crlf: bool = False) -> str:
    text = "\n".join(i.text() for i in items)
    return text.replace("\n", "\r\n") if crlf else text


def rules(items: list) -> list[Rule]:
    return [i for i in items if isinstance(i, Rule)]


def load(path) -> tuple[list, bool]:
    """Parse a filter file. Returns (items, was_crlf)."""
    data = open(path, "rb").read()
    crlf = b"\r\n" in data
    return parse(data.decode("utf-8")), crlf
