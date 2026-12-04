# Fast leveling and contesting Ahri in eight simulated seats

The two scripts switched places in each of eight starting seats across 512 development seeds. Each pair held the other seven policies, initial states and scenario seed fixed. The experiment started at 4-5 in the full-board development lobby and continued to victory, a refusal, or the 7-1 cutoff. It used the K/DA mode that requires all three candidate stacking formulas to agree on the winner and surviving stars.

| Starting seat | Ahri better | Ahri worse | Tie | Overlapping ranks | Excluded | All-pair mean gain for Ahri, places |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 1 | 376 | 134 | 1 | 0 | −1.313 to −1.307 |
| 1 | 1 | 0 | 511 | 0 | 0 | +0.002 |
| 2 | 36 | 188 | 274 | 0 | 14 | −0.535 to −0.492 |
| 3 | 4 | 53 | 429 | 0 | 26 | −0.174 to +0.074 |
| 4 | 117 | 33 | 346 | 15 | 1 | +0.164 to +0.199 |
| 5 | 39 | 20 | 348 | 0 | 105 | +0.002 to +1.281 |
| 6 | 3 | 19 | 490 | 0 | 0 | −0.039 |
| 7 | 0 | 0 | 512 | 0 | 0 | 0 |
| **All seats** | **201** | **689** | **3,044** | **16** | **146** | **−0.237 to −0.035** |

Positive gain means the Ahri script placed closer to first. For a player with an unknown final rank, each arm uses the full interval from first to the number of unplaced players. Taking the most favorable and least favorable feasible differences yields the all-pair bounds. These are bounds on the observed development sample. The 512 seeds reuse the same eight starting packages.

Both final placements were known in 3,931 pairs. Fifty-nine comparable pairs retained a focal result already earned before a later unsupported fight elsewhere in the lobby. Of 4,096 episodes per arm, 4,034 fast-leveling games and 3,896 Ahri games reached a terminal lobby. The simulator reported 59 and 184 unsupported episodes respectively. Three and sixteen reached the calendar cutoff.

The implementation revision was [31a6c1f](https://github.com/Huyninja/AI/commit/31a6c1f6318872ba84a3309c4dfb93b4ae178445). The manifest lists every seed's result digest and each seat's unrounded totals. [Machine-readable manifest](../examples/seat_sweep/fast8_vs_ahri_512.json).

```bash
python -m tft_set19.seat_sweep lobbies/full_board_dev_4-5_through_stage6.json --baseline seat2_fast8 --candidate seat6_ahri_contest --experimental-kda-three agreement --first-seed 984000 --seeds 512 --workers 4 --cache sweep-cache --output sweep.json
```

The per-seed digest list hashes to `d0f0523eee475b43feaf83d70aad9253e4abc10a9ca1baa3523a1d644241d403`. A single-worker replay reused all 512 shards and reproduced the full manifest byte for byte. A separate calculation verified all shard digests, the 4,096 paired labels, and the aggregate and per-seat statistics from the raw ranks, HP and stop reasons.
