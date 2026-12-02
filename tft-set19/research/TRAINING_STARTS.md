# Generated 4-5 starts and the frozen development / held-out corpus

Base: `codex/stage5-integration` at `9ee7d0c`. The generator and the frozen allocation were committed in `7c7bd6a`, before any coverage numbers were measured. Code: `tft_set19/starts.py` (generator, hash, corpus, validation, coverage), `tft_set19/starts_demos.py` (examples, matched pairs, replays), `tft_set19/starts_cli.py`. Tests: `tests/test_starts.py` (46). Runtime: Python 3.10+ standard library; pytest for tests.

## Commands (run from `tft-set19/` in a clean checkout)

```sh
# both splits: 48 development + 24 held-out starts (about 3 s), checked against starts/frozen_v1.json
python -m tft_set19 starts-build --out corpus/coach-starts-v1
# manifests, hashes, ids, paths, bench/board rules, copy accounting; --play-seeds N also plays every start
python -m tft_set19 starts-validate corpus/coach-starts-v1 --play-seeds 1
# one fixture through the normal lobby entry point
python -m tft_set19 lobby corpus/coach-starts-v1/fixtures/dev-001.json --seed 0 --coach-policy hold
# one start from explicit settings (writes <out>/fixtures/<name>.json, its settings, and support files)
python -m tft_set19 starts-generate --situation keep-or-pivot --carry ahri --economy mid --pressure contest \
    --start-seed 5 --out /tmp/one --name one
# the two demonstrations (replay, result digest, restore twice from the checkpoint)
python -m tft_set19 starts-replay starts/examples/replays/carry_switch_dev-020_seed0.json
python -m tft_set19 starts-replay starts/examples/replays/contested_upgrade_dev-041_seed0.json
# coverage under a named fixed coach plan
python -m tft_set19 starts-coverage corpus/coach-starts-v1/development.json --seeds 8 --plan hold
# the canonical state hash of any lobby fixture
python -m tft_set19 starts-hash corpus/coach-starts-v1/fixtures/dev-001.json
```

`corpus/` is git-ignored. The checked-in `starts/examples/` holds a tiny copy of the interface (3 development starts and 1 held-out start, byte-identical to the corpus entries), the two replays and the matched pairs.

## 1. Starting positions

A start is a complete `tft-set19-lobby/1` fixture in calendar mode (4-5 to entry to 6-1) with fielded combat. `load_lobby` accepts it unchanged. `StartSettings` plus a **start seed** determine the start completely: the generator's RNG is `sha256` of the settings JSON. The **gameplay seed** is separate (`Lobby(spec, seed)`) and drives refreshes, free shops, pairings and combat. All eight opening shops are fixed in the fixture, so the opening state, and the coach's first observation, do not depend on the gameplay seed (tested).

**Decision situation** (coach seat 0, Taric 1-2★ frontline plus a roster carry):

| Situation | Coach holdings and shop |
|---|---|
| `finish-pair` | Carry 1★ fielded and 1★ on the bench. The third copy is in the opening shop and affordable. |
| `roll-for-copy` | Same pair, no copy offered, and gold for at least three refreshes plus the price. |
| `save-threshold` | Same pair, no copy offered, and one of three variants: gold 6-9 above an interest step below 50 (`interest`); XP one purchase from the next level (`level`); or both. |
| `keep-or-pivot` | Carry A 1★ (sometimes 2★) fielded. A different roster carry B is either 2★ on the bench (field now, free) or a 1★ pair on the bench with the third copy in an affordable opening shop (buy, combine, then field). |

**Carry:** Ahri (4-cost, bag 10), Karthus (2-cost, 25) or Neeko (1-cost, 30). These are the only fieldable carries.

**Economy bands:**

| Band | HP | Gold | Level | Streak |
|---|---|---|---|---|
| `low-hp` | 8-22 | 14-34 | 7-8 | loss 1-4 |
| `mid` | 28-50 | 24-48 | 7-8 | either, 1-3 |
| `healthy` | 52-80 | 40-72 | 8-9 | win 1-4 |

