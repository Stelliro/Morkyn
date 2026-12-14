"""
Naming someone the player has not met plays no turn (Stell, 2026-12-15).

"the llm should aknowladge that the player is attempting to do something as such and inform the player that they
need to meet the individual to be able to reference the idividual by name and the llm should not aknowladge the npc
and or create a name for them, so nothing passes ... meaning no time passes". Because a bug could cause it, the reply
sends the player to the Discord "to create a ticket".

With the census on (AI_RPG_CENSUS=on), before a player's turn is played, ``unmet_name_in_line`` reads the line for
the real name of a person whose name the player has not learned. The match is narrow, since nearly every first name
belongs to somebody among the census's people:

  (a) the full name (given name and surname together) of a census person, or of an engine-made road outsider,
      anywhere, whose name is not known to the player;
  (b) the given name or the surname alone of a person in view at the player's place now (seated there by the
      census, or an engine-made outsider there) whose name is not known.

It does not fire for:
  * a name the player knows by the engine's own rule (app/shown_as.name_known: a census person's id in the seating
    state's ``known``, an outsider's in ``known_outsiders``; every other person row is known). A name shared with
    anyone the player knows is theirs to use;
  * the player's own names (name, public name, aliases);
  * a place's name, a venue's name or a plot's name of the town tile here that holds a person's name (a shop named
    after its keeper is read from its sign);
  * a code tag (@B, [[B]], #L2): a reference, never a name;
  * an ordinary word (app/name_repair's word lists) inside the player's quoted speech, or typed in lower case, at the
    start of a sentence or after "the", "a", "my" and the like ("I ask the Smith", "Will you help?");
  * for (b), any word after "the" / "a" / "my", and a word typed in lower case in a line that capitalises others
    (a line typed all in lower case is read in lower case).

When it fires the turn route answers with ``reply`` and plays nothing: no model call, no clock, no energy, no turn
number, no rewind record; the only write is a ``turn_ledger.note``. The engine writes the reply, so no name can be
made up or leaked: it says nothing about who the person is or whether anyone like that is near.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from app import turn_ledger

DISCORD_URL = "https://discord.gg/Nqkmc6Etfk"

REPLY = (
    "You have not met that person yet, so you cannot call them by name. Meet them first, or point at someone you "
    "can see by how they look or by their tag. Nothing happened and no time passed.\n\n"
    f"If you think this is a mistake, please open a ticket on the Discord: {DISCORD_URL}"
)

MAX_NAME_WORDS = 4
_CODE_RE = re.compile(r"\[\[[^\]]*\]\]|[@#!&][A-Za-z]{1,3}\d*\w*")
_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’-][A-Za-zÀ-ÖØ-öø-ÿ]+)*")
_QUOTE_RE = re.compile(r'"[^"]*"|“[^”]*”')
_SENTENCE_END_RE = re.compile(r"[.!?:;\"“”\n]\s*$")
_DETERMINERS = frozenset("the a an this that these those my your his her its our their some any every each".split())


def _ordinary() -> frozenset[str]:
    from app import name_repair as nr

    words: set[str] = set(nr._HARD) | set(nr._COMMON) | set(nr._TRADE_FAMILY) | set(nr._PERSON_NOUNS)
    words |= set(nr._PLACE_WORDS) | set(nr._TITLES) | set(nr._UTTERANCES)
    try:
        words |= set(nr.trade_words())
    except Exception:
        pass
    return frozenset(w.lower() for w in words)


def _base(word: str) -> str:
    return re.sub(r"(?:['’]s|s['’])$", "", str(word or "")).lower()


def _blank(text: str, phrases: Iterable[str]) -> str:
    """The text with each phrase (whole words, any case) replaced by spaces of its length."""
    for phrase in sorted({" ".join(str(p or "").split()) for p in phrases if str(p or "").strip()}, key=len,
                         reverse=True):
        pattern = r"(?<![\w'’])" + r"\s+".join(re.escape(w) for w in phrase.split()) + r"(?:['’]s)?(?![\w'’])"
        text = re.sub(pattern, lambda m: " " * len(m.group(0)), text, flags=re.I)
    return text


def _place_names(conn) -> list[str]:
    names: list[str] = []
    try:
        names += [str(r[0] or "") for r in conn.execute("SELECT name FROM locations")]
        names += [str(r[0] or "") for r in conn.execute("SELECT alias FROM aliases WHERE entity_type = 'location'")]
    except Exception:
        pass
    # The plots of the town tile here: a shop is read by its sign, filed or not.
    try:
        from app import census_play

        spot = census_play.spot_of(conn)
        tile = census_play._tile_map(conn, spot) if spot else None
        if tile is not None:
            names += [str(p.get("name") or "") for p in tile.plots.values()]
        if spot:
            names.append(str((spot.get("city") or {}).get("name") or ""))
    except Exception:
        pass
    return [n for n in names if n.strip()]


def _player_names(conn) -> list[str]:
    names: list[str] = []
    try:
        row = conn.execute("SELECT name, public_name FROM player WHERE id = 1").fetchone()
        if row is not None:
            names += [str(row[0] or ""), str(row[1] or "")]
        names += [str(r[0] or "") for r in conn.execute("SELECT alias FROM player_aliases")]
    except Exception:
        pass
    return [n for n in names if n.strip()]


def _words(text: str) -> list[dict[str, Any]]:
    """The line's words with what the match needs: lower form, typed capitalised, in quotes, opens a sentence,
    follows a determiner, and whether it runs on from the word before (no punctuation between)."""
    quoted = [(m.start(), m.end()) for m in _QUOTE_RE.finditer(text)]
    out: list[dict[str, Any]] = []
    prev_end = 0
    for m in _WORD_RE.finditer(text):
        word = m.group(0)
        between = text[prev_end:m.start()]
        before = text[:m.start()]
        out.append({
            "word": word,
            "low": _base(word),
            "cap": word[:1].isupper(),
            "quoted": any(a < m.start() < b for a, b in quoted),
            "opens": not before.strip() or bool(_SENTENCE_END_RE.search(before)),
            "after_det": bool(out) and out[-1]["low"] in _DETERMINERS,
            "runs_on": bool(out) and between.strip() == "",
        })
        prev_end = m.end()
    return out


def _excused(w: dict[str, Any], ordinary: frozenset[str]) -> bool:
    """An ordinary word that is not plainly used as a name."""
    if w["low"] not in ordinary:
        return False
    return w["quoted"] or not w["cap"] or w["opens"] or w["after_det"]


def _excused_alone(w: dict[str, Any], ordinary: frozenset[str], lower_line: bool) -> bool:
    """One word on its own (rule b): an ordinary word not plainly a name, any word after "the" / "a" / "my", and a
    word typed in lower case in a line that capitalises others (the player writes names with a capital)."""
    if w["after_det"] or _excused(w, ordinary):
        return True
    return not w["cap"] and not lower_line


def _known_names(conn, known: set[str], known_out: set[str]) -> tuple[set[str], set[str]]:
    """(full names, name words) of every person row whose name the player knows."""
    from app.shown_as import name_known

    full: set[str] = set()
    words: set[str] = set()
    try:
        rows = conn.execute("SELECT id, name, cast_id, outsider, kind_number FROM npcs").fetchall()
    except Exception:
        rows = []
    for r in rows:
        row = dict(r)
        if not name_known(row, known, known_out):
            continue
        name = " ".join(str(row.get("name") or "").split())
        if name:
            full.add(name.lower())
            words |= {_base(w) for w in name.split()}
    # A known census person with no row (yet) is known all the same.
    ids = sorted(known)
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        try:
            for (name,) in conn.execute(f"SELECT name FROM cast WHERE id IN ({','.join('?' * len(chunk))})", chunk):
                name = " ".join(str(name or "").split())
                if name:
                    full.add(name.lower())
                    words |= {_base(w) for w in name.split()}
        except Exception:
            break
    return full, words


def _in_view(conn, here: int, known: set[str], known_out: set[str]) -> list[dict[str, Any]]:
    """The people in view at the player's place now whose name the player does not know: {id, name, parts}."""
    from app import census_play
    from app import world as W

    if not here:
        return []
    out: list[dict[str, Any]] = []
    unseen = census_play.out_of_view_ids(conn, here)
    try:
        rows = conn.execute("SELECT * FROM npcs WHERE location_id = ?", (int(here),)).fetchall()
    except Exception:
        return []
    for row in rows:
        if W._dead_row(row) or int(row["id"]) in unseen:
            continue
        cast_id = str(row["cast_id"] or "") if "cast_id" in row.keys() else ""
        outsider = int(row["outsider"] or 0) and int(row["kind_number"] or 0)
        if cast_id:
            if cast_id in known:
                continue
            parts: list[str] = []
            try:
                c = conn.execute("SELECT given, family FROM cast WHERE id = ?", (cast_id,)).fetchone()
                if c is not None:
                    parts = [p for p in (str(c[0] or ""), str(c[1] or "")) if p.strip()]
            except Exception:
                parts = []
        elif outsider:
            if str(row["id"]) in known_out:
                continue
            parts = []
        else:
            continue
        name = " ".join(str(row["name"] or "").split())
        if not parts and name:
            bits = name.split()
            parts = [bits[0], bits[-1]] if len(bits) > 1 else bits
        out.append({"id": int(row["id"]), "cast_id": cast_id, "name": name,
                    "parts": {_base(w) for p in parts for w in p.split()}})
    return out


