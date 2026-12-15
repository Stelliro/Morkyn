"""The Clerk, stage 3a: the must-show line after the draft (docs/Clerk.md "After the draft").

The attack line's pattern (app/attack_line.py, CLAUDE.md 2026-10-24: the engine writes the outcome
line, the narrator writes the scene around it) applied to what the clerk settled before the draft.
For every ``done`` form the clerk applied and every ``refused`` one, the engine has its own plain
line (``line_for``: a seeded pool draw, coins through app.currency, codes in the ``[[X]]`` form the
prose uses). ``read`` says what the draft shows of it, by grammar and the engine's names, no ask:

  shown         a sentence names the item (and the other side, for a move between two parties)
                beside a verb of that act, and nothing near it says otherwise
  contradicted  such a sentence names a different sum, or the other side refuses; for a refused
                form, the draft shows the hand-over the engine refused
  unshown       the draft leaves it out

``show`` is the wiring (called where interpreter.show_attacks runs): in on mode an unshown or
contradicted fact gets the engine's line put in after the matching sentence (attack_line.insert_after;
at the end when nothing matches), never a rewrite and never a sentence dropped; each becomes a
``clerk_beats`` entry beside ``attack_beats``. In shadow mode nothing is inserted and the ledger
notes ``clerk_line_shadow`` with what it would have done.

Run the tests:  .venv/bin/python -m unittest tests.test_clerk_line
"""
from __future__ import annotations

import random
import re
from typing import Any

from app import clerk, currency, turn_ledger
from app.attack_line import insert_after

# The verbs a scene shows each act with (any tense; the draft is written to "you").
_GIVE = (r"hand(?:s|ed|ing)?(?:\s+over)?|giv(?:e|es|en|ing)|gave|pass(?:es|ed|ing)?|offer(?:s|ed|ing)?|"
         r"h(?:o|e)ld(?:s|ing)?\s+out|press(?:es|ed|ing)?|slid(?:e|es|ing)?|toss(?:es|ed|ing)?|"
         r"set(?:s|ting)?|plac(?:e|es|ed|ing)|put(?:s|ting)?|drop(?:s|ped|ping)?|tak(?:e|es|ing)|took|"
         r"accept(?:s|ed|ing)?|pocket(?:s|ed|ing)?|turn(?:s|ed|ing)?\s+over|surrender(?:s|ed|ing)?|"
         r"reliev(?:e|es|ed|ing)\s+you\s+of|chang(?:e|es|ed|ing)\s+hands|exchang(?:e|es|ed|ing)")
_COIN_MOVE = (r"pay(?:s|ing)?|paid|count(?:s|ed|ing)?(?:\s+out)?|sell(?:s|ing)?|sold|buy(?:s|ing)?|bought|"
              r"trad(?:e|es|ed|ing)|purchas(?:e|es|ed|ing)|settl(?:e|es|ed|ing)|cost(?:s)?|owe(?:s|d)?")
_TAKE = (r"tak(?:e|es|ing)|took|pick(?:s|ed|ing)?(?:\s+up)?|snatch(?:es|ed|ing)?|grab(?:s|bed|bing)?|"
         r"pocket(?:s|ed|ing)?|lift(?:s|ed|ing)?|pull(?:s|ed|ing)?|tug(?:s|ged|ging)?|scoop(?:s|ed|ing)?|"
         r"shov(?:e|es|ed|ing)|slip(?:s|ped|ping)?|stow(?:s|ed|ing)?|collect(?:s|ed|ing)?|gather(?:s|ed|ing)?|"
         r"pluck(?:s|ed|ing)?|claim(?:s|ed|ing)?|hoist(?:s|ed|ing)?|work(?:s|ed|ing)?\s+(?:it\s+)?free|"
         r"pr(?:y|ies|ied|ying)|wrench(?:es|ed|ing)?|retriev(?:e|es|ed|ing)")
_USE = (r"draw(?:s|ing|n)?|drew|rais(?:e|es|ed|ing)|level(?:s|led|ed|ling|ing)?|grip(?:s|ped|ping)?|"
        r"wield(?:s|ed|ing)?|aim(?:s|ed|ing)?|swing(?:s|ing)?|swung|read(?:y|ies|ied|ying)|lift(?:s|ed|ing)?|"
        r"pull(?:s|ed|ing)?|tak(?:e|es|ing)|took|h(?:o|e)ld(?:s|ing)?|clutch(?:es|ed|ing)?|brandish(?:es|ed|ing)?|"
        r"in\s+(?:your|one|each)\s+hand|unsheath(?:e|es|ed|ing)|unsling(?:s|ing)?|unslung|cock(?:s|ed|ing)?|"
        r"light(?:s|ed|ing)?|lit|us(?:e|es|ed|ing)|fir(?:e|es|ed|ing)|shoot(?:s|ing)?|shot|stab(?:s|bed|bing)?|"
        r"strik(?:e|es|ing)|struck|thrust(?:s|ing)?|sweep(?:s|ing)?|swept")
_DROP = (r"drop(?:s|ped|ping)?|set(?:s|ting)?\s+(?:it\s+|them\s+)?down|put(?:s|ting)?\s+(?:it\s+|them\s+)?down|"
         r"leav(?:e|es|ing)|left|discard(?:s|ed|ing)?|toss(?:es|ed|ing)?|let(?:s|ting)?\s+(?:it|them)?\s*go|"
         r"abandon(?:s|ed|ing)?|lay(?:s|ing)?\s+(?:it\s+|them\s+)?(?:down|aside)|laid|cast(?:s|ing)?\s+aside")
_CONSUME = (r"eat(?:s|en|ing)?|ate|drink(?:s|ing)?|drank|drunk|consum(?:e|es|ed|ing)|quaff(?:s|ed|ing)?|"
            r"swallow(?:s|ed|ing)?|devour(?:s|ed|ing)?|gulp(?:s|ed|ing)?|munch(?:es|ed|ing)?|chew(?:s|ed|ing)?|"
            r"nibbl(?:e|es|ed|ing)|bit(?:e|es|ing|ten)?|sip(?:s|ped|ping)?|finish(?:es|ed|ing)?|down(?:s|ed|ing)?|"
            r"apply|applies|applied|applying|rub(?:s|bed|bing)?")
