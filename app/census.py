"""
The census: everyone in the world, stored, and the world moving on out of sight
(docs/PremadePeople.md 4.1, 4.2 and 4.7).

Stell (2026-12-05): "try writing everyone at world creation"; every house
filled; the whole world runs out of sight by "generalized tile events through
rng ... not an event queue". So:

  * ``write_world`` writes every person app/cast.py makes for every town cell of
    the world into ``cast``, and one ``cast_tiles`` row per cell with its running
    numbers (population, born, died), its danger and density factors, and the
    last game day rolled.
  * ``roll_days`` rolls each tile once per game day: births ~ Poisson and deaths
    ~ Poisson from the tile's population, scaled by density and danger, seeded by
    world seed, tile and day, so the same world gives the same history and a
    long absence is caught up exactly. A birth is one person made into a
    household of that tile; a death marks one person of that tile dead. The
    player's met people (npc_id != 0) are never picked.
  * Readers for the later slices: by tile, by plot, by id, the tile's numbers
    and the history since a day.

Identity is locked (4.2): name, sex, pronouns, trade, workplace and home are
written here once and nothing in this module changes them afterwards; a death
only sets died_day.

Behind a switch: ``AI_RPG_CENSUS`` = ``off`` (default) / ``on``. Off, nothing
calls this module. Nothing here reaches the narrator, the people context or the
``npcs`` table.
"""
from __future__ import annotations

import bisect
import json
import math
import os
import random
import time
from typing import Any, Callable, Iterable

from app import cast as cast_gen
from app import name_registry
from app.rng import seed_from

SWITCH_ENV = "AI_RPG_CENSUS"
DEFAULT_SWITCH = "off"

# Base yearly rates per 1,000 people, by era (the eras of app/example_pools.ERAS).
# Pre-industrial and modern are the design's figures (PremadePeople.md 4.7);
# industrial sits between them (high births, falling deaths: about 1880-1900),
# future is a settled low-growth world. To be tuned in play.
BIRTH_RATE_PER_1000: dict[str, float] = {
    "preindustrial": 38.0,
    "industrial": 30.0,
    "modern": 17.0,
    "future": 11.0,
}
DEATH_RATE_PER_1000: dict[str, float] = {
    "preindustrial": 32.0,
    "industrial": 20.0,
    "modern": 8.0,
    "future": 7.0,
}
DAYS_PER_YEAR = 365.0

# Days rolled one by one in a catch-up; anything owed beyond is applied as
# aggregate numbers on the tile (expected counts), so a save left a game decade
# behind is caught up in bounded time.
CATCHUP_DAYS_MAX = 400
# In an aggregate catch-up, at most this many deaths per tile become seeded picks
# of real people; the rest are counted on the tile only.
AGGREGATE_DEATH_PICKS_MAX = 60

# Danger: what raises a tile's death rate. Read from what the world already holds
# (no plague, war or raid state exists yet): district kinds of the cell, the slave
# trade where the black market carries one, and the theme.
DANGER_BLACK_MARKET = 0.15
DANGER_SLAVERY = 0.10
DANGER_MILITARY = 0.05
DANGER_THEME: dict[str, float] = {"post_collapse": 0.35}
DANGER_MAX = 2.0

# Density: "density raises both a little". The cell's density (1..100) maps to
# 0.9 .. 1.1.
DENSITY_LOW = 0.9
DENSITY_SPAN = 0.2

# A death picks the old and the very young more often.
DEATH_WEIGHT_BY_AGE: dict[str, float] = {"child": 1.5, "young": 0.6, "adult": 1.0, "older": 6.0}

_TAG_DAY = "census_day"
_TAG_AGG = "census_aggregate"
_TAG_BIRTH_ID = "census_birth_id"

_PERSON_COLS = ("id", "city_id", "cx", "cy", "home", "workplace", "name", "given", "family", "sex", "pronouns",
                "age_band",
                "trade", "role", "household", "traits", "born_day", "died_day", "npc_id",
                "family_key", "name_registry")


