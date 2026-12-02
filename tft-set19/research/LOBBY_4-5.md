# Eight-seat lobby from 4-5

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

**Observations.** `observation(seat)` works only for the acting seat and contains only that seat's own state: the policy keys plus `seat`, `xp`, `xp_to_next`, `streak`, `bench_free`, `shop`, `shop_locked` and `combat_lineup`. There is no pool, and nothing about other seats. Legal actions are:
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

## Not done here

- Codex reviews the lobby invariants and owns `episode.py`'s policy API. This batch uses its own seat observation, which has the same keys the policies read.
- The starting state is constructed, not taken from a real game.
- Item effects, movement and traits are not modelled. Only the roster above fights.