_NOUN_BEFORE_RE = re.compile(r"\b(?:your|the|his|her|their|my|our|its|a|an|this|that)\s+$", re.I)
_VERBS_BY_ACT = {
    "give": _GIVE,
    "sell": _GIVE + "|" + _COIN_MOVE,
    "buy": _GIVE + "|" + _COIN_MOVE,
    "pay": _GIVE + "|" + _COIN_MOVE,
    "take": _TAKE,
    "use": _USE,
    "drop": _DROP,
    "consume": _CONSUME,
}
_VERB_RES = {act: re.compile(r"(?<![A-Za-z])(?:" + forms + r")(?![A-Za-z])", re.I) for act, forms in _VERBS_BY_ACT.items()}
# The other side saying no to the move, in the sentence that shows it or the next.
_REFUSES_RE = re.compile(
    r"\b(?:refus\w*|declin\w*|shak(?:es|ing|e)\s+(?:his|her|their|its)\s+head|won['’]t\s+(?:take|accept|have|touch)|"
    r"will\s+not\s+(?:take|accept|have|touch)|not\s+interested|push(?:es|ed|ing)?\s+(?:it|them|the\s+\w+)\s+back|"
    r"hand(?:s|ed|ing)?\s+(?:it|them)\s+back|giv(?:e|es|ing)\s+(?:it|them)\s+back|gave\s+(?:it|them)\s+back|"
    r"wav(?:es|ed|ing|e)\s+(?:it|them|you)\s+(?:off|away)|turn(?:s|ed|ing)?\s+(?:it|them|you)\s+down|no\s+deal|"
    r"keep(?:s)?\s+(?:it|your\s+\w+)|doesn['’]t\s+(?:take|want|accept)|does\s+not\s+(?:take|want|accept)|"
    r"wants?\s+nothing|not\s+for\s+sale|can['’]t\s+(?:take|accept)|cannot\s+(?:take|accept))",
    re.I,
)
# The draft showing the lack the engine refused on ("no rope", "empty hands", "nothing to give"). "empty"
# counts only as empty hands, pockets, purse or pouch (stage 7, F-Q: "The street is empty" showed a refused pay).
_LACK_RE = re.compile(
    r"\b(?:no|without|lack\w*|nothing|empty(?:-|\s+)(?:hand(?:s|ed)?|pockets?|purse|pouch|pack|wallet|bag)|"
    r"(?:hands?|pockets?|purse|pouch|pack|wallet|bag)\s+(?:is|are|was|were)\s+empty|"
    r"don['’]t\s+have|do\s+not\s+have|haven['’]t|have\s+not|not\s+(?:got|have|carrying)|"
    r"isn['’]t|aren['’]t|nowhere|none|short\s+of|can['’]t\s+(?:pay|afford)|cannot\s+(?:pay|afford)|not\s+enough|"
    r"too\s+(?:few|little)|come\s+up\s+short|not\s+here|gone|missing)\b",
    re.I,
)
_EMPTY_HANDS_RE = re.compile(
    r"\b(?:empty(?:-|\s+)(?:hand(?:s|ed)?|pockets?|purse|pouch)|(?:hands?|pockets?|purse|pouch)\s+(?:is|are|was|were)\s+empty|"
    r"nothing\s+to\s+(?:give|hand|sell|offer|pay|take)|have\s+nothing)\b",
    re.I,
)
# A coin named without a sum ("no caps on you", "your purse is empty"): the lack of a pure payment.
_COIN_GENERIC_RE = re.compile(r"\b(?:coins?|coinage|money|cash|purse|pouch|funds|payment|change)\b", re.I)
_PRONOUN_OTHER_RE = re.compile(r"\b(?:he|she|they|him|her|them|his|their)\b", re.I)
_CODE_RE = re.compile(r"\[\[([A-Z]{1,3}|L\d{1,6})\]\]")
# A name that takes no article (stage 8b, F-AA: "the father's pre-war multimeter"): its first word is a
# possessive ("father's", "Sofia's", "my"), or it is one proper name ("Excalibur").
_POSSESSIVE_FIRST_RE = re.compile(r"^(?:[\w-]+(?:['’]s|s['’])|my|your|his|her|their|our|its)$", re.I)


def article_free(name: str) -> bool:
    """Does this item name go without "the" / "a"? A possessive first word, or a single capitalised word."""
    words = str(name or "").strip().split()
    if not words:
        return False
    if _POSSESSIVE_FIRST_RE.match(words[0]):
        return True
    return len(words) == 1 and words[0][:1].isupper()


def the(name: str) -> str:
    """"the knife"; "father's pre-war multimeter" as it stands."""
    text = str(name or "").strip()
    return text if article_free(text) else f"the {text}"


def a(name: str) -> str:
    """"a knife" / "an old radio"; "father's pre-war multimeter" as it stands."""
    text = str(name or "").strip()
    if not text or article_free(text):
        return text
    return f"{'an' if text[:1].lower() in 'aeiou' else 'a'} {text}"


def plural_name(name: str) -> bool:
    """Does the item name take a plural verb? Its head noun (the last word before "of", else the last word) ends in
    an "s" that is not "ss" ("leather boots", "soft-soled boots"; not "compress of herbs", "coil of rope", "cutlass")
    (staged-full7 2026-11-23, items T31 / skills T6: "The leather boots is in your hand")."""
    words = re.sub(r"\s+of\s+.*$", "", str(name or "").strip().lower()).split()
    head = re.sub(r"[^a-z]", "", words[-1]) if words else ""
    return len(head) > 2 and head.endswith("s") and not head.endswith(("ss", "us", "is"))


