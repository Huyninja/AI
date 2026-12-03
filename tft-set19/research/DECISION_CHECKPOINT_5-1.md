# The 5-1 decision checkpoint and the acceptance corpus

This note covers two independent pieces:

- **The checkpoint** (`tft_set19/planning_checkpoint.py`) plays any calendar lobby from 4-5 with a declared opening controller. It stops just before the coach's first 5-1 planning action. It returns one detached observation for the coach and a restorable checkpoint for the harness. Any number of independent forks can start from that checkpoint.
- **The acceptance corpus** (`tft_set19/acceptance.py`) has 48 fresh held-out starts. They are pinned by a 13 KB hash lock and materialized with one command.

Neither depends on the other. The checkpoint works on any lobby fixture: v1 corpus starts, acceptance starts, or the hand-written `lobbies/*.json`. The corpus is a plain `tft-coach-starts/v1` manifest.

The parent commit is `e90fabb` (Codex's frozen coach evaluation). The roster (Taric plus Ahri, Karthus or Neeko), the calendar, the v1 corpus and the v1 benchmark are unchanged.

## Commands

Run these from `tft-set19/`. Each one works in a clean checkout.

```sh
# Three offline cases: reached, coach eliminated before 5-1, lobby won before 5-1.
# Each one prints the prefix length, the 5-1 observation, the first differing action and its cost,
# both outcomes, the resume check and the fork-order check.
python -m tft_set19 checkpoint-example

# Any fixture, seed, opening and alternate; the coach can be moved to another seat first.
python -m tft_set19 checkpoint-example lobbies/ahri_lobby_4-5_to_6-1_uncontested.json --seed 31 --opening keep_later --alternate keep_now
python -m tft_set19 checkpoint-example --coach-seat 3
python -m tft_set19 checkpoint-example starts/examples/fixtures/dev-020.json --checkpoint-out ck.json --observation-out obs.json

# The acceptance corpus: 48 starts, checked against starts/acceptance_v1.lock.json (about 2 s)
python -m tft_set19 starts-accept-build --out corpus/acceptance-v1
python -m tft_set19 starts-validate corpus/acceptance-v1/heldout.json

python -m pytest tests/test_planning_checkpoint.py tests/test_acceptance.py
```

## 1. The checkpoint

```python
from tft_set19 import planning_checkpoint as P

d = P.reach_decision("corpus/acceptance-v1/fixtures/accept-012.json", seed, "keep_later")  # or a LobbySpec
d.outcome          # "reached" | "eliminated_before" | "lobby_finished_before"
d.observation      # the coach's 5-1 view (deep copy), or None unless reached  -> give this to the coach
d.checkpoint       # JSON document: save + controller history + outcome + prefix  -> harness only

a = P.fork(d.checkpoint)                   # resumes the opening controller
b = P.fork(d.checkpoint, my_coach)         # any callable obs -> action, a Controller, or a declaration
P.first_difference(d.checkpoint, a, b)     # first action after the prefix that differs, and each side's cost
P.compare(a, P.play_uninterrupted("...accept-012.json", seed, "keep_later"))  # all True
P.finish(d.checkpoint)                     # the final result (also for an eliminated or winning coach)
```

**Opening controllers** are declared as JSON, so a checkpoint can rebuild them:

- `{"kind": "coach_lab", "plan": "keep_later"}` uses Codex's six plans. Plain strings such as `"keep_later"` are accepted too.
- `{"kind": "policy", "name": "hold"}` uses any `policy_by_name` policy.
- `{"kind": "actions", "actions": [...]}` plays a fixed action list, then holds.

**Controller history.** The checkpoint stores three things:

- `controller.declared`: what was asked for.
- `controller.resolved`: the declaration with the resolved target carry. For example, `"target": "DA_Karthus19", "target_resolved_at": "4-5"`. A switch plan with no visible alternative records `fallback`.
- `controller.state`: whatever the controller remembers between turns. The coach_lab and policy controllers are pure functions of the observation, so their state is `null`. The action-list controller records how many actions it has used.

A resumed fork rebuilds the controller from `resolved` and loads `state`. It never re-resolves the target from the 5-1 view.

**The prefix** is `checkpoint.prefix`:

- `length`: `actions[0:length]` is shared by every fork.
- `coach_action_indices`.
- `opponent_actions_at_decision_stage`.
- Action counts by stage.

Planning rotates by round, so at 5-1 some opponents usually act before the coach. On the 48 development starts × 8 seeds, the median is 4 such actions and the range is 2–5. In the seat-3 variant of dev-020 there were none. These actions belong to the prefix, and no fork can change them.

**Stopping rule.** The lobby is played one action at a time. It stops at the first of three events:

- The coach is about to act at 5-1.
- The coach is no longer alive. The stop is right after the settlement that eliminated it.
- The lobby is done (one seat left).

| Outcome | Coach observation | `stop_stage` | `coach` block | Final result |
|---|---|---|---|---|
| `reached` | the 5-1 view, contract keys only | `5-1` | alive, HP, gold, level; no place | `fork` with any controller |
| `eliminated_before` | `None` | the stage after the elimination: `4-6`, `4-7` or `5-1` | `placement` confirmed, `eliminated_at` | `finish(ck)`; every controller ties because the coach never acts again |
| `lobby_finished_before` | `None` | the stage where the lobby ended | `placement: 1`, `early_victory: true` | `finish(ck)`; already final |

The early win is constructed: every opponent has 1 HP and loses 4-7 (`checkpoint_cli.early_win_patch`). On the 48 development starts × seeds 0–7 with `keep_later`, results were:

- 336 runs reached 5-1.
- 48 were eliminated before it: 18 stopped at 4-6, 26 at 4-7, and 4 at 5-1 after dying in the 4-7 PvE round.
- No run finished early naturally.

Ties are valid outcomes. They are never filtered.

**Forks** restore from a JSON copy of the save. All gameplay randomness is keyed by (seed, seat, stage, draw label, count), or by (seed, combat trial), and no global RNG is used. As a result:

- The resumed original controller reproduces the uninterrupted game exactly: actions, per-seat state, rounds and ledger.
- Running B then A gives the same results as A then B.
- One checkpoint can be forked any number of times.

**Coach seat.** Any seat works. `coach_seat_variant(fixture, seat, out)` writes a copy with seat 0's entry and per-seat round inputs swapped with the target seat's. It is a different game, used for testing.

**Never give the checkpoint to a coach.** It contains every seat's private shop, the pool, the action log and the scenario inputs. The coach gets `d.observation`, and inside forks it gets `Lobby.observation(coach_seat)`. The checkpoint holds only the observation's SHA-256.

### Example output (`checkpoint-example`, first case)

```
== reached: dev-020, seed 0, opening keep_later (roll at 5-1), alternate keep_free
opening controller: {"kind": "coach_lab", "plan": "keep_later", "target": "DA_Karthus19", "target_resolved_at": "4-5"}
outcome: reached; stopped at 5-1; coach alive at the stop, 35 HP, 52 gold, level 8 (no confirmed place)
prefix: 120 actions (4 by the coach); opponent actions at 5-1 before the coach's turn: 5
5-1 observation: 35 HP, 52 gold, level 8 (44/68 XP), streak win 1, bench free 2
  board DA_Karthus19 1*, DA_Taric19 1*; bench DA_19_Ahri 2*, DA_Aurora19 1*, ...
resumed original vs uninterrupted game: actions True, ledger True, per-seat state True -> identical
fork order (alternate first, then original) gives the same results: True
first differing action: #120 at 5-1 (0 after the prefix): original refresh (cost 2) vs alternate hold (cost 0)
original  (keep_later): eliminated at 5-3, place 5
alternate (keep_free): eliminated at 5-3, place 5
```

The second case is `dev-008`, seed 0: the coach dies at 4-5 in eighth place, and the checkpoint stops at 4-6. The third case is the constructed early win at 4-7.

On the hand-written uncontested Ahri lobby with seed 31:

- `keep_later` refreshes at 5-1 and is alive at the cutoff with 11 HP and 109 gold.
- `keep_now` holds at 5-1 because its roll window has passed. It is eliminated at 5-2 in fourth place.

These results match `research/STAGE5_POLICY_BASELINE.md`.

## 2. Audit tests (`tests/test_planning_checkpoint.py`, 18 tests)

| Test | Regression it catches | Support |
|---|---|---|
| resumed fork reproduces the uninterrupted game (seeds 0–2) | lost RNG counters, turn index, streaks or ledger; a controller rebuilt differently | engine determinism |
| stateful controller resumes from its state | a controller restarted from scratch | engine |
| opening plan and target kept as history | the target re-resolved from the 5-1 view | engine |
| forks independent, order-free | shared mutable state between forks, global RNG | engine |
| prefix shared; 5-1 opponent moves designated | forks re-deciding prefix actions; hidden pre-coach 5-1 moves; first difference and its cost (refresh 2 vs hold 0) | refresh cost: **footage** |
| reached / eliminated / finished early | an observation for a dead or winning coach; a lost placement; an unrecoverable final result | elimination at HP ≤ 0: assumption |
| non-zero coach seat | code that assumes seat 0 | engine |
| bad stage rejected | stopping at 4-5, at the 5-4 selection round, or at an unknown stage | engine |
| locked shop across the round boundary | the lock lost on restore; a free shop drawn over a locked one | `shop_lock`: **assumption** |
| level-up at 5-1 changes the next shop | the next shop drawn at the old level | paid XP 4 gold for 4 XP: **footage**; shop odds: 19.1 data |
| full bench: combine and swap change legal actions | combine refused on a full bench; a swap needing a free slot; bench capacity lost in a fork | bench 9 and combine-on-buy: 19.1 rules; two-unit field: simulation limit |
| copies and tier stock after every step of a fork | a restored pool no longer shared; tier stock drifting during heavy rolling | shared pool: game rule; bag sizes: 19.1 data |
| odd survivor fights a ghost | a ghost that moves copies or damages its owner after a restore | ghost pairing: **assumption** |
| JSON round trip, two restores, replay | non-JSON state; restores that alias each other; a log a full replay cannot reproduce | engine |
| another seat's private shop | hidden state leaking into the coach view | engine |
| mutating observations | an observation that aliases live state (also checked inside forks with a vandalising controller) | engine |
| harness-only checkpoint | the coach view gaining keys; the observation stored in the checkpoint | engine |
| example command | the three canned cases stop resuming identically | engine |

### Real-game support versus assumption

- **Supported by the launch-day 4-5/4-6 footage** (`research/rounds-19.1/launch-round-transitions.json`, tested in `test_starts.py`):
  - Paid XP: −4 gold, +4 XP, shop unchanged.
  - Paid refresh: −2 gold, five new offers.
  - Auto XP: +2 at each boundary.
  - Net visible gold at the four 4-5/4-6 boundaries.
  - HP is untouched by the boundary.
- **Sourced 19.1 data, not footage:** bag sizes, shop odds per level, XP bars, bench capacity, combine-on-buy and prices.
- **Assumptions** (the fixture's `rule_status` labels every economy rule `assumption`):
  - **4-7 rewards and results:** constructed scenario inputs with provenance.
  - **Item value:** items are held but have no combat effect.
  - **5-1 ordering:** planning is interleaved one action per turn, rotated per round. Real planning is simultaneous, so which opponent acts before the coach at 5-1 is a simulation artefact.
  - **Economy components:** interest, base income and streak gold.
  - **Rounds and combat:** stage damage, the calendar layout, lock behaviour, ghost pairing, and combat limited to Taric plus one carry.

## 3. Acceptance corpus

The allocation, seeds and duplicate rule were fixed in `acceptance.py` and the lock's `rules` block before any start was generated. Gameplay results are never consulted.

- **Seeds:** corpus seeds `31901` and `31902`. For each seed, the 24 held-out cells of the frozen v1 allocation are used: 2 per economy-situation family, 8 on the two held-out-only combinations and 16 new examples of shared combinations.
- **IDs:** `accept-001`…`accept-048`. Seed 31901's cells come first, in allocation order, then seed 31902's. The IDs are disjoint from the v1 `dev-`/`heldout-` IDs.
- **Start seed:** `starts._cell_seed(corpus_seed, "heldout", cell, attempt)`, the v1 rule.
- **Duplicate rule:** a cell moves to its next attempt only in two cases:
  - Generation is infeasible.
  - The state hash equals one of the 72 v1 starts or an earlier acceptance start.
  
  Ties, early deaths and policy results are never examined. Each cell has at most 25 attempts. In the build, no candidate was rejected: every cell used attempt 0.
- **Counts:**
  - 48 starts, 4 per family across all 12 families.
  - Carries: Ahri 10, Karthus 20, Neeko 18. Ahri has fewer because both reserved combinations are Karthus and Neeko.
  - 16 starts on the reserved (held-out-only) combinations: healthy/Neeko/contest and low-HP/Karthus/alt-pressure, 8 each. The other 32 use shared combinations.
- **Distinctness:** 48 distinct states, none equal to any v1 start. `starts-validate` on both v1 manifests and the acceptance manifest together reports 120 starts and 120 distinct states.
- **Lock:**
  - `starts/acceptance_v1.lock.json` holds each start's id, family, corpus seed, cell, attempt, start seed and state hash.
  - Its digest is SHA-256 over the lines `"<id> <state_hash>\n"` in id order: **`11dc0a727c96a6c04b942f8735a8ec1a1107a57fbabb3f3246de2be6fc89dc55`**.
  - The materialized manifest `heldout.json` (split `heldout`) has SHA-256 `b48794f9f6a916e456793e7336112a65faa417b51d555519976dc47f6975c7f0`.
- **Portability:** fixtures resolve their rules, calendar and scenario files through `../support/`. The test suite copies a built corpus to another folder, validates it there and runs the checkpoint from it.
- **Not done here:** no candidate-vs-baseline scoring on these starts. That waits until Codex freezes the model.

## 4. Shared changes

- `tft_set19/cli.py` registers `checkpoint-example` and `starts-accept-build`. `tft_set19/starts_cli.py` gains the `starts-accept-build` command.
- No change to `lobby.py`, `episode.py`, `coach_lab.py`, the observation contract or the v1 corpus.
- `starts/examples/fixtures/dev-008.json` is added. It is an exact copy of the v1 corpus entry with the same state hash, used for the elimination example.

## 5. Fidelity uncertainty

- **Turn order:** the stop point depends on the interleaved turn order. With simultaneous real planning there is no "before the coach" at 5-1, and opponents' 5-1 actions here could be seen as information the coach does not have yet. Every 5-1 observation still contains only the coach's own state. Opponent purchases affect it only through the shared pool, as they would in the real game.
- **Early wins:** an early win before 5-1 did not happen naturally on the development corpus. Only the constructed lobby exercises that branch.
- **What a fork measures:** a fork changes only the coach's later actions. Combat remains a two-unit approximation, and 4-7/5-4/5-7 inputs are constructed. Differences between forks therefore measure decisions inside this simulator, not real 19.1 win rates.