def _full_name_hits(conn, grams: dict[str, list[int]]) -> list[dict[str, Any]]:
    """Census people and road outsiders whose full name is one of ``grams`` (lower case)."""
    if not grams:
        return []
    keys = sorted(grams)
    hits: list[dict[str, Any]] = []
    try:
        for i in range(0, len(keys), 400):
            chunk = keys[i:i + 400]
            marks = ",".join("?" * len(chunk))
            for r in conn.execute(f"SELECT id, name FROM cast WHERE LOWER(name) IN ({marks})", chunk):
                hits.append({"cast_id": str(r[0]), "name": str(r[1] or ""), "outsider_id": 0})
            for r in conn.execute(
                    f"SELECT id, name FROM npcs WHERE COALESCE(outsider, 0) = 1 AND COALESCE(kind_number, 0) > 0 "
                    f"AND LOWER(name) IN ({marks})", chunk):
                hits.append({"cast_id": "", "name": str(r[1] or ""), "outsider_id": int(r[0])})
    except Exception as exc:
        turn_ledger.note("census", "unmet_name_read_failed", error=f"{type(exc).__name__}: {exc}"[:200])
    return hits


def unmet_name_in_line(conn, line: str) -> dict[str, Any] | None:
    """The first person the line names whom the player has not met, as {rule, form, cast_id / npc_id}; else None.

    ``rule`` is "full_name" or "in_view"; ``form`` is the words the player typed. Never raises.
    """
    try:
        return _unmet_name_in_line(conn, line)
    except Exception as exc:
        turn_ledger.note("census", "unmet_name_check_failed", error=f"{type(exc).__name__}: {exc}"[:200])
        return None


