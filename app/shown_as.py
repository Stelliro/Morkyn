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

Two more rules (Stell, 2026-12-15):

  * "A stranger's trade and summary still show in the panels ... Hide those until you meet them?" "yes, hide it."
    A person record of someone whose name is not known has every field that says who they are blanked
    (``HIDDEN_FIELDS``: trade, summary, character, rank, workplace, duty and so on). What the eye gives stays: the
    label, race, pronouns, what they are doing, their health. A foe of the open fight keeps its kind, and its role
    is the hostile word it plainly is. "Met" here is the same as the name being known: the engine keeps no other
    record of having met someone. Facts told to the player on record ("To the player: ...") stay.
  * "'the woman at the counter' followed by her label reads 'the woman at the counter a woman (B)'. Want the label
    dropped where the sentence already describes her?" "yes, drop the label." When the words just before an
    unknown person's ``[[B]]`` already describe a person (``described_span``), the text is sent as
    ``the [[B|woman at the counter]]``: the page links the description itself and prints no label.

And one more (Stell, 2026-12-15): "talking is enough to roll a low level perception check in which you may get some
simple information like a job". A success of that roll (app/notice_job.py) keeps ``SEEN_JOB_FIELDS`` of the person;
the name stays unknown, the label unchanged, everything else hidden.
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
    from app.notice_job import job_noticed

    job_seen = job_noticed(state)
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
                 "known": name_known(row, known, known_out), "shown_as": name, "role": str(row.get("role") or ""),
                 "foe_word": "", "job_seen": str(rid) in job_seen}
        if not entry["known"]:
            word = _foe_word(row) if code in fighting else ""
            entry["foe_word"] = word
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


# ---------------------------------------------------------------------------
# What is not shown of someone not yet met
# ---------------------------------------------------------------------------

# Every field of a person record that says who they are rather than what can be seen. Blanked (same type, empty)
# for a person whose name is not known. Health, attack and defence stay: they are the Combat tab's fight facts.
HIDDEN_FIELDS = (
    "role", "trade", "job", "occupation", "summary", "detail", "note", "personality", "likes", "dislikes",
    "principles", "rank", "power_rank", "known_facts", "workplace", "workplace_id", "workplace_plot", "duty",
    "stat_profile", "skill_profile", "kind",
)
# What a job noticed in talk shows again (Stell, 2026-12-15: "talking is enough to roll a low level perception check
# in which you may get some simple information like a job"; app/notice_job.py rolls it). Only these of HIDDEN_FIELDS.
SEEN_JOB_FIELDS = ("role", "trade", "job", "occupation")
# A fact the engine filed as told to the player is theirs to see (world.py, the kinship bond).
_TOLD_PREFIX = "To the player:"
# "6 others working: 1 cutpurse's lookout, 1 drover" -> "6 others working": who the unseated are is not seen.
_OTHERS_RE = re.compile(r"(\b\d+ others? [^:;]{1,80}): [^;]*")


def _blank(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, str):
        return ""
    if isinstance(value, (int, float)):
        return 0
    if isinstance(value, (list, tuple)):
        return []
    if isinstance(value, dict):
        return {}
    return None


def hide_unmet(record: dict[str, Any], person: dict[str, Any]) -> dict[str, Any]:
    """``record`` (a person record already under the label) with what the player could not know blanked."""
    if person.get("known"):
        return record
    foe = str(person.get("foe_word") or "")
    # A job noticed by the talk's perception roll (app/notice_job.py): what they do for a living shows, nothing else.
    job = SEEN_JOB_FIELDS if person.get("job_seen") and not foe else ()
    for key in HIDDEN_FIELDS:
        if key not in record or key in job:
            continue
        if foe and key == "kind":
            continue  # a foe of the open fight: its kind is plain to see
        if foe and key == "role":
            record[key] = foe
            continue
        if key == "known_facts" and isinstance(record[key], list):
            record[key] = [f for f in record[key] if str(f).startswith(_TOLD_PREFIX)]
            continue
        record[key] = _blank(record[key])
    return record


