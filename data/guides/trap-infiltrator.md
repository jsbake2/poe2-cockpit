---
title: "PoE2 1.0 Trap Infiltrator — Level 1 to Endgame"
game: Path of Exile 2
patch: "1.0.0 (Conquerors of Wraeclast)"
class: Shadow
ascendancy: Infiltrator
archetype: Traps / Impale / Freeze
updated: 2026-12-14
status: "Day-4 league build — community tech still moving, but every node, gem and base below is checked against 1.0 game data"
tags: [poe2, shadow, infiltrator, traps, league-starter, impale, freeze]
cockpit_build: "Shadow — Trap Infiltrator (5 level bands, imported from trap-infiltrator.json)"
---

# PoE2 1.0 Trap Infiltrator — Level 1 to Endgame

> **Status:** PoE2 1.0 launched Dec 11, 2026. Compiled from 6 written guides plus day-1–3 video, then **checked line by line against the 1.0 passive tree, gem table and base-item data** that Path of Building generates from the game's own files. Anything marked *(verified)* comes from that data. Anything marked *(community)* is a claim from a guide or stream that the data cannot confirm. Anything marked *(test)* is something the data suggests and nobody has written up yet.

## Endgame revised from the ladder (2026-12-14)

The 52+ build below is what the poe.ninja ladder runs, not what any guide says: usage tables for 5,983 Cluster Trap Infiltrators and the decoded characters of 21 level 93–96 trappers. Full numbers are in `trap-infiltrator-ladder-research.md`. Where a guide and the ladder disagree, the ladder wins.

- The freeze loop (Freezing → Concussive → Electrocution Trap) is a **levelling** engine. At endgame it is on 21% / 15% / 4% of trappers.
- Endgame is **physical, non-crit**: Shrapnel + Cluster Trap stack Impales, Dart Traps extract them.
- Eight notables this guide used to recommend are taken by almost nobody and are gone: Thin Ice, Heavy Frost, Overexposure, Stripped Defences, Stormbreaker, Vile Wounds, Distracted Target, Careful Planning.
- Spike Trap is a levelling base. No top trapper uses it at endgame.

## What checking against 1.0 data changed

Six things in the day-3 compilation were wrong or incomplete. They are fixed below, and listed here because they change what you press and buy.

| Was | Actually | Why it matters |
|---|---|---|
| Passive **Weak Points** (levels 6–14) | No such node in the 1.0 tree *(verified)* | Nearest names are "Breaking Point" / "Passive Points". The slot is better spent reaching Concussive Attack early. |
| **Cold Penetration** support on Freezing Trap and Herald of Ice | Not a 1.0 gem *(verified)*. The gem is **Elemental Penetration** | A support that does not exist is a dead link in the plan. |
| **Blind I** support on Shrapnel Trap | The gem is **Blindside**, and it *"cannot itself inflict Blind"* *(verified)* | It gives crit-vs-blinded, and 1.0 cut generic crit. On a non-crit trap build it is close to a wasted socket — see §7. |
| **The Grand Heist** grants "Maligaro's Perfection + a hazard-triggering totem" | It is a **3-way choice** *(verified)*: Maligaro's Perfection (item), Izaro's Prototype (totem skill), or Cadigan's Masterwork | You get exactly one. Picking is a real decision, not a bundle. |
| **Specialty Sapper** = "traps consume Freeze an extra time" | Freeze **and Electrocute**, plus 10% Surpassing chance to Rearm *(verified)* | The rearm chance is why the ladder still takes it (19 of 21); the electrocute half goes unused at endgame. |
| "Any trap base works; pick on damage rolls" | Trap implicits differ enormously *(verified)* — one of them literally adds an Impale per hit | See the base table in §6. This is the biggest single upgrade in the guide. |

The written tree also **underspends by about 30 points at level 100** (93 of ~123). §5 spends them.

---

## TL;DR

- **Class:** Shadow → **Infiltrator**
- **Weapon set 1:** Trap (two-hand). *Every* trap base grants Shrapnel Trap as an implicit *(verified)*, so the skill is free from level 1.
- **Weapon set 2:** daggers — they hold **Shroud** and the Intelligence for Despair.
- **Campaign engine (1–51):** Shrapnel Trap (Impale) → Freezing Trap (freeze + extract Impales) → Concussive Trap (consumes Freeze, bursts) → Shroud (resets a trap cooldown).
- **Endgame engine (52+):** Shrapnel Trap + Cluster Trap (stack Impales) → Dart Traps (auto-extract on every detonation). Null Trap clears packs. Physical, no crit.
- **Scale:** % phys and flat phys on the trap, +trap skill levels, flat damage on gloves/rings, cooldown recovery, freeze buildup, max Impales.
- **Defence:** Evasion/ES, life, capped res, with Blind + Freeze + Stealth as layers.
- **In the cockpit:** build *Shadow — Trap Infiltrator*, five level bands, exports as one `.build` for the in-game planner. See §12.

