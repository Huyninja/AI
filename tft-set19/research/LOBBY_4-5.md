# Eight-seat lobby from 4-5

This branch includes `codex/coach-observation` (`a90b4a0`), merged at `e31adba`. The lobby's seat observation now follows that player-view contract.

The lobby has one coach seat (seat 0) and seven scripted seats running `tft_set19/opponent_policies.py`. All eight seats share one champion pool. It plays 4-5 and 4-6 and stops at entry to 4-7.

Code is in `tft_set19/lobby.py` and `tft_set19/lobby_cli.py`; the fixture is `lobbies/ahri_lobby_4-5.json`; tests are in `tests/test_lobby.py`. The lobby does not modify `episode.py`: it only imports `load_rules_doc` (the settlement rules file).

## Shared pool and invariants

Each seat has its own shop-engine `Session`, holding its holdings, gold, level, XP, shop and lock. All sessions point at the same `pool` list and the same tier-stock list. Buying, selling, refreshing, locking and combining all use the engine's own code. Seats never buy automatically.

Copy accounting, checked after every action in the tests and recorded after every settlement:

```
shared pool + every seat's shop + every live seat's holdings == bag size   (every champion)
```

At the start, each seat's scenario is validated with the other seats' copies counted as `opponents_held`.

**Planning is interleaved.** Seats act one action at a time, in seat order rotated by the round index, and a seat leaves the rotation when it holds. A contested copy goes to whichever seat reaches it first in that order. Real TFT planning is simultaneous, so this ordering is an assumption.

**Observations.** `observation(seat)` works only for the acting seat. It returns a detached player view with exactly the keys of `Episode.observation()` from `a90b4a0`:
- the seat's own state
- `owned_copies`, `refresh_cost`, `xp_purchase_cost` and `xp_purchase_amount`
- `shop_slots`, `fielded_board` (the roster lineup as placements) and `legal_actions`

There is no pool and nothing about other seats. A test checks that the key set equals the episode's. Actions are matched the way the episode matches them: the identifying keys pick the legal entry, and any extra key, such as `champion` on a buy, must agree with it. Legal actions are:
- `hold`, `refresh`
- `buy` for a slot
- `sell`, which names a location and index in the observation's own board or bench list
- `buy_xp`, `lock`, `unlock`

## Combat: the restricted roster

| Unit | Role | Hex (own row 1) |
|---|---|---|
| Taric | frontline | col 4 |
| Ahri, then Karthus, then Neeko (by star level, then this order) | carry | col 3 |

These units are excluded from combat (`EXCLUDED_FROM_COMBAT`):
- **Syndra:** her bounce target ("behind") is undefined.
- **Every other Set 19 champion:** no sourced combat record.
- **A K/DA 3★ (Ahri or Neeko):** a lone one would activate K/DA.

Each seat fields its best Taric and its best carry, chosen from all its holdings. Other units are held but do not fight. Every one of the 31 × 31 lineup pairs resolves under the engine without movement, target ties or active traits (a test checks this). A seat with no roster unit loses to any lineup, and two empty boards draw.

**Pairings** are a seeded shuffle per round that avoids last round's opponent when it can. With an odd number of live seats, one seat fights a **ghost**: a copy of another live seat's lineup.
- The ghost reserves no copies.
- The pool, shops and holdings are identical before and after the ghost fight; the code asserts this and a test checks it.
- The result applies only to the real seat. The ghost's owner is settled once, by its own fight.

**After the fights:**
- **Damage and streaks:** HP damage (stage damage plus surviving enemy units), win gold and streaks follow the episode's settlement rules.
- **Elimination:** a seat at 0 HP or below is eliminated, and every copy it holds plus every offer in its shop returns to the pool. When several go out in one round, the lower HP places last.
- **Next round:** survivors get interest, base income, streak gold and auto XP. Then new shops are drawn in turn order, because the pool is shared, and a locked shop is kept once.

## Sample replay (seed 19, coach seat played by the `seat6_ahri_contest` policy)

Saved in `examples/lobby/`:

| File | Contents |
|---|---|
| `ahri_lobby_seed19.txt` | readable log |
| `ahri_lobby_seed19.json` | full result and action log |
| `ahri_lobby_seed19_coach_actions.json` | the coach's actions only |
| `ahri_lobby_seed19_save_after_50.json` | a save taken mid-planning |

- **4-5:** pairings 4–5, 3–2, 7–6 and 1–0. Seat 0's Taric 1★ and Ahri 1★ lose to seat 1's Taric 3★ (40 → 30 HP). Seat 7 (6 HP) loses to seat 6 and is eliminated in 8th place; its Karthus, Neeko and five shop offers return to the pool.
- **4-6:** seven seats remain. Pairings are 0–5, 6–4 and 2–1, and seat 3 fights a ghost of seat 6.
- **Overall:** 102 actions (refreshes, buys, one sale, XP purchases, holds), with no copy-accounting errors.

