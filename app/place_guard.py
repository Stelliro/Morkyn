"""The one gate on writing where the player is, during a player's turn.

Rounds 4 to 6 of the staged runs each put more movement paths behind
world._hold_unasked_move and each found another path that wrote the player's
place without passing it (staged run 2026-11-23 full7: a town walk on a
greeting, a town entry on a line that studied cobbles). So the guard sits at
the writes themselves, not at a list of the paths that lead to them:

- world._apply_player (the turn's place change),
- town_moves.apply_town_turn (a town walk or entry) and town_moves.write_position
  (the town position moved within a town cell),
- town_moves.enter_town / follow_marker (the place following the map marker),
- town_moves._commit_walk (the map button and click-walk: outside a turn, so
  never gated).

While a player's turn is applied (world.apply_turn opens the gate), a write
that changes the player's place is made only after the movement rules
accepted a move this turn: a move that passed the one unasked-move test (the
line asks to go, a typed place code, a forced move shown in the prose), or a
story walk the line asked for. Anything else is refused and noted with the
caller's name. Outside a turn (setup, the opening, undo and rewind, the map
button, debug commands) there is no gate and every write stands.
"""
from __future__ import annotations

import contextlib
from contextvars import ContextVar
from typing import Any, Iterator

from app import turn_ledger

_GATE: ContextVar[dict[str, Any] | None] = ContextVar("place_guard_gate", default=None)


@contextlib.contextmanager
def turn_gate(active: bool = True) -> Iterator[dict[str, Any] | None]:
    """Hold place writes to accepted moves for the length of one player's turn."""
    if not active:
        yield None
        return
    gate: dict[str, Any] = {"accepted": "", "refused": []}
    token = _GATE.set(gate)
    try:
        yield gate
    finally:
        _GATE.reset(token)


def active() -> bool:
    return _GATE.get() is not None


def accept(why: str) -> None:
    """The movement rules accepted a move this turn (``why`` names the rule)."""
    gate = _GATE.get()
    if gate is not None and why:
        gate["accepted"] = str(why)


def withdraw() -> None:
    """A later check held the move the rules had accepted."""
    gate = _GATE.get()
    if gate is not None:
        gate["accepted"] = ""


def accepted() -> str:
    gate = _GATE.get()
    return str(gate.get("accepted") or "") if gate is not None else "no_gate"


def allow(caller: str, **detail: Any) -> bool:
    """May ``caller`` change the player's place now? Refusals are noted with the caller's name."""
    gate = _GATE.get()
    if gate is None or gate.get("accepted"):
        return True
    gate["refused"].append(caller)
    turn_ledger.note("movement", "place_write_refused", caller=caller,
                     why="no move was accepted this turn", **detail)
    return False


def allow_place(conn, to_id: Any, caller: str) -> bool:
    """``allow`` for a write of player.current_location_id = ``to_id``; writing the same place always stands."""
    if _GATE.get() is None:
        return True
    try:
        row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
        here = int((row[0] if row else 0) or 0)
    except Exception:
        here = 0
    try:
        target = int(to_id or 0)
    except (TypeError, ValueError):
        target = 0
    if target == here:
        return True
    return allow(caller, from_id=here, to_id=target)