def _fill(template: str, *, I: str = "", O: str = "", C: str = "") -> str:
    """A pool line with its slots filled; "the {I}" / "a {I}" lose their article for an article-free name, and the
    verb after the name agrees with it ("The leather boots are ...")."""
    text = template
    if article_free(I):
        text = re.sub(r"\b(?:the|a|an)\s+\{I\}", "{I}", text)
    if plural_name(I):
        text = re.sub(r"\{I\}\s+is\b", "{I} are", text)
        text = re.sub(r"\{I\}\s+goes\b", "{I} go", text)
        text = re.sub(r"\{I\}\s+has\b", "{I} have", text)
    out = text.format(I=I, O=O, C=C)
    if O[:2] in ("a ", "an") and "[[" in O:
        from app.narrator_view import sentence_caps

        out = sentence_caps(out)  # "a woman [[J]] has no ..." opens its sentence with a capital
    return out


_POOLS: dict[str, tuple[str, ...]] = {
    "give": (
        "You hand {O} the {I}.",
        "You pass the {I} to {O}.",
        "The {I} goes to {O}.",
        "You give {O} the {I}.",
    ),
    "sell": (
        "You hand {O} the {I}; {C} change hands.",
        "{O} takes the {I} and counts out {C}.",
        "{O} has the {I} now, and {C} are yours.",
        "You sell {O} the {I} for {C}.",
    ),
    "buy": (
        "You pay {O} {C} and take the {I}.",
        "{C} to {O}, and the {I} is yours.",
        "You count out {C}; {O} hands over the {I}.",
        "The {I} is yours for {C}, paid to {O}.",
    ),
    "pay": (
        "You pay {O} {C}.",
        "You count out {C} for {O}.",
        "{C} pass from your hand to {O}.",
        "You hand {O} {C}.",
    ),
    "paid_to_you": (
        "{O} pays you {C}.",
        "{O} counts {C} into your hand.",
        "{C} come to you from {O}.",
    ),
    "take": (
        "You take the {I}.",
        "The {I} goes into your pack.",
        "You pick up the {I}.",
        "The {I} is yours now.",
    ),
    "use": (
        "You take up the {I}.",
        "The {I} is in your hand.",
        "You ready the {I}.",
    ),
    # A use that put worn gear on (clerk.apply's "equipped"): the done line says worn, never "in your hand".
    "wear": (
        "You put on the {I}.",
        "The {I} is on you now.",
        "You are wearing the {I}.",
    ),
    "drop": (
        "You set down the {I}.",
        "The {I} is left where you stand.",
        "You let the {I} go.",
    ),
    "consume": (
        "Nothing is left of the {I}.",
        "The {I} is used up.",
        "You finish the {I}.",
    ),
}
_REFUSALS: dict[str, tuple[str, ...]] = {
    "not_held_give": ("You have no {I} to give.", "There is no {I} on you to hand over.", "You carry no {I}."),
    "not_held_sell": ("You have no {I} to sell.", "There is no {I} on you to sell.", "You carry no {I}."),
    "not_held_drop": ("You have no {I} to set down.", "You carry no {I}."),
    "not_held_use": ("You have no {I} to hand.", "There is no {I} on you.", "You carry no {I}."),
    "not_held_take": ("There is no {I} here to take.", "No {I} is here for the taking.", "Nothing here is a {I}."),
    # A buy refused for the seller's want of it (stage 7, F-L): the other side is the one without it.
    "not_held_buy": ("{O} has no {I} to sell.", "{O} has no {I} on offer.", "There are no {I} here to buy from {O}."),
    "not_held_buy_nobody": ("There are no {I} here to buy.", "No {I} is on offer here."),
    "not_here_other": ("{O} is not here.", "{O} is nowhere in reach.", "There is no {O} here to deal with."),
    "not_here_nobody": ("There is no one here to hand it to.", "Nobody is here to take it.", "No one is here for that."),
    "cannot_pay": ("You do not have {C} to pay.", "Your purse falls short of {C}.", "{C} is more than you carry."),
    "cannot_pay_other": ("{O} does not have {C}.", "{O} cannot find {C} to pay.", "{O} comes up short of {C}."),
    "no_offer_item": ("No price is agreed for the {I}.", "The {I} has no price yet.", "Nothing is settled on the {I}'s price."),
    "no_offer_sum": ("No sum was named.", "There is no sum to pay.", "Nothing was named to pay."),
    "short": ("You do not have that many {I}.", "You have fewer {I} than that.", "There are not that many {I} on you."),
    "other": ("That does not happen.", "It cannot be done."),
}


# ---------------------------------------------------------------------------
# The engine's line
# ---------------------------------------------------------------------------


def _label(request: dict[str, Any], facts: dict[str, Any], names: dict[str, str] | None) -> str:
    """The other side as the prose calls them: "Rosa Jansen [[J]]"; "" for nobody."""
    other = facts.get("other") if isinstance(facts.get("other"), dict) else {}
    code = str(other.get("code") or request.get("other") or "").strip().upper()
    name = str(other.get("name") or (names or {}).get(code) or "").strip()
    if not code and not name:
        return ""
    if code and other.get("kind") == "place":
        return f"{name} [[{code}]]".strip() if name else f"[[{code}]]"
    if code:
        # Someone whose name the player does not know is named by what can be seen ("a woman [[J]]"; Stell,
        # 2026-12-15, app/narrator_view.py).
        from app.narrator_view import engine_ref

        return engine_ref(name, code)
    return name


def _item_name(request: dict[str, Any], facts: dict[str, Any]) -> str:
    return str(((facts.get("item") or {}).get("name") if isinstance(facts.get("item"), dict) else "")
               or (request.get("item") or {}).get("name") or "").strip()


def _price(request: dict[str, Any], facts: dict[str, Any]) -> int:
    try:
        return int(facts.get("price") or request.get("amount") or 0)
    except (TypeError, ValueError):
        return 0


def _pick(pool: tuple[str, ...], key: str) -> str:
    return random.Random(key).choice(pool)


