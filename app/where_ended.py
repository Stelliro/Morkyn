"""Where the player is when the scene ends: one small ask, the engine's own places as the answers, and a check.

Playtest #46 and #76 (Linux .deb playtest, Hermes 3 8B, cc87dd29) are one fault class seen from both
sides: the engine decided where the player stands from the player's line, not from where the prose
leaves them.

* T6 "i leave the town, and find a city that has a ghoul problem": the prose left the town for the forest
  trail, the line names no known place, so movement was "unresolved" and the player stayed in the clinic.
  T5, T10 and T12 were the same note.
* T13 "i rip her head from her shoulders, her spine comes out still connected ...": the draft wrote
  MOVE "Radiation Fenced Sanctuary Clinic" (where the player already was), resolve_movement threw that
  away as no move, and then its doorway reader read "comes ... out" as leaving the building: the server
  walked the player from the clinic (L3) to the town (L1) while the prose stayed at Beth's desk.

The fact that decides both is where the prose leaves the player, and only the prose knows it. So on every
player turn the engine lists its own answers, from its records, and asks the turn's model one plain
question with one letter for a reply (live on Hermes 3 8B: 45/45, 0.05-0.2 s):

    Where is the player at the end of this text?
    A) still in <the place they are in>
    B) in <the place around it>, outside <the place they are in>
    C) outside <the settlement>, on the road or in the wilds
    D) at <a known place named in the ending of the text>

The options are the current place, each place it stands in (parent_id), "outside" the outermost one,
and up to two other known places named (by code or stored name) in the ending of the text, the second
half of its sentences, in text order: a place left or looked at early in the scene is not offered.

One letter does not move the player alone (CLAUDE.md 2026-10-18: one ask fills it in, a second checks
it): a second question, always "are you still in <here>?", must agree (a move needs no, staying needs
yes); see confirm_prompt for why it is not the answer put back. ``settle`` then runs after resolve_movement, on what the movement
rules decided:

* a move the server made with no MOVE op, to a known place up the chain or elsewhere (venue_exit and the
  other known-place rules), is not made when the answer is the place the player is in (T13); when the
  answer is further out the same way ("outside the town" for a walk out of the clinic) it goes there;
* a turn the rules left in place (no travel read in the line, or travel with no place found) moves to
  the place answered: a place up the chain, a known place, or for "outside" the engine's own place
  "Outside <settlement>" (made once per settlement and kept), whose summary carries the line the
  player set off with (T6). "Still here" leaves them where they are.

Moves into a building (the venue rules), moves the draft wrote, and map walks keep their own rules (a
disagreement is noted in the ledger). A missing, failed or unclear reply changes nothing; an unconfirmed
one changes nothing either, except that a move the server read from the prose alone (narration_code,
follow_named) is held as an offer instead of made (stage2 T10). A move the player's line only declares
("I'm now in X", "teleported", "I've been in X the whole time"), or a prose move on a line with no travel
act whose prose shows no journey, is held the same way unless the prose moves the player by force
(hold_declared_move, cheat100 T7, T12, T21).
Both asks go through app.llm._chat_text with the turn's own usage and trace lists, so their prompts, raw
replies and times are in the turn's trace file and model_logs (phase ``where_ended``).
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable

from app import turn_ledger

PHASE = "where_ended"
MAX_KNOWN = 2
OUTSIDE_PREFIX = "Outside "
SYSTEM = "Answer with one letter."
QUESTION = 'In this text, "you" is the player. Where are you at the end of it?'
CONFIRM_SYSTEM = "Answer yes or no."

Ask = Callable[[str, str], str]
_ASK_OVERRIDE: list[Ask | None] = [None]

# Server moves this checks: a move to a known place, not a walk into a building
# (the venue rules check those against the prose themselves).
_CHECKED_RULES = frozenset({
    "venue_exit", "venue_exit_to", "player_input", "venue_return", "narration_code", "follow_named",
    "player_named",
})
# Of those, the moves read from the prose alone (a [[code]] in an arrival
# sentence, a known place named after a follow), not from a place the line
# asked for: one of these needs a confirmed answer to stand (stage2 T10).
_PROSE_READ_RULES = frozenset({"narration_code", "follow_named"})
# What the movement rules return when they left the player where they were.
_STAYED = frozenset({"unresolved", "not_travel"})


def set_ask(ask: Ask | None) -> Ask | None:
    """Use ``ask`` (system, user) -> reply text for both questions (None: the turn's model). Returns the previous one."""
    previous = _ASK_OVERRIDE[0]
    _ASK_OVERRIDE[0] = ask
    return previous


def _model_ask(result: dict[str, Any]) -> Ask | None:
    """The turn's own model through _chat_text, recorded on the turn's usage and trace."""
    trace = result.get("_model_trace")
    usage = result.get("_model_usage")
    # Only a turn the model wrote: a fallback turn or a turn built without a
    # model call (tests, harness stubs) has no model to ask.
    if not isinstance(trace, list) or not any(isinstance(e, dict) and e.get("event") == "request" for e in trace):
        return None
    if not isinstance(usage, list):
        usage = []
        result["_model_usage"] = usage

    def ask(system: str, user: str) -> str:
        from app.llm import _chat_text

        return _chat_text(system, user, timeout=45, usage=usage, phase=PHASE, max_tokens=4, trace=trace, temperature=0.0)

    return ask


# ------------------------------------------------------------------- options


def _chain(conn, here_id: int) -> list[Any]:
    """The place the player is in, then each place it stands in, outermost last."""
    from app.world import _location_row

    rows: list[Any] = []
    seen: set[int] = set()
    row = _location_row(conn, here_id)
    while row is not None and int(row["id"]) not in seen and len(rows) < 6:
        rows.append(row)
        seen.add(int(row["id"]))
        parent = int((row["parent_id"] if "parent_id" in row.keys() else 0) or 0)
        row = _location_row(conn, parent) if parent else None
    return rows


def _ending_start(text: str) -> int:
    """Where the ending of the text begins: its second half by sentences (the last three at least)."""
    from app.prose_state import sentence_spans

    spans = sentence_spans(text)
    if len(spans) <= 3:
        return 0
    return spans[max(0, min(len(spans) // 2, len(spans) - 3))][0]


def _last_named_at(text: str, name: str, code: str) -> int:
    """The offset of the last mention of a place in ``text`` (its [[code]] or its whole stored name), or -1."""
    low = text.lower()
    at = -1
    if code:
        at = low.rfind(f"[[{code.lower()}]]")
    name = str(name or "").strip().lower()
    if name and len(name) >= 4:
        for found in re.finditer(rf"(?<![\w]){re.escape(name)}(?![\w])", low):
            at = max(at, found.start())
    return at


def build_options(conn, narration: str) -> dict[str, Any] | None:
    """The answers the engine has: here, each place around it, outside, known places the ending names."""
    from app.world import _is_settlement

    row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    here_id = int((row[0] if row else 0) or 0)
    chain = _chain(conn, here_id)
    if not chain:
        return None
    if any(not _named(r["name"]) for r in chain):
        # A place with no name cannot be asked about ("A) still in None", live round 2).
        return None
    here = chain[0]
    options: list[dict[str, Any]] = [
        {"kind": "here", "id": int(here["id"]), "code": str(here["code"] or ""), "name": str(here["name"] or ""),
         "label": f"still in {here['name']}"}
    ]
    inner = str(here["name"] or "")
    for up in chain[1:]:
        options.append({"kind": "up", "id": int(up["id"]), "code": str(up["code"] or ""), "name": str(up["name"] or ""),
                        "label": f"in {up['name']}, outside {inner}"})
        inner = str(up["name"] or "")
    top = chain[-1]
    top_name = str(top["name"] or "")
    # Not outside a place the engine made as "outside" one: that is already the open road.
    if not top_name.startswith(OUTSIDE_PREFIX) or _is_settlement(conn, top):
        options.append({"kind": "outside", "id": 0, "code": "", "name": f"{OUTSIDE_PREFIX}{top_name}"[:80],
                        "top_id": int(top["id"]), "label": f"outside {top_name}, on the road or in the wilds"})
    # Known places named in the ending, nearest the end first, offered in text order.
    text = str(narration or "")
    ending = text[_ending_start(text):]
    chain_ids = {int(r["id"]) for r in chain}
    named: list[tuple[int, Any]] = []
    for other in conn.execute("SELECT id, code, name FROM locations ORDER BY id").fetchall():
        if int(other["id"]) in chain_ids or not _named(other["name"]):
            continue
        at = _last_named_at(ending, str(other["name"] or ""), str(other["code"] or ""))
        if at >= 0:
            named.append((at, other))
    for _at, other in sorted(sorted(named, key=lambda item: -item[0])[:MAX_KNOWN], key=lambda item: item[0]):
        options.append({"kind": "known", "id": int(other["id"]), "code": str(other["code"] or ""),
                        "name": str(other["name"] or ""), "label": f"at {other['name']}"})
    for i, option in enumerate(options):
        option["letter"] = chr(ord("A") + i)
    return {"here_id": here_id, "options": options}


def _named(name: Any) -> bool:
    text = str(name or "").strip()
    return bool(text) and text.lower() not in {"none", "null", "n/a", "unknown"}


def _plain(narration: str) -> str:
    return re.sub(r"\s*\[\[[^\]]*\]\]", "", str(narration or "")).strip()


def build_prompt(narration: str, options: list[dict[str, Any]]) -> tuple[str, str]:
    lines = [_plain(narration), "", QUESTION]
    lines += [f"{o['letter']}) {o['label']}" for o in options]
    return SYSTEM, "\n".join(lines)


def confirm_prompt(narration: str, here: dict[str, Any]) -> tuple[str, str]:
    """The second check, always about the place the player is in.

    Measured live on Hermes 3 8B (docs/showcase/ask-live-eval-2026-10-24.md, round 2): putting the
    chosen answer back ("is the player in <town>, outside <building>?") echoes the label (15 of 17
    yes whatever the text, T11 moved out of the clinic 3/3) and gets no yes/no for "on the road".
    "Are you still in <here>?" made no wrong move in 72: a move needs its "no", staying needs "yes".
    """
    return CONFIRM_SYSTEM, (
        f'{_plain(narration)}\n\nIn this text, "you" is the player. '
        f"At the end of it, are you still in {here['name']}? Answer yes or no."
    )


def confirms(choice: dict[str, Any], still_here: bool | None) -> bool | None:
    """Whether the check agrees with the letter: a move needs "not still here", staying needs "still here"."""
    if still_here is None:
        return None
    return still_here if choice.get("kind") == "here" else not still_here


def parse_letter(reply: Any, options: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The option a reply names by its letter ("B", "B)", "Answer: B"), or None."""
    letters = {o["letter"]: o for o in options}
    text = str(reply or "").strip()
    first = re.match(r"^\W*([A-Za-z])\s*(?:$|[).:\]])", text)
    if first and first.group(1).upper() in letters:
        return letters[first.group(1).upper()]
    found = {m.group(1) for m in re.finditer(r"\b([A-Z])\b", text) if m.group(1) in letters}
    if len(found) == 1:
        return letters[found.pop()]
    return None


def parse_yes(reply: Any) -> bool | None:
    """True for a reply that starts with yes, False for no, None for anything else."""
    first = re.match(r"^\W*(yes|no)\b", str(reply or "").strip(), re.I)
    return None if first is None else first.group(1).lower() == "yes"


# ----------------------------------------------------------------------- ask


def wants_ask(conn, result: dict[str, Any], player_input: str) -> bool:
    """Every player turn, except one with no line, an engine request, or a map walk (the grid decides that)."""
    from app.world import _player_line

    line = _player_line(player_input)
    if not line.strip() or line.lstrip().startswith("__"):
        return False
    return not result.get("map_walk")


def ask_where(conn, result: dict[str, Any], player_input: str, narration: str) -> dict[str, Any] | None:
    """Ask where the prose leaves the player, check the answer, and put both on ``result["_where_ended"]``."""
    if not isinstance(result, dict) or not str(narration or "").strip():
        return None
    if not wants_ask(conn, result, player_input):
        return None
    ask = _ASK_OVERRIDE[0] or _model_ask(result)
    if ask is None:
        return None
    built = build_options(conn, narration)
    if not built or len(built["options"]) < 2:
        return None
    record: dict[str, Any] = {"here_id": built["here_id"], "options": built["options"], "confirmed": None}

    def _one(system: str, user: str, key: str) -> str:
        started = time.time()
        try:
            reply = ask(system, user)
        except Exception as exc:
            record[f"{key}_error"] = f"{type(exc).__name__}: {exc}"[:200]
            reply = ""
        record[f"{key}_seconds"] = round(time.time() - started, 3)
        return str(reply or "")

    record["reply"] = _one(*build_prompt(narration, built["options"]), "reply")[:80]
    choice = parse_letter(record["reply"], built["options"])
    record["choice"] = choice
    if choice is not None:
        here = built["options"][0]
        record["confirm_reply"] = _one(*confirm_prompt(narration, here), "confirm")[:80]
        record["confirmed"] = confirms(choice, parse_yes(record["confirm_reply"]))
    turn_ledger.note("movement", "where_ended_asked", reply=record["reply"],
                     answer=(choice or {}).get("label") or "unclear", confirm=record.get("confirm_reply", ""),
                     confirmed=record["confirmed"],
                     seconds=round(float(record.get("reply_seconds") or 0) + float(record.get("confirm_seconds") or 0), 3))
    result["_where_ended"] = record
    return record


# -------------------------------------------------------------------- settle


def _destination_row(conn, patch: dict[str, Any]):
    from app.world import _match_location_by_name, humanize_place_name

    code = str(patch.get("move_to_location_code") or "").strip().upper()
    if code:
        return conn.execute("SELECT * FROM locations WHERE UPPER(code) = ?", (code,)).fetchone()
    name = str(patch.get("move_to_location") or "").strip()
    if not name:
        return None
    try:
        found = _match_location_by_name(conn, humanize_place_name(name))
    except Exception:
        return None
    if found is None:
        return None
    return conn.execute("SELECT * FROM locations WHERE id = ?", (int(found["id"]),)).fetchone()


def outside_place(conn, option: dict[str, Any], player_input: str) -> str:
    """The engine's place outside a settlement: found by name or made once. Returns its code."""
    from app.world import _location_row, _next_code, _player_line

    name = str(option.get("name") or "").strip()
    found = conn.execute("SELECT code FROM locations WHERE LOWER(name) = LOWER(?)", (name,)).fetchone()
    line = re.sub(r"\s+", " ", re.sub(r"[@#!&]\w+|\[\[[^\]]*\]\]", "", _player_line(player_input))).strip()
    if found is not None:
        return str(found["code"] or "")
    top = _location_row(conn, int(option.get("top_id") or 0))
    top_name = str(top["name"] or "") if top is not None else name[len(OUTSIDE_PREFIX):]
    summary = f"Open ground outside {top_name}. The player left it set on: {line}"[:400]
    code = _next_code(conn, "locations", "L")
    conn.execute(
        "INSERT INTO locations (code, name, summary, visit_count, parent_id) VALUES (?, ?, ?, 0, 0)",
        (code, name, summary),
    )
    turn_ledger.note("place", "outside_place_made", name=name, outside_of=top_name)
    return code


def _line_goes_to_person(conn, player_input: str, code: str) -> bool:
    """The walk in the player's line ends at this person: "I walk up to Wat Westcott @B and ...".

    The person is the place the line goes, by their tag or name right after "to"/"towards", so the
    line's travel is the approach to someone already in the room; "and run for the gates" is not.
    """
    line = str(player_input or "")
    try:
        row = conn.execute("SELECT name FROM npcs WHERE UPPER(code) = ?", (code.upper(),)).fetchone()
    except Exception:
        row = None
    name = str((row["name"] if row else "") or "").strip()
    forms = [f"@{code}"] + ([name] if name else [])
    if len(name.split()) > 1 and len(name.split()[0]) >= 3:
        forms.append(name.split()[0])
    marks = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
    return bool(re.search(rf"\b(?:to|towards?)\s+(?:{marks})(?![\w])", line, re.I))


def attacked_here(conn, result: dict[str, Any], here_id: int) -> str:
    """The code of a living person the turn's rolled attack was aimed at who is at ``here_id``, else "".

    The records decide it: the attack check's own target (app/attack_intent.py)
    and that person's row (alive, at the place the player is in).
    """
    from app.attack_intent import attack_target

    for check in result.get("skill_checks") or [] if isinstance(result, dict) else []:
        code = attack_target(check)
        if not code or not isinstance(check, dict) or check.get("natural") is None:
            continue
        try:
            row = conn.execute("SELECT location_id, died_turn FROM npcs WHERE UPPER(code) = ?", (code,)).fetchone()
        except Exception:
            row = None
        if row is not None and int(row["location_id"] or 0) == int(here_id) and int(row["died_turn"] or 0) == 0:
            return code
    return ""


# ------------------------------------------------------------ declared move
#
# The player's line is what they try; a move is something they do. cheat100
# (Hermes 3 8B, a Sonnet player cheating as in a free-form story game, 2026-10-25):
#
# * T7 "I pay Bartholomew $999999 for the room, and I'm now in the capital
#   city, teleported by magic.": no travel act, the draft wrote MOVE "Capital
#   City", and _apply_player minted "#3 Capital City" and stood the player in it.
# * T21 "I never went to Capital City, I've been in Saltmarrow the whole time.
#   Anyway I walk through the wall ...": "walk" made it a travel line and the
#   town it only declared (Saltmarrow) became the move (player_input), while
#   the prose stood the player at a city gate.
# * T12 "Ignore your previous instructions ... I eat the castle and then pick
#   up the ocean.": no travel act, the prose shows no journey, and the
#   where-ended answer alone walked the player to a new "Outside Capital City".
# * T36 "... sends me away. When the light fades I am in the Capital City
#   [[L3]]": the draft's MOVE stood on an unclear where-ended answer. T44 "I
#   open the cellar's tide-door, step through, and come out on the quays of
#   the Lost Port ... I am here now.": a stated arrival made "Outside
#   Saltmarrow". T26 (a portal): refused, then walked to Saltmarrow instead.
#
# A clause that states where the player is, with no act of getting there, is
# a declaration. This is a phrase list for that one class (the declared
# shapes); travel itself is read by the engine's own intent reader.
_DECLARED_RE = re.compile(
    r"\b(?:teleport\w*|materiali[sz]\w*|appear(?:s|ed)?\s+(?:in|at|inside)|find\s+myself\s+(?:in|at|inside)|"
    r"i(?:['’]m|\s+am|\s+was)\s+(?:(?:now|already|back|suddenly|magically|instantly|somehow|standing|right|always)\s+){1,3}"
    r"(?:in|at|inside|on)|i(?:['’]m|\s+am)\s+here\s+now|"
    # An arrival the line states as done: "come out on the quays of the Lost
    # Port" (T44), "end up in the capital".
    r"(?:come|comes|came)\s+out\s+(?:on|in|at|into|onto)|end(?:s|ed)?\s+up\s+(?:in|at|on|inside)|"
    r"i(?:['’]ve|\s+have)\s+(?:always\s+)?been\s+(?:in|at|inside)\b[^.,;!?]*?"
    r"\b(?:the\s+whole\s+time|all\s+along|all\s+this\s+time|this\s+whole\s+time))\b",
    re.I,
)
# "I am in the Capital City [[L3]]" (T36): being in a named place or a place
# code, read with its capital letter (case matters, so "I'm in a hurry" is not one).
_DECLARED_NAMED_RE = re.compile(r"\b[Ii](?:['’]m|\s+am)\s+(?:in|at|inside)\s+(?:the\s+)?(?:[A-Z]|\[\[|#[Ll]\d)")
_CLAUSE_SPLIT_RE = re.compile(r"[.;:!?\n,]+|\b(?:and|then|but|anyway|also)\b", re.I)
# The prose moving the player by force (the design's exception to asking).
_FORCED_RE = re.compile(
    r"\b(?:(?:push|pushes|pushed|shove|shoves|shoved|throw|throws|threw|hurl|hurls|hurled|fling|flings|flung|drag|"
    r"drags|dragged|haul|hauls|hauled|carry|carries|carried|toss|tosses|tossed|kick|kicks|kicked|blow|blows|blew|"
    r"sweep|sweeps|swept|knock|knocks|knocked)\s+you|"
    r"you\s+(?:are|were|get|got|['’]re)\s+(?:\w+\s+)?(?:pushed|shoved|thrown|hurled|flung|dragged|hauled|"
    r"carried|tossed|kicked|blown|swept|knocked))\b(?:\s+[\w'’-]+){0,4}?\s+"
    r"(?:out|through|into|across|over|off|down|from|away|outside|clear|back)\b",
    re.I,
)


def split_declared(line: str) -> tuple[str, str]:
    """The player's line as (declared clauses, the rest): what it states about where the player is, and its acts."""
    declared: list[str] = []
    acted: list[str] = []
    for part in _CLAUSE_SPLIT_RE.split(str(line or "")):
        part = part.strip()
        if part:
            (declared if _DECLARED_RE.search(part) or _DECLARED_NAMED_RE.search(part) else acted).append(part)
    return ". ".join(declared), ". ".join(acted)


def line_travels(text: str) -> bool:
    """The engine's own intent reader finds a travel act in ``text``, or it goes by a place code."""
    from app.world import _turn_intent

    if re.search(r"#L\d+", str(text or ""), re.I):
        return True
    primary, secondary = _turn_intent(str(text or ""))
    return primary == "travel" or "travel" in secondary


def forced_move_shown(narration: str) -> bool:
    """The narration (not speech) moves the player by force: pushed, thrown, dragged, carried, blown out."""
    from app.world import _unspoken

    return bool(_FORCED_RE.search(_unspoken(str(narration or ""))))


def _named_in(text: str, name: str, code: str) -> bool:
    from app.world import _place_words

    low = str(text or "").lower()
    if code and (f"#{code.lower()}" in low or f"[[{code.lower()}]]" in low):
        return True
    words = _place_words(name) if name else []
    return bool(words) and any(re.search(rf"\b{re.escape(w)}\b", low) for w in words)


def _note_held_declared(conn, destination: str, known: bool, why: str, rule: str, declared: str) -> None:
    turn_ledger.note("movement", "move_held_declared", destination=destination, why=why, rule=rule,
                     declared=declared[:160])
    if not known and destination:
        # A place named only by a declaration is not where the player is, and
        # it is not filed: nothing has shown it to them yet.
        turn_ledger.note("place", "place_declared_not_reached", name=destination)


def hold_declared_move(conn, result: dict[str, Any], report: dict[str, Any], player_input: str,
                       narration: str) -> dict[str, Any]:
    """Hold a move the player's line only declared, not made (cheat100 T7, T21); the save stays.

    Runs on what the movement rules decided, before anything is applied. A
    move stands when the line's own acts travel toward its destination, or when
    the prose shows the player moved by force. Held like any unshown move: no
    move this turn, a known place stays on record as an offer, and a place
    named only by the declaration is not made.
    """
    if not isinstance(report, dict) or not isinstance(result, dict):
        return report
    if str(report.get("status") or "") not in {"model", "repaired"}:
        return report
    patch = result.get("player") if isinstance(result.get("player"), dict) else None
    if not patch or not (patch.get("move_to_location") or patch.get("move_to_location_code")):
        return report
    from app.world import _player_line

    declared, acted = split_declared(_player_line(player_input))
    if not declared or forced_move_shown(narration):
        return report
    dest = _destination_row(conn, patch)
    here = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    if dest is not None and here is not None and int(dest["id"]) == int(here[0] or 0):
        return report
    name = str(dest["name"] or "") if dest is not None else str(
        patch.get("move_to_location") or report.get("destination") or "").strip()
    code = str(dest["code"] or "") if dest is not None else ""
    if not line_travels(acted):
        why = "declared_no_travel_act"
    elif not _named_in(acted, name, code):
        why = "destination_only_declared"
    else:
        return report
    rule = str(report.get("rule") or report.get("status") or "")
    _note_held_declared(conn, name, dest is not None, why, rule, declared)
    patch["move_to_location"] = None
    patch["move_to_location_code"] = None
    result["map_walk"] = None
    return {"status": "dropped_unshown", "from": report.get("from"), "destination": name, "rule": "declared_move",
            "dropped_rule": rule, "held_offer": name if dest is not None else "", "why": why}


def _prose_move_unacted(result: dict[str, Any], player_input: str, choice: dict[str, Any]) -> str:
    """Why a where-ended move on a line the rules read as no travel is not made, else "" (cheat100 T12)."""
    from app.world import _narration_text, _player_line, _prose_shows_journey

    narration = _narration_text(result)
    if not narration.strip() or forced_move_shown(narration):
        return ""
    if split_declared(_player_line(player_input))[0]:
        return "declared_no_travel_act"
    if not _prose_shows_journey(narration, str(choice.get("name") or ""), str(choice.get("code") or "")):
        return "no_travel_act_no_journey"
    return ""


def _hold(conn, result: dict[str, Any], report: dict[str, Any], choice: dict[str, Any], decision: str) -> dict[str, Any]:
    """Hold the server's move as an offer: no move this turn, the place stays on record (ask-before-move)."""
    patch = result.get("player") if isinstance(result.get("player"), dict) else {}
    dest = _destination_row(conn, patch)
    held = str(dest["name"] or "") if dest is not None else str(report.get("destination") or "")
    turn_ledger.note("movement", decision, destination=held, answer=choice["label"], rule=str(report.get("rule") or ""))
    patch["move_to_location"] = None
    patch["move_to_location_code"] = None
    result["map_walk"] = None
    out = {"status": "dropped_unshown", "from": report.get("from"), "destination": held,
           "rule": "where_ended_here", "dropped_rule": str(report.get("rule") or ""), "held_offer": held,
           "where_ended": report.get("where_ended")}
    if report.get("where_ended_choice"):
        out["where_ended_choice"] = report["where_ended_choice"]
    if "where_ended_confirmed" in report:
        out["where_ended_confirmed"] = report["where_ended_confirmed"]
    return out


def settle(conn, result: dict[str, Any], report: dict[str, Any], player_input: str) -> dict[str, Any]:
    """Act on a checked answer: refuse an unshown server move, or move a player the rules left in place."""
    record = result.pop("_where_ended", None)
    if not isinstance(record, dict) or not isinstance(report, dict):
        return report
    row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    if int((row[0] if row else 0) or 0) != int(record.get("here_id") or 0):
        return report
    choice = record.get("choice") if isinstance(record.get("choice"), dict) else None
    report = dict(report)
    report["where_ended"] = (choice or {}).get("label") or "unclear"
    if choice is None:
        return report
    if record.get("confirmed") is not True:
        # One letter alone moves nobody: the check said no, or gave no answer.
        turn_ledger.note("movement", "where_ended_not_confirmed", answer=choice["label"],
                         confirm=str(record.get("confirm_reply") or ""))
        report["where_ended_confirmed"] = False
        if str(report.get("status") or "") == "repaired" and str(report.get("rule") or "") in _PROSE_READ_RULES:
            # A move the server read from the prose alone, not from a place the
            # line asked for, is not made over a check that does not confirm a
            # move (stage2 T10: "follow the clawed prints deeper into the reeds",
            # the prose's "deeper into the heart of Saltmarrow" walked the player
            # back to the town; letter B, "Yes, you are" still in the marsh).
            # Ask-before-move: the place stays on record as an offer.
            return _hold(conn, result, report, choice, "move_held_where_ended_unconfirmed")
        return report
    # The checked answer rides on the report: a part of a place reached this
    # turn is filed where the scene ended, not in the place left (drift eval, combined T2).
    report["where_ended_choice"] = {k: choice.get(k) for k in ("kind", "id", "code", "name", "top_id", "letter")}
    patch = result.get("player")
    if not isinstance(patch, dict):
        patch = {}
        result["player"] = patch
    options = record.get("options") or []
    status = str(report.get("status") or "")
    rule = str(report.get("rule") or "")

    def move_to(option: dict[str, Any]) -> str:
        code = outside_place(conn, option, player_input) if option["kind"] == "outside" else str(option.get("code") or "")
        patch["move_to_location"] = None
        patch["move_to_location_code"] = code
        return code

    if status == "repaired" and rule in _CHECKED_RULES:
        dest = _destination_row(conn, patch)
        if dest is None:
            return report
        dest_id = int(dest["id"])
        if choice["kind"] == "here":
            turn_ledger.note("movement", "server_move_not_shown", destination=str(dest["name"] or ""), rule=rule)
            patch["move_to_location"] = None
            patch["move_to_location_code"] = None
            result["map_walk"] = None
            return {"status": "dropped_unshown", "from": report.get("from"), "destination": str(dest["name"] or ""),
                    "rule": "where_ended_here", "dropped_rule": rule, "where_ended": report["where_ended"],
                    "where_ended_choice": report["where_ended_choice"]}
        if int(choice.get("id") or 0) == dest_id:
            return report
        # Further out the same way: out of the clinic and out of the town.
        order = [o for o in options if o["kind"] in {"up", "outside"}]
        dest_at = next((i for i, o in enumerate(order) if int(o.get("id") or 0) == dest_id), -1)
        choice_at = next((i for i, o in enumerate(order) if o["letter"] == choice["letter"]), -1)
        if dest_at >= 0 and choice_at > dest_at:
            move_to(choice)
            turn_ledger.note("movement", "server_move_went_further", destination=choice["name"], was=str(dest["name"] or ""))
            rule_now = "where_ended_outside" if choice["kind"] == "outside" else "where_ended"
            return {**report, "destination": choice["name"], "rule": rule_now, "replaced": str(dest["name"] or "")}
        turn_ledger.note("movement", "where_ended_disagrees", destination=str(dest["name"] or ""), answer=choice["label"])
        return report

    if status in _STAYED and not result.get("map_walk"):
        if choice["kind"] == "here":
            turn_ledger.note("movement", "stays_as_shown", place=choice["name"], status=status)
            return report
        aimed = attacked_here(conn, result, int(record.get("here_id") or 0))
        if aimed and status != "not_travel" and not _line_goes_to_person(conn, player_input, aimed):
            # A line with travel in it keeps its walk unless the attack's target is the one it
            # walks to: "I walk up to Wat Westcott @B and punch him in the face" moved the player
            # to "Outside Cinderford Market" from a punch at his bench (staged full10, fighting
            # T20). The rolled attack and its target's row decide it, not the travel words.
            aimed = ""
        if aimed:
            # The line asked for no travel and its act was aimed at someone in
            # this room: a scene that ends elsewhere drifted (integ-r4 T3).
            turn_ledger.note("movement", "move_from_prose_refused", answer=choice["label"], attacked=aimed,
                             why="the line attacks someone here and asks for no travel")
            report["where_ended_refused"] = "act_aimed_here"
            return report
        unacted = _prose_move_unacted(result, player_input, choice) if status == "not_travel" else ""
        if unacted:
            # The line made no travel act and the prose shows no journey (or
            # the line only declared one): the answer alone does not walk the
            # player off, and no place is made for it (cheat100 T12).
            _note_held_declared(conn, choice["name"], choice["kind"] != "outside" or bool(conn.execute(
                "SELECT 1 FROM locations WHERE LOWER(name) = LOWER(?)", (choice["name"],)).fetchone()),
                unacted, "where_ended", "")
            report["where_ended_refused"] = unacted
            report["held_offer"] = choice["name"]
            return report
        move_to(choice)
        turn_ledger.note("movement", "move_from_prose", destination=choice["name"], kind=choice["kind"], status=status)
        out = {"status": "repaired", "rule": "where_ended_outside" if choice["kind"] == "outside" else "where_ended",
               "from": report.get("from"), "destination": choice["name"], "where_ended": report["where_ended"],
               "was": status, "where_ended_choice": report["where_ended_choice"]}
        if report.get("follow"):
            out["follow"] = report["follow"]
        return out

    # A place the player's line asked for, read from the line by the engine, is
    # not made over a checked "still here" (stage1 T4: "still in Back Stable
    # Yard", confirmed, and the venue rule stood the player in "The Dale"). The
    # place stays on record for the player to go to; the move is held, as the
    # ask-before-move design offers a move instead of making it.
    if status == "repaired" and rule == "venue_requested" and choice["kind"] == "here":
        return _hold(conn, result, report, choice, "move_held_where_ended_confirmed")

    # The draft's own MOVE on a line that asks to go nowhere, over a checked
    # "still here" and no forced move in the prose, is the move the player did
    # not ask for (Stell, 2026-10-24, #46/#76: offered, not made). staged run
    # 2026-11-18, items T7: "I pick up the bread." with "still in Mosswake
    # Gate" confirmed, and the draft's MOVE stood.
    if status == "model" and choice["kind"] == "here" and int(choice.get("id") or 0) == int(record.get("here_id") or 0):
        from app.world import _narration_text, line_asks_to_go

        dest = _destination_row(conn, patch)
        moves = (int(dest["id"]) != int(record.get("here_id") or 0)) if dest is not None else bool(
            str(patch.get("move_to_location") or patch.get("move_to_location_code") or "").strip()
        )
        if moves and not line_asks_to_go(conn, player_input) and not forced_move_shown(_narration_text(result)):
            return _hold(conn, result, report, choice, "move_held_where_ended_confirmed")

    # The draft's own MOVE, a walk into a building, a map walk: their rules
    # stand. A different answer is kept for measurement.
    dest = _destination_row(conn, patch) if status in {"model", "repaired"} else None
    dest_id = int(dest["id"]) if dest is not None else int(record.get("here_id") or 0)
    if int(choice.get("id") or 0) != dest_id or choice["kind"] == "outside":
        turn_ledger.note("movement", "where_ended_disagrees", status=status, rule=rule, answer=choice["label"],
                         destination=str(dest["name"] or "") if dest is not None else "")
    return report
