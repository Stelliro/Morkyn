"""
The census in play (docs/PremadePeople.md 4.2, 4.4, 4.5; slice C).

Stell (2026-12-05): "the llm can never re-gender, re-name or re-occupy
somoene, said people are spawned into buildings and such". Slices A and B made
everyone and worked out where each person is from the clock; this module is
where that reaches a turn. Behind ``AI_RPG_CENSUS`` (app/census.py); off,
nothing here is called.

  * **Seating** (``seat_turn``): at the start of a turn (and after a move) the
    engine asks app/day_plan.py who is at the player's plot, or passing on the
    player's street, now. Up to SEAT_MAX of them are seated: each gets an
    ``npcs`` row made by the engine from the census record (``npcs.cast_id``
    and ``cast.npc_id`` point at each other), chosen keeper and staff first,
    then people the player has met, then by seed. The rest are a count by
    trade for the narrator ("11 others drinking: 3 carters, 2 masons"). A
    seated person whose day takes them elsewhere is moved where their day
    says, unless they are held (the player spoke with or fought them last
    turn and has not left) or the story took them (``day_plan.mark_elsewhere``).
  * **What the narrator reads** (``stamp_context``): the people-here records it
    already reads, with ``doing``, ``name_known: false`` (the player has not
    heard the name) and ``passing`` (where someone crossing the street is
    heading), and the place's ``others_here``. Data, no prompt text.
  * **Binding** (``bind_figure``): a person the model proposes (an NPC_NEW op,
    a sketch, a figure seeded from the prose) is never filed as an invented
    row. It is bound to a census person here who fits (trade or role word,
    sex when stated), or, where outsiders make sense or for a creature or a
    hostile, made a numbered outsider (app/unnamed.py), or refused.
  * **Identity** is locked at the writer by the ``npcs_identity_lock`` trigger
    (app/db.py): for a row with a cast_id, name, pronouns, role and
    workplace_plot cannot change; each refused write is a row in
    ``npc_identity_refusals`` that ``refusals_to_ledger`` turns into a ledger
    note.
  * **Venue keepers** (``venue_keeper``): a plotted venue's keeper is the census
    keeper of its plot.

One ``turn_ledger.note("census", "seated", ...)`` per turn lists who was
seated, moved by plan, bound from a model proposal, and refused.
"""
from __future__ import annotations

import contextlib
import json
import re
import threading
from typing import Any, Iterable

from app import turn_ledger
from app.rng import seed_from

SEAT_MAX = 8
SEATING_KEY = "census_seating"
# How long the story keeps a person it moved before their day takes them back (minutes).
STORY_AWAY_MINUTES = 240
_TAG_SEAT = "census_seat"

# Plot kinds where a stranger needs no explaining: travellers come through gates,
# drink in inns and trade in markets.
OUTSIDER_KINDS = frozenset({"inn", "tavern", "bar", "market_hall", "gate", "stable", "stables"})
# Words that say a figure is against the player: they come from outside.
HOSTILE_WORDS = frozenset({
    "raider", "bandit", "brigand", "thief", "cutpurse", "thug", "robber", "highwayman", "assassin", "cultist",
    "marauder", "pirate", "outlaw", "mugger", "footpad", "ruffian", "killer", "deserter",
})
# Words that say nothing of a trade: any person here may be one.
GENERIC_WORDS = frozenset({
    "patron", "customer", "drinker", "local", "townsman", "townswoman", "villager", "passerby", "bystander",
    "onlooker", "resident", "folk", "guest", "people", "citizen", "neighbour", "neighbor", "regular", "shopper",
    "worker", "labourer", "laborer", "townsfolk", "commoner",
})

_REPORT = threading.local()
_OUTSIDER = threading.local()


def active() -> bool:
    from app import census

    return census.enabled()


# ---------------------------------------------------------------------------
# The turn's report (one ledger note)
# ---------------------------------------------------------------------------


def _report() -> dict[str, list]:
    rep = getattr(_REPORT, "value", None)
    if rep is None:
        rep = _REPORT.value = {"seated": [], "moved": [], "bound": [], "outsiders": [], "refused": [], "held": [],
                               "story_moved": [], "named": [], "unplotted": []}
    return rep


def _flush_report() -> None:
    rep = getattr(_REPORT, "value", None)
    _REPORT.value = None
    if rep and any(rep.values()):
        turn_ledger.note("census", "seated", **{k: v[:30] for k, v in rep.items() if v})


@contextlib.contextmanager
def minting_outsider() -> Iterable[None]:
    """create_shell_npc called for an outsider this module chose: not bound again."""
    _OUTSIDER.on = True
    try:
        yield
    finally:
        _OUTSIDER.on = False