The situation can raise gold to make its action affordable (only when gold is not set explicitly).

**Holdings, bench and copy accounting:**
- The coach's free bench slots vary from 0 to 8 through non-roster filler units.
- `bench_free_slots` is always the ruleset's `bench_capacity` (9) minus the bench units.
- Boards hold only roster units on their roster hexes: one frontline, one carry, no K/DA 3★.
- Every star counts as `3^(star-1)` copies, every fixed opening offer reserves one copy, and the generator draws from a running stock, so no bag overflows. After loading, `pool == bag − holdings − reserved offers` for every champion (tested on all 72 starts).

**Opening offers:** tier by the 19.1 level odds, champion in proportion to copies left. This is a constructed distribution, not the engine's draw. Later shops use the engine.

**Decision opportunities** are computed from the loaded lobby, at the coach's first 4-5 observation, and stored in the fixture under `decision_opportunities`:
- finish now
- roll for the missing copy
- XP purchases to the next level
- interest step
- pivot paths, actually executed on a fresh lobby: `[sell a non-roster unit,] [buy,] field`, with costs and the fielded result
- distinct spending plans and lineup-changing fielding choices

The field is descriptive and outside the state hash.

**Infeasible settings** raise `StartError` with the fix, for example:
- `bench_units must be 0-8: the bench holds 9 units and the roll-for-copy start already puts 1 roster unit(s) there`
- `xp must be 0-67 at level 8`
- `finish-pair needs gold of at least 4 to buy DA_19_Ahri`
- `DA_19_Ahri has 10 copies in the bag, 9 already placed, so 2 more do not fit. Lower the copies requested`

On the CLI these exit with status 2. The corpus build retries a start at most `MAX_ATTEMPTS = 25` times (new start seed per attempt), counts rejected candidates by reason (`duplicate_state`, `infeasible`) in `build_report.json`, and fails with a clear error when a cell has no feasible distinct start. The v1 build rejected 0 candidates. The retry and the counts are tested with forced failures.

## 2. Opposition and round inputs

**Opponent configurations.** The seven opponents use only the existing policies in `opponent_policies.SEATS`; no policy was added. Pressure is created by combining a policy with the holdings it starts with, because a pair-collecting policy buys more copies of a champion it holds as a 1★:

| Pressure | Seats built |
|---|---|
| `contest` | A **contester** holds a pair of the coach's carry: `seat6_ahri_contest` for Ahri (a target policy that rolls at 4-5), otherwise `seat2_fast8` or `seat5_all_in_4_5`. A **collector** holds one more copy (`seat4_slow_roll_50`, or `seat3_cheap_reroll` for 1-2 costs). `contest_copies` (default 3) sets the copies they hold. |
| `passive` | One or two **holders** keep the coach's carry as a 2★ (3 copies) under `seat1_econ_cap` or `seat7_level9_greedy`. With no 1★ they never buy it. |
| `alt-pressure` | A contester and a collector hold the alternative carry, and one holder keeps the coach's carry passively. |

The remaining seats are fillers drawn from the other six policies. `seat6_ahri_contest` is a filler only when neither the coach's carry nor the alternative is Ahri. Fillers hold Taric plus a carry that is neither the coach's carry nor the alternative. Seat roles are shuffled by the start seed, and `generator.opponent_roles` records them in the fixture (hidden from the coach).

**Matched pairs** (`starts/examples/pairs/`, built from `dev-026` by `starts_demos.matched_pairs`). In both pairs the coach's opening observation is identical (tested). The pairs below were run with the same coach plan (`roll-4-5`) on gameplay seeds 0-15 (`starts/examples/pairs/effects_seeds0-15.json`):

