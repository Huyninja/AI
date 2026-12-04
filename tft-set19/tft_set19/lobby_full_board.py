"""Opt-in full-board PvP combat for the eight-seat lobby (fixture key ``"combat_mode": "full_board"``).

``lobby.Lobby`` fields at most a Taric and one carry on fixed hexes and fights them in the small combat engine.
``FullBoardLobby`` keeps every other part of the lobby (planning rotation, shops, shared pool, pairings, HP,
streaks, gold, eliminations, economy, save and restore) and changes only what reaches combat:

* **Holdings to boards.** Each seat's fielded holdings (champion, star, an equipped pilot Belt) sit on hexes of its
  own side, in its own frame (row 1 = front row, columns 1-7). The *formation* is that hex list. It is kept beside
  the holdings and reconciled with them after every action, so copies live only in the holdings (the shared-pool
  accounting in ``lobby.py`` is unchanged) and a formation can never hold a unit the seat does not own.
* **Combat.** Each PvP pairing is fought by ``full_board.fight`` (``four_unit_v2.fight`` with full-board legality,
  profile ``flex-v2-board`` by default) on two board documents built from those formations, with the seat's level.
  Each document is written in its owner's frame; the resolver mirrors the red side once (``to_global``), so the lobby
  never mirrors anything itself.
* **Settlement.** Winners, survivors' star levels, HP, streaks and win gold go through ``Lobby._apply_result`` and
  ``Lobby._resolve_round`` as in every lobby.
* **Refusal.** Before the hold that would end planning, every fight of the round is resolved. If any pairing has no
  settled outcome (``unsupported``, ``unresolved`` or ``assumption_dependent``, an illegal board, or an equipped item
  the resolver does not model), the hold is refused with ``CombatRefused`` naming each reason, and nothing changes:
  no seat's HP, gold, streak, placement, formation or elimination, and the hold itself is not logged.

``lobby.py`` is not edited: it is part of the v2 combat profile fingerprint (``four_unit_v2.SOURCES``) and of the
coach-data manifests, and every legacy fixture, frozen start and public replay keeps its exact output.

``python -m tft_set19.lobby_full_board replay`` plays the development fixture's 4-5 round from a recorded coach
action list, prints the four fights and the settlement, cross-checks each fight against the standalone resolver,
and prints the coach's next planning observation.

``python -m tft_set19.lobby_full_board calendar`` plays a calendar fixture (4-5 and 4-6 PvP, the 4-7 PvE/loot step from
labelled scenario outcomes) to the coach's first 5-1 planning turn and prints a round audit: pairings and ghosts,
standalone cross-checks, eliminations and released copies, HP/gold/level/XP, Belt holders, and restore checks. It is a
finite development slice with scripted opponents, not a full match.

``calendar --fixture lobbies/full_board_dev_4-5_to_5-5.json`` continues the same seats through 5-1, 5-2 and 5-3 PvP and
the 5-4 selection round, and stops at the coach's first 5-5 planning turn (or at the start of 5-5 planning if the coach
is out). The 5-4 picks are a labelled scenario (supported champions and the pilot Belt), not a live Set 19 carousel: the
base lobby's selection settlement grants them lowest HP first, with no income or shop on entry, and the next planning
round's income and shop come once. A refused PvP round stops the run with its reasons and keeps every earlier result.
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import four_unit_v2 as V
from . import full_board as FB
from . import kda_three as KDA
from . import lobby as L
from . import lobby_armor as ARMOR
from . import lobby_balance as BALANCE
from . import opponent_positioning as OP
from . import selection_draft as DRAFT
from .four_unit import BELT, BoardError
from .scenario import deep_merge

ROOT = L.ROOT
FIXTURE = ROOT / "lobbies" / "full_board_dev_4-5.json"
CALENDAR_FIXTURE = ROOT / "lobbies" / "full_board_dev_4-5_to_5-1.json"
OUT = ROOT / "examples" / "lobby_full_board"
CALENDAR_OUT = ROOT / "examples" / "lobby_full_board_calendar"
COMBAT_MODE = "full_board"
ROWS, COLS = 4, 7
SETTLED = ("blue", "red", "draw")
SAVE_KEY = "full_board"
# Hex preference for ``field``: Tanks fill the front row from the centre, everyone else the back row from the centre.
_CENTRE = (4, 3, 5, 2, 6, 1, 7)
FRONT_FIRST = [(r, c) for r in (1, 2, 3, 4) for c in _CENTRE]
BACK_FIRST = [(r, c) for r in (4, 3, 2, 1) for c in _CENTRE]


def _is_int(v: Any) -> bool:
    """A JSON integer: ``bool`` (``true`` == 1) and floats (``1.0``) are not indices, stars or coordinates."""
    return type(v) is int


def _is_hex(v: Any) -> bool:
    return type(v) is list and len(v) == 2 and all(_is_int(x) for x in v)


INT_KEYS = ("index", "slot", "star")
HEX_KEYS = ("hex", "from")


def action_type_errors(action: Any) -> list[str]:
    """Why a public action is not well-formed JSON for this lobby (empty when it is)."""
    if not isinstance(action, dict) or not isinstance(action.get("type"), str):
        return [f"an action is an object with a string \"type\", got {action!r}"]
    errs = [f"{k} must be a JSON integer, got {action[k]!r}" for k in INT_KEYS if k in action and not _is_int(action[k])]
    errs += [f"{k} must be [row, col] JSON integers, got {action[k]!r}" for k in HEX_KEYS
             if k in action and action[k] is not None and not _is_hex(action[k])]
    return errs


class CombatRefused(L.LobbyError):
    """The round cannot be settled; ``record`` names every pairing's reason. Nothing was changed."""

    def __init__(self, record: dict[str, Any]):
        self.record = record
        reasons = "; ".join(f"{f['label']}: {f['reason']}" for f in record["fights"] if f.get("reason"))
        super().__init__(f"{record['stage']}: combat refused, no seat changed ({reasons})")


@dataclass
class FullBoardSpec(L.LobbySpec):
    formations0: dict[int, list[dict[str, Any]]] = dataclasses.field(default_factory=dict)
    combat_profile: str = FB.PROFILE
    positioning: dict[str, Any] | None = None  # opt-in opponent positioning behaviours (opponent_positioning.py)
    kda_three: str | None = None
    formation_actions: str = "default_hex"
    drafts: dict[str, list[dict[str, Any]]] = dataclasses.field(default_factory=dict)
    xayah_floor: str | None = None
    player_damage: str | None = None


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

