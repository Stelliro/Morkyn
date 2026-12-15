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
    then people the player has met, then by seed; on a street only the people the
    player is dealing with and STREET_HANDED_MAX others are handed in detail. The rest are a count by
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
    row. It is bound to a census person by the order written above
    ``bind_figure`` (the same figure as before here, a census name, then rungs
    a-f: handed, in view, of this house, of this trade along the street, an
    outsider, anyone in view), never of the other sex than the prose shows;
    the bound person is held with the player, and the figure is remembered at
    that spot (``FIGURES_KEY``) so it is the same person when it comes back.
  * **At hand**: inside an open venue its keeper is seated; on a street, the
    keeper of a venue the prose named there is seated for a few turns.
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
# Outdoors (a street, a square), beyond the people the player is dealing with, at most this many others are
# handed in detail; the rest are the counted others line (row 182, Stell 2026-12-14).
STREET_HANDED_MAX = 2
SEATING_KEY = "census_seating"
# How long the story keeps a person it moved before their day takes them back (minutes).
STORY_AWAY_MINUTES = 240
_TAG_SEAT = "census_seat"
_TAG_OUTSIDER = "census_outsider"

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


# Binder rungs that, with one candidate, are the engine's own records saying who: the staff of the venue the prose
# places the figure at, or of the venue the player is in.
SURE_RULES = frozenset({"venue", "v"})


def bound_sure_this_turn() -> set[str]:
    """The names the model gave whose bind this turn had one candidate on a venue rung (SURE_RULES)."""
    rep = getattr(_REPORT, "value", None) or {}
    return {str(x) for x in rep.get("sure") or []}


def bound_this_turn_by(source: str) -> set[str]:
    """The names the model gave that were bound this turn by one source ("knock": the one the engine had open a
    house door, app/name_repair.py swap_bound reads it as the engine's own pick)."""
    rep = getattr(_REPORT, "value", None) or {}
    found = (re.match(r"(.+?) -> (.+) \(([^()]*)\)$", str(entry)) for entry in rep.get("bound") or [])
    return {m.group(1) for m in found if m and m.group(3) == source}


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
            if _name_start_town(conn, chart):
                chart = tm.world_chart(conn) or chart  # read again: the town wears the setup's name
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


# The start town's name, stored with the save (census run 3: the setup's "Thornhallow" and the
# map's "Larkby" both reached the narrator, "Thornhallow [[L1]] ... inside Larkby [[L2]]").
# {"map": map id, "towns": {city_id: {"name": the setup's, "map_name": the map's}}}. The map's own
# record is untouched; the name is laid over it wherever the town is read (tile_world.get_map,
# town_grid.stored_cell for the plot and street names that embed it, day_plan's tiles).
TOWN_NAMES_KEY = "census_town_names"


def town_display_names(conn, map_id: str) -> dict[str, dict[str, str]]:
    """city_id -> {"name", "map_name"} for the towns of ``map_id`` this save names its own way; {} otherwise."""
    if not map_id or not active():
        return {}
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (TOWN_NAMES_KEY,)).fetchone()
        data = json.loads(str(row[0] or "{}")) if row else {}
    except Exception:
        return {}
    if not isinstance(data, dict) or str(data.get("map") or "") != str(map_id):
        return {}
    towns = data.get("towns") if isinstance(data.get("towns"), dict) else {}
    return {str(k): v for k, v in towns.items()
            if isinstance(v, dict) and str(v.get("name") or "").strip() and str(v.get("map_name") or "").strip()}


def name_town_words(text: str, rec: dict[str, str] | None) -> str:
    """The map's town name in a plot or street name, as the save names the town ("Larkby Pawn Shop")."""
    if not rec or not text:
        return text
    old, new = str(rec.get("map_name") or ""), str(rec.get("name") or "")
    if not old or not new or old == new:
        return text
    return re.sub(r"(?<![\w'’])" + re.escape(old) + r"(?![\w])", new, str(text))


def rename_town(town: dict[str, Any] | None, rec: dict[str, str] | None) -> dict[str, Any] | None:
    """A decoded town cell with the save's town name in its plot and street names (in place)."""
    if not town or not rec:
        return town
    town["streets"] = [name_town_words(s, rec) for s in town.get("streets") or []]
    for plot in town.get("plots") or []:
        if isinstance(plot, dict) and plot.get("name"):
            plot["name"] = name_town_words(str(plot["name"]), rec)
    return town


def _name_start_town(conn, chart: dict[str, Any]) -> bool:
    """A new game: the map town where play begins takes the setup's start name. Returns whether it did.

    The setup's start place (the opening's row, untied) then becomes that town's
    settlement row (town_moves.settlement_row adopts it by name), so no second
    place is filed inside the town. Not done when Start had no name for it (its
    last-resort stand-in), when the name is another town's on this map, or when
    it reads as a building or a street ("The Red Hart Inn", "Mill Lane"): the
    map's name stays.
    """
    from app import name_repair
    from app import town_grid as tg
    from app import town_moves as tm
    from app import world as W

    here = tm._current_location(conn)
    if not tm._untied_row(here):
        return False
    name = str(here.get("name") or "").strip()
    if name == W._START_LOCATION_LAST_RESORT:
        return False  # Start's own stand-in when the setup named no place: the map's name stays
    located = tg._locate(chart, *tm.player_cell(chart))
    if not name or located is None:
        return False
    city = located[0]
    map_name = str(city.get("map_name") or city.get("name") or "").strip()
    if not map_name or name.lower() == map_name.lower():
        return False
    why = ""
    if any(str(c.get("name") or "").strip().lower() == name.lower() for c in chart.get("cities") or []
           if isinstance(c, dict) and c is not city):
        why = "another town on the map has that name"
    elif name.split()[-1].lower() in name_repair._PLACE_WORDS - {"town", "city", "village"} or re.search(
            r"\b(?:inn|tavern|shop|store|bakery|forge|smithy|temple|chapel)\b", name, re.I):
        why = "the start place reads as a building or a street"
    if why:
        turn_ledger.note("census", "start_town_kept", town=map_name, start=name, why=why)
        return False
    data = {"map": str(chart.get("id") or ""),
            "towns": {str(city.get("id") or ""): {"name": name, "map_name": map_name}}}
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (TOWN_NAMES_KEY, json.dumps(data, ensure_ascii=True, sort_keys=True)),
    )
    tg.clear_caches()
    try:
        from app import day_plan

        day_plan.clear_caches()
    except Exception:
        pass
    turn_ledger.note("census", "start_town_named", town=name, map_name=map_name, city_id=str(city.get("id") or ""))
    return True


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
        _at_their_doors(conn, spot, people)
        return _fresh_npc_ids(conn, people)
    return []


# A shop's keeper seen from the street is at that shop's door, not beside the player (census run 7, T6-T10:
# the baker, handed as "working at the bakery", stood in the street as "the first person you see", walked up
# from her shop two minutes off and called out inside the forge). The street view's "working at the <kind>"
# becomes where they are: "at the door of <the shop>, <metres> <way>" ("beside you" at the door the player is at).
DOOR_PREFIX = "at the door of "


def _door_label(conn, spot: dict[str, Any], tile, n: int) -> str:
    """The shop as the player may call it: its filed row's name (the player has had it named), else 'the <kind>'."""
    from app import venues

    try:
        _ref, row_id = _plot_location(conn, str(spot["city_id"]), spot.get("cell") or {}, int(n))
    except Exception:
        row_id = 0
    if row_id:
        row = conn.execute("SELECT name FROM locations WHERE id = ?", (int(row_id),)).fetchone()
        if row is not None and str(row["name"] or "").strip():
            return str(row["name"]).strip()
    kind = str(tile.kind.get(int(n), "") if tile is not None else "")
    return f"the {venues.kind_label(kind)}" if kind else "a shop"


def door_doing(conn, spot: dict[str, Any], tile, n: int) -> str:
    """'at the door of Cropper's Bakery, 20 m northwest' from the player's street point to plot n's door."""
    from app import town_grid as tg
    from app.local_intel import compass_word

    label = _door_label(conn, spot, tile, n)
    door = tile.front.get(int(n)) if tile is not None else None
    if door is None or spot.get("point") is None:
        return f"{DOOR_PREFIX}{label}"
    px, py = int(spot["point"][0]), int(spot["point"][1])
    dx, dy = door % tile.side - px, door // tile.side - py
    tiles = max(abs(dx), abs(dy))
    if tiles <= 1:
        return f"{DOOR_PREFIX}{label}, beside you"
    metres = max(5, int(round(tiles * tg.tile_metres(tile.side) / 5.0)) * 5)
    return f"{DOOR_PREFIX}{label}, {metres} m {compass_word(dx, dy)}"


def _at_their_doors(conn, spot: dict[str, Any], people: list[dict[str, Any]]) -> None:
    """Each keeper or staff the street view sees at an open shop's door (``view`` venue) is told at that door."""
    if not active() or not any(p.get("view") == "venue" for p in people):
        return
    tile = _tile_map(conn, spot)
    for p in people:
        if p.get("view") == "venue" and p.get("plot") is not None:
            p["doing"] = door_doing(conn, spot, tile, int(p["plot"]))


INSIDE_LEFT = ", behind you"


def at_a_door(doing: Any) -> bool:
    """A street person handed at a shop's door away from the player (not one beside them), or inside the shop
    the player has just stepped out of (census run 7, T6: the baker the player left was "the first person")."""
    text = str(doing or "")
    if text.startswith("inside ") and text.endswith(INSIDE_LEFT):
        return True
    return text.startswith(DOOR_PREFIX) and not text.endswith(", beside you")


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
            # The keeper of a shop the story walked the player to (_keepers_at_hand) first.
            return (0 if p.get("at_hand") else 1, 0 if int(p.get("npc_id") or 0) else 1,
                    day_plan.VIEW_RANK.get(str(p.get("view") or ""), 4),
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
    if person_row_refused(conn, caller="census_play.seat", name=fields["name"], cast_id=fields["cast_id"]):
        return 0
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


# A hold keeps a person at the spot where it was made (census run 5, F4: "Giles" bound to Swein
# Courtenay at the forge's gate, T81; the town's street is one place row, so the hold, kept by row,
# followed the player to the bakery, the jeweller's and the road, and Swein answered for each).
# The spot is the plot, or the tile's street and the player's point on it; a street spot is the
# same while the player stays within BIND_STREET_METRES of it.


def spot_key(spot: dict[str, Any] | None) -> dict[str, Any] | None:
    """{"place": figure_place(spot), "pt": the street point or None}; None off the census."""
    if not spot:
        return None
    place = figure_place(spot)
    if not place:
        return None
    return {"place": place, "pt": list(spot["point"]) if spot.get("point") is not None else None}


def same_spot(conn, a: Any, b: Any, spot: dict[str, Any] | None = None, *, walked: bool = False) -> bool:
    """Two spot keys are one place: the same plot, or the same tile's street within BIND_STREET_METRES.

    A key that is missing (a hold made before spots were kept: an old save) is
    the same spot: its minutes alone end it. ``walked``: the question is whether
    the player walked away from it, so a street point is the same only as itself
    (the player's point changes only when the engine walks them: census run 11,
    T10-T14, a one-minute walk to the Copper Market stayed within the radius and the
    sedan bearer and the rag seller stood "at your side" at the market and the tavern).
    """
    if not isinstance(a, dict) or not a.get("place") or not isinstance(b, dict) or not b.get("place"):
        return True
    if str(a["place"]) != str(b["place"]):
        return False
    pa, pb = a.get("pt"), b.get("pt")
    if not pa or not pb:
        return True
    if walked:
        return [int(v) for v in pa] == [int(v) for v in pb]
    from app import town_grid as tg

    tile = _tile_map(conn, spot) if spot else None
    r = tg.metres_to_tiles(BIND_STREET_METRES, tile.side) if tile is not None else 12
    return max(abs(int(pa[0]) - int(pb[0])), abs(int(pa[1]) - int(pb[1]))) <= r


def _party_cast_ids(conn) -> set[str]:
    """Census people in the player's travelling party (app/party.py): they go where the player goes."""
    try:
        return {str(r[0]) for r in conn.execute(
            "SELECT n.cast_id FROM party_members p JOIN npcs n ON n.id = p.npc_id WHERE COALESCE(n.cast_id, '') != ''")}
    except Exception:
        return set()


def end_holds_left_behind(conn, spot: dict[str, Any], minute: int) -> list[str]:
    """Holds with the player made at another spot end: the person goes back to their day. Party members stay.

    Only a hold that carries its spot (``day_plan.mark_elsewhere(at=...)``) is
    read; one with none (an old save) runs out by its minutes. Noted
    ``census/hold_ended``.
    """
    from app import census, day_plan

    cur = spot_key(spot)
    if cur is None:
        return []
    party = _party_cast_ids(conn)
    ended: list[str] = []
    for pid, entry in list(day_plan._away(conn).items()):
        if not isinstance(entry, dict) or not str(entry.get("where") or "").startswith("with the player"):
            continue
        until = int(entry.get("until") or 0)
        if until and until <= int(minute):
            continue
        at = entry.get("at")
        if not isinstance(at, dict) or same_spot(conn, at, cur, spot, walked=True):
            continue
        if str(pid) in party:
            continue
        day_plan.clear_elsewhere(conn, str(pid))
        person = census.person(conn, str(pid))
        ended.append(str((person or {}).get("name") or pid))
    if ended:
        turn_ledger.note("census", "hold_ended", people=ended[:12], why="the player left the spot the hold was made at",
                         spot=str(cur["place"]))
    return ended


def _front_worker(conn, spot: dict[str, Any], tile, n: int, minute: int, away: set[str]) -> dict[str, Any] | None:
    """The keeper of plot n's venue (else the first of its staff), alive and not with the player elsewhere."""
    from app import census

    folk = [p for p in census.people_of_plot(conn, spot["city_id"], spot["cx"], spot["cy"], int(n))
            if p.get("workplace") is not None and int(p["workplace"]) == int(n) and str(p["id"]) not in away
            and _alive(conn, p) and p.get("role") in ("keeper", "staff")]
    folk.sort(key=lambda p: (0 if p.get("role") == "keeper" else 1, str(p["id"])))
    return folk[0] if folk else None


def _keepers_at_hand(conn, spot: dict[str, Any], minute: int, people: list[dict[str, Any]],
                     state: dict[str, Any]) -> list[dict[str, Any]]:
    """The keeper of an open venue the player is in, and of one the story put the player at, is among the people.

    Inside a venue the engine calls open (day_plan's hours), its keeper is
    handed even when their day has them out for a moment (else one of the
    staff). On a street, a venue the story named there in the last
    STORY_VENUE_TURNS turns (``state["story_venues"]``, after_turn) counts as
    in view however far its door: the story walked the player to it (census
    run 2, T7: the pawn shop's keeper was never handed, only its porter).
    """
    from app import day_plan, venues

    try:
        tile = _tile_map(conn, spot)
        if tile is None:
            return people
        day, at = day_plan._split(minute)
        away = day_plan.away_ids(conn, minute)
        have = {str(p["id"]) for p in people}
        plots: list[int] = []
        if spot.get("plot") is not None:
            plots = [int(spot["plot"])]
        else:
            story = state.get("story_venues") if isinstance(state.get("story_venues"), dict) else {}
            if int(story.get("place") or 0) == int(spot["location_id"]) \
                    and _turn_now(conn) - int(story.get("turn") or 0) <= STORY_VENUE_TURNS:
                plots = [int(n) for n in story.get("plots") or []][:3]
        added: list[dict[str, Any]] = []
        for n in plots:
            kind = tile.kind.get(n, "")
            if not kind or kind not in venues.VENUE_KINDS or not tile.open_at(n, at):
                continue
            if spot.get("plot") is not None:
                if any(p.get("role") == "keeper" and p.get("workplace") is not None and int(p["workplace"]) == n
                       for p in people):
                    continue
            elif any(p.get("view") == "venue" and int(p.get("plot") or -1) == n for p in people):
                continue  # already in view at its door (a porter of the shop out on a round is not)
            person = _front_worker(conn, spot, tile, n, minute, away)
            if person is None or str(person["id"]) in have:
                continue
            have.add(str(person["id"]))
            entry = {**person, "doing": "working", "at": "plot", "plot": n, "at_hand": True}
            if spot.get("plot") is None:
                entry.update({"doing": f"working at the {venues.kind_label(kind)}", "view": "venue", "dist": 0})
                if active():
                    # At that shop's door, however far (census run 7, T9-T10).
                    entry["doing"] = door_doing(conn, spot, tile, n)
            added.append(entry)
            _report()["held"].append(f"{person['name']} (at hand: {venues.kind_label(kind)})")
        return _fresh_npc_ids(conn, added) + people if added else people
    except Exception as exc:
        turn_ledger.note("census", "keeper_at_hand_failed", error=f"{type(exc).__name__}: {exc}"[:200])
        return people


def note_story_venues(conn, here: int, narration: str, turn: int) -> list[int]:
    """Venues of the street the player stands on that this turn's prose names: their keepers are at hand next turn."""
    from app import town_grid as tg

    spot = spot_of(conn, here) if here else None
    if spot is None or spot.get("point") is None:
        return []
    text = _flat(narration).lower()
    if not text:
        return []
    local = [int(v) for v in ((spot.get("cell") or {}).get("local") or [])]
    found: list[int] = []
    for row in conn.execute(
        "SELECT id, name, plot_id FROM locations WHERE COALESCE(plot_id, '') LIKE ? AND COALESCE(kind, '') != ''",
        (f"{spot['city_id']}.%",),
    ).fetchall():
        name = str(row["name"] or "").strip()
        parsed = tg.parse_plot_id(str(row["plot_id"] or ""))
        if not name or parsed is None or (local and [parsed[1], parsed[2]] != local):
            continue
        if re.search(r"(?<![\w'])" + re.escape(name.lower()) + r"(?![\w'])", text):
            found.append(int(parsed[3]))
    return found[:3]


def _named_in(line: str, person: dict[str, Any], code: str = "") -> bool:
    """The player's line names this person: their full or first name, or their row's code (@A, [[A]])."""
    text = str(line or "")
    if not text.strip():
        return False
    if code and re.search(r"(?:@|\[\[)" + re.escape(code) + r"(?![A-Za-z0-9])", text, re.I):
        return True
    name = str(person.get("name") or "").strip()
    forms = [name] + [w for w in name.split()[:1] if len(w) >= 3 and w != name]
    return any(form and re.search(r"(?<![\w'])" + re.escape(form) + r"(?![\w'])", text, re.I) for form in forms)


def _dealing_with(conn, people: list[dict[str, Any]], state: dict[str, Any], here: int, minute: int,
                  line: str = "") -> set[str]:
    """Census ids of the people in view the player is dealing with: always handed in detail on a street.

    The keeper of a shop the story walked the player to (at hand), someone held with the player (spoken with or
    fought and not left), someone the story or a binding took out of their day to be with the player, a party
    member, and anyone the player's line names.
    """
    from app import day_plan

    away = day_plan.away_ids(conn, minute)
    party = _party_cast_ids(conn)
    out: set[str] = set()
    for p in people:
        cid = str(p["id"])
        npc_id = int(p.get("npc_id") or 0)
        row = npc_row_of(conn, p) if (npc_id or line) else None
        code = str(row["code"] or "") if row is not None else ""
        if (p.get("at_hand") or cid in away or cid in party
                or (npc_id and _hold_ok(state, npc_id, here)) or _named_in(line, p, code)):
            out.add(cid)
    return out


def seat_turn(conn, *, pre_rows: dict | None = None, reason: str = "turn", line: str = "") -> dict[str, Any] | None:
    """Seat the people at the player's place now; move those whose day took them away. Never raises.

    ``pre_rows`` (play_turn's pre-snapshot rows) gets every row this changes
    before it changes it, and the npcs id before the first new row, so a rewind
    takes the seating back.

    On a street (row 182, Stell 2026-12-14: outdoors "maybe only 1 individual calls out to the player or none")
    the people the player is dealing with (``_dealing_with``; ``line`` is the player's words) are handed in
    detail, and at most STREET_HANDED_MAX others; the rest seated still get their rows (the engine binds, repairs
    and picks by them) but are the counted others line, out of the place's people. Indoors is unchanged.
    """
    from app import census, day_plan
    from app import world as W

    if reason != "after_move":
        _REPORT.value = None  # a new turn's note starts empty
        _reset_turn_binds()
    try:
        if pre_rows is not None:
            # Taken before anything else, a turn that starts outside any tile too:
            # after_turn writes the state on every turn.
            W._snapshot_setting(conn, SEATING_KEY, pre_rows)
            W._snapshot_setting(conn, day_plan.AWAY_KEY, pre_rows)
            W._snapshot_setting(conn, FIGURES_KEY, pre_rows)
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
        # Holds made at another spot end before anyone is placed (census run 5, F4).
        cur = spot_key(spot)
        end_holds_left_behind(conn, spot, minute)
        if isinstance(state.get("held_at"), dict) and not same_spot(conn, state["held_at"], cur, spot, walked=True):
            state["held"] = {}
        people = people_at(conn, spot, minute)
        people = _keepers_at_hand(conn, spot, minute, people, state)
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
        street = spot.get("plot") is None and spot.get("point") is not None
        dealing = _dealing_with(conn, ordered, state, here, minute, line) if street else set()
        if dealing:
            ordered = [p for p in ordered if str(p["id"]) in dealing] + [p for p in ordered if str(p["id"]) not in dealing]
        others_handed = 0
        for p in ordered:
            if len(seated_ids) >= SEAT_MAX:
                rest.append(p)
                continue
            npc_id = seat(conn, p, here, pre_rows=pre_rows)
            if not npc_id:
                rest.append(p)
                continue
            seated_ids.add(npc_id)
            if street and str(p["id"]) not in dealing:
                if others_handed >= STREET_HANDED_MAX:
                    # Seated (a row, a code: the engine can bind, repair and pick them) but not handed in detail:
                    # counted in the others line and kept out of the place's people (out_of_view_ids).
                    rest.append(p)
                    continue
                others_handed += 1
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
                # Taken out of their day by the story or a binding: with the player.
                seated_ids.add(rid)
                doing[str(rid)] = "with you"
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
            "spot": cur,
        })
        # A hold lasts while the player stays where it was made.
        held = state.get("held") if isinstance(state.get("held"), dict) else {}
        state["held"] = {k: v for k, v in held.items() if int(v or 0) == here}
        save_state(conn, state)
        if street and rest:
            turn_ledger.note("census", "street_others_counted", handed=len(doing), counted=len(rest),
                             dealing=len(dealing), others_max=STREET_HANDED_MAX,
                             why="outdoors only the people dealt with and a few others are handed in detail")
        if reason == "opening":
            _start_note(conn, spot, len(doing), len(rest))  # handed in detail, and counted
        return {"spot": {k: spot[k] for k in ("city_id", "cx", "cy", "plot", "kind")}, "seated": sorted(seated_ids),
                "others": len(rest), "reason": reason}
    except Exception as exc:
        turn_ledger.note("census", "seating_failed", error=f"{type(exc).__name__}: {exc}"[:200])
        return None