| Pair | Only change | Coach shops differ | Some fight lineup differs | Coach rounds differ |
|---|---|---:|---:|---:|
| `dev-026_policy_{a,b}` | seat 1's policy, `seat4_slow_roll_50` → `seat5_all_in_4_5` (same holdings, shop and stats) | 10/16 | 4/16 | 1/16 |
| `dev-026_reserved_{a,b}` | seat 2's fixed opening shop shows two Ahri instead of two other offers (seat 2 neither holds nor wants Ahri) | 6/16 | 0/16 | 0/16 |

Which intervention can change fights:
- **A policy change** can change fights directly: the seat buys, combines and fields differently, which changes its own board and so the lineups everyone meets. It also changes shops, because its purchases and refreshes move copies through the shared pool.
- **A change to hidden holdings or reserved offers** acts on the pool first. Reserved copies are released at that seat's next refresh or new shop. Fights change only when another seat's purchases change because of it. A seat that holds and wants the champion may also buy or field the extra copies. In the sample above that never happened.

A test also checks the coach view at every decision of six full games: whenever the coach's own visible state is equal across the reserved-offer pair, the observation is identical.

**Round inputs (PvE at 4-7 and 5-7, selection at 5-4).** These have no sourced 19.1 rules, so each start draws one of three schemes from its start seed:
- `gold-loot`: gold 1-5.
- `champion-loot`: gold 0-2 plus one champion copy from the shared pool. The coach gets its carry, the alternative or a cheap non-roster champion.
- `item-loot`: gold 0-2 plus an inert component.

At each PvE round every seat independently loses with probability 0.2, taking 2-6 HP at 4-7 or 4-8 at 5-7.

Selection picks:
- **Coach:** its carry 2/5, the alternative 1/5, nothing 1/5, a cheap champion 1/5.
- **Opponents:** a seat holding either carry picks one it holds. Every seat also gets an item.

Each outcome block carries a provenance string naming the generator, version and scheme. The fixture records the full distribution in `generator.round_input_distribution` and labels it in `assumptions.round_inputs`.

**Engine limits, tested on generated starts:**
- A reward whose every copy is held is `unavailable: no copy left in the pool`.
- A non-combining reward on a full bench is `not taken: no bench slot and no combine`.
- Copy accounting holds after both.

**Blind to future rewards:** the coach observation has exactly the contract keys and contains no scenario, provenance, policy or round-input text. Two starts that differ only in their 4-7/5-4 rewards give identical coach observations at every decision through 4-7 planning (tested on three seeds).

**Launch-day 4-5/4-6 observations** (`research/rounds-19.1/launch-round-transitions.json`). These constrain the generated lobbies as follows. Tests apply them to the lobby's own code paths, not only the episode's.

| Check | What the footage fixes | Status in the lobby |
|---|---|---|
| Buy XP | −4 gold, +4 XP, level unchanged, the five shop positions unchanged (match B, level 8, 40→44→48/68) | Tested on `dev-026`: exact |
| Paid refresh | −2 gold, five new offers; no change without a paid refresh (match A, 7→5→3 gold at level 9) | Tested: −2 gold, five new offers |
| Auto XP | +2 XP at each of the four boundaries | Tested: +2 |
| Boundary gold | Net visible change only: A 4-5 +7 (11 gold, 2-win), A 4-6 +6 (8 gold, 3-win), B 4-5 +10 (77 gold, 1-loss), B 4-6 +11 (51 gold, 2-loss). Base income, interest and streak gold were not displayed separately | The labelled decomposition (interest `min(gold//10, 5)` + 5 + streak gold `{1:0, 2:1, 3:1, 4:1, 5:2, 6+:3}`) reproduces all four totals. Each component stays an assumption |
| HP | Damage and the new streak are already on the HUD before the boundary; the boundary does not change HP | Tested: the boundary leaves HP alone (the episode tests cover the save/restore checkpoint) |

The footage gives only net gold changes, so the per-component split remains a labelled assumption everywhere. The footage does not calibrate combat or player damage.

