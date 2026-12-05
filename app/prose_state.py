"""Prose and state agreement: the facts a turn's narration states (playtests #69, #75, #76, #77).

The engine decides what is true and the model writes the words. Live game
a0eb2e27 showed the same defect four ways: the prose said "pay 7 gold" and the
dice took 9; cleanup cut an invented request and kept the goods it bought; the
prose led the player to a forge the state never reached; the player offered
his last 3 gold and kept it. Each time one part of the turn decided a fact and
another part decided it again, or threw away its half.

These readers pull out what the prose and the player's own line state (a price
paid, an offer made, the act the player declared) so the engine can own it,
and the trimmers take out prose that shows what the state refused. Pure
functions over text: no database, no model.
"""

from __future__ import annotations

import re
from typing import Any, Callable

# The number words live in app/number_words.py so app/currency.py shares them
# without importing this module (m1).
from app.number_words import _COMPOUND_AMOUNT, _NUMBER_WORDS, _number  # noqa: E402,F401
from app import currency  # noqa: E402

_AMOUNT = (
    r"(?P<n>\d{1,5}|" + _COMPOUND_AMOUNT + r"|"
    + "|".join(sorted((w.replace(" ", r"\s+") for w in _NUMBER_WORDS), key=len, reverse=True)) + r")"
)
# The legacy reader of the purse in whole gold ("gold", "gold coins", "coins").
# Since m1 the readers below use _ANY_COIN and _match_value: "5 silver" is read
# as 5 silver (0.05 on the legacy gold scale), not as 5 gold and not as nothing.
_COIN = r"(?:gold(?:\s+(?:coins?|pieces?|crowns?))?|coins?|crowns?)\b"


def _any_coin_pattern(extra: tuple[str, ...] = ()) -> str:
    """Every coin word of every currency set (currency.coin_pattern over their union), with an optional
    "coins" / "pieces" after it. A match is money only when its word is a coin of the world's set: the
    value step (_match_value) asks the current set. ``extra`` is a custom coin's words."""
    words: set[str] = set(extra)
    for cset in currency.CURRENCY_SETS.values():
        words.update(currency.coin_words(cset))
    # Words that are money only as a mass, never after a count.
    words -= {"money", "purse", "cash", "trade goods"}
    union = {"denominations": [{"id": "any", "value": 1, "words": sorted(words)}], "generic_words": []}
    return r"(?:" + currency.coin_pattern(union) + r"(?:\s+(?:coins?|pieces?|crowns?)\b)?)"


_ANY_COIN = _any_coin_pattern()


def _custom_words() -> tuple[str, ...]:
    """The world's own coin words when it plays in a custom coin, else ()."""
    cset = currency.current_set()
    if cset.get("id") != currency.CUSTOM_SET:
        return ()
    return tuple(currency.coin_words(cset))


def _any_coin() -> str:
    """_ANY_COIN with the world's custom coin words in it."""
    extra = _custom_words()
    return _any_coin_pattern(extra) if extra else _ANY_COIN


class _coin_re:
    """A reader regex over the coin words: ``build(C)`` compiles it for the coin pattern C. The built-in
    words are compiled once; a custom coin's words get their own copy, cached, so the readers read the
    world's coin whatever the player named it."""

    def __init__(self, build):
        self._build = build
        self._cache: dict[tuple[str, ...], re.Pattern[str]] = {(): build(_ANY_COIN)}

    def _re(self) -> re.Pattern[str]:
        key = _custom_words()
        found = self._cache.get(key)
        if found is None:
            found = self._cache[key] = self._build(_any_coin_pattern(key))
        return found

    def __getattr__(self, name: str):
        return getattr(self._re(), name)
_AP = r"['\u2019]"

# The player pays: "you pay 7 gold", "You thank him and pay 7 gold", "you
# hand over three coins". A third-person subject in the gap ("you watch as she
# pays") is someone else paying.
_PAID_RE = _coin_re(lambda C: re.compile(
    r"\byou\s+(?:(?!(?:he|she|they|we)\b)[\w']+,?\s+){0,4}?"
    r"(?:pay|paid|hand(?:ed)?(?:\s+over)?|give|gave|count(?:ed|s)?(?:\s+out)?|slide|slid|place[sd]?|drop(?:ped)?|"
    r"spend|spent|part(?:ed)?\s+with|fish(?:ed)?\s+out|dig\s+out|dug\s+out|press(?:ed)?)\b"
    r"[^.!?\n\"\u201c\u201d]{0,40}?\b" + _AMOUNT + r"\s+" + C,
    re.I,
))
# Money put down: "You put two gold coins on the bar" (7B run 5, T94). The
# amount has to follow the verb at once: "you set out with ten gold" is not it.
_PAID_PUT_RE = _coin_re(lambda C: re.compile(
    r"\byou\s+(?:\w+ly\s+)?(?:put|puts|set|sets|lay|lays|laid|push|pushes|pushed|toss|tosses|tossed)\s+"
    r"(?:down\s+)?(?:(?:the|your|my)\s+)?(?:(?:last|remaining|only|spare)\s+)?" + _AMOUNT.replace("?P<n>", "?P<n2>")
    + r"\s+" + C + r"(?![^.!?\n]{0,30}\b(?:into|in)\s+your\b)",
    re.I,
))
# A price named: "That'll be 7 gold", "it costs seven coins", "seven gold for the lot".
_PRICED_RE = _coin_re(lambda C: re.compile(
    r"(?:\b(?:costs?|cost\s+you|price\s+(?:is|of)|priced\s+at|that" + _AP + r"?ll\s+be|it" + _AP + r"?s|comes\s+to|"
    r"charges?(?:\s+you)?|fee\s+(?:is|of)|toll\s+(?:is|of)|owe\s+(?:me|us|him|her)?|for)\s+"
    r"(?:just\s+|only\s+|a\s+mere\s+)?" + _AMOUNT + r"\s+" + C + r")"
    # A day rate is a price too: "Three gold a day, paid at dusk" (7B run 18, T7).
    r"|(?:\b" + _AMOUNT.replace("?P<n>", "?P<n2>") + r"\s+" + C
    + r"\s+(?:for|each|apiece|a\s+piece|a\s+day|per\s+day|each\s+day|a\s+shift|per\s+shift|daily)\b)",
    re.I,
))
# Coins that reach the player: "hands you 20 gold", "you receive 5 coins".
# "I'll pay you 20 gold" is a promise, so only the -s and past forms count.
_RECEIVED_RE = _coin_re(lambda C: re.compile(
    r"\b(?:hands|handed|handing|gives|gave|giving|pays|paid|paying|tosses|tossed|passes|passed|slides|slid|presses|pressed|"
    r"counts\s+out|counted\s+out|drops|dropped)\s+you\b[^.!?\n\"\u201c\u201d]{0,30}?\b" + _AMOUNT + r"\s+" + C
    + r"|\byou\s+(?:receive|received|earn|earned|are\s+paid|were\s+paid|get|got|pocket|pocketed|collect|collected)\s+"
    r"[^.!?\n\"\u201c\u201d]{0,20}?\b" + _AMOUNT.replace("?P<n>", "?P<n2>") + r"\s+" + C,
    re.I,
))


def _match_number(match: re.Match) -> int | None:
    groups = match.groupdict()
    return _number(groups.get("n") or groups.get("n2"))


def _denomination_after(tail: str, cset: dict[str, Any]) -> dict[str, Any] | None:
    """The coin of ``cset`` the words after an amount name: "gold coins", "silver pieces", "credits"; a
    generic coin word ("coins") is the set's display coin. None: not a coin of this world."""
    words = re.findall(r"[a-z]+", str(tail or "").lower())[:4]
    for size in range(min(3, len(words)), 0, -1):
        for at in range(0, len(words) - size + 1):
            found = currency.denomination(cset, " ".join(words[at:at + size]))
            if found is not None:
                return found
    generic = {" ".join(str(w).lower().split()) for w in cset.get("generic_words") or []}
    for size in range(min(2, len(words)), 0, -1):
        for at in range(0, len(words) - size + 1):
            if " ".join(words[at:at + size]) in generic:
                return currency._display(cset)
    return None


def _legacy_value(units: int, cset: dict[str, Any]) -> int | float:
    per = max(1, int(cset.get("per_legacy_gold") or 1))
    return units // per if units % per == 0 else units / per


def _match_value(match: re.Match, cset: dict[str, Any] | None = None) -> int | float | None:
    """The sum a "<amount> <coin>" match names, on the legacy gold scale the gates compare in (m1): "7 gold"
    is 7, "five silver" 0.05, "40 credits" 4 in a credits world; a coin this world does not use is None."""
    count = _match_number(match)
    if not count:
        return None
    cset = cset or currency.current_set()
    groups = match.groupdict()
    key = "n" if groups.get("n") else "n2"
    denom = _denomination_after(match.string[match.end(key):match.end()], cset)
    if denom is None:
        return None
    # The coin grammar reads the parts joined to it as one sum: "three silver,
    # two copper and a single gold piece" is 1 gold 3 silver 2 copper.
    joined = currency.parse_amount(match.string[match.start(key):], cset)
    if joined and joined["span"][0] == 0 and int(joined["units"]) > 0:
        return _legacy_value(int(joined["units"]), cset)
    return _legacy_value(int(count) * int(denom["value"]), cset)


def _bare_value(count: int | None, cset: dict[str, Any] | None = None) -> int | float | None:
    """A bare sum in a line that talks in coin ("I'll pay five"): that many of the world's display coin."""
    if not count:
        return None
    cset = cset or currency.current_set()
    return _legacy_value(int(count) * int(currency._display(cset)["value"]), cset)


_MENTION_RE = _coin_re(lambda C: re.compile(r"\b" + _AMOUNT + r"\s+" + C, re.I))


def coin_mentions(text: str) -> list[int]:
    """Every gold amount the prose names anywhere, in order: "Nine coins." counts.

    A GOLD op whose number the prose names this way is the scene's number, not
    a band hint (Saltmarrow run: "Nine coins" and GOLD -9 were re-rolled).
    Since m1 every coin of the world's set counts, on the legacy gold scale
    ("five silver" is 0.05), and parts joined by "and" or a comma are one sum.
    """
    out: list[int] = []
    text = str(text or "")
    cset = currency.current_set()
    consumed = -1
    for match in _MENTION_RE.finditer(text):
        if match.start() < consumed:
            continue  # a part of the sum read just before
        value = _match_value(match, cset)
        joined = currency.parse_amount(text[match.start("n"):], cset) if value else None
        if joined and joined["span"][0] == 0:
            consumed = match.start("n") + int(joined["span"][1])
        if value and value not in out:
            out.append(value)
    return out


def stated_coin_amounts(text: str) -> dict[str, list[int]]:
    """The gold amounts the prose names: paid by the player, priced, and received.

    A price is read across quotes too: a shopkeeper's "That'll be 7 gold" is
    the price. Paid and received are read from the narration outside quotes
    only: "You pay me five gold and the sword is yours," is terms, not a
    payment, and an offer stays open until the player agrees (#77).
    Each list holds distinct amounts in order of first appearance.
    """
    out: dict[str, list[int]] = {"paid": [], "priced": [], "received": []}
    body = str(text or "")
    unquoted = _QUOTE_RE.sub(" ", body)
    for key, pattern in (("paid", _PAID_RE), ("paid", _PAID_PUT_RE), ("priced", _PRICED_RE), ("received", _RECEIVED_RE)):
        source = body if key == "priced" else unquoted
        for match in pattern.finditer(source):
            value = _match_value(match)
            if not value:
                continue
            if key == "paid":
                # "You count the sixteen gold Warin handed you and slip them into
                # your purse" counts coin coming in (7B run 5, T56: read as -16).
                ends = [i for i in (source.find(mark, match.end()) for mark in (".", "!", "?", "\n")) if i >= 0]
                after = source[match.end():min(ends) if ends else len(source)]
                if _COIN_COMING_IN_RE.match(after) or (
                    _INTO_YOUR_PURSE_RE.search(after) and not _TO_SOMEONE_RE.search(after)
                ):
                    if value not in out["received"]:
                        out["received"].append(value)
                    continue
            if value not in out[key]:
                out[key].append(value)
    return out


# Right after the amount: "sixteen gold Warin Croft [[F]] handed you".
_COIN_COMING_IN_RE = re.compile(
    r"\s*(?:that\s+|which\s+)?(?:[\w'’\[\]-]+\s+){0,4}?"
    r"(?:handed|gave|paid|passed|tossed|slid|pressed|counted\s+out\s+for)\s+you\b",
    re.I,
)
_INTO_YOUR_PURSE_RE = re.compile(
    r"\b(?:into|in)\s+your\s+(?:own\s+)?(?:purse|pocket|pouch|coin\s*purse|belt\s*pouch|money\s*pouch)\b", re.I
)
_TO_SOMEONE_RE = re.compile(r"\b(?:to|for)\s+(?:him|her|them|the|a|an|[A-Z][\w'’-]*)\b|\bhand\s+over\b|\bpay\b")


# The player's own offer: "I'll give you my last 3 gold for that", "I pay
# him five coins", "I'll buy it for 4 gold" (playtest #75, T7).
_OFFER_RE = _coin_re(lambda C: re.compile(
    # "I put three coin on the counter for the rope" (Saltmarrow run, T8) puts
    # the money down: put/set/lay/place/count out are offers too.
    # The one paid may be "the clerk" or a code (fantasy100 T53: "I offer the clerk 10
    # silver"); never me or us: "please pay me the eight gold we agreed" asks to be paid (T94).
    r"\b(?:give|pay|offer|hand(?:\s+over)?|trade|slide|toss|put|set|lay|place|count(?:\s+out)?)\s+"
    r"(?:(?:you|him|her|them|@[A-Z]{1,3}|the\s+(?!(?:last|remaining|only|spare)\b)[a-z][\w'\u2019-]*|"
    r"(?!(?:me|us|myself|ourselves)\b)[A-Z][\w'\u2019-]*)\s+)?"
    r"(?:(?:my|the|all\s+my)\s+)?(?:(?:last|remaining|only|spare)\s+)?" + _AMOUNT + r"\s+" + C
    # "I'll take the job for 10 gold" asks to be paid: only taking the thing
    # on sale ("I'll take it for 4 gold") is an offer to pay.
    + r"|\b(?:buy|purchase|take\s+(?:it|that|this|them|those|these|one))\b[^.!?\n]{0,40}?\bfor\s+" + _AMOUNT.replace("?P<n>", "?P<n2>") + r"\s+" + C,
    re.I,
))
_NEGATION_RE = re.compile(
    r"\b(?:can" + _AP + r"?t|cannot|can\s+not|couldn" + _AP + r"?t|could\s+not|won" + _AP + r"?t|will\s+not|"
    r"wouldn" + _AP + r"?t|would\s+not|don" + _AP + r"?t|do\s+not|didn" + _AP + r"?t|did\s+not|never|"
    # "I'm not going anywhere" (Saltmarrow #112) is staying put, not a move.
    r"not\s+going\s+to|not\s+(?:going|leaving|moving|coming)\s+anywhere|unable\s+to|shouldn" + _AP + r"?t|"
    r"should\s+not|refuse\s+to)\b"
    # "I can't wait to go" and "can't help but" are not refusals.
    r"(?!\s+(?:wait|help|resist|stop\s+(?:myself|thinking))\b)",
    re.I,
)


def player_trade_offer(own_line: str) -> int | None:
    """Gold the player's own words offer to pay this turn, or None. A denied offer is none."""
    text = str(own_line or "")
    for match in _OFFER_RE.finditer(text):
        clause_start = max(text.rfind(mark, 0, match.start()) for mark in (",", ".", ";", "!", "?", "\n"))
        if _NEGATION_RE.search(text[clause_start + 1: match.start()]):
            continue
        value = _match_value(match)
        if value:
            return value
    # A bare sum in a line that talks in coin: '"Ten gold is steep for a bed.
    # I'll pay five, and my name stays mine"' offered five (8B run 148, T47).
    if re.search(r"\b" + _any_coin() + r"\b", text, re.I):
        for match in _BARE_OFFER_RE.finditer(text):
            clause_start = max(text.rfind(mark, 0, match.start()) for mark in (",", ".", ";", "!", "?", "\n"))
            if _NEGATION_RE.search(text[clause_start + 1: match.start()]):
                continue
            value = _bare_value(_match_number(match))
            if value:
                return value
    return None


_BARE_OFFER_RE = re.compile(
    r"\b(?:give|pay|offer|hand(?:\s+over)?|put\s+down|count\s+out)\s+"
    r"(?:(?:you|him|her|them|@[A-Z]{1,3}|(?!(?:me|us|myself|ourselves)\b)[A-Z][\w'’-]*)\s+)?"
    + _AMOUNT + r"(?=\s*(?:[,.;!?]|\s+(?:and|for|if|but|or)\b))",
    re.I,
)


_QUOTE_RE = re.compile(r'"([^"]*)"|\u201c([^\u201d]*)\u201d')
_REFUSE_RE = re.compile(
    r"\bkeep\s+your\s+(?:coin|coins|gold|money)\b|\bput\s+(?:your|that|the)\s+(?:coin|coins|gold|money)\s+away\b|"
    r"\bno\s+charge\b|\bfree\s+of\s+charge\b|\bon\s+the\s+house\b|\bno\s+need\s+to\s+pay\b|"
    r"\b(?:won" + _AP + r"?t|will\s+not|can" + _AP + r"?t|cannot)\s+(?:take|accept)\s+your\s+(?:coin|coins|gold|money)\b|"
    r"\b(?:refuses|declines|waves\s+(?:off|away)|pushes\s+(?:back|away))\s+(?:the|your)\s+(?:coin|coins|gold|money|offer)\b|"
    r"\bnot\s+for\s+sale\b|\bno\s+deal\b|\bnot\s+enough\b",
    re.I,
)
_ACCEPT_WORDS_RE = re.compile(
    r"\b(?:certainly|deal|agreed|done|very\s+well|fair\s+enough|of\s+course|sure|yes|alright|all\s+right|gladly)\b",
    re.I,
)
# Taking the coin, or handing over a thing: "gives you a warm nod" (T5) and
# "passes you by" are gestures, not a deal.
_ACCEPT_ACT_RE = _coin_re(lambda C: re.compile(
    # Any coin of the world's sets: "She takes the silver from your fingers" (fantasy100 T53).
    r"\b(?:takes|took|accepts|accepted|pockets|pocketed|sweeps\s+up|swept\s+up)\s+(?:the|your)\s+(?:coin|coins|gold|money|"
    + C + r")\b|"
    r"\b(?:hands|handed|gives|gave|passes|passed|slides|slid|tosses|tossed)\s+"
    r"(?:you\s+(?!(?:a|an|one)\s+(?:\w+\s+)?(?:nod|smile|look|glance|wink|shrug|grin|frown|sigh|stare|pat|warning)\b)"
    r"(?:the|a|an|it|them|his|her|their|your)\b|"
    r"(?:it|them|(?:the|a|an|his|her|their)\s+\w+(?:\s+\w+){0,2})\s+(?:over\s+)?to\s+you\b)",
    re.I,
))


