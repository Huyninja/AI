# Gnar's rock rules vs coaching choices (experimental)

**Not evidence.** experimental sensitivity analysis under stated assumptions for two unsourced mechanics; no result here may be used as an evidence-backed coach label, as training data, or to close a milestone. Regenerate with `python -m tft_set19.gnar_rules`.

Rules profile `flex-v2-board-gnar-rules` (`727850cf63da…`): 8 settings of the two unsourced mechanics, baseline = the rock never crits, its Attack Speed stacks and applies to the next attack. Sources checked are in `research/combat-19.1/gnar_rock_evidence.json`; none states either mechanic.

Seeds 950000-950063 (64), both seats, against `eight_front_anchor` and `eight_back_carry`. Arms are paired by opponent, seat and seed; each setting is tested on the pairs both arms settle under it (sign test, alpha 0.05; a draw (mutual elimination) counts as not a win).

## How to read this

Three different levels, each counted once in its own unit:

1. **Recommendation (per cell).** A cell is one choice x opponent x seat (8 cells). It *reverses* when two settings each give a significant preference (sign test, alpha 0.05), for different arms. Reversals: **0 of 8**.
2. **Observed lean (per cell).** The observed direction (win-rate discordance, else margin sign count; significant or not) is the same under every setting that has one. Stable in **7 of 8** cells. A lean is not a recommendation: most leans are not significant.
3. **Per-seed margin reversal (one paired seed).** On one seed of one cell the variant-minus-base margin is positive under one setting and negative under another (among settings where both arms settle); a single seed, never a recommendation. **13** of 512 paired seeds (identities in `reading_guide.per_seed_margin_reversals`). A seed reversing does not move a recommendation unless enough seeds move together.

**HP-margin direction.** Margin = the trial board's surviving HP minus the opponent's (shields excluded) at the end. On a loss the trial board has 0 left, so the margin is minus the HP the opponent kept: -3197 is a smaller loss than -3227 (the opponent kept 30 HP less). 'Variant higher' means the variant won by more or lost by less.

**Mean difference vs sign count.** mean_difference is the mean of the paired variant-minus-base margins; the sign count is how many pairs the variant is higher or lower. The sign test uses the count only. They point different ways in 5 cell-settings; e.g. gnar_position vs eight_front_anchor, blue, baseline: mean -6.4 HP but the variant is higher on 18 and lower on 17 of 35 pairs.

**Worked seed** (gnar_position vs eight_back_carry, red, seed 950000; base = gnar front (r1c5), variant = gnar back (r4c4)):

| Setting | Base result, margin | Variant result, margin | Better on this seed |
|---|---|---|---|
| baseline | loss, -3226.62 | loss, -3197.27 | variant |
| attack_speed=stack_after_next | loss, -3249.69 | loss, -3197.27 | variant |
| attack_speed=single_now | loss, -3226.62 | loss, -3254.61 | base |
| attack_speed=single_after_next | loss, -3249.69 | loss, -3254.61 | base |
| crit=attack_roll | loss, -3226.62 | loss, -3324.63 | base |
| crit=attack_roll + attack_speed=stack_after_next | loss, -3249.69 | loss, -3324.63 | base |
| crit=attack_roll + attack_speed=single_now | loss, -3226.62 | loss, -3324.63 | base |
| crit=attack_roll + attack_speed=single_after_next | loss, -3249.69 | loss, -3324.63 | base |

```sh
python -m tft_set19.gnar_rules seed --choice gnar_position --opponent eight_back_carry --seat red --seed 950000
```

## Summary

