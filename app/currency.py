"""Currency sets by theme: smallest-unit storage, format, parse, convert.

Status: wired (m1, TODO n17).

A world's money is a currency set chosen from its theme: medieval or fantasy coin (100 copper = 1 silver,
100 silver = 1 gold, 100 gold = 1 platinum), sci-fi credits, modern cash, post-collapse scrip that leans
on goods, bottle caps. Every amount this module handles is an int of the set's smallest unit (the base
unit; ``$<number>`` in model text is always base units). The only storage here is the settings row
``currency_config`` (a world rule, not turn state, so it is not snapshotted), written by
``update_currency_config`` alone; start_playthrough writes the world's set there. The purse itself is
``player.purse_units``, kept by app/purse.py (``player.gold`` is its whole-gold mirror). No function here
touches any other table.

Wiring (done):
  app/world.py:_apply_player() -> purse.turn_units(patch, cset): money_delta (exact units) while it agrees with
      gold_delta, else from_legacy_gold(gold_delta); the old gold caps in units; purse_units and the gold mirror
      written together.
  app/prose_state.py:stated_coin_amounts() -> every reader regex matches _ANY_COIN (coin_pattern over every
      set's words) and _match_value reads the match in the current set through parse_amount (joined parts are
      one sum); the lists stay on the legacy gold scale the gates compare in ("five silver" is 0.05) and
      _purse.put_gold writes the exact units.
  app/world.py:_reconcile_prose_with_state() -> the refused-purchase sentence says format_amount of the purse
      and the price; the clamped price is found with parse_all_amounts and rewritten as format_amount.
  app/world.py:resolve_turn_bands() -> the gold dice stay legacy gold (step 3); a stale money_delta is dropped
      when they write gold_delta; _apply_player converts.
  app/quests.py:pay_quest_reward() -> purse.add_units(from_legacy_gold(reward gold)); reward_text shows the
      world's coins (step 6). reward_gold stays the job's whole legacy gold.
  app/world.py:start_playthrough() -> the set from the options (setup pick or theme) stored in
      currency_config; purse_units = cset["starting_purse"], gold = to_legacy_gold (step 7).
  app/world.py:get_state() -> state["purse"] = purse_view(units, cset) (+ coin_words); player.gold = the mirror.
  app/world.py:build_prompt_context() -> player.purse / player.purse_units in place of gold, and the one line
      money_line() (prompts._visible_world ships it as world_state.money).
  app/world.py:_render_money_commands() -> "$<number>" in the draft's narration and summary becomes
      render_money_commands' coins before any reader or the player sees it.
  app/world.py:_settle_trade() -> sale and purchase prices are parse_all_amounts units (price_units); the
      m0 interim copper_not_held is retired.

Turn on:
  [x] settings row currency_config is read by get_state through currency.active_set(conn) (no snapshot:
      it is a world rule, not turn state)
  [x] _clear_playthrough(): DELETE FROM settings WHERE key = 'currency_config' so a new world re-detects its
      set from its own playthrough_options instead of keeping the set the last world chose
  [x] MIGRATION_PLAN steps 1-11 (step 1 the only schema change: player.purse_units); step 12 is later
  [x] route GET/POST /api/currency-config (world.currency_config_view / update_world_currency)
  [x] UI: purse display reads state.purse; band_contract_block names gold only as the gold_band field (kept)
  [x] prompt: the coin words line; nothing else

A world with no theme match gets DEFAULT_SET (coin_medieval: copper, silver, gold, platinum).

Tests: tests/test_currency.py, tests/test_m1_currency_purse.py
"""
from __future__ import annotations

import contextvars
import copy
import json
import math
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.number_words import _COMPOUND_AMOUNT, _NUMBER_WORDS, _number

CONFIG_KEY = "currency_config"
DEFAULT_SET = "coin_medieval"

# A real count is a positive whole number of a denomination; a count of 1 picks
# the singular word, everything else the plural.
_COIN_ACCEPTANCE = ("always", "usually", "sometimes")

