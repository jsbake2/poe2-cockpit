# PoE2 filter — the `submarine-end` port

The customization system from [`/home/jbaker/repos/Poe-filter`](../../Poe-filter) (PoE 1),
ported to Path of Exile 2 and rebuilt as a **spec plus a script** rather than a hand-edited
filter. That is the only structural change, and it is the important one: when NeverSink ships
the league-start release, you drop the new export into `stock/` and re-run one command.

```
filters/
  nsfilter.py     parser / serializer for NeverSink filters (round-trips byte-perfect)
  spec.py         everything that is OURS — fonts, sounds, palettes, mechanic rules
  build_filter.py applies spec.py to stock/, writes out/, prints the audit
  stock/          pristine NeverSink exports (never edited)
  out/            the built filters
  sounds/         the 19 .mp3 files, copied from the PoE1 repo
```

## Build

```sh
cd filters
python3 build_filter.py            # build everything in stock/
python3 build_filter.py --check    # audit only, write nothing
```

Current output, from NeverSink **0.10.3** (2026-06-25), style DEFAULT:

| Filter | Rules | With sound | Fonts (Show) |
|---|---:|---:|---|
| `submarine-poe2-0.10.3-2-SEMI-STRICT.filter` | 465 | 50 | 45×18 · 38×33 · 32×222 · none×89 · 42×2 |
| `submarine-poe2-0.10.3-4-VERY-STRICT.filter` | 401 | 50 | 45×18 · 38×33 · 32×190 · none×65 · 42×2 |

The two `42` rules are the explicit silences, which clone upstream's size on purpose
(see the font ladder section) — everything else is on the three-step ladder.

Both validate at **0 errors, 0 warnings** under `lib/filter_validate.py`.

> **Sound coverage is a live open question.** Upstream gives 204 rules an alert
> (SEMI-STRICT); we keep 50 and silence 169. That is the `_is_loud()` gate in
> `build_filter.py` doing what its docstring says — default to silence so a new
> upstream tier arrives quiet — but it runs *before* the `SOUND_BY_ALERT_ID`
> fallback, so stock alert ids 2 and 3 never reach their mapping. The practical
> effect is that `good_gear.mp3` (alert id 3: rare gear, uniques, exotic bases —
> 71 rules) **never plays**, along with `map_special`, `delirium_low`,
> `fossil_low`, `scarab_low` and `scarab_mid`: 6 of the 19 .mp3 files are dead.
> Alert ids 4 and 5 have no entry in `SOUND_BY_ALERT_ID` at all.
>
> Decide which you want before league start: keep the quiet filter and delete the
> unused .mp3s, or let ids 2/3 through the gate and get roughly 190 sounded rules.
> An earlier revision of this file documented the loud version as if it shipped;
> it never did.

## Deploy

The cockpit does **not** run on the gaming machine — it runs on `10.0.0.16` (JASON-SERVER)
under `poe2-tracker.service`, and a `poe2-filter-sync` user timer on the gaming box rsyncs
the results into the Proton prefix every 10 minutes. So building locally is only half the
job; `deploy.sh` is the other half.

```sh
./deploy.sh                 # 4-VERY-STRICT pair
./deploy.sh 2-SEMI-STRICT   # a different strictness
```

It pushes three things that must move together:

| Local | Server | Role |
|---|---|---|
| `out/submarine-poe2-*.filter` | `filters/base.filter` | the customized filter the profit pipeline builds on |
| `stock/NeverSink-*.filter` | `FilterBlade.filter` | the **pristine A/B reference** |
| `sounds/` | `sounds/` | the 19 .mp3 files |

The reference copy is the point of the pairing: select it in game to see what stock NeverSink
would have shown. It is deliberately the **same version and same strictness** as the custom
one, so the only variable you are observing is our customization — a mismatched strictness
would make the comparison meaningless. `deploy.sh` refuses to ship a pair whose `# VERSION:`
headers disagree, because these two drifted badly once already: the reference sat at 0.9.1a
from April while the custom filter moved on, and nobody noticed because nothing checked.

