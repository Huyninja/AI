# Two decisions from the frozen 5-1 evaluation

Across 768 paired simulator games, 684 reached the coach's first decision at 5-1. The frozen model changed its plan 25 times. Compared with continuing the same opening, those changes produced **zero survival gains, one survival loss and 24 survival ties**. Both examples below use gameplay seed 54000. [Full evaluation](../examples/coach_lab/two_stage_v2/evaluation.md)

Both openings fielded one-star Karthus and two-star Taric, with a second one-star Karthus on the bench. The opening plan in each game was to keep Karthus and pay for refreshes at 4-5 down to a 10-gold floor. The first action in both games was a refresh. At 5-1 the original plan had finished its paid rolls. Each bench unit in the table was one-star. XP is shown against the level-eight threshold.

| Fixture / stage | HP / gold | XP | Streak | Bench | Shop in slot order |
|---|---:|---:|---|---|---|
| 006 · 4-5 | 16 / 30 | 30/68 | 2 losses | Amumu, Karthus, Senna, Zoe | Syndra, Annie, Draven, Kennen, Bard |
| 006 · 5-1 | 16 / 35 | 36/68 | 2 wins | Amumu, Karthus, Qiyana, Senna, Zoe | Karthus, Nidalee, Ahri, Camille, Jhin |
| 022 · 4-5 | 75 / 46 | 22/68 | 2 wins | Jhin, Karthus, Yunara | Olaf, Taric, Shyvana, Nunu, Jax |
| 022 · 5-1 | 75 / 35 | 28/68 | 4 wins | Jhin, Karthus, Yunara | Jax, Nidalee, Ahri, Camille, Jhin |

## A lost survival on blind-31902-006

The branches shared **111 actions** across all seats. On the next action the opening-only coach bought the third Karthus in shop slot 0 for **2 gold**, completing the two-star upgrade. The two-stage coach chose `switch_free`, bought Ahri in slot 2 for **4 gold**, then fielded her in place of Karthus. It also bought the third Karthus later in the same planning round. The first purchase is ledger entry 251 in each branch.

The opening-only coach reached 6-1 with **1 HP and 103 gold**. Its placement was still unassigned. The two-stage coach was eliminated at 5-5 in **fourth place**, with −11 recorded HP and 60 gold. Its lobby finished at 5-6. The standalone replay reproduced the complete two-stage result across **198 actions**, with zero copy-accounting errors.

## Both coaches survived on blind-31902-022

The branches shared **115 actions**. At 5-1 the opening-only coach held for **0 gold**. The two-stage coach chose `switch_free`, bought Ahri in slot 2 for **4 gold** at ledger entry 234, and fielded her in place of Karthus. A hold has no planning transaction in the ledger.

Both coaches reached 6-1 with placement still unassigned. The opening-only coach had **46 HP and 96 gold**. The two-stage coach had **32 HP and 90 gold**. The standalone replay reproduced the complete two-stage result across **229 actions**, with zero copy-accounting errors.

## Reproduce both games

Run from `tft-set19/`. The play commands print the visible observations, plans, first divergent legal actions, charges and paired outcomes. Each replay command checks the saved actions and complete result through the ordinary lobby entry point.

```sh
python -m tft_set19.blind_starts --out corpus/blind-v2
python -m tft_set19.two_stage_play corpus/blind-v2/fixtures/blind-31902-006.json --model examples/coach_lab/two_stage_v2/model.json --seed 54000 --replay-out corpus/replays/blind-31902-006-54000.json
python -m tft_set19 lobby corpus/blind-v2/fixtures/blind-31902-006.json --replay corpus/replays/blind-31902-006-54000.json
python -m tft_set19.two_stage_play corpus/blind-v2/fixtures/blind-31902-022.json --model examples/coach_lab/two_stage_v2/model.json --seed 54000 --replay-out corpus/replays/blind-31902-022-54000.json
python -m tft_set19 lobby corpus/blind-v2/fixtures/blind-31902-022.json --replay corpus/replays/blind-31902-022-54000.json
```