def _merged_doc(path: Path, patch: dict[str, Any] | None) -> dict[str, Any]:
    """The fixture as ``load_lobby`` sees it after a patch (seat patches merged per seat)."""
    doc = json.loads(path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8"))
    patch = copy.deepcopy(patch or {})
    seats_patch = patch.pop("seats", None)
    if patch:
        doc = deep_merge(doc, patch)
    for k, sp in (seats_patch or {}).items():
        doc["seats"][int(k)] = deep_merge(doc["seats"][int(k)], sp)
    return doc


def load_full_board_lobby(path: str | Path = FIXTURE, patch: dict[str, Any] | None = None, *,
                          expected_sha256: str | None = None) -> FullBoardSpec:
    """``lobby.load_lobby`` plus the formation of every seat (its board holdings' hexes)."""
    p = Path(path).resolve()
    doc = _merged_doc(p, patch)
    if doc.get("combat_mode") != COMBAT_MODE:
        raise L.LobbyError(f"{p.name}: a full-board lobby declares \"combat_mode\": \"{COMBAT_MODE}\"")
    if doc.get("field_mode", "auto_lineup") != "auto_lineup":
        raise L.LobbyError(f"{p.name}: the full-board mode fields from holdings itself (no field_mode)")
    profile = doc.get("combat_profile", FB.PROFILE)
    try:
        profile = BALANCE.select(profile, doc.get("balance"))
    except BALANCE.BalanceError as exc:
        raise L.LobbyError(str(exc)) from exc
    if profile not in V.profile_names() or V.profile(profile).get("board_legality") is None:
        raise L.LobbyError(f"{p.name}: combat_profile {profile!r} is not a full-board profile")
    song = doc.get("experimental_kda_three")
    if song is not None and (type(song) is not str or song not in KDA.MODES or profile not in BALANCE.BOARD_PROFILES):
        raise L.LobbyError(f"{p.name}: experimental_kda_three needs {FB.PROFILE} and one of {KDA.MODES}")
    floor = doc.get("experimental_xayah_floor")
    if floor is not None and (type(floor) is not str or floor not in ARMOR.MODES or profile not in BALANCE.BOARD_PROFILES):
        raise L.LobbyError(f"{p.name}: experimental_xayah_floor needs {FB.PROFILE} and one of {ARMOR.MODES}")
    formation_actions = doc.get("formation_actions", "default_hex")
    if formation_actions not in ("default_hex", "all_hexes"):
        raise L.LobbyError(f"{p.name}: formation_actions must be default_hex or all_hexes")
    for s in doc["seats"]:
        for k, h in enumerate(s.get("holdings") or []):
            bad = [f"{f}={h[f]!r}" for f in ("star", "count", "items", "row", "col") if f in h and not _is_int(h[f])]
            if bad:
                raise L.LobbyError(f"seat {s.get('seat')} holdings[{k}]: {', '.join(bad)} must be JSON integers")
    base = L.load_lobby(p, patch, expected_sha256=expected_sha256)
    formations: dict[int, list[dict[str, Any]]] = {}
    for s in doc["seats"]:
        i, seen, rows = s["seat"], set(), []
        for k, h in enumerate(s["holdings"]):
            if h.get("location") != "board":
                if "row" in h or "col" in h:
                    raise L.LobbyError(f"seat {i} holdings[{k}]: a bench unit has no hex")
                continue
            if int(h.get("count", 1)) != 1:
                raise L.LobbyError(f"seat {i} holdings[{k}]: give each fielded unit its own entry and hex")
            r, c = h.get("row"), h.get("col")
            if not (_is_int(r) and _is_int(c) and 1 <= r <= ROWS and 1 <= c <= COLS):
                raise L.LobbyError(f"seat {i} holdings[{k}]: a fielded unit needs row 1-{ROWS} and col 1-{COLS} "
                                   f"(its own side, row 1 = front), got row {r!r}, col {c!r}")
            if (r, c) in seen:
                raise L.LobbyError(f"seat {i}: two fielded units on row {r} col {c}")
            seen.add((r, c))
            rows.append({"champion": h["champion"], "star": int(h["star"]), "items": int(h.get("items", 0) or 0),
                         "row": r, "col": c})
        formations[i] = rows
    positioning = None
    if doc.get("opponent_positioning") is not None:
        scripted = [s["seat"] for s in doc["seats"] if s.get("policy") is not None]
        try:
            positioning = OP.validate(doc["opponent_positioning"], scripted)
        except OP.PositioningConfigError as exc:
            raise L.LobbyError(f"{p.name}: {exc}") from exc
    fields = {f.name: getattr(base, f.name) for f in dataclasses.fields(L.LobbySpec)}
    damage = doc.get("player_damage")
    if damage is not None:
        if damage != BALANCE.FLAT_SURVIVORS:
            raise L.LobbyError(f"{p.name}: unknown player_damage mode {damage!r}")
        fields["rules"] = {**base.rules, "unit_damage_by_star": {"1": 1, "2": 1, "3": 1}}
        fields["rule_status"] = {**base.rule_status, "unit_damage_by_star": "historical_carry_forward"}
    fields["field_mode"] = "fielded"
    drafts = DRAFT.configured(base)
    if drafts:
        # The base calendar enters decision-bearing phases without awarding selection income.
        fields["calendar"] = [dataclasses.replace(r, planning=True) if r.stage in drafts else r for r in base.calendar]
    return FullBoardSpec(**fields, formations0=formations, combat_profile=profile, positioning=positioning,
                         kda_three=song, formation_actions=formation_actions, drafts=drafts, xayah_floor=floor,
                         player_damage=damage)


# ---------------------------------------------------------------------------
# Lobby
# ---------------------------------------------------------------------------

def _key(u: dict[str, Any]) -> tuple[str, int, int]:
    return (u["champion"], u["star"], u["items"])


class FullBoardLobby(L.Lobby):
    IDENTIFYING = {**L.Lobby.IDENTIFYING, "field": ("index", "hex"), "move": ("index", "hex"), "swap": ("index", "hex"),
                   "pick": ("slot",)}

    def __init__(self, spec: FullBoardSpec, seed: int = 19, **kw: Any):
        if not isinstance(spec, FullBoardSpec):
            raise L.LobbyError("FullBoardLobby needs a spec from load_full_board_lobby")
        self.formations: dict[int, list[dict[str, Any]]] = copy.deepcopy(spec.formations0)
        self.profile_name = spec.combat_profile
        rec, units, _, _ = V.fight_inputs(spec.combat_profile)
        self.balance_stamp = BALANCE.stamp(self.profile_name)
        self.dated_profile_sha256 = rec["sha256"] if self.balance_stamp else None
        self.fieldable = tuple(rec["roster"])
        self.roles = {c: units[c].role_category for c in self.fieldable}
        self._planned: dict[str, Any] | None = None
        self._defer_equip = False
        super().__init__(spec, seed, **kw)
        self.behaviors: dict[int, str] = {}
        if spec.positioning is not None:
            self.behaviors = OP.assign(spec.positioning, sorted(self.policies), L._seed_int)
            for i, b in self.behaviors.items():
                self.policies[i] = OP.PositioningPolicy(self.policies[i], b, self._own_history(i), self.roles)
        if spec.drafts:
            self.policies = {i: DRAFT.WithSelection(p) for i, p in self.policies.items()}
        for i in range(8):
            self._reconcile(i)
            errs = self.formation_errors(i)
            if errs:
                raise L.LobbyError(f"seat {i}: " + "; ".join(errs))

    def _own_history(self, seat: int) -> Callable[[], list[dict[str, Any]]]:
        """The seat's own prior actions (its command history), as copies: what a positioning behaviour may read."""
        return lambda: [copy.deepcopy(a) for a in self.actions if a["seat"] == seat]

    # ---- formation <-> holdings ---------------------------------------------
    def _board_units(self, seat: int) -> list[dict[str, Any]]:
        return [{"champion": self.ids[u[0]], "star": u[1], "items": u[3]}
                for u in self.sessions[seat].units if u[2] == "board"]

    def formation_errors(self, seat: int) -> list[str]:
        """Empty when the formation and the seat's board holdings are the same multiset, on distinct legal hexes."""
        typed = [e for e in self.formations[seat] if not (
            isinstance(e, dict) and set(e) == {"champion", "star", "items", "row", "col"}
            and isinstance(e["champion"], str) and all(_is_int(e[k]) for k in ("star", "items", "row", "col")))]
        if typed:
            return [f"formation entries need champion (string) and JSON-integer star, items, row, col: {typed}"]
        a = sorted(_key(u) for u in self.formations[seat])
        b = sorted(_key(u) for u in self._board_units(seat)) if self.alive[seat] else []
        errs = [] if a == b else [f"formation {a} != board holdings {b}"]
        hexes = [(u["row"], u["col"]) for u in self.formations[seat]]
        if len(set(hexes)) != len(hexes):
            errs.append("two fielded units share a hex")
        if any(not (1 <= r <= ROWS and 1 <= c <= COLS) for r, c in hexes):
            errs.append("a fielded unit is off its side of the board")
        return errs

    def _free_hexes(self, seat: int, order: list[tuple[int, int]]) -> list[tuple[int, int]]:
        taken = {(u["row"], u["col"]) for u in self.formations[seat]}
        return [h for h in order if h not in taken]

    def _preferred(self, champion: str) -> list[tuple[int, int]]:
        return FRONT_FIRST if self.roles.get(champion) == "Tank" else BACK_FIRST

    def _reconcile(self, seat: int) -> None:
        """Keep every formation entry that still matches a board holding (in order); a board holding with no entry
        (a combine on the board) takes the first hex released by its champion, else its role's first free hex."""
        left = self._board_units(seat) if self.alive[seat] else []
        kept, released = [], []
        for e in self.formations[seat]:
            m = next((u for u in left if _key(u) == _key(e)), None)
            if m is None:
                released.append(e)
                continue
            left.remove(m)
            kept.append(e)
        self.formations[seat] = kept
        for u in left:
            own = [(e["row"], e["col"]) for e in released if e["champion"] == u["champion"]]
            hx = (self._free_hexes(seat, own) or self._free_hexes(seat, self._preferred(u["champion"])))[0]
            kept.append({**u, "row": hx[0], "col": hx[1]})

    def _units(self, seat: int) -> list[dict[str, Any]]:
        """Board units carry their hex and are ordered by it (row, col): the index in a board action is unambiguous
        even for identical copies. Bench units are ordered as in lobby.py."""
        board = [{"champion": e["champion"], "star": e["star"], "location": "board", "items": e["items"],
                  "hex": [e["row"], e["col"]]} for e in sorted(self.formations[seat], key=lambda e: (e["row"], e["col"]))]
        bench = sorted(({"champion": self.ids[u[0]], "star": u[1], "location": "bench", "items": u[3]}
                        for u in self.sessions[seat].units if u[2] == "bench"),
                       key=lambda u: (u["champion"], -u["star"]))
        return board + bench

    def _entry(self, seat: int, index: int) -> dict[str, Any]:
        return sorted(self.formations[seat], key=lambda e: (e["row"], e["col"]))[index]

    def _session_unit(self, seat: int, e: dict[str, Any], loc: str) -> list:
        return next(u for u in self.sessions[seat].units
                    if (self.ids[u[0]], u[1], u[2], u[3]) == (e["champion"], e["star"], loc, e["items"]))

    # ---- what fights -----------------------------------------------------------
    def lineup(self, seat: int) -> list[dict[str, Any]]:
        return [{"champion": e["champion"], "star": e["star"], "row": e["row"], "col": e["col"], **self._bonus(e)}
                for e in sorted(self.formations[seat], key=lambda e: (e["row"], e["col"]))]

    def _bonus(self, unit: dict[str, Any]) -> dict[str, Any]:
        prof = self.spec.item_profile
        if not unit.get("items"):
            return {}
        if prof is None:
            return {"item": "unmodelled"}
        return {"item": prof["component"], "bonus_hp": prof["bonus"].get("hp", 0)}

    def board_doc(self, seat: int, name: str) -> dict[str, Any]:
        """The seat's fielded board as a full-board document, in the seat's own frame."""
        units = []
        for e in sorted(self.formations[seat], key=lambda e: (e["row"], e["col"])):
            d = {"champion": e["champion"], "star": e["star"], "row": e["row"], "col": e["col"],
                 "slot": f"{e['champion']}@r{e['row']}c{e['col']}"}
            if e["items"]:
                d["item"] = self._item_name(e)
            units.append(d)
        return {"name": name, "level": self.sessions[seat].level, "units": units}

    def _item_name(self, e: dict[str, Any]) -> str:
        prof = self.spec.item_profile
        belt_hp = V._snapshot()["belt"]["bonus"]["hp"]
        if prof is None or prof["component"] != BELT or prof["bonus"].get("hp") != belt_hp or e["items"] != 1:
            return "unmodelled"
        return BELT

    # ---- actions ----------------------------------------------------------------
    def _begin_planning(self):
        if self.stage in self.spec.drafts:
            DRAFT.open_draft(self, self.spec.drafts[self.stage])
        else:
            super()._begin_planning()

    def acting_seat(self):
        if self.phase == "selection":
            return self.turn_order[self.turn_idx] if self.turn_idx < len(self.turn_order) else None
        return super().acting_seat()

    def legal_actions(self, seat):
        if self.phase == "selection":
            return DRAFT.choices(self, seat) if seat == self.acting_seat() else []
        return super().legal_actions(seat)

    def observation(self, seat):
        obs = super().observation(seat)
        if self.phase == "selection":
            obs["selection"] = DRAFT.public_view(self)
        return obs

    def _field_actions(self, seat: int, snap: dict[str, Any]) -> list[dict[str, Any]]:
        s = self.sessions[seat]
        acts = []
        board = snap["board"]
        all_hexes = self.spec.formation_actions == "all_hexes"
        for k, u in enumerate(snap["bench"]):
            c = u["champion"]
            if c not in self.fieldable:
                continue
            if len(board) < s.level:
                free_for_unit = self._free_hexes(seat, self._preferred(c))
                if not all_hexes:
                    free_for_unit = free_for_unit[:1]
                for hx in free_for_unit:
                    acts.append({"type": "field", "index": k, "champion": c, "star": u["star"], "hex": list(hx),
                                 "replaces": None})
            if len(board) >= s.level or all_hexes:
                for b in board:
                    acts.append({"type": "field", "index": k, "champion": c, "star": u["star"], "hex": b["hex"],
                                 "replaces": {"champion": b["champion"], "star": b["star"]}})
        if s.bench_free >= 1:
            for k, u in enumerate(board):
                acts.append({"type": "bench", "index": k, "champion": u["champion"], "star": u["star"]})
        free = self._free_hexes(seat, [(r, c) for r in range(1, ROWS + 1) for c in range(1, COLS + 1)])
        for k, u in enumerate(board):
            for hx in free:
                acts.append({"type": "move", "index": k, "champion": u["champion"], "star": u["star"],
                             "from": u["hex"], "hex": list(hx)})
        if all_hexes:
            for k, u in enumerate(board):
                for other in board[k + 1:]:
                    if _key(u) != _key(other):
                        acts.append({"type": "swap", "index": k, "champion": u["champion"], "star": u["star"],
                                     "from": u["hex"], "hex": other["hex"]})
        return acts

    def _equip_actions(self, seat: int, snap: dict[str, Any]) -> list[dict[str, Any]]:
        prof = self.spec.item_profile
        if not prof or prof["component"] not in self.items[seat] or self._holder(seat) is not None:
            return []
        return [{"type": "equip", "location": loc, "index": k, "champion": u["champion"], "star": u["star"],
                 "item": prof["component"]}
                for loc in ("board", "bench") for k, u in enumerate(snap[loc])
                if u["champion"] in self.fieldable and not u["items"]]

    def _match(self, seat: int, action: dict[str, Any]) -> dict[str, Any]:
        """``Lobby._match`` after a type check: Python's ``True == 1`` and ``1.0 == 1`` must not select an action."""
        errs = action_type_errors(action)
        if errs:
            raise L.LobbyError(f"seat {seat}: malformed action {action!r} at {self.stage}: " + "; ".join(errs))
        return super()._match(seat, action)

    def _maybe_auto_equip(self) -> None:
        """As in ``lobby.py`` with Tank as the frontline role. Deferred while a board sale is half-applied (the
        holdings have lost the unit but the formation still has its hex): the sale reconciles the formation and then
        runs it once, so a component returned by a sold holder is equipped at most once."""
        prof = self.spec.item_profile
        if self._defer_equip or not prof or prof.get("auto_equip") != "fielded_frontline" or self.phase != "planning":
            return
        seat = self.acting_seat()
        if seat is None:
            return
        for a in self._equip_actions(seat, self.snapshot(seat)):
            if a["location"] == "board" and self.roles.get(a["champion"]) == "Tank":
                self._equip(seat, a, auto=True)
                return

    def _equip(self, seat: int, action: dict[str, Any], *, auto: bool = False) -> None:
        a = self._match(seat, action)  # before any lookup: a malformed index changes nothing
        e = self._entry(seat, a["index"]) if a["location"] == "board" else None
        super()._equip(seat, action, auto=auto)
        if e is not None:
            e["items"] = 1
        self._reconcile(seat)

    def step(self, action: dict[str, Any], seat: int | None = None) -> None:
        seat = self.acting_seat() if seat is None else seat
        if self.phase == "selection":
            if (not isinstance(action, dict) or action.get("stage", self.stage) != self.stage
                    or type(action.get("seat", seat)) is not int or action.get("seat", seat) != seat):
                raise L.LobbyError("selection action must match the current round and seat")
            DRAFT.apply(self, seat, {k: v for k, v in action.items() if k not in ("stage", "seat")})
            return
        if self.phase != "planning" or seat != self.acting_seat():
            raise L.LobbyError(f"seat {seat} cannot act now (acting: {self.acting_seat()}, phase {self.phase})")
        errs = action_type_errors(action)
        if errs:
            raise L.LobbyError(f"seat {seat}: malformed action {action!r} at {self.stage}: " + "; ".join(errs))
        t = action.get("type")
        if t in ("field", "bench", "move", "swap"):
            return self._step_board(seat, action)
        if t == "hold" and len(self.turn_order) == 1 and self.round_spec.type == "pvp":
            self._match(seat, action)
            plan = self.plan_fights()
            if plan["refused"]:
                raise CombatRefused(plan)
            self._planned = plan
        drop = None
        if t == "sell" and action.get("location") == "board":
            drop = self._entry(seat, self._match(seat, action)["index"])
        self._defer_equip = drop is not None
        try:
            super().step(action, seat)
        finally:
            self._planned = None
            self._defer_equip = False
        if drop is not None:  # exactly the sold unit's hex (by identity: identical copies keep their own hexes)
            self.formations[seat] = [e for e in self.formations[seat] if e is not drop]
        self._reconcile(seat)
        if drop is not None:
            self._maybe_auto_equip()

    def _step_board(self, seat: int, action: dict[str, Any]) -> None:
        a = self._match(seat, action)
        self.planning_actions[seat] += 1
        if self.planning_actions[seat] > L.MAX_ACTIONS_PER_PLANNING:
            raise L.LobbyError(f"seat {seat} exceeded {L.MAX_ACTIONS_PER_PLANNING} actions in one planning phase")
        s, t = self.sessions[seat], a["type"]
        if t == "field":
            full = next(x for x in self.legal_actions(seat) if x["type"] == "field" and x["index"] == a["index"]
                        and x["hex"] == a["hex"])
            pos = self._unit_pos(seat, "bench", a["index"])
            u = s.units[pos]
            out = None
            if full["replaces"] is not None:
                out = next(e for e in self.formations[seat] if [e["row"], e["col"]] == a["hex"])
                self._session_unit(seat, out, "board")[2] = "bench"
                self.formations[seat].remove(out)
            else:
                s.bench_free += 1
            u[2] = "board"
            self.formations[seat].append({"champion": self.ids[u[0]], "star": u[1], "items": u[3],
                                          "row": a["hex"][0], "col": a["hex"][1]})
            self.actions.append({"stage": self.stage, "seat": seat, **a, "champion": self.ids[u[0]], "star": u[1]})
            self._log(seat, "planning", "field", champion=self.ids[u[0]], star=u[1], hex=list(a["hex"]),
                      replaced=None if out is None else {"champion": out["champion"], "star": out["star"]})
        elif t == "bench":
            e = self._entry(seat, a["index"])
            self._session_unit(seat, e, "board")[2] = "bench"
            s.bench_free -= 1
            self.formations[seat].remove(e)
            self.actions.append({"stage": self.stage, "seat": seat, **a, "champion": e["champion"], "star": e["star"]})
            self._log(seat, "planning", "bench", champion=e["champion"], star=e["star"], hex=[e["row"], e["col"]])
        else:  # move to an empty hex or exchange two occupied hexes
            e = self._entry(seat, a["index"])
            old = [e["row"], e["col"]]
            exchanged = {}
            if t == "swap":
                other = next(p for p in self.formations[seat] if [p["row"], p["col"]] == a["hex"])
                other["row"], other["col"] = old
                exchanged = {"other": {"champion": other["champion"], "star": other["star"], "items": other["items"]}}
            e["row"], e["col"] = a["hex"]
            self.actions.append({"stage": self.stage, "seat": seat, **a, "champion": e["champion"], "star": e["star"]})
            self._log(seat, "planning", t, champion=e["champion"], star=e["star"], hex=[old, list(a["hex"])], **exchanged)
        self._reconcile(seat)
        self.turn_idx = (self.turn_idx + 1) % len(self.turn_order)
        self._maybe_auto_equip()

    # ---- combat -------------------------------------------------------------------
    def fight_seed(self, k: int) -> int:
        return L._seed_int(f"tft-set19-lobby-full-board|{self.seed}|{self.stage}|fight {k}") % 1_000_000_007

    def _resolve(self, blue: int, red: int, red_label: str, k: int) -> dict[str, Any]:
        bd, rd = self.board_doc(blue, f"seat {blue} {self.stage}"), self.board_doc(red, f"{red_label} {self.stage}")
        seed = self.fight_seed(k)
        out = {"label": f"seat {blue} vs {red_label}", "blue": blue, "red": red_label if red_label != f"seat {red}"
               else red, "seed": seed, "blue_board": bd, "red_board": rd, "profile": self.profile_name,
               **self.balance_stamp}
        bad = [f"{side} {u['slot']}: equipped item not modelled by the full-board resolver"
               for side, d in (("blue", bd), ("red", rd)) for u in d["units"] if u.get("item") == "unmodelled"]
        if bad:
            return {**out, "outcome": "refused", "reason": "; ".join(bad)}
        if not bd["units"] or not rd["units"]:
            w = None if not bd["units"] and not rd["units"] else ("red" if not bd["units"] else "blue")
            return {**out, "outcome": w or "draw", "winner": w, "end_reason": "empty board" if w else "both boards empty",
                    "duration": 0.0, "blue_left": [u["star"] for u in bd["units"]] if w == "blue" else [],
                    "red_left": [u["star"] for u in rd["units"]] if w == "red" else [], "digest": None}
        try:
            rec = _standalone_fight(bd, rd, seed, self.profile_name, self.spec.kda_three, self.spec.xayah_floor)
            if "experiment" in rec:
                out["experimental_kda_three"] = self.spec.kda_three
            if "armor_experiment" in rec:
                out["experimental_xayah_floor"] = self.spec.xayah_floor
        except BoardError as exc:
            return {**out, "outcome": "refused", "reason": f"illegal board: {exc}"}
        left = {"blue": [], "red": []}
        for u in rec["units"] or []:
            if u["alive"]:
                left[u["unit"].split(":")[0]].append(u["star"])
        res = {**out, "outcome": rec["outcome"], "winner": rec["winner"], "end_reason": rec["end_reason"],
               "duration": rec["duration"], "blue_left": sorted(left["blue"]), "red_left": sorted(left["red"]),
               "guarantee": rec["guarantee"], "profile_sha256": rec["profile_sha256"], "digest": FB.digest(rec)}
        if rec["outcome"] not in SETTLED:
            u = rec.get("unsupported") or {}
            why = (f"{rec['outcome']}: {u.get('entity', '')} {u.get('field', '')} ({u.get('stage', '')})".strip()
                   if u else f"{rec['outcome']}: deciding assumptions "
                             f"{(rec.get('assumption_check') or {}).get('deciding_assumptions')}")
            res["reason"] = why
        return res

    @V.operation
    def plan_fights(self) -> dict[str, Any]:
        """Every fight of the current PvP round, resolved before anything is applied (pure: no state changes)."""
        if self.dated_profile_sha256 is not None and V.profile(self.profile_name)["sha256"] != self.dated_profile_sha256:
            raise L.LobbyError("the dated combat profile changed during this lobby")
        saved_attempt = self._pairing_attempt
        pairs, ghost = self._pairings()
        attempt = self._pairing_attempt
        self._pairing_attempt = saved_attempt
        fights = [self._resolve(a, b, f"seat {b}", k) for k, (a, b) in enumerate(pairs)]
        if ghost:
            fights.append(self._resolve(ghost[0], ghost[1], f"ghost of seat {ghost[1]}", len(pairs)))
        refused = [f for f in fights if f["outcome"] not in SETTLED]
        return {"stage": self.stage, "pairings": [list(p) for p in pairs], "ghost": list(ghost) if ghost else None,
                "pairing_attempt": attempt, "fights": fights, "refused": bool(refused),
                "experimental": sorted({f.get("guarantee") for f in fights if f.get("guarantee")})}

    def _settle_pvp(self, used: dict[str, str]) -> dict[str, Any]:
        plan = self._planned or self.plan_fights()
        if plan["refused"]:  # only reachable when settlement is entered another way; nothing has been applied yet
            raise CombatRefused(plan)
        self._pairing_attempt = plan["pairing_attempt"]
        out = []
        for f in plan["fights"]:
            a = f["blue"]
            res_a = {"blue": "win", "red": "loss"}.get(f["winner"], "draw")
            rec = {**{k: v for k, v in f.items() if k not in ("blue", "red")}, "blue": a, "red": f["red"],
                   "blue_lineup": self.lineup(a), "outcomes": [self._apply_result(a, res_a, f["red_left"], used)]}
            if isinstance(f["red"], int):
                b = f["red"]
                rec["red_lineup"] = self.lineup(b)
                rec["outcomes"].append(self._apply_result(b, {"blue": "loss", "red": "win"}.get(f["winner"], "draw"),
                                                          f["blue_left"], used))
                self.last_opponent[a], self.last_opponent[b] = b, a
            else:
                src = plan["ghost"][1]
                rec.update({"ghost_of": src, "red_lineup": self.lineup(src)})
                self.last_opponent[a] = src
            out.append(rec)
        return {"pairings": plan["pairings"], "ghost": plan["ghost"], "pairing_attempt": plan["pairing_attempt"],
                "combat": {"mode": COMBAT_MODE, "profile": self.profile_name, "guarantee": plan["experimental"]},
                "fights": out}

    def _settle_pve(self, used: dict[str, str]) -> dict[str, Any]:
        if self.stage in self.spec.drafts:
            # Non-PvP decision phases share the base calendar's transition and economy settlement.
            return DRAFT.settlement(self)
        rec = super()._settle_pve(used)
        for i in range(8):  # a rewarded copy can combine onto the board: it takes its champion's released hex
            self._reconcile(i)
        return rec

    def _settle_selection(self) -> dict[str, Any]:
        """``Lobby._settle_selection`` (scenario picks, lowest HP first) plus each formation reconciled and the shared
        stock, holdings and items before and after, for the audit."""
        live = self.live()
        stage = self.stage
        wanted = sorted({o.get("champion") for o in (self._outcome(stage, i) for i in live) if o.get("champion")})
        held = lambda c: {i: L.H.copies_of(self.sessions[i].units, self.index[c]) for i in live  # noqa: E731
                          if c in self.index}
        before = {c: {"pool": self.pool[self.index[c]], "held": held(c)} for c in wanted if c in self.index}
        items_before = {i: list(self.items[i]) for i in live}
        rec = super()._settle_selection()
        for i in range(8):
            self._reconcile(i)
        rec["stock"] = {c: {"pool_before": b["pool"], "pool_after": self.pool[self.index[c]],
                            "held_before": b["held"], "held_after": held(c)} for c, b in before.items()}
        rec["items"] = {i: {"before": items_before[i], "after": list(self.items[i]),
                            "holder_after": self.equipment(i)["holder"] if self.spec.item_profile else None}
                        for i in live if items_before[i] != self.items[i]}
        rec["economy_on_entry"] = False
        return rec

    def _eliminate(self, used: dict[str, str]) -> list[dict[str, Any]]:
        out = super()._eliminate(used)
        for e in out:
            self.formations[e["seat"]] = []
        return out

    # ---- results, save, restore ---------------------------------------------------
    def result(self) -> dict[str, Any]:
        r = super().result()
        r.pop("combat_roster", None)
        r.pop("excluded_from_combat", None)
        r["combat"] = {"mode": COMBAT_MODE, "profile": self.profile_name,
                       "profile_sha256": V.profile(self.profile_name)["sha256"], "fieldable": list(self.fieldable)}
        r["formations"] = copy.deepcopy(self.formations)
        if self.spec.kda_three is not None:
            r["combat"]["experimental_kda_three"] = self.spec.kda_three
        if self.spec.xayah_floor is not None:
            r["combat"]["experimental_xayah_floor"] = self.spec.xayah_floor
        r["combat"].update(self.balance_stamp)
        r.update(BALANCE.damage_stamp(self.spec))
        if self.spec.formation_actions != "default_hex":
            r["formation_actions"] = self.spec.formation_actions
        if self.spec.drafts:
            r["selection_draft_stages"] = sorted(self.spec.drafts)
        if self.spec.positioning is not None:
            r["positioning"] = {**copy.deepcopy(self.spec.positioning),
                                "behaviors": {str(i): b for i, b in sorted(self.behaviors.items())}}
        return r

    def save(self) -> dict[str, Any]:
        d = super().save()
        d[SAVE_KEY] = {"combat_mode": COMBAT_MODE, "formations": copy.deepcopy(self.formations)}
        if self.dated_profile_sha256 is not None:
            d[SAVE_KEY]["dated_profile_sha256"] = self.dated_profile_sha256
        if self.spec.positioning is not None:
            d[SAVE_KEY]["behaviors"] = {str(i): b for i, b in sorted(self.behaviors.items())}
        return d

    @classmethod
    def restore(cls, saved: dict[str, Any]) -> "FullBoardLobby":
        if saved.get("schema") != L.SAVE_SCHEMA or (saved.get(SAVE_KEY) or {}).get("combat_mode") != COMBAT_MODE:
            raise L.LobbyError("not a full-board lobby save")
        fx = Path(saved["fixture"])
        spec = load_full_board_lobby(fx if fx.is_absolute() else ROOT / fx, saved.get("patch") or None,
                                     expected_sha256=saved["fixture_sha256"])
        saved = json.loads(json.dumps(saved))
        lb = cls(spec, saved["seed"], overrides=saved.get("overrides"), _fresh=False)
        binding = saved[SAVE_KEY]
        if "dated_profile_sha256" in binding and binding["dated_profile_sha256"] != lb.dated_profile_sha256:
            raise L.LobbyError("the dated combat profile differs from the saved lobby")
        for row in saved["rounds_log"]:
            for fought in row.get("settlement", {}).get("fights", []):
                if "balance_sha256" in fought and fought["balance_sha256"] != lb.balance_stamp.get("balance_sha256"):
                    raise L.LobbyError("the recorded fight balance differs from the saved lobby")
        intkeys = lambda d: {int(k): v for k, v in d.items()}  # noqa: E731
        lb.pool[:] = saved["pool"]
        for s, f in zip(lb.sessions, saved["seats"]):
            for k, v in f.items():
                setattr(s, k, v)
        lb._share_tier_stock()
        lb.hp, lb.streak, lb.alive = intkeys(saved["hp"]), intkeys(saved["streak"]), intkeys(saved["alive"])
        lb.placement, lb.last_opponent = intkeys(saved["placement"]), intkeys(saved["last_opponent"])
        lb.planning_actions = intkeys(saved["planning_actions"])
        lb.items = intkeys(saved.get("items") or {str(i): [] for i in range(8)})
        for k in ("round", "phase", "shop_draws", "actions", "ledger", "rounds_log", "turn_order", "turn_idx"):
            setattr(lb, k, saved[k])
        fm = saved[SAVE_KEY].get("formations")
        if not isinstance(fm, dict) or sorted(fm) != [str(i) for i in range(8)] or not all(
                isinstance(v, list) for v in fm.values()):
            raise L.LobbyError("full-board save: formations must list every seat 0-7")
        lb.formations = intkeys(fm)
        DRAFT.validate_restored(lb)
        if saved[SAVE_KEY].get("behaviors", {}) != {str(i): b for i, b in sorted(lb.behaviors.items())}:
            raise L.LobbyError("full-board save: the recorded opponent behaviours differ from the fixture's assignment")
        errs = lb.conservation_errors() + [f"seat {i}: {e}" for i in range(8) for e in lb.formation_errors(i)]
        if errs:
            raise L.LobbyError("restored lobby breaks copy accounting: " + "; ".join(errs))
        return lb


# ---------------------------------------------------------------------------
# Replay, cross-check, positioning comparison
# ---------------------------------------------------------------------------

def replay(spec: FullBoardSpec, seed: int, coach_actions: list[dict[str, Any]], *, stop_after: int = 1
           ) -> FullBoardLobby:
    """Play from the start: scripted seats by their policies, the coach seat from ``coach_actions`` (then hold),
    until ``stop_after`` rounds have settled and the next planning phase reaches the coach (or the lobby ends)."""
    lb = FullBoardLobby(spec, seed)
    coach = L.coach_from_actions(coach_actions)
    while not lb.done:
        seat = lb.advance()
        if seat is None or len(lb.rounds_log) > stop_after:  # the coach's first turn after the last settled round
            break
        lb.step(coach(lb.observation(seat)), seat)
    return lb


def replay_log(spec: FullBoardSpec, seed: int, actions: list[dict[str, Any]]) -> FullBoardLobby:
    """Re-derive every scripted action from its policy and apply the logged coach actions; any divergence raises."""
    lb = FullBoardLobby(spec, seed)
    for k, a in enumerate(actions):
        if a.get("auto"):
            if k >= len(lb.actions) or lb.actions[k] != a:
                raise L.LobbyError(f"replay diverged at action {k}: automatic {a} was not re-created")
            continue
        seat = lb.acting_seat()
        if seat is None or a["seat"] != seat or a["stage"] != lb.stage:
            raise L.LobbyError(f"replay diverged at action {k}: log says seat {a['seat']} at {a['stage']}, lobby has "
                               f"seat {seat} at {lb.stage}")
        if seat != spec.coach_seat:
            mine = lb.policies[seat](lb.observation(seat))
            if lb._match(seat, mine) != lb._match(seat, a):
                raise L.LobbyError(f"replay diverged at action {k}: seat {seat} policy chose {mine}, log has {a}")
        lb.step(a, seat)
    return lb


def settled_round(lb: FullBoardLobby, stage: str) -> dict[str, Any]:
    entry = next(e for e in lb.rounds_log if e["stage"] == stage)
    return entry["settlement"]


def _standalone_fight(blue: dict, red: dict, seed: int, profile: str, song: str | None,
                      floor: str | None = None) -> dict:
    if floor is not None:
        return ARMOR.fight(blue, red, seed=seed, profile_name=profile, floor=floor, song=song, trace=True)
    if song is None:
        return FB.fight(blue, red, seed=seed, profile_name=profile, trace=True)
    return KDA.fight(blue, red, seed=seed, profile_name=profile, variant=song, trace=True)


def cross_check(settlement: dict[str, Any], boards_dir: Path | None = None) -> list[dict[str, Any]]:
    """Each fought pairing again through the standalone resolver (``full_board.fight``) on the same concrete board
    documents and seed; with ``boards_dir`` the documents are written there and read back first (the CLI path).
    Digests are over the full record with its trace, as ``python -m tft_set19.full_board fight`` prints them."""
    rows = []
    for k, f in enumerate(settlement["fights"]):
        if f.get("digest") is None:
            rows.append({"label": f["label"], "fought": False, "why": f["end_reason"]})
            continue
        bd, rd = f["blue_board"], f["red_board"]
        if boards_dir is not None:
            boards_dir.mkdir(parents=True, exist_ok=True)
            pb, pr = boards_dir / f"{settlement['stage']}_fight{k}_blue.json", boards_dir / f"{settlement['stage']}_fight{k}_red.json"
            pb.write_text(json.dumps(bd, indent=1) + "\n", encoding="utf-8")
            pr.write_text(json.dumps(rd, indent=1) + "\n", encoding="utf-8")
            bd, rd = V.read_board(pb), V.read_board(pr)
        rec = _standalone_fight(bd, rd, f["seed"], f["profile"], f.get("experimental_kda_three"),
                                f.get("experimental_xayah_floor"))
        rows.append({"label": f["label"], "fought": True, "seed": f["seed"], "lobby_digest": f["digest"],
                     "standalone_digest": FB.digest(rec), "match": FB.digest(rec) == f["digest"],
                     "outcome": rec["outcome"]})
    return rows


DEV_SEEDS = tuple(range(970000, 970064))
# The coach's two placements of the same holdings (Taric 2-star with the Belt stays on row 1, col 4):
# A: as fixed in the fixture (Annie beside Taric on the front row); B: Annie moved to the back row, col 2.
PLACEMENTS = {"A_fixture": [], "B_annie_back": [{"type": "move", "index": 0, "hex": [4, 2]}]}


def positioning(seeds=DEV_SEEDS, placements: dict[str, list[dict[str, Any]]] = PLACEMENTS, *,
                spec: FullBoardSpec | None = None) -> dict[str, Any]:
    """The coach's 4-5 result under two placements of the same holdings, every seed matched: the same pairings,
    the same opponent boards and the same fight seeds; only the coach's hexes differ."""
    spec = spec or load_full_board_lobby(FIXTURE)
    seeds = tuple(seeds)
    if not seeds or not isinstance(placements, dict) or len(placements) != 2:
        raise ValueError("positioning requires at least one seed and two named placement plans")
    names = list(placements)
    rows = []
    for sd in seeds:
        out = {}
        for name in names:
            lb = replay(spec, sd, placements[name], stop_after=1)
            st = settled_round(lb, "4-5")
            f = next(x for x in st["fights"] if spec.coach_seat in (x["blue"], x["red"]))
            side = "blue" if f["blue"] == spec.coach_seat else "red"
            o = next(x for x in f["outcomes"] if x["seat"] == spec.coach_seat)
            opp = next((x for x in f["outcomes"] if x["seat"] != spec.coach_seat), None)
            out[name] = {"result": o["result"], "hp_change": o["hp_change"],
                         "opponent": f["red"] if side == "blue" else f["blue"],
                         "opponent_hp_change": None if opp is None else opp["hp_change"], "side": side,
                         "seed": f["seed"], "outcome": f["outcome"], "duration": f["duration"],
                         "coach_board": f[f"{side}_board"]["units"],
                         "others": {g[team]: g[f"{team}_board"]["units"] for g in st["fights"]
                                    for team in ("blue", "red") if type(g[team]) is int and g[team] != spec.coach_seat},
                         "pairings": st["pairings"], "ghost": st["ghost"]}
        a, b = (out[n] for n in names)
        rows.append({"lobby_seed": sd, **{n: {k: v for k, v in out[n].items() if k not in ("others", "coach_board", "ghost")}
                                          for n in names},
                     "matched": a["others"] == b["others"] and a["pairings"] == b["pairings"] and a["ghost"] == b["ghost"]
                     and a["seed"] == b["seed"] and a["opponent"] == b["opponent"],
                     "holdings_equal": sorted((u["champion"], u["star"], u.get("item")) for u in a["coach_board"])
                     == sorted((u["champion"], u["star"], u.get("item")) for u in b["coach_board"])})
    na, nb = names
    n = len(rows)
    tally = lambda name, r: sum(x[name]["result"] == r for x in rows)  # noqa: E731
    changed = [x for x in rows if x[na]["result"] != x[nb]["result"]]
    return {"seeds": [seeds[0], seeds[-1]], "n": n, "placements": placements, "rows": rows,
            "matched": sum(x["matched"] for x in rows), "holdings_equal": sum(x["holdings_equal"] for x in rows),
            "results": {name: {r: tally(name, r) for r in ("win", "loss", "draw")} for name in names},
            "result_changed": len(changed),
            "loss_to_win": sum(x[na]["result"] == "loss" and x[nb]["result"] == "win" for x in changed),
            "win_to_loss": sum(x[na]["result"] == "win" and x[nb]["result"] == "loss" for x in changed),
            "coach_hp_change_total": {name: sum(x[name]["hp_change"] for x in rows) for name in names},
            "opponent_hp_change_total": {name: sum(x[name]["opponent_hp_change"] or 0 for x in rows) for name in names},
            "coach_hp_differs": sum(x[na]["hp_change"] != x[nb]["hp_change"] for x in rows),
            "opponent_hp_differs": sum(x[na]["opponent_hp_change"] != x[nb]["opponent_hp_change"] for x in rows)}


# ---------------------------------------------------------------------------
# Public replay
# ---------------------------------------------------------------------------

DEMO_SEED = 19


def demo(seed: int = DEMO_SEED, boards_dir: Path | None = None) -> dict[str, Any]:
    spec = load_full_board_lobby(FIXTURE)
    coach = PLACEMENTS["A_fixture"]
    lb = replay(spec, seed, coach, stop_after=1)
    st = settled_round(lb, "4-5")
    again = replay_log(spec, seed, lb.actions)
    saved = FullBoardLobby.restore(json.loads(json.dumps(lb.save())))
    obs = lb.observation(spec.coach_seat) if lb.acting_seat() == spec.coach_seat else None
    return {"fixture": L._portable(spec.path), "fixture_sha256": spec.sha256, "seed": seed,
            "settlement": st, "cross_check": cross_check(st, boards_dir),
            "replay_log_identical": L.norm_result(again) == L.norm_result(lb),
            "restore_identical": L.norm_result(saved) == L.norm_result(lb)
            and (obs is None or saved.observation(spec.coach_seat) == obs),
            "conservation_errors": lb.conservation_errors(),
            "formation_errors": [e for i in range(8) for e in lb.formation_errors(i)],
            "next_observation": obs}


def _side_units(units: list[dict[str, Any]]) -> str:
    return ", ".join(f"{u['champion'].replace('DA_', '').replace('19', '').strip('_')}{u['star']}*"
                     f"@r{u['row']}c{u['col']}" + ("+Belt" if u.get("item") == BELT else "") for u in units) or "(empty)"


def render_demo(d: dict[str, Any]) -> str:
    st = d["settlement"]
    L_ = [f"Full-board lobby replay: {d['fixture']} (sha256 {d['fixture_sha256'][:12]}), lobby seed {d['seed']}",
          f"Round {st['stage']}: pairings {st['pairings']}, ghost {st['ghost']}; combat {st['combat']}", ""]
    for f, c in zip(st["fights"], d["cross_check"]):
        L_.append(f"{f['label']}  (fight seed {f['seed']})")
        L_.append(f"  blue  {_side_units(f['blue_board']['units'])}  [level {f['blue_board']['level']}]")
        L_.append(f"  red   {_side_units(f['red_board']['units'])}  [level {f['red_board']['level']}]")
        L_.append(f"  outcome {f['outcome']} ({f['end_reason']}, {f['duration']} s); survivors' stars blue "
                  f"{f['blue_left']} red {f['red_left']}")
        for o in f["outcomes"]:
            L_.append(f"  seat {o['seat']}: {o['result']}, HP {o['hp_before']} -> {o['hp_after']}, streak "
                      f"{o['streak_after']['type']} {o['streak_after']['length']}")
        L_.append(f"  standalone resolver: {'same record (digest ' + c['standalone_digest'][:12] + ')' if c.get('match') else c}")
    L_ += ["", f"Eliminated: {st['eliminated'] or 'none'}; copy accounting errors: {d['conservation_errors'] or 'none'}; "
               f"formation errors: {d['formation_errors'] or 'none'}",
           f"Replay from the action log identical: {d['replay_log_identical']}; save -> restore identical: "
           f"{d['restore_identical']}", ""]
    o = d["next_observation"]
    if o is not None:
        L_ += [f"Next planning observation (coach seat, {o['stage']}): gold {o['gold']}, level {o['level']}, HP {o['hp']}, "
               f"streak {o['streak']['type']} {o['streak']['length']}",
               "  board: " + ", ".join(f"{u['champion']} {u['star']}* @{u['hex']}" + (" (Belt)" if u['items'] else "")
                                       for u in o["board"]),
               "  bench: " + (", ".join(f"{u['champion']} {u['star']}*" for u in o["bench"]) or "(empty)"),
               "  shop: " + ", ".join(str(s["champion"]) for s in o["shop_slots"]),
               f"  legal actions: {len(o['legal_actions'])} ("
               + ", ".join(f"{t} {sum(a['type'] == t for a in o['legal_actions'])}"
                           for t in sorted({a['type'] for a in o['legal_actions']})) + ")",
               "  keys: " + ", ".join(sorted(o))]
    return "\n".join(L_) + "\n"


def collect() -> dict[str, Any]:
    return {"schema": "tft-set19-lobby-full-board/v1", "experimental": True,
            "note": "Development fixture and seeds; outcomes are under the flex-v2-board profile (guarantee "
                    "frozen_assumptions), not certified results.",
            "demo": demo(DEMO_SEED), "positioning": positioning()}


def render(res: dict[str, Any]) -> str:
    d, p = res["demo"], res["positioning"]
    na, nb = list(p["placements"])
    L_ = ["# Full-board PvP lobby: one settled round (development checkpoint)", "",
          res["note"], "",
          "```", "python -m tft_set19.lobby_full_board replay        # this round, the cross-check and the next "
          "observation", "python -m tft_set19.lobby_full_board positioning   # the matched comparison below",
          "python -m tft_set19.lobby_full_board publish       # rewrites this directory", "```", "",
          "## The round", "", "```", render_demo(d).rstrip("\n"), "```", "",
          "## Positioning: the coach's two placements of the same holdings", "",
          f"Lobby seeds {p['seeds'][0]}-{p['seeds'][1]} ({p['n']} lobbies). Placement {na}: the fixture's hexes. "
          f"Placement {nb}: {json.dumps(p['placements'][nb])} (Annie from the front row to the back row). Every "
          f"seed is matched: same pairings, opponent boards and fight seeds in {p['matched']} of {p['n']}; the same "
          f"fielded holdings in {p['holdings_equal']} of {p['n']}.", "",
          "| Placement | Coach wins | Losses | Draws | Coach HP change (sum) | Opponent HP change (sum) |",
          "|---|---:|---:|---:|---:|---:|"]
    for n in (na, nb):
        r = p["results"][n]
        L_.append(f"| {n} | {r['win']} | {r['loss']} | {r['draw']} | {p['coach_hp_change_total'][n]} | "
                  f"{p['opponent_hp_change_total'][n]} |")
    L_ += ["", f"The coach's result differs in {p['result_changed']} of {p['n']} matched lobbies ({p['loss_to_win']} "
               f"loss → win, {p['win_to_loss']} win → loss). The coach's HP change differs in {p['coach_hp_differs']} "
               f"and the opponent's in {p['opponent_hp_differs']} of {p['n']}. One fight per lobby and two placements "
               "are a small development sample: this measures the integration, not a positioning rule.", ""]
    return "\n".join(L_) + "\n"


def publish(out: Path = OUT) -> dict[str, Any]:
    res = collect()
    out.mkdir(parents=True, exist_ok=True)
    cross_check(res["demo"]["settlement"], out / "boards")
    (out / "results.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    (out / "report.md").write_text(render(res), encoding="utf-8")
    return res


# ---------------------------------------------------------------------------
# Calendar slice: 4-5 planning to the coach's first 5-1 decision
# ---------------------------------------------------------------------------

CALENDAR_STOP = "5-1"
SELECTION_FIXTURE = ROOT / "lobbies" / "full_board_dev_4-5_to_5-5.json"
SELECTION_STOP = "5-5"
SELECTION_OUT = ROOT / "examples" / "lobby_full_board_5-5"
SELECTION_SEEDS = (19, 970000)  # seed 19 (the coach is eliminated before 5-5) and the first development seed whose
#                                 coach reaches its 5-5 decision
CALENDAR_NOTE = ("A finite development slice (4-5, 4-6 PvP, 4-7 PvE/loot, stop at the coach's first 5-1 planning "
                 "turn) with scripted opponent policies: not a full match and not a model of human play. Fights are "
                 "under flex-v2-board (guarantee frozen_assumptions); the round calendar and the 4-7 outcomes are "
                 "labelled assumptions.")
SELECTION_NOTE = ("A finite development slice (4-5, 4-6 PvP, 4-7 PvE/loot, 5-1, 5-2, 5-3 PvP, the 5-4 selection round, "
                  "stop at the coach's first 5-5 planning turn) with scripted opponent policies: not a full match and "
                  "not a model of human play. Fights are under flex-v2-board (guarantee frozen_assumptions); the round "
                  "calendar, the 4-7 outcomes and the 5-4 selection picks are labelled assumptions, not a live Set 19 "
                  "carousel.")


def _copies(units: list, shop: list) -> dict[str, int]:
    out: dict[str, int] = {}
    for u in units:
        out[u[0]] = out.get(u[0], 0) + 3 ** (u[1] - 1)
    for c in shop:
        if c is not None:
            out[c] = out.get(c, 0) + 1
    return out


def play_calendar(spec: FullBoardSpec, seed: int, coach_actions: list[dict[str, Any]], *,
                  stop: str = CALENDAR_STOP, lobby: FullBoardLobby | None = None
                  ) -> tuple[FullBoardLobby, dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Play from the start: scripted seats by their policies, the coach seat from ``coach_actions`` (then holds).

    Returns ``(lobby, pre, decisions, end)``. ``pre[stage]`` is the save from immediately before the action that
    settled that round. ``decisions`` lists **every** coach decision in order, several per stage when the coach acts
    more than once: ``{"stage", "prefix", "save"}``, where ``prefix`` is how many entries of ``coach_actions`` were
    applied before it and ``save`` is the state at that decision. Restoring ``save`` and calling ``continue_calendar``
    with the same ``coach_actions`` and ``prefix`` replays the rest. ``end`` says how the slice stopped (see
    ``continue_calendar``)."""
    lb = lobby if lobby is not None else FullBoardLobby(spec, seed)
    pre: dict[str, dict[str, Any]] = {}
    decisions: list[dict[str, Any]] = []
    end = continue_calendar(lb, coach_actions, 0, stop=stop, pre=pre, decisions=decisions)
    return lb, pre, decisions, end


def continue_calendar(lb: FullBoardLobby, coach_actions: list[dict[str, Any]], prefix: int, *,
                      stop: str = CALENDAR_STOP, pre: dict[str, dict[str, Any]] | None = None,
                      decisions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Continue with ``coach_actions[prefix:]`` for the coach (then hold) until one of:

    * ``coach_decision``: the coach is to act at ``stop`` (recorded as the last decision, not applied);
    * ``coach_eliminated``: the coach is out; the slice stops when planning at ``stop`` begins, with no coach decision;
    * ``lobby_done``: the game ended (one seat left, or the calendar's cutoff) before ``stop``.
    """
    coach = lb.spec.coach_seat
    k = prefix
    while True:
        if lb.done:
            return {"kind": "lobby_done", "stage": lb.stage, "coach_alive": lb.alive[coach],
                    "coach_placement": lb.placement.get(coach), "prefix": k}
        if not lb.alive[coach] and lb.stage == stop:
            gone = next((e["stage"] for e in lb.rounds_log if any(
                x["seat"] == coach for x in (e.get("settlement") or {}).get("eliminated", []))), None)
            return {"kind": "coach_eliminated", "stage": lb.stage, "eliminated_at": gone,
                    "coach_placement": lb.placement.get(coach), "prefix": k}
        seat = lb.acting_seat()
        before = lb.save() if (pre is not None or decisions is not None) else None
        settled = sum(1 for e in lb.rounds_log if "settlement" in e)
        stage = lb.stage
        if seat == coach:
            if decisions is not None:
                decisions.append({"stage": stage, "prefix": k, "save": before})
            if stage == stop:
                return {"kind": "coach_decision", "stage": stage, "prefix": k}
            a = coach_actions[k] if k < len(coach_actions) else {"type": "hold"}
            k += 1
            lb.step(a, seat)
        else:
            lb.step(lb.policies[seat](lb.observation(seat)), seat)
        if pre is not None:  # a step can settle several rounds (PvP, then a selection round without planning)
            for e in [e for e in lb.rounds_log if "settlement" in e][settled:]:
                pre[e["stage"]] = before


def _belt_status(lb: FullBoardLobby, seat: int) -> dict[str, Any]:
    eq = lb.equipment(seat)
    out = {"seat": seat, "holder": eq["holder"], "loose": eq["loose"],
           "holder_hex": next(([e["row"], e["col"]] for e in lb.formations[seat] if e["items"]), None)}
    if eq["loose"]:
        order = lb.rounds_log[-1]["order"]
        if eq["holder"] is not None:
            out["why_loose"] = (f"seat {seat} already has its one equipped {eq['component']} (belt-v3: "
                                f"max_equipped_per_seat {lb.spec.item_profile['max_equipped_per_seat']})")
        elif (lb.acting_seat() is not None and seat in lb.turn_order and seat != lb.acting_seat()
              and order.index(seat) > order.index(lb.acting_seat())):
            out["why_loose"] = (f"auto-equip runs at the seat's first turn with a loose Belt; in the {lb.stage} rotation "
                                f"{order} seat {seat} acts after seat {lb.acting_seat()}, so it has not had that turn")
        elif not any(lb.roles.get(e["champion"]) == "Tank" for e in lb.formations[seat]):
            out["why_loose"] = "no fielded Tank to auto-equip (the seat may still equip it by hand)"
        else:
            out["why_loose"] = "not equipped by the seat's actions"
    return out


def calendar_demo(seed: int = DEMO_SEED, coach_actions: list[dict[str, Any]] | None = None, *,
                  spec: FullBoardSpec | None = None, stop: str = CALENDAR_STOP) -> dict[str, Any]:
    spec = spec or load_full_board_lobby(CALENDAR_FIXTURE)
    coach_actions = list(coach_actions or [])
    lb = FullBoardLobby(spec, seed)
    pre: dict[str, dict[str, Any]] = {}
    decisions: list[dict[str, Any]] = []
    refused = None
    try:
        end = continue_calendar(lb, coach_actions, 0, stop=stop, pre=pre, decisions=decisions)
    except CombatRefused as exc:  # nothing of the refused round was applied: earlier placements and results stand
        refused = {"stage": exc.record["stage"], "reasons": [f"{f['label']}: {f['reason']}" for f in exc.record["fights"]
                                                            if f.get("reason")]}
        end = {"kind": "refused", "stage": lb.stage, "prefix": None}
    start_doc = _merged_doc(spec.path, spec.patch)
    rounds = []
    for e in lb.rounds_log:
        if "settlement" not in e:
            continue
        st = e["settlement"]
        before = FullBoardLobby.restore(json.loads(json.dumps(pre[e["stage"]])))
        live_before = (sorted(p["seat"] for p in st["picks"]) if e["type"] == "selection" else before.live())
        row: dict[str, Any] = {"stage": e["stage"], "type": e["type"], "rotation": e["order"],
                               "live_before": live_before, "eliminated": st["eliminated"],
                               "conservation_errors": st["conservation_errors"]}
        if e["type"] == "pvp":
            row.update({"pairings": st["pairings"], "ghost": st["ghost"], "fights": st["fights"],
                        "cross_check": cross_check(st)})
            if st["ghost"]:
                me, src = st["ghost"]
                real = next(f for f in st["fights"] if src in (f["blue"], f["red"]) and "ghost_of" not in f)
                side = "blue" if real["blue"] == src else "red"
                ghost = next(f for f in st["fights"] if "ghost_of" in f)
                row["ghost_check"] = {
                    "donor": src, "donor_real_fight": real["label"],
                    "donor_hp_change": lb_hp_change(st, src),
                    "donor_real_fight_hp_change": next(o["hp_change"] for o in real["outcomes"] if o["seat"] == src),
                    "ghost_outcomes_seats": [o["seat"] for o in ghost["outcomes"]],
                    "ghost_board_is_donor_board": ghost["red_board"]["units"] == real[f"{side}_board"]["units"]}
        elif e["type"] == "selection":
            row.update({k: st[k] for k in ("provenance", "pick_order", "pick_order_rule", "picks", "stock", "items",
                                           "economy_on_entry")})
            if st.get("mode") == "player_choice":
                row.update(mode=st["mode"], offers=st["offers"])
        else:
            row.update({"provenance": st["provenance"], "outcomes": st["outcomes"]})
        row["eliminated_release"] = [
            {"seat": x["seat"], "copies_returned": x["copies_returned"],
             "expected_from_holdings_and_shop": {before.ids[c]: n for c, n in sorted(
                 _copies(before.sessions[x["seat"]].units, before.sessions[x["seat"]].shop).items(),
                 key=lambda kv: before.ids[kv[0]])}}
            for x in st["eliminated"]]
        row["after"] = {i: {k: st["after"][i][k] for k in ("hp", "gold", "level", "xp")} for i in live_before}
        rounds.append(row)
    gold = {i: start_doc["seats"][i]["gold"] + sum(x["gold_delta"] for x in lb.ledger if x["seat"] == i)
            for i in range(8)}
    seats = [{"seat": i, "alive": lb.alive[i], "placement": lb.placement.get(i), "hp": lb.hp[i],
              "gold": lb.sessions[i].gold, "gold_from_ledger": gold[i], "level": lb.sessions[i].level,
              "xp": lb.sessions[i].xp, "board": len(lb.formations[i]),
              "bench": sum(1 for u in lb.sessions[i].units if u[2] == "bench"),
              "shop_open": [lb._id(c) for c in lb.sessions[i].shop] if lb.alive[i] else None,
              "units_held": len(lb.sessions[i].units), "items": list(lb.items[i])} for i in range(8)]
    obs = lb.observation(spec.coach_seat) if end["kind"] == "coach_decision" else None
    # round-start economy, by the stage that labels it (the round being settled): one set per transition into a round
    # with economy on entry, none into a selection round
    kinds = ("interest", "passive_income", "streak_gold", "auto_xp", "free_shop", "shop_kept_locked")
    entry_economy = {}
    for e in lb.rounds_log:
        if "settlement" not in e:
            continue
        rows_ = [x for x in lb.ledger if x["stage"] == e["stage"] and x["when"] == "round_start"]
        entry_economy[e["stage"]] = {str(i): sorted(x["kind"] for x in rows_ if x["seat"] == i) for i in range(8)
                                     if any(x["seat"] == i for x in rows_)}
    back_h = FullBoardLobby.restore(json.loads(json.dumps(lb.save())))
    horizon_restore = L.norm_result(back_h) == L.norm_result(lb) and (
        lb.acting_seat() is None or back_h.observation(lb.acting_seat()) == lb.observation(lb.acting_seat()))
    restore_rows = []
    for d in decisions:
        back = FullBoardLobby.restore(json.loads(json.dumps(d["save"])))
        try:
            end2 = continue_calendar(back, coach_actions, d["prefix"], stop=stop)
        except CombatRefused:  # the same refusal, reached again from the restored save
            end2 = {"kind": "refused", "stage": back.stage, "prefix": None}
        restore_rows.append({"stage": d["stage"], "prefix": d["prefix"],
                             "identical": L.norm_result(back) == L.norm_result(lb) and end2 == end})
    again = replay_log(spec, seed, lb.actions)
    note = SELECTION_NOTE if any(r.type == "selection" for r in spec.calendar) else CALENDAR_NOTE
    if spec.drafts:
        note += " At " + ", ".join(sorted(spec.drafts)) + " the surviving players choose from shared scenario offers."
    version = BALANCE.stamp(spec.combat_profile)
    if version:
        note += f" This run applies {version['balance']} with combat profile {spec.combat_profile}."
    return {"fixture": L._portable(spec.path), "fixture_sha256": spec.sha256, "seed": seed,
            **version, **BALANCE.damage_stamp(spec), "note": note,
            "calendar": {"rounds": [[r.stage, r.type] for r in spec.calendar], "status": spec.calendar_meta["status"],
                         "stop": f"coach's first {stop} planning turn"},
            "coach_actions": coach_actions, "end": end, "refused": refused, "entry_economy": entry_economy,
            "ranks": {str(i): lb.placement.get(i) for i in range(8)}, "horizon_restore_identical": horizon_restore,
            "stopped_at": {"stage": lb.stage, "acting_seat": lb.acting_seat(),
                           "rotation": lb.rounds_log[-1].get("order") if lb.rounds_log else None},
            "rounds": rounds, "seats": seats,
            "belts": [_belt_status(lb, i) for i in range(8)
                      if lb.alive[i] and (lb.items[i] or lb.equipment(i)["holder"])],
            "conservation_errors": lb.conservation_errors(),
            "formation_errors": [e for i in range(8) for e in lb.formation_errors(i)],
            "replay_log_identical": L.norm_result(again) == L.norm_result(lb),
            "restore_from_each_coach_decision": restore_rows,
            "coach_observation": None if obs is None else {
                "stage": obs["stage"], "hp": obs["hp"], "gold": obs["gold"], "level": obs["level"], "xp": obs["xp"],
                "board": obs["board"], "bench": obs["bench"], "equipment": obs.get("equipment"),
                "legal_actions": {t: sum(a["type"] == t for a in obs["legal_actions"])
                                  for t in sorted({a["type"] for a in obs["legal_actions"]})},
                "keys": sorted(obs)}}


def lb_hp_change(st: dict[str, Any], seat: int) -> int:
    """A seat's total HP change in a settled PvP round (all fights it is credited with)."""
    return sum(o["hp_change"] for f in st["fights"] for o in f["outcomes"] if o["seat"] == seat)


def _sn(c: str) -> str:
    return c.replace("DA_", "").replace("19", "").strip("_")


def render_calendar(d: dict[str, Any]) -> str:
    out = [f"Full-board lobby, calendar slice: {d['fixture']} (sha256 {d['fixture_sha256'][:12]}), lobby seed {d['seed']}",
           d["note"],
           f"Calendar ({d['calendar']['status']}): " + ", ".join(f"{s} {t}" for s, t in d["calendar"]["rounds"])
           + f"; stop at the {d['calendar']['stop']}", ""]
    for r in d["rounds"]:
        out.append(f"== {r['stage']} {r['type']}: {len(r['live_before'])} seats {r['live_before']}, rotation {r['rotation']}")
        if r["type"] == "pvp":
            out.append(f"   pairings {r['pairings']}, ghost {r['ghost']}")
            for f, c in zip(r["fights"], r["cross_check"]):
                res = "; ".join(f"seat {o['seat']} {o['result']} HP {o['hp_before']}->{o['hp_after']}" for o in f["outcomes"])
                chk = "standalone digest match" if c.get("match") else c.get("why", c)
                out.append(f"   {f['label']}: {f['outcome']} ({len(f['blue_board']['units'])}v{len(f['red_board']['units'])}"
                           f" units, fight seed {f['seed']}); {res}; {chk}")
            if "ghost_check" in r:
                g = r["ghost_check"]
                out.append(f"   ghost: board of seat {g['donor']} = its board in {g['donor_real_fight']}: "
                           f"{g['ghost_board_is_donor_board']}; only seat(s) {g['ghost_outcomes_seats']} credited; donor "
                           f"HP change {g['donor_hp_change']} = its real fight's {g['donor_real_fight_hp_change']}")
        elif r["type"] == "selection":
            out.append(f"   provenance: {r['provenance']}")
            out.append(f"   pick order {r['pick_order']} ({r['pick_order_rule']}); no income or shop on entry")
            for pk in r["picks"]:
                out.append(f"   seat {pk['seat']}: champion {pk['champion'] and _sn(pk['champion'])} ({pk['status']})"
                           + (f", item {_sn(pk['item'])}" if pk["item"] else ""))
            for c, st_ in r["stock"].items():
                moved = {k: (st_["held_before"].get(k), v) for k, v in st_["held_after"].items()
                         if st_["held_before"].get(k) != v}
                out.append(f"   {_sn(c)}: pool {st_['pool_before']} -> {st_['pool_after']}; copies held changed "
                           + (", ".join(f"seat {k} {a}->{b}" for k, (a, b) in moved.items()) or "nowhere"))
            for i, it in r["items"].items():
                h = it["holder_after"]
                out.append(f"   seat {i} items {[_sn(x) for x in it['before']]} -> {[_sn(x) for x in it['after']]}; "
                           f"equipped: {(_sn(h['champion']) + ' ' + str(h['star']) + '* on the ' + h['location']) if h else 'none'}")
        else:
            out.append(f"   provenance: {r['provenance']}")
            for o in r["outcomes"]:
                rw = o["rewards"]
                out.append(f"   seat {o['seat']}: {o['result']}, HP {o['hp_before']}->{o['hp_after']}, rewards "
                           + (", ".join(f"{k} {v}" for k, v in rw.items()) or "none"))
        for x in r["eliminated_release"]:
            same = x["copies_returned"] == x["expected_from_holdings_and_shop"]
            out.append(f"   eliminated seat {x['seat']}: returned to the pool "
                       + ", ".join(f"{_sn(c)} {n}" for c, n in x["copies_returned"].items())
                       + f" (= its holdings and shop before settlement: {same})")
        out.append("   after (HP/gold/level/xp): " + "  ".join(
            f"{i}: {a['hp']}/{a['gold']}/{a['level']}/{a['xp']}" for i, a in r["after"].items()))
        out.append(f"   copy accounting after settlement: {r['conservation_errors'] or 'exact'}")
    e = d["end"]
    if e["kind"] == "coach_decision":
        stop = (f"Stopped at {d['stopped_at']['stage']} planning, seat {d['stopped_at']['acting_seat']} to act "
                f"(rotation {d['stopped_at']['rotation']}): the coach's {e['stage']} decision")
    elif e["kind"] == "coach_eliminated":
        stop = (f"Stopped at the start of {e['stage']} planning with no coach decision: the coach was eliminated at "
                f"{e['eliminated_at']} (placement {e['coach_placement']})")
    elif e["kind"] == "refused":
        stop = (f"Refused at {d['refused']['stage']}: {'; '.join(d['refused']['reasons'])}. Nothing of that round was "
                "applied; the state, placements and results are those from immediately before its settlement")
    else:
        stop = f"The lobby ended at {e['stage']} before the stop stage (coach alive: {e['coach_alive']})"
    out += ["", f"Coach actions supplied: {json.dumps(d['coach_actions'])} (then hold)", stop, "",
            "seat  alive  place  HP   gold (ledger)  lvl  xp   board bench  items"]
    for s in d["seats"]:
        out.append(f"{s['seat']:>4}  {str(s['alive']):5}  {s['placement'] or '-':>5}  {s['hp']:>3}  {s['gold']:>4} "
                   f"({s['gold_from_ledger']:>3})   {s['level']:>3}  {s['xp']:>3}  {s['board']:>5} {s['bench']:>5}  "
                   + (", ".join(_sn(i) for i in s["items"]) or "-"))
    out.append("")
    for b in d["belts"]:
        h = b["holder"]
        out.append(f"Belt, seat {b['seat']}: holder " + (f"{_sn(h['champion'])} {h['star']}* on the {h['location']}"
                                                         + (f" at {b['holder_hex']}" if b["holder_hex"] else "")
                                                         if h else "none")
                   + (f"; {b['loose']} loose: {b['why_loose']}" if b["loose"] else ""))
    o = d["coach_observation"]
    if o is not None:
        out += ["", f"Coach's {o['stage']} observation: HP {o['hp']}, gold {o['gold']}, level {o['level']}, xp {o['xp']}",
                "  board: " + ", ".join(f"{_sn(u['champion'])} {u['star']}* @{u['hex']}"
                                        + (" (Belt)" if u["items"] else "") for u in o["board"]),
                "  bench: " + (", ".join(f"{_sn(u['champion'])} {u['star']}*" for u in o["bench"]) or "(empty)"),
                "  legal actions: " + ", ".join(f"{t} {n}" for t, n in o["legal_actions"].items()),
                "  keys: " + ", ".join(o["keys"])]
    rr = d["restore_from_each_coach_decision"]
    out += ["", "Round-start economy by the round it follows (kinds per live seat; none into a selection round):"]
    for stg, per in d["entry_economy"].items():
        kinds = sorted({tuple(v) for v in per.values()})
        out.append(f"   after {stg}: {len(per)} seats, " + ("; ".join(", ".join(k) for k in kinds) if kinds else "none"))
    out.append("Ranks at the stop (null = still in the game): " + ", ".join(f"{i}: {r}" for i, r in d["ranks"].items()))
    out += ["", f"Copy accounting: {d['conservation_errors'] or 'exact'}; formation errors: {d['formation_errors'] or 'none'}; "
                f"replay from the action log identical: {d['replay_log_identical']}; save -> restore at the stop "
                f"identical: {d['horizon_restore_identical']}; restore at each of the {len(rr)} "
                "coach decisions (stage/actions applied before it) and replay the rest: "
                + ", ".join(f"{r['stage']}/{r['prefix']} {r['identical']}" for r in rr)]
    return "\n".join(out) + "\n"


def publish_calendar(out: Path = CALENDAR_OUT) -> dict[str, Any]:
    d = calendar_demo(DEMO_SEED)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"schema": "tft-set19-lobby-full-board-calendar/v1",
                                                  "experimental": True, **d}, indent=1) + "\n", encoding="utf-8")
    cmd = "python -m tft_set19.lobby_full_board calendar"
    (out / "report.md").write_text(
        "# Full-board lobby: 4-5 to the 5-1 decision (development calendar slice)\n\n"
        f"```\n{cmd}\n```\n\n```\n{render_calendar(d).rstrip()}\n```\n", encoding="utf-8")
    return d


