"""
What the narrator is handed of a person whose name the player does not know (Stell, 2026-12-15).

Asked: "The narrator is handed strangers' real names. With 'a name the story wrote out counts as told', a stranger's
label turns into their name the first time the narrator writes it ... Should the narrator be handed what you can see
('a woman', her tag) for people whose name you do not know, so the name comes out only when she gives it?" Stell:
"yes". With the standing rules: "the llm should be fed what the player knows and where they dont"; "an @id should be
used to reference a character in which the game engine/ui replaces it for the name".

This is the narrator's counterpart of ``shown_as.page_view``, and it uses the same rule for who is known and the
same label (``shown_as.people``). It is one view over everything that goes OUT to the narrator: every model call made
while a turn's narration is written (the draft, the verifier, every prose retry and rewrite, the paragraph writer) has
its system and user text passed through ``apply`` (app/llm.py ``_chat_text`` / ``_chat_json`` / ``_chat_content``).
The engine's own records, readers and the context dict are untouched: only the text sent to the model changes.

What changes, for each person whose name is not known (census on only):

  * their full name, their census given and family names and a name-like alias on record become their label, the
    same one the page shows: "a woman", "an old man", "a bandit", and "a woman (B)" when two at one place look alike.
    Their code stays as it is, so a record reads ``{"name": "a woman", "code": "B", "role": "baker", ...}`` and the
    narrator's own rule ("Name [[code]]") gives "a woman [[B]]", which the engine binds by code as before and the page
    shows as the label or the description ("the [[B|woman]]");
  * a given or family name alone is swapped only where it is safe: no person whose name is known carries the word,
    nor the player, nor a place, and it is no ordinary word (app/unmet_names ``_ordinary``). A word two strangers
    with different labels share becomes "someone".

What stays: what they do (role, duty, where they work, what they are doing), every name of someone known, the player's
own names, place and venue names (a longer known name or place name always wins over a stranger's word inside it).

The name comes out when the person gives it (``offered``): on a turn whose line asks the one addressed person their
name (world._census_naming, the same reading the naming fact uses) or gives the player's own name to them, that one
person's name is left in, as before. If the story then writes it, it is told (census_play.note_names_written).

Ledger: ``census/names_held_back`` once a turn with the codes whose names were held back, ``census/name_offered``
for a name left in and why.
"""
from __future__ import annotations

import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

from app import turn_ledger

_WORD_RE = re.compile(r"\w+")
AMBIGUOUS = "someone"


class View:
    """The swaps for one turn: name forms of unknown people -> their label; known names and places kept as they are."""

    def __init__(self, entries: list[tuple[str, str | None, tuple[str, ...]]], offered: dict[str, str] | None = None,
                 codes: set[str] | None = None):
        # entries: (form, replacement or None to keep, codes it stands for)
        # codes: every person whose name is held back this turn (their handle "<label> (<CODE>)" reads back as theirs)
        self.codes = {str(c).upper() for c in codes or () if str(c).strip()}
        self.by_first: dict[str, list[tuple[str, str | None, tuple[str, ...]]]] = {}
        for form, label, codes in entries:
            self._add(form, label, codes)
            escaped = json.dumps(form, ensure_ascii=True)[1:-1]
            if escaped != form:
                self._add(escaped, label, codes)  # the same name inside a JSON packet sent with ensure_ascii
        for forms in self.by_first.values():
            forms.sort(key=lambda f: -len(f[0]))
        self.active = any(label is not None for forms in self.by_first.values() for _f, label, _c in forms) \
            or bool(self.codes)
        self.held: set[str] = set()
        self.offered = dict(offered or {})
        self.calls = 0
        self.replies: list[str] = []

    def _add(self, form: str, label: str | None, codes: tuple[str, ...]) -> None:
        first = _WORD_RE.match(form)
        if first is None or len(form) < 2:
            return
        bucket = self.by_first.setdefault(first.group(0), [])
        if any(f == form for f, _l, _c in bucket):
            return
        bucket.append((form, label, codes))

    def text(self, value: str) -> str:
        if not self.active or not value:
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
            for form, label, codes in forms:
                end = start + len(form)
                if not value.startswith(form, start):
                    continue
                if end < len(value) and (value[end].isalnum() or value[end] == "_"):
                    continue
                if label is not None:
                    out.append(value[at:start])
                    out.append(_cased(label, value, start))
                    at = end
                    self.held.update(codes)
                pos = end
                break
        if not out:
            return value
        out.append(value[at:])
        return "".join(out)


