# Roll for the third Ahri or hold gold, when the upgrade can change the next fight

Starting commit: `59559a4`. Timing profile: `live` (an ordinary Karthus Requiem lands 0.90 s after the mana spend).
This matchup has no Karthus, so `original` gives the same fights trial for trial (a test checks this).

## 1. A matchup where the upgrade changes the fight

**Search.** `research/combat-19.1/find_upgrade_matchup.py` tries every supported single-unit opponent:
- Karthus 1-3★, Neeko 1-2★, Syndra 1-3★, Taric 1-3★ and Ahri 1-2★
- on either of red's two front rows
- against Taric 1★ + Ahri on any blue hexes that keep Taric in melee range

A geometry is dropped when the engine refuses it: movement needed, an unresolved target tie, an active trait, or Syndra's bounce. The saved output is `find_upgrade_matchup_seed19_20.txt` (20 trials per board).

| Opponent | Ahri 1★ wins / Ahri 2★ wins (of 20) | Legal geometries |
|---|---|---|
| Karthus 1★, Karthus 2★, Neeko 1★, Neeko 2★, Taric 1★, Taric 2★, Ahri 1★ | 20 / 20 | all |
| Karthus 3★ | 0 / 0 | 251 |
| **Taric 3★** | **0 / 9-13** | 12, all with both blue units in the front row |
| Ahri 2★ | 4-8 / 20 | 251 |

Two-unit opponents were also tried with the shipped blue hexes. Only four boards ran, all including a red Taric 1★, and blue won every fight against each. The other pairs need movement, or leave a target tie that the role rule cannot break.

**Chosen opponent: Taric 3★.** Red Ahri 2★ also flips the fight, but it holds 3 Ahri copies by construction. That rules out an uncontested baseline, so it was not used.

The blue boards are `boards/blue_taric1_ahri{1,2}_front.json`:
- Taric keeps the shipped hex (row 1, col 4) and Ahri moves to row 1, col 3.
- Red is `boards/red_taric3.json`: a lone Taric 3★ at row 1, col 4, with no active trait.
- Both blue units touch it, so it never has to move. The Tank tie-break makes blue Taric its first target.
- The only change between the two blue boards is Ahri's star level.

`python -m tft_set19 upgrade matchups/ahri_front_upgrade_vs_taric3.json --trials 20000 --seed 19 --timing-profile live`
(saved as `examples/upgrade_ahri_front_vs_taric3_live_seed19_20k.txt`):

| Board | P(blue wins) [95% CI] | Mean fight length |
|---|---|---|
| Taric 1★ + Ahri 1★ | 0.0% [0.0, 0.0] | 22.37 s |
| Taric 1★ + Ahri 2★ | 47.5% [46.8, 48.2] | 30.95 s |

Paired by trial, the upgrade flips 9,495 of 20,000 fights to a win and never flips one to a loss.

**This margin is fragile. It rests on crits and on undocumented rules:**

| Change (one at a time) | Ahri 1★ win | Ahri 2★ win |
|---|---|---|
| none (baseline) | 0.0% | 47.5% |
| no crits (deterministic) | 0.0% | 100.0% |
| crit damage 130% | 0.0% | 84.1% |
| Ahri attack speed 0.85 (conflicting source) | 0.0% | 89.9% |
| cast time 1 s | 0.0% | 59.3% |
| first attack immediate | 0.0% | 100.0% |
| cast time 0 s | 0.9% | 100.0% |

Ahri 1★ never wins in any variant. Ahri 2★ wins every deterministic fight, but in about half the crit draws red Taric's crits land first.

## 2. The decision

- **Scenario:** `scenarios/ahri_third_copy_roll_vs_hold.json`.
- **Decisions:** `decisions/ahri_third_copy_vs_taric3.json` and the control `decisions/ahri_third_copy_control_vs_neeko2.json`.

**Player state:**
- Level 8, holding Taric 1★ (board) and two Ahri 1★ (one on the board, one on the bench), with 1 free bench slot.
- The opening shop has no Ahri: Elise, Camille, Amumu, Braum and Garen. Nothing in it is bought, so those copies stay reserved until the first refresh.
- The deadline is the end of this planning phase, and the fight follows immediately. No income or free shop comes in between.

**Plans:**
- **H, hold:** no refresh and no purchase, so Ahri stays 1★.
- **R, roll down to a reserve of 10:** refresh for 2 gold while gold is above 10. Buy the third Ahri for 4 gold as soon as it appears, even if that drops gold below 10, then stop. The third copy combines, so it needs no bench slot.

**Pool and opponent:**
- The opponent's Taric 3★ is 9 copies in `opponents_held`, from the 1-cost bag of 30. They share no tier with Ahri.
- Ahri is a 4-cost with a bag of 10. The player holds 2, and each lobby variant adds the copies held by opponents.

**Scoring:** the current rule, unchanged. Next-fight win probability decides. Plans whose paired 95% interval against the leader includes zero are tied, and the tie goes to the plan with the most gold.

**Command:**

```bash
python -m tft_set19 advise decisions/ahri_third_copy_vs_taric3.json --trials 20000 --seed 19 --timing-profile live --confirm-seed 2026 --show-trial 40 --markdown examples/advise_ahri_third_copy_vs_taric3_live_seed19_20k.md --json examples/advise_ahri_third_copy_vs_taric3_live_seed19_20k.json
python -m tft_set19 advise decisions/ahri_third_copy_control_vs_neeko2.json --trials 20000 --seed 19 --timing-profile live --confirm-seed 2026 --markdown examples/advise_ahri_third_copy_control_vs_neeko2_live_seed19_20k.md --json examples/advise_ahri_third_copy_control_vs_neeko2_live_seed19_20k.json
```

