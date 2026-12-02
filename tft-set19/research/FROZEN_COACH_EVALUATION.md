# First coach evaluation on the frozen stage-5 corpus

The learned coach survived through stage 5 in **157 of 384 paired cases (40.9%)**. The fixed policy with the most development survivals was to switch to a visible alternative when available and roll at 4-5. It survived in **169 of 384 (44.0%)**. On the same seeds the fixed policy survived alone 12 times and the learned policy never survived alone. Delaying those rolls until 5-1 tied the early-roll baseline in total survivors.

## Experiment

Claude's frozen allocation is commit `7c7bd6a`; the generator handoff is `bc1ca4b`. The selector and its fixed feature scales, nearest-neighbor rule and six strategies come from `269ba107`. All 72 rebuilt states matched their frozen hashes. The same files validated after relocation. Training used starts dev-001 through dev-048 and gameplay seeds 12000 through 12015. The model was saved before evaluating heldout-001 through heldout-024 on seeds 22000 through 22015. Its SHA-256 with LF line endings is `0cfdced1335b544d828ad3d09033c24941a951bcb4ba5859f15e758280d006c9`.

All feasible plans played from identical openings on each seed. There were 3,120 training rollouts and 1,440 evaluation rollouts. Each learned choice uses its selected plan's paired outcome. When a switch is unavailable, the fixed switch policy keeps the carry and follows the same spending schedule. This fallback applied on 18 of 24 held-out starts. The first player view is fixed for each starting state, so the model chooses once per start and faces 16 different gameplay trajectories. The 384 cases contain 24 distinct starting positions.

| Plan | Development survivals / 768 | Held-out survivals / 384 | Only learned survived | Only this plan survived |
|---|---:|---:|---:|---:|
| Keep, free shops | 220 | 120 | 37 | 0 |
| Keep, roll at 4-5 | 250 | 139 | 27 | 9 |
| Keep, roll at 5-1 | 251 | 141 | 27 | 11 |
| Switch when available, free shops | 277 | 155 | 5 | 3 |
| Switch when available, roll at 4-5 | **295** | **169** | 0 | 12 |
| Switch when available, roll at 5-1 | 292 | **169** | 2 | 14 |
| Learned selector | — | 157 | — | — |

## Where the decisions mattered

The model chose all six plans. Across the 24 openings it chose keep/free on 11, keep/4-5 on six, keep/5-1 on two, switch/free on two, switch/4-5 on one and switch/5-1 on two. On 14 starts every strategy gave the same survival result on each of the 16 seeds.

- On `heldout-012` the model switched to Ahri and relied on free shops. It survived 16/16. Keeping the original carry survived 1/16 with free shops, 4/16 with early rolls and 5/16 with delayed rolls.
- On `heldout-018` the model kept Neeko and relied on free shops. It survived 8/16. Keeping Neeko and rolling at 4-5 survived 13/16; waiting until 5-1 to roll survived 15/16.
- On `heldout-004`, seed 22000, the model fielded Neeko in place of Karthus from 10 HP and 25 gold and finished fifth. Its exact 142-action game replayed identically. On this start all plans were eliminated on all 16 seeds.

| Evaluation group | Starts × seeds | Learned | Development-selected switch/4-5 | Switch/5-1 |
|---|---:|---:|---:|---:|
| New examples of development combinations | 16 × 16 | 116/256 | 118/256 | 114/256 |
| Economy/carry/pressure combinations reserved for evaluation | 8 × 16 | 41/128 | 51/128 | 55/128 |

The coach adapted its choices and fell short of the strongest fixed baseline, especially on reserved combinations. These are eight-seat simulated starts with one frontline and one carry. The objective is survival through 6-1 or an earlier victory. No coach victory occurred in the learned evaluation cases. Surviving seats at the horizon have no final placement. Per-case gold and HP snapshots in the CSV are taken at elimination or cutoff.

## Reproduce

Run from `tft-set19/`. The CSV includes each start, family, gameplay seed, policy, executed plan, survival, HP, gold and confirmed placement. The CLI also reports paired survival counts per family.

```sh
python -m tft_set19 starts-build --out corpus/coach-starts-v1
python -m tft_set19 starts-validate corpus/coach-starts-v1
python -m tft_set19.coach_lab train corpus/coach-starts-v1/development.json --model run-model.json --seed-start 12000 --seeds 16
python -m tft_set19.coach_lab evaluate corpus/coach-starts-v1/heldout.json --model run-model.json --seed-start 22000 --seeds 16 --csv run-heldout.csv
python -m tft_set19.coach_lab play corpus/coach-starts-v1/fixtures/heldout-004.json --model examples/coach_lab/frozen_v1/model.json --seed 22000 --replay-out coach-game.json
python -m tft_set19 lobby corpus/coach-starts-v1/fixtures/heldout-004.json --replay coach-game.json
```

The trained artifact and row-level results are in `examples/coach_lab/frozen_v1/`.