def line_for(request: dict[str, Any], verdict_or_applied: dict[str, Any] | None, *, cset: dict[str, Any],
             names: dict[str, str] | None = None) -> str:
    """The engine's own line for a settled form (ok) or its refusal (not ok), drawn from a pool seeded by the
    form so a replay reads the same. "" when the form says nothing (no act, or a done move with no item)."""
    verdict = verdict_or_applied if isinstance(verdict_or_applied, dict) else {}
    facts = verdict.get("facts") if isinstance(verdict.get("facts"), dict) else {}
    act = str(request.get("act") or "")
    if act not in clerk.ACTS:
        return ""
    item = _item_name(request, facts)
    other = _label(request, facts, names)
    price = _price(request, facts)
    coins = currency.format_amount(price, cset) if price else ""
    seed = f"{act}|{item}|{other}|{price}|{verdict.get('reason')}"
    if verdict.get("ok", True) and verdict.get("reason", clerk.OK) == clerk.OK:
        if act == "pay":
            if not coins or not other:
                return ""
            pool = _POOLS["paid_to_you"] if str(request.get("who") or "player") != "player" else _POOLS["pay"]
            return _fill(_pick(pool, seed), O=other, I=item, C=coins)
        if not item:
            return ""
        if act in ("give", "sell", "buy") and not other:
            return ""
        if act in ("sell", "buy") and not coins:
            # No coin on the record: the goods still moved; say that much.
            return _fill(_pick(_POOLS["give"] if act == "sell" else _POOLS["take"], seed), O=other, I=item, C="")
        if act == "use" and (verdict.get("equipped") or facts.get("equipped")):
            return _fill(_pick(_POOLS["wear"], seed), O=other, I=item, C=coins)
        return _fill(_pick(_POOLS[act], seed), O=other, I=item, C=coins)
    reason = str(verdict.get("reason") or "")
    if reason == clerk.STOCK_UNKNOWN:
        # The seller's stock is on no record (stage 8b, F-AG): the offer is a proposal the narrator is told
        # as a fact; the engine asserts no lack it does not have, so there is no line to show.
        return ""
    if reason == clerk.NOT_HELD:
        if act == "buy":
            key = "not_held_buy" if other else "not_held_buy_nobody"
        else:
            key = "not_held_take" if act == "take" else "not_held_sell" if act == "sell" else "not_held_drop" if act == "drop" \
                else "not_held_use" if act in ("use", "consume") else "not_held_give"
        return _fill(_pick(_REFUSALS[key], seed), I=item or "such thing", O=other, C=coins) if (item or act != "take") else ""
    if reason == clerk.NOT_HERE:
        if other:
            return _fill(_pick(_REFUSALS["not_here_other"], seed), O=other, I=item, C=coins)
        return _pick(_REFUSALS["not_here_nobody"], seed)
    if reason == clerk.CANNOT_PAY:
        if act == "sell" and other:
            # The other side pays for the player's sale (stage 4).
            return _fill(_pick(_REFUSALS["cannot_pay_other"], seed), O=other, C=coins or "the coin")
        return _fill(_pick(_REFUSALS["cannot_pay"], seed), C=coins or "that") if coins else "You cannot pay that."
    if reason == clerk.NO_OFFER:
        if item:
            return _fill(_pick(_REFUSALS["no_offer_item"], seed), I=item)
        return _pick(_REFUSALS["no_offer_sum"], seed)
    if reason == clerk.SHORT:
        return _fill(_pick(_REFUSALS["short"], seed), I=item or "of those")
    return _pick(_REFUSALS["other"], seed)


# ---------------------------------------------------------------------------
# The engine's own lines, read back (stage 8b, F-Y)
# ---------------------------------------------------------------------------


def _shape_re(template: str, slots: dict[str, str]) -> str:
    """A pool template as a regex: each slot a lazy match, the rest escaped."""
    parts: list[str] = []
    pos = 0
    for m in re.finditer(r"\{([A-Z])\}", template):
        parts.append(re.escape(template[pos:m.start()]))
        parts.append(slots.get(m.group(1), r".+?"))
        pos = m.end()
    parts.append(re.escape(template[pos:]))
    return "".join(parts)


def _engine_line_re() -> re.Pattern[str]:
    from app import attack_line

    shapes: list[str] = []
    slots = {"I": r".+?", "O": r".+?", "C": r".+?"}
    for pool in (*_POOLS.values(), *_REFUSALS.values()):
        shapes.extend(_shape_re(t, slots) for t in pool)
    attack_slots = {"N": r"(?:Your|The)\s.+?", "T": r".+?"}
    for pool in attack_line._POOLS.values():
        # The mishap clause rides on the attack line after a semicolon ("...; the knife bites your own hand.").
        shapes.extend(_shape_re(t, attack_slots)[:-2] + r"(?:\.|;\s.+?\.)" for t in pool)
    return re.compile(r"^\s*(?:" + "|".join(shapes) + r")\s*$")


_ENGINE_LINE_RE: list[re.Pattern[str] | None] = [None]
# The purse fact the engine hands for a count of the player's own money (world.play_turn "purse_count"), and puts in
# the scene when the draft leaves the sum out (show_purse).
_PURSE_LINE_RE = re.compile(r"^Your purse (?:holds [^.]+|is empty)\.$")


def is_engine_line(sentence: str) -> bool:
    """Is this sentence one the engine itself put into a scene: a clerk done or refusal line (the pools above)
    or an attack result line (attack_line's pools)? The stored narration keeps them; the previous-scene reads
    (clerk_scene.shown_before, person_shown_before) skip them so a refusal is never its own evidence."""
    text = re.sub(r"\s+", " ", str(sentence or "")).strip()
    if not text:
        return False
    if _PURSE_LINE_RE.match(text):
        return True
    if _ENGINE_LINE_RE[0] is None:
        _ENGINE_LINE_RE[0] = _engine_line_re()
    return bool(_ENGINE_LINE_RE[0].match(text))


