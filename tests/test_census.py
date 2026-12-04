"""
The census (docs/PremadePeople.md 4.1, 4.2, 4.7; app/census.py): everyone written
at world creation, and the world moving on by daily tile rolls.

Stell (2026-12-05): "try writing everyone at world creation"; "not an event
queue ... generalized tile events through rng". These tests hold the store, the
readers, the rolls' determinism and bounds, and the switch (off by default).
"""
from __future__ import annotations

import contextlib
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-census-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CENSUS"]})
    os.environ.update(_ENV)
    os.environ.pop("AI_RPG_CENSUS", None)


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


_DB_SERIAL = [0]


@contextlib.contextmanager
def _fresh_db():
    """A brand-new save of its own (absolute temp path), opened with .closing()."""
    from app import db

    _DB_SERIAL[0] += 1
    path = _TMP / f"census-{_DB_SERIAL[0]}.db"
    saved = os.environ.get("AI_RPG_DB")
    os.environ["AI_RPG_DB"] = str(path)
    try:
        db.init_db()
        with db.connect().closing() as conn:
            yield conn
    finally:
        if saved is None:
            os.environ.pop("AI_RPG_DB", None)
        else:
            os.environ["AI_RPG_DB"] = saved


def _world(seed: int = 3, box: tuple[int, int] = (2, 2), band: str = "town") -> dict:
    from app.world_scale import build_city

    city = build_city(random.Random(seed), origin=(1000, 1000), box_w=box[0], box_h=box[1],
                      single_side=None, slavery=False, city_id="C1", name="Ashford")
    city["band"] = band
    return {"id": f"census-{seed}-{box[0]}x{box[1]}", "seed": seed * 7 + 1, "theme": "medieval",
            "cities": [city], "roads": [], "scale": "world"}


def _count(conn, sql: str, args: tuple = ()) -> int:
    return int(conn.execute(sql, args).fetchone()[0])


class WriteWorldTests(unittest.TestCase):
    def test_one_row_per_person_and_per_cell_and_idempotent(self):
        from app import cast, census

        world = _world()
        city = world["cities"][0]
        expected = sum(len(cast.cast_for_cell(world, city, cell, "preindustrial")) for cell in city["cells"])
        seen: list[tuple[int, int]] = []
        with _fresh_db() as conn:
            result = census.write_world(conn, world, "preindustrial", "common", "",
                                        progress=lambda d, t: seen.append((d, t)))
            self.assertEqual(result["people"], expected)
            self.assertEqual(_count(conn, "SELECT COUNT(*) FROM cast"), expected)
            self.assertEqual(_count(conn, "SELECT COUNT(*) FROM cast_tiles"), len(city["cells"]))
            self.assertEqual(seen[-1], (len(city["cells"]), len(city["cells"])))
            again = census.write_world(conn, world, "preindustrial", "common", "")
            self.assertEqual((again["people"], again["cells"]), (0, 0))
            self.assertEqual(_count(conn, "SELECT COUNT(*) FROM cast"), expected)
            # Tile numbers start at the people written, alive.
            for cell in city["cells"]:
                n = census.tile_numbers(conn, "C1", cell["x"], cell["y"])
                self.assertEqual(n["population"], len(census.people_of_tile(conn, "C1", cell["x"], cell["y"])))
                self.assertEqual((n["born"], n["died"], n["last_day"]), (0, 0, 1))

    def test_given_and_family_are_held_apart_and_a_household_shares_one_family(self):
        from app import census
        from app import name_registry as nr

        world = _world()
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", "common", "")
            census.roll_days(conn, world, 200)
            conn.commit()
            rows = list(census.iter_people(conn))
            self.assertTrue(any(r["born_day"] > 0 for r in rows))
            reg = nr.registry("common_medieval")
            for r in rows:
                self.assertTrue(r["given"], r)
                self.assertEqual(r["name_registry"], "common_medieval", r)
                self.assertEqual(r["name"], nr.render_in(reg, r["given"], r["family"]), r)
            houses: dict[tuple, set[tuple[str, str]]] = {}
            for r in rows:
                if r["role"] == "household":
                    houses.setdefault((r["cx"], r["cy"], r["home"]), set()).add((r["family"], r["family_key"]))
            self.assertTrue(houses)
            for key, families in houses.items():
                self.assertEqual(len(families), 1, (key, families))
            # The readers return both.
            one = census.person(conn, rows[0]["id"])
            self.assertEqual((one["given"], one["family"]), (rows[0]["given"], rows[0]["family"]))
            tile = census.people_of_tile(conn, rows[0]["city_id"], rows[0]["cx"], rows[0]["cy"])
            self.assertTrue(all("given" in p and "family" in p for p in tile))

    def test_another_world_replaces_the_census(self):
        from app import census

        with _fresh_db() as conn:
            census.write_world(conn, _world(3, (1, 1), "village"), "preindustrial", "common", "")
            other = _world(4, (1, 1), "village")
            census.write_world(conn, other, "preindustrial", "common", "")
            ids = {r[0] for r in conn.execute("SELECT DISTINCT cx || ',' || cy FROM cast_tiles")}
            cell = other["cities"][0]["cells"][0]
            self.assertEqual(ids, {f"{cell['x']},{cell['y']}"})

    def test_readers_by_tile_plot_and_id(self):
        from app import cast, census

        world = _world()
        city = world["cities"][0]
        cell = max(city["cells"], key=lambda c: int(c["side"]))
        folk = cast.cast_for_cell(world, city, cell, "preindustrial")
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", "common", "")
            tile = census.people_of_tile(conn, "C1", cell["x"], cell["y"])
            self.assertEqual({p["id"] for p in tile}, {p["id"] for p in folk})
            keeper = next(p for p in folk if p["role"] == "keeper")
            plot = census.people_of_plot(conn, "C1", cell["x"], cell["y"], keeper["workplace_n"])
            want = {p["id"] for p in folk if keeper["workplace_n"] in (p["workplace_n"], p["home_n"])}
            self.assertEqual({p["id"] for p in plot}, want)
            one = census.person(conn, keeper["id"])
            for field in ("name", "sex", "pronouns", "trade", "age_band", "role"):
                self.assertEqual(one[field], keeper[field])
            self.assertEqual(one["workplace"], keeper["workplace_n"])
            self.assertEqual(one["home"], keeper["home_n"])
            self.assertEqual(one["traits"], keeper["traits"])
            self.assertEqual((one["died_day"], one["npc_id"], one["born_day"]), (0, 0, 0))
            self.assertIsNone(census.person(conn, "Pnobody"))


