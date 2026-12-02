# Headless episode: 4-5 planning to entry to 4-7

Starting commit: `cb0e5ba`. Code: `tft_set19/episode.py` (environment), `tft_set19/episode_cli.py` (CLI), and `tft_set19/observed.py` (the separate observed-economy check). Fixtures: `episodes/`. Settlement rules: `rulesets/episode_rules_19_1.json`.

## What one episode is

| | |
|---|---|
| Start | 4-5 planning. Level 8 with 10/68 XP, 30 gold, 40 HP, a 2-round loss streak and no items. Taric 1★ and Ahri 1★ are on the board, Ahri 1★ is on the bench, and 1 bench slot is free. The opening shop (Elise, Camille, Amumu, Braum, Garen) has no Ahri. |
| Rounds | 4-5 vs a scripted Taric 3★. 4-6 vs a scripted Karthus 2★. The control fixture replaces the 4-5 opponent with Neeko 2★. |
| Stop | Settlement of 4-6, which ends at entry to 4-7 with 4-7's shop drawn. If HP drops to 0 or below, the episode stops earlier. |
| Player | Sees `observation()` and picks one action from `legal_actions()`: `hold`, `refresh`, `buy` (slot), `buy_xp`, `lock` or `unlock`. `hold` ends planning. |
| Board | Derived from the holdings marked board, placed on the fixture's formation hexes. The upgrade combines onto the board. A bought copy that does not combine goes to the bench. |
| Shop | The existing engine `Session`, with auto-buy removed (`EpisodeShop`). Pool, reserved shop copies, opponents' copies, odds and bench placement all come from the engine. Combines need no bench slot, which is the existing ruleset assumption. |
| Combat | The existing `run_fight` with the `live` timing profile. Round r of episode k uses combat stream `(seed, trial 10k + r)`. Replay a fight with `fight --seed S --trial T --timing-profile live`. |
| Shop streams | Shop n of stage s comes from `sha256("tft-set19-episode\|seed\|episode\|s\|shop n")`. Two policies on the same (seed, episode) share every stream position they both reach. A save needs only counters, not generator state. |

The observation tracks:
- opening and closing gold, level and XP, HP and streak
- board, bench, free bench slots, item counts and the item bench
- the current shop and its lock state
- per champion: copies held by the player, by opponents and in the player's shop, plus the pool

Copies held by opponents and the pool are fixture knowledge (scouted lobby), and the observation marks them as such.

## Settlement

Each round's settlement record contains:
- result (win, draw or loss) and what it counted as
- HP before, change and after, with the damage parts
- streak before and after
- every gold entry, and level/XP before and after
- the shop transition: free refresh, or kept because it was locked
- the combat record (boards, winner, duration, seed and trial)
- every rule used, with its status, plus any fixture overrides
- the full state after settlement

Settling a round again returns the same record and changes nothing, including after a save and restore. Every round ledger balances: opening gold plus the entries equals closing gold.

**Every settlement value is an assumption.** None was verified for 19.1 here: the 19.1 notes do not restate them, and the reachable sources returned nothing. The values are:

| Rule | Value |
|---|---|
| Passive income | 5 |
| Interest | 1 per 10 gold, cap 5, computed after win gold and before base income |
| PvP win gold | 1 |
| Streak gold by length | 0, 0, 1, 1, 2, then 3 from 6 on |
| Draw | counts as a loss |
| Stage 4 damage | 7, plus 1, 2 or 3 per surviving enemy unit by star level |
| Auto XP | 2 |
| Shop lock | survives one round-start refresh; any paid refresh clears it |
| Elimination | at 0 HP or below, before any income |
| Items | not modelled in combat |

A fixture can override any of them with `episode.rule_overrides`; the record then labels that rule `fixture_override`.

## Hand-checked ledger (hold, seed 19, episode 0)