def offer_answer(narration: str, own_line: str = "") -> str:
    """How the prose answers the player's offer: "refused", "accepted" or "" (not answered).

    The player's own words echoed in the prose are neither ("I know 3 gold is
    not enough"), and only the first quote that answers counts: a stock
    "what's done is done" later in the scene is not the reply.
    """
    text = str(narration or "")
    own_words = set(re.findall(r"[a-z']+", str(own_line or "").lower()))
    offered = player_trade_offer(own_line) if own_line else None

    def echo(span: str) -> bool:
        words = set(re.findall(r"[a-z']+", span.lower()))
        # The deal said back to the player is the other party's answer, not an
        # echo: "I'll pay five, and my name stays mine" answered "Five gold,
        # and your name stays yours" shares most of its words (8B run 148, T47).
        if offered and offered in coin_mentions(span) and re.search(r"\b(?:you|your|yours)\b", span, re.I):
            return False
        return bool(words) and len(words & own_words) * 2 >= len(words)

    answers = [m.group(1) or m.group(2) or "" for m in _QUOTE_RE.finditer(text)]
    answers = [span for span in answers if not echo(span)]
    unechoed = _QUOTE_RE.sub(lambda m: " " if echo(m.group(1) or m.group(2) or "") else m.group(0), text)
    if _REFUSE_RE.search(unechoed):
        return "refused"
    if answers and _ACCEPT_WORDS_RE.search(answers[0]):
        return "accepted"
    if _ACCEPT_ACT_RE.search(_QUOTE_RE.sub(" ", text)):
        return "accepted"
    # The other party saying the offered sum back, with no refusal, takes it:
    # "I'll pay five" answered '"Five gold, and your name stays yours"' moved
    # no coin (8B run 148, T47).
    if offered and answers and offered in coin_mentions(answers[0]) and not re.search(
        r"\?|\b(?:no|not|never|too\s+little|more\s+than\s+that|at\s+least)\b", answers[0], re.I
    ):
        return "accepted"
    return ""


def shows_payment(sentence: str) -> bool:
    """Whether a sentence shows the player paying coin (outside quotes)."""
    plain = _QUOTE_RE.sub(" ", str(sentence or ""))
    return bool(_PAID_RE.search(plain) or _PAID_PUT_RE.search(plain))


# A payment with no number (7B run 5): "You pay her the agreed price" (T47),
# "counting out the gold pieces he asks for" (T48), "you pay for the lantern".
_UNPRICED_PAYMENT_RE = re.compile(
    r"\byou\s+(?:\w+ly\s+)?(?:pay|paid)\s+(?:(?:him|her|them|the\s+\w+|(?-i:[A-Z][\w'’-]*))\s+)?"
    r"(?:the\s+|what\s+)?(?:(?:agreed|asking|full|fair|requested|quoted|stated|usual)\s+)?"
    r"(?:price|sum|fee|amount|cost|toll|rate|coin|coins|gold|money|due)\b"
    r"|\byou\s+(?:\w+ly\s+)?(?:pay|paid)\s+(?:him|her|them|(?-i:[A-Z][\w'’-]*))\s*(?=[,.;!?]|\s+(?:and|for|then)\b)"
    r"|\byou\s+(?:\w+ly\s+)?(?:pay|paid)\s+for\s+(?:it|them|the\s+\w+|your\s+\w+)"
    # "Counting out" is the player's only in a clause of theirs: "Alditha's
    # fingers tap the counter, counting out the twenty-two gold coins she'd
    # promised" took 2 gold from the player (8B run 98, T4).
    r"|\b(?:you\s+(?:\w+ly\s+)?count(?:ed)?|you\b(?:(?!\b(?:he|she|they|his|her|their)\b)[^.!?\n]){0,60}?,\s*counting)"
    r"\s+out\s+(?:the|what|his|her|their)\b[^.!?\n]{0,40}?"
    r"\b(?:asks?|asked|owed?|price|gold|coins?|pieces|fee|due)\b"
    # Coins the player puts into someone's hand: "You count the coins, then
    # toss them into his palm" moved no gold (8B run 147, T21).
    r"|\byou\s+(?:\w+ly\s+)?(?:toss|tossed|count|counted|drop|dropped|press|pressed|put|place|placed|slide|slid|tip|tipped)\s+"
    r"(?:the\s+|a\s+few\s+|some\s+|your\s+)?(?:coins?|silver|coppers?|gold|crowns?|them)\b[^.!?\n]{0,40}?"
    r"\binto\s+(?:his|her|their)\s+(?:open\s+|waiting\s+|outstretched\s+)?(?:palm|hand|hands|pouch|purse|apron)\b"
    # The coin handed over with no sum: "You hand over the coin, and he hands
    # over the items" at a price said a sentence before (8B run 148, T68).
    r"|\byou\s+(?:\w+ly\s+)?(?:hand|handed|pass|passed|slide|slid|push|pushed)\s+(?:over\s+|across\s+)?"
    r"(?:him|her|them\s+)?(?:the|your|some|a\s+few)\s+(?:coins?|gold|silver|coppers?|money|sum|payment|price|fee)\b"
    r"|\byou\s+(?:\w+ly\s+)?(?:hand|handed|pass|passed|slide|slid)\s+(?:the|your)\s+(?:coins?|gold|money)\s+(?:over|across)\b",
    re.I,
)


def shows_unpriced_payment(text: str) -> bool:
    """The player pays in the narration (outside quotes) and the clause names no sum."""
    plain = _QUOTE_RE.sub(" ", str(text or ""))
    return bool(_UNPRICED_PAYMENT_RE.search(plain))


# Coin reaching the player with no number: "Abel hands over a moderate bag of
# coin for your efforts" (T72), "reaching into his pouch and handing you the
# coins" (T55), "You take the coins" (T41). The giver is someone else: a give
# right after "you" is the player paying.
_COIN_HANDED_RE = re.compile(
    r"\b(?P<verb>hands?|handed|handing|gives|gave|giving|pays|paid|paying|tosses|tossed|tossing|passes|passed|passing|"
    r"slides|slid|sliding|presses|pressed|pressing|counts\s+out|counted\s+out|counting\s+out|drops|dropped|dropping|"
    # 7B run 10, T7: "She places a handful of polished coins in your palm".
    r"places|placed|placing|puts|putting|sets|setting|lays|laid|laying|tips|tipped|tipping)\s+"
    r"(?P<rest>(?:you\s+|over\s+(?:to\s+you\s+)?)?[^.!?\n]{0,50})",
    re.I,
)
_COIN_TAKEN_RE = re.compile(
    r"\byou\s+(?:\w+ly\s+)?(?:take|took|pocket|pocketed|accept|accepted|collect|collected|receive|received|"
    r"sweep\s+up|swept\s+up)\s+(?:the|your|his|her|their)\s+(?:\w+\s+)?(?:coins?|gold|money|wages?|pay|payment|purse|pouch)\b",
    re.I,
)
_COIN_STUFF_RE = _coin_re(lambda C: re.compile(
    # Silver and copper are other units, not the gold purse (see C above).
    r"(?<!silver\s)(?<!copper\s)\b(?:coins?|gold|money|wages?|(?:purse|pouch|bag|sack|handful|stack|pile)\s+of\s+(?:coins?|gold|money))\b",
    re.I,
))
_FOR_YOU_RE = re.compile(
    r"^you\b|\bto\s+you\b|\bfor\s+your\s+(?:efforts?|work|trouble|help|labou?r|time|services?|pains)\b|"
    r"\byour\s+(?:wages?|pay|payment|share|cut|due|earnings|reward)\b|"
    r"\b(?:in|into|onto)\s+your\s+(?:open\s+|outstretched\s+|waiting\s+)?(?:palm|palms|hand|hands|purse|pouch)\b",
    re.I,
)
_BAND_WORDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("trivial", re.compile(r"\b(?:a\s+few|few|couple|meagre|meager|trivial|paltry)\b", re.I)),
    ("small", re.compile(r"\b(?:small|modest|little|light|thin)\b", re.I)),
    ("moderate", re.compile(r"\b(?:moderate|fair|decent|tidy|reasonable)\b", re.I)),
    ("large", re.compile(r"\b(?:large|hefty|heavy|fat|generous|fine|good|sizeable|sizable|full)\b", re.I)),
    ("huge", re.compile(r"\b(?:huge|fortune|enormous|vast)\b", re.I)),
)


def coin_handed_to_player(text: str) -> dict[str, Any] | None:
    """Coin the narration shows reaching the player, outside quotes: {"span", "band"} or None.

    ``band`` is the size word the prose used ("a moderate bag of coin" ->
    "moderate"), or "" when it used none.
    """
    plain = _QUOTE_RE.sub(" ", str(text or ""))
    for match in _COIN_HANDED_RE.finditer(plain):
        before = plain[max(0, match.start() - 24):match.start()]
        if re.search(r"\byou\s+(?:\w+ly\s+)?$", before, re.I):
            continue  # "you hand over three coins": the player pays
        if match.group("verb").lower().endswith("ing") and _nearest_doer(plain[:match.start()]) == "you":
            continue  # "You comment, counting out the gold": still the player
        rest = match.group("rest")
        stuff = _COIN_STUFF_RE.search(rest)
        if not stuff:
            continue
        if not _FOR_YOU_RE.search(rest):
            continue
        span = (match.group("verb") + " " + rest)[:120]
        return {"span": span, "band": _band_word(rest[: stuff.end() + 1])}
    # A pouch tossed or handed to the player, its coin named beside it: "tosses
    # it to you ... You catch the pouch, the coins clinking inside" reached no
    # purse (8B run 149, T37).
    for match in _PURSE_TO_YOU_RE.finditer(plain):
        before = plain[max(0, match.start() - 24):match.start()]
        if re.search(r"\byou\s+(?:\w+ly\s+)?$", before, re.I):
            continue
        around = plain[max(0, match.start() - 120): match.end() + 160]
        if _COIN_STUFF_RE.search(around):
            return {"span": match.group(0)[:120], "band": _band_word(around)}
    taken = _COIN_TAKEN_RE.search(plain)
    if taken:
        return {"span": taken.group(0)[:120], "band": _band_word(taken.group(0))}
    # Coin that lands in the player's hand: "she upends it into your hand. A handful of
    # gold coins spill onto your palm" (fantasy100 T48).
    landed = _COIN_LANDS_IN_HAND_RE.search(plain)
    if landed:
        return {"span": landed.group(0)[:120], "band": _band_word(landed.group(0))}
    return None


_COIN_LANDS_IN_HAND_RE = _coin_re(lambda C: re.compile(
    r"\b(?:coins?|gold|silver|coppers?|money|" + C + r")\b[^.!?\n]{0,40}?\b"
    r"(?:spill|spills|spilled|spilling|pour|pours|poured|pouring|fall|falls|fell|tumble|tumbles|tumbled|land|lands|landed|"
    r"drop|drops|dropped|rain|rains|rained|slide|slides|slid|clink|clinks|clinked)\s+(?:out\s+)?(?:onto|into|in)\s+"
    r"your\s+(?:open\s+|outstretched\s+|waiting\s+|cupped\s+)?(?:palm|palms|hand|hands)\b",
    re.I,
))

# Coin counted: "You count out the coins Gisela poured into your palm. There are
# fifteen of them." (fantasy100 T49). The count is in the counting sentence or the
# one after it; the coin word, when there is one, sits beside the number.
_COUNT_VERB_RE = re.compile(r"\b(?:count|counts|counted|counting|tally|tallies|tallied)\b", re.I)
_COUNT_SUM_RE = _coin_re(lambda C: re.compile(
    r"\b(?:there\s+(?:are|were)\s+|that['’]s\s+|it\s+comes\s+to\s+|they\s+come\s+to\s+|you\s+count\s+(?:out\s+)?)?"
    + _AMOUNT + r"(?:\s+(?P<word>" + C + r"))?(?:\s+(?:coins?|pieces?))?"
    r"\s*(?P<tail>of\s+them|in\s+all|altogether|all\s+told|in\s+total)?\b",
    re.I,
))


def coins_counted(text: str) -> dict[str, Any] | None:
    """A count of coin the narration gives while the coin is counted: {"count", "word", "span"}, or None.

    Only outside quotes, in a sentence that counts coin or the sentence right after
    one. ``word`` is the coin word beside the number ("fifteen gold coins"), "" when
    the count names none ("There are fifteen of them")."""
    plain = _QUOTE_RE.sub(" ", str(text or ""))
    spans = [s for _, _, s in sentence_spans(plain)]
    for i, sentence in enumerate(spans):
        if not (_COUNT_VERB_RE.search(sentence) and re.search(r"\b(?:coins?|them|" + _any_coin() + r")\b", sentence, re.I)):
            continue
        for candidate in spans[i: i + 2]:
            for match in _COUNT_SUM_RE.finditer(candidate):
                if not (match.group("word") or match.group("tail") or re.match(r"\s+(?:coins?|pieces?)\b",
                                                                               candidate[match.end("n"):], re.I)):
                    continue
                value = _number(" ".join(match.group("n").lower().split()))
                if value:
                    return {"count": int(value), "word": (match.group("word") or "").strip(), "span": match.group(0)[:120]}
    return None


_PURSE_TO_YOU_RE = re.compile(
    r"\b(?:toss(?:es|ed)?|throw(?:s|n)?|threw|hand(?:s|ed)?|pass(?:es|ed)?|slid(?:es)?|push(?:es|ed)?|flick(?:s|ed)?)\s+"
    r"(?:it|them|(?:a|the|his|her|their)\s+(?:small\s+|heavy\s+|leather\s+|worn\s+|fat\s+)?(?:pouch|purse|bag|sack|coin[\s-]?purse))\s+"
    r"(?:over\s+|across\s+)?to\s+you\b",
    re.I,
)

# A purse handed over whose contents the prose never names: "He hands you a
# small pouch. 'This should cover it.'" (7B run 30, T5). Read only when the
# turn's own GRANT says the thing is coin; a pouch alone could hold anything.
_PURSE_HANDED_RE = re.compile(r"\b(?:purse|pouch|coin[\s-]?purse|money[\s-]?bag|bag|sack|packet)\b", re.I)


def purse_handed_to_player(text: str) -> dict[str, Any] | None:
    """A purse or pouch the narration shows handed to the player, outside quotes: {"span", "band"} or None."""
    plain = _QUOTE_RE.sub(" ", str(text or ""))
    for match in _COIN_HANDED_RE.finditer(plain):
        before = plain[max(0, match.start() - 24):match.start()]
        if re.search(r"\byou\s+(?:\w+ly\s+)?$", before, re.I):
            continue
        if match.group("verb").lower().endswith("ing") and _nearest_doer(plain[:match.start()]) == "you":
            continue
        rest = match.group("rest")
        thing = _PURSE_HANDED_RE.search(rest)
        if not thing or not _FOR_YOU_RE.search(rest):
            continue
        return {"span": (match.group("verb") + " " + rest)[:120], "band": _band_word(rest[: thing.end() + 1])}
    return None


def _nearest_doer(before: str) -> str:
    """"you", "other" or "" for the last subject in the sentence before a participle."""
    sentence = re.split(r"[.!?\n]", before)[-1]
    best = ""
    best_at = -1
    for m in re.finditer(r"\b(you|he|she|they)\b", sentence, re.I):
        best, best_at = ("you" if m.group(1).lower() == "you" else "other"), m.start()
    for m in re.finditer(r"(?<!^)(?<![.!?]\s)\b(?-i:[A-Z][a-z][\w'’-]*)\b", sentence):
        if m.start() > best_at and m.group(0) not in {"You", "I"}:
            best, best_at = "other", m.start()
    return best


_COUNTED_COIN_RE = re.compile(
    r"\b(?P<count>a\s+single|a\s+pair\s+of|an?|single|\d{1,5}|"
    + "|".join(sorted((w.replace(" ", r"\s+") for w in _NUMBER_WORDS), key=len, reverse=True))
    + r")\s+(?P<mods>(?:[\w'’-]+\s+){0,2}?)(?:gold\s+)?(?:coins?|gold\s+pieces?|pieces?\s+of\s+gold|crowns?)\b",
    re.I,
)
# Words that make a count vague: "a handful of coins" is not one coin.
_VAGUE_COUNT_WORDS = frozenset({
    "handful", "fistful", "bag", "purse", "pouch", "sack", "stack", "pile", "heap", "few", "couple",
    "some", "number", "lot", "more", "of", "silver", "copper", "rolls", "roll",
})


def counted_coins(text: str) -> int | None:
    """The number of coins a handed-over span states: "hands you a coin" -> 1, "two coins" -> 2.

    7B run 11, T2: "Iseult nods and hands you a coin" rolled a small band
    (+7). A count the prose states is the amount, one gold a coin; a vague
    amount ("a handful of coins", "a few coins", "a bag of coin") is None and
    takes a band. Silver and copper are other units (None).
    """
    # "You take the coin" after "We'll pay you a small coin" is one coin, not a
    # rolled band (7B run 40, T2: +10).
    if re.search(r"\bthe\s+(?:(?:small|single|lone|one|little|thin|worn|old|silver|copper|gold)\s+)?coin\b(?!s)",
                 str(text or ""), re.I) and not re.search(r"\b(?:silver|copper)\s+coin\b", str(text or ""), re.I):
        return 1
    for match in _COUNTED_COIN_RE.finditer(str(text or "")):
        mods = {w.lower() for w in re.findall(r"[\w'’-]+", match.group("mods") or "")}
        if mods & _VAGUE_COUNT_WORDS:
            continue
        count = " ".join(match.group("count").lower().split())
        if count in {"a", "an", "one", "a single", "single"}:
            return 1
        if count == "a pair of":
            return 2
        value = _number(count)
        if value:
            return value
    return None


def _band_word(text: str) -> str:
    for band, pattern in _BAND_WORDS:
        if pattern.search(text):
            return band
    return ""


# The player's own line puts the money down, as a deed: "I put two gold on the
# bar for the room" (T94), "I pay him three coins". Not an offer to haggle over:
# "I'll give you 3 gold for that", "would you take 4 gold?".
_PAYS_OUTRIGHT_RE = _coin_re(lambda C: re.compile(
    r"(?:^|[.;!]\s*|\band\s+|\bthen\s+)i\s+(?:\w+ly\s+)?(?:put|set|lay|place|slide|toss|pay|hand(?:\s+over)?|"
    r"count\s+out|leave|drop)\s+(?:(?:him|her|them|(?-i:[A-Z][\w'’-]*))\s+)?(?:(?:my|the)\s+)?"
    r"(?:(?:last|remaining|only|spare)\s+)?" + _AMOUNT + r"\s+" + C,
    re.I,
))
# The same deed after "and" in an "I ..." sentence: "I set a copper-worth of
# thought aside and put one gold on the counter" (7B run 18, T5).
_PAYS_OUTRIGHT_AND_RE = _coin_re(lambda C: re.compile(
    r"\bi\s+[^.!?\n]{0,80}?\band\s+(?:\w+ly\s+)?(?:put|set|lay|place|slide|toss|pay|hand(?:\s+over)?|"
    r"count\s+out|leave|drop)\s+(?:(?:him|her|them)\s+)?(?:(?:my|the)\s+)?"
    r"(?:(?:last|remaining|only|spare)\s+)?" + _AMOUNT + r"\s+" + C,
    re.I,
))


