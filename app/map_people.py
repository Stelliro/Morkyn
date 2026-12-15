"""
The people in view on the Settlement map's streets (Stell, 2026-12-15).

"the player should never need to type the @B call we need a way to be able to select them on the map, maybe putting
it in the text input for them." Earlier: "make npcs visible on the map within a certain radius of the player", and of
a person whose name is not known, "when the player is not hovering over the individual on the map, the name or title
should not appear."

``people_on_map(conn)`` is what GET /api/town/people sends the page: each living person at the player's place whom
the census counts as in view (the same rule as the narrator's: the place's rows less
``census_play.out_of_view_ids``), with their code, the label the player may see (app/shown_as.py: the name only
when known), where on the town grid they stand, whether they are a foe of the open fight, and what they are seen
doing. The page draws a marker for each and puts ``@<code>`` in the player's line on a click. Nothing here is handed
to the narrator and nothing is written. With the census off nothing is sent. Between a click-walk along the street
and the next turn (the seating is still the last spot's), a census person on the street is sent only when the street
view sees them from the new spot.

Where a person stands (fine tiles of the player's town cell, as the town view's plots and the player):
  * someone the street view sees walking or outdoors: their own tile;
  * a keeper or staff seen at an open shop from the street, or someone at an open-air plot: that plot's door;
  * with the player inside a plot: the middle of that plot;
  * anyone else (held "with you", the party, a road outsider, a foe): the player's own tile.
"""
from __future__ import annotations

from typing import Any


def _off(reason: str) -> dict[str, Any]:
    return {"available": False, "reason": reason, "people": []}


