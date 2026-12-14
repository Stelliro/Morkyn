"""
The held move, offered on screen (Stell, 2026-10-24, #46/#76; the prompt asked for 2026-12-15).

When the story ends a scene somewhere the player's line did not go, the movement rules hold the
move instead of making it and put the place's name on the movement report as ``held_offer``
(app/world.py ``_hold_unasked_move`` and ``_hold_silent_turn_move``, the player-named path, and
app/where_ended.py). This module keeps the newest such offer in one settings row so the page can
ask "Walk to the Ruined Tower? Yes / No".

* One offer at a time, in the ``held_move_offer`` settings row (snapshotted with the turn, so a
  rewind and a save slot carry it; a new game deletes it with the other turn rows).
* It ends when the player answers it (No: POST /api/move-offer/dismiss; Yes: the page sends an
  ordinary turn whose line asks for the move), when the player's place changes by any means, when
  the player's next own turn is played, and when a new game or a load replaces the save.
* Nothing here moves anyone. Yes is a turn like any typed one, so the engine's own move
  resolution, travel time and opening hours decide where the player ends.
"""
from __future__ import annotations

import json
from typing import Any

from app import turn_ledger

SETTING_KEY = "held_move_offer"


def _read(conn) -> dict[str, Any] | None:
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (SETTING_KEY,)).fetchone()
    except Exception:
        return None
    if not row or row[0] in (None, ""):
        return None
    try:
        raw = json.loads(row[0])
    except (TypeError, ValueError):
        return None
    return raw if isinstance(raw, dict) and str(raw.get("name") or "").strip() else None


def _write(conn, offer: dict[str, Any] | None) -> None:
    if offer is None:
        conn.execute("DELETE FROM settings WHERE key = ?", (SETTING_KEY,))
        return
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (SETTING_KEY, json.dumps(offer, ensure_ascii=True, separators=(",", ":"))),
    )


def _here_id(conn) -> int:
    try:
        row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    except Exception:
        return 0
    return int((row[0] if row else 0) or 0)


def _code_on_record(conn, name: str) -> str:
    """The place's code when exactly one place on record has this name; an ambiguous name resolves to nothing."""
    try:
        rows = conn.execute(
            "SELECT code FROM locations WHERE LOWER(TRIM(name)) = LOWER(TRIM(?))", (name,)
        ).fetchall()
    except Exception:
        return ""
    codes = {str(r[0] or "").upper() for r in rows if str(r[0] or "").strip()}
    return next(iter(codes)) if len(codes) == 1 else ""


def current(conn) -> dict[str, Any] | None:
    """The open offer, or None. An offer made at a place the player has since left has ended."""
    offer = _read(conn)
    if offer is None:
        return None
    if int(offer.get("at_location_id") or 0) != _here_id(conn):
        end(conn, "place_changed")
        return None
    return offer


def end(conn, why: str) -> dict[str, Any] | None:
    """Close the open offer (answered, place changed, a newer turn, dismissed). Returns the closed offer."""
    offer = _read(conn)
    if offer is None:
        return None
    _write(conn, None)
    turn_ledger.note("movement", "held_move_offer_ended", why=why, destination=str(offer.get("name") or ""),
                     code=str(offer.get("code") or ""), held_turn=int(offer.get("turn") or 0))
    return offer


def after_turn(conn, movement_report: Any, *, input_kind: str, turn: int) -> dict[str, Any]:
    """After the turn's move is applied: end the old offer where it ends, store this turn's held move. A trace."""
    out: dict[str, Any] = {}
    old = _read(conn)
    here = _here_id(conn)
    if old is not None:
        if int(old.get("at_location_id") or 0) != here:
            reached = bool(old.get("code")) and conn.execute(
                "SELECT 1 FROM locations WHERE id = ? AND UPPER(code) = ?", (here, str(old["code"]).upper())
            ).fetchone() is not None
            end(conn, "answered_arrived" if reached else "place_changed")
            out["ended"] = "answered_arrived" if reached else "place_changed"
        elif input_kind == "player":
            # The player's own turn, whatever it says: an old offer does not hang around.
            end(conn, "player_turn")
            out["ended"] = "player_turn"
    report = movement_report if isinstance(movement_report, dict) else {}
    name = str(report.get("held_offer") or "").strip()
    if not name:
        return out
    code = _code_on_record(conn, name)
    if code and conn.execute("SELECT 1 FROM locations WHERE id = ? AND UPPER(code) = ?", (here, code)).fetchone():
        turn_ledger.note("movement", "held_move_offer_not_kept", destination=name, code=code,
                         why="the held place is where the player already stands")
        out["not_kept"] = name
        return out
    from_code = ""
    try:
        row = conn.execute("SELECT code FROM locations WHERE id = ?", (here,)).fetchone()
        from_code = str((row[0] if row else "") or "")
    except Exception:
        pass
    replaced = _read(conn)
    offer = {"name": name, "code": code, "turn": int(turn), "at_location_id": here, "at_code": from_code,
             "rule": str(report.get("rule") or "")}
    _write(conn, offer)
    turn_ledger.note("movement", "held_move_offer_kept", destination=name, code=code, rule=offer["rule"],
                     replaced=str((replaced or {}).get("name") or ""))
    out["kept"] = {"name": name, "code": code}
    return out


def _shown_name(offer: dict[str, Any]) -> str:
    name = " ".join(str(offer.get("name") or "").split())
    if not offer.get("code"):
        # A place the story made and nothing stored: written as the story wrote it ("ruined tower").
        if name == name.lower():
            name = " ".join(w[:1].upper() + w[1:] for w in name.split())
        if not name.lower().startswith(("the ", "a ", "an ")):
            name = f"the {name}"
    return name


def yes_line(offer: dict[str, Any]) -> str:
    """The player's line Yes sends: the place's code as a typed one, or a plain line naming a place not on record."""
    code = str(offer.get("code") or "").strip().upper()
    if code:
        # A line that is only a place code is the player going there, bound with no ask (entity_kinds.bare_code).
        return f"#{code}"
    name = " ".join(str(offer.get("name") or "").split())
    if not name.lower().startswith(("the ", "a ", "an ")):
        name = f"the {name}"
    return f"I go to {name}"


def state_view(conn) -> dict[str, Any] | None:
    """get_state's ``move_offer``: what the prompt shows and what Yes sends, nothing more."""
    offer = current(conn)
    if offer is None:
        return None
    place = _shown_name(offer)
    return {"label": f"Walk to {place}?", "place": place, "line": yes_line(offer), "turn": int(offer.get("turn") or 0)}
