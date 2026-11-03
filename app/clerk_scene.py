"""The Clerk, stage 3b: the scene reader, proposals only (docs/Clerk.md "After the draft").

After the draft the engine reads the narration for what the scene introduced, and files records,
never moves: a price quoted becomes an open trade offer (app/trade.py), a thing a person here
holds out becomes that person's holding and a gift offer, a thing lying in the place after the
player searched or looked becomes the place's holding. Nothing reaches the purse or the inventory
here: a find becomes a ``take`` only when the player's next line takes it (stage 2 then sees the
holdings row and clerk.check passes).

Engine first: candidates by keyword over the narration's sentences and the engine's own records
(the people here, the rows the player holds, the world's coin words through app.currency, the
player's own offer from the line). One yes/no per candidate in the interpreter's plain shape, at
most MAX_ASKS; "no" drops; no answer drops (the scene has no codes to lean on). The player's own
offer (confirmed before the draft by stage 2) is filed without an ask; the other side's answer
with a sum becomes a counter (trade.counter_offer) after one ask.

``proposals_from_scene`` is pure (no database); ``file_proposals`` writes the records. Tests set
ASK_OVERRIDE[0]; the game leaves it None.

Run the tests:  .venv/bin/python -m unittest tests.test_clerk_scene
"""
from __future__ import annotations

import re
import sqlite3
from typing import Any, Callable

from app import clerk, currency, trade, turn_ledger
from app import clerk_read

Ask = Callable[[str, str, int], str]

ASK_OVERRIDE: list[Ask | None] = [None]
MAX_ASKS = 6
MAX_CANDIDATES = 8
GIFT_NOTE = "gift"

