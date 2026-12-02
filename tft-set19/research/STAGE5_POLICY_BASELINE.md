# Spending now or at 5-1

The coach starts at 4-5 on 24 HP with an Ahri pair. Compare three plans on seeds 0 through 255 in each published calendar fixture. Each seed plays all three plans under the same starting conditions and opponent policies. Each plan fields the same way and buys wanted offers when affordable. The plans differ only in which round permits paid refreshes. Both rolling plans stop at the upgrade or when another refresh would take gold below 10.

| Fixture | Roll at 4-5 | Save, roll at 5-1 | Free shops only |
|---|---:|---:|---:|
| Contested | 23/256 (9.0%) | 11/256 (4.3%) | 4/256 (1.6%) |
| Uncontested | 24/256 (9.4%) | 14/256 (5.5%) | 4/256 (1.6%) |

The metric counts a coach alive at entry to 6-1 or winning the lobby earlier. There were zero early coach wins. Surviving seats have an unfinished final placement. All 1,536 simulated lobbies passed round-end copy accounting.

In the contested fixture, the early roll alone survived on 16 seeds and the delayed roll alone on four. In the uncontested fixture, the corresponding counts were 16 and six. The two fixtures also change opponent holdings and strategy, so compare the spending plans within each row.

On Claude's uncontested seed 31, rolling at either 4-5 or 5-1 found the upgrade after ten paid refreshes. Both plans survived with 11 HP. Delaying left 109 gold versus 98 with early spending. With free shops only, the coach went out fourth at 5-2 with 73 gold. This example shows the price of waiting can vary with the fights faced before 5-1.

The two constructed Ahri starts use the restricted fielded roster, scenario-supplied PvE and selection rewards and inert items. The benchmark measures policy performance under those assumptions. For the next test, vary starting HP, gold, pairs, opponent boards and contest pressure before judging whether a coach can recognize when to wait.

```sh
python -m tft_set19.stage5_benchmark --seeds 256 --csv stage5_runs.csv
```