def _cased(label: str, value: str, start: int) -> str:
    """The label capitalised where a sentence starts: after . ! ? or a line break, or a quote opening there."""
    head = value[:start].rstrip(" \t")
    if head.endswith(("\"", "“")):
        before = head[:-1].rstrip(" \t")
        if not before or before[-1] in ".!?\n":
            return label[:1].upper() + label[1:]
        return label
    if not head or head[-1] in ".!?\n" or head.endswith("\\n"):
        return label[:1].upper() + label[1:]
    return label


_VIEW: ContextVar[View | None] = ContextVar("morkyn_narrator_view", default=None)
# What the model wrote during the last narrator scope (its replies), or None when no model call was made in it (a
# stub turn): census_play.names_written reads it so a name only the engine's own lines carry is not "told by the
# story".
_STORY: ContextVar[str | None] = ContextVar("morkyn_narrator_story", default=None)
# The codes whose name was left in for the last narrator scope (offered), for the readers after the draft.
_OFFERED: ContextVar[dict[str, str]] = ContextVar("morkyn_narrator_offered", default={})


# The one person the player's own line pointed at this turn (a typed @code or a name: the talk resolution's "tag" or
# "name" rule), for the readers after the draft. The engine told the narrator only they answer.
_ADDRESSED: ContextVar[str] = ContextVar("morkyn_narrator_addressed", default="")


def pointed_at(context: dict[str, Any] | None) -> str:
    """The code of the one person the player's line pointed at, by the turn's talk resolution; "" for none or more."""
    conv = (context or {}).get("conversation_turn") if isinstance(context, dict) else None
    if not isinstance(conv, dict) or str(conv.get("rule") or "") not in ("tag", "name"):
        return ""
    codes = [str(c).upper() for c in conv.get("addressed") or [] if str(c or "").strip()]
    return codes[0] if len(codes) == 1 else ""


def addressed_code() -> str:
    """The one person the last narrator scope's player line pointed at ("" for none)."""
    return str(_ADDRESSED.get() or "")


def offered_codes() -> dict[str, str]:
    """{code: why} of the people whose name the last turn's narrator was handed because it was asked or offered."""
    return dict(_OFFERED.get() or {})


def current() -> View | None:
    return _VIEW.get()


def heard(reply: str) -> None:
    """A model reply inside the narrator scope (app/llm.py _chat_content)."""
    view = _VIEW.get()
    if view is not None:
        view.replies.append(str(reply or ""))


def story_text() -> str | None:
    """Everything the model wrote in the last turn's narrator scope; None when it wrote nothing (no model call)."""
    return _STORY.get()


# The handle the view hands out, "<label> (<CODE>)", as the model writes it back: the "(CODE)" after a word, with or
# without the code form the narrator's rule adds after it ("a woman (D) [[D]]").
_HANDLE_BACK_RE = re.compile(r"(?<=[\w’'])\s*\(([A-Z]{1,3})\)(\s*\[\[\1\]\])?")


def read_back(reply: str, codes: set[str] | None = None) -> str:
    """The inverse of the view where a reply comes back (app/llm.py ``_chat_content``): the handle of a person whose
    name is held back ("a woman (D)") is that person's reference and becomes the code form the engine binds and the
    page links ("a woman [[D]]", shown as a linked "woman"). Only codes of people held back this turn; the case of
    the words before it is kept."""
    if codes is None:
        view = _VIEW.get()
        codes = view.codes if view is not None else set()
    if not codes or "(" not in str(reply or ""):
        return reply
    done: list[str] = []

    def swap(m: re.Match[str]) -> str:
        if m.group(1) not in codes:
            return m.group(0)
        done.append(m.group(1))
        return f" [[{m.group(1)}]]"

    out = _HANDLE_BACK_RE.sub(swap, str(reply))
    if done:
        turn_ledger.note("census", "handle_read_back", codes=sorted(set(done))[:20],
                         why="the narrator wrote the handle it was handed; read as the person's code")
    return out


def _bare_label(label: str, code: str = "") -> str:
    return re.sub(r"\s*\([A-Z]{1,3}\)$", "", str(label or "")).strip()


