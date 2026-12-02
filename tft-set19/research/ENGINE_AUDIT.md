# Shop and economy audit

The starting commit was `832e53e95af4330be88b3702e66ffe67aa0f8bd1`. The original suite had 67 cases. The mechanics auditor added 15 adversarial cases, of which 11 failed against that commit. Four additional integration cases exercise valid neighboring inputs. The integrated suite passes all 86 cases with `python -m pytest -q`.

## Reproductions and fixes

The cases below live in `tests/test_audit.py`.

| Failing test | Minimal original failure | Integrated behavior |
|---|---|---|
| `test_buying_an_explicitly_downweighted_unlock_restores_normal_weight` | Buy an offered Jinx whose initial weight is 1/5. The weight stays at 1/5. | The purchase restores the base appearance weight. |
| `test_buying_a_nontarget_third_copy_applies_competition_weight` | With Ahri targeted, buy a third Jinx while a competition multiplier of 1/2 applies. Jinx keeps full weight. | The purchased champion's new holdings determine her competition weight. |
| `test_selling_below_three_copies_removes_competition_weight` | Sell a two-star Jinx below the competition threshold. Her 1/2 weight persists. | The sale reevaluates her weight. |
| `test_last_reserved_copy_can_fund_the_next_guarantee` | Put Tibbers's last copy in the player's old shop, with Tibbers pending. Coverage blocks his guarantee under release-then-draw. | Coverage and shop odds observe the configured release order. |
| `test_landing_exactly_on_level_ten_generates_level_ten_shop` | Add 2 XP to a level-9 player two XP short of 10. The engine asks for the unknown threshold to level 11. | Reaching 10 with zero XP left allows the level-10 shop. |
| `test_holding_delta_preserves_underlying_validation[variant]` | Add two opponent copies to a malformed holding of minus one two-star unit. The negative input disappears. | The variant validates the original count before applying the delta. |
| `test_holding_delta_preserves_underlying_validation[edit]` | Supply that same holding and delta through an edit. | The edit follows the same validation path. |
| `test_fractional_variant_delta_is_rejected` | A +1.75 copy delta becomes +1. | A fractional delta produces a validation error. |
| `test_existing_shop_cannot_declare_a_natural_unit_as_quest_guarantee` | Mark a natural Ahri in the rightmost slot as a delivered quest guarantee. The scenario is accepted. | Only quest champions can be delivered as unlock guarantees. |
| `test_future_income_cannot_fund_xp_scheduled_now` | Schedule a 4-gold XP purchase now with 3 gold, then add 20 gold next phase. Validation accepts the purchase. | Validation checks the cumulative XP budget in the phase of each purchase. |
| `test_unbounded_free_roll_with_exhausted_target_terminates` | Roll without a cap at zero refresh cost while opponents hold every target copy. The policy never terminates. | Zero-cost rolls require a finite cap. |

The four passing auditor controls cover a locked free shop followed by a paid level-8 guarantee, each side of a reserve boundary, and a nine-copy chain combine on a full bench. Integration controls additionally exercise a bounded free roll, a sale expressed by a valid negative delta, XP funded by income in the same phase, and a reserved guarantee under draw-then-release.

## Performance and reproducibility

The performance agent sampled the single-worker CLI with 200,000 trials per branch/variant. The sampler attributed 48.50% of CPU samples directly to `Session._draw_slot_fast` and 15.03% directly to `generate_shop`. The new path builds an integer percentile-to-tier table once per level and reuses it for a shop when every tier can supply all ordinary draws. If a tier could run out, the engine continues to compute weights for each slot.

| Single-worker comparison | Before | After |
|---|---:|---:|
| Measured runtime, Windows CPython 3.12.10 | 153.957 s | 148.878 s |
| Microseconds per branch/variant trial | 128.2975 | 124.0650 |

One sequential, unprofiled benchmark pair measured **1.034× throughput**, a **3.30% reduction in runtime**. Each command performed 1,200,000 branch/variant trials (200,000 × three plans × two lobbies). Run from the project directory with `python -m tft_set19 compare scenarios/midgame_ahri_syndra.json --trials 200000 --workers 1`.

At 20,000 trials per case and seed 19 on CPython 3.13.18, the isolated optimization reproduced all 116 lines of the saved text report after normalizing only timing fields. In the integrated report, four lines additionally reflect the audited rule metadata. The six unrounded JSON run records, including purchase and sighting rates, spending, standard errors, intervals, and phase/level distributions, match the saved example after excluding runtime. The scenario's single-slot analyses also match. Fixture and scenario bytes are now pinned in Git attributes so a Windows checkout reproduces their published hashes.

For source evidence and the assumptions that still affect other scenarios, see the [19.1 rule audit](SOURCE_AUDIT_19_1.md).