## 3. Corpus and split manifests

**Layout of a build** (`--out DIR`):

```
DIR/development.json  DIR/heldout.json        manifests (tft-coach-starts/v1)
DIR/fixtures/dev-001.json ... heldout-024.json fixtures; "../support/..." references
DIR/support/{scenarios,rulesets,calendars,research/riot-16.23.1}/  byte copies of the referenced inputs
DIR/allocation.json                            axes, kind and start seed per id, family counts
DIR/build_report.json                          version, source commit, seed, rejections, runtime
```

Manifests use exactly the requested shape. Entries have only `id`, `family`, `fixture` (relative to the manifest, forward slashes) and `state_hash`. IDs are globally unique (`dev-NNN`, `heldout-NNN`). Each fixture resolves its rules, calendar, base scenario and ruleset data from its own folder, so a corpus can be moved anywhere (tested by building in one folder, moving it and validating). Manifests and observations stay outside the decision API, because the lobby never reads them.

**Allocation** (`starts.allocation`). It is fixed in code and frozen with all 72 hashes in `starts/frozen_v1.json` before any strategy comparison. `starts-build` refuses a rebuild that differs.

- **Family** = `economy-situation`: 12 families, each with 4 development and 2 held-out starts.
- **Development** (48): per economy band, 16 starts with 4 per situation. Every shared (carry, pressure) combination appears at least once.
- **Held-out** (24): per band, 8 starts with 2 per situation.
- **Held-out-only combinations** (economy, carry, pressure): `healthy / neeko / contest` and `low-hp / karthus / alt-pressure`. Each appears in all four situations (`heldout-001..004` and `heldout-017..020`), and neither appears in development. These are the 8 *new-combination* starts.
- **New examples:** the other 16 held-out starts are new examples of combinations also present in development. They sit in the same shared families, so new examples and new combinations can be scored separately (`allocation.json`, field `kind`).
- **Carries:** development has 18 Ahri, 16 Karthus and 14 Neeko starts; held-out has 5, 10 and 9.
- **Pressures:** development has 16 contest, 17 passive and 15 alt-pressure starts; held-out has 10, 5 and 9.

No start was excluded for ties, early deaths or policy results. Only duplicates and infeasible candidates are rejected, and v1 had none.

**`state_hash`** = SHA-256 of the canonical JSON (`sort_keys`, separators `,` and `:`, UTF-8, no ASCII escaping) of:
- `schema` `tft-coach-state/v1`, `coach_seat`, `field_mode`, `timing_profile`.
- `seats`, in seat order. Each seat has `seat`, `policy`, `hp`, `gold`, `level`, `xp`, `streak {type, length}`, `bench_free_slots` and `shop`. The shop keeps slot order; `null` means drawn by the gameplay seed. Each seat also has `holdings` as sorted `[champion, star, location, items, count]` with equal entries merged, so `count: 2` equals two `count: 1` entries.
- `calendar`, from the fixture's `start`: `rounds` as `[stage, type]`, `cutoff`, and each used round type's `planning`, `economy_on_entry` and `streak`.
- `scenario_outcomes`: the **effective** outcome of every seat 0-7 in every special round (`default` merged with the seat entry, provenance dropped). PvE outcomes give `result`, `hp_loss` only on a loss, and `rewards` without zero gold or empty lists. Selection outcomes give `champion` and `item` when present.
- `settlement_rules`: rule name → value.
- `shop_ruleset`: patch, data version, data-file SHA-256s, rule values.
- `base_scenario` minus the overridden parts and minus any key named `name`, `description`, `note`, `notes`, `label`, `source`, `provenance`, `assumptions`, `checked_on` or `url`.

Not hashed: file names and paths, formatting, `name`, `description`, labels, `assumptions`, provenance wording, `generator`, `decision_opportunities`.