def _tile_xy(tile, index: int) -> tuple[float, float]:
    return float(index % tile.side), float(index // tile.side)


def people_on_map(conn) -> dict[str, Any]:
    """{"available", "city_id", "cx", "cy", "people": [{code, npc_id, name, shown_as, known, role, doing, foe, cx,
    cy, fx, fy, plot, at}]}; ``available`` False (and no people) off the census or off any town spot."""
    from app import census

    if not census.enabled():
        return _off("census off")
    from app import census_play, shown_as
    from app import town_moves as tm
    from app import world as W
    from app.encounter_board import load_encounter

    spot = census_play.spot_of(conn)
    if spot is None:
        return _off("not on a town spot")
    here = int(spot["location_id"])
    unseen = census_play.out_of_view_ids(conn, here)
    rows = [r for r in conn.execute("SELECT * FROM npcs WHERE location_id = ? ORDER BY id", (here,)).fetchall()
            if int(r["id"]) not in unseen and not W._dead_row(r)]
    if not rows:
        return {"available": True, "city_id": str(spot["city_id"]), "cx": int(spot["cx"]), "cy": int(spot["cy"]),
                "people": []}
    folk = shown_as.people(conn)
    state = census_play.load_state(conn)
    same_place = int(state.get("place") or 0) == here
    doing = state.get("doing") if same_place and isinstance(state.get("doing"), dict) else {}
    board = load_encounter(conn)
    foes = {str(f.get("code") or "").upper() for f in (board.get("foes") or []) if isinstance(f, dict)} \
        if board.get("active") else set()

    seated_here = same_place and census_play.same_spot(conn, state.get("spot"), census_play.spot_key(spot), spot)

    # Where the census puts each census person now (the seating's own minute when the seating is this spot's).
    tile = census_play._tile_map(conn, spot)
    minute = int(state["minute"]) if seated_here and state.get("minute") is not None else None
    try:
        seen = {str(p["id"]): p for p in census_play.people_at(conn, spot, minute)}
    except Exception:
        seen = {}
    pos = tm.get_position(conn) or {}
    if str(pos.get("city_id") or "") == str(spot["city_id"]) and int(pos.get("cx") or 0) == int(spot["cx"]) \
            and int(pos.get("cy") or 0) == int(spot["cy"]):
        you = (float(pos.get("fx") or 0), float(pos.get("fy") or 0))
    elif spot.get("point") is not None:
        you = (float(spot["point"][0]), float(spot["point"][1]))
    else:
        you = None
    inside: tuple[float, float] | None = None
    plot_ref_of: dict[int, str] = {}
    if spot.get("plot") is not None and tile is not None:
        plot = tile.plots.get(int(spot["plot"])) or {}
        r = plot.get("r") or []
        if len(r) == 4:
            inside = (float(r[0]) + (float(r[2]) - 1) / 2.0, float(r[1]) + (float(r[3]) - 1) / 2.0)
        elif int(spot["plot"]) in tile.front:
            inside = _tile_xy(tile, tile.front[int(spot["plot"])])
        if you is None:
            you = inside

    def plot_ref(n: int) -> str:
        if n not in plot_ref_of:
            try:
                from app import town_grid as tg

                local = (spot.get("cell") or {}).get("local") or [0, 0]
                plot_ref_of[n] = tg.plot_id(str(spot["city_id"]), local, int(n))
            except Exception:
                plot_ref_of[n] = ""
        return plot_ref_of[n]

    # After a click-walk along the street (no turn yet) the seating is still the last spot's, and out_of_view_ids
    # then rules nobody out (it only judges its own spot): the town's street row holds everyone filed there. Until
    # the next turn seats this spot, a census person on a street is in view only when the street view sees them
    # from here now; the party and anyone held with the player stay.
    street = spot.get("plot") is None and spot.get("point") is not None
    try:
        party = {int(r[0]) for r in conn.execute("SELECT npc_id FROM party_members")}
    except Exception:
        party = set()

    out: list[dict[str, Any]] = []
    for row in rows:
        rid = int(row["id"])
        cast_id = str(row["cast_id"] or "")
        if street and not seated_here and cast_id and cast_id not in seen and rid not in party \
                and doing.get(str(rid)) != "with you":
            continue
        entry = folk.get(rid)
        code = str(row["code"] or "").upper()
        if entry is None or not code:
            continue
        known = bool(entry["known"])
        label = str(entry["shown_as"] or "")
        role = str(row["role"] or "") if (known or entry.get("job_seen")) else ""
        if entry.get("foe_word"):
            role = str(entry["foe_word"])
        where: tuple[float, float] | None = None
        at = "with_you"
        plot = ""
        person = seen.get(str(row["cast_id"] or "")) if str(row["cast_id"] or "") else None
        if person is not None and tile is not None:
            if spot.get("plot") is not None and inside is not None:
                where, at, plot = inside, "inside", plot_ref(int(spot["plot"]))
            elif person.get("x") is not None and person.get("y") is not None:
                where, at = (float(person["x"]), float(person["y"])), "street"
                if person.get("plot") is not None:
                    plot = plot_ref(int(person["plot"]))
            elif person.get("plot") is not None and int(person["plot"]) in tile.front:
                where, at = _tile_xy(tile, tile.front[int(person["plot"])]), "door"
                plot = plot_ref(int(person["plot"]))
        if where is None:
            where = you
        # What they are seen doing: this spot's seating line; before the spot is seated, the street view's own.
        seen_doing = str(doing.get(str(rid)) or "")
        if not seated_here and seen_doing != "with you":
            seen_doing = str((person or {}).get("doing") or "")
        if where is None:
            continue
        out.append({
            "code": code,
            "npc_id": rid,
            "name": label,
            "shown_as": label,
            "known": known,
            "role": role,
            "doing": seen_doing,
            "foe": code in foes,
            "cx": int(spot["cx"]),
            "cy": int(spot["cy"]),
            "fx": round(where[0], 2),
            "fy": round(where[1], 2),
            "plot": plot,
            "at": at,
        })
    return {"available": True, "city_id": str(spot["city_id"]), "cx": int(spot["cx"]), "cy": int(spot["cy"]),
            "people": out}