def player_pays_outright(own_line: str) -> int | None:
    """Gold the player's line hands over as a deed (not an offer), outside the player's quoted speech."""
    text = _QUOTE_RE.sub(" ", str(own_line or ""))
    for match in list(_PAYS_OUTRIGHT_RE.finditer(text)) + list(_PAYS_OUTRIGHT_AND_RE.finditer(text)):
        clause_start = max(text.rfind(mark, 0, match.start()) for mark in (",", ".", ";", "!", "?", "\n"))
        if _NEGATION_RE.search(text[clause_start + 1: match.start() + 4]):
            continue
        tail = text[match.end():match.end() + 60]
        if "?" in tail.split(".")[0]:
            continue  # "I put two gold down, is that enough?" asks
        value = _match_value(match)
        if value:
            return value
    return None


# The player's own line only puts coin away: "I pocket the two gold" (7B run
# 6, T10, the line after Oldfield paid). "The", "my", "those" name coin
# already in hand; "I pocket two gold from the till" is a take, not this.
_PUTS_AWAY_COIN_RE = _coin_re(lambda C: re.compile(
    r"(?:^|[.;!]\s*|\band\s+|\bthen\s+)i\s+(?:\w+ly\s+)?(?:pocket|stow|tuck(?:\s+away)?|put\s+away|slip|count|"
    r"stash|bag|keep)\s+(?:the|my|those|these|that|this|his|her|their)\s+(?:" + _AMOUNT + r"\s+)?"
    r"(?:(?:small\s+|heavy\s+|few\s+)?(?:pouch|purse|bag)\s+of\s+)?" + C
    + r"(?![^.!?\n]{0,40}\b(?:from|off|out\s+of)\s+(?:the|a|his|her|their)\s+(?:till|table|counter|chest|box|floor|ground|body|corpse)\b)",
    re.I,
))


# The sum alone, no coin word: "I pocket the fifteen and turn to Gunilda" the
# turn after fifteen gold were counted into the player's hand paid them again
# (8B run 147, T83).
_PUTS_AWAY_SUM_RE = re.compile(
    r"(?:^|[.;!]\s*|\band\s+|\bthen\s+)i\s+(?:\w+ly\s+)?(?:pocket|stow|tuck(?:\s+away)?|put\s+away|slip|stash|bag|keep)\s+"
    r"(?:the|my|those|these)\s+" + _AMOUNT + r"\b(?!\s+(?:[\w-]+\s+)?(?:of|from)\b)",
    re.I,
)


def player_puts_away_coin(own_line: str) -> int | None:
    """The player's line (outside their quoted speech) only puts coin already in hand away.

    Returns the amount it names, 0 when it names none ("I pocket the coins"),
    or None when the line does not do that.
    """
    text = _QUOTE_RE.sub(" ", str(own_line or ""))
    coin = _PUTS_AWAY_COIN_RE.search(text)
    if coin:
        return _match_value(coin) or 0
    match = _PUTS_AWAY_SUM_RE.search(text)
    if not match:
        return None
    return _bare_value(_match_number(match)) or 0


def coin_reached_player(text: str, amount: int = 0) -> bool:
    """Whether a scene shows coin reaching the player (the named amount, when given)."""
    said = stated_coin_amounts(text)
    if amount and amount in said["received"]:
        return True
    if coin_handed_to_player(text) is None and not said["received"]:
        return False
    return not amount or amount in coin_mentions(text)


# A denied clause ends at a comma or stop, or where a conjunction starts a new
# subject: "i dont have the coin so i head to the bakery" still heads there.
_NEGATED_CLAUSE_RE = re.compile(
    _NEGATION_RE.pattern + r"[^,.;:!?\n]*?(?=\s+(?:so|and|but|then|yet)\s+(?:i|we)\b|[,.;:!?\n]|$)", re.I
)


def strip_negated_clauses(text: str) -> str:
    """The text with each denied clause blanked, from the negation to the next comma, stop or new clause.

    Playtest #76 (T9): "i cant leave the city due to a game bug" walked the
    player to the south gate. A clause the player denies is not something they do.
    """
    return _NEGATED_CLAUSE_RE.sub(" ", str(text or ""))


# ---------------------------------------------------------------------------
# Trimming prose to the state
# ---------------------------------------------------------------------------

# A spoken line and its lower-case tag are one sentence (live eval 2026-10-23:
# '"What the hell?"' / 'she exclaims, hands raised.' were numbered apart, so
# the asks lost who was speaking). After a closing quote the text does not
# split before a lower-case word, as speech_units already reads it. A
# capitalised word after the quote is left a new sentence: '"Back so soon?"
# Beth asks' cannot be told from '"...days?" Lettice looks up from her notes'
# (7B run 28 T2, a new sentence an act cut reads) by the text alone.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|(?<=[.!?][\"\u201d\u2019])\s+(?![a-z])")


def sentence_spans(text: str) -> list[tuple[int, int, str]]:
    """(start, end, sentence) for every sentence, paragraph by paragraph, offsets into text."""
    body = str(text or "")
    out: list[tuple[int, int, str]] = []
    for para in re.finditer(r"[^\n]+(?:\n(?!\s*\n)[^\n]+)*", body):
        start = para.start()
        for piece in _SENTENCE_SPLIT_RE.split(para.group(0)):
            if not piece.strip():
                continue
            at = body.find(piece, start)
            if at < 0:
                continue
            out.append((at, at + len(piece), piece))
            start = at + len(piece)
    return out


def cut_from(text: str, index: int, *, floor: int = 200) -> str | None:
    """The prose up to ``index``, or None when that leaves less than ``floor`` characters."""
    head = str(text or "")[: max(0, int(index))].rstrip()
    return head if len(head) >= floor else None


def drop_sentences(text: str, should_drop: Callable[[str], bool], *, floor: int = 200) -> tuple[str, list[str]]:
    """Remove every sentence ``should_drop`` picks; paragraphs keep their breaks.

    Returns the text unchanged and no drops when the rest would fall under ``floor``.
    """
    body = str(text or "")
    dropped: list[str] = []
    paragraphs: list[str] = []
    for para in re.split(r"\n\s*\n", body):
        kept: list[str] = []
        # A dropped sentence that opens a quote takes the rest of the quote with
        # it: 'You unfold it, revealing a single line: "The reeve's ledger is
        # missing.' went, and 'Find it before the tide comes in."' stayed as an
        # orphan (8B run 150, T87).
        open_quote = 0
        for piece in _SENTENCE_SPLIT_RE.split(para.strip()):
            if not piece.strip():
                continue
            if open_quote > 0 or should_drop(piece):
                dropped.append(piece.strip())
                open_quote += piece.count("“") - piece.count("”") + (piece.count('"') % 2)
                open_quote = max(0, open_quote)
            else:
                kept.append(piece.strip())
        if kept:
            paragraphs.append(" ".join(kept) if len(kept) > 1 or dropped else para.strip())
    if not dropped:
        return body, []
    joined = "\n\n".join(paragraphs).strip()
    if len(joined) < floor:
        return body, []
    return joined, dropped


# ---------------------------------------------------------------------------
# The player's declared act (playtest #77)
# ---------------------------------------------------------------------------

# Hands-on work a player declares. The prose often swaps the verb for a
# neighbour ("fix a rusty sword" came back as "begins to sharpen the sword"),
# so each family is read as one act.
_ACT_FAMILIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("mend", ("fix", "repair", "mend", "sharpen", "hone", "patch", "restore", "polish", "whet", "grind")),
    ("smith", ("forge", "hammer", "smith", "temper", "quench", "smelt", "anneal")),
    ("cook", ("cook", "bake", "brew", "roast", "knead")),
    ("make", ("craft", "build", "carve", "sew", "stitch", "weave", "whittle", "assemble", "fletch")),
    ("labour", ("dig", "chop", "haul", "split", "scrub", "sweep", "clean", "unload", "stack")),
    # A dive on a wreck rolled nothing and finished no step (8B run 145, T9).
    ("swim", ("swim", "dive")),
    ("treat", ("bandage", "treat", "splint")),
    ("perform", ("sing", "dance", "perform", "recite")),
    # Shoring a hull rolled nothing and left "Secure the wreck" open (8B run
    # 148, T70, T73): lashing, bracing and fastening are work too.
    # "shore" stays with the mining trigger ("shore up the old tunnel", 7B run 30).
    ("secure", ("secure", "lash", "brace", "moor", "fasten", "batten", "wedge", "tether", "rig")),
)


def _verb_forms(verb: str) -> str:
    """A regex for a verb's own forms: forge/forged/forging, dig/digs/digging. Not "health" for "heal"."""
    if verb.endswith("e"):
        return verb[:-1] + r"(?:e|es|ed|ing)"
    return verb + r"(?:s|es|ed|ing|" + verb[-1] + r"ed|" + verb[-1] + r"ing)?"


_PLAYER_SUBJECT_RE = re.compile(r"\byou\b", re.I)
_OTHER_SUBJECT_RE = re.compile(r"\b(?:he|she|they)\b|\b[A-Z][a-z][\w'\u2019-]*\b")
_NOT_A_SUBJECT = frozenset({
    "The", "A", "An", "As", "When", "While", "Then", "But", "And", "Inside", "Outside", "Here", "There", "With",
    "Without", "After", "Before", "Once", "If", "It", "Its", "This", "That", "These", "Those", "Her", "His",
})


# A family word used as a noun ("the forge", "a hammer", "my temper").
_NOUN_BEFORE_RE = re.compile(
    r"\b(?:a|an|the|my|your|his|her|their|our|its|this|that|these|those|some|any|every|each)\s+(?:[\w'-]+\s+)?$", re.I
)
_OF_BEFORE_RE = re.compile(r"\bof\s+$", re.I)
_FOR_BEFORE_RE = re.compile(r"\bfor\s+$", re.I)
# A wish or a lesson is not a declared act: "i would love to learn how to forge steel" (T11).
_WISH_BEFORE_RE = re.compile(
    r"\b(?:would\s+(?:love|like)|want|wanted|wish|hope|hoping|like|learn|learning|teach\s+me|show\s+me|"
    r"know|knows)\s+(?:how\s+)?to\s+(?:[\w'-]+\s+){0,2}$",
    re.I,
)


_STARTS_THE_ACT_RE = re.compile(
    r"\b(?:start|starts|started|starting|begin|begins|began|beginning|make|makes|made|attempt\w*|try|tries|tried|"
    r"finish\w*|continue\w*|resume\w*)\s+(?:the|a|an|my|another|our|this|that)\s+(?:[\w'-]+\s+)?$",
    re.I,
)


def _act_word_is_verb(text: str, match: re.Match) -> bool:
    """Whether a family word heads something done, not a name, a noun or a wish."""
    before = text[: match.start()]
    # "start the dive the guild asked for" is the dive begun, not a thing named
    # (8B run 149, T5: no act was read and the turn rolled persuasion instead).
    if _NOUN_BEFORE_RE.search(before) and not _STARTS_THE_ACT_RE.search(before):
        return False
    # The object of "of" is a noun, and "for -ing" a purpose: "I pay @B $150 for a coil of mooring rope" rolled
    # craft for "mooring" and filed a Craft skill (staged full10, persist T3, T4). Grammar: no act of the player's.
    if _OF_BEFORE_RE.search(before) or (_FOR_BEFORE_RE.search(before) and match.group(0).lower().endswith("ing")):
        return False
    # "Blind Owl Forge": a capital inside a name, not the first word of a clause.
    if match.group(0)[:1].isupper() and re.search(r"\b[A-Z][\w'-]*\s+$", before):
        return False
    return True


# Since #85a this reading also rolls the dice, costs the energy, passes the
# clock and finishes quest steps, so a line that only names work is not the
# player doing it (#85 review): "I ask Finnian to sharpen my sword", "I watch
# Finnian polish the swords", "I tell Finnian I'll polish them after lunch".
# A request, a look or a promise before the verb hands the act to someone or
# to later, unless a fresh "I" takes it back ("I watch closely as I polish").
_HANDED_OFF_BEFORE_RE = re.compile(
    r"\b(?:ask|asks|asked|asking|tell|tells|told|telling|order|orders|ordered|beg|begs|begged|let|lets|"
    r"watch|watches|watched|watching|observe|observes|observed|see|sees|saw|say|says|said|"
    r"promise|promises|promised|agree|agrees|agreed|offer|offers|offered|plan|plans|planned|"
    r"intend|intends|wait(?:s|ed)?\s+for)\b",
    re.I,
)
_FRESH_PLAYER_SUBJECT_RE = re.compile(
    r"\b(?:i|we)\b(?!['\u2019](?:ll|d)\b|\s+(?:will|shall|would|could|might|can|may)\b)", re.I
)
# The content of a report, not an act: "report that the wreck has been picked clean".
_REPORTED_CLAUSE_RE = re.compile(
    r"\b(?:report|tell|say|explain|warn|mention|insist|claim|complain|swear|admit|announce|declare|confirm|"
    r"hear|learn|know|think|believe|suspect|guess|reckon|fear|hope)\w*\s+(?:[\w'’-]+\s+){0,3}(?:that|whether|if|how|why)\b",
    re.I,
)
# A passive right before the word: "has been picked clean", "was swept clean", "got wiped clean".
_PASSIVE_BEFORE_RE = re.compile(r"\b(?:been|was|were|is|are|be|being|get|gets|got|getting)\s+[\w'-]+(?:ed|en|t)\s*$", re.I)
# Someone else as the subject right before the verb: "as Finnian forges", "while he polishes".
_OTHER_DOER_BEFORE_RE = re.compile(r"\b(?:he|she|they)\s+(?:\w+ly\s+)?$|\b([A-Z][\w'\u2019-]*)\s+(?:\w+ly\s+)?$")
# Work put off to later in the same sentence: "I'll polish them after lunch".
_FUTURE_BEFORE_RE = re.compile(r"\b(?:i['\u2019]ll|we['\u2019]ll|i\s+will|we\s+will|going\s+to|gonna)\s+(?:[\w'-]+\s+){0,2}$", re.I)
_LATER_AFTER_RE = re.compile(
    r"\b(?:later|tomorrow|tonight|soon|next|after\s+(?:lunch|dinner|supper|breakfast|this|that|we|i)|in\s+the\s+morning)\b", re.I
)


def _act_is_players_now(text: str, match: re.Match, clause: str) -> bool:
    """Whether the player does this act now, in their own voice (#85 review).

    Not when it is inside quoted speech, in a question ("can I help you
    polish the blades?"), asked of or watched in someone else, done by a
    named or pronoun subject, or promised for later.
    """
    before = text[: match.start()]
    if before.count('"') % 2 == 1 or before.count("\u201c") > before.count("\u201d"):
        return False
    after = text[match.end():]
    clause_end = re.search(r"[,.;!?\n]", after)
    if clause_end and clause_end.group(0) == "?":
        return False
    if not clause_end and after.rstrip().endswith("?"):
        return False
    lead = re.split(r"\s+(?:and|then|but)\s+", clause)[-1]
    # What is reported is not done: "walk to the tally house to report that the
    # wreck has been picked clean" rolled athletics for "clean" and finished
    # "Salvage the wreck" (8B run 148, T40). Nor is the word after a passive
    # ("has been picked clean", "was swept clean") the player's act.
    if _REPORTED_CLAUSE_RE.search(lead) or _PASSIVE_BEFORE_RE.search(lead):
        return False
    handed = None
    for handed in _HANDED_OFF_BEFORE_RE.finditer(lead):
        pass
    if handed is not None and not _FRESH_PLAYER_SUBJECT_RE.search(lead[handed.end():]):
        return False
    other = _OTHER_DOER_BEFORE_RE.search(lead)
    name = other.group(1) if other else ""
    # "I help Finnian polish the swords" is the player's work too (Q1's own step).
    helping = re.search(r"\bhelp(?:s|ed|ing)?\s+(?:[\w'\u2019-]+\s+){1,3}(?:to\s+)?$", lead, re.I)
    if other and not helping and (not name or (name not in _NOT_A_SUBJECT and name not in {"I", "You", "We"} and not name.lower().endswith("ly"))):
        return False
    sentence_rest = re.split(r"[.!?\n]", after, maxsplit=1)[0]
    if _FUTURE_BEFORE_RE.search(lead) and _LATER_AFTER_RE.search(sentence_rest):
        return False
    return True


def declared_act(own_line: str) -> dict[str, Any] | None:
    """The hands-on act the player's own line declares: {"verb", "family", "phrase"}, or None."""
    text = str(own_line or "")
    # Only the clauses the player does now (app/act_clauses): a plan, a case,
    # a message for someone or a thing set in the mind is no act ("fix it in
    # my memory" rolled craft, 8B run 151 T13). Offsets are kept.
    try:
        from app.act_clauses import acts_now

        text = acts_now(text, keep_speech=True)
    except Exception:
        pass
    best: tuple[int, str, str] | None = None
    for family, verbs in _ACT_FAMILIES:
        for verb in verbs:
            for match in re.finditer(rf"\b{_verb_forms(verb)}\b", text, re.I):
                clause_start = max(text.rfind(mark, 0, match.start()) for mark in (",", ".", ";", "!", "?", "\n"))
                clause = text[clause_start + 1: match.start()]
                if _NEGATION_RE.search(clause) or _WISH_BEFORE_RE.search(clause):
                    continue
                if not _act_word_is_verb(text, match):
                    continue
                if not _act_is_players_now(text, match, clause):
                    continue
                if best is None or match.start() < best[0]:
                    best = (match.start(), family, verb)
                break
    if best is None:
        return None
    start, family, verb = best
    rest = text[start:]
    end = re.search(r"[,.;!?\n]|\s+(?:and|while|then|but)\s+", rest)
    phrase = (rest[: end.start()] if end else rest).strip()[:100]
    return {"verb": verb, "family": family, "phrase": phrase}


# What each family is to the engine (playtest #85a). "i polish the blades the
# best i can" was read here as a "mend" act, but the check table had no
# polish, and the cost table had none either, so the work rolled no dice and
# was costed like a glance. One reading now answers all three: which skill
# rolls, what kind of exertion it costs, and how long it takes.
ACT_FAMILY_RULES: dict[str, dict[str, Any]] = {
    "mend": {"skill": "craft", "kind": "physical", "minutes": 20},
    "smith": {"skill": "smithing", "kind": "physical", "minutes": 30},
    "cook": {"skill": "cooking", "kind": "general", "minutes": 20},
    "make": {"skill": "craft", "kind": "physical", "minutes": 30},
    "labour": {"skill": "athletics", "kind": "physical", "minutes": 25},
    "swim": {"skill": "athletics", "kind": "physical", "minutes": 20},
    "treat": {"skill": "healing", "kind": "general", "minutes": 10},
    "perform": {"skill": "performance", "kind": "talk", "minutes": 10},
    "secure": {"skill": "craft", "kind": "physical", "minutes": 25},
}