def minting() -> bool:
    return bool(getattr(_OUTSIDER, "on", False))


# ---------------------------------------------------------------------------
# State kept between turns (a settings row, snapshotted for rewind)
# ---------------------------------------------------------------------------


def load_state(conn) -> dict[str, Any]:
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (SEATING_KEY,)).fetchone()
        data = json.loads(str(row[0] or "{}")) if row else {}
    except Exception:
        data = {}
    return data if isinstance(data, dict) else {}


def save_state(conn, state: dict[str, Any]) -> None:
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (SEATING_KEY, json.dumps(state, ensure_ascii=True, sort_keys=True)),
    )


# ---------------------------------------------------------------------------
# Where a place is in the census
# ---------------------------------------------------------------------------


def spot_of(conn, location_id: int | None = None) -> dict[str, Any] | None:
    """Where a place row is in the census: a plot of a tile, or the street the player stands on; None otherwise.

    {"location_id", "city_id", "cx", "cy", "plot" (n or None), "plot_ref",
    "kind", "point" ((fx, fy) on the street or None), "city", "cell"}. A
    place with no plot (an old invented place, an interior the story made) and
    a place outside any town tile has no spot: today's rules apply there.
    """
    from app import census
    from app import town_grid as tg
    from app import town_moves as tm

    if not census._meta(conn).get("world"):
        return None
    if not location_id:
        row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
        location_id = int(row[0] or 0) if row else 0
    if not location_id:
        return None
    loc = conn.execute("SELECT * FROM locations WHERE id = ?", (int(location_id),)).fetchone()
    if loc is None:
        return None
    chart = tm.world_chart(conn)
    if chart is None:
        return None
    keys = loc.keys()
    plot_ref = str(loc["plot_id"] or "") if "plot_id" in keys else ""
    if plot_ref:
        found = tm.locate_plot(conn, chart, plot_ref)
        if found is None:
            return None
        city, cell, _town, plot = found
        cx, cy = int(cell["x"]), int(cell["y"])
        if census.tile_numbers(conn, str(city.get("id") or ""), cx, cy) is None:
            return None
        return {"location_id": int(location_id), "city_id": str(city.get("id") or ""), "cx": cx, "cy": cy,
                "plot": int(plot["n"]), "plot_ref": plot_ref, "kind": str(plot.get("vk") or plot.get("k") or ""),
                "point": None, "city": city, "cell": cell}
    city_id = str(loc["city_id"] or "") if "city_id" in keys else ""
    pos = tm.get_position(conn)
    is_settlement = (city_id and not str(loc["kind"] or "") and not int(loc["parent_id"] or 0))
    if is_settlement and pos and str(pos.get("city_id") or "") == city_id and not str(pos.get("inside") or ""):
        cx, cy = int(pos.get("cx") or 0), int(pos.get("cy") or 0)
        if census.tile_numbers(conn, city_id, cx, cy) is None:
            return None
        located = tg._locate(chart, cx, cy)
        city, cell = located if located else (tm.city_by_id(chart, city_id) or {}, {})
        kind = ""
        front = str(pos.get("plot") or "")
        if front:
            parsed = tm.locate_plot(conn, chart, front)
            if parsed is not None and str(parsed[3].get("k") or "") == "gate":
                kind = "gate"
        return {"location_id": int(location_id), "city_id": city_id, "cx": cx, "cy": cy, "plot": None,
                "plot_ref": "", "kind": kind or "street", "point": (int(pos.get("fx") or 0), int(pos.get("fy") or 0)),
                "city": city, "cell": cell}
    if str(loc["kind"] or "") and int(loc["parent_id"] or 0):
        # A venue-like row with no plot: today's rules for that place (in the turn's one note).
        label = f"{loc['name']} [{loc['code']}]"
        if label not in _report()["unplotted"]:
            _report()["unplotted"].append(label)
    return None


def _minute(conn) -> int:
    from app import shifts

    return int(shifts.abs_minute(conn))


def people_at(conn, spot: dict[str, Any], minute: int | None = None) -> list[dict[str, Any]]:
    """The living census people at the spot now: at the plot, or passing on the street (with "heading_name")."""
    from app import day_plan

    minute = _minute(conn) if minute is None else int(minute)
    if spot.get("plot") is not None:
        return day_plan.who_is_at(conn, spot["city_id"], spot["cx"], spot["cy"], int(spot["plot"]), minute)
    if spot.get("point") is not None:
        return day_plan.who_is_on_street(conn, spot["city_id"], spot["cx"], spot["cy"], tuple(spot["point"]), minute)
    return []


