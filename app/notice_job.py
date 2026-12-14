"""
Talking with a stranger rolls a low perception check that may show their job (Stell, 2026-12-15).

Asked "Should talking with someone be enough to show their trade?": "no, talking is enough to roll a low level
perception check in which you may get some simple information like a job."

With the census on, a person whose name the player has not learned is shown as what can be seen and every field
that says who they are is hidden (app/shown_as.py ``HIDDEN_FIELDS``). This is the engine's own passive roll, made
after the turn (no model call, nothing handed to the narrator, no time or energy):

  * **Who.** On a player's turn whose line deals with someone (``conversation.talks``: speech, a question, a word of
    talking, trading or greeting), each person the line is said to (the turn's talk resolution,
    ``context["conversation_turn"]["addressed"]``, which holds a tag, a name, the chip's pick and the census's
    "whoever answers" pick) and each person filed as speaking with the player this turn (``conversations``), whose
    name is not known. A foe of the open fight is not: it is a fight, not a talk. Looking or being present is not.
  * **The roll.** ``skill_checks.resolve_check`` for perception (wisdom), at the engine's "easy" difficulty, with the
    player's stats, skills and gear as every check; seeded by the turn, the campaign seed and the person, so a
    rewind and regenerate rolls the same.
  * **How often.** One roll per person per in-game day: a "conversation" is the day's dealings with that person.
    Talking again on the next turn, or walking off and back, rolls nothing new that day; a success is kept for good.
  * **What it gives.** A success (any: "simple information like a job", a hard success gives no more) is kept in
    the census seating state (``NOTICED_KEY``: per person what was noticed, the day and the turn), so it is in the
    save and in the turn's rewind record. shown_as then keeps that person's job fields (``SEEN_JOB_FIELDS``); the name,
    the label and everything else stay hidden. A failure shows and says nothing.
  * **Shown.** A success is added to the turn's response ``skill_checks`` (the roll banner, as every check); never to
    the turn's own result, which the narrator and the act readers read. Every roll goes to the dice audit
    (``dice_rolls``, source ``notice_job``) and a ledger note.
"""
from __future__ import annotations

from typing import Any

from app import turn_ledger

NOTICED_KEY = "noticed"
SKILL = "perception"
DIFFICULTY = "easy"  # skill_checks.DIFFICULTY_DC_SHIFT: the engine's own name for an easy check
SUCCESS = frozenset({"success", "critical_success"})
PER_TURN_MAX = 4
_DAY = 1440
_FLAVOR = "You notice what they do for a living."


