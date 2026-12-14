"""
What the player sees a person called on screen (Stell, 2026-12-15).

"we need to keep in mind what is visible so instead of saying a name or role state as 'person' or something
more fitting, when the player learns their name, that title should change."

The engine already knows whose name the player has heard (app/census_play.py: a census person's ``cast_id`` in
the seating state's ``known``; an engine-made road outsider's id in ``known_outsiders``). The narrator is told
``name_known: False`` for them; this module is the same rule for the page. Every person the page is sent carries
``shown_as``, the label the player should see:

  * name known: the name;
  * name not known: what can be seen. A foe in the open fight whose kind is a hostile word shows it ("a bandit");
    else the person's sex and age band from the census ("a woman", "an old man", "a girl"); else "a person".
    A numbered creature ("Ghoul 2") is a row named by its kind and number: that is its name, shown as it is.
  * two unknown people at one place with the same label are told apart by their code: "a woman (B)".

The real name of someone not yet known never leaves the server in a response the page reads: ``page_view`` is
run on every JSON response (app/main.py ``_ShownJSON``). A person record (a dict with that person's code or npc
id and their name) gets the label as its ``name`` and ``shown_as`` and ``name_known: false``; any other text that
still holds the full name has it swapped for the label. Nothing here changes what the narrator is handed: the
narrator's packet is built in-process, never from a response. With the census off nothing is changed.
"""
from __future__ import annotations

import re
from typing import Any

# The census age bands (app/census.py DEATH_WEIGHT_BY_AGE): child, young, adult, older.
_LOOKS: dict[tuple[str, str], str] = {
    ("female", "child"): "a girl", ("male", "child"): "a boy", ("", "child"): "a child",
    ("female", "young"): "a young woman", ("male", "young"): "a young man", ("", "young"): "a young person",
    ("female", "adult"): "a woman", ("male", "adult"): "a man", ("", "adult"): "a person",
    ("female", "older"): "an old woman", ("male", "older"): "an old man", ("", "older"): "an old person",
    ("female", ""): "a woman", ("male", ""): "a man", ("", ""): "a person",
}

_WORD_RE = re.compile(r"\w+")


def _active() -> bool:
    try:
        from app import census

        return census.enabled()
    except Exception:
        return False


def _sex(value: Any, pronouns: Any = "") -> str:
    s = str(value or "").strip().lower()
    if s in ("female", "male"):
        return s
    p = str(pronouns or "").strip().lower()
    if p.startswith("she"):
        return "female"
    if p.startswith("he"):
        return "male"
    return ""


def _article(noun: str) -> str:
    return ("an " if noun[:1] in "aeiou" else "a ") + noun


def looks_label(sex: str = "", age_band: str = "", pronouns: str = "") -> str:
    """'a woman', 'an old man', 'a girl', 'a person': what the eye gives of someone, from their sex and age band."""
    band = str(age_band or "").strip().lower()
    band = band if band in ("child", "young", "adult", "older") else ""
    return _LOOKS.get((_sex(sex, pronouns), band), "a person")


def _foe_word(row: dict[str, Any]) -> str:
    """The hostile kind a foe in the open fight plainly is ('bandit'), or ''."""
    from app import unnamed
    from app.census_play import HOSTILE_WORDS

    for raw in (row.get("kind"), row.get("role")):
        head = unnamed.kind_head(raw)
        if head in HOSTILE_WORDS:
            return head
    return ""


def name_known(row: dict[str, Any], known: set[str], known_outsiders: set[str]) -> bool:
    """The engine's rule (census_play.stamp_context / stamp_met_outsiders), for any row, anywhere."""
    cast_id = str(row.get("cast_id") or "")
    if cast_id:
        return cast_id in known
    if int(row.get("outsider") or 0) and int(row.get("kind_number") or 0):
        return str(row.get("id")) in known_outsiders
    return True


def people(conn) -> dict[int, dict[str, Any]]:
    """Every npcs row as {id: {name, code, known, shown_as}}; empty with the census off.

    Unknown people at one place who would share a label get their code after it.
    """
    if not _active():
        return {}
    from app import census_play
    from app.encounter_board import load_encounter

    state = census_play.load_state(conn)
    known = {str(c) for c in state.get("known") or []}
    known_out = {str(i) for i in state.get(census_play.KNOWN_OUTSIDERS_KEY) or []}
    board = load_encounter(conn)
    fighting = {str(f.get("code") or "").upper() for f in (board.get("foes") or []) if isinstance(f, dict)} \
        if board.get("active") else set()
    rows = [dict(r) for r in conn.execute("SELECT * FROM npcs").fetchall()]
    looks: dict[str, tuple[str, str]] = {}
    cast_ids = [str(r.get("cast_id") or "") for r in rows if str(r.get("cast_id") or "")]
    if cast_ids:
        try:
            for i in range(0, len(cast_ids), 500):
                chunk = cast_ids[i:i + 500]
                for c in conn.execute(f"SELECT id, sex, age_band FROM cast WHERE id IN ({','.join('?' * len(chunk))})",
                                      chunk).fetchall():
                    looks[str(c[0])] = (str(c[1] or ""), str(c[2] or ""))
        except Exception:
            looks = {}
    out: dict[int, dict[str, Any]] = {}
    for row in rows:
        rid = int(row["id"])
        name = str(row.get("name") or "")
        code = str(row.get("code") or "").upper()
        entry = {"id": rid, "name": name, "code": code, "location_id": int(row.get("location_id") or 0),
                 "known": name_known(row, known, known_out), "shown_as": name}
        if not entry["known"]:
            word = _foe_word(row) if code in fighting else ""
            if word:
                entry["shown_as"] = _article(word)
            else:
                sex, band = looks.get(str(row.get("cast_id") or ""), ("", ""))
                entry["shown_as"] = looks_label(sex, band, str(row.get("pronouns") or ""))
        out[rid] = entry
    groups: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for entry in out.values():
        if not entry["known"]:
            groups.setdefault((entry["location_id"], entry["shown_as"]), []).append(entry)
    for same in groups.values():
        if len(same) > 1:
            for entry in same:
                entry["shown_as"] = f"{entry['shown_as']} ({entry['code']})" if entry["code"] else entry["shown_as"]
    return out