| Stage | Step | Gold | HP | Why |
|---|---|---|---|---|
| 4-5 | opening | 30 | 40 | fixture |
| 4-5 | loss to Taric 3★ | 30 | 30 | 7 stage damage + 3 for one surviving 3★ unit |
| 4-5 | interest | 33 | | floor(30 / 10) = 3 |
| 4-5 | passive income | 38 | | 5 |
| 4-5 | streak gold | 39 | | loss streak 2 → 3 pays 1 |
| 4-5 | auto XP, free shop | 39 | | XP 10 → 12; new shop, no purchase |
| 4-6 | win vs Karthus 2★ | 40 | 30 | win gold 1 |
| 4-6 | interest | 44 | | floor(40 / 10) = 4 |
| 4-6 | passive income | 49 | | 5 |
| 4-6 | streak gold | 49 | | streak becomes win 1, pays 0 |
| 4-7 | entry | 49 | 30 | XP 14/68; 4-7 shop drawn |

`tests/test_episode.py::test_hand_checked_ledger_hold_episode_0` asserts every line. A second hand check covers roll, episode 1:
- 30 − 3 × 2 (refreshes) − 4 (Ahri) = 20
- the win over Taric 3★ adds 1, making 21
- interest 2 and base income 5 bring it to 28
- 4-6: 28 + 1 + 2 + 5 = 36, with HP still 40

## Paired hold vs roll (seed 19, 2,000 episodes per policy)

Both policies buy the third Ahri whenever a shop offers it. **Roll** also refreshes at 4-5 while gold minus 2 is at least the 10-gold reserve.

| Fixture / variant | Ahri 2★ fielded at 4-5 (roll) | Win 4-5: hold → roll | HP at 4-7: hold → roll | Gold at 4-7: hold → roll [paired 95% CI of the difference] |
|---|---|---|---|---|
| Taric 3★, uncontested | 61.60% | 0% → 28.25% | 30.00 → 32.83 | 48.53 → 28.58 (−19.95 [−20.24, −19.65]) |
| Taric 3★, 3 Ahri held by opponents | 46.30% | 0% → 20.65% | 30.00 → 32.06 | 48.70 → 27.23 (−21.47 [−21.74, −21.20]) |
| Control: Neeko 2★ | 61.60% | 100% → 100% | 40 → 40 | 48.53 → 28.58 (−19.95) |

Every policy wins at 4-6 (Karthus 2★) and nobody is eliminated. In the control, rolling costs about 20 gold and changes no result.

Full table: `examples/episodes/compare_hold_vs_roll_seed19_2000.md` (runtime about 32 s for all three).

Single paired examples (episode 1, where rolling hits after three refreshes and wins the 4-5 fight that holding loses) are in `examples/episodes/*_ep1_{hold,roll}.{txt,json}`.

## Commands

```bash
python -m tft_set19 episode episodes/ahri_pair_vs_taric3_4-5_to_4-6.json --policy roll --episode 1 --json run.json
python -m tft_set19 episode episodes/ahri_pair_vs_taric3_4-5_to_4-6.json --policy roll --episode 1 --stop-after 2 --save save.json
python -m tft_set19 episode --restore save.json --policy roll --json restored.json      # equals run.json
python -m tft_set19 episode episodes/ahri_pair_vs_taric3_4-5_to_4-6.json --episode 1 --actions run.json   # replay
python -m tft_set19 episode-compare episodes/ahri_pair_vs_taric3_4-5_to_4-6.json episodes/ahri_pair_vs_taric3_4-5_to_4-6.json:ahri_contested episodes/ahri_pair_control_vs_neeko2_4-5_to_4-6.json --episodes 2000 --seed 19
```

Further variants: `ahri_contested_6` (6 Ahri held) and `ahri_sold_out` (8 held, empty bag).

## Observed economy check (separate from the episode)

`python -m tft_set19 economy-observed RECORD.json` compares a recorded transition with the same settlement rules. The record format is described in `tft_set19/observed.py`.

- Each field carries a status, and only fields marked `observed` at the recorded boundary are compared.
- HUD gold totals and individual income components are separate facts. A HUD difference is never split into components, and components are never summed into an unobserved HUD value.
- The HUD change is compared with the model only when `other_income` (augments, or actions outside the fixture) is observed.
- Interest is predicted only when post-combat gold is known and other income is observed to be zero.

`tests/fixtures/observed_economy_format_test.json` is an invented format test, not footage. Codex's observational record replaces it for the real check.