Note that `# VERSION: 0.10.3` is **NeverSink's** filter version, not the game's. Their PoE2
filter versions independently of PoE2 itself (the game is on 0.5.x); their PoE1 filter is on
8.20.x. Three unrelated numbering schemes — don't expect the filter release that follows game
patch 0.5.5 to be called anything like 0.5.5.

After deploying, hit "Build profit filter" in the cockpit (or run the sync unit directly with
`systemctl --user start poe2-filter-sync.service`).

## Install

The filter and **all 19 `.mp3` files** must sit in the same directory — PoE looks for custom
sounds next to the filter:

```
/mnt/games3/SteamLibrary/steamapps/compatdata/2694490/pfx/drive_c/users/
  steamuser/Documents/My Games/Path of Exile 2/
```

The sounds are already deployed there. The filter itself arrives via the cockpit's profit
pipeline: `profit_filter_source` is `filters/base.filter` and `profit_filter_dest` is
`FilterBlade_profit.filter` — the name the game already has selected, so the in-game dropdown
choice keeps working. Hit rebuild in the cockpit, then **Options → UI → reselect the filter**.

**Neither path contains a version number, deliberately.** `filters/base.filter` is a mirror of
the `PRIMARY_STRICTNESS` build, rewritten by `build_filter.py` on every run, and it is the
path both this machine and the server name. A version-pinned source works fine until the
morning upstream ships a new release, then silently points at a file that no longer exists —
which is the worst possible time to find out. Nothing outside `stock/` and `out/` should ever
carry a release number in its filename.

Layer order in the shipped file is: cockpit profit block → our `[[0098]]` palette section →
stock NeverSink. Filters are first-match-wins, so that is precedence order too.

## What carried over, and what could not

Three things came across unchanged, because they are the *system* rather than the content:

1. **A three-step font ladder** instead of upstream's eight sizes.
2. **Every alert is a `CustomAlertSound`** — PoE2 supports it, confirmed against NeverSink's
   own CUSTOMSOUNDS style. No stock `PlayAlertSound` calls remain.
3. **One palette per league mechanic, with the top tier inverting it.**

The mechanic *list* could not carry over. PoE2 has no Beyond, Scarabs, Fossils, Divination
cards, Legion or Harvest, so six sound families were reassigned rather than dropped:

| PoE1 sound | Was | Now |
|---|---|---|
| `fossil_high` / `fossil_low` | Delve fossils & resonators | Runes / Soul Cores / Idols — stone-on-stone suits socketables |
| `scarab_top/high/mid/low` | Scarabs | Tablets & fragments (PoE1 already used scarab_* for its fragment tiers) |
| `beyond_high` / `beyond_low` | Beyond currency | Ritual — the otherworldly swirl suits altars |
| `heist_contract` | Heist contracts | Expedition logbooks — same "a job" flavour |
| `map_special` | Originator / Nightmare maps | Trials (Sanctum / Ultimatum). A trial is a trip, so it keeps the ship's bell |
| `delirium_high` / `delirium_low` | Delirium | Delirium — unchanged, PoE2 still has it |

All 19 files are in use. Nothing went spare.

### Sound map — as actually built, 50 rules

Measured from `out/`, identical in both strictness levels. The right-hand column is
what the sound map *would* be if the loudness gate let stock alert ids 2 and 3
through; see the open question near the top of this file.

| File | Rules now | Would be | What drops |
|---|---:|---:|---|
| `unknown_item.mp3` | 10 | 10 | **All ten `restex` catch-alls** |
| `valuable_loot.mp3` | 9 | 22 | `$tier->a` across every family |
| `map_drop.mp3` | 8 | 8 | Enchanted and corrupted waystones |
| `chase_drop.mp3` | 7 | 16 | `$tier->s` — the stop-what-you're-doing tier |
| `delirium_high` / `_low` | 4 / 0 | 4 / 3 | Simulacrum, Delirium tablets, Distilled emotions |
| `beyond_high` / `_low` | 3 / 1 | 3 / 3 | Ritual keys, Ritual tablets, Omens |
| `fossil_high` / `_low` | 2 / 0 | 2 / 4 | Runes, Soul Cores, Idols |
| `heist_contract.mp3` | 2 | 2 | Expedition logbooks |
| `scarab_top` / `high` | 1 / 1 | 1 / 1 | Fragment tiers s / a |
| `scarab_mid` / `low` | 0 / 0 | 1 / 1 | Fragment tiers b / c |
| `minor_loot.mp3` | 1 | 61 | Mid-value clutter: `$tier->b/c/d` currency, splinters, catalysts |
| `gold_pile.mp3` | 1 | 1 | Gold, StackSize ≥ 5000 |
| `good_gear.mp3` | **0** | 71 | The workhorse — rare gear, uniques, exotic mods, exotic bases |
| `map_special.mp3` | **0** | 10 | Sanctum & Ultimatum trial keys |