def passing_near(conn, spot: dict[str, Any], minute: int | None = None) -> list[dict[str, Any]]:
    """People walking past the spot's door (a plot) or along its street: the second choice for a binding."""
    from app import day_plan

    minute = _minute(conn) if minute is None else int(minute)
    ref = spot.get("plot") if spot.get("plot") is not None else spot.get("point")
    if ref is None:
        return []
    try:
        return day_plan.who_is_on_street(conn, spot["city_id"], spot["cx"], spot["cy"],
                                         tuple(ref) if isinstance(ref, tuple) else ref, minute)
    except Exception:
        return []


def _seed(conn) -> int:
    from app import census

    try:
        return int(census._meta(conn).get("seed") or 1)
    except (TypeError, ValueError):
        return 1


def _order(conn, people: list[dict[str, Any]], spot: dict[str, Any]) -> list[dict[str, Any]]:
    """Keeper and staff of this plot first, then people the player has met, then by seed."""
    seed = _seed(conn)
    plot = spot.get("plot")

    def key(p: dict[str, Any]) -> tuple:
        works_here = plot is not None and p.get("workplace") is not None and int(p["workplace"]) == int(plot)
        rank = 0 if works_here and p.get("role") == "keeper" else 1 if works_here else 2 if int(p.get("npc_id") or 0) else 3
        return rank, seed_from(seed, _TAG_SEAT, str(p["id"]))

    return sorted(people, key=key)


# ---------------------------------------------------------------------------
# A census person's row
# ---------------------------------------------------------------------------


_AGE_WORD = {"child": "child", "young": "young", "adult": "", "older": "older"}


def role_of(person: dict[str, Any]) -> str:
    trade = str(person.get("trade") or "").strip()
    if trade:
        return trade
    return "child" if str(person.get("age_band") or "") == "child" else "resident"


def summary_of(person: dict[str, Any]) -> str:
    """'A young carter, blunt and steady.' from the census record (trade, age band, traits)."""
    role = role_of(person)
    age = _AGE_WORD.get(str(person.get("age_band") or ""), "")
    head = f"{age} {role}".strip() if role != "child" else "child"
    article = "An" if head[:1].lower() in "aeiou" else "A"
    traits = [str(t) for t in person.get("traits") or [] if str(t).strip()][:3]
    tail = ""
    if traits:
        tail = ", " + (" and ".join(traits) if len(traits) <= 2 else ", ".join(traits[:-1]) + " and " + traits[-1])
    return f"{article} {head}{tail}."


def _plot_location(conn, city_id: str, cell: dict[str, Any], n: int) -> tuple[str, int]:
    """(plot ref, its locations row id or 0) for plot n of a cell."""
    from app import town_grid as tg

    local = cell.get("local") or [0, 0]
    ref = tg.plot_id(city_id, local, int(n))
    row = conn.execute("SELECT id FROM locations WHERE plot_id = ? ORDER BY id LIMIT 1", (ref,)).fetchone()
    return ref, (int(row["id"]) if row else 0)