Tests check two directions:
- **Leaves the hash unchanged:** renaming, relabelling, rewording provenance, re-factoring defaults, splitting counts, reformatting.
- **Changes the hash:** an opponent's policy, hidden holdings, an opponent's offer order, one seat's future PvE outcome, or the coach's HP.

**Tiny examples:**
- `starts/examples/development.json`: `dev-020`, `dev-026`, `dev-041`.
- `starts/examples/heldout.json`: `heldout-017`, a held-out-only combination.

Both are exact copies of corpus entries (tested).

## 4. Transitions, replays and coverage

**Tests specific to generated starts** (`tests/test_starts.py`), alongside the existing lobby tests that already cover contested shops, ghosts, eliminations and saves on the hand-made fixtures:
- **Bench capacity off by one:** 1 free slot buys a plain offer, then 0 blocks the next plain offer and the bench action.
- **Field swap on a full bench:** still legal.
- **Contested last copy:** only one Ahri left in the pool with two contesters and a rolling coach. No draw ever offers more Ahri than the pool plus released copies, and accounting holds after every action.
- **Elimination releases copies before the next draw:** the pool rises by exactly the copies returned, and the next shop drawn sees them.
- **Pending pivot checkpoint:** a save between buying and fielding the alternative restores twice to the same result.
- **Regeneration:** a build in a different folder is byte-identical (except the runtime in `build_report.json`).
- **Hidden facts:** a change to a hidden opponent fact leaves the coach view identical.
- **Per-action accounting:** champion counts and every tier stock are checked after each of more than 100 actions of a sampled run.
- **Coverage of all starts:** all 12 situation × carry combinations load and play to the end.
- **Engine-limit rewards:** unavailable and not-taken rewards.
- **Infeasible settings and retry bounds:** actionable errors, a bounded retry, and rejection counts.
- **Launch-observation checks:** the XP, refresh, boundary-gold and HP checks from section 2.
- **Level-10 XP:** XP stops at level 10 instead of crashing.
- **CLI:** every new subcommand.

### Replay 1: a real switch of the fielded carry
`dev-020` (`mid-keep-or-pivot`, 44 HP, 30 gold, level 8): Karthus 1★ fielded, an Ahri pair on the bench, Ahri in the opening shop. The fielded Karthus is contested by seat 2 (`seat2_fast8`, a pair) and seat 5 (`seat3_cheap_reroll`, one copy). Gameplay seed 0, coach plan `pivot`.

- **Exact actions:**
  - ledger 0: buy Ahri, slot 4, **−4 gold** (30→26), combining to Ahri 2★ on the bench.
  - ledger 6: field Ahri 2★ to hex (1,3), replacing Karthus 1★ (now benched), 0 gold. This is the first board change.
  - Then hold every round.
- **Effect:** the first fight already differs. At 4-5 vs seat 3 the switch wins at 44 HP; the same seed without the switch (plan `keep`) loses to 35 HP.
- **Outcome at 6-1:** alive with 32 HP and 130 gold, provisional 2nd. Without the switch the coach is eliminated in 5th.
- **Replay:** `python -m tft_set19 starts-replay starts/examples/replays/carry_switch_dev-020_seed0.json`. It reproduces 175 actions with an identical result digest. The checkpoint after action 1 (bought, not yet fielded) restores twice to the same final result.

### Replay 2: an attempted upgrade under contest
`dev-041` (`healthy-roll-for-copy`): Ahri pair, 47 gold, level 9. Seat 3 (`seat6_ahri_contest`) holds an Ahri pair and seat 7 (`seat4_slow_roll_50`) one Ahri. Gameplay seed 0, coach plan `roll-4-5`.