class RollTests(unittest.TestCase):
    @staticmethod
    def _history(conn) -> list[tuple]:
        return [tuple(r) for r in conn.execute(
            "SELECT day, city_id, cx, cy, kind, person_id, note FROM cast_history ORDER BY id")]

    @staticmethod
    def _people(conn) -> list[tuple]:
        return [tuple(r) for r in conn.execute("SELECT * FROM cast ORDER BY id")]

    def test_same_seed_same_history_in_two_fresh_saves(self):
        from app import census

        world = _world()
        out = []
        for _ in range(2):
            with _fresh_db() as conn:
                census.write_world(conn, world, "preindustrial", "common", "")
                census.roll_days(conn, world, 120)
                conn.commit()
                out.append((self._history(conn), self._people(conn)))
        self.assertTrue(out[0][0])
        self.assertEqual(out[0], out[1])

    def test_catch_up_equals_one_day_at_a_time(self):
        from app import census

        world = _world()
        with _fresh_db() as a:
            census.write_world(a, world, "preindustrial", "common", "")
            census.roll_days(a, world, 150)
            a.commit()
            ha, pa = self._history(a), self._people(a)
        with _fresh_db() as b:
            census.write_world(b, world, "preindustrial", "common", "")
            for day in range(2, 151):
                census.roll_days(b, world, day)
            b.commit()
            hb, pb = self._history(b), self._people(b)
        # One call rolls tile by tile, the daily calls day by day: the same rows, written in another order.
        by_tile_day = lambda h: h[:4]  # noqa: E731 (stable: a tile-day's own rows keep their order)
        self.assertTrue(ha)
        self.assertEqual(sorted(ha, key=by_tile_day), sorted(hb, key=by_tile_day))
        self.assertEqual(pa, pb)

    def test_a_met_person_never_dies_and_numbers_add_up(self):
        from app import census

        world = _world()
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", "common", "")
            start = {(r[0], r[1], r[2]): int(r[3]) for r in conn.execute(
                "SELECT city_id, cx, cy, population FROM cast_tiles")}
            # Every old person is met: none of them may be picked.
            conn.execute("UPDATE cast SET npc_id = 7 WHERE age_band = 'older'")
            conn.commit()
            census.roll_days(conn, world, 365)
            conn.commit()
            self.assertEqual(_count(conn, "SELECT COUNT(*) FROM cast WHERE npc_id != 0 AND died_day != 0"), 0)
            self.assertGreater(_count(conn, "SELECT COUNT(*) FROM cast WHERE died_day != 0"), 0)
            for (city_id, cx, cy), pop0 in start.items():
                n = census.tile_numbers(conn, city_id, cx, cy)
                self.assertEqual(n["population"], pop0 + n["born"] - n["died"])
                alive = _count(conn, "SELECT COUNT(*) FROM cast WHERE city_id = ? AND cx = ? AND cy = ? AND died_day = 0",
                               (city_id, cx, cy))
                self.assertEqual(n["population"], alive)
                self.assertEqual(n["last_day"], 365)
            births = [h for h in census.history_since(conn, 0) if h["kind"] == "birth"]
            self.assertTrue(births)
            child = census.person(conn, births[0]["person_id"])
            self.assertEqual((child["age_band"], child["household"], child["born_day"]),
                             ("child", "child", births[0]["day"]))
            self.assertIn(child["pronouns"], ("he", "she"))
            self.assertEqual(census.history_since(conn, 10_000), [])
            self.assertTrue(all(h["city_id"] == "C1" for h in census.history_since(conn, 0, "C1")))

    def test_long_run_rates_land_near_the_expected(self):
        from app import census

        world = _world()
        city = world["cities"][0]
        cell = max(city["cells"], key=lambda c: int(c["side"]))
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", "common", "")
            n0 = census.tile_numbers(conn, "C1", cell["x"], cell["y"])
            self.assertGreater(n0["population"], 1000)
            for upto in (366, 731, 1096):
                census.roll_days(conn, world, upto)
            conn.commit()
            n = census.tile_numbers(conn, "C1", cell["x"], cell["y"])
        mb, md = census.daily_means(n0["population"], "preindustrial", n0["danger"], n0["density"])
        days = 1095
        self.assertLess(abs(n["born"] - mb * days), 0.3 * mb * days, (n["born"], mb * days))
        self.assertLess(abs(n["died"] - md * days), 0.3 * md * days, (n["died"], md * days))

    def test_more_than_400_days_owed_is_capped(self):
        from app import census

        world = _world()
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", "common", "")
            result = census.roll_days(conn, world, 1 + 400 + 600)
            conn.commit()
            tiles = _count(conn, "SELECT COUNT(*) FROM cast_tiles")
            self.assertEqual(result["aggregate_tiles"], tiles)
            self.assertEqual(result["days"], tiles * census.CATCHUP_DAYS_MAX)
            notes = [h for h in census.history_since(conn, 0) if h["kind"] == "catchup"]
            self.assertEqual(len(notes), tiles)
            self.assertTrue(all(h["day"] == 601 for h in notes))
            # Day-by-day rows only for the last 400 days; aggregate deaths capped per tile.
            daily = _count(conn, "SELECT COUNT(*) FROM cast_history WHERE kind = 'birth' AND day <= 601")
            self.assertEqual(daily, 0)
            for r in conn.execute("SELECT city_id, cx, cy FROM cast_tiles"):
                named = _count(conn, "SELECT COUNT(*) FROM cast_history WHERE kind = 'death' AND day <= 601 "
                                     "AND city_id = ? AND cx = ? AND cy = ?", tuple(r))
                self.assertLessEqual(named, census.AGGREGATE_DEATH_PICKS_MAX)
                n = census.tile_numbers(conn, *tuple(r))
                self.assertEqual(n["last_day"], 1001)


