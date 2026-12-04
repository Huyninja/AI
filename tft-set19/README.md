# tft-set19: shop, economy and combat experiments for TFT Set 19 (patch 19.1)

The [first head-to-head comp tournament](research/COMP_TOURNAMENT_V1.md) compares six completed boards, trains a CUDA matchup predictor, and checks its pick on 30,720 fresh simulated fights.

The headless coach can choose an opening at 4-5 and reconsider at 5-1. See the [paired evaluation on 48 fresh starts, training commands and replay examples](research/TWO_STAGE_COACH.md).

An opt-in Giant's Belt pilot and the v3 coach training data (192 train, 48 validation and 96 blind starts) are described in [the v3 simulator note](research/COMPONENT_SIMULATOR_V3.md).

A TFT strategy research app, used offline. It answers three kinds of question:

* **Shop and economy (milestone 1):** from this exact spot, what is the chance I can actually buy the
  upgrade by a deadline, and how much gold will I have left? It compares several plans at once (roll at 7,
  save to roll at 8, pivot to a different upgrade).
* **Combat (milestone 2, [below](#combat-comparison-milestone-2)):** with the same frontline and opponent,
  how much does upgrading the carry from 1 star to 2 stars change the fight?
* **Decision advisor (milestone 3, [below](#decision-advisor-milestone-3)):** from one starting position,
  which shop plan gives the best chance to win the next fight against a known opponent, and what does each
  plan gain or give up in gold and fight time?

Training, a desktop UI and an overlay come in later milestones.

Use it for standalone practice and post-game review. Riot's game policy lists
dynamic in-match prescriptions among unapproved uses, so this is not an in-game
assistant. ([TFT game policy](https://developer.riotgames.com/docs/tft#game-policy))

* Ruleset: TFT patch **19.1** with Riot Data Dragon **16.23.1** snapshots, in `research/riot-16.23.1/`.
* Pure Python 3.10+ standard library. You need `pytest` only to run the tests.
* It needs no Riot login and no network access.

### Scouting in the training lobby

From `tft-set19/`, replay a coach scouting an opponent on either side of a round transition.

```bash
python -m tft_set19.scouting lobbies/ahri_lobby_4-5.json examples/scouting/ahri_contest.json --seed 115
```

At 4-5, seat 6 has one 1★ Ahri on its board and another on its bench. After the coach holds, its 4-6 observation still shows the 4-5 sighting. Scouting seat 6 again reveals a 2★ Ahri and an empty bench.

Training code can wrap a lobby fixture with `ScoutingEnv(spec, seed)`, read `observation()`, and pass normal coach actions or `{"type": "scout", "seat": 6}` to `step()`. Scouting takes no turn in this training environment. The coach sees which opponents are alive. Each requested sighting records board and bench champions, stars, item counts, the named pilot component when known, level and HP. The stage and coach action count timestamp the sighting. Opponent shops, exact gold, XP and the shared pool stay private. A save replays the command prefix to reconstruct what the coach knew.

For matched training experiments, set `scouts_per_decision=0` to disable scouting or `1` to allow one inspection before each ordinary coach action. The default allows unlimited inspections. The CLI accepts the same training parameter as `--scouts-per-decision`.

To scout full-board positions, run the following replay.

```bash
python -m tft_set19.scouting lobbies/full_board_dev_4-5.json examples/scouting/ahri_contest.json --seed 19 --scouts-per-decision 1
```

Each fielded unit carries its hex in its owner's frame, with row 1 at the front. Bench units have no hex. At 4-5, seat 6 shows Ahri on [4, 4] and a second copy on its bench. At 4-6, scouting again reveals both copies on the board, at [4, 4] and [4, 5].

`decision_actions(view)` builds the policy's candidates directly from its observation. It includes ordinary lobby actions and affordable inspections of opponents it can still learn about this decision. If an action reaches an unsupported fight, `step()` raises `ScoutingCombatRefused` and restores the previous coach decision. Exclude that rollout from outcome labels.

### Running a policy against seven simulated seats

```bash
python -m tft_set19.rollouts lobbies/full_board_dev_4-5.json --seed 19 --policy scout-hold --stop-before 4-6 --record decisions.json
```

Call `run_episode(spec, seed, policy)` from Python. The policy receives its detached player observation and a list of currently legal choices. It returns one integer index. The CLI provides hold-only and scout-then-hold controls. In the example the coach inspects one opponent and holds, reaching 4-6 at 26 HP before making its next choice. With `record=True` the output includes the observation used for every choice, its index, the selected action and whether it was applied. The seed and fixture identifiers are outside the policy inputs.

Only a winner or eliminated coach has a final placement. A living coach at the end of the fixture is labelled `cutoff_alive`. An explicit planning stop is labelled `planning_checkpoint`. An unresolvable fight is labelled `unsupported` and the attempted action is recorded as unaccepted. All three have a null placement. Training can use these distinctions when selecting examples for a placement objective.

### Running independent policies in the same lobby

```bash
python -m tft_set19.arena lobbies/full_board_dev_4-5_to_5-1.json --seed 19 --policy scout-hold --stop-before 5-1
```

`run_arena(spec, seed, policies)` takes a mapping from seat number to a policy with the same inputs as `run_episode`. Supply the coach and any of the seven other seats. The fixture's scripts play the remaining seats. Each policy sees its own shop, holdings, legal actions and last-seen scouting information. Give recurrent policies separate memory per seat. The eight seats share the shop pool, planning turn order, pairings and fight resolver.

For stepwise training, `PolicyArena.actor` names the seat to call. Pass that policy's index from `decision_actions(arena.observation())` to `arena.step(seat, index)`. At the end, `arena.result()` contains each seat's HP, actual placement when known, and the reason play stopped. A surviving player at a planning checkpoint, fixture boundary, safety limit or unsupported fight has a null placement. The optional `record=True` parameter of `run_arena` records a separate observation and action history for every controlled seat.

### Comparing a decision policy across seats

For training policies that remember their own fights, enable `observe_fights=True` in `PolicyArena`, `run_arena`, `ScoutingEnv` or `run_episode`. Each policy then sees the HP and elimination status of all seats and a dated list of its own completed PvP fights, including the opponent's fielded starting units, their hexes, and its own result. Coordinates use the opponent's side of the board. A player facing a ghost remembers that board. The donor remembers the fight that actually counted for its own HP. A scouting action remains necessary to inspect an opponent's bench. Old combat and scouting observations retain their timestamps when an opponent repositions.

```bash
python -m tft_set19.rollouts lobbies/full_board_dev_4-5_through_stage6.json --seed 970000 --policy scout-pivot --stop-before 5-1 --record scouting-decisions.json
```

The two development controls `scout-commit` and `scout-pivot` inspect one opponent per planning round when the budget allows. They look at a previously unseen opponent first, then the opponent whose last inspection is oldest. Both see the same permitted fields. The first script continues its Ahri plan. The second switches to the existing fast-leveling script when it owns fewer than two Ahris and its recent sightings contain at least three opposing copies. The threshold is a test policy. It uses public sightings from this planning round or the most recently observed PvP round. A combat board supersedes an earlier scouting view of that seat and leaves its bench unknown. The experiment measures responses to simulated observations. Human opponent preferences have yet to be calibrated.

### Paired comparisons

```bash
python -m tft_set19.seat_comparison lobbies/full_board_dev_4-5_to_5-1.json --candidate seat6_ahri_contest --first-seed 983000 --seeds 32 --workers 4 --stop-before 5-1 --json paired.json
```

Each policy plays each starting seat on the same seed against the same seven opponents. When the fixture's coach is outside the focal seat it holds in both arms. The report includes the result for every seat and seed, unsupported pairs, changes in survival and remaining HP, and bounds on placement. An eliminated player has an exact rank. A survivor with five places open has possible rank 1–5. Comparing these intervals can prove a placement improvement before the game ends, or leave the comparison unresolved. Refusals include a diagnostic fight and reason outside all player observations.

On seeds 983000–983031, the Ahri-contest script survived to 5-1 in six cases where holding failed. Of 256 pairs, 245 reached the comparison horizon in both arms. Eleven candidate runs reached unsupported combat. Among the comparable pairs, 44 had equal known ranks and 201 had unresolved rank differences. This experiment measures a scripted policy in one development fixture.

### Playing a late-game lobby to elimination

```bash
python -m tft_set19.arena lobbies/full_board_dev_4-5_through_stage6.json --seed 970000 --controlled 0
```

This fixture continues from the same 4-5 state through a maximum of 6-7. The seven scripts keep playing after the coach is eliminated. On seed 970000 the coach finishes fourth at 5-5, and seat 1 wins at 6-1 with 55 HP. On seed 19 the coach finishes third at 5-3 and seat 1 wins at 6-2. The fixture records each placement at elimination or victory. If several players survive to the 7-1 cutoff they keep null ranks. The later PvE rewards, selection picks and calendar pattern are declared scenario assumptions.

When comparing two policies, an unresolved fight between other players preserves any focal placement already earned. The summary reports bounds both for the comparable pairs and across all requested pairs, including the possible ranks of surviving players at a refusal. The K/DA three-star trait experiment can be enabled with `--experimental-kda-three agreement` in `seat_comparison`. [Trait evidence and replay commands](research/KDA_THREE_19_1.md).

For a longer paired evaluation, save one verified shard for each seed. Repeating the command resumes from the completed shards. The manifest records the compiled lobby state, combat profile, policy code and simulator versions, as well as the result for each starting seat.

```bash
python -m tft_set19.seat_sweep lobbies/full_board_dev_4-5_through_stage6.json --baseline seat2_fast8 --candidate seat6_ahri_contest --experimental-kda-three agreement --first-seed 984000 --seeds 512 --workers 4 --cache sweep-cache --output sweep.json
```

The 512-seed experiment produced 4,096 paired comparisons. The Ahri policy placed better in 201, worse in 689 and tied in 3,044. Sixteen comparable pairs had overlapping rank intervals and 146 pairs had an unsupported outcome for an unplaced focal player. Across all requested pairs, the fast-leveling policy finished ahead by 0.035 to 0.237 places on average, allowing every unresolved result its entire feasible rank range. The effect changed direction across the eight starting boards. The interval describes missing final placements on this fixture. [Per-seat results and exact revision](research/TERMINAL_POLICY_COMPARISON.md).

The full-board calendar, arena, rollouts and policy comparisons accept `--player-damage flat_survivors`.
In this mode a lost PvP fight costs the stage's existing base damage plus one HP per surviving enemy champion.
At stage 4, for example, two surviving 2★ enemies cost 9 HP. The original development fixtures charge 11 HP
in that case. The mode is recorded as a historical carry-forward. Riot described this calculation in 16.1.
Two Set 19 losses match the predicted totals, 9 HP with two surviving enemies and 8 HP with one. Their star
levels remain unknown. [Launch footage observations](research/rounds-19.1/survivor-damage-observations.json).
[Riot's player-damage rules](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-16-1/).

### Choosing from shared offers at 5-4

```bash
python -m tft_set19.rollouts lobbies/full_board_dev_4-5_to_5-5.json --selection-draft lobbies/selection_draft_dev.json --seed 970000 --policy pick-belt --stop-before 5-5 --record choices.json
```

At the selection round, each surviving policy sees the remaining public offers and earlier picks. The action mask allows a pass or one available slot whose champion fits the player's holdings. A successful pick takes one copy from the shared pool and puts any attached component on that player's item bench. The copy can immediately complete an upgrade. Every remaining seat then sees the reduced selection. Passing costs nothing. The round grants no entry income, refresh or scouting opportunity. Planning resumes at 5-5. The offer list, priority by lower HP with ties ordered by seat, and full-bench treatment are scenario assumptions.

All eight seats can use the same interface through `arena`. The example policies `pick-first` and `pick-belt` hold during planning. At selection they take the first legal offer or prefer the legal offer with a component, respectively. Existing economic scripts take the first legal offer. Fixtures with preset picks retain their original behavior.

### Comparing policies across starting boards and economies

The opening benchmark can also rotate eight starting boards and eight economic situations independently. Each physical seat plays every board with every economy once across 64 layouts. Holdings, hexes, equipment, bench space and any fixed opening shop move together. HP, level, XP, gold and streak move as a second group. Script identities, the coach seat, the scenario's future rewards and the calendar stay assigned to their original seats. Fresh opening shops still draw against the shared pool at the assigned level.

```bash
python -m tft_set19.arena lobbies/full_board_dev_4-5_through_stage6.json --opening-case 12 --controlled 0 --seed 988000
python -m tft_set19.opening_benchmark lobbies/full_board_dev_4-5_through_stage6.json --baseline seat2_fast8 --candidate seat6_ahri_contest --experimental-kda-three agreement --first-seed 988000 --seeds 8 --workers 4 --cache opening-cache --output opening-results.json
```

The second command plays 8,192 episodes across the 64 layouts using eight shared gameplay seeds, with both scripts playing all eight seats. The output groups the same paired results three ways, by physical seat, starting board and starting economy. The manifest records the compiled state and shard digests for each layout. Rerunning the command reads intact shards from the cache. The design measures a controlled rearrangement of one development fixture.

The December 4 experiments compare placement across openings, scouting choices, the Ahri update and alternate player-damage rules. [Results, limits and reproduction commands](research/EIGHT_SEAT_SIMULATOR_CHECKPOINT.md).

### Moving and swapping fielded units

Set `formation_actions` to `all_hexes` on a full-board fixture or pass the option below. A bench unit can take any empty hex while below the level cap or exchange with an occupied hex. At the cap, fielding requires an exchange. Two distinct fielded units can swap places directly, including when the bench is full. The item follows its holder. Each change costs zero gold and takes one simulated planning turn. These are training action and turn-order choices.

```bash
python -m tft_set19.lobby_full_board positioning --formation-actions all_hexes --placements examples/lobby_full_board/swap_front_carry.json
```

The example exchanges frontline Taric with backline Ahri. Over 64 paired 4-5 fights, each formation won 50. The individual winner changed four times, twice in each direction. The coach's HP loss differed in seven fights. The comparison checks opponent formations at the moment of combat, including the ghost donor when present.

### Settling a lobby fight when Xayah reduces armor below zero

```bash
python -m tft_set19.lobby_armor examples/lobby_armor/blue.json examples/lobby_armor/red.json --seed 804197262 --floor agreement --song agreement
```

The strict evidence profile reports a missing armor floor when physical damage first needs the value. Set `--experimental-xayah-floor agreement` on an arena, rollout, calendar or policy comparison to continue an affected fight under the two existing hypotheses. Each replay uses the same boards and seed. Agreement requires the same winner and the same surviving star levels on both sides. The representative trace identifies which rule produced its event times and HP values. When K/DA is also active with an uncertain second mana discount, the resolver checks all six combinations if a song arm needs the armor rule. Unrelated refusals keep their original cause.

In the example, both armor rules yield a red victory at 19.0667 s with four 1-star and four 2-star units alive. In a second test, replacing the red Annie with a 2-star Ahri activates the uncertain song. The six replays disagree on settlement. The simulator withholds a winner in that case. The negative-armor formula comes from League of Legends and is treated as a hypothesis for TFT. [Existing Set 19 source review](research/combat-19.1/xayah_armor_floor_evidence.json).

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
# Syndra uses her launch-build 1-star AD of 30 and Magic Caster role
python -m tft_set19 upgrade matchups/syndra_upgrade_vs_neeko2.json
# What-ifs: --rule cast_time=0 | crit_damage=1.3 | first_attack=immediate ; --no-crit for a deterministic fight
```

Unit data combines the launch-day wiki and OP.GG snapshots with champion cards transcribed from Windows build
`19.1.0.6056524`. Riot's launch manifest identifies the build. The published cards supply Ahri's base attack
speed of 0.80 and Syndra's one-star AD and role. Each disputed field records its sources. The timing audit
includes frame measurements from pre-release footage. [Combat sources and assumptions](research/COMBAT_SOURCES_19_1.md)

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

Each row uses 2,000 paired trials at seed 19 with 1-star Taric in front. Times are mean simulated seconds.
The saved reports include end-state HP, no-crit references and one-at-a-time sensitivity runs.

| Carry and opponent | Wins at 1★ / 2★ | Time at 1★ / 2★ | Effect of upgrading the carry |
|---|---:|---:|---|
| [Ahri vs Neeko 2★](examples/combat_ahri_upgrade_vs_neeko2.txt) | 2,000 / 2,000 | 10.84 / 10.44 s | Taric and Ahri survive every trial. |
| [Ahri vs Karthus 2★](examples/combat_ahri_upgrade_vs_karthus2.txt) | 2,000 / 2,000 | 15.21 / 10.50 s | Ahri loses 532 less HP on average. |
| [Ahri vs Karthus 3★](examples/combat_ahri_upgrade_vs_karthus3.txt) | 0 / 0 | 15.02 / 15.50 s | Karthus takes 598 more damage on average. |
| [Syndra vs Neeko 2★](examples/combat_syndra_upgrade_vs_neeko2.txt) | 2,000 / 2,000 | 10.97 / 7.88 s | Taric finishes with 70 more HP on average. |

In the seed-19 trace, Ahri 2★ and Karthus 3★ both resolve spells at 15.50 s. The simulator's tie rule
applies Ahri's fox-fires first, leaving Karthus at 302 HP. Requiem then kills Ahri.
[Full fight trace](examples/fight_ahri2_vs_karthus3_seed19_trace.txt)

**Tests.** `tests/test_combat.py` covers:
* a hand-calculated duel: 1-star Ahri against a test dummy, with exact cast times, HP after each hit, mana
  lock, overflow and a 15.5 s kill
* star scaling
* tank mana from damage and Taric's shield
* Ahri's fox-fire growth into the flow state
* Neeko's three streams and Karthus's recast
* targeting role priority, plus refusal of ties, movement and active traits
* Syndra's default run, unresolved bounce targeting, missing-field errors and explicitly labelled overrides
* shared crit streams, reproducibility and the CLI

## Decision advisor (milestone 3)

```bash
cd tft-set19
python -m tft_set19 advise decisions/midgame_ahri_syndra.json --trials 20000 --seed 19
python -m tft_set19 advise decisions/midgame_ahri_syndra.json --variant ahri_contested --json advise.json
```

The advisor connects the shop simulator to the combat simulator. For every lobby variant, plan and trial k:

1. It runs the plan's shop branch from the scenario. These are the same streams as `compare`, so the upgrade
   rates match `compare` for the same seed and trial count.
2. It fields the plan's **hit board** if `TrialOutcome.bought` is true and its **miss board** otherwise.
   Seeing the unit without buying it, whether for lack of gold or reserve, counts as a miss.
3. It fights the fixed opponent immediately after the scenario deadline, using combat crit stream k. That is
   the same stream as `fight --trial k`.

The shop and combat streams are seeded from different material, so they are independent. Every plan and lobby
uses combat stream k for trial k, so competing plans get the same combat luck. Fights are cached per
(board, k). A cached result is reused only for the same board on the same combat stream, so each trial is one
independent sample, and the 95% intervals use the number of trials. Paired differences between plans use the
shared trials.

**The decision file** (`decisions/midgame_ahri_syndra.json`) names five things, all editable:
* the scenario and its lobby variants
* a `scenario_patch` that keeps the fixture consistent: every fielded unit is one of the player's held
  copies, and the opponent's fielded units are listed in `opponents_held`
* the opponent board
* the objective
* for each plan, its shop branch and its hit and miss boards

The advisor refuses a fixture that fields copies the player would not hold after that outcome. It also refuses
an opponent whose fielded copies are missing from the shared pool. Unknown enemy shops stay unknown: they reserve
and buy nothing.

**The shipped example** is level 7, 52/60 XP and 40 gold, with a pair each of Ahri and Syndra. Taric 1-star is
the frontline, and Karthus 2-star is the opponent.
* **A:** roll at 7 for Ahri. Fields Ahri 2-star on a hit, Ahri 1-star on a miss.
* **B:** save, level to 8, then roll for Ahri. It uses the same boards as A, so A vs B isolates the effect of
  levelling on the shop. The extra level-8 slot gets no combat credit.
* **C:** roll at 7 for Syndra and pivot only on Syndra 2-star. The fallback is declared before simulation: on
  a miss it keeps playing Ahri 1-star.

The full output is in `examples/advise_midgame_ahri_syndra_20k_seed19.txt`, with JSON alongside it. Run: 20,000
trials per plan per lobby, seed 19, 41.3 s measured.

| Lobby | Plan | Upgrade | Win next fight [95% CI] | Gold left | Fight s |
|---|---|---|---|---|---|
| base | A | 42.7% | 100% [99.98, 100] | 16.6 | 13.17 |
| base | B | 71.8% | 100% [99.98, 100] | 18.9 | 11.82 |
| base | C | 91.7% | 100% [99.98, 100] | 28.3 | 10.50 |
| Ahri contested | A | 30.2% | 100% [99.98, 100] | 14.8 | 13.74 |
| Ahri contested | B | 55.4% | 100% [99.98, 100] | 16.6 | 12.57 |
| Ahri contested | C | 91.7% | 100% [99.98, 100] | 28.3 | 10.50 |

Every board in this example beats Karthus 2-star in every trial. The verdict therefore says win probability
cannot separate the plans, and it moves to the trade-offs. C keeps the most gold (28.3, versus 18.9 for B and
16.6 for A) and ends the fight fastest (10.5 s). B reaches level 8 but spends 8 gold on XP. A has the lowest
upgrade chance. When boards do differ, the verdict ranks plans by win probability with paired 95% intervals,
not by upgrade odds. `tests/test_advisor.py` includes a case where C upgrades most often but B wins most often.

**Objective.** This is one fight against one specified opponent. It does not estimate placement, later rounds,
or the strongest comp for the season.

**Tests** (`tests/test_advisor.py`):
* fixture consistency, including three rejected fixtures
* the shop half matching `compare` exactly
* a guaranteed hit
* an unaffordable offer, which counts as a miss
* a missed Syndra pivot fielding Ahri 1-star
* reproducibility
* a hand-checkable case: with P(upgrade) = 0.51, the hit board cannot win and the miss board always wins, so
  P(win) = 0.49
* verdicts that rank by win probability
* the CLI

### Live timing profile (19.1 launch footage)

`--timing-profile live` (on `fight`, `upgrade` and `advise`) makes an ordinary Karthus Requiem land 0.90 s after its
mana spend. That interval was measured on launch footage. The attack lock, mana lock and on-kill recast keep their
original assumptions. The Ahri, Neeko and mana-regeneration observations are recorded but not applied.
`advise-timing` runs decisions under both profiles, paired by trial, and prints the recommendation table:

```bash
python -m tft_set19 advise-timing decisions/midgame_ahri_syndra.json decisions/constructed/hold_vs_roll_karthus2.json decisions/constructed/hold_vs_roll_karthus3.json decisions/constructed/hold_vs_roll_neeko2.json --trials 20000 --seed 19
```

Result: 0 of 8 recommendations changed. See
[research/combat-19.1/live-timing-19.1.md](research/combat-19.1/live-timing-19.1.md) for the evidence, the
event-by-event trace and the closest case (Karthus 3-star).

### Roll for the upgrade or hold gold (Taric 3-star opponent)

With the shipped opponents, rolling never changes the next fight: every board wins every fight or loses every fight. Against a lone Taric 3★ (`boards/red_taric3.json`), Taric + Ahri 1★ never wins, and the same hexes with Ahri 2★ win 47.5% of fights.

`decisions/ahri_third_copy_vs_taric3.json` compares holding gold with rolling down to 10 gold for the third Ahri:
- across starting gold of 10, 12, 14, 20, 30 and 50
- with 0, 3 or 6 Ahri held by opponents, plus a sold-out bag

`decisions/ahri_third_copy_control_vs_neeko2.json` is the control, against an opponent the 1★ board already beats.

New `advise` options:
- `--markdown` writes one row per lobby.
- `--confirm-seed` re-runs close lobbies at an independent seed.
- `--show-trial K` prints one replayable trial.

```bash
python -m tft_set19 advise decisions/ahri_third_copy_vs_taric3.json --trials 20000 --seed 19 --timing-profile live --confirm-seed 2026 --show-trial 40
```

Rolling wins whenever a refresh is affordable and a copy is left. Holding wins only at the reserve, with an empty bag, or in the control.
See [research/combat-19.1/roll-vs-hold-taric3.md](research/combat-19.1/roll-vs-hold-taric3.md).

### Dated balance versions (December 2 Ahri change)

`combatdata/set19_balance.json` holds two dated versions of 19.1. `--balance` selects one in `fight`, `upgrade`,
`advise` and `advise-timing`:
- `19.1-launch` (default): the launch data every earlier replay used. A launch output is unchanged and carries no
  `balance` field.
- `19.1-2026-12-02`: Riot's December 2 mid-patch line "Ahri Foxfire Damage: 28/42 AP → 27/40". Ahri's
  `foxfire_damage` becomes 27/40/400. The 3-star 400 keeps its launch provenance. Ordinary and split (flow) fox-fires
  change; the heart does not. Outputs carry `balance`, `effective` and `balance_sha256`, and the advisor's fight cache
  is keyed by them.

The full-board lobby, policy arena, rollouts and seat benchmarks also accept `--balance 19.1-2026-12-02`.
Their dated combat profile derives Ahri's unit record from this same balance change. The remaining unit data and
combat rules come from the launch board profile. Historical profile names continue to select launch values.
An eight-player result records the effective date and hash of the dated change. The standalone full-board
equivalent is `--profile flex-v2-board-dec02`. The K/DA and Xayah experimental fight commands also accept
`--balance` so the same dated fight can be reproduced outside its lobby.

```bash
python -m tft_set19 fight boards/blue_taric1_ahri2.json boards/red_karthus3.json --seed 19 --balance 19.1-2026-12-02
python -m tft_set19.balance_compare   # writes examples/balance_2026_12_02 (about 5 minutes)
python -m tft_set19.arena lobbies/full_board_dev_4-5_through_stage6.json --controlled 0 --seed 970000 --balance 19.1-2026-12-02
```

With identical seeds, boards and budgets, [the comparison](examples/balance_2026_12_02/report.md) finds:
- **Ahri upgrade comparisons:** no winner changes in any of the 12,000 paired trials. Karthus 3★ keeps 37 more HP
  on average against Ahri 2★.
- **Roll or hold vs Taric 3★:** no recommendation changes in 38 lobby runs (seeds 19 and 2026). Rolling gains slightly,
  because Ahri 2★ wins more often: 9,479 → 9,646 of 19,975 fights at seed 19. Every loss that became a win had one
  fewer Taric shield, since less damage means less mana for Taric. That direction rests on the carried-forward
  mana-from-damage rule.
- **Control vs Neeko 2★:** exact ties on win in all 12 lobby runs under both versions.

### Tank mana from damage (experimental check)

[`research/combat-19.1/tank_mana_evidence.json`](research/combat-19.1/tank_mana_evidence.json) records the evidence for
each part of the rule separately, with the date it applies from (the 1% pre term from Riot 11.9, 2021-04-27; the 3%
post rate from 14.23). None is restated for 19.1, so each is carried forward. `python -m tft_set19.tank_mana` (about
11 minutes) writes [examples/tank_mana](examples/tank_mana/report.md). The run includes:
- a hand example checked in both engines, including the hit that breaks a self shield and the hit after it;
- the seed 19, trial 572 Taric threshold, with Taric's mana read from the engine at Ahri's final cast;
- four explicitly experimental variants, each changing one factor: self-shield mana lock, damage overflow discarded,
  no 1% pre-mitigation term, no cap.

Launch and dated balance outputs are unchanged. Matched fights whose winner changes (of 80,000 per variant): 20,843
for the self-shield lock, 20,843 for dropping the 1% term, 92 for discarding damage overflow, 0 for removing the cap.
None changes the coach's recommended plan in any of the 19 lobbies. A reduced budget
(`--trials N --out DIR`) compares against a baseline computed at the same trials and seed.

## Headless episode (4-5 to entry to 4-7)

`episode` plays one scripted two-round episode from the Ahri pair vs Taric 3★ fixture. The player chooses one legal action at a time (hold, refresh, buy, buy XP, lock or unlock). The fielded board is derived from the holdings, both rounds are fought with the combat engine, and each round is settled with a traceable, idempotent record. Every settlement value is a labelled assumption.

`episode-compare` runs hold and roll paired by episode. `rounds-observed` replays Codex's 19.1 launch observations through the episode code (XP purchases, paid refreshes, HP paths and four round boundaries). `economy-observed` checks a generic recorded economy transition separately from the episode.

```bash
python -m tft_set19 episode episodes/ahri_pair_vs_taric3_4-5_to_4-6.json --policy roll --episode 1
python -m tft_set19 episode-compare episodes/ahri_pair_vs_taric3_4-5_to_4-6.json episodes/ahri_pair_vs_taric3_4-5_to_4-6.json:ahri_contested episodes/ahri_pair_control_vs_neeko2_4-5_to_4-6.json --episodes 2000 --seed 19
```

See [research/EPISODE_4-5_TO_4-6.md](research/EPISODE_4-5_TO_4-6.md).

## Eight-seat lobby (4-5 to entry to 4-7)

`lobby` runs eight seats against one shared pool. Seat 0 is the coach, and seven seats run the scripted policies in `tft_set19/opponent_policies.py`. Seats buy, sell, refresh, lock and combine one action at a time. The lobby then resolves pairings, ghosts, combat, HP and eliminations (eliminated seats return all their copies), and carries the survivors into 4-6. Only an explicit restricted roster fights (Taric, Ahri, Karthus and Neeko).

```bash
python -m tft_set19 lobby lobbies/ahri_lobby_4-5.json --seed 19 --coach-policy seat6_ahri_contest --json run.json
python -m tft_set19 lobby lobbies/ahri_lobby_4-5.json --replay examples/lobby/ahri_lobby_seed19.json
python -m tft_set19 lobby-shop-effect lobbies/ahri_lobby_4-5.json --seed 115 --coach-policy seat6_ahri_contest --seat 6 --champion DA_19_Ahri
```

The last command replays the same game without one opponent purchase. It shows the coach's 4-7 shop offering the Ahri that the opponent would otherwise have bought.

See [research/LOBBY_4-5.md](research/LOBBY_4-5.md).

### Full-board PvP round (opt-in, development checkpoint)

A fixture with `"combat_mode": "full_board"` (here [`lobbies/full_board_dev_4-5.json`](lobbies/full_board_dev_4-5.json))
runs the same eight-seat lobby, but each PvP pairing is fought by `full_board.fight` on the seats' actual fielded
holdings: champion, star, own-side hex (row 1 = front) and an equipped pilot Belt, at the seat's level. Results go
through the lobby's normal settlement (HP, streaks, win gold, eliminations, economy). `tft_set19/lobby_full_board.py`
subclasses `Lobby`; `lobby.py` itself is unchanged, because it is part of the v2 profile fingerprint, and legacy
fixtures, frozen starts and public replays keep their exact output. The legacy `lobby` commands refuse a full-board
fixture rather than fight it with the legacy lineup.

- Planning adds `move` (a fielded unit to any free hex of its side) to `field` and `bench`. `field` uses the first free
  hex of the unit's role, or swaps with a fielded unit when the board is full. Only champions in the resolver's roster
  can be fielded by an action.
- Each seat's hexes are written in its own frame; the resolver mirrors the red side once.
- If any pairing has no settled outcome (an unsupported champion or mechanic, an unresolved fight, an item the resolver
  does not model), the hold that would end planning raises `CombatRefused` with the named reasons, and no seat changes.
- Outcomes are under `flex-v2-board` (guarantee `frozen_assumptions`): development results, not certified ones.

```bash
python -m tft_set19.lobby_full_board replay        # settle 4-5, cross-check the 4 fights, print the next observation
python -m tft_set19.lobby_full_board positioning   # the coach's two placements, 64 matched development seeds
python -m pytest tests/test_lobby_full_board.py -q
```

[The published round](examples/lobby_full_board/report.md) settles four fights; each one reproduces in the standalone
resolver with the same digest (`python -m tft_set19.full_board fight` on `examples/lobby_full_board/boards/`). Moving
the coach's Annie from the front row to the back row, with the same holdings, on lobby seeds 970000-970063, changes
the coach's result in 3 of 64 matched lobbies (2 losses become wins, 1 win becomes a loss). The coach's total HP loss
goes from 165 to 155.

Indices, slots, stars and hexes in fixtures, actions and full-board saves must be JSON integers (`true` and `1.0` are
refused before any change). Selling a fielded Belt holder applies once and re-equips the returned Belt at most once.

**Calendar slice (development).** [`lobbies/full_board_dev_4-5_to_5-1.json`](lobbies/full_board_dev_4-5_to_5-1.json)
plays the same eight seats on the first four rounds of `calendars/set19_4-5_to_6-1.json` (status: assumption): 4-5 and
4-6 PvP on holdings-backed boards, the 4-7 PvE/loot step from labelled scenario outcomes, and a stop at the coach's first
5-1 planning turn. It is a finite slice with scripted opponent policies, not a full match and not a model of human play.

```bash
python -m tft_set19.lobby_full_board calendar      # the round audit below, cross-checks, restore checks
python -m pytest tests/test_lobby_full_board_calendar.py -q
```

In [the published slice](examples/lobby_full_board_calendar/report.md) (seed 19), seat 7 is eliminated at 4-5. The
seven survivors play three real fights and a ghost of seat 6 at 4-6, and seat 6's HP changes only through its own real
fight. Seat 5 is eliminated by its labelled 4-7 PvE loss. Each elimination returns exactly the seat's holdings and shop
to the pool. All eight fights match the standalone resolver. At the 5-1 decision, the coach's looted second Belt is
loose (one equipped Belt per seat), and seat 2's looted Belt is loose because seat 2 acts after the coach in the 5-1
rotation. Seat 6's Belt, which started on a bench Ahri, is on the board with that Ahri. A fight with an unsupported
unit (a fielded Gnar at 4-6) is refused by name and leaves the state from just before settlement.

**Calendar slice to 5-5 (development).** [`lobbies/full_board_dev_4-5_to_5-5.json`](lobbies/full_board_dev_4-5_to_5-5.json)
keeps the same seats and 4-7 outcomes and plays the first eight rounds of the shared calendar: 5-1, 5-2 and 5-3 PvP on
the same holdings-backed boards, then the 5-4 selection round, stopping at the coach's first 5-5 planning turn. The 5-4
picks are an explicitly labelled scenario (supported champions and the pilot Belt only), not a live Set 19 carousel. The
pick order (lowest HP first, then seat number) and the rest of the selection rules are assumptions. Selection gives no
income or shop on entry. The 5-5 planning round's income and shop come once.

```bash
python -m tft_set19.lobby_full_board calendar --fixture lobbies/full_board_dev_4-5_to_5-5.json --seed 970000
python -m tft_set19.lobby_full_board calendar --fixture lobbies/full_board_dev_4-5_to_5-5.json --seed 19 \
    --positioning lobbies/opponent_positioning_dev.json      # optional opponent positioning profile
python -m pytest tests/test_lobby_full_board_5_5.py -q
```

In [the published runs](examples/lobby_full_board_5-5/report.md), seed 19's coach is eliminated at 5-3 (placement 3).
That run stops at the start of 5-5 planning with no coach decision, and the two survivors pick at 5-4. Seed 970000 is
the first development seed whose coach reaches its 5-5 decision. Its 5-4 picks run seats 2, 0, 4 and 1. The coach's
picked Ahri combines into its fielded Ahri 2★, which keeps its hex. Seat 4's selection Belt is auto-equipped at its
5-5 turn. Seat 1's Belt is still loose because seat 1 acts later in the 5-5 rotation. Ranks are real for eliminated
seats and null for survivors. Every PvP fight matches the standalone resolver. Direct continuation, save and restore at
5-1 and 5-5, and replay from the action log all agree. A Gnar fielded at 5-1 is refused by name, and the run keeps the
4-5 to 4-7 results.

**Opponent positioning behaviours (opt-in, training assumptions).** A full-board fixture or patch with
`"opponent_positioning"` wraps each scripted seat's economic policy in a named positioning behaviour
(`tft_set19/opponent_positioning.py`). The behaviours are `stay`, `carry_corner` (move the carry to a back-row corner)
and `front_spread` (open a gap in an adjacent front line). A behaviour acts only where the seat would hold, with at most
one legal `move` per planning phase: no gold, one planning turn, as for the coach. Behaviours are fixed per seat or
drawn at episode creation from `weights` on a per-seat stream seeded by `behavior_seed`, kept apart from shop, combat
and pairing draws. A behaviour reads only the seat's player view and its own prior actions. The assignment is in saves
and results but never in an observation. The behaviours and weights are invented for training variety, with no claim
about real player frequencies. Fixtures without the key, and every old policy, play exactly as before.

[The matched comparison](examples/opponent_variation/report.md) plays the calendar slice on development lobby seeds
970000-970063. The baseline arm uses only the fixture's policies. The varied arm adds
`lobbies/opponent_positioning_dev.json` (equal weights, `behavior_seed` = lobby seed). The coach holds throughout in both
arms. All 64 pairs are comparable, with no unsupported episode.

- 233 of 448 scripted seat-episodes moved: 271 moves, against 0 in the baseline. Fielded formations at settlement
  differ in all 64 episodes.
- 103 of 512 matched fights change outcome or HP, in 56 episodes. Pairings never change.
- The coach is alive at 5-1 in all 64 episodes in both arms. Its HP differs in 10 (4 higher, 6 lower; total 2147 vs
  2125).
- Shop draws and non-move planning actions differ in 16 episodes. Every economic difference follows a changed fight or
  elimination: a move's spent planning turn draws nothing and leaves the other seats' turn order intact.

```bash
python -m tft_set19.opponent_variation episode --seed 970000   # one varied episode: behaviours, moves, round audit
python -m tft_set19.opponent_variation compare                 # the matched comparison
python -m pytest tests/test_opponent_positioning.py tests/test_opponent_variation.py -q
```

### Round calendar: 4-5 to entry to 6-1

Lobby fixtures with a `"calendar"` follow `calendars/set19_4-5_to_6-1.json` (PvP, PvE and selection rounds; status: assumption). They stop early when one seat remains. In `"field_mode": "fielded"`, only units placed on the board fight, and seats move units with `field` and `bench` actions. PvE and selection outcomes are scenario inputs labelled with their provenance.

```bash
python -m tft_set19 lobby lobbies/ahri_lobby_4-5_to_6-1_contested.json --seed 19 --coach-policy ahri_roll_4_5
python -m tft_set19 lobby-choice lobbies/ahri_lobby_4-5_to_6-1_uncontested.json --seed 31
```

The second command compares rolling with holding at 4-5. Rolling survives to 6-1, while holding loses at 5-1 and 5-2 and places 4th. See [research/LOBBY_CALENDAR_4-5_TO_6-1.md](research/LOBBY_CALENDAR_4-5_TO_6-1.md).

## Generated 4-5 starts and the coach corpus

`starts-build` generates 48 development and 24 held-out eight-seat starts for the calendar lobby, with the
manifests (`tft-coach-starts/v1`), fixtures and support files in one movable folder. Each start has four axes:
- **Decision situation:** finish a pair, roll for a copy, save toward an interest or level threshold, or keep the
  carry versus pivot.
- **Carry:** Ahri, Karthus or Neeko.
- **Economy band:** low-HP, mid or healthy.
- **Opponent pressure:** contest, passive or pressure on the alternative carry.

A start seed builds the fixture; a separate gameplay seed drives play. The allocation and all 72 state hashes are
frozen in `starts/frozen_v1.json`.

```bash
python -m tft_set19 starts-build --out corpus/coach-starts-v1
python -m tft_set19 starts-validate corpus/coach-starts-v1 --play-seeds 1
python -m tft_set19 starts-replay starts/examples/replays/carry_switch_dev-020_seed0.json
python -m tft_set19 starts-replay starts/examples/replays/contested_upgrade_dev-041_seed0.json
```

See [research/TRAINING_STARTS.md](research/TRAINING_STARTS.md).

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
  combatdata/               set19_units.json (unit values + source status), set19_rules.json (combat rules + evidence),
                            set19_balance.json (dated 19.1 balance versions)
  boards/, matchups/        editable fight boards and 1-star vs 2-star matchups
  research/combat-19.1/     launch-day extracts of the wiki and OP.GG Set 19 unit records
  examples/                 real runs (text + JSON)
  tft_set19/                ruleset, scenario, holdings, quests, engine, odds, exact, montecarlo,
                            coverage, experiment, report, cli
  tft_set19/combat/         data, board, sim (event-driven fight engine), compare, cli
  tft_set19/advisor.py      shop plan -> fielded board -> next fight; the advise command
  tft_set19/balance.py      --balance overlays; balance_compare.py: launch vs December 2, paired
  tft_set19/tank_mana.py    experimental tank damage-mana variants (examples/tank_mana)
  tft_set19/lobby_full_board.py  opt-in full-board PvP combat for the lobby (examples/lobby_full_board,
                                 examples/lobby_full_board_calendar)
  tft_set19/opponent_positioning.py  opt-in positioning behaviours for scripted full-board opponents
  tft_set19/opponent_variation.py  baseline vs varied opponents on development seeds (examples/opponent_variation)
  decisions/                editable decision files (scenario, patch, opponent, plans with hit/miss boards)
  tests/                    pytest suite + tiny synthetic ruleset fixture
```