# The presets. Values are counts of the set's smallest unit. The denominations
# of a set are ascending and the first always has value 1. ``compound`` says
# whether the long and short styles list several denominations ("12 gold, 34
# silver") or one number in the display denomination with a thousands
# separator ("1,234 credits"); the largest style names the biggest unit either
# way. ``per_legacy_gold`` is how many units one old ``player.gold`` is worth,
# and ``starting_purse`` is what today's literal 12 gold becomes.
CURRENCY_SETS: dict[str, dict[str, Any]] = {
    "coin_medieval": {
        "id": "coin_medieval",
        "label": "coins",
        "smallest": "copper",
        "denominations": [
            {"id": "copper", "value": 1, "singular": "copper", "plural": "copper", "short": "c",
             "words": ["copper", "coppers", "cp", "penny", "pennies"]},
            {"id": "silver", "value": 100, "singular": "silver", "plural": "silver", "short": "s",
             "words": ["silver", "silvers", "sp"]},
            {"id": "gold", "value": 10000, "singular": "gold", "plural": "gold", "short": "g",
             "words": ["gold", "golds", "gp", "gold coin", "gold coins", "gold piece", "gold pieces",
                       "crown", "crowns"]},
            {"id": "platinum", "value": 1000000, "singular": "platinum", "plural": "platinum", "short": "p",
             "words": ["platinum", "pp"]},
        ],
        "generic_words": ["coin", "coins", "money", "purse"],
        "display": "gold",
        "per_legacy_gold": 10000,
        "decimal": False,
        "symbol": "",
        "accepts_goods": False,
        "coin_acceptance": "always",
        "starting_purse": 120000,
        "compound": True,
    },
    "credits": {
        "id": "credits",
        "label": "credits",
        "smallest": "credit",
        "denominations": [
            {"id": "credit", "value": 1, "singular": "credit", "plural": "credits", "short": "cr",
             "words": ["credit", "credits", "cr"]},
            {"id": "kilocredit", "value": 1000, "singular": "kilocredit", "plural": "kilocredits", "short": "k",
             "words": ["kilocredit", "kilocredits", "kc"]},
        ],
        "generic_words": ["credit", "credits", "cr", "creds"],
        "display": "credit",
        "per_legacy_gold": 10,
        "decimal": False,
        "symbol": "",
        "accepts_goods": False,
        "coin_acceptance": "always",
        "starting_purse": 120,
        "compound": False,
    },
    "cash": {
        "id": "cash",
        "label": "cash",
        "smallest": "cent",
        "denominations": [
            {"id": "cent", "value": 1, "singular": "cent", "plural": "cents", "short": "c",
             "words": ["cent", "cents"]},
            {"id": "dollar", "value": 100, "singular": "dollar", "plural": "dollars", "short": "$",
             "words": ["dollar", "dollars", "buck", "bucks", "note", "notes"]},
        ],
        "generic_words": ["cash", "money"],
        "display": "dollar",
        "per_legacy_gold": 1000,
        "decimal": True,
        "symbol": "$",
        "accepts_goods": False,
        "coin_acceptance": "always",
        "starting_purse": 12000,
        "compound": True,
    },
    "scrip": {
        "id": "scrip",
        "label": "scrip",
        "smallest": "scrip",
        "denominations": [
            {"id": "scrip", "value": 1, "singular": "scrip", "plural": "scrip", "short": "scrip",
             "words": ["scrip"]},
            {"id": "bundle", "value": 50, "singular": "bundle", "plural": "bundles", "short": "b",
             "words": ["bundle", "bundles", "ration chit", "chits"]},
        ],
        "generic_words": ["scrip", "chits", "trade goods"],
        "display": "scrip",
        "per_legacy_gold": 5,
        "decimal": False,
        "symbol": "",
        "accepts_goods": True,
        "coin_acceptance": "sometimes",
        "starting_purse": 60,
        "compound": True,
    },
}

# Sets no longer offered, kept so an old save that stored one still loads. Bottle caps are a custom coin
# now (Stell, 2026-10-30: "we should remove bottlecaps from the in built coins").
RETIRED_SETS: dict[str, dict[str, Any]] = {
    "caps": {
        "id": "caps",
        "label": "caps",
        "smallest": "cap",
        "denominations": [
            {"id": "cap", "value": 1, "singular": "cap", "plural": "caps", "short": "caps",
             "words": ["cap", "caps", "bottle cap", "bottle caps", "bottlecap", "bottlecaps"]},
        ],
        "generic_words": ["caps", "bottle caps"],
        "display": "cap",
        "per_legacy_gold": 10,
        "decimal": False,
        "symbol": "",
        "accepts_goods": True,
        "coin_acceptance": "usually",
        "starting_purse": 120,
        "compound": False,
    },
}

# A coin the player names (Stell, 2026-10-30: "a user inputs a custom coin, this should go to the llm to
# determine the 'coinrate'"). The engine keeps pricing in its own scale; the rate only translates: one
# legacy gold is ``rate`` of the custom coin, as per_legacy_gold is for the built-in sets. The rate is
# asked once after setup (app/coin_rate.py); until then, or when the answer is junk, it is the default.
CUSTOM_SET = "custom"
DEFAULT_CUSTOM_RATE = 10
# A loaf is half a legacy gold, so the smallest rate makes it one coin; the largest keeps sums readable.
CUSTOM_RATE_MIN = 2
CUSTOM_RATE_MAX = 1_000_000
STARTING_LEGACY_GOLD = 12
# The engine's loaf of bread in legacy gold (the "bread" price in the trade module's REFERENCE_GOLD): the one
# price the coin rate is asked by and the narrator scales by.
BREAD_LEGACY_GOLD = 0.5


def _clean_coin(text: Any) -> str:
    return " ".join(str(text or "").strip().lower().split())[:30]


def coin_plural(singular: str, plural: str = "") -> str:
    """The plural the player gave, else the singular with an s (a word already ending in s stays)."""
    singular, plural = _clean_coin(singular), _clean_coin(plural)
    if plural:
        return plural
    return singular if singular.endswith("s") else singular + "s"


def clamp_rate(rate: Any) -> int | None:
    """A rate inside the bounds, or None for no usable number (the caller then keeps the default rate).

    No rate at all is the common case and raises nothing (staged full7 settings setup 2: eight
    TypeErrors swallowed here per opening). Words that are no number, a rate ask answered in prose,
    read as no rate without raising; this module is a leaf, so the ledger note is the caller's
    (coin_rate.settle notes the reply and "default": true)."""
    if rate is None or isinstance(rate, bool):
        return None
    if isinstance(rate, (int, float)):
        value = float(rate)
    else:
        text = str(rate).strip()
        if not text:
            return None
        if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", text):
            return None
        value = float(text)
    if not math.isfinite(value) or value <= 0:
        return None
    # A tiny positive rate is the smallest, not none: the answer was a number.
    return max(CUSTOM_RATE_MIN, min(CUSTOM_RATE_MAX, int(round(value))))


def custom_set(singular: str, plural: str = "", rate: Any = None) -> dict[str, Any]:
    """A one-coin set for a coin the player named. ``rate`` is how many of it one legacy gold is."""
    singular = _clean_coin(singular) or "coin"
    plural = coin_plural(singular, plural)
    per = clamp_rate(rate) or DEFAULT_CUSTOM_RATE
    # "bottle caps" is also "caps" in prose: a coin of several words reads by its last word too.
    words = sorted({singular, plural, singular.split()[-1], plural.split()[-1]})
    return {
        "id": CUSTOM_SET,
        "label": plural,
        "smallest": singular,
        "denominations": [
            {"id": singular, "value": 1, "singular": singular, "plural": plural, "short": plural,
             "words": words},
        ],
        "generic_words": [plural],
        "display": singular,
        "per_legacy_gold": per,
        "rate_set": clamp_rate(rate) is not None,
        "decimal": False,
        "symbol": "",
        "accepts_goods": False,
        "coin_acceptance": "always",
        "starting_purse": STARTING_LEGACY_GOLD * per,
        "compound": False,
    }


