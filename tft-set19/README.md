# tft-set19: shop, economy and combat experiments for TFT Set 19 (patch 19.1)

A TFT strategy research app, used offline. It answers two kinds of question:

* **Shop and economy (milestone 1):** from this exact spot, what is the chance I can actually buy the
  upgrade by a deadline, and how much gold will I have left? It compares several plans at once (roll at 7,
  save to roll at 8, pivot to a different upgrade).
* **Combat (milestone 2, [below](#combat-comparison-milestone-2)):** with the same frontline and opponent,
  how much does upgrading the carry from 1 star to 2 stars change the fight?

Training, a desktop UI and an overlay come in later milestones.

Use it for standalone practice and post-game review. Riot's game policy lists
dynamic in-match prescriptions among unapproved uses, so this is not an in-game
assistant. ([TFT game policy](https://developer.riotgames.com/docs/tft#game-policy))

* Ruleset: TFT patch **19.1** with Riot Data Dragon **16.23.1** snapshots, in `research/riot-16.23.1/`.
* Pure Python 3.10+ standard library. You need `pytest` only to run the tests.
* It needs no Riot login and no network access.

## Quick start

```bash
cd tft-set19

# The midgame experiment: 3 branches, base lobby + "3 more Ahri held by opponents"
python -m tft_set19 compare scenarios/midgame_ahri_syndra.json

# Change enemy holdings and rerun (no file edit needed)
python -m tft_set19 compare scenarios/midgame_ahri_syndra.json --variant base --add-opponents-held DA_19_Ahri=2
python -m tft_set19 compare scenarios/midgame_ahri_syndra.json --set-opponents-held DA_Syndra19=6 --reserve 0

# More trials, seed, JSON output, parallel workers (results identical for any worker count)
python -m tft_set19 compare scenarios/midgame_ahri_syndra.json --trials 200000 --seed 7 --workers 4 --json out.json

# Offline benchmark: one million trials per run
python -m tft_set19 compare scenarios/midgame_ahri_syndra.json --trials 1000000 --workers 4

# Tibbers quest end to end, plus its edge-case variants
python -m tft_set19 compare scenarios/tibbers_quest.json

# Ruleset validation, exact single-slot odds, exact enumeration, coverage table
python -m tft_set19 validate scenarios/*.json
python -m tft_set19 odds --champion DA_19_Ahri --level 7 --level 8
python -m tft_set19 odds --champion DA_19_Ahri --scenario scenarios/midgame_ahri_syndra.json
python -m tft_set19 exact tests/fixtures/tiny_exact_scenario.json --branch level_then_roll
python -m tft_set19 coverage

# Tests
python -m pytest -q
```

To get a `tft-set19` command instead of `python -m tft_set19`, run `pip install -e .`.

## The shipped midgame example

The scenario is `scenarios/midgame_ahri_syndra.json`. You hold a pair of Ahri (`DA_19_Ahri`, tier 4) and a pair of
Syndra (`DA_Syndra19`, tier 3) on the bench, with 3 free bench slots. You are level 7 with 52/60 XP and 40 gold. The
current shop has already been resolved: it offers Elise, Camille, Amumu, Braum and Garen, and nothing in it is
useful. Those five copies stay reserved until the next refresh.

| | |
|---|---|
| Phases | **now**, then combat, then **next round**. The deadline is the end of planning in "next round", before its combat. |
| Economy | **Fixture, not a full round-economy model.** At the next round start, every branch gets +5 gold and +2 XP, with no interest or streak. |
| Round-start order | opponent purchases, then income, then auto XP, then the **free shop** (0 gold). The free shop is drawn at the level held at that moment. |
| Reserve | Rolls and XP purchases never take gold below 10. Buying the upgrade may dip below it (`unit_purchases_respect_reserve: false`). |
| Rolling | Roll until hit, or until the next refresh would break the reserve. Stop if the target is visible but cannot be bought. |

The branches:

* **A_roll7_ahri**: stay at 7 and roll for the third Ahri now and again next round.
* **B_save_lvl8_ahri**: keep the gold now. Next round, after the free shop (drawn at level 7), buy XP to reach 8
  (54 + 4 + 4 = 62, so level 8 with 2 XP left over), then roll at level 8. Buying XP does not touch the existing shop.
* **C_roll7_syndra**: stay at 7 and roll for the third Syndra (the pivot), with the same timings and reserve as A.
* Variant **ahri_contested**: opponents hold 3 more Ahri. Everything else stays the same.

Real run: `compare scenarios/midgame_ahri_syndra.json --trials 20000 --seed 19`, 1 worker. The run measured 12.3 s
in total. The full output is in `examples/midgame_20k_seed19.txt`, with JSON alongside it.

| branch | P(buy) [95% Wilson] | P(see) | mean end gold | rolls $ | XP $ | units $ |
|---|---|---|---|---|---|---|
| A roll at 7, Ahri | 42.7% [42.0, 43.4] | 42.7% | 16.62 | 26.67 | 0.00 | 1.71 |
| B level 8, Ahri | 71.8% [71.2, 72.5] | 71.8% | 18.94 | 15.19 | 8.00 | 2.87 |
| C roll at 7, Syndra | 91.7% [91.3, 92.0] | 91.7% | 28.28 | 13.97 | 0.00 | 2.75 |
| A, Ahri contested | 30.2% [29.6, 30.9] | | | | | |
| B, Ahri contested | 55.4% [54.7, 56.1] | | | | | |
| C, Ahri contested | 91.7% [91.3, 92.0] | | | | | |

Offline benchmark, measured: the same scenario with `--trials 1000000 --seed 19 --workers 4` ran 6 runs of 1,000,000
trials (3 branches × 2 variants) in **149.6 s** total on a 4-core container. Per-run wall times were 19.8-34.3 s. The
estimates were A 43.1% [43.0, 43.2], B 71.8% [71.7, 71.9] and C 91.9% [91.9, 92.0]. Contested: A 30.2%, B 55.4%,
C 91.9%. See `examples/midgame_1m_seed19.txt` and `.json`. Re-running the 20,000-trial command with the final code
reproduced every number in `examples/midgame_20k_seed19.txt`; only the timing columns differed.

In this scenario P(see) equals P(buy). The 10-gold reserve is at least Ahri's price, so every sighting is
affordable. The tests and the tiny fixture include cases where the two differ.

**Why Ahri and Syndra have different odds.** The report prints the exact per-slot numbers at the next refresh:

* Ahri at level 7: 10% (tier-4 odds) × 8/128 (copies left of the tier-4 pool) = 1/160. At level 8: 3/160.
* Contested Ahri: 5/125, which gives 1/250 at level 7 and 3/250 at level 8.
* Syndra at level 7: 43% × 16/250 = 86/3125, about 2.75%. At level 8 her odds fall to 64/3125, because tier-3 odds drop to 32%.

The targets sit in different tiers with different level odds. They share their tier with different numbers of
champions and copies, have different bag sizes (18 vs 10), and cost different amounts (3 vs 4), so the same gold buys
a different number of shops.

**Why these odds cannot rank combat value.** These numbers only say how likely you are to acquire each unit. A
two-star 3-cost and a two-star 4-cost differ in stats, traits, items and board fit. Ranking them needs combat
simulation, which belongs to a later milestone.

## What is modelled

**Ruleset** (`rulesets/set19_patch19_1.json` + `tft_set19/ruleset.py`).

* Champions are keyed by Riot ID. Shop tier, purchase price and unlock requirements are stored as separate fields.
* Loading checks the SHA-256 of each snapshot file, then validates:
  * 94 champion IDs and 32 unlock IDs, each matched to a champion.
  * 11 distinct level rows, each summing to 100%.
  * The four seven-gold champions (Baron Nashor, Rakan, Smeech, Sona) are in shop tier 5 with 9 copies.
  * The per-price pool composition table from `research/SET_19.md`.
* The two Akalis keep separate IDs.
* Every numeric rule carries a source and an evidence status. A scenario may replace any rule through
  `mechanics_overrides`. The replaced rule is then labelled `scenario_override` and shown in every report.

**Shop** (`tft_set19/engine.py`).

* Each ordinary slot draws a tier from the level's odds. It then draws one eligible champion ID of that tier,
  weighted by remaining copies × weight multiplier.
* The offered copy is reserved, so later slots in the same shop see one fewer.
* A refresh releases unbought offers and draws again at the level held at that moment.
* A purchase moves the reserved copy from the shop to holdings exactly once. It debits the purchase price, which is
  7 for the seven-gold champions even though they use tier-5 odds.
* Refreshes, XP and unit purchases are debited and reported separately. A scheduled free shop costs 0.
* Two-star and three-star holdings count as 3 and 9 underlying copies everywhere.
* Buying the third copy combines at once, so it needs no free bench slot.
* For every champion at every step: pool + own shop offers + holdings + copies outside == bag size. The tests check
  this after shops, refreshes, purchases, sales and opponent purchases.

**Timeline.**

* Phase 0 is the planning phase in progress. Each later phase starts after a combat with the configured round-start
  steps.
* Each branch's `plan` lists `roll`, `buy_xp` or `buy_xp_to_level` actions per phase.
* The policy buys the target whenever it is offered and can be bought.
* The deadline is the end of planning in the last phase.

**Unlocks** (`tft_set19/quests.py`).

* Tibbers is the one quest modelled end to end:
  * The quest needs a 2-star or higher Annie holding at least 1 item, **on the board during a combat**. The
    unlock record is `requiresPostCombatUnlock` + `fieldInCombat`.
  * The unlock fires after that combat, once. The next roll (paid or free) reserves Tibbers in the **rightmost
    slot** when stock exists. You buy him at his real price of 3.
  * A benched Annie leaves the quest pending. Shops rolled during planning, before the combat, cannot offer him.
* For every other unlock, the scenario supplies the already-resolved eligibility: `player.unlocked`,
  `pending_guarantees`, or a phase's `resolved_unlocks`.
* Players who unlock the same champion share one stock: `lobby.other_unlockers` and `lobby.opponents_held`.

## Evidence status and approximations

See the [rule-by-rule source audit](research/SOURCE_AUDIT_19_1.md) for primary-source quotes and the [engineering audit](research/ENGINE_AUDIT.md) for reproduced defects and benchmark results.

| Rule | Value | Status |
|---|---|---|
| Tier odds, levels 1-11 | Riot table | **verified** from the snapshot |
| Bag size, tier 5 (incl. seven-gold) | 9 | documented for 19.1 |
| Unlockable copies = regular copies of its tier; shared by unlockers | yes | documented for 19.1 |
| Guarantee slot | rightmost, next roll | documented for 19.1 |
| XP 7 to 8 | 60 | documented (research notes) |
| Pass-decay floor / reset on purchase | 20% / yes | documented endpoint only |
| Competition reduction thresholds | 3 held, < 4 unlockers | documented; **multipliers undisclosed** |
| Bag sizes, tiers 1-4 | 30 / 25 / 18 / 10 | historical carry-forward (patch 14.15) |
| Refresh, XP purchase price, shop slots | 2 gold, 4 gold, 5 slots | historical Riot evidence |
| XP per purchase, bench capacity, item cap | 4 XP, 9, 3 | assumption |
| XP to leave levels 2, 3, 4, 5, 6 | 2, 6, 10, 20, 36 | historical carry-forward from 14.15 |
| XP to leave levels 8 and 9 | 68 each | historical carry-forward from the 18.2 mid-patch update |
| Release unbought offers before drawing | release-then-draw | assumption (override: `draw_then_release`) |
| Empty tier | redraw among stocked tiers | assumption |
| Guaranteed copy reserved before ordinary slots | yes | assumption |

Undocumented interactions are never filled in silently:

| Situation | Handling |
|---|---|
| Two guarantees waiting for the same roll | Explanation, unless `assumptions.simultaneous_guarantees = one_per_roll_in_listed_order` |
| Guarantee with no stock | Explanation, unless `assumptions.sold_out_guarantee = drop` or `keep_pending` |
| Special shop slots (Malzahar instruments) | Not modelled. Scenarios declare `special_shop_slots: "none"`; any other value returns an explanation |
| Pass-decay curve can affect the target | Automatic **assumption-based sensitivity run**: constant unlock weight 1.0 and 0.2. Or set `assumptions.pass_decay`, or give `unlock_weight_multipliers` |
| Competition reduction can affect the target | Runs without it and states which way that biases the result, unless `assumptions.competition_multiplier` is set |
| Missing XP threshold | Explanation naming the `mechanics_overrides` key to add |

Ordinary scenarios run without any of these.

## Scenario file reference

See `scenarios/midgame_ahri_syndra.json`. Every field below is editable.

* `player`: `level`, `xp`, `gold`, `bench_free_slots`, `unlocked`, and `holdings`. Each holding is
  `{champion, star, count, location: board|bench, items}`.
* `lobby`: `opponents_held`, `unseen_held` and `other_shops_reserved`. Each is a map of champion ID to an integer
  copy count or `{one_star, two_star, three_star}`. `other_unlockers` maps a champion to the number of other
  players who have unlocked it.
* `current_shop`:
  * `{offers: [ids or null], guaranteed?: id}` for an existing shop, whose offers are reserved.
  * `{generate_at_start: true}` for a fresh free shop at phase 0.
  * `null` for no shop on screen: the first shop is the next roll or free shop.
* `pending_guarantees`, `special_shop_slots`, `track_quests` (default: Tibbers).
* `timeline`:
  * `economy`: `{model: fixture}` uses each phase's `income`. `{model: base_plus_interest, base, interest_per_gold,
    interest_cap, streak_bonus}` is a partial economy model, labelled as an assumption.
  * `round_start_order`.
  * `phases`: each is `{label, income, auto_xp, free_shop, opponent_purchases, resolved_unlocks}`.
* `defaults` / per-branch settings: `min_gold_reserve`, `unit_purchases_respect_reserve`,
  `stop_rolling_when_target_unaffordable`, `lock_shop_when_target_unaffordable`.
* `branches`: each is `{name, description, target: {champion, owned_copies_goal}, plan: [{phase, do, max_rolls?,
  times?, level?}]}`. A zero-cost refresh override requires an explicit `max_rolls` on every roll action.
* `variants`: each is `{name, description, set: {deep merge}, add_opponents_held: {id: n}}`.
* `assumptions`: free-text statements about unseen holdings and opponent purchases before the deadline, plus the
  choices above.
* `mechanics_overrides`: e.g. `{"refresh_cost": {"value": 3, "note": "what-if"}, "xp_to_next_level": {"8": 80}}`.

Validation rejects the whole scenario and lists every problem it finds:

* unknown IDs, with a hint when a display name was used instead of an ID
* locked targets with no unlock path
* insufficient gold, for the units or for the XP plan
* impossible inventories: more copies than the pool, more units on board than the level allows, an over-full bench,
  a held unit that is not unlocked, star levels other than 1-3, or XP above the level threshold
* double-counted reservations: the shop and holdings together exceed the pool, a guarantee listed twice, or a
  guarantee both delivered and pending
* too little bench space

An exhausted target is a warning, and its result is P = 0.

## Combat comparison (milestone 2)

```bash
cd tft-set19
# One fight between two editable boards; --trace prints every attack, cast, target change and death
python -m tft_set19 fight boards/blue_taric1_ahri1.json boards/red_neeko2.json --seed 19 --trace
python -m tft_set19 fight boards/blue_taric1_ahri2.json boards/red_karthus3.json --seed 19 --trial 0 --trace-json fight.json
# 1-star vs 2-star Ahri in a fixed matchup: winner, duration and survivors, plus sensitivity runs
python -m tft_set19 upgrade matchups/ahri_upgrade_vs_neeko2.json --trials 2000 --seed 19
python -m tft_set19 upgrade matchups/ahri_upgrade_vs_karthus2.json
python -m tft_set19 upgrade matchups/ahri_upgrade_vs_karthus3.json
# Syndra: refuses and names the missing data (exit code 3), unless you supply it as a labelled assumption
python -m tft_set19 upgrade matchups/syndra_upgrade_vs_neeko2.json
python -m tft_set19 upgrade matchups/syndra_upgrade_vs_neeko2.json --assume DA_Syndra19.ad=40 --assume "DA_Syndra19.role=Magic Caster"
# What-ifs: --rule cast_time=0 | crit_damage=1.3 | first_attack=immediate ; --no-crit for a deterministic fight
```

**Sources.** Riot publishes no Set 19 unit stats, and CommunityDragon has no Set 19 unit files. Unit values
come from the League of Legends Wiki data module and OP.GG, captured on launch day, with a status on every
value. Rules come from Riot patch notes where possible, otherwise from the wiki or explicit assumptions.
[research/COMBAT_SOURCES_19_1.md](research/COMBAT_SOURCES_19_1.md) has every source, quote, gap and
approximation.

**Boards.** A board file lists one side's units by Riot ID, star, `row` (1 = front, 4 = back) and `col` (1-7
from that side's left). The engine refuses three kinds of board rather than guessing:
* one that needs movement: every target must stay in range
* one with a targeting tie that Riot's role priority does not break
* one with an active trait (traits are not modelled)

The shipped boards put Taric (1-star) in blue's front row and Ahri in blue's back row. One ranged red unit
sits in red's front row, adjacent to Taric and exactly 4 hexes from Ahri. Nobody moves and no trait is
active.

**What varies.** Only basic-attack crits vary (25% chance, 140% damage). Trial k gives each board position
its own crit stream seeded from (seed, k, side, row, col). The 1-star and 2-star fights in trial k read the
same streams, so the n-th attack from a position crits in both fights or in neither. With `--no-crit` every
fight is deterministic.

**Results** (2,000 trials per arm, seed 19; full output in `examples/combat_ahri_upgrade_vs_*.txt`):

| Opponent | Ahri | Blue wins | Mean duration | End state (mean HP left) | No-crit deterministic fight |
|---|---|---|---|---|---|
| Neeko 2-star | 1-star | 100% [99.8, 100] | 10.75 s | Taric 227/700, Ahri untouched | blue wins at 12.06 s, Taric 218 HP |
| Neeko 2-star | 2-star | 100% [99.8, 100] | 10.15 s | Taric 230/700, Ahri untouched | blue wins at 10.21 s, Taric 250 HP |
| Karthus 2-star | 1-star | 100% | 14.66 s | Taric alive in 12% of trials; Ahri 720/850 | blue wins at 13.85 s, Taric 3.6 HP |
| Karthus 2-star | 2-star | 100% | 10.21 s | Taric alive in 12% of trials; Ahri 1524/1530 | blue wins at 10.21 s, Taric 3.6 HP + 275 shield |
| Karthus 3-star | 1-star | 0% [0, 0.2] | 15.02 s | Karthus 751/1782 left | red wins at 15.50 s, Karthus 788 HP |
| Karthus 3-star | 2-star | 0% [0, 0.2] | 15.50 s | Karthus 331/1782 left | red wins at 15.50 s, Karthus 391 HP |

In these three matchups the upgrade never changes the winner, under the default rules or any sensitivity
variant. It changes how the fight goes:
* against Neeko it ends the fight 0.6 s sooner
* against Karthus 2-star it ends 4.5 s sooner, and Ahri takes 124 less damage
* against Karthus 3-star it deals 420 more damage before losing

In the close fight (`examples/fight_ahri2_vs_karthus3_seed19_trace.txt`), 2-star Ahri's third cast leaves
Karthus at 302 HP at 14.91 s. Karthus's next Requiem resolves at 15.50 s for 714 damage and kills her at
634.6 HP, before her fourth cast.

**Tests.** `tests/test_combat.py` covers:
* a hand-calculated duel: 1-star Ahri against a test dummy, with exact cast times, HP after each hit, mana
  lock, overflow and a 14.9118 s kill
* star scaling
* tank mana from damage and Taric's shield
* Ahri's fox-fire growth into the flow state
* Neeko's three streams and Karthus's recast
* targeting role priority, plus refusal of ties, movement and active traits
* Syndra's missing data, and her assumption-labelled run
* shared crit streams, reproducibility and the CLI

## Statistics and reproducibility

* Trials run in fixed chunks of 2,000. Chunk *k* uses `random.Random(sha256("tft-set19|seed|k"))`. Every
  accumulated quantity is an integer, so a given seed produces identical numbers on 1 or N workers.
* All branches and variants use the same random streams (common random numbers). Each run is unbiased on its own,
  and differences between runs come from the plans and inputs rather than from luck. Each slot draw consumes
  exactly two random numbers, so giving opponents more Ahri leaves the Syndra branch's results unchanged.
* The purchase probability is reported with a 95% Wilson score interval, and means come with standard errors.
* Each report records the patch, Data Dragon version, scenario path and SHA-256, seed, trials per run, workers,
  measured runtime per run and in total, the Python version, every rule used with its evidence status, and every
  mechanics override.
* **Exact results.**
  * `odds.slot_probability` gives closed-form per-slot probabilities as `Fraction`s.
  * `exact.exact_branch` enumerates every random choice path of the real engine with exact weights, which is
    feasible for tiny scenarios.
  * Hand-derived formulas in the tests check the mechanics independently of the engine.
* **Declared tolerance:** a sampled proportion or mean must be within 4 standard errors of the exact value.

## Tests (`python -m pytest -q`)

* The fresh-slot check: 13 natural four-costs equally stocked, no four-cost unlocks, no holdings. Ahri's odds are
  exactly 1/130 (0.10/13) at level 7 and 3/130 (0.30/13) at level 8. This is verified analytically and by
  enumerating the engine's own draw.
* The owned-pair fixture, run separately, gives 1/160 and 3/160.
* Locked Tibbers has zero ordinary probability, and the engine never offers him.
* Tibbers with a benched Annie: the quest stays pending. With Annie fielded: one rightmost offer on the next roll,
  at price 3, fired once, and never before combat. A 1-star or itemless Annie does not qualify.
* Legendary pools hold 9 copies, including the seven-gold units.
* Removing target copies never increases the exact one-slot probability. An exhausted target can never appear.
* Two unlockers share one stock count. Copies are conserved through shops, refreshes, purchases, sales and
  opponent purchases.
* A target that is visible but unaffordable is counted as seen and not bought. With a shop lock it is bought after
  the next income.
* Refresh at the reserve boundary, naturally refreshed (free) shops and the free-shop order, the 7-to-8 XP
  boundary, and buying XP while leaving the existing shop intact.
* Same-seed reproducibility across worker counts.
* A hand-derived case with two slots, refreshes and an unaffordable sighting. Release-order formulas. A tiny
  four-champion fixture enumerated exactly and compared with sampling.
* Validation errors for every category above, plus the CLI end to end.

## Layout

```
tft-set19/
  research/                 SET_19.md, SHOP_EDGE_CASES.md, riot-16.23.1/*.json (bundled snapshots)
  rulesets/                 set19_patch19_1.json  (files, hashes, expectations, rules + evidence)
  scenarios/                midgame_ahri_syndra.json, tibbers_quest.json
  combatdata/               set19_units.json (unit values + source status), set19_rules.json (combat rules + evidence)
  boards/, matchups/        editable fight boards and 1-star vs 2-star matchups
  research/combat-19.1/     launch-day extracts of the wiki and OP.GG Set 19 unit records
  examples/                 real runs (text + JSON)
  tft_set19/                ruleset, scenario, holdings, quests, engine, odds, exact, montecarlo,
                            coverage, experiment, report, cli
  tft_set19/combat/         data, board, sim (event-driven fight engine), compare, cli
  tests/                    pytest suite + tiny synthetic ruleset fixture
```