- **Coach actions:** 18 paid refreshes at 4-5 at −2 gold each (47→11 gold). None of those shops shows Ahri, so the upgrade is not completed.
- **Contest:** seat 3 buys an Ahri at action 11 during 4-5. The shared pool held 5 Ahri before the coach's first refresh and 4 before each of the other 17.
- **First shop change:** replaying the log without seat 3's purchase changes the coach's free shop at 5-2 in slot 1. The pool before that draw holds 4 Ahri with the purchase and 5 without it.
- **Outcome:** the coach loses every PvP fight from 4-5 to 5-3 (61→1 HP) and is eliminated at 5-5. It places 5th at the 6-1 cutoff with 64 gold.
- **Replay:** `python -m tft_set19 starts-replay starts/examples/replays/contested_upgrade_dev-041_seed0.json` (186 actions). Restoring from the mid-roll checkpoint reaches the same result twice.

Each record holds the start id, gameplay seed, full action log, result digest, a summary, and the `lobby --coach-actions` command. A `.md` next to it gives the per-round table.

### Coverage on the 48 development starts

These are measurements, not tuning targets: the allocation was frozen first. Run with `starts-coverage … --seeds 8 --plan hold`; `hold` never acts. The JSON is in `starts/coverage_v1_development_hold.json`.

| Measure | Value |
|---|---:|
| Starts with an executable pivot (a different carry can be fielded during 4-5 planning) | 35.4% (17/48) |
| Starts with two distinct spending plans (complete the upgrade, roll for the missing copy, buy XP to the next level, buy into the alternative) | 56.2% (27/48) |
| Starts with two distinct legal spending actions (buy carry/alternative, refresh, buy XP) | 100% |
| Starts with two distinct spending or lineup-changing fielding choices | 100% |
| Runs where the coach is eliminated before 5-1, `hold`, seeds 0-7 | 15.4% (59/384) |
| Starts where the coach is eliminated before 5-1 on at least one seed | 29.2% |
| Runs with the coach alive at entry to 6-1 | 21.6% |
| Runs where the lobby ended before 6-1 (one seat left) | 14.1% |

By family (development starts, 8 seeds each, plan `hold`):

| Family | Starts | Executable pivot | ≥2 spending plans | Out before 5-1 | Alive at 6-1 |
|---|---:|---:|---:|---:|---:|
| healthy-finish-pair | 4 | 0 | 2 | 0/32 | 11/32 |
| healthy-keep-or-pivot | 4 | 4 | 4 | 0/32 | 2/32 |
| healthy-roll-for-copy | 4 | 2 | 2 | 0/32 | 26/32 |
| healthy-save-threshold | 4 | 0 | 4 | 0/32 | 14/32 |
| low-hp-finish-pair | 4 | 0 | 2 | 14/32 | 0/32 |
| low-hp-keep-or-pivot | 4 | 4 | 1 | 16/32 | 0/32 |
| low-hp-roll-for-copy | 4 | 1 | 2 | 18/32 | 0/32 |
| low-hp-save-threshold | 4 | 1 | 4 | 11/32 | 0/32 |
| mid-finish-pair | 4 | 1 | 2 | 0/32 | 5/32 |
| mid-keep-or-pivot | 4 | 4 | 1 | 0/32 | 16/32 |
| mid-roll-for-copy | 4 | 0 | 0 | 0/32 | 1/32 |
| mid-save-threshold | 4 | 0 | 3 | 0/32 | 8/32 |

All 384 runs passed copy accounting at every settlement. `mid-roll-for-copy` shows 0 starts with two spending plans: at levels 7-8 with 24-48 gold, buying XP to the next level costs more than the start's gold in all four. The coverage table reports this instead of the corpus being retuned.

## 5. Provenance of this build