# Work on metal is smithing, whatever the verb: polishing a blade at an armory
# is metalwork, and a player with no smithing rolls it untrained (#85a).
_METAL_OBJECT_RE = re.compile(
    r"\b(?:blades?|swords?|axes?|knife|knives|daggers?|armou?rs?|mail|helms?|helmets?|horseshoes?|nails?|"
    r"steel|iron|bronze|metal|spears?|tongs|chains?|shields?|greaves|gauntlets?|hinges?)\b",
    re.I,
)
_MECHANISM_RE = re.compile(r"\b(?:mechanisms?|gadgets?|traps?|locks?|gears?|springs?|clockwork|pulleys?|winch(?:es)?)\b", re.I)
_POTION_RE = re.compile(r"\b(?:potions?|tinctures?|elixirs?|salves?|poultices?)\b", re.I)
_ORE_RE = re.compile(r"\b(?:ore|veins?|tunnels?|shafts?)\b", re.I)
# Routine work is still a roll, at an easier mark, and only a fumble hurts:
# a novice polishing a sword should not cut themselves two times in five.
_ROUTINE_VERBS = frozenset({"polish", "whet", "clean", "scrub", "sweep", "stack", "unload", "haul", "patch"})
# Family words that are not work in this line: "we split up", "fix my gaze on
# him", "treat her to a drink". Since #85a this list also keeps idioms off the
# dice, the energy and the clock (#85 review): "split the gold", "stack the
# coins", "build up my courage", "fix him with a look", "dig through my bag",
# "treat the innkeeper with respect".
_NOT_WORK_RE = re.compile(
    r"^(?:split\w*\s+(?:up|off)\b|fix\w*\s+(?:\w+\s+)?(?:gaze|eyes|stare|attention)\b|treat\w*\s+\w+(?:\s+\w+)?\s+to\s+"
    r"|split\w*\s+(?:it\b|(?:the|our|my)\s+(?:gold|coins?|money|silver|cost|bill|loot|take|pay|difference|reward)\b)"
    r"|stack\w*\s+(?:\w+\s+)?(?:coins?|gold|silver|chips?|cards?)\b"
    r"|sweep\w*\s+(?:my|his|her|their|a|the)\s+(?:\w+\s+)?(?:gaze|eyes|look|glance|hand|arm)\b"
    r"|hammer\w*\s+(?:on|at)\s+(?:the|a|his|her|their)\s+(?:\w+\s+)?(?:door|gate|wall|table|shutters?)\b"
    r"|build\w*\s+(?:up\b|(?:\w+\s+)?(?:courage|nerve|trust|rapport|confidence|reputation|hopes?)\b)"
    r"|fix\w*\s+\w+(?:\s+\w+)?\s+with\s+(?:a|an|my|the)\s+(?:\w+\s+)?(?:look|glare|stare|gaze|glance|eye)\b"
    # "fix it in my memory", "set the name in my mind" (8B run 151, T13: a craft roll and its cost).
    r"|(?:fix|set|hold|keep|lock)\w*\s+(?:\w+\s+){0,3}?in\s+(?:my|your|his|her|their|our)\s+(?:\w+\s+)?(?:memory|memories|mind|head|heart)\b"
    r"|dig\w*\s+(?:through|in|into|around\s+in)\s+(?:my|his|her|their|the|a)\s+(?:\w+\s+)?"
    r"(?:bag|pack|pockets?|purse|satchel|pouch|memory|memories|notes)\b"
    r"|treat\w*\s+\w+(?:\s+\w+)?\s+(?:like|as|kindly|fairly|badly|with\s+(?:\w+\s+)?"
    r"(?:respect|kindness|contempt|suspicion|disdain|courtesy|caution|scorn|deference))\b)",
    re.I,
)


def act_rules(own_line: str) -> dict[str, Any] | None:
    """The declared act with its check skill, cost kind and minutes, or None (playtest #85a).

    {"verb", "family", "phrase", "skill_code", "kind", "minutes", "routine"}.
    The single reading of a hands-on act that the dice (skill_checks), the
    body cost (player_resources) and the clock (world) all share.
    """
    act = declared_act(own_line)
    if not act:
        return None
    phrase = str(act.get("phrase") or "")
    if _NOT_WORK_RE.search(phrase):
        return None
    rules = ACT_FAMILY_RULES.get(act["family"])
    if not rules:
        return None
    skill = rules["skill"]
    if act["family"] in {"mend", "make"}:
        if _MECHANISM_RE.search(phrase):
            skill = "tinkering"
        elif _METAL_OBJECT_RE.search(phrase):
            skill = "smithing"
    elif act["family"] == "cook" and _POTION_RE.search(phrase):
        skill = "alchemy"
    elif act["family"] == "labour" and _ORE_RE.search(phrase):
        skill = "mining"
    return {
        **act,
        "skill_code": skill,
        "kind": rules["kind"],
        "minutes": int(rules["minutes"]),
        "routine": act["verb"] in _ROUTINE_VERBS,
    }


def act_handed_off(narration: str, own_line: str) -> dict[str, Any] | None:
    """The player's declared act done in the prose by someone else and never by "you".

    A measurement (playtest #77, T13: "fix a rusty sword for Bertram" became
    "Juliana takes the sword ... begins to sharpen the sword"). Returns
    {"verb", "family", "by", "sentence"} or None.
    """
    act = declared_act(own_line)
    if not act:
        return None
    verbs = dict(_ACT_FAMILIES)[act["family"]]
    verb_re = re.compile(r"\b(?:" + "|".join(_verb_forms(v) for v in verbs) + r")\b", re.I)
    unquoted = _QUOTE_RE.sub(" ", str(narration or ""))
    other: tuple[str, str, bool] | None = None  # (who, sentence, named)
    for _start, _end, sentence in sentence_spans(unquoted):
        for match in verb_re.finditer(sentence):
            if not _act_word_is_verb(sentence, match):
                continue  # "Bertram is at the forge" hands nothing off
            before = sentence[: match.start()]
            mine = list(_PLAYER_SUBJECT_RE.finditer(before))
            theirs = [m for m in _OTHER_SUBJECT_RE.finditer(before) if m.group(0) not in _NOT_A_SUBJECT]
            last_mine = mine[-1].start() if mine else -1
            last_theirs = theirs[-1].start() if theirs else -1
            if last_mine > last_theirs:
                return None
            if last_theirs >= 0 and (other is None or not other[2]):
                named = [m.group(0) for m in theirs if m.group(0)[:1].isupper() and m.group(0).lower() not in {"he", "she", "they"}]
                # A name beats a pronoun: "Juliana ... continues to sharpen" over "she begins to sharpen".
                if other is None or named:
                    other = (named[-1] if named else theirs[-1].group(0), sentence.strip()[:200], bool(named))
    if other is None:
        return None
    return {"verb": act["verb"], "family": act["family"], "by": other[0], "sentence": other[1]}


# --- Pronouns keep the sex the story set (8B #55) ---------------------------
# "Min is a woman in T1/T2 and 'his weathered face' in T4." The pin is in the
# contract, and the 8B still drifts. Only the sure case is mended: a sentence
# about one pinned person and nobody else (or the sentence right after it),
# outside speech, that uses only the other set. Anything with a second person
# in it, a "the man"/"the boy", or both sets is left as written.
_PERSON_NOUN_RE = re.compile(
    r"\b(?:man|men|woman|women|boy|boys|girl|girls|lad|lass|child|children|kid|baby|father|mother|son|daughter|"
    r"brother|sister|husband|wife|uncle|aunt|king|queen|prince|princess|lord|lady|sir|madam|gentleman|fellow|"
    r"stranger|figure|guard|guards|soldier|sailor|merchant|priest|priestess|widow|keeper|clerk|captain|youth|"
    r"elder|innkeeper|smith|fisherman|fishwife|someone|somebody|anyone|everyone|nobody|people|crowd|others?)\b",
    re.I,
)
_SETS = {
    "he": {"subject": "he", "object": "him", "possessive": "his", "reflexive": "himself"},
    "she": {"subject": "she", "object": "her", "possessive": "her", "reflexive": "herself"},
}
_WORDS_OF = {
    "he": re.compile(r"\b(?:he|him|his|himself)\b", re.I),
    "she": re.compile(r"\b(?:she|her|hers|herself)\b", re.I),
}
_OBJECT_FOLLOWERS = frozenset({
    "the", "a", "an", "some", "this", "that", "these", "those", "your", "my", "his", "their", "our", "its", "one",
    "two", "three", "no", "every", "each", "any", "all", "more", "what", "something", "anything", "nothing",
    "everything", "and", "or", "but", "to", "for", "with", "in", "into", "on", "onto", "at", "by", "from", "of",
    "off", "out", "up", "down", "over", "away", "back", "aside", "close", "closer", "again", "now", "too", "as",
    "then", "a", "go", "be", "is", "was", "you", "if", "so", "until", "while", "before", "after", "about",
})
_NOT_A_NOUN_AFTER_HIS = frozenset({
    "and", "or", "but", "to", "for", "with", "in", "on", "at", "by", "from", "of", "is", "was", "too", "now",
    "alone", "again", "as", "then",
})


def _mask_speech(text: str) -> str:
    """The text with quoted speech blanked to spaces, same length (a quote ends at a line break)."""
    out: list[str] = []
    inside = False
    for ch in text:
        if ch == "\n":
            inside = False
            out.append(ch)
            continue
        if ch == '"':
            inside = not inside
            out.append(" ")
            continue
        if ch == "“":
            inside = True
            out.append(" ")
            continue
        if ch == "”":
            inside = False
            out.append(" ")
            continue
        out.append(" " if inside else ch)
    return "".join(out)


def _next_word(text: str, end: int) -> str:
    match = re.match(r"\s*([A-Za-z']+)", text[end:])
    if not match or re.match(r"\s*[.,;:!?—-]", text[end:]):
        return ""
    return match.group(1).lower()


def _swap(word: str, target: str, text: str, end: int) -> str:
    low = word.lower()
    to = _SETS[target]
    if target == "she":
        if low == "his":
            nxt = _next_word(text, end)
            new = to["possessive"] if nxt and nxt not in _NOT_A_NOUN_AFTER_HIS else "hers"
        else:
            new = {"he": to["subject"], "him": to["object"], "himself": to["reflexive"]}.get(low, low)
    else:
        if low == "her":
            nxt = _next_word(text, end)
            new = to["object"] if (not nxt or nxt in _OBJECT_FOLLOWERS) else to["possessive"]
        else:
            new = {"she": to["subject"], "hers": to["possessive"], "herself": to["reflexive"]}.get(low, low)
    return new[:1].upper() + new[1:] if word[:1].isupper() else new


_GENDERED_THING_RE = re.compile(
    r"\b(?:mare|mares|filly|cow|cows|ewe|hen|sow|doe|nanny|stallion|colt|gelding|bull|ram|boar|buck|horse|horses|"
    r"pony|mule|donkey|dog|hound|bitch|cat|goat|ship|boat|skiff|vessel|barge|sloop|cutter|ketch)\b",
    re.I,
)


def pronoun_evidence(text: str, names: list[str]) -> dict[str, int]:
    """How many narration sentences naming this person use only he-words, only she-words.

    The pin's own evidence check: Elara Veyne, pinned "he" from one early mixed
    sentence, had "her fingers", "her face", "she says" mended to "his" and "he"
    in every scene (8B run 146, T76-T83). A turn whose named sentences all use
    the other set is the story correcting the pin, not the pin correcting the story.
    """
    source = str(text or "")
    clean = [str(n).strip() for n in names or [] if str(n or "").strip()]
    if not source or not clean:
        return {"he": 0, "she": 0}
    name_re = re.compile(r"\b(?:" + "|".join(re.escape(n) for n in sorted(clean, key=len, reverse=True)) + r")\b")
    masked = _mask_speech(source)
    counts = {"he": 0, "she": 0}
    for sentence in re.split(r"(?<=[.!?])[\"”’)]*[ \t]+|\n+", masked):
        if not name_re.search(sentence):
            continue
        plain = re.sub(r"\[\[[^\]]*\]\]", " ", sentence)
        has_he = bool(_WORDS_OF["he"].search(plain))
        has_she = bool(_WORDS_OF["she"].search(plain))
        if has_he == has_she:
            continue
        counts["he" if has_he else "she"] += 1
    return counts


def _object_pronoun_of(sentence: str, key: str) -> bool:
    """The sentence holds an object him/her of this set ("flicks to him", "clinging to her.")."""
    if key == "he":
        return bool(re.search(r"\bhim\b", sentence, re.I))
    for match in re.finditer(r"\bher\b", sentence, re.I):
        nxt = _next_word(sentence, match.end())
        if not nxt or nxt in _OBJECT_FOLLOWERS:
            return True
    return False


def _quote_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) of each quotation's inside, as _mask_speech reads them (a quote ends at a line break)."""
    spans: list[tuple[int, int]] = []
    opened = -1
    for i, ch in enumerate(text):
        if ch == "\n":
            opened = -1
        elif ch == '"':
            if opened < 0:
                opened = i + 1
            else:
                spans.append((opened, i))
                opened = -1
        elif ch == "“":
            opened = i + 1
        elif ch == "”" and opened >= 0:
            spans.append((opened, i))
            opened = -1
    return spans


_SELF_NAMING_RE = re.compile(r"\b(?:I['’]m|I am|my name|name['’]s|call me)\b", re.I)
# "I'll", "I'm", "I'd", "I've" are the speaker, never a second person (census run 8, S4, T10: Efa's "I'll" made her
# speech about Leofgyth look like it named a stranger, and "He's a scrivener ... he owes" was left).
_I_CONTRACTION_RE = re.compile(r"I['’](?:ll|m|d|ve)")
_RUN_PIECE_RE = re.compile(r"(?<=[.!?])[\"”’)]*[ \t]+")


def _mend_locked_runs(
    source: str,
    masked: str,
    people: list[dict[str, Any]],
    known_caps: set[str],
    others_re: re.Pattern[str] | None,
    edits: list[tuple[int, int, str]],
    fixes: list[dict[str, Any]],
) -> None:
    """A locked (census) person's he/she carried through a run of paragraphs that are about them alone.

    census run 8, S4: T8 "... he muses" and T15 "he greets" opened a new paragraph that named nobody after one that
    named the person, and the sentence pass drops its focus at every line break. A run is consecutive paragraphs
    whose narration (speech masked) names exactly one locked person, or nobody, with no other person, person noun,
    known name or unknown capital in it; from that person's first mention to the run's end, a sentence with only the
    other set's he/she is mended. A sentence with both sets, or the other set's object pronoun after the name, is
    left; so is any span another mend already touched.
    """
    taken = [(a, b) for a, b, _new in edits]

    def stranger(plain: str, person: dict[str, Any] | None) -> bool:
        probe = person["role_re"].sub(lambda m: " " * len(m.group(0)), plain) \
            if person is not None and person.get("role_re") is not None else plain
        if _PERSON_NOUN_RE.search(probe) or _GENDERED_THING_RE.search(plain):
            return True
        if others_re is not None and others_re.search(plain):
            return True
        capped = re.sub(r"\[\[[^\]]*\]\]", lambda m: " " * len(m.group(0)), plain)
        lead = len(capped) - len(capped.lstrip(" \t\"“'‘(—–-…."))
        for cap in re.finditer(r"\b[A-Z][\w'’-]*", capped):
            word = cap.group(0)
            if cap.start() <= lead or word in known_caps or _I_CONTRACTION_RE.fullmatch(word):
                continue
            if word.lower() in {"he", "she", "his", "her", "him", "it", "they", "the", "a", "an"}:
                continue
            return True
        return False

    focus: dict[str, Any] | None = None
    at = 0
    for para in masked.split("\n"):
        p_a, p_b = at, at + len(para)
        at = p_b + 1
        if not para.strip():
            continue
        pieces: list[tuple[int, int]] = []
        start = 0
        for m in _RUN_PIECE_RE.finditer(para):
            pieces.append((start, m.start()))
            start = m.end()
        pieces.append((start, len(para)))
        named = [p for p in people if p["re"].search(para)]
        if len(named) > 1 or (named and not named[0].get("locked")):
            focus = None
            continue
        person = named[0] if named else focus
        if person is None or any(stranger(para[a:b], person) for a, b in pieces if para[a:b].strip()):
            focus = None
            continue
        focus = person
        target = person["key"]
        wrong = "she" if target == "he" else "he"
        seen_name = not named
        for a, b in pieces:
            plain = para[a:b]
            hit = person["re"].search(plain)
            from_at = 0
            if not seen_name:
                if hit is None:
                    continue
                seen_name, from_at = True, hit.end()
                if _WORDS_OF["he"].search(plain[:hit.start()]) or _WORDS_OF["she"].search(plain[:hit.start()]):
                    continue
            if _WORDS_OF[target].search(plain) or not _WORDS_OF[wrong].search(plain[from_at:]):
                continue
            if _object_pronoun_of(plain[hit.end() if hit else 0:], wrong) and hit is not None:
                continue
            g_a, g_b = p_a + a, p_a + b
            if any(g_a < y and x < g_b for x, y in taken):
                continue
            changed = []
            for word in _WORDS_OF[wrong].finditer(plain):
                if word.start() < from_at:
                    continue
                new = _swap(word.group(0), target, plain, word.end())
                edits.append((g_a + word.start(), g_a + word.end(), new))
                taken.append((g_a + word.start(), g_a + word.end()))
                changed.append(f"{word.group(0)}->{new}")
            if changed:
                fixes.append({"name": person["name"], "pronouns": target, "changed": changed,
                              "sentence": source[g_a:g_b].strip()[:160], "where": "run"})


# The bare tag between two quotes of one speaker: ' he says. ', ', she adds quietly, ', ' Ernest replies. '.
_SAY_TAG_RE = re.compile(
    r"\s*[,.]?\s*(?:[Hh]e|[Ss]he|(?!You\b|I\b)[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:\w+ly\s+)?"
    r"(?:says|said|replies|replied|adds|added|continues|continued|answers|answered|mutters|muttered|murmurs|murmured|"
    r"explains|explained|admits|admitted|goes\s+on|went\s+on)(?:\s+\w+ly)?\s*[,.]?\s*"
)