- Cells (choice x opponent x seat): 8; cell-settings: 64.
- Recommendation across the 8 settings: 7 agree, 1 partial (significant under some settings only), 0 reverse.
- Observed lean (significant or not) is the same under every setting in 7 of 8 cells.
- Significant preferences: 22 of 64 cell-settings.
- Pairs: 4096 paired; 2268 win-rate eligible; 2268 settled margins (104 tied); 0 both-draw; 0 with a timeout; 1828 with a refusal.
- Arm-seeds across settings: 701 one result under all settings, 0 winner changes with every setting resolved, 0 winner changes with another setting unresolved, 22 incomplete (one result where resolved, unresolved elsewhere), 301 unresolved under every setting.
- Refused arm-fights (of 8192), by entity and field: {'DA_Xayah19 ability.armor_floor': 2500}. Gnar threw a rock in 5692 resolved arm-fights; a rock crit in 1516 arm-fights (only possible under attack_roll).
- Settled pairs where both arms lose (a preference there can only be a smaller loss): 2226 of 2268.
- Pair-seeds by margin direction across settings: {'robust_variant': 112, 'robust_base': 137, 'reverses': 13, 'reverses_and_incomplete': 0, 'tied_in_some_setting': 13, 'incomplete': 237}.
- Cross-check of the per-setting replays against the engine's own assumption check (arm-seeds): {'baseline_refused_alternatives_replayed_here_only': 309, 'verified': 715}. A baseline the engine refuses plays no alternatives, so for those arm-seeds the alternatives are this module's replays only.

Most informative seed: gnar_position vs eight_back_carry, red, seed 950000 (comparison reverses: True; arms with a winner change: 0).

```sh
python -m tft_set19.gnar_rules seed --choice gnar_position --opponent eight_back_carry --seat red --seed 950000
```

## gnar_position: Gnar in the front row (as shipped) or the back row?

Base: gnar front (r1c5); variant: gnar back (r4c4). Accounting (both arms): {'level': 8, 'unit_gold': 16, 'stars': {'1': 8, '2': 0, '3': 0}, 'belts': 0}.

### vs `eight_front_anchor`

Evidence profiles (both arms, both seats): `flex-v2-board`: {'unsupported: DA_Gnar19 passive.rock_crit': 256}; `flex-v2-board-checked`: {'unsupported: DA_Gnar19 passive.rock_crit': 256}

**blue**: recommendation agrees (no preference); lean differs; winner changes: base 0, variant 0; incomplete: base 1, variant 1; unresolved under every setting: base 24, variant 11; margin reverses on 1 seeds.

Refusals by setting (arm-fights): baseline: DA_Xayah19 ability.armor_floor x36; attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x37; attack_speed=single_now: DA_Xayah19 ability.armor_floor x37; attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x37; crit=attack_roll: DA_Xayah19 ability.armor_floor x35; crit=attack_roll + attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x36; crit=attack_roll + attack_speed=single_now: DA_Xayah19 ability.armor_floor x36; crit=attack_roll + attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x36.

| Setting | Win pairs | Base/variant wins | Favours b/v | p | Margin pairs (b>, v>, tie) | p | Both lose | Draw/timeout/refused | Prefers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| baseline | 35/64 | 0/0 | 0/0 | 1 | 35 (17, 18, 0) | 1 | 35 | 0/0/29 | — |
| attack_speed=stack_after_next | 34/64 | 0/0 | 0/0 | 1 | 34 (18, 16, 0) | 0.8642 | 34 | 0/0/30 | — |
| attack_speed=single_now | 34/64 | 0/0 | 0/0 | 1 | 34 (18, 16, 0) | 0.8642 | 34 | 0/0/30 | — |
| attack_speed=single_after_next | 34/64 | 0/0 | 0/0 | 1 | 34 (18, 16, 0) | 0.8642 | 34 | 0/0/30 | — |
| crit=attack_roll | 36/64 | 0/0 | 0/0 | 1 | 36 (17, 19, 0) | 0.8679 | 36 | 0/0/28 | — |
| crit=attack_roll + attack_speed=stack_after_next | 35/64 | 0/0 | 0/0 | 1 | 35 (17, 18, 0) | 1 | 35 | 0/0/29 | — |
| crit=attack_roll + attack_speed=single_now | 35/64 | 0/0 | 0/0 | 1 | 35 (17, 18, 0) | 1 | 35 | 0/0/29 | — |
| crit=attack_roll + attack_speed=single_after_next | 35/64 | 0/0 | 0/0 | 1 | 35 (17, 18, 0) | 1 | 35 | 0/0/29 | — |

**red**: recommendation agrees (no preference); lean agrees (variant); winner changes: base 0, variant 0; incomplete: base 0, variant 0; unresolved under every setting: base 18, variant 17; margin reverses on 1 seeds.

