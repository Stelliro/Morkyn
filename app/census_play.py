"""
The census in play (docs/PremadePeople.md 4.2, 4.4, 4.5; slice C).

Stell (2026-12-05): "the llm can never re-gender, re-name or re-occupy
somoene, said people are spawned into buildings and such". Slices A and B made
everyone and worked out where each person is from the clock; this module is
where that reaches a turn. Behind ``AI_RPG_CENSUS`` (app/census.py); off,
nothing here is called.

  * **Seating** (``seat_turn``): at the start of a turn (and after a move) the
    engine asks app/day_plan.py who is at the player's plot, or in view from
    the player's street (day_plan.street_view), now. Up to SEAT_MAX of them are seated: each gets an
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


def bound_this_turn() -> list[tuple[str, str]]:
    """This turn's (name or word the model gave, census person's name) pairs, read from the turn's report."""
    rep = getattr(_REPORT, "value", None) or {}
    found = (re.match(r"(.+?) -> (.+) \([^()]*\)$", str(entry)) for entry in rep.get("bound") or [])
    return [(m.group(1), m.group(2)) for m in found if m]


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
    if not is_settlement and pos and not str(loc["kind"] or "") and _is_start_place(conn, int(location_id), pos):
        # The setup's start place, filed under the town it stands in (town_moves.file_untied_here):
        # the street the opening stood the player on.
        city_id, is_settlement = str(pos.get("city_id") or ""), True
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


def _is_start_place(conn, location_id: int, pos: dict[str, Any]) -> bool:
    """The opening's start place (no plot of its own) in the town the player stands in."""
    from app import town_moves as tm

    spot = tm._start_spot(conn)
    return bool(spot) and int(spot.get("place_id") or 0) == int(location_id) \
        and str(spot.get("city_id") or "") == str(pos.get("city_id") or "")


def place_at_start(conn) -> dict[str, Any] | None:
    """A new game: stand the player on the street of the map's town where play begins. Never raises.

    The same placement the first turn's town plan makes (town_moves.entry_tile
    with no step, then the start place filed under the town and its spot
    remembered, as apply_town_turn does for the opening), done at Start so the
    census has a spot for the opening itself. A start outside any town is noted.
    """
    from app import town_moves as tm

    try:
        chart = tm.world_chart(conn)
        if chart is None:
            return None
        pos = tm.get_position(conn)
        if not pos:
            pos = tm.enter_town(conn, chart, None, move_location=False)
        if not pos:
            turn_ledger.note("census", "start_not_in_town", cell=list(tm.player_cell(chart)))
            return None
        city = tm.city_by_id(chart, str(pos.get("city_id") or ""))
        if city is not None:
            filed = tm.file_untied_here(conn, city)
            if filed:
                tm.remember_start_spot(conn, filed, pos)
        conn.commit()
        return pos
    except Exception as exc:
        turn_ledger.note("census", "start_placing_failed", error=f"{type(exc).__name__}: {exc}"[:200])
        return None


def _start_note(conn, spot: dict[str, Any] | None, seated: int, others: int) -> None:
    """The engine's one note at Start: the census totals, the map, the start spot, who the opening seated."""
    from app import census

    try:
        meta = census._meta(conn)
        totals = conn.execute("SELECT COUNT(*), COALESCE(SUM(population), 0) FROM cast_tiles").fetchone()
        place = ""
        if spot:
            row = conn.execute("SELECT name FROM locations WHERE id = ?", (int(spot["location_id"]),)).fetchone()
            place = str(row[0] or "") if row else ""
        where = None
        if spot:
            where = {"town": str((spot.get("city") or {}).get("name") or ""), "city_id": spot.get("city_id"),
                     "cell": [spot.get("cx"), spot.get("cy")], "plot": spot.get("plot"),
                     "point": list(spot["point"]) if spot.get("point") is not None else None,
                     "kind": spot.get("kind"), "place": place}
        turn_ledger.note("census", "census_start", map=str(meta.get("world") or ""), tiles=int(totals[0] or 0),
                         people=int(totals[1] or 0), start=where, seated=int(seated), others=int(others))
    except Exception as exc:
        turn_ledger.note("census", "census_start_note_failed", error=f"{type(exc).__name__}: {exc}"[:200])


