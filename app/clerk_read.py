"""The Clerk, stage 2: the pre-draft read of the player's line (docs/Clerk.md "Reading the line").

Engine first, one yes/no per candidate. The engine builds every candidate from keywords and its
own records (the verbs of each act class, the names of the rows the player holds, ``!I5`` /
``@A`` / ``[[J]]`` codes, the people here, ``$N`` and the coin words of the world's set); the model
only confirms, in the interpreter's plain shape:

    Read this.

    <the player's line>

    Does the player hand the circuit board to Rosa in this line? Answer yes or no.

The model never sizes a sum and never names a thing: an amount is read by app.currency, an item
is a row the player holds (or, for a buy or a take, the plain noun phrase the line names), and
the other side is a code or a person on record. ``requests_from_line`` returns ``clerk.make_request``
forms with ``source="line"`` and the line as evidence; world._clerk_requests_for_line runs
``clerk.check`` on each (shadow: logged only; on: applied).

How a verb class and what sits beside it decide the act (fix by class, not phrasing):
  give / hand / offer  + a held thing            -> give
                       + a held thing + a sum    -> sell
                       + a sum, no thing         -> pay
                       + a sum "for <thing>"     -> buy
  sell                                           -> sell
  buy / purchase                                 -> buy
  pay / settle                                   -> pay
  take / grab / pick up                          -> take (with a sum in the clause: buy)
  use / draw / wield / equip                     -> use
  drop / discard / set down                      -> drop
A sum is the clause's own, else the line's one sum ("I count out thirty caps and hand them to
Bisi"). A clause that asks ("I ask her to sell me ...", "whether she would buy") is a question, not a
commit, and builds nothing; a denied clause (prose_state.strip_negated_clauses) builds nothing; a
verb aimed at "me" ("give me the knife") is the other side's act.

Asks: at most MAX_ASKS per line (``report["asks"]`` holds each with its timing, interpreter._ask).
"no" drops the candidate. No answer (no model, a timeout, the cap) keeps a candidate only when it
was built from a code (``!I5``, ``@A``, ``[[J]]``); a name-built one is dropped, and ``report["dropped"]``
says why.

Run the tests:  .venv/bin/python -m unittest tests.test_clerk_read
"""
from __future__ import annotations

import re
from typing import Any, Callable

from app import clerk, currency

Ask = Callable[[str, str, int], str]

# Tests set ASK_OVERRIDE[0] to a scripted ask; the game leaves it None.
ASK_OVERRIDE: list[Ask | None] = [None]

MAX_ASKS = 6
MAX_CANDIDATES = 8

# The verb classes, base and -ing forms only: "hands", "gives" are another's act in a first-person line.
_VERBS: tuple[tuple[str, str], ...] = (
    ("give", r"give|giving|hand(?:\s+over)?|handing(?:\s+over)?|offer|offering|pass|passing"),
    ("sell", r"sell|selling"),
    ("buy", r"buy|buying|purchase|purchasing"),
    ("pay", r"pay|paying|settle|settling"),
    ("take", r"take|taking|grab|grabbing|pick\s+up|picking\s+up|pick|picking"),
    ("use", r"use|using|draw|drawing|wield|wielding|equip|equipping|brandish|brandishing"),
    ("drop", r"drop|dropping|discard|discarding|set\s+down|setting\s+down|put\s+down|putting\s+down|"
             r"toss\s+away|leave\s+behind"),
)
_VERB_RE = re.compile(r"\b(?:" + "|".join(f"(?P<{act}>{forms})" for act, forms in _VERBS) + r")\b", re.I)
_ANY_VERB = r"(?:" + "|".join(forms for _, forms in _VERBS) + r"|trade|swap|barter|help|work|fight|talk|speak|see|look)"
# "in your hand", "my hand on the wire", "the offer": a verb word after a determiner is a noun.
_NOUN_USE_RE = re.compile(r"\b(?:the|a|an|my|your|his|her|their|its|our|in|on|of|left|right|one|both|each|other|free|"
                          r"upper|lower|good|bad|first|last)\s*$", re.I)
