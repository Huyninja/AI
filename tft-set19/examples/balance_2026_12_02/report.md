# Ahri fox-fire balance: 19.1 launch vs December 2

Two dated balance versions run the same boards, seeds, budgets, timing profile and rules. The only template difference is checked before anything runs:

- `DA_19_Ahri ability_params.foxfire_damage`: [28, 42, 400] -> [27, 40, 400] (the 3-star 400 keeps its launch provenance; heart damage [235, 350, 2000] unchanged)
- `19.1-launch`: effective 2026-12-01, entry sha256 `a7b705df14f593da`
- `19.1-2026-12-02`: effective 2026-12-02, entry sha256 `e64a91864c05bc30`

Source: Riot, *Teamfight Tactics patch 19.1*, MID-PATCH UPDATES > DECEMBER 2ND > BALANCE CHANGES: "Ahri Foxfire Damage: 28/42 AP → 27/40".

## Overlap with the rest of the December 2 update

Modelled content: combat units Ahri, Karthus, Neeko, Syndra, Taric (combatdata/set19_units.json) and the v2 board roster; implemented combat traits Arcanist, Juggernaut, Ionic Spark; items in rulesets/item_profiles_v3.json. Actual overlap: **Ahri's fox-fire damage only**. Every other line was checked and touches nothing modelled:

- Collab: Reward value lowered on Stage 3/4/5: trait DA_Collab19 is listed in the frozen trait catalog combatdata/set19_traits_v2.json (trait names, members and thresholds; no unit stats); no Collab reward system exists in the shop, lobby or combat code
- Collab: Lowered the chance of 3-cost rewards on Stage 3/4: same: no Collab reward system
- Seraphine 3-star Ability Damage: 1240 AP → 1160 AP: Seraphine appears only through her unique traits in the frozen trait catalog combatdata/set19_traits_v2.json (trait names, members and thresholds; no unit stats); no Seraphine combat record (combatdata/set19_units*.json) exists
- Kayle: Bonus Ability Damage Per Sword: 42/63 AP → 45/68 AP: Kayle appears nowhere in combatdata, rulesets or code
- Yone % Strikes on Primary Target: 50% → 60%: Yone appears only in a trait's evidence text in the frozen trait catalog combatdata/set19_traits_v2.json (trait names, members and thresholds; no unit stats); no Yone combat record
- Yone Ability Damage Small Strikes: 40/60 AD/AP → 42/63 AD/AP: no Yone combat record
- Yone Primary Target Damage: 185/280 AD/AP → 200/300 AD/AP: no Yone combat record
- Sona KDA Mana Regen Per 3: 30 → 22: no Sona combat record; Sona is in the shop pool (rulesets/set19_patch19_1.json, 5-cost), whose odds and costs this line does not touch; the K/DA trait has no implemented combat effect
- Sona Total Mana: 220 → 240: no Sona combat record (shop pool only, unaffected)
- bug fixes (Thresh passive, Vayne attacks, Locke and Briar targeting, Locke spell damage, arena VFX): none of these units has a combat record (Briar is only a trait member in the catalog); targeting and VFX fixes cannot reach modelled fights
- Launch section: items changed in the launch section of the same page (e.g. the Ionic Spark item, Radiant Crownguard) are not modelled items; the Ionic Spark trait the v2 engine models is a different object

## Hand check: same target, same instant

Ahri has 100 AP, so a fox-fire's raw damage is the listed value; magic damage after Magic Resist is raw × 100 / (100 + MR). Karthus 2-star has 30 MR. The first cast launches 6 fox-fires in both versions.

| Ahri | Raw launch → Dec 2 | After MR launch → Dec 2 | Δ per fox-fire | Δ first cast (6) | Karthus HP after cast 1 | Trace |
|---|---|---|---:|---:|---|---|
| 1★ | 28 → 27 | 21.538 → 20.769 | 0.769 | 4.615 | 641.538 → 646.154 | matches (6 + 6 hits) |
| 2★ | 42 → 40 | 32.308 → 30.769 | 1.538 | 9.231 | 542.308 → 551.538 | matches (6 + 6 hits) |

Flow state (heart plus split fox-fires): the split fox-fires use the same parameter and change; the heart does not.

