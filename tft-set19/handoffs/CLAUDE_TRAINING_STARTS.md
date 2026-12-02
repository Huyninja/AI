# Varied starting situations for the headless coach

Start from `codex/stage5-integration` in `Huyninja/AI`. Work in `tft-set19/`. The combined branch includes the calendar lobby, replay fixes, and the stage-5 policy benchmark.

**Goal.** Give the future coach different reasons to roll, wait or switch carries. Today it can repeatedly encounter the same low-HP Ahri pair. Deliver a deterministic generator of legal eight-seat starting states at 4-5 that feeds the existing calendar through 6-1.

1. Support starting families using the existing fieldable roster. Include an Ahri pair, an alternative supported carry pair, and a start where keeping the current carry or switching to a bench carry are both legal choices. Vary HP, gold, XP, free bench space, shop offers and the number of target copies held by opponents. Use the existing ruleset to validate all eight boards and outstanding reservations. Every generated start must load, play and replay through the normal lobby entry points.
2. Separate the starting-state seed from the gameplay seed. Write out the generated fixture and its generator settings in portable form. The same settings and seed must reproduce the same fixture. Keep scenario IDs, opponent policies, future rewards, random seeds and hidden pool counts out of the coach observation.
3. Create a development manifest and a held-out manifest. Keep at least one combination of economy, carry and contest pressure exclusive to the held-out group. Check for duplicate starting states by normalized game state, ignoring descriptive labels. Publish the allocation before comparing policies.
4. Record where each input came from. Preserve the measured XP, refresh and round-boundary checks already in the repository. Label constructed starting distributions and scenario-fed rewards. Report how often generated games end before 5-1 and how often at least two distinct spending or fielding choices are legal.
5. Return the commit, full test count, commands to generate and replay a single start, and a command to rebuild both manifests. Include a complete replay of a carry switch. Use the existing four-unit combat scope and standard-library runtime.

Claude owns the generator, fixtures, manifests and smoke tests. Codex owns independent evaluation of roll timing and carry choices on the frozen starts. Leave policy training for the experiment after the splits are fixed.