class NewbornNameTests(unittest.TestCase):
    """A newborn is named from its household's registry, in its own form of the household's key."""

    def _births(self, culture: str) -> tuple[list[dict], dict[str, dict]]:
        from app import census

        world = _world(3, (1, 1), "town")
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", culture, "")
            for upto in (366, 731):  # day by day (a catch-up past 400 days writes no births)
                census.roll_days(conn, world, upto)
            conn.commit()
            rows = {r["id"]: r for r in census.iter_people(conn)}
            births = [rows[h["person_id"]] for h in census.history_since(conn, 0) if h["kind"] == "birth"]
        return births, rows

    def test_a_newborn_follows_the_households_rule(self):
        from app import name_registry as nr

        for culture, reg_id in (("norse", "norse"), ("slavic", "slavic_east"), ("polish", "polish"),
                                ("arabic", "arabic"), ("latin", "latin_roman"), ("common", "common_medieval")):
            births, rows = self._births(culture)
            self.assertGreater(len(births), 20, culture)
            reg = nr.registry(reg_id)
            by_home: dict[tuple, list[dict]] = {}
            for r in rows.values():
                if r["role"] == "household" and r["born_day"] == 0:
                    by_home.setdefault((r["cx"], r["cy"], r["home"]), []).append(r)
            sexes = set()
            for child in births:
                self.assertEqual(child["name_registry"], reg_id, child)
                house = by_home[(child["cx"], child["cy"], child["home"])]
                self.assertEqual(child["family_key"], house[0]["family_key"], child)
                self.assertEqual(child["family"], nr.person_form(reg, child["family_key"], child["sex"]), child)
                self.assertIn(child["given"], reg["given"][child["sex"]], child)
                self.assertIn(child["family"], child["name"])
                sexes.add(child["sex"])
            self.assertEqual(sexes, {"female", "male"}, culture)
            names = [r["name"].lower() for r in rows.values() if r["cx"] == births[0]["cx"] and r["cy"] == births[0]["cy"]]
            self.assertEqual(len(names), len(set(names)), culture)
        # Norse daughters carry -sdottir of the house's line; Slavic daughters the -a form.
        births, _rows = self._births("norse")
        for child in births:
            stem = child["family_key"][: -len("sson")]
            self.assertEqual(child["family"], stem + ("sdottir" if child["sex"] == "female" else "sson"))

    def test_rows_without_a_registry_are_named_the_old_way(self):
        from app import census

        world = _world()
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", "common", "")
            conn.execute("UPDATE cast SET family_key = '', name_registry = ''")
            conn.commit()
            census.roll_days(conn, world, 120)
            conn.commit()
            births = [census.person(conn, h["person_id"]) for h in census.history_since(conn, 0) if h["kind"] == "birth"]
            self.assertTrue(births)
            for child in births:
                self.assertEqual((child["family_key"], child["name_registry"]), ("", ""))
                self.assertTrue(child["name"].startswith(child["given"]), child)

    def test_an_older_cast_table_gets_the_new_columns(self):
        import sqlite3

        from app import db

        _DB_SERIAL[0] += 1
        path = _TMP / f"census-old-{_DB_SERIAL[0]}.db"
        old = sqlite3.connect(str(path))
        old.execute(
            "CREATE TABLE cast (id TEXT NOT NULL PRIMARY KEY, city_id TEXT NOT NULL, cx INTEGER NOT NULL, "
            "cy INTEGER NOT NULL, home INTEGER NOT NULL, workplace INTEGER, name TEXT NOT NULL, "
            "given TEXT NOT NULL DEFAULT '', family TEXT NOT NULL DEFAULT '', sex TEXT NOT NULL, "
            "pronouns TEXT NOT NULL, age_band TEXT NOT NULL, trade TEXT NOT NULL DEFAULT '', "
            "role TEXT NOT NULL DEFAULT '', household TEXT NOT NULL DEFAULT '', traits TEXT NOT NULL DEFAULT '[]', "
            "born_day INTEGER NOT NULL DEFAULT 0, died_day INTEGER NOT NULL DEFAULT 0, "
            "npc_id INTEGER NOT NULL DEFAULT 0) WITHOUT ROWID")
        old.execute("INSERT INTO cast (id, city_id, cx, cy, home, name, sex, pronouns, age_band) "
                    "VALUES ('Pold', 'C1', 1, 1, 3, 'Agnes Fletcher', 'female', 'she', 'adult')")
        old.commit()
        old.close()
        saved = os.environ.get("AI_RPG_DB")
        os.environ["AI_RPG_DB"] = str(path)
        try:
            db.init_db()
            with db.connect().closing() as conn:
                cols = {r[1] for r in conn.execute("PRAGMA table_info(cast)").fetchall()}
                self.assertTrue({"family_key", "name_registry"} <= cols, cols)
                row = conn.execute("SELECT name, family_key, name_registry FROM cast WHERE id = 'Pold'").fetchone()
                self.assertEqual(tuple(row), ("Agnes Fletcher", "", ""))
        finally:
            if saved is None:
                os.environ.pop("AI_RPG_DB", None)
            else:
                os.environ["AI_RPG_DB"] = saved