def others_seen(text: str) -> str:
    """The unseated people's line without their trades: '6 others working; 3 others walking'."""
    return _OTHERS_RE.sub(r"\1", text)


# ---------------------------------------------------------------------------
# The label is not repeated after a description (Stell, 2026-12-15: "yes, drop the label")
# ---------------------------------------------------------------------------

# Words for a person that the eye gives: the labels' own nouns and the like. Trade words come from the save's roles
# and the hostile kinds (page_view), so "the baker [[B]]" or "the lookout [[B]]" count as a description too.
SIGHT_WORDS = frozenset({
    "woman", "man", "girl", "boy", "child", "person", "figure", "stranger", "traveller", "traveler", "guard",
    "bandit", "lady", "gentleman", "fellow", "lad", "lass", "youth", "elder", "crone", "matron", "maid", "maiden",
    "youngster", "kid", "wife", "husband", "widow", "mother", "father", "daughter", "son", "grandmother",
    "grandfather", "newcomer", "rider", "wanderer", "soldier", "keeper", "customer", "patron", "drinker", "local",
})
_DETERMINERS = frozenset({"the", "a", "an", "this", "that", "one", "her", "his", "their", "its", "our", "my",
                          "your", "another"})
_PREPOSITIONS = frozenset({"at", "behind", "by", "in", "near", "on", "with", "from", "beside", "under", "of",
                           "outside", "inside", "across", "beyond", "past"})
_TOKEN_RE = re.compile(r"\([A-Z]{1,4}\)|[A-Za-z][A-Za-z'’\-]*|\S")
_CODE_RE = re.compile(r"\[\[([A-Z]{1,4})]]")


