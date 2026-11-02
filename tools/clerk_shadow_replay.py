"""Replay the clerk's keyword read over a recorded run, with no model (docs/Clerk.md stage 2).

    .venv/bin/python tools/clerk_shadow_replay.py <run dir> [first] [last]

For each turns/NNN.json in the run dir (the api_bridge_playtest layout), takes the player's line
(the turn's ``player_line``, else inbox/NNN.txt), the recorded ``before`` state (inventory names,
the purse) and the people at the player's place from the newest db/turn-0N0.md export at or before
the turn, and prints what app.clerk_read would build with the ask returning None: one line per
turn with the candidates (act / item / other / amount) and the keyword-only verdict reasons a check
against that state would give (held, here, can pay; buy and sell say "price stated" because the
replay has no offer records). A run with no turns/ dir but a turn-digest.md (the showcase copies)
is read for its lines only: no inventory, no people, so only codes, nouns and sums build anything.

No model is loaded and nothing is written. The run's own data/world.db is opened read-only for
the currency set when it is there; otherwise the set is taken from setup.json.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import clerk_read, currency  # noqa: E402

_ROW_RE = re.compile(r"^\|\s*(.*?)\s*\|$")


def _table(md: str, heading: str) -> list[dict[str, str]]:
    """The rows of the markdown table under ``## <heading>`` (the db export's shape)."""
    lines = md.splitlines()
    out: list[dict[str, str]] = []
    header: list[str] | None = None
    inside = False
    for line in lines:
        if line.startswith("## "):
            if inside:
                break
            inside = line[3:].split(" (")[0].strip() == heading
            continue
        if not inside:
            continue
        m = _ROW_RE.match(line.strip())
        if not m:
            if header:
                break
            continue
        cells = [c.strip() for c in m.group(1).split("|")]
        if header is None:
            header = cells
            continue
        if all(set(c) <= {"-", " "} for c in cells):
            continue
        out.append(dict(zip(header, cells)))
    return out


def _people_here(run: Path, turn: int) -> list[dict[str, Any]]:
    exports = sorted(run.glob("db/turn-*.md"))
    best = None
    for path in exports:
        m = re.search(r"turn-(\d+)\.md$", path.name)
        if m and int(m.group(1)) <= turn:
            best = path
    if best is None:
        return []
    md = best.read_text(encoding="utf-8", errors="replace")
    player = _table(md, "player")
    here = str(player[0].get("current_location_id") or "") if player else ""
    people = []
    for row in _table(md, "npcs"):
        if str(row.get("location_id") or "") == here:
            people.append({"code": row.get("code") or "", "name": row.get("name") or "", "role": row.get("role") or ""})
    return people