def _minute(conn) -> int:
    from app import shifts

    return int(shifts.abs_minute(conn))


def people_at(conn, spot: dict[str, Any], minute: int | None = None) -> list[dict[str, Any]]:
    """The living census people at the spot now: at the plot, or in view from the street.

    On a street (day_plan.street_view): the keepers and staff of the open shops
    here, people standing or working in the street, then people passing (with
    "heading_name"); each with "view". In heavy rain, storm or snow the
    householders idling outdoors are indoors (SHELTER_WEATHER): not handed.
    """
    from app import day_plan

    minute = _minute(conn) if minute is None else int(minute)
    if spot.get("plot") is not None:
        return _fresh_npc_ids(conn, day_plan.who_is_at(conn, spot["city_id"], spot["cx"], spot["cy"],
                                                       int(spot["plot"]), minute))
    if spot.get("point") is not None:
        people = day_plan.street_view(conn, spot["city_id"], spot["cx"], spot["cy"], tuple(spot["point"]), minute)
        if _sheltering(conn):
            people = [p for p in people if not (p.get("at") == "out" and p.get("role") == "household"
                                                and p.get("doing") not in STREET_WORK_DOINGS)]
        return _fresh_npc_ids(conn, people)
    return []


def _fresh_npc_ids(conn, people: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The day plans read a tile's people once a day; who has been met since (cast.npc_id) is read now."""
    if not people:
        return people
    ids = [str(p["id"]) for p in people]
    linked: dict[str, int] = {}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for row in conn.execute(f"SELECT id, npc_id FROM cast WHERE id IN ({', '.join('?' for _ in chunk)})", chunk):
            linked[str(row[0])] = int(row[1] or 0)
    for p in people:
        p["npc_id"] = linked.get(str(p["id"]), int(p.get("npc_id") or 0))
    return people


# Weather that keeps householders in (world.get_weather's kinds); the street trades still work.
SHELTER_WEATHER = {"storm": 0.0, "rain": 0.34, "snow": 0.34}
STREET_WORK_DOINGS = frozenset({"selling", "on watch", "working"})


def _sheltering(conn) -> bool:
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = 'world_weather'").fetchone()
        weather = json.loads(str(row[0] or "{}")) if row else {}
        kind = str(weather.get("kind") or "").lower()
        return kind in SHELTER_WEATHER and float(weather.get("strength") or 0.0) >= SHELTER_WEATHER[kind]
    except Exception:
        return False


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
    """Keeper and staff of this plot first, then people the player has met, then by seed.

    On a street: people the player has met who are in view, then the street
    view's own order (open shops' keepers and staff, people standing in the
    street, people passing; nearest first).
    """
    from app import day_plan

    seed = _seed(conn)
    plot = spot.get("plot")
    if plot is None and spot.get("point") is not None:
        def street_key(p: dict[str, Any]) -> tuple:
            return (0 if int(p.get("npc_id") or 0) else 1, day_plan.VIEW_RANK.get(str(p.get("view") or ""), 4),
                    int(p.get("dist") or 0), seed_from(seed, _TAG_SEAT, str(p["id"])))

        return sorted(people, key=street_key)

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

    if reason != "after_move":
        _REPORT.value = None  # a new turn's note starts empty
    try:
        if pre_rows is not None:
            # Taken before anything else, a turn that starts outside any tile too:
            # after_turn writes the state on every turn.
            W._snapshot_setting(conn, SEATING_KEY, pre_rows)
            W._snapshot_setting(conn, day_plan.AWAY_KEY, pre_rows)
            if "__census_max_npcs__" not in pre_rows:
                pre_rows["__census_max_npcs__"] = [{"npcs": W._max_id(conn, "npcs")}]
        spot = spot_of(conn)
        if spot is None:
            if reason == "opening":
                _start_note(conn, None, 0, 0)
            return None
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
        if reason == "opening":
            _start_note(conn, spot, len(seated_ids), len(rest))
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


def plot_for_new_venue(conn, venue_id: int) -> str:
    """A venue the story names in the town the player stands in takes a real plot of its kind. Returns the plot ref.

    The model may name places; the town grid has the buildings. A new venue row
    with no plot (world._upsert_location: LOC_NEW, a building named in passing,
    a requested shop) under the settlement row of the player's town takes the
    nearest plot of its kind in the player's cell that is no place yet and that
    no other person claims, a plot whose name the player has not read first. The
    story's name stays the row's name. Its keeper and staff are then the census
    people of that plot. No plot of that
    kind in the cell: noted, and the row stays as it is (today's rules).
    """
    from app import census
    from app import town_grid as tg
    from app import town_moves as tm

    row = conn.execute("SELECT * FROM locations WHERE id = ?", (int(venue_id),)).fetchone()
    if row is None or str(row["plot_id"] or "") or not str(row["kind"] or ""):
        return ""
    if not census._meta(conn).get("world"):
        return ""
    pos = tm.get_position(conn)
    chart = tm.world_chart(conn)
    if not pos or chart is None:
        return ""
    city = tm.city_by_id(chart, str(pos.get("city_id") or ""))
    if city is None:
        return ""
    settle = tm.settlement_row(conn, city, create=False)
    if not settle or int(row["parent_id"] or 0) != int(settle):
        return ""  # not a building of the town the player stands in
    kind = str(row["kind"])
    cx, cy = int(pos["cx"]), int(pos["cy"])
    town = tg.stored_cell(conn, chart, cx, cy)
    if town is None:
        return ""
    city_id = str(city.get("id") or "")
    realized = tm._realized_rows(conn, city_id)
    claimed = {str(r[0]) for r in conn.execute(
        "SELECT workplace_plot FROM npcs WHERE COALESCE(cast_id, '') = '' AND COALESCE(workplace_plot, '') LIKE ?",
        (f"{city_id}.%",)).fetchall()}
    know = tm._Knowledge(conn, chart, town, realized=realized.keys())
    side = int(town["side"])
    dist = tm._road_dist(town, tm._pos_index(pos, side))
    best = None
    for plot in town["plots"]:
        ref = str(plot.get("id") or "")
        if not tm._kind_matches(plot, kind) or ref in realized or ref in claimed:
            continue
        key = (1 if know.name_known(plot) else 0, tm._plot_score(pos, cx, cy, plot, dist, side))
        if best is None or key < best[0]:
            best = (key, plot)
    if best is None:
        turn_ledger.note("census", "venue_unplotted", venue=int(venue_id), name=str(row["name"] or "")[:80], kind=kind,
                         why="no free plot of that kind in this part of town")
        return ""
    plot = best[1]
    ref = str(plot["id"])
    conn.execute("UPDATE locations SET plot_id = ?, city_id = ? WHERE id = ?", (ref, city_id, int(venue_id)))
    # The grid's own name needs no alias: the town planner finds a realized plot by
    # its grid name and by its row's name alike (town_moves._plot_named).
    grid_name = str(plot.get("name") or "").strip()
    turn_ledger.note("census", "venue_plotted", venue=int(venue_id), name=str(row["name"] or "")[:80], kind=kind,
                     plot=ref, grid_name=grid_name[:80], name_known=bool(best[0][0]))
    return ref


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
        sync_deaths(conn)
        if here and here != place:
            # The turn's rewind record was taken before this: the rows the seating
            # changes go into it now, so a rewind puts them back.
            moved_rows: dict[str, list[dict[str, Any]]] = {}
            seat_turn(conn, pre_rows=moved_rows, reason="after_move")
            from app import world as W

            W._amend_last_snapshot(conn, moved_rows, turn=int(turn or 0))
    except Exception as exc:
        turn_ledger.note("census", "after_turn_failed", error=f"{type(exc).__name__}: {exc}"[:200])
    finally:
        _flush_report()


def _world_day(conn) -> int:
    try:
        row = conn.execute("SELECT value FROM pacing WHERE key = 'world_day'").fetchone()
        return max(1, int(float(row[0]))) if row else 1
    except Exception:
        return 1


DIED_IN_PLAY = "in play"


def sync_deaths(conn) -> list[str]:
    """A seated census person who died in play is dead in the census too: died_day, the tile's numbers, a history row.

    Read from the npcs rows (died_turn set), so it holds whichever code killed
    them. Never raises; each death is in the turn's note.
    """
    out: list[str] = []
    try:
        rows = conn.execute(
            "SELECT n.id AS npc_id, n.name AS name, c.id AS cid, c.city_id, c.cx, c.cy, c.age_band FROM npcs n "
            "JOIN cast c ON c.id = n.cast_id WHERE COALESCE(n.died_turn, 0) > 0 AND c.died_day = 0").fetchall()
        if not rows:
            return out
        day = _world_day(conn)
        for r in rows:
            conn.execute("UPDATE cast SET died_day = ? WHERE id = ? AND died_day = 0", (day, str(r["cid"])))
            conn.execute("UPDATE cast_tiles SET population = population - 1, died = died + 1 "
                         "WHERE city_id = ? AND cx = ? AND cy = ?", (str(r["city_id"]), int(r["cx"]), int(r["cy"])))
            conn.execute("INSERT INTO cast_history (day, city_id, cx, cy, kind, person_id, note) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (day, str(r["city_id"]), int(r["cx"]), int(r["cy"]), "death", str(r["cid"]),
                          f"{DIED_IN_PLAY}: npc {int(r['npc_id'])}"))
            out.append(str(r["name"] or ""))
        turn_ledger.note("census", "died_in_play", people=out[:20], day=day)
        try:
            from app import day_plan

            day_plan.clear_caches()
        except Exception:
            pass
    except Exception as exc:
        turn_ledger.note("census", "death_sync_failed", error=f"{type(exc).__name__}: {exc}"[:200])
    return out