| Ahri | Board | Heart raw (both) | Split fox-fire raw launch → Dec 2 | Split fox-fires landed launch / Dec 2 | Note |
|---|---|---:|---|---|---|
| 2★ | blue_taric1_ahri2_front.json vs red_taric3.json | 350 | [42.0] → [40.0] | 14 / 6 | published board; under Dec 2 Taric 3★ dies after 6 of 14 (see the replay below) |
| 1★ | blue_taric1_ahri1_front.json vs red_taric3.json | 235 | [28.0] → [27.0] | 14 / 14 | foxfire_start=14 (start-state override: 1-star never reaches flow on a published board) |

## Control: no Ahri on the board

| Blue | Red | Crits | Trial | Winner | Events | Trace identical |
|---|---|---|---:|---|---:|---|
| blue_taric1_syndra2.json | red_neeko2.json | off | 0 | blue | 75 | yes |
| blue_taric1_syndra2.json | red_neeko2.json | on | 0 | blue | 65 | yes |
| blue_taric1_syndra2.json | red_neeko2.json | on | 7 | blue | 68 | yes |
| blue_taric1_syndra1.json | red_neeko2.json | off | 0 | blue | 88 | yes |
| blue_taric1_syndra1.json | red_neeko2.json | on | 0 | blue | 88 | yes |
| blue_taric1_syndra1.json | red_neeko2.json | on | 7 | blue | 88 | yes |
| blue_taric1_syndra2.json | red_karthus2.json | off | 0 | blue | 87 | yes |
| blue_taric1_syndra2.json | red_karthus2.json | on | 0 | blue | 74 | yes |
| blue_taric1_syndra2.json | red_karthus2.json | on | 7 | blue | 86 | yes |

## Deterministic before/after replays

**blue_taric1_ahri2.json vs red_karthus3.json**, seed 19, trial 0: the published README trace (crits on, original timing).

```
python -m tft_set19 fight boards/blue_taric1_ahri2.json boards/red_karthus3.json --seed 19 --trial 0
python -m tft_set19 fight boards/blue_taric1_ahri2.json boards/red_karthus3.json --seed 19 --trial 0 --balance 19.1-2026-12-02
```

| Version | Winner | Duration | Opponent HP at end | Ahri casts (t: fox-fires landed, opponent HP after) | Opponent casts |
|---|---|---:|---:|---|---|
| 19.1-launch | red | 15.50 s | 302.000 | 5 s: 6, 1300.462; 10.5 s: 8, 777.385; 15.5 s: 10, 302.0 | 6.5 s; 7 s; 15.5 s |
| 19.1-2026-12-02 | red | 15.50 s | 338.920 | 5 s: 6, 1309.692; 10.5 s: 8, 798.923; 15.5 s: 10, 338.923 | 6.5 s; 7 s; 15.5 s |

