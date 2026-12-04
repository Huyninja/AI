"""Counterbalanced development openings using the actual eight seats of a full-board fixture."""

from __future__ import annotations

import copy
from pathlib import Path

from .lobby import LobbyError
from .lobby_full_board import _merged_doc
from .scenario import deep_merge


N_CASES = 64
ECONOMY = ("hp", "gold", "level", "xp", "streak")


def assignments(case: int) -> list[tuple[int, int]]:
    """Return (board source, economy source) for each destination seat."""
    if type(case) is not int or not 0 <= case < N_CASES:
        raise ValueError("opening case must be an integer from 0 through 63")
    board_shift, economy_shift = divmod(case, 8)
    return [((seat + board_shift) % 8, (seat + economy_shift) % 8) for seat in range(8)]


def with_opening(fixture: str | Path, case: int | None, patch: dict | None = None) -> dict | None:
    """Compose the opening with the effective fixture. The original case preserves replay identity."""
    if case is None:
        return patch
    assignment = assignments(case)
    if case == 0:
        return patch
    source = _merged_doc(Path(fixture), patch)["seats"]
    if [s["seat"] for s in source] != list(range(8)):
        raise LobbyError("starting-board rotations require eight seats numbered 0 through 7")
    updates = {}
    for seat, (b, e) in enumerate(assignment):
        board, eco = source[b], source[e]
        count = sum(h.get("count", 1) for h in board["holdings"] if h["location"] == "board")
        if count > eco["level"]:
            raise LobbyError(f"opening case {case}, seat {seat}: {count} fielded units exceed level {eco['level']}")
        updates[str(seat)] = {**{k: eco[k] for k in ECONOMY}, "holdings": board["holdings"],
                              "bench_free_slots": board["bench_free_slots"], "shop": board.get("shop"),
                              "item_bench": board.get("item_bench", []), "label": f"opening board {b}, economy {e}"}
    # Allow callers to use integer seat keys, as accepted by the fixture parser. One update per seat.
    extra = copy.deepcopy(patch or {})
    if extra.get("seats"):
        extra["seats"] = {str(i): values for i, values in extra["seats"].items()}
    return deep_merge(extra, {"seats": updates})
