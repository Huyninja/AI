# Launch-footage timing (19.1) and its effect on the advisor

Starting commit: `dbc880a`. The baseline advisor output is `examples/advise_midgame_ahri_syndra_20k_seed19.txt`,
captured before any combat edit. In both lobbies it reports a tie on win probability across A, B and C, with C
keeping the most gold.

## Observations and how each one is used

| Unit | Observation (60 fps replay) | Event it measures | Model use |
|---|---|---|---|
| Karthus | Two ordinary Requiem casts took exactly 54 frames (0.90 s) from visible mana spend to target impact. One hit showed 272 damage. [Replay 02:42:14](https://chzzk.naver.com/video/16468804?t=02:42:14) | Damage impact after the mana spend | `live` profile: ordinary Requiem damage at spend + 0.90 s. The 272 is consistent with, for example, a 1-star Requiem (440) into about 62 MR. The target's MR is unknown, so it sets nothing. |
| Ahri | The first fox-fire left the ring 0.12 to 0.15 s after the mana reset, in two ordinary volleys. [Replay 02:41:20](https://chzzk.naver.com/video/16468272?t=02:41:20) | Projectile release only | Recorded, not applied. The engine has no separate release event, and first damage, whole-volley timing and the heart are unmeasured. |
| Neeko | Summoned figures were visible for 61 frames (1.017 s) in both casts. They appeared 7 frames before the mana bar cleared. [Replay 03:57:25](https://chzzk.naver.com/video/16468804?t=03:57:25) | Animation only | Recorded, not applied. Target impact and attack unlock are unmeasured. |
| Mana | Itemless Draven at +2/s went 18 → 19 in 31 frames. Karthus with items at +4/s went 20 → 21 → 22 in 14 and 16 frames. [02:58:10](https://chzzk.naver.com/video/16468804?t=02:58:10), [02:42:09](https://chzzk.naver.com/video/16468804?t=02:42:09) | Displayed integer mana | The current continuous regeneration fits. It predicts 30 and 15 frames per displayed point; reading an integer display on frame boundaries allows ±1 frame. A 2-mana-per-second tick is ruled out, because it would show 18 → 20. The exact server tick is still unknown. Model kept. |

## What the `live` profile changes, and what it keeps

In the original engine, cast completion and damage are coupled: an ability lands when the 0.5 s cast time ends.
The `live` profile separates the two for ordinary Requiems only:

| Mechanic | Original | Live |
|---|---|---|
| Ordinary Requiem damage | spend + 0.5 s | **spend + 0.90 s** (measured) |
| Attack lock (action unlock) | spend + 0.5 s | spend + 0.5 s (assumption kept; logged as `action_unlock`) |
| Mana lock | cast-time end + 1 s = spend + 1.5 s | unchanged (community rule, kept) |
| On-kill recast | cast time (0.5 s) after the killing hit, at 70% | unchanged; counted from the killing impact |
| Target at impact | current target at cast end | current target at impact; re-acquired if it died |
| Caster dies before impact | n/a | the impact is lost (assumption) |

Trace: `python -m tft_set19 fight boards/blue_taric1_ahri2.json boards/red_karthus3.json --seed 19 --timing-profile live`
(saved in `examples/fight_ahri2_vs_karthus3_seed19_live_trace.txt`):

```
6.0000  cast_start     red:Karthus3*  event=mana spend action_unlock_at=6.5 impact_at=6.9
6.5000  action_unlock  red:Karthus3*  cast time over; damage still in flight
6.6667  attack         red:Karthus3*  target=blue:Taric1*        <- attack possible before the Requiem lands
6.9000  impact         red:Karthus3*  target=blue:Taric1*  -> Taric dies; recast starts, resolves at 7.4
```

## Advisor comparison

Command (seed 19, 20,000 trials per plan, per lobby, per profile):

```
python -m tft_set19 advise-timing decisions/midgame_ahri_syndra.json decisions/constructed/hold_vs_roll_karthus2.json decisions/constructed/hold_vs_roll_karthus3.json decisions/constructed/hold_vs_roll_neeko2.json --trials 20000 --seed 19
```

What is held fixed and what is paired:
- **Held fixed:** the shop, gold, boards, bench, plans, opponents, objective (next-fight win probability) and the
  existing tie-break (most gold among plans tied on win).
- **Paired by trial:** shop draws come from the same stream under both profiles (the comparison asserts that
  gold is identical per trial), and crits come from the same combat stream k.
- **Cache:** the fight cache key includes the profile.

The `decisions/constructed/` files are **constructed** fixtures. They are the shipped decision plus a
hold-gold plan (H), against the boards from the Ahri upgrade matchups.

| Scenario | Original recommendation | Live-timing recommendation | Score margin before → after (win pts, paired 95% CI) | Trials | Verdict |
|---|---|---|---|---|---|
| shipped midgame / base vs Karthus 2★ | tie A=B=C on win; most gold C | same | A−B +0.00 [0, 0] → +0.00 [0, 0] | 20,000 (seed 19) | unchanged |
| shipped midgame / Ahri contested vs Karthus 2★ | tie A=B=C; most gold C | same | +0.00 → +0.00 | 20,000 | unchanged |
| constructed hold vs roll / base vs Karthus 2★ | tie H=A=B=C; most gold H | same | +0.00 → +0.00 | 20,000 | unchanged |
| constructed hold vs roll / contested vs Karthus 2★ | tie H=A=B=C; most gold H | same | +0.00 → +0.00 | 20,000 | unchanged |
| constructed hold vs roll / base vs Karthus 3★ | tie H=A=B=C (all lose); most gold H | same | +0.00 → +0.00 | 20,000; also 50,000 at seed 2026 | unchanged, closest |
| constructed hold vs roll / contested vs Karthus 3★ | tie H=A=B=C (all lose); most gold H | same | +0.00 → +0.00 | 20,000; also 50,000 at seed 2026 | unchanged, closest |
| control / base vs Neeko 2★ (no Karthus) | tie H=A=B=C; most gold H | same | +0.00 → +0.00 | 20,000 | unchanged; per-trial results identical |
| control / contested vs Neeko 2★ | tie H=A=B=C; most gold H | same | +0.00 → +0.00 | 20,000 | unchanged; per-trial results identical |

**0 of 8 recommendations changed** (seed 19). The 2 Karthus 3★ lobbies also showed no change at seed 2026 with
50,000 trials. Full outputs are in `examples/advise_timing_*`.

**Does timing reach the score?** Yes. The advisor scores next-fight win probability from simulated fights,
and the live profile changes those fights:
- Against Karthus 3★, every plan's fights last 1.31 to 1.37 s longer on average.
- Against Karthus 2★, fight lengths are unchanged and no trial changed winner.

The win indicator itself never moved in any paired trial. The tie-break (gold) comes from the shop alone, so
timing cannot change it.

**Closest to changing: Karthus 3★.** Every board still loses, but live timing delays his first kill and leaves
more time for blue's damage. Mean Karthus HP left (2,000 trials, `upgrade matchups/ahri_upgrade_vs_karthus3.json`):

| Board | Original | Live |
|---|---|---|
| Ahri 1★ | 928 / 1782 | 727 / 1782 |
| Ahri 2★ | 331 / 1782 | 293 / 1782 |

In 3,000 trials the closest Ahri 2★ fight left Karthus at 185.8 HP; no fight was won. The live delay pushes
his second Requiem from 15.0 s to 15.9 s and its impact to 16.8 s. That gives 2★ Ahri one more auto-attack
window, which is not enough for a fourth cast.