# ---------------------------------------------------------------------------
# Switch
# ---------------------------------------------------------------------------


def enabled() -> bool:
    """The census runs only with AI_RPG_CENSUS=on."""
    return str(os.getenv(SWITCH_ENV, DEFAULT_SWITCH) or DEFAULT_SWITCH).strip().lower() == "on"


# ---------------------------------------------------------------------------
# Meta
# ---------------------------------------------------------------------------


def _meta(conn) -> dict[str, str]:
    try:
        return {str(r[0]): str(r[1]) for r in conn.execute("SELECT key, value FROM cast_meta").fetchall()}
    except Exception:
        return {}


def _set_meta(conn, values: dict[str, Any]) -> None:
    conn.executemany("INSERT OR REPLACE INTO cast_meta (key, value) VALUES (?, ?)",
                     [(k, str(v)) for k, v in values.items()])


def world_key(world: dict[str, Any]) -> str:
    """Which world a census belongs to: the map id, else the seed."""
    return str(world.get("id") or world.get("run_id") or f"seed:{int(world.get('seed') or 1)}")


def clear(conn) -> None:
    """Drop the whole census (a different world, or a new game)."""
    for table in ("cast", "cast_tiles", "cast_history", "cast_meta"):
        conn.execute(f"DELETE FROM {table}")
    try:
        conn.execute("DELETE FROM sqlite_sequence WHERE name = 'cast_history'")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Tile factors
# ---------------------------------------------------------------------------


def density_factor(cell: dict[str, Any]) -> float:
    try:
        d = float(cell.get("density") or 0)
    except (TypeError, ValueError):
        d = 0.0
    d = max(0.0, min(100.0, d))
    return round(DENSITY_LOW + DENSITY_SPAN * d / 100.0, 4)


def danger_factor(world: dict[str, Any], city: dict[str, Any], cell: dict[str, Any]) -> float:
    """1.0 plus what the cell's districts and the world's theme say about danger."""
    danger = 1.0
    kinds: set[str] = set()
    perms: set[str] = set()
    for d in cell.get("districts") or []:
        if isinstance(d, dict):
            kinds.add(str(d.get("type") or d.get("kind") or ""))
            perms.update(str(p) for p in (d.get("permissions") or []))
    if "black_market" in kinds:
        danger += DANGER_BLACK_MARKET
    if "slavery" in perms:
        danger += DANGER_SLAVERY
    if "military" in kinds:
        danger += DANGER_MILITARY
    danger += DANGER_THEME.get(str(world.get("theme") or ""), 0.0)
    return round(min(DANGER_MAX, danger), 4)


# ---------------------------------------------------------------------------
# Writing the world
# ---------------------------------------------------------------------------


def _person_row(p: dict[str, Any], born_day: int = 0) -> tuple:
    return (p["id"], p["city_id"], int(p["cx"]), int(p["cy"]), int(p["home_n"]),
            (int(p["workplace_n"]) if p.get("workplace_n") is not None else None),
            p["name"], p.get("given") or "", p.get("family") or "", p["sex"], p["pronouns"], p["age_band"], p.get("trade") or "", p.get("role") or "",
            p.get("household") or "", json.dumps(list(p.get("traits") or []), separators=(",", ":")),
            int(born_day), 0, 0, p.get("family_key") or "", p.get("name_registry") or "")


_INSERT_PERSON = (f"INSERT OR IGNORE INTO cast ({', '.join(_PERSON_COLS)}) "
                  f"VALUES ({', '.join('?' for _ in _PERSON_COLS)})")


