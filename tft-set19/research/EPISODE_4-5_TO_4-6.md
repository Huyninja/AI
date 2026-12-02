# Headless episode: 4-5 planning to entry to 4-7

Starting commit: `cb0e5ba`; first built in `7ec13c0`, then checked against Codex's launch observations
(`handoffs/CLAUDE_TWO_ROUND_HANDOFF.md`, `research/rounds-19.1/`).

Code:
- `tft_set19/episode.py`: the environment
- `tft_set19/episode_cli.py`: the CLI
- `tft_set19/launch_rounds.py`: replays the launch observations
- `tft_set19/observed.py`: the generic observed-economy comparison

Fixtures are in `episodes/` and the settlement rules are in `rulesets/episode_rules_19_1.json`.

## What one episode is

| | |
|---|---|
| Start | 4-5 planning. Level 8 with 10/68 XP, 30 gold, 40 HP, a 2-round loss streak and no items. Taric 1★ and Ahri 1★ are on the board, Ahri 1★ is on the bench, and 1 bench slot is free. The opening shop (Elise, Camille, Amumu, Braum, Garen) has no Ahri. |
| Rounds | 4-5 vs a scripted Taric 3★. 4-6 vs a scripted Karthus 2★. The control fixture replaces the 4-5 opponent with Neeko 2★. |
| Stop | Settlement of 4-6, which ends at entry to 4-7 with 4-7's shop drawn. If HP drops to 0 or below, the episode stops earlier. |
| Player | Sees `observation()` and picks one action from `legal_actions()`: `hold`, `refresh`, `buy` (slot), `buy_xp`, `lock` or `unlock`. `hold` ends planning and settles the combat. The episode then stops at the round-boundary checkpoint, where the only legal action is `continue`. |
| Board | Derived from the holdings marked board, placed on the fixture's formation hexes. The upgrade combines onto the board. A bought copy that does not combine goes to the bench. |
| Shop | The existing engine `Session`, with auto-buy removed (`EpisodeShop`). Pool, reserved shop copies, opponents' copies, odds and bench placement all come from the engine. Combines need no bench slot, which is the existing ruleset assumption. |
| Combat | The existing `run_fight` with the `live` timing profile. Round r of episode k uses combat stream `(seed, trial 10k + r)`. Replay a fight with `fight --seed S --trial T --timing-profile live`. |
| Shop streams | Shop n of stage s comes from `sha256("tft-set19-episode\|seed\|episode\|s\|shop n")`. Two policies on the same (seed, episode) share every stream position they both reach. A save needs only counters, not generator state. |

### Player input for coaches and opponent policies

`Episode.observation()` and the return value of `Episode.step(action)` are detached, JSON-compatible player views.

| Fields | Meaning |
|---|---|
| `stage`, `phase`, `gold`, `level`, `xp`, `xp_to_next`, `hp`, `streak` | Current stage, decision window and player resources. |
| `board`, `bench`, `fielded_board`, `owned_copies`, `bench_free`, `item_bench` | Own units, their item counts, structured field placements and free space. Owned copies count the underlying one-star copies per champion. An absent ID means zero. |
| `shop`, `shop_locked`, `shop_slots`, `refresh_cost`, `xp_purchase_cost`, `xp_purchase_amount` | Own offers, their prices, whether each fits, and the costs of shop actions. Slots use zero-based indices. |
| `legal_actions` | Action dictionaries valid at this decision. Return a listed buy action with its champion label to detect a stale offer. The combat checkpoint offers only `continue`. Terminal and eliminated episodes have an empty list. |

Pass an observation-only callable to `run_policy(ep, choose_action)`. This example ends each planning phase immediately and continues through the two checkpoints.

```python
from tft_set19.episode import Episode, load_episode, run_policy

def save_gold(obs):
    action_type = "hold" if obs["phase"] == "planning" else "continue"
    return next(a for a in obs["legal_actions"] if a["type"] == action_type)

ep = Episode(load_episode("episodes/ahri_pair_vs_taric3_4-5_to_4-6.json"), seed=19)
run_policy(ep, save_gold)
```

The driver can use `ep.snapshot()["copies"]` for true pool counts and opponent holdings, and `ep.spec.rounds` for scripted opponent boards. These are diagnostic inputs. Scouting observations would need an explicit player-visible action and are outside this two-round slice.

## Settlement

Settlement has two parts, split where the launch footage shows the round boundary.

1. **`settle_combat`**, at the end of combat, covers the result, HP damage, PvP win gold, the streak update and elimination. The episode is then at the `combat_settled` checkpoint. That is the HUD state on the *before* side of an observed boundary: damage taken and the new streak already showing.
2. **`start_next_round`**, triggered by `continue`, covers interest, base income, streak gold, auto XP and the new shop (a free refresh, or the locked shop kept once). It never touches HP or streak.

Both parts are idempotent. A save taken at the checkpoint restores and continues without applying the fight again.

`settle_combat(outcome=...)` can feed a known result instead of simulating the fight. With `hp_loss`, it applies that loss. With `already_applied`, it marks an observed checkpoint whose HUD already includes the fight, so nothing is applied a second time.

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
| Streak gold by length | 0, 1, 1, 1, 2, then 3 from 6 on |
| Draw | counts as a loss |
| Stage 4 damage | 7, plus 1, 2 or 3 per surviving enemy unit by star level |
| Auto XP | 2 |
| Shop lock | survives one round-start refresh; any paid refresh clears it |
| Elimination | at 0 HP or below, before any income |
| Items | not modelled in combat |