class SwitchTests(unittest.TestCase):
    def test_the_shipped_default_is_off(self):
        from app import census

        self.assertEqual(census.DEFAULT_SWITCH, "off")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AI_RPG_CENSUS", None)
            self.assertFalse(census.enabled())
            self.assertIsNone(census.on_new_game())
        with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "on"}):
            self.assertTrue(census.enabled())
        with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "off"}):
            self.assertFalse(census.enabled())

    def test_a_new_game_with_the_switch_off_writes_no_census(self):
        from app import world
        from app.db import connect, init_db
        from app.tile_world import generate_scaled_world

        os.environ.pop("AI_RPG_CENSUS", None)
        init_db()
        generate_scaled_world(preset_id="ash_plain", seed=4, density_percent=20, notice_percent=0)
        world.start_playthrough({"player_name": "Isk", "start_location": "Saltmarrow", "special_ability_origin": "none"})
        with connect().closing() as conn:
            self.assertEqual(_count(conn, "SELECT COUNT(*) FROM cast"), 0)
            self.assertEqual(_count(conn, "SELECT COUNT(*) FROM cast_tiles"), 0)
            world.advance_world_time(conn, 3 * 24 * 60)
            conn.commit()
            self.assertEqual(_count(conn, "SELECT COUNT(*) FROM cast_history"), 0)

    def test_switch_on_new_game_writes_and_the_day_change_rolls(self):
        from app import census, world
        from app.db import connect, init_db

        small = _world()
        init_db()
        with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "on"}), \
                mock.patch("app.tile_world.get_map", return_value=small):
            result = census.on_new_game()
            self.assertIsNotNone(result)
            self.assertGreater(result["people"], 0)
            with connect().closing() as conn:
                self.assertEqual(_count(conn, "SELECT COUNT(*) FROM cast"), result["people"])
                before = world.get_world_time(conn)["day"]
                world.advance_world_time(conn, 90 * 24 * 60)
                conn.commit()
                days = {int(r[0]) for r in conn.execute("SELECT last_day FROM cast_tiles")}
                self.assertEqual(days, {before + 90})
                self.assertGreater(_count(conn, "SELECT COUNT(*) FROM cast_history"), 0)
            # A second new game starts a new history.
            census.on_new_game()
            with connect().closing() as conn:
                self.assertEqual(_count(conn, "SELECT COUNT(*) FROM cast_history"), 0)
                census.clear(conn)
                conn.commit()