---

## 1. How the Build Works

### Core loop
1. **Impale** — Shrapnel Trap (free from the weapon) or Cluster Trap (52+) stacks Impales.
2. **Freeze & extract** — Freezing Trap hits several times, extracts Impales per hit and freezes. Extracted Impales explode as area damage.
3. **Payoff** — Concussive Trap only pays off on *frozen* targets and consumes Freeze for a large hit (triggers Icy Blast).
4. **Reset** — Shroud (dagger skill) restores a cooldown use on each trap and resets on kill. Enter Stealth, place traps, break Stealth, everything fires.

### Trap rules
- Default trap limit is **5** across all trap skills; +1 from Clever Construction *(verified)* and +1 from a Refined/Masterwork base *(verified)*.
- Traps placed during Stealth stay inactive until Stealth breaks — pre-load before engaging.
- Impales can be consumed by any hit *except* the skill that applied them.
- **Impale support** makes a skill Impale on hit but *"unable to extract Impales"* *(verified)* — so it belongs on an applicator (Cluster/Shrapnel), never on Freezing Trap or Dart Traps.

### Damage multipliers worth knowing
- **Specialty Sapper** *(verified)*: Freeze **and** Electrocute from your Hazards can each be consumed one extra time, and Hazards gain 10% Surpassing chance to Rearm. Three to four Concussive Traps per freeze window *(community)*.
- **Ambush / Darkness** *(community)*: Conceal on Shroud grants Darkness on entering Stealth; Detonate counts as an Ambush and gains roughly 2% more damage per Darkness.
- **Electrocution Trap** roughly doubles the Impale payoff by electrifying an existing stack *(community)*; Specialty Sapper is the node that makes the electrocute half of it repeatable *(verified)*.
- **Heralds** proc off trap hits as your own damage, so Herald of Ice clear works *(community)*.
- **Max Impales** is a direct multiplier on the whole chain and the tree sells it cheaply: Vivisection **+5** and Shuriken **+2** *(verified)*. The day-3 guide takes neither.

---

## 2. Ascendancy (Infiltrator)

The full node list, straight from the tree *(verified)*. The written guides cover four of these eight.

| Node | Effect |
|---|---|
| **Expert Planning** | Non-instant skills with cooldowns have **+1 cooldown use**; 30% increased cooldown recovery rate |
| **Target: The Lord's Labyrinth** | Trigger **Dart Traps** when one of your hazards detonates; grants the Dart skill |
| **Target: Maligaro's Workshop** | Impales inflicted are **Spectral**; chaos area damage when extracting Impales inflicts Neurotoxin |
| **Target: Cadigan's Forge** | +1 max Runic Ward per 5 Armour/Evasion on body armour, +2 per 5 Energy Shield |
| **The Grand Heist** | **Choose one:** Maligaro's Perfection (grants the item) · Izaro's Prototype (grants the totem skill) · Cadigan's Masterwork |
| **Stolen Sight** | Blinded enemies have 30% reduced crit chance; you have Stolen Sight while a blinded enemy is in your Presence |
| **Perfect Crime** | 20% of damage from hits is taken from your nearest Shade's life first; grants Scapegoat |
| **Leave No Trace** | Non-persistent area **fire** skills become Detonators; skills detonated by Detonators deal **20% more damage** |

Small nodes in the tree: Impale Effect ×2 (15% magnitude each), Hazard Damage ×2 (20% each), Blind Effect, Cooldown Recovery Rate, Detonator Area, Runic Ward ×2, Shade Life *(verified)*.

### Pick order

| Order | Trial | Node | Why |
|---|---|---|---|
| 1 | Act 2 (~lvl 20) | **Expert Planning** | +1 cooldown use on everything and 30% recovery. This is the answer to running dry on traps, which is the build's one real campaign problem. |
| 2 | Act 3 | **Target: The Lord's Labyrinth** | Dart Traps clean up leftover Impales automatically; pairs with Living Lightning II, Chain II, Fork. |
| 3 | Endgame | **The Grand Heist** | Maligaro's Perfection is the consensus pick *(community)*; Izaro's Prototype is the totem if you want a second hazard source. |
| 4 | Endgame | **Target: Maligaro's Workshop** | Spectral Impales + Neurotoxin on extraction. Some guides take this third *(community)*. |

**Flex:** Stolen Sight if you lean on Blind defensively. **Leave No Trace** is the sleeper — 20% more damage on anything a Detonator sets off, which is the entire Stealth-and-Detonate pattern, but it wants a fire area skill in the kit to turn into a Detonator *(test)*.

**Alternative class:** xTheFarmerx runs the same trap kit on Acolyte of Chayula (Monk) for extra chaos damage via residue *(community)*. Not covered here.

---

## 3. Levelling (Acts 1–4, Levels 1–51)

### Act milestones (target)
Act 1 → 14 · Act 2 → 28 · Act 3 → 42 · Act 4+ → 50 · Maps → 65 · End maps → 85