| Item | Value |
|---|---|
| Generator | `tft_set19.starts` 1.0.0 |
| Source commit of the frozen allocation | `7c7bd6a` (the build report records the commit it was built from) |
| Corpus seed | 2026. The start seed of each id is in `starts/frozen_v1.json` and `allocation.json`; for corpus index *i* and attempt *a*: `sha256("tft-coach-starts|corpus 2026|<split>|<i>|attempt <a>")` mod 2^31 |
| Canonical hashes | `starts/frozen_v1.json` (72 hashes). SHA-256 of the 72 hashes joined by newlines, development then held-out: `55964b89b161db45e201e189861a7ae225bcf63b67a26ee57589aaa0dc7af81a` |
| Manifest file SHA-256 | development `1c94452207b3bcda74f1744395cded0e4531a3518c00f667db125ed97377c240`, held-out `8066001f52945e76bfd2cb3589af93b32ddc5b7f2b32ce6f71afcc7e89e24315` |
| Rejected candidates | 0 duplicate, 0 infeasible |
| Build time | about 3 s. Validation with one played seed per start: about 4 s. Coverage with 8 seeds: about 17 s |
| Tests | 293 passed in the full suite (46 new) in about 55 s |
| Reference replays | Seed-19 two-round sample, seed-31 roll and hold runs, contested and uncontested seed-19 calendar runs: all identical |

## Unsupported mechanics these tasks depend on

- **Combat:**
  - Only Taric (frontline, hex (1,4)) and one of Ahri, Karthus or Neeko (carry, hex (1,3)) ever fight.
  - Every other champion can be held, bought and sold but never fights.
  - There are no traits (a K/DA 3★ is never fieldable), no item effects, no movement and no augments.
  - Board size does not add combat strength beyond those two hexes, so **levelling changes only shop odds and the XP bar**. A save-threshold start's XP option is therefore a shop-odds decision.
- **XP above level 9:** the 19.1 ruleset has no XP bar for 10→11. XP stops at level 10 and `buy_xp` is not listed there (shared engine change below).
- **Special rounds:** PvE monsters, loot and selection contents and order are constructed scenario inputs with provenance.
- **Calendar and economy:** the calendar layout and the economy values (interest, base income, streak gold, damage) are labelled assumptions (see `research/LOBBY_CALENDAR_4-5_TO_6-1.md`).
- **Planning order:** planning is interleaved, one action per turn, in seat order rotated per round. Real planning is simultaneous.
- **Opening shops:** these are constructed draws. Unlockable champions are not supported in the lobby.
- **Placements:** survivors at 6-1 are ranked provisionally by HP. Ghost fights are used when an odd number of seats is alive.

## Requested positions the roster cannot express

- **A pivot to a non-roster carry**, or to a second frontline, is impossible: the alternative is always another roster carry. Every keep-or-pivot start uses one.
- **A pivot toward a K/DA 3★** (Ahri or Neeko) cannot be fielded, so the generator never builds one.
- **"Save toward an XP threshold"** exists as a decision, but its payoff is limited to shop odds, as noted above.

## Shared engine changes (identified separately)

- **`tft_set19/lobby.py`:** the new `_add_xp` stops XP at a level with no sourced XP bar (level 10) and keeps the leftover XP; `legal_actions` lists `buy_xp` only where the bar is known; the auto-XP ledger entry carries a note when XP was not applied. Before this, buying XP to level 10 raised `UnresolvedRule` at the next XP gain. Existing outputs are unchanged: all reference replays are identical.
- **`tft_set19/cli.py`:** registers the `starts-*` subcommands.

No change to `episode.py`, the observation contract, `opponent_policies.py` or Codex's files.

## Integration for Codex

```sh
git fetch origin claude/intelligent-gates-xvlsxz && git checkout FETCH_HEAD -- tft-set19   # or merge the branch
cd tft-set19 && python -m tft_set19 starts-build --out corpus/coach-starts-v1 && python -m tft_set19 starts-validate corpus/coach-starts-v1
```

Then load `corpus/coach-starts-v1/development.json` for training and `corpus/coach-starts-v1/heldout.json` for the frozen-policy evaluation. Each entry's fixture goes through `load_lobby(manifest_dir / entry["fixture"])` and `Lobby(spec, gameplay_seed)`, and the coach acts from `Lobby.observation(seat)`. `starts/examples/{development,heldout}.json` checks the same interface without a build.
