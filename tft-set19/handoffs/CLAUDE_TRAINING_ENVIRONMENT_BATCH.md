# Claude assignment · build the training environment and scenario corpus

Start from `Huyninja/AI`, branch `codex/stage5-integration`, commit `9ee7d0c`, directory `tft-set19/`. Merge that exact commit into your working branch if needed. Publish your changes on your branch. Read `research/LOBBY_CALENDAR_4-5_TO_6-1.md`, `research/STAGE5_POLICY_BASELINE.md`, `research/rounds-19.1/READING_THE_FIXTURE.md`, and the existing lobby tests first. Runtime is Python 3.10+ standard library, with pytest for tests.

**Shared milestone.** An offline coach receives the opening player observation at 4-5, chooses a carry and when to spend, and plays through entry to 6-1 against seven scripted seats. We need enough genuinely different positions to tell when its advice helps. You own five environment deliverables below. Codex independently owns six executable strategy baselines, the paired rollout runner, an observation-only learned plan selector, split/leakage checks, and the evaluation report. You can work directly from the shared base while Codex builds on a sibling branch.

## 1. Generate legal eight-seat starting positions

Build a seeded generator and a CLI that materializes complete fixtures accepted by the existing `load_lobby`. Cover Ahri, Karthus and Neeko carry starts with a Taric frontline where appropriate. Include at least four distinct decision situations: finish a pair immediately, roll for a missing copy, save toward an XP or interest threshold, and keep the fielded carry versus switching to a visible alternative. For pivot starts, put the alternative on the bench or in an affordable opening shop and provide a legal path to field it. Record the decision opportunities actually present after loading.

Vary coach HP, gold, level/XP, board and bench holdings, free slots and opening offers. Derive bench capacity and shared stock consistently. Count every star as underlying copies, every fixed shop as a reservation and every granted unit as a transfer. Respect the existing rules for fieldable stars and supported hexes. Keep starting-state RNG separate from gameplay RNG. Return an actionable error for infeasible settings. Bound any retry loop and report how many candidates were rejected.

## 2. Build meaningful opposition and round inputs

Compose seven existing scripted policies into reproducible opponent configurations. Include active contest for the coach's carry, passive holding, and pressure on an alternative carry. Build a matched pair where only an opponent policy changes and the opening private state stays fixed, plus a different pair where only hidden holdings or reserved offers change and the coach's initial observation stays identical. Describe which intervention can change future fights as well as shops.

Use the stage-5 calendar. Vary the supplied PvE and selection outcomes across scenario families within documented engine limits. Preserve provenance for each outcome and any constructed distribution. Check what happens when a reward's last copy is reserved or the receiving bench is full. Keep the policy blind to future rewards. Inspect the independent 4-5/4-6 observations already in the repository and list the XP, refresh, gold and HP checks they constrain. Keep simulation assumptions explicitly labelled wherever footage gives only a net change.

## 3. Freeze a portable corpus and two split manifests

Initial target: at least 48 distinct development starts and 24 distinct held-out starts. Freeze the family allocation before measuring strategy performance. Reserve at least one combination of economy, carry and pressure exclusively for held-out evaluation. Include shared families across the splits so new examples and new combinations can be examined separately. Report counts by family. Deduplicate equivalent game states even if IDs or descriptions differ. Avoid excluding starts because all plans tie, a player dies early, or a particular policy loses.

The evaluator interface is UTF-8 JSON. Each manifest uses this shape:

```json
{"schema":"tft-coach-starts/v1","split":"development","starts":[
  {"id":"dev-001","family":"low-hp-carry-pair","fixture":"fixtures/dev-001.json","state_hash":"<64 lowercase hex characters>"}
]}
```

The second split is spelled `heldout`. Fixture paths are relative to their manifest. Each fixture must resolve its own rules, calendar and scenario paths from its own directory. IDs are globally unique across both files. Use `state_hash` for a deterministic digest of game-relevant starting inputs, including hidden states and round inputs, independent of filenames, descriptive names, provenance wording and pretty-printing. Document the normalization. Supply one tiny example per split so our interface can be checked immediately. Keep manifests and full observations outside the decision API.

## 4. Validate transitions and ship decision replays

Run representative full episodes with shared gameplay seeds. Add tests for off-by-one bench capacity, contested last copy, field swap on a full bench, a checkpoint with a pending pivot, elimination/release before a later draw, and regeneration in a different output folder. Reuse existing tests where they already prove a case and add coverage specific to generated starts. Change a hidden opponent fact and assert the coach view stays identical whenever the visible state is unchanged. Check all champion counts and tier stock at each step in a sampled run.

Deliver two small replays. Show a real switch of the fielded carry in one and an attempted upgrade under contest in the other. Include start ID, gameplay seed, exact actions and costs, first relevant shop or board change, outcome at cutoff, and replay command. Verify restored and uninterrupted results match. On development starts report the fraction with an executable pivot, the fraction with two distinct first-stage spending choices and the fraction eliminated before 5-1 under a named fixed policy. Those are coverage measurements, not thresholds to tune the corpus against.

## 5. Package and hand off

Provide commands to build both splits, validate them, load one fixture and replay the two demonstrations from a clean checkout. Record the generator version, source commit, seeds, canonical hashes, achieved coverage, test count and runtime. Keep checked-in examples small and make the complete evaluation corpus reproducible. Run the full existing suite and seed-19/seed-31 reference replays. List every unsupported mechanic the generated tasks depend on. If a requested fixture is impossible under the existing roster, document the exact restriction and deliver all independent work.

Use your own generator module, CLI, manifests, research notes and tests. Keep shared engine changes small and identify them separately in the handoff. Codex owns `coach_lab.py`, its tests, learned artifacts and comparative evaluations. **Return the branch, commit, manifest locations or one-command build, and the exact integration command.** The join test is that Codex can load the manifests unmodified, train using development starts, and evaluate the frozen policy on held-out starts.