### Gem unlock timeline

| Level / point | Gain | Notes |
|---|---|---|
| 1 | Shroud (beach), **Shrapnel Trap** (implicit on the trap), Viper Strike (town) | Viper Strike is filler. Shrapnel works without Impales early. |
| 1–5 | Freezing Trap (Devourer gem), Ethereal Knives (Clearfell), Frost Bomb | Ethereal Knives from Stealth adds early Impales. |
| ~5 | **Clay Trap** from Red Vale racks (lvl 5 base, 8–14 phys) — Transmute + Augment it | |
| 6 | **Concussive Trap** (Rust King) | Full rotation online. Act 1 before this is the roughest stretch. |
| Act 1 | **Herald of Ice** (King in the Mists, +30 Spirit) | Start scaling its AoE around 10. |
| 11 | **Clamping Trap** (11–20 phys, implicit *Physical Damage is Pinning*) | The pin matters later: Excruciation gives 30% more damage and +50% Impale magnitude against pinned targets *(verified)*. |
| 14 | Thunderstorm (early Drench) | Needs the attribute roll; drop it otherwise. |
| 16 | **Urn Trap** (13–20 phys, grants Release Toxins): Alch + 2 Exalt/Regal + 2 Artificer's → 6 mods, 2 sockets | Iron Runes. Aim 65%+ increased phys plus high flat phys. |
| 20 | **Ascend: Expert Planning** | |
| 22 | **Freezing Mark** replaces Thunderstorm | |
| Act 2 | Elemental Weakness, Fire Trap (+ Wildfire) | Drop Ethereal Knives. |
| 21 / 26 | Brazier Trap (ignite spread) / Bladed Trap (18–33 phys, no implicit) | Bladed is the raw-damage option. |
| 31 (Act 3) | **Detonate**, **Conceal** on Shroud, **Deep Freeze**, Scrap Collector | Ascend: Lord's Labyrinth → Dart Traps. Drop Viper Strike once Detonate is in. |
| Act 3 | Ignagduk → +30 Spirit → Overwhelming Presence | Lets you drop Frost Bomb / Elemental Weakness if the bar is crowded. |
| **33** | **Spike Trap** — *"Impaling Hits with this Weapon Impale +1 time"* *(verified)* | **The campaign's best base for this build.** Hold it until 45+ unless you see a big phys roll. |
| 38 / 45 | Conduit Trap (grants Conduit) / Snare Trap (snares on hit) | |
| 48 | **Lead Trap** — *"Traps have 100% Surpassing Chance to Rearm"*, 40–61 phys *(verified)* | Slowest attack rate (1.5) but every trap rearms. Strong with Rearm I. |
| 52 | **Cluster Trap**, Cold Attunement on Concussive, **Null Trap** replaces Fire Trap | Endgame setup (§4). |

### Levelling gem links (priority order; 1.0 names)

| Skill | Supports |
|---|---|
| **Freezing Trap** | Ice Bite I → Elemental Armament I → Magnified Area I → Freeze → **Elemental Penetration** → Embitter (Deep Freeze optional) |
| **Concussive Trap** | Concentrated Area → Elemental Armament I → Cold Attunement → Elemental Focus → Frozen Spite |
| **Shrapnel Trap** | Brutality I → Rapid Attacks I → *(see §7 before adding a blind support)* |
| **Shroud** | Conceal → Second Wind I → Rapid Attacks I |
| **Viper Strike** (filler) | Corrosion, Escalating Poison |
| **Frost Bomb** (bosses) | Rapid Casting I → Potent Exposure |
| **Herald of Ice** | Magnified Area I → Cold Attunement → **Elemental Penetration** |
| **Freezing Mark** | Mark of Siphoning, Mark for Death, Prolonged Duration I |
| **Elemental Weakness** | Focused Curse |

> **Rule #1:** Ice Bite I on Freezing Trap first. The early build depends on landing the freeze.
>
> **Button overload?** Priority: Freezing Mark > Whispers > Elemental Weakness > Frost Bomb.

### Levelling rotations

**Clear (6–30):** Shroud into the pack → Freezing Trap → Concussive Trap → chain packs off the Shroud reset. Fire Trap for big packs.

**Boss (31+):**
1. From Stealth, pre-place 3–4 **Shrapnel Traps** where the boss will stand.
2. **Frost Bomb** (exposure) → **Freezing Mark** → **Elemental Weakness**.
3. Wait ~2s for the opening damage reduction to drop — *don't open with Freezing Trap*.
4. **2× Freezing Trap** to freeze.
5. **Shroud** (resets cooldowns, stacks Darkness).
6. **3–4× Concussive Trap** on the frozen boss.
7. **Detonate** (Ambush bonus).
8. Repeat; **Contingency Plan** only if you run dry.

---

## 4. Endgame Setup (52+)

Usage figures are the share of 5,983 Cluster Trap Infiltrators on poe.ninja, 2026-12-14.

