# Tank mana from damage taken (experimental)

Evidence per component (full quotes and dates in `research/combat-19.1/tank_mana_evidence.json`). A search that finds no newer text is a carry-forward, not launch confirmation.

| Component | Engine value | Status | Latest source | Applies from |
|---|---|---|---|---|
| role eligibility (Tanks only) | applies_to_roles = [Tank]; Taric is Magic Tank -> Tank | documented, carried forward | Riot 15.1 | 2025-07-29 (15.1) |
| post-mitigation rate 3% | damage_mana_post = 0.03 | historical Riot, carried forward | Riot 14.23 | 2024-11-19 (14.23) |
| pre-mitigation rate 1% | damage_mana_pre = 0.01 | community only | wiki TFT:Mana (2026-08-21) | unknown (no Riot text found) |
| cap 42.5 per damage instance | damage_mana_cap = 42.5, applied per deal_damage call | community only | wiki TFT:Mana (2026-08-21) | unknown |
| shield-absorbed damage counts | gain uses post-mitigation damage before shields absorb it | historical Riot (direction only), carried forward | Riot 14.15 | 2024-07-30 (14.15) |
| overflow | mana above max carries over up to one cast, every source | community; Riot 14.15 partial | Riot 14.15 / wiki | 2024-07-30 (14.15) for non-damage sources |
| mana lock after cast (1 s) | mana_lock_after_cast = 1.0 from cast end | community | wiki TFT:Mana (2026-08-21) | unknown |
| mana lock while self-shielded | NOT implemented (gains continue while Taric's own shield is up) | historical Riot, carried forward; conflicts with the engine | Riot 14.15 | 2024-07-30 (14.15) |

## Hand example (Taric 3★ tank, Karthus source, Ahri as the non-tank control)

Gain = min(42.5, 1% × raw + 3% × post-mitigation); post = raw × 100 / 140 at 40 Armor or MR. Both engines (core `Fight`, full-board `FlexFight2`) give the same numbers.

| Step | Post | Absorbed | Hand gain | Core gain | Full-board gain | Mana | HP |
|---|---:|---:|---:|---:|---:|---:|---:|
| unshielded physical | 71.429 | 0.000 | 3.1429 | 3.1429 | 3.1429 | 33.1429 | 2196.571 |
| same hit into a 50 shield | 71.429 | 50.000 | 3.1429 | 3.1429 | 3.1429 | 36.2857 | 2175.143 |
| large magic hit (capped) | 1071.429 | 0.000 | 42.5000 | 42.5000 | 42.5000 | 78.7857 | 1103.714 |
| hit that overflows max mana | 428.571 | 0.000 | 18.8571 | 18.8571 | 18.8571 | 97.6429 | 675.143 |
| non-tank control: caster hit | 71.429 | 0.000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 778.571 |

Cast start keeps the overflow: 7.6429 mana (damage-overflow variant: 0.0000). A hit during the cast gains 0. Pre-zero: the capped hit gains 32.1429; no-cap: 47.1429.

Self-shield: after Taric's cast and the 1 s lock (1.75 s, 285.714 shield left), three 100 physical hits add 9.4286 mana in the engine and 0.0000 under `self_shield_lock`.

## Worked replay: seed 19, trial 572 (Ahri 2★ + Taric 1★ vs Taric 3★, live timing, crits on)

| Balance | Variant | Winner | Duration | Taric casts (t: attack + damage mana since previous) | Taric mana before Ahri's last cast |
|---|---|---|---:|---|---:|
| 19.1-launch | baseline | red | 30.7692 | 9.2308 s: 30 + 30.076; 23.75 s: 45 + 45.16 | 90.240 / 90 |
| 19.1-launch | self_shield_lock | blue | 25.5000 | 9.2308 s: 30 + 30.076 | 83.260 / 90 |
| 19.1-launch | damage_overflow_discarded | red | 30.7692 | 9.2308 s: 30 + 30.076; 23.75 s: 45 + 44.92 | 90.000 / 90 |
| 19.1-launch | pre_zero | blue | 25.5000 | 10.7692 s: 35 + 28.67 | 79.464 / 90 |
| 19.1-launch | no_cap | red | 30.7692 | 9.2308 s: 30 + 30.076; 23.75 s: 45 + 45.16 | 90.240 / 90 |
| 19.1-2026-12-02 | baseline | blue | 25.5000 | 10 s: 30 + 31.112 | 89.894 / 90 |
| 19.1-2026-12-02 | self_shield_lock | blue | 25.5000 | 10 s: 30 + 31.112 | 76.500 / 90 |
| 19.1-2026-12-02 | damage_overflow_discarded | blue | 25.5000 | 10 s: 30 + 29.998 | 88.780 / 90 |
| 19.1-2026-12-02 | pre_zero | blue | 25.5000 | 10.7692 s: 35 + 28.068 | 77.921 / 90 |
| 19.1-2026-12-02 | no_cap | blue | 25.5000 | 10 s: 30 + 31.112 | 89.894 / 90 |

```
python -m tft_set19 fight boards/blue_taric1_ahri2_front.json boards/red_taric3.json --seed 19 --trial 572 --timing-profile live
python -m tft_set19 fight boards/blue_taric1_ahri2_front.json boards/red_taric3.json --seed 19 --trial 572 --timing-profile live --balance 19.1-2026-12-02
```

## Every combat stream of the decision's boards (20,000 k per board, seed 19, live timing)

| Balance | Variant | Board | Wins (baseline → variant) | Win→loss | Loss→win | Fights changed | First Taric shield moved | Mean first shield (s) | Mean shields |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 19.1-launch | baseline | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 0 | 0 | 10.999 | 1.000 |
| 19.1-launch | baseline | ahri2 | 9,495 → 9,495 of 20,000 | 0 | 0 | 0 | 0 | 9.731 | 2.000 |
| 19.1-launch | self_shield_lock | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 0 | 0 | 10.999 | 1.000 |
| 19.1-launch | self_shield_lock | ahri2 | 9,495 → 20,000 of 20,000 | 0 | 10,505 | 19,998 | 0 | 9.731 | 1.000 |
| 19.1-launch | damage_overflow_discarded | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 0 | 0 | 10.999 | 1.000 |
| 19.1-launch | damage_overflow_discarded | ahri2 | 9,495 → 9,497 of 20,000 | 0 | 2 | 3 | 0 | 9.731 | 2.000 |
| 19.1-launch | pre_zero | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 20,000 | 20,000 | 12.251 | 1.000 |
| 19.1-launch | pre_zero | ahri2 | 9,495 → 20,000 of 20,000 | 0 | 10,505 | 20,000 | 20,000 | 11.086 | 1.000 |
| 19.1-launch | no_cap | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 0 | 0 | 10.999 | 1.000 |
| 19.1-launch | no_cap | ahri2 | 9,495 → 9,495 of 20,000 | 0 | 0 | 0 | 0 | 9.731 | 2.000 |
| 19.1-2026-12-02 | baseline | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 0 | 0 | 10.999 | 1.000 |
| 19.1-2026-12-02 | baseline | ahri2 | 9,662 → 9,662 of 20,000 | 0 | 0 | 0 | 0 | 9.749 | 1.983 |
| 19.1-2026-12-02 | self_shield_lock | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 0 | 0 | 10.999 | 1.000 |
| 19.1-2026-12-02 | self_shield_lock | ahri2 | 9,662 → 20,000 of 20,000 | 0 | 10,338 | 19,653 | 0 | 9.749 | 1.000 |
| 19.1-2026-12-02 | damage_overflow_discarded | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 0 | 0 | 10.999 | 1.000 |
| 19.1-2026-12-02 | damage_overflow_discarded | ahri2 | 9,662 → 9,752 of 20,000 | 0 | 90 | 150 | 0 | 9.749 | 1.975 |
| 19.1-2026-12-02 | pre_zero | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 20,000 | 20,000 | 12.410 | 1.000 |
| 19.1-2026-12-02 | pre_zero | ahri2 | 9,662 → 20,000 of 20,000 | 0 | 10,338 | 20,000 | 20,000 | 11.188 | 1.000 |
| 19.1-2026-12-02 | no_cap | ahri1 | 0 → 0 of 20,000 | 0 | 0 | 0 | 0 | 10.999 | 1.000 |
| 19.1-2026-12-02 | no_cap | ahri2 | 9,662 → 9,662 of 20,000 | 0 | 0 | 0 | 0 | 9.749 | 1.983 |

**What each variant moves** (decision boards, every k, both balance versions):

| Variant | Taric shields (first moved / mean count) | Fight winners changed | Coach actions changed |
|---|---|---|---|
| self_shield_lock | first shield moved in 0 of 80,000 fights; Ahri 2★ board mean shields (baseline/variant, launch then Dec 2) 2.000/1.000 → 1.983/1.000 | 20,843 of 80,000 | 0 of 38 lobby runs |
| damage_overflow_discarded | first shield moved in 0 of 80,000 fights; Ahri 2★ board mean shields (baseline/variant, launch then Dec 2) 2.000/2.000 → 1.983/1.975 | 92 of 80,000 | 0 of 38 lobby runs |
| pre_zero | first shield moved in 80,000 of 80,000 fights; Ahri 2★ board mean shields (baseline/variant, launch then Dec 2) 2.000/1.000 → 1.983/1.000 | 20,843 of 80,000 | 0 of 38 lobby runs |
| no_cap | first shield moved in 0 of 80,000 fights; Ahri 2★ board mean shields (baseline/variant, launch then Dec 2) 2.000/2.000 → 1.983/1.983 | 0 of 80,000 | not re-run (0 fights change) |

## Coach action: roll or hold for the third Ahri (19 lobbies, seed 19, 20,000 trials per plan)

Baselines are the published runs (launch: `examples/advise_ahri_third_copy_vs_taric3_live_seed19_20k.json`; December 2: `examples/balance_2026_12_02/results.json`), whose data and code path this checkpoint does not change. Seed 2026 and the full-board engine were not re-run: no seed-19 action changed, and the variants live in the core engine only.

| Balance | Variant | Decision fights re-run (Ahri 1★ / 2★) | Winner changed | Lobbies whose action changed | Largest change in R's win rate | Detail |
|---|---|---|---|---|---|---|
| 19.1-launch | self_shield_lock | 20,000 / 19,975 | 0 / 10,496 | 0 of 19 | g50_held0: 40.30% → 84.85% | R stays ahead wherever it led; ties stay ties |
| 19.1-launch | damage_overflow_discarded | 20,000 / 19,975 | 0 / 2 | 0 of 19 | g30_held0: 29.21% → 29.22% | R stays ahead wherever it led; ties stay ties |
| 19.1-launch | pre_zero | 20,000 / 19,975 | 0 / 10,496 | 0 of 19 | g50_held0: 40.30% → 84.85% | R stays ahead wherever it led; ties stay ties |
| 19.1-launch | no_cap | — | 0 | 0 of 19 | 0 | not re-run: 0 of the decision's fights change (both boards, every k), so every lobby's result equals the published baseline by construction |
| 19.1-2026-12-02 | self_shield_lock | 20,000 / 19,975 | 0 / 10,329 | 0 of 19 | g50_held0: 41.01% → 84.85% | R stays ahead wherever it led; ties stay ties |
| 19.1-2026-12-02 | damage_overflow_discarded | 20,000 / 19,975 | 0 / 90 | 0 of 19 | g50_held0: 41.01% → 41.38% | R stays ahead wherever it led; ties stay ties |
| 19.1-2026-12-02 | pre_zero | 20,000 / 19,975 | 0 / 10,329 | 0 of 19 | g50_held0: 41.01% → 84.85% | R stays ahead wherever it led; ties stay ties |
| 19.1-2026-12-02 | no_cap | — | 0 | 0 of 19 | 0 | not re-run: 0 of the decision's fights change (both boards, every k), so every lobby's result equals the published baseline by construction |

Per-lobby win rates for every re-run variant are in `results.json` (`coach[].rows`).

## Reproduce

```
python -m tft_set19.tank_mana          # writes examples/tank_mana
python -m pytest tests/test_tank_mana.py -q
```

Runtime 542 s (measured).