# Worlds that pay in bottle caps (a custom coin named for them); checked before the other post-collapse words.
CAPS_WORDS = ("fallout", "bottle cap", "bottlecap", "bottle-cap")

# Theme detection, first match wins. The words below mark a post-collapse
# world whatever its tech level says.
SCRIP_WORDS = (
    "post-collapse", "post collapse", "wasteland", "apocalypse", "after the fall",
    "scavenger", "ruined world", "fallout",
)
# Which set each era from app.world.resolve_world_era falls to when no earlier rule fired.
ERA_SETS = {
    "future": "credits",
    "modern": "cash",
    "industrial": "cash",
    "preindustrial": "coin_medieval",
    "": "coin_medieval",
}

# The settings row shape. ``set`` is "auto", a CURRENCY_SETS id or "custom"; ``symbol``
# overrides a decimal set's prefix; ``starting_purse`` is an override in units. ``coin`` and
# ``coin_plural`` name a custom coin and ``rate`` is its rate (None until asked).
_CONFIG_DEFAULTS: dict[str, Any] = {"set": "auto", "symbol": "", "starting_purse": None,
                                    "coin": "", "coin_plural": "", "rate": None}


def _known_set(set_id: str) -> bool:
    return set_id in CURRENCY_SETS or set_id in RETIRED_SETS or set_id == CUSTOM_SET


# ---------------------------------------------------------------------------
# Sets and config
# ---------------------------------------------------------------------------


def ensure_schema(conn) -> None:
    """No tables: the one settings row needs no CREATE. Exists so a wiring pass can call every module's
    ensure_schema in one loop."""
    return None


def theme_set(set_id: str) -> dict[str, Any]:
    """A deep copy of the preset, so a caller may patch it without touching the table. "custom" is the
    world's own coin when the turn plays in one (a row that stored "custom" reads in it), else a plain
    custom coin."""
    key = str(set_id or "").strip().lower()
    if key == CUSTOM_SET:
        cset = _CURRENT_SET.get()
        if isinstance(cset, dict) and cset.get("id") == CUSTOM_SET:
            return copy.deepcopy(cset)
        return custom_set("coin")
    if key in RETIRED_SETS:
        return copy.deepcopy(RETIRED_SETS[key])
    if key not in CURRENCY_SETS:
        raise ValueError(f"unknown currency set: {set_id!r}")
    return copy.deepcopy(CURRENCY_SETS[key])


def _option_text(options: dict[str, Any] | None, key: str) -> str:
    if not isinstance(options, dict):
        return ""
    value = options.get(key)
    if value is None:
        return ""
    return str(value).strip().lower()


def detect_theme_set(options: dict[str, Any] | None) -> str:
    """The set id a playthrough_options dict asks for (the table in the design). None or {} gives the default."""
    if not isinstance(options, dict) or not options:
        return DEFAULT_SET
    world_style = _option_text(options, "world_style")
    custom_style = _option_text(options, "custom_style")
    economy = _option_text(options, "economy")
    tech_level = _option_text(options, "tech_level")
    chosen = _option_text(options, "currency_set")
    if chosen in CURRENCY_SETS:
        # The setup page's own pick rides in the options (E: chosen with the world).
        return chosen
    if chosen == CUSTOM_SET and _option_text(options, "currency_coin"):
        return CUSTOM_SET
    blob = " ".join((world_style, custom_style, economy, tech_level))
    if chosen in RETIRED_SETS or any(word in blob for word in CAPS_WORDS):
        return CUSTOM_SET
    if any(word in blob for word in SCRIP_WORDS):
        return "scrip"
    # Imported here, not at module level, so a later wiring from app.world does not loop.
    from app.world import resolve_world_era

    era = resolve_world_era(tech_level, world_style, custom_style)
    if "barter" in economy:
        return "scrip" if era in ("modern", "future") else "coin_medieval"
    return ERA_SETS.get(era, DEFAULT_SET)


def set_for_options(options: dict[str, Any] | None) -> dict[str, Any]:
    """The CurrencySet for a playthrough_options dict. A barter economy on a coin world keeps the coin set
    with ``accepts_goods`` forced on. A custom coin is the one the setup named, else bottle caps (the
    world's words asked for them)."""
    set_id = detect_theme_set(options)
    if set_id == CUSTOM_SET:
        coin = _option_text(options, "currency_coin") or "bottle cap"
        cset = custom_set(coin, _option_text(options, "currency_coin_plural"))
    else:
        cset = theme_set(set_id)
    if "barter" in _option_text(options, "economy"):
        cset["accepts_goods"] = True
    return cset


def _normalize_config(raw: dict[str, Any]) -> dict[str, Any]:
    clean = dict(_CONFIG_DEFAULTS)
    set_id = str(raw.get("set") or "auto").strip().lower()
    clean["set"] = set_id if set_id == "auto" or _known_set(set_id) else "auto"
    clean["symbol"] = str(raw.get("symbol") or "")[:8]
    clean["coin"] = _clean_coin(raw.get("coin"))
    clean["coin_plural"] = _clean_coin(raw.get("coin_plural"))
    clean["rate"] = clamp_rate(raw.get("rate")) if raw.get("rate") not in (None, "") else None
    purse = raw.get("starting_purse")
    if purse is None or purse == "":
        clean["starting_purse"] = None
    else:
        try:
            clean["starting_purse"] = max(0, int(purse))
        except (TypeError, ValueError):
            clean["starting_purse"] = None
    return clean