def noticed(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = state.get(NOTICED_KEY) if isinstance(state, dict) else None
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


def job_noticed(state: dict[str, Any]) -> set[str]:
    """Npc ids (as text) whose job the player has noticed."""
    return {k for k, v in noticed(state).items() if "job" in (v.get("what") or [])}


def _talked_with(conn, conversation_turn: dict[str, Any] | None, player_input: str, turn: int) -> list[int]:
    from app.conversation import talks

    if not talks(player_input):
        return []
    codes = [str(c).upper() for c in ((conversation_turn or {}).get("addressed") or []) if str(c or "").strip()]
    out: list[int] = []
    for code in codes:
        row = conn.execute("SELECT id FROM npcs WHERE UPPER(code) = ?", (code,)).fetchone()
        if row is not None and int(row[0]) not in out:
            out.append(int(row[0]))
    try:
        for row in conn.execute("SELECT npc_id FROM conversations WHERE turn = ? AND npc_id IS NOT NULL", (int(turn),)):
            if int(row[0]) not in out:
                out.append(int(row[0]))
    except Exception:
        pass
    return out


def _kit(context: dict[str, Any]) -> dict[str, Any] | None:
    """The player's stats, skills, gear and check settings, as the turn's own checks read them; None when the save
    rolls no checks (skills or dice switched off)."""
    from app import world as W

    opts = ((context.get("settings") or {}).get("playthrough_options") or {}) \
        if isinstance(context.get("settings"), dict) else {}
    if not W._setup_flag_enabled(opts if isinstance(opts, dict) else {}, "skills_enabled", True):
        return None
    kit = W._clerk_haggle_inputs(context)
    if not (kit.get("check_settings") or {}).get("dice_checks_enabled"):
        return None
    kit["inventory"] = context.get("inventory") if isinstance(context.get("inventory"), list) else None
    kit["abilities"] = context.get("abilities") if isinstance(context.get("abilities"), list) else None
    return kit


def after_turn(conn, *, context: dict[str, Any], conversation_turn: dict[str, Any] | None, player_input: str,
               turn: int) -> list[dict[str, Any]]:
    """Roll for each stranger the player dealt with this turn; keep a success. ``context`` is the turn's state (the
    player's stats, skills, gear and settings), ``conversation_turn`` its talk resolution. Returns the successes'
    checks, for the turn's response only. Never raises; empty off the census."""
    try:
        from app import census

        if not census.enabled():
            return []
        return _after_turn(conn, context=context if isinstance(context, dict) else {},
                           conversation_turn=conversation_turn, player_input=player_input, turn=int(turn or 0))
    except Exception as exc:
        turn_ledger.note("notice", "job_roll_failed", error=f"{type(exc).__name__}: {exc}"[:200])
        return []


def _after_turn(conn, *, context: dict[str, Any], conversation_turn: dict[str, Any] | None, player_input: str,
                turn: int) -> list[dict[str, Any]]:
    from app import census_play, rng as rng_mod, shown_as
    from app.encounter_board import load_encounter
    from app.skill_checks import resolve_check

    ids = _talked_with(conn, conversation_turn if isinstance(conversation_turn, dict) else None, player_input, turn)
    if not ids:
        return []
    folk = shown_as.people(conn)
    board = load_encounter(conn)
    fighting = {str(f.get("code") or "").upper() for f in (board.get("foes") or []) if isinstance(f, dict)} \
        if board.get("active") else set()
    state = census_play.load_state(conn)
    record = noticed(state)
    day = int(census_play._minute(conn)) // _DAY
    wanted: list[dict[str, Any]] = []
    for rid in ids:
        person = folk.get(rid)
        if person is None or person["known"] or person["code"] in fighting:
            continue
        row = conn.execute("SELECT dead, died_turn FROM npcs WHERE id = ?", (rid,)).fetchone()
        if row is not None and (int(row[0] or 0) or int(row[1] or 0)):
            continue
        before = record.get(str(rid)) or {}
        if "job" in (before.get("what") or []) or int(before.get("day", -1)) == day:
            continue  # noticed already, or rolled in today's dealings with them
        wanted.append(person)
    if not wanted:
        return []
    kit = _kit(context)
    if kit is None:
        turn_ledger.note("notice", "job_roll_skipped", people=[p["code"] for p in wanted][:PER_TURN_MAX],
                         why="checks are switched off in this save")
        return []
    seed = rng_mod.campaign_seed(conn)
    shown: list[dict[str, Any]] = []
    for person in wanted[:PER_TURN_MAX]:
        rid = int(person["id"])
        check = resolve_check(
            skill_code=SKILL,
            difficulty=DIFFICULTY,
            player_stats=kit.get("player_stats") or {},
            player_skills=kit.get("player_skills") or [],
            inventory=kit.get("inventory"),
            abilities=kit.get("abilities"),
            settings=kit.get("check_settings"),
            context_note=f"Noticing what {person['shown_as']} does for a living while you deal with them.",
            rng=rng_mod.rng_for("notice_job", turn=turn, seed=int(seed), salt=str(rid)),
        )
        if check.get("enabled") is False or check.get("natural") is None:
            continue
        outcome = str(check.get("outcome") or "")
        ok = outcome in SUCCESS
        record[str(rid)] = {"what": ["job"] if ok else [], "outcome": outcome, "day": day, "turn": turn}
        rng_mod.record_roll(
            conn,
            {"turn": turn, "tag": f"check:{SKILL}", "kind": "check", "notation": f"1{check.get('dice') or 'd20'}",
             "rolls": [int(check["natural"])], "modifier": check.get("modifier") or 0,
             "raw_total": int(check["natural"]), "value": check.get("total") or 0, "band": outcome},
            turn=turn, source="notice_job",
            inputs={"dc": check.get("dc"), "degree": check.get("degree"), "npc_id": rid, "code": person["code"],
                    "noticed": "job" if ok else ""},
        )
        turn_ledger.note("notice", "job_noticed" if ok else "job_not_noticed", person=person["code"], npc_id=rid,
                         label=person["shown_as"], dc=check.get("dc"), natural=check.get("natural"),
                         total=check.get("total"), outcome=outcome, degree=check.get("degree"))
        if ok:
            lines = list(check.get("lines") or [])
            if lines:
                lines[-1] = _FLAVOR
            shown.append({**check, "flavor": _FLAVOR, "guidance": _FLAVOR, "lines": lines,
                          "display_block": "\n".join(lines), "notice": {"code": person["code"], "what": "job"}})
    state[NOTICED_KEY] = record
    census_play.save_state(conn, state)
    return shown