### Skill bar

| Skill | Used by | Role | Supports |
|---|---|---|---|
| **Cluster Trap** | 100% | Impale stacker, boss damage | Brutality II, Concentrated Area, Rearm II, Heft, then Close Combat II |
| **Shrapnel Trap** | 98% | Impale stacker, clear | Brutality II, Heft, Rearm II, Magnified Area II (Multitrap as a fifth) |
| **Dart Traps** (ascendancy) | 96% | Fires on every trap detonation; poisons and extracts Impales | Living Lightning II, Ricochet II, Excision, Chain III |
| **Null Trap** | 69% | Pack clear (chaos) | Chaos Attunement, Brutality II, Rearm II, Magnified Area II |
| **Shroud** (dagger set) | 93% | Stealth, mobility, a trap cooldown back | Conceal, Rapid Attacks II, Cooldown Recovery II |
| **Contingency Plan** | 77% | Boss buff | Prolonged Duration II, Cooldown Recovery II |
| **Despair** | 72% | Curse | Heightened Curse, Efficiency II, Prolonged Duration II |

Brutality II and Heft need 100 Strength; Concentrated Area, Chaos Attunement and Living Lightning II need 100 Intelligence.

**Living Lightning II does nothing unless you deal lightning damage.** Put flat lightning on one ring or the gloves.

### Spirit
- **Scrap Collector** (84%), **Ghost Dance** (82%), **Wind Dancer** (72%)
- **Cadigan's Masterwork** — the Grand Heist reward most trappers take

### How it plays
- **Packs:** Shrapnel Trap or Null Trap. Dart Traps fire on their own.
- **Rares and bosses:** Despair and Contingency Plan down, then Shrapnel Trap and Cluster Trap on cooldown. Each detonation triggers Dart Traps, which extract the Impales the last throw left.
- A hit that applies Impale cannot extract it, so Cluster and Shrapnel never cash in their own stacks — Dart Traps do.

### What the pack does not run
Freezing Trap 21%, Detonate 18%, Concussive Trap 15%, Electrocution Trap 4%, the Impale support gem 2% of Cluster Traps. **Weaver's Trap** (29%) is the one growing alternative: a Meta gem that throws its socketed traps together, usually Fire Trap and Cluster Trap.

---

## 5. Passive Tree

The cockpit resolves every notable below to its node id in the 1.0 tree and connects them into one allocation, so these costs are measured, not estimated: each number is the points spent to have everything up to and including that band *(verified)*.

### Point budget
One point per level after the first (99 by level 100) plus campaign quest rewards. 1.0 removed the Interlude rewards and no published list covers Acts 5–6, so the quest figure used here is the pre-1.0 **24**, giving **~123 at level 100** *(community — check your own total in game)*. Weapon-set points are a separate pool of up to 24; always take the quest rewards.

### Progression by band

| Band | Notables added | Points spent / available |
|---|---|---|
| 1–5 | Flow Like Water, Essence of the Storm | 7 / 28 |
| 6–14 | Concussive Attack, Flow State | 16 / 37 |
| 15–30 | Killer Instinct, **Engineering Enigma**, **Specialty Sapper**, **Catalytic Trigger**, Essence of the Mountain, Mystic Stance, Step Like Mist | 38 / 53 |
| 31–51 | Dizzying Sweep, Devastating Devices, Clever Construction, Blighted Barbs, Prospero's Pact | 62 / 74 |
| 52+ | Tenfold Attacks, Thin Ice, Heavy Frost, Blinding Strike, Stripped Defences, Overexposure, **+ the seven below** | 119 / 123 |

Comfortably inside the budget at every band, which means the bands are not the constraint — reaching the trap cluster is. Everything in 15–30 is the core.

### The core cluster, with real text *(verified)*

- **Engineering Enigma** — Skills which Throw Traps have +1 Cooldown Use
- **Catalytic Trigger** — 10% chance per Ailment on enemies you kill to gain a cooldown use of your Traps
- **Specialty Sapper** — Freeze and Electrocute from Hazards can each be Consumed an additional time; Hazards have 10% Surpassing chance to Rearm
- **Clever Construction** — +1 to Level of all Trap Skills, **+1 to Trap Limit**
- **Devastating Devices** — Traps triggered by breaking Stealth gain Surpassing chance to Rearm by order: +10% / +20% / +40%
- **Prospero's Pact** / **Careful Planning** — the same idea, but the bonus is to the *skills* the traps trigger, scaling by order

Take Engineering Enigma + Catalytic Trigger + Specialty Sapper as early as you can reach them. Devastating Devices and Prospero's Pact both reward placing traps in a deliberate order before breaking Stealth, which is worth doing on purpose.

### The endgame tree is the ladder's tree

Notables taken by the 21 decoded level 93–96 trappers, beyond the levelling path above:

