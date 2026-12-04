"""
A name the narrator writes for nobody here (docs/PremadePeople.md 4.5, 6.1; slice C).

Stell (2026-12-05): "if the llm inputs a name without @C (can use name databases
to check instead of relying on checkers or chance) it should re-ask specifically
pointing out the fault and editing just that part ... getting the llm read that
part, parties involved and filling in the text with the prefixed name"; on a
wrong answer: "yes, cut it and log it".

After the draft, behind ``AI_RPG_CENSUS`` and only where the player stands in a
census tile (elsewhere today's rules stand):

1. **Find it by lookup, no ask.** A capitalised word in the prose that is a
   given or family name in the name registries (app/name_registry.py) or of a
   census person of this tile. Not a name: the player's own, a place on
   record, a word that opens a sentence and is a common word ("Will", "May"),
   a word before a place word ("Hill Street"), one followed by a code
   ("[[C]]"), and one the player typed. Not a fault: a person handed to the
   narrator this turn (any part of their name), a person on record in
   ``npcs`` (any part of their name: someone real, elsewhere), and a census
   person anywhere named in full.
2. **One small ask per sentence** (the interpreter's style, temperature 0):
   the sentence, the people here as a numbered list (name, trade, he or she),
   the fault said plainly, one question; the answer is a number, 0 for none.
3. **The engine fills it in**: that name in that sentence becomes the picked
   person's name with their code ("Hal Brenner [[A]]"); a possessive keeps its
   "'s"; a second mention in the same sentence gets the given name. Nothing
   else in the turn changes.
4. **Answer 0, a number not listed, or no usable reply**: the sentence is cut
   (the interpreter's cut with its floor; the scene's first sentence and the
   player's own quoted words are never cut; below the floor the prose stands)
   and ``turn_ledger.note("name_repair", ...)`` records the name, the sentence
   and what was done.

At most MAX_REPAIRS asks a turn. Asks only when the turn's trace holds a real
model request (check_outcome / where_ended's rule); the ask is injectable
(``set_pick_ask``) and replaces only the transport.
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable, Iterable

from app import turn_ledger

PHASE = "name_repair"
MAX_REPAIRS = 3
MAX_TOKENS = 6

Ask = Callable[[str, str, int], Any]
_ASK_OVERRIDE: list[Ask | None] = [None]

# Words that open a sentence and are words before they are names: a name
# registry holds "Will", "May", "Hope", "You". Mid-sentence, a capital is a name.
_COMMON_OPENERS = frozenset("""
a an the i you he she it we they me him her us them my your his its our their this that these those
there here then now when where while what who whom whose which why how if as so but and or nor yet for
of to in on at by with from into onto over under after before behind beside between beyond through
not no yes oh ah well still just even only also again ever never always sometimes perhaps maybe
will would shall should may might must can could do does did is are was were be been being have has had
some any all each every both either neither many much more most few less least other another such
one two three four five six seven eight nine ten first last next old young new long short
hope grace faith joy mercy patience prudence honor honour charity constance rose lily may june april august
mark bill sue jack frank pat rob grant hunter mason carter baker smith miller stone hill wood brook
dawn eve sky rain storm summer winter autumn spring north south east west sun moon star
come go look see stay wait listen stop let thank please sorry good fine right sure true dear sir madam
""".split())
# A capitalised word before one of these is part of a place's name: "Hill Street", "Rose Inn".
_PLACE_WORDS = frozenset("""
street lane road square gate inn tavern market hall court row way bridge alley yard hill quay wharf dock
house manor tower keep chapel temple shrine well green common field farm mill wood woods forest river
brook ford cross end close place walk circus terrace avenue district ward quarter town city village
""".split())
# Titles stay in front of a name that is filled in: "Master Garrick" -> "Master Hal Brenner".
_TITLES = frozenset("""
master mistress mister missus goodman goodwife sir dame lady lord old young little big captain sergeant
father mother brother sister uncle aunt elder widow reeve doctor
""".split())
_TOKEN_RE = re.compile(r"[A-Z][a-z]+(?:['’-][A-Za-z]+)?")
_CODE_AFTER_RE = re.compile(r"\s*\[\[[A-Z]{1,3}\]\]")
_POSSESSIVE_RE = re.compile(r"['’]s\b")


def set_pick_ask(ask: Ask | None) -> Ask | None:
    """Use ``ask`` for the pick (None: the turn's own model). Returns the previous one."""
    previous = _ASK_OVERRIDE[0]
    _ASK_OVERRIDE[0] = ask
    return previous


def model_wrote(result: dict[str, Any]) -> bool:
    trace = (result or {}).get("_model_trace")
    return isinstance(trace, list) and any(isinstance(e, dict) and e.get("event") == "request" for e in trace)


def model_ask(result: dict[str, Any]) -> Ask | None:
    """The turn's own model through _chat_text, on the turn's usage and trace; None when no model wrote it."""
    if not model_wrote(result):
        return None
    trace = result["_model_trace"]
    usage = result.get("_model_usage")
    if not isinstance(usage, list):
        usage = []
        result["_model_usage"] = usage

    def ask(phase: str, prompt: str, max_tokens: int) -> str:
        from app import llm
        from app.interpreter import SYSTEM_PROMPT

        return llm._chat_text(
            SYSTEM_PROMPT, prompt, timeout=llm._model_timeout(30, 90, "AI_RPG_NAME_REPAIR_TIMEOUT"),
            usage=usage, phase=phase, max_tokens=max_tokens, trace=trace, temperature=0.0,
        )

    return ask


# ---------------------------------------------------------------------------
# The ask (one question, fewest plain words, no examples)
# ---------------------------------------------------------------------------


def ask_pick(sentence: str, name: str, people: list[dict[str, Any]]) -> str:
    listed = "\n".join(f"{i}. {p['name']}, {p['trade']}, {p['pronoun']}" for i, p in enumerate(people, 1))
    return (
        f'Read this sentence.\n\n"{sentence}"\n\n'
        f'"{name}" is nobody here. The people here are:\n{listed}\n\n'
        "Which number is the sentence about? Answer with the number, or 0 for none."
    )


def read_pick(raw: Any, count: int) -> int | None:
    """The number picked, 0 for none; None when the reply holds no number."""
    from app.interpreter import _reply_text

    found = re.search(r"\d+", _reply_text(raw))
    if not found:
        return None
    value = int(found.group(0))
    return value if 0 <= value <= count else None


# ---------------------------------------------------------------------------
# Finding name words (lookup only)
# ---------------------------------------------------------------------------


_REGISTRY_WORDS: list[frozenset[str]] = []


def registry_words() -> frozenset[str]:
    if not _REGISTRY_WORDS:
        from app import name_registry

        words: set[str] = set()
        for part in name_registry.all_name_parts():
            for w in re.findall(r"[A-Za-z][a-z'’-]+", str(part or "")):
                words.add(w.lower())
        _REGISTRY_WORDS.append(frozenset(words))
    return _REGISTRY_WORDS[0]


def _words_of(name: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z'’-]+", str(name or "")) if len(w) > 1}


class Lookup:
    """What counts as a name, and whose, for one turn."""

    def __init__(self, conn, handed: list[dict[str, Any]], player_input: str, spot: dict[str, Any] | None,
                 proposed: Iterable[str] = ()) -> None:
        from app import census

        self.conn = conn
        # The names the turn's own ops propose for new people are name words too: the
        # engine binds those people to someone it made, so the prose's name is nobody's.
        self.registry = registry_words() | {w for name in proposed for w in _words_of(name)}
        self.tile_names: set[str] = set()
        if spot is not None:
            for p in census.people_of_tile(conn, spot["city_id"], spot["cx"], spot["cy"], alive=False):
                self.tile_names |= _words_of(p.get("given") or "") | _words_of(p.get("family") or "")
        self.not_names: set[str] = set()
        row = conn.execute("SELECT name FROM player WHERE id = 1").fetchone()
        if row:
            self.not_names |= _words_of(row[0])
        for (name,) in conn.execute("SELECT name FROM locations"):
            self.not_names |= _words_of(name)
        self.fine: set[str] = set()
        for person in handed:
            self.fine |= _words_of(person.get("name") or "")
        for (name,) in conn.execute("SELECT name FROM npcs"):
            self.fine |= _words_of(name)
        try:
            for (alias,) in conn.execute("SELECT alias FROM aliases WHERE entity_type = 'npc'"):
                self.fine |= _words_of(alias)
        except Exception:
            pass
        self.typed = _words_of(player_input)

    def is_name_word(self, word: str) -> bool:
        w = word.lower().replace("’", "'")
        w = w[:-2] if w.endswith("'s") else w
        return (w in self.registry or w in self.tile_names) and w not in self.not_names

    def census_full_name(self, full: str) -> bool:
        """A census person anywhere wears this full name: someone real, elsewhere."""
        if " " not in full.strip():
            return False
        try:
            return self.conn.execute("SELECT 1 FROM cast WHERE name = ? LIMIT 1", (full.strip(),)).fetchone() is not None
        except Exception:
            return False


def _opens_sentence(text: str, at: int, unit_start: int) -> bool:
    before = text[unit_start:at].strip()
    return not before or before[-1:] in {'"', "“", "‘", "'", "(", "—", "–", ":"}


def find_faults(text: str, units: list[tuple[int, int, str]], look: Lookup) -> list[dict[str, Any]]:
    """Name runs that are nobody's: [{"unit", "start", "end", "name"}], in text order, one per sentence."""
    out: list[dict[str, Any]] = []
    for index, (u_start, u_end, _sentence) in enumerate(units):
        tokens = list(_TOKEN_RE.finditer(text, u_start, u_end))
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            word = tok.group(0)
            low = word.lower()
            if (low in _COMMON_OPENERS and _opens_sentence(text, tok.start(), u_start)) or not look.is_name_word(word):
                i += 1
                continue
            # The run: the capitalised words joined to this one by a space ("Garrick Stone"),
            # a title before it left standing ("Master Garrick Stone" -> "Garrick Stone").
            j = i
            while j + 1 < len(tokens) and text[tokens[j].end():tokens[j + 1].start()] == " " \
                    and tokens[j + 1].group(0).lower() not in _COMMON_OPENERS:
                j += 1
            k = i
            while k - 1 >= 0 and text[tokens[k - 1].end():tokens[k].start()] == " " \
                    and tokens[k - 1].group(0).lower() not in _TITLES \
                    and not (tokens[k - 1].group(0).lower() in _COMMON_OPENERS
                             and _opens_sentence(text, tokens[k - 1].start(), u_start)):
                k -= 1
            start, end = tokens[k].start(), tokens[j].end()
            run = text[start:end]
            after = text[end:end + 40]
            nxt = re.match(r"\s+([A-Za-z]+)", after)
            i = j + 1
            words = {w.lower() for w in re.findall(r"[A-Za-z]+", run)}
            if _CODE_AFTER_RE.match(after) or (nxt and nxt.group(1).lower() in _PLACE_WORDS):
                continue
            if words & look.fine or words & look.typed or look.census_full_name(run):
                continue
            if words & look.not_names:
                continue
            bare = _POSSESSIVE_RE.sub("", run)
            out.append({"unit": index, "start": start, "end": start + len(bare), "name": bare})
            break  # one fault per sentence: one ask
    return out


# ---------------------------------------------------------------------------
# The repair
# ---------------------------------------------------------------------------


def _pronoun(person: dict[str, Any]) -> str:
    p = str(person.get("pronouns") or "").strip().lower()
    return {"he": "he", "she": "she"}.get(p.split("/")[0], "they")


def handed_people(prompt_context: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The living people at the player's place in the context the narrator read: name, code, trade, he/she."""
    from app.prompts import _location_with_people

    out: list[dict[str, Any]] = []
    source = _location_with_people(prompt_context or {}) if isinstance(prompt_context, dict) else {}
    for npc in (source or {}).get("npcs") or []:
        if not isinstance(npc, dict) or not str(npc.get("name") or "").strip():
            continue
        if int(npc.get("dead") or 0) or int(npc.get("died_turn") or 0) > 0:
            continue
        out.append({"name": str(npc["name"]).strip(), "code": str(npc.get("code") or ""),
                    "trade": str(npc.get("role") or "person"), "pronoun": _pronoun(npc),
                    "kind": str(npc.get("kind") or ""), "kind_number": int(npc.get("kind_number") or 0)})
    return out


def label_for(person: dict[str, Any], *, opens: bool) -> tuple[str, str]:
    """(first mention with code, a later mention) for a person; a numbered outsider is 'the <kind>'."""
    from app import unnamed

    name, code = person["name"], person.get("code") or ""
    if person.get("kind") and person.get("kind_number") and name == unnamed.numbered(person["kind"], person["kind_number"]):
        said = unnamed.story_label(person["kind"], definite=True)
        if opens:
            said = said[:1].upper() + said[1:]
        return (f"{said} [[{code}]]" if code else said), said
    return (f"{name} [[{code}]]" if code else name), name.split()[0]


def _fill(text: str, start: int, end: int, unit_end: int, name: str, person: dict[str, Any], unit_start: int) -> str:
    """The fault and any repeat of the same name in the same sentence, replaced; the rest untouched."""
    first, later = label_for(person, opens=_opens_sentence(text, start, unit_start))
    head, tail = text[:start], text[end:unit_end]
    rest = text[unit_end:]
    tail = re.sub(r"(?<![\w'])" + re.escape(name) + r"(?![\w])", later, tail)
    return head + first + tail + rest


def repair_turn(result: dict[str, Any], player_input: str, prompt_context: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Find, ask, fill or cut (module doc). Writes the turn's prose back when it changed. Returns the repairs."""
    from app import census_play
    from app.db import connect
    from app.interpreter import FLOOR_CHARS, FLOOR_SHARE, _cut, plain, units
    from app.narration_pipeline import player_quotes
    from app import world as W

    text = W._narration_text_of(result)
    if not text.strip():
        return []
    with connect().closing() as conn:
        spot = census_play.spot_of(conn)
        if spot is None:
            return []
        handed = handed_people(prompt_context)
        proposed = [str(n.get("name") or "") for n in result.get("npcs") or []
                    if isinstance(n, dict) and not str(n.get("code") or "").strip()]
        look = Lookup(conn, handed, W._player_line(player_input), spot, proposed)
        spans = units(text)
        faults = find_faults(text, spans, look)
    if not faults:
        return []
    if not model_wrote(result):
        turn_ledger.note("name_repair", "not_asked_no_model", names=[f["name"] for f in faults][:6])
        return []
    ask = _ASK_OVERRIDE[0] or model_ask(result)
    if ask is None:
        return []
    quotes = [q.lower() for q in player_quotes(W._player_line(player_input)) if q]
    repairs: list[dict[str, Any]] = []
    to_cut: list[tuple[int, int, str]] = []
    fills: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for fault in faults[:MAX_REPAIRS]:
        u_start, u_end, sentence = spans[fault["unit"]]
        if any(q in plain(sentence).lower() for q in quotes):
            turn_ledger.note("name_repair", "player_words_left", name=fault["name"], sentence=plain(sentence)[:200])
            continue
        reply: Any = None
        started = time.time()
        error = ""
        if handed:
            try:
                reply = ask(PHASE, ask_pick(plain(sentence), fault["name"], handed), MAX_TOKENS)
            except Exception as exc:  # the model is down or slow: no answer, the sentence is cut
                error = f"{type(exc).__name__}: {exc}"[:200]
        picked = read_pick(reply, len(handed)) if handed else 0
        record = {"name": fault["name"], "sentence": plain(sentence)[:240], "reply": str(reply or "")[:60],
                  "seconds": round(time.time() - started, 3)}
        if error:
            record["error"] = error
        if picked:
            person = handed[picked - 1]
            record.update(done="filled", person=person["name"], code=person["code"])
            fills.append((fault, person))
        else:
            record["done"] = "cut"
            if fault["unit"] == 0:
                record["done"] = "kept_first_sentence"
            else:
                to_cut.append((u_start, u_end, sentence))
        repairs.append(record)
    # Fills back to front, so the earlier offsets hold; cuts after, on the filled text.
    new_text = text
    for fault, person in sorted(fills, key=lambda fp: -fp[0]["start"]):
        u_start, u_end, _s = spans[fault["unit"]]
        new_text = _fill(new_text, fault["start"], fault["end"], u_end, fault["name"], person, u_start)
    if to_cut:
        filled_spans = units(new_text)
        wanted = {plain(s).strip() for _a, _b, s in to_cut}
        picked_spans = [(a, b, s) for a, b, s in filled_spans if plain(s).strip() in wanted]
        cut = new_text
        for a, b, _s in sorted(picked_spans, reverse=True):
            cut = _cut(cut, a, b)
        before, after = len(plain(new_text)), len(plain(cut))
        if picked_spans and after >= FLOOR_CHARS and after >= before * FLOOR_SHARE:
            new_text = cut
        else:
            for record in repairs:
                if record.get("done") == "cut":
                    record["done"] = "kept_floor"
    for record in repairs:
        turn_ledger.note("name_repair", str(record.get("done") or ""), **{k: v for k, v in record.items() if k != "done"})
    if new_text != text:
        W._set_narration_text(result, new_text)
    return repairs