# ---------------------------------------------------------------------------
# What the draft shows
# ---------------------------------------------------------------------------


def _mentions(text_l: str, name: str) -> bool:
    from app.world import _bare_item_name, _item_name_tokens, _sentence_mentions_item

    bare = _bare_item_name(name)
    if not bare:
        return False
    return _sentence_mentions_item(text_l, bare, _item_name_tokens(bare))


def _name_words(name: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-z][\w'’-]*", str(name or "")) if len(w) >= 3]


def _other_names(request: dict[str, Any], facts: dict[str, Any], records: dict[str, Any] | None) -> tuple[str, list[str]]:
    """(code, name words) of the other side, from the verdict's facts first, then the records' people."""
    other = facts.get("other") if isinstance(facts.get("other"), dict) else {}
    code = str(other.get("code") or request.get("other") or "").strip().upper()
    name = str(other.get("name") or "")
    if not name and code:
        for row in (records or {}).get("people") or []:
            if isinstance(row, dict) and str(row.get("code") or "").upper() == code:
                name = str(row.get("name") or "")
                break
    return code, _name_words(name)


def _names_other(sentence: str, code: str, words: list[str]) -> bool:
    if code and re.search(r"\[\[" + re.escape(code) + r"\]\]", sentence):
        return True
    low = sentence.lower()
    return any(re.search(r"(?<![\w'])" + re.escape(w.lower()) + r"(?![\w])", low) for w in words)


def _sums_in(sentence: str, cset: dict[str, Any]) -> list[int]:
    from app.clerk_read import amounts_in

    return amounts_in(sentence, cset)


def _sentences(text: str) -> list[tuple[int, int, str]]:
    from app.interpreter import units

    return [u for u in units(str(text or "")) if u[2].strip()]


def _player_act_at(every: list[tuple[int, int, str]]) -> int | None:
    from app.interpreter import _hook, players_own

    act = next((u for u in reversed(every) if players_own(u[2], []) and not _hook(u[2])), None)
    return act[1] if act is not None else None


def read(text: str, request: dict[str, Any], line: str, *, records: dict[str, Any] | None = None,
         verdict: dict[str, Any] | None = None, cset: dict[str, Any] | None = None,
         refused: bool = False) -> dict[str, Any]:
    """What the draft shows of this form: {"state": shown|contradicted|unshown, "action": inserted|end|None,
    "after": offset, "where": target|passage|act|end, ...}. For a refused form (``refused``), the draft
    showing the move is the contradiction, and the lack shown is "shown"."""
    body = str(text or "")
    facts = (verdict or {}).get("facts") if isinstance((verdict or {}).get("facts"), dict) else {}
    act = str(request.get("act") or "")
    item = _item_name(request, facts)
    item_l = item.lower()
    code, words = _other_names(request, facts, records)
    needs_other = act in ("give", "sell", "buy", "pay")
    price = _price(request, facts)
    money = cset or currency.current_set()
    verb_re = _VERB_RES.get(act)
    every = _sentences(body)
    if not every or verb_re is None:
        return {"state": "unshown", "action": "end", "where": "end", "after": len(body)}

    def names_item(s: str) -> bool:
        return bool(item_l) and _mentions(s.lower(), item_l)

    coin_words = [w for w in currency.coin_words(money) if w]

    def names_coin(s: str) -> bool:
        low = s.lower()
        return bool(_COIN_GENERIC_RE.search(low)) or any(
            re.search(r"(?<![\w'])" + re.escape(w.lower()) + r"(?![\w])", low) for w in coin_words)

    def carries(s: str) -> bool:
        # A sentence still about the deal: the item, the other side, a sum, or the other side's answer.
        return names_item(s) or bool((code or words) and _names_other(s, code, words)) or bool(_sums_in(s, money)) \
            or bool(_REFUSES_RE.search(s))

    def shows_lack(s: str) -> bool:
        # The lack the engine refused on: for a thing, the sentence names it; for a pure payment (no item,
        # stage 7 F-Q), it names the other side or a coin; "empty hands" says it on its own.
        if _EMPTY_HANDS_RE.search(s):
            return True
        if not _LACK_RE.search(s):
            return False
        if item_l:
            return names_item(s)
        return bool((code or words) and _names_other(s, code, words)) or names_coin(s)

    def names_other(i: int) -> bool:
        s = every[i][2]
        if not needs_other:
            return True
        if not (code or words):
            return bool(_PRONOUN_OTHER_RE.search(s))
        if _names_other(s, code, words):
            return True
        # A pronoun carries the person from the sentence before, in the same paragraph.
        if _PRONOUN_OTHER_RE.search(s) and i > 0 and "\n\n" not in body[every[i - 1][1]:every[i][0]]:
            return _names_other(every[i - 1][2], code, words)
        return False

    # Sentences that show the move: the verb, the item (a sum for a pure payment) and the other side.
    shows: list[int] = []
    for i, (_s, _e, sent) in enumerate(every):
        # A verb word after a determiner is a noun: "frowns at your offering" shows no sale (staged-full
        # 2026-11-22, items T44: the sale was read as shown while she turned the price down).
        if not any(not _NOUN_BEFORE_RE.search(sent[:m.start()]) for m in verb_re.finditer(sent)):
            continue
        has_thing = names_item(sent) if act != "pay" else bool(_sums_in(sent, money))
        if act in ("sell", "buy") and not has_thing:
            has_thing = bool(_sums_in(sent, money)) and names_other(i)
        if has_thing and names_other(i):
            shows.append(i)
    if refused:
        if shows:
            # Every sentence that shows the refused move goes; the refusal takes the first one's place
            # (staged-full3 2026-11-22, persist T4 kept "You pick up the rope and keep it" beside the refusal).
            i = shows[0]
            return {"state": "contradicted", "action": "inserted", "after": every[i][1], "where": "passage",
                    "sentences": [every[j][2] for j in shows], "remove": [(every[j][0], every[j][1]) for j in shows]}
        lack = next((u for u in every if shows_lack(u[2])), None)
        if lack is not None:
            return {"state": "shown", "action": None, "where": "lack", "sentence": lack[2]}
        return _unshown_at(every, body, names_item, code, words, carries)
    if shows:
        # The last showing sentence decides; what sits beside it may contradict.
        i = shows[-1]
        sent = every[i][2]
        following = every[i + 1][2] if i + 1 < len(every) and "\n\n" not in body[every[i][1]:every[i + 1][0]] else ""
        contradiction = ""
        if act in ("sell", "buy", "pay") and price:
            sums = [s for s in _sums_in(sent, money) if s > 0]
            if sums and price not in sums:
                contradiction = "sum"
        if not contradiction and _REFUSES_RE.search(sent) and not re.search(r"\byou\s+(?:refuse|decline)", sent, re.I):
            contradiction = "refusal"
        if not contradiction and following and _REFUSES_RE.search(following) and (names_other(i + 1) or not needs_other) \
                and not re.search(r"\byou\s+(?:refuse|decline)", following, re.I):
            contradiction = "refusal"
        if contradiction:
            span_end = every[i + 1][1] if (contradiction == "refusal" and following and _REFUSES_RE.search(following)
                                           and not _REFUSES_RE.search(sent)) else every[i][1]
            out = {"state": "contradicted", "action": "inserted", "after": span_end, "where": "passage",
                   "why": contradiction, "sentences": [sent] + ([following] if span_end != every[i][1] else [])}
            if contradiction == "sum":
                out["sum_span"] = (every[i][0], every[i][1])
            return out
        return {"state": "shown", "action": None, "where": "shown", "sentence": sent}
    return _unshown_at(every, body, names_item, code, words, carries)


def _unshown_at(every: list[tuple[int, int, str]], body: str, names_item: Any, code: str, words: list[str],
                carries: Any = None) -> dict[str, Any]:
    from app.interpreter import _hook

    named = next((i for i, u in enumerate(every) if (names_item(u[2]) or (code or words) and _names_other(u[2], code, words))
                  and not _hook(u[2])), None)
    if named is not None:
        # The line lands at the end of the deal's passage, not after its first mention (stage 7, F-N: T07's
        # "has the multi-tool now" went in before the player's own asking and the seller's weighing of it):
        # the sentences after the target in the same paragraph that still carry the deal are kept before it.
        end = named
        while carries is not None and end + 1 < len(every) and "\n\n" not in body[every[end][1]:every[end + 1][0]] \
                and carries(every[end + 1][2]) and not _hook(every[end + 1][2]):
            end += 1
        return {"state": "unshown", "action": "inserted", "after": every[end][1],
                "where": "target" if end == named else "passage"}
    at = _player_act_at(every)
    if at is not None:
        return {"state": "unshown", "action": "inserted", "after": at, "where": "act"}
    return {"state": "unshown", "action": "end", "where": "end", "after": len(body)}


# ---------------------------------------------------------------------------
# The wiring: every settled form, where show_attacks runs
# ---------------------------------------------------------------------------


def contradicted_sentences(text: str, pack: dict[str, Any] | None, *, records: dict[str, Any] | None = None) -> list[str]:
    """The draft's sentences that contradict a form the clerk decided (read by grammar, no ask): the ones ``show``
    marks ``contradicted``. The scene reader runs before ``show`` in apply_turn and skips these beats (stage1 F-D:
    T03 filed a "sheathed knife" holding from the very sentence the must-show had refused)."""
    if not isinstance(pack, dict) or not isinstance(pack.get("requests"), list) or str(pack.get("mode") or "") == "off":
        return []
    cset = pack.get("cset") if isinstance(pack.get("cset"), dict) else currency.current_set()
    names: dict[str, str] = {}
    for row in (records or {}).get("people") or []:
        if isinstance(row, dict) and row.get("code"):
            names[str(row["code"]).upper()] = str(row.get("name") or "")
    verdicts = pack.get("verdicts") if isinstance(pack.get("verdicts"), list) else []
    out: list[str] = []
    for i, request in enumerate(pack["requests"]):
        if not isinstance(request, dict):
            continue
        verdict = verdicts[i] if i < len(verdicts) and isinstance(verdicts[i], dict) else {}
        ok = bool(verdict.get("ok"))
        beat = line_for(request, verdict, cset=cset, names=names)
        if not beat:
            continue
        seen = read(text, request, beat, records=records, verdict=verdict, cset=cset, refused=not ok)
        if seen.get("state") == "contradicted":
            out.extend(str(s) for s in seen.get("sentences") or [] if str(s).strip() and str(s) not in out)
    return out


def _replace_spans(text: str, spans: list[Any], beat: str) -> str:
    """The text with each (start, end) sentence span cut, the beat in the first one's place."""
    ordered = sorted({(int(s), int(e)) for s, e in spans if 0 <= int(s) < int(e) <= len(text)})
    if not ordered:
        return insert_after(text, len(text), beat)
    out = text
    for n, (s, e) in enumerate(reversed(ordered)):
        first = n == len(ordered) - 1
        out = out[:s] + (beat if first else "") + out[e:]
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r" +([,.;!?])", r"\1", out)
    return out.strip()