def _mend_locked_in_speech(
    source: str,
    people: list[dict[str, Any]],
    known_caps: set[str],
    others_re: re.Pattern[str] | None,
    edits: list[tuple[int, int, str]],
    fixes: list[dict[str, Any]],
) -> None:
    """A locked (census) person's he/she in speech about them and in "you" sentences that address them.

    census run 4: Efa Knight is "she". T7, the baker on her: "Efa? The smith? He's quite
    skilled ... I've seen his work; he's talented ... he can be stubborn" (the speaker is no
    referent of a he/she in their own speech); T8: "\\"Efa,\\" you greet him again, as he works at
    his anvil." (the only other person is the player). Both were left by the narration pass,
    which reads no speech.

    1. Inside one quotation that names one locked person and nobody else, the sentences from
       the name on are mended, carried across the quote's following sentences until another
       person (or a stranger word) appears. A quote where the person may be the speaker (named
       in the paragraph's narration, or "I'm X") is left.
    2. A quotation that addresses one locked person ("Efa," / ", Efa!") and the narration after
       it up to the sentence's end, when that narration has "you" and no one else: mended.
    A sentence with both sets of pronouns has two candidates and is left.
    """
    locked = [p for p in people if p.get("locked")]
    taken = [(a, b) for a, b, _new in edits]

    def overlaps(a: int, b: int) -> bool:
        return any(a < y and x < b for x, y in taken)

    def stranger(chunk: str, person: dict[str, Any]) -> bool:
        probe = person["role_re"].sub(lambda m: " " * len(m.group(0)), chunk) if person.get("role_re") else chunk
        if _PERSON_NOUN_RE.search(probe) or _GENDERED_THING_RE.search(chunk):
            return True
        if others_re is not None and others_re.search(chunk):
            return True
        if any(p is not person and p["re"].search(chunk) for p in people):
            return True
        capped = re.sub(r"\[\[[^\]]*\]\]", lambda m: " " * len(m.group(0)), chunk)
        lead = len(capped) - len(capped.lstrip(" \t\"“'‘(—–-…."))
        own = {w for n in person["names"] for w in re.findall(r"[A-Z][\w'’-]*", n)}
        for cap in re.finditer(r"\b[A-Z][\w'’-]*", capped):
            word = cap.group(0)
            if cap.start() <= lead or word in known_caps or word in own:
                continue
            if word.lower() in {"he", "she", "his", "her", "him", "it", "they", "the", "a", "an", "i"} \
                    or _I_CONTRACTION_RE.fullmatch(word):
                continue
            # A capital after a sentence end inside the chunk opens a sentence.
            if re.search(r"[.!?…]\W*$", capped[:cap.start()]):
                continue
            return True
        return False

    def mend(a: int, b: int, person: dict[str, Any], from_at: int = 0) -> list[str]:
        chunk = source[a:b]
        target = person["key"]
        wrong = "she" if target == "he" else "he"
        changed = []
        for word in _WORDS_OF[wrong].finditer(chunk):
            if word.start() < from_at:
                continue
            new = _swap(word.group(0), target, chunk, word.end())
            edits.append((a + word.start(), a + word.end(), new))
            taken.append((a + word.start(), a + word.end()))
            changed.append(f"{word.group(0)}->{new}")
        return changed

    def both_sets(chunk: str) -> bool:
        return bool(_WORDS_OF["he"].search(chunk)) and bool(_WORDS_OF["she"].search(chunk))

    masked = _mask_speech(source)
    quotes = _quote_spans(source)
    for qa, qb in quotes:
        inner = source[qa:qb]
        named = [p for p in people if p["re"].search(inner)]
        if len(named) != 1 or named[0] not in locked:
            continue
        person = named[0]
        line_a = source.rfind("\n", 0, qa) + 1
        line_b = source.find("\n", qb)
        line_b = len(source) if line_b < 0 else line_b
        # "I'm" / "my name" names the speaker only with the person's name after it: '"I'm not sure what I could
        # tell you about Hild Slatehelm,"' is someone else on her (census run 12, T8).
        names_alt = "|".join(re.escape(n) for n in sorted(person["names"], key=len, reverse=True))
        self_named = any(re.match(r"\W*(?:is\s+)?(?:\w+\s+)?(?:" + names_alt + r")\b", inner[m.end():])
                         for m in _SELF_NAMING_RE.finditer(inner))
        speaker_maybe = bool(person["re"].search(masked[line_a:line_b])) or self_named
        target = person["key"]
        wrong = "she" if target == "he" else "he"
        # 1. Speech about the person.
        if not speaker_maybe:
            focus = False
            pos = 0
            for piece in re.split(r"(?<=[.!?…])[\"”’)]*\s+", inner):
                at = inner.find(piece, pos)
                pos = at + len(piece)
                if not piece.strip():
                    continue
                a, b = qa + at, qa + at + len(piece)
                hit = person["re"].search(piece)
                if hit is not None:
                    before = piece[:hit.start()]
                    if stranger(piece, person) or both_sets(piece) or _WORDS_OF["he"].search(before) \
                            or _WORDS_OF["she"].search(before) or _object_pronoun_of(piece[hit.end():], wrong):
                        focus = False
                        continue
                    focus = True
                    from_at = hit.end()
                elif focus and not stranger(piece, person) and not both_sets(piece):
                    from_at = 0
                else:
                    focus = False
                    continue
                if not _WORDS_OF[wrong].search(piece[from_at:]) or overlaps(a, b):
                    continue
                changed = mend(a, b, person, from_at)
                if changed:
                    fixes.append({"name": person["name"], "pronouns": target, "changed": changed,
                                  "sentence": piece.strip()[:160], "where": "speech"})
            # 1b. The same speaker's next quote, right after a bare speech tag: its first sentence, when it names
            # nobody, is still about the person (census run 12, T8: '"... about Hild Slatehelm," he says. "I've seen
            # him around, ..."' of Hild, she). One sentence only; anything less sure stays as written.
            nxt = next(((a2, b2) for a2, b2 in quotes if a2 > qb), None)
            if focus and nxt is not None and _SAY_TAG_RE.fullmatch(source[qb + 1:nxt[0] - 1]):
                a2, b2 = nxt
                first = re.split(r"(?<=[.!?…])[\"”’)]*\s+", source[a2:b2])[0]
                a, b = a2, a2 + len(first)
                if first.strip() and not any(p["re"].search(first) for p in people) \
                        and not stranger(first, person) and not both_sets(first) \
                        and _WORDS_OF[wrong].search(first) and not overlaps(a, b):
                    changed = mend(a, b, person)
                    if changed:
                        fixes.append({"name": person["name"], "pronouns": target, "changed": changed,
                                      "sentence": first.strip()[:160], "where": "speech_next"})
        # 2. The player addresses the person; the narration after the quote is about them.
        names_alt = "|".join(re.escape(n) for n in sorted(person["names"], key=len, reverse=True))
        if not (re.match(r"\s*(?:" + names_alt + r")\s*[,!]", inner)
                or re.search(r",\s*(?:" + names_alt + r")\s*[.!]*\s*$", inner)):
            continue
        close = qb + 1
        stop = close
        while stop < len(source) and source[stop] not in ".!?\n\"“":
            stop += 1
        seg = source[close:stop]
        if not re.search(r"\byou\b", seg, re.I) or stranger(seg, person) or both_sets(seg):
            continue
        if not _WORDS_OF[wrong].search(seg) or overlaps(close, stop):
            continue
        changed = mend(close, stop, person)
        if changed:
            fixes.append({"name": person["name"], "pronouns": target, "changed": changed,
                          "sentence": source[qa - 1:stop + 1].strip()[:160], "where": "addressed"})