_PRICE_CUE_RE = re.compile(
    r"\b(?:for|costs?|worth|price|give\s+you|pay\s+you|take|sell|buy|asking|charge|yours\s+for|make\s+it|call\s+it|"
    r"I['’]ll\s+go|say|each|apiece|a\s+piece|the\s+lot|all\s+in|flat)\b",
    re.I,
)
_COSTS_RE = re.compile(
    r"(?:a|an|the|this|that|these|those|my|his|her|their)\s+(?P<noun>[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,2})\s+"
    r"(?:costs?|is\s+worth|will\s+cost|goes\s+for|is\s+yours\s+for|runs?|will\s+run\s+you|sells?\s+for|for)\b",
    re.I,
)
_HANDED_RE = re.compile(
    r"(?<![A-Za-z])(?P<verb>hands?|handed|handing|holds?\s+out|held\s+out|holding\s+out|offers?|offered|offering|"
    r"pass(?:es|ed|ing)?|giv(?:es|ing)|gave|toss(?:es|ed|ing)?|slid(?:es|ing)?|press(?:es|ed|ing)?|push(?:es|ed|ing)?|"
    r"sets?|places?|drops?|lays?|produc(?:es|ed|ing)|pulls?\s+out|draws?\s+out|fish(?:es|ed)\s+out|dig(?:s)?\s+out)\s+"
    r"(?:you\s+|(?:it|them|one)\s+(?:to|toward|towards|at|over\s+to|across\s+to)\s+you\s+|out\s+|over\s+|across\s+)?"
    r"(?P<obj>(?:a|an|the|some|two|three|four|five|six|\d+|one|another|his|her|their)\s+[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3})",
    re.I,
)
_HERE_TAKE_RE = re.compile(r"\b(?:here|take\s+(?:it|this|these))[,.]?\s+(?:take\s+)?(?P<obj>(?:a|an|the|this|these|some)\s+[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3})", re.I)
# A thing shown in someone else's hands, not given: "<he/she/they/the man/Name> holds up / lifts / shows you
# <a X>" (stage1 T10, the Keeper's pre-war receiver granted to the player). Grammar by class (a third-person
# subject, a showing verb, an object), not the one sentence; a hand-over verb aimed at you (_GIVEN_TO_YOU_RE)
# in the same sentence makes it a gift and _HANDED_RE's business instead.
_SHOWN_IN_HAND_RE = re.compile(
    r"(?<![\w'’])(?P<subj>[Hh]e|[Ss]he|[Tt]hey|[Tt]he\s+[a-z][\w'’-]*|[A-Z][\w'’-]+(?:\s+[A-Z][\w'’-]+)?)\s+"
    r"(?P<verb>holds?\s+(?:up|out|aloft)|held\s+(?:up|out|aloft)|holding\s+(?:up|out|aloft)|lifts?|lifted|raises?|raised|"
    r"shows?\s+you|showed\s+you|showing\s+you|brandish(?:es|ed|ing)?|displays?|displayed|turns?\s+over|turned\s+over|"
    r"cradles?|cradled|clutch(?:es|ed|ing)?|grips?|gripped|gripping)\s+"
    r"(?P<obj>(?:a|an|the|this|that|some|two|three|four|five|six|\d+|one|another|his|her|their)\s+"
    r"[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3})",
)
_GIVEN_TO_YOU_RE = re.compile(
    r"\b(?:hands?|handed|handing|gives?|gave|giving|pass(?:es|ed|ing)?|toss(?:es|ed|ing)?|slid(?:es|ing)?|press(?:es|ed|ing)?|"
    r"offers?|offered|offering|drops?|dropped)\b[^.;!?]{0,40}\byou(?:r)?\b|\b(?:to|toward|towards|into)\s+you(?:r\s+hands?|r\s+palm)?\b",
    re.I,
)
_TO_YOU_RE = re.compile(r"\b(?:you|your|yours)\b", re.I)
_PERSON_SUBJECT_RE = re.compile(r"^\W*(?:he|she|they|the\s+\w+|[A-Z][\w'’-]+)", re.I)
_FIND_AFTER_RE = re.compile(
    r"\byou\s+(?:find|spot|notice|see|uncover|dig\s+out|pry\s+(?:loose|free|out)|catch\s+sight\s+of|come\s+across|turn\s+up|"
    r"make\s+out|discover|pull\s+out|fish\s+out|tug\s+free|work\s+free|pull\s+free|pluck|lift|pick\s+up|take|grab|snatch|"
    r"scoop\s+up|gather|collect|pocket|retrieve|recover|reach\s+for|close\s+your\s+hand\s+on|pull|tug|work|pry|wrench|"
    r"lever|dig|drag|ease|yank|haul)\s+"
    r"(?P<obj>(?:a|an|the|some|two|three|four|five|six|\d+|one|another)\s+[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3}?)"
    r"(?=\s+(?:free|loose|clear|out|up|from|out\s+of|off|into|in|and|,|\.|;|$))",
    re.I,
)
_FREED_CUE_RE = re.compile(r"\b(?:free|loose|clear)\b", re.I)
_FIND_BEFORE_RE = re.compile(
    r"(?:a|an|the|some|two|three|four|five|six|\d+|one|another)\s+(?P<obj>[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,2}?)\s+"
    r"(?:lying|lies|lie|sits|sit|rests|rest|half-buried|buried|scattered|wedged|tucked|stuffed|hidden|forgotten|abandoned|"
    r"left|waits|waiting|glints|glinting|gleams|gleaming|catches\s+your\s+eye|catches\s+the\s+light)\b",
    re.I,
)
_FIND_PLACE_RE = re.compile(
    r"\b(?:on\s+the\s+(?:floor|ground|counter|table|shelf|bench|tile|tiles|step|steps|stone|stones|boards?|deck|planks?)|"
    r"in\s+the\s+(?:rubble|dirt|muck|mud|dust|debris|wreckage|ash|ashes|drawer|crate|box|chest|corner|gutter|weeds|grass|"
    r"snow|sand|silt|slurry)|at\s+your\s+feet|from\s+the\s+(?:ground|floor|rubble|muck|mud|dirt|wreck|wreckage|pile|heap|"
    r"tile|tiles)|under\s+the|beneath\s+the|among\s+the|amid\s+the|half-buried)\b",
    re.I,
)
_COIN_WORD_RE = re.compile(r"\b(?:coins?|coinage|change|money|cash|currency|purse|tender)\b", re.I)
_SEARCHED_RE = re.compile(
    r"\b(?:look\w*|search\w*|dig\w*|rummag\w*|scan\w*|check\w*|examin\w*|sift\w*|comb\w*|forag\w*|scaveng\w*|tak\w*|took|"
    r"pick\w*|grab\w*|find|finds|pull\w*|tug\w*|pry\w*|gather\w*|collect\w*|loot\w*|scoop\w*|reach\w*|feel\w*|prob\w*|"
    r"root\w*|hunt\w*|scour\w*|inspect\w*|peer\w*|pok\w*|lift\w*|turn\w*\s+over|open\w*|sweep\w*|salvag\w*|retriev\w*|"
    r"snatch\w*|pocket\w*|recover\w*)\b",
    re.I,
)
# Scenery the find patterns may land on: never a thing to carry.
_SCENERY = {
    "floor", "ground", "wall", "walls", "door", "doors", "doorway", "light", "shadow", "shadows", "air", "smell", "sound",
    "step", "steps", "road", "street", "sky", "snow", "rain", "water", "mud", "muck", "dirt", "dust", "rubble", "debris",
    "corner", "room", "hall", "tunnel", "shaft", "well", "wind", "cold", "heat", "silence", "noise", "crowd", "distance",
    "edge", "edges", "surface", "stone", "stones", "glow", "mist", "fog", "smoke", "crack", "cracks", "tile", "tiles",
    "counter", "table", "shelf", "bench", "chair", "bed", "stall", "booth", "fire", "flame", "flames", "glass", "window",
    "ceiling", "roof", "beam", "beams", "pile", "heap", "stack", "line", "row", "way", "path", "track", "trail", "moment",
    "weight", "shape", "shapes", "figure", "figures", "man", "woman", "boy", "girl", "child", "stranger", "voice", "voices",
    "eyes", "eye", "face", "hand", "hands", "feet", "foot", "head", "back", "breath", "grip", "pack", "pocket", "pockets",
    "belt", "sleeve", "coat", "boots", "ribs", "heart", "frame", "street", "avenue", "gate", "town", "city", "block",
}