def _inventory(before: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for i, entry in enumerate(before.get("inventory") or []):
        text = str(entry or "")
        m = re.match(r"^(.*?)(?:\s+x(\d+))?$", text)
        name = (m.group(1) if m else text).strip()
        qty = int(m.group(2)) if (m and m.group(2)) else 1
        if name:
            rows.append({"code": f"I{i + 1}", "name": name, "quantity": qty})
    return rows


def _cset(run: Path) -> dict[str, Any]:
    db = run / "data" / "world.db"
    if db.exists():
        try:
            conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            try:
                return currency.active_set(conn)
            finally:
                conn.close()
        except Exception:
            pass
    setup = run / "setup.json"
    if setup.exists():
        try:
            options = json.loads(setup.read_text(encoding="utf-8"))
            return currency.set_for_options(options if isinstance(options, dict) else {})
        except Exception:
            pass
    return currency.current_set()


def _purse(before: dict[str, Any], cset: dict[str, Any]) -> int:
    player = before.get("player") if isinstance(before.get("player"), dict) else {}
    if player.get("purse_units") is not None:
        try:
            return int(player["purse_units"])
        except (TypeError, ValueError):
            pass
    try:
        return currency.from_legacy_gold(float(player.get("gold") or 0), cset)
    except (TypeError, ValueError):
        return 0


def _reasons(form: dict[str, Any], inventory: list[dict[str, Any]], people: list[dict[str, Any]], purse: int) -> str:
    """The keyword-only verdict a check against the recorded state would give."""
    act = form["act"]
    item = form.get("item") or {}
    held = bool(item) and (
        any(str(r.get("code") or "").upper() == str(item.get("code") or "").upper() for r in inventory if item.get("code"))
        or any(clerk_read._mentions(str(item.get("name") or "").lower(), str(r.get("name") or "").lower())
               or clerk_read._mentions(str(r.get("name") or "").lower(), str(item.get("name") or "").lower())
               for r in inventory)
    )
    codes = {str(p.get("code") or "").upper() for p in people}
    parts = []
    if act in ("give", "sell", "drop", "use"):
        parts.append("held" if held else "not_held")
    if act == "take":
        parts.append("held already" if held else "no holdings record in replay")
    if act in ("give", "sell", "buy", "pay"):
        other = form.get("other")
        parts.append(("here" if other.upper() in codes else "not_here") if other else "nobody named")
    if act in ("buy", "pay"):
        amount = form.get("amount")
        if amount:
            parts.append("can_pay" if purse >= amount else f"cannot_pay (purse {purse})")
        elif act == "pay":
            parts.append("no sum")
    if act in ("buy", "sell"):
        parts.append("price stated" if form.get("amount") else "no price (no_offer unless on record)")
    return ", ".join(parts)


def _label(form: dict[str, Any], cset: dict[str, Any]) -> str:
    item = (form.get("item") or {}).get("name") or "-"
    code = (form.get("item") or {}).get("code")
    if code:
        item += f" ({code})"
    other = form.get("other") or "-"
    if form.get("other_name"):
        other += f" {form['other_name']}"
    amount = currency.format_amount(int(form["amount"]), cset) if form.get("amount") else "-"
    return f"{form['act']} / {item} / {other} / {amount}"


def _digest_lines(run: Path) -> dict[int, str]:
    out: dict[int, str] = {}
    digest = run / "turn-digest.md"
    if not digest.exists():
        return out
    turn = None
    for line in digest.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^## T(\d+)\b", line)
        if m:
            turn = int(m.group(1))
            continue
        if turn is not None and line.startswith("  > ") and turn not in out:
            out[turn] = line[4:].strip()
    return out


def replay(run: Path, first: int = 1, last: int = 10_000) -> list[dict[str, Any]]:
    cset = _cset(run)
    results: list[dict[str, Any]] = []
    turns_dir = run / "turns"
    if turns_dir.is_dir():
        for path in sorted(turns_dir.glob("*.json")):
            m = re.match(r"^(\d+)\.json$", path.name)
            if not m:
                continue
            turn = int(m.group(1))
            if turn < first or turn > last or turn == 0:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            line = str(data.get("player_line") or "")
            inbox = run / "inbox" / f"{turn:03d}.txt"
            if not line and inbox.exists():
                line = inbox.read_text(encoding="utf-8", errors="replace").strip()
            before = data.get("before") if isinstance(data.get("before"), dict) else {}
            inventory = _inventory(before)
            people = _people_here(run, turn)
            purse = _purse(before, cset)
            results.append(_one(turn, line, inventory, people, purse, cset))
    else:
        for turn, line in sorted(_digest_lines(run).items()):
            if first <= turn <= last:
                results.append(_one(turn, line, [], [], 0, cset))
    return results


def _one(turn: int, line: str, inventory, people, purse, cset) -> dict[str, Any]:
    if line.startswith("!") or not line.strip():
        return {"turn": turn, "line": line, "candidates": [], "reasons": [], "skipped": "command or empty"}
    report: dict[str, Any] = {"asks": []}
    clerk_read.requests_from_line(line, inventory_rows=inventory, people_here=people, purse_units=purse,
                                  cset=cset, ask=None, report=report)
    found = report.get("candidates") or []
    return {
        "turn": turn,
        "line": line,
        "candidates": [_label(f, cset) for f in found],
        "reasons": [_reasons(f, inventory, people, purse) for f in found],
        "kept_without_model": len([d for d in report.get("dropped") or [] if "built from a name" in d.get("why", "")]),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    run = Path(argv[1]).expanduser().resolve()
    first = int(argv[2]) if len(argv) > 2 else 1
    last = int(argv[3]) if len(argv) > 3 else 10_000
    rows = replay(run, first, last)
    with_candidates = 0
    for row in rows:
        if row.get("skipped"):
            print(f"T{row['turn']:03d} | {row['line'][:90]} | (skipped: {row['skipped']})")
            continue
        if row["candidates"]:
            with_candidates += 1
        cands = " ; ".join(f"{c} [{r}]" for c, r in zip(row["candidates"], row["reasons"])) or "-"
        print(f"T{row['turn']:03d} | {row['line'][:110]} | {cands}")
    print(f"\n{with_candidates} of {len([r for r in rows if not r.get('skipped')])} lines built a candidate.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