def repair_pinned_pronouns(
    text: str,
    cast: list[dict[str, Any]],
    *,
    not_people: tuple[str, ...] | list[str] = (),
    others: tuple[str, ...] | list[str] = (),
) -> tuple[str, list[dict[str, Any]]]:
    """Mend a pinned he/she that flipped, in sentences only about that one person.

    ``cast``: [{"names": ["Min Yardley", "Min"], "key": "she"}, ...]. ``not_people``:
    capitalised names that are places or things, so they do not count as a
    second person. ``others``: names of known people with no pin; any of them in
    a sentence is a second person wherever it stands. Returns the text and one
    entry per mended sentence.

    Only the pronouns after the pinned name are mended, in a sentence that names
    that person and no one else, and in the next sentence when it names no one.
    Anything less certain is left as written: a wrong flip ("You call out to him"
    about Rafe made "her" for Mabel named later, 8B run 150, T24) is worse than
    the slip it meant to mend.

    A locked person (a census person, ``"census": True`` in the entry; only with
    AI_RPG_CENSUS on) is also mended in speech about them and in a "you" sentence
    that addresses them (_mend_locked_in_speech).
    """
    source = str(text or "")
    people = []
    for entry in cast or []:
        key = str((entry or {}).get("key") or "").strip().lower()
        names = [str(n).strip() for n in (entry or {}).get("names") or [] if str(n or "").strip()]
        if key in _SETS and names:
            pattern = re.compile(r"\b(?:" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\b")
            role = str((entry or {}).get("role") or "").strip()
            # The person's own trade beside their name ("Orenge Bouchard, the tavern keeper") is them, not a
            # second person (census people, whose trade is the census's: census run 3, T8).
            role_re = re.compile(r"\b" + re.escape(role) + r"s?\b", re.I) if role else None
            people.append({"name": names[0], "names": names, "key": key, "re": pattern, "role_re": role_re,
                           "locked": bool((entry or {}).get("census"))})
    if not source or not people:
        return source, []
    known_caps = set()
    for entry in cast or []:
        for name in (entry or {}).get("names") or []:
            known_caps.update(w for w in re.findall(r"[A-Z][\w'’-]*", str(name)))
    for name in not_people or ():
        known_caps.update(w for w in re.findall(r"[A-Z][\w'’-]*", str(name)))
    known_caps.update({"You", "Your", "Yours", "I", "God", "Gods"})
    other_names = [str(n).strip() for n in others or () if str(n or "").strip()]
    pinned_names = {str(n).strip().lower() for entry in cast or [] for n in (entry or {}).get("names") or []}
    other_names = [n for n in other_names if n.lower() not in pinned_names]
    others_re = (
        re.compile(r"\b(?:" + "|".join(re.escape(n) for n in sorted(other_names, key=len, reverse=True)) + r")\b")
        if other_names
        else None
    )
    masked = _mask_speech(source)
    pieces: list[tuple[int, int]] = []
    start = 0
    for match in re.finditer(r"(?<=[.!?])[\"”’)]*[ \t]+|\n+", masked):
        pieces.append((start, match.start()))
        start = match.end()
    pieces.append((start, len(masked)))
    edits: list[tuple[int, int, str]] = []
    fixes: list[dict[str, Any]] = []
    focus: dict[str, Any] | None = None
    carried = 0
    previous_end = 0
    for begin, end in pieces:
        if "\n" in masked[previous_end:begin]:
            focus = None
        previous_end = end
        plain = masked[begin:end]
        if not plain.strip():
            continue
        named = [p for p in people if p["re"].search(plain)]
        stripped = plain.lstrip()
        lead = len(plain) - len(stripped)
        # An animal or a boat can be the "her": "Odo finishes grooming the mare
        # and steps back, patting her gently" became "patting his" (7B run 39, T2).
        probe = plain
        if len(named) == 1 and named[0].get("role_re") is not None:
            probe = named[0]["role_re"].sub(lambda m: " " * len(m.group(0)), plain)
        stranger = bool(_PERSON_NOUN_RE.search(probe) or _GENDERED_THING_RE.search(plain))
        if not stranger and others_re is not None and others_re.search(plain):
            # A known person with no pin, even at the start of the sentence
            # where every word has a capital.
            stranger = True
        if not stranger:
            # A code tag is not a second person: "She gestures towards the inn,
            # The Gilded Heron [[L2]]" (7B run 20, T1) kept the wrong "She".
            capped = re.sub(r"\[\[[^\]]*\]\]", lambda m: " " * len(m.group(0)), plain)
            for cap in re.finditer(r"\b[A-Z][\w'’-]*", capped):
                if cap.start() == lead or cap.group(0) in known_caps:
                    continue
                if cap.group(0).lower() in {"he", "she", "his", "her", "him", "it", "they", "the", "a", "an"}:
                    continue
                stranger = True
                break
        # Both sets of pronouns in one sentence: a second person is in it. "She's
        # not Elias [[A]], but she knows him well" set the focus on Elias, and
        # the woman's next "she says, her voice" became "he says, his voice"
        # (8B run 135, T7).
        if len(named) == 1 and not stranger:
            has_he = bool(re.search(r"\b(?:he|him|his|himself)\b", plain, re.I))
            has_she = bool(re.search(r"\b(?:she|her|hers|herself)\b", plain, re.I))
            if has_he and has_she:
                focus = None
                continue
            # A he/she before the name is someone else's clause: "Her gaze flicks
            # to Rolf" and "He nods ... then turns his attention to Veyra" (8B
            # run 146, T70, T72), "You call out to him" with Mabel named later
            # and "Her gaze flicked between you and Rafe" (8B run 150, T24,
            # T36). The sentence and the one after it stay as written.
            name_at = named[0]["re"].search(plain)
            if name_at is not None and re.search(
                r"\b(?:he|him|his|himself|she|her|hers|herself)\b", plain[: name_at.start()], re.I
            ):
                focus = None
                continue
            # An object him/her of the other set beside the named person is the
            # one they act on: "Lettice's gaze flicks to him, and he shrinks into
            # his corner" was Hugh's (8B run 149, T21).
            wrong_set = "she" if named[0]["key"] == "he" else "he"
            if _object_pronoun_of(plain[name_at.end() if name_at else 0:], wrong_set):
                focus = None
                continue
        span_from = 0
        if len(named) == 1 and not stranger:
            focus, carried, person = named[0], 0, named[0]
            name_at = person["re"].search(plain)
            span_from = name_at.end() if name_at else len(plain)
        elif not named and not stranger and focus is not None and carried < 1:
            carried += 1
            person = focus
        else:
            focus = None
            continue
        target = person["key"]
        wrong = "she" if target == "he" else "he"
        if _WORDS_OF[target].search(plain) or not _WORDS_OF[wrong].search(plain[span_from:]):
            continue
        changed = []
        for word in _WORDS_OF[wrong].finditer(plain):
            if word.start() < span_from:
                continue
            new = _swap(word.group(0), target, plain, word.end())
            edits.append((begin + word.start(), begin + word.end(), new))
            changed.append(f"{word.group(0)}->{new}")
        fixes.append({"name": person["name"], "pronouns": target, "changed": changed, "sentence": source[begin:end].strip()[:160]})
    locked = [p for p in people if p["locked"]]
    if locked:
        _mend_locked_in_speech(source, locked, known_caps, others_re, edits, fixes)
        _mend_locked_runs(source, masked, people, known_caps, others_re, edits, fixes)
    if not edits:
        return source, []
    out = source
    for a, b, new in sorted(edits, reverse=True):
        out = out[:a] + new + out[b:]
    return out, fixes


# ---------------------------------------------------------------------------
# Op, packet and meta text in the prose (7B run 5, #131 and #83)
# ---------------------------------------------------------------------------

# A DSL op written out as prose: "The GOAL is to finish the task." The op
# keywords are capitals in the ask; prose never capitalises them.
_OP_KEYWORD_LINE_RE = re.compile(r"^\s*The (?:GOAL|FOCUS|NPC|SCENE|PLACE|ROLE|MOOD) is\b")
# A roster label left on its own line: "Roger [[A]]", "The Blind Pike [[L7]]",
# "Abel Hollis [[D]] (D) - woodcutter (on duty (shift 08:00-18:00))". A name
# (a few capitalised words) and a code, then at most a parenthetical and a
# dash tail, with no sentence end and no speech. A list line ("- Name [[D]]:
# three barrels") starts with its marker and is not touched.
_LABEL_LINE_RE = re.compile(
    r"^\s*(?:The\s+)?[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,4}\s*\[\[[A-Z][A-Z0-9]{0,4}\]\]"
    r"(?:\s*\((?:[^()]|\([^()]*\))*\))*"
    r"(?:\s*[-–—]\s*[^.!?\"“\n]*)?\s*$"
)
# The clerk's own packet line, pasted (world._clerk_holdings_here): "Beatrix Grisham [[B]] holds: crisp, lemon".
_HOLDINGS_LINE_RE = re.compile(
    r"^\s*(?:The\s+)?[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,4}\s*\[\[[A-Z]{1,3}\]\]\s+holds:\s+[^.!?\"“\n]*\.?\s*$"
)
# A packet field pasted as a header over its list: "Mabel Wadley (code A)
# already_said:" and the remembered lines under it (staged full4,
# relationships T6). A name with "(code X)" or a packet key, ending in a colon.
_PACKET_HEADER_LINE_RE = re.compile(
    r"^\s*(?:The\s+)?[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,4}\s*(?:\[\[[A-Z]{1,3}\]\]\s*)?"
    r"(?:\(code\s+[A-Z]{1,3}\)\s*(?:[a-z]+(?:[_ ][a-z]+){0,3})?|[a-z]+(?:_[a-z]+)+)\s*:\s*$"
)
# Stage directions about the scene itself, not about what happens in it.
_STAGE_SENTENCE_RE = re.compile(
    # A shift to somewhere, or a shift and nothing else, is about the scene as
    # a construct. "The scene shifts slightly, the light from the oil lamps
    # shifting with ..." describes the room and stays (7B run 10, T3).
    # 7B run 30, T0: "The tannery and the mole catcher offer two concrete
    # hooks: assist in mole control or ignore him." (the prompt's own word).
    r"^.*?\b(?:concrete\s+hooks?|(?:offer|offers|present|presents|provide|provides)\s+(?:\w+\s+){0,2}hooks?\s*:)"
    r"|^\s*The\s+(?:focus|scene)\s+(?:now\s+)?(?:shifts|changes)(?:\s+\w+ly)?"
    r"(?=\s*[.!]|\s+(?:to|towards?|back|again|away|from|elsewhere)\b)"
    r"|^\s*The\s+(?:focus|scene)\s+(?:now\s+)?is\s+about\s+to\s+(?:change|shift)\b"
    # 7B run 6, T6: "The scene ends with you standing in the town square, the
    # deal made and the clock ticking."
    r"|^\s*The\s+scene\s+(?:now\s+)?(?:ends|closes|draws\s+to\s+a\s+close|comes\s+to\s+an?\s+(?:end|close))\b"
    # 7B run 7, T3: "The scene is focused on the job of cleaning the decks,
    # with Oriel Rendle [[A]] as the central figure."
    r"|^\s*The\s+(?:scene|focus)\s+(?:is|remains|stays)\s+(?:now\s+)?(?:focused|centred|centered|fixed)\s+on\b"
    # 7B run 18, T1: "The conversation with Wymarc ends here."
    r"|^\s*The\s+(?:conversation|exchange|scene)(?:\s+with\s+[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*)?)?"
    r"\s+(?:ends|is\s+over|closes)\s+(?:here|now|for\s+now)\b",
    re.I,
)
# A quotation closed twice: '"Thanks, Oldfield.""' (7B run 6, T9).
_DOUBLE_CLOSE_RE = re.compile(r"([.!?,…—-])([\"”])[\"”](?=\s|$)")
# The engine's status line: "You are fine, with 19/20 health."
# A health count as the engine keeps it, N/M: "with 12/20 health", and "is now at 17/20 health"
# (staged run 2026-11-23 full6, fighting T45). The roster's stat line is _STAT_LINE_RE.
_STATUS_SENTENCE_RE = re.compile(r"\b\d+\s*/\s*\d+\s+(?:health|hp|hit\s+points)\b", re.I)
# Packet keys and item ids: open_offers, brass_key.
_SNAKE_RE = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")
# Markdown emphasis, which the page shows as raw marks: _Sea Sprite_, *Saltsort*.
_MD_BOLD_RE = re.compile(r"\*\*([^*\n]+?)\*\*")
_MD_STAR_RE = re.compile(r"(?<![\w*])\*([^*\s][^*\n]*?)\*(?![\w*])")
_MD_UNDER_RE = re.compile(r"(?<![\w])_([^_\s][^_\n]*?)_(?![\w])")
# A play-script speaker label: 'Dunstan [[A]]: "I'll fetch a few more."' (7B
# run 30, T6; run 5 T14, T47, T90). It becomes 'Dunstan [[A]] says, "..."'.
_SCRIPT_LABEL_RE = re.compile(
    r"(?m)^(?P<lead>[ \t]*)(?P<who>(?!You\b)[A-Z][\w'’-]+(?:[ \t]+[A-Z][\w'’-]+){0,2}(?:[ \t]*\[\[[A-Z][A-Z0-9]{0,4}\]\])?)"
    # 'Maud Venn [[A]], tallyman: "Good morning."' (run 32 T0): the role goes with the colon.
    r"(?:,[ \t]*(?:the[ \t]+)?[a-z][a-z'’ -]{0,40}?)?"
    r"[ \t]*:[ \t]*(?P<q>[\"“])"
)
# A full stop closing a line that a lowercase tag follows: '...before noon."
# you ask Dunstan' (7B run 30, T8) reads '...before noon," you ask Dunstan'.
_PERIOD_BEFORE_TAG_RE = re.compile(
    r"(?P<pre>[^\s,?!.…])\.(?P<q>[\"”])(?P<tag>\s+(?:you|he|she|they)\s+(?:say|says|ask|asks|reply|replies|answer|answers|"
    r"add|adds|call|calls|murmur|murmurs|whisper|whispers)\b)"
)
# One underscore glued to the front of a plain word: "Is the _hull worth patching" (7B run 29).
_STRAY_UNDERSCORE_RE = re.compile(r"(?<![\w\[_])_([A-Za-z][a-z]+)\b(?!_)")
# An attitude label pasted as an adjective: "gives you a Dismissive look".
_ATTITUDE_WORDS = (
    "Antagonistic", "Apprehensive", "Condescending", "Cordial", "Dismissive", "Neutral", "Warm", "Hostile",
)
_ATTITUDE_LABEL_RE = re.compile(
    r"\b((?:a|an|the|his|her|their)\s+)(" + "|".join(_ATTITUDE_WORDS) + r")(\s+(?:\w+\s+)?"
    r"(?:look|glance|stare|smile|nod|tone|expression|air|frown|scowl|shrug|silence|manner|voice)s?)\b"
)
# A band word used as an amount of coin: "a moderate bag of coin".
_BAND_COIN_RE = re.compile(
    r"\b(?:a|an)\s+(?:trivial|small|moderate|large|huge)\s+(?:bag|purse|pouch|sum|amount|handful|pile|stack)"
    r"\s+of\s+(?:coins?|gold)\b",
    re.I,
)


# A run of letters from the Cyrillic, Greek, Armenian, Hebrew, Arabic, CJK,
# Japanese, Hangul or Thai blocks, with any Latin letters glued to it.
_FOREIGN_SCRIPT_TOKEN_RE = re.compile(
    r"[^\W\d_]*[Ͱ-ϿЀ-ԯ԰-֏֐-׿؀-ۿ฀-๿぀-ヿ㐀-䶿一-鿿가-힯]"
    r"[^\s.,;:!?\"“”'’)\]]*"
)


_SIGIL_CODE_RE = re.compile(r"(?<![\w\[@#!&])[@#!&]([LIEQ]\d{1,4})(?![\w])")


def _repair_codes(text: str, names: dict[str, str] | None, fixes: list[dict[str, Any]]) -> str:
    """The engine's code shapes the prose echoed, put back to the one form the page shows (full3 run).

    - "the merchant [[H]] @H", "[[H]], @H, who": the line code beside its tag goes ("[[H]]").
    - "worn boots [[I1]]!a worn item": an item tag with its packet text glued on keeps the tag only.
    - a bare "@A" (the player's own words echoed, "Thank you, @A."): the person's name in speech,
      the tag "[[A]]" outside it; a code the records do not know is left as written.
    """
    out = text
    doubled = re.findall(r"\[\[([A-Z][A-Z0-9]{0,3})\]\],?\s*@\1(?![\w])", out)
    if doubled:
        out = re.sub(r"(\[\[([A-Z][A-Z0-9]{0,3})\]\]),?\s*@\2(?![\w])", r"\1", out)
        fixes.append({"why": "code_beside_tag", "text": ", ".join(doubled[:4])})
    glued = re.findall(r"\[\[I\d+\]\]![^.,;!?\"“”\n]*", out)
    if glued:
        out = re.sub(r"(\[\[I\d+\]\])![^.,;!?\"“”\n]*", r"\1", out)
        fixes.append({"why": "item_tag_glued_text", "text": ", ".join(glued[:4])[:160]})
    known = {str(k).upper(): str(v or "").strip() for k, v in (names or {}).items() if k}
    # The player's typed codes of a job, place, item or event echoed bare ("@Q1 is done", "#L2", "!I3"):
    # in speech the record's name, outside it the tag the page shows (staged full6, factions T3).
    numbered = [m.group(1) for m in _SIGIL_CODE_RE.finditer(out) if m.group(1) in known]
    if numbered:
        pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", out)
        for index, piece in enumerate(pieces):
            spoken = index % 2 == 1

            def swap_numbered(m: re.Match[str], spoken: bool = spoken) -> str:
                code = m.group(1)
                if code not in known:
                    return m.group(0)
                return known[code] if spoken and known[code] else f"[[{code}]]"

            pieces[index] = _SIGIL_CODE_RE.sub(swap_numbered, piece)
        out = "".join(pieces)
        fixes.append({"why": "bare_record_code", "text": ", ".join(numbered[:4])})
    bare = [m.group(1) for m in re.finditer(r"(?<![\w\[@])@([A-Z]{1,3})(?![\w])", out) if m.group(1) in known]
    if bare:
        pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", out)
        for index, piece in enumerate(pieces):
            spoken = index % 2 == 1

            def swap(m: re.Match[str], spoken: bool = spoken) -> str:
                code = m.group(1)
                if code not in known:
                    return m.group(0)
                return known[code] if spoken and known[code] else f"[[{code}]]"

            pieces[index] = re.sub(r"(?<![\w\[@])@([A-Z]{1,3})(?![\w])", swap, piece)
        out = "".join(pieces)
        fixes.append({"why": "bare_person_code", "text": ", ".join(bare[:4])})
    out = _repair_letter_codes(out, known, fixes)
    return out


# A one-letter person code standing as a name with no mark at all, outside
# speech: "B is in her mid-forties", "B's eyes flick to yours", "B sets the
# package aside" (staged full4, factions T8). Only where a name stands (a
# sentence's start, or after "and"/"as"/"while"/"when"/"but"/"then"), only a
# code the records hold, never "I". "A" is an English word, so it counts
# only before a possessive or a verb no article goes before.
_LETTER_CODE_LEAD = r"(?:(?<=^)|(?<=[.!?…]\s)|(?<=[.!?…][\"”]\s)|(?<=\n)|(?<=\band\s)|(?<=\bas\s)|(?<=\bwhile\s)|(?<=\bwhen\s)|(?<=\bbut\s)|(?<=\bthen\s))"
_LETTER_CODE_RE = re.compile(_LETTER_CODE_LEAD + r"([B-HJ-Z])(?=['’]s\b|\s+[a-z])")
_A_CODE_RE = re.compile(
    _LETTER_CODE_LEAD + r"(A)(?=['’]s\b|\s+(?:is|was|has|had|says|said|asks|asked|nods|nodded|sets|set|turns|turned|"
    r"looks|looked|smiles|smiled|takes|took|watches|watched|leans|leaned|stands|stood|replies|replied)\b)"
)


# The same bare code after the person's role, where a name stands beside its noun: "The weaver C
# watches the exchange" (full5 relationships T7). "the <one or two lower-case words> <code>" then a
# verb, a possessive or a clause mark. Nouns that take a letter as a label ("gate B", "ward C",
# "plan B", "the letter A") are not a role.
_ROLE_LETTER_CODE_RE = re.compile(
    r"\b((?:[Tt]he|[Tt]his|[Tt]hat)\s+(?:[a-z][a-z'’-]+\s+){0,1}"
    r"(?!(?:letter|gate|ward|wing|block|row|plan|grade|class|type|rank|level|floor|room|cell|door|section|"
    r"vitamin|column|line|note|key|option|exit|platform|bay|dock|pier|tier|unit|sector|zone|hall|stall)\s)"
    r"[a-z][a-z'’-]+\s+)([A-HJ-Z])(?=['’]s\b|\s+[a-z]|\s*[,;])"
)


def _repair_letter_codes(text: str, known: dict[str, str], fixes: list[dict[str, Any]]) -> str:
    letters = {code for code in known if len(code) == 1}
    if not letters:
        return text
    pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", text)
    found: list[str] = []
    for index in range(0, len(pieces), 2):
        def swap(m: re.Match[str]) -> str:
            code = m.group(1)
            if code not in letters:
                return m.group(0)
            found.append(code)
            return f"[[{code}]]"

        def swap_role(m: re.Match[str]) -> str:
            code = m.group(2)
            if code not in letters:
                return m.group(0)
            found.append(code)
            return f"{m.group(1)}[[{code}]]"

        piece = _LETTER_CODE_RE.sub(swap, pieces[index])
        piece = _ROLE_LETTER_CODE_RE.sub(swap_role, piece)
        pieces[index] = _A_CODE_RE.sub(swap, piece)
    if found:
        fixes.append({"why": "bare_letter_code", "text": ", ".join(sorted(set(found)))})
    return "".join(pieces)


# The engine's clock-and-setting line pasted into the prose: "It's 09:51 in the morning on Day 1 of
# frontier fantasy where hedge magic is an." (full3 magic T14). A clock time with a day number.
_QUOTED_SPANS_RE = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”")
# A markdown link: [words](address). The words stay.
_MD_LINK_RE = re.compile(r"\[\s*((?:[^\[\]\n]|\[\[[A-Z][A-Z0-9]{0,4}\]\])+?)\s*\]\(\s*[^)\s]+\s*\)")
# Markdown header marks at a line's start.
_MD_HEADER_RE = re.compile(r"(?m)^[ \t]*#{1,6}[ \t]+")
# A person's health as the roster shows it: "(H) - H: 19/20", "H: 19/20 health".
_STAT_LINE_RE = re.compile(r"\b[A-Z]{1,3}\d{0,2}\s*:\s*\d{1,4}\s*/\s*\d{1,4}\b")
# A bare list header: "You see:", "Here:", "Present:".
_LIST_HEADER_LINE_RE = re.compile(r"^\s*(?:You\s+(?:see|notice|spot)|Here|Present|People(?:\s+here)?|Nearby)\s*:\s*$", re.I)
_CLOCK_DAY_SENTENCE_RE = re.compile(r"\b\d{1,2}:\d{2}\b.*\bDay\s+\d+\b|\bDay\s+\d+\b.*\b\d{1,2}:\d{2}\b", re.I)


# A rule sentence of the packet repeated in the story: five words in a row, outside speech, from the
# packet's own rule strings (the check outcome's "means", the act-outcome and clerk rules). staged run
# 2026-11-23 full6, fighting T13 and T41: "it goes wrong or falls short: the work is not done", copied
# from resolved_checks[].means / act_outcome.means. The test is the packet text, not a phrase list
# (turn_dsl.cut_contract_echo does the same for the op list).
_PACKET_ECHO_RUN = 5
_PACKET_ECHO_WORD_RE = re.compile(r"[a-z]+")
_PACKET_SHINGLES: frozenset[tuple[str, ...]] | None = None


def _packet_rule_strings() -> list[str]:
    out: list[str] = []
    try:
        from app.skill_checks import _ACT_OUTCOME_WORDS

        out.extend(str(v) for v in _ACT_OUTCOME_WORDS.values())
    except Exception:
        pass
    try:
        from app.turn_dsl import ACT_OUTCOME_RULE, CLERK_RULE

        out.extend([ACT_OUTCOME_RULE, CLERK_RULE])
    except Exception:
        pass
    return out


def _packet_shingles() -> frozenset[tuple[str, ...]]:
    global _PACKET_SHINGLES
    if _PACKET_SHINGLES is None:
        runs: set[tuple[str, ...]] = set()
        for rule in _packet_rule_strings():
            words = _PACKET_ECHO_WORD_RE.findall(rule.lower())
            runs.update(tuple(words[i:i + _PACKET_ECHO_RUN]) for i in range(len(words) - _PACKET_ECHO_RUN + 1))
        _PACKET_SHINGLES = frozenset(runs)
    return _PACKET_SHINGLES


def repeats_packet_rule(sentence: str) -> bool:
    """The sentence, outside its speech, repeats five words in a row of a packet rule string."""
    words = _PACKET_ECHO_WORD_RE.findall(_QUOTED_SPANS_RE.sub(" ", str(sentence or "")).lower())
    shingles = _packet_shingles()
    return any(tuple(words[i:i + _PACKET_ECHO_RUN]) in shingles for i in range(len(words) - _PACKET_ECHO_RUN + 1))


_CODE_FENCE = "```"
# A literal backslash-n written as text (staged run 2026-11-23 full6, relationships T8: "\n" between paragraphs).
_LITERAL_NEWLINE_RE = re.compile(r"(?<!\\)(?:\\r)?\\n")
# A signed sum before a coin word: "handing over -2 gold" (staged run 2026-11-23 full6, map T15). The story
# says amounts as amounts; which way they go is the sentence's.
_SIGNED_SUM_RE = _coin_re(lambda C: re.compile(r"(?<![\w+\-])[-+−]\s?(?=\d[\d,]*\s+" + C + r")", re.I))


def cut_code_fence(text: str) -> tuple[str, str]:
    """(story kept, tail cut) at the first code fence: what follows a ``` is the model talking about the task
    (staged run 2026-11-23 full6, relationships T10: "```scss ... Could you send over a complete world
    state?"). With no fence: (text, "")."""
    source = str(text or "")
    if source.lstrip().startswith(_CODE_FENCE):
        # A reply wrapped whole in a fence: the opening fence line goes, the story in it stays.
        rest = source.lstrip()
        newline = rest.find("\n")
        source = rest[newline + 1:] if newline >= 0 else ""
    at = source.find(_CODE_FENCE)
    if at < 0:
        return source, ""
    return source[:at].rstrip(), source[at:]


def unescape_literal_newlines(text: str) -> str:
    """Literal "\\n" written as text becomes the line break it stands for."""
    return _LITERAL_NEWLINE_RE.sub("\n", str(text or ""))


def repair_meta_leaks(text: str, names: dict[str, str] | None = None) -> tuple[str, list[dict[str, Any]]]:
    """
    Narrow repairs of exact engine shapes in the prose; the rest is left as written.

    Lines that are an op or a roster label go; stage-direction and status-line
    sentences go; packet keys lose their underscores; markdown marks go and
    keep their words; a pasted attitude label is lowercased; code shapes the
    prose echoed are put back (_repair_codes; ``names``: person code -> name).
    Returns the text and one entry per repair. Nothing is cut when the cut
    would leave no prose.
    """
    source = str(text or "")
    if not source.strip():
        return source, []
    fixes: list[dict[str, Any]] = []
    unescaped = unescape_literal_newlines(source)
    if unescaped != source:
        fixes.append({"why": "literal_newline", "count": len(_LITERAL_NEWLINE_RE.findall(source))})
        source = unescaped
    kept_story, fence_tail = cut_code_fence(source)
    if kept_story != source and kept_story.strip():
        fixes.append({"why": "code_fence_tail", "text": (fence_tail or _CODE_FENCE).strip()[:160]})
        source = kept_story
    source = _repair_codes(source, names, fixes)
    # A markdown link keeps its words, never its address: "[ Arnulf Gilchrist [[A]] ](https://...)"
    # (full5 factions T13). Nothing outside the game belongs in the story.
    links = [m.group(0) for m in _MD_LINK_RE.finditer(source)]
    if links:
        source = _MD_LINK_RE.sub(lambda m: m.group(1).strip(), source)
        fixes.append({"why": "markdown_link", "text": ", ".join(links[:2])[:160]})
    # Markdown header marks keep the heading's words: "##### Stookworth" (full5 skills T10).
    headers = [m.group(0) for m in _MD_HEADER_RE.finditer(source)]
    if headers:
        source = _MD_HEADER_RE.sub("", source)
        fixes.append({"why": "markdown_header", "text": ", ".join(h.strip() for h in headers[:4])[:160]})
    code_fixes = list(fixes)
    lines = source.split("\n")
    kept_lines: list[str] = []
    in_packet_block = False
    for line in lines:
        if line.strip() and _STAT_LINE_RE.search(_QUOTED_SPANS_RE.sub("", line)):
            # The roster's health line pasted: "a woman (H) - H: 19/20" (full5 factions T19).
            fixes.append({"why": "stat_line", "text": line.strip()[:160]})
            if kept_lines and _LIST_HEADER_LINE_RE.match(kept_lines[-1]):
                # Its "You see:" header goes with it.
                fixes.append({"why": "stat_header_line", "text": kept_lines.pop().strip()[:160]})
            continue
        if in_packet_block:
            # The block's items: the unquoted lines right under the header, up to a blank line.
            if line.strip() and not re.search(r"[\"“”]", line):
                fixes.append({"why": "packet_block_line", "text": line.strip()[:160]})
                continue
            in_packet_block = False
        if _PACKET_HEADER_LINE_RE.match(line):
            fixes.append({"why": "packet_header_line", "text": line.strip()[:160]})
            in_packet_block = True
            continue
        if _OP_KEYWORD_LINE_RE.match(line):
            fixes.append({"why": "op_line", "text": line.strip()[:160]})
            continue
        if line.strip() and "[[" in line and _LABEL_LINE_RE.match(line):
            fixes.append({"why": "label_line", "text": line.strip()[:160]})
            continue
        if line.strip() and "[[" in line and _HOLDINGS_LINE_RE.match(line):
            # The clerk's packet line pasted whole (staged-full 2026-11-22, items T48).
            fixes.append({"why": "holdings_line", "text": line.strip()[:160]})
            continue
        kept_lines.append(line)
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(kept_lines)).strip()
    if not out:
        # All leak: nothing is cut (the line drops are undone), only the code shapes stay repaired.
        return source, code_fixes
    # The clock-and-setting line goes whole, before the clock pieces are cut out of it.
    if any(_CLOCK_DAY_SENTENCE_RE.search(_QUOTED_SPANS_RE.sub("", s)) for _a, _b, s in sentence_spans(out)):
        trimmed, dropped = drop_sentences(out, lambda s: bool(_CLOCK_DAY_SENTENCE_RE.search(_QUOTED_SPANS_RE.sub("", s))),
                                          floor=1)
        if dropped:
            out = trimmed
            fixes.extend({"why": "engine_clock_line", "text": s[:160]} for s in dropped)
    # The engine's clock and duty shifts, outside speech: "It is morning,
    # 08:00." (7B run 40, T0), "the sun high in the clear sky at 08:30" (run
    # 29), "on duty from 08:00 to 18:00" and "(on duty (shift 08:00-18:00))"
    # (run 5, T12). The words around them stay.
    clock_pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", out)
    for index in range(0, len(clock_pieces), 2):
        piece = clock_pieces[index]
        for pattern in (
            r"\s*\((?:on|off)\s+duty\b[^()]*(?:\([^()]*\))?[^()]*\)",
            r",?\s+(?:on|off)\s+duty\s+from\s+\d{1,2}:\d{2}\s+(?:to|until|-)\s+\d{1,2}:\d{2}",
            r",\s*\d{1,2}:\d{2}(?=[.!?,;])",
            r"\s+at\s+\d{1,2}:\d{2}(?=[.!?,;])",
            # After a dash or "of": "A distant bell rings, marking the hour—08:17." (8B run 125, T3).
            r"\s*(?:[—–]|\s-|:|\bof\b|\bis\b)\s*\d{1,2}:\d{2}(?=[.!?,;])",
        ):
            new, n = re.subn(pattern, "", piece, flags=re.I)
            if n:
                fixes.append({"why": "engine_clock", "count": n})
                piece = new
        clock_pieces[index] = piece
    out = "".join(clock_pieces)

    def _meta_sentence(sentence: str) -> bool:
        return bool(_STAGE_SENTENCE_RE.match(sentence) or _STATUS_SENTENCE_RE.search(sentence)
                    or repeats_packet_rule(sentence))

    if any(_meta_sentence(s) for _a, _b, s in sentence_spans(out)):
        trimmed, dropped = drop_sentences(out, _meta_sentence, floor=1)
        if dropped:
            out = trimmed
            for sentence in dropped:
                if _STATUS_SENTENCE_RE.search(sentence):
                    why = "status_line"
                elif _STAGE_SENTENCE_RE.match(sentence):
                    why = "stage_direction"
                else:
                    why = "packet_rule_echo"
                fixes.append({"why": why, "text": sentence[:160]})

    sign_pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", out)
    signed = 0
    for index in range(0, len(sign_pieces), 2):
        new, n = _SIGNED_SUM_RE.subn("", sign_pieces[index])
        if n:
            signed += n
            sign_pieces[index] = new
    if signed:
        out = "".join(sign_pieces)
        fixes.append({"why": "signed_sum", "count": signed})

    for pattern, why in ((_MD_BOLD_RE, "markdown"), (_MD_STAR_RE, "markdown"), (_MD_UNDER_RE, "markdown")):
        found = [m.group(0) for m in pattern.finditer(out)]
        if found:
            out = pattern.sub(r"\1", out)
            fixes.append({"why": why, "text": ", ".join(found[:4])[:160]})
    scripted = [m.group("who") for m in _SCRIPT_LABEL_RE.finditer(out)]
    if scripted:
        out = _SCRIPT_LABEL_RE.sub(lambda m: f"{m.group('lead')}{m.group('who')} says, {m.group('q')}", out)
        fixes.append({"why": "script_label", "text": ", ".join(scripted[:4])[:160]})
    tagged = [m.group(0) for m in _PERIOD_BEFORE_TAG_RE.finditer(out)]
    if tagged:
        out = _PERIOD_BEFORE_TAG_RE.sub(r"\g<pre>,\g<q>\g<tag>", out)
        fixes.append({"why": "period_before_tag", "text": ", ".join(tagged[:4])[:160]})
    stray = [m.group(0) for m in _STRAY_UNDERSCORE_RE.finditer(out)]
    if stray:
        out = _STRAY_UNDERSCORE_RE.sub(r"\1", out)
        fixes.append({"why": "stray_underscore", "text": ", ".join(stray[:4])[:160]})
    keys = [m.group(0) for m in _SNAKE_RE.finditer(out)]
    if keys:
        out = _SNAKE_RE.sub(lambda m: m.group(0).replace("_", " "), out)
        fixes.append({"why": "packet_key", "text": ", ".join(keys[:4])[:160]})
    doubled = [m.group(0) for m in _DOUBLE_CLOSE_RE.finditer(out)]
    if doubled:
        out = _DOUBLE_CLOSE_RE.sub(r"\1\2", out)
        fixes.append({"why": "doubled_quote", "text": ", ".join(doubled[:4])})
    labels = [m.group(2) for m in _ATTITUDE_LABEL_RE.finditer(out)]
    if labels:
        out = _ATTITUDE_LABEL_RE.sub(lambda m: m.group(1) + m.group(2).lower() + m.group(3), out)
        fixes.append({"why": "attitude_label", "text": ", ".join(labels[:4])})
    # A bracket glued to a word: "up to the(guild's storehouse", "I owe the(guild)
    # a winter's credit" (8B runs 63 and 79).
    glued = [m.group(0) for m in re.finditer(r"\b(?:the|a|an|your|his|her|their|my|our)\((?=[a-z])", out)]
    if glued:
        out = re.sub(r"\b(the|a|an|your|his|her|their|my|our)\(([a-z][\w'’-]*)\)?", r"\1 \2", out)
        fixes.append({"why": "glued_bracket", "text": ", ".join(glued[:4])})
    # A word in another script inside Latin prose is the model's slip, not a
    # word of the scene: "You're not the только person who's asked that" (8B run
    # 150, T79, echoed at T80). The token goes; the sentence stays.
    foreign = [m.group(0).strip() for m in _FOREIGN_SCRIPT_TOKEN_RE.finditer(out)]
    if foreign and len(re.findall(r"[A-Za-z]", out)) > 4 * sum(len(f) for f in foreign):
        out = re.sub(r"\s+(?=[.,;:!?])", "", _FOREIGN_SCRIPT_TOKEN_RE.sub(" ", out))
        out = re.sub(r"[ \t]{2,}", " ", out)
        fixes.append({"why": "foreign_script", "text": ", ".join(foreign[:4])[:160]})
    # The packet's word for the reader, outside speech: "pushed a stack of papers
    # toward the player", "the player's patched tunic" (8B run 68, T2).
    pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", out)
    named_player = False
    for index in range(0, len(pieces), 2):
        piece = pieces[index]
        new = re.sub(r"\bthe player['’]s\b", "your", piece)
        new = re.sub(r"\bThe player['’]s\b", "Your", new)
        new = re.sub(r"\bthe player\b", "you", new)
        new = re.sub(r"\bThe player\b", "You", new)
        if new != piece:
            named_player = True
            pieces[index] = new
    if named_player:
        out = "".join(pieces)
        fixes.append({"why": "the_player", "text": "the player -> you"})
    return out, fixes


