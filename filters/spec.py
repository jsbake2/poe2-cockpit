"""The customization spec: everything that is *ours* rather than NeverSink's.

This is the PoE2 port of the `submarine-end` filter in `/home/jbaker/repos/Poe-filter`.
It is data, not code — `build_filter.py` applies it to a pristine NeverSink export.
Keeping it separate is what makes the league-start re-merge cheap: when NeverSink
ships a new release, only `stock/` changes and this file is re-applied verbatim.

Three things carry over from PoE1 unchanged, because they are the system rather
than the content:

  1. A three-step font ladder (45 / 38 / 32) instead of upstream's eight sizes.
  2. Every alert is a `CustomAlertSound`; the file's own loudness is the volume.
  3. Each league mechanic owns one palette, and its top tier inverts that palette.

What could NOT carry over is the mechanic list. PoE2 has no Beyond, Scarabs,
Fossils, Divination cards, Legion or Harvest, so those sound families are
reassigned to PoE2 mechanics that PoE1 did not have (Ritual, Trials, Runes /
Soul Cores). The reassignment is recorded in SOUND_BY_FAMILY below.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Fonts — the three-step ladder
# ---------------------------------------------------------------------------
# PoE1 shipped 15 rules at 45, 370 at 38, 144 at 32 and left 43 unstyled.
# The mechanical rule that reproduces it: a rule carrying one of the top-end
# sound families gets 45, anything else with a sound gets 38, silent rules get
# 32, and `Continue` decorators plus bare `Hide`s keep no size at all (stamping
# a size onto a decorator would paint it onto whatever rule matches next).

FONT_TOP = 45
FONT_LOUD = 38
FONT_QUIET = 32

# Sound families that promote a rule to 45.
TOP_END_SOUNDS = {
    "chase_drop.mp3", "delirium_high.mp3", "beyond_high.mp3",
    "scarab_top.mp3", "map_special.mp3", "heist_contract.mp3",
}

# ---------------------------------------------------------------------------
# Sounds
# ---------------------------------------------------------------------------
# NeverSink's PoE2 tiering is a clean s / a / b / c / d ladder across every
# currency-like family, plus `restex` catch-alls. That maps straight onto the
# PoE1 value ladder, so the generic case is driven by the stock alert id.
#
#   stock id 6 -> $tier->s   top of a family
#   stock id 1 -> $tier->a   high
#   stock id 2 -> $tier->b/c/d
#   stock id 3 -> rare gear, uniques, exotic mods, and every restex catch-all
#   stock id 4/5 -> waystones only (handled by WAYSTONE_POLICY)

SOUND_BY_ALERT_ID = {
    "6": "chase_drop.mp3",      # "stop what you're doing"
    "1": "valuable_loot.mp3",   # clearly a step up
    "2": "minor_loot.mp3",      # cheap-but-worth-it
    "3": "good_gear.mp3",       # the workhorse
}

# `restex` is NeverSink's "I have never seen this item before" rule and is the
# single most important alert during week one. It must interrupt the pattern,
# so all ten of them get the alien sting rather than the workhorse.
SOUND_RESTEX = "unknown_item.mp3"

# Per-mechanic overrides, keyed by `$type->` prefix. The tier suffix picks the
# variant. These are what give a mechanic an audio identity you can recognise
# without looking, which was the whole point of the PoE1 arrangement.
#
# Reassignments from PoE1 (mechanic does not exist in PoE2):
#   fossil_high/low  Delve fossils      -> Runes / Soul Cores / Idols (stone-on-stone
#                                          clink suits socketables)
#   scarab_*         Scarabs            -> Tablets & fragments (PoE1 already used
#                                          scarab_* for its fragment tiers)
#   beyond_high/low  Beyond currency    -> Ritual (otherworldly swirl suits altars)
#   heist_contract   Heist contracts    -> Expedition logbooks (same "a job" flavour)
#   map_special      Originator maps    -> Trials (Sanctum / Ultimatum); a trial is
#                                          a trip, so it gets the ship's bell
#   delirium_*       Delirium           -> Delirium (unchanged; PoE2 still has it)

SOUND_BY_FAMILY = {
    # family prefix          tier -> file          (None = leave silent)
    "fragments->generic": {"s": "scarab_top.mp3", "a": "scarab_high.mp3",
                           "b": "scarab_mid.mp3", "c": "scarab_low.mp3"},
    "sockets->general":   {"s": "fossil_high.mp3", "a": "fossil_high.mp3",
                           "b": "fossil_low.mp3", "c": "fossil_low.mp3",
                           "d": "fossil_low.mp3", "socketleveling1": "fossil_low.mp3"},
    "currency->emotions": {"s": "delirium_high.mp3", "a": "delirium_high.mp3",
                           "b": "delirium_low.mp3", "c": "delirium_low.mp3"},
    "currency->omen":     {"s": "beyond_high.mp3", "a": "beyond_high.mp3",
                           "b": "beyond_low.mp3", "c": "beyond_low.mp3"},
    # Trials moved off the bell so the bell can mean "a high waystone dropped"
    # and nothing else. The discovery chime suits a trial key just as well, and
    # keeps trials grouped with the other map-layer specials.
    "miscmapitemsextra":  {"*": "map_drop.mp3"},      # Sanctum / Ultimatum trials
    "maplike->special":   {"logbookshigh": "heist_contract.mp3"},
}

# Tiers whose alert is stripped entirely, keeping the rule visible but silent.
# `currency->c` is the Exalted Orb band — it drops often enough that the alert
# was pure noise, and it carries Greater Orb of Transmutation with it.
SILENCED_TIERS = {
    # Magic (blue) jewels — Emerald/Ruby/Sapphire at Normal or Magic rarity.
    # Jewels are not part of the `ut->magic` gear families, so raising the
    # unidentified-gear threshold did nothing for them and they kept chirping.
    ("jewels->generic", "anymagic"),
    # Splinters drop in a constant stream. The top two still speak; the rest
    # are background noise by the time you can hear the difference.
    ("currency->splinter", "t3"),
    ("currency->splinter", "t4"),
    ("currency->splinter", "t5"),
}

# ---------------------------------------------------------------------------
# The loudness gate — only the top of any ladder speaks
# ---------------------------------------------------------------------------
# NeverSink tiers every family s > a > b > c > d > e. Only **s and a** keep an
# alert. Everything from b down is silent, in every family, full stop.
#
# This replaces an earlier per-family approach that silenced bands one at a
# time and kept missing things — cheap tiers ended up louder than expensive
# ones, and each fix only surfaced the next offender in game. A single gate
# applied to every rule cannot drift that way: if a family gains a tier, or a
# new family appears upstream, it is silent by default and has to be added
# here deliberately to make noise.
LOUD_LETTER_TIERS = {"s", "a"}

# Ladders that do not use s/a/b/c/d. Only the genuinely top entry of each keeps
# its alert; everything else in these families is silent.
LOUD_EXPLICIT = {
    ("currency->splinter", "t1"),          # Breach / Simulacrum splinters
    ("waystones", "waystone_t16"),         # the ship's bell
    ("waystones", "waystone_t15"),
    ("waystones", "enchanted1"),           # top enchanted waystone only
    ("waystones", "corrupted8high"),
    ("maplike->special", "logbookshigh"),  # Expedition logbooks
    ("miscmapitemsextra", "trialkeyultimatumreward"),
    ("miscmapitemsextra", "relickeyssafe"),
    ("gold", "stack3"),                    # the 5000+ pile
    ("uniques", "t1"),
    ("uniques", "t2"),
    ("chancing", "chancea"),
    ("legacytemp", "any"),
}

# Our own `[[0098]]` mechanic rules use t1/t2/t3. t1 and t2 map onto s and a;
# t3 is the splinter/cheap end and goes quiet with everything else.
LOUD_MECHANIC_TIERS = {"t1", "t2"}

# `restex` is exempt. It is NeverSink's "I have never seen this item before"
# rule — the day-one net that surfaces anything untiered — and it is rare by
# construction, so it is not part of the noise problem. Silencing it would
# defeat the single most useful alert of league week one.
ALWAYS_LOUD_TIERS = {"restex"}

# Individual bases that lose their alert while keeping their stock appearance.
# Each of these lives in a tier shared with items that SHOULD still speak, so
# they cannot be silenced by tier. build_filter.py clones the styling of
# whichever stock rule currently matches each base and re-emits it without the
# sound, above the tier rules — so they look exactly as before, just quiet.
SILENCED_BASES = [
    "Banded Wombgift", "Lavish Wombgift", "Ornate Wombgift",
    "Revelatory Wombgift", "Signet Wombgift",
    "Greater Orb of Transmutation", "Greater Orb of Augmentation",
]

# Gold: PoE1 gave only the biggest pile a sound, and left the rest silent so the
# constant trickle stays quiet. PoE2's top gold tier is StackSize >= 5000.
SOUND_GOLD_TOP = ("gold->stack3", "gold_pile.mp3")

# Waystones. PoE1 silenced every plain map because they dropped constantly and
# the noise was not worth it. That held for a while here too, but T15/T16 are
# rare enough to be worth hearing, so they get the ship's bell — which is what
# `map_special.mp3` was originally for in the PoE1 filter, on Originator and
# Nightmare maps. T14 and below stay silent; they still drop constantly.
WAYSTONE_BELL = {"waystone_t16", "waystone_t15"}
# Was the ship's bell; the bell read as too heavy for something you see several
# times an hour. `map_drop.mp3` is the discovery chime and is the palette's
# purpose-built "a map thing happened" sound, so high waystones now share it
# with the other map-layer specials — one map sound, consistently.
#
# `map_special.mp3` is left in sounds/ but unreferenced. To go back to a
# dedicated high-waystone sound, drop ANY .mp3 in as `map_special.mp3` and
# point this back at it — the filename is the only contract.
SOUND_WAYSTONE_BELL = "map_drop.mp3"

WAYSTONE_SILENT = {"waystone_t14", "waystone_rares_other"}
WAYSTONE_SPECIAL = {"enchanted1", "enchanted2", "enchanted34",
                    "corrupted8high", "corrupted8"}
SOUND_WAYSTONE_SPECIAL = "map_drop.mp3"

VOLUME = 300   # every rule plays at 300; the file's own level is the control

# ---------------------------------------------------------------------------
# League-mechanic palettes
# ---------------------------------------------------------------------------
# One consistent colour per mechanic, so you can tell what a drop is from across
# the screen without reading it. Breach and Delirium are carried over from PoE1
# unchanged. The other four are new, and were picked by measuring hue occupancy
# across every SetBackgroundColor in the stock filter (weighted by rule count)
# and then scoring candidates by CIE Lab dE, exactly as the PoE1 README describes.
#
# Bands 70-119 and 160-209 were the only two fully unoccupied 50-degree regions,
# which is why Expedition and Trials sit where they do.
#
#   mechanic     text              background        hue   dE vs nearest stock
#   Breach       0 255 0           255 0 170         320   43.4   (PoE1 carry-over)
#   Delirium     255 255 255       10 22 72          228    9.1   (PoE1 carry-over, see note)
#   Ritual       255 215 215       130 10 35         347   24.7
#   Abyss        245 240 255       96 52 168         262   26.6
#   Expedition   20 30 0           150 205 60         82   54.1
#   Trials       30 22 0           212 168 40         44   20.7
#
# NOTE Delirium's navy is 9.1 dE from `6 0 60`, a dark violet used by 2 stock
# rules. That is a genuine near-collision, kept anyway because the colour is the
# PoE1 one and the collision is against a two-rule colour. Flagged rather than
# silently "fixed" — same habit as the PoE1 Legion/charts finding.
#
# NOTE Breach's green-on-pink is 2.62:1, well under the 4.5:1 bar. This is the
# documented deliberate exception from PoE1: both colours are fully saturated
# and the pairing is loud on purpose.

PALETTES = {
    "breach":     {"text": "0 255 0",       "bg": "255 0 170",   "beam": "Pink",   "icon": "Pink"},
    "delirium":   {"text": "255 255 255",   "bg": "10 22 72",    "beam": "Blue",   "icon": "Blue"},
    "ritual":     {"text": "255 215 215",   "bg": "130 10 35",   "beam": "Red",    "icon": "Red"},
    "abyss":      {"text": "245 240 255",   "bg": "96 52 168",   "beam": "Purple", "icon": "Purple"},
    "expedition": {"text": "20 30 0",       "bg": "150 205 60",  "beam": "Green",  "icon": "Green"},
    "trials":     {"text": "30 22 0",       "bg": "212 168 40",  "beam": "Yellow", "icon": "Yellow"},
}

# The top tier of each mechanic inverts its palette — the two colours swap. It
# reads as "same family, but *that one*".
INVERT_TOP_TIER = True

# ---------------------------------------------------------------------------
# Recolouring stock rules in place
# ---------------------------------------------------------------------------
# Where a family has too many base types to restate (runes alone run to
# hundreds), we recolour the stock rule rather than shadowing it with our own.
# This is what the PoE1 filter did for Legion and Harvest — colour changes only,
# sound and minimap icon inherited from the stock tier so the value hierarchy
# survives untouched.
#
# Socketables already play the delve sounds; this gives them the delve *colours*
# to match, carried over from PoE1's fossil block:
#
#   White on deep gold `190 150 30` for the high tiers. White on the bright gold
#   below would be about 1.5:1 contrast, i.e. unreadable, which is exactly why
#   PoE1 used two shades rather than one.
#   Black on bright gold `255 200 20` for everything cheaper.

DELVE_GOLD_HIGH = {"text": "255 255 255", "bg": "190 150 30"}
DELVE_GOLD_LOW  = {"text": "0 0 0",       "bg": "255 200 20"}

RECOLOR_TIERS = {
    ("sockets->general", "s"):      DELVE_GOLD_HIGH,
    ("sockets->general", "a"):      DELVE_GOLD_HIGH,
    ("sockets->general", "b"):      DELVE_GOLD_LOW,
    ("sockets->general", "c"):      DELVE_GOLD_LOW,
    ("sockets->general", "d"):      DELVE_GOLD_LOW,
    ("sockets->general", "e"):      DELVE_GOLD_LOW,
    ("sockets->general", "restex"): DELVE_GOLD_LOW,
    # The two leveling socket tiers already play the delve sound, so they get
    # the delve colours too — otherwise runes change appearance the moment you
    # leave the campaign, which is exactly the sort of inconsistency the
    # per-mechanic palette exists to prevent.
    ("sockets->general", "socketleveling1"): DELVE_GOLD_LOW,
    ("sockets->general", "socketleveling2"): DELVE_GOLD_LOW,
}

# ---------------------------------------------------------------------------
# Gear thresholds
# ---------------------------------------------------------------------------
# NeverSink gates unidentified endgame gear on `UnidentifiedItemTier`, the
# game's own 1-5 quality score for an unidentified drop. Stock 4-VERY-STRICT
# shows rare gear from tier 2 up and magic gear from tier 2 up, which is a lot
# of floor.
#
# Raising the floor is the correct lever here rather than switching to a
# stricter NeverSink preset: a preset change would also re-tier currency,
# waystones and fragments, and the only complaint was about gear. Any
# `ut->rare` / `ut->magic` rule whose threshold falls below these numbers is
# flipped to Hide; everything non-gear is untouched, so tablets, runes and
# currency keep showing exactly as they did.
MIN_UNID_TIER_RARE = 5
MIN_UNID_TIER_MAGIC = 5

# Amulets are the exception: they are worth a look further down the scale, so
# they are shown from tier 3 by an explicit rule in our own section (see
# EXTRA_RULES) which sits above these and therefore wins. Rings and belts are
# deliberately NOT included — only amulets earn the lower bar.

# ---------------------------------------------------------------------------
# Hidden outright
# ---------------------------------------------------------------------------
# Rules flipped from Show to Hide. Filters never render a hidden rule's colours
# or sound, so this removes the drop from the screen entirely.
HIDDEN_TIERS = {
    # Armourer's Scrap / Blacksmith's Whetstone / Artificer's Orb / Regal Orb.
    # Already silent; now off the screen too.
    ("currency", "d"),
    # The Heavy Belt / Utility Belt chancing rule. Chance-orb belt farming is
    # not something this build does, so these were pure screen clutter.
    ("chancing", "chancea"),
    # NeverSink's own bottom unique tier — 196 bases it considers safe to hide,
    # which is exactly the "shit tier uniques" band.
    ("uniques", "hideable"),
}

# Whole families hidden. Every Show rule in these is flipped; `Continue`
# decorators are never touched, because a decorator only paints styling onto
# whatever rule matches next and hiding one would silently strip that styling
# from rules we do still want.
HIDDEN_FAMILIES = {
    # White (Normal rarity) crafting bases at ilvl 79+. This is the rule that
    # put a plain white Vile Robe on the floor. NeverSink shows them because
    # they are craftable; we are not crafting them.
    "endgame->normalcraft->economy",
    # The Normal/Magic crafting-base catch-all behind it.
    "endgame->normalcraft->any",
    # Salvage fodder — gear shown purely because it has 1%+ or 10%+ quality and
    # can be broken down into Armourer's Scrap / Blacksmith's Whetstone. 14
    # rules, all at Quality >= 1 or >= 10, which is the junk end of the scale.
    #
    # This does NOT touch over-quality: `exotic->exceptional` still shows
    # Quality >= 21 / 24 / 27, which is the band actually worth stopping for.
    "endgame->salvagable",
    "rare->salvagable",
    # Campaign-only (AreaLevel <= 64). Worth knowing this is how you farm early
    # whetstones and scraps on a fresh league start — easy to restore if the
    # campaign feels short of crafting currency.
    "leveling->salvagable",
}

# ---------------------------------------------------------------------------
# Hand-written extra rules
# ---------------------------------------------------------------------------
# Rendered into the [[0098]] section, so they sit above every stock rule and win
# on first-match. Each entry is (label, [condition lines], style dict).
EXTRA_RULES = [
    ("rare_amulets",
     ['Rarity Rare', 'Class == "Amulets"', "UnidentifiedItemTier >= 3",
      "AreaLevel >= 65"],
     {"font": 38, "text": "255 255 119", "border": "255 255 119",
      "bg": "40 40 0", "icon": "1 Yellow Circle"}),
]

# ---------------------------------------------------------------------------
# The hand-written override section
# ---------------------------------------------------------------------------
# Sits above every FilterBlade tier rule, so these bases get their mechanic's
# palette regardless of which generic currency tier upstream filed them under.
# Filters are first-match-wins and the stock rules are all still present below,
# merely unreachable for these bases — so DELETING THIS WHOLE SECTION RESTORES
# STOCK BEHAVIOUR with no other edits.
#
# Every BaseType here is verified against the stock filter at build time. A
# misspelled BaseType is not a syntax error — the rule just never matches — so
# the build fails loudly rather than shipping a dead rule.

MECHANIC_RULES = [
    # (mechanic, tier, sound, icon_shape, icon_size, [basetypes], extra_conditions)
    ("breach", "t1", "chase_drop.mp3", "Star", 0, [
        "Breachlord Sac", "Breachlord's Amalgam", "Breachlord's Rift",
        "Xesht's Reliquary Key",
    ], []),
    ("breach", "t2", "valuable_loot.mp3", "Hexagon", 0, [
        "Breachstone", "Breach Tablet", "Essence of the Breach",
    ], []),
    ("breach", "t3", "minor_loot.mp3", "Circle", 2, [
        "Breach Splinter",
        "Chayula's Catalyst", "Esh's Catalyst", "Tul's Catalyst",
        "Uul-Netol's Catalyst", "Xoph's Catalyst", "Flesh Catalyst",
        "Refined Chayula's Catalyst", "Refined Esh's Catalyst",
        "Refined Tul's Catalyst", "Refined Uul-Netol's Catalyst",
        "Refined Xoph's Catalyst", "Refined Flesh Catalyst",
    ], []),

    ("delirium", "t1", "delirium_high.mp3", "Star", 0, [
        "Simulacrum",
    ], []),
    ("delirium", "t2", "delirium_high.mp3", "Hexagon", 0, [
        "Delirium Tablet", "Essence of Delirium",
    ], []),
    ("delirium", "t3", "delirium_low.mp3", "Circle", 2, [
        "Simulacrum Splinter",
    ], []),

    ("ritual", "t1", "beyond_high.mp3", "Star", 0, [
        "Ritualistic Reliquary Key",
    ], []),
    ("ritual", "t2", "beyond_low.mp3", "Hexagon", 0, [
        "Ritual Tablet",
    ], []),

    ("abyss", "t1", "chase_drop.mp3", "Star", 0, [
        "Essence of the Abyss",
    ], []),
    ("abyss", "t2", "minor_loot.mp3", "Hexagon", 1, [
        "Abyss Tablet",
    ], []),

    ("expedition", "t1", "heist_contract.mp3", "Kite", 0, [], [
        'Class == "Expedition Logbook"',
    ]),

    ("trials", "t1", "map_drop.mp3", "Star", 0, [
        "Inscribed Ultimatum", "Djinn Barya",
    ], []),
    ("trials", "t2", "map_drop.mp3", "Hexagon", 1, [
        "Test of Cunning Barya", "Test of Strength Barya",
        "Test of Time Barya", "Test of Will Barya",
    ], []),
]

# Tiers that invert their mechanic's palette (the "that one" tier).
TOP_TIERS = {"t1"}

# ---------------------------------------------------------------------------
# Leveling
# ---------------------------------------------------------------------------
# PoE1 kept leveling flasks and leveling decorators SILENT (they drop constantly)
# and highlighted movement-speed boots, which are the one thing genuinely worth
# stopping for during acts. PoE2's equivalents:

# Matched with startswith() against each rule's $type-> key, and verified
# against the stock filters by build_filter.verify_spec().
#
# Three entries here were dead for a long time and nothing caught it, because
# a family key that matches nothing is a silent no-op rather than an error:
#   "leveling->flasks->hybrid"   PoE2 has no hybrid flasks (life/mana only)
#   "leveling->progressivehide"  no PoE2 equivalent
#   "decorators->leveling->rare" transposed -- upstream calls the rare one
#                                "leveling->decorators->rare" while the magic
#                                one really is "decorators->leveling->magic".
#                                Upstream is inconsistent here; copy the exact
#                                spelling rather than inferring the pattern.
# Candidate not added: "leveling->charms". Charms are PoE2's constant-drop
# flask equivalent and arguably belong, but silencing them is a behaviour
# change rather than a bug fix, so it is a decision rather than a repair.
LEVELING_SILENT_FAMILIES = (
    "leveling->flasks->life",
    "leveling->flasks->mana",
    "leveling->decorators->rare",
    "decorators->leveling->magic",
)

# NOT PORTED: the PoE1 movement-speed boots highlight.
#
# PoE1 had two `leveling->rare->exotics` rules matching `HasExplicitMod
# "Cheetah's" "Gazelle's" "Stallion's"` (and a low-level Sprinter's/Runner's
# variant). There is no equivalent here, deliberately:
#
#   - NeverSink's PoE2 filter uses no movement-speed affix rule anywhere, so
#     there is no upstream spelling to copy or validate against.
#   - PoE2's syntax is `HasExplicitMod >=<count> "..."`, not PoE1's bare form,
#     so the PoE1 lines are not even syntactically portable as-is.
#   - HasExplicitMod fails SILENTLY on a wrong affix name — no syntax error,
#     the rule simply never matches — and build_filter.py cannot check it the
#     way it checks BaseType and Class.
#
# Guessing the names would ship a rule that looks right and does nothing, which
# is worse than not having it. To add it: confirm the affix spelling off a real
# PoE2 boots drop (hover it, read the mod), then add a MECHANIC_RULES-style
# entry. Everything else from PoE1's leveling section — the silencing above —
# did port.
