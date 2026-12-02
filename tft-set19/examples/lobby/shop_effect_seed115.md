```
Shop effect | seed 115 | coach seat 0 | counterfactual: seat 6 does not buy DA_19_Ahri (log action 6, 4-5); every other action is identical.
Coach shop draws compared (same random stream in both runs): 9
The unbought copy returns to the pool when that seat's shop is redrawn at the round start after 4-5 (ledger #111).
First coach shop that changes: 4-7 free draw #0 (after log action 91)
  with the purchase   : ['DA_Kayn19', 'DA_Graves19', 'DA_Jax19', 'DA_Lux19', 'DA_Aurora19']
  without the purchase: ['DA_Kayn19', 'DA_Graves19', 'DA_Jax19', 'DA_Lux19', 'DA_19_Ahri']
  slots changed (0-based): [4]
  pool just before that draw differs only in: {'DA_19_Ahri': {'with_purchase': 4, 'without': 5}}
Pool difference at the end: {'DA_Aurora19': {'with_purchase': 9, 'without': 10}} (the coach's changed slot now reserves a different copy)
```