def publish_selection(out: Path = SELECTION_OUT) -> dict[str, Any]:
    spec = load_full_board_lobby(SELECTION_FIXTURE)
    runs = {str(sd): calendar_demo(sd, spec=spec, stop=SELECTION_STOP) for sd in SELECTION_SEEDS}
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"schema": "tft-set19-lobby-full-board-calendar/v1",
                                                  "experimental": True, "runs": runs}, indent=1) + "\n",
                                      encoding="utf-8")
    body = ["# Full-board lobby: 4-5 to the 5-5 decision (development calendar slice with a selection round)", "",
            "Seed 19, whose coach is eliminated at 5-3, and seed 970000, the first development seed whose coach "
            "reaches its 5-5 planning decision.", ""]
    for sd in SELECTION_SEEDS:
        cmd = (f"python -m tft_set19.lobby_full_board calendar --fixture {SELECTION_FIXTURE.relative_to(ROOT).as_posix()} "
               f"--seed {sd}")
        body += [f"## Seed {sd}", "", f"```\n{cmd}\n```", "", f"```\n{render_calendar(runs[str(sd)]).rstrip()}\n```", ""]
    (out / "report.md").write_text("\n".join(body), encoding="utf-8")
    return runs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.lobby_full_board", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay", help="settle the development fixture's 4-5 round and print the next observation")
    r.add_argument("--seed", type=int, default=DEMO_SEED)
    r.add_argument("--json", type=Path, help="write the full demo record")
    r.add_argument("--boards", type=Path, help="write each fight's concrete boards here (read back for the cross-check)")
    p = sub.add_parser("positioning", help="the coach's two placements on the development seeds, matched")
    p.add_argument("--json", type=Path)
    p.add_argument("--placements", type=Path, help="JSON object mapping two plan names to coach action lists")
    p.add_argument("--formation-actions", choices=("default_hex", "all_hexes"))
    sub.add_parser("publish", help=f"write {OUT.relative_to(ROOT)} and {CALENDAR_OUT.relative_to(ROOT)}")
    c = sub.add_parser("calendar", help="play the calendar fixture from 4-5 to the coach's first 5-1 decision")
    c.add_argument("--seed", type=int, default=DEMO_SEED)
    c.add_argument("--json", type=Path, help="write the full record")
    c.add_argument("--coach", default="[]", help="the coach's actions as a JSON list, in order (then hold)")
    c.add_argument("--formation-actions", choices=("default_hex", "all_hexes"))
    c.add_argument("--selection-draft", type=Path)
    ARMOR.add_options(c)
    c.add_argument("--fixture", type=Path, default=None,
                   help=f"a full-board calendar fixture (default {CALENDAR_FIXTURE.relative_to(ROOT)})")
    c.add_argument("--stop", default=None, help="stop at the coach's first planning turn of this stage "
                                                "(default 5-1, or 5-5 for the 5-5 fixture)")
    c.add_argument("--positioning", type=Path, default=None,
                   help="add an opponent_positioning profile (JSON file; behavior_seed = the lobby seed if absent)")
    a = ap.parse_args(argv)
    if a.cmd == "publish":
        publish()
        publish_calendar()
        publish_selection()
        print(f"wrote {OUT.relative_to(ROOT)}, {CALENDAR_OUT.relative_to(ROOT)} and {SELECTION_OUT.relative_to(ROOT)}")
        return 0
    if a.cmd == "calendar":
        try:
            acts = json.loads(a.coach)
        except json.JSONDecodeError as exc:
            ap.error(f"--coach is not JSON: {exc}")
        if not isinstance(acts, list):
            ap.error("--coach must be a JSON list of actions")
        fx = (a.fixture if a.fixture is None or a.fixture.is_absolute() else ROOT / a.fixture) or CALENDAR_FIXTURE
        patch = None
        if a.positioning is not None:
            pos = json.loads((a.positioning if a.positioning.is_absolute() else ROOT / a.positioning).read_text(
                encoding="utf-8"))
            patch = {"opponent_positioning": {"behavior_seed": a.seed, **pos}}
        if a.formation_actions:
            patch = {**(patch or {}), "formation_actions": a.formation_actions}
        patch = DRAFT.with_file(ARMOR.with_modes(patch, a), a.selection_draft)
        stop = a.stop or (SELECTION_STOP if fx.resolve() == SELECTION_FIXTURE.resolve() else CALENDAR_STOP)
        d = calendar_demo(a.seed, acts, spec=load_full_board_lobby(fx, patch), stop=stop)
        print(render_calendar(d), end="")
        if a.json:
            a.json.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
        ok = (all(c.get("match", True) for r in d["rounds"] for c in r.get("cross_check", [])) and d["replay_log_identical"]
              and d["horizon_restore_identical"]
              and all(r["identical"] for r in d["restore_from_each_coach_decision"]) and not d["conservation_errors"])
        return 0 if ok else 1
    if a.cmd == "replay":
        d = demo(a.seed, a.boards)
        print(render_demo(d), end="")
        if a.json:
            a.json.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
        return 0 if all(c.get("match", True) for c in d["cross_check"]) else 1
    placements = json.loads(a.placements.read_text(encoding="utf-8")) if a.placements else PLACEMENTS
    spec = load_full_board_lobby(FIXTURE, {"formation_actions": a.formation_actions}) if a.formation_actions else None
    res = positioning(placements=placements, spec=spec)
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1))
    if a.json:
        a.json.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