def _norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _plain(text: str) -> str:
    from app.interpreter import plain

    return plain(text)


def _sentences(text: str) -> list[tuple[int, int, str]]:
    from app.interpreter import units

    return [u for u in units(str(text or "")) if u[2].strip()]


def _same_paragraph(body: str, a: tuple[int, int, str], b: tuple[int, int, str]) -> bool:
    lo, hi = (a[1], b[0]) if a[0] <= b[0] else (b[1], a[0])
    return "\n\n" not in body[lo:hi]


def _person_in(sentence: str, people: list[dict[str, Any]]) -> dict[str, Any] | None:
    found = clerk_read._named_person(sentence.lower(), people)
    if not found:
        for m in re.finditer(r"\[\[([A-Z]{1,3})\]\]", sentence):
            for p in people:
                if str(p.get("code") or "").upper() == m.group(1).upper():
                    found = {"code": m.group(1).upper(), "name": str(p.get("name") or ""), "kind": "npc"}
                    break
            if found:
                break
    if not found:
        return None
    for p in people:
        if str(p.get("code") or "").upper() == found["code"]:
            return {"code": found["code"], "name": str(p.get("name") or ""), "id": int(p.get("id") or 0)}
    return {"code": found["code"], "name": found["name"], "id": 0}


def _speaker(every: list[tuple[int, int, str]], i: int, body: str, people: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Who the sentence is by or about: named in it, else in the two sentences before it in the same paragraph,
    else the one person here."""
    here = _person_in(every[i][2], people)
    if here:
        return here
    for j in (i - 1, i - 2):
        if j < 0 or not _same_paragraph(body, every[j], every[i]):
            break
        before = _person_in(every[j][2], people)
        if before:
            return before
    live = [p for p in people if p.get("code")]
    if len(live) == 1:
        p = live[0]
        return {"code": str(p.get("code") or "").upper(), "name": str(p.get("name") or ""), "id": int(p.get("id") or 0)}
    return None


def _is_thing(noun: str, cset: dict[str, Any], people: list[dict[str, Any]]) -> bool:
    words = noun.split()
    if not words or words[-1] in _SCENERY or not clerk_read._is_thing(noun, cset):
        return False
    names = {w.lower() for p in people for w in clerk_read._name_words(str(p.get("name") or ""))}
    return not any(w in names for w in words)


def _held(noun: str, inventory_rows: list[dict[str, Any]]) -> bool:
    return clerk_read.held_item_in(f"the {noun}", inventory_rows) is not None


def _passage(every: list[tuple[int, int, str]], i: int, body: str) -> str:
    parts = [every[i][2]]
    if i > 0 and _same_paragraph(body, every[i - 1], every[i]):
        parts.insert(0, every[i - 1][2])
    return _plain(" ".join(_norm(p) for p in parts))


def coin_holding(units: int, cset: dict[str, Any]) -> tuple[str, int]:
    """A sum found as a holding row: (the coin's name, how many) when it is a whole count of one denomination
    ("bottle caps", 6), else (the amount as words, 1)."""
    parts = currency.breakdown(cset, int(units))
    if len(parts) == 1:
        label = currency.format_amount(int(units), cset, "largest")
        name = re.sub(r"^[\d,]+\s+", "", label).strip()
        if name:
            return name, int(parts[0]["count"])
    return currency.format_amount(int(units), cset), 1


# ---------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------


def _offer_candidates(every, body, people, inventory_rows, cset) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, (_s, _e, sent) in enumerate(every):
        sums = clerk_read.amounts_in(sent, cset)
        if not sums or not _PRICE_CUE_RE.search(sent):
            continue
        who = _speaker(every, i, body, people)
        if not who:
            continue
        price = sums[0]
        held = clerk_read.held_item_in(sent, inventory_rows)
        if held:
            out.append({"kind": "offer", "by": "price", "offer_kind": "sell", "item": held["name"], "qty": 1,
                        "unit_price": price, "owner": {"kind": "npc", **who}, "evidence": _norm(sent), "index": i})
            continue
        noun = clerk_read.thing_for(sent, cset)
        if not noun:
            m = _COSTS_RE.search(sent)
            noun = _norm(m.group("noun")).lower() if m else None
        if not noun or not _is_thing(noun, cset, people):
            continue
        out.append({"kind": "offer", "by": "price", "offer_kind": "buy", "item": noun, "qty": 1, "unit_price": price,
                    "owner": {"kind": "npc", **who}, "evidence": _norm(sent), "index": i})
    return out


def _handed_candidates(every, body, people, inventory_rows, cset) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, (_s, _e, sent) in enumerate(every):
        if not _TO_YOU_RE.search(sent) and not _HERE_TAKE_RE.search(sent):
            continue
        for m in [*_HANDED_RE.finditer(sent), *_HERE_TAKE_RE.finditer(sent)]:
            before = sent[:m.start()]
            # The player's own act ("You hand her ...") is no gift to the player.
            if re.search(r"\byou\b[^.;]*$", before, re.I) and not re.search(r"\b(?:he|she|they)\b[^.;]*$", before, re.I) \
                    and m.re is _HANDED_RE:
                continue
            obj = m.group("obj")
            noun = clerk_read.noun_after(obj, cset, people)
            if not noun or not _is_thing(noun[0], cset, people) or _held(noun[0], inventory_rows):
                continue
            tail = sent[m.end():m.end() + 60]
            if m.re is _HANDED_RE and not (_TO_YOU_RE.search(tail) or re.search(r"\byou\b", sent[max(0, m.start() - 20):m.end()], re.I)
                                           or re.search(r"\b(?:out|over|across)\b", m.group(0), re.I)):
                continue
            who = _speaker(every, i, body, people)
            if not who:
                continue
            out.append({"kind": "holding", "by": "handed", "item": noun[0], "qty": noun[1], "owner": {"kind": "npc", **who},
                        "evidence": _norm(sent), "index": i})
            break
    return out


def _find_candidates(every, body, people, inventory_rows, cset, place, player_line) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    line = _norm(player_line)
    if line and not _SEARCHED_RE.search(line):
        return out
    owner = {"kind": "place", "id": int((place or {}).get("id") or 0), "code": str((place or {}).get("code") or ""),
             "name": str((place or {}).get("name") or "")}
    seen: set[str] = set()

    def add(noun: str, qty: int, sent: str, i: int, coin: int = 0) -> None:
        key = noun.lower()
        if key in seen:
            return
        seen.add(key)
        entry = {"kind": "holding", "by": "find", "item": noun, "qty": max(1, qty), "owner": owner, "evidence": _norm(sent), "index": i}
        if coin:
            entry["coin_units"] = coin
        out.append(entry)

    # The things the player's own line took or searched for, when the scene has them.
    if line:
        for form in clerk_read.candidates(line, inventory_rows=inventory_rows, people_here=people, cset=cset):
            if form.get("act") != "take" or not form.get("item"):
                continue
            name = str(form["item"].get("name") or "")
            if not name or _held(name, inventory_rows):
                continue
            for i, (_s, _e, sent) in enumerate(every):
                if clerk_read._mentions(sent.lower(), name.lower()) and (_FIND_PLACE_RE.search(sent) or _FIND_AFTER_RE.search(sent)
                                                                         or _FIND_BEFORE_RE.search(sent) or re.search(r"\byou\b", sent, re.I)):
                    add(name, int(form["item"].get("qty") or 1), sent, i)
                    break
        for units_found in clerk_read.amounts_in(line, cset):
            coin_re = re.compile(r"\b(?:" + currency.coin_pattern(cset) + r")", re.I)
            for i, (_s, _e, sent) in enumerate(every):
                if (coin_re.search(sent) or _COIN_WORD_RE.search(sent) or re.search(r"\b\w+-cap\b", sent, re.I)) \
                        and (_FIND_PLACE_RE.search(sent) or _FIND_AFTER_RE.search(sent) or _FIND_BEFORE_RE.search(sent)):
                    name, qty = coin_holding(units_found, cset)
                    add(name, qty, sent, i, coin=units_found)
                    break
    # What the scene itself shows lying here.
    for i, (_s, _e, sent) in enumerate(every):
        for m in [*_FIND_AFTER_RE.finditer(sent), *_FIND_BEFORE_RE.finditer(sent)]:
            if m.re is _FIND_AFTER_RE and not (_FIND_PLACE_RE.search(sent) or _FIND_BEFORE_RE.search(sent)
                                               or _FREED_CUE_RE.search(sent[m.end():m.end() + 24])
                                               or re.search(r"\byou\s+(?:find|spot|notice|uncover|discover|come\s+across|turn\s+up)\b", sent, re.I)):
                continue
            noun = clerk_read.noun_after(m.group("obj"), cset, people) if m.re is _FIND_AFTER_RE else \
                clerk_read.noun_after(f"the {m.group('obj')}", cset, people)
            if not noun or not _is_thing(noun[0], cset, people) or _held(noun[0], inventory_rows):
                continue
            add(noun[0], noun[1], sent, i)
    return out


# ---------------------------------------------------------------------------
# The asks
# ---------------------------------------------------------------------------


def ask_text(candidate: dict[str, Any], passage: str, cset: dict[str, Any]) -> str:
    who = str((candidate.get("owner") or {}).get("name") or "").strip() or "the person"
    item = candidate.get("item") or ""
    if candidate["kind"] == "offer":
        coins = currency.format_amount(int(candidate.get("unit_price") or 0) * int(candidate.get("qty") or 1), cset)
        if candidate.get("by") == "counter":
            question = f"Does {who} ask {coins} for the {item}"
        elif candidate.get("offer_kind") == "sell":
            question = f"Does {who} offer {coins} for the {item}"
        else:
            question = f"Does {who} offer the {item} for {coins}"
    elif candidate.get("by") == "handed":
        question = f"Does {who} hold out the {item}"
    elif candidate.get("coin_units"):
        question = f"Are there {currency.format_amount(int(candidate['coin_units']), cset)} here to take"
    else:
        question = f"Is there a {item} here to take"
    return f"Read this.\n\n{passage}\n\n{question} in this text? Answer yes or no."


def held_by_other(narration: str, item_name: str, people_here: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Does the scene show this thing in someone else's hands, not given to the player? The first sentence where
    a third-person subject holds up / lifts / shows you the thing with no hand-over aimed at you:
    {"sentence", "verb", "holder": the person here it resolves to (code, name, id) or None}. Pure."""
    from app.world import _bare_item_name, _item_name_tokens, _sentence_mentions_item

    want = _bare_item_name(item_name)
    if not want:
        return None
    body = str(narration or "")
    every = _sentences(body)
    people = [p for p in people_here or [] if isinstance(p, dict) and p.get("code")]
    tokens = _item_name_tokens(want)
    for i, (_s, _e, sent) in enumerate(every):
        for m in _SHOWN_IN_HAND_RE.finditer(sent):
            obj = _norm(m.group("obj")).lower()
            obj_bare = _bare_item_name(obj)
            if not (_sentence_mentions_item(obj_bare, want, tokens)
                    or _sentence_mentions_item(want, obj_bare, _item_name_tokens(obj_bare))):
                continue
            if _GIVEN_TO_YOU_RE.search(sent):
                break
            subj = _norm(m.group("subj")).lower()
            if subj in ("you", "your"):
                break
            holder = _speaker(every, i, body, people)
            return {"sentence": _norm(sent), "verb": _norm(m.group("verb")).lower(), "subject": subj, "holder": holder}
    return None


def proposals_from_scene(
    narration: str,
    *,
    player_name: str,
    inventory_rows: list[dict[str, Any]],
    people_here: list[dict[str, Any]],
    place: dict[str, Any] | None,
    cset: dict[str, Any],
    ask: Ask | None,
    report: dict[str, Any],
    player_line: str = "",
    player_offers: list[dict[str, Any]] | None = None,
    skip_sentences: list[str] | None = None,
) -> list[dict[str, Any]]:
    """The records the scene proposes, nothing applied: offers (a price quoted; the player's own offer with the
    other side's counter) and holdings (a thing held out by a person here; a thing lying here after the player
    searched or looked). ``report`` gets "candidates", "asks", "dropped", "capped". ``skip_sentences`` are the
    beats the must-show contradicted (clerk_line.contradicted_sentences): no candidate is read from them."""
    from app.interpreter import _ask, yes_no

    report.setdefault("asks", [])
    report.setdefault("dropped", [])
    body = str(narration or "")
    every = _sentences(body)
    people = [p for p in people_here or [] if isinstance(p, dict) and p.get("code")]
    rows = [r for r in inventory_rows or [] if isinstance(r, dict)]
    out: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    skip = {_norm(s) for s in skip_sentences or [] if _norm(s)}

    # The player's own offer from the line (stage 2 confirmed it): filed as it stands; the answer may counter.
    for offer in player_offers or []:
        if not isinstance(offer, dict) or offer.get("act") not in ("buy", "sell"):
            continue
        item = str(((offer.get("item") or {}).get("name") if isinstance(offer.get("item"), dict) else offer.get("item")) or "")
        try:
            amount = int(offer.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0
        code = str(offer.get("other") or "").upper()
        who = next((p for p in people if str(p.get("code") or "").upper() == code), None)
        if not item or amount <= 0 or who is None:
            continue
        owner = {"kind": "npc", "code": code, "name": str(who.get("name") or ""), "id": int(who.get("id") or 0)}
        proposal = {"kind": "offer", "by": "player_offer", "offer_kind": offer["act"], "item": item, "qty": 1,
                    "unit_price": amount, "owner": owner, "counter": None, "evidence": _norm(player_line)[:300]}
        out.append(proposal)
        # A sum the other side names in answer is a counter candidate (one ask).
        for i, (_s, _e, sent) in enumerate(every):
            sums = [s for s in clerk_read.amounts_in(sent, cset) if s > 0 and s != amount]
            if not sums:
                continue
            speaker = _speaker(every, i, body, people)
            if not speaker or speaker["code"] != code:
                continue
            candidates.append({"kind": "offer", "by": "counter", "offer_kind": offer["act"], "item": item, "qty": 1,
                               "unit_price": sums[0], "owner": owner, "evidence": _norm(sent), "index": i, "counter_of": proposal})
            break

    if every:
        candidates.extend(_offer_candidates(every, body, people, rows, cset))
        candidates.extend(_handed_candidates(every, body, people, rows, cset))
        candidates.extend(_find_candidates(every, body, people, rows, cset, place, player_line))
    # A beat the must-show contradicted (the clerk refused it, or it says otherwise than the settled form) is
    # no evidence for a record (stage1 F-D).
    if skip:
        kept: list[dict[str, Any]] = []
        for cand in candidates:
            if _norm(cand.get("evidence")) in skip:
                label = {k: v for k, v in cand.items() if k not in ("counter_of", "index")}
                report.setdefault("skipped", []).append({**label, "why": "the must-show contradicted this beat"})
                turn_ledger.note("clerk", "clerk_scene_skipped_contradicted", kind=cand.get("kind"), by=cand.get("by"),
                                 item=cand.get("item"), sentence=str(cand.get("evidence") or "")[:300])
                continue
            kept.append(cand)
        candidates = kept
    # A price the scene quotes for the item and person of the player's own offer is that offer's answer.
    filed_pairs = {(p["owner"]["code"], p["item"].lower()) for p in out if p["kind"] == "offer"}
    deduped: list[dict[str, Any]] = []
    for cand in candidates:
        if cand["kind"] == "offer" and cand.get("by") == "price" and (cand["owner"]["code"], cand["item"].lower()) in filed_pairs:
            base = next((p for p in out if p["kind"] == "offer" and p["owner"]["code"] == cand["owner"]["code"]
                         and p["item"].lower() == cand["item"].lower()), None)
            if base is not None and cand["unit_price"] != base["unit_price"] and not any(
                    c.get("by") == "counter" and c.get("counter_of") is base for c in deduped):
                cand = {**cand, "by": "counter", "counter_of": base}
            else:
                continue
        deduped.append(cand)
    candidates = deduped[:MAX_CANDIDATES]
    report["candidates"] = [{k: v for k, v in c.items() if k not in ("counter_of", "index")} for c in candidates]

    asked = 0
    for cand in candidates:
        passage = _passage(every, int(cand.get("index") or 0), body) if every else ""
        label = {k: v for k, v in cand.items() if k not in ("counter_of", "index")}
        if ask is None:
            report["dropped"].append({**label, "why": "no model"})
            continue
        if asked >= MAX_ASKS:
            report["capped"] = int(report.get("capped") or 0) + 1
            report["dropped"].append({**label, "why": "ask cap"})
            continue
        asked += 1
        reply = _ask(ask, report, f"clerk_scene_{cand.get('by')}", ask_text(cand, passage, cset))
        answer = yes_no(reply)
        if answer is not True:
            report["dropped"].append({**label, "why": "the model says no" if answer is False else "no answer"})
            continue
        if cand.get("by") == "counter":
            base = cand.get("counter_of")
            if isinstance(base, dict):
                base["counter"] = int(cand["unit_price"])
                base["counter_evidence"] = cand["evidence"]
            continue
        out.append(label)
    return out


# ---------------------------------------------------------------------------
# Filing: records only
# ---------------------------------------------------------------------------


def file_proposals(conn: sqlite3.Connection, proposals: list[dict[str, Any]], *, turn: int, cset: dict[str, Any],
                   here_id: int = 0) -> list[dict[str, Any]]:
    """Write the proposals as records: holdings rows (clerk.hold) and open offers (trade.open_offer, a counter
    through trade.counter_offer). Nothing touches the purse or the inventory. Returns what was filed."""
    filed: list[dict[str, Any]] = []
    clerk.ensure_schema(conn)
    trade.ensure_schema(conn)
    for p in proposals:
        owner = p.get("owner") or {}
        kind = str(owner.get("kind") or "place")
        owner_id = int(owner.get("id") or (here_id if kind == "place" else 0))
        name = str(p.get("item") or "").strip()
        if not name:
            continue
        if p.get("kind") == "holding":
            if not owner_id:
                continue
            if clerk.holding_row(conn, kind, owner_id, name) is not None:
                filed.append({"what": "holding", "owner": f"{kind}:{owner_id}", "item": name, "already": True})
                continue
            row = clerk.hold(conn, kind, owner_id, name, int(p.get("qty") or 1), turn)
            filed.append({"what": "holding", "owner": f"{kind}:{owner_id}", "item": name, "qty": int(p.get("qty") or 1),
                          "id": int((row or {}).get("id") or 0), "by": p.get("by")})
            if p.get("by") == "handed" and kind == "npc":
                # A gift held out: an offer at no price, so the clerk's buy at 0 or a take from the holder passes.
                if clerk._offer_for(conn, "buy", name, owner_id) is None:
                    offer = trade.open_offer(conn, trade.make_offer(
                        kind="buy", item_name=name, quantity=int(p.get("qty") or 1), unit_price=0, cset=cset,
                        seller_npc_id=owner_id, location_id=here_id, turn=turn, note=GIFT_NOTE,
                    ))
                    filed.append({"what": "offer", "kind": "buy", "item": name, "price": 0, "id": int(offer["id"]), "note": GIFT_NOTE})
            continue
        if p.get("kind") != "offer":
            continue
        offer_kind = str(p.get("offer_kind") or "buy")
        qty = max(1, int(p.get("qty") or 1))
        unit_price = max(0, int(p.get("unit_price") or 0))
        existing = clerk._offer_for(conn, offer_kind, name, owner_id if kind == "npc" else 0)
        if existing is not None and int(existing.get("total_price") or 0) == unit_price * qty:
            entry = {"what": "offer", "kind": offer_kind, "item": name, "price": unit_price * qty, "id": int(existing["id"]), "already": True}
        else:
            offer = trade.open_offer(conn, trade.make_offer(
                kind=offer_kind, item_name=name, quantity=qty, unit_price=unit_price, cset=cset,
                seller_npc_id=owner_id if kind == "npc" else 0, location_id=here_id, turn=turn,
                note=str(p.get("by") or ""),
            ))
            existing = offer
            entry = {"what": "offer", "kind": offer_kind, "item": name, "price": unit_price * qty, "id": int(offer["id"]), "by": p.get("by")}
        counter = p.get("counter")
        if counter and int(counter) > 0 and existing.get("status") in trade.OPEN_STATES:
            countered = trade.counter_offer(conn, int(existing["id"]), price=int(counter), turn=turn, bid=unit_price * qty)
            if countered is not None:
                entry["counter"] = int(counter)
        filed.append(entry)
    return filed