def _cell_of(conn, person: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    from app import town_grid as tg
    from app import town_moves as tm

    chart = tm.world_chart(conn)
    if chart is None:
        return None
    located = tg._locate(chart, int(person["cx"]), int(person["cy"]))
    return located if located else None


def _settlement(conn, city: dict[str, Any]) -> int:
    from app import town_moves as tm

    try:
        return int(tm.settlement_row(conn, city, create=False) or 0)
    except Exception:
        return 0


def plan_place(conn, person: dict[str, Any], minute: int | None = None) -> int:
    """The place row where the person's day has them now: their plot's row, else the town's row; 0 when none."""
    from app import day_plan

    minute = _minute(conn) if minute is None else int(minute)
    located = _cell_of(conn, person)
    if located is None:
        return 0
    city, cell = located
    day, at = day_plan._split(minute)
    try:
        _tile, today = day_plan._tile_day(conn, str(person["city_id"]), int(person["cx"]), int(person["cy"]), day)
    except Exception:
        today = None
    plan = today.plans.get(str(person["id"])) if today is not None else None
    if plan is None:
        return _settlement(conn, city)
    spot = day_plan.where(person, plan, at)
    if spot.get("at") == "plot":
        _ref, row_id = _plot_location(conn, str(person["city_id"]), cell, int(spot["plot"]))
        if row_id:
            return row_id
    return _settlement(conn, city)


def _workplace_fields(conn, person: dict[str, Any]) -> dict[str, Any]:
    wp = person.get("workplace")
    if wp is None:
        return {}
    located = _cell_of(conn, person)
    if located is None:
        return {}
    city, cell = located
    ref, row_id = _plot_location(conn, str(person["city_id"]), cell, int(wp))
    if row_id:
        return {"workplace_id": row_id, "workplace_plan": "", "workplace_plot": ref}
    plot = None
    try:
        from app import town_moves as tm

        found = tm.locate_plot(conn, tm.world_chart(conn), ref)
        plot = found[3] if found else None
    except Exception:
        plot = None
    plan = {"kind": str((plot or {}).get("vk") or (plot or {}).get("k") or ""), "name": str((plot or {}).get("name") or ""),
            "parent_id": _settlement(conn, city), "plot_id": ref, "city_id": str(person["city_id"])}
    if not plan["kind"]:
        return {"workplace_plot": ref}
    return {"workplace_plan": json.dumps(plan, ensure_ascii=True), "workplace_plot": ref}


def npc_row_of(conn, person: dict[str, Any]) -> Any:
    npc_id = int(person.get("npc_id") or 0)
    if not npc_id:
        return None
    return conn.execute("SELECT * FROM npcs WHERE id = ?", (npc_id,)).fetchone()


def cast_id_of(conn, npc_id: int) -> str:
    try:
        row = conn.execute("SELECT cast_id FROM npcs WHERE id = ?", (int(npc_id),)).fetchone()
    except Exception:
        return ""
    return str(row[0] or "") if row else ""


def identity_locked(conn, npc_id: int) -> bool:
    """The guard's question: is this row's identity the census's (name, pronouns, role, workplace locked)?"""
    return bool(cast_id_of(conn, npc_id))


def seat(conn, person: dict[str, Any], location_id: int, *, pre_rows: dict | None = None) -> int:
    """The census person's npcs row at ``location_id``: made now from the census record, or moved there.

    Returns the row id, or 0 when they cannot be seated (dead, or a name clash at the place).
    """
    from app import census
    from app import world as W

    if "cx" not in person or "traits" not in person:
        full = census.person(conn, str(person["id"]))
        if full is not None:
            person.update({k: v for k, v in full.items() if k not in person or k == "npc_id"})
    existing = npc_row_of(conn, person)
    if existing is not None:
        if W._dead_row(existing):
            return 0
        if int(existing["location_id"] or 0) != int(location_id):
            if pre_rows is not None:
                W._snapshot_row(conn, "npcs", "id = ?", (int(existing["id"]),), pre_rows)
            conn.execute("UPDATE npcs SET location_id = ? WHERE id = ?", (int(location_id), int(existing["id"])))
        return int(existing["id"])
    code = W._next_alpha_code(conn, "npcs")
    fields = {
        "code": code, "location_id": int(location_id), "name": str(person["name"]), "race": "human",
        "role": role_of(person)[:80], "summary": summary_of(person)[:400], "attitude": "neutral",
        "pronouns": str(person.get("pronouns") or ""), "presence": "full", "shell": 0, "power_rank": 10,
        "portrait_eligible": 1, "cast_id": str(person["id"]), "known_facts": "[]",
    }
    fields.update(_workplace_fields(conn, person))
    try:
        cursor = conn.execute(
            f"INSERT INTO npcs ({', '.join(fields)}) VALUES ({', '.join('?' for _ in fields)})", tuple(fields.values()))
    except Exception as exc:  # UNIQUE(location_id, name): someone of that name is already filed here
        turn_ledger.note("census", "seat_failed", person=str(person["id"]), name=str(person["name"]),
                         error=f"{type(exc).__name__}: {exc}"[:160])
        return 0
    new_id = int(cursor.lastrowid)
    conn.execute("UPDATE cast SET npc_id = ? WHERE id = ?", (new_id, str(person["id"])))
    person["npc_id"] = new_id
    try:
        from app.local_intel import ensure_npc_clock

        ensure_npc_clock(conn, new_id, role=fields["role"], shell=False)
    except Exception:
        pass
    try:
        from app.example_pools import record_npc_name

        record_npc_name(conn, code, str(person["name"]))
    except Exception:
        pass
    W._fill_health_at_creation(conn, new_id)
    _report()["seated"].append(f"{person['name']} [{code}]")
    return new_id


# ---------------------------------------------------------------------------
# Seating, once a turn
# ---------------------------------------------------------------------------


def _plural(word: str) -> str:
    w = str(word or "").strip()
    if not w:
        return w
    head, _, last = w.rpartition(" ")
    low = last.lower()
    if low.endswith("man"):
        last = last[:-3] + "men"
    elif low == "child":
        last = "children"
    elif low.endswith(("s", "x", "ch", "sh")):
        last = last + "es"
    elif low.endswith("y") and low[-2:-1] not in "aeiou":
        last = last[:-1] + "ies"
    else:
        last = last + "s"
    return f"{head} {last}".strip()


def others_line(people: list[dict[str, Any]]) -> str:
    """'11 others drinking: 3 carters, 2 masons, 1 weaver' per thing they are doing, joined by '; '."""
    by_doing: dict[str, dict[str, int]] = {}
    for p in people:
        doing = str(p.get("doing") or "here")
        by_doing.setdefault(doing, {})
        role = role_of(p)
        by_doing[doing][role] = by_doing[doing].get(role, 0) + 1
    parts = []
    for doing, roles in sorted(by_doing.items(), key=lambda kv: -sum(kv[1].values())):
        total = sum(roles.values())
        counted = ", ".join(f"{n} {_plural(r) if n != 1 else r}" for r, n in sorted(roles.items(), key=lambda kv: (-kv[1], kv[0])))
        parts.append(f"{total} other{'s' if total != 1 else ''} {doing}: {counted}")
    return "; ".join(parts)


def _hold_ok(state: dict[str, Any], npc_id: int, location_id: int) -> bool:
    held = state.get("held") if isinstance(state.get("held"), dict) else {}
    return int(held.get(str(npc_id)) or 0) == int(location_id)


def seat_turn(conn, *, pre_rows: dict | None = None, reason: str = "turn") -> dict[str, Any] | None:
    """Seat the people at the player's place now; move those whose day took them away. Never raises.

    ``pre_rows`` (play_turn's pre-snapshot rows) gets every row this changes
    before it changes it, and the npcs id before the first new row, so a rewind
    takes the seating back.
    """
    from app import census, day_plan
    from app import world as W

    if reason == "turn":
        _REPORT.value = None  # a new turn's note starts empty
    try:
        spot = spot_of(conn)
        if spot is None:
            return None
        if pre_rows is not None:
            W._snapshot_setting(conn, SEATING_KEY, pre_rows)
            W._snapshot_setting(conn, day_plan.AWAY_KEY, pre_rows)
            if "__census_max_npcs__" not in pre_rows:
                pre_rows["__census_max_npcs__"] = [{"npcs": W._max_id(conn, "npcs")}]
        here = int(spot["location_id"])
        minute = _minute(conn)
        state = load_state(conn)
        people = people_at(conn, spot, minute)
        living: list[dict[str, Any]] = []
        for p in people:
            row = npc_row_of(conn, p)
            if row is not None and W._dead_row(row):
                continue  # a census person who died in play is a body, never seated again
            living.append(p)
        ordered = _order(conn, living, spot)
        seated_ids: set[int] = set()
        doing: dict[str, str] = {}
        passing: dict[str, str] = {}
        rest: list[dict[str, Any]] = []
        for p in ordered:
            if len(seated_ids) >= SEAT_MAX:
                rest.append(p)
                continue
            npc_id = seat(conn, p, here, pre_rows=pre_rows)
            if not npc_id:
                rest.append(p)
                continue
            seated_ids.add(npc_id)
            doing[str(npc_id)] = str(p.get("doing") or "")
            if spot.get("point") is not None and p.get("heading_name"):
                passing[str(npc_id)] = str(p.get("heading_name") or "")
        # Seated people here whom their day has taken elsewhere: moved where it says,
        # unless held by the scene or placed by the story.
        away = day_plan.away_ids(conn, minute)
        for row in conn.execute(
            "SELECT * FROM npcs WHERE location_id = ? AND COALESCE(cast_id, '') != ''", (here,)
        ).fetchall():
            rid = int(row["id"])
            if rid in seated_ids or W._dead_row(row):
                continue
            cid = str(row["cast_id"])
            if _hold_ok(state, rid, here):
                seated_ids.add(rid)
                doing[str(rid)] = "with you"
                _report()["held"].append(str(row["name"] or ""))
                continue
            if cid in away:
                seated_ids.add(rid)
                continue
            person = census.person(conn, cid)
            if person is None:
                continue
            to = plan_place(conn, person, minute)
            if to and to != here:
                if pre_rows is not None:
                    W._snapshot_row(conn, "npcs", "id = ?", (rid,), pre_rows)
                conn.execute("UPDATE npcs SET location_id = ? WHERE id = ?", (int(to), rid))
                _report()["moved"].append(f"{row['name']} -> {to}")
        state.update({
            "place": here,
            "doing": doing,
            "passing": passing,
            "others": others_line(rest),
            "minute": minute,
        })
        # A hold lasts while the player stays where it was made.
        held = state.get("held") if isinstance(state.get("held"), dict) else {}
        state["held"] = {k: v for k, v in held.items() if int(v or 0) == here}
        save_state(conn, state)
        return {"spot": {k: spot[k] for k in ("city_id", "cx", "cy", "plot", "kind")}, "seated": sorted(seated_ids),
                "others": len(rest), "reason": reason}
    except Exception as exc:
        turn_ledger.note("census", "seating_failed", error=f"{type(exc).__name__}: {exc}"[:200])
        return None


# ---------------------------------------------------------------------------
# What the narrator reads
# ---------------------------------------------------------------------------


def stamp_context(conn, extras: dict[str, Any], npcs: list[dict[str, Any]], *, location_id: int) -> None:
    """Add doing / name_known / passing to the census people at the player's place; others_here goes in ``extras``."""
    state = load_state(conn)
    here = int(location_id or 0)
    if not here or int(state.get("place") or 0) != here:
        return
    doing = state.get("doing") if isinstance(state.get("doing"), dict) else {}
    passing = state.get("passing") if isinstance(state.get("passing"), dict) else {}
    known = set(str(c) for c in state.get("known") or [])
    for npc in npcs:
        if int(npc.get("location_id") or 0) != here or not str(npc.get("cast_id") or ""):
            continue
        key = str(npc.get("id"))
        if doing.get(key):
            npc["doing"] = str(doing[key])
        if passing.get(key):
            npc["passing"] = str(passing[key])
        if str(npc.get("cast_id")) not in known:
            npc["name_known"] = False
    if state.get("others"):
        extras["others_here"] = str(state["others"])


# ---------------------------------------------------------------------------
# Binding a figure the model proposes
# ---------------------------------------------------------------------------


def _words(text: str) -> list[str]:
    from app.unnamed import singular

    return [singular(w) for w in re.findall(r"[a-z]+", str(text or "").lower()) if len(w) > 1]


def _vague() -> frozenset[str]:
    try:
        from app.unnamed import _vague_words

        return frozenset(_vague_words()) | GENERIC_WORDS
    except Exception:
        return GENERIC_WORDS


def _era(conn) -> str:
    try:
        from app import world as W

        return str(W._world_era(conn) or "")
    except Exception:
        return ""


def _fit(conn, person: dict[str, Any], words: list[str], role_kinds: set[str], sex: str,
         workplace_kind: str) -> bool:
    if sex and str(person.get("sex") or "") and str(person["sex"]) != sex:
        return False
    if not words:
        return str(person.get("age_band") or "") != "child"
    mine = set(_words(person.get("trade") or "")) | set(_words(person.get("role") or ""))
    if mine & set(words):
        return True
    return bool(workplace_kind and workplace_kind in role_kinds)


def _workplace_kind(spot: dict[str, Any], person: dict[str, Any], conn) -> str:
    wp = person.get("workplace")
    if wp is None:
        return ""
    try:
        from app import day_plan

        tile = day_plan._tile(conn, spot["city_id"], spot["cx"], spot["cy"], None, day_plan._census_meta(conn))
        return str(tile.kind.get(int(wp), "")) if tile is not None else ""
    except Exception:
        return ""


def _is_creature(conn, kind: str) -> bool:
    """A figure's kind that is no person word and no trade: a creature ("Ghoul", "Dire Wolf")."""
    from app import unnamed, venues

    if not kind or unnamed._person_kind(kind):
        return False
    return not venues.workplace_kinds_for_role(kind, _era(conn))


def bind_figure(conn, location_id: int, *, role: str = "", kind: str = "", sex: str = "", name: str = "",
                attitude: str = "", source: str = "") -> dict[str, Any] | None:
    """Bind a person the model proposes at ``location_id`` to someone the engine made.

    None: the place is in no census tile (today's rules). Otherwise
    {"bound": npc_id} (a census person here, seated), {"outsider": kind}
    (the caller makes the numbered row), or {"refused": why}. The model's
    proposed name, sex and trade are never written for a census person.
    """
    spot = spot_of(conn, location_id)
    if spot is None:
        return None
    from app import world as W

    words = [w for w in _words(role) + _words(kind) if w not in _vague()]
    hostile = bool(set(words) & HOSTILE_WORDS) or str(attitude or "").strip().lower() == "hostile"
    creature = _is_creature(conn, kind) and not words_match_trades(conn, spot, words)
    if hostile or creature:
        out_kind = kind or (words[-1] if words else "stranger")
        _report()["outsiders"].append(f"{out_kind} ({'creature' if creature else 'hostile'})")
        return {"outsider": out_kind}
    role_kinds: set[str] = set()
    from app import venues

    for w in words + ([str(role)] if role else []):
        try:
            role_kinds |= set(venues.workplace_kinds_for_role(w, _era(conn)))
        except Exception:
            pass
    sex = sex if sex in {"female", "male"} else ""
    here = int(spot["location_id"])
    seated_here = []
    for row in conn.execute(
        "SELECT * FROM npcs WHERE location_id = ? AND COALESCE(cast_id, '') != '' ORDER BY id", (here,)
    ).fetchall():
        if W._dead_row(row):
            continue
        from app import census

        person = census.person(conn, str(row["cast_id"]))
        if person is not None:
            seated_here.append(person)
    now = [p for p in people_at(conn, spot) if not int(p.get("npc_id") or 0)]
    street = [p for p in passing_near(conn, spot) if not int(p.get("npc_id") or 0)]
    if words:
        pools = (seated_here, _order(conn, now, spot), _order(conn, street, spot))
    else:
        pools = (_order(conn, now, spot), _order(conn, street, spot))
    for pool in pools:
        for person in pool:
            row = npc_row_of(conn, person)
            if row is not None and W._dead_row(row):
                continue
            if not _fit(conn, person, words, role_kinds, sex, _workplace_kind(spot, person, conn)):
                continue
            npc_id = seat(conn, person, here)
            if not npc_id:
                continue
            _report()["bound"].append(f"{name or role or kind or 'figure'} -> {person['name']} ({source})")
            return {"bound": npc_id}
    if str(spot.get("kind") or "") in OUTSIDER_KINDS:
        out_kind = (words[-1] if words else "") or "traveller"
        _report()["outsiders"].append(f"{out_kind} (outsider place)")
        return {"outsider": out_kind}
    why = f"nobody here fits {role or kind or 'the figure'!r}"
    _report()["refused"].append(f"{name or role or kind} ({source})")
    turn_ledger.note("census", "figure_refused", name=str(name or "")[:60], role=str(role or "")[:60],
                     kind=str(kind or "")[:40], place=int(location_id), why=why, source=source)
    return {"refused": why}


def words_match_trades(conn, spot: dict[str, Any], words: list[str]) -> bool:
    """Any census person at the spot whose trade is one of these words (a "guard" is a person here, not a creature)."""
    if not words:
        return False
    for p in people_at(conn, spot):
        if set(_words(p.get("trade") or "")) & set(words):
            return True
    return False


def outsider_kind(kind: str) -> str:
    from app import unnamed

    return unnamed.kind_title(kind or "traveller") or "Traveller"


# ---------------------------------------------------------------------------
# Venue keepers and workplaces
# ---------------------------------------------------------------------------


def venue_keeper(conn, venue_id: int) -> int | None:
    """The census keeper of a plotted venue, seated; None when the venue has no census plot (today's rules)."""
    from app import census

    spot = spot_of(conn, venue_id)
    if spot is None or spot.get("plot") is None:
        return None
    folk = [p for p in census.people_of_plot(conn, spot["city_id"], spot["cx"], spot["cy"], int(spot["plot"]))
            if p.get("workplace") is not None and int(p["workplace"]) == int(spot["plot"])]
    keepers = [p for p in folk if p.get("role") == "keeper"] or [p for p in folk if p.get("role") == "staff"]
    if not keepers:
        turn_ledger.note("census", "venue_has_no_census_keeper", venue=int(venue_id))
        return None
    person = sorted(keepers, key=lambda p: str(p["id"]))[0]
    row = npc_row_of(conn, person)
    if row is not None:
        from app import world as W

        if W._dead_row(row):
            return 0
        npc_id = int(row["id"])
    else:
        place = plan_place(conn, person) or int(venue_id)
        npc_id = seat(conn, person, place)
    if npc_id:
        conn.execute("UPDATE locations SET keeper_npc_id = ? WHERE id = ?", (npc_id, int(venue_id)))
    return npc_id


def census_workplace(conn, npc: Any) -> int | None:
    """plan_npc_workplace for a census person: their own plot's place (0 while it is not a place); None for others."""
    try:
        cid = str(npc["cast_id"] or "")
    except (KeyError, IndexError, TypeError):
        cid = ""
    if not cid:
        return None
    current = int(npc["workplace_id"] or 0)
    if current and conn.execute("SELECT 1 FROM locations WHERE id = ?", (current,)).fetchone():
        return current
    ref = str(npc["workplace_plot"] or "")
    if not ref:
        return 0
    row = conn.execute("SELECT id FROM locations WHERE plot_id = ? ORDER BY id LIMIT 1", (ref,)).fetchone()
    if row is not None:
        conn.execute("UPDATE npcs SET workplace_id = ?, workplace_plan = '' WHERE id = ?", (int(row["id"]), int(npc["id"])))
        return int(row["id"])
    return 0


# ---------------------------------------------------------------------------
# After the turn
# ---------------------------------------------------------------------------


_TOLD_RE = (
    r"\b(?:(?:his|her|their|my)\s+name\s+(?:is|was|'s)|named|called|introduc(?:es|ed)\s+(?:him|her|them)sel(?:f|ves)\s+as)"
    r"\s+{name}\b"
)


def name_told(text: str, person_name: str) -> bool:
    """The prose tells the player this person's name: said as their own, or told outright."""
    from app import unnamed

    name = str(person_name or "").strip()
    if not name:
        return False
    plain = re.sub(r"\s*\[\[[^\]]*\]\]", "", str(text or ""))
    forms = [name] + ([name.split()[0]] if " " in name else [])
    for form in forms:
        if unnamed.told_own_name(plain, form):
            return True
        if re.search(_TOLD_RE.format(name=re.escape(form)), plain, re.I):
            return True
    return False


def refusals_to_ledger(conn) -> list[dict[str, Any]]:
    """The identity writes the lock refused since last asked, as ledger notes. Never raises."""
    try:
        rows = conn.execute("SELECT id, npc_id, cast_id, field, kept, given FROM npc_identity_refusals ORDER BY id").fetchall()
    except Exception:
        return []
    out = []
    for r in rows:
        entry = {"npc_id": int(r["npc_id"]), "field": str(r["field"]), "kept": str(r["kept"])[:80],
                 "given": str(r["given"])[:80]}
        out.append(entry)
        turn_ledger.note("census", "identity_refused", **entry)
    if rows:
        conn.execute("DELETE FROM npc_identity_refusals WHERE id <= ?", (int(rows[-1]["id"]),))
    return out


def after_turn(conn, *, player_input: str = "", narration: str = "", result: dict[str, Any] | None = None,
               turn: int = 0) -> None:
    """Holds, names told, people the story moved, a seating after a move, and the turn's one note. Never raises."""
    from app import day_plan

    try:
        refusals_to_ledger(conn)
        state = load_state(conn)
        here_row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
        here = int(here_row[0] or 0) if here_row else 0
        place = int(state.get("place") or 0)
        minute = _minute(conn)
        # Who the turn was with: spoken to (this turn's conversations), the
        # player's @codes, the fight's target.
        with_ids: set[int] = set()
        try:
            for r in conn.execute("SELECT npc_id FROM conversations WHERE turn = ? AND npc_id IS NOT NULL", (int(turn),)):
                with_ids.add(int(r[0]))
        except Exception:
            pass
        codes = set(re.findall(r"@([A-Z]{1,3})\b", str(player_input or "")))
        target = ((result or {}).get("_deterministic_combat") or {}).get("target") if isinstance(result, dict) else None
        if isinstance(target, dict) and target.get("code"):
            codes.add(str(target["code"]).upper())
        for code in codes:
            row = conn.execute("SELECT id FROM npcs WHERE code = ?", (code,)).fetchone()
            if row is not None:
                with_ids.add(int(row["id"]))
        held: dict[str, int] = {}
        known = set(str(c) for c in state.get("known") or [])
        text = str(narration or "")
        line = str(player_input or "")
        if place:
            for row in conn.execute(
                "SELECT * FROM npcs WHERE COALESCE(cast_id, '') != '' AND (location_id = ? OR location_id = ?)",
                (place, here),
            ).fetchall():
                rid, cid, name = int(row["id"]), str(row["cast_id"]), str(row["name"] or "")
                if rid in with_ids and int(row["location_id"] or 0) == here:
                    held[str(rid)] = here
                if cid not in known and (name_told(text, name) or re.search(
                        r"(?<![\w'])" + re.escape(name) + r"(?![\w'])", line, re.I)
                        or f"@{row['code']}" in line):
                    known.add(cid)
                    _report()["named"].append(name)
                # The story took them from the place they were seated at (not the player's walk):
                # their day does not pull them back for a while.
                if int(row["location_id"] or 0) != place and int(row["location_id"] or 0) == here and here != place \
                        and rid in with_ids:
                    day_plan.mark_elsewhere(conn, cid, f"with the player at {here}", until=minute + STORY_AWAY_MINUTES)
                    _report()["story_moved"].append(name)
        state["held"] = held
        state["known"] = sorted(known)
        save_state(conn, state)
        if here and here != place:
            seat_turn(conn, reason="after_move")
    except Exception as exc:
        turn_ledger.note("census", "after_turn_failed", error=f"{type(exc).__name__}: {exc}"[:200])
    finally:
        _flush_report()


def on_rewind(conn) -> None:
    """After a rewind: a census person whose row the rewind took away is unseated again."""
    if not active():
        return
    try:
        conn.execute(
            "UPDATE cast SET npc_id = 0 WHERE npc_id != 0 AND npc_id NOT IN (SELECT id FROM npcs)")
    except Exception as exc:
        turn_ledger.note("census", "rewind_unseat_failed", error=f"{type(exc).__name__}: {exc}"[:200])