Six files are currently dead: `good_gear`, `map_special`, `delirium_low`, `fossil_low`,
`scarab_mid`, `scarab_low`.

`restex` is NeverSink's "I have never seen this item before" rule and is the most important
alert in the file during week one. All ten get the alien sting so they interrupt the pattern.

**Plain waystones (T14/T15/T16) are silent**, carried over verbatim from the PoE1 decision —
they drop constantly and the noise was not worth it. They keep their minimap icons. Only
enchanted and corrupted waystones speak.

**Gold** follows PoE1 too: only the ≥ 5000 pile gets a sound.

### Font ladder

`SetFontSize` is capped at 45 by the game. Three sizes:

- **45** — carries a top-end sound family (`chase_drop`, `delirium_high`, `beyond_high`,
  `scarab_top`, `map_special`, `heist_contract`).
- **38** — anything else with an alert, i.e. "worth looking at".
- **32** — everything silent.
- **no size** — `Continue` decorators and bare `Hide`s. A decorator paints its styling onto
  whatever rule matches next, so stamping a size on one would leak that size downstream.

`Hide` rules keep upstream's size, because a hidden rule's font size is never rendered.

## League mechanic palettes — the `[[0098]]` section

Deleting the whole section restores stock behaviour with no other edits: the stock rules are
all still present below, merely unreachable for these bases.

| Mechanic | Text | Background | Hue | ΔE vs nearest stock |
|---|---|---|---:|---:|
| Breach | `0 255 0` | `255 0 170` | 320 | 43.4 |
| Delirium | `255 255 255` | `10 22 72` | 228 | 9.1 |
| Ritual | `255 215 215` | `130 10 35` | 347 | 24.7 |
| Abyss | `245 240 255` | `96 52 168` | 262 | 26.6 |
| Expedition | `20 30 0` | `150 205 60` | 82 | 54.1 |
| Trials | `30 22 0` | `212 168 40` | 44 | 20.7 |

Breach and Delirium keep their PoE1 colours exactly. The other four are new and were picked
by measurement, not by eye — parse every `SetBackgroundColor`, weight by rule count, bucket
into 10° hue bands to find unoccupied regions, then score candidates by CIE Lab ΔE. Bands
**70–119** and **160–209** were the only two fully unoccupied 50° regions, which is why
Expedition and Trials sit where they do.

A pure ΔE optimizer was tried first and rejected: unconstrained, it put "Abyss" at
yellow-green because that maximised separation. Thematic hue windows were imposed and the
optimizer run inside each — measurement picks *within* a sensible region, it does not
override the theme. This is the same conclusion the PoE1 README reached about Divination.

### Two deliberate contrast exceptions

The build audits every `Show` rule's text-on-background pair with the WCAG formula. 58 rules
in 4-VERY-STRICT land under 4.5:1. **Only three are ours:**

- **Breach at 2.62:1.** The documented deliberate exception carried over from PoE1 — both
  colours are fully saturated and the pairing is loud on purpose.
- The other 55 are stock NeverSink styling, left alone on the same grounds PoE1 left its
  twenty alone. The largest group is the ten `restex` rules at 2.50:1 cyan-on-magenta, which
  is exactly the loud styling that makes them impossible to miss.