First divergent event (#36, 5 s): launch `{"t": 5.0, "kind": "ability", "actor": "blue:Ahri2*", "detail": "launch 6 fox-fires", "per_hit": 42.0}` vs December `{"t": 5.0, "kind": "ability", "actor": "blue:Ahri2*", "detail": "launch 6 fox-fires", "per_hit": 40.0}`.

**blue_taric1_ahri2_front.json vs red_taric3.json**, seed 19, trial 0: the roll-or-hold opponent, no crits, live timing (as the advisor decision runs it).

```
python -m tft_set19 fight boards/blue_taric1_ahri2_front.json boards/red_taric3.json --seed 19 --trial 0 --no-crit --timing-profile live
python -m tft_set19 fight boards/blue_taric1_ahri2_front.json boards/red_taric3.json --seed 19 --trial 0 --no-crit --timing-profile live --balance 19.1-2026-12-02
```

| Version | Winner | Duration | Opponent HP at end | Ahri casts (t: fox-fires landed, opponent HP after) | Opponent casts |
|---|---|---:|---:|---|---|
| 19.1-launch | blue | 31.50 s | 0.000 | 5 s: 6, 1852.286; 10.5 s: 8, 1584.429; 15.5 s: 10, 1220.143; 20.5 s: 12, 731.571; 25.5 s flow: 14, 433.0; 31.5 s flow: 2, 0.0 | 9.7308 s shield 500; 23.5769 s shield 500 |
| 19.1-2026-12-02 | blue | 25.50 s | 0.000 | 5 s: 6, 1860.857; 10.5 s: 8, 1332.286; 15.5 s: 10, 1014.429; 20.5 s: 12, 543.0; 25.5 s flow: 6, 0.0 | 10.5 s shield 500 |

First divergent event (#42, 5 s): launch `{"t": 5.0, "kind": "ability", "actor": "blue:Ahri2*", "detail": "launch 6 fox-fires", "per_hit": 42.0}` vs December `{"t": 5.0, "kind": "ability", "actor": "blue:Ahri2*", "detail": "launch 6 fox-fires", "per_hit": 40.0}`.

The Taric 3★ replay runs the other way from the damage change. With less fox-fire damage Taric gains less mana from damage taken (`mana_from_damage_taken`, a 14.23 value with status `historical_carry_forward`), so his 500 shields land at 10.5 s instead of 9.7308 s, 23.5769 s. The first now resolves at the same instant as Ahri's 10.5 s cast but after it (it no longer absorbs that cast), and the second never arrives: Ahri's first flow cast kills Taric at 25.5 s instead of 31.5 s. The direction of this effect depends on the carried-forward mana rule and the same-instant order, not only on the documented balance change.


## Ahri upgrade comparisons (seed 19, paired per trial)

| Matchup | Arm | Wins launch / Dec 2 | Winner flips | Trials changed | Opponent HP left | Ahri HP left | Upgrade reading launch / Dec 2 |
|---|---|---|---:|---:|---|---|---|
| ahri_upgrade_vs_neeko2.json | 1★ | 2,000 / 2,000 of 2,000 | 0 | 564 | 0.0 → 0.0 | 850.0 → 850.0 | no change in wins / no change in wins |
| ahri_upgrade_vs_neeko2.json | 2★ | 2,000 / 2,000 of 2,000 | 0 | 128 | 0.0 → 0.0 | 1530.0 → 1530.0 | no change in wins / no change in wins |
| ahri_upgrade_vs_karthus2.json | 1★ | 2,000 / 2,000 of 2,000 | 0 | 105 | 0.0 → 0.0 | 312.2 → 307.0 | no change in wins / no change in wins |
| ahri_upgrade_vs_karthus2.json | 2★ | 2,000 / 2,000 of 2,000 | 0 | 53 | 0.0 → 0.0 | 1523.8 → 1522.9 | no change in wins / no change in wins |
| ahri_upgrade_vs_karthus3.json | 1★ | 0 / 0 of 2,000 | 0 | 2,000 | 928.4 → 940.2 | 0.0 → 0.0 | no change in wins / no change in wins |
| ahri_upgrade_vs_karthus3.json | 2★ | 0 / 0 of 2,000 | 0 | 2,000 | 330.8 → 367.7 | 0.0 → 0.0 | no change in wins / no change in wins |

## Coaching decision: roll for the third Ahri or hold (live timing, paired)

### `decisions/ahri_third_copy_vs_taric3.json` vs Taric 3*, seed 19, 20,000 trials per plan

Recommendation flips: **0 of 19** lobbies. Fights (board, k) compared:

- DA_Taric19 1* @r1c4, DA_19_Ahri 1* @r1c3: 20,000 fights, wins 0 → 0 (win→loss 0, loss→win 0)
- DA_Taric19 1* @r1c4, DA_19_Ahri 2* @r1c3: 19,975 fights, wins 9,479 → 9,646 (win→loss 19, loss→win 186)

| Lobby | Launch | Dec 2 | Margin launch [95% CI] | Margin Dec 2 [95% CI] | State launch / Dec 2 | Flip |
|---|---|---|---|---|---|---|
| g10_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g10_held3 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g10_held6 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g12_held0 | R (wins most) | R (wins most) | +4.23 [+3.95, +4.51] | +4.28 [+4.00, +4.56] | separated / separated | no |
| g12_held3 | R (wins most) | R (wins most) | +2.75 [+2.52, +2.98] | +2.78 [+2.55, +3.01] | separated / separated | no |
| g12_held6 | R (wins most) | R (wins most) | +1.16 [+1.01, +1.31] | +1.18 [+1.03, +1.33] | separated / separated | no |
| g14_held0 | R (wins most) | R (wins most) | +8.22 [+7.84, +8.61] | +8.37 [+7.98, +8.75] | separated / separated | no |
| g14_held3 | R (wins most) | R (wins most) | +5.66 [+5.33, +5.98] | +5.71 [+5.39, +6.03] | separated / separated | no |
| g14_held6 | R (wins most) | R (wins most) | +2.34 [+2.13, +2.55] | +2.36 [+2.15, +2.57] | separated / separated | no |
| g20_held0 | R (wins most) | R (wins most) | +17.68 [+17.15, +18.20] | +17.97 [+17.44, +18.50] | separated / separated | no |
| g20_held3 | R (wins most) | R (wins most) | +12.11 [+11.66, +12.56] | +12.32 [+11.86, +12.78] | separated / separated | no |
| g20_held6 | R (wins most) | R (wins most) | +5.33 [+5.02, +5.64] | +5.45 [+5.13, +5.76] | separated / separated | no |
| g30_held0 | R (wins most) | R (wins most) | +29.21 [+28.58, +29.84] | +29.70 [+29.06, +30.33] | separated / separated | no |
| g30_held3 | R (wins most) | R (wins most) | +21.83 [+21.26, +22.40] | +22.16 [+21.58, +22.73] | separated / separated | no |
| g30_held6 | R (wins most) | R (wins most) | +10.39 [+9.97, +10.82] | +10.58 [+10.15, +11.01] | separated / separated | no |
| g50_held0 | R (wins most) | R (wins most) | +40.30 [+39.63, +40.98] | +41.01 [+40.32, +41.69] | separated / separated | no |
| g50_held3 | R (wins most) | R (wins most) | +33.34 [+32.68, +33.99] | +33.98 [+33.33, +34.64] | separated / separated | no |
| g50_held6 | R (wins most) | R (wins most) | +18.45 [+17.91, +18.98] | +18.75 [+18.20, +19.29] | separated / separated | no |
| g50_held8 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |

Per-plan win rate launch → Dec 2 (trials whose fight result changed):

- g10_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 0.00% → 0.00% (−0/+0 of 20,000)
- g10_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 0.00% → 0.00% (−0/+0 of 20,000)
- g10_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 0.00% → 0.00% (−0/+0 of 20,000)
- g12_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 4.23% → 4.28% (−0/+10 of 20,000)
- g12_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 2.75% → 2.78% (−0/+6 of 20,000)
- g12_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 1.16% → 1.18% (−0/+4 of 20,000)
- g14_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 8.22% → 8.37% (−2/+30 of 20,000)
- g14_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 5.66% → 5.71% (−1/+12 of 20,000)
- g14_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 2.34% → 2.36% (−2/+6 of 20,000)
- g20_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 17.68% → 17.97% (−7/+66 of 20,000)
- g20_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 12.11% → 12.32% (−7/+49 of 20,000)
- g20_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 5.33% → 5.45% (−3/+26 of 20,000)
- g30_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 29.21% → 29.70% (−10/+107 of 20,000)
- g30_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 21.83% → 22.16% (−9/+74 of 20,000)
- g30_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 10.39% → 10.58% (−2/+39 of 20,000)
- g50_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 40.30% → 41.01% (−17/+157 of 20,000)
- g50_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 33.34% → 33.98% (−11/+141 of 20,000)
- g50_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 18.45% → 18.75% (−7/+67 of 20,000)
- g50_held8: H 0.00% → 0.00% (−0/+0 of 20,000); R 0.00% → 0.00% (−0/+0 of 20,000)

`python -m tft_set19 advise decisions/ahri_third_copy_vs_taric3.json --trials 20000 --seed 19 --timing-profile live [--balance 19.1-2026-12-02]`

### `decisions/ahri_third_copy_vs_taric3.json` vs Taric 3*, seed 2026, 20,000 trials per plan

Recommendation flips: **0 of 19** lobbies. Fights (board, k) compared:

- DA_Taric19 1* @r1c4, DA_19_Ahri 1* @r1c3: 20,000 fights, wins 0 → 0 (win→loss 0, loss→win 0)
- DA_Taric19 1* @r1c4, DA_19_Ahri 2* @r1c3: 19,979 fights, wins 9,457 → 9,621 (win→loss 28, loss→win 192)

| Lobby | Launch | Dec 2 | Margin launch [95% CI] | Margin Dec 2 [95% CI] | State launch / Dec 2 | Flip |
|---|---|---|---|---|---|---|
| g10_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g10_held3 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g10_held6 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g12_held0 | R (wins most) | R (wins most) | +4.17 [+3.90, +4.45] | +4.25 [+3.97, +4.53] | separated / separated | no |
| g12_held3 | R (wins most) | R (wins most) | +2.78 [+2.55, +3.01] | +2.82 [+2.59, +3.05] | separated / separated | no |
| g12_held6 | R (wins most) | R (wins most) | +1.17 [+1.02, +1.31] | +1.17 [+1.02, +1.32] | separated / separated | no |
| g14_held0 | R (wins most) | R (wins most) | +8.13 [+7.75, +8.51] | +8.30 [+7.92, +8.68] | separated / separated | no |
| g14_held3 | R (wins most) | R (wins most) | +5.37 [+5.05, +5.68] | +5.45 [+5.14, +5.76] | separated / separated | no |
| g14_held6 | R (wins most) | R (wins most) | +2.40 [+2.19, +2.62] | +2.48 [+2.26, +2.69] | separated / separated | no |
| g20_held0 | R (wins most) | R (wins most) | +17.61 [+17.09, +18.14] | +17.89 [+17.36, +18.43] | separated / separated | no |
| g20_held3 | R (wins most) | R (wins most) | +11.92 [+11.48, +12.37] | +12.12 [+11.67, +12.57] | separated / separated | no |
| g20_held6 | R (wins most) | R (wins most) | +5.46 [+5.14, +5.77] | +5.58 [+5.26, +5.90] | separated / separated | no |
| g30_held0 | R (wins most) | R (wins most) | +28.67 [+28.04, +29.29] | +29.12 [+28.49, +29.75] | separated / separated | no |
| g30_held3 | R (wins most) | R (wins most) | +21.42 [+20.85, +21.99] | +21.79 [+21.22, +22.36] | separated / separated | no |
| g30_held6 | R (wins most) | R (wins most) | +10.29 [+9.86, +10.71] | +10.50 [+10.07, +10.92] | separated / separated | no |
| g50_held0 | R (wins most) | R (wins most) | +40.22 [+39.54, +40.89] | +40.88 [+40.20, +41.56] | separated / separated | no |
| g50_held3 | R (wins most) | R (wins most) | +32.98 [+32.33, +33.64] | +33.53 [+32.88, +34.18] | separated / separated | no |
| g50_held6 | R (wins most) | R (wins most) | +18.30 [+17.76, +18.83] | +18.65 [+18.11, +19.19] | separated / separated | no |
| g50_held8 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |

Per-plan win rate launch → Dec 2 (trials whose fight result changed):

- g10_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 0.00% → 0.00% (−0/+0 of 20,000)
- g10_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 0.00% → 0.00% (−0/+0 of 20,000)
- g10_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 0.00% → 0.00% (−0/+0 of 20,000)
- g12_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 4.17% → 4.25% (−3/+18 of 20,000)
- g12_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 2.78% → 2.82% (−2/+10 of 20,000)
- g12_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 1.17% → 1.17% (−1/+2 of 20,000)
- g14_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 8.13% → 8.30% (−4/+38 of 20,000)
- g14_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 5.37% → 5.45% (−8/+25 of 20,000)
- g14_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 2.40% → 2.48% (−1/+15 of 20,000)
- g20_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 17.61% → 17.89% (−12/+68 of 20,000)
- g20_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 11.92% → 12.12% (−8/+47 of 20,000)
- g20_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 5.46% → 5.58% (−1/+26 of 20,000)
- g30_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 28.67% → 29.12% (−21/+112 of 20,000)
- g30_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 21.42% → 21.79% (−12/+86 of 20,000)
- g30_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 10.29% → 10.50% (−3/+45 of 20,000)
- g50_held0: H 0.00% → 0.00% (−0/+0 of 20,000); R 40.22% → 40.88% (−26/+159 of 20,000)
- g50_held3: H 0.00% → 0.00% (−0/+0 of 20,000); R 32.98% → 33.53% (−19/+128 of 20,000)
- g50_held6: H 0.00% → 0.00% (−0/+0 of 20,000); R 18.30% → 18.65% (−13/+84 of 20,000)
- g50_held8: H 0.00% → 0.00% (−0/+0 of 20,000); R 0.00% → 0.00% (−0/+0 of 20,000)

`python -m tft_set19 advise decisions/ahri_third_copy_vs_taric3.json --trials 20000 --seed 2026 --timing-profile live [--balance 19.1-2026-12-02]`

### `decisions/ahri_third_copy_control_vs_neeko2.json` vs Neeko 2*, seed 19, 20,000 trials per plan

Recommendation flips: **0 of 6** lobbies. Fights (board, k) compared:

- DA_Taric19 1* @r1c4, DA_19_Ahri 1* @r1c3: 20,000 fights, wins 20,000 → 20,000 (win→loss 0, loss→win 0)
- DA_Taric19 1* @r1c4, DA_19_Ahri 2* @r1c3: 19,425 fights, wins 19,425 → 19,425 (win→loss 0, loss→win 0)

| Lobby | Launch | Dec 2 | Margin launch [95% CI] | Margin Dec 2 [95% CI] | State launch / Dec 2 | Flip |
|---|---|---|---|---|---|---|
| g10_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g12_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g14_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g20_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g30_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g50_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |

Per-plan win rate launch → Dec 2 (trials whose fight result changed):

- g10_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g12_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g14_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g20_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g30_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g50_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)

`python -m tft_set19 advise decisions/ahri_third_copy_control_vs_neeko2.json --trials 20000 --seed 19 --timing-profile live [--balance 19.1-2026-12-02]`

### `decisions/ahri_third_copy_control_vs_neeko2.json` vs Neeko 2*, seed 2026, 20,000 trials per plan

Recommendation flips: **0 of 6** lobbies. Fights (board, k) compared:

- DA_Taric19 1* @r1c4, DA_19_Ahri 1* @r1c3: 20,000 fights, wins 20,000 → 20,000 (win→loss 0, loss→win 0)
- DA_Taric19 1* @r1c4, DA_19_Ahri 2* @r1c3: 19,429 fights, wins 19,429 → 19,429 (win→loss 0, loss→win 0)

| Lobby | Launch | Dec 2 | Margin launch [95% CI] | Margin Dec 2 [95% CI] | State launch / Dec 2 | Flip |
|---|---|---|---|---|---|---|
| g10_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g12_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g14_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g20_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g30_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |
| g50_held0 | tie H=R on win; most gold H | tie H=R on win; most gold H | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | exact tie on win / exact tie on win | no |

Per-plan win rate launch → Dec 2 (trials whose fight result changed):

- g10_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g12_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g14_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g20_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g30_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)
- g50_held0: H 100.00% → 100.00% (−0/+0 of 20,000); R 100.00% → 100.00% (−0/+0 of 20,000)