A fixture can override any of them with `episode.rule_overrides`; the record then labels that rule `fixture_override`.

Streak gold at length 2 was changed from 0 to 1 after checking the launch boundaries (see below). The other lengths are unchanged, and 4+ remain unchecked.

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
- 4-6: 28 + 1 + 2 + 5 + 1 (win streak 2) = 37, with HP still 40

## Paired hold vs roll (seed 19, 2,000 episodes per policy)

Both policies buy the third Ahri whenever a shop offers it. **Roll** also refreshes at 4-5 while gold minus 2 is at least the 10-gold reserve.

| Fixture / variant | Ahri 2★ fielded at 4-5 (roll) | Win 4-5: hold → roll | HP at 4-7: hold → roll | Gold at 4-7: hold → roll [paired 95% CI of the difference] |
|---|---|---|---|---|
| Taric 3★, uncontested | 61.60% | 0% → 28.25% | 30.00 → 32.83 | 48.53 → 28.87 (−19.66 [−19.97, −19.36]) |
| Taric 3★, 3 Ahri held by opponents | 46.30% | 0% → 20.65% | 30.00 → 32.06 | 48.70 → 27.43 (−21.26 [−21.54, −20.99]) |
| Control: Neeko 2★ | 61.60% | 100% → 100% | 40 → 40 | 49.53 → 29.58 (−19.95 [−20.24, −19.65]) |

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
python -m tft_set19 rounds-observed     # launch observations: buy XP, refresh, HP paths, boundaries
```

Further variants: `ahri_contested_6` (6 Ahri held) and `ahri_sold_out` (8 held, empty bag).

## Launch observations (Codex, `research/rounds-19.1/`)

Command: `python -m tft_set19 rounds-observed`. Saved output: `examples/rounds_observed_launch_19_1.md`.

These are two live launch matches, not the Ahri fixture. Each check rebuilds only the observed HUD state on the episode fixture and drives the episode's own methods. Results and HP losses are fed in, so no combat prediction is involved.

**Result: 82 of 82 direct checks match.**

| Check | What is asserted |
|---|---|
| Buy XP (match B, 4-6) | Two purchases at the observed state: 58 gold and 40/68 XP, offers Swain, empty, Xayah, Lux, Syndra. Each costs 4 gold and gives 4 XP. Level stays 8, and all five shop positions, including the empty one, persist. |
| Paid refresh (match A, 4-6) | From 7 gold at level 9 with slot 3 empty (the simulator supplies the other offers): a refresh costs 2 and fills all five slots with new offers; with no action the shop persists at 5 gold; a second refresh leaves 3 gold. Level 9 and 2 XP stay fixed. Buy XP is illegal at 3 gold, as the greyed button shows. Copy accounting stays exact. |
| HP paths | Fed results and losses reproduce A (66 → 66 → 66) and B (88 → 79 → 71). Each fight's streak (A: win 2 then 3; B: loss 1 then 2) appears at the checkpoint. A second settle call, and a save and restore at the checkpoint followed by `continue`, change neither HP nor streak. |
| Boundaries (4) | Starting from each observed *before* checkpoint: the round label advances, auto XP adds +2, level is unchanged, HP and streak are unchanged, and the shop changes. |

**Gold is checked as a net visible total only.** The record's `income_breakdown` is null. The model's split (interest + 5 base + streak gold) is a labelled assumption that the footage cannot see.

| Boundary | Observed net | Model, previous streak table | Model, current table |
|---|---|---|---|
| A 4-5 → 4-6 (11 gold, win 2) | +7 | +6 (1 + 5 + 0) | +7 (1 + 5 + 1) |
| A 4-6 → 4-7 (8 gold, win 3) | +6 | +6 | +6 (0 + 5 + 1) |
| B 4-5 → 4-6 (77 gold, loss 1) | +10 | +10 | +10 (5 + 5 + 0) |
| B 4-6 → 4-7 (51 gold, loss 2) | +11 | +10 | +11 (5 + 5 + 1) |

The previous guess (length 2 pays 0) missed both length-2 boundaries by exactly 1 gold. Paying 1 at length 2 matches all four, so the default changed.

Treat that change with care:
- It is an **in-sample fit on the development games**. The handoff reserves other complete games for held-out validation.
- Other splits are not excluded, such as win gold paid at the round start.
- Match A's gold rises again shortly after its *after* samples, so a later sample would give a different total.

The HUD odds bars in `paid-actions.png` match the ruleset: 15/20/32/30/3 at level 8 and 10/17/25/33/15 at level 9 (my reading of the image, also tested).

These observations do not calibrate who wins a round or how much damage a loss deals.

## Observed economy check (separate from the episode)

`python -m tft_set19 economy-observed RECORD.json` compares a recorded transition with the same settlement rules. The record format is described in `tft_set19/observed.py`.

- Each field carries a status, and only fields marked `observed` at the recorded boundary are compared.
- HUD gold totals and individual income components are separate facts. A HUD difference is never split into components, and components are never summed into an unobserved HUD value.
- The HUD change is compared with the model only when `other_income` (augments, or actions outside the fixture) is observed.
- Interest is predicted only when post-combat gold is known and other income is observed to be zero.

`tests/fixtures/observed_economy_format_test.json` is an invented format test, not footage. Codex's observational record replaces it for the real check.
