"""The Clerk: every item and coin move asks the engine first (docs/Clerk.md, stage 1).

Status: built, not wired (stage 2 reads the player's line and runs it in shadow).

One form (``make_request``), one checker (``check``: pure read, a decision string), one writer
(``apply``: only after an ok verdict, through the engine's own inventory and purse writers). The
model never moves a thing; it asks, and this module says yes or no.

Stage 1 builds the counter and its records only; nothing calls it from a turn yet (stage 2 reads the
player's line and runs it in shadow beside today's readers). The two records the checks need live
here as well: an NPC's purse (``npcs.purse_units``, rolled from a role band the first time it is
asked for, seeded, stored) and ``holdings`` (what a person carries or a place has lying about).

Refusals, in the order they are decided:
  clerk_not_held    the mover does not hold the item (inventory for the player; holdings otherwise)
  clerk_not_here    the other side is not at the player's place, or is nobody
  clerk_cannot_pay  the payer's purse is below the price
  clerk_no_offer    a buy or sell with no price on record (open offer or price ledger), or a pay with no sum
  clerk_short       held quantity below the quantity asked
ok is ``clerk_ok``; a successful apply notes ``clerk_applied``. Every verdict is noted on the turn
ledger as area "clerk" with the form (safe when no ledger is open).

Amounts are base units of the world's currency set (app.currency), ints the engine read from
``$N`` or coin words; never a model's own number.

Run the tests:  .venv/bin/python -m unittest tests.test_clerk
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from app import currency, rng, turn_ledger
from app import purse as _purse
from app import trade

ACTS: tuple[str, ...] = ("give", "take", "sell", "buy", "pay", "use", "drop")
SOURCES: tuple[str, ...] = ("line", "scene")
OWNER_KINDS: tuple[str, ...] = ("npc", "place")

OK = "clerk_ok"
NOT_HELD = "clerk_not_held"
NOT_HERE = "clerk_not_here"
CANNOT_PAY = "clerk_cannot_pay"
NO_OFFER = "clerk_no_offer"
SHORT = "clerk_short"
APPLIED = "clerk_applied"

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
    }


# ---------------------------------------------------------------------------
# Records: holdings and the NPC purse
# ---------------------------------------------------------------------------


def ensure_schema(conn: sqlite3.Connection) -> None:
    """The holdings table and npcs.purse_units when missing. Idempotent; no commit here."""
    conn.execute(HOLDINGS_SQL)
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


def _name_matches(wanted: str, candidate: str) -> bool:
    """Does the name asked for mean this row's name? The engine's own matcher (world._sentence_mentions_item)."""
    from app.world import _bare_item_name, _sentence_mentions_item

    want = _bare_item_name(wanted)
    have = _bare_item_name(candidate)
    if not want or not have:
        return False
    if want == have:
        return True
    return _sentence_mentions_item(want, have, _item_tokens(have))


def _pick_match(wanted: str, rows: list[Any], name_key: str) -> Any:
    """One row for a name, or None when none or several match. Among several, the one whose head noun is the
    name's own head wins; an exact bare name wins over everything."""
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
    want_tokens = _item_tokens(want)
    head = want_tokens[-1] if want_tokens else ""
    by_head = [row for row in hits if head and (_item_tokens(str(row[name_key] or "")) or [""])[-1] == head]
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


def _price_on_record(conn: sqlite3.Connection, kind: str, name: str, qty: int, npc_id: int) -> dict[str, Any] | None:
    """The price the records hold for this trade: an open offer first, else the price ledger. None = no record."""
    offer = _offer_for(conn, kind, name, npc_id)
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


