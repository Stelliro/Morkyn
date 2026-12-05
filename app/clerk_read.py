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
was built from a code (``!I5``, ``@A``, ``[[J]]``) or from an open offer; a name-built one is
dropped, and ``report["dropped"]`` says why.

Stage 5 (clerk-stage1 F-G, F-H): the line an ask shows has its codes replaced by the roster names
the engine resolved (``@B`` -> ``Tomas Lambert``, ``!I6`` -> ``knife``), so the question and the
line agree; a candidate built from a code is not asked at all (the code is the player's own
choice; ``report["unasked"]``). A name in the object place that is nobody here ("I pay Bisi twenty
caps" with no Bisi on the roster) builds no candidate against the one addressed
(``clerk_name_unknown``). "offer <sum> for it / that" is a buy of the thing the line priced earlier
("what she wants for the device ... offer her thirty caps for it"), else of a holding of that
person or an open offer with them; with nothing to bind there is no request, and "offer" never
builds a bare pay. A retraction ("no wait", "scratch that") cancels the clause before it.

Stage 7 (clerk-stage2 F-G2, F-P, F-R): a person the line describes rather than names ("the man in the
doorway" bound to the unnamed row ``Man 1`` by its kind word) is asked about in the line's own words
("buy a cigarette from the man in the doorway"), never by the row's name; the shown line is left as it
is. A person the line never names at all (the engine's pick: the one addressed) is not in the ask ("buy a bread roll", census run 5 T5: "from Amabilia Draper" made the 8B say no). "take out / pull out / draw <held thing>" is a ``use`` of it, not a take. "seven more caps" is the
plain sum (app.currency reads the filler word).

Stage 4: an open offer at the player's place is answered first (trade.answer_from_line over the
clauses that commit, never a question or an "I ask whether"): an accept is the offer's own form
(``offer_id`` set, the price on the table, one ask); a decline or a haggle bid is left in
``report["answer"]`` for world._clerk_requests_for_line to move the record (clerk.answer_offer).
A take of coin the scene reader filed as found ("I pick up the six caps") is a take of that
holding by the coin's word, the count from the line or the whole pile.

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
    # "use it up" / "use up the compress" is a consume (the particle "up": staged-full7 2026-11-23, items T40);
    # _join_particles moves a split "up" beside its verb.
    ("use", r"use(?!\s+up\b)|using(?!\s+up\b)|draw|drawing|wield|wielding|equip|equipping|brandish|brandishing|pull\s+out|pulling\s+out|"
            # Worn gear put on (staged-full3 2026-11-22, items T17, skills T19): clerk.apply equips it.
            r"put\s+on|putting\s+on|wear|wearing|don|donning|pull\s+on|pulling\s+on|slip\s+on|slipping\s+on|"
            r"strap\s+on|strapping\s+on|buckle\s+on|buckling\s+on|"
            r"switch\s+on|switching\s+on|turn\s+on|turning\s+on|power\s+up|powering\s+up|fire\s+up|firing\s+up|"
            r"activate|activating"),
    ("drop", r"drop|dropping|discard|discarding|set\s+down|setting\s+down|put\s+down|putting\s+down|"
             r"toss\s+away|leave\s+behind"),
    # A held thing used up (staged-full 2026-11-22, items T8/T14/T33/T37).
    ("consume", r"use\s+up|using\s+up|eat|eating|drink|drinking|consume|consuming|quaff|quaffing|swallow|swallowing|devour|devouring|"
                r"gulp\s+down|gulping\s+down|gulp|gulping|munch\s+on|munching\s+on|munch|munching|chew|chewing|"
                r"nibble|nibbling|finish\s+off|finishing\s+off"),
)
_VERB_RE = re.compile(r"\b(?:" + "|".join(f"(?P<{act}>{forms})" for act, forms in _VERBS) + r")\b", re.I)
_ANY_VERB = r"(?:" + "|".join(forms for _, forms in _VERBS) + r"|trade|swap|barter|help|work|fight|talk|speak|see|look)"
# "in your hand", "my hand on the wire", "the offer": a verb word after a determiner is a noun.
_NOUN_USE_RE = re.compile(r"\b(?:the|a|an|my|your|his|her|their|its|our|in|on|of|left|right|one|both|each|other|free|"
                          r"upper|lower|good|bad|first|last)\s*$", re.I)
# "offer to sell", "offer to pay": the inner verb is the act.
_TO_VERB_RE = re.compile(r"^\s+to\s+" + _ANY_VERB + r"\b", re.I)
# "offer @A ten caps to buy back my multimeter": a sum offered to buy is the one buy (stage 8, F-AB).
_TO_BUY_RE = re.compile(r"\bto\s+(?:buy|purchase)\b", re.I)
# "Deal. Here are twenty caps for X" / "take these twenty caps for X": a sum handed over for a thing (F-AE).
_HANDED_RE = re.compile(r"^\s*(?:here(?:'s|’s|\s+is|\s+are)(?:\s+(?:your|the))?|take\s+(?:these|this|the|your)|"
                        r"that's|that\s+is)\s+", re.I)
_ACCEPT_LEAD_RE = re.compile(r"^\s*(?:deal|done|fine|agreed|alright|all\s+right|ok|okay|very\s+well|sure|yes)\b", re.I)
# "!" splits only as a mark, never the "!I5" item prefix.
_CLAUSE_SPLIT_RE = re.compile(r"[,;.?\n]+|!(?=\s|$)|\s+(?:and|then|but)\s+(?=\w)", re.I)
_ASKED_RE = re.compile(r"\b(?:ask|asks|asking|asked|whether|wonder|wondering)\b", re.I)
_QUESTION_RE = re.compile(r"\?\s*$")
# The acts on the player's own held thing alone (no other side, no coin), and the lead before the verb that makes
# the clause the player's own plain act: nothing, or "I" (with "then" / "and" / an -ly adverb).
_SELF_ACTS = ("use", "consume", "drop")
_OWN_LEAD_RE = re.compile(r"\W*(?:(?:then|and|so|now|finally|next)\s+)?(?:i\s+)?(?:(?:then|also|carefully|slowly|quickly|"
                          r"\w+ly)\s+)?", re.I)
# A wish, a request for leave or an offer to help just before the verb: "I'd like to", "I want to", "can I",
# "let me" (staged-full 2026-11-22).
_WANT_RE = re.compile(
    r"(?:\b(?:like|love|want|wanna|wish|hope|hoping|intend|intending|mean|meaning|plan|planning)\s+to"
    r"|\b(?:can|could|may|might|shall|should|would)\s+(?:i|we)(?:\s+please)?"
    r"|\blet\s+(?:me|us)|\blet[’']s)\s*$",
    re.I,
)
_ITEM_CODE_RE = re.compile(r"(?:!|\[\[)(I\d{1,6})(?:\]\])?", re.I)
_NPC_CODE_RE = re.compile(r"(?:@|\[\[)([A-Z]{1,3})(?:\]\])?(?![\w])", re.I)
_PLACE_CODE_RE = re.compile(r"(?:#|\[\[)(L\d{1,6})(?:\]\])?", re.I)
_MONEY_CMD_RE = re.compile(r"\$(\d{1,9})\b")
_PRONOUN_OTHER_RE = re.compile(r"\b(?:her|him|them|you)\b", re.I)
_ME_RE = re.compile(r"\b(?:me|us|myself|ourselves)\b", re.I)
_DETERMINER = r"(?:the|a|an|some|this|that|these|those|my|her|his|their|its|one\s+of\s+the|whatever|any|another)"
_STOP = (r"(?:from|to|for|off|out|into|onto|and|with|at|in|on|back|down|up|over|toward|towards|as|so|then|but|"
         r"if|now|please|again|while|before|after|until|she|he|they|it|that|which|who|around|about|away|aside|"
         r"along|through|across|you|we|i|here|there|today|tonight|"
         # A verb ends the thing: "a gold for an apple is a fair price" is the apple (staged-full5 2026-11-23, items
         # T12 filed an offer for "apple is a fair"). Never "can": a watering can is a thing.
         r"is|are|was|were|be|been|will|would|shall|should|could|must|does|did|has|had|have)")
_WORD = r"[a-z][\w'’-]*"
_NOUN_PHRASE = r"(?!" + _STOP + r"\b)" + _WORD + r"(?:\s+(?!" + _STOP + r"\b)" + _WORD + r"){0,3}"
_NOUN_RE = re.compile(
    r"^\s*(?:" + _PRONOUN_OTHER_RE.pattern + r"\s+)?(?:" + _DETERMINER + r"\s+)?"
    r"(?:(?P<count>\d{1,4}|two|three|four|five|six|seven|eight|nine|ten|a\s+pair\s+of|a\s+couple\s+of|one\s+more|one)\s+)?"
    r"(?P<noun>" + _NOUN_PHRASE + r")",
    re.I,
)
# "for one apple", "buy one more apple": "one" counts the thing (staged-full5 2026-11-23, items T16/T42/T43: "buy one
# apple" built no buy form, so the coin went as a bare payment and the bid was matched to another thing's offer).
_FOR_THING_RE = re.compile(r"\bfor\s+(?:" + _DETERMINER + r"\s+)?(?:one\s+more\s+|one\s+)?(?P<noun>" + _NOUN_PHRASE + r")", re.I)
# "thirty caps for it": the thing is the one the line priced earlier, or one on record (stage 5).
_FOR_PRONOUN_RE = re.compile(r"\bfor\s+(?:it|that|this|them|those|these|the\s+(?:one|thing|lot))\b", re.I)
# A clause that takes the one before it back: "no wait", "scratch that" (never a bare "wait": "wait for her answer").
_RETRACT_RE = re.compile(r"^\s*(?:no,?\s+wait|wait,?\s+no|scratch\s+that|never\s+mind|forget\s+(?:that|it)|"
                         r"no,?\s+actually|actually,?\s+no|i\s+mean)\b[,:]?\s*", re.I)
# A proper name in the object place of a clause: "pay Bisi twenty caps", "hand twenty caps to Bisi".
_OBJECT_NAME_RES = (
    re.compile(r"^\s*(?:over\s+)?(?P<name>[A-Z][\w'’-]+)"),
    re.compile(r"\b(?:to|from|with)\s+(?P<name>[A-Z][\w'’-]+)"),
)
_NOT_A_NAME = {"I", "I'm", "I'll", "I'd", "I've"}
# "take out my multimeter": a held thing brought out is in hand (use), not taken from the place (stage 7, F-P).
_TAKE_OUT_RE = re.compile(r"^\s+out\b", re.I)
# "take the lemon out of my pack", "take the apple from my bag": the player's own thing brought out (staged-full
# 2026-11-22, items T8), never a take from the place.
_FROM_OWN_RE = re.compile(r"\b(?:out\s+of|from|from\s+inside|from\s+within)\s+(?:my|our)\b", re.I)
# "eat it", "drink them": the thing a clause before named.
_TAKE_OFF_RE = re.compile(r"^\s+off\b", re.I)
_DEBT_WORDS_RE =re.compile(r"\b(?:debt|debts|owe|owed|owing|toward|towards|loan|fee|fine|toll|tax|dues|rent|wage|wages)\b", re.I)
_IT_RE = re.compile(r"^\s*(?:it|them|that|this|one)\b", re.I)
# The line's own words for a person it describes (stage 7, F-G2): a determiner, up to two describing words,
# the kind word the row matched on, and one "in / at / by the <place>" phrase after it.
_DESCRIBED_DET = r"(?:the|a|an|this|that|some|one|my|his|her|their|our|your)"
_DESCRIBED_PREP = r"(?:in|at|by|on|near|behind|beside|under|outside|inside|across|from|of|with|over|against|beyond)"
# The codes an ask's line shows as names (shown_line): the gap before is kept or dropped with the code.
_SHOWN_NPC_RE = re.compile(r"(?P<gap>\s*)(?:@|\[\[)(?P<code>[A-Z]{1,3})(?:\]\])?(?![\w])", re.I)
_SHOWN_ITEM_RE = re.compile(r"(?P<gap>\s*)(?:!|\[\[)(?P<code>I\d{1,6})(?:\]\])?(?![\w])", re.I)
# Takes that are no thing: "take a look", "take the job", "take a seat".
_NOT_A_THING = {
    "look", "time", "care", "note", "job", "work", "step", "breath", "seat", "turn", "chance", "point", "offer",
    "deal", "road", "path", "lead", "cover", "aim", "it", "them", "one", "this", "that", "these", "those", "part",
    "place", "stand", "position", "moment", "minute", "second", "hour", "word", "name", "hint", "cue", "risk",
    "stock", "charge", "advantage", "heart", "hold", "shape", "shelter", "refuge", "pride", "pity", "stairs",
    "ladder", "tunnel", "gate", "door", "exit", "left", "right", "way", "route", "corner", "stance", "guard",
    "lot", "long", "while", "rest", "nap", "walk", "drink", "sip", "bite", "swing", "shot", "hit", "beating",
    # "offers you a taste" is the act, not a thing (staged-full8 2026-11-23, items T44); beside sip and bite.
    "taste",
    "nod", "smile", "glance", "wave", "wink", "shrug", "grin", "thanks", "answer", "reply", "story", "news",
    "truth", "lie", "promise", "warning", "choice", "say", "signal", "sign", "directions", "help", "hand",
    # Paid for, not bought: a debt, a service, a night's lodging.
    "debt", "debts", "fee", "fees", "toll", "rent", "room", "bed", "night", "passage", "ride", "information",
    "trouble", "silence", "service", "services", "favour", "favor", "repair", "repairs", "lesson", "lessons",
    "payment", "payments",
    "trip", "journey", "meal", "drinks", "share", "cut", "half", "price", "cost", "rest", "safety", "protection",
    # A price's own word is what a thing costs, never the thing: "The rate is two silver pieces for a bed" filed an
    # offer of a "rate" and the clerk sold one into the pack (census run 10, T71/T73). A stay is lodging.
    "rate", "rates", "prices", "costs", "fare", "fares", "tariff", "sum", "total", "lodging", "lodgings", "stay",
    # Paid as amends, not bought (staged-full 2026-11-18, factions T15 "two silver for the insult").
    "insult", "insults", "offence", "offense", "slight", "apology", "amends", "damage", "damages", "harm", "wrong",
    "rudeness", "inconvenience", "kindness", "hospitality", "advice", "company", "patience", "honesty", "courtesy",
    # A job's pay is the job's to settle, not a thing to take: "I'll take my pay for the morning now" was a take
    # of an item "pay", refused, and "There is no pay here to take." went in over the coins counted into the
    # player's palm (staged full5 2026-11-23, factions T5).
    "pay", "wage", "wages", "payment", "earnings", "due", "dues",
}
# The word after a gerund that makes it an act on something ("driving the bandits", "carrying it", "helping me").
_GERUND_OBJECT_LEAD = {"the", "a", "an", "my", "your", "his", "her", "their", "our", "its", "this", "that", "these", "those",
                       "me", "him", "them", "us", "it", "you", "off", "out", "up", "down", "away", "over", "back"}
# "Sell me a tin of boot wax ... Here are 20 copper for it": the thing the player asked the other side for earlier
# in the line is what "for it" stands for (staged-full 2026-11-18, magic T5).
_ASKED_FOR_RE = re.compile(r"\b(?:sell|give|hand|pass|bring|fetch|get)\s+(?:me|us)\s+(?P<rest>.+)", re.I)
_NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                 "a pair of": 2, "a couple of": 2}
# Words that only count or point (is_count_only): never a thing's name on their own.
_COUNT_WORDS = frozenset("""
    a an the one two three four five six seven eight nine ten eleven twelve twenty dozen dozens score hundred
    pair pairs couple both few several many more most less each every another other others either neither single
    half all none some any lot lots rest same first second third last next he she him her it its they them those
    these this that you me us we i ones mine yours his hers theirs ours
""".split())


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
    """The one held row the text names: a code first (``!I5`` / ``[[I5]]``), then, of the rows the engine's
    matcher finds, the one whose own words the text has (clerk.best_named, stage 8, F-Z): "my rusty
    multimeter" is the rusty one, not the father's pre-war multimeter that shares its head noun. The head
    noun alone matches only when a single held row has it; None when none, or when several rows tie."""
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
    best, _tied = clerk.best_named(text_l, hits, lambda r: str(r.get("name") or ""))
    if best is None:
        return None
    return {"name": str(best.get("name") or ""), "code": str(best.get("code") or "") or None, "by": "name"}


