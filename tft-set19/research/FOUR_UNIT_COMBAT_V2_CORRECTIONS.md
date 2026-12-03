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
| Tests | `tests/test_four_unit_v2.py` (35 tests) |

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
| 1 | Movement speed | `flex-v2-x-movement` uses **1/3 s per hex**. The first-move delay is a separate field, 0 by assumption. Dashes and speed buffs are not modelled. `flex-v1` keeps 0.5 s. | **Observed, from one walk:** 40 ± 2 frames over two hexes, so 0.317–0.350 s per hex. It is not the global default until a second, independent, unbuffed walk confirms it. | `two_step_walk`: the arrivals move from 0.5/1.0 s to 0.3333/0.6667 s. Changed outcomes: the formation matchup 16/128 and the taric mirror 26/64; the pair, the one-sided trait matchup and the annie mirror do not change. | `test_two_unobstructed_steps_take_two_step_times`, `test_first_move_delay_is_separate_from_traversal` |
| 2 | Annie's cast, cone and debuffs | Shield 325/375/525 (× AP/100) for 4 s. Cone damage 80/120/180 (× AP/100), magic. **Burn** deals 1% of maximum HP as true damage per tick, as four complete ticks at +1 to +4 s. **Wound** removes 33% of healing for 4 s. Cone shape: the `near_target_v1` approximation, kept and named. | Shield and damage: **build transcription**; the wiki's repeated shield triplet is kept as a conflict. Burn magnitude: **build transcription**; its tick schedule is **missing** and the 4-tick schedule is an assumption. Wound 33%: **inference** from Tango. Cone axis, angle, depth, edges and sampling: **missing**. | 2★ at 100 AP against 0 MR: a 375 shield and a separate 120 hit at t=0.5. Burn deals 10/10/10/10 (40 in total) to a 1,000-HP target. A 100-point heal restores 67, and 100 after expiry. Changed outcomes: formation 52/128, trait 2/128, annie mirror 5/64. | `test_annie_two_star_shields_375_and_hits_120…`, `…scales_with_ap…`, `test_burn_deals_four…`, `test_wound_cuts_a_heal_to_67…`, `test_reapplied_burn_restarts…`, `test_strict_profile_returns_the_unresolved_annie_field…`, plus 7 cone tests |
| 3 | Trait magnitudes | **Arcanist** at 2/4/6 gives non-members +12/18/30 AP and members +25/50/75 AP; the member value is the listed total. **Juggernaut** at 2/4/6 gives 18–25%, 28–35% and 35–48% Durability, on a linear missing-HP curve sampled before each hit. | Tiers: **build transcription**. Additive AP formula, mixed-source stacking, the Juggernaut curve and its sampling: **assumptions**. | At t=0, Annie and Karthus go to 125 and Neeko and Ahri to 112, while the enemy stays at 100. The first changed event is #130 (Ahri's fox-fire, 28 → 31.36). Changed outcomes: formation 59/128, trait 3/128, annie mirror 24/64. Disabling Arcanist after the correction flips 8/128 pair outcomes. | `test_arcanist_tiers_two_four_six…`, `test_arcanist_formula_is_visible_at_a_non_100_starting_ap`, `test_arcanist_old_corrected_and_disabled_replays…`, `test_juggernaut_durability_endpoints_intermediate_and_sampling` |
| 4 | Event order and ties | The v1 order is kept and versioned as an assumption: time, then kind, then a per-fight initiative permutation. The declared alternative `simultaneous_damage` (`flex-v2-x-order`) lets a unit killed at time t still resolve its own attacks, impacts and cast ends at t. | Riot documents the role tiebreak (Tank, then the middle role group, then Assassin). The same-role tiebreak and the server order of simultaneous events are **missing**. | `mutual_lethal`: sequential order gives the initiative winner (9 blue / 7 red, and the same after swapping sides). The alternative gives 16/16 mutual eliminations; the first divergent event is the second attack at t=1.5385. `lethal_impact_vs_shield`: the winner follows whether the shield or the impact comes first in initiative (9/7). Changed outcomes: formation 10/128, taric mirror 8/64 (7 draws), annie mirror 4/64. | `test_mutual_lethal…`, `test_lethal_impact_versus_shield…`, `test_two_units_claiming_one_hex…` |
| 5 | Board allowance | The `comparison_fixture` is a block of the profile (4 units, level 4, a 17-gold unit ceiling, at most two 2★ units, at most one Belt). `flex-v2-open` has none. | It is a **fixture of the PR #9 comparison**, not a Set 19 rule and never a lobby action mask. | Spend is 14 (taric_front) and 17 (annie_front). An 18-gold board, a third 2★, a second Belt and a fifth unit are each rejected for that reason alone; `flex-v2-open` accepts all four. No fight changes. | `test_comparison_fixture_boundaries_and_an_open_profile` |
| 6 | Ionic Spark regression | `DA_IonicSpark19` is registered with thresholds 3/5/7 and members Annie, Elise and Yunara. Prismatic 10 is quest-gated and recorded but not modelled. An active tier returns a named error such as `tier3.gift_recipient_selection`. | Members: **Riot**. Thresholds, bonus HP and gift texts: **build transcription**. Gift recipients, timing, stacking and reward tables: **missing**. | One or two members stay inactive and are not refused. v1 refused two members ("no breakpoint record"). A duplicate Annie and higher stars add nothing. Annie + Yunara now fight; v1 has no Yunara. Three or more members give `Unsupported(DA_IonicSpark19, tier3.gift_recipient_selection)`. No change on the published boards. | `test_ionic_spark_counts_members_once_and_needs_three`, `test_generic_refusal_still_protects_an_unknown_trait`, `test_annie_and_yunara_fight_with_ionic_spark_inactive` |

### Cone geometry

There are five candidate shapes: `near_target_v1`, `sector60_d2_inclusive`, `sector60_d2_exclusive`, `sector120_d2_inclusive` and `sector60_d3_inclusive`. Fixtures check each one against:

- a target directly ahead
- both flanks
- both 30° edges
- the side and behind Annie
- an enemy out of range

**Equivariance.** Every shape gives the same hit set under all 12 rotations and mirrors.

**Agreement in real fights.** Annie cast 640 cones in the control smoke fights.

- The candidate shapes disagreed on 208 of them.
- `sector60_d3_inclusive` changed the victims of 188 casts.
- `sector120_d2_inclusive` changed the victims of 20 casts.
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
- **Strict mode.** `flex-v2-strict` returns `unsupported` for every fight with Annie: Burn reaches `ability.burn_tick_schedule` 270 times and `ability.cone_shape` 114 times. The taric_front mirror, which has no Annie, plays normally in strict mode (29/35).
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
5. **Ionic Spark.** Gift recipients, timing and stacking, reward tables, and how the count interacts with the prismatic quest are unknown. Elise has no combat record; she is tested through the resolver only. Counts of 5 and 7 need emblems (`TEST_EMBLEM_k`), because Riot lists three members.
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

For Codex, `four_unit_v2.fight(blue, red, seed=…, profile_name=…, trace=False)` returns:

- `outcome`: one of `blue`, `red`, `draw`, `unresolved` or `unsupported`
- `end_reason`, `duration` and `survivors`
- the profile hash and both board hashes
- on `unsupported`, a structured `{entity, field}`

`four_unit_v2.paired(a, b, seeds=…, profile_name=…)` plays every seed in both orientations.
