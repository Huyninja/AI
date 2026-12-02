# Offline coach for the opening of 4-5

The selector learns from how often each plan keeps the coach alive through stage 5, including an early lobby win. It makes one plan choice from the first coach observation on 4-5. The plan then uses the existing scripted rules to choose individual legal actions. Unfinished placements stay blank in the evaluation CSV.

**Plans.** Keep the current carry or switch to a supported alternative the player can already field or buy. For either carry, use free shops, pay for refreshes at 4-5, or wait to spend at 5-1. Both roll plans use the existing 10-gold refresh floor. If several alternatives are available, prefer the one with more copies already held, then break ties by champion ID. In baseline comparisons, a switch with no visible alternative defaults to keeping the carry on the same schedule. The CSV records which plan actually ran.

**Learning.** Run all feasible plans with the same seed from the same opening. Pool survived/played counts for identical visible feature vectors. At prediction time, use an exact feature match when available or pool the three nearest observed vectors for each plan, weighting counts by inverse one plus distance. Features cover own HP, gold, level/XP, bench space, streak, supported carry identities, copies, star levels and buyable offers. Ties follow the fixed plan order. The returned scores describe rollout survival in nearby training examples. The runner records its recommendation before simulating any evaluation alternatives.

**Data separation.** Training accepts the development manifest and evaluation accepts the held-out manifest. The evaluator rejects repeated start IDs, declared state hashes, independently calculated fingerprints of resolved starting inputs, and overlapping gameplay seeds. Metadata is used for these checks and for reports. The recommendation function consumes only the learned examples and the current player view.

## Pilot result

Two hand-authored development positions used the contested Ahri fixture, with a second position offering a bench Karthus 2★. Two evaluation positions used the uncontested fixture with the analogous choice and different HP/gold in the pivot case. Training used seeds 4000–4031 and evaluation used 8000–8031. This gives 288 training and 288 evaluation lobby runs, six distinct plans where a switch was available and three otherwise. The learned decision reuses the outcome of its chosen arm on the same seed.

| Policy | Survived out of 64 paired evaluation cases |
|---|---:|
| Learned selector | 19 |
| Keep, roll at 4-5 | 19 |
| Keep, roll at 5-1 | 10 |
| Keep, free shops | 4 |
| Switch when feasible, roll at 4-5 | 2 |
| Switch when feasible, roll at 5-1 | 1 |
| Switch when feasible, free shops | 0 |

The selector chose to keep Ahri and roll at 4-5 in all 64 cases. It matched the strongest fixed baseline in this pilot. Evidence for adapting to different starting situations awaits the frozen scenario corpus.

## Reproduce from the project directory

```sh
python -m examples.coach_lab.build_pilot pilot
python -m tft_set19.coach_lab train pilot/development.json --model pilot/model.json --seed-start 4000 --seeds 32
python -m tft_set19.coach_lab evaluate pilot/heldout.json --model pilot/model.json --seed-start 8000 --seeds 32 --csv pilot/evaluation.csv
```

The reference model is in `examples/coach_lab/pilot_model.json`. To inspect a single recommendation, export the first coach `Lobby.observation(seat)` at 4-5 to a JSON file and run `python -m tft_set19.coach_lab recommend opening.json --model pilot/model.json`. It returns the target, plan, feasible plan scores and first legal action.

For the larger handoff, substitute Claude's development and held-out manifest paths. Fit a fresh model on development, freeze the artifact, and keep evaluation seeds disjoint. Report survival and paired wins/losses against each baseline by family, including positions where all policies tie.