# "offer to sell", "offer to pay": the inner verb is the act.
_TO_VERB_RE = re.compile(r"^\s+to\s+" + _ANY_VERB + r"\b", re.I)
# "!" splits only as a mark, never the "!I5" item prefix.
_CLAUSE_SPLIT_RE = re.compile(r"[,;.?\n]+|!(?=\s|$)|\s+(?:and|then|but)\s+(?=\w)", re.I)
_ASKED_RE = re.compile(r"\b(?:ask|asks|asking|asked|whether|wonder|wondering)\b", re.I)
_QUESTION_RE = re.compile(r"\?\s*$")
_ITEM_CODE_RE = re.compile(r"(?:!|\[\[)(I\d{1,6})(?:\]\])?", re.I)
_NPC_CODE_RE = re.compile(r"(?:@|\[\[)([A-Z]{1,3})(?:\]\])?(?![\w])", re.I)
_PLACE_CODE_RE = re.compile(r"(?:#|\[\[)(L\d{1,6})(?:\]\])?", re.I)
_MONEY_CMD_RE = re.compile(r"\$(\d{1,9})\b")
_PRONOUN_OTHER_RE = re.compile(r"\b(?:her|him|them|you)\b", re.I)
_ME_RE = re.compile(r"\b(?:me|us|myself|ourselves)\b", re.I)
_DETERMINER = r"(?:the|a|an|some|this|that|these|those|my|her|his|their|its|one\s+of\s+the|whatever|any|another)"
_STOP = (r"(?:from|to|for|off|out|into|onto|and|with|at|in|on|back|down|up|over|toward|towards|as|so|then|but|"
         r"if|now|please|again|while|before|after|until|she|he|they|it|that|which|who|around|about|away|aside|"
         r"along|through|across)")
_WORD = r"[a-z][\w'’-]*"
_NOUN_PHRASE = r"(?!" + _STOP + r"\b)" + _WORD + r"(?:\s+(?!" + _STOP + r"\b)" + _WORD + r"){0,3}"
_NOUN_RE = re.compile(
    r"^\s*(?:" + _PRONOUN_OTHER_RE.pattern + r"\s+)?(?:" + _DETERMINER + r"\s+)?"
    r"(?:(?P<count>\d{1,4}|two|three|four|five|six|seven|eight|nine|ten|a\s+pair\s+of|a\s+couple\s+of)\s+)?"
    r"(?P<noun>" + _NOUN_PHRASE + r")",
    re.I,
)
_FOR_THING_RE = re.compile(r"\bfor\s+(?:" + _DETERMINER + r"\s+)?(?P<noun>" + _NOUN_PHRASE + r")", re.I)
# Takes that are no thing: "take a look", "take the job", "take a seat".
_NOT_A_THING = {
    "look", "time", "care", "note", "job", "work", "step", "breath", "seat", "turn", "chance", "point", "offer",
    "deal", "road", "path", "lead", "cover", "aim", "it", "them", "one", "this", "that", "these", "those", "part",
    "place", "stand", "position", "moment", "minute", "second", "hour", "word", "name", "hint", "cue", "risk",
    "stock", "charge", "advantage", "heart", "hold", "shape", "shelter", "refuge", "pride", "pity", "stairs",
    "ladder", "tunnel", "gate", "door", "exit", "left", "right", "way", "route", "corner", "stance", "guard",
    "lot", "long", "while", "rest", "nap", "walk", "drink", "sip", "bite", "swing", "shot", "hit", "beating",
    "nod", "smile", "glance", "wave", "wink", "shrug", "grin", "thanks", "answer", "reply", "story", "news",
    "truth", "lie", "promise", "warning", "choice", "say", "signal", "sign", "directions", "help", "hand",
    # Paid for, not bought: a debt, a service, a night's lodging.
    "debt", "debts", "fee", "fees", "toll", "rent", "room", "bed", "night", "passage", "ride", "information",
    "trouble", "silence", "service", "services", "favour", "favor", "repair", "repairs", "lesson", "lessons",
    "trip", "journey", "meal", "drinks", "share", "cut", "half", "price", "cost", "rest", "safety", "protection",
}
_NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                 "a pair of": 2, "a couple of": 2}


