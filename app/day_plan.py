"""
Where each census person is, from the clock (docs/PremadePeople.md 4.3, slice B).

Stell (2026-12-05): people are "spawned into buildings and such, trade routes
and all, how long it takes them to do things, what time they will likely be
where". Nothing is simulated in the background: a person's day is a pure
function of the world seed, their census row and their town tile, and their
position at any minute is read off that day.

  * ``plan_for(person, tile_plots, seed, day=None)``: one person's day as an
    ordered list of stops covering 00:00-24:00 with no gap or overlap: asleep
    at home, at work in the window app/shifts.py gives their trade (a keeper
    keeps their venue's opening hours, app/venues.py, so a shop the engine
    calls open has its keeper in it), a meal, maybe an evening place (a tavern,
    inn, temple, shrine or market of their own tile, picked by seed), with
    walking legs between stops timed by the town grid's own road distances
    (app/town_grid.tile_minutes, the same rounding app/town_moves._walk uses).
    Households without a trade (children, the old) get a home / market /
    home day. ``day`` adds the day's small variation (leaving a little early or
    late, skipping the tavern), keyed on person id + day; never across midnight,
    so yesterday's 23:59 and today's 00:00 agree.
  * ``where(person, plan, minute_of_day, day)``: in a plot, or on the street
    between two plots with the progress and heading, and what they are doing.
  * ``who_is_at`` / ``who_is_on_street``: the living census people at a plot,
    or passing near a point, now. One tile's people are read once
    (census.people_of_tile) and its plans are cached per day.
  * ``meetings_on_walk``: the people whose walking legs cross the player's path
    in the same minutes; each crossing is a seeded roll whose chance rises with
    the person's affinity toward the player and falls with dislike (Stell: "if
    high, higher chance, if low, lower chance. an avoidance factor").

The dead never appear, nor anyone marked elsewhere (``mark_elsewhere``: a
settings row, so a slot and a rewind carry it). Behind AI_RPG_CENSUS like the
census itself; nothing here reaches the narrator or writes to ``npcs``.
"""
from __future__ import annotations

import bisect
import heapq
import json
import math
import random
import threading
from collections import OrderedDict
from typing import Any, Callable, Iterable

from app import shifts, venues
from app import town_grid as tg
from app import turn_ledger
from app.rng import seed_from

MINUTES_PER_DAY = 24 * 60

# ---------------------------------------------------------------------------
# Habits (minutes). Personal values are drawn once per person; day values once
# per person and day.
# ---------------------------------------------------------------------------

PREP_MINUTES = (30, 75)            # waking to leaving for work
PREP_MIN = 20                      # the least time between waking and leaving
EARLY_JITTER_MAX = 10              # a day's early start
LATE_JITTER_MAX = 15               # a day's late finish
MEAL_MINUTES = 30                  # the meal in a long shift
MEAL_SHIFT_MIN = 6 * 60            # a shift this long has a meal in it
HOME_MEAL_MINUTES = 20             # breakfast, and supper when not out
WIND_DOWN = (15, 45)               # home late: to bed soon after
BEDTIME_PASSED = 12 * 60          # home less than this after their bedtime: it has passed, to bed now
SLEEP_MINUTES: dict[str, tuple[int, int]] = {
    "child": (600, 660), "young": (450, 540), "adult": (420, 510), "older": (450, 540),
}
BEDTIME: dict[str, tuple[int, int]] = {
    "child": (19 * 60 + 30, 20 * 60 + 30), "young": (22 * 60, 23 * 60 + 30),
    "adult": (21 * 60 + 30, 23 * 60), "older": (20 * 60 + 30, 22 * 60),
}
# Evening places: how often a person goes (a personal habit, then a daily roll)
# and for how long.
OUTING_HABIT = (0.15, 0.75)
OUTING_STAY = (60, 150)
OUTING_MIN_STAY = 30
OUTING_EARLIEST = 6 * 60           # nobody sets out for a drink before dawn
OUTING_LATEST = 23 * 60 + 45       # and everyone is home by this (no outing crosses midnight)
EVENING_NEAREST = 5                # the evening place is one of the nearest few to home
IDLE_EVENING_START = (17 * 60, 19 * 60 + 30)
# Errands to the market (idlers every day or so, workers on a long free morning).
ERRAND_START = (9 * 60, 11 * 60)
ERRAND_JITTER = 20
ERRAND_STAY = (40, 100)
ERRAND_CHANCE = 0.6
ERRAND_CHANCE_WORKER = 0.35
ERRAND_GAP_MIN = 4 * 60
ERRAND_NEAREST = 3
INFANT_DAYS = 3 * 365              # a child born in play stays at home this long
INFANT_DAY = (7 * 60, 19 * 60)

DRINK_KINDS = frozenset({"tavern", "inn", "bar"})
PRAYER_KINDS = frozenset({"temple", "shrine"})
MARKET_KINDS = frozenset({"market_hall"})
ERRAND_FALLBACK_KINDS = ("general_store", "bakery", "butcher", "diner")
CHILD_PLACE_KINDS = frozenset({"well"})

DOING_FOR_KIND = {**{k: "drinking" for k in DRINK_KINDS}, **{k: "at prayer" for k in PRAYER_KINDS},
                  **{k: "shopping" for k in MARKET_KINDS}}

# ---------------------------------------------------------------------------
# Street meetings
# ---------------------------------------------------------------------------

# The chance a crossing (the player's path and a person's leg on one road tile
# within MEET_WINDOW_MINUTES of each other) becomes a meeting.
MEET_BASE_CHANCE = 0.35
# Affinity -100..100 toward the player moves it: liking pulls them across the
# player's path, dislike steers them away (the avoidance factor).
MEET_AFFINITY_PULL = 0.30
MEET_AVOIDANCE = 0.30
MEET_CHANCE_MIN = 0.03
MEET_CHANCE_MAX = 0.90
MEET_WINDOW_MINUTES = 1.0
# Legs whose ends are this far (tiles) outside the player's path box are not checked.
LEG_BOX_MARGIN = 32
# "Passing near": the default radius, in metres, read in tiles of the cell.
STREET_RADIUS_METRES = 40

PLAN_LRU_SIZE = 18
TILE_LRU_SIZE = 9