| Taken by | Notable | Effect *(verified)* |
|---|---|---|
| 21 | **Lasting Anguish** | 25% Surpassing chance to extract an additional Impale |
| 20 | **Torturer's Thrill** | 4% Impale Magnitude per Impale extracted recently, up to 40% |
| 20 | **Spectral Ward** | Energy Shield from body-armour Evasion |
| 20 | **Mindful Awareness** | 24% Evasion, 24% maximum Energy Shield |
| 18 | **Stylebender** | 25% Physical Damage, more Armour Break, +10 Strength |
| 17 | **Vivisection** | +5 Maximum Impales |
| 17 | **Frantic Reach** | 15% Area of Effect for Attacks (20% less Accuracy) |
| 16 | **Conservative Casting** | Mana regeneration and cost efficiency — Cluster Trap is mana-hungry |
| 16 | **Staggering Palm** | 25% Physical Damage |
| 15 | **Blinding Strike** | 20% Attack Damage |
| 14 | **Tenfold Attacks** | Attack Speed, +10 Strength |
| 10 | **Honed Blade** | 50% damage against Rares and Uniques |
| 9 | **Shuriken** | +2 Maximum Impales, 25% extra extraction |

With the levelling notables that is **107 of ~123 points**. Spend the rest on jewel sockets first (the pack takes two or three), then **Blur** and **Subterfuge Mask** for defence.

**Weapon-set points:** set 1 (trap) into trap damage and cooldown, set 2 (dagger) into Shroud/Stealth nodes.

---

## 6. Gear

### Trap bases — the implicit is the upgrade

**At endgame, buy physical damage, not an implicit.** The 20 trap weapons on the top trappers are Lethal, Jaw, Mechanised and Masterwork Trap (3 each), Amphora, Hook and Arsonist's (2 each). All 20 have % and flat Physical Damage, 19 have two Iron Runes, 14 have crafted **+3 to Level of all Attack Skills**. None is a Spike Trap — its +1 Impale is a levelling upgrade around 33, outgrown once the cap is reached anyway.

Every trap grants Shrapnel Trap. What separates them is the second line *(verified; damage is base physical at quality 20)*.

| Level | Base | Phys | Rate | Implicit beyond Shrapnel Trap |
|---|---|---|---|---|
| 1 | Basket Trap | 6–9 | 1.80 | — |
| 5 | Clay Trap | 8–14 | 1.75 | — |
| 11 | **Clamping Trap** | 11–20 | 1.70 | **Physical Damage is Pinning** |
| 16 | Urn Trap | 13–20 | 1.75 | Grants Release Toxins |
| 21 | Brazier Trap | 14–24 | 1.65 | Ignites spread to nearby enemies |
| 26 | Bladed Trap | 18–33 | 1.75 | — |
| **33** | **Spike Trap** | 21–43 | 1.70 | **Impaling Hits with this Weapon Impale +1 time** |
| 38 | Conduit Trap | 15–44 | 1.75 | Grants Conduit |
| 45 | Snare Trap | 28–47 | 1.70 | Snares targets hit |
| 48 | **Lead Trap** | 40–61 | 1.50 | **Traps have 100% Surpassing Chance to Rearm** (4s rearm) |
| 54 | Medallion Trap | 34–56 | 1.70 | — |
| 57 | **Clockwork Trap** | 31–58 | 1.80 | **Skills which Throw Traps have +1 Cooldown Use** |
| 61 | **Refined Trap** | 36–59 | 1.70 | **+1 to Trap Limit** |
| 67 | Jaw Trap | 39–73 | 1.70 | Physical Damage is Pinning |
| 72 | Amphora Trap | 46–69 | 1.75 | Grants Release Toxins |
| 74 | Lethal Trap | 36–67 | 1.75 | — |
| 76 | Hook Trap | 40–67 | 1.70 | Snares targets hit |
| 77 | **Heavy Trap** | 59–88 | 1.50 | **100% Surpassing Chance to Rearm** (4s rearm) |
| 78 | **Masterwork Trap** | 43–71 | 1.70 | **+1 to Trap Limit** |
| 78 | Voltaic Trap | 25–76 | 1.75 | Grants Conduit |
| 79 | **Mechanised Trap** | 41–75 | 1.75 | **Skills which Throw Traps have +1 Cooldown Use** |

**Campaign:** Clay (5) → Clamping (11) → Urn (16, the craft) → **Spike (33, hold it)** → Lead (48) if you want every trap to rearm.

**Endgame, pick your constraint:**
- out of traps mid-fight → **Mechanised** (+1 cooldown use) or **Heavy** (100% rearm)
- want more traps on the ground → **Masterwork** (+1 trap limit)
- highest raw hit → **Heavy** (59–88) at the cost of attack rate
- Pinning as an Excruciation enabler → **Jaw**

### Stat priority by slot