# ---------------------------------------------------------------------------
# What the narrator reads
# ---------------------------------------------------------------------------


# Census run 10 (T76, T79): the town's street is one place row, and a census person whose day has them out in the
# street or at an unfiled house is filed at that row (plan_place gives the town's row). Everyone the player had met in
# town was therefore "at" the street the player stood on: handed as people here, listening, a payee and a figure's
# match, and written "sitting outside" the bakery or "nearby, listening intently" at the jeweller's. On a street spot
# the people here are the ones this turn's seating put in view (``state["doing"]``: in view, held, with the player).


def out_of_view_ids(conn, location_id: int) -> set[int]:
    """Ids of the census rows filed at the street row ``location_id`` whom this turn's seating did not put in view.

    Only on a street spot (inside a plot its row is the plot's own), only when the seating state is this spot's, and
    never a party member or a body. Empty off the census.
    """
    if not active():
        return set()
    here = int(location_id or 0)
    if not here:
        return set()
    spot = spot_of(conn, here)
    if spot is None or spot.get("plot") is not None or spot.get("point") is None:
        return set()
    state = load_state(conn)
    if int(state.get("place") or 0) != here or not same_spot(conn, state.get("spot"), spot_key(spot), spot):
        return set()
    seated = {str(k) for k in (state.get("doing") or {})} if isinstance(state.get("doing"), dict) else set()
    try:
        party = {int(r[0]) for r in conn.execute("SELECT npc_id FROM party_members")}
    except Exception:
        party = set()
    from app import world as W

    out: set[int] = set()
    for row in conn.execute(
            "SELECT * FROM npcs WHERE location_id = ? AND COALESCE(cast_id, '') != ''", (here,)).fetchall():
        rid = int(row["id"])
        if str(rid) in seated or rid in party or W._dead_row(row):
            continue
        out.add(rid)
    return out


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
# Where this turn's walk ends: the people there, before the draft (census run 7, P1)
# ---------------------------------------------------------------------------
#
# The town walk is planned from the player's words before the draft (town_moves.plan_turn) and made after
# it, so the narrator used to be handed the people of the place the walk leaves. Census run 7, T3: "I go to
# the bakery and ask the person at the counter their name" was handed the forge's smith, as the one the
# player was talking to; she was written at the bakery's counter, filed there by the arrival rule, held
# "with you" and sold the bread on T4. On a turn whose walk ends at another spot, the people handed are
# the people at the walk's end: who is in that plot by the day plan (its keeper and staff first), or who is
# in view from that street point, plus the player's party.


