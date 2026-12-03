# Four-unit combat v2: resolving the six PR #9 questions

This checkpoint applies the evidence of 2026-12-03 to the PR #9 four-unit combat path in **new, opt-in profiles**. Everything published in PR #9 is unchanged:

- `combatdata/set19_flex.json`, `tft_set19/combat/flex.py`, `experimental.py` and `four_unit.py` are untouched.
- The v1 profile hashes are unchanged, so `examples/four_unit/` still reproduces byte for byte.
- `sim.py`, `board.py`, the lobby, the 2v2 tournament and the v3 Belt replay are untouched.

All new numbers are development replays on the PR #9 smoke seeds (940000–940063, both orientations). They are not training or certification results.

| What | Where |
|---|---|
| Offline evidence (values, provenance, explicit unknowns) | `research/evidence/set19_evidence_2026-12-03.json` |
| Trait catalog: all 50 pinned trait ids | `combatdata/set19_traits_v2.json` (regenerate with `research/evidence/make_traits_v2.py`) |
| Profiles: a defaults block plus one-path overrides | `combatdata/set19_flex_v2.json` |
| Unit overlay (Annie with Burn/Wound, experimental Yunara) | `combatdata/set19_units_experimental_v2.json` |
| Engine | `tft_set19/combat/flex2.py` (subclass of `FlexFight`), `tft_set19/combat/abilities_v2.py` |
| API | `tft_set19/four_unit_v2.py` |
| Paired replays | `tft_set19/corrections_v2.py` writes `examples/four_unit_v2/corrections_report.md` and `corrections.json` |
| Tests | `tests/test_four_unit_v2.py` (35 tests at `4493a0b`; 64 after the first review fixes; 74 after the second at `ec97083`; 79 with milestone-2 checkpoint 1; 111 after the third review and checkpoint 2; 135 after the follow-up at `cdf1bfc`) |

## Baseline reproduced before any change