def _census_state(conn) -> dict:
    """Every census row, for an exact before/after comparison."""
    return {
        "cast": [tuple(r) for r in conn.execute("SELECT * FROM cast ORDER BY id")],
        "tiles": [tuple(r) for r in conn.execute("SELECT * FROM cast_tiles ORDER BY city_id, cx, cy")],
        "history": [tuple(r) for r in conn.execute("SELECT * FROM cast_history ORDER BY id")],
        "meta": sorted(tuple(r) for r in conn.execute("SELECT key, value FROM cast_meta")),
    }


def _new_game() -> None:
    from app import world
    from app.db import init_db
    from app.tile_world import generate_scaled_world

    init_db()
    generate_scaled_world(preset_id="ash_plain", seed=4, density_percent=20, notice_percent=0)
    world.start_playthrough({"player_name": "Isk", "start_location": "Saltmarrow", "special_ability_origin": "none"})


class RewindToDayTests(unittest.TestCase):
    def test_days_rolled_after_a_day_are_taken_back_exactly(self):
        from app import census

        world = _world()
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", "common", "")
            census.roll_days(conn, world, 30)
            conn.commit()
            before = _census_state(conn)
            census.roll_days(conn, world, 75)
            conn.commit()
            self.assertNotEqual(_census_state(conn), before)
            result = census.rewind_to_day(conn, 30)
            conn.commit()
            self.assertGreater(result["undone"], 0)
            self.assertEqual(_census_state(conn), before)
            # Rolled forward again, the same days come out.
            census.roll_days(conn, world, 75)
            conn.commit()
            again = _census_state(conn)
            census.rewind_to_day(conn, 30)
            census.roll_days(conn, world, 75)
            conn.commit()
            self.assertEqual(_census_state(conn)["cast"], again["cast"])

    def test_an_aggregate_catch_up_is_taken_back_whole_and_rolled_again(self):
        from app import census

        world = _world(5, (1, 1), "town")
        strip = lambda s: {**s, "history": [h[1:] for h in s["history"]]}  # noqa: E731 (ids of re-rolled rows move on)
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", "common", "")
            census.roll_days(conn, world, 500)
            conn.commit()
            at_500 = _census_state(conn)
            census.roll_days(conn, world, 1200)  # 501..800 in one aggregate step, then day by day
            conn.commit()
            self.assertTrue(any(h["kind"] == "catchup" and h["day"] == 800 for h in census.history_since(conn, 501)))
            census.rewind_to_day(conn, 500)
            conn.commit()
            self.assertEqual(_census_state(conn), at_500)
            # A day inside the aggregate: back to before it, then day by day to the day asked.
            census.roll_days(conn, world, 1200)
            census.rewind_to_day(conn, 600)
            conn.commit()
            inside = strip(_census_state(conn))
        with _fresh_db() as conn:
            census.write_world(conn, world, "preindustrial", "common", "")
            census.roll_days(conn, world, 500)
            census.roll_days(conn, world, 600)
            conn.commit()
            self.assertEqual(strip(_census_state(conn)), inside)