Measured runtimes were 55.9 s and 30.9 s. Each case uses 20,000 trials per plan, paired: the same shop stream position and the same combat stream k for both plans.

## 3. Results (seed 19, 20,000 paired trials per case)

H never upgrades, so its win chance is 0.00% in every Taric 3★ row and its gold left is always the starting gold. The **win gain** is R minus H, in win points, with its paired 95% interval.

| Start gold | Ahri held by opponents | Upgrade P (R) | Win H | Win R | Gold left H | Gold left R | Win gain R−H [95% CI] | Recommended |
|---|---|---|---|---|---|---|---|---|
| 10 | 0 / 3 / 6 | 0% | 0% | 0% | 10 | 10 | 0 (identical in every trial) | **Hold** (tie; gold) |
| 12 | 0 | 9.14% | 0% | 4.23% | 12 | 9.63 | +4.23 [+3.95, +4.51] | Roll |
| 12 | 3 | 5.83% | 0% | 2.75% | 12 | 9.77 | +2.75 [+2.52, +2.98] | Roll |
| 12 | 6 | 2.48% | 0% | 1.16% | 12 | 9.90 | +1.16 [+1.01, +1.31] | Roll (close) |
| 14 | 0 | 17.39% | 0% | 8.22% | 14 | 9.48 | +8.22 [+7.84, +8.61] | Roll |
| 14 | 3 | 11.46% | 0% | 5.66% | 14 | 9.66 | +5.66 [+5.33, +5.98] | Roll |
| 14 | 6 | 4.83% | 0% | 2.34% | 14 | 9.85 | +2.34 [+2.13, +2.55] | Roll |
| 20 | 0 | 37.45% | 0% | 17.68% | 20 | 10.17 | +17.68 [+17.15, +18.20] | Roll |
| 20 | 3 | 25.93% | 0% | 12.11% | 20 | 10.08 | +12.11 [+11.66, +12.56] | Roll |
| 20 | 6 | 11.33% | 0% | 5.33% | 20 | 10.02 | +5.33 [+5.02, +5.64] | Roll |
| 30 | 0 | 61.19% | 0% | 29.21% | 30 | 13.99 | +29.21 [+28.58, +29.84] | Roll |
| 30 | 3 | 45.21% | 0% | 21.83% | 30 | 12.75 | +21.83 [+21.26, +22.40] | Roll |
| 30 | 6 | 21.54% | 0% | 10.39% | 30 | 11.17 | +10.39 [+9.97, +10.82] | Roll |
| 50 | 0 | 84.85% | 0% | 40.30% | 50 | 27.80 | +40.30 [+39.63, +40.98] | Roll |
| 50 | 3 | 69.99% | 0% | 33.34% | 50 | 23.22 | +33.34 [+32.68, +33.99] | Roll |
| 50 | 6 | 38.92% | 0% | 18.45% | 50 | 16.43 | +18.45 [+17.91, +18.98] | Roll |
| 50 | 8 (bag empty) | 0% | 0% | 0% | 50 | 10 | 0 (identical in every trial) | **Hold** (tie; gold) |
| Control vs Neeko 2★: 10, 12, 14, 20, 30, 50 | 0 | 0 to 84.85% | 100% | 100% | start gold | ≤ start | 0 (identical in every trial) | **Hold** (tie; gold) |

The full per-lobby table, with upgrade probability for both plans, is in `examples/advise_ahri_third_copy_vs_taric3_live_seed19_20k.md`.

**Close case, confirmed at seed 2026 with 20,000 trials:** 12 gold with 6 Ahri held gives R +1.17 points [+1.02, +1.31], upgrade 2.40%, gold left 9.90 vs 12. Rolling is still recommended. A row counts as close when the lower bound of the leader's paired gain is under 2 win points, or when the plans tie without matching in every trial.

### Replayable trial: rolling hits and changes the winner

Lobby `g12_held0`, seed 19, trial 40:
- **H** fights with Ahri 1★ and loses (23.31 s).
- **R** refreshes once (12 → 10 gold), sees Ahri and buys it (10 → 6 gold). It fights with Ahri 2★ and wins in 31.50 s, with Ahri on 130 HP.

```bash
python -m tft_set19 advise decisions/ahri_third_copy_vs_taric3.json --trials 41 --seed 19 --timing-profile live --variant g12_held0 --show-trial 40
python -m tft_set19 fight boards/blue_taric1_ahri1_front.json boards/red_taric3.json --seed 19 --trial 40 --timing-profile live --trace
python -m tft_set19 fight boards/blue_taric1_ahri2_front.json boards/red_taric3.json --seed 19 --trial 40 --timing-profile live --trace
```

The fight traces are saved as `examples/fight_ahri{1,2}_front_vs_taric3_seed19_trial40_live.txt`.

## 4. What the scoring rule does here

- **Rolling** wins every case where at least one refresh is affordable above the reserve and at least one Ahri copy is left in the bag.
- **Holding** wins only when the two plans are identical on win in every trial:
  - gold is already at the reserve, so R cannot refresh
  - the bag is empty, so R spends 40 gold on 20 refreshes for nothing
  - the control, where the 1★ board already wins

The rule ignores what saved gold is worth. At 12 gold with 6 Ahri held, it recommends spending 2.10 gold for a gain of +1.16 win points [+1.01, +1.31]. The gain is real and confirmed at a second seed, but small. At 50 gold uncontested, it spends 22.2 gold for +40.3 points.

Under this rule, any gain that clears zero outranks any amount of gold. Rolling 2 gold for a 1-point gain and rolling 22 gold for a 40-point gain get the same verdict. Telling those apart needs a value for saved gold across future rounds, such as interest, levelling and later roll-downs. That is the natural next feature.