def get_currency_config(conn) -> dict[str, Any]:
    """The stored row over the defaults; unknown keys dropped; bad JSON or a missing row gives the defaults."""
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (CONFIG_KEY,)).fetchone()
    except Exception:
        return dict(_CONFIG_DEFAULTS)
    if not row or not row["value"]:
        return dict(_CONFIG_DEFAULTS)
    try:
        stored = json.loads(row["value"])
    except (json.JSONDecodeError, TypeError):
        return dict(_CONFIG_DEFAULTS)
    if not isinstance(stored, dict):
        return dict(_CONFIG_DEFAULTS)
    merged = {**_CONFIG_DEFAULTS, **{k: v for k, v in stored.items() if k in _CONFIG_DEFAULTS}}
    return _normalize_config(merged)


def update_currency_config(conn, payload: dict[str, Any]) -> dict[str, Any]:
    """Partial update of the config row: only keys present in ``payload`` change. ``set`` must be "auto" or a
    known id and ``starting_purse`` may not be negative, else ValueError. Writes the row, returns the clean
    config. The caller's connection commits."""
    current = get_currency_config(conn)
    payload = dict(payload or {})
    if "set" in payload:
        set_id = str(payload.get("set") or "auto").strip().lower()
        if set_id != "auto" and not _known_set(set_id):
            raise ValueError(f"unknown currency set: {payload.get('set')!r}")
        current["set"] = set_id
    if "symbol" in payload:
        current["symbol"] = str(payload.get("symbol") or "")[:8]
    for key in ("coin", "coin_plural"):
        if key in payload:
            current[key] = _clean_coin(payload.get(key))
    if "rate" in payload:
        rate = payload.get("rate")
        if rate in (None, ""):
            current["rate"] = None
        elif clamp_rate(rate) is None:
            raise ValueError(f"rate must be a positive number: {rate!r}")
        else:
            current["rate"] = clamp_rate(rate)
    if "starting_purse" in payload:
        purse = payload.get("starting_purse")
        if purse is None or purse == "":
            current["starting_purse"] = None
        else:
            try:
                purse_int = int(purse)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"starting_purse must be a whole number of units: {purse!r}") from exc
            if purse_int < 0:
                raise ValueError("starting_purse may not be negative")
            current["starting_purse"] = purse_int
    clean = _normalize_config(current)
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (CONFIG_KEY, json.dumps(clean, ensure_ascii=True)),
    )
    return clean


def _playthrough_options(conn) -> dict[str, Any]:
    """One SELECT of the playthrough_options row, decoded; {} on any trouble (the local_intel._play_flag_on way)."""
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = 'playthrough_options'").fetchone()
        opts = json.loads(row["value"]) if row and row["value"] else {}
    except Exception:
        return {}
    return opts if isinstance(opts, dict) else {}


def active_set(conn) -> dict[str, Any]:
    """The world's CurrencySet: the config row's ``set`` when chosen, else detection from playthrough_options,
    with the row's symbol and starting_purse overrides applied."""
    cfg = get_currency_config(conn)
    options = _playthrough_options(conn)
    if cfg["set"] == CUSTOM_SET:
        cset = custom_set(cfg["coin"] or _option_text(options, "currency_coin") or "bottle cap",
                          cfg["coin_plural"] or _option_text(options, "currency_coin_plural"), cfg["rate"])
        if "barter" in _option_text(options, "economy"):
            cset["accepts_goods"] = True
    elif cfg["set"] != "auto":
        cset = theme_set(cfg["set"])
        if "barter" in _option_text(options, "economy"):
            cset["accepts_goods"] = True
    else:
        cset = set_for_options(options)
    if cfg["symbol"]:
        cset["symbol"] = cfg["symbol"]
    if cfg["starting_purse"] is not None:
        cset["starting_purse"] = int(cfg["starting_purse"])
    return cset


# The set a turn is played in, for the pure text readers (app/prose_state.py)
# that have no connection: app/world.py sets it around play_turn / apply_turn.
# Unset, it is the default set, which is what the readers read before m1.
_CURRENT_SET: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar("morkyn_currency_set", default=None)


def use_set(cset: dict[str, Any] | None) -> contextvars.Token:
    """Make ``cset`` the current set; pass the token to reset_set when the turn ends."""
    return _CURRENT_SET.set(cset)


def reset_set(token: contextvars.Token) -> None:
    try:
        _CURRENT_SET.reset(token)
    except (ValueError, RuntimeError):
        _CURRENT_SET.set(None)


def current_set() -> dict[str, Any]:
    cset = _CURRENT_SET.get()
    return cset if isinstance(cset, dict) and cset.get("denominations") else CURRENCY_SETS[DEFAULT_SET]


# ---------------------------------------------------------------------------
# Denominations and conversion
# ---------------------------------------------------------------------------


def denomination(cset: dict[str, Any], ref: str) -> dict[str, Any] | None:
    """A denomination by id, word, singular, plural or short form; case does not matter."""
    key = " ".join(str(ref or "").strip().lower().split())
    if not key:
        return None
    for denom in cset.get("denominations") or []:
        names = {str(denom.get("id") or "").lower(), str(denom.get("singular") or "").lower(),
                 str(denom.get("plural") or "").lower(), str(denom.get("short") or "").lower()}
        names.update(str(w).lower() for w in denom.get("words") or [])
        names.discard("")
        if key in names:
            return denom
    return None


def _denom_by_id(cset: dict[str, Any], denom_id: str) -> dict[str, Any]:
    for denom in cset.get("denominations") or []:
        if denom.get("id") == denom_id:
            return denom
    return (cset.get("denominations") or [{"id": "", "value": 1, "singular": "", "plural": "", "short": ""}])[0]


def _smallest(cset: dict[str, Any]) -> dict[str, Any]:
    return (cset.get("denominations") or [{"id": "", "value": 1, "singular": "unit", "plural": "units", "short": ""}])[0]


def _display(cset: dict[str, Any]) -> dict[str, Any]:
    return _denom_by_id(cset, str(cset.get("display") or _smallest(cset).get("id")))