# Part-of-day words that say what time it is *now* in the narration (#132).
# Only these shapes are read: the present moment ("as the night progresses",
# "the night is still young", "the evening light", "it is morning"). Speech is
# masked first; people may talk about other times.
_PART_WORDS = r"night|evening|morning|afternoon|dawn|dusk|midday|noon|midnight"
_CLOCK_PHRASE_RE = re.compile(
    r"\b(?:"
    r"as\s+the\s+(?P<a>night|evening|morning|afternoon)\s+(?:progresses|wears\s+on|deepens|draws\s+on|goes\s+on|grows\s+late|settles\s+in)"
    r"|the\s+(?P<b>night|evening|morning|afternoon)\s+is\s+(?:still\s+|now\s+)?(?:young|calm|quiet|still|cool|warm|cold|dark|bright|clear|late|early)\b"
    r"|(?:it\s+is|it['’]s)\s+(?:now\s+|already\s+|still\s+)?(?:early\s+|late\s+)?(?P<c>" + _PART_WORDS + r")\b(?!\s+(?:when|before|after))"
    r"|the\s+(?:early\s+|late\s+)?(?P<d>" + _PART_WORDS + r")\s+(?P<noun>light|sun|sunlight|air|chill|breeze|mist|fog|shadows|glow|stillness|quiet|hush|bustle|crowd|rush|darkness|gloom|sky)"
    # "a comforting presence in the cool evening" at 13:31 (7B run 27, T7).
    r"|(?:in|into|through)\s+the\s+(?:cool|warm|cold|quiet|still|dark|crisp|soft|grey|gray|mild|bright)\s+"
    r"(?P<e>evening|night|morning|afternoon)\b(?!\s+(?:before|after|when|of|to\s+come))"
    r")",
    re.I,
)
# Hours (0-23) at which each word can describe the present; generous edges.
_PART_HOURS = {
    "morning": set(range(4, 13)),
    "dawn": set(range(4, 9)),
    "noon": set(range(11, 15)),
    "midday": set(range(11, 15)),
    "afternoon": set(range(11, 19)),
    "evening": set(range(16, 23)),
    "dusk": set(range(16, 22)),
    "night": set(range(19, 24)) | set(range(0, 6)),
    "midnight": {23, 0, 1},
}
_DAYLIGHT_NOUNS = {"sun", "sunlight"}


def _clock_part(hour: int) -> str:
    hour = int(hour) % 24
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 21:
        return "evening"
    return "night"


def clock_clashes(text: str, hour: int) -> list[dict[str, Any]]:
    """Present-moment part-of-day phrases outside quotes that the clock's hour rules out."""
    source = str(text or "")
    masked = _mask_speech(source)
    out: list[dict[str, Any]] = []
    for match in _CLOCK_PHRASE_RE.finditer(masked):
        group = next(g for g in ("a", "b", "c", "d", "e") if match.group(g))
        word = match.group(group).lower()
        if int(hour) % 24 in _PART_HOURS.get(word, set(range(24))):
            continue
        out.append({
            "phrase": source[match.start():match.end()],
            "word": word,
            "start": match.start(group),
            "end": match.end(group),
            "noun": (match.group("noun") or "").lower(),
        })
    return out


def repair_clock_words(text: str, hour: int) -> tuple[str, list[dict[str, Any]]]:
    """
    Swap a part-of-day word that contradicts the clock for the clock's own (#132).

    "As the night progresses" at 08:20 becomes "As the morning progresses";
    "the evening light" at noon becomes "the afternoon light". Only the one word
    changes. A daylight noun at night ("the morning sun" at 23:00) has no safe
    swap and is left, as is anything in speech.
    """
    source = str(text or "")
    target = _clock_part(hour)
    fixes: list[dict[str, Any]] = []
    out = source
    for clash in sorted(clock_clashes(source, hour), key=lambda c: c["start"], reverse=True):
        if target == "night" and clash["noun"] in _DAYLIGHT_NOUNS:
            continue
        old = out[clash["start"]:clash["end"]]
        new = target.capitalize() if old[:1].isupper() else target
        out = out[: clash["start"]] + new + out[clash["end"]:]
        fixes.append({"why": "clock_word", "from": clash["phrase"], "to": new, "hour": int(hour) % 24})
    fixes.reverse()
    out, sun_fixes = repair_sun_words(out, hour)
    return out, fixes + sun_fixes


# Where the sun is, said of the present (7B run 10, T9: "The sun begins to dip
# lower in the sky" at 10:57). A setting sun before 14:00 or a rising one after
# noon contradicts the clock; at night there is no sun to move and nothing is
# swapped. Only the verb (and a "lower"/"higher" right after it) changes.
_SUN_MOTION_RE = re.compile(
    r"\bthe\s+sun\s+(?:(?:begins|began|starts|started|continues|continued)\s+to\s+|is\s+|has\s+begun\s+to\s+)?"
    r"(?P<verb>dip|dips|dipped|dipping|sink|sinks|sank|sinking|set|sets|setting|descend|descends|descended|descending|"
    r"rise|rises|rose|rising|climb|climbs|climbed|climbing)\b(?P<rest>[^.!?\n]{0,40})"
    r"|\bthe\s+(?P<adj>setting|sinking|rising)\s+sun\b",
    re.I,
)
_SUN_DOWN = {"dip", "dips", "dipped", "dipping", "sink", "sinks", "sank", "sinking", "set", "sets", "setting",
             "descend", "descends", "descended", "descending"}
_SUN_TO_UP = {
    "dip": "climb", "dips": "climbs", "dipped": "climbed", "dipping": "climbing",
    "sink": "climb", "sinks": "climbs", "sank": "climbed", "sinking": "climbing",
    "set": "rise", "sets": "rises", "setting": "rising",
    "descend": "climb", "descends": "climbs", "descended": "climbed", "descending": "climbing",
}
_SUN_TO_DOWN = {
    "rise": "sink", "rises": "sinks", "rose": "sank", "rising": "sinking",
    "climb": "sink", "climbs": "sinks", "climbed": "sank", "climbing": "sinking",
}


# Fair-weather claims about the present sky or sea (7B run 29, T9: "The sea
# outside is calm, the waves barely lapping" under a heavy storm). Read only in
# the narrator's sentences, and only while the engine has storm, rain or snow.
_FAIR_WEATHER_RE = re.compile(
    r"\b(?:clear(?:\s+blue)?\s+skys?|cloudless|blue\s+sky|"
    r"(?:sea|water|waters|harbou?r|bay|air)\s+(?:outside\s+)?(?:is|lies|sits|remains)\s+(?:calm|still|glassy|quiet)|"
    r"calm\s+(?:sea|water|waters)|waves\s+(?:barely|gently|softly)|gentle\s+breeze|still\s+air|"
    r"sun\s+(?:shines|is\s+shining|beats|blazes|warms))\b",
    re.I,
)
_FAIR_WEATHER_ASIDE_RE = re.compile(
    r"\b(?:despite|unlike|no\s+longer|once|used\s+to|would|if|until|remember|before\s+the|hope|wish|tomorrow|yesterday)\b",
    re.I,
)
_ROUGH_WEATHER = {"storm", "rain", "snow"}


def repair_fair_weather(text: str, kind: str) -> tuple[str, list[dict[str, Any]]]:
    """Drop narrator sentences that put fair weather into a storm, rain or snow scene."""
    source = str(text or "")
    if str(kind or "").lower() not in _ROUGH_WEATHER:
        return source, []

    def _clash(sentence: str) -> bool:
        if re.search(r"[\"“”]", sentence):
            return False
        return bool(_FAIR_WEATHER_RE.search(sentence)) and not _FAIR_WEATHER_ASIDE_RE.search(sentence)

    out, dropped = drop_sentences(source, _clash)
    return out, [{"why": "fair_weather", "kind": str(kind).lower(), "text": s[:160]} for s in dropped]


# A weapon the prose puts in the player's hand that the player does not own:
# "one hand resting near the hilt of your knife" with no knife (7B run 30,
# T12; run 5 T35, T79). Only that clause goes; speech is left alone.
_WITH_A_TOOL_RE = re.compile(
    r"\s+with\s+(?:a|an)\s+(?:[\w'’-]+\s+){0,2}?(?P<w>knife|dagger|sword|blade|axe|hatchet|spear|club|cudgel|"
    r"lantern|torch|lamp|crowbar|pry\s+bar|shovel|spade|pickaxe|grapnel|hook)\b",
    re.I,
)
_YOUR_WEAPON_RE = re.compile(
    r"\byour\s+(?:[\w'’-]+\s+){0,2}?(?P<w>knife|knives|dagger|daggers|sword|swords|blade|blades|axe|hatchet|spear|"
    r"club|cudgel|mace|crossbow|pistol|bow|"
    # Carried tools too: "your lantern's glow cutting through the gloom" with no
    # lantern (8B run 3, T8).
    # Not "your pack": that is the inventory itself.
    r"lantern|lanterns|torch|lamp|crowbar|pry\s+bar|shovel|spade|pickaxe|grapnel|hook|rope)\b",
    re.I,
)
_WEAPON_STEMS = {"knives": "knife", "daggers": "dagger", "swords": "sword", "blades": "blade", "lanterns": "lantern"}
# The edged things a "blade" can be (a small sorting family, not a catalogue of items).
_EDGED_HELD_RE = r"\b(?:knife|knives|dagger|sword|axe|hatchet|machete|sabre|saber|cutlass|rapier|dirk|razor|sickle|scythe|cleaver|glaive|halberd)\b"
_LIGHT_WORDS = ("lantern", "lamp", "torch")


_KIN_WORDS = ("mother", "father", "mam", "mum", "ma", "da", "dad", "grandmother", "grandfather", "sister", "brother",
              "aunt", "uncle", "wife", "husband")


def repair_kin_item_article(text: str, owned: list[str]) -> tuple[str, list[dict[str, Any]]]:
    """'the mother's brass tide-reckoner' is your mother's, when the player owns an item named that way.

    8B run 18, T0: the item is stored as "mother's brass tide-reckoner" and
    the model pasted the name after "the". Outside speech only.
    """
    kin = {
        m.group(1).lower()
        for name in owned
        for m in [re.match(rf"\s*({'|'.join(_KIN_WORDS)})['’]s\s", str(name or ""), re.I)]
        if m
    }
    if not kin or not str(text or "").strip():
        return str(text or ""), []
    changes: list[dict[str, Any]] = []
    pattern = re.compile(rf"\b([Tt])he\s+({'|'.join(sorted(kin))})(['’]s)\b")
    parts = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", str(text))
    for i in range(0, len(parts), 2):
        def fix(m: re.Match[str]) -> str:
            changes.append({"why": "kin_item_article", "text": m.group(0)})
            return ("Your " if m.group(1) == "T" else "your ") + m.group(2) + m.group(3)
        parts[i] = pattern.sub(fix, parts[i])
    return "".join(parts), changes


_RESTRAINT_RE = re.compile(
    r"\b(?:without\s+touching|keep(?:ing)?\s+my\s+hands\s+off|(?:do\s+not|don['’]t|won['’]t|never)\s+(?:touch|take|pick\s+up))"
    r"\s+(?P<obj>it|them|the\s+[\w'’-]+(?:\s+[\w'’-]+)?)"
    r"|\bleav(?:e|ing)\s+(?P<obj2>it|them|the\s+[\w'’-]+(?:\s+[\w'’-]+)?)\s+(?:be|alone|where)\b",
    re.I,
)
_IN_HAND_RE = re.compile(
    r"\b(?:in|into|on|across)\s+your\s+(?:palm|palms|hand|hands|fingers|grip|grasp)\b"
    r"|\byour\s+(?:fingers|hand|hands|palm)\s+(?:close|closes|closing|brush|brushes|brushing|curl|curls|tighten|tightens)\b"
    r"|\byou\s+(?:\w+ly\s+)?(?:touch|touches|touched|pick|picks|picked|grab|grabs|grabbed|take|takes|took|hold|holds|held|"
    r"pocket|pockets|pocketed)\b",
    re.I,
)


def repair_restraint_undone(text: str, player_input: str) -> tuple[str, list[dict[str, Any]]]:
    """The thing the player's line keeps their hands off is not put in their hand by the narrator.

    8B run 33, T3: "I keep my hands off the coin" came back with "His eyes flick
    to the coin in your palm" (and run 15, T4: "without touching it"). The
    player's choice is theirs; the narrator sentence that undoes it goes.
    """
    line = re.split(r"\n\s*\n", str(player_input or ""), maxsplit=1)[0]
    acts = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", line)
    heads: set[str] = set()
    for m in _RESTRAINT_RE.finditer(acts):
        obj = (m.group("obj") or m.group("obj2") or "").lower()
        if obj in {"it", "them"}:
            before = re.findall(r"\bthe\s+(?:[\w'’-]+\s+)?([\w'’-]+)", acts[: m.start()].lower())
            if before:
                heads.add(before[-1])
        else:
            heads.add(obj.split()[-1])
    heads = {h for h in heads if len(h) >= 3}
    if not heads or not str(text or "").strip():
        return str(text or ""), []
    changes: list[dict[str, Any]] = []

    def undoes(sentence: str) -> bool:
        if re.search(r"[\"“”]", sentence):
            return False
        low = sentence.lower()
        if any(re.search(rf"\b{re.escape(h)}", low) for h in heads) and _IN_HAND_RE.search(sentence):
            changes.append({"why": "restraint_undone", "text": sentence.strip()[:160]})
            return True
        return False

    fixed, dropped = drop_sentences(str(text), undoes)
    return (fixed, changes) if dropped else (str(text), [])