def _norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _bare(name: str) -> str:
    from app.world import _bare_item_name

    return _bare_item_name(name)


def _tokens(name: str) -> list[str]:
    from app.world import _item_name_tokens

    return _item_name_tokens(str(name or "").lower())


def _mentions(text_l: str, name_l: str) -> bool:
    from app.world import _sentence_mentions_item

    return _sentence_mentions_item(text_l, name_l, _tokens(name_l))


def _is_coin(name: str) -> bool:
    try:
        from app.world import _coin_name_match

        return bool(_coin_name_match(name))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# The pieces: amounts, items, the other side
# ---------------------------------------------------------------------------


def amounts_in(text: str, cset: dict[str, Any]) -> list[int]:
    """Every sum the text names, in base units: ``$N`` commands first, then the coin words of the set."""
    out: list[int] = []
    for m in _MONEY_CMD_RE.finditer(str(text or "")):
        out.append(int(m.group(1)))
    try:
        for found in currency.parse_all_amounts(str(text or ""), cset):
            units = int(found.get("units") or 0)
            if units > 0:
                out.append(units)
    except Exception:
        pass
    return out


def held_item_in(text: str, inventory_rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The one held row the text names: a code first (``!I5`` / ``[[I5]]``), then the longest name the
    engine's matcher finds; None when none."""
    rows = [r for r in inventory_rows or [] if isinstance(r, dict) and int(r.get("quantity") or 1) > 0]
    for m in _ITEM_CODE_RE.finditer(text):
        code = m.group(1).upper()
        for row in rows:
            if str(row.get("code") or "").upper() == code:
                return {"name": str(row.get("name") or ""), "code": code, "by": "code"}
    text_l = text.lower()
    hits = []
    for row in rows:
        name = str(row.get("name") or "")
        if not name or _is_coin(name):
            continue
        if _mentions(text_l, name.lower()):
            hits.append(row)
    if not hits:
        return None
    best = max(hits, key=lambda r: len(_bare(str(r.get("name") or ""))))
    return {"name": str(best.get("name") or ""), "code": str(best.get("code") or "") or None, "by": "name"}


def _is_thing(noun: str, cset: dict[str, Any]) -> bool:
    """A noun phrase that names a thing: its head (last word) is no non-thing, it is no pronoun and no sum."""
    words = noun.split() if noun else []
    if not words or words[-1] in _NOT_A_THING or words[0] in {"it", "them", "one", "me", "us"}:
        return False
    if amounts_in(noun, cset) or _is_coin(noun):
        return False
    coin_words = set(currency.coin_words(cset))
    return noun not in coin_words and words[-1] not in coin_words and words[0] not in coin_words


def _strip_person(text: str, people_here: list[dict[str, Any]] | None) -> str:
    """The text without a leading code or name of someone here: "Rosa the rope" -> "the rope"."""
    out = re.sub(r"^\s*(?:@[A-Za-z]{1,3}|\[\[[A-Z]{1,3}\]\])(?:'s)?\s+", " ", text)
    for p in people_here or []:
        for word in sorted(_name_words(str((p or {}).get("name") or "")), key=len, reverse=True):
            out = re.sub(r"^\s*" + re.escape(word) + r"(?:'s)?\s+", " ", out, flags=re.I)
    return out


def noun_after(text: str, cset: dict[str, Any], people_here: list[dict[str, Any]] | None = None) -> tuple[str, int] | None:
    """The plain thing a clause names right after its verb ("take the circuit board" -> ("circuit board", 1);
    "buy two ration bars" -> ("ration bars", 2)); None for a pronoun, a sum or a non-thing."""
    m = _NOUN_RE.match(_strip_person(text, people_here))
    if not m:
        return None
    noun = _norm(m.group("noun")).lower()
    if not _is_thing(noun, cset):
        return None
    count = 1
    raw = _norm(m.group("count") or "").lower()
    if raw:
        count = int(raw) if raw.isdigit() else _NUMBER_WORDS.get(raw, 1)
    return noun, max(1, count)


def thing_for(text: str, cset: dict[str, Any]) -> str | None:
    """The thing a sum is offered for: "five caps for the board" -> "board"."""
    m = _FOR_THING_RE.search(text)
    if not m:
        return None
    noun = _norm(m.group("noun")).lower()
    return noun if _is_thing(noun, cset) else None


def _name_words(name: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-z][\w'’-]*", str(name or "")) if len(w) >= 3]


def _named_person(text_l: str, people: list[dict[str, Any]]) -> dict[str, Any] | None:
    hits: list[tuple[int, dict[str, Any]]] = []
    for p in people:
        name = str(p.get("name") or "")
        words = _name_words(name)
        if not words:
            continue
        if name.lower() in text_l:
            hits.append((len(name), p))
            continue
        for w in words:
            if re.search(r"(?<![\w'])" + re.escape(w.lower()) + r"(?![\w])", text_l):
                hits.append((len(w), p))
                break
    if not hits:
        return None
    hits.sort(key=lambda h: -h[0])
    best = hits[0][1]
    return {"code": str(best.get("code") or "").upper(), "name": str(best.get("name") or ""), "kind": "npc"}


def other_in(text: str, people_here: list[dict[str, Any]], *, earlier: str = "",
             addressed: str | None = None) -> dict[str, Any] | None:
    """Who the clause moves a thing to or from: a code (``@A`` / ``[[J]]``) first, a name of someone here,
    a pronoun (her, him, them) for the person named earlier in the line, else the one addressed; a
    ``#L`` code is the place. None for nobody."""
    people = [p for p in people_here or [] if isinstance(p, dict) and p.get("code")]
    by_code = {str(p.get("code") or "").upper(): p for p in people}

    def person(code: str, by: str) -> dict[str, Any]:
        row = by_code.get(code.upper()) or {}
        return {"code": code.upper(), "name": str(row.get("name") or ""), "kind": "npc", "by": by}

    for m in _NPC_CODE_RE.finditer(text):
        return person(m.group(1), "code")
    for m in _PLACE_CODE_RE.finditer(text):
        return {"code": m.group(1).upper(), "name": "", "kind": "place", "by": "code"}
    named = _named_person(text.lower(), people)
    if named:
        return {**named, "by": "name"}
    if _PRONOUN_OTHER_RE.search(text) and not _ME_RE.search(text):
        before = _named_person(str(earlier or "").lower(), people)
        if before:
            return {**before, "by": "pronoun"}
        for m in _NPC_CODE_RE.finditer(str(earlier or "")):
            return person(m.group(1), "pronoun")
        if addressed and addressed.upper() in by_code:
            return person(addressed, "pronoun")
    return None


# ---------------------------------------------------------------------------
# Candidates by keyword
# ---------------------------------------------------------------------------


def _clauses(text: str) -> list[tuple[int, str]]:
    """(start, clause) for each clause of the text, in order."""
    out: list[tuple[int, str]] = []
    pos = 0
    for part in _CLAUSE_SPLIT_RE.split(text):
        if not part or not part.strip():
            continue
        start = text.find(part, pos)
        if start < 0:
            start = pos
        out.append((start, part.strip()))
        pos = start + len(part)
    return out


def _form(act: str, item: dict[str, Any] | None, qty: int, other: dict[str, Any] | None, amount: int | None,
          by: str, clause: str) -> dict[str, Any]:
    return {
        "act": act,
        "item": {"name": item["name"], "code": item.get("code"), "qty": max(1, int(qty))} if item else None,
        "other": (other or {}).get("code"),
        "other_name": (other or {}).get("name") or "",
        "amount": int(amount) if (amount and act in ("buy", "sell", "pay")) else None,
        "by": by,
        "clause": clause,
    }


def candidates(line: str, *, inventory_rows: list[dict[str, Any]], people_here: list[dict[str, Any]],
               cset: dict[str, Any], addressed: str | None = None) -> list[dict[str, Any]]:
    """The moves the line's words commit to, by keyword and record only (no model). Each:
    {act, item: {name, code, qty} | None, other: code | None, other_name, amount, by: code|name, clause}."""
    from app.prose_state import strip_negated_clauses

    raw = _norm(line)
    if not raw:
        return []
    text = strip_negated_clauses(raw)
    line_amounts = amounts_in(text, cset)
    line_sum = line_amounts[0] if len(line_amounts) == 1 else None
    out: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for start, clause in _clauses(text):
        if _QUESTION_RE.search(clause):
            continue
        for m in _VERB_RE.finditer(clause):
            act = next(k for k, v in m.groupdict().items() if v)
            before = clause[:m.start()]
            after = clause[m.end():]
            if _ASKED_RE.search(before):
                continue  # asked for or wondered about, not done
            if _NOUN_USE_RE.search(before) or _TO_VERB_RE.match(after):
                continue  # "in your hand", "the offer"; "offer to sell" (the inner verb is the act)
            if act in ("give", "sell", "pay") and _ME_RE.search(after[:14]):
                continue  # "give me", "sell me": the other side's act
            clause_amounts = amounts_in(clause, cset)
            # The line's one sum stands in only when the clause names no number of its own
            # ("hand them to Bisi"; not "pay 50 of it today" after "I owe 200 caps").
            amount = clause_amounts[0] if clause_amounts else (line_sum if not re.search(r"\d", clause) else None)
            held = held_item_in(clause, inventory_rows)
            other = other_in(clause, people_here, earlier=text[:start + m.start()], addressed=addressed)
            item: dict[str, Any] | None = None
            qty = 1
            by = "name"
            if act == "give":
                wanted = thing_for(after, cset) if clause_amounts else None
                if wanted:
                    # "offer her five caps for the board": a sum for a thing is a purchase of it.
                    act, item = "buy", {"name": wanted, "code": None}
                elif held:
                    item, by = held, held["by"]
                    if amount:
                        act = "sell"
                elif amount:
                    act = "pay"
                else:
                    # "I give Rosa the rope" with no rope on record: the clerk refuses it (clerk_not_held).
                    noun = noun_after(after, cset, people_here)
                    if not noun:
                        continue
                    item, qty = {"name": noun[0], "code": None}, noun[1]
            elif act == "sell":
                if not held:
                    continue
                item, by = held, held["by"]
            elif act == "buy":
                noun = noun_after(after, cset, people_here)
                wanted = thing_for(after, cset)
                if noun:
                    item, qty = {"name": noun[0], "code": None}, noun[1]
                elif wanted:
                    item = {"name": wanted, "code": None}
                elif held:
                    item, by = held, held["by"]
                else:
                    continue
            elif act == "pay":
                if not amount:
                    continue
            elif act == "take":
                noun = noun_after(after, cset, people_here)
                if noun:
                    item, qty = {"name": noun[0], "code": None}, noun[1]
                elif held and held["by"] == "code":
                    item, by = held, "code"
                else:
                    continue  # "take the six caps", "take it": coin found is the scene reader's (stage 3)
                if clause_amounts and re.search(r"\bfor\s+(?:" + _DETERMINER + r"\s+)?(?:\$|\w+\s+" + currency.coin_pattern(cset) + ")", after, re.I):
                    act = "buy"  # "take it for 4 gold": a purchase at that price
                else:
                    amount = None
            elif act in ("use", "drop"):
                if not held:
                    continue
                item, by = held, held["by"]
                amount = None
                other = None
            if other is not None and other.get("kind") == "place" and act != "take":
                other = None
            if other is None and act in ("give", "sell", "buy", "pay"):
                # Coin or goods with nobody named in the clause go to the one the line is to
                # ("I ask @J to sell me a pipe ...; I offer ten caps").
                other = other_in("them", people_here, earlier=text[:start + m.start()], addressed=addressed)
                if other is not None and other.get("kind") == "place":
                    other = None
            if other is not None and other.get("by") == "code":
                by = "code"
            form = _form(act, item, qty, other, amount, by, clause)
            key = (form["act"], (form["item"] or {}).get("name"), form["other"], form["amount"])
            if key in seen:
                continue
            seen.add(key)
            out.append(form)
            if len(out) >= MAX_CANDIDATES:
                return out
    return out


# ---------------------------------------------------------------------------
# The ask: one yes/no per candidate
# ---------------------------------------------------------------------------


def act_phrase(form: dict[str, Any], cset: dict[str, Any]) -> str:
    """The plain words of the ask: "hand the circuit board to Rosa", "pay Bisi 20 caps", "take the valve"."""
    item = (form.get("item") or {}).get("name") or ""
    other = form.get("other_name") or ""
    act = form.get("act")
    amount = form.get("amount")
    coins = currency.format_amount(int(amount), cset) if amount else ""
    if act == "give":
        return f"hand the {item} to {other}" if other else f"hand over the {item}"
    if act == "sell":
        return f"sell the {item} to {other}" if other else f"sell the {item}"
    if act == "buy":
        return f"buy a {item} from {other}" if other else f"buy a {item}"
    if act == "pay":
        return f"pay {other} {coins}" if other else f"pay {coins}"
    if act == "take":
        return f"take the {item}"
    if act == "use":
        return f"use the {item}"
    return f"drop the {item}"


def ask_commits(line: str, phrase: str) -> str:
    return f"Read this.\n\n{line}\n\nDoes the player {phrase} in this line? Answer yes or no."


def requests_from_line(line: str, *, inventory_rows: list[dict[str, Any]], people_here: list[dict[str, Any]],
                       purse_units: int, cset: dict[str, Any], ask: Ask | None, report: dict[str, Any],
                       addressed: str | None = None) -> list[dict[str, Any]]:
    """The clerk's forms for the player's line: candidates by keyword, one yes/no each, normalised with
    clerk.make_request (source "line", the line as evidence). ``report`` gets "candidates", "asks",
    "dropped", "capped" and "labels" (one {phrase, other_name, by} per form returned, in order)."""
    from app.interpreter import _ask, plain, yes_no

    report.setdefault("asks", [])
    report.setdefault("dropped", [])
    report["labels"] = []
    found = candidates(line, inventory_rows=inventory_rows, people_here=people_here, cset=cset, addressed=addressed)
    report["candidates"] = [{k: v for k, v in f.items() if k != "clause"} for f in found]
    report["purse_units"] = int(purse_units or 0)
    out: list[dict[str, Any]] = []
    asked = 0
    for form in found:
        phrase = act_phrase(form, cset)
        answer: bool | None = None
        why = ""
        if ask is None:
            why = "no model"
        elif asked >= MAX_ASKS:
            why = "ask cap"
            report["capped"] = int(report.get("capped") or 0) + 1
        else:
            asked += 1
            reply = _ask(ask, report, f"clerk_{form['act']}", ask_commits(plain(line), phrase))
            answer = yes_no(reply)
            if answer is None:
                why = "no answer"
        if answer is False:
            report["dropped"].append({"act": form["act"], "phrase": phrase, "why": "the model says no"})
            continue
        if answer is None and form.get("by") != "code":
            report["dropped"].append({"act": form["act"], "phrase": phrase, "why": f"{why}; built from a name, not a code"})
            continue
        try:
            request = clerk.make_request(
                act=form["act"], item=form.get("item"), other=form.get("other"), amount=form.get("amount"),
                source="line", evidence=line,
            )
        except ValueError as exc:
            report["dropped"].append({"act": form["act"], "phrase": phrase, "why": f"bad form: {exc}"})
            continue
        out.append(request)
        report["labels"].append({"phrase": phrase, "other_name": form.get("other_name") or "", "by": form.get("by")})
    return out