def is_count_only(noun: str) -> bool:
    """A noun phrase made only of number, quantity or pronoun words names no thing: "two", "a pair", "both", "one",
    "a few more" (census run 8, T4: "A single roll is just one silver coin. A pair goes for two." filed an offer for
    an item "two" at one silver, and the next turn's buy of the bread roll was haggled at the reference price)."""
    words = [w.strip(".,;:!?\"'’“”").lower() for w in str(noun or "").split()]
    words = [w for w in words if w]
    return bool(words) and all(w.isdigit() or w in _COUNT_WORDS for w in words)


def _is_thing(noun: str, cset: dict[str, Any]) -> bool:
    """A noun phrase that names a thing: its head (last word) is no non-thing, it is no pronoun and no sum."""
    words = noun.split() if noun else []
    if not words or words[-1] in _NOT_A_THING or words[0] in {"it", "them", "one", "me", "us"}:
        return False
    if is_count_only(noun):
        return False
    if len(words) > 1 and len(words[0]) > 4 and words[0].endswith("ing") and words[1] in _GERUND_OBJECT_LEAD:
        # "five silver for driving the bandits off": an act paid for, not a thing (staged-full 2026-11-18, magic T8).
        return False
    if amounts_in(noun, cset) or _is_coin(noun):
        return False
    coin_words = set(currency.coin_words(cset))
    if noun in coin_words or words[-1] in coin_words:
        return False
    # A coin word first is a sum ("gold for the board") unless a thing's name follows it: "a gold ring", "a silver
    # knife" are things made of the metal (staged-full4 2026-11-23, items T43: "I drop a gold ring" built no form).
    return words[0] not in coin_words or len(words) > 1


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
    # "buy back my multimeter", "take back the knife": "back" is the direction, not the thing (F-AB).
    m = _NOUN_RE.match(re.sub(r"^\s*back\s+", " ", _strip_person(text, people_here), flags=re.I))
    if not m:
        return None
    noun = _norm(m.group("noun")).lower()
    # The thing ends where a person here is named: "the bit of string Wymarc handed me" is the bit of string
    # (staged-full4 2026-11-23, items T29 took "bit of string wymarc").
    names = {w.lower() for p in people_here or [] for w in _name_words(str((p or {}).get("name") or ""))}
    words = noun.split()
    cut = next((i for i, w in enumerate(words) if i and w in names), len(words))
    noun = " ".join(words[:cut])
    if not _is_thing(noun, cset):
        return None
    count = 1
    raw = _norm(m.group("count") or "").lower()
    if raw:
        count = int(raw) if raw.isdigit() else _NUMBER_WORDS.get(raw, 1)
    return noun, max(1, count)


# A venue's service, paid for and never filed as a thing (they are in _NOT_A_THING): "take the room", "buy a bed for
# the night", "have a meal". Read only for a take or buy of one at a sum the clause states.
_SERVICE_WORDS = frozenset({"room", "rooms", "bed", "beds", "night", "nights", "lodging", "lodgings", "stay", "meal",
                            "meals", "bath", "passage", "ride", "drinks"})


def service_after(text: str, people_here: list[dict[str, Any]] | None = None) -> str | None:
    """The venue service a clause names right after its verb ("the room for two silver" -> "room"); else None."""
    m = _NOUN_RE.match(re.sub(r"^\s*back\s+", " ", _strip_person(text, people_here), flags=re.I))
    if not m:
        return None
    words = _norm(m.group("noun")).lower().split()
    return words[-1] if words and words[-1] in _SERVICE_WORDS else None


def thing_for(text: str, cset: dict[str, Any]) -> str | None:
    """The thing a sum is offered for: "five caps for the board" -> "board"."""
    m = _FOR_THING_RE.search(text)
    if not m:
        return None
    noun = _norm(m.group("noun")).lower()
    words = noun.split()
    if len(words) == 1 and len(words[0]) > 4 and words[0].endswith("ing") \
            and re.match(r"\s+(?:through|by|in|out|off|over|along|past|across|up|down|around|on|away|back)\b",
                         text[m.end():], re.I):
        # "2 silver for passing through": a gerund with its particle is an act paid for, never a thing (staged-full9
        # 2026-11-23, factions T10 filed an offer for an item "passing"). Grammar: a thing's name takes no particle.
        return None
    return noun if _is_thing(noun, cset) else None


# A price asked for (staged-full3 2026-11-22: "Name your price in silver for that belt knife", "what would a fresh
# loaf cost me?", "a coil of rope, please. How much?"): the line names the thing the seller's bare answer is for.
# "What do I owe you for it?" asks the price too (staged-full4 2026-11-23, magic T9: the answer "Two coppers" was
# filed for nothing, and the buy at that price was refused at T10).
_PRICE_ASK_RE = re.compile(r"\b(?:price|cost|costs|how\s+much|charge|what\s+do\s+you\s+(?:ask|want)|what['’]s\s+it\s+(?:go|sell)\s+for|"
                           r"what\s+(?:do|would|will|shall)\s+I\s+owe)\b",
                           re.I)
