# First completed-board tournament

Parent simulator commit e08bd12 on claude/component-simulator-v3. The target is one fixed board favored to win against every other archived board. The independent trial unit is a combat seed with both assignments of blue and red. Placement, shop access and lobby survival address a different question.

## Eligible boards

Freeze every combination of one 2-star Taric and one 2-star carry from Ahri, Karthus and Neeko, at the fielded frontline and carry coordinates in the simulator. Give each board exactly one pilot Giant's Belt, pre-equipped on either unit. That yields six completed boards, five opponents per board and fifteen unordered matchups. Each board uses the same 15-gold unit-purchase ceiling. Actual unit costs can be lower. Retain both sides of every matchup, with fixed original holder and positioning against all opponents. Use the native v3 fight path, its patch data and its published timing assumptions. The pilot bonus is a medium-confidence input. Carry-held Belts are a combat setup; the current scripted lobby auto-equips loose Belts to its frontline.

## Data generation

Generate all training fights on 256 seeds starting at 712000 and all validation fights on 128 seeds starting at 812000. Train a small neural matchup predictor on the laptop GPU using direct fight counts. Select weights on validation only. Freeze the model, protocol and archive before running the final test. The certification set uses 1,024 seeds starting at 912000. The held-back seeds test new combat randomness for the same six boards. The 96 held-out lobby starts and stage-survival labels play no role. The deterministic enumeration covers the complete proposed archive; the model learns outcomes and nominates a board from that archive.

## Rule for a winner

For each directional matchup, average the two per-seed win indicators. A resolved draw is zero wins. A timeout or unsupported fight blocks championship certification pending resolution. With m=N(N-1) directional matchups and n independent seed blocks, use the simultaneous two-sided Hoeffding radius sqrt(log(2m/0.05)/(2n)), clipping each interval to [0,1]. This bound needs only the counts because each seed's paired average is in [0,1]. It does not assume the two side assignments of a seed are independent. A board qualifies if every opponent-specific lower bound is strictly above one half. Separately recognize a perfect observed sweep only if it wins every single fight against every opponent. If each contender has an opponent whose upper bound is at or below one half, report that all contenders were ruled out. Otherwise publish the inconclusive matchup(s) or incomplete coverage. One loss in a high-average board's opponent table can matter more than many easy wins.

Compare the neural nomination with direct combat and an empirical frequency baseline from training. Show worst opponent, direction-specific counts, coverage and uncertainty. Retain the result even if the model is beaten by the table lookup or if no board qualifies. The protocol establishes evidence only for this declared simulator profile.
