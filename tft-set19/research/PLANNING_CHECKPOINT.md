# The coach's first action at 5-1

Starting at 4-5, `reach(spec, seed, opening_plan, opening_target)` runs the ordinary lobby until the coach first acts at 5-1 or loses the opportunity to act. `spec` is a parsed `LobbySpec`, `seed` is the gameplay seed, and the plan and carry are the values used by `coach_lab.controller`. Resolve the carry from the coach's 4-5 player view when choosing an opening.

```python
import json
from tft_set19.coach_lab import controller, options
from tft_set19.lobby import Lobby, load_lobby
from tft_set19.planning_checkpoint import Checkpoint, reach

spec = load_lobby("lobbies/ahri_lobby_4-5_to_6-1_uncontested.json")
opening = Lobby(spec, 31)
seat = opening.advance()
plan = "keep_later"
target = options(opening.observation(seat))[plan]
checkpoint = reach(spec, 31, plan, target)

original = checkpoint.fork()
if checkpoint.status == "reached":
    view = checkpoint.observation
    alternative = controller("keep_free", checkpoint.opening_target)
    other = checkpoint.fork(alternative)

record = json.dumps(checkpoint.save())
resumed = Checkpoint.restore(json.loads(record)).fork()
assert original.result() == resumed.result()
```

### What the prefix covers

The prefix counts executed player actions from **all** seats. It covers 4-5 and 4-6 PvP planning, 4-7 PvE planning and the 5-1 scripted actions that come before the coach in the rotated turn order. The corresponding fights, rewards, income, XP and shop generation have settled. These system events appear in the ledger and round records. The coach's first 5-1 action has zero-based index `prefix_length` in a completed branch.

| Status | Observation | Stop stage and confirmed placement | Calling `fork()` |
|---|---|---|---|
| `reached` | The acting coach's detached 5-1 player view, including current shop, legal actions, items, HP, gold, XP, board and bench | 5-1, place pending | Continues the opening plan with its original target and pending spending schedule |
| `eliminated` | `None` | Round that eliminated the coach and its confirmed place | Plays any surviving seats to the ordinary endpoint |
| `finished` | `None` | Actual early finish or calendar cutoff, with first place for a sole survivor | Returns a copy of the completed lobby |

A fatal settlement may also create the next round's opening state for survivors. `stop_stage` retains the elimination round. If the coach and another seat die in the settlement that ends a game, the eliminated coach has status `eliminated`. A survivor's HP rank at a multi-survivor cutoff is provisional. The `placement` field represents only a confirmed place.

### Branch and restore

`checkpoint.observation` returns a fresh view with the same keys as `Lobby.observation` at every access. The caller retains the checkpoint and sends only the player view to its policy. `fork(policy)` calls the supplied function with the acting coach's current observation for each subsequent coach action. Stateful alternate policies should be newly constructed for each independent rollout.

`branch()` returns a fully independent in-memory lobby at the boundary for manual stepping. The copy includes interleaved turn order, shared pool, private shop reservations, per-seat draw counters, pairing history, the economic ledger and the action prefix. Repeated branches do not reload the fixture. To store a checkpoint, serialize `save()` as JSON. Its envelope contains `opening_plan`, `opening_target` and the normal `Lobby.save()` record. Restore reuses the lobby's fixture-hash check. Fixtures inside the project root use project-relative paths. Keep their relative path and support files when moving a save to another checkout. Fixtures outside the root use the lobby's existing absolute path convention.

### Development replays

Run these commands in `tft-set19/`. They print the first differing legal action, its gold delta, subsequent planning spending and the final result, or the elimination and ordinary endpoint for a missed decision.

```sh
python -m examples.planning_checkpoint.replay branch
python -m examples.planning_checkpoint.replay eliminated
python -m pytest -q tests/test_planning_checkpoint.py
```

The first command prints the complete 5-1 observation from the uncontested seed-31 fixture. After a common prefix of 117 actions the coach has 24 HP, 63 gold and 16 XP at level 8. Continuing the delayed-roll plan spends 2 gold on its first refresh and 24 gold in total from 5-1. It reaches 6-1 with 11 HP. Changing to free shops holds immediately, spends zero gold and finishes fourth. Both runs include the coach's 5-1 ghost fight against seat 2's lineup.

The second command gives the development fixture `dev-041` one starting HP for the coach, and uses seed 0. The 25th action closes 4-5 planning. Settlement eliminates the coach in eighth place. The ordinary lobby continues through the 6-1 cutoff.

### Scope of the evidence

Two launch broadcasts show purchases of 4 XP for 4 gold and refreshes for 2 gold. Four sampled transitions after 4-5 or 4-6 show the observed HP paths, net gold changes, two automatic XP and a changed shop. The clips leave the income components and within-second ordering unresolved. [HUD measurements and broadcast timestamps](rounds-19.1/READING_THE_FIXTURE.md)

The simulator schedules planning in rotated seat order. The 4-7 loot comes from each fixture, and item effects in combat are unmodeled. Its 5-1 order and the outcomes of individual fights are simulation results. Replay equality verifies that the adapter preserves those mechanics. [Calendar, roster and economy assumptions](LOBBY_CALENDAR_4-5_TO_6-1.md)