| Slot | Priority |
|---|---|
| **Trap (set 1)** | % increased Physical → flat Physical → +# to Level of all Trap Skills → flat Cold/Elemental → attack speed. Iron Runes (Glacier if phys is low). |
| **Dagger (set 2)** | Anything. It holds Shroud. Upgrade lazily. |
| **Gloves** | Flat phys/cold to attacks → attack speed → trap throwing speed → life → res |
| **Rings** | Flat phys/cold to attacks → life → res (Iron Rings early) |
| **Amulet** | +Trap/skill levels → Spirit → attributes → life → res |
| **Boots** | Movement speed (mandatory) → life → res → cooldown recovery |
| **Helmet / Body** | Life, res, high Evasion + ES from ~30. Evasion bases preferred. |
| **Belt** | Life, res, cooldown recovery, charm charges |

**Endgame adds:** trap cooldown recovery and throw speed on belt/gloves/boots; chaos res. Crit last — 1.0 removed most generic crit from the tree.

**Elements:** Physical scales this build. Cold matters only while levelling on the freeze loop. Lightning is one flat roll to switch on Living Lightning. Avoid investing in fire mods.

### Crafting

*(read off 23 level 93-96 trappers on poe.ninja, 2026-12-14; methods from poe2db and 1.0 crafting guides. The step order is assembled from those rules, not a published recipe.)*

TRAP WEAPON - the whole build's damage.
On the ladder: item level 71-82 (median 79), quality 20 on all 23, two sockets on 22. Crafted "+3 to Level of all Attack Skills" on 16. A desecrated mod on 18, most often % Physical Damage (9) or Accuracy (7). Runes: Perfect Iron Rune (20% increased Physical Damage each), Greater Iron if you cannot afford Perfect.
1. Base: item level 82 if you can (top % phys needs 82, top flat phys 75). Lethal, Jaw, Mechanised or Masterwork Trap.
2. Transmute + Augment until you see % Physical Damage or flat Physical Damage, then Regal.
3. Exalt the prefixes: you want % phys, flat phys, and the hybrid % phys + Accuracy. Omen of Sinistral Exaltation forces a prefix.
4. Desecrate: a Preserved or Ancient Jawbone, then reveal at the Well of Souls (Act 2 side quest) and pick the best of three. One desecration per item. Trap-only desecrated mods worth taking: +1 to Trap Limit, +1 Cooldown Use for trap throws, Impale Magnitude.
5. Perfect Essence of Battle gives the +3 Attack Skills (a suffix; it also levels Dart Traps). It removes one random modifier, so use Omen of Dextral Crystallisation to make it eat a suffix, and do it before your suffixes are worth anything. Do NOT use an Essence of Abrasion earlier: an item holds one crafted mod and this is it.
6. Fill suffixes: trap cooldown recovery, Trap Limit, mana on kill, Intelligence.
7. Artificer's Orbs for two sockets, two Iron Runes, quality to 20, Divine. Vaal last, if at all.
Astrid's Creativity (a rune, on 4 of 23) allows a second crafted mod at the cost of a rune socket - that is how some carry crafted flat phys as well.

"BONDED:" LINES DO NOTHING FOR YOU. They are printed on every rune but only work with the Shaman's Wisdom of the Maji. Ignore them when comparing items.

AMULET: "+ to Level of all Trap Skills" is a normal suffix - +3 needs item level 75. No essence makes it. While levelling: find a +1 amulet at item level 35 or lower, mark the mod with Crimson Silver and reforge at Varric's bench (Act 1 quest Forged in Blood) for +2; an item can be reforged once. Then % maximum Energy Shield (prefix, top tier at 75) and Spirit. 16 of 24 ladder amulets carry a crafted mod (usually global defences or rarity) and 16 a desecrated one.

RINGS: flat Physical Damage to Attacks is a normal prefix, item level 75 for the top tier; essences cannot make it on rings. One ring also wants flat Lightning for Living Lightning. Breach Rings take extra quality, and Uul-Netol's catalyst quality boosts the physical roll - that is the upgrade path once the basics are done. Resistances are usually the crafted or desecrated mod here (20 and 21 of 48).

GLOVES: flat Physical to Attacks (17 of 21), flat Lightning if the ring has none. Rune socket: a Storm Rune or resistance rune.

BODY ARMOUR: evasion/energy shield base, item level 81 for top Deflection ("Gain Deflection Rating equal to % of Evasion Rating", a normal suffix). Desecrated on 18 of 24 - on armour that is always a suffix, usually flat Evasion or Energy Shield. Two Iron Runes (20% increased Armour, Evasion and Energy Shield each).

HELMET: energy shield tiara, Iron Rune. Desecrated on 17 of 24: % Energy Shield or life.

BOOTS: movement speed is a prefix, 35% needs item level 82. Essence of Hysteria guarantees 30%. Rune: Farrul's Rune of the Chase (+5% movement speed, on 9 of 24).

BELT: almost nobody crafts it. Life, resistances, Strength.

ORDER OF SPEND: weapon first, by a distance. Then amulet trap levels, ring and glove flat physical, then defences.