def write_world(
    conn,
    world: dict[str, Any],
    era: str,
    culture: str,
    magic: str,
    progress: Callable[[int, int], Any] | None = None,
    *,
    start_day: int = 1,
    setting: str = "",
) -> dict[str, Any]:
    """Every person of every town cell into ``cast``, one ``cast_tiles`` row per cell.

    One transaction per city (executemany). Idempotent: a cell that already has
    its tile row is skipped, so a second run writes nothing. A census of another
    world is cleared first. ``start_day`` is the game day the census stands at
    (the tiles' last_day); the first roll is the day after. ``setting`` is
    cast.naming_setting of the world's options (which name registries).
    Returns counts and seconds.
    """
    t0 = time.perf_counter()
    era = str(era or "preindustrial")
    culture = str(culture or "common")
    magic = str(magic or "")
    key = world_key(world)
    meta = _meta(conn)
    # Commits are explicit: a ``with conn:`` here would close a connection the
    # caller opened with ``.closing()`` (app/db.py _Connection).
    if meta.get("world") and meta.get("world") != key:
        clear(conn)
    _set_meta(conn, {"world": key, "seed": int(world.get("seed") or 1), "era": era, "culture": culture,
                     "magic": magic, "setting": str(setting or "")})
    conn.commit()
    cities = [c for c in (world.get("cities") or []) if isinstance(c, dict)]
    total = sum(len(c.get("cells") or []) for c in cities)
    done = people = cells_written = 0
    done_tiles = {(str(r[0]), int(r[1]), int(r[2]))
                  for r in conn.execute("SELECT city_id, cx, cy FROM cast_tiles").fetchall()}
    # Bulk load: no fsync per city on this connection (restored after). The
    # journal stays as it is, so a crash mid-write loses at most the city in hand
    # and the next run fills it (the tile row is written with its people).
    try:
        old_sync = conn.execute("PRAGMA synchronous").fetchone()[0]
    except Exception:
        old_sync = None
    try:
        conn.execute("PRAGMA synchronous = OFF")
        for city in cities:
            city_id = str(city.get("id") or "")
            person_rows: list[tuple] = []
            tile_rows: list[tuple] = []
            for cell in city.get("cells") or []:
                cx, cy = int(cell.get("x") or 0), int(cell.get("y") or 0)
                done += 1
                if (city_id, cx, cy) in done_tiles:
                    if progress:
                        progress(done, total)
                    continue
                town = None
                try:
                    from app import town_grid as tg

                    town = tg.stored_cell(conn, world, cx, cy)
                except Exception:
                    town = None
                folk = cast_gen.cast_for_cell(world, city, cell, era, culture=culture, magic=magic, town=town,
                                              setting=setting)
                person_rows.extend(_person_row(p) for p in folk)
                tile_rows.append((city_id, cx, cy, len(folk), 0, 0, danger_factor(world, city, cell),
                                  density_factor(cell), int(start_day)))
                cells_written += 1
                people += len(folk)
                if progress:
                    progress(done, total)
            if tile_rows:
                try:
                    conn.executemany(_INSERT_PERSON, person_rows)
                    conn.executemany(
                        "INSERT OR IGNORE INTO cast_tiles (city_id, cx, cy, population, born, died, danger, density, "
                        "last_day) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", tile_rows)
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
    finally:
        if old_sync is not None:
            try:
                conn.execute(f"PRAGMA synchronous = {int(old_sync)}")
            except Exception:
                pass
    return {"cells": cells_written, "people": people, "seconds": round(time.perf_counter() - t0, 2)}


# ---------------------------------------------------------------------------
# Daily tile rolls
# ---------------------------------------------------------------------------


def _poisson(rng: random.Random, lam: float) -> int:
    """A Poisson draw: Knuth's method for small means, a rounded normal for large."""
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))
    limit = math.exp(-lam)
    k, p = 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def daily_means(population: int, era: str, danger: float, density: float) -> tuple[float, float]:
    """Expected (births, deaths) for one tile-day."""
    era = era if era in BIRTH_RATE_PER_1000 else "preindustrial"
    pop = max(0, int(population))
    births = pop * BIRTH_RATE_PER_1000[era] / 1000.0 / DAYS_PER_YEAR * density
    deaths = pop * DEATH_RATE_PER_1000[era] / 1000.0 / DAYS_PER_YEAR * danger * density
    return births, deaths