_ASKED_THING_RE = re.compile(r"\b(?:a|an|the|that|this|some|those|these|your)\s+(?P<noun>" + _NOUN_PHRASE + r")", re.I)
_ASK_TAIL_WORDS = {"cost", "costs", "be", "is", "go", "run", "sell", "price", "set", "me", "please", "cost?"}


# The other side asked to name the price: "What will you give me for it?", "What would you pay?", "Name your price."
_PRICE_ASKED_OF_THEM_RE = re.compile(r"\bwhat\s+(?:will|would|do|can|could|might)\s+you\s+(?:give|pay|offer)\b|"
                                     r"^\W*name\s+(?:your|a|the)\s+price\b", re.I)


def asks_a_price(line: str) -> bool:
    """Does the line ask the other side for a price, in a question or a "name your price"? Read by sentence: a
    price word in a sentence that ends in "?" ("How much for the mittens?", "What will you give me for it?"), or an
    ask to name it. A price word in a statement ("I sell it at that price", "at the price he named") is no ask."""
    text = _norm(line)
    if not text:
        return False
    for part in re.split(r"(?<=[.!?])\s+|[\"“”]", text):
        part = part.strip()
        if not part:
            continue
        if _PRICE_ASKED_OF_THEM_RE.search(part):
            return True
        if part.endswith("?") and _PRICE_ASK_RE.search(part):
            return True
    return False


def asked_price_thing(line: str, cset: dict[str, Any]) -> str | None:
    """The thing a line asks the price of, else None. The sentence with the price word and the one before it are
    read: "for <thing>" first, then the first determiner noun phrase that names a thing."""
    text = _norm(line)
    if not text or not _PRICE_ASK_RE.search(text):
        return None
    parts = [p for p in re.split(r"(?<=[.!?])\s+|[\"“”]", text) if p.strip()]
    for i, part in enumerate(parts):
        if not _PRICE_ASK_RE.search(part):
            continue
        for chunk in (part, parts[i - 1] if i else ""):
            if not chunk:
                continue
            noun = thing_for(chunk, cset)
            if noun and noun.split()[0] not in {"price", "silver", "gold", "copper"}:
                return noun
            for m in _ASKED_THING_RE.finditer(chunk):
                words = _norm(m.group("noun")).lower().split()
                cut: list[str] = []
                for w in words:
                    if w in _ASK_TAIL_WORDS:
                        break
                    cut.append(w)
                if len(cut) < len(words) and words[len(cut)].strip("?") == "price":
                    # "a fair price" is the price itself, not a thing before it (staged-full4 2026-11-23, items T34
                    # filed an offer for "fair").
                    continue
                noun = " ".join(cut)
                if noun and noun not in {"price", "cost"} and _is_thing(noun, cset):
                    return noun
    return None


# A price asked in the player's own report of the question (census run 8, T4 "I ask Amabilia how much a bread roll
# costs.", T16 "I ask Orenge what a mug of ale costs."): no "?", so asks_a_price never read them.
_REPORTED_PRICE_ASK_RE = re.compile(
    r"\b(?:ask|asks|asking|inquire|inquires|enquire|enquires|wonder|wonders)\b[^.!?]{0,60}?"
    r"\b(?:how\s+much|what\b[^.!?]{0,50}?\b(?:costs?|sells?\s+for|goes\s+for|runs?)\b|the\s+(?:price|cost)\s+of)",
    re.I)


# Where the thing asked the price of starts (census run 9, U4: "I ask the young woman how much a bread roll costs."
# read the item as "young woman how much", "I ask the tapster what a mug of ale costs." as "tapster what a mug").
# Whoever stands between "ask" and the question word is the one asked, never part of the thing.
_PRICE_ITEM_START_RE = re.compile(
    r"\bhow\s+much\s+(?:(?:is|are|was|were|does|do|did|would|will|for|['’]s)\s+)?(?:it\s+for\s+)?|"
    r"\bwhat\s+(?:do|does|would|will)\s+(?:you|they|he|she)\s+(?:charge|ask|want)\s+for\s+|"
    r"\bwhat\s+(?:(?:does|do|would|will|did|is|are)\s+)?(?=(?:a|an|the|one|this|that|these|those|some|your|her|his|"
    r"their)\b)|"
    r"\b(?:the\s+)?(?:price|cost)\s+(?:of|for)\s+", re.I)
# Where the thing ends: the price verb, a stop, or the end.
_PRICE_ITEM_END_RE = re.compile(
    r"\s+(?:would\s+)?(?:costs?|cost\s+me|goes?\s+for|sells?\s+for|runs?|be|is|are)\b|\s*[?.!,;]|\s+(?:here|today|now|"
    r"please)\b", re.I)
_ITEM_LEAD_RE = re.compile(r"^(?:(?:a|an|the|one|this|that|these|those|some|your|her|his|their)\s+)+", re.I)


def _item_after_question(text: str, cset: dict[str, Any]) -> str | None:
    """The thing after the question word of a price ask (``_PRICE_ITEM_START_RE``), up to the price verb or the end."""
    for m in _PRICE_ITEM_START_RE.finditer(text):
        rest = text[m.end():]
        end = _PRICE_ITEM_END_RE.search(rest)
        noun = _ITEM_LEAD_RE.sub("", (rest[:end.start()] if end else rest).strip()).strip().lower()
        if noun and len(noun.split()) <= 5 and _is_thing(noun, cset) \
                and not re.match(r"(?:it|that|this|them|those|these)$", noun):
            return noun
    return None


def price_question(line: str, cset: dict[str, Any]) -> str | None:
    """The thing the line asks someone the price of, as a question or in the player's report of one ("I ask her how
    much a bread roll costs"); None when it asks no price or names no thing.

    The thing is read after the question word ("how much is/for/does", "what does/would", "what <a thing> costs",
    "the price of/for", "what do you charge for"), so the one asked ("the young woman", "the tapster", "her", "the
    man at the counter") is never part of it; with no question word, as before (``asked_price_thing``)."""
    text = _norm(line)
    if not text or not (asks_a_price(text) or _REPORTED_PRICE_ASK_RE.search(text)):
        return None
    found = _item_after_question(text, cset)
    if found:
        return found
    # No thing after the question word ("A coil of rope, please. How much?"): as before, but a phrase that runs
    # into the question word is the one asked, not a thing ("the young woman how much").
    found = asked_price_thing(text, cset)
    if found and re.search(r"\b(?:how|what|much)\b", found):
        return None
    return found


def person_object(after: str, people_here: list[dict[str, Any]] | None) -> bool:
    """The verb's object is a person, not a thing: "grab Alditha Oldfield @D by the collar", "grab @D by the arm",
    "take him by the shoulder" (staged-full 2026-11-22, fighting T38 filed a take of "oldfield"). A possessive
    ("take @A's knife") is a thing of theirs, not them."""
    head = after.lstrip()
    if re.match(r"(?:@[A-Za-z]{1,3}|\[\[[A-Z]{1,3}\]\])(?!['’]s)(?![\w])", head):
        return True
    if re.match(r"(?:him|her|them|me)\s+(?:by|around|under|in|on|and|with)\b|(?:him|her|them)\s*[,.;!]?\s*$", head, re.I):
        return True
    m = re.match(r"(?:the\s+)?([A-Z][\w'’-]+)(?!['’]s)\b", head)
    if m:
        word = m.group(1).lower()
        return any(word in {w.lower() for w in _name_words(str((p or {}).get("name") or ""))} for p in people_here or [])
    return False


