# K/DA at three stars in patch 19.1

On development seeds 983000–983031, the existing eight-seat policy comparison reached an unsupported K/DA three-star board in 11 of 256 paired lobbies. This opt-in experiment tests how the unknown second mana-cost reduction affects those outcomes. The frozen `flex-v2-board` profile still refuses a three-star K/DA board by default.

## Evidence and assumptions

Riot describes the recipients as K/DA members, counts their total star level, and specifies a trigger at combat start and after eight seconds. The patch-specific TFT Ninja transcription of build `19.1.0.6056524` lists the first song as “Abilities cost 10% less Mana.” The numeric value is a build transcription. The named sources do not specify how the second trigger combines with the first. [Riot's Prismatic Tour support page](https://support.riotgames.com/en-us/tft/events/teamfight-tactics-prismatic-tour-chapter-i) · [Build-specific K/DA trait record](https://tft.ninja/sets/19/traits/k-da)

At combat start, a 30-mana Ahri has a 27-mana threshold and a 40-mana Neeko has a 36-mana threshold. Each experimental mode uses the same member-only effect. At eight seconds, `refresh` keeps the original discount, `additive` applies another 10% of base cost, and `multiplicative` applies 10% of the already discounted cost. Ahri's thresholds are 27, 24, and 24.3, respectively. Fractional precision, retaining accumulated mana, and processing the song before other simultaneous events are assumptions. The engine counts each champion at its highest fielded star level as in its existing trait resolver. Higher tiers, quests and unrelated unsupported effects keep their existing refusal behavior.

## Training labels

In `agreement` mode a fight settles only when the three modeled variants agree on the winner and the surviving star levels on both teams. When they disagree, the lobby stops before assigning round damage or ranks from that fight. The diagnostic trace and duration use the refresh replay, identified explicitly, and the record gives all three durations and surviving star lists. Agreement is conditional on the three modeled interpretations and their shared assumptions.

For example, raise the blue Taric in `examples/full_board/boards/kda_three.json` to 3★ and play it against `six_front_wall.json` on seed 15. All three variants give red the win. The refresh arm leaves five red units alive and the stacking arms leave six. Agreement mode declines to settle that fight.

| Focal policy comparison through 5-1 | Comparable pairs | Refused pairs | Candidate survives when holding loses | Candidate loses when holding survives |
|---|---:|---:|---:|---:|
| Frozen profile | 245 | 11 | 6 | 0 |
| Each individual K/DA variant | 256 | 0 | 9 | 0 |
| Agreement across variants | 254 | 2 | 8 | 0 |

Each policy plays each of eight starting seats for 32 development seeds. All survival gains occur in seat 5. In agreement mode the unresolved lobbies are seed 983012, seat 5 (4-6 ghost fight) and seed 983026, seat 5 (4-5). Forty-eight comparable pairs have equal final ranks and 206 still have uncertain rank differences. These figures describe one development fixture and horizon.

```bash
python -m tft_set19.kda_three examples/full_board/boards/kda_three.json examples/full_board/boards/six_front_wall.json --seed 19 --variant additive --trace
python -m tft_set19.seat_comparison lobbies/full_board_dev_4-5_to_5-1.json --candidate seat6_ahri_contest --first-seed 983000 --seeds 32 --workers 4 --stop-before 5-1 --experimental-kda-three agreement --json kda-pairs.json
```