Refusals by setting (arm-fights): baseline: DA_Xayah19 ability.armor_floor x35; attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x35; attack_speed=single_now: DA_Xayah19 ability.armor_floor x35; attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x35; crit=attack_roll: DA_Xayah19 ability.armor_floor x35; crit=attack_roll + attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x35; crit=attack_roll + attack_speed=single_now: DA_Xayah19 ability.armor_floor x35; crit=attack_roll + attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x35.

| Setting | Win pairs | Base/variant wins | Favours b/v | p | Margin pairs (b>, v>, tie) | p | Both lose | Draw/timeout/refused | Prefers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| baseline | 36/64 | 0/0 | 0/0 | 1 | 36 (13, 23, 0) | 0.1325 | 36 | 0/0/28 | — |
| attack_speed=stack_after_next | 36/64 | 0/0 | 0/0 | 1 | 36 (13, 23, 0) | 0.1325 | 36 | 0/0/28 | — |
| attack_speed=single_now | 36/64 | 0/0 | 0/0 | 1 | 36 (13, 23, 0) | 0.1325 | 36 | 0/0/28 | — |
| attack_speed=single_after_next | 36/64 | 0/0 | 0/0 | 1 | 36 (13, 23, 0) | 0.1325 | 36 | 0/0/28 | — |
| crit=attack_roll | 36/64 | 0/0 | 0/0 | 1 | 36 (14, 22, 0) | 0.243 | 36 | 0/0/28 | — |
| crit=attack_roll + attack_speed=stack_after_next | 36/64 | 0/0 | 0/0 | 1 | 36 (13, 23, 0) | 0.1325 | 36 | 0/0/28 | — |
| crit=attack_roll + attack_speed=single_now | 36/64 | 0/0 | 0/0 | 1 | 36 (14, 22, 0) | 0.243 | 36 | 0/0/28 | — |
| crit=attack_roll + attack_speed=single_after_next | 36/64 | 0/0 | 0/0 | 1 | 36 (13, 23, 0) | 0.1325 | 36 | 0/0/28 | — |

### vs `eight_back_carry`

Evidence profiles (both arms, both seats): `flex-v2-board`: {'unsupported: DA_Gnar19 passive.rock_crit': 256}; `flex-v2-board-checked`: {'unsupported: DA_Gnar19 passive.rock_crit': 256}

**blue**: recommendation agrees (no preference); lean agrees (variant); winner changes: base 0, variant 0; incomplete: base 0, variant 5; unresolved under every setting: base 8, variant 21; margin reverses on 3 seeds.

Refusals by setting (arm-fights): baseline: DA_Xayah19 ability.armor_floor x29; attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x31; attack_speed=single_now: DA_Xayah19 ability.armor_floor x30; attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x32; crit=attack_roll: DA_Xayah19 ability.armor_floor x31; crit=attack_roll + attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x32; crit=attack_roll + attack_speed=single_now: DA_Xayah19 ability.armor_floor x32; crit=attack_roll + attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x33.

| Setting | Win pairs | Base/variant wins | Favours b/v | p | Margin pairs (b>, v>, tie) | p | Both lose | Draw/timeout/refused | Prefers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| baseline | 37/64 | 0/0 | 0/0 | 1 | 37 (14, 23, 0) | 0.1877 | 37 | 0/0/27 | — |
| attack_speed=stack_after_next | 36/64 | 0/0 | 0/0 | 1 | 36 (13, 23, 0) | 0.1325 | 36 | 0/0/28 | — |
| attack_speed=single_now | 36/64 | 0/0 | 0/0 | 1 | 36 (15, 21, 0) | 0.405 | 36 | 0/0/28 | — |
| attack_speed=single_after_next | 35/64 | 0/0 | 0/0 | 1 | 35 (13, 22, 0) | 0.1755 | 35 | 0/0/29 | — |
| crit=attack_roll | 35/64 | 0/0 | 0/0 | 1 | 35 (15, 20, 0) | 0.4996 | 35 | 0/0/29 | — |
| crit=attack_roll + attack_speed=stack_after_next | 35/64 | 0/0 | 0/0 | 1 | 35 (14, 21, 0) | 0.3105 | 35 | 0/0/29 | — |
| crit=attack_roll + attack_speed=single_now | 34/64 | 0/0 | 0/0 | 1 | 34 (16, 18, 0) | 0.8642 | 34 | 0/0/30 | — |
| crit=attack_roll + attack_speed=single_after_next | 34/64 | 0/0 | 0/0 | 1 | 34 (14, 20, 0) | 0.3915 | 34 | 0/0/30 | — |