def _name_words(name: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-z][\w'’-]*", str(name or "")) if len(w) >= 3]


def _named_person(text_l: str, people: list[dict[str, Any]]) -> dict[str, Any] | None:
    hits: list[tuple[int, dict[str, Any], str]] = []
    for p in people:
        name = str(p.get("name") or "")
        words = _name_words(name)
        if not words:
            continue
        if name.lower() in text_l:
            hits.append((len(name), p, ""))
            continue
        for w in words:
            if re.search(r"(?<![\w'])" + re.escape(w.lower()) + r"(?![\w])", text_l):
                hits.append((len(w), p, w))
                break
    if not hits:
        return None
    # A whole name said beats one word of another's name ("Tilda, the wine merchant" is Tilda, not "Merchant 1":
    # staged-full8 2026-11-23, items T44); among the same kind of hit the longer wins.
    hits.sort(key=lambda h: (bool(h[2]), -h[0]))
    best, word = hits[0][1], hits[0][2]
    out = {"code": str(best.get("code") or "").upper(), "name": str(best.get("name") or ""), "kind": "npc"}
    if word:
        # Matched on one word of the name ("man" of "Man 1", "Tomas" of "Tomas Lambert"), not the whole name.
        out["matched_word"] = word
    return out


def described_person(text: str, word: str, cset: dict[str, Any]) -> str | None:
    """The line's own words for a person it describes by a kind word (stage 7, F-G2): "the man in the doorway"
    from "offer the man in the doorway three caps"; "the old woman at the stall". None when the word is not led
    by a determiner (a proper name: "pay Tomas twenty caps" keeps the roster name)."""
    if not word:
        return None
    stop = (r"(?:\d|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|hundred|for|to|from|with|and|"
            r"then|but|or|if|so|as|my|your|his|her|their|our|its|" + _ANY_VERB + r"|" + currency.coin_pattern(cset) + r")\b")
    pattern = re.compile(
        r"\b(?P<phrase>" + _DESCRIBED_DET + r"\s+(?:(?!" + stop + r")[a-z][\w'’-]*\s+){0,2}" + re.escape(word.lower()) +
        r"(?:\s+" + _DESCRIBED_PREP + r"\s+(?:" + _DESCRIBED_DET + r"\s+)?(?!" + stop + r")[a-z][\w'’-]*"
        r"(?:\s+(?!" + stop + r")[a-z][\w'’-]*)?)?)(?![\w'’-])",
        re.I,
    )
    m = pattern.search(str(text or ""))
    if not m:
        return None
    return _norm(m.group("phrase")).lower()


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
        before = _last_named_person(str(earlier or ""), people)
        if before:
            return {**before, "by": "pronoun"}
        if addressed and addressed.upper() in by_code:
            return person(addressed, "pronoun")
    return None


def _last_named_person(earlier: str, people: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The person named or coded last in the text before the clause ("thank Teresa, then walk to @E Bisi and
    pay ..." pays Bisi): the nearest mention wins, a code and a name alike."""
    low = earlier.lower()
    best: tuple[int, dict[str, Any]] | None = None
    for p in people:
        code = str(p.get("code") or "").upper()
        positions: list[int] = []
        if code:
            positions += [m.start() for m in re.finditer(r"(?:@|\[\[)" + re.escape(code) + r"(?:\]\])?(?![\w])", earlier, re.I)]
        name = str(p.get("name") or "")
        if name and name.lower() in low:
            positions.append(low.rfind(name.lower()))
        for w in _name_words(name):
            positions += [m.start() for m in re.finditer(r"(?<![\w'])" + re.escape(w.lower()) + r"(?![\w])", low)]
        if positions and (best is None or max(positions) > best[0]):
            best = (max(positions), {"code": code, "name": name, "kind": "npc"})
    return best[1] if best else None


# ---------------------------------------------------------------------------
# Candidates by keyword
# ---------------------------------------------------------------------------


# A verb split from its particle (staged-full3 2026-11-22: items T41 "I set the small belt knife !I9 down on the
# counter" did nothing; items T17 / skills T19 "put my linen shirt back on" was read as a give): the particle is
# put back beside its verb, so the one verb class reads it ("set down the small belt knife !I9 on the counter").
_SPLIT_DOWN_RE = re.compile(r"\b(set|setting|put|putting|lay|laying|place|placing)\s+((?:(?!down\b|on\b|in\b|into\b)"
                            r"[\w!@'\u2019\[\]-]+\s+){1,6}?)down\b", re.I)
# "on" may be followed by where it is worn: "put my leather boots !I1 back on my feet" (staged-full7 2026-11-23,
# items T26 filed nothing). Word list (a body part after "on my / your"), called that.
_WORN_ON = r"(?:my|your|his|her|their)\s+(?:feet|foot|head|hands?|back|shoulders?|body|legs?|arms?|wrists?|fingers?|neck|chest|waist|face|hips?)\b"
_SPLIT_ON_RE = re.compile(r"\b(put|putting|pull|pulling|slip|slipping|strap|strapping|buckle|buckling)\s+"
                          r"((?:(?!on\b|in\b|into\b|down\b)[\w!@'\u2019\[\]-]+\s+){1,6}?)(?:back\s+)?on\b"
                          r"(?=\s*(?:again\b|[.,;!?]|and\b|$|" + _WORN_ON + r"))", re.I)
# "use it up", "use the compress up": the particle beside its verb ("use up it"), read as a consume (items T40).
_SPLIT_UP_RE = re.compile(r"\b(use|using)\s+((?:(?!up\b)[\w!@'\u2019\[\]-]+\s+){1,6}?)up\b"
                          r"(?=\s*(?:[.,;!?]|and\b|then\b|$))", re.I)


def _join_particles(text: str) -> str:
    out = _SPLIT_DOWN_RE.sub(lambda m: f"{m.group(1)} down {m.group(2)}", text)
    out = _SPLIT_UP_RE.sub(lambda m: f"{m.group(1)} up {m.group(2).rstrip()} ", out)
    return _SPLIT_ON_RE.sub(lambda m: f"{m.group(1)} on {m.group(2).rstrip()} ", out)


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
        pos = start + len(part)
        taken_back = _RETRACT_RE.match(part)
        if taken_back:
            # "..., no wait, I sell him the radio": the clause before is taken back (stage 5).
            if out:
                out.pop()
            part = part[taken_back.end():]
            start += taken_back.end()
            if not part.strip():
                continue
        out.append((start, part.strip()))
    return out


# The doer of a clause's verb, read back from the verb (staged-full9 2026-11-23, items T14: '"You sell honest bread,
# Rosalind."' was settled as the player selling the loaf). Grammar: the nearest subject before the verb, past any
# adverbs and helping verbs. "I" / "we" (and "let me") are the player; "you", "he", "she", "they", a person here by
# name or code are someone else; a noun before a helping verb ("the woman will give") is someone else too. No subject
# at all (an imperative, a clause after "and") is left as it was.
_PLAYER_SUBJECTS = {"i", "we", "me", "us"}
_OTHER_SUBJECTS = {"you", "he", "she", "they", "it", "ye", "y'all", "thou"}
_HELPING = {"will", "would", "can", "could", "shall", "should", "may", "might", "must", "do", "does", "did", "gonna"}
_SOFT_WORDS = {"please", "kindly", "gladly", "then", "also", "just", "now", "still", "really", "already", "always",
               "first", "soon", "not", "never", "even", "only", "too", "simply"}


def other_doer(before: str, people_here: list[dict[str, Any]] | None = None) -> str | None:
    """The word naming someone other than the player as the doer of the verb right after ``before`` (the clause's
    words before the verb), else None (the player, or no subject at all)."""
    words = re.findall(r"@[A-Za-z]{1,3}\b|\[\[[A-Z]{1,3}\]\]|[A-Za-z][\w'’]*", str(before or ""))
    names = {w.lower() for p in people_here or [] for w in _name_words(str((p or {}).get("name") or ""))}
    helped = False
    for raw in reversed(words):
        word = raw.lower().replace("’", "'")
        base, _, tail = word.partition("'")
        if tail in ("ll", "d", "re", "ve", "s", "m") and base in _PLAYER_SUBJECTS | _OTHER_SUBJECTS | {"let"}:
            # "I'll", "you'd", "they're", "let's": the subject with its helping verb.
            helped = True
            word = base if base != "let" else "we"
        if word in _PLAYER_SUBJECTS:
            return None
        if word in _OTHER_SUBJECTS or raw.startswith(("@", "[[")) or word in names:
            return raw
        if word in _HELPING:
            helped = True
            continue
        if word in _SOFT_WORDS or (word.endswith("ly") and len(word) > 4):
            continue
        # Anything else ends the look-back: a noun before a helping verb is the doer ("the woman will give"); any
        # other word ("to", "and", a verb of the player's) leaves the clause as it was.
        if helped and word not in {"to", "and", "or", "but", "if", "so", "that", "when", "as", "then", "let"}:
            return raw
        return None
    return None


def _stray_name(after: str, people_here: list[dict[str, Any]] | None, inventory_rows: list[dict[str, Any]] | None,
                cset: dict[str, Any]) -> str | None:
    """A proper name in the clause's object place that is nobody here, no held thing and no coin word ("pay
    Bisi twenty caps" with no Bisi on the roster): the line names someone the engine has no row for, so the
    clause must not bind to the one addressed. None when no such name."""
    known: set[str] = set()
    for p in people_here or []:
        known.update(w.lower() for w in _name_words(str((p or {}).get("name") or "")))
    for row in inventory_rows or []:
        known.update(w.lower() for w in _name_words(str((row or {}).get("name") or "")))
    known.update(w.lower() for w in currency.coin_words(cset))
    for pattern in _OBJECT_NAME_RES:
        for m in pattern.finditer(after):
            word = m.group("name")
            if word in _NOT_A_NAME or word.lower() in known or word.lower() in _NUMBER_WORDS:
                continue
            return word.rstrip("'’s") if word.endswith(("'s", "’s")) else word
    return None


def _referent(earlier: str, other: dict[str, Any] | None, npc_holdings: dict[str, list[str]] | None,
              open_offers: list[dict[str, Any]] | None, cset: dict[str, Any]) -> str | None:
    """What "it" stands for in "offer her thirty caps for it": the thing the line priced earlier ("what she
    wants for the device"), else a holding of that person the line names (or their only one), else the
    newest open offer with them. None when nothing binds."""
    things = [_norm(m.group("noun")).lower() for m in _FOR_THING_RE.finditer(str(earlier or ""))]
    things = [t for t in things if _is_thing(t, cset)]
    if things:
        return things[-1]
    # The thing the line asked them for ("Sell me a tin of boot wax"): the request names what the sum is for.
    for m in reversed(list(_ASKED_FOR_RE.finditer(str(earlier or "")))):
        asked = noun_after(re.split(r"[,;.?!\"“”]", m.group("rest"))[0], cset)
        if asked:
            return asked[0]
    code = str((other or {}).get("code") or "").upper()
    held = [str(h) for h in (npc_holdings or {}).get(code, []) if h]
    low = str(earlier or "").lower()
    named = [h for h in held if _mentions(low, h.lower())]
    if named:
        return max(named, key=len)
    if len(held) == 1:
        return held[0]
    for offer in open_offers or []:
        if not isinstance(offer, dict) or offer.get("status") not in ("offered", "countered"):
            continue
        if code and str(offer.get("seller_code") or "").upper() not in ("", code):
            continue
        name = str(offer.get("item_name") or "").strip().lower()
        if name:
            return name
    return None


def _priced_offer_of(other: dict[str, Any] | None, open_offers: list[dict[str, Any]] | None,
                     line: str, cset: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The open, priced offer a pay with no sum answers: {"name", "price", "id"} or None. Offers by the one paid
    (any seller when nobody is named); one whose thing the line names wins, else the newest; a gift (no price) never.
    A line that names another thing than every offer's binds none (staged-full5 2026-11-23, items T42: "How much
    for one apple? ... I will pay it" was bound to the clay cup's offer)."""
    code = str((other or {}).get("code") or "").upper()
    low = str(line or "").lower()
    priced: list[dict[str, Any]] = []
    for offer in open_offers or []:
        if not isinstance(offer, dict) or offer.get("status") not in ("offered", "countered"):
            continue
        if str(offer.get("kind") or "buy") != "buy":
            continue
        price = int(offer.get("counter_price") or 0) if offer.get("status") == "countered" else 0
        price = price or int(offer.get("total_price") or 0)
        if price <= 0:
            continue
        seller = str(offer.get("seller_code") or "").upper()
        if code and seller and seller != code:
            continue
        name = str(offer.get("item_name") or "").strip()
        if name:
            priced.append({"name": name, "price": price, "id": int(offer.get("id") or 0)})
    if not priced:
        return None
    named = [p for p in priced if _mentions(low, p["name"].lower())]
    if not named and cset is not None:
        other_thing = asked_price_thing(str(line or ""), cset) or thing_for(str(line or ""), cset)
        if other_thing:
            return None
    pool = named or priced
    return max(pool, key=lambda p: p["id"])


def shown_line(line: str, people_here: list[dict[str, Any]] | None, inventory_rows: list[dict[str, Any]] | None) -> str:
    """The line as an ask shows it: every ``@B`` / ``[[B]]`` is the roster name the engine resolved, every
    ``!I6`` / ``[[I6]]`` the held row's name, so the question and the line agree (stage 5, F-G). A code that
    follows its own name ("Tomas [[B]]") is dropped, not doubled; a code nobody holds is left to
    interpreter.plain."""
    text = str(line or "")
    names: dict[str, str] = {}
    for p in people_here or []:
        code = str((p or {}).get("code") or "").strip().upper()
        if code and str((p or {}).get("name") or "").strip():
            names[code] = str(p["name"]).strip()
    items: dict[str, str] = {}
    for row in inventory_rows or []:
        code = str((row or {}).get("code") or "").strip().upper()
        if code and str((row or {}).get("name") or "").strip():
            items[code] = str(row["name"]).strip()

    def swap(m: re.Match[str], table: dict[str, str]) -> str:
        name = table.get(m.group("code").upper())
        if not name:
            return m.group(0)
        before = m.string[:m.start()].rstrip().lower()
        words = [w.lower() for w in _name_words(name)]
        if before.endswith(name.lower()) or any(before.endswith(w) for w in words):
            return ""
        return m.group("gap") + name

    text = _SHOWN_NPC_RE.sub(lambda m: swap(m, names), text)
    text = _SHOWN_ITEM_RE.sub(lambda m: swap(m, items), text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def answer_text(line: str) -> str:
    """The clauses of the line that commit: no question, no "I ask whether", no denied clause. What
    trade.answer_from_line reads, so "I ask if she will buy it for eight caps" answers no offer."""
    from app.prose_state import strip_negated_clauses

    text = strip_negated_clauses(_norm(line))
    kept: list[str] = []
    for _start, clause in _clauses(text):
        if _QUESTION_RE.search(clause) or _ASKED_RE.search(clause):
            continue
        kept.append(clause)
    return ". ".join(kept)


def _coin_take(after: str, cset: dict[str, Any], holdings_here: list[dict[str, Any]] | None) -> tuple[dict[str, Any], int] | None:
    """A take of coin lying here: the holding named by the coin's word, the count the clause states or the
    whole pile. None when no coin holding is here or the clause names no coin."""
    if not holdings_here:
        return None
    coins = [h for h in holdings_here if isinstance(h, dict)
             and clerk.is_coin_name(str(h.get("item_name") or h.get("name") or ""), cset)]
    if not coins:
        return None
    sums = amounts_in(after, cset)
    coin_re = re.compile(r"\b(?:" + currency.coin_pattern(cset) + r")|\b(?:coins?|coinage|change|money|cash)\b", re.I)
    if not coin_re.search(after):
        return None
    row = coins[0]
    name = str(row.get("item_name") or row.get("name") or "")
    held = max(1, int(row.get("qty") or 1))
    if sums:
        # "the six caps": the count of the coin the holding is; capped at the pile.
        denom = currency.denomination(cset, name.lower())
        value = max(1, int((denom or {}).get("value") or 1))
        return {"name": name, "code": None}, max(1, min(held, sums[0] // value))
    return {"name": name, "code": None}, held


def _form(act: str, item: dict[str, Any] | None, qty: int, other: dict[str, Any] | None, amount: int | None,
          by: str, clause: str, other_words: str | None = None) -> dict[str, Any]:
    out = {
        "act": act,
        "item": {"name": item["name"], "code": item.get("code"), "qty": max(1, int(qty))} if item else None,
        "other": (other or {}).get("code"),
        "other_name": (other or {}).get("name") or "",
        "amount": int(amount) if (amount and act in ("buy", "sell", "pay")) else None,
        "by": by,
        "clause": clause,
    }
    if other_words:
        out["other_words"] = other_words
    return out


def candidates(line: str, *, inventory_rows: list[dict[str, Any]], people_here: list[dict[str, Any]],
               cset: dict[str, Any], addressed: str | None = None,
               holdings_here: list[dict[str, Any]] | None = None,
               npc_holdings: dict[str, list[str]] | None = None,
               open_offers: list[dict[str, Any]] | None = None,
               report: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The moves the line's words commit to, by keyword and record only (no model). Each:
    {act, item: {name, code, qty} | None, other: code | None, other_name, amount, by: code|name, clause}.
    ``holdings_here`` (the place's holdings rows) lets a take of coin found name the coin holding;
    ``npc_holdings`` (code -> the names a person here holds) and ``open_offers`` bind "for it" (stage 5).
    ``report["dropped"]`` says why a clause built nothing when the engine decided it (never the model)."""
    from app.prose_state import strip_negated_clauses

    raw = _norm(line)
    if not raw:
        return []
    text = _join_particles(strip_negated_clauses(raw))
    line_amounts = amounts_in(text, cset)
    line_sum = line_amounts[0] if len(line_amounts) == 1 else None
    out: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    dropped: list[dict[str, Any]] = report.setdefault("dropped", []) if isinstance(report, dict) else []
    previous = ""
    last_held: dict[str, Any] | None = None
    # The sentences that end in "?": the clause split drops the mark, so a clause is a question by the sentence
    # it sits in ('"... and what does it pay?" I ask': staged-full7 2026-11-23, persist T5 read "pay" and bought
    # the job's letters). A question with no sum of the player's commits to nothing; one that states a sum ("Will you
    # take 5 silver for it?") is a bid and is read as one (round 6's rule: asks a price AND states no sum, no buy).
    questions = [(q.start(), q.end()) for q in re.finditer(r"[^.!?\n]*\?", text)
                 if not amounts_in(q.group(0), cset)]
    for start, clause in _clauses(text):
        if _QUESTION_RE.search(clause) or any(a <= start < b for a, b in questions):
            previous = clause
            continue
        first_of_clause = len(out)
        # The held thing a clause names is what a later "it" means, whether or not its verb is one of the clerk's
        # ("I buckle the fine blade onto my belt and wear it": staged-full4 2026-11-23, factions T11).
        clause_held = held_item_in(clause, inventory_rows)
        # A clause with no verb of its own, or led by "here are / take these": the sum is handed over.
        handed = _handed_sum(clause, previous, cset) if (_HANDED_RE.match(clause) or not _VERB_RE.search(clause)) else None
        previous = clause
        if handed:
            # "Deal. Here are twenty caps for my father's multimeter, @A": a sum handed over for a thing is
            # a buy of it at that sum from the one named in the line, else who holds it (stage 8, F-AE).
            amount = amounts_in(clause, cset)[0]
            named = other_in(clause, people_here, earlier=text[:start], addressed=addressed)
            if named is None or named.get("kind") == "place":
                named = other_in(text, people_here, earlier="", addressed=addressed)
            if named is not None and named.get("kind") == "place":
                named = None
            spoken_to = other_in("them", people_here, earlier=text[:start], addressed=addressed)
            if spoken_to is not None and spoken_to.get("kind") == "place":
                spoken_to = None
            wanted = thing_for(handed, cset)
            if not wanted and _FOR_PRONOUN_RE.search(handed):
                wanted = _referent(text[:start], named or spoken_to, npc_holdings, open_offers, cset)
            if not wanted:
                dropped.append({"act": "buy", "phrase": clause, "why": "a sum handed over for nothing named"})
                continue
            # The one the line names, else the one on record as holding the thing, else the one spoken to.
            other = named or _holder_of(wanted, people_here, npc_holdings) or spoken_to
            form = _form("buy", {"name": wanted, "code": None}, 1, other, amount,
                         "code" if (other or {}).get("by") == "code" else "name", clause)
            key = (form["act"], (form["item"] or {}).get("name"), form["other"], form["amount"])
            if key not in seen:
                seen.add(key)
                out.append(form)
                if len(out) >= MAX_CANDIDATES:
                    return out
            continue
        for m in _VERB_RE.finditer(clause):
            act = next(k for k, v in m.groupdict().items() if v)
            before = clause[:m.start()]
            after = clause[m.end():]
            if _ASKED_RE.search(before):
                continue  # asked for or wondered about, not done
            doer = other_doer(before, people_here)
            if doer and not (act == "take" and amounts_in(clause, cset)):
                # '"You sell honest bread, Rosalind."': the verb is the one spoken to's (or another's), and commits the
                # player to nothing (staged-full9 2026-11-23, items T14). "Will you take five silver for it?" is the
                # player's own bid: the coin taken is the player's, so a take of a sum stands.
                dropped.append({"act": act, "phrase": clause, "why": f"another's act: the doer is {doer}"})
                continue
            if _WANT_RE.search(before) and not amounts_in(clause, cset):
                # "I'd like to buy a billhook", "Let me take the heavy end": a wish or a request with no sum
                # is no move (staged-full 2026-11-22, skills T10 / T2). With a sum it is a bid and stands.
                dropped.append({"act": act, "phrase": clause, "why": "wanted or asked leave for, not done"})
                continue
            if _NOUN_USE_RE.search(before) or _TO_VERB_RE.match(after):
                continue  # "in your hand", "the offer"; "offer to sell" (the inner verb is the act)
            if act in ("give", "sell", "pay") and _ME_RE.search(after[:14]):
                continue  # "give me", "sell me": the other side's act
            is_offer = m.group(0).lower().startswith("offer")
            clause_amounts = amounts_in(clause, cset)
            if act == "give" and clause_amounts and _TO_BUY_RE.search(after):
                # "offer @A ten caps to buy back my multimeter": the one buy is the inner verb's (F-AB).
                continue
            # The line's one sum stands in only when the clause names no number of its own
            # ("hand them to Bisi"; not "pay 50 of it today" after "I owe 200 caps").
            amount = clause_amounts[0] if clause_amounts else (line_sum if not re.search(r"\d", clause) else None)
            held = held_item_in(clause, inventory_rows)
            other = other_in(clause, people_here, earlier=text[:start + m.start()], addressed=addressed)
            if other is not None and other.get("kind") == "place" and act != "take":
                other = None
            if other is None and act in ("give", "sell", "buy", "pay"):
                stray = _stray_name(after, people_here, inventory_rows, cset)
                if stray:
                    # "I pay Bisi twenty caps" with no Bisi here: never bound to the one addressed (stage 5).
                    dropped.append({"act": act, "phrase": clause, "why": f"clerk_name_unknown: {stray} is nobody here"})
                    continue
                # Coin or goods with nobody named in the clause go to the one the line is to
                # ("I ask @J to sell me a pipe ...; I offer ten caps").
                other = other_in("them", people_here, earlier=text[:start + m.start()], addressed=addressed)
                if other is not None and other.get("kind") == "place":
                    other = None
            item: dict[str, Any] | None = None
            qty = 1
            by = "name"
            if act == "take" and (_TAKE_OFF_RE.match(after) or (held and re.search(r"\boff\s*$", after, re.I))):
                # "take off my boots": worn gear taken off is the equipment's business, never a take from the place
                # (staged-full 2026-11-22, items T15). A "drop them" after it names the same thing.
                if held:
                    last_held = held
                dropped.append({"act": "take", "phrase": clause, "why": "taken off, not taken"})
                continue
            if act == "take" and held and (_TAKE_OUT_RE.match(after) or _FROM_OWN_RE.search(after)):
                # "take out my multimeter": a held thing brought out is in hand (stage 7, F-P); so is "take the
                # lemon out of my pack" (staged-full 2026-11-22, items T8).
                act = "use"
            elif act == "take" and not held and _FROM_OWN_RE.search(after):
                # "take the small loaf out of my pack" with no row of that name: it is the player's own thing or
                # nothing, never a take from the place (staged-full3 2026-11-22, items T8/T9 granted a second loaf).
                dropped.append({"act": "take", "phrase": clause, "why": "out of the player's own pack, not from here"})
                continue
            if act in ("consume", "drop") and not held and last_held is not None and _IT_RE.match(after):
                # "... and eat it": the held thing the line named before.
                held = last_held
            if act == "use" and not held and _IT_RE.match(after):
                # "pick my boots up and put them back on": the thing the line took before (items T16).
                took = next((f for f in reversed(out) if f.get("act") in ("take", "buy") and f.get("item")), None)
                if took is not None:
                    held = {"name": str(took["item"].get("name") or ""), "code": took["item"].get("code"), "by": "name"}
                elif last_held is not None:
                    held = last_held
            if act == "give":
                wanted = thing_for(after, cset) if clause_amounts else None
                if not wanted and clause_amounts and _FOR_PRONOUN_RE.search(after):
                    # "offer her thirty caps for it": the thing the line priced earlier, or one on record.
                    wanted = _referent(text[:start + m.start()], other, npc_holdings, open_offers, cset)
                    if not wanted:
                        dropped.append({"act": "buy", "phrase": clause, "why": "nothing to bind 'it' to"})
                        continue
                if wanted:
                    # "offer her five caps for the board": a sum for a thing is a purchase of it.
                    act, item = "buy", {"name": wanted, "code": None}
                elif held:
                    item, by = held, held["by"]
                    if amount:
                        act = "sell"
                elif amount:
                    if is_offer:
                        # "offer thirty caps" names no thing: an offer is never a payment (stage 5, F-H).
                        dropped.append({"act": "pay", "phrase": clause, "why": "an offer with no thing named is no payment"})
                        continue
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
                elif clause_amounts and service_after(after, people_here):
                    # "buy a room for the night for 2 silver": a service at a sum is a payment (census run 12, T14).
                    act = "pay"
                else:
                    continue
            elif act == "pay":
                if not amount:
                    # "I pay @B the price he asked", "pay him" after naming the knife (staged-full3 2026-11-22,
                    # factions T10, map T7, magic T7): the sum is the one that person's open offer holds, and the
                    # pay is the buy of its thing at that price. Nothing priced on record: nothing to pay.
                    bound = _priced_offer_of(other, open_offers, text, cset)
                    open_thing = thing_for(after, cset) if bound is None and other is not None else None
                    if bound is not None:
                        act, item, amount = "buy", {"name": bound["name"], "code": None}, bound["price"]
                        dropped.append({"act": "pay", "phrase": clause,
                                        "why": f"a pay with no sum is the buy of the {bound['name']} at its offer"})
                    elif open_thing:
                        # "I pay @A the price she named for the loaf of bread" with no offer on record: the buy of the
                        # loaf from her with the sum still open; the engine fills it from what she said (world.
                        # _clerk_spoken_price) or refuses it (staged-full6 2026-11-23, factions T7: only the take was
                        # built, and the loaf came as a find lying here).
                        act, item, amount = "buy", {"name": open_thing, "code": None}, None
                        dropped.append({"act": "pay", "phrase": clause,
                                        "why": f"a pay with no sum for the {open_thing} is its buy, the sum still open"})
                    else:
                        continue
                # "I pay @H three silver for the belt knife": a sum for a thing is a purchase of it, whatever the
                # verb (staged-full 2026-11-18, map T10 / items T30 / magic T5: a bare pay took the coin and the
                # thing never came). A debt, a fee, a service or an insult (_NOT_A_THING) stays a payment.
                wanted = thing_for(after, cset) if clause_amounts else None
                if not wanted and clause_amounts and _FOR_PRONOUN_RE.search(after):
                    # "pay him twenty for it": the thing the line asked for or priced, else one on record.
                    wanted = _referent(text[:start + m.start()], other, npc_holdings, open_offers, cset)
                if wanted:
                    act, item = "buy", {"name": wanted, "code": None}
            elif act == "take":
                if person_object(after, people_here):
                    # A person gripped is no take of a thing (fighting T38).
                    dropped.append({"act": "take", "phrase": clause, "why": "a person, not a thing"})
                    continue
                noun = noun_after(after, cset, people_here)
                coin = _coin_take(after, cset, holdings_here) if not noun else None
                if noun:
                    item, qty = {"name": noun[0], "code": None}, noun[1]
                elif coin:
                    # "I pick up the six caps": the coin the scene reader filed as lying here (stage 4).
                    item, qty = coin
                    by = "coin"
                elif held and held["by"] == "code":
                    item, by = held, "code"
                elif clause_amounts and service_after(after, people_here):
                    # "I'll take the room for two silver." (census run 12, T14, after the keeper named two silver): a
                    # venue's service taken at a sum is paid for, never a thing taken; the clause's sum goes to the
                    # one the line is to (the venue's keeper, world._clerk_census_keeper_payee).
                    act = "pay"
                else:
                    continue  # "take it": nothing on record to take
                if act == "pay":
                    pass
                elif clause_amounts and re.search(r"\bfor\s+(?:" + _DETERMINER + r"\s+)?(?:\$|\w+\s+" + currency.coin_pattern(cset) + ")", after, re.I):
                    act = "buy"  # "take it for 4 gold": a purchase at that price
                else:
                    amount = None
            elif act in ("use", "drop", "consume"):
                if not held and act == "drop":
                    # "I drop a gold ring on the ground" with no ring on record: the clerk refuses it
                    # (clerk_not_held) and the refusal is shown, as for a give (staged-full4 2026-11-23, items
                    # T31 / T43: the drop was narrated as done).
                    noun = noun_after(after, cset, people_here)
                    if not noun:
                        continue
                    item, qty = {"name": noun[0], "code": None}, noun[1]
                    amount = None
                    other = None
                elif not held:
                    continue
                else:
                    item, by = held, held["by"]
                    own = noun_after(after, cset, people_here) if held["by"] != "code" else None
                    low_after = after.lower()
                    at_own = low_after.find(own[0].lower()) if own else -1
                    at_held = low_after.find(str(held.get("name") or "").lower()) if own else -1
                    if own and not _IT_RE.match(after) and not _same_thing(own[0], str(held.get("name") or "")) \
                            and 0 <= at_own < at_held:
                        # The verb's own object decides, never another held thing named later in the clause ("I use
                        # the whetstone to scrape the mud from my worn boots" used the boots: staged-full6
                        # 2026-11-23, items T29). Nothing of that name held: the clerk refuses it (clerk_not_held).
                        own_row = held_item_in(own[0], inventory_rows)
                        if own_row is not None:
                            item, by = own_row, own_row["by"]
                        else:
                            item, qty, by = {"name": own[0], "code": None}, own[1], "name"
                amount = None
                other = None
                if act == "consume" and _PART_EATEN_RE.search(clause):
                    # "eat one half", "a bite of the loaf": part of one thing is eaten and the thing is kept, in
                    # hand (staged-full5 2026-11-23, factions T13: half a loaf used up the whole loaf).
                    act = "use"
                    dropped.append({"act": "consume", "phrase": clause, "why": "part eaten: the thing is kept"})
            if other is not None and other.get("kind") == "place" and act != "take":
                other = None
            if other is None and act in ("give", "sell", "buy", "pay"):
                # Coin or goods with nobody named in the clause go to the one the line is to
                # ("I ask @J to sell me a pipe ...; I offer ten caps").
                other = other_in("them", people_here, earlier=text[:start + m.start()], addressed=addressed)
                if other is not None and other.get("kind") == "place":
                    other = None
            # Nobody named in the whole line: the engine chose the other side (the one addressed), so the ask
            # does not name them (census run 5, T5: "I buy a bread roll for 2 copper" was asked as "buy a bread
            # roll from Amabilia Draper" and the 8B said no, the line never naming her).
            unsaid = other is not None and other.get("kind") == "npc" and not _named_person(text.lower(), [other]) \
                and not _NPC_CODE_RE.search(text)
            if other is not None and other.get("by") == "code":
                by = "code"
            other_words = None
            if other is not None and other.get("by") == "name" and other.get("matched_word"):
                # Bound by a kind word to a row the line never named ("the man in the doorway" -> Man 1): the
                # ask uses the line's own words for them (stage 7, F-G2).
                other_words = described_person(clause, str(other["matched_word"]), cset)
            form = _form(act, item, qty, other, amount, by, clause, other_words)
            if unsaid:
                form["other_unsaid"] = True
            if act in _SELF_ACTS and held and item and _OWN_LEAD_RE.fullmatch(before):
                # The clause is the player's own verb on a held thing ("I drink the cup of water", "... and use it
                # up"): an act by grammar, no ask (the attack line's pattern; staged-full7 2026-11-23, items T6: the
                # ask said no and the cup was never drunk). Only an unclear clause is asked.
                form["grammar"] = True
            if held:
                last_held = held
            key = (form["act"], (form["item"] or {}).get("name"), form["other"], form["amount"])
            if key in seen:
                continue
            seen.add(key)
            out.append(form)
            if len(out) >= MAX_CANDIDATES:
                return out
        # A clause moves a thing one way: a sell and a buy of the same thing from one clause is the
        # verb read twice ("offer ... to buy back"), and the first stands (F-AB).
        for later in list(out[first_of_clause + 1:]):
            twin = next((f for f in out[first_of_clause:out.index(later)]
                         if {f["act"], later["act"]} == {"buy", "sell"} and f.get("item") and later.get("item")
                         and _same_thing(str(f["item"]["name"]), str(later["item"]["name"]))), None)
            if twin is not None:
                dropped.append({"act": later["act"], "phrase": clause,
                                "why": f"one clause moves the {later['item']['name']} one way: the {twin['act']} stands"})
                out.remove(later)
        if clause_held:
            last_held = clause_held
    return out


def _handed_sum(clause: str, previous: str, cset: dict[str, Any]) -> str | None:
    """The body of a clause that hands a sum over for a thing with no verb of its own ("Here are twenty caps
    for the multimeter", "take these ten caps for it", or "twenty caps for the knife" right after "Deal" /
    "Done" / "Fine"): the text from the sum on, or None (stage 8, F-AE)."""
    led = _HANDED_RE.match(clause)
    if not led and not (previous and _ACCEPT_LEAD_RE.match(previous)):
        return None
    body = clause[led.end():] if led else clause
    # The body begins with the sum itself ("twenty caps for ...", "$20 for ..."): "take the board for five caps"
    # is a take, left to the verb loop.
    lead = len(body) - len(body.lstrip())
    if _MONEY_CMD_RE.match(body.lstrip()) is None:
        try:
            found = currency.parse_all_amounts(body, cset)
        except Exception:
            found = []
        if not found or int((found[0].get("span") or [-1])[0]) != lead:
            return None
    if not _FOR_THING_RE.search(body) and not _FOR_PRONOUN_RE.search(body):
        return None
    return body


def _holder_of(wanted: str, people_here: list[dict[str, Any]], npc_holdings: dict[str, list[str]] | None) -> dict[str, Any] | None:
    """The one person here on record as holding the thing, or None (nobody, or more than one)."""
    found: list[dict[str, Any]] = []
    for code, names in (npc_holdings or {}).items():
        if any(_same_thing(wanted, str(n)) for n in names or []):
            row = next((p for p in people_here or [] if str((p or {}).get("code") or "").upper() == str(code).upper()), {})
            found.append({"code": str(code).upper(), "name": str(row.get("name") or ""), "kind": "npc", "by": "holding"})
    return found[0] if len(found) == 1 else None


# ---------------------------------------------------------------------------
# The ask: one yes/no per candidate
# ---------------------------------------------------------------------------


def act_phrase(form: dict[str, Any], cset: dict[str, Any]) -> str:
    """The plain words of the ask: "hand the circuit board to Rosa", "pay Bisi 20 caps", "take the valve"."""
    item = (form.get("item") or {}).get("name") or ""
    other = "" if form.get("other_unsaid") else (form.get("other_words") or form.get("other_name") or "")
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
    if act == "consume":
        return f"eat, drink or use up the {item}"
    return f"drop the {item}"


def ask_commits(line: str, phrase: str) -> str:
    return f"Read this.\n\n{line}\n\nDoes the player {phrase} in this line? Answer yes or no."


def offer_answer(line: str, open_offers: list[dict[str, Any]] | None, cset: dict[str, Any]) -> dict[str, Any] | None:
    """The open offer the line answers (trade.answer_from_line over the committing clauses), or None. The
    answer carries the offer row as "offer"."""
    from app import trade

    rows = [o for o in open_offers or [] if isinstance(o, dict) and o.get("status") in trade.OPEN_STATES]
    if not rows:
        return None
    text = answer_text(line)
    if not text:
        return None
    from app.clerk import _offer_price

    # The open offer whose price is the sum the line states is the one it answers (staged-full 2026-11-22,
    # magic T10: "I pay her $40000" settled an offer at 3 silver beside the 4 gold counter).
    stated = set(amounts_in(text, cset))
    if stated:
        # A thing held out at no price is a gift; a line that pays a sum answers a priced offer, never the gift
        # (staged-full3 2026-11-22, factions T11 bought the 'weapon' gift for no copper beside a 5-silver knife).
        rows = [o for o in rows if int(_offer_price(o)) > 0]
        if not rows:
            return None
    exact = [o for o in rows if stated and int(_offer_price(o)) in stated]
    answer = trade.answer_from_line(exact, text, cset=cset) if exact else None
    if not answer:
        answer = trade.answer_from_line(rows, text, cset=cset)
    if not answer:
        return None
    offer = next((o for o in rows if int(o.get("id") or 0) == int(answer.get("offer_id") or 0)), None)
    if offer is None:
        return None
    return {**answer, "offer": offer}


def _same_thing(a: str, b: str) -> bool:
    """Two item names for one thing, by the engine's matcher either way ("board" and "circuit board")."""
    a_l, b_l = a.lower().strip(), b.lower().strip()
    if not a_l or not b_l:
        return False
    return a_l == b_l or _mentions(a_l, b_l) or _mentions(b_l, a_l)


# "I'll take the waterskin at your price, two gold." before "I pay @G two gold for the waterskin": the take names
# the purchase it is, so it is the buy's even before it (staged-full4 2026-11-23, map T15 granted two waterskins).
# A phrasing-level rule, kept narrow: only a take whose own clause says "at <someone's / the> price".
_AT_PRICE_RE = re.compile(r"\bat\s+(?:your|his|her|their|that|the|this|my)\s+(?:asking\s+)?price\b", re.I)
# The player's own quoted words ('"Then I'll take one loaf," I say ... and I pay her the price she named'): a take said
# aloud beside a buy of the same thing is the buyer's word for that buy, never a second move.
_SPOKEN_CLAUSE_RE = re.compile(r"^\s*[\"“‘]")
# Part of one thing eaten or drunk: "one half", "a bite of", "some of", "a sip of", "half the loaf".
_PART_EATEN_RE = re.compile(r"\b(?:half|halves|a\s+(?:bite|piece|slice|sip|swig|mouthful|corner|chunk|morsel|bit)\s+"
                            r"(?:of|from)|a\s+[a-z]+ful\s+(?:of|from)|some\s+of|part\s+of|(?:a\s+)?little\s+of|nibble|nibbles|nibbling|sip|sips|sipping)\b",
                            re.I)


def _one_transaction(found: list[dict[str, Any]], report: dict[str, Any]) -> list[dict[str, Any]]:
    """One line is one transaction (staged-full 2026-11-18, factions T10: '"Five silver it is." I pay him five
    silver and take the knife' bought the knife at five silver and paid five silver again). A bare payment to the
    one a purchase in the same line is from, at that purchase's price, is the purchase's price: it is dropped
    (``report["dropped"]`` says so). A payment of another sum (a tip, a debt) stands."""
    found = _pay_and_take(found, report)
    # "take the lemon out of my pack and eat it": bringing it out is part of using it up; the use up stands.
    eaten = [str(f["item"]["name"]) for f in found if f.get("act") == "consume" and f.get("item")]
    found = [f for f in found if not (f.get("act") == "use" and f.get("item")
                                      and any(_same_thing(str(f["item"]["name"]), e) for e in eaten))]
    # One buy line settles one buy of a thing from one seller (staged-full6 2026-11-23, map T15: two forms of the one
    # waterskin from Humphrey paid two gold twice). A later buy of the same thing from the same seller is dropped.
    single: list[dict[str, Any]] = []
    for form in found:
        if form.get("act") == "buy" and form.get("item") and any(
                b.get("act") == "buy" and b.get("item")
                and str(b.get("other") or "").upper() == str(form.get("other") or "").upper()
                and _same_thing(str(b["item"].get("name") or ""), str(form["item"].get("name") or ""))
                for b in single):
            report.setdefault("dropped", []).append({"act": "buy", "phrase": str(form.get("clause") or ""),
                                                     "why": "one transaction: the same thing bought once"})
            continue
        single.append(form)
    found = single
    # A buy with the sum still open (the engine fills it from what the seller said) still owns the take of its thing.
    buys = [f for f in found if f.get("act") == "buy" and (f.get("amount") or (f.get("other") and f.get("item")))]
    if not buys:
        return found
    kept: list[dict[str, Any]] = []
    for at, form in enumerate(found):
        if form.get("act") == "take" and form.get("item") and form.get("other") and form.get("by") != "coin" and any(
                b.get("item") and str(b.get("other") or "").upper() == str(form.get("other") or "").upper()
                and _same_thing(str(form["item"]["name"]), str(b["item"]["name"])) for b in buys):
            # "I pay @A 2 silver for one pouch of salt and take the pouch of salt from him": a take of the thing from the
            # very one it is bought from, before or after the buy, is that buy's hand-over: one transfer, never a second
            # move. When the buy is refused or left open (stock unknown, a counter), nothing is taken either: a take
            # from a person's holding is free only when they hold it out as a gift (staged-full10 2026-11-23, factions
            # T10: the buy was refused and the take applied, so the pouch came free).
            report.setdefault("dropped", []).append({
                "act": "take", "phrase": str(form.get("clause") or ""),
                "why": "one transfer: the thing taken from the seller is the thing bought from them",
            })
            continue
        if (form.get("act") == "take" and form.get("item") and not form.get("other") and form.get("by") != "coin"
                and any(b.get("item") and (_same_thing(str(form["item"]["name"]), str(b["item"]["name"]))
                                           or _mentions(str(b["item"]["name"]).lower(), str(form["item"]["name"]).lower())
                                           or _mentions(str(form["item"]["name"]).lower(), str(b["item"]["name"]).lower()))
                        for b in buys if found.index(b) < at or _AT_PRICE_RE.search(str(form.get("clause") or ""))
                        or _SPOKEN_CLAUSE_RE.match(str(form.get("clause") or "")))):
            # "pay him the price he asked and take the knife": taking what was bought, after buying it, is the buy's
            # hand-over, not a second move from the place (staged-full3 2026-11-22, factions T10-T11 took the knife
            # twice). A take before the buy ("I take the board and offer her five caps for it") stands.
            report.setdefault("dropped", []).append({
                "act": "take", "phrase": str(form.get("clause") or ""),
                "why": "one transaction: the thing taken is the thing bought",
            })
            continue
        if form.get("act") == "pay" and not form.get("item") and form.get("amount"):
            twin = next((b for b in buys if int(b.get("amount") or 0) == int(form["amount"])
                         and (not form.get("other") or not b.get("other")
                              or str(b["other"]).upper() == str(form["other"]).upper())), None)
            if twin is not None:
                report.setdefault("dropped", []).append({
                    "act": "pay", "phrase": str(form.get("clause") or ""),
                    "why": f"one transaction: the sum is the price of the {(twin.get('item') or {}).get('name') or 'purchase'}",
                })
                continue
        kept.append(form)
    return kept


def _pay_and_take(found: list[dict[str, Any]], report: dict[str, Any]) -> list[dict[str, Any]]:
    """A bare payment to someone and a take of a thing with no other owner named, in one line, are one purchase
    of that thing from them at that sum (staged-full 2026-11-22, skills T11: "I pay @D the 12 gold he asked and
    take the billhook" paid twelve gold and the take was refused, so the coin left and nothing came). Only when
    there is exactly one such pay and one such take; otherwise the forms stand as read."""
    pays = [f for f in found if f.get("act") == "pay" and not f.get("item") and f.get("amount") and f.get("other")]
    # A take from the very one paid ("I pay @A 2 silver and take the pouch from him") is the same purchase as a take
    # with no owner named (staged-full10 2026-11-23, factions T10).
    payee = str(pays[0].get("other") or "").upper() if len(pays) == 1 else ""
    takes = [f for f in found if f.get("act") == "take" and f.get("item") and f.get("by") != "coin"
             and (not f.get("other") or (payee and str(f.get("other") or "").upper() == payee))]
    if len(pays) != 1 or len(takes) != 1:
        return found
    pay, take = pays[0], takes[0]
    if any(f.get("act") == "buy" and f.get("item") and _same_thing(str(f["item"].get("name") or ""), str(take["item"]["name"]))
           for f in found):
        # The line buys that very thing in its own words ("I pay @B two gold for the simple waterskin and take the
        # waterskin"): the take is that buy's, never a second purchase (staged-full6 2026-11-23, map T15).
        return found
    if found.index(take) < found.index(pay) or _DEBT_WORDS_RE.search(str(pay.get("clause") or "")):
        # "I take the discs ... and pay forty caps toward my debt": the take came first and the coin is a debt's.
        return found
    buy = {**take, "act": "buy", "other": pay["other"], "other_name": pay.get("other_name") or "",
           "amount": int(pay["amount"]), "by": "code" if "code" in (pay.get("by"), take.get("by")) else "name",
           "clause": f"{pay.get('clause') or ''}; {take.get('clause') or ''}".strip("; ")}
    report.setdefault("dropped", []).append({
        "act": "pay", "phrase": str(pay.get("clause") or ""),
        "why": f"one transaction: the sum paid is the price of the {take['item']['name']} taken",
    })
    out: list[dict[str, Any]] = []
    for form in found:
        if form is pay:
            continue
        out.append(buy if form is take else form)
    return out


# A seller's sales words for a thing: praise first ("the finest fruit", "this fine treat", "a fine blade"), or a word
# for any kind of thing ("a treat", "the goods"). Such a name tells what is said of the thing, not what it is.
_PITCH_WORDS = {"finest", "fine", "best", "freshest", "fresh", "choicest", "choice", "lovely", "nice", "excellent",
                "prime", "quality", "tasty", "juicy", "sweet", "superb", "grand", "prized", "special", "perfect"}
_PITCH_HEADS = {"treat", "treats", "fruit", "fruits", "sample", "samples", "one", "ones", "thing", "things", "item",
                "items", "piece", "pieces", "ware", "wares", "goods", "produce", "offering", "offerings", "selection",
                "specimen", "specimens", "harvest", "harvests", "bargain", "deal"}


def pitch_name(name: str) -> bool:
    """Is this offer name the seller's sales words rather than the thing's own name (_PITCH_WORDS, _PITCH_HEADS)?"""
    words = _bare(str(name or "")).split()
    return bool(words) and (words[0] in _PITCH_WORDS or words[-1] in _PITCH_HEADS)


def _accept_form(offer: dict[str, Any], clause: str) -> dict[str, Any]:
    from app.clerk import _offer_price

    return {
        "act": str(offer.get("kind") or "buy"),
        "item": {"name": str(offer.get("item_name") or ""), "code": None, "qty": max(1, int(offer.get("quantity") or 1))},
        "other": str(offer.get("seller_code") or "").upper() or None,
        "other_name": str(offer.get("seller_name") or ""),
        "amount": int(_offer_price(offer)),
        "by": "offer",
        "clause": clause,
        "offer_id": int(offer.get("id") or 0),
    }


def requests_from_line(line: str, *, inventory_rows: list[dict[str, Any]], people_here: list[dict[str, Any]],
                       purse_units: int, cset: dict[str, Any], ask: Ask | None, report: dict[str, Any],
                       addressed: str | None = None, open_offers: list[dict[str, Any]] | None = None,
                       holdings_here: list[dict[str, Any]] | None = None,
                       npc_holdings: dict[str, list[str]] | None = None) -> list[dict[str, Any]]:
    """The clerk's forms for the player's line: an answer to an open offer first (stage 4), then candidates
    by keyword, one yes/no each, normalised with clerk.make_request (source "line", the line as evidence).
    ``report`` gets "candidates", "asks", "dropped", "capped", "unasked" (code-built forms kept without an
    ask), "labels" (one {phrase, other_name, by} per form returned, in order) and "answer" (the typed
    answer to an open offer, when there is one).

    ``open_offers`` are the open rows at the player's place with "seller_code" / "seller_name" added by
    the caller; an accept becomes that offer's form (``offer_id`` set). A decline or a haggle builds no
    form here: the record moves in clerk.answer_offer, called by the wiring. ``npc_holdings`` is
    code -> the names each person here holds (binds "for it", stage 5)."""
    from app.interpreter import _ask, plain, yes_no

    report.setdefault("asks", [])
    report.setdefault("dropped", [])
    report.setdefault("unasked", [])
    report["labels"] = []
    answer = offer_answer(line, open_offers, cset)
    found: list[dict[str, Any]] = []
    own = candidates(line, inventory_rows=inventory_rows, people_here=people_here, cset=cset, addressed=addressed,
                     holdings_here=holdings_here, npc_holdings=npc_holdings, open_offers=open_offers, report=report)
    shown = plain(shown_line(line, people_here, inventory_rows))
    if own and not amounts_in(line, cset) and asks_a_price(line):
        # A line that asks the other side's price and states no sum of its own commits to no sale or purchase: "I
        # have an otter pelt to sell. What will you give me for it? Name your price." sold the pelt at once at the
        # ledger's last price (staged-full10 2026-11-23, items T43). The answer is the scene's, filed as an offer.
        asked_only: list[dict[str, Any]] = []
        unpriced = [f for f in own if f.get("act") in ("buy", "sell") and not f.get("amount") and not f.get("offer_id")]
        for f in own:
            if f in unpriced:
                report["dropped"].append({"act": f.get("act"), "phrase": str(f.get("clause") or "")[:200],
                                          "why": "a question about a price is never a sale"})
                continue
            if f.get("act") == "take" and f.get("item") and any(
                    b.get("act") == "buy" and b.get("item") and _same_thing(str(f["item"].get("name") or ""),
                                                                            str(b["item"].get("name") or ""))
                    for b in unpriced):
                # The take of the thing whose price is asked is that unpriced buy's hand-over: nothing moves yet.
                report["dropped"].append({"act": "take", "phrase": str(f.get("clause") or "")[:200],
                                          "why": "the take of a thing whose price the line asks"})
                continue
            asked_only.append(f)
        own = asked_only
    rebound: dict[str, Any] | None = None
    if answer is not None and answer.get("action") in ("accept", "haggle") and not amounts_in(line, cset) \
            and asked_price_thing(line, cset):
        # A question about a price with no sum of the player's is never a buy (staged-full6 2026-11-23, items T11:
        # "How much for one apple? Name your price and I will pay it." accepted the apple held out at no price and
        # the apple came free). The line asks; the seller's answer is the scene's to file.
        report["dropped"].append({"act": answer.get("action"), "phrase": answer_text(line)[:200],
                                  "why": "a question about a price is never a buy"})
        answer = None
    if answer is not None and answer.get("action") in ("accept", "haggle"):
        named =[f for f in own if f.get("act") in ("buy", "take", "sell") and f.get("item")]
        offer_name = str(answer["offer"].get("item_name") or "")
        if named and not any(_same_thing(str(f["item"].get("name") or ""), offer_name) for f in named):
            from app.clerk import _offer_price

            price = int(_offer_price(answer["offer"]))
            stated = set(amounts_in(answer_text(line), cset))
            if (answer.get("action") == "accept" and len(named) == 1 and price > 0 and price in stated
                    and pitch_name(offer_name)):
                # The offer was filed under the seller's sales words ("the finest fruit", "this fine treat") and the
                # line buys its own thing from them at that very price: the line's name is the thing's (staged-full5
                # 2026-11-23, items T16: "one more apple at your price of two coppers" was asked as "buy a finest
                # fruit" and refused, and the 2-copper quote was lost).
                rebound = named[0]
            else:
                # The line moves another thing than the offer's: it does not accept or haggle over that offer
                # (factions T11: the knife's buy accepted the 'weapon' offer; staged-full5 items T43: "buy one apple
                # ... pay her 2 copper" was read as a bid on the clay cup).
                report["dropped"].append({"act": answer.get("action"), "phrase": answer_text(line)[:200],
                                          "why": f"the line names another thing than the offer's {offer_name}"})
                answer = None
    if answer is not None:
        offer = answer["offer"]
        report["answer"] = {k: v for k, v in answer.items() if k != "offer"}
        report["answer"]["item"] = str(offer.get("item_name") or "")
        about = [f for f in own if f.get("item") and _same_thing(str(f["item"].get("name") or ""), str(offer.get("item_name") or ""))]
        if rebound is not None:
            form = _accept_form(offer, answer_text(line))
            form["item"] = {**form["item"], "name": str(rebound["item"].get("name") or form["item"]["name"])}
            report["answer"]["item"] = form["item"]["name"]
            report["answer"]["rebound_from"] = str(offer.get("item_name") or "")
            found.append(form)
            own = [f for f in own if f is not rebound]
        elif answer.get("action") == "accept":
            if any(f.get("act") in ("buy", "sell", "give") and f.get("amount") for f in about):
                # The line itself moves the thing at a sum ("five caps is fine and hand her the board"):
                # its own form settles the offer on record (clerk._agreed_offer_for); the answer is noted only.
                report["answer"]["by"] = "line"
            else:
                found.append(_accept_form(offer, answer_text(line)))
                own = [f for f in own if f not in about]
        else:
            # A decline or a haggle: the line's move of that thing is the answer, not a second form.
            own = [f for f in own if f not in about]
    found.extend(own)
    found = _one_transaction(found, report)
    report["candidates"] = [{k: v for k, v in f.items() if k != "clause"} for f in found]
    report["purse_units"] = int(purse_units or 0)
    out: list[dict[str, Any]] = []
    asked = 0
    for form in found:
        phrase = act_phrase(form, cset)
        answer: bool | None = None
        why = ""
        if form.get("by") == "code":
            # The code is the player's own choice and the verb and sum are the engine's find: nothing to confirm.
            report["unasked"].append({"act": form["act"], "phrase": phrase, "asked": False})
        elif form.get("grammar"):
            # The player's own verb on a held thing, plain (candidates): grammar decides, no ask.
            report["unasked"].append({"act": form["act"], "phrase": phrase, "asked": False, "by": "grammar"})
        elif ask is None:
            why = "no model"
        elif asked >= MAX_ASKS:
            why = "ask cap"
            report["capped"] = int(report.get("capped") or 0) + 1
        else:
            asked += 1
            reply = _ask(ask, report, f"clerk_{form['act']}", ask_commits(shown, phrase))
            answer = yes_no(reply)
            if answer is None:
                why = "no answer"
        if answer is False:
            report["dropped"].append({"act": form["act"], "phrase": phrase, "why": "the model says no"})
            continue
        if answer is None and form.get("by") not in ("code", "offer", "coin") and not form.get("grammar"):
            report["dropped"].append({"act": form["act"], "phrase": phrase, "why": f"{why}; built from a name, not a code"})
            continue
        try:
            request = clerk.make_request(
                act=form["act"], item=form.get("item"), other=form.get("other"), amount=form.get("amount"),
                source="line", evidence=line, offer_id=form.get("offer_id"),
            )
        except ValueError as exc:
            report["dropped"].append({"act": form["act"], "phrase": phrase, "why": f"bad form: {exc}"})
            continue
        out.append(request)
        report["labels"].append({"phrase": phrase, "other_name": form.get("other_name") or "", "by": form.get("by")})
    return out
