# Buying an Ahri upgrade from 4-5 to 4-7

This benchmark starts the coach at level 8 with 30 gold, 40 HP and an Ahri pair in the existing eight-seat fixture. It plays the two fights at 4-5 and 4-6. Each of 256 seeds (0 through 255) plays all four policy combinations. Only the coach strategy and seat 6's policy change across runs with the same seed.

| Seat 6 | Coach plan | Bought Ahri 2★ by last fight | Mean final HP | Mean final gold |
|---|---|---:|---:|---:|
| Holds | Free shops | 6.6% | 26.29 | 47.76 |
| Holds | Roll to 10 | 59.0% | 32.42 | 28.68 |
| Contests | Free shops | 6.2% | 25.34 | 47.73 |
| Contests | Roll to 10 | 58.2% | 31.50 | 28.56 |

Both coach plans buy a wanted offer when affordable. Only the rolling coach pays for refreshes on 4-5. It stops once it completes the upgrade or another refresh would take it below 10 gold. A purchase can take it below 10. The upgrade metric counts a purchase that produced a 2★ Ahri before combat, including when the seat would subsequently be eliminated. HP and gold are measured after 4-6 settlement at the 4-7 cutoff.

Seat 6 starts with its own pair in both cases. Its contest policy buys and refreshes, while its hold policy retains the opening units and receives normal free shops. With the coach rolling, activating seat 6's policy reduced upgrades by a net two across 256 paired seeds and reduced mean HP by 0.92. This compares whole policies, so both changes in shops and changes in fights can contribute. The seed-115 single-purchase replay in the lobby notes isolates one contested copy.

In the actively contested fixture, rolling gained 6.16 mean HP and spent 19.17 more net gold than relying on free shops at the cutoff. The later value of that gold is precisely what the stage 5 extension needs to measure. These are simulated outcomes on one constructed lobby with restricted combat lineups.

Run from `tft-set19/`. The optional CSV has one row per seed and policy combination.

```sh
python -m tft_set19.lobby_benchmark --seed-start 0 --seeds 256 --csv policy_runs.csv
```
