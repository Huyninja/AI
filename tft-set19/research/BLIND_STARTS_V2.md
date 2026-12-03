# Blind acceptance starts for the two-stage coach

## Preregistered allocation

The source generator is `tft_set19.starts` at `e90fabbd155d291fa4b8b091a2f1d3c95a6a6f3d`. Take the 24 `heldout` cells of its fixed allocation, once with corpus seed **31901** and once with **31902**, in that order. In each block retain the v1 order, carry, economy, pressure, situation and `kind`. Use the original zero-based cell index with the generator's held-out start-seed derivation. Give each candidate its final ID `blind-<corpus seed>-<three-digit one-based cell>` before generating the fixture.

Reconstruct the 72 published v1 fixtures from their frozen settings and verify each resolved state hash against `starts/frozen_v1.json`. Reserve all 72 IDs and hashes. Process blind cells in order, also reserving each accepted ID and resolved hash. An ID collision is a design error. An infeasible candidate or a duplicate state advances the attempt number for the same cell, starting at 0, up to the generator's 25 candidates per cell. Exhaustion fails the build. Any difference from the published blind lock fails the materializer. Game outcomes have no role in allocation. Ties and early eliminations are retained.

The intended allocation has four starts per economy–situation family and 48 in total. The two reserved combinations are healthy / Neeko / contest and low-hp / Karthus / alt-pressure. Each contributes eight starts, two per situation. The other 32 starts use combinations present in v1 development. The three starting carries appear 10 times for Ahri, 20 for Karthus and 18 for Neeko. Subset labels use the v1 names `new-combination` (reserved) and `new-example` (shared).

## Materialization

Run from `tft-set19/` using Python 3.10 or later.

```sh
python -m tft_set19.blind_starts --out corpus/blind-v2
```

The manifest is `corpus/blind-v2/heldout.json`, with schema `tft-coach-starts/v1` and split `heldout`. It uses the standard four fields per entry. Join its `id` to `lock.json` → `starts` → `heldout` → row `id` for `kind`, `family`, `economy`, `carry`, `pressure`, `situation`, `corpus_seed`, `source_cell`, `start_seed`, `attempt` and `state_hash`. `source_cell` is the one-based held-out cell index. The generated lock is also published in `starts/blind_v2.lock.json`. All fixture and support paths are relative. Copy the entire output directory when moving a corpus.

## Frozen build

The SHA-256 of the generated `lock.json` (UTF-8, LF) is `3bccfc68ee57bf7568d721b5541dca9b67043d85f834bbc1f556e2b1cd8a1683`. All 48 cells accepted attempt 0. The 48 blind states and all 72 v1 states have distinct IDs and resolved hashes. Re-running the materializer on an existing corpus checks its manifest, lock, fixtures, support-file resolution and opening copy accounting. This validation plays zero episodes.