def seen_labels(conn, *, with_names: bool = False) -> dict[str, Any]:
    """{code: what can be seen ("a man")} of every person whose name the player does not know; {} with the census
    off. The letter the page adds for two who look alike is left off: the code beside it tells them apart.
    ``with_names``: {code: (label, stored name)}."""
    from app import shown_as

    if not shown_as._active():
        return {}
    return {p["code"]: ((_bare_label(p["shown_as"]), p["name"]) if with_names else _bare_label(p["shown_as"]))
            for p in shown_as.people(conn).values() if not p["known"] and p["code"] and p["shown_as"]}


def engine_ref(name: str, code: str, conn=None) -> str:
    """How an engine line (the Clerk's, an attack's) names someone: "Rosa Jansen [[J]]" when the player knows the
    name, else what can be seen, "a woman [[J]]" (the page shows a linked "woman"). Never raises."""
    code = str(code or "").strip().upper()
    plain = f"{name} [[{code}]]".strip() if code and name else (f"[[{code}]]" if code else str(name or ""))
    if not code:
        return plain
    try:
        if conn is None:
            from app import shown_as
            from app.db import connect

            if not shown_as._active():
                return plain
            with connect().closing() as own:
                labels = seen_labels(own, with_names=True)
        else:
            labels = seen_labels(conn, with_names=True)
    except Exception:
        return plain
    label, stored = labels.get(code) or ("", "")
    # Only a line that would carry their name changes: "the bandit [[B]]" is already what can be seen.
    said = {w.lower() for w in re.findall(r"[\w'’-]+", str(name or ""))}
    if not label or not said & {w.lower() for w in str(stored).split() if len(w) > 1}:
        return plain
    turn_ledger.note("census", "engine_line_label", code=code, why="an engine line names someone not yet known")
    return f"{label} [[{code}]]"


def sentence_caps(text: str) -> str:
    """An engine line that opens a sentence on a label ("a man [[B]] has no ...") opens with a capital."""
    return re.sub(r"(^|[.!?]\s+)(a|an|the)(?= )", lambda m: m.group(1) + m.group(2).capitalize(), str(text or ""))


def _cased_at(label: str, text: str, start: int) -> str:
    head = text[:start].rstrip(" \t")
    if not head or head[-1] in ".!?\n\"“":
        return label[:1].upper() + label[1:]
    return label


def hide_engine_names(conn, text: str) -> tuple[str, list[str]]:
    """The one gate over the story the player is shown: the full name of someone the player does not know, which the
    model never wrote this turn, came from an engine line or repair; it becomes what can be seen, bound by code
    ("the innkeeper, Cormac Coulter" -> "the innkeeper [[B]]"; "Cormac Coulter [[B]]" -> "a man [[B]]"). A name the
    model wrote (the person gave it) stays. Census off, or no model call on record this turn: unchanged."""
    story = story_text()
    if story is None or not text:
        return text, []
    from app import shown_as

    if not shown_as._active():
        return text, []
    folk = shown_as.people(conn)
    hits: list[str] = []
    out = str(text)
    for p in sorted(folk.values(), key=lambda q: -len(q["name"])):
        name, code = p["name"], p["code"]
        if p["known"] or not code or len(name.split()) < 2 or name not in out:
            continue
        if re.search(r"(?<![\w'’])" + re.escape(name) + r"(?![\w])", story):
            continue
        label = _bare_label(p["shown_as"])
        n = re.escape(name)
        tag = rf"(?:\s*\[\[{re.escape(code)}\]\])?"
        before = out
        # "the innkeeper, Cormac Coulter" -> "the innkeeper [[B]]": the description already says who.
        out = re.sub(rf"\b((?:the|a|an)\s+(?:[a-z][\w'’-]*\s+){{0,2}}?[a-z][\w'’-]*),\s+{n}{tag}(?![\w])",
                     lambda m: f"{m.group(1)} [[{code}]]", out)
        out = re.sub(rf"(?<![\w'’]){n}{tag}(?![\w])",
                     lambda m: f"{_cased_at(label, m.string, m.start())} [[{code}]]", out)
        if out != before:
            hits.append(code)
    if hits:
        turn_ledger.note("census", "hidden_name_caught", codes=hits[:20],
                         why="an engine line or repair wrote the name of someone the player does not know")
    return out, hits