- **Commit:** `fed1a4f` (PR #9 head), Python 3.13.18.
- **Tests:** `python -m pytest -q` gave 419 passed and 2 skipped. Both skips are `tests/test_matchup_net.py`, which needs the optional PyTorch.
- **Replays:** `python -m tft_set19.four_unit mechanics` and `comps` rewrote all seven files in `examples/four_unit/` byte-identically.

**Control check.** The v2 control profile `flex-v2-x-none` runs the v1 experimental parameters through the v2 engine. It reproduces `flex-v1-experimental` event for event:

- 256 fights (the pair, its reverse, and both mirrors, over 64 seeds) give identical results.
- Every compared trace is identical.

A test enforces this. As a result, each one-change profile below isolates exactly one input.

## Resolution table

"Changed" counts individual (seed, orientation) outcomes that differ from the control. They cover 128 fights per paired matchup and 64 per mirror.

| # | Question | New profile value | Status | First observable difference | Regression test |
|---|---|---|---|---|---|
| 1 | Movement speed | `flex-v2-x-movement` uses **1/3 s per hex**. The first-move delay is a separate field, 0 by assumption. Dashes and speed buffs are not modelled. `flex-v1` and `flex-v2-x-none` keep 0.5 s; the v2 API default profile `flex-v2-experimental` and `flex-v2-strict` use 1/3 s, and `flex-v2-strict` also replays every fight at 0.5 s (see the review section). | **Observed, from one walk:** 40 ± 2 frames over two hexes, so 0.317–0.350 s per hex. It is not the global default until a second, independent, unbuffed walk confirms it. | `two_step_walk`: the arrivals move from 0.5/1.0 s to 0.3333/0.6667 s. Changed outcomes: the formation matchup 16/128 and the taric mirror 26/64; the pair, the one-sided trait matchup and the annie mirror do not change. | `test_two_unobstructed_steps_take_two_step_times`, `test_first_move_delay_is_separate_from_traversal` |
| 2 | Annie's cast, cone and debuffs | Shield 325/375/525 (× AP/100) for 4 s. Cone damage 80/120/180 (× AP/100), magic. **Burn** deals 1% of maximum HP as true damage per tick, as four complete ticks at +1 to +4 s. **Wound** removes 33% of healing for 4 s. Cone shape: the `near_target_v1` approximation, kept and named. | Shield and damage: **build transcription**; the wiki's repeated shield triplet is kept as a conflict. Burn magnitude: **build transcription**; its tick schedule is **missing** and the 4-tick schedule is an assumption. Wound 33%: **inference** from Tango. Cone axis, angle, depth, edges and sampling: **missing**. | 2★ at 100 AP against 0 MR: a 375 shield and a separate 120 hit at t=0.5. Burn deals 10/10/10/10 (40 in total) to a 1,000-HP target. A 100-point heal restores 67, and 100 after expiry. Changed outcomes: formation 52/128, trait 2/128, annie mirror 5/64. | `test_annie_two_star_shields_375_and_hits_120…`, `…scales_with_ap…`, `test_burn_deals_four…`, `test_wound_cuts_a_heal_to_67…`, `test_reapplied_burn_restarts…`, `test_strict_profile_returns_the_unresolved_annie_field…`, plus 7 cone tests |
| 3 | Trait magnitudes | **Arcanist** at 2/4/6 gives non-members +12/18/30 AP and members +25/50/75 AP; the member value is the listed total. **Juggernaut** at 2/4/6 gives 18–25%, 28–35% and 35–48% Durability, on a linear missing-HP curve sampled before each hit. | Tiers: **build transcription**. Additive AP formula, mixed-source stacking, the Juggernaut curve and its sampling: **assumptions**. | At t=0, Annie and Karthus go to 125 and Neeko and Ahri to 112, while the enemy stays at 100. The first changed event is #130 (Ahri's fox-fire, 28 → 31.36). Changed outcomes: formation 59/128, trait 3/128, annie mirror 24/64. Disabling Arcanist after the correction flips 8/128 pair outcomes. | `test_arcanist_tiers_two_four_six…`, `test_arcanist_formula_is_visible_at_a_non_100_starting_ap`, `test_arcanist_old_corrected_and_disabled_replays…`, `test_juggernaut_durability_endpoints_intermediate_and_sampling` |
| 4 | Event order and ties | The v1 order is kept and versioned as an assumption: time, then kind, then a per-fight initiative permutation. The declared alternative `simultaneous_damage` (`flex-v2-x-order`) lets a unit killed at time t still resolve its own attacks, impacts and cast ends at t. | Riot documents the role tiebreak (Tank, then the middle role group, then Assassin). The same-role tiebreak and the server order of simultaneous events are **missing**. | `mutual_lethal`: sequential order gives the initiative winner (9 blue / 7 red, and the same after swapping sides). The alternative gives 16/16 mutual eliminations; the first divergent event is the second attack at t=1.5385. `lethal_impact_vs_shield`: the winner follows whether the shield or the impact comes first in initiative (9/7). Changed outcomes: formation 10/128, taric mirror 8/64 (7 draws), annie mirror 4/64. | `test_mutual_lethal…`, `test_lethal_impact_versus_shield…`, `test_two_units_claiming_one_hex…` |
| 5 | Board allowance | The `comparison_fixture` is a block of the profile (4 units, level 4, a 17-gold unit ceiling, at most two 2★ units, at most one Belt). `flex-v2-open` has none. | It is a **fixture of the PR #9 comparison**, not a Set 19 rule and never a lobby action mask. | Spend is 14 (taric_front) and 17 (annie_front). An 18-gold board, a third 2★, a second Belt and a fifth unit are each rejected for that reason alone; `flex-v2-open` accepts all four. No fight changes. | `test_comparison_fixture_boundaries_and_an_open_profile` |
| 6 | Ionic Spark regression | `DA_IonicSpark19` is registered with thresholds 3/5/7 and Riot's ten natural members: Elise, Yunara, Annie, Lux, Briar, Tibbers, Aurora, Jinx, Shyvana, Gwen (corrected after review; the first version listed only three). The prismatic tier needs a completed Prismatic Quest, a separate input; with the quest it returns `prismatic.quest_activation`, without it ten members select tier 7. An active tier returns a named error such as `tier3.gift_recipient_selection`. | Members: **Riot**. Thresholds, bonus HP and gift texts: **build transcription**. Gift recipients, timing, stacking and reward tables: **missing**. | One or two members stay inactive and are not refused. v1 refused two members ("no breakpoint record"). A duplicate Annie and higher stars add nothing. Annie + Yunara now fight; v1 has no Yunara. Three or more members give `Unsupported(DA_IonicSpark19, tier3.gift_recipient_selection)`; five and seven natural members reach tiers 5 and 7 without emblems. No change on the published boards. | `test_ionic_spark_counts_members_once_and_needs_three`, `test_ionic_spark_five_and_seven_natural_members_activate_without_emblems`, `test_ionic_spark_prismatic_tier_needs_the_quest_flag`, `test_generic_refusal_still_protects_an_unknown_trait`, `test_annie_and_yunara_fight_with_ionic_spark_inactive` |

### Cone geometry

There are five candidate shapes: `near_target_v1`, `sector60_d2_inclusive`, `sector60_d2_exclusive`, `sector120_d2_inclusive` and `sector60_d3_inclusive`. Fixtures check each one against:

- a target directly ahead
- both flanks
- both 30° edges
- the side and behind Annie
- an enemy out of range

**Equivariance.** Every shape gives the same hit set under all 12 rotations and mirrors.

**Agreement in real fights.** Annie cast 768 cones in the control smoke fights: the three paired matchups with their designated trait settings, then both mirrors. (The first version reported 640 and 208: it skipped the annie_front mirror and replayed the one-sided trait matchup without its trait setting.)

- The candidate shapes disagreed on 281 of them (pair 0/128, formation 62/256, one-sided trait 146/256, annie mirror 73/128).
- `sector60_d3_inclusive` changed the victims of 251 casts.
- `sector120_d2_inclusive` changed the victims of 30 casts.
- The two `sector60_d2` shapes never differed from `near_target_v1` there.

**Effect on outcomes.** The two `sector60_d2` shapes and cast-start sampling changed no outcomes. `sector120` changed 5/128 trait-matchup outcomes and 7/64 annie-mirror outcomes. `sector60_d3` changed 7/128 formation, 1/128 trait and 10/64 annie-mirror outcomes.

**Strict mode.** Strict accepts a cone only when every candidate shape agrees. Otherwise it returns `ability.cone_shape`.

### Combined profile

`flex-v2-experimental` combines 1/3 s per hex, Annie's Burn and Wound, and catalog traits. Against the control:

| Matchup | Outcomes changed |
|---|---:|
| pair | 0/128 |
| formation | 65/128 |
| one-sided trait | 3/128 |
| taric mirror | 26/64 |
| annie mirror | 24/64 |

- **The pair stays saturated.** annie_front wins all 128 fights in every profile except the two with Arcanist disabled. In those, it still wins 120/128 (`flex-v2-x-arcanist-off`) or 128/128 (`flex-v2-experimental-arcanist-off`).
- **Strict mode.** `flex-v2-strict` returns `unsupported` for every one of the 448 fights with Annie: 303 reach `ability.burn_tick_schedule` and 145 reach `ability.cone_shape`. (The first version reported 270 and 114: it dropped the annie_front mirror's records.) In the taric_front mirror, which has no Annie, 31 of 64 results are confirmed (17 blue, 14 red) and 33 are `assumption_dependent`: 22 change when movement speed alone changes, 4 when event order alone changes, 4 when either changes alone, and 3 only when both change together (seeds 940027, 940044, 940046). (The previous note said "7 on either", which merged the last two groups.)
- **Mirror results under the combined profile.** taric_front 29/35 and annie_front 25/39, blue/red. 25/39 is the largest side gap observed here. It is not treated as a rule. Mirroring is a bias check, not proof of a Riot rule.

## Remaining evidence limits

1. **Movement.** Only one observed walk exists. The first-move delay, the melee early start and the one-hex chase rule (10.6, historical), dashes and speed buffs (Ahri's flow state) are all unquantified.
2. **Annie.** The Burn tick schedule, the cone's axis, angle, depth, edges and sampling, and an Annie-specific Wound percentage are missing. Two transcriptions may share one upstream source.
3. **Traits.**
   - **Arcanist:** the formula at non-100 AP and mixed-source stacking.
   - **Juggernaut:** the curve and whether the maximum is reached at 0 HP.
   - Every other trait is identity only; the catalog lists its gaps.
   - **Real Arcanist membership beyond Annie and Karthus is not bundled.** Tiers 4 and 6 are tested with membership-only test champions (`TEST_ARC_k`), not real units.
4. **Event order.** Riot's same-role tiebreak and the server order of simultaneous events are both unknown.
5. **Ionic Spark.** Gift recipients, timing and stacking, reward tables, and how the count interacts with the prismatic quest are unknown. Elise has no combat record; she is tested through the resolver only. Only Annie and Yunara of the ten natural members have combat records, so counts of 3 or more are tested through the resolver with membership-only fixtures. What a completed Prismatic Quest requires is unknown.
6. **Yunara.** The orb coefficient conflicts (OP.GG 17/26/40 against wiki 13/20/30% AD + 3/5/7% AP). AD comes from the wiki alone. She is experimental only.

## Commands

```sh
cd tft-set19
python -m tft_set19.four_unit_v2 corrections   # writes examples/four_unit_v2/ (~40 s)
python -m tft_set19.four_unit_v2 profiles      # every v2 profile with its hash
python -m tft_set19.four_unit_v2 fight examples/four_unit/boards/annie_front.json \
    examples/four_unit/boards/taric_front.json --seed 940000 --profile flex-v2-experimental --comp --trace
python -m pytest -q tests/test_four_unit_v2.py
```

For Codex, `four_unit_v2.fight(blue, red, seed=…, profile_name=…, trace=False)` returns one **full record** with the keys in `RECORD_KEYS` (plus `trace` when asked):

- `outcome`: one of `blue`, `red`, `draw`, `unresolved`, `unsupported` or `assumption_dependent` (`OUTCOMES`)
- `guarantee`: `frozen_assumptions` (fast development replays) or `assumption_checked` (strict); with `assumption_dependent`, `profile_outcome` and `assumption_check` (variants, `deciding_assumptions`, `sensitivity`: `<path>_only`, `each_alone` or `joint_only`)
- `end_reason`, `duration` and `survivors`
- seed, trial, the profile hash and both board hashes
- on `unsupported`, a structured `{entity, field, errors, stage}`

Every record is detached, JSON-native data: `json.loads(json.dumps(r)) == r`, and editing it cannot reach a later fight.

- `four_unit_v2.paired(a, b, seeds=…, profile_name=…)` plays every seed in both orientations and returns **summary rows** (`a_result`, seed, trial, side, end reason, duration, hashes, unsupported reason, deciding assumptions). Pass `records=[]` to collect the full record of each fight as well.
- `corrections_v2.records(profile)` returns full records for the whole smoke set. `corrections_v2.runs(profile)` returns outcome summaries only.

**Pinned inputs.** Each process loads one snapshot of every input (profile document, unit files, rules, the Belt item profile, trait catalog, breakpoints). Every file is hashed before and after loading, so the data always matches the fingerprint. Edits on disk do not reach that process's fights:

- `stale_inputs()` lists the files edited on disk since the snapshot was loaded.
- `reload()` loads a new snapshot with a new fingerprint.
- Every fight gets private copies of the mutable rules and unit templates (`fight_inputs`), so a fixture that edits them changes nothing else.

## Review of PR #10 (Codex, at `4493a0b`): fixes

Each finding has a regression in `tests/test_four_unit_v2.py`. Replaying all 8,704 smoke fights (17 profiles × 512) at `4493a0b` and after the fixes changed **33** results, and all 33 are relabels: strict Taric-mirror fights now returned as `assumption_dependent`, each with its previous winner kept as `profile_outcome` and the same duration. No experimental or one-change profile result changed.

| # | Finding | Reproduction at `4493a0b` | After | Regression |
|---|---|---|---|---|
| 1 | Strict winners that depend on a known uncertainty | Taric mirror, seed 940004: strict `blue`, simultaneous alternative `draw`. Seed 940003: strict `blue`, 0.5 s/hex `red`. | `flex-v2-strict` declares `assumption_check` (step 1/3 or 0.5; sequential or simultaneous damage) and replays every combination. Seed 940003 gives `assumption_dependent` (profile `blue`; deciding `rules.step_seconds.value`; 0.5 gives `red`). Seed 940004 gives `assumption_dependent` (profile `blue`; deciding `rules.order_mode.value`; `draw`). Every record carries `guarantee`: `frozen_assumptions` for the fast experimental profiles (unchanged), `assumption_checked` for strict. | `test_strict_taric_mirror_labels_assumption_dependent_results`, `test_strict_confirmed_wins_survive_every_declared_alternative` |
| 2 | Equal-time Burn lost at fight end; Burn × Juggernaut | One-HP Taric mirror, reciprocal lethal Burn ticks at t=1 under simultaneous damage: seed 0 `red`, seed 2 `blue`, one tick run. A 10-point true tick against 18% Durability took 8.2. | Under simultaneous damage every effect due at t resolves before victory is evaluated, including Burn ticks on a unit still standing: both seeds `draw` (mutual elimination), both ticks in the trace. New fixtures `mutual_burn` and `burn_vs_impact` give 9/7 by initiative sequentially and 16/16 draws simultaneously, in both orientations. A Burn tick now takes its source's initiative, as an impact does; before, it took the target's, so a tick and an impact from the same unit tied and list order decided. True damage bypasses Durability (`rules.durability.value.true_damage = exempt`, the handoff's 10 per tick); `reduced` is the declared alternative (8.2); strict refuses the combination (`durability.true_damage`). | `test_review_reciprocal_burn_ticks_due_together_both_resolve`, `test_equal_time_lethal_burn_and_impact_draw_under_simultaneous_damage`, `test_true_burn_tick_bypasses_durability_by_default_and_strict_refuses_the_combination` |
| 3 | Ionic Spark roster | The evidence listed three members as Riot's; five or seven needed emblems. Ten members selected tier 7 whatever the quest state. | Riot's ten natural members (quoted in the evidence file; all ten ids in the pinned Data Dragon export). Five and seven natural members reach `tier5.gift_recipient_selection` and `tier7.reward_tables`. `prismatic_quests` is a separate input to the resolver, `FlexFight2` and `fight()`: quest absent at 10 gives tier 7; quest complete gives `prismatic.quest_activation`. | `test_ionic_spark_five_and_seven_natural_members_activate_without_emblems`, `test_ionic_spark_prismatic_tier_needs_the_quest_flag` |
| 4 | Published totals excluded the Annie mirror | Report: 640 cones / 208 disagreements; 270 Burn / 114 cone refusals. Codex recount: 768 / 281; 303 / 145. | Both reports read one set of per-fight records (`corrections_v2.records`), including both mirrors and the one-sided trait setting. 768 / 281 and 303 / 145, matching the recount. Each census asserts that its categories sum to the 512 fights attempted. The totals changed because the counting was corrected; no fight changed. | `test_report_counts_come_from_the_same_records_including_mirrors_and_trait_settings` |
| 5 | Unsupported had no stable return contract | 3★ Ahri mirror, strict: `fight()` raised `Unsupported` at construction; `safe_fight()` dropped both board hashes, trial and trace; under `flex-v2-x-none` `safe_fight()` raised `NotModeled`. | `fight()` (and `safe_fight`, the CLI, `validate=True` and `paired`) return one record with `RECORD_KEYS`: seed, trial, both board hashes, profile hash, guarantee and `unsupported = {entity, field, errors, stage}` (`construction` or `combat`). The legacy v1 refusal becomes `legacy_traits.active_trait_effect`. Malformed boards, comparison-budget violations and unknown profiles still raise `BoardError`/`ProfileError`. `comp()` reports a legal board's unsupported traits in `unsupported` instead of rejecting it. A paired batch continues past unsupported fights. | `test_unsupported_legal_board_returns_one_record_shape_on_every_path` (3 profiles), `test_a_batch_continues_past_unsupported_fights`, `test_malformed_and_over_budget_boards_still_raise` |
| 6 | One digest, two outcomes | Setting K/DA breakpoints to `[99]` on the returned `catalog()` turned `unsupported` into `blue` under the same `c26e328b…` digest. The Burn schedule and Durability sampling in the profile were not read by the engine. The Belt loader was outside the hash. | `catalog()` returns a fresh copy; the engine holds a read-only catalog, breakpoints, cone geometries and trait tiers. Every engine setting comes from the profile through `ENGINE_FIELDS`, and values the engine cannot honour raise `ProfileError`. `SOURCES` lists every `tft_set19` module a fight loads (checked against a fresh interpreter), including `lobby.py` (Belt loader), `four_unit.py` and `experimental.py`. | `test_editing_the_returned_catalog_cannot_change_a_fight`, `test_every_profile_setting_reaches_the_engine`, `test_profile_values_the_engine_cannot_honour_are_rejected` (7 cases), `test_declared_durability_sampling_changes_the_engine`, `test_fingerprint_lists_every_loaded_module_and_changes_with_a_gameplay_dependency` |

All v2 profile hashes changed, because the hashed engine sources and data files changed. `flex-v2-experimental` was `c26e328b…` and is now listed in the report. The v1 hashes and the seven PR #9 replay files are unchanged.

## Second review of PR #10 (Codex, at `5158a75`): fixes

| # | Defect | Reproduction at `5158a75` | After | Regression |
|---|---|---|---|---|
| 1 | Public fight records were not JSON | `python -m tft_set19.four_unit_v2 fight examples/four_unit/boards/annie_front.json examples/four_unit/boards/taric_front.json --seed 940000 --profile flex-v2-experimental --comp --trace` raised `TypeError: Object of type mappingproxy is not JSON serializable` (Arcanist `team_amounts`). `json.dumps` failed on 448/512 experimental and 448/512 strict records. | The command prints the record: blue wins in 16.8 s, with 475 trace events and `team_amounts {"ap": 12}`. Internal data stays read-only; `fight()` and `comp()` return detached JSON-native copies. All 512 experimental and 512 strict records serialize and parse back equal, with only `dict`, `list`, `str`, `int`, `float`, `bool` and `None` types. | `test_public_fight_command_prints_json_for_a_confirmed_outcome_and_a_refusal` (trace on and off, real command), `test_every_smoke_record_round_trips_through_json` (both profiles), `test_editing_a_public_record_cannot_change_a_later_fight` |
| 2 | A due event deferred past elimination | `mutual_burn`, blue at full mana, ticks moved to 0.5 s, `flex-v2-experimental-simultaneous`, seed 0: blue's Burn kills red; the terminal filter skipped blue's already-due shield, red's tick killed blue, and the shield resolved afterwards: draw. | Once a side is eliminated at t, every resolution already due at t (impact, cast end, tick, the attack of a unit killed at t) settles in the ordinary (time, kind, initiative) order, and nothing new starts. Seed 0 trace at t=0.5: blue's burn hits red, red dies, blue's 275 shield, red's 7 burn tick fully absorbed, blue wins. When red is first in initiative (seed 2), red's tick resolves first and both die, as the declared order says. Both seatings are checked over 16 seeds. The reciprocal-Burn, Burn-versus-impact and mutual-lethal fixtures still give 16/16 draws. | `test_an_already_due_shield_settles_in_declared_order_after_elimination` (both seatings), the earlier Burn regressions |
| 3A | Item data read outside the fingerprint | In a copy, taric_front against itself without the red Belt, seed 1: `red`. Setting the copied Belt bonus to 10,000 HP gave `blue` under the same `3c37ac22` hash; a fresh `profile()` gave `b7f1ab4d`. | The Belt profile is part of the pinned snapshot. After the edit the fight is unchanged under the unchanged hash, and `stale_inputs()` names `rulesets/item_profiles_v3.json`. `reload()` gives `blue` under a new hash equal to the fresh `profile()`. | `test_item_data_edited_mid_process_cannot_change_a_fight_under_the_old_fingerprint` (temporary copy, subprocess) |
| 3B | Fixture edits leaked into later fights | Seed-5 Taric mirror `red` at 22.5 s. After `build(load_fixture("mutual_lethal"), DEFAULT_PROFILE).rules.time_limit = 0.1` the same mirror gave a 0.1 s `timeout` under the same hash. | Every fight, fixtures included, gets private copies of the rules and unit templates. The mirror stays `red` at 22.5 s; editing a fixture's rules or templates touches only that fixture. | `test_fixture_edits_to_rules_or_units_stay_inside_that_fixture` |
| - | Sensitivity explanation | "7 on either" merged two groups | 22 speed only, 4 order only, 4 either alone, 3 joint only (940027, 940044, 940046); `sensitivity` is in each record and in the census | `test_a_joint_only_assumption_change_is_labelled_joint_only`, `test_report_counts_come_from_the_same_records_including_mirrors_and_trait_settings` |

All 8,704 smoke fights (17 profiles × 512) give the same outcome, profile outcome, end reason and duration at `5158a75` and after these fixes. The settlement change only acts when an already-due cast end or impact of a surviving unit coincides with a terminal tick, which none of the smoke fights contain. All v2 profile hashes changed again, because the hashed engine sources changed.

## Third review of PR #10 (Codex, at `8168852`): fixes

Fixed in `e811324`. Each "before" was reproduced at `8168852`; the D rows ran in temporary package copies.

| # | Defect | Reproduction at `8168852` | After | Regression |
|---|---|---|---|---|
| A | Combat depended on how a board was written | `seven_corner_stack` mirror, seed 950006: red at 37.7333 s. With only blue's `units` reversed: blue at 39.0667 s. At 12.8077 s, blue Taric_a shields Annie in one trace and Neeko in the other: Taric's equal-distance ally tie used list position (`sim.py`, `(distance, order)`). Renaming blue's `Taric_a` slot to `ZZZ` (seed 950001) changed the initiative permutation, which was shuffled from units sorted by label. | `rules.unit_identity = board_state` on every v2 profile except the one-change `x-` fixtures, which keep `input_order`; `flex-v2-x-identity` isolates the change. A unit's identity is its side, champion, star, item and starting hex (`combat_id` in records and in `combat_start`). Units are ordered by (side, champion, star, item HP, row, column). That order drives the fighter list (ally and enemy iteration, Ahri's split, Annie's cone victims), the single initiative shuffle and target ties. Taric's equal-distance ally tie goes to the earlier unit in the seeded initiative order (an assumption). Seed 950006: red at 31.6333 s in both writings, with the same normalized trace. In both, the 12.8077 s ally shield is now red's: red Taric_a shields red Annie. Seed 950001 with the renamed slot: blue at 33.8 s both ways. | `test_reordering_units_or_renaming_slots_cannot_change_a_full_board_fight`, `test_permutations_and_labels_on_both_seats_give_the_same_gameplay` (both formations, both seats, duplicates, relabelled), `test_normalized_gameplay_is_identical_across_hash_seeds_and_permutations`, `test_v1_order_behaviour_is_kept_by_the_input_order_profiles` |
| B | A dead unit started a new attack during settlement | `mutual_burn`, simultaneous, seed 0; both at full mana; red cast-locked until t = 1/AS + 0.2 = 1.7385; only the Burn on red, due at t. Blue's Burn kills red, red's due self-shield resolves, the cast end unlocks a basic attack from dead red, which kills blue: draw. | The "already due" set is fixed when it happens. A unit killed at t keeps only the actions eligible at that moment: a cast ending at t, an impact at t, or an attack due at t on a target in range. After an elimination, only the events eligible at that moment settle. Burner first in initiative: Burn 7, red dies, red's `cast_resolve` and 275 shield, no attack, blue wins. Cast-locked unit first: its shield lands, absorbs the 7, and its attack follows as ordinary play. The same holds with sides swapped, over 16 seeds. The reciprocal lethal Burn, Burn-versus-impact, mutual-lethal and due-shield regressions are unchanged. This is consistency of the implementation; the event order itself remains a declared assumption. | `test_a_unit_killed_while_cast_locked_cannot_start_an_attack_during_settlement` (both sides, both initiatives), `test_genuine_same_instant_lethals_still_settle_as_draws` |
| C | Full-board legality was skipped outside `full_board.fight` | Level 1 or no level: six_front_wall vs seven_corner_stack won under `four_unit_v2.fight` and `paired` (both full-board profiles). Three identical 1-star Yunara were accepted. `star: true`, `star: 2.0` and `row: true` were accepted, and a `null` placement raised `AttributeError`. There was no full-board quest route. | `fight` (so also `safe_fight`, `paired`, the assumption variants and both CLIs) checks the profile's mandatory `board_legality` before resolving anything: integer level 1–10, units ≤ level, and no three copies of one champion at one star below 3 (`holdings.add_copy` would have combined them). Boards are post-planning boards; inventories are not an input. Malformed placements are named. `full_board.fight(..., prismatic_quests=...)` and `--quest blue:DA_IonicSpark19` on both CLIs give the same `DA_IonicSpark19 prismatic.quest_activation` refusal as the lower engine; unknown ids or sides are rejected; an omitted quest keeps the published result. The four-unit comparison budget stays opt-in (`validate=True`). | `test_full_board_legality_is_enforced_on_every_entry_point` (2 profiles × 4 bad levels × 5 paths), `test_both_command_lines_refuse_an_illegal_full_board`, `test_three_identical_one_star_copies_cannot_be_fielded`, `test_malformed_placements_are_named`, `test_completed_prismatic_quests_have_a_full_board_route`, `test_four_unit_comparison_budget_stays_opt_in` |
| D1 | Source edited after import | Belt code edited (+9850 HP) in a copy after import: after `reload()` the warm worker returned red under the new hash `06bc2b8b`; a fresh worker returned blue under the same `06bc2b8b`. | Engine sources are hashed as loaded (`LOADED_SOURCES`). `reload()` raises `SourcesChanged` naming `tft_set19/lobby.py`, so the warm worker keeps red under its old hash. A fresh worker gives blue under a new hash. A data-only reload still works. | `test_a_source_edit_after_import_cannot_be_reloaded_under_a_new_fingerprint`, `test_fingerprint_lists_every_loaded_module_and_changes_with_a_gameplay_dependency` |
| D2 | Reload between `fight_inputs` and board construction | A synchronous hook at board construction set the copied Belt to 10,000 HP and reloaded: blue under the old red-win hash `c6829034`. | Each public operation (`fight` with its validation and assumption variants, `paired`, `comp`, `records`, report writers) reads one snapshot (`pinned()`); engines are cached inside their snapshot. The interleaved fight gives red at 25.7333 s under the old hash; the next fight gives blue under the new hash. | `test_a_data_reload_during_a_fight_cannot_mix_snapshots`, `test_every_public_operation_reads_one_snapshot` |
| D3 | Derived caches | `records(P, (940000,))` primed, copied time limit set to 0.1, reload: cached rows kept the old results while a fresh fight was `unresolved` at 0.1 s and the report hash was new (census blue 4 / red 4). Editing a returned row changed later `records()` and `runs()`. | `records()` is cached by snapshot identity and returns independent copies. After the reload, rows, the fresh fight, the census (`unresolved` 8) and the hash agree; edits do not leak. | `test_cached_records_follow_the_snapshot_and_are_independent_copies` |

**Outcome changes.** The 17 four-unit profiles × 512 smoke fights (8,704) keep the same outcome, profile outcome, duration and end reason after A–E. The two full-board profiles were also run on the four-unit smoke boards at `8168852` (1,024 fights). Those boards declare no player level, so they are now rejected before anything runs (`level must be declared as an integer 1-10 (got null)`): this is C working, not a gameplay change. The four-unit boards use unique champions with default slots, so the label order and the board-state order agree, and no Taric ally tie or Ahri split order differs. `flex-v2-x-identity` gives the same results as `flex-v2-x-none` on the smoke set.

The full-board replays changed only where boards carry custom slot labels (`seven_corner_stack`: `Taric_a`, `Yunara_a`, …), which sorted differently from (champion, star, …). Those fights draw a different initiative permutation from the same seed:
- The cross matchups stay 64/64 and the six_front_wall mirror is unchanged.
- The seven_corner_stack mirror moves from 30/34 to 41/23 (`flex-v2-board`) on seeds 950000–950063.
- On 448 further seeds (950064–950511) that mirror is 230/218 under board state and 227/221 under input order. This is an observed split, not a measurement of side bias: blue's share under board state is 51.3%, with a 95% Wilson interval of 46.7–55.9% and a two-sided binomial p = 0.60. (An earlier version said "so there is no side bias".)
- With `unit_identity` forced back to `input_order`, the new engine reproduces every published 8168852 row exactly, so B and C change no full-board result.

## Follow-up review of PR #10 (at `cdf1bfc`): fixes

The rows below are summaries. `research/FULL_BOARD_COMBAT_M2.md` has the full before-and-after table. The rows for 3(a)–(d) were reproduced in temporary package copies.

| # | Defect at `cdf1bfc` | After | Regression |
|---|---|---|---|
| 1 | A unit killed while it was mid-step had its move lock cleared by `_release` before the due actions were read. It then attacked at event 786: `eight_back_carry` vs `six_front_wall`, seed 950061, `flex-v2-experimental-simultaneous`. | Due actions, the target and pending effects are captured at the instant of death (`due_at_death`, `target_at_death`). A dying unit's due attack can go only to the target it had then, and only if that target is still alive. The first divergent event is #786. Blue still wins, at 30.2286 instead of 29.4. A due reciprocal attack, a shield or an impact in flight still resolves. | `test_a_unit_killed_mid_step_starts_no_attack_but_a_due_attack_still_resolves` (both initiative orders), `test_shipped_boards_seed_950061_no_attack_from_a_unit_killed_mid_step` (both seats) |
| 2 | A completed Prismatic Quest whose trait had no fielded member was ignored: blue at 16.9231. | Declared quest traits are counted even at zero members, so the fight is refused with `prismatic.quest_activation`. Legacy trait profiles refuse any declared quest. | `test_a_completed_quest_is_refused_with_zero_one_or_opposite_seat_members` (4 profiles), `test_a_zero_member_quest_is_refused_by_both_command_lines` |
| 3a | Source provenance depended on import order. | `tft_set19/__init__.py` hashes each submodule from the bytes it compiles (`LOADED`), with `.pyc` caches bypassed. | `test_a_source_edited_between_imports_is_attributed_to_the_code_that_runs` (2 orders), `test_every_engine_source_is_hashed_from_the_bytes_it_executed` |
| 3b | `pinned()` exposed the live snapshot. | `pinned()` returns a read-only view of identity only. | `test_the_public_snapshot_view_exposes_identity_only` |
| 3c | A paused cold load could overwrite a newer reload. | Snapshot generations. A stale load serves only its own operation. | `test_a_slow_cold_load_cannot_overwrite_a_newer_snapshot` (real `threading.Event`s) |
| 3d | Board and evidence caches outlived edits. | Board files are read once per operation, and their hashes key the records cache. The evidence table reads snapshot documents. | `test_result_caches_and_the_evidence_table_follow_the_documents_actually_used`, `test_one_operation_reads_each_board_file_once` |
| 4 | "1,024 eight-unit fights completed" conflated the two checkpoints. `matched_budget` was keyed by board name. Evidence rows had no pointers. | Denominators are derived from primary records: 512 primary rows (477 resolved, 35 assumption-dependent, 0 refused), plus the eight-distinct probe (1 refusal) counted separately. `matched_budget` checks each board on its own and refuses duplicate names (tested in both orders). Every evidence row has a JSON pointer, and a test resolves each one. | `test_aggregate_keeps_timeouts_assumption_dependence_and_refusals_apart`, `test_published_denominators_come_from_the_primary_records`, `test_matched_budget_checks_each_board_before_keying_by_name` (2 orders), `test_every_evidence_pointer_resolves_in_the_json_the_fight_reads`, `test_eight_distinct_shows_its_recorded_traits_not_none` |
| 5 | No controlled comparison. | `full_board_trials`: Belt holders only, two hexes only, paired seeds, both seats, both profiles, gated by a sign test. The checksum is 125/128 (63/62). | `test_controlled_trials_change_one_thing_and_replay_the_published_rows`, `test_moving_both_boards_belts_keeps_the_anchor_formation_ahead` |

**Outcome changes.**
- **Four-unit:** none. Every one of the 9,216 fights keeps the same outcome, profile outcome, duration and end reason: the 17 four-unit profiles × 512 (8,704), plus `x-identity` (512). The 1,024 board-profile fights on the four-unit boards stay rejected, as at `cdf1bfc`.
- **Full board:** over 1,920 fights, one duration changed (seed 950061 above) and no label changed.
- **Digests:** published digests changed only because the profile hashes cover the edited engine sources.

The corner-mirror label changes at `8168852 → cdf1bfc` are separate from this follow-up. There, 27 `flex-v2-board` labels and 39 `flex-v2-board-checked` labels changed, all in the `seven_corner_stack` mirror, all from A's identity ordering. The 8,704 four-unit cases were unchanged then too.
