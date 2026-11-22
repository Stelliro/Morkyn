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
def turn_gate(active: bool = True, start: int = 0) -> Iterator[dict[str, Any] | None]:
    """Hold place writes to accepted moves for the length of one player's turn.

    ``start`` is the player's place when the turn began (for allow_person).
    """
    if not active:
        yield None
        return
    gate: dict[str, Any] = {"accepted": "", "refused": [], "start": int(start or 0)}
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


def allow_person(conn, npc_id: Any, to_id: Any, caller: str, *, cause: str = "") -> bool:
    """May ``caller`` move this person to ``to_id`` now? The one gate on moving a person who is with the player.

    The people the player is with stay with the player, and the people at the
    place the player just left stay there, unless the caller has a cause on
    record (``cause``: the story shows them going, they are the player's
    companions, the player's line takes them along). The model's CAST off, a
    figure hint matched to a known name, or an op's LOC is no such cause
    (staged run 2026-11-23 full8: factions T13 Juetta and persist T4 Crider
    cast off to the town row while still at the pier and the road; map T17 the
    shopkeeper Quentin Venn brought to the pier by a "balding man" in a shop
    scene after the player typed "#L1"). Outside a player's turn every write
    stands. Refusals are noted with the caller's name.
    """
    gate = _GATE.get()
    if gate is None or cause:
        return True
    try:
        row = conn.execute("SELECT location_id, name, code FROM npcs WHERE id = ?", (int(npc_id or 0),)).fetchone()
        here_row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    except Exception:
        return True
    if row is None:
        return True
    at = int((row[0] if row else 0) or 0)
    here = int((here_row[0] if here_row else 0) or 0)
    start = int(gate.get("start") or 0) or here
    try:
        target = int(to_id or 0)
    except (TypeError, ValueError):
        target = 0
    if target == at or not at:
        return True
    why = ""
    if at == here:
        why = "with the player"
    elif at == start and here != start and target == here:
        why = "at the place the player left; nothing shows them coming along"
    if not why:
        return True
    gate["refused"].append(caller)
    turn_ledger.note("npc", "person_move_refused", caller=caller, name=str(row[1] or ""), code=str(row[2] or ""),
                     from_id=at, to_id=target, why=why)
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