def _family_for_sex(culture: str, family: str, from_sex: str, to_sex: str) -> str:
    """A household's family name in the form for a child of ``to_sex``.

    Most cultures share one form; a few (patronymic -sson / -sdottir, the Latin
    -ius / -ia) differ by sex, so the same family is found by its place in the
    culture's list and read back in the child's form.
    """
    from app import example_pools

    if not family or from_sex == to_sex:
        return family
    src = example_pools._family_names(culture, from_sex)
    dst = example_pools._family_names(culture, to_sex)
    try:
        i = src.index(family)
    except ValueError:
        return family
    return dst[i] if i < len(dst) else family


class _TileFolk:
    """One tile's people as the rolls need them, read once per roll_days call.

    ``living`` is (id, age_band, sex, role, home, name, npc_id, family,
    family_key, name_registry) of the living, in id order, kept in id order as
    births arrive, so a tile carried across days and a tile read fresh give the
    same picks. ``names`` holds every name of the tile, the dead included, so a
    newborn never repeats one.
    """

    def __init__(self, conn, city_id: str, cx: int, cy: int) -> None:
        self.living: list[tuple] = []
        self.names: set[str] = set()
        for r in conn.execute(
            "SELECT id, age_band, sex, role, home, name, npc_id, died_day, family, family_key, name_registry FROM cast "
            "WHERE city_id = ? AND cx = ? AND cy = ? ORDER BY id", (city_id, cx, cy)).fetchall():
            self.names.add(str(r[5]).lower())
            if int(r[7]) == 0:
                self.living.append((str(r[0]), str(r[1]), str(r[2]), str(r[3]), int(r[4]), str(r[5]), int(r[6]),
                                    str(r[8]), str(r[9]), str(r[10])))

    def mothers(self) -> list[tuple]:
        return [p for p in self.living if p[2] == "female" and p[1] in ("young", "adult") and p[3] == "household"]

    def death_pool(self) -> list[tuple[str, str]]:
        """Living, unmet people as (id, age_band), in id order."""
        return [(p[0], p[1]) for p in self.living if p[6] == 0]

    def add(self, child: dict[str, Any]) -> None:
        bisect.insort(self.living, (child["id"], "child", child["sex"], "household", int(child["home_n"]),
                                    child["name"], 0, child["family"], child.get("family_key") or "",
                                    child.get("name_registry") or ""))
        self.names.add(child["name"].lower())

    def remove(self, person_id: str) -> None:
        for i, p in enumerate(self.living):
            if p[0] == person_id:
                del self.living[i]
                return