```bash
python -m tft_set19 lobby lobbies/ahri_lobby_4-5.json --seed 19 --coach-policy seat6_ahri_contest --json run.json --coach-log coach.json
python -m tft_set19 lobby lobbies/ahri_lobby_4-5.json --replay examples/lobby/ahri_lobby_seed19.json        # result identical: True
python -m tft_set19 lobby lobbies/ahri_lobby_4-5.json --coach-actions examples/lobby/ahri_lobby_seed19_coach_actions.json
python -m tft_set19 lobby --restore examples/lobby/ahri_lobby_seed19_save_after_50.json --coach-policy seat6_ahri_contest
```

Replay re-derives every scripted action from its policy, applies the coach's actions from the log, and fails on the first divergence.

## How an opponent's purchase changes the coach's shop

Command:

```bash
python -m tft_set19 lobby-shop-effect lobbies/ahri_lobby_4-5.json --seed 115 --coach-policy seat6_ahri_contest --seat 6 --champion DA_19_Ahri
```

Saved as `examples/lobby/shop_effect_seed115.{md,json}`, with both action logs in `shop_effect_seed115_logs/`.

The experiment has three steps:
1. Play the lobby and keep the full action log.
2. Replay the identical log with one change: seat 6's 4-5 Ahri purchase becomes a skipped turn. Every other action keeps its place and stays legal, including all of the coach's.
3. Compare the coach's shop draws.

Every shop draw comes from a random stream keyed by (seed, seat, stage, draw kind, draw number), never by other seats' actions. So the coach's draws use the same random numbers in both runs, and any change in its offers comes from the shared pool.

**Seed 115 result:**
- **Where the copy goes:** without the purchase, the Ahri stays in seat 6's shop until its shop is redrawn at the round start after 4-5, and then it returns to the pool.
- **When the coach notices:** the coach's 4-6 draws are unchanged.
- **The first change:** the coach's opening shop at 4-7, where the pool differs only by that one Ahri (4 with the purchase, 5 without):

| | Slot 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| Seat 6 bought the Ahri | Kayn | Graves | Jax | Lux | **Aurora** |
| Seat 6 did not | Kayn | Graves | Jax | Lux | **Ahri** |

The opponent's purchase removed the Ahri the coach would otherwise have been offered.

**Seed 44** shows the other side of the mechanism. The same one-copy difference changes a different 4-cost in the coach's 4-6 shop (Xayah becomes Shyvana), because one extra copy shifts the weighted draw within the tier for the same random number.

To replay either log as given:

```bash
python -m tft_set19 lobby lobbies/ahri_lobby_4-5.json --replay-log examples/lobby/shop_effect_seed115_logs/without_purchase.json
```

`skip` exists only for this counterfactual replay. It is never a legal player action.

## Tests (`tests/test_lobby.py`)

- **Shared pool:** a single pool object and exact accounting at start.
- **Full run:** accounting holds after every action, seat 7 is eliminated, and the survivors carry into 4-6.
- **Observations:** an observation is available only for the acting seat, and a non-acting seat cannot act.
- **Repeatability:** runs are deterministic and change with the seed. Save/restore at actions 1, 37, 59 and 70 matches the uninterrupted run (70 is after the 4-5 boundary). Replay matches, and a tampered log is caught.
- **Contested last copy (reserved):** the last Ahri sits in the coach's locked shop. Seat 6 rolls for it but never sees it, then the coach buys it and combines.
- **Contested last copy (in the pool):** over 8 seeds, at most one of the two Ahri players gets the third copy, and accounting holds throughout.
- **Ghost:** the ghost reserves no extra units (pool, shops and holdings are identical around the ghost fight), and its owner is settled once.
- **Elimination:** it returns every held copy and every shop offer.
- **Roster:** the roster is explicit, all lineup pairs resolve, K/DA 3★ is skipped, and empty boards lose or draw.
- **CLI:** run, replay, save/restore and coach-action playback.
- **Observation contract:** the key set equals the episode's player view, the view is detached (editing it changes nothing), and a buy naming the wrong champion is rejected.
- **Opponent purchase (seed 115):** removing seat 6's Ahri purchase changes exactly one coach slot, Aurora to Ahri, with the pool differing only by that Ahri. The two logs differ in that one action only.
- **Opponent purchase (seed 44):** the same one-copy difference changes a different 4-cost.
- **Log replay and overrides:** a log replays as given, policy overrides (such as `6=hold`) apply, and save/restore and `--replay` keep the overrides.

## Not done here

- Codex reviews the lobby invariants and owns `episode.py`'s policy API. This batch uses its own seat observation, which has the same keys the policies read.
- The starting state is constructed, not taken from a real game.
- Item effects, movement and traits are not modelled. Only the roster above fights.
