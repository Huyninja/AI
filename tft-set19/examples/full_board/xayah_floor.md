# Xayah's Armor floor: refused fights and coaching choices (experimental)

**Not evidence.** experimental sensitivity analysis: Xayah's Armor floor and Gnar's rock rules are unsourced for 19.1; no row here (recovered, settled or otherwise) may be used as an evidence-backed coach label, as training data, or to close a milestone. Regenerate with `python -m tft_set19.xayah_floor`.

Floor profile `flex-v2-board-gnar-floor` (`923f4f0f7c57…`, baseline cap_zero) and rules profile `flex-v2-board-gnar-rules` (`727850cf63da…`, refuse). Sources checked: `research/combat-19.1/xayah_armor_floor_evidence.json`; none settles the floor for 19.1. Floor rules: `refuse` = evidence default: a cut past 0 stays pending; refused at the next Armor read; `cap_zero` = Armor stops at 0; `below_zero_league` = Armor goes negative; physical damage x (2 - 100/(100 - Armor)) below 0 (League of Legends' formula; no TFT source). Fixed (not varied): armor reduction order: damage, then the cut if the target lives (not varied); armor reduction duration: rest of combat (not varied).

Same development boards as `gnar_rules`: 8 cells (choice x opponent x seat), seeds 950000-950063 (64), 24 settings (3 floor rules x 8 Gnar rock settings). margin = the trial board's surviving HP minus the opponent's (shields excluded) at the end. On a loss the trial board has 0 left, so the margin is minus the HP the opponent kept: -3197 is a smaller loss than -3227 (the opponent kept 30 HP less). 'Variant higher' means the variant won by more or lost by less.

## Refusals the floor rule decides

- Arm-fights per floor rule: 8192 (8 cells x 64 seeds x 2 arms x 8 Gnar settings).
- The pre-deferral rule (stop at the first cut past 0) refused **2500**. Deferring the refusal to the next Armor read recovers **0** of them: in 2500 the pending Armor reduction was actually read by a later hit, so the evidence rule `refuse` still stops there, and 0 finished under it (a fight finishes under `refuse` only if the pending reduction is never read, and then every floor rule gives the same result).
- Still refused under `refuse`: 2500 at `ability.armor_floor`; 0 for other reasons.
- Of the 2500 floor refusals: **2500 settle under both alternatives**, 0 under one, 0 under neither.
- `cap_zero` vs `below_zero_league` on the same arm-fight (both settled): 8 different winners (0 involving a draw), 1616 same winner with different HP, 6568 identical.

## Does a coaching choice change?

- Per-seed better arm (result first, then margin), `cap_zero` vs `below_zero_league` at the same Gnar setting, counted once per (cell, seed, Gnar setting): 4096 comparisons, 4096 with all four arm-fights settled: 4094 same better arm, **2 action reversals**, 0 tie vs an arm.
- Recommendation per cell (sign test, alpha 0.05, per setting; *agrees* = one preference under every setting): `checked_16`: {'agrees': 7, 'partial': 1, 'reverses': 0}; `refuse`: {'agrees': 7, 'partial': 1, 'reverses': 0}; `cap_zero`: {'agrees': 7, 'partial': 1, 'reverses': 0}; `below_zero_league`: {'agrees': 7, 'partial': 1, 'reverses': 0}.
- Cells where any setting prefers the opposite arm (a direction reversal): **0 of 8**. Cells whose set of per-setting preferences differs between floor rules: 4: gnar_position vs eight_back_carry blue (significance only: refuse none, cap_zero none/variant, below_zero_league none/variant); gnar_belt vs eight_front_anchor blue (significance only: refuse none/base, cap_zero base, below_zero_league base); gnar_belt vs eight_front_anchor red (significance only: refuse none, cap_zero base, below_zero_league base); gnar_belt vs eight_back_carry red (significance only: refuse none, cap_zero base, below_zero_league base). 'none' = no significant preference under some setting; the refused fights shrink `refuse`'s denominators, so settling them can make a preference significant without changing its direction.
- Winner changes caused by the floor rule (cap_zero vs below_zero_league, same Gnar setting): 8 arm-fights from 1 arm-seed(s). Winner changes across Gnar's 8 settings under one floor rule (arm-seeds): `cap_zero` 2 (2 hidden under `refuse` by a refusal); `below_zero_league` 2 (2 hidden under `refuse` by a refusal).
- Win counts that differ between cap_zero and below_zero_league (an actual win-rate change, not HP): gnar_belt vs eight_back_carry red, baseline: base/variant wins 8/2 (p 0.07) vs 9/2 (p 0.039) of 64; gnar_belt vs eight_back_carry red, gnar_rock_attack_speed=stack_after_next: base/variant wins 8/3 (p 0.12) vs 9/3 (p 0.07) of 64; gnar_belt vs eight_back_carry red, gnar_rock_attack_speed=single_now: base/variant wins 8/2 (p 0.07) vs 9/2 (p 0.039) of 64; gnar_belt vs eight_back_carry red, gnar_rock_attack_speed=single_after_next: base/variant wins 8/3 (p 0.12) vs 9/3 (p 0.07) of 64; gnar_belt vs eight_back_carry red, gnar_rock_crit=attack_roll: base/variant wins 8/2 (p 0.07) vs 9/2 (p 0.039) of 64; gnar_belt vs eight_back_carry red, gnar_rock_crit=attack_roll + gnar_rock_attack_speed=stack_after_next: base/variant wins 8/3 (p 0.12) vs 9/3 (p 0.07) of 64; gnar_belt vs eight_back_carry red, gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now: base/variant wins 8/2 (p 0.07) vs 9/2 (p 0.039) of 64; gnar_belt vs eight_back_carry red, gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_after_next: base/variant wins 8/3 (p 0.12) vs 9/3 (p 0.07) of 64.
- One field changed from the floor baseline (cap_zero, never, stack_now): 2 of 40 cell-settings prefer differently from the baseline. Two or more fields (interactions): 4 of 80.
- Denominators (pairs, summed over cells and Gnar settings): `refuse` win-eligible 2268, margin-settled 2268; `cap_zero` win-eligible 4096, margin-settled 4096; `below_zero_league` win-eligible 4096, margin-settled 4096. Pairs settled under all 16 alternative settings (common denominator): 512 of 512.
- Arm-seeds across the 16 alternative settings: {'stable': 1021, 'winner_change': 3, 'winner_change_and_incomplete': 0, 'incomplete': 0, 'unresolved_everywhere': 0}. Pair-seeds: {'robust_variant': 184, 'robust_base': 283, 'reverses': 27, 'reverses_and_incomplete': 0, 'tied_in_some_setting': 18, 'incomplete': 0}.
- Cross-check of the replays against each profile's own assumption check (arm-seeds): {'flex-v2-board-gnar-floor: verified': 1024, 'flex-v2-board-gnar-rules: baseline_refused_alternatives_replayed_here_only': 309, 'flex-v2-board-gnar-rules: verified': 715}.

## Worked replay

gnar_belt vs eight_back_carry, red, seed 950005, base arm (Belts on Taric and Annie), Gnar setting baseline: recovered, the alternatives disagree on the winner.

```sh
python -m tft_set19.xayah_floor replay --choice gnar_belt --opponent eight_back_carry --seat red --seed 950005 --arm base --gnar 'baseline'
```

**refuse**: refused, margin n/a, 9.5 s; refused DA_Xayah19 ability.armor_floor: blue:Yunara_2: 1 Armor reduction below 0 pending since 9.5 s and this feather hit reads Armor; no 19.1 source says whether Armor can fall below 0.
- 9.5 s red:Xayah1* -> blue:Yunara_2: Armor 25 before, 26 feathers landed (16.01 raw each), cast interrupted by the refusal; crossed 0 at feather 26 (armor_floor_pending); target HP after the last feather 678.333.
- Crossing target blue:Yunara_2: no result (refused before the end).

**cap_zero**: loss, margin -906.68, 25.8 s.
- 9.5 s red:Xayah1* -> blue:Yunara_2: Armor 25 before, 30 feathers landed (16.01 raw each), Armor after 0.0; crossed 0 at feather 26 (armor_floor_cut); target HP after the last feather 614.293.
- 18.75 s red:Xayah1* -> blue:Yunara_1: Armor 25 before, 1 feathers landed (16.01 raw each), Armor after 25; target HP after the last feather 0.0.
- Crossing target blue:Yunara_2: died at 14.5 s (attack by red:Xayah1*).

**below_zero_league**: win, margin 594.6, 26.6333 s.
- 9.5 s red:Xayah1* -> blue:Yunara_2: Armor 25 before, 30 feathers landed (16.01 raw each), Armor after -5; crossed 0 at feather 26 (armor_floor_cut); target HP after the last feather 612.739.
- 19.4167 s red:Xayah1* -> blue:Karthus_2: Armor 30 before, 30 feathers landed (16.01 raw each), Armor after 0; target HP after the last feather 643.335.
- Crossing target blue:Yunara_2: died at 14.2857 s (attack by red:Neeko1*).

## gnar_position: Gnar in the front row (as shipped) or the back row?

Base: gnar front (r1c5); variant: gnar back (r4c4).

### vs `eight_front_anchor`, blue

Recommendation: `refuse` agrees (none); `cap_zero` agrees (none); `below_zero_league` agrees (none); all 16 alternative settings: agrees (none). Floor refusals 290: recovered by both 290, one 0, neither 0. Floor winner changes 0, HP-only 206; action reversals 0. Common settled pairs: 64 of 64.

| Gnar setting | refuse: win pairs, b/v wins, p, prefers | cap_zero | below_zero_league |
|---|---|---|---|
| baseline | 35, 0/0, 1; margin 35 (17/18), 1; **—** | 64, 0/0, 1; margin 64 (39/25), 0.1; **—** | 64, 0/0, 1; margin 64 (39/25), 0.1; **—** |
| gnar_rock_attack_speed=stack_after_next | 34, 0/0, 1; margin 34 (18/16), 0.86; **—** | 64, 0/0, 1; margin 64 (40/24), 0.06; **—** | 64, 0/0, 1; margin 64 (40/24), 0.06; **—** |
| gnar_rock_attack_speed=single_now | 34, 0/0, 1; margin 34 (18/16), 0.86; **—** | 64, 0/0, 1; margin 64 (40/24), 0.06; **—** | 64, 0/0, 1; margin 64 (40/24), 0.06; **—** |
| gnar_rock_attack_speed=single_after_next | 34, 0/0, 1; margin 34 (18/16), 0.86; **—** | 64, 0/0, 1; margin 64 (40/24), 0.06; **—** | 64, 0/0, 1; margin 64 (40/24), 0.06; **—** |
| gnar_rock_crit=attack_roll | 36, 0/0, 1; margin 36 (17/19), 0.87; **—** | 64, 0/0, 1; margin 64 (38/26), 0.17; **—** | 64, 0/0, 1; margin 64 (38/26), 0.17; **—** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=stack_after_next | 35, 0/0, 1; margin 35 (17/18), 1; **—** | 64, 0/0, 1; margin 64 (37/27), 0.26; **—** | 64, 0/0, 1; margin 64 (37/27), 0.26; **—** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now | 35, 0/0, 1; margin 35 (17/18), 1; **—** | 64, 0/0, 1; margin 64 (38/26), 0.17; **—** | 64, 0/0, 1; margin 64 (38/26), 0.17; **—** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_after_next | 35, 0/0, 1; margin 35 (17/18), 1; **—** | 64, 0/0, 1; margin 64 (37/27), 0.26; **—** | 64, 0/0, 1; margin 64 (37/27), 0.26; **—** |

### vs `eight_front_anchor`, red

Recommendation: `refuse` agrees (none); `cap_zero` agrees (none); `below_zero_league` agrees (none); all 16 alternative settings: agrees (none). Floor refusals 280: recovered by both 280, one 0, neither 0. Floor winner changes 0, HP-only 221; action reversals 2 (seeds 950034 gnar_rock_crit=attack_roll, 950034 gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now). Common settled pairs: 64 of 64.

| Gnar setting | refuse: win pairs, b/v wins, p, prefers | cap_zero | below_zero_league |
|---|---|---|---|
| baseline | 36, 0/0, 1; margin 36 (13/23), 0.13; **—** | 64, 0/0, 1; margin 64 (33/31), 0.9; **—** | 64, 0/0, 1; margin 64 (33/31), 0.9; **—** |
| gnar_rock_attack_speed=stack_after_next | 36, 0/0, 1; margin 36 (13/23), 0.13; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** |
| gnar_rock_attack_speed=single_now | 36, 0/0, 1; margin 36 (13/23), 0.13; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** |
| gnar_rock_attack_speed=single_after_next | 36, 0/0, 1; margin 36 (13/23), 0.13; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** |
| gnar_rock_crit=attack_roll | 36, 0/0, 1; margin 36 (14/22), 0.24; **—** | 64, 0/0, 1; margin 64 (35/29), 0.53; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=stack_after_next | 36, 0/0, 1; margin 36 (13/23), 0.13; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now | 36, 0/0, 1; margin 36 (14/22), 0.24; **—** | 64, 0/0, 1; margin 64 (35/29), 0.53; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_after_next | 36, 0/0, 1; margin 36 (13/23), 0.13; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** | 64, 0/0, 1; margin 64 (34/30), 0.71; **—** |

### vs `eight_back_carry`, blue

Recommendation: `refuse` agrees (none); `cap_zero` partial; `below_zero_league` partial; all 16 alternative settings: partial. Floor refusals 250: recovered by both 250, one 0, neither 0. Floor winner changes 0, HP-only 118; action reversals 0. Common settled pairs: 64 of 64.

| Gnar setting | refuse: win pairs, b/v wins, p, prefers | cap_zero | below_zero_league |
|---|---|---|---|
| baseline | 37, 0/0, 1; margin 37 (14/23), 0.19; **—** | 64, 0/0, 1; margin 64 (23/41), 0.033; **variant** | 64, 0/0, 1; margin 64 (23/41), 0.033; **variant** |
| gnar_rock_attack_speed=stack_after_next | 36, 0/0, 1; margin 36 (13/23), 0.13; **—** | 64, 0/0, 1; margin 64 (22/42), 0.017; **variant** | 64, 0/0, 1; margin 64 (22/42), 0.017; **variant** |
| gnar_rock_attack_speed=single_now | 36, 0/0, 1; margin 36 (15/21), 0.41; **—** | 64, 0/0, 1; margin 64 (24/40), 0.06; **—** | 64, 0/0, 1; margin 64 (24/40), 0.06; **—** |
| gnar_rock_attack_speed=single_after_next | 35, 0/0, 1; margin 35 (13/22), 0.18; **—** | 64, 0/0, 1; margin 64 (22/42), 0.017; **variant** | 64, 0/0, 1; margin 64 (22/42), 0.017; **variant** |
| gnar_rock_crit=attack_roll | 35, 0/0, 1; margin 35 (15/20), 0.5; **—** | 64, 0/0, 1; margin 64 (24/40), 0.06; **—** | 64, 0/0, 1; margin 64 (24/40), 0.06; **—** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=stack_after_next | 35, 0/0, 1; margin 35 (14/21), 0.31; **—** | 64, 0/0, 1; margin 64 (23/41), 0.033; **variant** | 64, 0/0, 1; margin 64 (23/41), 0.033; **variant** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now | 34, 0/0, 1; margin 34 (16/18), 0.86; **—** | 64, 0/0, 1; margin 64 (25/39), 0.1; **—** | 64, 0/0, 1; margin 64 (25/39), 0.1; **—** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_after_next | 34, 0/0, 1; margin 34 (14/20), 0.39; **—** | 64, 0/0, 1; margin 64 (23/41), 0.033; **variant** | 64, 0/0, 1; margin 64 (23/41), 0.033; **variant** |

### vs `eight_back_carry`, red

Recommendation: `refuse` agrees (variant); `cap_zero` agrees (variant); `below_zero_league` agrees (variant); all 16 alternative settings: agrees (variant). Floor refusals 198: recovered by both 198, one 0, neither 0. Floor winner changes 0, HP-only 102; action reversals 0. Common settled pairs: 64 of 64.

| Gnar setting | refuse: win pairs, b/v wins, p, prefers | cap_zero | below_zero_league |
|---|---|---|---|
| baseline | 42, 0/0, 1; margin 42 (13/29), 0.02; **variant** | 64, 0/0, 1; margin 64 (20/44), 0.0037; **variant** | 64, 0/0, 1; margin 64 (20/44), 0.0037; **variant** |
| gnar_rock_attack_speed=stack_after_next | 41, 0/0, 1; margin 41 (10/31), 0.0015; **variant** | 64, 0/0, 1; margin 64 (15/49), 2.4e-05; **variant** | 64, 0/0, 1; margin 64 (15/49), 2.4e-05; **variant** |
| gnar_rock_attack_speed=single_now | 42, 0/0, 1; margin 42 (14/28), 0.044; **variant** | 64, 0/0, 1; margin 64 (22/42), 0.017; **variant** | 64, 0/0, 1; margin 64 (22/42), 0.017; **variant** |
| gnar_rock_attack_speed=single_after_next | 41, 0/0, 1; margin 41 (11/30), 0.0043; **variant** | 64, 0/0, 1; margin 64 (18/46), 0.00062; **variant** | 64, 0/0, 1; margin 64 (18/46), 0.00062; **variant** |
| gnar_rock_crit=attack_roll | 43, 0/0, 1; margin 43 (14/29), 0.032; **variant** | 64, 0/0, 1; margin 64 (21/43), 0.0081; **variant** | 64, 0/0, 1; margin 64 (21/43), 0.0081; **variant** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=stack_after_next | 41, 0/0, 1; margin 41 (11/30), 0.0043; **variant** | 64, 0/0, 1; margin 64 (16/48), 7.7e-05; **variant** | 64, 0/0, 1; margin 64 (16/48), 7.7e-05; **variant** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now | 43, 0/0, 1; margin 43 (14/29), 0.032; **variant** | 64, 0/0, 1; margin 64 (22/42), 0.017; **variant** | 64, 0/0, 1; margin 64 (22/42), 0.017; **variant** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_after_next | 41, 0/0, 1; margin 41 (11/30), 0.0043; **variant** | 64, 0/0, 1; margin 64 (18/46), 0.00062; **variant** | 64, 0/0, 1; margin 64 (18/46), 0.00062; **variant** |

## gnar_belt: second Belt on Taric (both Belts on the front two) or on Gnar?

Base: Belts on Taric and Annie; variant: Belts on Gnar and Annie.

### vs `eight_front_anchor`, blue

Recommendation: `refuse` partial; `cap_zero` agrees (base); `below_zero_league` agrees (base); all 16 alternative settings: agrees (base). Floor refusals 544: recovered by both 544, one 0, neither 0. Floor winner changes 0, HP-only 405; action reversals 0. Common settled pairs: 64 of 64.

| Gnar setting | refuse: win pairs, b/v wins, p, prefers | cap_zero | below_zero_league |
|---|---|---|---|
| baseline | 25, 0/0, 1; margin 25 (18/6), 0.023; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** |
| gnar_rock_attack_speed=stack_after_next | 25, 0/0, 1; margin 25 (17/7), 0.064; **—** | 64, 0/0, 1; margin 64 (46/16), 0.00018; **base** | 64, 0/0, 1; margin 64 (46/16), 0.00018; **base** |
| gnar_rock_attack_speed=single_now | 25, 0/0, 1; margin 25 (17/7), 0.064; **—** | 64, 0/0, 1; margin 64 (46/16), 0.00018; **base** | 64, 0/0, 1; margin 64 (46/16), 0.00018; **base** |
| gnar_rock_attack_speed=single_after_next | 25, 0/0, 1; margin 25 (18/6), 0.023; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** |
| gnar_rock_crit=attack_roll | 25, 0/0, 1; margin 25 (18/6), 0.023; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=stack_after_next | 25, 0/0, 1; margin 25 (18/6), 0.023; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now | 25, 0/0, 1; margin 25 (18/6), 0.023; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_after_next | 25, 0/0, 1; margin 25 (19/5), 0.0066; **base** | 64, 0/0, 1; margin 64 (48/14), 1.7e-05; **base** | 64, 0/0, 1; margin 64 (48/14), 1.7e-05; **base** |

### vs `eight_front_anchor`, red

Recommendation: `refuse` agrees (none); `cap_zero` agrees (base); `below_zero_league` agrees (base); all 16 alternative settings: agrees (base). Floor refusals 524: recovered by both 524, one 0, neither 0. Floor winner changes 0, HP-only 396; action reversals 0. Common settled pairs: 64 of 64.

| Gnar setting | refuse: win pairs, b/v wins, p, prefers | cap_zero | below_zero_league |
|---|---|---|---|
| baseline | 27, 0/0, 1; margin 27 (18/9), 0.12; **—** | 64, 0/0, 1; margin 64 (45/17), 0.0005; **base** | 64, 0/0, 1; margin 64 (45/17), 0.0005; **base** |
| gnar_rock_attack_speed=stack_after_next | 27, 0/0, 1; margin 27 (18/9), 0.12; **—** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** |
| gnar_rock_attack_speed=single_now | 27, 0/0, 1; margin 27 (18/9), 0.12; **—** | 64, 0/0, 1; margin 64 (45/17), 0.0005; **base** | 64, 0/0, 1; margin 64 (45/17), 0.0005; **base** |
| gnar_rock_attack_speed=single_after_next | 27, 0/0, 1; margin 27 (18/9), 0.12; **—** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** | 64, 0/0, 1; margin 64 (47/15), 5.8e-05; **base** |
| gnar_rock_crit=attack_roll | 27, 0/0, 1; margin 27 (18/9), 0.12; **—** | 64, 0/0, 1; margin 64 (45/17), 0.0005; **base** | 64, 0/0, 1; margin 64 (45/17), 0.0005; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=stack_after_next | 27, 0/0, 1; margin 27 (18/9), 0.12; **—** | 64, 0/0, 1; margin 64 (46/16), 0.00018; **base** | 64, 0/0, 1; margin 64 (46/16), 0.00018; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now | 27, 0/0, 1; margin 27 (18/9), 0.12; **—** | 64, 0/0, 1; margin 64 (45/17), 0.0005; **base** | 64, 0/0, 1; margin 64 (45/17), 0.0005; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_after_next | 27, 0/0, 1; margin 27 (18/9), 0.12; **—** | 64, 0/0, 1; margin 64 (46/16), 0.00018; **base** | 64, 0/0, 1; margin 64 (46/16), 0.00018; **base** |

### vs `eight_back_carry`, blue

Recommendation: `refuse` agrees (base); `cap_zero` agrees (base); `below_zero_league` agrees (base); all 16 alternative settings: agrees (base). Floor refusals 214: recovered by both 214, one 0, neither 0. Floor winner changes 0, HP-only 92; action reversals 0. Common settled pairs: 64 of 64.

| Gnar setting | refuse: win pairs, b/v wins, p, prefers | cap_zero | below_zero_league |
|---|---|---|---|
| baseline | 41, 3/1, 0.5; margin 41 (27/6), 0.00032; **base** | 64, 9/1, 0.0078; margin 64 (46/8), 1.4e-07; **base** | 64, 9/1, 0.0078; margin 64 (46/8), 1.4e-07; **base** |
| gnar_rock_attack_speed=stack_after_next | 42, 4/1, 0.25; margin 42 (28/6), 0.0002; **base** | 64, 10/1, 0.0039; margin 64 (46/8), 1.4e-07; **base** | 64, 10/1, 0.0039; margin 64 (46/8), 1.4e-07; **base** |
| gnar_rock_attack_speed=single_now | 41, 3/1, 0.5; margin 41 (27/6), 0.00032; **base** | 64, 9/1, 0.0078; margin 64 (46/8), 1.4e-07; **base** | 64, 9/1, 0.0078; margin 64 (46/8), 1.4e-07; **base** |
| gnar_rock_attack_speed=single_after_next | 42, 4/1, 0.25; margin 42 (28/6), 0.0002; **base** | 64, 10/1, 0.0039; margin 64 (46/8), 1.4e-07; **base** | 64, 10/1, 0.0039; margin 64 (46/8), 1.4e-07; **base** |
| gnar_rock_crit=attack_roll | 42, 3/1, 0.5; margin 42 (29/5), 3.9e-05; **base** | 64, 9/1, 0.0078; margin 64 (47/7), 2.3e-08; **base** | 64, 9/1, 0.0078; margin 64 (47/7), 2.3e-08; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=stack_after_next | 42, 3/1, 0.5; margin 42 (29/5), 3.9e-05; **base** | 64, 10/1, 0.0039; margin 64 (47/7), 2.3e-08; **base** | 64, 10/1, 0.0039; margin 64 (47/7), 2.3e-08; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now | 42, 3/1, 0.5; margin 42 (29/5), 3.9e-05; **base** | 64, 9/1, 0.0078; margin 64 (47/7), 2.3e-08; **base** | 64, 9/1, 0.0078; margin 64 (47/7), 2.3e-08; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_after_next | 42, 3/1, 0.5; margin 42 (29/5), 3.9e-05; **base** | 64, 10/1, 0.0039; margin 64 (47/7), 2.3e-08; **base** | 64, 10/1, 0.0039; margin 64 (47/7), 2.3e-08; **base** |

### vs `eight_back_carry`, red

Recommendation: `refuse` agrees (none); `cap_zero` agrees (base); `below_zero_league` agrees (base); all 16 alternative settings: agrees (base). Floor refusals 200: recovered by both 200, one 0, neither 0. Floor winner changes 8, HP-only 76; action reversals 0. Common settled pairs: 64 of 64.

| Gnar setting | refuse: win pairs, b/v wins, p, prefers | cap_zero | below_zero_league |
|---|---|---|---|
| baseline | 42, 1/1, 1; margin 42 (25/13), 0.073; **—** | 64, 8/2, 0.07; margin 64 (43/17), 0.0011; **base** | 64, 9/2, 0.039; margin 64 (43/17), 0.0011; **base** |
| gnar_rock_attack_speed=stack_after_next | 42, 1/1, 1; margin 42 (24/14), 0.14; **—** | 64, 8/3, 0.12; margin 64 (42/18), 0.0027; **base** | 64, 9/3, 0.07; margin 64 (42/18), 0.0027; **base** |
| gnar_rock_attack_speed=single_now | 42, 1/1, 1; margin 42 (25/13), 0.073; **—** | 64, 8/2, 0.07; margin 64 (43/17), 0.0011; **base** | 64, 9/2, 0.039; margin 64 (43/17), 0.0011; **base** |
| gnar_rock_attack_speed=single_after_next | 42, 1/1, 1; margin 42 (24/14), 0.14; **—** | 64, 8/3, 0.12; margin 64 (42/18), 0.0027; **base** | 64, 9/3, 0.07; margin 64 (42/18), 0.0027; **base** |
| gnar_rock_crit=attack_roll | 42, 1/1, 1; margin 42 (25/13), 0.073; **—** | 64, 8/2, 0.07; margin 64 (43/17), 0.0011; **base** | 64, 9/2, 0.039; margin 64 (43/17), 0.0011; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=stack_after_next | 42, 1/1, 1; margin 42 (24/14), 0.14; **—** | 64, 8/3, 0.12; margin 64 (42/18), 0.0027; **base** | 64, 9/3, 0.07; margin 64 (42/18), 0.0027; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_now | 42, 1/1, 1; margin 42 (25/13), 0.073; **—** | 64, 8/2, 0.07; margin 64 (43/17), 0.0011; **base** | 64, 9/2, 0.039; margin 64 (43/17), 0.0011; **base** |
| gnar_rock_crit=attack_roll + gnar_rock_attack_speed=single_after_next | 42, 1/1, 1; margin 42 (24/14), 0.14; **—** | 64, 8/3, 0.12; margin 64 (42/18), 0.0027; **base** | 64, 9/3, 0.07; margin 64 (42/18), 0.0027; **base** |