def _plain_word(tok: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z'’\-]*", tok))


def _modifier(tok: str) -> bool:
    """A word that may sit between a determiner and the head: 'old', 'grey-haired', "baker's"."""
    low = tok.lower()
    return _plain_word(tok) and low not in _DETERMINERS and low not in _PREPOSITIONS


def described_span(before: str, code: str, heads: frozenset[str] | set[str]) -> tuple[int, str] | None:
    """When the words just before ``[[code]]`` describe a person, (where the description starts in ``before``, the
    description without a repeated '(code)'); else None.

    The test, in one place: in the same sentence, right before the code (spaces only between), a determiner, at
    most two modifiers, a person word (``heads``), then at most two 'preposition determiner noun' tails: "the woman
    at the counter", "an old man", "the baker's wife", "a woman (B) by the door". Anything less sure ("the woman
    with [[B]]", "the guard, [[B]]", "Mara [[B]]") is left alone: the label then shows, as before.
    """
    end = len(before.rstrip())
    start_of_sentence = max(before.rfind(ch, 0, end) for ch in ".!?\n\"“”") + 1
    toks = [(m.group(0), m.start() + start_of_sentence) for m in _TOKEN_RE.finditer(before[start_of_sentence:end])]
    i = len(toks) - 1

    def low(k: int) -> str:
        return toks[k][0].lower() if 0 <= k < len(toks) else ""

    # Tails: "at the counter", "of the inn" (at most two). A person word ends no tail: "beside the guard [[B]]" is
    # the guard.
    for _ in range(2):
        if i >= 2 and _plain_word(toks[i][0]) and low(i) not in heads and low(i) not in _DETERMINERS \
                and low(i) not in _PREPOSITIONS and low(i - 1) in _DETERMINERS and low(i - 2) in _PREPOSITIONS:
            i -= 3
        else:
            break
    if i >= 0 and toks[i][0] == f"({code})":
        i -= 1
    if i < 1 or low(i) not in heads:
        return None
    i -= 1
    modifiers = 0
    while i >= 0 and low(i) not in _DETERMINERS:
        if modifiers >= 2 or not _modifier(toks[i][0]):
            return None
        modifiers += 1
        i -= 1
    if i < 0 or i + 1 >= len(toks):
        return None
    begin = toks[i + 1][1]
    phrase = re.sub(r"\s*\(" + re.escape(code) + r"\)", "", before[begin:end]).strip()
    return (begin, phrase) if phrase else None


def link_descriptions(text: str, unknown: set[str], heads: frozenset[str] | set[str]) -> str:
    """``the woman at the counter [[B]]`` -> ``the [[B|woman at the counter]]`` for each unknown person's code that
    a description stands right before; every other code is left as it is."""
    if "[[" not in text or not unknown:
        return text
    out: list[str] = []
    at = 0
    for match in _CODE_RE.finditer(text):
        code = match.group(1)
        if code not in unknown:
            continue
        before = text[at:match.start()]
        found = described_span(before, code, heads)
        if found is None:
            continue
        begin, phrase = found
        if "|" in phrase or "]" in phrase or "[" in phrase:
            continue
        out.append(before[:begin] + f"[[{code}|{phrase}]]")
        at = match.end()
    if not out:
        return text
    out.append(text[at:])
    return "".join(out)


def _head_words(folk: dict[int, dict[str, Any]]) -> frozenset[str]:
    """The person words a description may end on: sight words, hostile kinds, every trade word in the save and the
    labels' own nouns."""
    from app.census_play import HOSTILE_WORDS

    words = set(SIGHT_WORDS) | set(HOSTILE_WORDS)
    for p in folk.values():
        # A trade's head noun only ("water carrier" -> carrier, "keeper of the inn" -> keeper): "water" is no person.
        role = re.split(r"\b(?:of|at|from|for|in)\b", str(p.get("role") or "").replace("_", " ").lower())[0]
        found = re.findall(r"[a-z][a-z\-]*", role)
        if found and len(found[-1]) >= 3:
            words.add(found[-1])
        if not p["known"]:
            label = re.findall(r"[a-z][a-z\-]*", re.sub(r"\s*\([A-Z]+\)$", "", str(p.get("shown_as") or "")).lower())
            if label and len(label[-1]) >= 3:
                words.add(label[-1])
    return frozenset(words)


def _walk(value: Any, by_code: dict[str, dict[str, Any]], by_id: dict[int, dict[str, Any]], swap: _Swapper,
          unknown: set[str] | None = None, heads: frozenset[str] = frozenset(), key: str = "") -> Any:
    if isinstance(value, str):
        text = swap.text(value)
        if unknown and "[[" in text:
            text = link_descriptions(text, unknown, heads)
        if key in ("others_here", "others") and unknown:
            text = others_seen(text)
        return text
    if isinstance(value, list):
        if all(v is None or type(v) in (int, float, bool) for v in value):
            return value  # a map's numbers: no person in them
        return [_walk(v, by_code, by_id, swap, unknown, heads) for v in value]
    if isinstance(value, tuple):
        return [_walk(v, by_code, by_id, swap, unknown, heads) for v in value]
    if not isinstance(value, dict):
        return value
    person = None
    name_key = "name" if isinstance(value.get("name"), str) else "npc_name" if isinstance(value.get("npc_name"), str) \
        else ""
    if name_key:
        code = str(value.get("code") or value.get("npc_code") or "").upper()
        hit = by_code.get(code) if code else None
        if hit is None and value.get("npc_id") is not None:
            try:
                hit = by_id.get(int(value.get("npc_id")))
            except (TypeError, ValueError):
                hit = None
        if hit is not None and value[name_key] in (hit["name"], hit["shown_as"]):
            person = hit
    out = {k: _walk(v, by_code, by_id, swap, unknown, heads, str(k)) for k, v in value.items()}
    if person is not None:
        out[name_key] = person["shown_as"]
        out["shown_as"] = person["shown_as"]
        if not person["known"]:
            out["name_known"] = False
            hide_unmet(out, person)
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
    unknown = {p["code"] for p in folk.values() if not p["known"] and p["code"]}
    return _walk(content, by_code, folk, _Swapper(swaps, keep), unknown, _head_words(folk) if unknown else frozenset())