def _newborn(conn, folk: _TileFolk, seed: int, culture: str, city_id: str, cx: int, cy: int, day: int, k: int,
             rng: random.Random) -> dict[str, Any] | None:
    """One child born into a household of the tile that has a woman of age; None when there is none.

    The child takes the household's family in the child's form: from the
    household's ``family_key`` by its name registry's rule (app/cast.py: Petrov
    -> Petrova, Ragnarsson -> Ragnarsdottir, ibn Karim -> bint Karim), with a
    given name from the same registry. Rows written before the registries (no
    ``name_registry``) keep the old way: the head's family (the dead head's too;
    the mother's when the house has no head on record) from example_pools.
    """
    from app import example_pools

    mothers = folk.mothers()
    if not mothers:
        return None
    mother = mothers[rng.randrange(len(mothers))]
    sex = "female" if rng.random() < 0.5 else "male"
    reg = name_registry.registry(mother[9]) if mother[9] else None
    if reg is not None:
        key = mother[8]
        family = name_registry.person_form(reg, key, sex)
        given = reg["given"][sex]
        firsts = list((reg.get("first") or {}).get(sex) or [])
        g0 = rng.randrange(len(given))
        p0 = rng.randrange(len(firsts)) if firsts else 0
        name = first = ""
        for pj in range(max(1, len(firsts))):
            praenomen = firsts[(p0 + pj) % len(firsts)] if firsts else ""
            for i in range(len(given)):
                candidate = name_registry.render_in(reg, given[(g0 + i) % len(given)], family, praenomen)
                if candidate.lower() not in folk.names:
                    name, first = candidate, given[(g0 + i) % len(given)]
                    break
            if name:
                break
        if not name:
            # Every name of the registry is taken with this family here: number it.
            first = given[g0]
            base = name_registry.render_in(reg, first, family, firsts[p0] if firsts else "")
            n = 2
            while f"{base} {n}".lower() in folk.names:
                n += 1
            name = f"{base} {n}"
        traits = rng.sample(cast_gen._TRAIT_WORDS, 2 + rng.randrange(2))
        return {
            "id": f"P{seed_from(seed, _TAG_BIRTH_ID, city_id, cx, cy, day, k):016x}",
            "city_id": city_id, "cx": cx, "cy": cy, "home_n": mother[4], "workplace_n": None,
            "name": name, "given": first, "family": family, "family_key": key, "name_registry": reg["id"],
            "sex": sex, "pronouns": cast_gen.PRONOUNS_FOR_SEX[sex],
            "age_band": "child", "trade": "", "role": "household", "household": "child", "traits": traits,
            "mother": mother[0],
        }
    culture = culture if culture in example_pools._NAMES else "common"
    given = example_pools._given_names(culture, sex)
    head = conn.execute(
        "SELECT family, sex FROM cast WHERE city_id = ? AND cx = ? AND cy = ? AND home = ? "
        "AND household = 'head' ORDER BY id LIMIT 1", (city_id, cx, cy, mother[4])).fetchone()
    if head is not None and str(head[0]):
        family = _family_for_sex(culture, str(head[0]), str(head[1]), sex)
    else:
        family = _family_for_sex(culture, mother[7], "female", sex)
    used = folk.names
    g0 = rng.randrange(len(given))
    name = first = ""
    for i in range(len(given)):
        candidate = example_pools._render_name(culture, given[(g0 + i) % len(given)], family)
        if candidate.lower() not in used:
            name, first = candidate, given[(g0 + i) % len(given)]
            break
    if not name:
        # Every given name of the culture is taken with this family here: number it.
        first = given[g0]
        base = example_pools._render_name(culture, first, family)
        n = 2
        while f"{base} {n}".lower() in used:
            n += 1
        name = f"{base} {n}"
    traits = rng.sample(cast_gen._TRAIT_WORDS, 2 + rng.randrange(2))
    return {
        "id": f"P{seed_from(seed, _TAG_BIRTH_ID, city_id, cx, cy, day, k):016x}",
        "city_id": city_id, "cx": cx, "cy": cy, "home_n": mother[4], "workplace_n": None,
        "name": name, "given": first, "family": family, "sex": sex, "pronouns": cast_gen.PRONOUNS_FOR_SEX[sex],
        "age_band": "child", "trade": "", "role": "household", "household": "child", "traits": traits,
        "mother": mother[0],
    }

def _pick_dead(rng: random.Random, pool: list[tuple[str, str]]) -> tuple[str, str] | None:
    if not pool:
        return None
    total = sum(DEATH_WEIGHT_BY_AGE.get(age, 1.0) for _id, age in pool)
    pick = rng.random() * total
    for i, (pid, age) in enumerate(pool):
        pick -= DEATH_WEIGHT_BY_AGE.get(age, 1.0)
        if pick < 0:
            return pool.pop(i)
    return pool.pop()


_INSERT_HISTORY = "INSERT INTO cast_history (day, city_id, cx, cy, kind, person_id, note) VALUES (?, ?, ?, ?, ?, ?, ?)"
_MARK_DEAD = "UPDATE cast SET died_day = ? WHERE id = ? AND died_day = 0 AND npc_id = 0"