# ---------------------------------------------------------------------------
# The page's view of a response
# ---------------------------------------------------------------------------


class _Swapper:
    """Swaps the full names of unknown people for their labels in text; longer known names and place names win."""

    def __init__(self, swaps: dict[str, str], keep: set[str]):
        self.by_first: dict[str, list[tuple[str, str | None]]] = {}
        for name, label in swaps.items():
            self._add(name, label)
        for name in keep:
            if name not in swaps:
                self._add(name, None)
        for forms in self.by_first.values():
            forms.sort(key=lambda f: -len(f[0]))
        self.active = any(label is not None for forms in self.by_first.values() for _n, label in forms)
        self.shortest = min((len(n) for forms in self.by_first.values() for n, label in forms if label is not None),
                            default=0)

    def _add(self, name: str, label: str | None) -> None:
        first = _WORD_RE.match(name)
        if first is None or len(name) < 2:
            return
        self.by_first.setdefault(first.group(0), []).append((name, label))

    def text(self, value: str) -> str:
        if not self.active or len(value) < self.shortest:
            return value
        out: list[str] = []
        at = 0
        pos = 0
        for match in _WORD_RE.finditer(value):
            start = match.start()
            if start < pos:
                continue
            forms = self.by_first.get(match.group(0))
            if not forms or (start and (value[start - 1].isalnum() or value[start - 1] == "_")):
                continue
            for name, label in forms:
                end = start + len(name)
                if value.startswith(name, start) and not (end < len(value) and (value[end].isalnum() or value[end] == "_")):
                    if label is not None:
                        if value == name:
                            return label
                        out.append(value[at:start])
                        head = value[:start].rstrip()
                        out.append(label[:1].upper() + label[1:] if (not head or head[-1] in ".!?\n\"“") else label)
                        at = end
                    pos = end
                    break
        if not out:
            return value
        out.append(value[at:])
        return "".join(out)


def _walk(value: Any, by_code: dict[str, dict[str, Any]], by_id: dict[int, dict[str, Any]], swap: _Swapper) -> Any:
    if isinstance(value, str):
        return swap.text(value)
    if isinstance(value, list):
        if all(v is None or type(v) in (int, float, bool) for v in value):
            return value  # a map's numbers: no person in them
        return [_walk(v, by_code, by_id, swap) for v in value]
    if isinstance(value, tuple):
        return [_walk(v, by_code, by_id, swap) for v in value]
    if not isinstance(value, dict):
        return value
    person = None
    if isinstance(value.get("name"), str):
        code = str(value.get("code") or "").upper()
        hit = by_code.get(code) if code else None
        if hit is None and value.get("npc_id") is not None:
            try:
                hit = by_id.get(int(value.get("npc_id")))
            except (TypeError, ValueError):
                hit = None
        if hit is not None and value["name"] in (hit["name"], hit["shown_as"]):
            person = hit
    out = {k: _walk(v, by_code, by_id, swap) for k, v in value.items()}
    if person is not None:
        out["name"] = person["shown_as"]
        out["shown_as"] = person["shown_as"]
        if not person["known"]:
            out["name_known"] = False
    return out


def page_view(content: Any, conn=None) -> Any:
    """``content`` as the page may see it: unknown people under their labels, every person record with
    ``shown_as``. Unchanged with the census off, or when there is no game."""
    if not _active() or not isinstance(content, (dict, list)):
        return content
    if conn is None:
        from app.db import connect

        with connect().closing() as own:
            return page_view(content, own)
    try:
        folk = people(conn)
    except Exception:
        return content
    if not folk:
        return content
    by_code = {p["code"]: p for p in folk.values() if p["code"]}
    swaps = {p["name"]: p["shown_as"] for p in folk.values() if not p["known"] and p["name"]}
    keep = {p["name"] for p in folk.values() if p["known"] and p["name"]}
    try:
        keep |= {str(r[0]) for r in conn.execute("SELECT name FROM locations").fetchall() if r[0]}
    except Exception:
        pass
    return _walk(content, by_code, folk, _Swapper(swaps, keep))