# ---------------------------------------------------------------------------
# check: pure read, one decision string
# ---------------------------------------------------------------------------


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

    # --- held: the mover holds the thing (give, sell, drop, use; take reads the other's holdings) ---
    held_row = None
    held_qty = 0
    if act in ("give", "sell", "drop", "use"):
        if item is None:
            facts["why"] = "no item named"
            return _verdict(False, NOT_HELD, facts, req)
        if mover_is_player:
            held_row = _held_row(conn, item)
            held_qty = _int(held_row["quantity"]) if held_row is not None else 0
            if held_row is not None:
                facts["item"] = {"name": str(held_row["name"]), "code": str(held_row["code"] or ""), "held": held_qty}
        else:
            who = _resolve_other(conn, req["who"], here)
            held = holding_row(conn, "npc", who["id"], item.get("name") or "") if who else None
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
        return _verdict(True, OK, facts, req)

    # --- present: the other side is here and is someone ---
    if act in ("give", "sell", "buy", "pay"):
        if other is None:
            facts["why"] = "nobody named" if not req.get("other") else f"no one holds the code {req.get('other')}"
            return _verdict(False, NOT_HERE, facts, req)
        if not other.get("present"):
            return _verdict(False, NOT_HERE, facts, req)
        if other.get("dead") and act != "give":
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
        record = _price_on_record(conn, act, name, qty, npc_id)
        if record is not None:
            facts["price"] = record["price"]
            facts["basis"] = record["basis"]
            facts["offer_id"] = record["offer_id"]
        if req.get("amount") is not None:
            facts["amount_stated"] = req["amount"]
        if other is not None and other["kind"] == "npc":
            stock = holding_row(conn, "npc", other["id"], name)
            if stock:
                facts["stock"] = _int(stock["qty"])

    # --- can_pay: the payer's purse covers the price ---
    if act in ("buy", "pay", "sell"):
        if act == "pay":
            price = req.get("amount")
            if price is None or price <= 0:
                facts["why"] = "no sum named"
                return _verdict(False, NO_OFFER, facts, req)
            facts["price"] = price
        else:
            price = record["price"] if record is not None else req.get("amount")
        payer_is_player = (act in ("buy", "pay") and mover_is_player) or (act == "sell" and not mover_is_player)
        if price is not None and price > 0:
            if payer_is_player:
                purse = _purse.purse_units(conn, cset)
                facts["purse"] = purse
            else:
                payer = other if other and other["kind"] == "npc" else None
                purse = npc_purse(conn, payer["id"], store=False) if payer else 0
                facts["other_purse"] = purse
            if purse < price:
                return _verdict(False, CANNOT_PAY, facts, req)

    # --- on_record: a buy or sell needs a price the records hold ---
    if act in ("buy", "sell") and record is None:
        facts["why"] = "no offer or ledger price for this item"
        return _verdict(False, NO_OFFER, facts, req)

    # --- quantity: enough of it ---
    if act in ("give", "sell", "drop", "use") and held_qty < qty:
        return _verdict(False, SHORT, facts, req)
    if act == "buy" and "stock" in facts and facts["stock"] < qty:
        return _verdict(False, SHORT, facts, req)
    return _verdict(True, OK, facts, req)


def _is_form(request: Any) -> bool:
    return isinstance(request, dict) and set(request) == {"who", "act", "item", "other", "amount", "source", "evidence"}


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
    if not offer_id:
        return None
    accepted = trade.accept_offer(conn, offer_id, turn=turn, price=price)
    if accepted is None:
        return None
    return trade.mark_settled(conn, offer_id, turn=turn)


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
    elif act == "take":
        hold(conn, other["kind"], other["id"], name, -qty, turn)
        applied["holdings"][f"{other['kind']}:{other['id']}"] = {name: -qty}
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
                hold(conn, "npc", other["id"], name, -qty, turn)
                applied["holdings"][f"npc:{other['id']}"] = {name: -qty}
        settled = _settle_offer(conn, _int(facts.get("offer_id")), price, turn)
        applied["offer"] = _int((settled or {}).get("id"))
        line = f"Bought {name} x{qty} from {other_label} for {currency.format_amount(price, cset)}."
    elif act == "pay":
        if req["who"] == "player":
            _purse.add_units(conn, -price, cset)
            applied["purse_delta"] = -price
            if other and other["kind"] == "npc":
                had = npc_purse(conn, other["id"])
                set_npc_purse(conn, other["id"], had + price)
                applied["npc_purse"][other["id"]] = price
            line = f"Paid {currency.format_amount(price, cset)} to {other_label}."
        else:
            payer = _resolve_other(conn, req["who"], _int(facts.get("here")))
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