`python -m tft_set19 advise decisions/ahri_third_copy_control_vs_neeko2.json --trials 20000 --seed 2026 --timing-profile live [--balance 19.1-2026-12-02]`

## Why the nerfed Ahri wins more against Taric 3★

Every trial k of boards/blue_taric1_ahri2_front.json (the decision's Ahri 2-star board) against Taric 3-star, seed 19, live timing, crits on (20,000 fights per version, all k, including those the shop never reaches):

| Paired outcome | Fights |
|---|---:|
| loss->win; red Taric shields one fewer under Dec 2 | 186 |
| unchanged loss | 10,319 |
| unchanged win | 9,476 |
| win->loss; red Taric shields equal under Dec 2 | 18 |
| win->loss; red Taric shields one more under Dec 2 | 1 |

186 of 186 losses that became wins had one fewer Taric shield under Dec 2: less fox-fire damage means less mana from damage taken, so a 500 shield comes too late. 18 of 19 wins that became losses had the same number of shields, so there the lower damage simply fell short. The net gain rests on `mana_from_damage_taken` (carried forward from 14.23, not confirmed for 19.1) as much as on the patch note.

## Reproduce

```
python -m tft_set19.balance_compare            # writes this directory
python -m pytest tests/test_balance.py -q
```

Total runtime 271 s (measured).