def _roll_one_day(conn, seed: int, era: str, culture: str, tile: dict[str, Any], day: int) -> tuple[int, int]:
    city_id, cx, cy = tile["city_id"], tile["cx"], tile["cy"]
    rng = random.Random(seed_from(seed, _TAG_DAY, city_id, cx, cy, day))
    mb, md = daily_means(tile["population"], era, tile["danger"], tile["density"])
    births, deaths = _poisson(rng, mb), _poisson(rng, md)
    born = died = 0
    if not (births or deaths):
        return 0, 0
    if tile.get("folk") is None:
        tile["folk"] = _TileFolk(conn, city_id, cx, cy)
    folk: _TileFolk = tile["folk"]
    for k in range(births):
        child = _newborn(conn, folk, seed, culture, city_id, cx, cy, day, k, rng)
        if child is None:
            break
        conn.execute(_INSERT_PERSON, _person_row(child, born_day=day))
        conn.execute(_INSERT_HISTORY, (day, city_id, cx, cy, "birth", child["id"], f"to {child['mother']}"))
        folk.add(child)
        born += 1
    if deaths:
        pool = folk.death_pool()
        for _ in range(deaths):
            picked = _pick_dead(rng, pool)
            if picked is None:
                break
            conn.execute(_MARK_DEAD, (day, picked[0]))
            conn.execute(_INSERT_HISTORY, (day, city_id, cx, cy, "death", picked[0], picked[1]))
            folk.remove(picked[0])
            died += 1
    tile["population"] += born - died
    tile["born"] += born
    tile["died"] += died
    return born, died


def _roll_aggregate(conn, seed: int, era: str, tile: dict[str, Any], first: int, last: int) -> tuple[int, int]:
    """Days first..last at once: expected counts on the tile, deaths picked by seed up to a cap.

    Births here are counted on the tile only (no person rows), and deaths past
    AGGREGATE_DEATH_PICKS_MAX are counted only, so population (the tile's number)
    may then differ from the count of living rows. Bounded by design: a save
    years behind is not replayed day by day.
    """
    city_id, cx, cy = tile["city_id"], tile["cx"], tile["cy"]
    days = last - first + 1
    rng = random.Random(seed_from(seed, _TAG_AGG, city_id, cx, cy, first, last))
    mb, md = daily_means(tile["population"], era, tile["danger"], tile["density"])
    births = int(round(mb * days))
    deaths = min(int(round(md * days)), tile["population"] + births)
    picks = 0
    if deaths:
        if tile.get("folk") is None:
            tile["folk"] = _TileFolk(conn, city_id, cx, cy)
        folk: _TileFolk = tile["folk"]
        pool = folk.death_pool()
        for _ in range(min(deaths, AGGREGATE_DEATH_PICKS_MAX)):
            picked = _pick_dead(rng, pool)
            if picked is None:
                break
            day = first + rng.randrange(days)
            conn.execute(_MARK_DEAD, (day, picked[0]))
            conn.execute(_INSERT_HISTORY, (day, city_id, cx, cy, "death", picked[0], f"{picked[1]}; catch-up"))
            folk.remove(picked[0])
            picks += 1
    note = f"catch-up days {first}-{last}: {births} births, {deaths} deaths ({picks} named)"
    conn.execute(_INSERT_HISTORY, (last, city_id, cx, cy, "catchup", "", note))
    tile["population"] += births - deaths
    tile["born"] += births
    tile["died"] += deaths
    return births, deaths