def to_units(cset: dict[str, Any], count: int | float, denom: str) -> int:
    """``3 "silver"`` is 300. Fractions floor after the multiply. A negative count or an unknown
    denomination raises ValueError."""
    found = denomination(cset, denom)
    if found is None:
        raise ValueError(f"unknown denomination: {denom!r}")
    if isinstance(count, bool) or not isinstance(count, (int, float)):
        raise ValueError(f"count must be a number: {count!r}")
    if count < 0:
        raise ValueError("count may not be negative")
    exact = Decimal(str(count)) * Decimal(int(found["value"]))
    return int(exact.to_integral_value(rounding="ROUND_FLOOR"))


def breakdown(cset: dict[str, Any], units: int) -> list[dict[str, Any]]:
    """Greedy, largest denomination first, zero counts omitted. A negative amount is the breakdown of its
    absolute value with every count negated."""
    units = int(units)
    sign = -1 if units < 0 else 1
    remaining = abs(units)
    parts: list[dict[str, Any]] = []
    for denom in sorted(cset.get("denominations") or [], key=lambda d: int(d["value"]), reverse=True):
        value = int(denom["value"])
        if value <= 0:
            continue
        count, remaining = divmod(remaining, value)
        if count:
            parts.append({"id": str(denom["id"]), "count": sign * count})
    return parts


def _round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def from_legacy_gold(gold: int | float, cset: dict[str, Any]) -> int:
    """One old ``player.gold`` into units: round(gold * per_legacy_gold). 12 -> 120000 copper; 0.05 -> 500.
    A value that is not a finite number raises ValueError."""
    if isinstance(gold, bool) or not isinstance(gold, (int, float)):
        raise ValueError(f"gold must be a number: {gold!r}")
    if isinstance(gold, float) and not math.isfinite(gold):
        raise ValueError(f"gold must be a finite number: {gold!r}")
    per = Decimal(int(cset.get("per_legacy_gold") or 1))
    return _round_half_up(Decimal(str(gold)) * per)


def to_legacy_gold(units: int, cset: dict[str, Any]) -> int:
    """Units into the old gold number, whole gold only, fractions dropped toward zero."""
    per = max(1, int(cset.get("per_legacy_gold") or 1))
    units = int(units)
    whole = abs(units) // per
    return -whole if units < 0 else whole


def legacy_text(gold: Any, cset: dict[str, Any] | None = None) -> str:
    """Whole legacy gold (a job's pay) in the world's coins: 15 is "150 caps" at ten a gold."""
    cset = cset or current_set()
    try:
        units = from_legacy_gold(int(gold or 0), cset)
    except (TypeError, ValueError):
        units = 0
    return format_amount(units, cset, "long")


def whole_legacy(value: Any) -> int:
    """A sum on the legacy gold scale as the whole gold a job or a deal holds: half up, and never 0 for a
    sum that is there (two caps at ten a gold is one gold, not nothing). Not a number is 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return 0
    if not value or value < 0:
        return 0
    return max(1, _round_half_up(Decimal(str(value))))


def convert(units: int, from_set: dict[str, Any], to_set: dict[str, Any]) -> int:
    """Between sets through legacy gold as the exchange base: round(units / from.per_legacy_gold * to.per_legacy_gold)."""
    from_per = Decimal(max(1, int(from_set.get("per_legacy_gold") or 1)))
    to_per = Decimal(max(1, int(to_set.get("per_legacy_gold") or 1)))
    return _round_half_up(Decimal(int(units)) * to_per / from_per)


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------


def _name(denom: dict[str, Any], count: int) -> str:
    return str(denom.get("singular") if abs(count) == 1 else denom.get("plural")) or str(denom.get("id") or "")


def _trim_decimal(text: str) -> str:
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _decimal_text(units: int, cset: dict[str, Any], *, places: int = 2) -> str:
    """"$12.34" for a decimal set; the symbol is the set's prefix."""
    display = _display(cset)
    value = max(1, int(display["value"]))
    whole, frac = divmod(abs(int(units)), value)
    digits = len(str(value)) - 1
    frac_text = str(frac).rjust(digits, "0")[:places].ljust(places, "0") if places else ""
    body = f"{whole:,}" + (f".{frac_text}" if places else "")
    return str(cset.get("symbol") or "") + body


