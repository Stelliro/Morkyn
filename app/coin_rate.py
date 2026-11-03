"""The rate of a custom coin: one small model ask after setup.

Stell (2026-10-30): "we need to give the ai a tool to determine the 'coinrate' lets say a user inputs a
custom coin, this should go to the llm to determine the 'coinrate'" and "it should just scale what we
already have and get transferred to different currencies, use the same system then the coinrate on top of
it to translate it."

So the engine keeps pricing everything in its own scale (legacy gold: the trade module's REFERENCE_GOLD, job pay,
the starting purse) and the rate only translates that scale into the custom coin, as per_legacy_gold does
for the built-in sets. The model is asked one plain question it can answer, the price of a loaf of bread
in that coin; the engine turns the answer into the rate (bread is half a legacy gold), clamps it, and keeps
the default when the answer is no number. A bad guess changes how sums read, never what things are worth.

Runs as a post-start pass (app/world_facts.run_post_start_passes), before turn 1, only for a custom coin
whose rate is not set yet. The starting purse, still untouched, is rewritten in the new rate.
"""
from __future__ import annotations

import re
from typing import Any

from app import currency
from app.world_facts import register_post_start_pass

SYSTEM = "You answer with one number only."
_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def bread_legacy_gold() -> float:
    return float(currency.BREAD_LEGACY_GOLD)


def rate_prompt(cset: dict[str, Any], options: dict[str, Any]) -> str:
    plural = str(cset["denominations"][0]["plural"])
    world = " ".join(str(options.get(k) or "").strip() for k in ("world_style", "custom_style")).strip()
    world = " ".join(world.split())[:300]
    where = f"In this world: {world}\n" if world else ""
    return f"{where}Money is {plural}. How many {plural} does one loaf of bread cost? Answer with one number."


def read_count(reply: str) -> float | None:
    """The first number in the reply ("5", "about 5 caps", "2.5", "five"), or None."""
    text = str(reply or "")
    found = _NUMBER_RE.search(text)
    if found:
        try:
            return float(found.group(0).replace(",", ""))
        except ValueError:
            return None
    from app.number_words import _number

    for word in re.findall(r"[a-z]+(?:[-\s][a-z]+)?", text.lower()):
        value = _number(word)
        if value:
            return float(value)
    return None


def rate_from_bread(count: float | None) -> int | None:
    """Bread is half a legacy gold, so the rate is the count over that, inside the bounds; None for no count."""
    if count is None or count <= 0:
        return None
    return currency.clamp_rate(count / bread_legacy_gold())


def settle(conn, reply: str) -> dict[str, Any]:
    """Store the rate the reply gives (or the default) and rewrite the untouched starting purse in it."""
    from app import purse, turn_ledger

    before = currency.active_set(conn)
    count = read_count(reply)
    rate = rate_from_bread(count)
    used = rate or currency.DEFAULT_CUSTOM_RATE
    currency.update_currency_config(conn, {"rate": used})
    after = currency.active_set(conn)
    report: dict[str, Any] = {"called": True, "reply": str(reply or "")[:80], "bread": count, "rate": used,
                              "default": rate is None}
    cfg = currency.get_currency_config(conn)
    if cfg["starting_purse"] is None and purse.purse_units(conn, before) == int(before.get("starting_purse") or 0):
        report["purse"] = purse.write_purse(conn, int(after["starting_purse"]), after)
    turn_ledger.note("money", "coin_rate", **report)
    return report


def settle_from_model(options: dict[str, Any]) -> dict[str, Any]:
    from app.db import connect

    with connect().closing() as conn:
        cfg = currency.get_currency_config(conn)
        if cfg["set"] != currency.CUSTOM_SET or cfg["rate"] is not None:
            return {"called": False, "reason": "no custom coin, or its rate is set"}
        cset = currency.active_set(conn)
    from app.llm import _chat_content

    try:
        reply = _chat_content(SYSTEM, rate_prompt(cset, options), timeout=60, temperature=0.0, max_tokens=12,
                              response_format="text")
    except Exception as exc:
        reply = ""
        error = f"{type(exc).__name__}: {exc}"[:200]
    else:
        error = ""
    with connect().closing() as conn:
        report = settle(conn, reply)
    if error:
        report["error"] = error
    return report


register_post_start_pass("coin_rate", settle_from_model)