def roll_days(conn, world: dict[str, Any] | None, upto_day: int) -> dict[str, Any]:
    """Roll every tile's births and deaths for each day after its last_day up to ``upto_day``.

    Writes on ``conn`` without committing (the caller's transaction). More than
    CATCHUP_DAYS_MAX days owed: the oldest days are applied in one aggregate
    step and the last CATCHUP_DAYS_MAX are rolled day by day.
    """
    t0 = time.perf_counter()
    meta = _meta(conn)
    if not meta.get("world"):
        return {"tiles": 0, "days": 0, "born": 0, "died": 0, "seconds": 0.0}
    seed = int((world or {}).get("seed") or meta.get("seed") or 1)
    era = meta.get("era") or "preindustrial"
    culture = meta.get("culture") or "common"
    upto = int(upto_day)
    rows = conn.execute(
        "SELECT city_id, cx, cy, population, born, died, danger, density, last_day FROM cast_tiles "
        "WHERE last_day < ? ORDER BY city_id, cx, cy", (upto,)).fetchall()
    out = {"tiles": 0, "days": 0, "born": 0, "died": 0, "aggregate_tiles": 0}
    for r in rows:
        tile = {"city_id": str(r[0]), "cx": int(r[1]), "cy": int(r[2]), "population": int(r[3]), "born": int(r[4]),
                "died": int(r[5]), "danger": float(r[6]), "density": float(r[7])}
        first = int(r[8]) + 1
        if upto - first + 1 > CATCHUP_DAYS_MAX:
            agg_last = upto - CATCHUP_DAYS_MAX
            b, d = _roll_aggregate(conn, seed, era, tile, first, agg_last)
            out["born"] += b
            out["died"] += d
            out["aggregate_tiles"] += 1
            first = agg_last + 1
        for day in range(first, upto + 1):
            b, d = _roll_one_day(conn, seed, era, culture, tile, day)
            out["born"] += b
            out["died"] += d
            out["days"] += 1
        conn.execute(
            "UPDATE cast_tiles SET population = ?, born = ?, died = ?, last_day = ? WHERE city_id = ? AND cx = ? AND cy = ?",
            (tile["population"], tile["born"], tile["died"], upto, tile["city_id"], tile["cx"], tile["cy"]))
        out["tiles"] += 1
    out["seconds"] = round(time.perf_counter() - t0, 3)
    return out


# ---------------------------------------------------------------------------
# Readers
# ---------------------------------------------------------------------------


def _person_dict(row) -> dict[str, Any]:
    out = {col: row[i] for i, col in enumerate(_PERSON_COLS)}
    try:
        out["traits"] = json.loads(out.get("traits") or "[]")
    except (TypeError, ValueError):
        out["traits"] = []
    return out


_SELECT_PERSON = f"SELECT {', '.join(_PERSON_COLS)} FROM cast"


def people_of_tile(conn, city_id: str, cx: int, cy: int, alive: bool = True) -> list[dict[str, Any]]:
    """Everyone of one town tile (alive only by default), in id order."""
    sql = f"{_SELECT_PERSON} WHERE city_id = ? AND cx = ? AND cy = ?"
    if alive:
        sql += " AND died_day = 0"
    return [_person_dict(r) for r in conn.execute(sql + " ORDER BY id", (str(city_id), int(cx), int(cy))).fetchall()]


def people_of_plot(conn, city_id: str, cx: int, cy: int, plot: int, alive: bool = True) -> list[dict[str, Any]]:
    """Who lives in or works at one plot (its n) of a tile."""
    args = (str(city_id), int(cx), int(cy), int(plot))
    live = " AND died_day = 0" if alive else ""
    rows = conn.execute(
        f"{_SELECT_PERSON} WHERE city_id = ? AND cx = ? AND cy = ? AND home = ?{live} "
        f"UNION {_SELECT_PERSON} WHERE city_id = ? AND cx = ? AND cy = ? AND workplace = ?{live} ORDER BY id",
        args + args).fetchall()
    return [_person_dict(r) for r in rows]


def person(conn, person_id: str) -> dict[str, Any] | None:
    row = conn.execute(f"{_SELECT_PERSON} WHERE id = ?", (str(person_id),)).fetchone()
    return _person_dict(row) if row is not None else None


def tile_numbers(conn, city_id: str, cx: int, cy: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT city_id, cx, cy, population, born, died, danger, density, last_day FROM cast_tiles "
        "WHERE city_id = ? AND cx = ? AND cy = ?", (str(city_id), int(cx), int(cy))).fetchone()
    if row is None:
        return None
    keys = ("city_id", "cx", "cy", "population", "born", "died", "danger", "density", "last_day")
    return {k: row[i] for i, k in enumerate(keys)}