**While levelling.** the trap is nearly all of your damage, so re-craft it at item level 16, 33 and 46, when better % and flat Physical Damage tiers unlock. Transmute + Augment a white trap hoping for a physical prefix, then an Essence of Abrasion makes it Rare with guaranteed flat Physical Damage. A few Exalts, two sockets from Artificer's Orbs, Iron Runes (Greater from level 30). From Act 2 a Gnawed Jawbone adds a desecrated mod - reveal it at the Well of Souls and take the best of three (works on item level 64 or lower). Whetstones are worth it from about 30. An amulet with +1 Trap Skills at item level 35 or lower can be pushed to +2: Crimson Silver on that mod, then reforge at Varric's bench (Act 1 quest Forged in Blood). "Bonded:" lines on runes do nothing for this class.

### Attribute requirements

Gem requirements in 1.0 are weighted, not flat: a gem is pure-attribute (100), hybrid (50/50) or free. Across the endgame bar the heaviest are **Dex 50 / Int 100** *(verified)* — the Int comes from Frost Bomb, Despair and the cold supports, the Dex from the trap skills themselves, which are all 50/50 Dex-Int. Trap **bases** also want both: Masterwork Trap needs 86 Dex / 100 Int at level 78 *(verified)*.

Practically: keep Dex and Int rising together, favour Int slightly, and take the +5 Dex/Int attribute notables the tree hands you on the way (Flow Like Water and Step Like Mist both carry them *(verified)*).

### Budget uniques (campaign)
Nightwalker, Goldrim, Foxshade *(community)*.

### Flasks & charms
- Buy flasks at 10, 16, 23, 30, 40, 50, 60. Life flask with instant recovery preferred.
- Prefix: increased amount recovered · Suffix: charges per second.
- Charms: Antidote (poison), Stone (stun).

### Vendor regex (Redviles)
```
"ss: (Amulets|Rings|Belts)|movement|all Trap Skill|adds.*[edgl] damage|(1\d|[4-9])\d%.*phy|[2-4]\d% to.*res"
```

---

## 7. Supports the guides have not caught up to

All present in 1.0, descriptions straight from the game data *(verified)*. None of the six written guides mentions the first four.

| Support | What it does | Verdict |
|---|---|---|
| **Impale** | Attacks Impale on hit, but **cannot extract Impales** | Put it on Cluster/Shrapnel Trap. Never on Freezing Trap or Dart Traps — extraction is their job. |
| **Calculated Traps** | Traps are **no longer triggered by enemies approaching**; only Detonators set them off, and they **deal more damage** | Built for the Stealth-pre-place-and-Detonate pattern this build already uses. Whether breaking Stealth still counts is the thing to test *(test)*. |
| **Multitrap** | Throws an additional trap, deals less damage; **each trap spends a cooldown use** | Tempting with Expert Planning + Engineering Enigma + a Clockwork base stacking cooldown uses. Cooldown-hungry. |
| **Controlled Hazard** | Hazards cannot trigger for 3 seconds after being created | Another pre-place enabler; the 3s is also a liability on reactive packs. |
| **Blindside** | More likely to crit Blinded targets and more crit damage against them, **but cannot inflict Blind** | **Do not socket on Shrapnel Trap** as the day-3 list says. Non-crit build, and it removes the blind you wanted. |
| **Blinding Potency** | Increased Blind effect | The actual blind support, if Blind is a defensive layer you lean on. |
| **Rearm I / II** | Hazards have a chance to be rearmed shortly after triggering | Stacks with Specialty Sapper, Devastating Devices and a Lead/Heavy base. |
| **Frozen Spite** | Killing blows on frozen targets trigger Ice Fragments | Already on Concussive Trap here; good clear. |

---

## 8. Defences

- **Campaign:** life and resistances. Don't stress 75% until maps.
- **Maps:** cap elemental res, build chaos res, Evasion/ES body, Deflection from Evasion, stun threshold.
- **Soft layers:** Freeze, Blind (Shroud blinds uniques *(community)*), Maim from Dart Traps, Stealth, the decoy, and fighting at range.
- **Infiltrator-specific:** Perfect Crime routes 20% of hit damage to a Shade, and Target: Cadigan's Forge converts your armour's defences into Runic Ward *(verified)* — a real defensive ascendancy line nobody is writing about.
- **Weakness:** glass-cannon-ish early, combo-heavy, cooldown-reliant. Delayed damage means you pre-place on bosses or you do nothing.

---

## 9. Campaign Permanent Bonuses

| Location | Pick |
|---|---|
| Valley of the Titans (Act 2) | 30% increased Charm Charges |
| Venom Draught (Act 3) | 25% Stun Threshold |
| Halls of the Dead (Act 4) | +5% Fire/Cold/Lightning Res |
| Goddess of Justice | 30% Life Recovery from Flasks |
| Qimah (Interlude 2) | 5% elemental res or 15% global defences |
| Tabana's Pillar | 12% increased cooldown recovery |
| Spirit (King in the Mists, Ignagduk, Lythara) | Always |
| Weapon-set passive points | Always |