def stranger_codes(conn=None) -> set[str]:
    """Codes of the people whose name the player does not know (census on); empty with the census off."""
    from app import shown_as

    if not shown_as._active():
        return set()
    if conn is None:
        from app.db import connect

        with connect().closing() as own:
            return stranger_codes(own)
    from app import census_play

    state = census_play.load_state(conn)
    known = {str(c) for c in state.get("known") or []}
    known_out = census_play._known_outsiders(state)
    out: set[str] = set()
    for r in conn.execute("SELECT id, code, cast_id, outsider, kind_number FROM npcs WHERE COALESCE(cast_id, '') != '' "
                          "OR (COALESCE(outsider, 0) = 1 AND COALESCE(kind_number, 0) > 0)").fetchall():
        row = dict(r)
        code = str(row.get("code") or "").strip().upper()
        if code and not shown_as.name_known(row, known, known_out):
            out.add(code)
    return out


def apply(system_prompt: str, user_prompt: str) -> tuple[str, str]:
    """The two texts as the narrator may see them (unchanged outside a narrator scope)."""
    view = _VIEW.get()
    if view is None or not view.active:
        return system_prompt, user_prompt
    view.calls += 1
    return view.text(str(system_prompt or "")), view.text(str(user_prompt or ""))


@contextmanager
def scope(view: View | None) -> Iterator[View | None]:
    """Every model call inside is handed the view; one ledger note on the way out."""
    token = _VIEW.set(view)
    _STORY.set(None)
    _OFFERED.set(dict(view.offered) if view is not None else {})
    _ADDRESSED.set(str(getattr(view, "addressed", "") or "") if view is not None else "")
    try:
        yield view
    finally:
        _VIEW.reset(token)
        if view is not None and view.replies:
            _STORY.set("\n".join(view.replies))
        if view is not None and view.held:
            turn_ledger.note("census", "names_held_back", codes=sorted(view.held)[:40], calls=view.calls)


@contextmanager
def suspended() -> Iterator[None]:
    """A model call that is an engine reader, not the narrator (the quest parser binds givers by name)."""
    token = _VIEW.set(None)
    try:
        yield
    finally:
        _VIEW.reset(token)


def _looks_like_name(text: str) -> bool:
    try:
        from app.name_repair import _looks_like_name as looks

        return looks(text)
    except Exception:
        return False


def build(conn, offered: dict[str, str] | None = None) -> View | None:
    """The turn's view, or None with the census off or nobody unknown. ``offered``: {code: why} left in."""
    from app import shown_as

    if not shown_as._active():
        return None
    folk = shown_as.people(conn)
    offered = {str(k).upper(): str(v) for k, v in (offered or {}).items() if str(k).strip()}
    unknown = [p for p in folk.values() if not p["known"] and p["name"] and p["code"] not in offered]
    if not unknown:
        return View([], offered) if offered else None
    from app import census_play
    from app import unmet_names as U

    state = census_play.load_state(conn)
    known = {str(c) for c in state.get("known") or []}
    known_out = {str(i) for i in state.get(census_play.KNOWN_OUTSIDERS_KEY) or []}
    _known_full, known_words = U._known_names(conn, known, known_out)
    places = U._place_names(conn)
    players = U._player_names(conn)
    ordinary = U._ordinary()

    keep: set[str] = set()
    for p in folk.values():
        if (p["known"] or p["code"] in offered) and p["name"]:
            keep.add(p["name"])
    keep |= {str(n).strip() for n in places + players if str(n).strip()}
    blocked = set(known_words)
    for phrase in places + players:
        blocked |= {U._base(w) for w in re.findall(r"[\w'’]+", str(phrase))}
    for p in folk.values():
        if p["code"] in offered and p["name"]:
            blocked |= {U._base(w) for w in p["name"].split()}

    ids = {int(p["id"]): p for p in unknown}
    rows = {int(r["id"]): dict(r) for r in conn.execute(
        f"SELECT id, cast_id, name FROM npcs WHERE id IN ({','.join('?' * len(ids))})", list(ids)).fetchall()} \
        if ids else {}
    cast: dict[str, tuple[str, str, str]] = {}
    cids = [str(r.get("cast_id") or "") for r in rows.values() if str(r.get("cast_id") or "")]
    for i in range(0, len(cids), 500):
        chunk = cids[i:i + 500]
        try:
            for c in conn.execute(f"SELECT id, name, given, family FROM cast WHERE id IN ({','.join('?' * len(chunk))})",
                                  chunk).fetchall():
                cast[str(c[0])] = (str(c[1] or ""), str(c[2] or ""), str(c[3] or ""))
        except Exception:
            cast = {}
            break
    aliases: dict[str, list[str]] = {}
    try:
        for a, code in conn.execute("SELECT alias, entity_code FROM aliases WHERE entity_type = 'npc'").fetchall():
            aliases.setdefault(str(code or "").upper(), []).append(str(a or ""))
    except Exception:
        pass

    full: dict[str, tuple[str, set[str]]] = {}
    words: dict[str, dict[str, set[str]]] = {}
    for p in unknown:
        label, code = str(p["shown_as"]), str(p["code"])
        row = rows.get(int(p["id"])) or {}
        cname, given, family = cast.get(str(row.get("cast_id") or ""), ("", "", ""))
        forms = {p["name"], cname} | {a for a in aliases.get(code, []) if _looks_like_name(a)}
        for form in {" ".join(str(f).split()) for f in forms if str(f or "").strip()}:
            if form in keep:
                continue
            if " " in form:
                slot = full.setdefault(form, (label, set()))
                slot[1].add(code)
                if slot[0] != label:
                    full[form] = (AMBIGUOUS, slot[1])
        singles = {given, family} if (given or family) else set()
        if not singles:
            bits = p["name"].split()
            singles = {bits[0], bits[-1]} if len(bits) > 1 else set(bits)
        for word in {w for s in singles for w in str(s).split()}:
            low = U._base(word)
            if len(word) < 3 or not word[:1].isupper() or low in blocked or low in ordinary:
                continue
            words.setdefault(word, {}).setdefault(label, set()).add(code)

    entries: list[tuple[str, str | None, tuple[str, ...]]] = []
    for form, (label, codes) in full.items():
        entries.append((form, label, tuple(sorted(codes))))
    for word, by_label in words.items():
        if word in full:
            continue
        codes = tuple(sorted({c for cs in by_label.values() for c in cs}))
        entries.append((word, next(iter(by_label)) if len(by_label) == 1 else AMBIGUOUS, codes))
    for name in keep:
        entries.append((name, None, ()))
    view = View(entries, offered, {str(p["code"]) for p in unknown if p["code"]})
    return view