def walk_end_spot(conn, plan: dict[str, Any] | None, here_spot: dict[str, Any] | None) -> dict[str, Any] | None:
    """The census spot this turn's town walk ends at, when it is another spot than the player's; else None.

    A walk that goes in ends in that plot; any other walk, an exit, or a walk that stops at a closed door
    ends on the street at its last road tile. A blocked, refused or unplanned walk changes nothing.
    """
    from app import census
    from app import town_grid as tg
    from app import town_moves as tm

    if not active() or not isinstance(plan, dict) or plan.get("blocked"):
        return None
    if str(plan.get("kind") or "") not in ("walk", "enter", "exit"):
        return None
    chart = tm.world_chart(conn)
    if chart is None:
        return None
    spot: dict[str, Any] | None = None
    target = plan.get("target") if isinstance(plan.get("target"), dict) else {}
    if plan.get("enter") and target.get("plot"):
        found = tm.locate_plot(conn, chart, str(target["plot"]))
        if found is None:
            return None
        city, cell, _town, plot = found
        cx, cy = int(cell["x"]), int(cell["y"])
        if census.tile_numbers(conn, str(city.get("id") or ""), cx, cy) is None:
            return None
        row = conn.execute("SELECT id FROM locations WHERE plot_id = ? ORDER BY id LIMIT 1", (str(target["plot"]),)).fetchone()
        spot = {"location_id": int(row["id"]) if row else 0, "city_id": str(city.get("id") or ""), "cx": cx, "cy": cy,
                "plot": int(plot["n"]), "plot_ref": str(target["plot"]),
                "kind": str(plot.get("vk") or plot.get("k") or ""), "point": None, "city": city, "cell": cell}
    else:
        end = plan.get("end")
        if not isinstance(end, (list, tuple)) or len(end) != 3:
            return None
        cx, cy, i = int(end[0]), int(end[1]), int(end[2])
        located = tg._locate(chart, cx, cy)
        if not located:
            return None
        city, cell = located
        city_id = str(city.get("id") or "")
        if census.tile_numbers(conn, city_id, cx, cy) is None:
            return None
        town = tg.get_cell(conn, chart, cx, cy, create=False)
        side = int((town or {}).get("side") or 0)
        if side <= 0:
            return None
        settle = 0
        try:
            settle = int(tm.settlement_row(conn, city, create=False) or 0)
        except Exception:
            settle = 0
        spot = {"location_id": settle, "city_id": city_id, "cx": cx, "cy": cy, "plot": None, "plot_ref": "",
                "kind": "street", "point": (i % side, i // side), "city": city, "cell": cell}
    here_key, end_key = spot_key(here_spot), spot_key(spot)
    if here_key is not None and end_key is not None and same_spot(conn, here_key, end_key, spot, walked=True):
        return None
    return spot


def _venue_name(conn, spot: dict[str, Any]) -> str:
    """The plot's filed row name, else its grid name (what the town block calls it)."""
    if spot.get("plot") is None:
        return ""
    if int(spot.get("location_id") or 0):
        row = conn.execute("SELECT name FROM locations WHERE id = ?", (int(spot["location_id"]),)).fetchone()
        if row is not None and str(row["name"] or "").strip():
            return str(row["name"]).strip()
    tile = _tile_map(conn, spot)
    plot = (tile.plots.get(int(spot["plot"])) if tile is not None else None) or {}
    return str(plot.get("name") or "").strip()


def walk_end_people(conn, spot: dict[str, Any], left_plot: int | None = None,
                    line: str = "") -> tuple[list[dict[str, Any]], str]:
    """(the people at the walk's end, shaped as the narrator's people rows; the count line of the rest).

    Nobody is seated or moved: a person with a row keeps its code, one not yet met has none until the seating
    after the move. The keeper and staff of a plot come first (``_order``); the player's party is with them.
    On a street, the keeper of the shop the player steps out of (``left_plot``) is inside it, behind them,
    and comes after the people of the street.
    """
    from app import census

    minute = _minute(conn)
    state = load_state(conn)
    report = _report()
    held_before = list(report.get("held") or [])
    try:
        people = people_at(conn, spot, minute)
        people = _keepers_at_hand(conn, spot, minute, people, state)
    finally:
        report["held"] = held_before  # a look ahead, not this turn's seating
    living = [p for p in people if _alive(conn, p)]
    ordered = _order(conn, living, spot)
    behind: list[dict[str, Any]] = []
    if spot.get("point") is not None and left_plot is not None:
        tile = _tile_map(conn, spot)
        behind = [p for p in ordered if p.get("view") == "venue" and p.get("plot") is not None
                  and int(p["plot"]) == int(left_plot)]
        for p in behind:
            p["doing"] = f"inside {_door_label(conn, spot, tile, int(left_plot))}{INSIDE_LEFT}"
        ordered = [p for p in ordered if p not in behind] + behind
    if spot.get("plot") is None and spot.get("point") is not None:
        # Outdoors: the people dealt with (and the keeper just left behind), at most STREET_HANDED_MAX others (row 182).
        dealing = _dealing_with(conn, ordered, state, int(spot.get("location_id") or 0), minute, line)
        dealing |= {str(p["id"]) for p in behind}
        shown, rest, others_handed = [], [], 0
        for p in ordered:
            other = str(p["id"]) not in dealing
            if len(shown) >= SEAT_MAX or (other and others_handed >= STREET_HANDED_MAX):
                rest.append(p)
                continue
            others_handed += 1 if other else 0
            shown.append(p)
    else:
        shown, rest = ordered[:SEAT_MAX], ordered[SEAT_MAX:]
    have = {str(p["id"]) for p in shown}
    for cid in sorted(_party_cast_ids(conn)):
        if cid in have:
            continue
        person = census.person(conn, cid)
        if person is not None and _alive(conn, person):
            shown.append({**person, "doing": "with you"})
            have.add(cid)
    _fresh_npc_ids(conn, shown)
    known = set(str(c) for c in state.get("known") or [])
    venue = _venue_name(conn, spot)
    out: list[dict[str, Any]] = []
    for p in shown:
        row = npc_row_of(conn, p)
        entry: dict[str, Any] = {
            "id": int(row["id"]) if row is not None else 0, "code": str(row["code"] or "") if row is not None else "",
            "name": str(p.get("name") or ""), "role": role_of(p), "pronouns": str(p.get("pronouns") or ""),
            "cast_id": str(p["id"]), "presence": "full", "doing": str(p.get("doing") or ""),
            "location_id": int(row["location_id"] or 0) if row is not None else 0,
        }
        if spot.get("plot") is not None and p.get("workplace") is not None and int(p["workplace"]) == int(spot["plot"]) \
                and venue:
            entry["workplace"] = venue
        if spot.get("point") is not None and p.get("heading_name"):
            entry["passing"] = str(p["heading_name"])
        if str(p["id"]) not in known:
            entry["name_known"] = False
        out.append(entry)
    return out, others_line(rest)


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


def _is_creature(conn, kind: str) -> bool:
    """A figure's kind that is no person word and no trade: a creature ("Ghoul", "Dire Wolf").

    A person noun is never a creature: a man or woman word, a child or age word, a person word
    (census run 6, T9: "lad" was filed as an outsider "a creature", row "Lad 1", beside the lad the
    binder had already bound)."""
    from app import unnamed, venues

    if not kind or unnamed._person_kind(kind):
        return False
    head = unnamed.kind_head(kind)
    if head and (_noun_sex(head) or head in CHILD_WORDS or head in _AGE_WORDS or head in PERSON_NOUNS):
        return False
    return not venues.workplace_kinds_for_role(kind, _era(conn))


# Who a figure becomes (C2 of the census runs, 2026-12-05). A figure the model
# puts in the scene who is none of the handed people is one of the census's
# people, found in this order (each rung takes the first who fits the sex the
# prose shows and the age word, if any):
#   memory  the same figure as one bound here in the last few turns (FIGURES_KEY)
#   name    a census person of this tile whose full name the model wrote, found by a-d
#   venue   a figure the prose places at a named venue of this tile that is not the plot the
#           player is at: the people at that venue now, staff first; nobody there, refused
#           (census run 6, T5)
#   v       inside a venue, a figure at its counter (or greeting, or of the venue's kind
#           of work): its keeper or staff, handed first (census run 3, T4)
#   a       someone handed this turn, by score: their trade word, the same kind of work
#           (TRADE_FAMILIES), and the words the prose gave them in the last turns that the
#           line or the prose points at the figure by (census run 3, T2: "the woman selling
#           from the cart" is the tinker the prose had at her cart)
#   b       someone in view not handed in detail: same trade, else (no trade word) anyone
#   c       someone who belongs to this plot (keeper, staff, household), brought to the door
#   d       someone of the figure's trade from the plots along this street, then the tile
#           (inside a venue only when the prose brings them in: enters, a customer)
#   e       an outsider (a role only someone from away has, a creature, a hostile)
#   f       anyone in view of the right sex, others_here first, never one whose own work
#           the figure's words contradict; only those: refused, with a note. Other age
#           words are soft here, but a child word (CHILD_WORDS) needs a child or young
#           person at every rung but a census name (census run 5, F3)
# The person keeps their own name, sex and trade; the prose is not rewritten
# for a trade (census/bound_trade_differs). Bound people are taken out of their
# day for BOUND_HOLD_MINUTES, so the narrator is handed them from the next turn.

# How far along the street a person of the figure's trade may be passing from (rung d).
BIND_STREET_METRES = 80
# How long a bound person stays with the player before their day may take them back (minutes).
BOUND_HOLD_MINUTES = 60
# The figures bound at a place, kept to recognise one that comes back (a settings row, rewound).
FIGURES_KEY = "census_figures"
FIGURES_PER_PLACE = 6
# A place's figures are forgotten once the player has been away this many turns.
FIGURES_FORGET_TURNS = 4
# A venue the story named on the street the player stands on is at hand this many turns.
STORY_VENUE_TURNS = 3

FEMALE_NOUNS = frozenset({
    "woman", "girl", "lass", "lady", "mother", "mum", "widow", "crone", "wife", "daughter", "sister", "maid",
    "maiden", "barmaid", "matron", "grandmother", "granny", "aunt", "nun", "queen", "madam", "dame", "mistress",
    "hostess", "waitress", "seamstress", "priestess", "goodwife", "landlady", "alewife", "fishwife", "abbess",
    "duchess", "governess", "heiress", "laundress", "spinster", "matriarch",
})
MALE_NOUNS = frozenset({
    "man", "boy", "lad", "gentleman", "father", "husband", "son", "brother", "grandfather", "uncle", "monk", "king",
    "sir", "lord", "fellow", "barman", "landlord", "patriarch", "abbot", "duke", "chap", "codger", "greybeard",
    "graybeard",
})
_MAN_NOT_MALE = frozenset({"woman", "human", "shaman", "talisman", "caiman", "ottoman"})
FEMALE_PRONOUNS = frozenset({"she", "herself", "hers"})
MALE_PRONOUNS = frozenset({"he", "himself", "his"})
# Age words: the census age bands each may be.
AGE_BANDS = {
    "child": ("child",), "young": ("young",), "older": ("older",), "middle": ("adult", "older"),
}
_AGE_WORDS = {
    **{w: "child" for w in ("child", "kid", "boy", "girl", "urchin", "youngster", "toddler", "infant", "baby")},
    **{w: "young" for w in ("young", "youth", "youthful", "lad", "lass", "teenage", "teenager", "adolescent",
                            "stripling")},
    **{w: "older" for w in ("old", "elderly", "aged", "ancient", "wizened", "crone", "grandmother", "grandfather",
                            "granny", "white-haired", "grey-haired", "gray-haired", "greybeard", "graybeard",
                            "silver-haired", "stooped")},
    **{w: "middle" for w in ("middle-aged", "graying", "greying", "grizzled", "weathered")},
}
# Words that make a figure a child or a youth whatever rung binds it (census run 5, F3: "Giles", "a young
# boy", was bound by rung f, which read no age, to Swein Courtenay, an older water carrier). Other age
# words stay soft at rung f.
CHILD_WORDS = frozenset({"child", "kid", "boy", "girl", "urchin", "youngster", "toddler", "infant", "baby", "lad",
                         "lass"})
CHILD_BANDS = ("child", "young")
# An age the prose gives in years ("about ten years old", "a lad of nine", "aged twelve"): under this many
# years the figure is a child, and only a child fits it (census run 6, T9: "a young lad, about ten years
# old" was bound to Lionel Hobson, a young bailiff, because "lad" lets a young person in).
CHILD_UNDER_YEARS = 14
_NUMBER_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_YEARS_NUM = r"(?P<n>\d{1,2}|" + "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True)) + r")"
_YEARS_RE = re.compile(
    r"\b" + _YEARS_NUM + r"[\s-]+(?:years?|summers?|winters?)(?:[\s-]+old)?\b"
    r"|\b(?:aged|age|(?:lad|lass|boy|girl|child|kid|youth|youngster|urchin|man|woman)\s+of)\s+"
    r"(?:about|around|maybe|perhaps|some|nearly|almost|barely|no\s+more\s+than|not\s+yet)?\s*"
    + _YEARS_NUM.replace("?P<n>", "?P<m>") + r"\b(?!\s*(?:minutes|hours|days|feet|foot|paces|steps|yards|coins|men|women|"
    r"people|of\b))"
    r"|,\s*(?:about|around|maybe|perhaps|no\s+more\s+than|not\s+yet|barely)\s+" + _YEARS_NUM.replace("?P<n>", "?P<k>")
    + r"\s*(?=[,.;!?])",
    re.I,
)
# Person words that are no trade and no sex noun: a figure of one of these is someone, never a creature.
PERSON_NOUNS = frozenset("""
person people figure stranger child children kid youth youngster urchin toddler infant baby teen teenager
adolescent elder neighbour neighbor resident local townsman townswoman villager citizen customer patron folk
passerby bystander onlooker someone somebody
""".split())
# Head nouns that say only that a figure is a person, of a sex or an age: two of these are the same figure
# only by a shared describing word, the same name, or the line pointing back (census run 6, T12: "Reinald
# Brooke", a man at a house door, was the opening's unnamed "man" by memory).
BARE_HEADS = PERSON_NOUNS | frozenset("""
man woman boy girl lad lass gentleman lady fellow chap gent
""".split())


def years_of(text: str) -> int | None:
    """The age in years the text gives a figure ("about ten years old" -> 10), else None."""
    for m in _YEARS_RE.finditer(str(text or "")):
        raw = (m.group("n") or m.group("m") or m.group("k") or "").lower()
        if not raw:
            continue
        value = int(raw) if raw.isdigit() else _NUMBER_WORDS.get(raw)
        if value is not None and 0 < value < 120:
            return value
    return None
# A role only someone from away has (rung e), and the words that say a figure is from away.
OUTSIDER_WORDS = frozenset({
    "traveller", "traveler", "pilgrim", "wayfarer", "wanderer", "foreigner", "outlander", "drifter", "vagabond",
    "caravaneer",
})
_FROM_AWAY_RE = re.compile(
    r"\bfrom\s+(?:away|afar|abroad|another\s+(?:town|city|village|land|kingdom)|other\s+lands|the\s+road|out\s+of\s+town|"
    r"beyond\s+the\s+\w+)\b|\b(?:foreign(?:er)?|road-?(?:worn|dusty|weary)|travel-?(?:worn|stained|weary)|"
    r"newly\s+arrived|just\s+arrived|passing\s+through)\b", re.I)
# The player or the prose at a building's door: who answers belongs to it (rung c first).
_DOOR_RE = re.compile(
    r"\b(?:knock\w*|door\w*|threshold|let(?:s|ting)?\s+(?:you|me|us)\s+in|ushers?\s+(?:you|me|us)\s+(?:in|inside)|"
    r"unbolt\w*|unbar\w*)\b", re.I)
_DETERMINERS = frozenset({"a", "an", "the", "this", "that", "one", "another", "some", "his", "her", "their", "its"})
_DESC_STOP = frozenset({
    "a", "an", "the", "with", "in", "of", "and", "his", "her", "their", "its", "on", "at", "to", "by", "from",
    "who", "that", "is", "was", "wearing", "dressed",
})
_SPEECH_RE = re.compile(r"[“\"][^”\"]*[”\"]")

# Kinds of work, by the words the prose uses for them (census run 3, T2 and T4: "the woman selling
# from the cart" was a tinker's, "Petronel, cook" at a bakery's counter was its baker). Built from
# the trades app/cast.py gives: venues' keeper words and cast._STAFF_ROLES, and the household role
# pool's street trades the run's tiles hold (rag, pie, charm and potion sellers, tinker, bailiff,
# porter, carter, drover, runners, bearers). A word may be of two kinds ("herb": seller, healer).
TRADE_FAMILIES: dict[str, frozenset[str]] = {
    "seller": frozenset("""seller sell selling sells vendor hawker hawking peddler pedlar tinker stallholder trader
        merchant huckster chapman monger shopkeeper shopkeep herb""".split()),
    "cook": frozenset("cook cooking baker baking bake oven pie kitchen chef scullion dishwasher pastry".split()),
    "barkeep": frozenset("""barkeep barkeeper barman barmaid bartender tapster tavern innkeep innkeeper inn alewife
        server serving waiter waitress potboy host hostess landlord landlady brewer""".split()),
    "watch": frozenset("guard watchman watchwoman watch bailiff constable warden sentry soldier gatekeeper".split()),
    "smith": frozenset("smith blacksmith striker armorer armourer farrier goldsmith forge".split()),
    "healer": frozenset("""apothecary herbalist herb alchemist potion physician doctor nurse healer medic
        pharmacist midwife""".split()),
    "carrier": frozenset("""porter carter carrier bearer drover runner courier messenger teamster drayman
        stablehand groom""".split()),
    "cloth": frozenset("tailor dressmaker seamstress weaver draper dyer launderer laundress washerwoman".split()),
    "leather": frozenset("tanner leatherworker cobbler cordwainer shoemaker saddler".split()),
    "wood": frozenset("carpenter joiner cooper woodworker wheelwright".split()),
    "scribe": frozenset("clerk scribe scrivener archivist moneylender notary".split()),
    "temple": frozenset("priest priestess acolyte monk nun shrine".split()),
}
# Words that say where a figure stands or what it holds, too common to tell one person from another.
_SCENE_STOP = frozenset("""
over there here from the a an of to at by with in on and or but who whom that which this these those is was are
were be been being has have had his her hers their its your you my me it them they she he him we us our
not no so as just still then now very too also some any one two out up down into onto off about around away
street road lane way square side left right corner morning evening day time while what when where how why
know tell say says said ask asks see look looks seem seems like well good little big old young new
""".split())
# The prose at a counter: the figure works the venue (census run 3, T4: "The counter is staffed by an older woman").
_COUNTER_RE = re.compile(
    r"\b(?:counter|bar|oven|ovens|hearth|kitchen|till|serv(?:e|es|ed|ing)|staff(?:ed|s)?|"
    r"minds?\s+the\s+(?:shop|store|stall)|tends?\s+(?:the\s+)?(?:bar|counter|shop|stall|oven|ovens|fire)|"
    r"rings?\s+up)\b", re.I)
# Inside a venue, the one who greets the customer works there too.
_GREETS_RE = re.compile(r"\b(?:greet\w*|welcom\w*|what\s+can\s+i\s+(?:get|do))\b", re.I)
# The prose has the figure come in from outside (a customer may be anyone of the town).
_COMING_IN_RE = re.compile(
    r"\b(?:enter\w*|walks?\s+in|walked\s+in|comes?\s+in|came\s+in|steps?\s+in(?:side)?|stepped\s+in(?:side)?|"
    r"bursts?\s+in|pushes\s+(?:open\s+)?the\s+door|arriv\w*)\b", re.I)
_VISITOR_WORDS = frozenset({"customer", "patron", "guest", "shopper", "visitor", "regular", "drinker"})

_TURN = threading.local()


def set_turn_text(narration: str, player_line: str = "") -> None:
    """The turn's prose and the player's line, read when a figure is bound (apply_turn sets them)."""
    _TURN.text = str(narration or "")
    _TURN.line = str(player_line or "")


def _turn_text() -> tuple[str, str]:
    return str(getattr(_TURN, "text", "") or ""), str(getattr(_TURN, "line", "") or "")


def _turn_binds(conn) -> dict[str, Any]:
    """This turn's binds: cast ids taken, and figure key -> npc id (one figure, one person; two figures, two)."""
    turn = _turn_now(conn)
    state = getattr(_TURN, "binds", None)
    if state is None or state.get("turn") != turn:
        state = _TURN.binds = {"turn": turn, "taken": set(), "figures": {}}
    return state


def _reset_turn_binds() -> None:
    _TURN.binds = None
    _TURN.picked = None


def _turn_now(conn) -> int:
    try:
        row = conn.execute("SELECT value FROM pacing WHERE key = 'turn'").fetchone()
        return int(float(row[0])) if row else 0
    except Exception:
        return 0


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]+(?:[-'][a-z]+)*", str(text or "").lower())


def _noun_sex(word: str) -> str:
    w = str(word or "").lower()
    if w in FEMALE_NOUNS or w.endswith(("woman", "wife")):
        return "female"
    if w in MALE_NOUNS or (w.endswith("man") and w not in _MAN_NOT_MALE):
        return "male"
    return ""


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\s*\[\[[^\]]*\]\]", "", str(text or ""))).strip()


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", _flat(text)) if s.strip()]


def _first_pronoun(text: str) -> str:
    for w in _tokens(_SPEECH_RE.sub(" ", text)):
        if w in FEMALE_PRONOUNS:
            return "female"
        if w in MALE_PRONOUNS:
            return "male"
    return ""


def _last_sex_word(text: str) -> str:
    for w in reversed(_tokens(_SPEECH_RE.sub(" ", text))):
        if w in FEMALE_PRONOUNS:
            return "female"
        if w in MALE_PRONOUNS:
            return "male"
        sex = _noun_sex(w)
        if sex:
            return sex
    return ""


def _mention_re(form: str) -> re.Pattern:
    return re.compile(r"(?<![\w'])" + re.escape(form) + r"(?![\w'])", re.I)


def _prose_all_sex(text: str) -> str:
    """The prose's he or she outside the quotes, when every one is the same ("" when none, or both)."""
    said = [w for w in _tokens(_SPEECH_RE.sub(" ", _flat(text))) if w in {"he", "she"}]
    if said and len(set(said)) == 1:
        return "male" if said[0] == "he" else "female"
    return ""


def _after_quote_sex(sentences: list[str], i: int, at: int) -> str:
    """The speaker of a quote a name stands in, read where the quote closes: the he or she that begins the words after
    it ('"I'm Orabel Gilchrist. Welcome to Fowler and Daughters." He gestures to the bar', census run 11, T15). Only
    within the next two sentences; "" when the quote never closes there or the words after it begin otherwise."""
    rest = sentences[i][at:]
    for j in range(i, min(len(sentences), i + 3)):
        chunk = rest if j == i else sentences[j]
        close = re.search(r"[\"”]", chunk)
        if close is None:
            continue
        after = chunk[close.end():].strip()
        if not after and j + 1 < len(sentences):
            after = sentences[j + 1]
        head = _tokens(after)[:1]
        if head and head[0] in {"he", "his"}:
            return "male"
        if head and head[0] in {"she", "her"}:
            return "female"
        return ""
    return ""


def _prose_sex(text: str, forms: list[str]) -> str:
    """The sex the prose shows for a figure named or described by ``forms``: the pronoun after each mention.

    Per mention: the first he/she (his, himself; herself, hers) after it in its
    own sentence, outside quotes; a mention inside a quote ("I'm Cuthbert Dale")
    is the speaker, read from the line's own attribution and the sentence before;
    else a sentence that follows and begins with He or She. Each mention votes;
    a tie or nothing is unknown. "her" and "him" are left out: they are as often
    someone else.
    """
    sentences = _sentences(text)
    votes = {"male": 0, "female": 0}
    for i, sentence in enumerate(sentences):
        for form in forms:
            if not form:
                continue
            for m in _mention_re(form).finditer(sentence):
                before, after = sentence[:m.start()], sentence[m.end():]
                quoted = before.count("\"") % 2 == 1 or before.count("“") > before.count("”")
                found = ""
                if quoted:
                    found = _first_pronoun(sentence) or (_last_sex_word(sentences[i - 1]) if i else "") \
                        or _after_quote_sex(sentences, i, m.end())
                else:
                    found = _first_pronoun(after)
                if not found and i + 1 < len(sentences):
                    head = _tokens(sentences[i + 1])[:1]
                    if head and head[0] in {"he", "his"}:
                        found = "male"
                    elif head and head[0] == "she":
                        found = "female"
                if found:
                    votes[found] += 1
                break
    if votes["male"] != votes["female"]:
        return "male" if votes["male"] > votes["female"] else "female"
    return ""


def _noun_phrase(sentence: str, head: str) -> list[str]:
    """The describing words around a figure's head noun: 'A stocky man with graying hair' -> stocky, graying, hair."""
    toks = _tokens(sentence)
    if head not in toks:
        return []
    i = toks.index(head)
    out: list[str] = []
    j = i - 1
    while j >= 0 and i - j <= 4 and toks[j] not in _DETERMINERS:
        out.insert(0, toks[j])
        j -= 1
    if i + 1 < len(toks) and toks[i + 1] in {"with", "in", "wearing"}:
        k = i + 2
        while k < len(toks) and toks[k] in _DETERMINERS:
            k += 1
        out.extend(toks[k:k + 2])
    return [w for w in out if w not in _DESC_STOP and len(w) > 2]


def trade_families(words: Iterable[str]) -> set[str]:
    """The kinds of work (TRADE_FAMILIES) these words name: 'tavern keeper' -> {'barkeep'}."""
    out: set[str] = set()
    for w in words:
        for family, members in TRADE_FAMILIES.items():
            if w in members or (w.endswith("monger") and family == "seller"):
                out.add(family)
    return out


def _person_families(person: dict[str, Any]) -> set[str]:
    """The kinds of work a census person's own trade is (their role is keeper / staff / household, no trade)."""
    return trade_families(_words(person.get("trade") or ""))


def _pointer_words(text: str, heads: Iterable[str], names: Iterable[str] = ()) -> list[str]:
    """The words a line or the prose points at a figure by: 'the woman selling from the cart' -> selling, cart.

    Per clause that holds one of the head nouns: the describing words before
    it (back to its determiner) and the words after it in the clause; a name's
    possessive takes its next word ("Elara's cart"). Common words left out.
    """
    heads = {h for h in heads if h}
    forms = {str(n).lower() for n in names if n}
    out: list[str] = []
    for clause in re.split(r"[,;:.!?“”\"()\n]+", _flat(text)):
        toks = _tokens(clause)
        for i, t in enumerate(toks):
            got: list[str] = []
            if t in heads:
                j = i - 1
                while j >= 0 and i - j <= 3 and toks[j] not in _DETERMINERS:
                    got.insert(0, toks[j])
                    j -= 1
                got += toks[i + 1:i + 7]
            elif forms and t.endswith(("'s", "’s")) and t[:-2] in forms and i + 1 < len(toks):
                got = toks[i + 1:i + 2]
            for w in got:
                w = re.sub(r"'s$", "", w)
                if len(w) > 2 and w not in _SCENE_STOP and w not in heads and not _noun_sex(w) and w not in out:
                    out.append(w)
    return out[:10]


def _introduced_figures(text: str) -> list[tuple[str, list[str], str, str]]:
    """(head, describing words, sex, sentence) of each figure the prose brings in with a/an and a sex noun, outside speech."""
    out = []
    for s in _sentences(text):
        bare = _SPEECH_RE.sub(" ", s)
        toks = _tokens(bare)
        for i, head in enumerate(toks):
            sex = _noun_sex(head)
            if not sex:
                continue
            j = i - 1
            while j >= 0 and i - j <= 5 and toks[j] not in _DETERMINERS:
                j -= 1
            if j >= 0 and toks[j] in {"a", "an"}:
                out.append((head, _noun_phrase(bare, head), sex, s))
    return out


def read_figure(conn, *, role: str = "", kind: str = "", sex: str = "", name: str = "", summary: str = "",
                appearance: str = "", source: str = "") -> dict[str, Any]:
    """What the proposal and the turn's prose say of a figure: trade words, head noun, describing words, sex, age.

    The sex is the proposal's own (``sex``) when given, else a sex noun in its
    words ("a middle-aged man"), else the pronouns of the sentences that mention
    it (``_prose_sex``). A trade word counts only when the model wrote it: the
    op's role, or a word the prose itself has (a seeded face's role guessed by
    the engine is not the figure's trade).
    """
    text, line = _turn_text()
    flat_text = _flat(text)
    words = [w for w in _words(role) + _words(kind) if w not in _vague()]
    if source == "shell" and flat_text and words:
        said = set(_words(flat_text)) | set(_words(summary)) | set(_words(appearance))
        if not (set(words) & said):
            words = []  # the engine's guess at a trade (world._seed_role_for), not the prose's
    head = _words(kind)[-1] if _words(kind) else ""
    forms: list[str] = []
    name = str(name or "").strip()
    if name:
        forms.append(name)
        first = name.split()[0]
        if len(first) >= 3 and first != name:
            forms.append(first)
    own = " ".join(x for x in (summary, appearance) if x)
    sentences: list[str] = []
    if forms:
        all_sentences = _sentences(text)
        for i, s in enumerate(all_sentences):
            m = next((m for f in forms for m in [_mention_re(f).search(s)] if m), None)
            if m is None:
                continue
            before = s[:m.start()]
            if i and (before.count("\"") % 2 == 1 or before.count("“") > before.count("”")):
                # "I'm Cuthbert Dale": the speaker is the one the prose brought in just
                # before (the nearest of the three sentences before with a man or a woman in it).
                for back in range(i - 1, max(-1, i - 4), -1):
                    if any(_noun_sex(t) for t in _tokens(_SPEECH_RE.sub(" ", all_sentences[back]))):
                        sentences.append(all_sentences[back])
                        break
            sentences.append(s)
    if head:
        sentences += [s for s in _sentences(own or text) if head in _tokens(s)][:2]
    for w in words:
        if not sentences:
            sentences += [s for s in _sentences(text) if w in _words(s)][:2]
    if not head:
        for s in sentences + _sentences(own):
            nouns = [t for t in _tokens(s) if _noun_sex(t)]
            if nouns:
                head = nouns[0]
                break
    if not head and forms and not sentences and flat_text:
        # A name the prose never writes (the op names the figure the prose only
        # describes): the one kind of figure the prose brings in ("A stocky man
        # with graying hair steps out"), when every such figure is of one sex.
        intro = _introduced_figures(flat_text)
        if intro and len({s for _h, _d, s, _x in intro}) == 1:
            head, sentences = intro[0][0], [intro[0][3]]
    if not head and words:
        head = words[-1]
    desc: list[str] = []
    for s in ([own] if own else []) + sentences:
        if head:
            desc += [w for w in _noun_phrase(s, head) if w not in desc]
    desc = desc[:6]
    sex_from = ""
    shown = sex if sex in {"male", "female"} else ""
    if shown:
        sex_from = "proposal"
    if not shown:
        for w in _tokens(" ".join([role, kind, appearance])) + [head] + desc:
            shown = _noun_sex(w)
            if shown:
                sex_from = "words"
                break
    if not shown and flat_text:
        mention_forms = forms + ([head] if head and not forms else []) + ([words[-1]] if words and not forms else [])
        shown = _prose_sex(flat_text, [f for f in mention_forms if f])
        if shown:
            sex_from = "prose"
        elif not mention_forms:
            # A voice with nothing to call it by (a line nobody known speaks): the
            # prose's he or she, when every one outside the quotes is the same.
            said = [w for w in _tokens(_SPEECH_RE.sub(" ", flat_text)) if w in {"he", "she"}]
            if said and len(set(said)) == 1:
                shown, sex_from = ("male" if said[0] == "he" else "female"), "prose_all"
    age = ""
    child_word = ""
    for w in _tokens(" ".join([role, kind, appearance])) + [head] + desc:
        if w in _AGE_WORDS and not age:
            age = _AGE_WORDS[w]
        if w in CHILD_WORDS and not child_word:
            child_word = w
    cue_text = " ".join(sentences + [own])
    # An age in years in the figure's own words or a sentence of the prose that holds its head noun.
    head_sentences = [s for s in _sentences(text) if head and head in _tokens(s)][:2]
    years = years_of(" ".join([own, appearance, role, kind] + sentences + head_sentences))
    if years is not None and years < CHILD_UNDER_YEARS:
        age, child_word = "child", child_word or "child"
    outsider = bool(set(words) & OUTSIDER_WORDS) or bool(_FROM_AWAY_RE.search(cue_text))
    door = bool(_DOOR_RE.search(line)) or bool(_DOOR_RE.search(" ".join(sentences)))
    # What the line and the prose point at it by (census run 3, T2: "Do you know the woman selling
    # from the cart over there?"): the line only when it names a figure of this head or sex.
    heads = {head} if head else set()
    if shown:
        heads |= {w for w in (FEMALE_NOUNS if shown == "female" else MALE_NOUNS)}
    pointer = _pointer_words(" ".join(sentences + [own]), heads, forms)
    if line and heads:
        pointer += [w for w in _pointer_words(line, heads) if w not in pointer]
    fams = trade_families(words) | trade_families(pointer)
    return {"name": name, "role": str(role or ""), "kind": str(kind or ""), "words": words, "head": head,
            "desc": desc, "sex": shown, "sex_from": sex_from, "age": age, "child_word": child_word, "years": years,
            "outsider": outsider, "door": door,
            "line": line, "cue": cue_text, "pointer": pointer[:10], "fams": fams}


def _age_fits(person: dict[str, Any], age: str) -> bool:
    band = str(person.get("age_band") or "")
    if not age:
        return band != "child"
    return band in AGE_BANDS.get(age, (band,))


def _sex_fits(person: dict[str, Any], sex: str) -> bool:
    return not sex or not str(person.get("sex") or "") or str(person["sex"]) == sex


# Words that say someone works somewhere, not at what (a census person's role is "keeper" or
# "staff"): shared alone they match only a figure named by them alone ("the keeper"). Census run 5,
# H3: a "familiar keeper" was bound to the smith because her role is "keeper".
GENERIC_WORK_WORDS = frozenset("keeper staff household owner proprietor worker hand master mistress".split())
# Head nouns that name someone by their place in a venue (H3): they belong to the venue the prose puts them at.
VENUE_ROLE_HEADS = frozenset("""
keeper innkeeper innkeep barkeep barkeeper bartender barmaid barman tapster server waiter waitress host hostess
landlady landlord shopkeeper shopkeep storekeeper proprietor owner potboy alewife
""".split())


def shares_work(mine: Iterable[str], words: Iterable[str]) -> bool:
    """A census person's own words (trade, role) and a figure's trade words name the same work."""
    words = set(words)
    shared = set(mine) & words
    if not shared:
        return False
    return bool(shared - GENERIC_WORK_WORDS) or not (words - GENERIC_WORK_WORDS)


def _trade_fits(person: dict[str, Any], words: list[str], role_kinds: set[str], workplace_kind: str,
                family: bool = True) -> bool:
    if not words:
        return False
    mine = set(_words(person.get("trade") or "")) | set(_words(person.get("role") or ""))
    if shares_work(mine, words):
        return True
    if workplace_kind and workplace_kind in role_kinds:
        return True
    # The same kind of work in another word: a cook and a baker, a hawker and a tinker (TRADE_FAMILIES).
    return family and bool(trade_families(words) & _person_families(person))


def _contradicts(person: dict[str, Any], fig: dict[str, Any], role_kinds: set[str], workplace_kind: str) -> bool:
    """The figure names a kind of work and this person has another (census run 3, T2: a baker is no herb-woman)."""
    words = fig["words"]
    if not words or not (trade_families(words) or role_kinds):
        return False  # the figure names no work the engine knows: anyone may be it
    if _trade_fits(person, words, role_kinds, workplace_kind):
        return False
    return bool(_person_families(person) or str(person.get("trade") or "").strip() or workplace_kind)


def _role_kinds(conn, words: list[str], role: str) -> set[str]:
    from app import venues

    kinds: set[str] = set()
    for w in words + ([str(role)] if role else []):
        try:
            kinds |= set(venues.workplace_kinds_for_role(w, _era(conn)))
        except Exception:
            pass
    return kinds


def _faced_plot(conn, spot: dict[str, Any]) -> int | None:
    """The plot of this spot: the one the player is in, or the one whose door they stand at in the street."""
    if spot.get("plot") is not None:
        return int(spot["plot"])
    from app import town_grid as tg
    from app import town_moves as tm

    pos = tm.get_position(conn) or {}
    parsed = tg.parse_plot_id(str(pos.get("plot") or ""))
    if parsed is None or parsed[0] != str(spot.get("city_id") or ""):
        return None
    local = [int(v) for v in ((spot.get("cell") or {}).get("local") or [])]
    if local and [parsed[1], parsed[2]] != local:
        return None
    return int(parsed[3])


def _tile_map(conn, spot: dict[str, Any]):
    from app import day_plan

    try:
        return day_plan._tile(conn, spot["city_id"], spot["cx"], spot["cy"], None, day_plan._census_meta(conn))
    except Exception:
        return None


def _centre(tile, spot: dict[str, Any], plot: int | None) -> int | None:
    if tile is None:
        return None
    if spot.get("point") is not None:
        x, y = spot["point"]
        return int(y) * tile.side + int(x)
    if plot is not None:
        return tile.front.get(int(plot))
    return None


def _cheb(tile, a: int | None, b: int | None) -> int:
    if tile is None or a is None or b is None:
        return 1 << 20
    s = tile.side
    return max(abs(a % s - b % s), abs(a // s - b // s))


def _handed_people(conn, here: int) -> list[dict[str, Any]]:
    """The census people seated at the place now (the ones the narrator was handed), alive."""
    from app import census
    from app import world as W

    out = []
    unseen = out_of_view_ids(conn, here)  # filed at the street row, not in view (census run 10)
    for row in conn.execute(
        "SELECT * FROM npcs WHERE location_id = ? AND COALESCE(cast_id, '') != '' ORDER BY id", (here,)
    ).fetchall():
        if W._dead_row(row) or int(row["id"]) in unseen:
            continue
        person = census.person(conn, str(row["cast_id"]))
        if person is not None and not int(person.get("died_day") or 0):
            person["npc_id"] = int(row["id"])
            out.append(person)
    return out


def _alive(conn, person: dict[str, Any]) -> bool:
    from app import world as W

    if int(person.get("died_day") or 0):
        return False
    row = npc_row_of(conn, person)
    return row is None or not W._dead_row(row)


# ---------------------------------------------------------------------------
# The same figure across turns (a settings row, rewound with the turn)
# ---------------------------------------------------------------------------


def load_figures(conn) -> dict[str, Any]:
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (FIGURES_KEY,)).fetchone()
        data = json.loads(str(row[0] or "{}")) if row else {}
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("places", {})
    data.setdefault("seen", {})
    data.setdefault("scene", {})
    return data


def save_figures(conn, data: dict[str, Any]) -> None:
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (FIGURES_KEY, json.dumps(data, ensure_ascii=True, sort_keys=True)),
    )


def figure_place(spot: dict[str, Any] | None) -> str:
    """Where figures are remembered: a plot of a tile ("C45:5494:13837:p1261"), or the tile's streets ("...:s").

    By the census spot, not the place row: the opening's start place and the
    town's row are one street (census run 2: "Thornhallow", then "Larkby").
    Street figures carry their point; a later one matches within BIND_STREET_METRES.
    """
    if not spot:
        return ""
    base = f"{spot.get('city_id')}:{spot.get('cx')}:{spot.get('cy')}"
    return f"{base}:p{int(spot['plot'])}" if spot.get("plot") is not None else f"{base}:s"


def _remember(conn, spot: dict[str, Any], fig: dict[str, Any], person: dict[str, Any], npc_id: int,
              rule: str = "") -> None:
    place = figure_place(spot)
    if not place:
        return
    data = load_figures(conn)
    old = [e for e in data["places"].get(place) or [] if isinstance(e, dict)]
    before = next((e for e in old if str(e.get("cast")) == str(person["id"])), None)
    entries = [e for e in old if e is not before]
    if before is not None and rule == "memory":
        rule = str(before.get("rule") or "")  # the same figure again: how it first came in stays
        fig = {**fig, "name": fig["name"] or str(before.get("name") or ""), "head": fig["head"] or str(before.get("head") or ""),
               "desc": fig["desc"] or list(before.get("desc") or []), "words": fig["words"] or list(before.get("trade") or []),
               "sex": fig["sex"] or str(before.get("sex") or "")}
    point = list(spot["point"]) if spot.get("point") is not None else None
    entries.append({"npc": int(npc_id), "cast": str(person["id"]), "name": fig["name"][:60], "head": fig["head"],
                    "desc": list(fig["desc"])[:6], "trade": list(fig["words"])[:4], "sex": fig["sex"],
                    "turn": _turn_now(conn), "pt": point, "rule": str(rule or "")[:8]})
    data["places"][place] = entries[-FIGURES_PER_PLACE:]
    data["seen"][place] = _turn_now(conn)
    # What the figure was pointed at by is now what the scene has said of this person.
    said = [w for w in list(fig.get("pointer") or []) + list(fig.get("desc") or []) if w not in _SCENE_STOP]
    if said:
        _add_scene(data, place, str(person["id"]), said, _turn_now(conn))
    save_figures(conn, data)


def _same_name(a: str, b: str) -> bool:
    a, b = str(a or "").strip().lower(), str(b or "").strip().lower()
    if not a or not b:
        return False
    return a == b or a.split()[0] == b.split()[0] and len(a.split()[0]) >= 3


def _figures_here(conn, spot: dict[str, Any], tile) -> list[dict[str, Any]]:
    """The remembered figures of this spot: its plot's, or the street's within BIND_STREET_METRES of the player."""
    from app import town_grid as tg

    entries = [e for e in load_figures(conn)["places"].get(figure_place(spot)) or [] if isinstance(e, dict)]
    if spot.get("point") is None:
        return entries
    r = tg.metres_to_tiles(BIND_STREET_METRES, tile.side) if tile is not None else 12
    x, y = (int(v) for v in spot["point"])
    return [e for e in entries if not e.get("pt") or max(abs(int(e["pt"][0]) - x), abs(int(e["pt"][1]) - y)) <= r]


# The player's line pointing back at someone met before ("the man from before", "the same woman").
_BACK_RE = re.compile(r"\b(?:again|from\s+before|from\s+earlier|earlier|same|before)\b", re.I)


def _recall(conn, spot: dict[str, Any], tile, fig: dict[str, Any],
            taken: set[str], *, door_only: bool = False) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The figure bound here in the last few turns that this one is: (entry, census person) or None.

    The same invented name; or the same head noun and a sex that does not
    differ, with no trade word against it and, when both are described, a
    describing word in common; or the player's line refers back to it ("the
    stocky man"); or a figure with no words at all, the one bound here the
    turn before. Most describing words shared first, then the newest.

    A bare person noun (man, woman, lad, figure: ``BARE_HEADS``) says nothing of who: two of them are
    the same figure only by a describing word in common (census run 6, T12: "Reinald Brooke", a man who
    answered a house door, was the opening's unnamed man who carried a load, by the head noun alone). A
    name the model gave to a figure remembered without one is a new figure unless a describing word or
    the line ties them. ``door_only`` (the line knocks at a house): only someone who answered a door here.
    """
    from app import census

    entries = _figures_here(conn, spot, tile)
    said = scene_words(conn, spot)
    line_words = set(_tokens(fig.get("line") or ""))
    turn = _turn_now(conn)
    anonymous = not (fig["name"] or fig["head"] or fig["words"] or fig["desc"])
    best = None
    for e in entries:
        if str(e.get("cast")) in taken:
            continue
        if door_only and str(e.get("rule") or "") != "c":
            continue
        e_sex = str(e.get("sex") or "")
        e_trade = [str(t) for t in (e.get("trade") if isinstance(e.get("trade"), list) else [e.get("trade")]) if t]
        e_desc = set(e.get("desc") or [])
        if fig["sex"] and e_sex and fig["sex"] != e_sex:
            continue
        if fig["words"] and e_trade and not (set(e_trade) & set(fig["words"])):
            continue
        if fig["name"] and e.get("name") and not _same_name(fig["name"], e["name"]):
            continue  # two names the model gave: two people
        if fig["name"] and e.get("name") and _family_differs(fig["name"], str(e["name"])) \
                and not fig["head"] and not fig["desc"] and not fig["words"]:
            # A bare full name with another family name is another person (census run 8, S3, T9: "Brida Hazelrigg",
            # named and nothing more, was recalled as the "Brida Radley" bound before by the first name alone).
            continue
        # What the prose said of that person here counts as describing them ("carries a heavy load").
        e_said = e_desc | said.get(str(e.get("cast")), set())
        overlap = len(set(fig["desc"]) & e_said)
        referred = bool(e.get("head")) and str(e["head"]) in line_words and (
            bool(e_said & line_words) or bool(_BACK_RE.search(fig.get("line") or "")))
        score = None
        if fig["name"] and _same_name(fig["name"], e.get("name") or ""):
            score, matched = 4, ("same name" if str(fig["name"]).lower() == str(e.get("name") or "").lower()
                                 else "same first name")
        elif referred:
            score, matched = 3, "the line refers back"
        elif fig["head"] and fig["head"] == str(e.get("head") or "") and (
                overlap or (fig["head"] not in BARE_HEADS and not fig["name"]
                            and (len(fig["desc"]) < 2 or len(e_desc) < 2))):
            score, matched = 2, "same head noun"
        elif fig["words"] and set(e_trade) & set(fig["words"]):
            score, matched = 1, "same trade word"
        elif anonymous and turn - int(e.get("turn") or 0) <= 1 and (
                not fig["door"] or str(e.get("rule") or "") == "c"):
            score, matched = 0, "no words, bound here last turn"  # at a door: only the one who answered it before
        if score is None or (score <= 2 and fig.get("coming_in")):
            continue  # someone who walks in now is not the one already here, unless named or referred to
        key = (score, overlap, int(e.get("turn") or 0))
        if best is None or key > best[0]:
            best = (key, {**e, "_matched": matched})
    if best is None:
        return None
    person = census.person(conn, str(best[1]["cast"]))
    if person is None or not _alive(conn, person):
        return None
    return best[1], person


def _family_differs(a: str, b: str) -> bool:
    """Two full names whose family (last) words differ."""
    wa, wb = str(a or "").lower().split(), str(b or "").lower().split()
    return len(wa) > 1 and len(wb) > 1 and wa[-1] != wb[-1]


def forget_figures(conn, spot: dict[str, Any] | None, turn: int) -> None:
    """The player is at ``spot`` on ``turn``: a place left more than FIGURES_FORGET_TURNS turns ago is forgotten."""
    data = load_figures(conn)
    if not data["places"] and not data["seen"]:
        return
    here = figure_place(spot)
    if here and here in data["places"]:
        data["seen"][here] = int(turn)
    for place in list(data["places"]):
        if place != here and int(turn) - int(data["seen"].get(place) or 0) > FIGURES_FORGET_TURNS:
            data["places"].pop(place, None)
    for place in list(data["scene"]):
        if place != here and place not in data["places"] and \
                int(turn) - int(data["seen"].get(place) or 0) > FIGURES_FORGET_TURNS:
            data["scene"].pop(place, None)
    data["seen"] = {k: v for k, v in data["seen"].items() if k in data["places"] or k in data["scene"]}
    save_figures(conn, data)


# What the prose has said each handed person here is doing or standing at, kept a few turns
# (census run 3, T1: "Sabine Botfield greets a customer ... from her cart"), so a figure the
# line or the prose points at by those words ("the woman selling from the cart") is that person.
SCENE_TURNS = 3
SCENE_WORDS = 12
_SEGMENT_RE = re.compile(r"[;:]|\s[-–—]\s|\b(?:while|whilst|meanwhile)\b", re.I)


def _scene_segments(text: str, people: dict[str, list[str]]) -> dict[str, list[str]]:
    """cast id -> the words of the prose's clauses about that person (speech left out), in order."""
    out: dict[str, list[str]] = {}
    masked = _SPEECH_RE.sub(" ", _flat(text))
    name_words = {w for forms in people.values() for f in forms for w in _tokens(f)}
    for sentence in _sentences(masked):
        for seg in _SEGMENT_RE.split(sentence):
            hits: list[tuple[int, int, str]] = []
            for cid, forms in people.items():
                for f in forms:
                    hits += [(m.start(), m.end(), cid) for m in _mention_re(f).finditer(seg)]
            hits.sort(key=lambda h: (h[0], -h[1]))
            kept: list[tuple[int, int, str]] = []
            for h in hits:
                if kept and h[0] < kept[-1][1]:
                    continue  # the given name inside the full name
                kept.append(h)
            for k, (a, b, cid) in enumerate(kept):
                start = kept[k - 1][1] if k else 0
                end = kept[k + 1][0] if k + 1 < len(kept) else len(seg)
                words = out.setdefault(cid, [])
                for w in _tokens(seg[start:a] + " " + seg[b:end]):
                    w = re.sub(r"['’]s$", "", w)
                    if len(w) > 2 and w not in _SCENE_STOP and w not in name_words and not _noun_sex(w) \
                            and w not in words:
                        words.append(w)
    return out


def _add_scene(data: dict[str, Any], place: str, cid: str, words: list[str], turn: int) -> None:
    here = data["scene"].setdefault(place, {})
    old = here.get(cid) if isinstance(here.get(cid), dict) else {}
    kept = list(old.get("w") or []) if turn - int(old.get("t") or 0) <= SCENE_TURNS else []
    merged = [w for w in words if w] + [w for w in kept if w not in words]
    here[cid] = {"w": merged[:SCENE_WORDS], "t": int(turn)}


def note_scene(conn, spot: dict[str, Any] | None, narration: str, turn: int) -> None:
    """After a turn: the words the prose gave each census person seated here (``_scene_segments``)."""
    place = figure_place(spot)
    if not place or not str(narration or "").strip():
        return
    people: dict[str, list[str]] = {}
    for row in conn.execute("SELECT name, cast_id FROM npcs WHERE location_id = ? AND COALESCE(cast_id, '') != ''",
                            (int(spot["location_id"]),)).fetchall():
        name = str(row["name"] or "").strip()
        if name:
            first = name.split()[0]
            people[str(row["cast_id"])] = [name] + ([first] if first != name and len(first) >= 3 else [])
    found = _scene_segments(narration, people)
    if not found:
        return
    data = load_figures(conn)
    for cid, words in found.items():
        if words:
            _add_scene(data, place, cid, words, int(turn))
    data["seen"][place] = int(turn)
    save_figures(conn, data)


def scene_words(conn, spot: dict[str, Any] | None) -> dict[str, set[str]]:
    """cast id -> the words the prose has given that person at this spot in the last SCENE_TURNS turns."""
    place = figure_place(spot)
    if not place:
        return {}
    turn = _turn_now(conn)
    here = load_figures(conn)["scene"].get(place) or {}
    return {cid: set(e.get("w") or []) for cid, e in here.items()
            if isinstance(e, dict) and turn - int(e.get("t") or 0) <= SCENE_TURNS}


# ---------------------------------------------------------------------------
# The binder
# ---------------------------------------------------------------------------


def bind_figure(conn, location_id: int, *, role: str = "", kind: str = "", sex: str = "", name: str = "",
                attitude: str = "", source: str = "", summary: str = "", appearance: str = "") -> dict[str, Any] | None:
    """Bind a person the model proposes at ``location_id`` to someone the engine made (the rungs above).

    None: the place is in no census tile (today's rules). Otherwise
    {"bound": npc_id, "rule": rung} (a census person, seated here and held),
    {"outsider": kind} (the caller makes the numbered row), or {"refused": why}.
    The model's proposed name, sex and trade are never written for a census person.
    """
    spot = spot_of(conn, location_id)
    if spot is None:
        return None
    fig = read_figure(conn, role=role, kind=kind, sex=sex, name=name, summary=summary, appearance=appearance,
                      source=source)
    words = fig["words"]
    label = name or role or kind or (" ".join(fig["desc"] + [fig["head"]]).strip()) or "figure"
    hostile = bool(set(words) & HOSTILE_WORDS) or str(attitude or "").strip().lower() == "hostile"
    creature = _is_creature(conn, kind) and not words_match_trades(conn, spot, words)
    if hostile or creature:
        out_kind = kind or (words[-1] if words else "stranger")
        _report()["outsiders"].append(f"{out_kind} ({'creature' if creature else 'hostile'})")
        turn_ledger.note("census", "figure_outsider", rule="e", figure=str(label)[:60], words=words[:6], sex=fig["sex"],
                         why="a creature" if creature else "a hostile")
        return {"outsider": out_kind, "named": False, "sex": fig["sex"]}
    here = int(spot["location_id"])
    binds = _turn_binds(conn)
    key = (fig["name"].lower() if fig["name"] else
           "|".join([fig["head"], ",".join(sorted(fig["desc"])), ",".join(words), fig["sex"]]))
    if key in binds["figures"]:
        npc_id = int(binds["figures"][key])
        if conn.execute("SELECT 1 FROM npcs WHERE id = ?", (npc_id,)).fetchone():
            return {"bound": npc_id, "rule": "same_figure"}
    taken: set[str] = binds["taken"]
    role_kinds = _role_kinds(conn, words, role)
    tile = _tile_map(conn, spot)
    plot = _faced_plot(conn, spot)
    considered: set[str] = set()

    def workplace_kind(person: dict[str, Any]) -> str:
        if tile is None or person.get("workplace") is None:
            return ""
        return str(tile.kind.get(int(person["workplace"]), ""))

    def fits(person: dict[str, Any], *, trade: bool = False, age: bool = True, family: bool = True,
             by_name: bool = False) -> bool:
        """Sex (never the other one), age word (or no child for an adult figure), not taken; the trade when asked.

        A child word ("boy", "girl", "lad") needs a child or a young person at every rung but a
        census name the model wrote (``by_name``); other age words are soft where ``age`` is off.
        """
        pid = str(person["id"])
        considered.add(pid)
        if pid in taken or not _sex_fits(person, fig["sex"]):
            return False
        if age and not _age_fits(person, fig["age"]):
            return False
        band = str(person.get("age_band") or "")
        if not age and fig["age"] != "child" and band == "child":
            return False
        if fig.get("child_word") and not by_name and band and band not in CHILD_BANDS:
            return False
        if fig.get("years") is not None and int(fig["years"]) < CHILD_UNDER_YEARS and not by_name and band \
                and band != "child":
            return False  # "about ten years old" is a child, not a young bailiff (census run 6, T9)
        return not trade or _trade_fits(person, words, role_kinds, workplace_kind(person), family=family)

    def done(person: dict[str, Any], rule: str, matched: str = "") -> dict[str, Any] | None:
        if not _alive(conn, person):
            return None
        npc_id = seat(conn, person, here)
        if not npc_id:
            return None
        _hold(conn, person, here, spot)
        taken.add(str(person["id"]))
        binds["figures"][key] = npc_id
        if fig["head"] and fig["head"] not in binds.setdefault("heads", {}):
            binds["heads"][fig["head"]] = {"npc": int(npc_id), "desc": list(fig["desc"])}
        _report()["bound"].append(f"{label} -> {person['name']} ({source})")
        if rule in SURE_RULES and len(considered) == 1:
            # The prose put the figure at a venue whose one person there now is them: the engine's own records
            # say who (a-101 T1, "Elric, the shopkeeper of Silver Fiddle Chandler"; name_repair reads it).
            _report().setdefault("sure", []).append(str(label))
        turn_ledger.note("census", "figure_bound", rule=rule, figure=str(label)[:60], words=words[:6],
                         head=fig["head"], desc=fig["desc"][:6], sex=fig["sex"], sex_from=fig["sex_from"],
                         age=fig["age"], person=str(person["name"]), person_sex=str(person.get("sex") or ""),
                         person_trade=str(person.get("trade") or ""), candidates=len(considered), source=source,
                         pointer=fig["pointer"][:6], families=sorted(fig["fams"])[:4],
                         **({"matched": matched} if matched else {}))
        if words and not _trade_fits(person, words, role_kinds, workplace_kind(person)):
            turn_ledger.note("census", "bound_trade_differs", figure=str(label)[:60], figure_trade=" ".join(words)[:40],
                             person=str(person["name"]), person_trade=str(person.get("trade") or role_of(person)))
        try:
            _remember(conn, spot, fig, person, npc_id, "c" if rule.endswith("c") else rule)
        except Exception as exc:
            turn_ledger.note("census", "figure_memory_failed", error=f"{type(exc).__name__}: {exc}"[:160])
        return {"bound": npc_id, "rule": rule}

    def first(pool: Iterable[dict[str, Any]], rule: str, *, other_figures: bool = True, **kw) -> dict[str, Any] | None:
        for person in pool:
            if not other_figures and str(person["id"]) in remembered:
                continue  # someone else the story has shown here: not "anyone"
            if fits(person, **kw):
                got = done(person, rule)
                if got:
                    return got
        return None

    coming_in = bool(_COMING_IN_RE.search(fig["cue"])) or bool(
        set(_tokens(" ".join([fig["role"], fig["kind"], fig["head"]]))) & _VISITOR_WORDS)
    fig["coming_in"] = coming_in
    # One figure of a bare person noun this turn: "lad" from the figure reader is the lad the op named
    # (census run 6, T9: "Ambrose", a young lad, bound, and the unnamed "lad" filed again as "Lad 1").
    heads = binds.setdefault("heads", {})
    same_head = heads.get(fig["head"]) if not fig["name"] and fig["head"] in BARE_HEADS | CHILD_WORDS else None
    if isinstance(same_head, dict) and (not fig["desc"] or set(fig["desc"]) & set(same_head.get("desc") or [])):
        if same_head.get("refused"):
            return {"refused": str(same_head["refused"])}
        if conn.execute("SELECT 1 FROM npcs WHERE id = ?", (int(same_head.get("npc") or 0),)).fetchone():
            return {"bound": int(same_head["npc"]), "rule": "same_figure"}
    # The one the engine picked before the draft for the line's unspecified address (pick_addressed, census run 8 S2):
    # the figure the prose brings in for that address is them, before memory or anyone in view. Not a figure with a
    # name someone on record wears, a venue's own worker for a patron, or someone whose work the figure contradicts.
    picked = picked_this_turn()
    if picked and picked.get("outsider") and int(picked.get("npc") or 0) and str(picked.get("kind") or "") == "patron" \
            and fig["head"] not in VENUE_ROLE_HEADS \
            and not (fig["name"] and conn.execute(
                "SELECT 1 FROM npcs WHERE name = ? COLLATE NOCASE AND id != ?", (fig["name"], int(picked["npc"]))).fetchone()):
        # The outsider the engine made for "a patron" with nobody else in (census run 9, U1): the figure the prose
        # brings in for that address is them (a patron at the bar too: they are no staff); the model's name for
        # them is swapped for theirs.
        row = conn.execute("SELECT * FROM npcs WHERE id = ?", (int(picked["npc"]),)).fetchone()
        fig_sex = fig["sex"]
        if not fig_sex and picked.get("fresh"):
            # The figure's own words give no sex (a "patron" of "two patrons converse"), but the one the prose has
            # answering does: every he or she outside the quotes is the same (census run 11, T18: "a man finishes
            # his meal ... He looks over at you" for the outsider made a woman before the draft).
            fig_sex = _prose_all_sex(_turn_text()[0])
        shown = {"female": "she", "male": "he"}.get(fig_sex, "")
        if row is not None and shown and str(row["pronouns"] or "") not in ("", shown) and picked.get("fresh"):
            # Made this turn and never yet shown to the player: the prose's sex is theirs, with a name for it.
            renamed = outsider_name(conn, spot, fig_sex,
                                    int(row["location_id"] or 0), _turn_now(conn), "sex", fig_sex)
            if renamed:
                conn.execute("UPDATE npcs SET name = ?, pronouns = ? WHERE id = ?", (renamed, shown, int(row["id"])))
                turn_ledger.note("census", "outsider_sex_from_prose", was=str(row["name"]), name=renamed, sex=fig_sex,
                                 sex_from="figure" if fig["sex"] else "prose_all")
                # The name handed before the draft (and any naming line the engine put in) becomes the new one.
                _report()["bound"].append(f"{row['name']} -> {renamed} (sex)")
                row = conn.execute("SELECT * FROM npcs WHERE id = ?", (int(row["id"]),)).fetchone()
        if row is not None and not int(row["dead"] or 0) and (not shown or str(row["pronouns"] or "") in ("", shown)):
            npc_id = int(row["id"])
            binds["figures"][key] = npc_id
            if name and name.strip().lower() != str(row["name"]).lower():
                _report()["bound"].append(f"{name.strip()} -> {row['name']} ({source})")
            trade = str(role or "").strip() or " ".join(words)
            from app.turn_dsl import contract_labels

            labels = {w.upper() for w in contract_labels()}
            if trade and all(w.upper() in labels for w in re.findall(r"[A-Za-z_]+", trade)):
                # An op's field word ("loc", "role") is no trade (census run 10, T96: the outsider became a "loc").
                turn_ledger.note("census", "outsider_trade_not_a_label", word=trade[:40], person=str(row["name"]))
                trade = ""
            if trade and set(_tokens(trade)) <= _VISITOR_WORDS:
                # "patron", "guest", "customer" say what they are at this place, not their work: the outsider stays a
                # traveller (census run 11, T18: Wilmot Tolley's row became role "patron").
                turn_ledger.note("census", "outsider_trade_not_a_visit", word=trade[:40], person=str(row["name"]))
                trade = ""
            if trade and str(row["role"] or "") == OUTSIDER_ROLE:
                conn.execute("UPDATE npcs SET role = ? WHERE id = ?", (trade[:80], npc_id))
            turn_ledger.note("census", "figure_bound", rule="picked", figure=str(label)[:60], words=words[:6],
                             person=str(row["name"]), outsider=True, source=source, sex=fig["sex"])
            return {"bound": npc_id, "rule": "picked"}
    if picked and str(picked.get("cast") or "") not in taken and not picked.get("outsider") and not (
            fig["name"] and conn.execute("SELECT 1 FROM npcs WHERE name = ? COLLATE NOCASE", (fig["name"],)).fetchone()):
        from app import census as _census

        person = _census.person(conn, str(picked["cast"]))
        kind_ok = {
            "knock": bool(fig["door"]) or source == "knock",
            "patron": fig["head"] not in VENUE_ROLE_HEADS and not _COUNTER_RE.search(fig["cue"] or ""),
            "street": True,
        }.get(str(picked.get("kind") or ""), False)
        if person is not None and kind_ok and fits(person, age=False) \
                and not _contradicts(person, fig, role_kinds, workplace_kind(person)):
            got = done(person, "picked")
            if got:
                return got
    # A knock at a house is answered by its household (rung house_c) before anyone remembered here, unless
    # that one answered a door here before (census run 6, T12: the answer was the opening's man by memory).
    houses = _houses_knocked(spot, tile, plot, fig["line"])
    # The same figure as before here.
    recalled = _recall(conn, spot, tile, fig, taken, door_only=bool(houses))
    if recalled is not None:
        considered.add(str(recalled[1]["id"]))
        got = done(recalled[1], "memory", str(recalled[0].get("_matched") or "")) \
            if _sex_fits(recalled[1], fig["sex"]) else None
        if got:
            return got
    remembered = {str(e.get("cast")) for e in _figures_here(conn, spot, tile)}
    minute = _minute(conn)
    handed = _handed_people(conn, here)
    handed_ids = {str(p["id"]) for p in handed}
    in_view: list[dict[str, Any]] = []
    seen_ids = set(handed_ids)
    for p in _order(conn, people_at(conn, spot, minute), spot) + _order(conn, passing_near(conn, spot, minute), spot):
        # Asleep in their own house is not in view (they belong to it: rung c).
        if str(p["id"]) not in seen_ids and p.get("doing") != "sleeping":
            seen_ids.add(str(p["id"]))
            in_view.append(p)
    belongs = _belonging(conn, spot, plot, minute)
    street = _street_trade(conn, spot, tile, plot, words, role_kinds, minute, seen_ids) if words else ([], [])
    # A name the model wrote that is a census person's own: them, if they could be here.
    if fig["name"]:
        wanted = fig["name"].strip().lower()
        for rule, pool in (("name_a", handed), ("name_b", in_view), ("name_c", belongs),
                           ("name_d", street[0] + street[1])):
            match = [p for p in pool if str(p.get("name") or "").strip().lower() == wanted]
            got = first(match, rule, age=False, by_name=True)
            if got:
                return got
    if fig["outsider"]:
        out_kind = (words[-1] if words else "") or "traveller"
        _report()["outsiders"].append(f"{out_kind} (from away)")
        turn_ledger.note("census", "figure_outsider", rule="e", figure=str(label)[:60], words=words[:6], sex=fig["sex"],
                         why="a role only someone from away has" if set(words) & OUTSIDER_WORDS else "the prose has them from away")
        return {"outsider": out_kind, "named": True, "sex": fig["sex"], "trade": " ".join(words)}
    # A figure the prose places at a named venue that is not the plot the player is at or faces is of
    # THAT venue (census run 6, T5: "Finn", the Red Thimble's keeper at its door, was bound to the smith
    # whose forge the player's save still stood at). Closed with nobody there: left unbound.
    elsewhere = _venue_placed(conn, spot, tile, plot, fig, houses=bool(houses))
    if elsewhere is not None:
        n, venue_name, open_now = elsewhere
        now_there = [p for p in day_plan_who_is_at(conn, spot, n, _minute(conn)) if _alive(conn, p)]
        staff = sorted([p for p in now_there if p.get("workplace") is not None and int(p["workplace"]) == n],
                       key=lambda p: (0 if p.get("role") == "keeper" else 1, str(p["id"])))
        home = [p for p in now_there if p not in staff and p.get("home") is not None and int(p["home"]) == n
                and p.get("age_band") != "child"] if fig["door"] else []
        got = first(staff + home, "venue") or first(staff + home, "venue", age=False)
        if got:
            return got
        if not now_there:
            why = f"venue closed, nobody there ({venue_name})" if not open_now else f"nobody at {venue_name} now"
        else:
            why = f"nobody at {venue_name} fits {role or kind or label!r}"
        _report()["refused"].append(f"{name or role or kind or label} ({source})")
        if fig["head"] and fig["head"] not in heads:
            heads[fig["head"]] = {"refused": why, "desc": list(fig["desc"])}
        turn_ledger.note("census", "figure_refused", name=str(name or "")[:60], role=str(role or "")[:60],
                         kind=str(kind or "")[:40], place=int(location_id), why=why, source=source, sex=fig["sex"],
                         venue=venue_name, venue_plot=int(n), candidates=len(considered))
        return {"refused": why}
    # Inside a venue (or at its door, with the prose at its counter): who works the counter is
    # its keeper or staff (census run 3, T4: "The counter is staffed by an older woman", "Petronel,
    # cook", in the bakery, was bound to a tavern keeper down the street).
    venue = _venue_here(conn, spot, tile, plot)
    # The player's line knocks at a house that is not the plot they face (census run 5, F7: "I walk
    # down a side street to a small house and knock on its door" from inside the tailor's): whoever
    # answers is of a household of the house plots nearest the player (rung c, nearest first).
    if houses:
        venue = None
    at_counter = bool(_COUNTER_RE.search(fig["cue"]))
    # A figure named by a venue role (keeper, innkeeper, barmaid, server, host ...) of this
    # venue's work, at its door or inside, is its keeper or staff (census run 5, H3: "Nell",
    # "familiar keeper", at the inn's door; a "keeper" of other work is not this venue's).
    venue_role = bool(venue) and fig["head"] in VENUE_ROLE_HEADS and (
        bool(fig["fams"] & venue["fams"])
        or (not fig["fams"] and (set(words) - VENUE_ROLE_HEADS - GENERIC_WORK_WORDS) <= venue["words"]))
    if venue and not coming_in and (venue["inside"] or at_counter or venue_role) and (
            at_counter or venue_role or (venue["inside"] and _GREETS_RE.search(fig["cue"]))
            or fig["fams"] & venue["fams"] or set(words) & venue["words"]):
        staff = _venue_staff(conn, handed, plot, minute)
        got = first(staff, "v") or first(staff, "v", age=False)
        if got:
            return got
    if venue and venue["inside"] and coming_in:
        # Someone who comes in is none of those already working inside.
        inside = {str(p["id"]) for p in _venue_staff(conn, handed, plot, minute)}
        handed = [p for p in handed if str(p["id"]) not in inside]
        in_view = [p for p in in_view if str(p["id"]) not in inside]
        belongs = [p for p in belongs if str(p["id"]) not in inside]
    scene = scene_words(conn, spot)
    c_first = fig["door"] and (plot is not None or bool(houses))
    order: list[str] = []
    if c_first:
        order.append("c")
    # The same trade word (or what the scene said of them) before the same kind of work in another word.
    order += ["a", "b", "a_family", "b_family"] if (words or fig["fams"]) else ["a", "b"]
    if not c_first:
        order.append("c")
    if words and not (venue and venue["inside"] and not coming_in):
        order += ["d", "d_family"]  # inside a venue, someone from another plot only when the prose brings them in
    for rung in order:
        got = None
        if rung in ("a", "a_family"):
            got = _by_scene_and_trade(handed, fig, scene, role_kinds, workplace_kind, fits, done,
                                      family=rung == "a_family")
        elif rung == "b":
            got = first(in_view, "b", trade=bool(words), other_figures=bool(words), family=False)
        elif rung == "b_family":
            got = first(in_view, "b", trade=True, family=True) if words else None
        elif rung == "d":
            got = first(street[0], "d") or first(street[1], "d_tile")
        elif rung == "d_family":
            wide = _street_trade(conn, spot, tile, plot, words, role_kinds, minute, seen_ids, family=True)
            got = first(wide[0], "d") or first(wide[1], "d_tile")
        elif rung == "c" and houses:
            for n in houses:
                household = _belonging(conn, spot, n, minute)
                got = first(household, "house_c")
                if got:
                    break
        elif rung == "c":
            ranked = belongs
            if words:
                plot_kind = str(tile.kind.get(int(plot), "")) if tile is not None and plot is not None else ""
                trade_ok = [p for p in belongs if fits(p, trade=True)]
                rest = [p for p in belongs if p not in trade_ok]
                ranked = trade_ok + (rest if (fig["door"] or plot_kind in role_kinds) else [])
            got = first(ranked, "c")
        if got:
            return got
    if words and str(spot.get("kind") or "") in OUTSIDER_KINDS:
        out_kind = words[-1] or "traveller"
        _report()["outsiders"].append(f"{out_kind} (outsider place)")
        turn_ledger.note("census", "figure_outsider", rule="e", figure=str(label)[:60], words=words[:6], sex=fig["sex"],
                         why="nobody of that trade here, and strangers come through this place")
        return {"outsider": out_kind, "named": True, "sex": fig["sex"], "trade": " ".join(words)}
    # Anyone in view: those not yet handed first (others_here, nearest), then the handed; never
    # someone whose own work the figure's words contradict (census run 3, T2: "a wandering
    # herb-woman ... dealing in potions and poisons" made of the baker working in her bakery).
    contradicted: list[str] = []

    def free(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for p in pool:
            if _contradicts(p, fig, role_kinds, workplace_kind(p)):
                if _sex_fits(p, fig["sex"]) and str(p["id"]) not in taken:
                    contradicted.append(f"{p['name']} ({p.get('trade') or role_of(p)})")
                continue
            out.append(p)
        return out

    got = first(free(in_view) + free(handed), "f", age=False, other_figures=False)
    if got:
        return got
    why = (f"nobody here fits {role or kind or label!r}" + (f" ({fig['sex']})" if fig["sex"] else "")
           + ("" if considered else ": nobody is here"))
    if contradicted:
        why = f"only people whose own work {' '.join(words)!r} contradicts are here"
    elif fig.get("child_word") and considered:
        # Rung f no longer makes a grown person of a child (census run 5, F3: "Giles", a boy, bound to
        # an older water carrier): the figure is left unbound.
        why = f"a child figure ({fig['child_word']!r}) and no child or young person here fits"
    _report()["refused"].append(f"{name or role or kind or label} ({source})")
    if fig["head"] and fig["head"] not in heads:
        heads[fig["head"]] = {"refused": why, "desc": list(fig["desc"])}
    turn_ledger.note("census", "figure_refused", name=str(name or "")[:60], role=str(role or "")[:60],
                     kind=str(kind or "")[:40], place=int(location_id), why=why, source=source, sex=fig["sex"],
                     sex_from=fig["sex_from"], age=fig["age"], words=words[:6], candidates=len(considered),
                     contradicted=contradicted[:6], child_word=fig.get("child_word") or "")
    return {"refused": why}


def day_plan_who_is_at(conn, spot: dict[str, Any], n: int, minute: int) -> list[dict[str, Any]]:
    """The census people at plot ``n`` of the spot's tile now, by their day (day_plan.who_is_at)."""
    from app import day_plan

    try:
        return _fresh_npc_ids(conn, day_plan.who_is_at(conn, spot["city_id"], spot["cx"], spot["cy"], int(n), int(minute)))
    except Exception:
        return []


def _plot_names(conn, plot: dict[str, Any]) -> list[str]:
    """A grid plot's names: its grid name, the filed row's name and that row's aliases."""
    names = [str(plot.get("name") or "")]
    try:
        for row in conn.execute("SELECT code, name FROM locations WHERE plot_id = ?", (str(plot.get("id") or ""),)):
            names.append(str(row["name"] or ""))
            names += [str(r[0] or "") for r in conn.execute(
                "SELECT alias FROM aliases WHERE entity_type = 'location' AND entity_code = ?", (str(row["code"] or ""),))]
    except Exception:
        pass
    return [n for n in names if n.strip()]


def _names_in(text_tokens: str, name: str, town: set[str]) -> bool:
    """The text (``_name_tokens`` joined, padded) holds the venue's name, or its distinctive words in order."""
    full = " ".join(_name_tokens(name))
    bare = re.sub(r"^the ", "", full)
    distinct = " ".join(t for t in _name_tokens(name) if t in venue_name_words(name, town))
    return any(form and f" {form} " in text_tokens for form in (full, bare, distinct))


def _venue_placed(conn, spot: dict[str, Any], tile, plot: int | None, fig: dict[str, Any], *,
                  houses: bool = False) -> tuple[int, str, bool] | None:
    """(plot n, its name, open now) of a named venue of this tile the figure is placed at, when that is not
    the plot the player is at or faces; else None.

    The figure is the venue's own kind (a venue role head, at its door or counter, the venue's kind of work)
    and its own sentences name the venue, or, for a role or door figure, the player's line does ("I knock at
    the Red Thimble's door"). The venue is filed (a place row on its plot) or its name is one the player has
    read. Two venues named: None (a guess).
    """
    from app import town_grid as tg
    from app import town_moves as tm

    if tile is None or houses or fig.get("coming_in"):
        return None
    role_like = fig["head"] in VENUE_ROLE_HEADS or fig["door"] or bool(_COUNTER_RE.search(fig["cue"]))
    if not role_like and not fig["fams"]:
        return None
    town = _town_words(conn, int(spot.get("location_id") or 0)) if spot.get("plot") is None else set()
    try:
        chart = tm.world_chart(conn)
        city_id = str(spot["city_id"])
        realized = tm._realized_rows(conn, city_id)
        know = tm._Knowledge(conn, chart, tile.town, realized=realized, claimed=tm._claimed_plots(conn, city_id))
    except Exception:
        return None
    if not town:
        settle = conn.execute("SELECT parent_id FROM locations WHERE id = ?", (int(spot.get("location_id") or 0),)).fetchone()
        town = _town_words(conn, int(settle[0] or 0) if settle else 0)
    texts = [fig["cue"]] + ([fig["line"]] if role_like else [])
    for text in texts:
        tokens = f" {' '.join(_name_tokens(text))} "
        if not tokens.strip():
            continue
        found: dict[int, str] = {}
        for n, p in tile.plots.items():
            if not p.get("vk") or not p.get("name"):
                continue
            names = _plot_names(conn, p)
            if not any(_names_in(tokens, nm, town) for nm in names):
                continue
            if str(p.get("id") or "") not in realized and not know.name_known(p):
                continue
            found[int(n)] = str(p.get("name") or names[0])
        if len(found) > 1:
            return None
        if found:
            n, name = next(iter(found.items()))
            if plot is not None and int(plot) == n:
                return None  # the venue the player is at: the rules below
            venue = _venue_here(conn, {**spot, "plot": n}, tile, n) or {"fams": set(), "words": set()}
            if not role_like and not (fig["fams"] & venue["fams"]):
                return None
            if fig["fams"] and venue["fams"] and not (fig["fams"] & venue["fams"]) and fig["head"] not in VENUE_ROLE_HEADS:
                return None  # a smith named beside the tavern is no tavern hand
            try:
                open_now = tm._open_at(tile.plots[n], tm._world_minute(conn))
            except Exception:
                open_now = True
            return n, name, bool(open_now)
    return None


def _venue_here(conn, spot: dict[str, Any], tile, plot: int | None) -> dict[str, Any] | None:
    """The venue the player is in (or at the door of): {"kind", "inside", "fams", "words"}; None elsewhere.

    ``fams`` and ``words`` are its work: the keeper's and staff's trades app/cast.py gives the kind.
    """
    from app import cast, venues

    if plot is None or tile is None:
        return None
    kind = str(tile.kind.get(int(plot), "") or "")
    if not kind or (kind not in venues.VENUE_KINDS and kind not in cast.WORKPLACE_PLOT_KINDS):
        return None
    era = _era(conn)
    trades = [cast.keeper_trade(kind, era)] + list(cast.staff_trades(kind, era))
    words = {w for t in trades if t for w in _words(t)} | set(_words(kind.replace("_", " ")))
    return {"kind": kind, "inside": spot.get("plot") is not None, "fams": trade_families(words), "words": words}


def _venue_staff(conn, handed: list[dict[str, Any]], plot: int | None, minute: int) -> list[dict[str, Any]]:
    """Who works this plot: the handed first, then the rest of its keeper and staff, also when held with the player."""
    from app import census, day_plan

    if plot is None:
        return []
    works = [p for p in handed if p.get("workplace") is not None and int(p["workplace"]) == int(plot)]
    seen = {str(p["id"]) for p in works}
    spot = spot_of(conn)
    if spot is None:
        return works
    away = day_plan._away(conn)
    now = int(minute)
    rest = []
    for p in census.people_of_plot(conn, spot["city_id"], spot["cx"], spot["cy"], int(plot)):
        if str(p["id"]) in seen or p.get("workplace") is None or int(p["workplace"]) != int(plot) or not _alive(conn, p):
            continue
        entry = away.get(str(p["id"])) if isinstance(away.get(str(p["id"])), dict) else None
        if entry and (int(entry.get("until") or 0) <= 0 or int(entry["until"]) > now) \
                and not str(entry.get("where") or "").startswith("with the player"):
            continue  # away on the story's business, not with the player
        rest.append(p)
    rest.sort(key=lambda p: (0 if p.get("role") == "keeper" else 1, str(p["id"])))
    return works + rest


def _by_scene_and_trade(handed: list[dict[str, Any]], fig: dict[str, Any], scene: dict[str, set[str]],
                        role_kinds: set[str], workplace_kind, fits, done, *, family: bool = False) -> dict[str, Any] | None:
    """Rung a: the handed person the figure's words and the scene point at, best first.

    Trade word 2, their workplace's kind 1, each word the prose gave them in the
    last turns that the line or the prose points at the figure by 2 ("the woman
    selling from the cart" and "Sabine ... greets a customer ... from her cart");
    with ``family`` (after rung b's same trade word), the same kind of work
    (TRADE_FAMILIES, the figure's words and the line's) 1. Ties go to the order handed.

    A person whose own work is of another family than the figure's (a smith for a
    barmaid), with no trade word or workplace kind of theirs in the figure's words, is
    taken only when the scene points at them strongly: two shared scene words, a score of
    4 or more (census run 5, H3). A role word alone ("keeper") is no shared trade word
    unless the figure is named by it alone (``shares_work``).
    """
    words = fig["words"]
    pointer = {w for w in fig["pointer"] if not trade_families([w])}
    best = None
    for i, p in enumerate(handed):
        if not fits(p, age=True):
            continue
        mine = set(_words(p.get("trade") or "")) | set(_words(p.get("role") or ""))
        wk = workplace_kind(p)
        trade_hit = shares_work(mine, words)
        kind_hit = bool(wk and wk in role_kinds)
        pointed = len(pointer & scene.get(str(p["id"]), set()))
        own_fams = _person_families(p)
        if fig["fams"] and own_fams and not (fig["fams"] & own_fams) and not trade_hit and not kind_hit \
                and pointed < 2:
            continue
        strict = 2 * trade_hit + kind_hit + 2 * pointed
        score = strict + (bool(fig["fams"] & own_fams) if family else 0)
        if score and (best is None or score > best[0]):
            best = (score, i, p)
    if best is None:
        return None
    return done(best[2], "a")


def _hold(conn, person: dict[str, Any], here: int, spot: dict[str, Any] | None = None) -> None:
    """A bound person stays with the player a while at this spot: out of their day (day_plan's elsewhere), seated here.

    The hold carries the spot (``spot_key``): it ends when the player leaves it
    (``end_holds_left_behind``), else after BOUND_HOLD_MINUTES.
    """
    from app import day_plan

    try:
        day_plan.mark_elsewhere(conn, str(person["id"]), f"with the player at {int(here)}",
                                until=_minute(conn) + BOUND_HOLD_MINUTES, at=spot_key(spot))
    except Exception as exc:
        turn_ledger.note("census", "bound_hold_failed", error=f"{type(exc).__name__}: {exc}"[:160])


def _belonging(conn, spot: dict[str, Any], plot: int | None, minute: int) -> list[dict[str, Any]]:
    """Who belongs to this plot, wherever their day has them: keeper, staff, then the household (adults first)."""
    from app import census, day_plan

    if plot is None:
        return []
    away = day_plan.away_ids(conn, minute)
    folk = [p for p in census.people_of_plot(conn, spot["city_id"], spot["cx"], spot["cy"], int(plot))
            if str(p["id"]) not in away and _alive(conn, p)]

    def rank(p: dict[str, Any]) -> tuple:
        works = p.get("workplace") is not None and int(p["workplace"]) == int(plot)
        lives = p.get("home") is not None and int(p["home"]) == int(plot)
        r = 0 if works and p.get("role") == "keeper" else 1 if works else 2 if lives and p.get("age_band") != "child" else 3
        return r, str(p["id"])

    return sorted(folk, key=rank)


# A knock or a call at a house (census run 5, F7). The house words are lower case only, so a venue
# called "... House" is not one; "alehouse" and "bathhouse" are one word and do not match.
_KNOCK_RE = re.compile(
    r"\b(?:knock\w*|rap(?:s|ped|ping)?|bang(?:s|ed|ing)?\s+on|pound(?:s|ed|ing)?\s+on|hammer(?:s|ed|ing)?\s+on|"
    r"call(?:s|ed|ing)?\s+at)\b", re.I)
_HOUSE_WORD_RE = re.compile(r"\b(?:house|houses|home|cottage|dwelling|hovel|hut|homestead|residence)\b")
# The prose has someone come to the door.
_ANSWER_RE = re.compile(
    r"\b(?:doors?|gates?)\b[^.!?]{0,40}?\b(?:opens?|opened|creaks?|creaked|swings?|swung|cracks?|cracked|unbolt\w*)\b|"
    r"\banswer\w*\b|\bopens?\s+the\s+(?:door|gate)\b|\bcomes?\s+to\s+the\s+(?:door|gate)\b|\ba\s+voice\b|"
    # "You knock on the wooden front gate ... A tall woman ... opens it." (census run 7, T12)
    r"\bopens?\s+it\b", re.I)
# Someone giving their own name in their own words: "I am Elias Hobb", "my name is X".
_SELF_INTRO_RE = re.compile(
    r"(?:\bI\s+am|\bI['’]m|\b[Mm]y\s+name\s+is|\b[Mm]y\s+name['’]s|\b[Nn]ame['’]s|\b[Cc]all\s+me)\s+"
    r"(?P<name>[A-Z][a-z’'-]{2,}(?:\s+[A-Z][a-z’'-]{2,})?)")
HOUSES_TRIED = 8


def knocks_at_house(line: str) -> bool:
    """The player's line knocks or calls at a house (a lower-case house word and a knock)."""
    text = _flat(line)
    return bool(_KNOCK_RE.search(text) and _HOUSE_WORD_RE.search(text))


# Where a knocked door plainly is outside the building the player is in.
_OUTSIDE_MARK_RE = re.compile(
    r"\b(?:nearby|near\s+by|next\s+door|across\s+the\s+(?:street|road|way|lane|square)|down\s+the\s+(?:street|road|lane)|"
    r"neighbou?r\w*|outside)\b", re.I)
_DOOR_WORD_RE = re.compile(r"\b(?:door|doors|gate|gates)\b", re.I)


def knocks_outside(line: str, inside_kind: str = "") -> bool:
    """The line knocks or calls at a house or door outside the building the player is in (census run 7, T12:
    "I knock on the door of a house nearby" from inside the forge left the player at the anvil).

    A house knocked at while the player is in a building that is no house, or a house or door marked as
    nearby, next door, across the street or a neighbour's.
    """
    from app import cast

    text = _flat(line)
    if not _KNOCK_RE.search(text):
        return False
    house = bool(_HOUSE_WORD_RE.search(text))
    if house and str(inside_kind or "") not in cast.HOUSE_PLOT_KINDS:
        return True
    return bool((house or _DOOR_WORD_RE.search(text)) and _OUTSIDE_MARK_RE.search(text))


def _houses_knocked(spot: dict[str, Any], tile, plot: int | None, line: str) -> list[int]:
    """The house plots nearest the player, nearest first, when the line knocks at a house that is not the plot faced.

    From the street point, or the front of the plot the player is in or faces;
    ties by plot number (deterministic). A player already at a house's door
    (the faced plot is a house) gets []: rung c reads that plot as it is.
    """
    from app import cast

    if tile is None or not knocks_at_house(line):
        return []
    if plot is not None and str((tile.plots.get(int(plot)) or {}).get("k") or "") in cast.HOUSE_PLOT_KINDS:
        return []
    centre = _centre(tile, spot, plot)
    if centre is None:
        return []
    found = [n for n, p in tile.plots.items()
             if str(p.get("k") or "") in cast.HOUSE_PLOT_KINDS and n in tile.front and n != plot]
    found.sort(key=lambda n: (_cheb(tile, centre, tile.front[n]), n))
    return found[:HOUSES_TRIED]


def bind_knock_answer(conn, player_line: str, narration: str) -> dict[str, Any] | None:
    """A knock at a house the prose has answered, with nobody bound this turn: the one who answers is bound (rung c).

    Census run 5, F7 (T72 of the findings): "I walk down a side street to a small
    house and knock on its door"; the prose had "an old man" open it, "I am Elias
    Hobb", and no op reached the binder (the walk was not made, so the people met
    after the player left were not filed). The figure is read from the prose (the
    a/an figure it brings in, its describing words, a name said as their own) and
    bound like any other (``bind_figure``, source "knock"); the bind is in the
    turn's report, so ``name_repair.swap_bound`` puts the person's name in for the
    invented one. Nothing is filed when the prose has nobody answer.
    """
    if not active() or not knocks_at_house(player_line) or bound_this_turn():
        return None
    row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    here = int(row[0] or 0) if row else 0
    if not here or spot_of(conn, here) is None:
        return None
    text = _flat(narration)
    if not _ANSWER_RE.search(text):
        return None
    intro = _introduced_figures(text)
    m = _SELF_INTRO_RE.search(text)
    name = m.group("name").strip() if m else ""
    known = {str(r[0] or "").strip().lower() for r in conn.execute("SELECT name FROM npcs WHERE location_id = ?", (here,))}
    player = conn.execute("SELECT name FROM player WHERE id = 1").fetchone()
    if name and (name.lower() in known or (player and name.lower() == str(player[0] or "").strip().lower())):
        name = ""
    if not intro and not name:
        return None
    head, desc, sex, _sentence = intro[0] if intro else ("", [], "", "")
    return bind_figure(conn, here, name=name, kind=head, sex=sex, source="knock", appearance=" ".join(desc))


# ---------------------------------------------------------------------------
# Who answers a line said to someone not yet singled out (census run 8, S2)
# ---------------------------------------------------------------------------
#
# Census run 8: T11 "I knock on the door of a house nearby and ask whoever answers their name." had the baker open a
# house door; T18 in the tavern "I turn to a patron and ask their name and trade." had the keeper answer as "a gruff
# man"; T7 "I step out onto the street and ask the first person I see their name and trade." was bound afterwards by
# luck. The narrator was handed nobody in particular, so it reused whoever it knew. Before the draft the engine picks
# that person (deterministic), seats and holds them, and hands them as the one the player speaks to.

_TALK_TO_RE = re.compile(
    r"\b(?:ask\w*|greet\w*|talk\w*|speak\w*|say|says|said|tell\w*|turn(?:s|ed)?\s+to|approach\w*|hail\w*|"
    r"call(?:s|ed)?\s+(?:out\s+)?to|introduc\w*|question\w*|chat\w*|whoever)\b", re.I)
_PATRON_RE = re.compile(
    r"\b(?:a|an|another|one|some|any)\s+(?:of\s+the\s+)?(?:other\s+)?(?:patrons?|customers?|drinkers?|regulars?|guests?|"
    r"shoppers?|diners?|visitors?)\b|\bsomeone\s+(?:drinking|eating|at\s+(?:the|a)\s+(?:bar|table|counter|hearth))\b|"
    # "the patron at the next table" (census run 10, T26): a patron the line places, never singled out before.
    r"\bthe\s+(?:patron|customer|drinker|regular|guest|shopper|diner|visitor)\s+(?:at|by|beside|near|next|nearest|"
    r"across|sitting|standing|drinking|eating|in\s+the\s+corner)\b", re.I)
# Someone other than the one just spoken with (census run 10, T70 "I turn to the next stall and ask ..." was answered
# by the rag seller the player had just asked): "someone else", "another / the next / a different <person or stall>".
_OTHER_ONE_RE = re.compile(
    r"\b(?:some(?:one|body)\s+else|any(?:one|body)\s+else|"
    r"(?:the\s+next|another|a\s+different|the\s+other)\s+(?:[a-z'’-]+\s+){0,2}?"
    r"(?:person|people|man|woman|one|fellow|lad|lass|local|stranger|traveller|traveler|customer|patron|seller|"
    r"vendor|trader|merchant|hawker|stalls?|stall\s*-?\s*(?:keeper|holder)s?|stallholders?|stallkeepers?|booth|cart|"
    r"shopkeeper))\b", re.I)


def asks_someone_else(line: str) -> bool:
    """The line speaks to someone other than the one just spoken with ("the next stall", "someone else")."""
    return bool(_OTHER_ONE_RE.search(_flat(line)))
_STREET_ONE_RE = re.compile(
    r"\b(?:the\s+first\s+(?:person|passer-?by|man|woman|one|soul|local)|a\s+passer-?by|one\s+of\s+the\s+passers-?by|"
    r"someone\s+(?:on|in)\s+the\s+(?:street|road|lane|square|way)|someone\s+(?:nearby|passing(?:\s+by)?|walking\s+by)|"
    r"a\s+(?:stranger|local|townsperson|townsman|townswoman)|a\s+(?:man|woman|person)\s+(?:passing|walking\s+by|nearby)|"
    # A seller in the street nobody has singled out (census run 11, T10 "ask a stall keeper their name", T11 "turn to
    # the nearest stall and ask its keeper"): picked like the first person seen, a seller first (_STALL_RE).
    r"a\s+(?:stall\s*-?\s*(?:keeper|holder)|stallholder|stallkeeper|street\s+(?:seller|vendor|trader)|vendor|hawker|"
    r"pedlar|peddler)|the\s+(?:nearest|closest)\s+(?:stall|booth|barrow|vendor|seller|hawker|stall\s*-?\s*(?:keeper|holder)|"
    r"stallholder|stallkeeper))\b",
    re.I)


# "Whoever is at the door or inside" of a venue the player stands at (census run 9, U3).
_DOOR_ONE_RE = re.compile(
    r"\bwhoever\s+(?:is\s+|['’]s\s+)?(?:at\s+the\s+(?:door|gate)|inside|in\s+there|within|answers|opens|"
    r"comes\s+to\s+the\s+(?:door|gate))\b|"
    r"\b(?:anyone|anybody|someone|somebody)\s+(?:who\s+is\s+)?(?:at\s+the\s+(?:door|gate)|inside|in\s+there)\b", re.I)


def address_kind(line: str, spot: dict[str, Any] | None) -> str:
    """What kind of unspecified person the line speaks to: "knock" (whoever answers a house door knocked), "door"
    (whoever is at the door or inside a building the player stands at), "patron" (one of the people inside a venue
    who do not work it), "street" (the first person seen on a street); "" else."""
    if not spot:
        return ""
    text = _flat(line)
    if not _TALK_TO_RE.search(text):
        return ""
    if knocks_at_house(text) and spot.get("point") is not None:
        return "knock"
    if spot.get("point") is not None and _DOOR_ONE_RE.search(text):
        return "door"
    if spot.get("plot") is not None and _PATRON_RE.search(text):
        return "patron"
    if spot.get("point") is not None and _STREET_ONE_RE.search(text):
        return "street"
    if _OTHER_ONE_RE.search(text):
        # Someone else than the one just spoken with: on a street, someone in the street; inside, one of the people in.
        return "street" if spot.get("point") is not None else ("patron" if spot.get("plot") is not None else "")
    return ""


def _adult_first(p: dict[str, Any], seed: int) -> tuple:
    return (1 if str(p.get("age_band") or "") == "child" else 0, seed_from(seed, _TAG_SEAT, str(p["id"])))


def _known_ids(conn) -> set[str]:
    return {str(c) for c in load_state(conn).get("known") or []}


def _door_plot(conn, spot: dict[str, Any], target_plot: Any = None) -> int | None:
    """The plot whose door a "door" address is at: the walk's target in this tile, else the plot faced."""
    parsed = None
    if target_plot:
        from app import town_grid as tg

        parsed = tg.parse_plot_id(str(target_plot))
    if parsed is not None and parsed[0] == str(spot.get("city_id") or ""):
        local = [int(v) for v in ((spot.get("cell") or {}).get("local") or [])]
        if not local or [parsed[1], parsed[2]] == local:
            return int(parsed[3])
    return _faced_plot(conn, spot)


def _hhmm(minute: int) -> str:
    minute = int(minute) % (24 * 60)
    return f"{minute // 60:02d}:{minute % 60:02d}"


_STALL_RE = re.compile(
    r"\b(?:stalls?|stall\s*-?\s*(?:keeper|holder)s?|stallholders?|stallkeepers?|booths?|barrows?|vendors?|sellers?|"
    r"hawkers?|pedlars?|peddlers?)\b", re.I)


def _sells(person: dict[str, Any]) -> bool:
    """Someone selling in the street now (their day's "selling"), or of a seller's trade."""
    return str(person.get("doing") or "") == "selling" or "seller" in trade_families(_words(person.get("trade") or ""))


def _pick_pool(conn, kind: str, spot: dict[str, Any], line: str, minute: int,
               target_plot: Any = None) -> list[tuple[dict[str, Any], str]]:
    """(person, what they are doing) candidates for ``kind``, best first."""
    from app import day_plan, venues

    seed = _seed(conn)
    known = _known_ids(conn)
    party = _party_cast_ids(conn)
    taken = set(_turn_binds(conn)["taken"])
    out: list[tuple[dict[str, Any], str]] = []
    if kind == "door":
        # At a venue's door: its keeper or staff when it is open; else (shut, or a house) whoever lives there and
        # is up (census run 9, U3: the closed Red Thimble's door was answered by the smith the player last spoke to).
        tile = _tile_map(conn, spot)
        n = _door_plot(conn, spot, target_plot)
        if tile is None or n is None:
            return []
        _day, at = day_plan._split(minute)
        vk = str(tile.kind.get(int(n), ""))
        there = [p for p in day_plan_who_is_at(conn, spot, int(n), minute) if _alive(conn, p)]
        label = tile.label(int(n)) or vk or "the house"
        if vk in venues.VENUE_KINDS and tile.open_at(int(n), at):
            staff = [p for p in there if p.get("workplace") is not None and int(p["workplace"]) == int(n)]
            staff.sort(key=lambda p: (0 if p.get("role") == "keeper" else 1,) + _adult_first(p, seed))
            out = [(p, f"at the door of {label}") for p in staff]
        else:
            home = [p for p in there if p.get("home") is not None and int(p["home"]) == int(n)
                    and p.get("doing") != "sleeping"]
            home.sort(key=lambda p: _adult_first(p, seed))
            out = [(p, f"answering the door of {label}") for p in home]
    elif kind == "knock":
        tile = _tile_map(conn, spot)
        for n in _houses_knocked(spot, tile, _faced_plot(conn, spot), line):
            home = [p for p in day_plan_who_is_at(conn, spot, n, minute)
                    if p.get("home") is not None and int(p["home"]) == int(n) and _alive(conn, p)
                    and p.get("doing") != "sleeping"]
            home.sort(key=lambda p: _adult_first(p, seed))
            out += [(p, "answering the door of their house") for p in home]
            if out:
                break
    elif kind == "patron":
        tile = _tile_map(conn, spot)
        plot = int(spot["plot"])
        if tile is None or str(tile.kind.get(plot, "")) not in venues.VENUE_KINDS:
            return []
        folk = [p for p in people_at(conn, spot, minute)
                if not (p.get("workplace") is not None and int(p["workplace"]) == plot) and _alive(conn, p)]
        folk.sort(key=lambda p: (1 if str(p["id"]) in known else 0,) + _adult_first(p, seed))
        out = [(p, str(p.get("doing") or "here")) for p in folk]
    elif kind == "street":
        folk = [p for p in people_at(conn, spot, minute)
                if p.get("view") != "venue" and not at_a_door(p.get("doing")) and _alive(conn, p)
                and str(p.get("age_band") or "") != "child"]
        # A line that asks a stall or a seller ("the next stall and ask its keeper's name") is said to someone selling
        # in the street, before anyone else (census run 11, T12: a carter was picked for "the next stall" while a pie
        # seller stood in view; the story then told a stall keeper of its own).
        stall = bool(_STALL_RE.search(_flat(line)))
        folk.sort(key=lambda p: (0 if not stall or _sells(p) else 1,
                                 1 if str(p["id"]) in known else 0, day_plan.VIEW_RANK.get(str(p.get("view") or ""), 4),
                                 int(p.get("dist") or 0), seed_from(seed, _TAG_SEAT, str(p["id"]))))
        out = [(p, str(p.get("doing") or "on the street")) for p in folk]
    return [(p, d) for p, d in out if str(p["id"]) not in party and str(p["id"]) not in taken]


def _people_label(conn, people: list[dict[str, Any]]) -> str:
    """ "A [[X]] and B [[Y]]": names with their codes when they have a row."""
    parts = []
    for p in people:
        row = npc_row_of(conn, p)
        code = str(row["code"] or "") if row is not None else ""
        parts.append(f"{p['name']} [[{code}]]" if code else str(p["name"]))
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _none_here_fact(conn, kind: str, spot: dict[str, Any], minute: int, target_plot: Any = None) -> str:
    """The fact handed when an unspecified address finds nobody (census run 9, U1/U3), so the narrator need not
    invent one: who is here instead, or that nobody answers and when the place opens."""
    from app import day_plan, venues

    tile = _tile_map(conn, spot)
    if tile is None:
        return ""
    _day, at = day_plan._split(minute)
    if kind == "patron" and spot.get("plot") is not None:
        n = int(spot["plot"])
        staff = [p for p in day_plan_who_is_at(conn, spot, n, minute)
                 if _alive(conn, p) and p.get("workplace") is not None and int(p["workplace"]) == n]
        staff.sort(key=lambda p: (0 if p.get("role") == "keeper" else 1, str(p["id"])))
        if staff:
            return f"No patrons are here yet: only {_people_label(conn, staff[:3])}."
        return "No patrons are here yet."
    if kind in ("door", "knock"):
        n = _door_plot(conn, spot, target_plot) if kind == "door" else None
        if n is None:
            return "Nobody answers the door." if kind == "knock" else ""
        label = tile.label(int(n)) or "the house"
        vk = str(tile.kind.get(int(n), ""))
        opens = ""
        if vk in venues.VENUE_KINDS and not tile.open_at(int(n), at):
            o, _c = tile.hours(int(n))
            if o >= 0:
                opens = _hhmm(o)
        return f"Nobody answers at the door of {label}" + (f"; it opens at {opens}." if opens else ".")
    if kind == "street":
        return "Nobody is about on this stretch of street just now."
    return ""


def _patron_outsider(conn, spot: dict[str, Any], minute: int) -> dict[str, Any] | None:
    """In an open inn, tavern, market or gate with no guest in (census run 9, U1): the one outsider of this place,
    made once by the engine and named from the registries, is the patron the line speaks to.

    The rule: strangers need no explaining in such a place (OUTSIDER_KINDS), so when the line asks for "a patron"
    and the day plans have nobody in but the staff, the engine makes one traveller here rather than leave the
    narrator to invent one; an outsider already at this place is reused, so asking twice is the same person.
    Deterministic (make_outsider: the census seed, the place, the turn). None in a shop or a shut place.
    """
    from app import day_plan

    if spot.get("plot") is None or str(spot.get("kind") or "") not in OUTSIDER_KINDS:
        return None
    tile = _tile_map(conn, spot)
    _day, at = day_plan._split(minute)
    if tile is None or not tile.open_at(int(spot["plot"]), at):
        return None
    here = int(spot.get("location_id") or 0)
    if not here:
        return None
    row = conn.execute("SELECT * FROM npcs WHERE location_id = ? AND COALESCE(outsider, 0) = 1 "
                       "AND COALESCE(dead, 0) = 0 ORDER BY id LIMIT 1", (here,)).fetchone()
    reused = row is not None
    if row is None:
        made = make_outsider(conn, here, spot=spot, source="patron")
        if not made:
            return None
        row = conn.execute("SELECT * FROM npcs WHERE id = ?", (int(made["id"]),)).fetchone()
    if row is None:
        return None
    _TURN.picked = {"cast": "", "npc": int(row["id"]), "kind": "patron", "outsider": True, "fresh": not reused}
    entry: dict[str, Any] = {
        "id": int(row["id"]), "code": str(row["code"] or ""), "name": str(row["name"] or ""),
        "role": str(row["role"] or OUTSIDER_ROLE), "pronouns": str(row["pronouns"] or ""), "presence": "full",
        "doing": "a guest, from away", "location_id": here,
    }
    if not int(row["knows_player_name"] or 0) and not reused:
        entry["name_known"] = False
    _report()["held"].append(f"{row['name']} (addressed: patron, outsider)")
    turn_ledger.note("census", "addressed_picked", kind="patron", person=str(row["name"] or ""),
                     code=str(row["code"] or ""), trade=str(row["role"] or ""), outsider=True, reused=reused,
                     candidates=0, spot=figure_place(spot))
    return {"kind": "patron", "entry": entry, "npc_id": int(row["id"]), "code": str(row["code"] or ""),
            "name": str(row["name"] or ""), "outsider": True}


def pick_addressed(conn, line: str, spot: dict[str, Any] | None = None,
                   target_plot: Any = None, exclude_codes: Iterable[str] = ()) -> dict[str, Any] | None:
    """The person an unspecified address in the line falls to, picked by the engine before the draft.

    ``spot``: where the line is said (the walk's end when the turn walks, else the player's spot). Knock: a member of
    the household of the nearest house knocked at, adult first; door: at the door of the walk's target
    (``target_plot``) or the plot faced, its keeper or staff when open, else its household; patron: one of the
    people in the venue who do not work it, someone not yet met first (none in an open inn, tavern, market or
    gate: the place's outsider, ``_patron_outsider``); street: the nearest person in the street not yet met who is
    no keeper at a shop's door. The person is seated at the spot's place row and held there, remembered for the
    after-draft binder (bind_figure's rung "picked"), and noted ``census/addressed_picked``. Returns {"kind",
    "entry" (the narrator's people row), "npc_id", "code", "name"}; with nobody there, entry None and "fact" (what
    the narrator is handed instead: ``_none_here_fact``), noted ``census/addressed_none_here``; None for a line
    with no such address. ``exclude_codes``: the ones the line was said to by memory (the partner, the last to
    speak); a line asking someone else ("the next stall", "someone else") never falls to them.
    """
    if not active():
        return None
    spot = spot or spot_of(conn)
    kind = address_kind(line, spot)
    if not kind:
        return None
    minute = _minute(conn)
    pool = _pick_pool(conn, kind, spot, line, minute, target_plot)
    other = asks_someone_else(line)
    if other and exclude_codes:
        # "the next stall", "someone else": never the one just spoken with (census run 10, T70).
        codes = [str(c or "").strip().upper() for c in exclude_codes if str(c or "").strip()]
        cast_ids = {str(r[0]) for r in conn.execute(
            f"SELECT cast_id FROM npcs WHERE UPPER(code) IN ({', '.join('?' for _ in codes)}) "
            "AND COALESCE(cast_id, '') != ''", codes)} if codes else set()
        if cast_ids:
            before = len(pool)
            pool = [(p, d) for p, d in pool if str(p["id"]) not in cast_ids]
            if len(pool) != before:
                turn_ledger.note("census", "addressed_other_than_partner", kind=kind, excluded=codes[:6],
                                 why="the line asks someone else than the one just spoken with")
    if not pool:
        if other and kind == "street":
            fact = "Nobody else is about on this stretch of street just now."
            turn_ledger.note("census", "addressed_none_here", kind=kind, spot=figure_place(spot),
                             why="nobody else in view now", fact=fact)
            return {"kind": kind, "entry": None, "npc_id": 0, "code": "", "name": "", "fact": fact}
        if kind == "patron":
            got = _patron_outsider(conn, spot, minute)
            if got is not None:
                return got
        fact = _none_here_fact(conn, kind, spot, minute, target_plot)
        turn_ledger.note("census", "addressed_none_here", kind=kind, spot=figure_place(spot),
                         why="nobody of that kind here now", fact=fact)
        return {"kind": kind, "entry": None, "npc_id": 0, "code": "", "name": "", "fact": fact}
    person, doing = pool[0]
    here = int(spot.get("location_id") or 0)
    npc_id = seat(conn, person, here) if here else 0
    if npc_id:
        _hold(conn, person, here, spot)
    _TURN.picked = {"cast": str(person["id"]), "npc": int(npc_id), "kind": kind}
    row = conn.execute("SELECT code FROM npcs WHERE id = ?", (int(npc_id),)).fetchone() if npc_id else None
    code = str((row["code"] if row else "") or "")
    entry: dict[str, Any] = {
        "id": int(npc_id), "code": code, "name": str(person.get("name") or ""), "role": role_of(person),
        "pronouns": str(person.get("pronouns") or ""), "cast_id": str(person["id"]), "presence": "full",
        "doing": doing, "location_id": here,
    }
    if str(person["id"]) not in _known_ids(conn):
        entry["name_known"] = False
    _report()["held"].append(f"{person['name']} (addressed: {kind})")
    turn_ledger.note("census", "addressed_picked", kind=kind, person=str(person.get("name") or ""), code=code,
                     trade=role_of(person), sex=str(person.get("sex") or ""), doing=doing, seated=bool(npc_id),
                     candidates=len(pool), spot=figure_place(spot))
    return {"kind": kind, "entry": entry, "npc_id": int(npc_id), "code": code, "name": str(person.get("name") or "")}


def picked_this_turn() -> dict[str, Any] | None:
    got = getattr(_TURN, "picked", None)
    return got if isinstance(got, dict) else None


def _street_trade(conn, spot: dict[str, Any], tile, plot: int | None, words: list[str], role_kinds: set[str],
                  minute: int, exclude: set[str], *, family: bool = False) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """People of the figure's trade: those whose home or work door is within BIND_STREET_METRES, then the tile's; nearest home first."""
    from app import census, day_plan
    from app import town_grid as tg

    if tile is None:
        return [], []
    centre = _centre(tile, spot, plot)
    if centre is None:
        return [], []
    away = day_plan.away_ids(conn, minute)
    r = tg.metres_to_tiles(BIND_STREET_METRES, tile.side)
    near: list[tuple] = []
    far: list[tuple] = []
    for p in census.people_of_tile(conn, spot["city_id"], spot["cx"], spot["cy"]):
        pid = str(p["id"])
        if pid in exclude or pid in away:
            continue
        wk = str(tile.kind.get(int(p["workplace"]), "")) if p.get("workplace") is not None else ""
        if not _trade_fits(p, words, role_kinds, wk, family=family):
            continue
        home_d = _cheb(tile, centre, tile.front.get(int(p["home"])) if p.get("home") is not None else None)
        work_d = _cheb(tile, centre, tile.front.get(int(p["workplace"])) if p.get("workplace") is not None else None)
        (near if min(home_d, work_d) <= r else far).append((home_d, pid, p))
    near.sort(key=lambda t: (t[0], t[1]))
    far.sort(key=lambda t: (t[0], t[1]))
    return [t[2] for t in near], [t[2] for t in far]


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
# Who may be a new person row, and the outsider the engine names (census run 9, U1)
# ---------------------------------------------------------------------------
#
# Census run 9, T19: in the Red Thimble, "I turn to a patron and ask their name and trade." The op NPC_NEW
# "Quentin Fowler" ROLE "alchemist's runner" LOC L1 (the town) reached world._upsert_npc; the binder had no spot
# for the town's row while the player stood inside the tavern (spot_of: None), so the old filing path inserted
# the model's person with no cast_id. Every INSERT INTO npcs now asks ``person_row_refused`` first.

OUTSIDER_ROLE = "traveller"
OUTSIDER_NAME_TRIES = 8


def census_world(conn) -> bool:
    """The switch is on and this save has a census (the people were made at world creation)."""
    if not active():
        return False
    from app import census

    try:
        return bool(census._meta(conn).get("world"))
    except Exception:
        return False


def person_row_refused(conn, *, caller: str, name: str = "", cast_id: str = "", kind: str = "",
                       kind_number: int = 0, outsider: bool = False) -> bool:
    """With the census on, may this new npcs row be inserted? True = refused (noted ``census/model_person_refused``).

    Let in: a census person (``cast_id``); an engine-numbered row "<Kind> <n>" (an outsider or a creature,
    app/unnamed.py); an outsider the engine named from the registries (``outsider``, made inside
    ``minting_outsider``: ``make_outsider``). Anything else is a person the census did not make. The one check
    every ``INSERT INTO npcs`` makes (tests/test_census_run9.py walks them). Switch off or no census: never refused.
    """
    if not census_world(conn):
        return False
    if str(cast_id or "").strip():
        return False
    kind = str(kind or "").strip()
    if kind and int(kind_number or 0) > 0:
        from app import unnamed

        if str(name or "").strip().lower() == unnamed.numbered(kind, int(kind_number)).lower():
            return False
    if outsider and minting():
        return False
    _report()["refused"].append(f"{name or kind or 'a person'} (no census row: {caller})")
    turn_ledger.note("census", "model_person_refused", name=str(name or "")[:60], caller=str(caller)[:80],
                     kind=kind[:40], why="a person row with no census person, no engine number and not an outsider "
                                         "the engine named")
    return True


def _registry_here(conn, spot: dict[str, Any] | None) -> dict[str, Any]:
    """The name registry most of the people of this tile were named from (the world's, when the tile has none)."""
    from app import census
    from app import name_registry as nr

    row = None
    if spot is not None:
        row = conn.execute(
            "SELECT name_registry, COUNT(*) AS n FROM cast WHERE city_id = ? AND cx = ? AND cy = ? "
            "AND COALESCE(name_registry, '') != '' GROUP BY name_registry ORDER BY n DESC, name_registry LIMIT 1",
            (str(spot.get("city_id") or ""), int(spot.get("cx") or 0), int(spot.get("cy") or 0))).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT name_registry, COUNT(*) AS n FROM cast WHERE COALESCE(name_registry, '') != '' "
            "GROUP BY name_registry ORDER BY n DESC, name_registry LIMIT 1").fetchone()
    reg = nr.registry(str(row[0])) if row is not None else None
    if reg is None:
        meta = census._meta(conn)
        reg = nr.registry_for(str(meta.get("culture") or ""), _era(conn) or str(meta.get("era") or ""))
    return reg


def outsider_name(conn, spot: dict[str, Any] | None, sex: str, *parts: Any) -> str:
    """A full name for an outsider, drawn from the registry of the people here (seeded by the census seed and
    ``parts``), worn by nobody on record or in the census."""
    import random

    from app import name_registry as nr

    reg = _registry_here(conn, spot)
    used = {str(r[0] or "").lower() for r in conn.execute("SELECT name FROM npcs")}
    if spot is not None:
        used |= {str(r[0] or "").lower() for r in conn.execute(
            "SELECT name FROM cast WHERE city_id = ? AND cx = ? AND cy = ?",
            (str(spot.get("city_id") or ""), int(spot.get("cx") or 0), int(spot.get("cy") or 0)))}
    rand = random.Random(seed_from(_seed(conn), _TAG_OUTSIDER, *[str(p) for p in parts]))
    for _ in range(OUTSIDER_NAME_TRIES):
        name = nr.draw_full_name_in(rand, reg, sex, used)
        if not name:
            return ""
        if conn.execute("SELECT 1 FROM cast WHERE name = ? COLLATE NOCASE LIMIT 1", (name,)).fetchone() is None:
            return name
        used.add(name.lower())
    return ""


def make_outsider(conn, location_id: int, *, spot: dict[str, Any] | None = None, sex: str = "",
                  trade: str = "", model_name: str = "", attitude: str = "", summary: str = "",
                  source: str = "", key: str = "") -> dict[str, Any] | None:
    """One outsider the engine makes at ``location_id``: a name from the registries (``outsider_name``), the sex
    the prose shows (else seeded), the trade the prose's words give (else "traveller"), flagged ``outsider``.

    ``model_name``, the name the model wrote for them, is swapped for theirs in the prose like any bound figure's
    (the turn's report, name_repair.swap_bound). Deterministic by the census seed, the place, the turn and the
    model's name (or ``key``, for several the engine makes at once with no name from the model). None when no
    name can be drawn.
    """
    from app import world as W

    spot = spot if spot is not None else spot_of(conn, location_id)
    turn = _turn_now(conn)
    key = str(model_name or "").strip().lower() or str(key or "").strip().lower()
    if sex not in ("female", "male"):
        sex = ("female", "male")[seed_from(_seed(conn), _TAG_OUTSIDER, "sex", int(location_id), turn, key) % 2]
    name = outsider_name(conn, spot, sex, int(location_id), turn, key)
    if not name:
        turn_ledger.note("census", "outsider_not_named", figure=key[:60], place=int(location_id))
        return None
    role = str(trade or "").strip()[:80] or OUTSIDER_ROLE
    with minting_outsider():
        row = W.create_shell_npc(conn, int(location_id), presence="event_worthy", power_rank=8, role=role,
                                 summary=str(summary or "").strip() or "Someone from away.", sex=sex, name=name,
                                 outsider=True)
    if not row:
        return None
    if str(attitude or "").strip().lower() not in ("", "neutral"):
        conn.execute("UPDATE npcs SET attitude = ? WHERE id = ?", (str(attitude)[:80], int(row["id"])))
    if model_name and str(model_name).strip().lower() != name.lower():
        _report()["bound"].append(f"{str(model_name).strip()} -> {name} ({source or 'outsider'})")
    _report()["outsiders"].append(f"{name} (named from the registries)")
    turn_ledger.note("census", "outsider_named", name=name, figure=str(model_name or "")[:60], trade=role, sex=sex,
                     place=int(location_id), source=source)
    return row


# ---------------------------------------------------------------------------
# Outsiders met where the census has no spot (the road): the engine's, by handle (Stell's playtest 2026-12-14)
# ---------------------------------------------------------------------------
#
# A traveller or a bandit a travel event brings is made and named by the engine before the scene
# (world._travel_met_person), its numbered label ("Traveler 1", "Bandit 2") kept as the row's kind and kind_number:
# the handle, not the name. On the road there is no census spot to bind the story's figures to, so a name the story
# invents for one of them was left in the prose (figure_left_in_prose, model_person_refused). Here the figure the
# story names is matched to the one engine-made outsider here it can be, and its name is swapped for theirs.

KNOWN_OUTSIDERS_KEY = "known_outsiders"


def _met_outsiders_here(conn, location_id: int) -> list[Any]:
    try:
        return conn.execute(
            "SELECT * FROM npcs WHERE location_id = ? AND COALESCE(outsider, 0) = 1 AND COALESCE(kind_number, 0) > 0 "
            "AND COALESCE(dead, 0) = 0 AND COALESCE(died_turn, 0) = 0 ORDER BY kind_number, id",
            (int(location_id),)).fetchall()
    except Exception:
        return []


def met_outsider_for(conn, location_id: int, *, role: str = "", name: str = "", sex: str = "") -> Any:
    """The one engine-made outsider at ``location_id`` a figure the story proposes can be, or None.

    Their own name first; else those whose kind or trade the figure's role words name (a figure with no role words
    may be any of them); never one of the other sex; never a guess between two.
    """
    rows = _met_outsiders_here(conn, location_id)
    if not rows:
        return None
    wanted = str(name or "").strip().lower()
    if wanted:
        same = [r for r in rows if str(r["name"] or "").strip().lower() == wanted]
        if len(same) == 1:
            return same[0]
    from app import unnamed

    words = {unnamed.singular(w) for w in _words(role)} - GENERIC_WORDS
    shown = {"female": "she", "male": "he"}.get(str(sex or ""), "")
    fit = []
    for row in rows:
        pron = str(row["pronouns"] or "").strip().lower()
        if shown and pron and not pron.startswith(shown):
            continue
        theirs = {unnamed.kind_head(row["kind"])} | {unnamed.singular(w) for w in _words(str(row["role"] or ""))}
        if words and not (words & theirs) and not ({"traveller", "traveler"} & words and {"traveller", "traveler"} & theirs):
            continue
        fit.append(row)
    return fit[0] if len(fit) == 1 else None


def bind_met_outsider(conn, location_id: int, *, role: str = "", name: str = "", sex: str = "",
                      source: str = "") -> int | None:
    """Bind a figure the story names on the road to the engine's outsider here; the story's name is swapped for theirs.

    The pair goes in the turn's report (name_repair.swap_bound reads it). None when there is no one it can be.
    """
    row = met_outsider_for(conn, location_id, role=role, name=name, sex=sex)
    if row is None:
        return None
    if name and str(name).strip().lower() != str(row["name"] or "").lower():
        _report()["bound"].append(f"{str(name).strip()} -> {row['name']} ({source or 'met'})")
    from app import unnamed

    turn_ledger.note("census", "figure_bound", rule="met_outsider", figure=str(name or role)[:60],
                     person=str(row["name"] or ""), handle=unnamed.numbered(str(row["kind"] or ""), int(row["kind_number"] or 0)),
                     outsider=True, source=source)
    return int(row["id"])


def _known_outsiders(state: dict[str, Any]) -> set[str]:
    return {str(i) for i in state.get(KNOWN_OUTSIDERS_KEY) or []}


def stamp_met_outsiders(conn, npcs: list[dict[str, Any]], *, location_id: int) -> None:
    """The engine-made outsiders here whose name the player has not heard carry ``name_known: False``."""
    here = int(location_id or 0)
    if not here:
        return
    known = _known_outsiders(load_state(conn))
    for npc in npcs:
        if int(npc.get("location_id") or 0) != here or not int(npc.get("outsider") or 0) \
                or not int(npc.get("kind_number") or 0):
            continue
        if str(npc.get("id")) not in known:
            npc["name_known"] = False


def note_met_names_told(conn, player_input: str = "", narration: str = "") -> list[str]:
    """Engine-made outsiders at the player's place whose name the prose told are known now.

    A name the player writes is not learned by being written (Stell, 2026-12-15): with the census on, a line naming
    someone not yet met plays no turn (app/unmet_names.py). A name the story itself wrote out for someone in view
    is (note_names_written, run first, for residents and outsiders alike).
    """
    note_names_written(conn, player_input, narration)
    try:
        here_row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
        here = int((here_row[0] if here_row else 0) or 0)
        rows = _met_outsiders_here(conn, here) if here else []
        if not rows:
            return []
        state = load_state(conn)
        known = _known_outsiders(state)
        told: list[str] = []
        for row in rows:
            rid, name = str(row["id"]), str(row["name"] or "")
            if rid in known or not name:
                continue
            # A code tag (@J) is a reference, not the name: the page shows an unknown person under a label and
            # tags them by code (app/shown_as.py, Stell 2026-12-15), so a tag tells the player nothing.
            if name_told(narration, name, str(player_input or "")):
                known.add(rid)
                told.append(name)
        if told:
            state[KNOWN_OUTSIDERS_KEY] = sorted(known)
            save_state(conn, state)
            _report()["named"].extend(told)
        return told
    except Exception as exc:
        turn_ledger.note("census", "met_names_told_failed", error=f"{type(exc).__name__}: {exc}"[:200])
        return []


# ---------------------------------------------------------------------------
# Venue keepers and workplaces
# ---------------------------------------------------------------------------


# A venue's own service, paid at its door: a room or bed for the night, a meal, a drink (census run 10, T73).
_SERVICE_RE = re.compile(
    r"\b(?:rooms?|beds?|lodgings?|a\s+night|the\s+night|night['’]s\s+(?:stay|lodging|rest)|meals?|supper|dinner|"
    r"breakfast|stew|ale|mead|wine|drinks?|pints?|tankards?|board)\b", re.I)
SERVICE_VENUE_KINDS = frozenset({"inn", "tavern"})


def street_service_payee(conn, line: str, here_codes: Iterable[str]) -> dict[str, Any] | None:
    """On a street, a line that pays for a venue's service is paid to that venue's keeper or staff (census run 10,
    T73: "hand him the three silver for the room" outside the shut Red Thimble paid a charm seller and a street
    sweeper). The venue is the one whose door the player stands at; its keeper (else staff) when among the people
    here ({"code"}), else nobody ({"code": ""}). None off the census, inside a plot, or with no service word."""
    if not active() or not _SERVICE_RE.search(_flat(line)):
        return None
    spot = spot_of(conn)
    if spot is None or spot.get("plot") is not None or spot.get("point") is None:
        return None
    from app import census

    here = {str(c or "").upper() for c in here_codes}
    n = _faced_plot(conn, spot)
    tile = _tile_map(conn, spot) if n is not None else None
    if n is None or tile is None or str(tile.kind.get(int(n), "")) not in SERVICE_VENUE_KINDS:
        return None  # not at the door of a place that sells rooms, meals and drinks: the line's own payee stands
    folk =[p for p in census.people_of_plot(conn, spot["city_id"], spot["cx"], spot["cy"], int(n))
            if p.get("role") in ("keeper", "staff") and p.get("workplace") is not None and int(p["workplace"]) == int(n)]
    folk.sort(key=lambda p: (0 if p.get("role") == "keeper" else 1, str(p["id"])))
    for person in folk:
        row = conn.execute("SELECT code FROM npcs WHERE cast_id = ? AND location_id = ? AND COALESCE(dead, 0) = 0",
                           (str(person["id"]), int(spot["location_id"]))).fetchone()
        code = str((row["code"] if row else "") or "").upper()
        if code and code in here:
            return {"code": code, "plot": int(n)}
    return {"code": "", "plot": int(n)}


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


# Words of a venue's name that say what kind of building it is, not which one (census run 5,
# H1): "Twice-Blessed Spindle Ironworks" and "Twice-Blessed Spindle Smithy" are one smithy.
_NAME_FILLER = frozenset("the a an of and at on in ye".split())
_KIND_NAME_EXTRA = frozenset("house hall".split())


def _kind_name_words() -> frozenset[str]:
    from app import venues

    out: set[str] = set(_KIND_NAME_EXTRA)
    for kind, words in venues._KIND_WORDS.items():
        out |= set(kind.split("_"))
        out |= {w for w in words if " " not in w}
    return frozenset(w.replace("'", "") for w in out)


def _town_words(conn, parent_id: int) -> set[str]:
    """The words of the town's own name(s): its row's name and the map's name for the player's city."""
    from app import town_moves as tm

    names: list[str] = []
    row = conn.execute("SELECT name FROM locations WHERE id = ?", (int(parent_id or 0),)).fetchone()
    if row is not None:
        names.append(str(row[0] or ""))
    try:
        pos = tm.get_position(conn) or {}
        chart = tm.world_chart(conn)
        city = tm.city_by_id(chart, str(pos.get("city_id") or "")) if chart is not None else None
        if city:
            names.append(str(city.get("name") or ""))
    except Exception:
        pass
    out: set[str] = set()
    for name in names:
        out |= set(_name_tokens(name))
    return out


def _name_tokens(name: str) -> list[str]:
    from app import venues

    text = venues._fold(str(name or "")).lower().replace("’", "'")
    out = []
    for tok in re.findall(r"[a-z0-9]+(?:['-][a-z0-9]+)*", text):
        tok = re.sub(r"'s$|s'$", "", tok).replace("'", "")
        if tok:
            out.append(tok)
    return out


def venue_name_words(name: str, town_words: Iterable[str] = ()) -> frozenset[str]:
    """A venue name's distinctive words: no article, no word of the town's name, no kind word
    (inn, tavern, smithy, ironworks, forge, bakery, shop, house and their family). "Red Thimble Inn",
    "The Red Thimble" and "Red Thimble Tavern" are all {red, thimble}; "Thornhallow Ironworks" in
    Thornhallow is no words at all, and a name with no words of its own matches nothing."""
    drop = _NAME_FILLER | _kind_name_words() | set(town_words)
    return frozenset(t for t in _name_tokens(name) if t not in drop)


def _grid_name_of(conn, plot_ref: str) -> str:
    from app import town_moves as tm

    if not plot_ref:
        return ""
    try:
        chart = tm.world_chart(conn)
        found = tm.locate_plot(conn, chart, str(plot_ref)) if chart is not None else None
    except Exception:
        found = None
    return str(found[3].get("name") or "").strip() if found else ""


def same_venue(conn, name: str, kind: str, parent_id: int) -> Any:
    """The venue row already filed in this town that a new venue name means, else None (census run 5, H1).

    The story named one smithy "Twice-Blessed Spindle Ironworks" and four turns later "Twice-Blessed
    Spindle Smithy", and one inn "Red Thimble Inn" then "The Red Thimble": each new wording made a
    second row on a second plot. A venue under the same town whose kind is of the same family, and
    one of whose names (its row's name, the town grid's name of its plot, a place alias of it) has
    the same distinctive words (``venue_name_words``), is that venue. Exactly one such row, else
    None (two would be a guess). The caller keeps the new wording as an alias.
    """
    from app import venues

    town = _town_words(conn, parent_id)
    words = venue_name_words(name, town)
    if not words:
        return None
    hits = []
    for row in conn.execute("SELECT * FROM locations WHERE parent_id = ? AND COALESCE(kind, '') != '' ORDER BY id",
                            (int(parent_id),)).fetchall():
        own = str(row["kind"] or "")
        if kind and not venues.same_kind_family(own, kind):
            continue
        names = [str(row["name"] or ""), _grid_name_of(conn, str(row["plot_id"] or ""))]
        try:
            names += [str(r[0] or "") for r in conn.execute(
                "SELECT alias FROM aliases WHERE entity_type = 'location' AND entity_code = ?", (str(row["code"] or ""),))]
        except Exception:
            pass
        if any(n and venue_name_words(n, town) == words for n in names):
            hits.append(row)
    return hits[0] if len(hits) == 1 else None


def keep_place_alias(conn, alias: str, location_id: int) -> bool:
    """File ``alias`` as another name of the place (the aliases table the place lookup reads), unless it is
    already a place's own name or another place's alias."""
    alias = str(alias or "").strip()
    row = conn.execute("SELECT code, name FROM locations WHERE id = ?", (int(location_id),)).fetchone()
    if not alias or row is None or not str(row["code"] or ""):
        return False
    if conn.execute("SELECT 1 FROM locations WHERE name = ? COLLATE NOCASE", (alias,)).fetchone():
        return False
    try:
        cur = conn.execute("INSERT OR IGNORE INTO aliases (alias, entity_type, entity_code) VALUES (?, 'location', ?)",
                           (alias, str(row["code"])))
        return bool(cur.rowcount)
    except Exception:
        return False


def plot_for_new_venue(conn, venue_id: int) -> str:
    """A venue the story names in the town the player stands in takes a real plot of its kind. Returns the plot ref.

    The model may name places; the town grid has the buildings. A new venue row
    with no plot (world._upsert_location: LOC_NEW, a building named in passing,
    a requested shop) under the settlement row of the player's town takes a plot
    in the player's cell that is no place yet and that no other person claims:

    1. a plot of the same kind family whose grid name has the row's distinctive
       words (``venue_name_words``): "Red Thimble Inn" is the grid's "Red Thimble
       Tavern" (census run 5, H1: it took "The Copper Ladle" instead, and "The Red
       Thimble" then took "The Ox and Mermaid"). The row takes the plot's kind
       (a tavern keeps a tavern's hours);
    2. else the nearest plot of its kind, a plot whose name the player has not
       read first.

    The story's name stays the row's name (its display name); the plot's grid name
    is kept as an alias of the row, so both find it, and a later name of the same
    kind with the same words as either is this row (``same_venue``). Its keeper and
    staff are then the census people of that plot. No plot of that kind in the
    cell: noted, and the row stays as it is (today's rules).
    """
    from app import census, venues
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
    town_words = _town_words(conn, int(settle))
    words = venue_name_words(str(row["name"] or ""), town_words)
    best = None
    named = None
    for plot in town["plots"]:
        ref = str(plot.get("id") or "")
        if ref in realized or ref in claimed:
            continue
        score = tm._plot_score(pos, cx, cy, plot, dist, side)
        if words and plot.get("k") in tm._DOOR_KINDS and venues.same_kind_family(str(plot.get("vk") or ""), kind) \
                and venue_name_words(str(plot.get("name") or ""), town_words) == words:
            if named is None or score < named[0]:
                named = (score, plot)
        if not tm._kind_matches(plot, kind):
            continue
        key = (1 if know.name_known(plot) else 0, score)
        if best is None or key < best[0]:
            best = (key, plot)
    rule = "nearest"
    if named is not None:
        plot, rule = named[1], "grid_name"
    elif best is not None:
        plot = best[1]
    else:
        turn_ledger.note("census", "venue_unplotted", venue=int(venue_id), name=str(row["name"] or "")[:80], kind=kind,
                         why="no free plot of that kind in this part of town")
        return ""
    ref = str(plot["id"])
    conn.execute("UPDATE locations SET plot_id = ?, city_id = ? WHERE id = ?", (ref, city_id, int(venue_id)))
    vk = str(plot.get("vk") or "")
    if vk and vk != kind:
        # "Red Thimble Inn" on the grid's tavern is a tavern, with a tavern's hours.
        from app import world as W

        W.stamp_venue_fields(conn, int(venue_id), parent_id=int(settle), kind=vk)
    grid_name = str(plot.get("name") or "").strip()
    # The grid's own name stays a name of this place (the town planner also finds a
    # realized plot by its grid name, town_moves._plot_named).
    if grid_name and grid_name.lower() != str(row["name"] or "").strip().lower():
        keep_place_alias(conn, grid_name, int(venue_id))
    turn_ledger.note("census", "venue_plotted", venue=int(venue_id), name=str(row["name"] or "")[:80], kind=kind,
                     plot=ref, grid_name=grid_name[:80], rule=rule, plot_kind=vk,
                     name_known=bool(know.name_known(plot)))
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


def name_told(text: str, person_name: str, asked_line: str = "") -> bool:
    """The prose tells the player this person's name: said as their own, or told outright.

    ``asked_line``: the player's line. When it asks a name, a quoted reply that opens with the name is the answer
    ('"Amabilia," she says.'). A name the player writes is no longer learned by being written (Stell, 2026-12-15),
    so the answer to an asked name has to be read from the prose itself.
    """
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
    if asked_line:
        from app.name_repair import _ASKS_NAME_RE

        if _ASKS_NAME_RE.search(str(asked_line)):
            for quote in re.findall(r"[\"“]([^\"”]{1,400})[\"”]", plain):
                head = quote.strip()
                if any(re.match(re.escape(form) + r"(?:[\s.,!?;:…-]|$)", head, re.I) for form in forms):
                    return True
    return False


# A name the story wrote out counts as told (Stell, 2026-12-15, asked "Should a name the story wrote out count as
# told?": "yes"). After a played turn, the narration the player is shown is read for the real name of someone in
# view whose name the player has not learned, bound narrowly:
#   (a) "full_name": their full name anywhere in the narration;
#   (b) "beside_code": their given name or surname alone, in a sentence that also holds their own code ([[B]]);
#   (c) "only_one_in_view": their given name or surname alone, when they are the only one in view carrying that
#       word, nobody the player knows carries it, and it is no ordinary word (app/name_repair's word lists).
# "In view": the living people at the player's place now and at the place the turn began (the ones the narrator was
# handed), not the census rows filed at a street row out of view, plus anyone the turn's talk was with. A name that
# could be two of them tells nothing; a name a known person also carries tells nothing; a place's or the player's
# own name tells nothing; a name only inside the player's own quoted words, as typed, tells nothing (the player
# cannot teach themselves a name), while a name another person speaks in the prose does. Someone not in view (a far
# person the narrator mentions) is not made known here. Marked in the census's own records (``known`` /
# ``known_outsiders``), so the page's label, the hidden fields, the notice roll and the unmet-name check follow.

_CODE_IN_RE = r"\[\[{code}(?:\|[^\]]*)?\]\]"
_QUOTED_RE = re.compile(r"[\"“]([^\"”]{1,400})[\"”]")


def _written_people(conn, here: int, place: int, known: set[str], known_out: set[str]) -> list[dict[str, Any]]:
    """The living people in view at ``here`` and ``place`` and this turn's talk partners:
    {id, code, cast_id, outsider, name, parts, known}."""
    from app import world as W
    from app.unmet_names import _base

    out: dict[int, dict[str, Any]] = {}
    rows: list[Any] = []
    for loc in {int(here or 0), int(place or 0)} - {0}:
        unseen = out_of_view_ids(conn, loc)
        rows += [r for r in conn.execute("SELECT * FROM npcs WHERE location_id = ?", (loc,)).fetchall()
                 if int(r["id"]) not in unseen]
    try:
        talked = [int(r[0]) for r in conn.execute(
            "SELECT npc_id FROM conversations WHERE turn = ? AND npc_id IS NOT NULL", (_turn_now(conn),))]
    except Exception:
        talked = []
    for rid in talked:
        r = conn.execute("SELECT * FROM npcs WHERE id = ?", (rid,)).fetchone()
        if r is not None:
            rows.append(r)
    for r in rows:
        rid = int(r["id"])
        if rid in out or W._dead_row(r):
            continue
        name = " ".join(str(r["name"] or "").split())
        if not name:
            continue
        cast_id = str(r["cast_id"] or "") if "cast_id" in r.keys() else ""
        outsider = bool(int(r["outsider"] or 0) and int(r["kind_number"] or 0))
        parts: list[str] = []
        if cast_id:
            c = conn.execute("SELECT given, family FROM cast WHERE id = ?", (cast_id,)).fetchone()
            if c is not None:
                parts = [p for p in (str(c[0] or ""), str(c[1] or "")) if p.strip()]
        if not parts:
            bits = name.split()
            parts = [bits[0], bits[-1]] if len(bits) > 1 else bits
        known_now = (cast_id in known) if cast_id else ((str(rid) in known_out) if outsider else True)
        out[rid] = {"id": rid, "code": str(r["code"] or "").strip().upper(), "cast_id": cast_id, "outsider": outsider,
                    "name": name, "parts": {_base(w) for p in parts for w in p.split() if len(w) >= 2},
                    "known": known_now}
    return list(out.values())


def names_written(conn, player_input: str, narration: str) -> list[dict[str, Any]]:
    """The people in view whose name the narration wrote out, by the bindings above: [{person, form, binding}].
    Reads only; empty when nothing binds."""
    from app import unmet_names as U

    text = str(narration or "")
    if not text.strip():
        return []
    # The player's own quoted words, as typed, are not the story telling a name.
    for quote in _QUOTED_RE.findall(str(player_input or "")):
        quote = quote.strip()
        if len(quote) >= 2:
            text = text.replace(quote, " " * len(quote))
    text = U._blank(text, U._place_names(conn) + U._player_names(conn))
    state = load_state(conn)
    known = {str(c) for c in state.get("known") or []}
    known_out = _known_outsiders(state)
    here_row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    here = int((here_row[0] if here_row else 0) or 0)
    folk = _written_people(conn, here, int(state.get("place") or 0), known, known_out)
    strangers = [p for p in folk if not p["known"]]
    if not strangers:
        return []
    known_full, known_words = U._known_names(conn, known, known_out)
    ordinary = U._ordinary()
    sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    found: list[dict[str, Any]] = []
    for person in strangers:
        full = person["name"]
        same_full = [p for p in folk if p["name"].lower() == full.lower()]
        if " " in full and len(same_full) == 1 and full.lower() not in known_full:
            full_re = r"(?<![\w'’])" + r"\s+".join(re.escape(w) for w in full.split()) + r"(?:['’]s)?(?![\w'’])"
            m = next((m for m in re.finditer(full_re, text, re.I) if m.group(0)[:1].isupper()), None)
            if m:
                found.append({"person": person, "form": m.group(0), "binding": "full_name"})
                continue
        hit = None
        for word in sorted(person["parts"]):
            if word in known_words:
                continue
            word_re = re.compile(r"(?<![\w'’])(" + re.escape(word) + r")(?:['’]s)?(?![\w'’])", re.I)
            # (b) beside their own code in one sentence; no one else in that sentence by their code carries the word.
            code = person["code"]
            if code:
                own = re.compile(_CODE_IN_RE.format(code=re.escape(code)))
                for sent in sentences:
                    m = word_re.search(sent)
                    if not m or not m.group(1)[:1].isupper() or not own.search(sent):
                        continue
                    rivals = [p for p in folk if p is not person and word in p["parts"] and p["code"]
                              and re.search(_CODE_IN_RE.format(code=re.escape(p["code"])), sent)]
                    if not rivals:
                        hit = {"person": person, "form": m.group(1), "binding": "beside_code"}
                        break
            if hit:
                break
            # (c) the only one in view carrying the word, and the word is no ordinary word.
            if word in ordinary or len([p for p in folk if word in p["parts"]]) != 1:
                continue
            m = next((m for m in word_re.finditer(text) if m.group(1)[:1].isupper()), None)
            if m:
                hit = {"person": person, "form": m.group(1), "binding": "only_one_in_view"}
                break
        if hit:
            found.append(hit)
    # Told by the story means written by the narrator: a name the engine's own lines carry (a clerk's "You pay X",
    # an attack line, a prose repair) is not the person giving it (Stell, 2026-12-15; app/narrator_view.py). Read
    # against what the model wrote this turn; a turn with no model call (none recorded) is read as before.
    from app import narrator_view

    story = narrator_view.story_text()
    if story is not None and found:
        kept = []
        for hit in found:
            form = re.sub(r"['’]s$", "", str(hit["form"]))
            if re.search(r"(?<![\w'’])" + r"\s+".join(re.escape(w) for w in form.split()) + r"(?![\w])", story, re.I) \
                    or json.dumps(form, ensure_ascii=True)[1:-1] in story:
                kept.append(hit)
            else:
                turn_ledger.note("census", "name_not_from_story", person=hit["person"]["code"], form=form[:60],
                                 why="the narration carries it but the model never wrote it: an engine line")
        found = kept
    return found


def note_names_written(conn, player_input: str = "", narration: str = "") -> list[str]:
    """Mark known every person in view whose name the turn's narration wrote out (names_written); one ledger note
    each. Returns the names learned. Never raises; nothing off the census."""
    try:
        if not active():
            return []
        found = names_written(conn, player_input, narration)
        if not found:
            return []
        state = load_state(conn)
        known = {str(c) for c in state.get("known") or []}
        known_out = _known_outsiders(state)
        told: list[str] = []
        for hit in found:
            person = hit["person"]
            if person["cast_id"]:
                known.add(person["cast_id"])
            elif person["outsider"]:
                known_out.add(str(person["id"]))
            else:
                continue
            told.append(person["name"])
            turn_ledger.note("census", "name_written_known", person=person["code"], npc_id=person["id"],
                             form=str(hit["form"])[:60], binding=hit["binding"],
                             outsider=bool(person["outsider"]))
        state["known"] = sorted(known)
        state[KNOWN_OUTSIDERS_KEY] = sorted(known_out)
        save_state(conn, state)
        _report()["named"].extend(told)
        return told
    except Exception as exc:
        turn_ledger.note("census", "names_written_failed", error=f"{type(exc).__name__}: {exc}"[:200])
        return []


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
    from app import census, day_plan

    try:
        refusals_to_ledger(conn)
        note_met_names_told(conn, player_input, narration)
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
        # Where the player stands now, and whether this turn walked them off the spot the turn
        # began at: a person spoken with on the way is not held at the new spot (census run 5, F4).
        spot_now = spot_of(conn, here) if here else None
        cur = spot_key(spot_now)
        walked_off = bool(cur and isinstance(state.get("spot"), dict)
                          and not same_spot(conn, state["spot"], cur, spot_now, walked=True))
        # A move takes only the player's party with them (census run 7, T3-T6: the smith the player had
        # been talking to was shown at the bakery's counter after the walk, filed there, held "with you"
        # and sold the bread). Someone else the story carried to the new spot is not held there: the
        # seating below sends them back to where their day has them. Someone bound at the new spot this
        # turn (a knock's answer, a figure: away "with the player" here) stays.
        left_behind: list[str] = []
        party = _party_cast_ids(conn) if here and place and here != place else set()
        away_here: set[str] = set()
        if here and place and here != place:
            for pid, entry in day_plan._away(conn).items():
                if isinstance(entry, dict) and str(entry.get("where") or "").startswith("with the player") \
                        and same_spot(conn, entry.get("at"), cur, spot_now, walked=True):
                    away_here.add(str(pid))
        if place:
            for row in conn.execute(
                "SELECT * FROM npcs WHERE COALESCE(cast_id, '') != '' AND (location_id = ? OR location_id = ?)",
                (place, here),
            ).fetchall():
                rid, cid, name = int(row["id"]), str(row["cast_id"]), str(row["name"] or "")
                carried = False
                if here != place and int(row["location_id"] or 0) == here and rid in with_ids \
                        and cid not in party and cid not in away_here:
                    person = census.person(conn, cid)
                    if person is not None and plan_place(conn, person, minute) != here:
                        carried = True
                        left_behind.append(name)
                if rid in with_ids and int(row["location_id"] or 0) == here and (not walked_off or here != place) \
                        and not carried:
                    held[str(rid)] = here
                # The name told by the story. Written by the player it is not learned (Stell, 2026-12-15: a name
                # not yet learned plays no turn, app/unmet_names.py); a code tag (@B) is only a reference.
                if cid not in known and name_told(text, name, str(player_input or "")):
                    known.add(cid)
                    _report()["named"].append(name)
                # The story took them from the place they were seated at (not the player's walk):
                # their day does not pull them back for a while.
                if int(row["location_id"] or 0) != place and int(row["location_id"] or 0) == here and here != place \
                        and rid in with_ids and not carried:
                    day_plan.mark_elsewhere(conn, cid, f"with the player at {here}", until=minute + STORY_AWAY_MINUTES,
                                            at=cur)
                    _report()["story_moved"].append(name)
        if left_behind:
            turn_ledger.note("census", "not_carried", people=left_behind[:12],
                             why="only the player's party moves with the player; their day has them elsewhere")
        state["held"] = held
        state["held_at"] = cur
        state["known"] = sorted(known)
        if here:
            story = note_story_venues(conn, here, text, int(turn or 0))
            if story:
                state["story_venues"] = {"place": here, "plots": story, "turn": _turn_now(conn)}
            elif isinstance(state.get("story_venues"), dict) and int(state["story_venues"].get("place") or 0) != here:
                state.pop("story_venues", None)
        save_state(conn, state)
        forget_figures(conn, spot_of(conn, here) if here else None, _turn_now(conn))
        sync_deaths(conn)
        if here and here != place:
            # The turn's rewind record was taken before this: the rows the seating
            # changes go into it now, so a rewind puts them back.
            moved_rows: dict[str, list[dict[str, Any]]] = {}
            seat_turn(conn, pre_rows=moved_rows, reason="after_move")
            from app import world as W

            W._amend_last_snapshot(conn, moved_rows, turn=int(turn or 0))
        if here:
            note_scene(conn, spot_of(conn, here), text, _turn_now(conn))
    except Exception as exc:
        turn_ledger.note("census", "after_turn_failed", error=f"{type(exc).__name__}: {exc}"[:200])
    finally:
        _flush_report()
        set_turn_text("", "")


# ---------------------------------------------------------------------------
# Where a known person is, when the player's line names them and they are not here
# ---------------------------------------------------------------------------

WHEREABOUTS_MAX = 2


def _hhmm(minute_of_day: int) -> str:
    m = int(minute_of_day) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


def _plot_label(conn, spot: dict[str, Any], tile, n: int) -> str:
    """A plot as the narrator may call it: its place row's name, else its grid name, else its kind."""
    from app import venues

    cell = spot.get("cell") or {}
    try:
        _ref, row_id = _plot_location(conn, str(spot["city_id"]), cell, int(n))
    except Exception:
        row_id = 0
    if row_id:
        row = conn.execute("SELECT name, code FROM locations WHERE id = ?", (int(row_id),)).fetchone()
        if row is not None and str(row["name"] or "").strip():
            return f"{row['name']} [[{row['code']}]]" if str(row["code"] or "") else str(row["name"])
    plot = (tile.plots.get(int(n)) if tile is not None else None) or {}
    if str(plot.get("name") or "").strip():
        return str(plot["name"]).strip()
    kind = str(tile.kind.get(int(n), "") if tile is not None else "") or str(plot.get("k") or "")
    return f"a {venues.kind_label(kind)}" if kind else "a house"


def whereabouts(conn, person: dict[str, Any], minute: int | None = None, info: dict[str, Any] | None = None) -> str:
    """Where a census person's day has them now, in plain words ("asleep at home (Thornhallow Jeweller [[L8]])",
    "at work at <place>", "eating at <place> until 13:00", "walking to <place>"); "" when the engine cannot say.

    ``info`` (optional) gets the plot they are at ("plot"), its label and kind, and what they are doing.
    """
    from app import day_plan

    info = info if info is not None else {}

    minute = _minute(conn) if minute is None else int(minute)
    if str(person["id"]) in day_plan.away_ids(conn, minute):
        return ""  # with the player or on the story's business: not the day plan's to say
    located = _cell_of(conn, person)
    if located is None:
        return ""
    city, cell = located
    day, at = day_plan._split(minute)
    try:
        tile, today = day_plan._tile_day(conn, str(person["city_id"]), int(person["cx"]), int(person["cy"]), day)
    except Exception:
        return ""
    plan = today.plans.get(str(person["id"])) if today is not None else None
    if plan is None:
        return ""
    where = day_plan.where(person, plan, at)
    spot = {"city_id": str(person["city_id"]), "cell": cell}
    doing = str(where.get("doing") or "").strip()
    home = person.get("home")
    work = person.get("workplace")
    if where.get("at") == "plot":
        n = int(where["plot"])
        label = _plot_label(conn, spot, tile, n)
        info.update({"plot": n, "label": label, "doing": doing,
                     "kind": str(tile.kind.get(n, "") or (tile.plots.get(n) or {}).get("k") or "")})
        if home is not None and n == int(home):
            if doing == "sleeping":
                return f"asleep at home ({label})"
            return f"at home ({label})" if doing in ("", "home", "at home") else f"{doing} at home ({label})"
        if work is not None and n == int(work) and doing in ("working", ""):
            return f"at work at {label}"
        until = where.get("until")
        tail = f" until {_hhmm(int(until))}" if until is not None else ""
        return f"{doing or 'staying'} at {label}{tail}"
    if where.get("at") == "out":
        return f"{doing or 'standing'} outside {_plot_label(conn, spot, tile, int(where['plot']))}"
    if where.get("at") == "street" and where.get("to") is not None:
        return f"walking to {_plot_label(conn, spot, tile, int(where['to']))}"
    return ""


def _line_goes_to(line: str, info: dict[str, Any]) -> bool:
    """The player's line names the place a person is at: its name's own words, or its kind ("the jeweller")."""
    from app import venues

    low = _flat(line).lower()
    if not low or info.get("plot") is None:
        return False
    label = re.sub(r"\s*\[\[[^\]]*\]\]", "", str(info.get("label") or "")).strip().lower()
    if label and not label.startswith("a ") and label in low:
        return True
    kind = str(info.get("kind") or "")
    words = {kind.replace("_", " ")} | ({venues.kind_label(kind)} if kind else set())
    return any(w and re.search(r"(?<![\w'])" + re.escape(w.lower()) + r"(?:'?s)?(?![\w'])", low) for w in words)


def whereabouts_facts(conn, codes: Iterable[str], line: str = "") -> list[str]:
    """For people the player's line names (by code) who are census people the player has met and are not at the
    player's spot: "Edgar Cotton [[O]] is not here: asleep at home (Thornhallow Jeweller [[L8]])." (census run 5, F6).

    Not here: their row is at another place, or (on a street, where the town's
    street is one place row) they were not seated in view this turn. Left out:
    someone awake at the very place the line goes to (``line`` names it: the
    walk brings them together, and the seating after the move hands them).
    At most WHEREABOUTS_MAX; each is noted ``census/whereabouts_told``.
    """
    from app import census
    from app import world as W

    out: list[str] = []
    row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    here = int(row[0] or 0) if row else 0
    spot = spot_of(conn, here) if here else None
    if spot is None:
        return out
    state = load_state(conn)
    seated_here = set(str(k) for k in (state.get("doing") or {})) if int(state.get("place") or 0) == here else set()
    minute = _minute(conn)
    seen: set[str] = set()
    for code in codes:
        code = str(code or "").strip().upper()
        if not code or code in seen or len(out) >= WHEREABOUTS_MAX:
            continue
        seen.add(code)
        npc = conn.execute("SELECT * FROM npcs WHERE code = ?", (code,)).fetchone()
        if npc is None or not str(npc["cast_id"] or "") or W._dead_row(npc):
            continue
        if int(npc["location_id"] or 0) == here and (spot.get("plot") is not None or str(npc["id"]) in seated_here):
            continue  # here
        person = census.person(conn, str(npc["cast_id"]))
        if person is None or not _alive(conn, person):
            continue
        info: dict[str, Any] = {}
        said = whereabouts(conn, person, minute, info)
        if not said:
            continue
        if line and info.get("doing") != "sleeping" and _line_goes_to(line, info):
            turn_ledger.note("census", "whereabouts_meets_there", person=str(npc["name"]), where=said[:120])
            continue
        fact = f"{npc['name']} [[{npc['code']}]] is not here: {said}."
        out.append(fact)
        turn_ledger.note("census", "whereabouts_told", person=str(npc["name"]), fact=fact[:200])
    return out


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
