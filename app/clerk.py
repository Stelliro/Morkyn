"""The Clerk: every item and coin move asks the engine first (docs/Clerk.md, stages 1 and 4).

One form (``make_request``), one checker (``check``: pure read, a decision string), one writer
(``apply``: only after an ok verdict, through the engine's own inventory and purse writers). The
model never moves a thing; it asks, and this module says yes or no.

The records the checks need live here: an NPC's purse (``npcs.purse_units``, rolled from a role
band the first time it is asked for, seeded, stored; moved by every sale, purchase and payment),
``holdings`` (what a person carries or a place has lying about) and, since stage 4, ``debts``
(what the player owes whom: ``owe``, ``debts_to``, ``pay_debt``; a ``pay`` to a creditor reduces
the debt and the verdict carries the remainder).

Refusals, in the order they are decided:
  clerk_not_held    the mover does not hold the item (inventory for the player; holdings otherwise)
  clerk_not_here    the other side is not at the player's place, or is nobody
  clerk_cannot_pay  the payer's purse is below the price (the NPC's purse for a sale or a pay to the player)
  clerk_no_offer    a buy or sell with no price on record (open offer or price ledger), or a pay with no sum
  clerk_short       held quantity below the quantity asked
ok is ``clerk_ok``; a successful apply notes ``clerk_applied``. Every verdict is noted on the turn
ledger as area "clerk" with the form (safe when no ledger is open).

A form may name ``offer_id``: the open offer the player answered (trade.answer_from_line, read in
app/clerk_read.py); its price on the table is the price on record and the settlement closes it. A
``take`` of a holding named by the coin's word (coins the scene reader filed as found) reaches the
purse, never an inventory row (``clerk_coin_taken``).

Amounts are base units of the world's currency set (app.currency), ints the engine read from
``$N`` or coin words; never a model's own number.

Run the tests:  .venv/bin/python -m unittest tests.test_clerk tests.test_clerk_trade
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Callable

from app import currency, rng, turn_ledger
from app import purse as _purse
from app import trade

# "consume": a held thing eaten, drunk or otherwise used up; one comes off the inventory (staged-full 2026-11-22,
# items T8/T14/T33/T37: every lemon and apple eaten stayed in the pack).
ACTS: tuple[str, ...] = ("give", "take", "sell", "buy", "pay", "use", "drop", "consume")
SOURCES: tuple[str, ...] = ("line", "scene")
OWNER_KINDS: tuple[str, ...] = ("npc", "place")

OK = "clerk_ok"
NOT_HELD = "clerk_not_held"
NOT_HERE = "clerk_not_here"
CANNOT_PAY = "clerk_cannot_pay"
NO_OFFER = "clerk_no_offer"
SHORT = "clerk_short"
# A buy from someone whose stock is on no record at all (stage 8b, F-AG): not a refusal; the offer is a proposal.
STOCK_UNKNOWN = "clerk_stock_unknown"
APPLIED = "clerk_applied"
DEBT_PAID = "clerk_debt_paid"
COIN_TAKEN = "clerk_coin_taken"

FORM_KEYS: frozenset[str] = frozenset({"who", "act", "item", "other", "amount", "source", "evidence", "offer_id"})

HOLDINGS_SQL = """
CREATE TABLE IF NOT EXISTS holdings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_kind TEXT NOT NULL,
    owner_id INTEGER NOT NULL,
    item_name TEXT NOT NULL,
    qty INTEGER NOT NULL DEFAULT 1,
    turn INTEGER NOT NULL DEFAULT 0
)
"""
# What the player owes whom (stage 4). creditor_kind 'npc' binds the row to an npcs id; 'name'
# is a creditor named at setup (the backstory's "owes the Ledger two hundred caps") that no row
# holds yet: the first payment "toward my debt" to someone here binds it to them.
DEBTS_SQL = """
CREATE TABLE IF NOT EXISTS debts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    creditor_kind TEXT NOT NULL DEFAULT 'npc',
    creditor_id INTEGER NOT NULL DEFAULT 0,
    creditor_name TEXT NOT NULL DEFAULT '',
    amount_units INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    turn INTEGER NOT NULL DEFAULT 0
)
"""
_DEBT_WORD_RE = re.compile(r"\b(?:debt|debts|owe|owes|owed|owing|tab|arrears|what\s+i\s+owe)\b", re.I)
# "owes them two hundred caps for a water filter", "owes the Ledger 200 caps": the backstory's debt.
_BACKSTORY_DEBT_RE = re.compile(
    r"\b[Oo]wes?\s+(?P<who>(?:the\s+)?[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,2}|them|him|her|"
    r"(?:the\s+)?[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,2}?)"
    r"\s+(?P<sum>[^.;,]{1,60}?)\s*(?=\bfor\b|[.;,]|$)",
)
# "two hundred caps", "three thousand credits": the hundreds and thousands app.currency's parser leaves
# to the digits; folded to digits before the parse.
_SCALE_WORDS = {"hundred": 100, "thousand": 1000}
_SMALL_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
                "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_SCALED_RE = re.compile(r"\b(?P<small>" + "|".join(_SMALL_WORDS) + r"|\d{1,3})\s+(?P<scale>hundred|thousand)\b"
                        r"(?:(?:\s+and\s+|\s+)(?P<rest>(?:" + "|".join(w for w in _SMALL_WORDS if w not in ("a", "an"))
                        + r"|\d{1,2})\b))?", re.I)


def _fold_scaled_numbers(text: str) -> str:
    def fold(m: re.Match[str]) -> str:
        small = m.group("small").lower()
        base = int(small) if small.isdigit() else _SMALL_WORDS.get(small, 1)
        total = base * _SCALE_WORDS[m.group("scale").lower()]
        rest = (m.group("rest") or "").lower()
        if rest:
            total += int(rest) if rest.isdigit() else _SMALL_WORDS.get(rest, 0)
        return str(total)
    return _SCALED_RE.sub(fold, str(text or ""))

# What a person is likely to carry, in legacy gold (converted to the world's units by
# app.currency.from_legacy_gold): the band is picked by a word in the role, first match wins.
# Engine-owned; the roll is seeded by the campaign seed and the person's id, so it is the same
# every time it is asked for and the first answer is stored.
PURSE_BANDS: tuple[tuple[str, tuple[str, ...], tuple[int, int]], ...] = (
    ("wealthy", ("noble", "lord", "lady", "baron", "count", "duke", "mayor", "banker", "magnate", "boss",
                 "merchant prince", "governor", "overseer", "warden"), (50, 200)),
    ("shop", ("merchant", "trader", "shopkeeper", "keeper", "vendor", "smith", "baker", "innkeeper", "tavern",
              "barkeep", "dealer", "broker", "salvager", "fence", "apothecary", "tailor", "butcher", "scrap",
              "pawn", "brewer", "miller", "tinker", "mechanic", "doctor", "medic"), (10, 40)),
    ("arms", ("guard", "soldier", "mercenary", "watchman", "watch", "hunter", "raider", "bandit", "sellsword",
              "caravan", "scout", "ranger"), (1, 6)),
    ("poor", ("beggar", "urchin", "farmer", "labourer", "laborer", "peasant", "drifter", "scavenger", "refugee",
              "servant", "slave", "orphan", "vagrant"), (0, 2)),
)
DEFAULT_BAND: tuple[int, int] = (1, 8)

_CODE_RE = re.compile(r"^[A-Za-z]{1,3}\d{0,6}$")


# ---------------------------------------------------------------------------
# The form
# ---------------------------------------------------------------------------


def _int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        # Read as missing without raising: every None here was a swallowed TypeError in the turn's ledger
        # (staged-full 2026-11-22, "TypeError at clerk.py:141" on most clerk turns).
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _code(value: Any) -> str:
    text = str(value or "").strip().lstrip("@#!&")
    return text.upper() if _CODE_RE.match(text) else text


def make_request(**fields: Any) -> dict[str, Any]:
    """The clerk's form, normalised (docs/Clerk.md "The form").

    who: "player" (default) or an NPC code. act: one of ACTS (ValueError otherwise). item: a dict
    {name, code, qty} or a bare name; None for a pure payment. other: an NPC or place code, or None.
    amount: base units (int) or None; a negative or non-integer amount is ValueError. source: "line"
    (default) or "scene". evidence: the sentence it came from.
    """
    act = str(fields.get("act") or "").strip().lower()
    if act not in ACTS:
        raise ValueError(f"unknown act: {fields.get('act')!r}")
    who = str(fields.get("who") or "player").strip() or "player"
    if who.lower() != "player":
        who = _code(who)
    else:
        who = "player"
    raw_item = fields.get("item")
    item: dict[str, Any] | None
    if isinstance(raw_item, dict):
        name = re.sub(r"\s+", " ", str(raw_item.get("name") or "").strip())
        code = _code(raw_item.get("code")) or None
        qty = max(1, _int(raw_item.get("qty"), 1))
        item = {"name": name, "code": code, "qty": qty} if (name or code) else None
    elif raw_item:
        item = {"name": re.sub(r"\s+", " ", str(raw_item).strip()), "code": None, "qty": max(1, _int(fields.get("qty"), 1))}
    else:
        item = None
    other = fields.get("other")
    other_code = _code(other) if other not in (None, "") else None
    amount = fields.get("amount")
    if amount in (None, ""):
        units: int | None = None
    else:
        if isinstance(amount, bool) or not isinstance(amount, int):
            try:
                units = int(str(amount).strip())
            except (TypeError, ValueError) as exc:
                raise ValueError(f"amount must be whole base units, got {amount!r}") from exc
        else:
            units = int(amount)
        if units < 0:
            raise ValueError(f"amount may not be negative, got {amount!r}")
    source = str(fields.get("source") or "line").strip().lower()
    if source not in SOURCES:
        source = "line"
    return {
        "who": who,
        "act": act,
        "item": item,
        "other": other_code or None,
        "amount": units,
        "source": source,
        "evidence": str(fields.get("evidence") or "")[:400],
        # The open trade offer this form answers (stage 4); 0 for none.
        "offer_id": max(0, _int(fields.get("offer_id"), 0)),
    }


# ---------------------------------------------------------------------------
# Records: holdings and the NPC purse
# ---------------------------------------------------------------------------


def ensure_schema(conn: sqlite3.Connection) -> None:
    """The holdings and debts tables and npcs.purse_units when missing. Idempotent; no commit here."""
    conn.execute(HOLDINGS_SQL)
    conn.execute(DEBTS_SQL)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(npcs)").fetchall()}
    if "purse_units" not in columns:
        try:
            conn.execute("ALTER TABLE npcs ADD COLUMN purse_units INTEGER")
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise


def _item_tokens(name: str) -> list[str]:
    from app.world import _item_name_tokens

    return _item_name_tokens(str(name or "").lower())


def _head_nouns(name: str) -> set[str]:
    """The nouns a name can stand for, with their plural and synonym forms: its head noun, and for "X of Y"
    both the measure and the thing ("pouch of coins" is a pouch and coins; "half-full flask of water" a flask)."""
    from app.world import _singular_item_noun, _token_forms

    words = re.findall(r"[a-z0-9']+", str(name or "").lower())
    parts = re.split(r"\s+(?:of|with|from|for)\s+", " ".join(words), maxsplit=1)
    heads: set[str] = set()
    for part in parts:
        front = [w for w in part.split() if w not in {"a", "an", "the", "some"}]
        if front:
            heads.add(_singular_item_noun(front[-1]))
    tokens = _item_tokens(name)
    if tokens:
        heads.add(tokens[-1])
    return {form for head in heads if head
            for form in (*_token_forms(head), _singular_item_noun(head), *number_forms(head))}


def number_forms(word: str) -> tuple[str, ...]:
    """A noun in one and many, for every place the clerk matches a named thing: "peg" and "pegs" are one thing
    (staged-full8 2026-11-23, items T43: "pick the wooden peg back up" was refused against the holding "wooden
    pegs", since _singular_item_noun keeps a four-letter "pegs"). Plain -s / -es only; "ss" words stay."""
    w = str(word or "").lower()
    if len(w) < 3:
        return (w,)
    if w.endswith("es") and len(w) > 4 and w[-3] in "sxz":
        return (w, w[:-2])
    if w.endswith("s") and not w.endswith(("ss", "us", "is")) and len(w) > 3:
        return (w, w[:-1])
    return (w, w + "s", w + "es") if w.endswith(("s", "x", "z", "ch", "sh")) else (w, w + "s")


def singular_form(word: str) -> str:
    """The one-of form the clerk folds a noun to (the engine's _singular_item_noun, then number_forms' plain -s)."""
    from app.world import _singular_item_noun

    w = _singular_item_noun(str(word or "").lower())
    forms = number_forms(w)
    return forms[1] if len(forms) == 2 and len(forms[1]) < len(w) else w


def _heads_agree(wanted: str, candidate: str) -> bool:
    """The head nouns of two names agree. A shared describing or material word is no match: "the small leather
    pouch" is not the "leather boots" (staged-full5 items T8, T9: dropping and picking up the pouch moved the boots)."""
    want = _head_nouns(wanted)
    have = _head_nouns(candidate)
    if not want or not have:
        return True
    return bool(want & have)


def _name_matches(wanted: str, candidate: str) -> bool:
    """Does the name asked for mean this row's name? The engine's own matcher (world._sentence_mentions_item),
    with the head nouns agreeing (_heads_agree)."""
    from app.world import _bare_item_name, _sentence_mentions_item

    want = _bare_item_name(wanted)
    have = _bare_item_name(candidate)
    if not want or not have:
        return False
    if want == have:
        return True
    if not _heads_agree(want, have):
        return False
    return _sentence_mentions_item(want, have, _item_tokens(have))


def _word_present(tok: str, text_l: str) -> bool:
    from app.world import _token_forms

    return any(re.search(r"(?<![\w'])" + re.escape(form), text_l) for form in _token_forms(tok))


def name_match_rank(text: str, name: str) -> tuple[bool, int, bool]:
    """How well a text (a line, or a wanted name) names this row (stage 8, F-Z): (every word of the row's
    name is in the text, how many of them are, the bare name stands in the text as a phrase). "rusty
    multimeter" against "I offer to sell my rusty multimeter" is (True, 2, True); "father's pre-war
    multimeter" against the same line is (False, 1, False): the line lacks the words that tell it apart."""
    from app.world import _bare_item_name

    text_l = re.sub(r"[’‘]", "'", str(text or "").lower())
    bare = re.sub(r"[’‘]", "'", _bare_item_name(name))
    words = _item_tokens(bare) or ([bare] if bare else [])
    if not words:
        return (False, 0, False)
    shared = sum(1 for w in words if _word_present(w, text_l))
    phrase = re.search(r"(?<![\w'])" + re.escape(bare) + r"(?![\w])", text_l) is not None
    return (shared == len(words), shared, phrase)


def best_named(text: str, rows: list[Any], name_of: Callable[[Any], str]) -> tuple[Any, list[Any]]:
    """The one row the text names best, by name_match_rank, and the rows tied at the top: a row whose words
    are all in the text beats one with words the text lacks; among those, the most shared words; then the
    bare name standing as a phrase. (None, tied) when two or more rows tie: the head noun alone tells
    nothing apart, so it matches only when a single row has it."""
    if not rows:
        return None, []
    # A row whose head noun the text never names is no match at all: a lone "bottle of beer" does not
    # answer a line about a bottle of whiskey (stage 3, T12).
    text_l = re.sub(r"[’‘]", "'", str(text or "").lower())

    def head_named(row: Any) -> bool:
        words = _item_tokens(name_of(row))
        return bool(words) and _word_present(words[-1], text_l)

    rows = [row for row in rows if head_named(row)]
    if not rows:
        return None, []
    ranked = [(name_match_rank(text, name_of(row)), row) for row in rows]
    top = max(rank for rank, _row in ranked)
    tied = [row for rank, row in ranked if rank == top]
    return (tied[0] if len(tied) == 1 else None), tied


def _pick_match(wanted: str, rows: list[Any], name_key: str) -> Any:
    """One row for a name, or None when none or several match. An exact bare name wins over everything;
    among several, the row whose own words the name has (best_named, F-Z); among rows still tied, the one
    whose head noun is the name's own head."""
    from app.world import _bare_item_name

    want = _bare_item_name(wanted)
    exact = [row for row in rows if _bare_item_name(str(row[name_key] or "")) == want]
    if len(exact) == 1:
        return exact[0]
    hits = [row for row in rows if _name_matches(wanted, str(row[name_key] or ""))]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        return None
    best, tied = best_named(want, hits, lambda row: str(row[name_key] or ""))
    if best is not None:
        return best
    want_tokens = _item_tokens(want)
    head = want_tokens[-1] if want_tokens else ""
    by_head = [row for row in tied if head and (_item_tokens(str(row[name_key] or "")) or [""])[-1] == head]
    return by_head[0] if len(by_head) == 1 else None


def holdings_of(conn: sqlite3.Connection, owner_kind: str, owner_id: int) -> list[dict[str, Any]]:
    """What a person carries or a place has lying about: rows with qty > 0, oldest first."""
    ensure_schema(conn)
    cur = conn.execute(
        "SELECT * FROM holdings WHERE owner_kind = ? AND owner_id = ? AND qty > 0 ORDER BY id ASC",
        (str(owner_kind), _int(owner_id)),
    )
    return [dict(row) for row in cur.fetchall()]


def holding_row(conn: sqlite3.Connection, owner_kind: str, owner_id: int, name: str) -> dict[str, Any] | None:
    """The owner's holdings row for this name (the engine's name matcher), or None."""
    cur = conn.execute(
        "SELECT * FROM holdings WHERE owner_kind = ? AND owner_id = ? AND qty > 0 ORDER BY id ASC",
        (str(owner_kind), _int(owner_id)),
    )
    rows = cur.fetchall()
    found = _pick_match(name, rows, "item_name")
    return dict(found) if found is not None else None


# Item names filed with junk (staged-full3 2026-11-22: "small loaf elias lacey", "horseshoe nail warin pollard",
# "item's name small belt knife", a bun filed as "round"): a field label, the name of someone here, a bare describing word.
_ITEM_LABEL_RE = re.compile(r"^\s*(?:the\s+)?(?:(?:item['’]?s?\s+name|item\s+name|name\s+of\s+(?:the\s+)?item)(?:\s*[:=-]\s*|\s+is\s+|\s+)"
                            r"|(?:name|item|thing)\s*[:=]\s*)", re.I)
_BARE_DESCRIBING = frozenset({
    "round", "small", "large", "big", "little", "tiny", "huge", "old", "new", "fresh", "stale", "rusty", "worn", "broken",
    "plain", "simple", "fine", "good", "bad", "heavy", "light", "long", "short", "sharp", "dull", "warm", "cold", "hot",
    "wooden", "golden", "clean", "dirty", "spare",
    "empty", "full", "half", "whole", "single", "extra", "other", "same", "several", "some", "few", "many", "ordinary",
    "cheap", "costly", "battered", "sturdy", "thin", "thick", "soft", "hard", "dark", "bright", "red", "blue", "green",
    "black", "white", "brown", "grey", "gray", "yellow",
})


def _people_words_here(conn: sqlite3.Connection) -> set[str]:
    words: set[str] = set()
    try:
        here = _here(conn)
        rows = conn.execute("SELECT name FROM npcs WHERE location_id = ?", (here,)).fetchall() if here else []
    except sqlite3.Error:
        rows = []
    for row in rows:
        if re.search(r"\d\s*$", str(row[0] or "")):
            continue  # an unnamed row ("Merchant 3"): its kind word is no name
        for w in re.findall(r"[A-Za-z][\w'’-]*", str(row[0] or "")):
            if len(w) >= 3:
                words.add(w.lower())
    return words


# A stand-in for a thing, never its name (staged-full10 2026-11-23: mittens filed as "fine set" and "pair", items T7 /
# T21; a price filed under "strong traveler such", factions T7). Closed-class words only, not a catalogue: the measure
# words a speaker uses for a thing already in view, and the function words a cut phrase ends on.
_STAND_IN_HEADS = frozenset({"set", "sets", "pair", "pairs", "one", "ones", "piece", "pieces", "lot", "lots", "bit", "bits",
                             "such", "kind", "sort", "couple", "bunch"})
_FUNCTION_TAIL = frozenset({"such", "as", "with", "of", "for", "to", "and", "or", "the", "a", "an", "that", "this", "these",
                            "those", "which", "who", "whom", "than", "from", "by", "in", "on", "at", "into", "your", "my",
                            "his", "her", "their", "its", "our"})


def stand_in_name(name: str) -> bool:
    """Is this filed name a stand-in rather than the thing's name: empty, ending on a function word ("strong traveler
    such"), or nothing but describing or sales words around one measure word ("fine set", "pair", "the one")?"""
    words = [w for w in re.findall(r"[a-z][a-z'’-]*", str(name or "").lower())]
    if not words:
        return True
    if words[-1] in _FUNCTION_TAIL:
        return True
    from app.clerk_read import _PITCH_WORDS

    core = [w for w in words if w not in _BARE_DESCRIBING and w not in _PITCH_WORDS and w not in {"a", "an", "the"}]
    return len(core) == 1 and core[0] in _STAND_IN_HEADS


def clean_item_name(conn: sqlite3.Connection, name: str) -> tuple[str, str]:
    """(clean name, why) for a thing about to be filed: a leading field label and a run of a present person's name
    words (with its "from / of / by" or "'s") are cut; a bare describing word is no name (returns "", why). The model
    names things freely; only these three junk shapes are repaired."""
    text = re.sub(r"\s+", " ", str(name or "").strip())
    why: list[str] = []
    cut = _ITEM_LABEL_RE.sub("", text, count=1).strip()
    if cut and cut != text and len(cut.split()) >= 1:
        text, _ = cut, why.append("label")
    people = _people_words_here(conn)
    if people:
        words = text.split()
        changed = False
        while len(words) > 1 and re.sub(r"['’]s$", "", words[-1].lower()) in people:
            words.pop()
            changed = True
            if len(words) > 1 and words[-1].lower() in {"from", "of", "by", "for"}:
                words.pop()
        while len(words) > 1 and re.sub(r"['’]s$", "", words[0].lower()) in people:
            words.pop(0)
            changed = True
        if changed:
            text = " ".join(words)
            why.append("person's name")
    if len(text.split()) == 1 and text.lower() in _BARE_DESCRIBING:
        return "", "a bare describing word"
    if stand_in_name(text):
        return "", "a stand-in, not the thing's name"
    return text, ", ".join(why)


def hold(conn: sqlite3.Connection, owner_kind: str, owner_id: int, name: str, qty: int, turn: int = 0) -> dict[str, Any] | None:
    """Add ``qty`` (negative takes away) of a thing to what an owner holds; the row goes at 0. Returns the row."""
    if str(owner_kind) not in OWNER_KINDS:
        raise ValueError(f"owner_kind must be npc or place, got {owner_kind!r}")
    ensure_schema(conn)
    clean = re.sub(r"\s+", " ", str(name or "").strip())
    if not clean:
        raise ValueError("a holding needs a name")
    delta = _int(qty)
    row = holding_row(conn, owner_kind, owner_id, clean)
    if row is None and delta > 0:
        cleaned, why = clean_item_name(conn, clean)
        if not cleaned:
            turn_ledger.note("clerk", "clerk_holding_name_refused", name=clean, why=why)
            return None
        if cleaned != clean:
            turn_ledger.note("clerk", "clerk_holding_name_cleaned", name=clean, to=cleaned, why=why)
            clean = cleaned
            row = holding_row(conn, owner_kind, owner_id, clean)
    if row is None:
        if delta <= 0:
            return None
        cur = conn.execute(
            "INSERT INTO holdings (owner_kind, owner_id, item_name, qty, turn) VALUES (?, ?, ?, ?, ?)",
            (str(owner_kind), _int(owner_id), clean, delta, _int(turn)),
        )
        stored = conn.execute("SELECT * FROM holdings WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(stored) if stored else None
    new_qty = max(0, _int(row["qty"]) + delta)
    if new_qty <= 0:
        conn.execute("DELETE FROM holdings WHERE id = ?", (row["id"],))
        return None
    conn.execute("UPDATE holdings SET qty = ?, turn = ? WHERE id = ?", (new_qty, _int(turn), row["id"]))
    stored = conn.execute("SELECT * FROM holdings WHERE id = ?", (row["id"],)).fetchone()
    return dict(stored) if stored else None


def _campaign_seed(conn: sqlite3.Connection) -> int:
    cached = rng.cached_campaign_seed()
    if cached is not None:
        return cached
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = 'campaign_rng_seed'").fetchone()
        if row:
            return int(json.loads(row["value"]))
    except (TypeError, ValueError, json.JSONDecodeError, sqlite3.Error):
        pass
    return rng.campaign_seed(conn)


def purse_band(role: str) -> tuple[str, tuple[int, int]]:
    """The band a role rolls its purse from: (band name, (low, high) in legacy gold)."""
    text = " " + re.sub(r"[^a-z ]+", " ", str(role or "").lower()) + " "
    for band, words, span in PURSE_BANDS:
        if any(f" {word} " in text or f" {word}s " in text for word in words):
            return band, span
    return "local", DEFAULT_BAND


def npc_purse(conn: sqlite3.Connection, npc_id: int, *, seed: int | None = None, store: bool = True) -> int:
    """What this person has to pay with, in base units. NULL the first time: rolled from the role's band
    (seeded by the campaign seed and the id, so it is the same on every call) and stored when ``store``."""
    ensure_schema(conn)
    row = conn.execute("SELECT id, role, purse_units FROM npcs WHERE id = ?", (_int(npc_id),)).fetchone()
    if row is None:
        return 0
    if row["purse_units"] is not None:
        return max(0, _int(row["purse_units"]))
    band, (low, high) = purse_band(str(row["role"] or ""))
    root = seed if seed is not None else _campaign_seed(conn)
    gold = rng.rng_for("npc_purse", seed=root, salt=f"{row['id']}:{band}").randint(low, high)
    units = currency.from_legacy_gold(gold, currency.active_set(conn))
    if store:
        conn.execute("UPDATE npcs SET purse_units = ? WHERE id = ?", (units, row["id"]))
    return units


def set_npc_purse(conn: sqlite3.Connection, npc_id: int, units: int) -> int:
    ensure_schema(conn)
    value = max(0, _int(units))
    conn.execute("UPDATE npcs SET purse_units = ? WHERE id = ?", (value, _int(npc_id)))
    return value


# ---------------------------------------------------------------------------
# Records: debts (stage 4)
# ---------------------------------------------------------------------------


def _creditor_fields(conn: sqlite3.Connection, creditor: Any) -> tuple[str, int, str]:
    """(creditor_kind, creditor_id, creditor_name) for an npcs id, a code, a {"kind","id","name"} dict or a
    plain name. A name no row holds is kind 'name' with id 0."""
    if isinstance(creditor, dict):
        kind = str(creditor.get("kind") or "npc")
        cid = _int(creditor.get("id"))
        name = str(creditor.get("name") or "")
        if kind == "npc" and cid:
            row = conn.execute("SELECT name FROM npcs WHERE id = ?", (cid,)).fetchone()
            return "npc", cid, str((row["name"] if row else "") or name)
        return ("npc", cid, name) if cid else ("name", 0, name)
    if isinstance(creditor, int) and not isinstance(creditor, bool):
        row = conn.execute("SELECT name FROM npcs WHERE id = ?", (creditor,)).fetchone()
        return "npc", int(creditor), str(row["name"] if row else "")
    text = str(creditor or "").strip()
    code = _code(text)
    npc = _npc_by_code(conn, code) if code and _CODE_RE.match(code) else None
    if npc is not None:
        return "npc", _int(npc["id"]), str(npc["name"] or "")
    if text:
        row = conn.execute("SELECT id, name FROM npcs WHERE lower(name) = lower(?)", (text,)).fetchone()
        if row is not None:
            return "npc", _int(row["id"]), str(row["name"] or "")
    return "name", 0, text


def owe(conn: sqlite3.Connection, creditor: Any, amount: int, note: str = "", turn: int = 0) -> dict[str, Any] | None:
    """File a debt of ``amount`` base units to ``creditor`` (an npcs id, a code, a name or a dict); None for
    nothing owed. A debt already on record to the same creditor grows by the amount instead."""
    ensure_schema(conn)
    units = _int(amount)
    if units <= 0:
        return None
    kind, cid, name = _creditor_fields(conn, creditor)
    if not cid and not name:
        return None
    for row in debts_to(conn, {"kind": kind, "id": cid, "name": name}):
        conn.execute("UPDATE debts SET amount_units = amount_units + ?, turn = ? WHERE id = ?", (units, _int(turn), row["id"]))
        stored = conn.execute("SELECT * FROM debts WHERE id = ?", (row["id"],)).fetchone()
        return dict(stored) if stored else None
    cur = conn.execute(
        "INSERT INTO debts (creditor_kind, creditor_id, creditor_name, amount_units, note, turn) VALUES (?, ?, ?, ?, ?, ?)",
        (kind, cid, name[:120], units, str(note or "")[:300], _int(turn)),
    )
    stored = conn.execute("SELECT * FROM debts WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(stored) if stored else None


def debts_to(conn: sqlite3.Connection, creditor: Any) -> list[dict[str, Any]]:
    """Open debts (amount > 0) to this creditor: by npcs id when bound, else by name, oldest first."""
    ensure_schema(conn)
    kind, cid, name = _creditor_fields(conn, creditor)
    if kind == "npc" and cid:
        rows = conn.execute(
            "SELECT * FROM debts WHERE amount_units > 0 AND ((creditor_kind = 'npc' AND creditor_id = ?) "
            "OR (creditor_kind = 'name' AND lower(creditor_name) = lower(?) AND ? != '')) ORDER BY id ASC",
            (cid, name, name),
        ).fetchall()
    elif name:
        rows = conn.execute(
            "SELECT * FROM debts WHERE amount_units > 0 AND lower(creditor_name) = lower(?) ORDER BY id ASC", (name,)
        ).fetchall()
    else:
        rows = []
    return [dict(r) for r in rows]


def open_debts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    ensure_schema(conn)
    return [dict(r) for r in conn.execute("SELECT * FROM debts WHERE amount_units > 0 ORDER BY id ASC").fetchall()]


def unbound_debts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Debts filed to a name no npcs row holds (the backstory's creditor), oldest first."""
    return [d for d in open_debts(conn) if str(d.get("creditor_kind")) != "npc" or not _int(d.get("creditor_id"))]


def bind_debt(conn: sqlite3.Connection, debt_id: int, npc_id: int) -> dict[str, Any] | None:
    """Bind a debt to the person it is paid to. The name on the row stays as the note's context."""
    row = conn.execute("SELECT * FROM debts WHERE id = ?", (_int(debt_id),)).fetchone()
    npc = conn.execute("SELECT id, name FROM npcs WHERE id = ?", (_int(npc_id),)).fetchone()
    if row is None or npc is None:
        return None
    conn.execute("UPDATE debts SET creditor_kind = 'npc', creditor_id = ? WHERE id = ?", (_int(npc["id"]), row["id"]))
    stored = conn.execute("SELECT * FROM debts WHERE id = ?", (row["id"],)).fetchone()
    return dict(stored) if stored else None


def pay_debt(conn: sqlite3.Connection, debt_id: int, amount: int, turn: int = 0) -> dict[str, Any] | None:
    """Reduce a debt by a payment; returns {"id", "before", "paid", "after"} (after is never below 0)."""
    row = conn.execute("SELECT * FROM debts WHERE id = ?", (_int(debt_id),)).fetchone()
    if row is None:
        return None
    before = max(0, _int(row["amount_units"]))
    paid = min(before, max(0, _int(amount)))
    conn.execute("UPDATE debts SET amount_units = ?, turn = ? WHERE id = ?", (before - paid, _int(turn), row["id"]))
    return {"id": _int(row["id"]), "before": before, "paid": paid, "after": before - paid}


def debt_for_payment(conn: sqlite3.Connection, npc_id: int, evidence: str = "") -> dict[str, Any] | None:
    """The debt a payment to this person settles: one bound to them first; else, when the line speaks of a
    debt, the one unbound debt on record (it is bound to them at apply). None when nothing is owed."""
    bound = debts_to(conn, _int(npc_id))
    if bound:
        return bound[0]
    if not _DEBT_WORD_RE.search(str(evidence or "")):
        return None
    loose = unbound_debts(conn)
    return loose[0] if len(loose) == 1 else None


def debt_from_backstory(text: str, cset: dict[str, Any]) -> dict[str, Any] | None:
    """The one debt a backstory states ("owes them two hundred caps for a water filter"): {"creditor", "units",
    "note"}; creditor "" when the text only says them / him / her. None when no sum is read."""
    body = _fold_scaled_numbers(re.sub(r"\s+", " ", str(text or "")))
    for m in _BACKSTORY_DEBT_RE.finditer(body):
        try:
            found = currency.parse_amount(m.group("sum"), cset)
        except Exception:
            found = None
        units = _int((found or {}).get("units"))
        if units <= 0:
            continue
        who = str(m.group("who") or "").strip()
        if who.lower() in {"them", "him", "her", "you", "us", "me"}:
            # "runs salvage for the Ledger ... and owes them": the last named party before the debt.
            named = re.findall(r"\b(?:the|for|to|with|by)\s+((?:[A-Z][\w'’-]+)(?:\s+(?:of\s+)?[A-Z][\w'’-]+){0,2})", body[:m.start()])
            creditor = named[-1] if named else ""
        else:
            creditor = re.sub(r"^(?:the)\s+", "", who, flags=re.I)
        tail = body[m.end():m.end() + 80]
        reason = re.match(r"\s*for\s+(?P<what>[^.;,]{1,60})", tail)
        return {"creditor": creditor, "units": units, "note": (reason.group("what").strip() if reason else "")[:120]}
    return None


# ---------------------------------------------------------------------------
# Reading the records for a form
# ---------------------------------------------------------------------------


def _here(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    return _int(row[0] if row else 0)


def _npc_by_code(conn: sqlite3.Connection, code: str) -> Any:
    return conn.execute("SELECT * FROM npcs WHERE code = ?", (code,)).fetchone()


def _place_by_code(conn: sqlite3.Connection, code: str) -> Any:
    return conn.execute("SELECT * FROM locations WHERE code = ?", (code,)).fetchone()


def _row_get(row: Any, key: str, default: Any = None) -> Any:
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


def _resolve_other(conn: sqlite3.Connection, code: str | None, here: int) -> dict[str, Any] | None:
    """The other side as a fact: {"kind": npc|place, "id", "code", "name", "present", "dead"}; None for nobody."""
    if not code:
        return None
    npc = _npc_by_code(conn, code)
    if npc is not None:
        where = _int(npc["location_id"])
        dead = bool(_int(_row_get(npc, "dead", 0)) or _int(_row_get(npc, "died_turn", 0)))
        return {
            "kind": "npc", "id": _int(npc["id"]), "code": code, "name": str(npc["name"] or ""),
            "present": bool(where and where == here), "dead": dead, "role": str(npc["role"] or ""),
        }
    place = _place_by_code(conn, code)
    if place is not None:
        pid = _int(place["id"])
        return {
            "kind": "place", "id": pid, "code": code, "name": str(place["name"] or ""),
            "present": bool(pid and pid == here), "dead": False, "role": "",
        }
    return None


def _held_row(conn: sqlite3.Connection, item: dict[str, Any]) -> Any:
    """The player's inventory row for the form's item: by code first, then by name through the engine's matcher."""
    code = item.get("code")
    if code:
        row = conn.execute("SELECT * FROM inventory WHERE code = ? AND quantity > 0", (str(code),)).fetchone()
        if row is not None:
            return row
    name = str(item.get("name") or "")
    if not name:
        return None
    from app.world import _inventory_row_named

    row = _inventory_row_named(conn, name)
    if row is not None and _int(row["quantity"]) > 0:
        return row
    rows = conn.execute("SELECT * FROM inventory WHERE quantity > 0").fetchall()
    return _pick_match(name, rows, "name")


def _offer_for(conn: sqlite3.Connection, kind: str, name: str, npc_id: int) -> dict[str, Any] | None:
    """The newest open offer of this kind for this item with this person (or with nobody named)."""
    key = trade.item_key(name)
    for offer in trade.open_offers(conn, limit=50):
        if offer.get("kind") != kind:
            continue
        if offer.get("item_key") != key and not _name_matches(name, str(offer.get("item_name") or "")):
            continue
        seller = _int(offer.get("seller_npc_id"))
        if seller and npc_id and seller != npc_id:
            continue
        return offer
    return None


def _offer_price(offer: dict[str, Any]) -> int:
    if offer.get("status") == "countered" and _int(offer.get("counter_price")) > 0:
        return _int(offer.get("counter_price"))
    return _int(offer.get("total_price"))


def _agreed_offer_for(conn: sqlite3.Connection, name: str, npc_id: int, stated: int) -> dict[str, Any] | None:
    """An open offer for this item with this person at the very sum the line states, whatever its kind: the
    player's "five caps for the board" filed as a buy and "five caps is fine, here is the board" two turns on
    are one agreement (qwen30 T40-T42)."""
    if stated <= 0:
        return None
    key = trade.item_key(name)
    for offer in trade.open_offers(conn, limit=50):
        if offer.get("item_key") != key and not _name_matches(name, str(offer.get("item_name") or "")):
            continue
        seller = _int(offer.get("seller_npc_id"))
        if seller and npc_id and seller != npc_id:
            continue
        if _offer_price(offer) == stated:
            return offer
    return None


def _players_own_bid(offer: dict[str, Any]) -> bool:
    """An offer on record that is the player's own bid, still unanswered: filed from the player's line by the scene
    (note "player_offer") or by propose_price (price_basis "player"), and in status 'offered'."""
    if str(offer.get("status") or "") != "offered":
        return False
    return str(offer.get("note") or "") == "player_offer" or str(offer.get("price_basis") or "") == "player"


def _price_on_record(conn: sqlite3.Connection, kind: str, name: str, qty: int, npc_id: int, *,
                     offer_id: int = 0, stated: int | None = None) -> dict[str, Any] | None:
    """The price the records hold for this trade: the offer the form answers (``offer_id``), else an open
    offer of this kind, else an open offer at the stated sum, else the price ledger. None = no record."""
    if offer_id:
        answered = trade.get_offer(conn, offer_id)
        if answered is not None and answered.get("status") in (*trade.OPEN_STATES, "accepted"):
            return {"basis": "offer", "offer_id": _int(answered.get("id")), "offer": answered, "price": _offer_price(answered)}
    offer = _offer_for(conn, kind, name, npc_id)
    if offer is not None and _int(stated) > 0 and _offer_price(offer) <= 0:
        # A thing held out at no price (a gift) never prices a trade at a sum the player states (staged-full6
        # 2026-11-23, factions T9: "buy the loaf of bread from @A for 2 copper" settled on the gift at 0 and paid
        # nothing): the stated sum goes on to the asking price.
        offer = None
    if offer is not None and _int(stated) > 0 and _offer_price(offer) != _int(stated) and _players_own_bid(offer):
        # The player's own earlier bid, never answered, is no price the seller holds: a new sum the player states
        # replaces it (staged-full10 2026-11-23, persist T4: "I pay @B $15000 for the coil" was charged the T3 bid of
        # $150 on record as the "offer"). A seller's offer still caps an overbid (Clerk.md stage 4a).
        turn_ledger.note("clerk", "clerk_own_bid_superseded", offer_id=_int(offer.get("id")),
                         was=_offer_price(offer), stated=_int(stated))
        offer = None
    if offer is None and stated:
        offer = _agreed_offer_for(conn, name, npc_id, _int(stated))
    if offer is not None:
        return {"basis": "offer", "offer_id": _int(offer.get("id")), "offer": offer, "price": _offer_price(offer)}
    known = trade.known_price(conn, name)
    if not known:
        # The ledger keys "half-full flask of water"; the line says "the flask": the engine's own
        # name matcher decides, one row only (hermes-waste100 T54).
        rows = conn.execute("SELECT * FROM price_index ORDER BY last_turn DESC").fetchall()
        found = _pick_match(name, rows, "item_name")
        known = dict(found) if found is not None else None
    if known:
        unit = _int(known.get("last_price")) or _int(known.get("first_price"))
        if unit > 0:
            return {"basis": "ledger", "offer_id": 0, "offer": None, "price": unit * max(1, qty)}
    return None


def is_coin_name(name: str, cset: dict[str, Any] | None = None) -> bool:
    """A holding or item named by the coin's own word ("bottle caps", "coins"): a word of the world's set
    (``cset``, the active one) first, then the engine's old coin matcher."""
    text = " ".join(str(name or "").strip().lower().split())
    if not text:
        return False
    if cset is not None:
        words = set(currency.coin_words(cset))
        if text in words or (text.split() or [""])[-1] in words:
            return True
    try:
        from app.world import _coin_name_match

        return bool(_coin_name_match(text))
    except Exception:
        return False


def coin_units_of(name: str, qty: int, cset: dict[str, Any]) -> int:
    """What a coin holding is worth in base units: ``qty`` of the denomination the name is (clerk_scene.coin_holding
    files "bottle caps" x6), else the sum the name itself states ("1 gold and 5 silver" x1); 0 when neither."""
    count = max(1, _int(qty, 1))
    denom = currency.denomination(cset, str(name or "").strip().lower())
    if denom is not None:
        return count * max(0, _int(denom.get("value"), 0))
    try:
        found = currency.parse_amount(str(name or ""), cset)
    except Exception:
        found = None
    units = _int((found or {}).get("units"))
    if units > 0:
        return units * count
    # A bare coin word of the old sets ("coins"): one of the smallest unit each.
    return count if is_coin_name(name, cset) else 0


# ---------------------------------------------------------------------------
# check: pure read, one decision string
# ---------------------------------------------------------------------------


def seller_stock(conn: sqlite3.Connection, npc_id: int, name: str, here: int) -> tuple[str, int, dict[str, Any]] | None:
    """(owner kind, owner id, holding row) for the thing a seller sells: their own holding first, else a holding
    of the place they stand in (staged-full 2026-11-22, skills T11: the billhooks on the shop's racks are the
    shopkeeper's to sell). None when neither holds it."""
    row = holding_row(conn, "npc", npc_id, name)
    if row:
        return "npc", int(npc_id), row
    if here:
        row = holding_row(conn, "place", here, name)
        if row:
            return "place", int(here), row
    return None


def _verdict(ok: bool, reason: str, facts: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
    if not ok:
        turn_ledger.note("clerk", reason, request=request, facts=facts)
    return {"ok": ok, "reason": reason, "facts": facts}


def check(conn: sqlite3.Connection, request: dict[str, Any]) -> dict[str, Any]:
    """Does this move meet the records? {"ok", "reason", "facts"}; never writes purse, inventory or holdings."""
    ensure_schema(conn)
    req = make_request(**request) if not _is_form(request) else request
    act = req["act"]
    item = req.get("item")
    qty = max(1, _int((item or {}).get("qty"), 1))
    here = _here(conn)
    cset = currency.active_set(conn)
    facts: dict[str, Any] = {"here": here, "act": act, "who": req["who"]}
    other = _resolve_other(conn, req.get("other"), here)
    if other is not None:
        facts["other"] = other
    mover_is_player = req["who"] == "player"
    mover = None if mover_is_player else _resolve_other(conn, req["who"], here)
    if mover is not None:
        facts["mover"] = mover

    # --- held: the mover holds the thing (give, sell, drop, use; take reads the other's holdings) ---
    held_row = None
    held_qty = 0
    if act in ("give", "sell", "drop", "use", "consume"):
        if item is None:
            facts["why"] = "no item named"
            return _verdict(False, NOT_HELD, facts, req)
        if mover_is_player:
            held_row = _held_row(conn, item)
            held_qty = _int(held_row["quantity"]) if held_row is not None else 0
            if held_row is not None:
                facts["item"] = {"name": str(held_row["name"]), "code": str(held_row["code"] or ""), "held": held_qty}
        else:
            held = holding_row(conn, "npc", mover["id"], item.get("name") or "") if mover else None
            held_qty = _int(held["qty"]) if held else 0
            if held:
                facts["item"] = {"name": held["item_name"], "code": "", "held": held_qty}
        if held_qty <= 0:
            facts["item"] = facts.get("item") or {"name": item.get("name") or "", "code": item.get("code") or "", "held": 0}
            return _verdict(False, NOT_HELD, facts, req)
    if act == "take":
        if item is None:
            facts["why"] = "no item named"
            return _verdict(False, NOT_HELD, facts, req)
        source = other or {"kind": "place", "id": here, "code": "", "name": "", "present": bool(here), "dead": False}
        facts["other"] = source
        held = holding_row(conn, source["kind"], source["id"], item.get("name") or "")
        held_qty = _int(held["qty"]) if held else 0
        facts["item"] = {"name": held["item_name"] if held else (item.get("name") or ""), "code": "", "held": held_qty}
        if held_qty <= 0:
            return _verdict(False, NOT_HELD, facts, req)
        if not source.get("present"):
            return _verdict(False, NOT_HERE, facts, req)
        if held_qty < qty:
            return _verdict(False, SHORT, facts, req)
        if held and is_coin_name(str(held["item_name"]), cset):
            # Coin found and taken reaches the purse, never an inventory row (stage 4).
            facts["coin_units"] = coin_units_of(str(held["item_name"]), qty, cset)
        return _verdict(True, OK, facts, req)

    # --- present: the other side is here and is someone ---
    if act in ("give", "sell", "buy", "pay"):
        if not mover_is_player:
            # Someone here hands or pays the player: they must be here and alive; the player is the other side.
            if mover is None or mover.get("kind") != "npc":
                facts["why"] = f"no one holds the code {req.get('who')}"
                return _verdict(False, NOT_HERE, facts, req)
            if not mover.get("present") or mover.get("dead"):
                facts["why"] = "they are dead" if mover.get("dead") else "they are not here"
                return _verdict(False, NOT_HERE, facts, req)
        elif other is None:
            facts["why"] = "nobody named" if not req.get("other") else f"no one holds the code {req.get('other')}"
            return _verdict(False, NOT_HERE, facts, req)
        elif not other.get("present"):
            return _verdict(False, NOT_HERE, facts, req)
        elif other.get("dead") and act != "give":
            facts["why"] = "they are dead"
            return _verdict(False, NOT_HERE, facts, req)

    # --- the price the records hold (buy, sell) ---
    record: dict[str, Any] | None = None
    if act in ("buy", "sell"):
        if item is None:
            facts["why"] = "no item named"
            return _verdict(False, NO_OFFER, facts, req)
        name = str((facts.get("item") or {}).get("name") or item.get("name") or "")
        npc_id = other["id"] if other and other["kind"] == "npc" else 0
        record = _price_on_record(conn, act, name, qty, npc_id, offer_id=_int(req.get("offer_id")), stated=req.get("amount"))
        if record is not None:
            facts["price"] = record["price"]
            facts["basis"] = record["basis"]
            facts["offer_id"] = record["offer_id"]
            if record["basis"] == "ledger" and _int(req.get("amount")) > 0:
                # A stated sum is the price the player commits to; the ledger's is only what the other side
                # holds the thing to be worth (the asking propose_price answers with), never the deal's
                # price (stage 8, F-AI: "one hundred caps for my father's multimeter" bought it at 30).
                facts["asking"] = record["price"]
                facts["price"] = _int(req["amount"])
        if req.get("amount") is not None:
            facts["amount_stated"] = req["amount"]
        if other is not None and other["kind"] == "npc":
            stock = seller_stock(conn, other["id"], name, here) if act == "buy" else None
            if act == "sell":
                row = holding_row(conn, "npc", other["id"], name)
                stock = ("npc", other["id"], row) if row else None
            if stock:
                facts["stock"] = _int(stock[2]["qty"])
                facts["stock_owner"] = f"{stock[0]}:{stock[1]}"
                if act == "buy" and "item" not in facts and str(stock[2].get("item_name") or "").strip():
                    # The thing bought is the seller's own row: its name goes into the pack, so the body slot is read
                    # from the thing's name, not from what the line or a quote called it (staged-full10 2026-11-23,
                    # items T7/T14: bought as "fine set" while the "pair of fur mittens" stayed with the seller).
                    facts["item"] = {"name": str(stock[2]["item_name"]), "code": "", "held": 0}

    # --- can_pay: the payer's purse covers the price ---
    if act in ("buy", "pay", "sell"):
        if act == "pay":
            price = req.get("amount")
            if price is None or price <= 0:
                facts["why"] = "no sum named"
                return _verdict(False, NO_OFFER, facts, req)
            facts["price"] = price
            if mover_is_player and other is not None and other["kind"] == "npc":
                debt = debt_for_payment(conn, other["id"], str(req.get("evidence") or ""))
                if debt is not None:
                    facts["debt"] = {"id": _int(debt["id"]), "owed": _int(debt["amount_units"]),
                                     "creditor": str(debt.get("creditor_name") or other.get("name") or "")}
        else:
            price = facts.get("price") if record is not None else req.get("amount")
        payer_is_player = (act in ("buy", "pay") and mover_is_player) or (act == "sell" and not mover_is_player)
        if price is not None and price > 0:
            if payer_is_player:
                purse = _purse.purse_units(conn, cset)
                facts["purse"] = purse
            else:
                # The player's sale is paid by the other side; a person's own pay or buy is paid by them.
                payer = other if mover_is_player else mover
                payer = payer if payer and payer.get("kind") == "npc" else None
                purse = npc_purse(conn, payer["id"], store=False) if payer else 0
                facts["other_purse"] = purse
            if purse < price:
                return _verdict(False, CANNOT_PAY, facts, req)

    # --- on_record: a buy or sell needs a price the records hold ---
    if act in ("buy", "sell") and record is None:
        facts["why"] = "no offer or ledger price for this item"
        return _verdict(False, NO_OFFER, facts, req)

    # --- quantity: enough of it ---
    if act in ("give", "sell", "drop", "use", "consume") and held_qty < qty:
        return _verdict(False, SHORT, facts, req)
    if act == "buy" and "stock" in facts and facts["stock"] < qty:
        return _verdict(False, SHORT, facts, req)
    return _verdict(True, OK, facts, req)


def _is_form(request: Any) -> bool:
    return isinstance(request, dict) and set(request) == FORM_KEYS


# ---------------------------------------------------------------------------
# apply: only after an ok verdict, through the engine's own writers
# ---------------------------------------------------------------------------


def _journal(conn: sqlite3.Connection, turn: int, content: str) -> None:
    try:
        conn.execute(
            "INSERT INTO journal (turn, kind, content) VALUES (?, ?, ?)", (_int(turn), "trade", content[:900])
        )
    except sqlite3.Error:
        pass


def _move_inventory(conn: sqlite3.Connection, name: str, delta: int, reason: str, **extra: Any) -> dict[str, Any]:
    from app.world import _apply_inventory

    change = {"name": name, "quantity_delta": int(delta), "source": "clerk", "reason": reason, **extra}
    _apply_inventory(conn, [change])
    return change


def _settle_offer(conn: sqlite3.Connection, offer_id: int, price: int, turn: int) -> dict[str, Any] | None:
    """Close the offer the move settles at the settled price: open -> accepted -> settled; one a haggle
    already accepted goes straight to settled."""
    if not offer_id:
        return None
    current = trade.get_offer(conn, offer_id)
    if current is None:
        return None
    if current.get("status") in trade.OPEN_STATES:
        accepted = trade.accept_offer(conn, offer_id, turn=turn, price=price)
        if accepted is None:
            return None
    elif current.get("status") != "accepted":
        return None
    elif _int(current.get("total_price")) != _int(price):
        conn.execute("UPDATE trade_offers SET total_price = ?, unit_price = ? WHERE id = ?",
                     (_int(price), max(0, _int(price) // max(1, _int(current.get("quantity"), 1))), _int(offer_id)))
    return trade.mark_settled(conn, offer_id, turn=turn)


def _drunk_from(evidence: str, name: str) -> bool:
    """Does the line drink, sip or pour *from* this thing ("drink from my waterskin", "take a swig from the flask")?"""
    text = _CODE_MARK_RE.sub("", str(evidence or "")).lower()
    for m in re.finditer(r"\b(?:drink|drinks|drinking|drank|sip|sips|sipping|swig|swigs|gulp|gulps|gulping|quaff|quaffing|"
                         r"pour|pours|pouring|draught|mouthful)\b[^.;!?]{0,40}?\bfrom\s+([^.;!?,]{1,60})", text):
        words = set(re.findall(r"[a-z0-9']+", m.group(1)))
        if words & _head_nouns(name):
            return True
    return False


_CODE_MARK_RE = re.compile(r"(?<![\w])[!@#&]\[?\[?[A-Za-z]{1,3}\d*\]?\]?")
_WEAR_CUE_RE = re.compile(r"\b(?:put(?:ting)?|pull(?:ing)?|slip(?:ping)?|strap(?:ping)?|buckl(?:e|ing))\b[^.;!?]{0,60}?\bon\b"
                          r"|\b(?:wear|wearing|don|donning)\b", re.I)


def _equip_worn(conn: sqlite3.Connection, item: dict[str, Any]) -> str:
    """Put a held thing on its body slot (put on / wear, staged-full3 2026-11-22 items T17): the slot is the engine's
    own (app.gear by name, then item type); a thing with no body slot is only used. Returns the slot code or ""."""
    from app.world import _apply_equipment_changes, _default_equip_slot_for_item

    row = _held_row(conn, item)
    if row is None:
        return ""
    keys = row.keys() if hasattr(row, "keys") else []
    item_type = str(row["item_type"] or "") if "item_type" in keys else ""
    slot = _default_equip_slot_for_item(str(row["name"] or ""), item_type)
    if not slot:
        turn_ledger.note("clerk", "clerk_wear_no_slot", item=str(row["name"] or ""))
        return ""
    _apply_equipment_changes(conn, [{"item_code": str(row["code"] or "") or str(row["name"] or ""), "slot_code": slot,
                                     "slot_name": slot}])
    return slot


def apply(conn: sqlite3.Connection, request: dict[str, Any], *, turn: int) -> dict[str, Any]:
    """Check, then move purse, inventory, holdings and the offer; the engine's writers do the writing.

    Returns {"ok", "reason", "facts", "applied": {...}, "request"}; a refusal applies nothing and carries
    the check's reason. Applied keys: inventory (the change dicts handed to world._apply_inventory),
    purse_delta (player, base units), npc_purse (id -> delta), holdings (owner -> name -> delta),
    offer (the settled offer id), journal (the line written).
    """
    req = make_request(**request) if not _is_form(request) else request
    verdict = check(conn, req)
    if not verdict["ok"]:
        return {**verdict, "applied": {}, "request": req}
    facts = verdict["facts"]
    act = req["act"]
    item = req.get("item") or {}
    qty = max(1, _int(item.get("qty"), 1))
    name = str((facts.get("item") or {}).get("name") or item.get("name") or "")
    other = facts.get("other")
    cset = currency.active_set(conn)
    applied: dict[str, Any] = {"inventory": [], "purse_delta": 0, "npc_purse": {}, "holdings": {}, "offer": 0}
    other_label = (other or {}).get("name") or (other or {}).get("code") or ""
    price = _int(facts.get("price"))
    line = ""

    if act == "give":
        applied["inventory"].append(_move_inventory(conn, name, -qty, f"given to {other_label}"))
        if other and other["kind"] == "npc":
            hold(conn, "npc", other["id"], name, qty, turn)
            applied["holdings"][f"npc:{other['id']}"] = {name: qty}
        line = f"Gave {name} x{qty} to {other_label}."
    elif act == "drop":
        here = _int(facts.get("here"))
        applied["inventory"].append(_move_inventory(conn, name, -qty, "dropped"))
        if here:
            hold(conn, "place", here, name, qty, turn)
            applied["holdings"][f"place:{here}"] = {name: qty}
        line = f"Set down {name} x{qty}."
    elif act == "use":
        applied["used"] = {"name": name, "qty": qty}
        line = f"Used {name}."
        # The line's codes ("!I1", "@A") are read out first: the "!" of "put my leather boots !I1 back on" ended the
        # put ... on span at the code (staged-full8 2026-11-23, items T14: filed as a plain use, never worn).
        if _WEAR_CUE_RE.search(_CODE_MARK_RE.sub("", str(req.get("evidence") or ""))):
            slot = _equip_worn(conn, item or {"name": name})
            if slot:
                applied["equipped"] = {"name": name, "slot": slot}
                line = f"Put on {name}."
    elif act == "consume" and _drunk_from(str(req.get("evidence") or ""), name):
        # Drunk *from* it: the thing is the vessel, and a drink from it leaves it held (staged-full8 2026-11-23, map
        # T9: "drink from my waterskin" took the waterskin row to 0). Grammar, not a vessel list: the "from".
        applied["used"] = {"name": name, "qty": qty}
        line = f"Drank from {name}."
        turn_ledger.note("clerk", "clerk_drunk_from_kept", item=name,
                         why="a drink from a held thing uses what is in it, not the thing")
    elif act == "consume":
        applied["inventory"].append(_move_inventory(conn, name, -qty, "consumed"))
        applied["used"] = {"name": name, "qty": qty, "consumed": True}
        line = f"Used up {name} x{qty}."
    elif act == "take":
        hold(conn, other["kind"], other["id"], name, -qty, turn)
        applied["holdings"][f"{other['kind']}:{other['id']}"] = {name: -qty}
        coin_units = _int(facts.get("coin_units"))
        if coin_units > 0:
            # Coin found reaches the purse by the take, never an inventory row (stage 4).
            _purse.add_units(conn, coin_units, cset)
            applied["purse_delta"] = coin_units
            applied["coin"] = {"name": name, "qty": qty, "units": coin_units}
            turn_ledger.note("clerk", COIN_TAKEN, name=name, qty=qty, units=coin_units)
            line = f"Took {currency.format_amount(coin_units, cset)}" + (f" from {other_label}." if other_label else ".")
        else:
            applied["inventory"].append(_move_inventory(conn, name, qty, f"taken from {other_label or 'here'}"))
            line = f"Took {name} x{qty}" + (f" from {other_label}." if other_label else ".")
    elif act == "sell":
        applied["inventory"].append(_move_inventory(conn, name, -qty, f"sold to {other_label}"))
        if price:
            _purse.add_units(conn, price, cset)
            applied["purse_delta"] = price
        if other and other["kind"] == "npc":
            had = npc_purse(conn, other["id"])
            set_npc_purse(conn, other["id"], had - price)
            applied["npc_purse"][other["id"]] = -price
            hold(conn, "npc", other["id"], name, qty, turn)
            applied["holdings"][f"npc:{other['id']}"] = {name: qty}
        settled = _settle_offer(conn, _int(facts.get("offer_id")), price, turn)
        applied["offer"] = _int((settled or {}).get("id"))
        line = f"Sold {name} x{qty} to {other_label} for {currency.format_amount(price, cset)}."
    elif act == "buy":
        offer = ((facts.get("basis") == "offer") and _offer_for(conn, "buy", name, (other or {}).get("id", 0))) or None
        extra: dict[str, Any] = {}
        if offer and offer.get("category"):
            extra["item_type"] = trade.ITEM_TYPE_BY_CATEGORY.get(str(offer.get("category")), "misc")
        applied["inventory"].append(_move_inventory(conn, name, qty, f"bought from {other_label}", **extra))
        if price:
            _purse.add_units(conn, -price, cset)
            applied["purse_delta"] = -price
        if other and other["kind"] == "npc":
            had = npc_purse(conn, other["id"])
            set_npc_purse(conn, other["id"], had + price)
            applied["npc_purse"][other["id"]] = price
            if "stock" in facts:
                owner = str(facts.get("stock_owner") or f"npc:{other['id']}")
                kind, _, owner_id = owner.partition(":")
                hold(conn, kind, _int(owner_id), name, -qty, turn)
                applied["holdings"][owner] = {name: -qty}
        settled = _settle_offer(conn, _int(facts.get("offer_id")), price, turn)
        applied["offer"] = _int((settled or {}).get("id"))
        if price > 0:
            line = f"Bought {name} x{qty} from {other_label} for {currency.format_amount(price, cset)}."
        else:
            # A thing taken at no price is given, not bought (staged-full10 2026-11-23, items T21: the gifted mittens
            # were journalled "Bought pair x1 for no copper").
            line = f"Given {name} x{qty} by {other_label}."
    elif act == "pay":
        if req["who"] == "player":
            _purse.add_units(conn, -price, cset)
            applied["purse_delta"] = -price
            if other and other["kind"] == "npc":
                had = npc_purse(conn, other["id"])
                set_npc_purse(conn, other["id"], had + price)
                applied["npc_purse"][other["id"]] = price
            line = f"Paid {currency.format_amount(price, cset)} to {other_label}."
            debt = facts.get("debt") if isinstance(facts.get("debt"), dict) else None
            if debt and other and other["kind"] == "npc":
                # A payment to a creditor comes off the debt (stage 4); a debt filed to a name is bound to them.
                bind_debt(conn, _int(debt["id"]), other["id"])
                paid = pay_debt(conn, _int(debt["id"]), price, turn)
                if paid is not None:
                    applied["debt"] = {**paid, "creditor": str(debt.get("creditor") or other_label)}
                    # paid_to is who took the coin (a go-between, stage1 T13 Tomas); creditor is the row's own.
                    turn_ledger.note("clerk", DEBT_PAID, paid_to=other_label, creditor=str(debt.get("creditor") or ""),
                                     paid=paid["paid"], remaining=paid["after"])
                    line = (f"Paid {currency.format_amount(price, cset)} to {other_label} against the debt; "
                            + (f"{currency.format_amount(paid['after'], cset)} still owed." if paid["after"] > 0 else "the debt is cleared."))
        else:
            payer = facts.get("mover") if isinstance(facts.get("mover"), dict) else None
            if payer and payer["kind"] == "npc":
                had = npc_purse(conn, payer["id"])
                set_npc_purse(conn, payer["id"], had - price)
                applied["npc_purse"][payer["id"]] = -price
            _purse.add_units(conn, price, cset)
            applied["purse_delta"] = price
            line = f"{(payer or {}).get('name') or req['who']} paid you {currency.format_amount(price, cset)}."

    if act in ("buy", "sell") and price > 0:
        try:
            trade.record_price(
                conn, item_name=name, unit_price=max(1, price // qty), quantity=qty,
                npc_id=_int((other or {}).get("id")), turn=_int(turn), source=f"clerk_{act}",
                currency_set=str(cset.get("id") or ""),
            )
        except (ValueError, sqlite3.Error):
            pass
    if line:
        _journal(conn, turn, line)
        applied["journal"] = line
    turn_ledger.note("clerk", APPLIED, request=req, applied=applied)
    return {"ok": True, "reason": OK, "facts": facts, "applied": applied, "request": req}


# ---------------------------------------------------------------------------
# Answering an open offer (stage 4): decline, haggle; an accept is a form
# ---------------------------------------------------------------------------


def _offer_label(conn: sqlite3.Connection, offer: dict[str, Any]) -> str:
    """The other side of an offer as the prose calls them: "Rosa Jansen [[J]]"; "the seller" for nobody."""
    npc = conn.execute("SELECT name, code FROM npcs WHERE id = ?", (_int(offer.get("seller_npc_id")),)).fetchone()
    if npc is None:
        return "the seller"
    code = str(npc["code"] or "").strip().upper()
    name = str(npc["name"] or "").strip()
    return f"{name} [[{code}]]".strip() if code else (name or "the seller")


def request_for_offer(conn: sqlite3.Connection, offer: dict[str, Any], *, evidence: str = "",
                      price: int | None = None) -> dict[str, Any] | None:
    """The form that settles an offer the player accepted: the offer's own kind, item and quantity, the other
    side by code, the price on the table (or the one given) and ``offer_id``. None when the offer names no
    person on record or is not a goods trade (a service or barter offer is a terms sheet, not a move)."""
    if str(offer.get("kind") or "") not in ("buy", "sell"):
        return None
    npc = conn.execute("SELECT code FROM npcs WHERE id = ?", (_int(offer.get("seller_npc_id")),)).fetchone()
    code = str((npc["code"] if npc else "") or "").strip().upper()
    if not code:
        return None
    on_table = _offer_price(offer) if price is None else _int(price)
    return make_request(
        act=str(offer["kind"]), item={"name": str(offer.get("item_name") or ""), "code": None,
                                     "qty": max(1, _int(offer.get("quantity"), 1))},
        other=code, amount=on_table, source="line", evidence=evidence, offer_id=_int(offer.get("id")),
    )


def answer_offer(
    conn: sqlite3.Connection,
    answer: dict[str, Any],
    *,
    turn: int,
    cset: dict[str, Any],
    line: str = "",
    player_stats: dict[str, Any] | None = None,
    player_skills: list[Any] | None = None,
    check_settings: dict[str, Any] | None = None,
    rng: Any = None,
) -> dict[str, Any]:
    """Move the offer's record by the player's typed answer (trade.answer_from_line's shape: offer_id, action,
    bid). A decline closes it; a haggle runs trade.run_haggle with the engine's check and the offer is
    accepted, countered, left or withdrawn by the roll; an accept changes nothing here (its form settles it).

    Returns {"action", "decision", "offer", "line", "request", "check"}: ``line`` is the plain fact for the
    narrator ("Rosa [[J]] takes 8 bottle caps for the board."), ``request`` the form for an accepted
    answer or haggle (None otherwise). A record change is noted ``clerk_offer_declined`` /
    ``clerk_offer_haggled``; nothing here touches purse, inventory or holdings.
    """
    out: dict[str, Any] = {"action": str(answer.get("action") or ""), "decision": "", "offer": None, "line": "",
                           "request": None, "check": None}
    offer = trade.get_offer(conn, _int(answer.get("offer_id")))
    if offer is None or offer.get("status") not in trade.OPEN_STATES:
        out["decision"] = "not_open"
        return out
    who = _offer_label(conn, offer)
    item = str(offer.get("item_name") or "")
    if out["action"] == "decline":
        closed = trade.decline_offer(conn, _int(offer["id"]), turn=turn)
        out["offer"] = closed or offer
        out["decision"] = "declined"
        out["line"] = f"{who}'s offer of the {item} is declined; nothing changes hands."
        turn_ledger.note("clerk", "clerk_offer_declined", offer_id=_int(offer["id"]), item=item)
        return out
    if out["action"] == "accept":
        out["offer"] = offer
        out["decision"] = "accepted"
        out["request"] = request_for_offer(conn, offer, evidence=line)
        return out
    if out["action"] != "haggle":
        out["decision"] = "unknown"
        return out
    bid = _int(answer.get("bid"))
    if bid <= 0:
        out["decision"] = "no_bid"
        return out
    try:
        result = trade.run_haggle(
            conn, _int(offer["id"]), bid=bid, turn=turn, cset=cset, player_stats=player_stats or {},
            player_skills=player_skills or [], check_settings=check_settings, rng=rng, player_line=line,
        )
    except ValueError as exc:
        # Rounds spent: the price stands.
        out["decision"] = "refused"
        out["offer"] = offer
        out["line"] = f"{who} will not bargain further; the {item} stays at {currency.format_amount(_offer_price(offer), cset)}."
        turn_ledger.note("clerk", "clerk_offer_haggled", offer_id=_int(offer["id"]), bid=bid, haggle="rounds_spent",
                         error=str(exc)[:120])
        return out
    if result is None:
        out["decision"] = "not_open"
        return out
    haggle = result.get("haggle") or {}
    stored = result.get("offer") or offer
    decision = str(haggle.get("decision") or "")
    price = _int(haggle.get("price"))
    out.update({"offer": stored, "check": result.get("check"), "haggle": haggle})
    if decision == "accept":
        out["decision"] = "accepted"
        out["line"] = f"{who} takes {currency.format_amount(price, cset)} for the {item}."
        out["request"] = request_for_offer(conn, stored, evidence=line, price=price)
    elif decision == "counter":
        out["decision"] = "countered"
        out["line"] = f"{who} will not go below {currency.format_amount(price, cset)} for the {item}."
    elif decision == "insulted":
        out["decision"] = "withdrawn"
        out["line"] = f"{who} is insulted by {currency.format_amount(bid, cset)} and withdraws the {item}."
    else:
        out["decision"] = "refused"
        out["line"] = f"{who} will not bargain; the {item} stays at {currency.format_amount(price, cset)}."
    turn_ledger.note("clerk", "clerk_offer_haggled", offer_id=_int(offer["id"]), bid=bid, haggle=out["decision"],
                     price=price, outcome=str(haggle.get("outcome") or ""))
    return out


# ---------------------------------------------------------------------------
# The player's own price (stage 5, clerk-stage1 F-F): filed as their offer, answered by the engine
# ---------------------------------------------------------------------------

OFFER_ANSWERED = "clerk_offer_answered"


def _asking_price(conn: sqlite3.Connection, name: str, qty: int, cset: dict[str, Any]) -> tuple[int, str]:
    """What the other side holds the thing to be worth, in base units for ``qty``: the price ledger's last
    price for it (the engine's own matcher picks the row), else the reference price of its key or
    category; (0, "none") when nothing is known."""
    known = trade.known_price(conn, name)
    if not known:
        rows = conn.execute("SELECT * FROM price_index ORDER BY last_turn DESC").fetchall()
        found = _pick_match(name, rows, "item_name")
        known = dict(found) if found is not None else None
    if known:
        unit = _int(known.get("last_price")) or _int(known.get("first_price"))
        if unit > 0:
            return unit * max(1, qty), "ledger"
    ref = trade.reference_price(name, cset)
    if ref:
        return _int(ref) * max(1, qty), "reference"
    return 0, "none"


STOCK_QUOTED = "they quoted a price for it"
# Words in a person's role or their place's name that say they trade in goods (sorting a seller, not an item list).
# A bare "keeper" is left out: a gate or lighthouse keeper sells nothing (test_clerk_stage1_ops T03).
_TRADE_WORDS_RE = re.compile(
    r"\b(?:shop|shopkeeper|store|storekeeper|merchant|trader|vendor|seller|peddler|pedlar|hawker|stall|stallholder|"
    r"market|bakery|baker|smithy|smith|blacksmith|forge|tailor|chandler|chandlery|grocer|apothecary|herbalist|"
    r"butcher|innkeeper|tavern|inn|alehouse|\w*monger|outfitter|provisioner|quartermaster|dealer|fletcher|"
    r"cobbler|cooper|tanner|weaver|potter|brewer|emporium|general\s+goods|trading\s+post|mill|miller)\b", re.I)


# The kind of work a thing to buy is made or sold by (census_play.TRADE_FAMILIES' names): sorts a name
# into a family, as the body-slot words sort one into a slot; no item is listed or priced here.
_ITEM_FAMILY_WORDS: dict[str, frozenset[str]] = {
    "cook": frozenset("""bread roll rolls loaf loaves bun buns pie pies cake cakes pastry pastries biscuit biscuits
        tart tarts scone scones muffin crust flatbread stew soup porridge""".split()),
    "barkeep": frozenset("ale beer mead wine cider stout porter tankard mug pint flagon".split()),
    "smith": frozenset("""nail nails horseshoe horseshoes hinge hinges chain chains tongs hammer anvil blade sword
        knife dagger axe hatchet spearhead arrowhead buckle rivet rivets pot kettle""".split()),
    "healer": frozenset("potion potions salve poultice tincture remedy elixir tonic draught balm".split()),
    "cloth": frozenset("cloth linen wool shirt tunic dress cloak hood scarf gown bolt thread".split()),
    "leather": frozenset("boots boot shoes shoe belt saddle satchel gloves pouch".split()),
    "wood": frozenset("barrel cask stool chair bucket wheel crate".split()),
}


def _trade_stocks(role: str, item: str) -> bool:
    """With the census on: a seller's own trade stocks the thing unless the thing's kind of work is known and is
    not theirs (census run 7, T4: the smith was taken to stock a bread roll "by their trade"). A general seller
    (shopkeeper, merchant, trader) stocks anything; an unknown kind of thing is left as before."""
    from app import census

    if not census.enabled():
        return True
    from app import census_play

    words = re.findall(r"[a-z]+", str(item or "").lower())
    wanted = {fam for fam, members in _ITEM_FAMILY_WORDS.items() if any(w in members for w in words)}
    if not wanted:
        return True
    own = census_play.trade_families(re.findall(r"[a-z]+", str(role or "").lower()))
    if not own or "seller" in own:
        return True
    return bool(own & wanted)


def stock_plausible(conn: sqlite3.Connection, npc_id: int, name: str, here: int) -> str | None:
    """Why this seller plausibly has the thing to sell when no holding says so, else None: they quoted a price for
    it (price_ledger with their id), or their role or the place they stand in names a trade."""
    try:
        for row in conn.execute("SELECT item_name FROM price_ledger WHERE npc_id = ? ORDER BY id DESC LIMIT 20",
                                (_int(npc_id),)).fetchall():
            if _name_matches(name, str(row[0] or "")) or _name_matches(str(row[0] or ""), name):
                return STOCK_QUOTED
    except sqlite3.Error:
        pass
    try:
        row = conn.execute("SELECT role FROM npcs WHERE id = ?", (_int(npc_id),)).fetchone()
        if row is not None and _TRADE_WORDS_RE.search(str(row[0] or "")):
            if not _trade_stocks(str(row[0] or ""), name):
                turn_ledger.note("clerk", "clerk_stock_not_their_trade", item=name, seller=_int(npc_id),
                                 role=str(row[0] or "")[:60])
                return None
            return "their trade"
        if here:
            place = conn.execute("SELECT name FROM locations WHERE id = ?", (_int(here),)).fetchone()
            if place is not None and _TRADE_WORDS_RE.search(str(place[0] or "")):
                return "their shop"
    except sqlite3.Error:
        pass
    return None


def propose_price(
    conn: sqlite3.Connection,
    request: dict[str, Any],
    *,
    turn: int,
    cset: dict[str, Any],
    line: str = "",
    player_stats: dict[str, Any] | None = None,
    player_skills: list[Any] | None = None,
    check_settings: dict[str, Any] | None = None,
    rng: Any = None,
    stock_denied: bool = False,
    spoken: int = 0,
) -> dict[str, Any] | None:
    """``spoken`` (base units, buy only) is the price the seller said aloud for the thing, found and confirmed by
    the wiring (world._clerk_spoken_price): it is the asking price, before the ledger and the reference, so a
    reference never overrides a price the seller spoke (staged-full6 2026-11-23, items T13 / T34, magic T7).

    A buy or sell at a sum the player states with no price on record ("I offer @A twenty caps for the
    knife", "I sell him the radio for fifteen caps"): the player's offer is filed (trade.open_offer, kind =
    the act, the other side's asking price from the ledger or the reference) and the engine answers for
    them with the haggle check (trade.resolve_haggle on the engine's roll), the mirror of answer_offer.

    None when this is not that case: not a buy or sell, no sum, an ``offer_id`` already, nobody here to
    trade with, a sale of a thing not held, or a price already on record (clerk.check decides those as
    before). A buy of a thing the other side does not hold on record is refused ``clerk_not_held``
    (decision "not_held", with the verdict) when their stock is on record (they hold other things) or the
    previous scene was asked and said no (``stock_denied``, stage 8b F-W); when their stock is on no record
    at all it is "stock_unknown" (stage 8b, F-AG): the engine asserts no lack it does not have, the verdict
    is ``clerk_stock_unknown`` with no must-show line, and the scene reader files the player's offer as a
    proposal for the other side to answer. A sale to someone with an empty purse is ``clerk_cannot_pay``.

    A sale's asking price is the buyer's price (stage 8b, F-AH): the reference or ledger price under
    trade.buying_price, so a stated sum at or under it is taken as it stands and one above it rolls the
    haggle; a sale never settles at the full retail price without a roll.

    Returns {"decision": accepted | countered | refused | withdrawn | not_held | stock_unknown | cannot_pay,
    "offer", "price", "asking", "basis", "line", "request", "check", "haggle", "verdict"}: an accept's
    ``request`` is the form that settles it (``offer_id`` set, the agreed price), ``line`` the plain fact
    for the narrator otherwise. The record moves here in every mode; purse and inventory never do.
    """
    req = make_request(**request) if not _is_form(request) else request
    act = req["act"]
    item = req.get("item") or {}
    stated = _int(req.get("amount"))
    qty = max(1, _int(item.get("qty"), 1))
    if act not in ("buy", "sell") or stated <= 0 or _int(req.get("offer_id")) or req["who"] != "player":
        return None
    here = _here(conn)
    other = _resolve_other(conn, req.get("other"), here)
    if other is None or other.get("kind") != "npc" or not other.get("present") or other.get("dead"):
        return None
    name = str(item.get("name") or "").strip()
    code: str | None = None
    if act == "sell":
        held = _held_row(conn, item)
        if held is None or _int(held["quantity"]) < qty:
            return None
        name, code = str(held["name"]), str(held["code"] or "") or None
    if not name:
        return None
    on_record = _price_on_record(conn, act, name, qty, other["id"], stated=stated)
    if on_record is not None and on_record.get("basis") != "ledger":
        # An offer on the table is answered by clerk.check at its price; the ledger's price is only the
        # asking the player's sum is weighed against (stage 8, F-AI), so a stated sum goes on from here.
        return None
    facts: dict[str, Any] = {"here": here, "act": act, "who": "player", "other": other, "amount_stated": stated}
    out: dict[str, Any] = {"decision": "", "offer": None, "price": 0, "asking": 0, "basis": "", "line": "",
                           "request": None, "check": None, "haggle": None, "verdict": None}
    if act == "buy":
        found = seller_stock(conn, other["id"], name, here)
        stock = found[2] if found else None
        plausible = stock_plausible(conn, other["id"], name, here) if stock is None and not stock_denied else None
        if plausible and plausible != STOCK_QUOTED and holdings_of(conn, "npc", other["id"]):
            # Their stock is on record and this is not in it: only their own quote says otherwise.
            plausible = None
        if plausible and plausible != STOCK_QUOTED and _held_row(conn, {"name": name}) is not None:
            # The player carries this thing: the line is more likely about their own (test_clerk_trade T40, the
            # board the player sells), so the seller's stock is not assumed.
            plausible = None
        if plausible:
            # A seller who priced this thing, or one whose trade or shop it is, has it to sell: the stock is filed
            # and the stated sum weighed against the asking price, instead of "the answer is hers" with nothing
            # settled while the prose showed the sale (staged-full3 2026-11-22, magic T10, skills T7, persist T3).
            stock = hold(conn, "npc", other["id"], name, qty, turn)
            turn_ledger.note("clerk", "clerk_stock_assumed", item=name, seller=other["id"], why=plausible)
        if stock is None or _int(stock["qty"]) < qty:
            facts["item"] = {"name": name, "code": "", "held": _int(stock["qty"]) if stock else 0}
            if stock is None and not stock_denied and not holdings_of(conn, "npc", other["id"]):
                # Their stock is on no record (stage 8b, F-AG): no lack to assert; the offer is a proposal.
                facts["why"] = "the seller's stock is on no record"
                out.update({"decision": "stock_unknown", "verdict": _verdict(False, STOCK_UNKNOWN, facts, req)})
                return out
            out.update({"decision": "not_held", "verdict": _verdict(False, NOT_HELD, facts, req)})
            return out
        name = str(stock["item_name"])
        facts["stock"] = _int(stock["qty"])
    purse = npc_purse(conn, other["id"]) if act == "sell" else 0
    if act == "sell" and purse < 1:
        facts["other_purse"] = purse
        facts["price"] = stated
        out.update({"decision": "cannot_pay", "verdict": _verdict(False, CANNOT_PAY, facts, req)})
        return out
    if act == "buy" and _int(spoken) > 0:
        asking, basis = _int(spoken), "spoken"
    else:
        asking, basis = _asking_price(conn, name, qty, cset)
    if asking <= 0:
        asking, basis = stated, "stated"
    elif act == "sell":
        # The buyer's price is under what the thing sells for (stage 8b, F-AH): the reference or the ledger
        # is a selling price; a sale at or under the buying price is taken, above it the haggle rolls.
        asking = trade.buying_price(asking)
    offer = trade.make_offer(
        kind=act, item_name=name, quantity=qty, unit_price=max(0, stated // qty), cset=cset,
        seller_npc_id=other["id"], location_id=here, turn=turn, price_basis="player",
        note=f"the player's price: {str(line or '')[:200]}",
    )
    offer["asking_price"] = asking
    offer = trade.open_offer(conn, offer)
    who = _offer_label(conn, offer)
    coins = lambda units: currency.format_amount(_int(units), cset)  # noqa: E731
    keeper_row = conn.execute("SELECT * FROM npcs WHERE id = ?", (other["id"],)).fetchone()
    keeper = dict(keeper_row) if keeper_row else None
    relationship = trade.get_relationship_summary(conn, other["id"]) if keeper else None
    # The engine's haggle reads a buyer's bid under a seller's asking price; a sale by the player is its
    # mirror (their price above what the buyer holds it worth), folded about the asking price.
    meets = stated >= asking if act == "buy" else stated <= asking
    frame = {**offer, "asking_price": asking, "total_price": asking, "counter_price": 0, "rounds": 0}
    bid = stated if act == "buy" else max(1, 2 * asking - stated)
    check = None
    if meets:
        haggle = {"decision": "accept", "price": stated, "outcome": "not_rolled", "round": 1}
    else:
        band = trade._band_from(relationship)
        if band != "Hostile" and trade.keeper_mood(keeper) != "hostile":
            inputs = trade.haggle_check_inputs(frame, keeper, player_line=line, cset=cset)
            check = trade.resolve_check(
                skill_code=inputs["skill_code"], opposition=inputs["opposition"], context_note=inputs["context_note"],
                weapon_or_tool=inputs["weapon_or_tool"], settings=check_settings, rng=rng,
                player_stats=player_stats or {}, player_skills=player_skills or [],
            )
        haggle = trade.resolve_haggle(
            frame, bid=bid, check=check, relationship=relationship, keeper_row=keeper, cset=cset,
            multiplier=trade._neutral_multiplier(str(offer.get("settlement_id") or ""), str(offer.get("category") or "")),
        )
    decision = str(haggle.get("decision") or "")
    price = _int(haggle.get("price"))
    softened = False
    if decision == "insulted" and basis == "reference" and stated * 10 < asking \
            and trade.REFERENCE_GOLD.get("items", {}).get(trade.item_key(name)) is None:
        # The only price is the category's guess (a "charm" is magic, 60 gold), and the bid is an order of magnitude
        # under it (a near bid is still countered at the guess, stage1 t003): the guess is no cause for a counter (staged-full8 2026-11-23, magic T7: a $500 bid for a fox charm was
        # countered at 600000). The engine asserts no price it does not have; the seller's answer in the scene is
        # filed as the counter (the stock_unknown path: no must-show line, "the answer is hers").
        trade.withdraw_offer(conn, _int(offer["id"]), turn=turn, reason="unanchored")
        facts["why"] = "no price on record for this thing; the category reference is a guess"
        turn_ledger.note("clerk", "clerk_counter_unanchored", item=name, stated=stated, reference=asking,
                         why="a category guess is no price on record; the seller's answer is the scene's")
        out.update({"decision": "stock_unknown", "verdict": _verdict(False, STOCK_UNKNOWN, facts, req)})
        return out
    if decision == "insulted" and basis not in ("ledger", "spoken"):
        # Nobody quoted a price the sum could insult: a low sum against the reference is countered at it.
        decision, price, softened = "counter", asking, True
    if act == "sell" and not meets:
        price = max(1, 2 * asking - price)
    capped = False
    if act == "sell" and decision in ("accept", "counter") and price > purse:
        # The buyer pays no more than the purse holds: the most they have is their last word.
        decision, price, capped = "counter", purse, True
    item_name = str(offer.get("item_name") or name)
    out.update({"asking": asking, "basis": basis, "check": check, "haggle": haggle, "price": price})
    if decision == "accept":
        stored = trade.accept_offer(conn, _int(offer["id"]), turn=turn, price=price)
        out["decision"] = "accepted"
        out["request"] = make_request(
            act=act, item={"name": item_name, "code": code, "qty": qty}, other=other["code"], amount=price,
            source="line", evidence=line, offer_id=_int(offer["id"]),
        )
        out["line"] = (f"{who} takes {coins(price)} for the {item_name}." if act == "buy"
                       else f"{who} pays {coins(price)} for the {item_name}.")
    elif decision == "counter":
        stored = trade.counter_offer(conn, _int(offer["id"]), price=price, turn=turn, bid=stated)
        out["decision"] = "countered"
        out["line"] = (f"{who} wants {coins(price)} for the {item_name}, not {coins(stated)}." if act == "buy"
                       else f"{who} will pay {coins(price)} for the {item_name}, not {coins(stated)}.")
    elif decision == "insulted":
        stored = trade.withdraw_offer(conn, _int(offer["id"]), turn=turn, reason="insulted")
        out["decision"] = "withdrawn"
        out["line"] = (f"{who} is insulted by {coins(stated)} and will not sell the {item_name}." if act == "buy"
                       else f"{who} is insulted by the asking price of {coins(stated)} and will not buy the {item_name}.")
    else:
        stored = trade._note_round(conn, _int(offer["id"]), bid=stated, turn=turn)
        out["decision"] = "refused"
        out["line"] = (f"{who} will not sell the {item_name} for {coins(stated)}." if act == "buy"
                       else f"{who} will not buy the {item_name} for {coins(stated)}.")
    out["offer"] = stored if stored is not None else trade.get_offer(conn, _int(offer["id"]))
    roll = {k: check.get(k) for k in ("outcome", "total", "dc", "degree", "margin") if isinstance(check, dict) and k in check}
    turn_ledger.note("clerk", OFFER_ANSWERED, offer_id=_int(offer["id"]), act=act, item=item_name, stated=stated,
                     asking=asking, basis=basis, answer=out["decision"], price=price,
                     outcome=str(haggle.get("outcome") or ""), roll=roll, capped_by_purse=capped,
                     lowball_softened=softened)
    return out