**red**: recommendation agrees (variant); lean agrees (variant); winner changes: base 0, variant 0; incomplete: base 0, variant 9; unresolved under every setting: base 5, variant 15; margin reverses on 2 seeds.

Refusals by setting (arm-fights): baseline: DA_Xayah19 ability.armor_floor x24; attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x26; attack_speed=single_now: DA_Xayah19 ability.armor_floor x24; attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x26; crit=attack_roll: DA_Xayah19 ability.armor_floor x23; crit=attack_roll + attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x26; crit=attack_roll + attack_speed=single_now: DA_Xayah19 ability.armor_floor x23; crit=attack_roll + attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x26.

| Setting | Win pairs | Base/variant wins | Favours b/v | p | Margin pairs (b>, v>, tie) | p | Both lose | Draw/timeout/refused | Prefers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| baseline | 42/64 | 0/0 | 0/0 | 1 | 42 (13, 29, 0) | 0.01952 | 42 | 0/0/22 | variant (margin) |
| attack_speed=stack_after_next | 41/64 | 0/0 | 0/0 | 1 | 41 (10, 31, 0) | 0.00145 | 41 | 0/0/23 | variant (margin) |
| attack_speed=single_now | 42/64 | 0/0 | 0/0 | 1 | 42 (14, 28, 0) | 0.04356 | 42 | 0/0/22 | variant (margin) |
| attack_speed=single_after_next | 41/64 | 0/0 | 0/0 | 1 | 41 (11, 30, 0) | 0.004324 | 41 | 0/0/23 | variant (margin) |
| crit=attack_roll | 43/64 | 0/0 | 0/0 | 1 | 43 (14, 29, 0) | 0.03154 | 43 | 0/0/21 | variant (margin) |
| crit=attack_roll + attack_speed=stack_after_next | 41/64 | 0/0 | 0/0 | 1 | 41 (11, 30, 0) | 0.004324 | 41 | 0/0/23 | variant (margin) |
| crit=attack_roll + attack_speed=single_now | 43/64 | 0/0 | 0/0 | 1 | 43 (14, 29, 0) | 0.03154 | 43 | 0/0/21 | variant (margin) |
| crit=attack_roll + attack_speed=single_after_next | 41/64 | 0/0 | 0/0 | 1 | 41 (11, 30, 0) | 0.004324 | 41 | 0/0/23 | variant (margin) |

## gnar_belt: second Belt on Taric (both Belts on the front two) or on Gnar?

Base: Belts on Taric and Annie; variant: Belts on Gnar and Annie. Accounting (both arms): {'level': 8, 'unit_gold': 16, 'stars': {'1': 8, '2': 0, '3': 0}, 'belts': 2}.

### vs `eight_front_anchor`

Evidence profiles (both arms, both seats): `flex-v2-board`: {'unsupported: DA_Gnar19 passive.rock_crit': 256}; `flex-v2-board-checked`: {'unsupported: DA_Gnar19 passive.rock_crit': 256}

**blue**: recommendation partial; lean agrees (base); winner changes: base 0, variant 0; incomplete: base 0, variant 0; unresolved under every setting: base 34, variant 34; margin reverses on 2 seeds.

Refusals by setting (arm-fights): baseline: DA_Xayah19 ability.armor_floor x68; attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x68; attack_speed=single_now: DA_Xayah19 ability.armor_floor x68; attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x68; crit=attack_roll: DA_Xayah19 ability.armor_floor x68; crit=attack_roll + attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x68; crit=attack_roll + attack_speed=single_now: DA_Xayah19 ability.armor_floor x68; crit=attack_roll + attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x68.