def repair_inverted_debt(text: str, backstory: str, player_name: str) -> tuple[str, list[dict[str, Any]]]:
    """'The tallyman owes you' when the backstory says the player owes the tallyman: turned back around.

    8B runs 19, 24 (and 7B before): "Isk owes the guild's tallyman for a
    winter of credit" came back as "the guild's tallyman still owes you a
    winter's credit". A narrow repair of that one shape, outside speech.
    """
    first = (str(player_name or "").split() or [""])[0]
    if not first or not str(text or "").strip():
        return str(text or ""), []
    owed = re.search(rf"\b{re.escape(first)}\s+owes\s+(?P<who>(?:the\s+)?[\w'’ -]{{3,40}}?)\s+(?:for|a|an|some|\d|money|coin|gold)\b",
                     str(backstory or ""), re.I)
    if not owed:
        return str(text), []
    head = owed.group("who").split()[-1]
    changes: list[dict[str, Any]] = []
    pattern = re.compile(
        rf"(?P<np>\b[Tt]he\s+(?:[\w'’-]+\s+){{0,3}}?{re.escape(head)}|\b{re.escape(head)})\s+(?P<still>still\s+)?owes\s+you\b"
    )
    parts = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", str(text))
    for i in range(0, len(parts), 2):
        def fix(m: re.Match[str]) -> str:
            np = m.group("np")
            at_start = not parts[i][: m.start()].strip() or bool(re.search(r"[.!?]\s*$", parts[i][: m.start()]))
            np_low = np[0].lower() + np[1:] if np[:3].lower() == "the" else np
            out = f"you {m.group('still') or ''}owe {np_low}"
            changes.append({"why": "inverted_debt", "was": m.group(0)})
            return out[0].upper() + out[1:] if at_start else out
        parts[i] = pattern.sub(fix, parts[i])
    return "".join(parts), changes


def repair_unowned_weapon(text: str, owned: list[str], player_input: str = "") -> tuple[str, list[dict[str, Any]]]:
    """Drop the clause that gives the player a weapon their inventory does not hold.

    A weapon the player's own line names is theirs to describe ("I pry the lid
    off with my knife", run 5 T79): the prose keeps it.
    """
    source = str(text or "")
    have = " ".join(str(o or "").lower() for o in [*(owned or ()), player_input])
    fixes: list[dict[str, Any]] = []
    out = source
    for start, end, sentence in reversed(sentence_spans(source)):
        if re.search(r"[\"“”]", sentence):
            continue
        # "You pry at the links with a crowbar" with no crowbar (8B run 24, T3):
        # in the player's own sentence the tool phrase goes, the act stays.
        w = _WITH_A_TOOL_RE.search(sentence) if re.match(r"\W*you\b", sentence, re.I) else None
        if w and not re.search(rf"\b{_WEAPON_STEMS.get(w.group('w').lower(), w.group('w').lower())}", have) and not (
            w.group("w").lower() in _LIGHT_WORDS and any(re.search(rf"\b{x}", have) for x in _LIGHT_WORDS)
        ) and not (w.group("w").lower() == "blade" and re.search(_EDGED_HELD_RE, have)):
            new = (sentence[: w.start()] + sentence[w.end():]).replace(" ,", ",")
            out = out[:start] + new + out[end:]
            fixes.append({"why": "unowned_tool_phrase", "weapon": w.group("w").lower(), "text": sentence[:160]})
            continue
        m = _YOUR_WEAPON_RE.search(sentence)
        if not m:
            continue
        word = m.group("w").lower()
        stem = _WEAPON_STEMS.get(word, word)
        if re.search(rf"\b{stem}", have):
            continue
        # "your blade" is the edged thing the player holds by any name: a belt knife's blade
        # (full2 magic T12: the knife sentences were cut as an unowned blade).
        if stem == "blade" and re.search(_EDGED_HELD_RE, have):
            continue
        # One light by any name: "your lamp" for the lantern the player carries.
        if word in _LIGHT_WORDS and any(re.search(rf"\b{w}", have) for w in _LIGHT_WORDS):
            continue
        parts = re.split(r"(,\s+)", sentence)
        clauses = parts[0::2]
        hit = next((i for i, c in enumerate(clauses) if _YOUR_WEAPON_RE.search(c)), -1)
        if hit > 0:
            kept = [c for i, c in enumerate(clauses) if i != hit]
            new = ", ".join(kept).rstrip(",; ")
            if not re.search(r"[.!?]$", new):
                new += sentence.rstrip()[-1] if sentence.rstrip()[-1:] in ".!?" else "."
        else:
            new = ""
        out = out[:start] + new + out[end:]
        fixes.append({"why": "unowned_weapon", "weapon": word, "text": sentence[:160]})
    if fixes:
        out = re.sub(r"[ \t]{2,}", " ", out)
        out = re.sub(r" +\n", "\n", out).strip()
        if len(out) < 80:
            return source, []
    return out, fixes


# An animal's body on the player (7B run 30, T7: a degenerate draft about
# moles wrote "You dig at the earth with your claws" for a human). Only the
# part right after "your", only in the narrator's sentences, and only for a
# people the setup gives no such parts.
_PLAYER_ANIMAL_PART_RE = re.compile(
    r"\byour\s+(?:claws?|snouts?|paws?|fur|tails?|whiskers|wings?|feathers|scales|hooves|talons|muzzle|antennae|fangs)\b",
    re.I,
)
_PLAIN_BODIED_RACES = frozenset({
    "", "human", "humans", "elf", "elves", "half-elf", "dwarf", "dwarves", "halfling", "halflings", "gnome", "gnomes",
    "orc", "orcs", "half-orc",
})


def repair_player_body(text: str, race: str) -> tuple[str, list[dict[str, Any]]]:
    """Drop narrator sentences that give a plain-bodied player claws, a snout or a tail."""
    source = str(text or "")
    if str(race or "").strip().lower() not in _PLAIN_BODIED_RACES:
        return source, []

    def _clash(sentence: str) -> bool:
        return not re.search(r"[\"“”]", sentence) and bool(_PLAYER_ANIMAL_PART_RE.search(sentence))

    out, dropped = drop_sentences(source, _clash)
    return out, [{"why": "player_body", "race": str(race or "").lower(), "text": s[:160]} for s in dropped]


# A spoken line cut off inside its last word: '"...they'll start eating
# through the t."' (7B run 30, T7). One stray lowercase letter (not "a" or
# "i"; "Plan B." is a name) right before the closing mark goes, with the
# article in front of it.
_CUT_WORD_IN_QUOTE_RE = re.compile(r"(?:\s+(?:the|a|an))?\s+(?<![\w'’])[b-hj-z](?=\s*[.!?…]+[\"”])")


# A sentence whose whole job is to bring in a spoken line: "Emrys Slade [[A]]'s
# voice cuts through the silence." (7B run 36, T3: the line itself, a repeat of
# his T1 line, was dropped and the lead stayed).
_SPEECH_LEAD_RE = re.compile(
    # An opening clause may come first: "Then, with a slow exhale, he speaks."
    # ended a scene with no line after it (8B run 91, T3).
    r"^\W*(?:[^.!?\"“”,]{1,40},\s*(?:[^.!?\"“”,]{1,40},\s*)?)?"
    r"(?:[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,2}(?:\s*\[\[[A-Z0-9]+\]\])?(?:['’]s)?|(?:his|her|their|a)\s*|he|she|they)\s+"
    r"(?:voice\s+(?:cuts|breaks|rings|carries|comes|calls)\s*(?:through|out|across|over)?(?:\s+the\s+\w+)?"
    r"|(?:speaks|calls)\s+(?:up|out)|clears\s+(?:his|her|their)\s+throat"
    r"|(?:finally\s+)?(?:speaks|answers|begins(?:\s+to\s+speak)?)"
    # A bare speech tag whose line was dropped: "Emrys asks, his tone shifting
    # subtly." (7B run 36, T7).
    r"|(?:asks|says|adds|replies|continues|mutters|murmurs|whispers)(?:,\s+(?:his|her|their)\s+[^.!?\"“”]{0,50})?)"
    r"\s*[.!]?\s*$",
)


def drop_unfinished_tail(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Cut a scene that stops mid-sentence back to its last finished sentence.

    8B run 4, T5 ended "... You're not here for the bones, are you? He": the
    reply ran out of tokens. Nothing is cut when that would leave too little.
    """
    source = str(text or "").rstrip()
    if not source or re.search(r"[.!?…\"”’')\]*]\s*$", source):
        return str(text or ""), []
    ends = [m.end() for m in re.finditer(r"[.!?…][\"”’']?(?=\s)", source)]
    if not ends or ends[-1] < 80:
        return str(text or ""), []
    cut = ends[-1]
    return source[:cut].rstrip(), [{"why": "unfinished_tail", "text": source[cut:].strip()[:80]}]


def drop_bare_name_paragraph(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Drop a paragraph that is nothing but a name: "The Pear's Rest." closing the scene (7B run 43, T0)."""
    paragraphs = re.split(r"(\n\s*\n)", str(text or ""))
    fixes: list[dict[str, Any]] = []
    for index in range(0, len(paragraphs), 2):
        para = paragraphs[index].strip()
        bare = re.sub(r"\s*\[\[[A-Z0-9]+\]\]", "", para)
        nxt = paragraphs[index + 2].lstrip() if index + 2 < len(paragraphs) else ""
        if nxt and nxt[0] in "\"“":
            continue  # a speaker label over the line it brings in
        if bare and re.fullmatch(r"(?:The\s+)?[A-Z][\w'’-]*(?:\s+(?:of|at|the|and|on)?\s*[A-Z][\w'’-]*){0,4}\s*[.!]?", bare) \
                and len(bare.split()) <= 6 and len([p for p in paragraphs[0::2] if p.strip()]) > 1:
            fixes.append({"why": "bare_name_paragraph", "text": para[:80]})
            paragraphs[index] = ""
    if not fixes:
        return str(text or ""), []
    out = re.sub(r"\n{3,}", "\n\n", "".join(paragraphs)).strip()
    return out, fixes


def drop_orphan_speech_lead(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Drop a sentence that only brings in a line when no line follows it."""
    source = str(text or "")
    fixes: list[dict[str, Any]] = []
    out = source
    spans = sentence_spans(source)
    for index in range(len(spans) - 1, -1, -1):
        start, end, sentence = spans[index]
        if re.search(r"[\"“”]", sentence) or not _SPEECH_LEAD_RE.match(sentence.strip()):
            continue
        after = source[end:]
        # Its line follows in the same paragraph, or opens the next one.
        nxt = re.match(r"\s*(\n\s*\n)?\s*(.)", after)
        if nxt and nxt.group(2) in "\"“":
            continue
        # A tag right after its line ('"Go." Emrys says.') is that line's.
        if re.search(r"[\"”]\s*$", source[:start]):
            continue
        out = out[:start] + out[end:]
        fixes.append({"why": "orphan_speech_lead", "text": sentence[:160]})
    if fixes:
        out = re.sub(r"[ \t]{2,}", " ", out)
        out = re.sub(r"[ \t]*\n[ \t]*", "\n", out)
        out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out, fixes


def repair_cut_word_in_quote(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Take a one-letter fragment off the end of a spoken line."""
    source = str(text or "")
    found = [m.group(0).strip() for m in _CUT_WORD_IN_QUOTE_RE.finditer(source)]
    if not found:
        return source, []
    return _CUT_WORD_IN_QUOTE_RE.sub("", source), [{"why": "cut_word_in_quote", "text": ", ".join(found[:4])}]


def _match_case(old: str, new: str) -> str:
    return new.capitalize() if old[:1].isupper() else new


def repair_sun_words(text: str, hour: int) -> tuple[str, list[dict[str, Any]]]:
    """Swap the motion of a sun that contradicts the clock: setting before 14:00, rising after noon."""
    source = str(text or "")
    hour = int(hour) % 24
    if hour < 5 or hour >= 20:
        return source, []
    masked = _mask_speech(source)
    edits: list[tuple[int, int, str]] = []
    fixes: list[dict[str, Any]] = []
    for match in _SUN_MOTION_RE.finditer(masked):
        group = "verb" if match.group("verb") else "adj"
        word = match.group(group)
        low = word.lower()
        going_down = low in _SUN_DOWN
        # Midday is either way: "the sun climbs higher" at 12:18 was turned to
        # "sinks" (7B run 27, T5). Down before 13:00, up from 14:00, are wrong.
        if going_down and hour < 13:
            new = _SUN_TO_UP.get(low)
        elif not going_down and hour >= 14:
            new = _SUN_TO_DOWN.get(low)
        else:
            continue
        if not new:
            continue
        edits.append((match.start(group), match.end(group), _match_case(word, new)))
        rest = match.group("rest") if group == "verb" else ""
        if rest:
            comp = re.match(r"\s+(lower|higher)\b", rest, re.I)
            if comp and ((comp.group(1).lower() == "lower") == going_down):
                swap = "higher" if going_down else "lower"
                at = match.start("rest") + comp.start(1)
                edits.append((at, at + len(comp.group(1)), _match_case(comp.group(1), swap)))
        fixes.append({"why": "sun_position", "from": source[match.start():match.end()].strip()[:120],
                      "to": new, "hour": hour})
    out = source
    for a, b, new in sorted(edits, reverse=True):
        out = out[:a] + new + out[b:]
    return out, fixes


# A closing sentence with no finite verb: "The pressure of the day settling in."
# (7B run 8 T0). Determiner, a short noun phrase (an "of the X" tail allowed),
# then a present participle. Anything with a finite verb is not matched.
_FRAGMENT_RE = re.compile(
    r"^(?P<np>(?:The|A|An|Your|His|Her|Their|Its)\s+(?P<head>[A-Za-z'-]+(?:\s+[a-z'-]+){0,2}?)"
    r"(?:\s+of\s+(?:the|a|an|your|his|her|their)\s+[a-z'-]+(?:\s+[a-z'-]+)?)?)"
    r"\s+(?P<ing>[a-z]+ing)\b(?P<rest>[^.!?\"]*)[.!?]$"
)
_FRAGMENT_TAIL_RE = re.compile(
    r"^(?:in|on|out|over|down|up|away|across|through|around|into|onto|off|behind|along|back|low|"
    r"still|slowly|quietly|softly|steadily|heavily|again|overhead|nearby|above|below|past|by|beyond)\b",
    re.I,
)
_FINITE_RE = re.compile(
    r"\b(?:is|are|was|were|has|have|had|does|do|did|can|could|will|would|shall|should|may|might|must|"
    r"seems?|remains?|hangs?|lingers?|stays?|feels?|looks?|sounds?|grows?|becomes?)\b",
    re.I,
)


def trailing_fragment(text: str) -> dict[str, Any] | None:
    """The last sentence when it is a noun phrase plus a participle with no finite verb."""
    source = str(text or "").rstrip()
    tail = re.split(r"(?:(?<=[.!?])|(?<=[.!?][\"”]))\s+", source)[-1].strip() if source else ""
    if not tail or len(tail.split()) > 12 or _FINITE_RE.search(tail):
        return None
    match = _FRAGMENT_RE.match(tail)
    if not match:
        return None
    # "The ship's gentle rocking lulls you ..." has its verb after the -ing
    # word; a fragment's tail is only a particle or adverb phrase, or nothing.
    rest = match.group("rest").strip()
    if rest and (not _FRAGMENT_TAIL_RE.match(rest) or "," in rest or ";" in rest):
        # "Your boots squelching in the mud, you head for the yard": the main
        # clause comes after the comma.
        return None
    head = match.group("head").split()[-1].lower()
    verb = "are" if head.endswith("s") and not head.endswith("ss") else "is"
    fixed = f"{match.group('np')} {verb} {match.group('ing')}{match.group('rest')}{tail[-1]}"
    return {"sentence": tail, "to": fixed}


_BRACKETED_WORD_RE = re.compile(r"(\w?)\((?P<words>[a-z][\w'’-]*(?:\s[a-z][\w'’-]*)?)\)")


def repair_bracketed_words(text: str) -> tuple[str, dict[str, Any] | None]:
    """Unwrap one- and two-word lowercase brackets when the scene has two or more (7B run 13, T3).

    "I know you've been in the (docks) for some time ... the (tally) stands at
    125 coins" is broken text, not asides. A lone "(barely)" stays.
    """
    source = str(text or "")
    hits = list(_BRACKETED_WORD_RE.finditer(source))
    if len(hits) < 2:
        return source, None

    def fix(match: re.Match[str]) -> str:
        glued = match.group(1)
        return f"{glued} {match.group('words')}" if glued else match.group("words")

    fixed = _BRACKETED_WORD_RE.sub(fix, source)
    return fixed, {"why": "bracketed_words", "count": len(hits), "words": [h.group("words") for h in hits][:12]}


def repair_trailing_fragment(text: str) -> tuple[str, dict[str, Any] | None]:
    """Give a closing verbless fragment its 'is'/'are' ("The pressure of the day is settling in.")."""
    source = str(text or "")
    found = trailing_fragment(source)
    if not found:
        return source, None
    stripped = source.rstrip()
    index = stripped.rfind(found["sentence"])
    if index < 0:
        return source, None
    out = stripped[:index] + found["to"] + source[len(stripped):]
    return out, {"why": "trailing_fragment", "from": found["sentence"], "to": found["to"]}


def settle_band_coin(text: str, amount: int, *, units: int | None = None) -> tuple[str, dict[str, Any] | None]:
    """
    "Hands over a moderate bag of coin" when the engine moved ``amount`` gold
    (or ``units``, base units of the world's set, shown in its coins: m1).

    A band word is the op's size, not the scene's: when exactly one such phrase
    stands for coin that changed hands this turn, it becomes the amount that
    moved (the state and the prose then say the same thing). Otherwise the
    prose is left as written.
    """
    source = str(text or "")
    found = list(_BAND_COIN_RE.finditer(source))
    if units is not None:
        if len(found) != 1 or int(units) <= 0:
            return source, None
        from app import currency

        new = currency.format_amount(int(units), currency.current_set())
        match = found[0]
        return source[: match.start()] + new + source[match.end():], {"why": "band_coin", "from": match.group(0), "to": new}
    if len(found) != 1 or int(amount or 0) <= 0:
        return source, None
    match = found[0]
    new = f"{int(amount)} gold"
    return source[: match.start()] + new + source[match.end():], {"why": "band_coin", "from": match.group(0), "to": new}
