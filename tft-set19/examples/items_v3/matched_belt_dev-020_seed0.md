# Matched Belt replay: dev-020.json, seed 0

Coach plan `keep_later` with DA_Karthus19. Both games give the coach one pilot Giant's Belt at the start and equip it identically (auto-equip to DA_Taric19 1* at 4-5). Only the combat bonus differs: `belt-v3` +150 HP, `belt-v3-inert` none. The Belt first fights at 4-5.

- Holder's starting HP in the first affected fight: 850 vs 700.
- First affected fight: 4-5 against seat 3 (combat seed 0, trial 0). Every action through that round is identical (True); the first differing action is #100 at 4-7.
- First observable difference: trace event 12 at t=1.4286: `{"t": 1.4286, "kind": "damage", "actor": "red:Neeko2*", "target": "blue:Taric1*", "source": "attack", "damage_type": "physical", "raw": 63.0, "post": 45.0, "absorbed": 0.0, "hp_after": 805.0}` vs `{"t": 1.4286, "kind": "damage", "actor": "red:Neeko2*", "target": "blue:Taric1*", "source": "attack", "damage_type": "physical", "raw": 63.0, "post": 45.0, "absorbed": 0.0, "hp_after": 655.0}`.
- First difference in what happens (ignoring HP numbers): event 116: `{"t": 10.0, "kind": "cast_start", "actor": "blue:Taric1*", "ability": "Good Reverberations", "resolves_at": 10.5, "mana_after": 1.146}` vs `{"t": 10.0, "kind": "death", "actor": "blue:Taric1*", "killed_by": "red:Neeko2*", "source": "attack"}`.
- `belt-v3`: coach wins after 18.67 s (elimination); coach HP after the round 44; at the end: alive with 18 HP.
- `belt-v3-inert`: opponent wins after 21.50 s (elimination); coach HP after the round 35; at the end: eliminated, place 5.
- Both games replay identically from their action logs: True.

```sh
python -m tft_set19.items_v3 replay
```