AWAY_KEY = "census_away"

_TAG_PLAN = "day_plan"
_TAG_PLAN_DAY = "day_plan_day"
_TAG_MEET = "census_meet"

_INF = float("inf")


# ---------------------------------------------------------------------------
# Caches
# ---------------------------------------------------------------------------


class _LRU:
    def __init__(self, size: int) -> None:
        self.size = size
        self._data: OrderedDict = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            if key not in self._data:
                return None
            self._data.move_to_end(key)
            return self._data[key]

    def put(self, key, value) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self.size:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_TILES = _LRU(TILE_LRU_SIZE)
_DAYS = _LRU(PLAN_LRU_SIZE)
_GENERATION = [0]


def clear_caches() -> None:
    """Forget every cached tile map and day (the census changed under them: a rewind, a slot load)."""
    _GENERATION[0] += 1
    _TILES.clear()
    _DAYS.clear()


# ---------------------------------------------------------------------------
# The tile: plots, kinds, hours and road distances
# ---------------------------------------------------------------------------


def _plot_kind(plot: dict[str, Any]) -> str:
    vk = str(plot.get("vk") or "")
    if vk:
        return vk
    return "temple" if plot.get("k") == "temple" else ""


class TileMap:
    """One town cell as the day plans need it. Built once per cell; the town is static.

    Road distances are exact shortest paths over the cell's road tiles (the
    same 4-neighbour graph app/town_moves._bfs_path walks), answered from a
    graph of the junctions: every road tile lies on a corridor between two
    junctions, and the junctions' all-pairs distances are computed once.
    """

    def __init__(self, town: dict[str, Any]) -> None:
        self.town = town
        self.side = int(town["side"])
        self.roads = town["roads"]
        self.tile_minutes = tg.tile_minutes(self.side)
        self.plots: dict[int, dict[str, Any]] = {int(p["n"]): p for p in town.get("plots") or []}
        self.kind: dict[int, str] = {n: _plot_kind(p) for n, p in self.plots.items()}
        self.front: dict[int, int] = {}
        for n, p in self.plots.items():
            f = p.get("f")
            tile = None
            if f:
                i = int(f[1]) * self.side + int(f[0])
                if 0 <= i < len(self.roads) and self.roads[i]:
                    tile = i
            if tile is None:
                r = p.get("r") or [0, 0, 1, 1]
                found = tg._nearest_road_tile(self.roads, self.side, int(r[0] + r[2] // 2), int(r[1] + r[3] // 2))
                if found is not None:
                    tile = int(found[1]) * self.side + int(found[0])
            if tile is not None:
                self.front[n] = tile
        by_kind: dict[str, list[int]] = {}
        for n, k in self.kind.items():
            if k and n in self.front:
                by_kind.setdefault(k, []).append(n)
        self.by_kind = {k: sorted(v) for k, v in by_kind.items()}
        self.evening = sorted(n for k in (DRINK_KINDS | PRAYER_KINDS | MARKET_KINDS) for n in self.by_kind.get(k, ()))
        self.markets = list(self.by_kind.get("market_hall", ()))
        if not self.markets:
            self.markets = sorted(n for k in ERRAND_FALLBACK_KINDS for n in self.by_kind.get(k, ()))
        self.child_places = sorted(n for k in CHILD_PLACE_KINDS for n in self.by_kind.get(k, ())) or self.markets
        self._graph_built = False
        self._dist: dict[tuple[int, int], int] = {}
        self._near: dict[tuple[int, str], list[int]] = {}
        self._paths: dict[tuple[int, int], list[int]] = {}
        self._coords: dict[str, list[tuple[int, int, int]]] = {}
        self.habits: dict[tuple, Any] = {}
        self.offroad_pairs = 0

    # --- hours -----------------------------------------------------------

    def hours(self, n: int) -> tuple[int, int]:
        """(open, close) of the plot's venue, as app/town_moves._open_at reads it; (-1, -1) when always open or no venue."""
        k = self.kind.get(int(n), "")
        if not k or k not in venues.VENUE_KINDS:
            return (-1, -1)
        return venues.default_hours(k)

    def open_at(self, n: int, minute: int) -> bool:
        o, c = self.hours(n)
        return bool(venues.is_open(o, c, int(minute) % MINUTES_PER_DAY))

    def label(self, n: int) -> str:
        plot = self.plots.get(int(n)) or {}
        return str(plot.get("name") or tg._plot_label(plot) or plot.get("k") or "")

    # --- the junction graph --------------------------------------------------

    def _build_graph(self) -> None:
        side, roads = self.side, self.roads
        nb: dict[int, list[int]] = {}
        for i in range(side * side):
            if not roads[i]:
                continue
            x, y = i % side, i // side
            out = []
            if y > 0 and roads[i - side]:
                out.append(i - side)
            if x < side - 1 and roads[i + 1]:
                out.append(i + 1)
            if y < side - 1 and roads[i + side]:
                out.append(i + side)
            if x > 0 and roads[i - 1]:
                out.append(i - 1)
            nb[i] = out
        jset = {i for i, n in nb.items() if len(n) != 2}
        junctions: list[int] = sorted(jset)
        jidx = {t: k for k, t in enumerate(junctions)}
        corr_of: dict[int, tuple[int, int]] = {}
        corridors: list[tuple[int, int, int]] = []
        edges: list[dict[int, int]] = [dict() for _ in junctions]

        def link(a: int, b: int, w: int) -> None:
            if w < edges[a].get(b, 1 << 30):
                edges[a][b] = w
                edges[b][a] = w

        def trace(j: int, n: int) -> None:
            prev, cur, run = j, n, []
            while cur not in jset:
                run.append(cur)
                a, b = nb[cur]
                prev, cur = cur, (b if a == prev else a)
            cid = len(corridors)
            corridors.append((jidx[j], jidx[cur], len(run) + 1))
            for k, t in enumerate(run):
                corr_of[t] = (cid, k + 1)
            link(jidx[j], jidx[cur], len(run) + 1)

        def from_junction(j: int) -> None:
            for n in nb[j]:
                if n in jset:
                    link(jidx[j], jidx[n], 1)
                elif n not in corr_of:
                    trace(j, n)

        for j in junctions:
            from_junction(j)
        # A ring road with no junction on it: one of its tiles becomes one.
        for t in sorted(nb):
            if t not in jset and t not in corr_of:
                jset.add(t)
                jidx[t] = len(junctions)
                junctions.append(t)
                edges.append({})
                from_junction(t)
        count = len(junctions)
        dist: list[list[float]] = []
        for src in range(count):
            d = [_INF] * count
            d[src] = 0
            heap = [(0, src)]
            while heap:
                dv, v = heapq.heappop(heap)
                if dv > d[v]:
                    continue
                for w, wt in edges[v].items():
                    nd = dv + wt
                    if nd < d[w]:
                        d[w] = nd
                        heapq.heappush(heap, (nd, w))
            dist.append(d)
        self._jidx = jidx
        self._corr_of = corr_of
        self._corridors = corridors
        self._jdist = dist
        self._graph_built = True

    def _ends(self, t: int) -> tuple[tuple[int, int], ...]:
        j = self._jidx.get(t)
        if j is not None:
            return ((j, 0),)
        found = self._corr_of.get(t)
        if found is None:
            return ()
        cid, off = found
        a, b, length = self._corridors[cid]
        return ((a, off), (b, length - off))

    def tile_distance(self, s: int, t: int) -> float:
        """Road tiles on the shortest path from road tile ``s`` to road tile ``t`` (inf: not joined)."""
        if s == t:
            return 0
        if not self._graph_built:
            self._build_graph()
        best = _INF
        es, et = self._ends(s), self._ends(t)
        for x, dx in es:
            row = self._jdist[x]
            for y, dy in et:
                v = dx + row[y] + dy
                if v < best:
                    best = v
        cs, ct = self._corr_of.get(s), self._corr_of.get(t)
        if cs is not None and ct is not None and cs[0] == ct[0]:
            best = min(best, abs(cs[1] - ct[1]))
        return best

    def tiles_between(self, a: int, b: int) -> int:
        """Road tiles walked between two plots' doors (a Manhattan stand-in when the roads do not join)."""
        a, b = int(a), int(b)
        if a == b:
            return 0
        key = (a, b) if a < b else (b, a)
        found = self._dist.get(key)
        if found is not None:
            return found
        fa, fb = self.front.get(a), self.front.get(b)
        if fa is None or fb is None:
            value = 0
        else:
            d = self.tile_distance(fa, fb)
            if d == _INF:
                self.offroad_pairs += 1
                d = abs(fa % self.side - fb % self.side) + abs(fa // self.side - fb // self.side)
            value = int(d)
        self._dist[key] = value
        return value

    def walk_minutes(self, a: int, b: int) -> int:
        """Minutes to walk between two plots: the grid's tiles times its minutes per tile, rounded up as _walk does."""
        tiles = self.tiles_between(a, b)
        if tiles <= 0:
            return 0
        return max(1, int(math.ceil(tiles * self.tile_minutes - 1e-9)))

    def path(self, a: int, b: int) -> list[int]:
        """The road tiles of a walk between two plots (app/town_moves._bfs_path), cached."""
        a, b = int(a), int(b)
        key = (a, b)
        found = self._paths.get(key)
        if found is not None:
            return found
        back = self._paths.get((b, a))
        if back is not None:
            path = list(reversed(back))
        else:
            from app import town_moves as tm

            fa, fb = self.front.get(a), self.front.get(b)
            path = []
            if fa is not None and fb is not None:
                path = tm._bfs_path(self.town, fa, {fb}) or [fa, fb]
        self._paths[key] = path
        return path

    def nearest(self, home: int, group: str, candidates: list[int], k: int) -> list[int]:
        """The ``k`` candidates nearest a plot by door-to-door grid distance (ties by n), cached per plot."""
        key = (int(home), group)
        found = self._near.get(key)
        if found is not None:
            return found
        h = self.front.get(int(home))
        if h is None or not candidates:
            self._near[key] = []
            return []
        hx, hy = h % self.side, h // self.side
        coords = self._coords.get(group)
        if coords is None:
            coords = self._coords[group] = [(self.front[n] % self.side, self.front[n] // self.side, n)
                                            for n in candidates]
        out = [n for _d, n in heapq.nsmallest(k, ((abs(x - hx) + abs(y - hy), n) for x, y, n in coords))]
        self._near[key] = out
        return out


def tile_map(town: dict[str, Any]) -> TileMap:
    """A TileMap for a town grid (a stored row or generate_cell's result)."""
    return TileMap(town)


# ---------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------


def _side(x: int) -> int:
    """Which midnight-to-midnight span the moment just before ``x`` falls in."""
    return (int(x) - 1) // MINUTES_PER_DAY


class _Line:
    """Stops laid end to end from a start minute, over exactly one day (cyclic)."""

    __slots__ = ("t", "end", "items")

    def __init__(self, start: int) -> None:
        self.t = int(start)
        self.end = int(start) + MINUTES_PER_DAY
        self.items: list[list[Any]] = []

    def stay(self, until: int, plot: int, doing: str) -> None:
        until = min(int(until), self.end)
        if until > self.t:
            last = self.items[-1] if self.items else None
            if last is not None and last[2] == "plot" and last[3] == plot and last[4] == doing:
                last[1] = until
            else:
                self.items.append([self.t, until, "plot", plot, doing, None, None])
            self.t = until

    def walk(self, a: int, b: int, minutes: int, purpose: str) -> None:
        if minutes <= 0 or a == b:
            return
        until = min(self.t + int(minutes), self.end)
        if until > self.t:
            self.items.append([self.t, until, "street", a, "walking", b, purpose])
            self.t = until


def _norm(items: list[list[Any]]) -> list[dict[str, Any]]:
    """Cyclic stops onto 00:00-24:00: shifted by whole days, one stop split at midnight."""
    out: list[dict[str, Any]] = []
    for start, end, at, a, doing, b, purpose in items:
        length = end - start
        s0 = start % MINUTES_PER_DAY
        pieces = [(s0, s0 + length, s0)] if s0 + length <= MINUTES_PER_DAY else [
            (s0, MINUTES_PER_DAY, s0), (0, s0 + length - MINUTES_PER_DAY, s0 - MINUTES_PER_DAY)]
        for ps, pe, leg_start in pieces:
            if pe <= ps:
                continue
            if at == "plot":
                out.append({"start": ps, "end": pe, "at": "plot", "plot": a, "doing": doing})
            else:
                out.append({"start": ps, "end": pe, "at": "street", "from": a, "to": b, "doing": "walking",
                            "for": purpose, "leg_start": leg_start, "leg_end": leg_start + length})
    out.sort(key=lambda s: s["start"])
    return out


def _ri(r: random.Random, lo: int, hi: int) -> int:
    """A whole number lo..hi from one draw (randint is slow for a tile of thousands)."""
    return lo + int(r.random() * (hi - lo + 1))


class _Habits:
    """A person's own numbers, drawn in one fixed order so they never move."""

    __slots__ = ("prep", "sleep", "bedtime", "habit", "pick", "errand_at", "errand_pick", "evening_at", "stay_mid",
                 "wind", "kind_roll", "window", "place")

    def __init__(self, seed: int, pid: str, age: str) -> None:
        r = random.Random(seed_from(seed, _TAG_PLAN, pid))
        self.prep = _ri(r, *PREP_MINUTES)
        self.sleep = _ri(r, *SLEEP_MINUTES.get(age, SLEEP_MINUTES["adult"]))
        self.bedtime = _ri(r, *BEDTIME.get(age, BEDTIME["adult"]))
        habit = OUTING_HABIT[0] + r.random() * (OUTING_HABIT[1] - OUTING_HABIT[0])
        self.habit = 0.0 if age == "child" else habit
        self.pick = r.random()
        self.errand_at = _ri(r, *ERRAND_START)
        self.errand_pick = r.random()
        self.evening_at = _ri(r, *IDLE_EVENING_START)
        self.stay_mid = _ri(r, *OUTING_STAY)
        self.wind = _ri(r, *WIND_DOWN)
        self.kind_roll = r.random()
        # Filled on first use (they need the tile): the work window and the evening place.
        self.window: Any = False
        self.place: Any = False


class _DayRoll:
    __slots__ = ("early", "late", "go", "stay", "errand", "errand_shift", "errand_stay")

    def __init__(self, seed: int, pid: str, day: int | None) -> None:
        if day is None:
            self.early = self.late = 0
            self.go = None
            self.stay = None
            self.errand = None
            self.errand_shift = 0
            self.errand_stay = None
            return
        r = random.Random(seed_from(seed, _TAG_PLAN_DAY, pid, int(day)))
        self.early = _ri(r, 0, EARLY_JITTER_MAX)
        self.late = _ri(r, 0, LATE_JITTER_MAX)
        self.go = r.random()
        self.stay = _ri(r, *OUTING_STAY)
        self.errand = r.random()
        self.errand_shift = _ri(r, -ERRAND_JITTER, ERRAND_JITTER)
        self.errand_stay = _ri(r, *ERRAND_STAY)


def _evening_place(tile: TileMap, home: int, h: _Habits, age: str) -> int | None:
    near = tile.nearest(home, "evening", tile.evening, EVENING_NEAREST)
    if not near:
        return None
    if age == "older":
        prayer = [n for n in near if tile.kind.get(n) in PRAYER_KINDS]
        if prayer and h.kind_roll < 0.6:
            near = prayer
    return near[int(h.pick * len(near)) % len(near)]


def _outing(line: _Line, tile: TileMap, at: int, home: int, h: _Habits, d: _DayRoll, age: str,
            bed_limit: int) -> bool:
    """Maybe go from ``at`` to the evening place and home. True when they went."""
    if age == "child":
        return False
    if h.place is False:
        h.place = _evening_place(tile, home, h, age)
    place = h.place
    if place is None:
        return False
    goes = (d.go < h.habit) if d.go is not None else (h.habit >= 0.5)
    if not goes:
        return False
    t = line.t
    w1, w2 = tile.walk_minutes(at, place), tile.walk_minutes(place, home)
    arrive = t + w1
    clock = arrive % MINUTES_PER_DAY
    if clock < OUTING_EARLIEST:
        return False
    day_end = (t // MINUTES_PER_DAY) * MINUTES_PER_DAY + OUTING_LATEST
    latest_home = min(day_end, bed_limit, line.end - PREP_MIN)
    latest_leave = latest_home - w2
    o, c = tile.hours(place)
    if o >= 0 and c >= 0 and o != c:
        if not venues.is_open(o, c, clock):
            return False
        latest_leave = min(latest_leave, arrive + (c - clock) % MINUTES_PER_DAY)
    stay = d.stay if d.stay is not None else h.stay_mid
    stay = min(stay, latest_leave - arrive)
    if stay < OUTING_MIN_STAY:
        return False
    purpose = DOING_FOR_KIND.get(tile.kind.get(place, ""), "idle")
    line.walk(at, place, w1, purpose)
    line.stay(arrive + stay, place, purpose)
    line.walk(place, home, w2, "home")
    return True


def _errand(line: _Line, tile: TileMap, home: int, h: _Habits, d: _DayRoll, age: str, start: int,
            limit: int, chance: float) -> None:
    """Maybe walk to the market (a well for a child) between ``start`` and ``limit`` and back."""
    places = tile.child_places if age == "child" else tile.markets
    if not places:
        return
    goes = (d.errand < chance) if d.errand is not None else (chance >= 0.5)
    if not goes:
        return
    near = tile.nearest(home, "child" if age == "child" else "market", places, ERRAND_NEAREST)
    if not near:
        return
    place = near[int(h.errand_pick * len(near)) % len(near)]
    w = tile.walk_minutes(home, place)
    depart = max(line.t, start + d.errand_shift)
    if _side(depart + 1) != _side(start + 1):
        depart = max(line.t, start)
    arrive = depart + w
    stay = d.errand_stay if d.errand_stay is not None else (ERRAND_STAY[0] + ERRAND_STAY[1]) // 2
    o, c = tile.hours(place)
    clock = arrive % MINUTES_PER_DAY
    if o >= 0 and c >= 0 and o != c:
        if not venues.is_open(o, c, clock):
            return
        stay = min(stay, (c - clock) % MINUTES_PER_DAY)
    day_end = (depart // MINUTES_PER_DAY) * MINUTES_PER_DAY + OUTING_LATEST
    if arrive + stay + w > min(limit, day_end) or stay < OUTING_MIN_STAY:
        return
    doing = "idle" if age == "child" else "shopping"
    line.stay(depart, home, "idle")
    line.walk(home, place, w, "errand")
    line.stay(arrive + stay, place, doing)
    line.walk(place, home, w, "home")


def _bed_after(line: _Line, t: int, h: _Habits) -> int:
    """When someone home at ``t`` goes to bed: their own bedtime, earlier when the next start needs a full sleep.

    Home after their bedtime (a late shift, a night watch): to bed after winding down.
    """
    since = (t - h.bedtime) % MINUTES_PER_DAY
    if since < BEDTIME_PASSED:
        return t + h.wind
    preferred = t + (MINUTES_PER_DAY - since)
    latest = line.end - h.prep - h.sleep
    return max(t, min(preferred, latest))


def _home_night(line: _Line, tile: TileMap, home: int, h: _Habits, d: _DayRoll, age: str, been_out: bool,
                errands: bool) -> None:
    """From arriving home: supper, the evening, sleep, breakfast, then home (or an errand) until the line ends."""
    t = line.t
    sleep_start = max(t + (0 if been_out else HOME_MEAL_MINUTES), _bed_after(line, t, h))
    if not been_out:
        line.stay(min(t + HOME_MEAL_MINUTES, sleep_start), home, "eating")
    line.stay(sleep_start, home, "idle")
    wake = min(sleep_start + h.sleep, line.end - PREP_MIN)
    line.stay(wake, home, "sleeping")
    line.stay(line.t + HOME_MEAL_MINUTES, home, "eating")
    if errands and line.end - line.t >= ERRAND_GAP_MIN:
        start = line.t + 30
        _errand(line, tile, home, h, d, age, start, line.end - 30, ERRAND_CHANCE_WORKER)
    line.stay(line.end, home, "idle")


def _work_window(person: dict[str, Any], tile: TileMap, seed: int) -> tuple[int, int, bool] | None:
    """(start, end, stays_put) of a person's work, or None for no work.

    A keeper of a venue with opening hours works those hours (the shop the
    engine calls open has its keeper in it); a keeper of an always-open venue
    works their trade's shift and never leaves the plot.
    """
    if str(person.get("age_band") or "") == "child":
        return None
    trade = str(person.get("trade") or "")
    wp = person.get("workplace")
    if person.get("role") == "keeper" and wp is not None:
        o, c = tile.hours(int(wp))
        if tile.kind.get(int(wp), "") in venues.VENUE_KINDS:
            if o >= 0 and c >= 0 and o != c:
                return o, c, False
            shift = shifts.shift_for(trade, str(person["id"]), seed)
            s, e = (shift[0], shift[1]) if shift else shifts._DAY_SHIFT[0]
            return s, e, True
    shift = shifts.shift_for(trade, str(person["id"]), seed)
    if shift is None:
        return None
    return shift[0], shift[1], False


def plan_for(person: dict[str, Any], tile_plots: Any, seed: int, day: int | None = None) -> dict[str, Any]:
    """One person's day: {"person", "day", "kind", "stops"}; the stops cover 00:00-24:00 in order.

    ``tile_plots`` is the person's town cell: a TileMap, or the town grid dict.
    ``person`` is a census row (census.people_of_tile / census.person): its
    id, home and workplace (plot n), trade, role, age_band and born_day.
    ``day`` None is their ordinary day; a day number adds that day's variation.
    A stop is {"start", "end", "at": "plot", "plot", "doing"} or a walking leg
    {"start", "end", "at": "street", "from", "to", "for", "leg_start", "leg_end"}
    (the whole leg's minutes when midnight splits it).
    """
    tile = tile_plots if isinstance(tile_plots, TileMap) else TileMap(tile_plots)
    pid = str(person["id"])
    age = str(person.get("age_band") or "adult")
    home = int(person["home"])
    seed = int(seed)
    hkey = (seed, pid, age, str(person.get("trade") or ""), str(person.get("role") or ""), person.get("workplace"), home)
    h = tile.habits.get(hkey)
    if h is None:
        h = tile.habits[hkey] = _Habits(seed, pid, age)
    d = _DayRoll(seed, pid, day)
    born = int(person.get("born_day") or 0)
    if born > 0 and age == "child" and (day is None or int(day) - born < INFANT_DAYS):
        line = _Line(INFANT_DAY[0])
        line.stay(INFANT_DAY[1], home, "idle")
        line.stay(line.end, home, "sleeping")
        return {"person": pid, "day": day, "kind": "infant", "stops": _norm(line.items)}
    if h.window is False:
        h.window = _work_window(person, tile, seed)
    window = h.window
    if window is None:
        return {"person": pid, "day": day, "kind": "home", "stops": _norm(_idle_day(tile, home, h, d, age).items)}
    s, e, stays_put = window
    wp = person.get("workplace")
    wp = int(wp) if wp is not None and int(wp) in tile.plots else home
    keeper = person.get("role") == "keeper" and wp == home
    e = e if e > s else e + MINUTES_PER_DAY
    w_in = tile.walk_minutes(home, wp)
    w_out = w_in
    early = 0 if keeper else d.early
    if _side(s - early - w_in) != _side(s - w_in) or _side(s - early) != _side(s):
        early = 0
    line = _Line(s - early - w_in)
    line.walk(home, wp, w_in, "work")
    if e - s >= MEAL_SHIFT_MIN:
        mid = s + (e - s) // 2 - MEAL_MINUTES // 2
        line.stay(mid, wp, "working")
        line.stay(mid + MEAL_MINUTES, wp, "eating")
    late = 0 if keeper else d.late
    if _side(e + late) != _side(e) or _side(e + late + w_out) != _side(e + w_out):
        late = 0
    line.stay(e + late, wp, "working")
    if stays_put:
        # An always-open venue: the keeper sleeps and eats there.
        line.stay(line.t + HOME_MEAL_MINUTES, wp, "eating")
        _home_night(line, tile, wp, h, d, age, True, False)
        kind = "keeper"
    else:
        bed_limit = _bed_after(line, line.t, h)
        went = _outing(line, tile, wp, home, h, d, age, bed_limit)
        if not went:
            line.walk(wp, home, w_out, "home")
        _home_night(line, tile, home, h, d, age, went, True)
        kind = "keeper" if person.get("role") == "keeper" else "worker"
    return {"person": pid, "day": day, "kind": kind, "stops": _norm(line.items)}


def _idle_day(tile: TileMap, home: int, h: _Habits, d: _DayRoll, age: str) -> _Line:
    """No work: up, a market errand (a child to the well), maybe an evening place, to bed at their hour."""
    wake = (h.bedtime + h.sleep) % MINUTES_PER_DAY
    line = _Line(wake)
    line.stay(wake + HOME_MEAL_MINUTES, home, "eating")
    bed = wake + (h.bedtime - wake) % MINUTES_PER_DAY
    errand_at = wake + (h.errand_at - wake) % MINUTES_PER_DAY
    _errand(line, tile, home, h, d, age, errand_at, bed, ERRAND_CHANCE)
    if age != "child":
        evening = wake + (h.evening_at - wake) % MINUTES_PER_DAY
        if line.t <= evening < bed:
            line.stay(evening, home, "idle")
            _outing(line, tile, home, home, h, d, age, bed)
    line.stay(max(bed, line.t), home, "idle")
    line.stay(line.end, home, "sleeping")
    return line


# ---------------------------------------------------------------------------
# Where, now
# ---------------------------------------------------------------------------


def _stop_at(plan: dict[str, Any], minute: int) -> dict[str, Any] | None:
    stops = plan.get("stops") or []
    starts = plan.get("_starts")
    if starts is None:
        starts = plan["_starts"] = [s["start"] for s in stops]
    i = bisect.bisect_right(starts, int(minute)) - 1
    if 0 <= i < len(stops) and stops[i]["start"] <= minute < stops[i]["end"]:
        return stops[i]
    return None


def where(person: dict[str, Any], plan: dict[str, Any], minute_of_day: int, day: int | None = None) -> dict[str, Any]:
    """Where the person is at this minute of the plan's day, and what they are doing.

    {"at": "plot", "plot", "doing"} or {"at": "street", "from", "to",
    "progress" 0..1, "heading", "doing": "walking", "for"}. The dead (died by
    ``day``) give {"at": "none", "doing": "dead"}.
    """
    died = int(person.get("died_day") or 0)
    if died and (day is None or died <= int(day)):
        return {"at": "none", "doing": "dead"}
    if day is not None and plan.get("day") is not None and int(plan["day"]) != int(day):
        raise ValueError(f"the plan is for day {plan['day']}, not {day}")
    minute = int(minute_of_day) % MINUTES_PER_DAY
    stop = _stop_at(plan, minute)
    if stop is None:
        return {"at": "none", "doing": "unknown"}
    if stop["at"] == "plot":
        return {"at": "plot", "plot": stop["plot"], "doing": stop["doing"], "until": stop["end"]}
    span = max(1, stop["leg_end"] - stop["leg_start"])
    progress = max(0.0, min(1.0, (minute - stop["leg_start"]) / span))
    return {"at": "street", "from": stop["from"], "to": stop["to"], "progress": round(progress, 4),
            "heading": stop["to"], "doing": "walking", "for": stop["for"], "until": stop["end"]}


# ---------------------------------------------------------------------------
# Elsewhere
# ---------------------------------------------------------------------------


def _away(conn) -> dict[str, dict[str, Any]]:
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (AWAY_KEY,)).fetchone()
        data = json.loads(str(row[0] or "{}")) if row else {}
    except Exception:
        data = {}
    return data if isinstance(data, dict) else {}


def away_ids(conn, abs_minute: int) -> set[str]:
    """Census ids marked elsewhere at this minute."""
    now = int(abs_minute)
    return {pid for pid, entry in _away(conn).items()
            if isinstance(entry, dict) and (int(entry.get("until") or 0) <= 0 or int(entry["until"]) > now)}


def mark_elsewhere(conn, person_id: str, where_text: str, *, until: int = 0) -> None:
    """Take a census person out of their day (travelling, in the player's party, locked up) until ``until`` (0: until cleared)."""
    data = _away(conn)
    data[str(person_id)] = {"where": str(where_text or "")[:80], "until": int(until or 0)}
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (AWAY_KEY, json.dumps(data, ensure_ascii=True, sort_keys=True)))


def clear_elsewhere(conn, person_id: str) -> None:
    data = _away(conn)
    if data.pop(str(person_id), None) is not None:
        conn.execute("UPDATE settings SET value = ? WHERE key = ?", (json.dumps(data, ensure_ascii=True, sort_keys=True), AWAY_KEY))


# ---------------------------------------------------------------------------
# A tile's day: every living person's plan, indexed
# ---------------------------------------------------------------------------


class _Day:
    __slots__ = ("people", "plans", "by_plot", "legs", "leg_starts", "skipped")

    def __init__(self) -> None:
        self.people: dict[str, dict[str, Any]] = {}
        self.plans: dict[str, dict[str, Any]] = {}
        self.by_plot: dict[int, list[tuple[int, int, str, str]]] = {}
        self.legs: list[tuple] = []
        self.leg_starts: list[int] = []
        self.skipped = 0


def _census_meta(conn) -> dict[str, str]:
    from app import census

    return census._meta(conn)


def _load_town(conn, city_id: str, cx: int, cy: int, world: dict[str, Any] | None, meta: dict[str, str]):
    """The cell's town grid: the stored row (decoded on its own, never into town_grid's cache), else generated."""
    map_id = str((world or {}).get("id") or meta.get("world") or "")
    row = None
    if map_id and not map_id.startswith("seed:"):
        try:
            row = conn.execute("SELECT * FROM town_cells WHERE map_id = ? AND cx = ? AND cy = ?",
                               (map_id, int(cx), int(cy))).fetchone()
        except Exception:
            row = None
    if row is not None:
        return tg.decode_row(row, [0, 0])
    chart = world
    if chart is None and map_id and not map_id.startswith("seed:"):
        from app.tile_world import get_map

        chart = get_map(map_id, conn=conn)
    if not chart:
        return None
    located = tg._locate(chart, int(cx), int(cy))
    if not located:
        return None
    city, cell = located
    if str(city.get("id") or "") != str(city_id):
        return None
    return tg.generate_cell(chart, city, cell, str(meta.get("era") or ""), culture=str(meta.get("culture") or "common"))


def _tile(conn, city_id: str, cx: int, cy: int, world: dict[str, Any] | None, meta: dict[str, str]) -> TileMap | None:
    map_id = str((world or {}).get("id") or meta.get("world") or "")
    try:
        sig = tg._row_signature(conn, map_id, cx, cy)
        sig = tuple(sig) if sig is not None else None
    except Exception:
        sig = None
    key = (tg._db_key(conn), map_id, str(city_id), int(cx), int(cy), sig, _GENERATION[0])
    found = _TILES.get(key)
    if found is not None:
        return found
    town = _load_town(conn, city_id, cx, cy, world, meta)
    if town is None:
        turn_ledger.note("census", "day_plan_no_town", city_id=city_id, cx=cx, cy=cy)
        return None
    tile = TileMap(town)
    _TILES.put(key, tile)
    return tile


def _tile_day(conn, city_id: str, cx: int, cy: int, day: int, world: dict[str, Any] | None = None
              ) -> tuple[TileMap | None, _Day | None]:
    from app import census

    meta = _census_meta(conn)
    if not meta.get("world"):
        return None, None
    numbers = census.tile_numbers(conn, city_id, cx, cy)
    if numbers is None:
        return None, None
    tile = _tile(conn, city_id, cx, cy, world, meta)
    if tile is None:
        return None, None
    key = (tg._db_key(conn), str(meta.get("world")), str(city_id), int(cx), int(cy), int(day),
           tuple(numbers[k] for k in ("population", "born", "died", "last_day")), _GENERATION[0])
    found = _DAYS.get(key)
    if found is not None:
        return tile, found
    seed = int(meta.get("seed") or 1)
    out = _Day()
    for person in census.people_of_tile(conn, city_id, cx, cy):
        if int(person.get("home")) not in tile.plots:
            out.skipped += 1
            continue
        plan = plan_for(person, tile, seed, day)
        pid = str(person["id"])
        out.people[pid] = person
        out.plans[pid] = plan
        for stop in plan["stops"]:
            if stop["at"] == "plot":
                out.by_plot.setdefault(stop["plot"], []).append((stop["start"], stop["end"], pid, stop["doing"]))
            else:
                out.legs.append((stop["start"], stop["end"], stop["leg_start"], stop["leg_end"], pid, stop["from"],
                                 stop["to"], stop["for"]))
    out.legs.sort()
    out.leg_starts = [leg[0] for leg in out.legs]
    if out.skipped:
        turn_ledger.note("census", "day_plan_people_off_grid", city_id=city_id, cx=cx, cy=cy, skipped=out.skipped)
    _DAYS.put(key, out)
    return tile, out


def _split(abs_minute: int) -> tuple[int, int]:
    """(day, minute of day) of an absolute minute (shifts.abs_minute: day 1 starts at 0)."""
    m = int(abs_minute)
    return m // MINUTES_PER_DAY + 1, m % MINUTES_PER_DAY


def _public(person: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "name", "sex", "pronouns", "age_band", "trade", "role", "household", "home", "workplace", "npc_id")
    return {k: person.get(k) for k in keys}


def who_is_at(conn, city_id: str, cx: int, cy: int, plot: int, abs_minute: int, *,
              world: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The living census people in one plot (its n) of a tile at this absolute minute, in id order.

    Each: the person's identity fields plus "doing" and "until" (the minute of
    the day their stop there ends). ``world`` is only needed when the cell's
    town grid is not stored and the census belongs to no stored map (tests).
    """
    day, minute = _split(abs_minute)
    tile, today = _tile_day(conn, city_id, cx, cy, day, world)
    if today is None:
        return []
    away = away_ids(conn, abs_minute)
    out = []
    for start, end, pid, doing in today.by_plot.get(int(plot), ()):
        if start <= minute < end and pid not in away:
            out.append({**_public(today.people[pid]), "doing": doing, "until": end})
    out.sort(key=lambda p: p["id"])
    return out


def _point(tile: TileMap, ref: Any) -> int | None:
    if isinstance(ref, (tuple, list)) and len(ref) == 2:
        x, y = int(ref[0]), int(ref[1])
        return y * tile.side + x
    if isinstance(ref, dict):
        if "fx" in ref and "fy" in ref:
            return int(ref["fy"]) * tile.side + int(ref["fx"])
        if "n" in ref:
            return tile.front.get(int(ref["n"]))
    try:
        return tile.front.get(int(ref))
    except (TypeError, ValueError):
        return None


def _leg_tile(tile: TileMap, leg: tuple, minute: float) -> int | None:
    _s, _e, leg_start, leg_end, _pid, a, b, _purpose = leg
    path = tile.path(a, b)
    if not path:
        return None
    progress = max(0.0, min(1.0, (minute - leg_start) / max(1, leg_end - leg_start)))
    return path[int(round(progress * (len(path) - 1)))]


def _leg_box(tile: TileMap, leg: tuple, margin: int) -> tuple[int, int, int, int] | None:
    fa, fb = tile.front.get(leg[5]), tile.front.get(leg[6])
    if fa is None or fb is None:
        return None
    s = tile.side
    xs, ys = (fa % s, fb % s), (fa // s, fb // s)
    return min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin


def who_is_on_street(conn, city_id: str, cx: int, cy: int, from_plot_or_point: Any, abs_minute: int,
                     radius: int | None = None, *, world: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The living census people walking within ``radius`` road tiles (Chebyshev) of a point now.

    The point is a plot n (its door), an (x, y) fine tile, or a town position
    dict (fx, fy). ``radius`` defaults to STREET_RADIUS_METRES in this cell's tiles.
    """
    day, minute = _split(abs_minute)
    tile, today = _tile_day(conn, city_id, cx, cy, day, world)
    if today is None:
        return []
    centre = _point(tile, from_plot_or_point)
    if centre is None:
        return []
    r = int(radius) if radius is not None else tg.metres_to_tiles(STREET_RADIUS_METRES, tile.side)
    px, py = centre % tile.side, centre // tile.side
    away = away_ids(conn, abs_minute)
    out = []
    hi = bisect.bisect_right(today.leg_starts, minute)
    for leg in today.legs[:hi]:
        if not (leg[0] <= minute < leg[1]) or leg[4] in away:
            continue
        box = _leg_box(tile, leg, LEG_BOX_MARGIN)
        if box is None or not (box[0] - r <= px <= box[2] + r and box[1] - r <= py <= box[3] + r):
            continue
        at = _leg_tile(tile, leg, minute)
        if at is None:
            continue
        ax, ay = at % tile.side, at // tile.side
        if max(abs(ax - px), abs(ay - py)) > r:
            continue
        progress = max(0.0, min(1.0, (minute - leg[2]) / max(1, leg[3] - leg[2])))
        out.append({**_public(today.people[leg[4]]), "doing": "walking", "from": leg[5], "to": leg[6],
                    "heading": leg[6], "heading_name": tile.label(leg[6]), "for": leg[7],
                    "progress": round(progress, 4), "tile": at, "x": ax, "y": ay})
    out.sort(key=lambda p: p["id"])
    return out


# ---------------------------------------------------------------------------
# Street meetings
# ---------------------------------------------------------------------------


def meet_chance(affinity: int | float | None) -> float:
    """The chance a crossing becomes a meeting: the base, pulled up by liking and down by dislike (unmet: the base)."""
    if affinity is None:
        return MEET_BASE_CHANCE
    a = max(-100.0, min(100.0, float(affinity)))
    if a >= 0:
        chance = MEET_BASE_CHANCE + MEET_AFFINITY_PULL * a / 100.0
    else:
        chance = MEET_BASE_CHANCE + MEET_AVOIDANCE * a / 100.0
    return round(max(MEET_CHANCE_MIN, min(MEET_CHANCE_MAX, chance)), 4)


def _affinity_reader(conn) -> Callable[[dict[str, Any]], int | None]:
    def read(person: dict[str, Any]) -> int | None:
        npc_id = int(person.get("npc_id") or 0)
        if not npc_id:
            return None
        try:
            row = conn.execute("SELECT affinity FROM npc_player_relationships WHERE npc_id = ?", (npc_id,)).fetchone()
        except Exception:
            return None
        return int(row[0]) if row is not None and row[0] is not None else 0

    return read


def meetings_on_walk(conn, city_id: str, cx: int, cy: int, path: Iterable[int], start_minute: int, end_minute: int,
                     affinity_of: Callable[[dict[str, Any]], int | float | None] | None = None, *,
                     world: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Who the player meets on a walk along ``path`` (road tiles of this cell) from ``start_minute`` to ``end_minute``.

    A crossing is a census person's walking leg on one of the path's tiles
    within MEET_WINDOW_MINUTES of the player; each is rolled once (seeded by
    world seed, person, day and minute) at meet_chance(affinity). ``affinity_of``
    maps a person to their affinity toward the player (None: unmet); by default
    it reads npc_player_relationships for a met person (npc_id). Returns the
    people met, earliest first: who, the minute, the tile, where they came from,
    where they are heading and what for, and the chance rolled.
    """
    tiles = [int(t) for t in path]
    if not tiles:
        return []
    start, end = int(start_minute), max(int(start_minute), int(end_minute))
    span = max(1, len(tiles) - 1)
    when: dict[int, float] = {}
    for i, t in enumerate(tiles):
        when.setdefault(t, start + (end - start) * i / span)
    meta = _census_meta(conn)
    seed = int(meta.get("seed") or 1)
    affinity_of = affinity_of or _affinity_reader(conn)
    found: dict[str, dict[str, Any]] = {}
    first_day, last_day = _split(start - MEET_WINDOW_MINUTES)[0], _split(end + MEET_WINDOW_MINUTES)[0]
    away = away_ids(conn, start)
    for day in range(first_day, last_day + 1):
        tile, today = _tile_day(conn, city_id, cx, cy, day, world)
        if today is None:
            continue
        base = (day - 1) * MINUTES_PER_DAY
        side = tile.side
        xs = [t % side for t in tiles]
        ys = [t // side for t in tiles]
        box = (min(xs), min(ys), max(xs), max(ys))
        lo, hi = start - base - MEET_WINDOW_MINUTES, end - base + MEET_WINDOW_MINUTES
        for leg in today.legs[:bisect.bisect_right(today.leg_starts, hi)]:
            if leg[1] <= lo or leg[4] in away or leg[4] in found:
                continue
            lb = _leg_box(tile, leg, LEG_BOX_MARGIN)
            if lb is None or lb[2] < box[0] or lb[0] > box[2] or lb[3] < box[1] or lb[1] > box[3]:
                continue
            leg_path = tile.path(leg[5], leg[6])
            if len(leg_path) < 2:
                continue
            per = (leg[3] - leg[2]) / (len(leg_path) - 1)
            best = None
            for j, t in enumerate(leg_path):
                tp = when.get(t)
                if tp is None:
                    continue
                tq = base + leg[2] + per * j
                if base + leg[0] - 1e-9 <= tq < base + leg[1] + 1e-9:
                    dt = abs(tp - tq)
                    if dt <= MEET_WINDOW_MINUTES and (best is None or dt < best[0]):
                        best = (dt, t, (tp + tq) / 2.0)
            if best is None:
                continue
            person = today.people[leg[4]]
            minute = int(best[2])
            try:
                affinity = affinity_of(person)
            except Exception as exc:
                turn_ledger.note("census", "meeting_affinity_unread", person=leg[4], error=f"{type(exc).__name__}: {exc}"[:120])
                affinity = None
            chance = meet_chance(affinity)
            roll = random.Random(seed_from(seed, _TAG_MEET, leg[4], day, minute)).random()
            if roll >= chance:
                continue
            found[leg[4]] = {**_public(person), "minute": minute, "tile": best[1], "x": best[1] % side,
                             "y": best[1] // side, "from": leg[5], "to": leg[6], "heading": leg[6],
                             "heading_name": tile.label(leg[6]), "for": leg[7], "chance": chance,
                             "affinity": affinity}
    return sorted(found.values(), key=lambda m: (m["minute"], m["id"]))