def _undo_deaths_in_play(conn) -> int:
    """After a rewind: a census death in play whose npcs row is alive again (or gone) is taken back."""
    undone = 0
    for r in conn.execute(
        "SELECT c.id, c.city_id, c.cx, c.cy, c.died_day, c.npc_id FROM cast c WHERE c.died_day != 0 AND c.npc_id != 0"
    ).fetchall():
        npc = conn.execute("SELECT died_turn FROM npcs WHERE id = ?", (int(r["npc_id"]),)).fetchone()
        if npc is not None and int(npc["died_turn"] or 0) > 0:
            continue
        hist = conn.execute("SELECT id FROM cast_history WHERE kind = 'death' AND person_id = ? AND note LIKE ? "
                            "ORDER BY id DESC LIMIT 1", (str(r["id"]), f"{DIED_IN_PLAY}:%")).fetchone()
        if hist is None:
            continue  # a death the tile rolls made (never a met person): not this rule's
        conn.execute("DELETE FROM cast_history WHERE id = ?", (int(hist["id"]),))
        conn.execute("UPDATE cast SET died_day = 0 WHERE id = ?", (str(r["id"]),))
        conn.execute("UPDATE cast_tiles SET population = population + 1, died = died - 1 "
                     "WHERE city_id = ? AND cx = ? AND cy = ?", (str(r["city_id"]), int(r["cx"]), int(r["cy"])))
        undone += 1
    return undone


def on_rewind(conn) -> None:
    """After a rewind: a census person whose row the rewind took away is unseated again."""
    if not active():
        return
    try:
        undone = _undo_deaths_in_play(conn)
        if undone:
            turn_ledger.note("census", "deaths_in_play_rewound", count=undone)
            from app import day_plan

            day_plan.clear_caches()
        conn.execute(
            "UPDATE cast SET npc_id = 0 WHERE npc_id != 0 AND npc_id NOT IN (SELECT id FROM npcs)")
    except Exception as exc:
        turn_ledger.note("census", "rewind_unseat_failed", error=f"{type(exc).__name__}: {exc}"[:200])