def history_since(conn, day: int, city_id: str | None = None) -> list[dict[str, Any]]:
    """Births and deaths (and catch-up summaries) from ``day`` on, oldest first."""
    sql = "SELECT day, city_id, cx, cy, kind, person_id, note FROM cast_history WHERE day >= ?"
    args: list[Any] = [int(day)]
    if city_id is not None:
        sql += " AND city_id = ?"
        args.append(str(city_id))
    keys = ("day", "city_id", "cx", "cy", "kind", "person_id", "note")
    return [{k: r[i] for i, k in enumerate(keys)} for r in conn.execute(sql + " ORDER BY day, id", args).fetchall()]


# ---------------------------------------------------------------------------
# Wiring (only reached with the switch on)
# ---------------------------------------------------------------------------


def on_new_game() -> dict[str, Any] | None:
    """After Start stored the world and its options: write the active world's census.

    Opens its own connection. Off, or no world-scale map: nothing. Never raises.
    """
    if not enabled():
        return None
    from app import turn_ledger
    from app.db import connect

    try:
        from app import generation_progress as gp
        from app.example_pools import world_context
        from app.tile_world import get_map

        with connect().closing() as conn:
            world = get_map(None, conn=conn)
            if not world or str(world.get("scale") or "") != "world" or not world.get("cities"):
                turn_ledger.note("census", "census_no_world_map")
                return None
            row = conn.execute("SELECT value FROM settings WHERE key = 'playthrough_options'").fetchone()
            try:
                options = json.loads(row[0]) if row else {}
            except (TypeError, ValueError):
                options = {}
            ctx = world_context(options if isinstance(options, dict) else {})
            day_row = conn.execute("SELECT value FROM pacing WHERE key = 'world_day'").fetchone()
            start_day = int(float(day_row[0])) if day_row else 1
            # A new game is a new history, even on the same map.
            clear(conn)
            conn.commit()
            gp.begin("census", detail="Filling the world's houses…")

            def _progress(done: int, total: int) -> None:
                gp.update("census", f"Town tiles {done}/{total}", step=done, total_steps=total)

            try:
                result = write_world(conn, world, str(ctx.get("era") or ""), str(ctx.get("culture") or "common"),
                                     str(ctx.get("magic") or ""), _progress, start_day=start_day,
                                     setting=cast_gen.naming_setting(options if isinstance(options, dict) else {}))
            finally:
                gp.end(detail="World filled.")
            turn_ledger.note("census", "census_written", **result)
            return result
    except Exception as exc:  # the game starts without a census rather than not at all
        turn_ledger.note("census", "census_write_failed", error=f"{exc.__class__.__name__}: {exc}"[:200])
        return None


def on_day_change(conn, upto_day: int) -> dict[str, Any] | None:
    """The clock's day changed: roll the tiles up to ``upto_day`` on the caller's connection. Never raises.

    The roll's own writes are kept out of the turn's write log (they can be
    hundreds); one note carries the totals, and cast_history has every row.
    """
    if not enabled():
        return None
    from app import turn_ledger

    ledger = turn_ledger.current()
    try:
        conn.execute("SAVEPOINT census_roll")
        if ledger is not None:
            conn.set_trace_callback(None)
        try:
            result = roll_days(conn, None, int(upto_day))
            conn.execute("RELEASE SAVEPOINT census_roll")
        except Exception:
            conn.execute("ROLLBACK TO SAVEPOINT census_roll")
            conn.execute("RELEASE SAVEPOINT census_roll")
            raise
        finally:
            if ledger is not None:
                try:
                    conn.set_trace_callback(ledger.on_sql)
                except Exception:
                    pass
        if result.get("tiles"):
            turn_ledger.note("census", "census_days_rolled", **result)
        return result
    except Exception as exc:
        turn_ledger.note("census", "census_roll_failed", error=f"{exc.__class__.__name__}: {exc}"[:200])
        return None


def iter_people(conn, city_id: str | None = None) -> Iterable[dict[str, Any]]:
    """Every stored person (of one city), for probes and tests. Never used by a turn."""
    sql = _SELECT_PERSON + (" WHERE city_id = ?" if city_id else "") + " ORDER BY id"
    for r in conn.execute(sql, ((str(city_id),) if city_id else ())):
        yield _person_dict(r)
