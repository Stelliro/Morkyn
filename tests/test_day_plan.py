"""
Where each census person is, from the clock (docs/PremadePeople.md 4.3; app/day_plan.py).

Stell (2026-12-05): people are "spawned into buildings and such, trade routes
and all, how long it takes them to do things, what time they will likely be
where"; on street meetings: "we should factor in affinity, if high, higher
chance, if low, lower chance. an avoidance factor". These tests hold the day
plans (whole days, work in the shift, keepers in their open shops, walks timed
by the town grid), the readers (who_is_at agrees with where), the dead and the
absent kept out, the meeting chance following affinity, and the speed bounds.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-dayplan-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}
_DB = _TMP / "dayplan.db"
_CENSUS: dict = {}


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CENSUS", "AI_RPG_DB"]})
    os.environ.update(_ENV)
    os.environ["AI_RPG_DB"] = str(_DB)
    os.environ.pop("AI_RPG_CENSUS", None)
    from app import census, db

    db.init_db()
    world = _world()
    with db.connect().closing() as conn:
        census.write_world(conn, world, "preindustrial", "common", "")
    _CENSUS["world"] = world


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _world(seed: int = 3) -> dict:
    from app.world_scale import build_city

    city = build_city(random.Random(seed), origin=(1000, 1000), box_w=2, box_h=2,
                      single_side=None, slavery=False, city_id="C1", name="Ashford")
    city["band"] = "town"
    return {"id": f"dayplan-{seed}", "seed": seed * 7 + 1, "theme": "medieval",
            "cities": [city], "roads": [], "scale": "world"}


def _cells() -> tuple[dict, dict]:
    """(the dense cell, the smallest cell) of the test world, by people written."""
    from app import census, db

    world = _CENSUS["world"]
    with db.connect().closing() as conn:
        sized = sorted(world["cities"][0]["cells"],
                       key=lambda c: census.tile_numbers(conn, "C1", c["x"], c["y"])["population"])
    return sized[-1], sized[0]


@contextlib.contextmanager
def _conn():
    from app import db

    with db.connect().closing() as conn:
        yield conn


def _tile_and_people(cell: dict):
    from app import census, day_plan as dp, town_grid as tg

    world = _CENSUS["world"]
    town = tg.generate_cell(world, world["cities"][0], cell, "preindustrial", culture="common")
    tile = dp.TileMap(town)
    with _conn() as conn:
        people = census.people_of_tile(conn, "C1", cell["x"], cell["y"])
    return tile, people


def _seed() -> int:
    return int(_CENSUS["world"]["seed"])


class PlanShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import day_plan as dp

        cls.dense, cls.small = _cells()
        cls.tile, cls.people = _tile_and_people(cls.dense)
        cls.plans = {p["id"]: dp.plan_for(p, cls.tile, _seed(), 4) for p in cls.people}

    def test_the_dense_tile_is_dense(self):
        self.assertGreater(len(self.people), 2000)

    def test_a_plan_covers_the_whole_day_with_no_gap_or_overlap(self):
        from app import day_plan as dp

        for day in (None, 4):
            for person in self.people:
                plan = self.plans[person["id"]] if day == 4 else dp.plan_for(person, self.tile, _seed(), day)
                stops = plan["stops"]
                self.assertEqual(stops[0]["start"], 0, plan)
                self.assertEqual(stops[-1]["end"], 1440, plan)
                for a, b in zip(stops, stops[1:]):
                    self.assertEqual(a["end"], b["start"], plan)
                    self.assertLess(a["start"], a["end"], plan)
                self.assertTrue(any(s.get("doing") == "sleeping" for s in stops), plan)

    def test_every_kind_of_day_is_made(self):
        kinds = {plan["kind"] for plan in self.plans.values()}
        self.assertTrue({"worker", "keeper", "home"} <= kinds, kinds)

    def test_a_worker_is_at_work_in_the_shift_and_at_home_at_night(self):
        from app import day_plan as dp, shifts

        checked = 0
        for person in self.people:
            if person["role"] != "staff" or person["home"] == person["workplace"]:
                continue
            shift = shifts.shift_for(person["trade"], person["id"], _seed())
            if not shift or not (6 * 60 <= shift[0] < shift[1] <= 20 * 60):
                continue
            plan = self.plans[person["id"]]
            mid = (shift[0] + shift[1]) // 2
            at_work = dp.where(person, plan, mid + 40, 4)
            self.assertEqual((at_work["at"], at_work["plot"]), ("plot", person["workplace"]), (person, plan))
            self.assertIn(at_work["doing"], ("working", "eating"))
            night = dp.where(person, plan, 3 * 60, 4)
            self.assertEqual((night["at"], night["plot"], night["doing"]), ("plot", person["home"], "sleeping"),
                             (person, plan))
            checked += 1
        self.assertGreater(checked, 50)

    def test_a_keeper_is_in_the_shop_whenever_the_venue_is_open(self):
        from app import day_plan as dp, venues

        checked = 0
        for person in self.people:
            if person["role"] != "keeper":
                continue
            wp = person["workplace"]
            # Offices, barracks and gates are not venues: nothing says they open or close.
            if self.tile.kind.get(wp) not in venues.VENUE_KINDS:
                continue
            o, c = self.tile.hours(wp)
            always = o < 0 or c < 0 or o == c
            for day in (4, 5):
                plan = self.plans[person["id"]] if day == 4 else dp.plan_for(person, self.tile, _seed(), day)
                for minute in range(0, 1440, 10):
                    if always or self.tile.open_at(wp, minute):
                        at = dp.where(person, plan, minute, day)
                        self.assertEqual((at["at"], at.get("plot")), ("plot", wp), (person["trade"], minute, plan))
                        if not always:
                            self.assertIn(at["doing"], ("working", "eating"))
            checked += 1
        self.assertGreater(checked, 100)

    def test_walking_legs_take_the_grids_minutes(self):
        import math

        from app import town_grid as tg, town_moves as tm

        tmin = tg.tile_minutes(self.tile.side)
        legs = [s for plan in self.plans.values() for s in plan["stops"] if s["at"] == "street"]
        self.assertGreater(len(legs), 500)
        for leg in legs[:400]:
            path = tm._bfs_path(self.tile.town, self.tile.front[leg["from"]], {self.tile.front[leg["to"]]})
            want = max(1, math.ceil((len(path) - 1) * tmin - 1e-9))
            self.assertEqual(leg["leg_end"] - leg["leg_start"], want, leg)
        # The junction graph answers every pair as the grid's own search does.
        rng = random.Random(5)
        fronts = sorted(set(self.tile.front.values()))
        for _ in range(300):
            a, b = rng.sample(fronts, 2)
            path = tm._bfs_path(self.tile.town, a, {b})
            self.assertEqual(self.tile.tile_distance(a, b), len(path) - 1 if path else float("inf"))

    def test_mid_walk_is_on_the_street_heading_for_the_next_stop(self):
        from app import day_plan as dp

        seen = 0
        for pid, plan in self.plans.items():
            person = next(p for p in self.people if p["id"] == pid) if seen < 40 else None
            if person is None:
                break
            for i, stop in enumerate(plan["stops"]):
                if stop["at"] != "street" or stop["end"] - stop["start"] < 2:
                    continue
                minute = (stop["start"] + stop["end"]) // 2
                at = dp.where(person, plan, minute, 4)
                self.assertEqual(at["at"], "street")
                self.assertEqual((at["from"], at["to"], at["heading"]), (stop["from"], stop["to"], stop["to"]))
                self.assertGreater(at["progress"], 0.0)
                self.assertLess(at["progress"], 1.0)
                after = plan["stops"][i + 1] if i + 1 < len(plan["stops"]) else plan["stops"][0]
                if after["at"] == "plot":
                    self.assertEqual(after["plot"], stop["to"])
                seen += 1
                break
        self.assertGreater(seen, 20)

    def test_nobody_jumps_at_midnight(self):
        from app import day_plan as dp

        for person in self.people:
            before = dp.where(person, dp.plan_for(person, self.tile, _seed(), 6), 1439, 6)
            after = dp.where(person, dp.plan_for(person, self.tile, _seed(), 7), 0, 7)
            if before["at"] in ("plot", "out"):
                self.assertEqual((after["at"], after.get("plot")), (before["at"], before["plot"]), person)
            else:
                self.assertEqual((after["at"], after.get("from"), after.get("to")),
                                 ("street", before["from"], before["to"]), person)

    def test_the_day_varies_a_little_and_the_ordinary_day_does_not(self):
        from app import day_plan as dp

        differ = 0
        for person in self.people[:400]:
            a = dp.plan_for(person, self.tile, _seed(), 8)["stops"]
            b = dp.plan_for(person, self.tile, _seed(), 9)["stops"]
            differ += a != b
            self.assertEqual(dp.plan_for(person, self.tile, _seed())["stops"],
                             dp.plan_for(person, self.tile, _seed())["stops"])
        self.assertGreater(differ, 100)

    def test_a_street_trade_is_on_the_street_in_work_hours(self):
        from app import day_plan as dp, shifts

        checked = 0
        for person in self.people:
            if person["role"] != "household" or not dp._street_trade(person["trade"] or ""):
                continue
            shift = shifts.shift_for(person["trade"], person["id"], _seed())
            if not shift or not (6 * 60 <= shift[0] < shift[1] <= 21 * 60):
                continue
            plan = self.plans[person["id"]]
            outside = out = 0
            for minute in range(shift[0] + 30, shift[1] - 60, 5):
                at = dp.where(person, plan, minute, 4)
                outside += at["at"] in ("out", "street")
                out += at["at"] == "out"
                if at["at"] == "out":
                    self.assertNotEqual(at["plot"], person["home"], plan)
                    self.assertIn(at["doing"], ("selling", "on watch", "working"))
            total = len(range(shift[0] + 30, shift[1] - 60, 5))
            self.assertGreater(outside, total * 0.9, (person["trade"], plan))
            self.assertGreater(out, total * 0.5, (person["trade"], plan))
            night = dp.where(person, plan, 3 * 60, 4)
            self.assertEqual((night["at"], night.get("plot")), ("plot", person["home"]), plan)
            checked += 1
        self.assertGreater(checked, 20)

    def test_an_idle_householder_is_outdoors_for_part_of_daylight_and_home_at_night(self):
        from app import day_plan as dp

        checked = 0
        for person in self.people:
            plan = self.plans[person["id"]]
            if person["role"] != "household" or plan["kind"] != "home":
                continue
            day = [dp.where(person, plan, m, 4) for m in range(dp.DAYLIGHT[0], dp.DAYLIGHT[1], 5)]
            outdoors = sum(1 for at in day if at["at"] == "out" or (at["at"] == "plot" and at["plot"] != person["home"]))
            at_home = sum(1 for at in day if at["at"] == "plot" and at["plot"] == person["home"])
            self.assertGreater(outdoors, 0, plan)
            self.assertGreater(at_home, 0, plan)
            for at in day:
                if at["at"] == "out":
                    self.assertEqual(at["plot"], person["home"])
                    self.assertLessEqual(len(at["doing"].split()), 3)
            for minute in (3 * 60, 4 * 60):  # the regulars are home by 02:00 and a short walk
                night = dp.where(person, plan, minute, 4)
                self.assertEqual((night["at"], night.get("plot"), night["doing"]),
                                 ("plot", person["home"], "sleeping"), plan)
            # Nobody sits out in the dark.
            for stop in plan["stops"]:
                if stop["at"] == "out":
                    self.assertGreaterEqual(stop["start"], dp.DAYLIGHT[0])
                    self.assertLessEqual(stop["end"], dp.DAYLIGHT[1])
            checked += 1
        self.assertGreater(checked, 100)

    def test_some_stay_late_and_regulars_stay_past_midnight(self):
        from app import day_plan as dp

        late = past_midnight = 0
        for person in self.people:
            plan = self.plans[person["id"]]
            at = dp.where(person, plan, 23 * 60 + 10, 4)
            late += at["at"] == "plot" and at["doing"] == "drinking"
            after = dp.where(person, plan, 60, 4)
            if after["at"] == "plot" and after["doing"] == "drinking":
                past_midnight += 1
                self.assertIn(self.tile.kind[after["plot"]], dp.DRINK_KINDS)
                self.assertTrue(self.tile.open_at(after["plot"], 60))
                # A regular every night: the same place at 01:00 the day after too.
                again = dp.where(person, dp.plan_for(person, self.tile, _seed(), 5), 60, 5)
                self.assertEqual((again["at"], again.get("plot")), ("plot", after["plot"]))
        self.assertGreater(late, 50)
        self.assertGreater(past_midnight, 10)

    def test_nobody_drinks_at_a_closed_venue(self):
        from app import day_plan as dp

        for person in self.people:
            for stop in self.plans[person["id"]]["stops"]:
                if stop["at"] == "plot" and stop["doing"] in ("drinking", "shopping"):
                    for minute in range(stop["start"], stop["end"], 5):
                        self.assertTrue(self.tile.open_at(stop["plot"], minute), (person["id"], stop))


class DeterminismTests(unittest.TestCase):
    _SCRIPT = (
        "import json, random, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from app import cast, day_plan as dp, town_grid as tg\n"
        "from app.world_scale import build_city\n"
        "city = build_city(random.Random(3), origin=(1000, 1000), box_w=2, box_h=2, single_side=None, slavery=False,"
        " city_id='C1', name='Ashford')\n"
        "city['band'] = 'town'\n"
        "world = {'id': 'dayplan-3', 'seed': 22, 'theme': 'medieval', 'cities': [city], 'roads': [], 'scale': 'world'}\n"
        "cell = min(city['cells'], key=lambda c: (c['x'], c['y']))\n"
        "town = tg.generate_cell(world, city, cell, 'preindustrial', culture='common')\n"
        "tile = dp.TileMap(town)\n"
        "out = []\n"
        "for p in cast.cast_for_cell(world, city, cell, 'preindustrial', town=town)[::3]:\n"
        "    person = dict(p, home=p['home_n'], workplace=p['workplace_n'], born_day=0, died_day=0)\n"
        "    out.append(dp.plan_for(person, tile, 22, 11)['stops'])\n"
        "print(json.dumps(out, sort_keys=True))\n"
    )

    def test_the_same_plans_in_another_process(self):
        script = _TMP / "dayplan_subprocess.py"
        script.write_text(self._SCRIPT, encoding="utf-8")
        runs = []
        for _ in range(2):
            done = subprocess.run([sys.executable, str(script), str(ROOT)], capture_output=True, text=True,
                                  timeout=300, cwd=str(_TMP))
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            runs.append(hashlib.sha256(done.stdout.encode()).hexdigest())
        self.assertEqual(runs[0], runs[1])
        # And this process agrees.
        from app import cast, day_plan as dp, town_grid as tg
        from app.world_scale import build_city

        city = build_city(random.Random(3), origin=(1000, 1000), box_w=2, box_h=2, single_side=None, slavery=False,
                          city_id="C1", name="Ashford")
        city["band"] = "town"
        world = {"id": "dayplan-3", "seed": 22, "theme": "medieval", "cities": [city], "roads": [], "scale": "world"}
        cell = min(city["cells"], key=lambda c: (c["x"], c["y"]))
        town = tg.generate_cell(world, city, cell, "preindustrial", culture="common")
        tile = dp.TileMap(town)
        out = []
        for p in cast.cast_for_cell(world, city, cell, "preindustrial", town=town)[::3]:
            person = dict(p, home=p["home_n"], workplace=p["workplace_n"], born_day=0, died_day=0)
            out.append(dp.plan_for(person, tile, 22, 11)["stops"])
        here = hashlib.sha256((json.dumps(out, sort_keys=True) + "\n").encode()).hexdigest()
        self.assertEqual(here, runs[0])
        # The street life is in what was compared: doorsteps, street rounds, the late drinkers.
        doings = {s["doing"] for stops in out for s in stops if s["at"] == "out"}
        self.assertTrue(doings & {"selling", "working", "on watch"}, doings)
        self.assertTrue(doings - {"selling", "working", "on watch"}, doings)


class ReaderTests(unittest.TestCase):
    def setUp(self):
        from app import day_plan as dp

        dp.clear_caches()

    def test_who_is_at_agrees_with_where_for_everyone_of_a_small_tile(self):
        from app import day_plan as dp

        _dense, small = _cells()
        tile, people = _tile_and_people(small)
        world = _CENSUS["world"]
        day = 3
        with _conn() as conn:
            for minute in (3 * 60, 8 * 60 + 5, 12 * 60 + 30, 18 * 60, 21 * 60 + 40):
                want: dict[int, set[str]] = {}
                for person in people:
                    at = dp.where(person, dp.plan_for(person, tile, _seed(), day), minute, day)
                    if at["at"] == "plot":
                        want.setdefault(at["plot"], set()).add(person["id"])
                abs_minute = (day - 1) * 1440 + minute
                for plot in sorted(set(want) | set(list(tile.plots)[:40])):
                    got = {p["id"] for p in dp.who_is_at(conn, "C1", small["x"], small["y"], plot, abs_minute,
                                                         world=world)}
                    self.assertEqual(got, want.get(plot, set()), (minute, plot))

    def test_the_street_readers_agree_with_where_for_everyone_of_a_tile(self):
        from app import day_plan as dp

        dense, _small = _cells()
        tile, people = _tile_and_people(dense)
        world = _CENSUS["world"]
        day = 3
        whole = tile.side  # a radius that covers the cell
        kinds = set()
        with _conn() as conn:
            for minute in (3 * 60, 8 * 60 + 5, 12 * 60 + 30, 17 * 60 + 30, 23 * 60 + 20):
                abs_minute = (day - 1) * 1440 + minute
                want_street: dict[str, tuple] = {}
                for person in people:
                    at = dp.where(person, dp.plan_for(person, tile, _seed(), day), minute, day)
                    kinds.add(at["at"])
                    if at["at"] == "out":
                        want_street[person["id"]] = ("out", at["plot"], at["doing"])
                    elif at["at"] == "street":
                        want_street[person["id"]] = ("street", at["from"], at["to"])
                got = dp.who_is_on_street(conn, "C1", dense["x"], dense["y"], (tile.side // 2, tile.side // 2),
                                          abs_minute, whole, world=world)
                got_street = {p["id"]: (p["at"], p["plot"], p["doing"]) if p["at"] == "out"
                              else (p["at"], p["from"], p["to"]) for p in got}
                self.assertEqual(got_street, want_street, minute)
                # Each one is found where where() puts them, at radius 0.
                for pid, spot in list(want_street.items())[:60]:
                    if spot[0] != "out":
                        continue
                    door = tile.front[spot[1]]
                    near = dp.who_is_on_street(conn, "C1", dense["x"], dense["y"],
                                               (door % tile.side, door // tile.side), abs_minute, 0, world=world)
                    self.assertIn(pid, {p["id"] for p in near})
        self.assertEqual(kinds, {"plot", "out", "street"})

    def test_a_shop_street_at_midday_hands_its_open_shops_keepers_first(self):
        from app import day_plan as dp

        dense, _small = _cells()
        tile, people = _tile_and_people(dense)
        world = _CENSUS["world"]
        keepers = {p["workplace"]: p for p in people if p["role"] == "keeper"}
        abs_minute = 1440 + 12 * 60
        checked = 0
        with _conn() as conn:
            for kind in ("tailor", "general_store", "apothecary", "smithy"):
                for n in tile.by_kind.get(kind, [])[:3]:
                    if n not in keepers or not tile.open_at(n, 12 * 60):
                        continue
                    door = tile.front[n]
                    view = dp.street_view(conn, "C1", dense["x"], dense["y"], (door % tile.side, door // tile.side),
                                          abs_minute, world=world)
                    keeper = keepers[n]
                    found = [p for p in view if p["id"] == keeper["id"]]
                    self.assertEqual(len(found), 1, (kind, view[:3]))
                    self.assertEqual(found[0]["view"], "venue")
                    self.assertEqual(found[0]["doing"], f"working at the {dp.venues.kind_label(kind)}")
                    # Shops first, then the street, then passers-by; nobody twice.
                    ranks = [dp.VIEW_RANK[p["view"]] for p in view]
                    self.assertEqual(ranks, sorted(ranks))
                    self.assertEqual(len({p["id"] for p in view}), len(view))
                    self.assertEqual(view[0]["view"], "venue")
                    checked += 1
        self.assertGreater(checked, 3)

    def test_night_is_quiet(self):
        from app import day_plan as dp

        dense, _small = _cells()
        tile, _people = _tile_and_people(dense)
        world = _CENSUS["world"]
        points = [tile.front[n] for n in sorted(tile.front)[::25]]
        busy = {}
        with _conn() as conn:
            for minute in (12 * 60, 23 * 60, 3 * 60):
                total = 0
                for door in points:
                    view = dp.street_view(conn, "C1", dense["x"], dense["y"], (door % tile.side, door // tile.side),
                                          1440 + minute, world=world)
                    total += len(view)
                    if dp.is_night(minute):
                        for p in view:
                            self.assertTrue(p["view"] in ("venue", "passing") or p["doing"] == "on watch", p)
                            if p["view"] == "venue":
                                self.assertTrue(tile.open_at(p["plot"], minute))
                busy[minute] = total
        self.assertGreater(busy[12 * 60], 3 * busy[3 * 60], busy)
        self.assertGreater(busy[12 * 60], busy[23 * 60], busy)

    def test_taverns_still_have_customers_late(self):
        from app import day_plan as dp

        dense, _small = _cells()
        world = _CENSUS["world"]
        tile, _people = _tile_and_people(dense)
        taverns = tile.by_kind.get("tavern", []) + tile.by_kind.get("inn", [])
        with _conn() as conn:
            counts = {}
            for minute in (23 * 60, 24 * 60 + 30):
                counts[minute] = sum(
                    1 for n in taverns for p in dp.who_is_at(conn, "C1", dense["x"], dense["y"], n, 1440 + minute,
                                                             world=world) if p["doing"] == "drinking")
        self.assertGreater(counts[23 * 60], 20, counts)
        self.assertGreater(counts[24 * 60 + 30], 5, counts)

    def test_the_dead_and_the_absent_never_appear(self):
        from app import census, day_plan as dp

        dense, _small = _cells()
        world = _CENSUS["world"]
        tile, people = _tile_and_people(dense)
        tavern = next(n for n in tile.by_kind.get("tavern", []))
        with _conn() as conn:
            abs_minute = 2 * 1440 + 19 * 60
            here = dp.who_is_at(conn, "C1", dense["x"], dense["y"], tavern, abs_minute, world=world)
            self.assertTrue(here)
            dead, gone = here[0]["id"], here[-1]["id"]
            conn.execute("UPDATE cast SET died_day = 2 WHERE id = ?", (dead,))
            conn.execute("UPDATE cast_tiles SET died = died + 1, population = population - 1 "
                         "WHERE city_id = 'C1' AND cx = ? AND cy = ?", (dense["x"], dense["y"]))
            dp.mark_elsewhere(conn, gone, "on the road north")
            conn.commit()
            try:
                after = {p["id"] for p in dp.who_is_at(conn, "C1", dense["x"], dense["y"], tavern, abs_minute,
                                                       world=world)}
                self.assertNotIn(dead, after)
                self.assertNotIn(gone, after)
                person = census.person(conn, dead)
                self.assertEqual(dp.where(person, dp.plan_for(person, tile, _seed(), 3), 600, 3)["doing"], "dead")
                # Nowhere else either, at any hour, on the street or in a meeting.
                for minute in range(0, 1440, 30):
                    t = 2 * 1440 + minute
                    walkers = dp.who_is_on_street(conn, "C1", dense["x"], dense["y"], tavern, t, 500, world=world)
                    self.assertFalse({dead, gone} & {p["id"] for p in walkers})
                path = list(range(0, tile.side * tile.side))
                path = [i for i in path if tile.roads[i]]
                met = dp.meetings_on_walk(conn, "C1", dense["x"], dense["y"], path, 2 * 1440, 3 * 1440,
                                          affinity_of=lambda p: 100, world=world)
                self.assertFalse({dead, gone} & {m["id"] for m in met})
                # An absence with an end runs out.
                dp.mark_elsewhere(conn, gone, "visiting", until=abs_minute - 1)
                back = {p["id"] for p in dp.who_is_at(conn, "C1", dense["x"], dense["y"], tavern, abs_minute,
                                                      world=world)}
                self.assertIn(gone, back)
            finally:
                conn.execute("UPDATE cast SET died_day = 0 WHERE id = ?", (dead,))
                conn.execute("UPDATE cast_tiles SET died = died - 1, population = population + 1 "
                             "WHERE city_id = 'C1' AND cx = ? AND cy = ?", (dense["x"], dense["y"]))
                dp.clear_elsewhere(conn, gone)
                conn.commit()

    def test_who_is_on_the_street_finds_a_walker_where_their_leg_puts_them(self):
        from app import day_plan as dp

        dense, _small = _cells()
        world = _CENSUS["world"]
        tile, people = _tile_and_people(dense)
        day = 2
        with _conn() as conn:
            for person in people[:600]:
                plan = dp.plan_for(person, tile, _seed(), day)
                leg = next((s for s in plan["stops"] if s["at"] == "street" and s["end"] - s["start"] >= 3), None)
                if leg is None:
                    continue
                minute = leg["start"] + 1
                abs_minute = (day - 1) * 1440 + minute
                path = tile.path(leg["from"], leg["to"])
                progress = (minute - leg["leg_start"]) / (leg["leg_end"] - leg["leg_start"])
                spot = path[int(round(progress * (len(path) - 1)))]
                point = (spot % tile.side, spot // tile.side)
                near = dp.who_is_on_street(conn, "C1", dense["x"], dense["y"], point, abs_minute, 0, world=world)
                found = [p for p in near if p["id"] == person["id"]]
                self.assertEqual(len(found), 1, (person, leg))
                self.assertEqual((found[0]["to"], found[0]["heading"]), (leg["to"], leg["to"]))
                far = (point[0] + 60) % tile.side, point[1]
                self.assertNotIn(person["id"], {p["id"] for p in dp.who_is_on_street(
                    conn, "C1", dense["x"], dense["y"], far, abs_minute, 2, world=world)})
                return
        self.fail("no walker found")

    def test_evening_places_fill_in_the_evening(self):
        from app import day_plan as dp

        dense, _small = _cells()
        world = _CENSUS["world"]
        tile, _people = _tile_and_people(dense)
        taverns = tile.by_kind.get("tavern", []) + tile.by_kind.get("inn", [])
        with _conn() as conn:
            drinking = 0
            for n in taverns:
                drinking += sum(1 for p in dp.who_is_at(conn, "C1", dense["x"], dense["y"], n, 2 * 1440 + 19 * 60,
                                                        world=world) if p["doing"] == "drinking")
            self.assertGreater(drinking, 20)


class MeetingTests(unittest.TestCase):
    def test_the_chance_follows_affinity(self):
        from app import day_plan as dp

        self.assertEqual(dp.meet_chance(None), dp.MEET_BASE_CHANCE)
        self.assertEqual(dp.meet_chance(0), dp.MEET_BASE_CHANCE)
        values = [dp.meet_chance(a) for a in (-100, -60, -20, 0, 20, 60, 100)]
        self.assertEqual(values, sorted(values))
        self.assertLess(values[0], values[3])
        self.assertGreater(values[-1], values[3])
        self.assertGreaterEqual(values[0], dp.MEET_CHANCE_MIN)
        self.assertLessEqual(values[-1], dp.MEET_CHANCE_MAX)

    def test_more_meetings_with_friends_fewer_with_those_who_dislike(self):
        from app import day_plan as dp

        dense, _small = _cells()
        world = _CENSUS["world"]
        tile, _people = _tile_and_people(dense)
        rng = random.Random(9)
        plots = sorted(tile.front)
        counts = {"liked": 0, "unmet": 0, "disliked": 0}
        crossings = 0
        with _conn() as conn:
            for trial in range(60):
                a, b = rng.sample(plots, 2)
                path = tile.path(a, b)
                if len(path) < 20:
                    continue
                start = 2 * 1440 + rng.choice((7 * 60, 8 * 60, 12 * 60, 17 * 60, 18 * 60)) + rng.randrange(60)
                end = start + max(1, int(len(path) * tile.tile_minutes))
                for label, affinity in (("liked", lambda p: 90), ("unmet", None), ("disliked", lambda p: -90)):
                    met = dp.meetings_on_walk(conn, "C1", dense["x"], dense["y"], path, start, end,
                                              affinity_of=affinity or (lambda p: None), world=world)
                    counts[label] += len(met)
                    for m in met:
                        self.assertIn(m["for"], ("work", "home", "drinking", "at prayer", "shopping", "errand"))
                        self.assertIn(m["tile"], path)
                        self.assertEqual(m["heading"], m["to"])
                crossings += 1
        self.assertGreater(crossings, 20)
        self.assertGreater(counts["unmet"], 10, counts)
        self.assertGreater(counts["liked"], counts["unmet"], counts)
        self.assertLess(counts["disliked"], counts["unmet"], counts)

    def test_a_meeting_is_seeded(self):
        from app import day_plan as dp

        dense, _small = _cells()
        world = _CENSUS["world"]
        tile, _people = _tile_and_people(dense)
        plots = sorted(tile.front)
        path = max((tile.path(plots[i], plots[-1 - i]) for i in range(10)), key=len)
        with _conn() as conn:
            first = dp.meetings_on_walk(conn, "C1", dense["x"], dense["y"], path, 2 * 1440 + 480, 2 * 1440 + 490,
                                        world=world)
            dp.clear_caches()
            again = dp.meetings_on_walk(conn, "C1", dense["x"], dense["y"], path, 2 * 1440 + 480, 2 * 1440 + 490,
                                        world=world)
        self.assertEqual(first, again)


class SpeedTests(unittest.TestCase):
    def test_a_dense_tile_is_answered_fast(self):
        from app import cast, day_plan as dp, town_grid as tg

        dense, _small = _cells()
        world = _CENSUS["world"]
        cast.clear_caches()
        tg.clear_caches()
        dp.clear_caches()
        with _conn() as conn:
            t0 = time.perf_counter()
            dp.who_is_at(conn, "C1", dense["x"], dense["y"], 0, 3 * 1440 + 600, world=world)
            cold = time.perf_counter() - t0
            t0 = time.perf_counter()
            for minute in range(50):
                dp.who_is_at(conn, "C1", dense["x"], dense["y"], minute, 3 * 1440 + 600 + minute, world=world)
            warm = (time.perf_counter() - t0) / 50
        # Measured on the owner's machine: about 0.17 s cold with a stored cell, 0.24 s when the
        # cell is generated (this test), under 0.2 ms warm. The bound leaves room for a loaded suite.
        self.assertLess(cold, 0.9, cold)
        self.assertLess(warm, 0.01, warm)

    def test_the_street_is_answered_fast(self):
        from app import cast, day_plan as dp, town_grid as tg

        dense, _small = _cells()
        world = _CENSUS["world"]
        tile, _people = _tile_and_people(dense)
        door = tile.front[tile.markets[0]] if tile.markets else tile.front[sorted(tile.front)[0]]
        point = (door % tile.side, door // tile.side)
        cast.clear_caches()
        tg.clear_caches()
        dp.clear_caches()
        with _conn() as conn:
            t0 = time.perf_counter()
            dp.who_is_on_street(conn, "C1", dense["x"], dense["y"], point, 3 * 1440 + 720, world=world)
            cold = time.perf_counter() - t0
            t0 = time.perf_counter()
            for minute in range(50):
                dp.who_is_on_street(conn, "C1", dense["x"], dense["y"], point, 3 * 1440 + 720 + minute, world=world)
                dp.street_view(conn, "C1", dense["x"], dense["y"], point, 3 * 1440 + 720 + minute, world=world)
            warm = (time.perf_counter() - t0) / 50
        # Measured 2026-12-05 on a 3,320-person tile of a forest_march world: about 0.24 s cold with a
        # stored cell, 0.39 s when the cell is generated (this test), under 1 ms warm for both readers.
        self.assertLess(cold, 0.9, cold)
        self.assertLess(warm, 0.02, warm)


if __name__ == "__main__":
    unittest.main()