def _append_end(text: str, line: str) -> str:
    from app.interpreter import _hook

    every = _sentences(text)
    if every and _hook(every[-1][2]):
        # Before a closing question to the player, never after it.
        head = text[:every[-1][0]].rstrip()
        return f"{head} {line} {text[every[-1][0]:].lstrip()}".strip()
    return f"{text.rstrip()} {line}".strip()


# A seller's answer that moves nothing: the haggle countered, refused or withdrawn.
_ANSWER_SHOWN_DECISIONS = ("countered", "refused", "withdrawn")
_ANSWER_CUE_RE = re.compile(r"\b(?:withdraw\w*|refus\w*|insult\w*|counter\w*|declin\w*|no\s+deal|won['’]t|will\s+not|"
                            r"shakes?\s+(?:his|her|their)\s+head|asks?|wants?|instead)\b", re.I)


def _settle_sum(text: str, span: Any, price: int, cset: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """The sentence at ``span`` with every sum other than ``price`` rewritten as ``price`` in the world's coins."""
    s, e = int(span[0]), int(span[1])
    if not (0 <= s < e <= len(text)) or int(price or 0) <= 0:
        return text, None
    sent = text[s:e]
    coins = currency.format_amount(int(price), cset)
    found: list[tuple[int, int]] = []
    try:
        for hit in currency.parse_all_amounts(sent, cset):
            if int(hit.get("units") or 0) not in (0, int(price)):
                found.append((int(hit["span"][0]), int(hit["span"][1])))
    except Exception:
        found = []
    for m in re.finditer(r"\$(\d{1,9})\b", sent):
        if int(m.group(1)) != int(price):
            found.append((m.start(), m.end()))
    if not found:
        return text, None
    new = sent
    for a_, b_ in sorted(set(found), reverse=True):
        new = new[:a_] + coins + new[b_:]
    return text[:s] + new + text[e:], {"was": sent[:300], "now": new[:300]}


def _show_answer(text: str, pack: dict[str, Any], report: dict[str, Any], mode: str) -> str:
    """The engine's line for a seller's answer that moved nothing (countered, refused, withdrawn) is shown like any
    refusal: kept when a sentence names the thing with an answer word, else put in at the end (staged-full5
    2026-11-23, factions T9: "is insulted by 6 silver and withdraws the belt knife" never reached the scene, as
    the answer had no request form and show() looked only at forms)."""
    answer = pack.get("answer") if isinstance(pack.get("answer"), dict) else None
    if not answer or str(answer.get("decision") or "") not in _ANSWER_SHOWN_DECISIONS:
        return text
    beat = str(answer.get("line") or "").strip()
    item = str(answer.get("item") or "").strip().lower()
    if not beat:
        return text
    for _s, _e, sent in _sentences(text):
        low = sent.lower()
        if (item and item.split()[-1] in low and _ANSWER_CUE_RE.search(sent)) or beat.lower() in low:
            turn_ledger.note("clerk", "clerk_line_shown", act="answer", item=item, ok=False, sentence=sent[:300])
            return text
    if mode != "on":
        turn_ledger.note("clerk", "clerk_line_shadow", act="answer", item=item, ok=False, state="missing",
                         would="inserted", where="end", beat=beat, kept=[])
        return text
    turn_ledger.note("clerk", "clerk_line_inserted", act="answer", item=item, ok=False, beat=beat, where="end")
    report.setdefault("clerk_beats", []).append({"act": "answer", "item": item, "ok": False, "beat": beat,
                                                 "state": "missing", "action": "inserted", "where": "end"})
    return _append_end(text, beat)


def _show_quote(text: str, pack: dict[str, Any], report: dict[str, Any], mode: str) -> str:
    """The engine's quote for a price the line asked (world._clerk_quote_asked, census run 8 S1) is shown: kept when a
    sentence says that sum; a sentence naming the thing with another sum has the sum set to the quote (_settle_sum);
    with neither, the engine's line goes in at the end. Read only in shadow mode."""
    quote = pack.get("quote") if isinstance(pack.get("quote"), dict) else None
    if not quote or int(quote.get("price") or 0) <= 0:
        return text
    cset = pack.get("cset") if isinstance(pack.get("cset"), dict) else currency.current_set()
    price = int(quote["price"])
    item = str(quote.get("item") or "").strip().lower()
    beat = str(quote.get("beat") or "").strip()
    heads = {w for w in re.findall(r"[a-z]+", item)[-1:]}
    heads |= {h + "s" for h in heads} | {h[:-1] for h in heads if h.endswith("s") and len(h) > 3}
    every = _sentences(text)
    for _s, _e, sent in every:
        sums = [int(s) for s in _sums_in(sent, cset)] + [int(m.group(1)) for m in re.finditer(r"\$(\d{1,9})\b", sent)]
        if price in sums:
            turn_ledger.note("clerk", "clerk_line_shown", act="quote", item=item, ok=True, sentence=sent[:300])
            return text
    for s, e, sent in every:
        low = sent.lower()
        if not any(re.search(r"(?<![\w'])" + re.escape(h) + r"(?![\w])", low) for h in heads if h):
            continue
        if not _sums_in(sent, cset):
            continue
        if mode != "on":
            turn_ledger.note("clerk", "clerk_line_shadow", act="quote", item=item, ok=True, state="contradicted",
                             would="sum_fixed", where="sentence", beat=beat, kept=[sent[:200]])
            return text
        new, fixed = _settle_sum(text, (s, e), price, cset)
        if fixed:
            turn_ledger.note("clerk", "clerk_line_contradicted", act="quote", item=item, ok=True, beat=beat,
                             where="sentence", why="sum", kept=[], removed=[], fixed_sum=fixed)
            report.setdefault("clerk_beats", []).append({"act": "quote", "item": item, "ok": True, "beat": beat,
                                                         "state": "contradicted", "action": "sum_fixed",
                                                         "fixed_sum": fixed})
            return new
    if not beat:
        return text
    if mode != "on":
        turn_ledger.note("clerk", "clerk_line_shadow", act="quote", item=item, ok=True, state="missing",
                         would="inserted", where="end", beat=beat, kept=[])
        return text
    turn_ledger.note("clerk", "clerk_line_inserted", act="quote", item=item, ok=True, beat=beat, where="end")
    report.setdefault("clerk_beats", []).append({"act": "quote", "item": item, "ok": True, "beat": beat,
                                                 "state": "missing", "action": "inserted", "where": "end"})
    return _append_end(text, beat)


_PURSE_EMPTY_RE = re.compile(r"\b(?:purse|pouch|coin[\s-]?purse)\s+(?:is|lies|hangs)\s+empty\b|\bno\s+(?:coins?|money)\s+"
                             r"(?:at\s+all|left|to\s+your\s+name)\b|\bnot\s+(?:a|one)\s+(?:single\s+)?coin\b", re.I)


def show_purse(text: str, fact: str, units: int, cset: dict[str, Any] | None = None) -> str:
    """The purse the engine handed for a count of the player's own money (``fact``, world.play_turn's
    "purse_count"), put in the scene when the draft leaves the sum out (census run 11, T6/T20 "I count my coins.":
    the fact was handed and the story counted coins with no number). Shown: a sentence names the sum ``units`` in
    the world's coins (or, for an empty purse, says it is empty). Otherwise the fact itself goes in at the end,
    before a closing question to the player; no model rewrite, no other sentence touched. Noted
    ``money/purse_line_shown`` or ``money/purse_line_inserted``."""
    fact = str(fact or "").strip()
    if not fact or not str(text or "").strip():
        return text
    cset = cset if isinstance(cset, dict) else currency.current_set()
    units = int(units or 0)
    for _s, _e, sentence in _sentences(text):
        if is_engine_line(sentence) and sentence.strip() == fact:
            turn_ledger.note("money", "purse_line_shown", sentence=sentence[:200], by="engine_line")
            return text
        if (units > 0 and units in _sums_in(sentence, cset)) or (units <= 0 and _PURSE_EMPTY_RE.search(sentence)):
            turn_ledger.note("money", "purse_line_shown", sentence=sentence[:200], by="sum")
            return text
    others = sorted({s for _a, _b, sent in _sentences(text) for s in _sums_in(sent, cset)})
    turn_ledger.note("money", "purse_line_inserted", line=fact, units=units, other_sums=others[:4])
    return _append_end(text, fact)


def show(text: str, pack: dict[str, Any] | None, report: dict[str, Any], *, records: dict[str, Any] | None = None) -> str:
    """The engine's line for every form the clerk settled or refused, put in where the draft leaves it out or
    says otherwise (on mode); read only, noted as ``clerk_line_shadow``, in shadow mode. ``pack`` is
    world._clerk_requests_for_line's pack (mode, requests, verdicts, cset)."""
    if not isinstance(pack, dict):
        return text
    mode = str(pack.get("mode") or "shadow")
    if mode == "off":
        return text
    text = _show_answer(text, pack, report, mode)
    text = _show_quote(text, pack, report, mode)
    if not isinstance(pack.get("requests"), list) or not pack["requests"]:
        return text
    cset = pack.get("cset") if isinstance(pack.get("cset"), dict) else currency.current_set()
    names: dict[str, str] = {}
    for row in (records or {}).get("people") or []:
        if isinstance(row, dict) and row.get("code"):
            names[str(row["code"]).upper()] = str(row.get("name") or "")
    verdicts = pack.get("verdicts") if isinstance(pack.get("verdicts"), list) else []
    for i, request in enumerate(pack["requests"]):
        if not isinstance(request, dict):
            continue
        verdict = verdicts[i] if i < len(verdicts) and isinstance(verdicts[i], dict) else {}
        ok = bool(verdict.get("ok"))
        beat = line_for(request, verdict, cset=cset, names=names)
        if not beat:
            continue
        seen = read(text, request, beat, records=records, verdict=verdict, cset=cset, refused=not ok)
        entry: dict[str, Any] = {
            "act": request.get("act"), "item": _item_name(request, verdict.get("facts") or {}),
            "other": request.get("other"), "ok": ok, "beat": beat, "state": seen["state"],
            "action": seen.get("action") or "none", "where": seen.get("where") or "",
        }
        if seen["state"] == "shown":
            entry["sentence"] = str(seen.get("sentence") or "")
            entry["action"] = "none"
            turn_ledger.note("clerk", "clerk_line_shown", act=entry["act"], item=entry["item"], ok=ok,
                             sentence=entry["sentence"][:300])
        elif mode != "on":
            entry["action"] = "none"
            turn_ledger.note("clerk", "clerk_line_shadow", act=entry["act"], item=entry["item"], ok=ok, state=seen["state"],
                             would=seen.get("action") or "none", where=entry["where"], beat=beat,
                             kept=[str(s)[:200] for s in seen.get("sentences") or []])
        else:
            spans = seen.get("remove") if not ok else None
            if ok and seen.get("why") == "sum" and seen.get("sum_span"):
                # The draft's own sentence names another sum than the one settled: its wrong sum becomes the
                # settled one and the rest of the sentence is kept (staged-full5 2026-11-23, magic T8 kept "You pay
                # Matilda 500 silver" beside the engine's "for 5 silver").
                before = len(text)
                text, fixed = _settle_sum(text, seen["sum_span"], _price(request, verdict.get("facts") or {}), cset)
                if fixed:
                    entry["fixed_sum"] = fixed
                    seen["after"] = int(seen.get("after") or 0) + len(text) - before
                    seen["sentences"] = []
            if spans:
                text = _replace_spans(text, spans, beat)
                entry["removed"] = [str(s)[:200] for s in seen.get("sentences") or []]
            elif seen.get("action") == "inserted":
                text = insert_after(text, int(seen.get("after") or 0), beat)
            else:
                text = _append_end(text, beat)
                entry["action"] = "inserted"
                entry["where"] = "end"
            if seen["state"] == "contradicted":
                entry["kept"] = [] if spans else [str(s) for s in seen.get("sentences") or []]
                entry["why"] = seen.get("why") or ("shown as done" if not ok else "")
                turn_ledger.note("clerk", "clerk_line_contradicted", act=entry["act"], item=entry["item"], ok=ok,
                                 beat=beat, where=entry["where"], why=entry["why"],
                                 kept=[str(s)[:200] for s in entry["kept"]],
                                 removed=list(entry.get("removed") or []), fixed_sum=entry.get("fixed_sum"))
            else:
                turn_ledger.note("clerk", "clerk_line_inserted", act=entry["act"], item=entry["item"], ok=ok,
                                 beat=beat, where=entry["where"])
        report.setdefault("clerk_beats", []).append(entry)
    return text
