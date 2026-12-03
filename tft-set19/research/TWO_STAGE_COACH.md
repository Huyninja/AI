# Does a second coaching decision help at 5-1?

The learned opening survived 268 of 768 fresh simulated games. Giving that same coach an opportunity to choose again at 5-1 reduced the number to 267. The fixed reference survived 257 games. Keep the fixed reference for the next experiment. The new opening merits further testing on independently generated situations.

Success means the coach reached 6-1 alive or won the lobby earlier. All eight seats share a shop pool, and seven scripted opponents play each game. The simulator fields Taric, Ahri, Karthus and Neeko. Rewards and several calendar and combat rules are modeled assumptions. These figures measure this simulated endgame.

## What changed the outcome

| Policy | Survived | Rate |
|---|---:|---:|
| Fixed, switch when executable and roll at 4-5 | 257 / 768 | 33.46% |
| Published v1 opening coach | 261 / 768 | 33.98% |
| New paired-gain opening | 268 / 768 | 34.90% |
| Same opening plus 5-1 reconsideration | 267 / 768 | 34.77% |

The new opening departed from fixed in 80 cases across five positions. It rescued 12 cases and lost one. Its net gain of 11 came from one starting position. The other 47 had equal net survival. Its estimated gain over fixed was 1.43 percentage points with a family-stratified, whole-start 95% interval of 0.00 to 4.30 points.

Of 768 identical opening trajectories, 684 reached 5-1 and 84 ended in coach elimination before the decision. The coach changed its first 5-1 action in 25 cases across seven starting positions. Every change switched the carry and used free shops. Reconsideration produced zero additional survivals, cost one survival and tied in 24 changed cases. Tied survival can still conceal a difference in gold, HP or assigned place.

Compared with fixed, the two-stage gain was 1.30 percentage points (95% interval −0.26 to +4.17). Compared with its own opening, it was −0.13 points (−0.39 to 0.00). Neither comparison cleared the preregistered promotion threshold. The two-stage coach matched fixed in all 256 reserved-combination cases. On the 512 new examples of familiar combinations it survived 211 times, ten more than fixed. Every policy received the same 16 gameplay seeds per start.

[All policies, family results, cutoff HP/gold and placement](../examples/coach_lab/two_stage_v2/evaluation.md) · [Two games replayed action by action](TWO_STAGE_REPLAYS.md) · [Machine-readable results](../examples/coach_lab/two_stage_v2/evaluation.json) · [One row per start and seed, gzip JSON Lines](../examples/coach_lab/two_stage_v2/heldout.jsonl.gz)

## How the coach learned

The models see only the coach's current board, bench, shop offers and costs, economy, HP and streak, plus its own earlier decision at 5-1. They estimate the change in survival when departing from the feasible reference action. Each estimate uses up to three distinct nearby visible situations. The guarded continuation requires more than eight percentage points of estimated gain and positive evidence from at least two different training positions.

Development used 48 separate starts, 16 seeds per start, and four folds grouped by family. Final opening variant scores were 274 survivals for fixed, 274 for guarded and 292 for ordinary nearest neighbors. Ordinary nearest neighbors won selection. In nested validation, which also withholds the outer fold from variant selection, the opening survived 281 times versus 274 for fixed. Of its 128 departures, ten helped, three harmed and 115 tied. The resulting continuation never changed a nested-validation decision. The published v1 coach survived 309 times on these development seeds. Its original training used these same starting positions, which limits the interpretation of that development comparison.

The development runner simulated 3,120 complete openings. It collected 1,536 decision prefixes using the fixed opening plus a rotating exploration opening. Of those, 1,377 reached 5-1, producing 856 distinct visible vectors and 2,748 distinct continuation runs after merging equivalent targets and schedules. Scoring the selected out-of-fold openings needed another 74 prefixes and 123 suffix runs. The fresh comparison used 2,976 complete opening rollouts, 768 decision prefixes, 684 continuation parity checks and 25 additional changed-policy runs.

There was real room to improve at 5-1 in development. On 87 of the 1,377 reached checkpoints, a feasible alternative rescued a coach that continuing would lose. On 112, an alternative cost a survival. On 1,178, all available continuations agreed on survival, including 470 with only one distinct continuation. Twelve development starts exhibited both a rescue and a loss on different checkpoints. For example, on dev-003 seed 34003, paying for rolls at 5-1 rescued Ahri after a keep-and-roll-at-4-5 opening. Canceling the scheduled 5-1 rolls after a wait-to-roll opening cost survival on the same seed. Every exact visible vector occurred within just one development start, so a guarded recommendation always needed support from a different nearby state.

[Preregistered protocol](TWO_STAGE_PROTOCOL.md) · [Development diagnostics and per-start scores](../examples/coach_lab/two_stage_v2/development.json) · [Frozen model and inputs](../examples/coach_lab/two_stage_v2/freeze.json) · [Blind corpus design](BLIND_STARTS_V2.md)

## Run from a clean checkout

Run in `tft-set19/` with Python 3.10 or newer. The example uses four CPU workers. The original eight-worker run took 48.2 seconds to collect development data, fit and freeze the models, and score the out-of-fold coach. Fresh evaluation took 36.5 seconds. Wall time depends on the host. Completed starts are cached under the supplied work directory.

```sh
python -m tft_set19 starts-build --out corpora/dev
python -m tft_set19.blind_starts --out corpora/blind
python -m tft_set19.two_stage train corpora/dev/development.json --work work --out rebuilt --workers 4
python -m tft_set19.two_stage evaluate corpora/blind/heldout.json --model rebuilt/model.json --work work --out scored --workers 4
python -m tft_set19.two_stage_play corpora/blind/fixtures/blind-31902-006.json --model rebuilt/model.json --seed 54000 --replay-out game.json
python -m tft_set19 lobby corpora/blind/fixtures/blind-31902-006.json --replay game.json
python -m pytest -q
```

The published model digest is `baba411315b48143b50e6eccdc1e1e2d237b459da10ac570fbe4c15ec947dcb1`, computed from canonical JSON. The independent starting-position lock digest is `3bccfc68ee57bf7568d721b5541dca9b67043d85f834bbc1f556e2b1cd8a1683`. The evaluator checks the model, source and corpus fingerprints before reading cached scores.

A clean export of the frozen commit rebuilt both corpora and reran training and evaluation into empty caches with four workers. Its model, freeze record, development diagnostics, compressed rows, JSON evaluation and Markdown evaluation were byte-identical to the eight-worker run. The compressed rows have SHA-256 `c7a0c5ceeef041f212e5049a5bfe7c9f2e25e95068832fb16b2cad4d6dbd8ec3`. The full suite passed all 341 tests.