# The player giving their own name: "tell her my name", or "my name is / I'm / call me" followed by one of the
# player's own names (checked below, so "I'm hungry" is not it).
_TELLS_MY_NAME_RE = re.compile(r"\b(?:tell|give|offer|say)\w*\s+(?:[\w@'’-]+\s+){0,3}?my\s+(?:own\s+)?name\b", re.I)
_MY_NAME_IS_RE = re.compile(r"\b(?:my\s+name\s*(?:is|'s|’s)|i\s*(?:'|’)?m|i\s+am|call\s+me)\s+(?P<name>[\w'’-]+)", re.I)


def _gives_own_name(conn, line: str) -> bool:
    if _TELLS_MY_NAME_RE.search(line or ""):
        return True
    from app import unmet_names as U

    own = {U._base(w) for n in U._player_names(conn) for w in re.findall(r"[\w'’-]+", str(n)) if len(w) > 1}
    return any(U._base(m.group("name")) in own for m in _MY_NAME_IS_RE.finditer(line or ""))


def offered_people(conn, context: dict[str, Any] | None, model_input: str) -> dict[str, str]:
    """{code: why} of the one addressed person whose name is left in this turn: the line asks their name ("asked",
    the naming fact's own reading, world._census_naming), or gives them the player's own name ("own_name_given")."""
    from app import world as W

    out: dict[str, str] = {}
    ctx = context if isinstance(context, dict) else {}
    try:
        asked = W._census_naming(ctx, model_input) or {}
    except Exception:
        asked = {}
    if asked.get("asked") and str(asked.get("subject") or "").strip():
        out[str(asked["subject"]).upper()] = "asked"
    if not out:
        from app.naming import name_request_intent

        conv = ctx.get("conversation_turn") if isinstance(ctx.get("conversation_turn"), dict) else {}
        addressed = [str(c).upper() for c in conv.get("addressed") or [] if str(c).strip()]
        line = W._player_line(model_input)
        if len(addressed) == 1 and (name_request_intent(line).get("kind") == "self" or _gives_own_name(conn, line)):
            out[addressed[0]] = "own_name_given"
    if out:
        from app import shown_as

        folk = {p["code"]: p for p in shown_as.people(conn).values() if p["code"]}
        out = {code: why for code, why in out.items() if code in folk and not folk[code]["known"]}
        for code, why in out.items():
            turn_ledger.note("census", "name_offered", code=code, why=why)
    return out