| Setting | Win pairs | Base/variant wins | Favours b/v | p | Margin pairs (b>, v>, tie) | p | Both lose | Draw/timeout/refused | Prefers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| baseline | 25/64 | 0/0 | 0/0 | 1 | 25 (18, 6, 1) | 0.02266 | 25 | 0/0/39 | base (margin) |
| attack_speed=stack_after_next | 25/64 | 0/0 | 0/0 | 1 | 25 (17, 7, 1) | 0.06391 | 25 | 0/0/39 | — |
| attack_speed=single_now | 25/64 | 0/0 | 0/0 | 1 | 25 (17, 7, 1) | 0.06391 | 25 | 0/0/39 | — |
| attack_speed=single_after_next | 25/64 | 0/0 | 0/0 | 1 | 25 (18, 6, 1) | 0.02266 | 25 | 0/0/39 | base (margin) |
| crit=attack_roll | 25/64 | 0/0 | 0/0 | 1 | 25 (18, 6, 1) | 0.02266 | 25 | 0/0/39 | base (margin) |
| crit=attack_roll + attack_speed=stack_after_next | 25/64 | 0/0 | 0/0 | 1 | 25 (18, 6, 1) | 0.02266 | 25 | 0/0/39 | base (margin) |
| crit=attack_roll + attack_speed=single_now | 25/64 | 0/0 | 0/0 | 1 | 25 (18, 6, 1) | 0.02266 | 25 | 0/0/39 | base (margin) |
| crit=attack_roll + attack_speed=single_after_next | 25/64 | 0/0 | 0/0 | 1 | 25 (19, 5, 1) | 0.006611 | 25 | 0/0/39 | base (margin) |

**red**: recommendation agrees (no preference); lean agrees (base); winner changes: base 0, variant 0; incomplete: base 1, variant 0; unresolved under every setting: base 32, variant 33; margin reverses on 0 seeds.

Refusals by setting (arm-fights): baseline: DA_Xayah19 ability.armor_floor x65; attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x66; attack_speed=single_now: DA_Xayah19 ability.armor_floor x65; attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x66; crit=attack_roll: DA_Xayah19 ability.armor_floor x65; crit=attack_roll + attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x66; crit=attack_roll + attack_speed=single_now: DA_Xayah19 ability.armor_floor x65; crit=attack_roll + attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x66.

| Setting | Win pairs | Base/variant wins | Favours b/v | p | Margin pairs (b>, v>, tie) | p | Both lose | Draw/timeout/refused | Prefers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| baseline | 27/64 | 0/0 | 0/0 | 1 | 27 (18, 9, 0) | 0.1221 | 27 | 0/0/37 | — |
| attack_speed=stack_after_next | 27/64 | 0/0 | 0/0 | 1 | 27 (18, 9, 0) | 0.1221 | 27 | 0/0/37 | — |
| attack_speed=single_now | 27/64 | 0/0 | 0/0 | 1 | 27 (18, 9, 0) | 0.1221 | 27 | 0/0/37 | — |
| attack_speed=single_after_next | 27/64 | 0/0 | 0/0 | 1 | 27 (18, 9, 0) | 0.1221 | 27 | 0/0/37 | — |
| crit=attack_roll | 27/64 | 0/0 | 0/0 | 1 | 27 (18, 9, 0) | 0.1221 | 27 | 0/0/37 | — |
| crit=attack_roll + attack_speed=stack_after_next | 27/64 | 0/0 | 0/0 | 1 | 27 (18, 9, 0) | 0.1221 | 27 | 0/0/37 | — |
| crit=attack_roll + attack_speed=single_now | 27/64 | 0/0 | 0/0 | 1 | 27 (18, 9, 0) | 0.1221 | 27 | 0/0/37 | — |
| crit=attack_roll + attack_speed=single_after_next | 27/64 | 0/0 | 0/0 | 1 | 27 (18, 9, 0) | 0.1221 | 27 | 0/0/37 | — |

### vs `eight_back_carry`

Evidence profiles (both arms, both seats): `flex-v2-board`: {'unsupported: DA_Gnar19 passive.rock_crit': 256}; `flex-v2-board-checked`: {'unsupported: DA_Gnar19 passive.rock_crit': 256}

**blue**: recommendation agrees (base); lean agrees (base); winner changes: base 0, variant 0; incomplete: base 4, variant 1; unresolved under every setting: base 16, variant 8; margin reverses on 1 seeds.

Refusals by setting (arm-fights): baseline: DA_Xayah19 ability.armor_floor x27; attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x27; attack_speed=single_now: DA_Xayah19 ability.armor_floor x27; attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x27; crit=attack_roll: DA_Xayah19 ability.armor_floor x26; crit=attack_roll + attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x27; crit=attack_roll + attack_speed=single_now: DA_Xayah19 ability.armor_floor x26; crit=attack_roll + attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x27.