class SlotTests(unittest.TestCase):
    def test_a_slot_carries_the_census_and_loading_puts_it_back_exactly(self):
        import json

        from app import census, world
        from app.db import connect

        small = _world()
        with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "on"}):
            _new_game()
            with connect().closing() as conn:
                day = world.get_world_time(conn)["day"]
                census.write_world(conn, small, "preindustrial", "common", "", start_day=day)
                first = conn.execute("SELECT id FROM cast ORDER BY id LIMIT 1").fetchone()[0]
                conn.execute("UPDATE cast SET npc_id = 5 WHERE id = ?", (first,))
                world.advance_world_time(conn, 60 * 24 * 60)
                conn.commit()
                self.assertGreater(_count(conn, "SELECT COUNT(*) FROM cast WHERE born_day != 0"), 0)
                self.assertGreater(_count(conn, "SELECT COUNT(*) FROM cast WHERE died_day != 0"), 0)
            payload = world.export_world()
            carried = payload["census"]
            self.assertEqual(carried["format"], census.SLOT_FORMAT)
            size = len(json.dumps(carried))
            with connect().closing() as conn:
                people = _count(conn, "SELECT COUNT(*) FROM cast")
            # Only the changes ride: far smaller than the people themselves.
            self.assertLess(size, people * 20, (size, people))
            world.save_campaign_slot("census-slot")
            with connect().closing() as conn:
                saved = _census_state(conn)
                world.advance_world_time(conn, 50 * 24 * 60)
                conn.execute("UPDATE cast SET npc_id = 9 WHERE id = (SELECT id FROM cast ORDER BY id DESC LIMIT 1)")
                conn.commit()
                self.assertNotEqual(_census_state(conn), saved)
            world.load_campaign_slot("census-slot")
            with connect().closing() as conn:
                self.assertEqual(_census_state(conn), saved)
                # The census gone (another world's census, a fresh data dir): made again from the world.
                census.clear(conn)
                conn.commit()
            with mock.patch.object(census, "_world_chart", return_value=small) as chart:
                world.load_campaign_slot("census-slot")
                self.assertTrue(chart.called)
            with connect().closing() as conn:
                self.assertEqual(_census_state(conn), saved)
                census.clear(conn)
                conn.commit()

    def test_a_census_made_again_from_a_slot_keeps_the_setting_its_names_came_from(self):
        from app import census, world
        from app.db import connect

        small = _world()
        with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "on"}):
            _new_game()
            with connect().closing() as conn:
                day = world.get_world_time(conn)["day"]
                census.write_world(conn, small, "modern", "common", "", start_day=day, setting="post_collapse")
                conn.commit()
                registries = {r[0] for r in conn.execute("SELECT DISTINCT name_registry FROM cast")}
            self.assertEqual(registries, {"post_collapse"})
            world.save_campaign_slot("census-setting-slot")
            with connect().closing() as conn:
                saved = _census_state(conn)
                census.clear(conn)
                conn.commit()
            with mock.patch.object(census, "_world_chart", return_value=small):
                world.load_campaign_slot("census-setting-slot")
            with connect().closing() as conn:
                self.assertEqual(_census_state(conn), saved)
                census.clear(conn)
                conn.commit()

    def test_with_the_switch_off_a_slot_has_no_census(self):
        from app import world

        os.environ.pop("AI_RPG_CENSUS", None)
        _new_game()
        self.assertNotIn("census", world.export_world())