def format_amount(units: int, cset: dict[str, Any], style: str = "long") -> str:
    """Money as text. Styles: "long" ("12 gold, 34 silver, 56 copper", "1,234 credits", "$12.34",
    "24 bundles, 34 scrip"; zero is "no copper" / "$0.00"), "short" ("12g 34s 56c", "1,234 cr", "$12.34",
    "24b 34 scrip"), "largest" (only the biggest non-zero denomination, rounded down: "12 gold",
    "1 kilocredit", "$12", "24 bundles") and "display" (the display denomination as a decimal with trailing
    zeros trimmed: "12.35 gold", "1,234 credits", "$12.34", "1,234 scrip"). Negative amounts get a leading "-",
    dropped when the rounded text is zero. An unknown style raises ValueError (a programmer error, the one
    ValueError here that is not a bad set id, a bad denomination or a negative count)."""
    units = int(units)
    style = str(style or "long").strip().lower()
    if style not in ("long", "short", "largest", "display"):
        raise ValueError(f"unknown style: {style!r}")
    sign = "-" if units < 0 else ""
    magnitude = abs(units)
    smallest = _smallest(cset)
    display = _display(cset)
    decimal_set = bool(cset.get("decimal"))

    if decimal_set:
        if style == "largest":
            if magnitude < max(1, int(display["value"])):
                sign = ""
            return sign + _decimal_text(magnitude, cset, places=0)
        return sign + _decimal_text(magnitude, cset)

    if magnitude == 0:
        if style == "display" and int(display["value"]) != 1:
            return f"0 {_name(display, 0)}"
        return f"no {_name(smallest, 0)}"

    if style == "display":
        value = int(display["value"])
        if value == 1:
            return f"{sign}{magnitude:,} {_name(display, magnitude)}"
        quantized = (Decimal(magnitude) / Decimal(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if quantized == 0:
            sign = ""
        text = _trim_decimal(f"{quantized:,.2f}")
        count_for_name = magnitude // value if magnitude % value == 0 else 2
        return f"{sign}{text} {_name(display, count_for_name)}"

    parts = breakdown(cset, magnitude)
    if style == "largest":
        denom = _denom_by_id(cset, parts[0]["id"])
        return f"{sign}{parts[0]['count']:,} {_name(denom, parts[0]['count'])}"

    if not cset.get("compound", True):
        count = magnitude // max(1, int(display["value"]))
        denom = display
        if style == "short":
            return f"{sign}{count:,} {denom.get('short') or _name(denom, count)}"
        return f"{sign}{count:,} {_name(denom, count)}"

    if style == "short":
        tokens = []
        for part in parts:
            denom = _denom_by_id(cset, part["id"])
            short = str(denom.get("short") or _name(denom, part["count"]))
            glue = "" if len(short) == 1 else " "
            tokens.append(f"{part['count']:,}{glue}{short}")
        return sign + " ".join(tokens)

    words = []
    for part in parts:
        denom = _denom_by_id(cset, part["id"])
        words.append(f"{part['count']:,} {_name(denom, part['count'])}")
    return sign + ", ".join(words)


def format_delta(units: int, cset: dict[str, Any]) -> str:
    """"+2 silver" / "-7 gold, 50 silver": the long style with a sign; zero is "no change"."""
    units = int(units)
    if units == 0:
        return "no change"
    sign = "+" if units > 0 else "-"
    return sign + format_amount(abs(units), cset, "long")


# ---------------------------------------------------------------------------
# Words and parsing
# ---------------------------------------------------------------------------


def coin_words(cset: dict[str, Any]) -> list[str]:
    """Every denomination word (the word list, singular and plural) plus the generic words, longest first,
    unique, lower case. Short forms are left out: a single letter is not a word in prose."""
    seen: set[str] = set()
    out: list[str] = []
    for denom in cset.get("denominations") or []:
        for word in list(denom.get("words") or []) + [denom.get("singular"), denom.get("plural")]:
            key = " ".join(str(word or "").strip().lower().split())
            if key and key not in seen:
                seen.add(key)
                out.append(key)
    for word in cset.get("generic_words") or []:
        key = " ".join(str(word or "").strip().lower().split())
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    out.sort(key=lambda w: (-len(w), w))
    return out


def coin_pattern(cset: dict[str, Any]) -> str:
    """A regex alternation of coin_words, escaped, spaces as ``\\s+``, longest first, for a later _COIN replacement."""
    parts = [re.escape(word).replace(r"\ ", r"\s+") for word in coin_words(cset)]
    if not parts:
        return r"(?!x)x"
    return r"(?:" + "|".join(parts) + r")\b"


_NUMBER_WORD_ALTERNATION = "|".join(
    sorted((w.replace(" ", r"\s+") for w in _NUMBER_WORDS), key=len, reverse=True)
)
# "forty-six gold" is 46 (m1: the compound tens-and-units the prose readers read since 8B run 146).
_AMOUNT_RE = r"(?:\d{1,3}(?:,\d{3})+|\d{1,7}(?:\.\d{1,2})?|" + _COMPOUND_AMOUNT + "|" + _NUMBER_WORD_ALTERNATION + r")"
# A money phrase may not start inside a word, right after a currency symbol, after a hyphen ("twenty-five
# gold" is read whole from "twenty", never as 5 gold from "five") or inside a comma-grouped number
# ("1,234,567 credits" is never read from its second group).
_START_RE = r"(?<![\w$-])(?<!\d,)"
_JOIN_RE = r"(?:\s*,\s*and\s+|\s*,\s*|\s+and\s+)"
# A word that may sit between the number and the coin word without changing the sum.
_FILLER_RE = r"(?:(?:more|extra|further|additional|whole|full)\s+)?"


def _amount_value(text: str) -> Decimal | None:
    key = " ".join(text.strip().lower().split())
    if key in _NUMBER_WORDS:
        return Decimal(_NUMBER_WORDS[key])
    if key in {"a", "an"}:
        return Decimal(1)  # only the article form reaches here: "a copper"
    compound = _number(key) if not any(ch.isdigit() for ch in key) else None
    if compound is not None:
        return Decimal(compound)
    key = key.replace(",", "")
    try:
        return Decimal(key)
    except Exception:
        return None


def _compiled(cset: dict[str, Any]) -> tuple[re.Pattern[str], re.Pattern[str], re.Pattern[str] | None,
                                             re.Pattern[str] | None]:
    words = coin_pattern(cset)
    # "seven more caps", "ten extra caps" are the plain sum (clerk-stage2 F-R: T11's payment built nothing);
    # "another five caps" already reads from "five".
    first = re.compile(_START_RE + r"(?P<n>" + _AMOUNT_RE + r")\s+" + _FILLER_RE + r"(?P<w>" + words + r")", re.I)
    more = re.compile(_JOIN_RE + r"(?P<n>" + _AMOUNT_RE + r")\s+" + _FILLER_RE + r"(?P<w>" + words + r")", re.I)
    symbol = None
    if cset.get("decimal") and cset.get("symbol"):
        symbol = re.compile(
            r"(?<!\w)" + re.escape(str(cset["symbol"])) + r"\s?(?P<d>\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d{1,7}(?:\.\d{1,2})?)(?!\d)",
            re.I,
        )
    # "a copper each way", "a silver for the bread": one coin, named by its article (staged full3,
    # magic T4: the baker's "a copper each way" read as no sum and the job was sized by the die). Only a
    # denomination (never "a coin"), and only where the word ends the phrase: "a gold ring", "a silver
    # and pearl brooch" are things, not money.
    denom_words = [w for w in coin_words(cset) if denomination(cset, w) is not None]
    article = None
    if denom_words:
        alternation = "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in denom_words)
        article = re.compile(
            _START_RE + r"(?P<n>an?)\s+(?P<w>(?:" + alternation + r"))\b"
            r"(?=\s*(?:[.,;:!?)\"”’]|$)|\s+(?:coins?|pieces?|each|apiece|a|an|per|for|to|now|up\s*front|upfront|"
            r"then|when|if|back|later|more|on|at|in|from|every|it|this|that|the)\b)",
            re.I,
        )
    return first, more, symbol, article


def _clause_units(cset: dict[str, Any], amount_text: str, word: str) -> tuple[int, dict[str, Any]] | None:
    amount = _amount_value(amount_text)
    if amount is None:
        return None
    denom = denomination(cset, word)
    if denom is None:
        key = " ".join(word.strip().lower().split())
        if key not in {str(w).lower() for w in cset.get("generic_words") or []}:
            return None
        denom = _display(cset)
    exact = amount * Decimal(int(denom["value"]))
    return int(exact.to_integral_value(rounding="ROUND_FLOOR")), denom


def _parse_at(text: str, cset: dict[str, Any], start: int, compiled) -> dict[str, Any] | None:
    first, more, symbol, article = compiled
    candidates = []
    m = first.search(text, start)
    if m:
        candidates.append(("words", m))
    if symbol is not None:
        s = symbol.search(text, start)
        if s:
            candidates.append(("symbol", s))
    if article is not None:
        a = article.search(text, start)
        if a:
            candidates.append(("words", a))
    if not candidates:
        return None
    kind, m = min(candidates, key=lambda c: c[1].start())
    if kind == "symbol":
        display = _display(cset)
        amount = _amount_value(m.group("d"))
        if amount is None:
            return None
        units = int((amount * Decimal(int(display["value"]))).to_integral_value(rounding="ROUND_FLOOR"))
        return {"units": units, "parts": breakdown(cset, units), "text": m.group(0), "span": [m.start(), m.end()]}
    clause = _clause_units(cset, m.group("n"), m.group("w"))
    if clause is None:
        # A bare number before a word this set does not know is not money; look further on.
        return _parse_at(text, cset, m.end(), compiled)
    units, denom = clause
    parts = _parts_for(cset, m.group("n"), denom, units)
    end = m.end()
    while True:
        nxt = more.match(text, end)
        if not nxt:
            break
        extra = _clause_units(cset, nxt.group("n"), nxt.group("w"))
        if extra is None:
            break
        units += extra[0]
        parts.extend(_parts_for(cset, nxt.group("n"), extra[1], extra[0]))
        end = nxt.end()
    return {"units": units, "parts": parts, "text": text[m.start():end], "span": [m.start(), end]}


def _parts_for(cset: dict[str, Any], amount_text: str, denom: dict[str, Any], units: int) -> list[dict[str, Any]]:
    amount = _amount_value(amount_text)
    if amount is not None and amount == amount.to_integral_value():
        return [{"id": str(denom["id"]), "count": int(amount)}]
    return breakdown(cset, units)


def parse_amount(text: str, cset: dict[str, Any]) -> dict[str, Any] | None:
    """The first money phrase in ``text`` as {"units", "parts": [{"id", "count"}], "text", "span": [start, end]},
    or None. Grammar: "<amount> <coin word>" repeated with "and" or "," between parts ("3 gold and 20 silver"
    is 30200 copper), "<symbol><decimal>" for decimal sets ("$4.50" is 450), and a bare "<amount> <generic
    word>" meaning the display denomination ("7 coins" is 70000 copper). Amounts are digits or the number
    words prose_state knows; "a few coins" has no amount and gives None. Negated clauses are not handled
    here; callers strip them with prose_state.strip_negated_clauses first."""
    if not text:
        return None
    return _parse_at(str(text), cset, 0, _compiled(cset))


def parse_all_amounts(text: str, cset: dict[str, Any]) -> list[dict[str, Any]]:
    """Every non-overlapping money phrase in ``text``, left to right, each as parse_amount returns it."""
    if not text:
        return []
    text = str(text)
    compiled = _compiled(cset)
    out: list[dict[str, Any]] = []
    pos = 0
    while pos <= len(text):
        found = _parse_at(text, cset, pos, compiled)
        if not found:
            break
        out.append(found)
        pos = max(found["span"][1], pos + 1)
    return out


# ---------------------------------------------------------------------------
# Prices and views
# ---------------------------------------------------------------------------


def round_price(units: int) -> int:
    """Set independent: under 100 units stays as it is; otherwise round half up to three significant figures
    (123456 -> 123000; 1234 -> 1230; 999 -> 999). Never below 1 for a positive input."""
    units = int(units)
    sign = -1 if units < 0 else 1
    magnitude = abs(units)
    if magnitude < 100:
        return units
    digits = len(str(magnitude))
    step = 10 ** (digits - 3)
    rounded = int(math.floor(magnitude / step + 0.5)) * step
    return sign * max(1, rounded)


def legacy_value(units: int, cset: dict[str, Any]) -> int | float:
    """Units on the legacy gold scale, whole when it is whole: 500 copper -> 0.05, 120000 -> 12."""
    per = max(1, int(cset.get("per_legacy_gold") or 1))
    units = int(units)
    return units // per if units % per == 0 else float(Decimal(units) / Decimal(per))


# The model's money command (Stell, 2026-10-24): "$69420" is 69420 base units. Not "$12.34" (a decimal set's
# own price), not part of a word or a longer number.
MONEY_COMMAND_RE = re.compile(r"(?<![\w$])\$(?P<units>\d{1,9})(?![\d\w]|[.,]\d)")


def render_money_commands(text: str, cset: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Every ``$<number>`` in model text as the world's coins ("$69420" -> "6 gold, 94 silver, 20 copper").
    Returns the text and what was rendered. The model never splits a sum into coins; the engine does."""
    rendered: list[dict[str, Any]] = []

    def swap(match: re.Match) -> str:
        units = int(match.group("units"))
        words = format_amount(units, cset, "long")
        if ", " in words:
            head, _, last = words.rpartition(", ")
            words = f"{head} and {last}"
        rendered.append({"command": match.group(0), "units": units, "text": words})
        return words

    return MONEY_COMMAND_RE.sub(swap, str(text or "")), rendered


def purse_view(units: int, cset: dict[str, Any]) -> dict[str, Any]:
    """What a UI or prompt packet shows for a purse: {"units", "set", "display", "short", "long",
    "breakdown", "legacy_gold"}."""
    units = int(units)
    return {
        "units": units,
        "set": str(cset.get("id") or ""),
        "display": format_amount(units, cset, "display"),
        "short": format_amount(units, cset, "short"),
        "long": format_amount(units, cset, "long"),
        "breakdown": breakdown(cset, units),
        "legacy_gold": to_legacy_gold(units, cset),
    }


# ---------------------------------------------------------------------------
# The migration of the single gold number (m1: steps 1-11 done, 12 later)
# ---------------------------------------------------------------------------

MIGRATION_PLAN: tuple[dict[str, Any], ...] = (
    {"step": 1, "file": "app/db.py", "function": "_migrate_columns", "schema": True,
     "change": "Done (m1): player.purse_units INTEGER NOT NULL DEFAULT 0 with the PRAGMA-guarded ALTER (no "
               "currency_set column: the set is the settings row). db._migrate_purse_units backfills once, "
               "purse_units = from_legacy_gold(gold, active_set), recorded in settings purse_units_migrated. "
               "An old export restored without the column, or any writer of gold alone, is adopted by "
               "purse.units_of_row (the gold beyond the mirror is added in units)."},
    {"step": 2, "file": "app/world.py", "function": "get_state", "schema": False,
     "change": "Done (m1): state['purse'] = purse_view(units, cset) plus coin_words; player['gold'] is "
               "to_legacy_gold(purse_units), derived; player_limits_snapshot carries purse (the coins) and "
               "purse_units."},
    {"step": 3, "file": "app/world.py", "function": "resolve_turn_bands", "schema": False,
     "change": "Done (m1): the gold dice keep legacy gold; _apply_player converts gold_delta with "
               "from_legacy_gold; a die written over gold_delta drops a stale money_delta. band_contract_block "
               "names gold only as the gold_band field, kept."},
    {"step": 4, "file": "app/turn_dsl.py", "function": "_apply_op", "schema": False,
     "change": "Done (m1): GOLD $500 is the money command, money_delta 500 (purse.put_money); a bare number "
               "stays legacy gold. The trade_offer packet shows the coins and GOLD -$units."},
    {"step": 5, "file": "app/prose_state.py", "function": "stated_coin_amounts", "schema": False,
     "change": "Done (m1): every reader regex matches _ANY_COIN (coin_pattern over every set's words); "
               "_match_value reads a match in the current set through parse_amount (joined parts one sum) "
               "and returns the legacy gold scale the gates compare in (five silver = 0.05; a coin the world "
               "does not use is no money). _settle_stated_gold and the gates write exact units with "
               "purse.put_gold. The world's set reaches the pure readers by currency.use_set around "
               "play_turn and apply_turn."},
    {"step": 6, "file": "app/quests.py", "function": "pay_quest_reward", "schema": False,
     "change": "Done (m1): reward_gold stays the job's whole legacy gold; the payout adds "
               "from_legacy_gold(gold) units through purse.add_units (paid['money_units']); reward_text and "
               "the packet's job pay show format_amount in the world's coins."},
    {"step": 7, "file": "app/world.py", "function": "start_playthrough", "schema": False,
     "change": "Done (m1): the set is set_for_options(options) (the setup's currency_set, else the theme), "
               "stored in currency_config; purse_units = starting_purse, gold = to_legacy_gold."},
    {"step": 8, "file": "app/world.py", "function": "_apply_player", "schema": False,
     "change": "Done (m1): money_delta (units) while it agrees with gold_delta, else gold_delta converted; "
               "the per-turn and total caps in units; one UPDATE of both columns. _settle_purse, "
               "_settle_trade, _settle_purchase, _void_unbought_spend compare in units; "
               "_reconcile_prose_with_state writes format_amount."},
    {"step": 9, "file": "app/local_intel.py", "function": "_record_hint", "schema": False,
     "change": "Done (m1): the bribe is from_legacy_gold(BRIBE_GOLD) units through purse.add_units; "
               "debug_commands' /stat gold writes the purse; no UPDATE player SET gold is left in app/ but "
               "_apply_player's and the debug command's mirrored writes."},
    {"step": 10, "file": "static/app.js", "function": "purseText", "schema": False,
     "change": "Done (m1): the character sheet, the pack's seal and the play dock read state.purse; the "
               "rewards banner shows money_gain_text. Offer and quest cards still show reward_gold as given."},
    {"step": 11, "file": "app/world.py", "function": "export_world", "schema": False,
     "change": "Done (m1, nothing to add): purse_units rides with the player row; snapshots take the whole "
               "row, so rewind is covered; currency_config exports with every settings row."},
    {"step": 12, "file": "app/world.py", "function": "_apply_player", "schema": False,
     "change": "Later: when nothing reads player.gold (titles, local_intel's direction hints, the quest "
               "cards, older tools) drop the gold mirror, and move the gates' legacy gold scale to units."},
)


def migration_plan_text() -> str:
    """The plan as numbered lines, for the TODO note."""
    lines = []
    for step in MIGRATION_PLAN:
        flag = " (schema change)" if step["schema"] else ""
        lines.append(f"{step['step']}. {step['file']}:{step['function']}(){flag}: {step['change']}")
    return "\n".join(lines)