**Delirium's navy is 9.1 ΔE from `6 0 60`**, a dark violet used by two stock rules. That is a
genuine near-collision. It is kept because the colour is the PoE1 one and the collision is
against a two-rule colour — flagged here rather than silently "fixed", the same way the PoE1
README surfaced the pre-existing Legion/charts collision.

## Re-syncing at league start

PoE2 is **much easier than PoE1 here**, and RESYNC.md's hardest problem does not apply. The
PoE2 GitHub repo ships all seven strictness levels × seven styles, so a pristine baseline of
any combination is one download — there is no "export two files from FilterBlade and don't
forget the pristine one" step, and no colour-attribution guesswork.

**This is NOT a no-op for 1.0.** An earlier revision of this file said the upcoming patch was
features-only with no new items, so re-syncing would come back identical. That was written
about a different patch. 1.0 ships new classes and new items, which means new base types the
spec has never seen and an economy that re-tiers — expect `verify_spec` to fail at least once
and budget time for it *before* you want to play.

```sh
# 1. see what upstream has (ordered by date, not version number)
python3 ../update_filter_data.py

# 2. fetch the newest release, or name a tag
python3 ../update_filter_data.py --latest
python3 ../update_filter_data.py 0.10.4a -s 2-SEMI-STRICT 4-VERY-STRICT

# 3. rebuild and read the audit
python3 build_filter.py
```

`update_filter_data.py` validates each download (`# VERSION:` header present, ≥50 rules)
before it replaces anything, writes atomically, and tells you which superseded exports are
still sitting in `stock/` — `build_filter.py` globs the whole directory, so leaving two
releases in there builds both and makes `base.filter` ambiguous.

**NeverSink's version numbers are not chronological, so never sort by them.** `0.52.0` is from
**January 2025**; `0.10.4a` is from **October 2026**. They renumbered downward at some point.
`update_filter_data.py` orders releases by commit date for exactly this reason.

**Read the report, not just the exit code.** Two failure modes matter more than the merge:

- **Spec validation failures.** Every `BaseType`, `Class` **and `$type->`/`$tier->` family
  key** in `spec.py` is checked against all stock filters pooled together, and the build
  *refuses to write anything* if one is missing. Family keys went unchecked for a long time
  and three `LEVELING_SILENT_FAMILIES` entries had quietly stopped matching — a renamed family
  turns its whole table into a no-op with no error anywhere, which is worse than a dead
  BaseType because nothing even looks wrong. This is the check
  that catches upstream renames — a misspelled `BaseType` is not a syntax error in game, the
  rule just never matches. It has already caught one real bug (`Expedition Logbooks` vs the
  actual singular `Expedition Logbook`).
- **New upstream families with no spec coverage.** A brand-new league mechanic will land in
  the generic `SOUND_BY_ALERT_ID` ladder and get no palette. That is safe but bland — check
  the family inventory and add a `MECHANIC_RULES` entry if it deserves an identity.

Then `./deploy.sh` and rebuild in the cockpit. **No path or config needs editing** — both
machines point at `filters/base.filter`, which `build_filter.py` rewrites in place.

## Known gaps

- **The leveling movement-speed boots rule did not port.** PoE1 highlighted boots with
  `Cheetah's` / `Gazelle's` / `Stallion's`. NeverSink's PoE2 filter has no movement-speed
  affix rule anywhere, so there is no upstream spelling to copy or validate against, and PoE2
  uses `HasExplicitMod >=<count> "..."` rather than PoE1's bare form. Since `HasExplicitMod`
  fails *silently* on a wrong name and the build cannot check it the way it checks `BaseType`,
  guessing would ship a rule that looks right and does nothing. See the note in `spec.py` for
  how to add it once the affix name is confirmed off a real drop. The rest of PoE1's leveling
  section — the silencing — did port.
- **Abyss coverage is thin.** PoE2 0.10.3 has only `Abyss Tablet` and `Essence of the Abyss`
  as Abyss-flavoured drops. If a future league expands Abyss, that section needs filling out.
- The parser keys rule continuation off indentation, which is correct for NeverSink output but
  would mis-parse a hand-written filter that puts directives at column 0 with unknown keywords.