class TurnTests(unittest.TestCase):
    @staticmethod
    def _turn(narration: str) -> dict:
        return {
            "scene_plan": {"goal": "talk", "focus_points": []},
            "narration_segments": [{"label": "scene", "text": narration}],
            "narration": narration,
            "player": {},
            "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
            "turn_summary": "a beat",
            "scene_focus": "dialogue",
        }

    def _play(self, line: str, during=None) -> None:
        from app import world

        scene = " ".join(["The square is quiet and the light lies low on the stones."] * 12)
        original = world._write_turn_summary

        def summary_then(conn, *args, **kwargs):
            if during:
                during(conn)
            return original(conn, *args, **kwargs)

        with mock.patch.object(world, "generate_turn", return_value=self._turn(scene)), \
                mock.patch.object(world, "_write_turn_summary", side_effect=summary_then):
            world.play_turn(line)

    def test_undoing_a_turn_that_crossed_days_undoes_their_rolls(self):
        from app import census, world
        from app.db import connect

        small = _world()
        with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "on"}):
            _new_game()
            with connect().closing() as conn:
                census.clear(conn)
                census.write_world(conn, small, "preindustrial", "common", "",
                                   start_day=world.get_world_time(conn)["day"])
                conn.commit()
            self._play("I look around.")
            with connect().closing() as conn:
                before = _census_state(conn)
                day_before = world.get_world_time(conn)["day"]
            self._play("I wait for the season to turn.",
                       during=lambda conn: world.advance_world_time(conn, 45 * 24 * 60))
            with connect().closing() as conn:
                self.assertGreaterEqual(world.get_world_time(conn)["day"], day_before + 45)
                self.assertNotEqual(_census_state(conn), before)
            world.rewind_last_turn()
            with connect().closing() as conn:
                self.assertEqual(world.get_world_time(conn)["day"], day_before)
                self.assertEqual(_census_state(conn), before)
                census.clear(conn)
                conn.commit()

    def test_writes_after_the_day_roll_are_still_in_the_turns_write_log(self):
        from app import census, turn_ledger, world
        from app.db import connect

        small = _world(3, (1, 1), "town")
        with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "on"}):
            _new_game()
            with connect().closing() as conn:
                census.clear(conn)
                census.write_world(conn, small, "preindustrial", "common", "",
                                   start_day=world.get_world_time(conn)["day"])
                conn.commit()
            ledger = turn_ledger.Ledger("census-test")
            token = turn_ledger._CURRENT.set(ledger)
            try:
                with connect().closing() as conn:
                    world.advance_world_time(conn, 30 * 24 * 60)
                    self.assertGreater(_count(conn, "SELECT COUNT(*) FROM cast_history"), 0)
                    conn.execute("INSERT INTO settings (key, value) VALUES ('census_ledger_probe', '1') "
                                  "ON CONFLICT(key) DO UPDATE SET value = excluded.value")
                    conn.commit()
            finally:
                turn_ledger._CURRENT.reset(token)
            tables = [w["table"] for w in ledger.writes]
            self.assertTrue(any(w["table"] == "settings" and "census_ledger_probe" in w["sql"] for w in ledger.writes),
                            tables)
            # The roll's own hundreds of rows stay out of the log; one note carries them.
            self.assertFalse({"cast", "cast_history", "cast_tiles"} & set(tables), tables)
            self.assertTrue(any(n["decision"] == "census_days_rolled" for n in ledger.notes), ledger.notes)
            with connect().closing() as conn:
                census.clear(conn)
                conn.commit()


if __name__ == "__main__":
    unittest.main()