def _unmet_name_in_line(conn, line: str) -> dict[str, Any] | None:
    from app import census_play
    from app import world as W

    text = W._player_line(line)
    if not text.strip():
        return None
    text = _CODE_RE.sub(lambda m: " " * len(m.group(0)), text)
    text = _blank(text, _place_names(conn) + _player_names(conn))
    words = _words(text)
    if not words:
        return None
    state = census_play.load_state(conn)
    known = {str(c) for c in state.get("known") or []}
    known_out = {str(i) for i in state.get(census_play.KNOWN_OUTSIDERS_KEY) or []}
    known_full, known_words = _known_names(conn, known, known_out)
    ordinary = _ordinary()

    # (a) A full name anywhere: two to MAX_NAME_WORDS words running on from each other.
    grams: dict[str, list[int]] = {}
    for i in range(len(words)):
        for n in range(2, MAX_NAME_WORDS + 1):
            span = words[i:i + n]
            if len(span) < n or not all(w["runs_on"] for w in span[1:]):
                break
            grams.setdefault(" ".join(w["word"].lower() for w in span), list(range(i, i + n)))
    for hit in _full_name_hits(conn, grams):
        full = " ".join(hit["name"].split()).lower()
        if full in known_full:
            continue
        if hit["cast_id"] and hit["cast_id"] in known:
            continue
        if hit["outsider_id"] and str(hit["outsider_id"]) in known_out:
            continue
        span = [words[i] for i in grams.get(full, [])]
        if span and all(_excused(w, ordinary) for w in span):
            continue
        return {"rule": "full_name", "form": " ".join(w["word"] for w in span), "cast_id": hit["cast_id"],
                "npc_id": hit["outsider_id"]}

    # (b) A given name or surname alone, of someone in view here now.
    row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    here = int((row[0] if row else 0) or 0)
    # A line typed all in lower case ("i" aside) writes names in lower case too.
    lower_line = not any(w["cap"] for w in words if w["word"] != "I")
    for person in _in_view(conn, here, known, known_out):
        for w in words:
            if w["low"] not in person["parts"] or w["low"] in known_words or _excused_alone(w, ordinary, lower_line):
                continue
            return {"rule": "in_view", "form": w["word"], "cast_id": person["cast_id"], "npc_id": person["id"]}
    return None


def check_line(conn, line: str) -> dict[str, Any] | None:
    """The turn route's check: the no-turn reply when the line names someone not met, else None. Notes the refusal."""
    hit = unmet_name_in_line(conn, line)
    if hit is None:
        return None
    turn_ledger.note("census", "unmet_name_refused", rule=hit["rule"], typed=str(hit.get("form") or "")[:60],
                     cast_id=str(hit.get("cast_id") or ""), npc_id=int(hit.get("npc_id") or 0),
                     why="the player named someone whose name they have not learned; no turn was played")
    return {
        "ok": True,
        "command": "unmet_name",
        "answer": REPLY,
        "refresh": True,
        "advanced_turn": False,
    }