| Setting | Win pairs | Base/variant wins | Favours b/v | p | Margin pairs (b>, v>, tie) | p | Both lose | Draw/timeout/refused | Prefers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| baseline | 41/64 | 3/1 | 2/0 | 0.5 | 41 (27, 6, 8) | 0.0003241 | 38 | 0/0/23 | base (margin) |
| attack_speed=stack_after_next | 42/64 | 4/1 | 3/0 | 0.25 | 42 (28, 6, 8) | 0.0001951 | 38 | 0/0/22 | base (margin) |
| attack_speed=single_now | 41/64 | 3/1 | 2/0 | 0.5 | 41 (27, 6, 8) | 0.0003241 | 38 | 0/0/23 | base (margin) |
| attack_speed=single_after_next | 42/64 | 4/1 | 3/0 | 0.25 | 42 (28, 6, 8) | 0.0001951 | 38 | 0/0/22 | base (margin) |
| crit=attack_roll | 42/64 | 3/1 | 2/0 | 0.5 | 42 (29, 5, 8) | 3.856e-05 | 39 | 0/0/22 | base (margin) |
| crit=attack_roll + attack_speed=stack_after_next | 42/64 | 3/1 | 2/0 | 0.5 | 42 (29, 5, 8) | 3.856e-05 | 39 | 0/0/22 | base (margin) |
| crit=attack_roll + attack_speed=single_now | 42/64 | 3/1 | 2/0 | 0.5 | 42 (29, 5, 8) | 3.856e-05 | 39 | 0/0/22 | base (margin) |
| crit=attack_roll + attack_speed=single_after_next | 42/64 | 3/1 | 2/0 | 0.5 | 42 (29, 5, 8) | 3.856e-05 | 39 | 0/0/22 | base (margin) |

**red**: recommendation agrees (no preference); lean agrees (base); winner changes: base 0, variant 0; incomplete: base 0, variant 0; unresolved under every setting: base 14, variant 11; margin reverses on 3 seeds.

Refusals by setting (arm-fights): baseline: DA_Xayah19 ability.armor_floor x25; attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x25; attack_speed=single_now: DA_Xayah19 ability.armor_floor x25; attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x25; crit=attack_roll: DA_Xayah19 ability.armor_floor x25; crit=attack_roll + attack_speed=stack_after_next: DA_Xayah19 ability.armor_floor x25; crit=attack_roll + attack_speed=single_now: DA_Xayah19 ability.armor_floor x25; crit=attack_roll + attack_speed=single_after_next: DA_Xayah19 ability.armor_floor x25.

| Setting | Win pairs | Base/variant wins | Favours b/v | p | Margin pairs (b>, v>, tie) | p | Both lose | Draw/timeout/refused | Prefers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| baseline | 42/64 | 1/1 | 1/1 | 1 | 42 (25, 13, 4) | 0.07295 | 40 | 0/0/22 | — |
| attack_speed=stack_after_next | 42/64 | 1/1 | 1/1 | 1 | 42 (24, 14, 4) | 0.1433 | 40 | 0/0/22 | — |
| attack_speed=single_now | 42/64 | 1/1 | 1/1 | 1 | 42 (25, 13, 4) | 0.07295 | 40 | 0/0/22 | — |
| attack_speed=single_after_next | 42/64 | 1/1 | 1/1 | 1 | 42 (24, 14, 4) | 0.1433 | 40 | 0/0/22 | — |
| crit=attack_roll | 42/64 | 1/1 | 1/1 | 1 | 42 (25, 13, 4) | 0.07295 | 40 | 0/0/22 | — |
| crit=attack_roll + attack_speed=stack_after_next | 42/64 | 1/1 | 1/1 | 1 | 42 (24, 14, 4) | 0.1433 | 40 | 0/0/22 | — |
| crit=attack_roll + attack_speed=single_now | 42/64 | 1/1 | 1/1 | 1 | 42 (25, 13, 4) | 0.07295 | 40 | 0/0/22 | — |
| crit=attack_roll + attack_speed=single_after_next | 42/64 | 1/1 | 1/1 | 1 | 42 (24, 14, 4) | 0.1433 | 40 | 0/0/22 | — |