*(community — 1.0 moved some of these; verify as you pass them.)*

---

## 10. Community Notes (day 1–3)

- **Goratha:** Shrapnel Trap and Dart Traps outperformed expectations on day 1.
- **Day-2 pivot (multiple creators):** "Impale Traps" feels strong for early endgame progression.
- **Weaver's Trap** flagged as possible new meta gem — the data says it is literally tagged *Meta*, so test it as a trigger/support piece, not as a damage skill.
- **xTheFarmerx:** Act 1 is rough unless you freeze; get phys and freeze supports on Freezing Trap ASAP. After Act 2 it is nearly one-button. Trap cooldowns on early bosses are the pain point — which is what Expert Planning at 20 fixes.
- **Assassin vs Infiltrator:** Assassin needs much better daggers and crit gear because 1.0 cut generic crit; Infiltrator is the league-start pick.
- **Unlock levels disagree between guides** (Electrocution Trap at 9 vs 31; Cluster Trap at 52 vs 53). Trust the in-game tooltip over any of them.

---

## 11. Pros / Cons

**Pros**
- Constant CC: freeze, chill, maim, blind
- Huge burst from stacked traps, with pre-load safety on bosses
- High mobility via Shroud/Stealth
- Rated S-tier league start *(community)*

**Cons**
- Combo-heavy, many buttons during the campaign
- Delayed damage; you must pre-place
- Cooldown-reliant before Expert Planning
- Popular build → trap bases will be expensive on trade

---

## 12. Using this in the cockpit

The build is stored as **Shadow — Trap Infiltrator**, five variants, one per level band, generated from `data/guides/trap-infiltrator.json`:

```
python import_guide.py trap-infiltrator            # check it against the patch, change nothing
python import_guide.py trap-infiltrator --save     # store / update the build
python export_build.py "Shadow — Trap Infiltrator" --progression --install
```

The last command writes one `.build` into `Documents/My Games/Path of Exile 2/BuildPlanner/`, which the game reads live. In it, 125 passives (117 of them level-banded) tell the planner what to path toward at each stage, supports appear at the level this guide adds them (Blindside at 31, Ice Bite II at 52), and anything a later band drops expires on its own — Ice Bite I is advised for levels 1–51 and then stops, because Ice Bite II replaces it.

Editing the JSON and re-importing updates the same build in place, keeping its id, links and per-slot trade variants. Every notable and gem name is re-checked against the patch on each import, so when 1.0.1 renames something, the import says so instead of quietly dropping it. Game Data → Guide builds does the same thing from the browser.

---

## Sources

- ConquestCapped — Trap Infiltrator Build Guide: https://conquestcapped.com/guides/path-of-exile-2/trap-infiltrator-build/
- ConquestCapped — Infiltrator Ascendancy Guide: https://conquestcapped.com/guides/path-of-exile-2/infiltrator-ascendancy/
- Poe-Vault — Freezing and Concussive Trap Infiltrator Levelling: https://www.poe-vault.com/poe2/shadow/infiltrator/concussive-trap-leveling-build
- Mobalytics — Redviles Shadow Traps Levelling: https://mobalytics.gg/poe-2/builds/redviles-shadow-traps-leveling-guide
- Mobalytics — xTheFarmerx Chayula/Infiltrator Trapper: https://mobalytics.gg/poe-2/builds/xthefarmerx-arbiter-infiltrator-trapper
- Mobalytics — Allie's Trapper Starting Guide: https://mobalytics.gg/poe-2/builds/allie-s-trapper-starting-guide
- Metaroad — Shadow Trapper Levelling (Infiltrator): https://metaroad.gg/poe2/build-guides/shadow-trapper-leveling-guide-infiltrator-poe2-10
- Dving — Cluster Trap Shadow Build: https://dving.net/guides/poe-2-cluster-trap-shadow-build-guide
- AOEAH — Best Trap Skills & Builds: https://www.aoeah.com/news/4973--poe-2-10-best-trap-skills--builds-league-starter-leveling--endgame
- Outputlag — Shadow class guide (Impale Extraction variant): https://outputlag.com/guides/path-of-exile-2-shadow-class-guide/
- YouTube — Goratha day-1 Infiltrator Trapper: https://www.youtube.com/watch?v=zk3FPfCBkfs
- YouTube — day-2 "Impale Trap Pivot": https://www.youtube.com/watch?v=5G7m8KCxcys
- YouTube — "Traps do A LOT of Damage in Campaign" (Weaver's Trap): https://www.youtube.com/watch?v=s_wNRrr9zoo
- YouTube — Chadly, Ice Trap Infiltrator campaign: https://www.youtube.com/watch?v=jGs5fcCsRTU
- **1.0 game data** — passive tree, `Gems.lua`, `Data/Skills/sup_*.lua` and `Data/Bases/traptool.lua` as generated by Path of Building Community: https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2
