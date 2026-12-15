"""
The census in a real new game (docs/PremadePeople.md; app/census.py on_new_game, app/census_play.py).

The first live 8B run with AI_RPG_CENSUS=on never used the census: the harness
started from a setup JSON with no world map, so nobody was made and every
person was the model's. These tests start games the way the setup page does
(a rolled world map, world_map_id at Start) and with no map at all, and hold:
the census is written at Start and the player stands on a street of the
map's town with a spot from the opening on; the opening seats the people of
that street and the narrator reads them; walking into the inn lands in a
plotted venue whose keeper is the census keeper; a venue the narrator names
takes the nearest free plot of its kind (or is noted and kept as today); a
new game with no map rolls one; the harness flags roll a map; a death in play
reaches the census and a rewind takes it back; a rewind puts back people the
seating moved after a move and the seating state of a turn begun off any
tile. With the switch off nothing of this happens. No model runs: the turn's
draft is a fake, and the census is written for the start city only (the
whole world is the same code, 20-30 s).
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-census-start-"))
_ENV = isolated_data_env(str(_TMP))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    _ENV.setdefault(_key, str(_TMP / _name))
_ENV.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
WRITER_OFF = {
    "AI_RPG_NARRATION_PIPELINE": "0",
    "AI_RPG_NARRATION_PIPELINE_CONSOLIDATE": "1",
    "AI_RPG_FAST_VERIFICATION": "1",
    "AI_RPG_DSL_SKIP_VERIFY": "1",
    "AI_RPG_DRAFT_MODE": "dsl",
}
_SAVED: dict[str, str | None] = {}
MAP_PRESET, MAP_SEED = "forest_march", 4242


def setUpModule():
    _SAVED.update({k: os.environ.get(k) for k in list(_ENV) + ["AI_RPG_CENSUS", "AI_RPG_DB"]})
    os.environ.update(_ENV)
    os.environ.pop("AI_RPG_CENSUS", None)
    assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]


def tearDownModule():
    for key, value in _SAVED.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _setup() -> dict:
    return json.loads((ROOT / "docs" / "showcase" / "thornhallow-setup.json").read_text(encoding="utf-8"))


@contextlib.contextmanager
def _census_on():
    with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "on"}):
        yield


@contextlib.contextmanager
def _start_city_only():
    """write_world for the city the map starts the player in (the same code as the whole world, faster)."""
    from app import census
    from app import town_grid as tg
    from app import town_moves as tm

    real = census.write_world

    def one_city(conn, world, *args, **kwargs):
        located = tg._locate(world, *tm.player_cell(world))
        return real(conn, {**world, "cities": [located[0]] if located else []}, *args, **kwargs)

    with mock.patch.object(census, "write_world", side_effect=one_city):
        yield


@contextlib.contextmanager
def _notes():
    from app import turn_ledger

    got: list[tuple[str, str, dict]] = []
    real = turn_ledger.note

    def record(area, decision, **detail):
        got.append((area, decision, detail))
        return real(area, decision, **detail)

    with mock.patch.object(turn_ledger, "note", side_effect=record):
        yield got


def _fake(narration: str, seen: dict | None = None, before=None, **extra):
    def generate(context, model_input):
        if seen is not None:
            seen["context"] = context
        if before is not None:
            before()
        return {
            "scene_plan": {"goal": "go on", "focus_points": []},
            "narration_segments": [{"label": "scene", "text": narration}],
            "narration": narration,
            "player": {},
            "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
            "turn_summary": "the player looks around",
            "scene_focus": "talk",
            **extra,
        }

    return generate


_STREET = "You stand in the street. Carts pass and a bell rings somewhere."


def _play(text: str, narration: str = _STREET, seen: dict | None = None, **extra) -> dict:
    from app import world

    with mock.patch.dict(os.environ, WRITER_OFF), \
            mock.patch.object(world, "generate_turn", side_effect=_fake(narration, seen, **extra)):
        return world.play_turn(text)


def _opening(seen: dict | None = None) -> dict:
    from app import world

    with mock.patch.dict(os.environ, WRITER_OFF), \
            mock.patch.object(world, "generate_turn", side_effect=_fake(_STREET, seen)):
        return world.play_opening_turn()


def _rows(sql: str, *args) -> list[dict]:
    from app.db import connect

    with connect().closing() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _scalar(sql: str, *args):
    from app.db import connect

    with connect().closing() as conn:
        row = conn.execute(sql, args).fetchone()
    return row[0] if row else None


def _new_db(name: str) -> None:
    from app import day_plan, town_grid as tg
    from app.db import init_db

    os.environ["AI_RPG_DB"] = str(_TMP / name)
    tg.clear_caches()
    day_plan.clear_caches()
    init_db()


def _start(name: str, *, with_map: bool, census: bool) -> dict:
    """A new game as the setup page starts one (a rolled map) or as the old harness did (none)."""
    from app import world

    _new_db(name)
    setup = _setup()
    if with_map:
        from api_bridge_playtest import roll_world_map

        setup = roll_world_map(setup, MAP_PRESET, MAP_SEED)
    with contextlib.ExitStack() as stack:
        if census:
            stack.enter_context(_census_on())
            stack.enter_context(_start_city_only())
        notes = stack.enter_context(_notes())
        world.start_playthrough(setup)
    return {"setup": setup, "notes": notes}


_BASE: dict[str, Path] = {}
_COPIES = [0]


def _base_game() -> None:
    """A copy of one game started with the switch on and a rolled map, before the opening."""
    from app import day_plan, town_grid as tg

    if "on" not in _BASE:
        _start("base-on.db", with_map=True, census=True)
        _BASE["on"] = Path(os.environ["AI_RPG_DB"])
    _COPIES[0] += 1
    target = _TMP / f"copy-{_COPIES[0]}.db"
    shutil.copy(_BASE["on"], target)
    os.environ["AI_RPG_DB"] = str(target)
    tg.clear_caches()
    day_plan.clear_caches()


def _position() -> dict | None:
    from app import town_moves as tm
    from app.db import connect

    with connect().closing() as conn:
        return tm.get_position(conn)


def _spot() -> dict | None:
    from app import census_play
    from app.db import connect

    with connect().closing() as conn:
        return census_play.spot_of(conn)


def _set_clock(minute: int, day: int = 1) -> None:
    from app import world
    from app.db import connect

    with connect().closing() as conn:
        world.init_world_clock(conn, day=day, minute=minute)


def _here() -> dict:
    return _rows("SELECT l.* FROM player p JOIN locations l ON l.id = p.current_location_id WHERE p.id = 1")[0]


def _settlement_id() -> int:
    return int(_scalar("SELECT id FROM locations WHERE COALESCE(city_id, '') != '' AND COALESCE(kind, '') = '' "
                       "AND COALESCE(parent_id, 0) = 0 ORDER BY id LIMIT 1") or 0)


def _learn(*names: str) -> None:
    """The player has learned these census people's names (in the recorded run, from prose before the line).

    Since Stell's answer of 2026-12-15 a name the player writes is not learned by being written, and a line naming
    someone not yet met plays no turn (app/unmet_names.py); the run lines that name people say so here."""
    from app import census_play
    from app.db import connect

    with connect().closing() as conn:
        state = census_play.load_state(conn)
        ids = {str(r[0]) for name in names for r in conn.execute("SELECT id FROM cast WHERE name = ?", (name,))}
        assert ids, names
        state["known"] = sorted(set(str(c) for c in state.get("known") or []) | ids)
        census_play.save_state(conn, state)
        conn.commit()


class StartWithAMap(unittest.TestCase):
    def setUp(self):
        _base_game()

    def test_the_census_is_written_and_the_player_stands_on_a_street_of_the_maps_town(self):
        self.assertGreater(_scalar("SELECT COUNT(*) FROM cast"), 0)
        pos = _position()
        self.assertTrue(pos, "town_position is set at Start")
        here = _here()
        # The setup's start place is the map's town, under the setup's name (census run 3: "Thornhallow"
        # and "Larkby" both reached the narrator; census_play._name_start_town).
        self.assertEqual(here["name"], "Thornhallow")
        self.assertEqual(int(here["id"]), _settlement_id())
        town = _rows("SELECT name, city_id FROM locations WHERE id = ?", _settlement_id())[0]
        self.assertEqual(town["city_id"], pos["city_id"])
        spot = _spot()
        self.assertIsNotNone(spot)
        self.assertEqual(spot["kind"], "street")
        self.assertEqual(tuple(spot["point"]), (int(pos["fx"]), int(pos["fy"])))

    def test_the_opening_seats_the_people_of_the_start_street_and_the_narrator_reads_them(self):
        from app import prompts

        # The default start hour: the shops are open and the street is not empty (street_view).
        _set_clock(8 * 60)
        seen: dict = {}
        with _census_on(), _notes() as notes:
            _opening(seen)
        here = _here()
        seated = _rows("SELECT name FROM npcs WHERE COALESCE(cast_id, '') != '' AND location_id = ? ORDER BY id",
                       here["id"])
        self.assertTrue(seated, "the people of the start street are seated for the opening")
        self.assertLessEqual(len(seated), 8)
        view = prompts._place_view(seen["context"]) or {}
        names = [p.get("name") for p in view.get("people") or []]
        # Outdoors the narrator reads the first STREET_HANDED_MAX of them; the rest are the counted line (row 182).
        from app import census_play

        seated = seated[:census_play.STREET_HANDED_MAX]
        self.assertEqual(sorted(names), sorted(row["name"] for row in seated))
        people = {p["name"]: p for p in view.get("people") or []}
        first = people[seated[0]["name"]]
        # An open shop's keeper or staff first, then people in the street, then people passing. A keeper seen
        # from the street is told at their shop's door, with how far and which way (census run 7, P2).
        self.assertTrue(str(first.get("doing") or "").startswith("at the door of "), first)
        self.assertIs(first.get("name_known"), False)
        for row in seated:
            p = people[row["name"]]
            self.assertTrue(p.get("doing"), p)
            if p.get("doing") == "walking":
                self.assertTrue(p.get("passing"), p)
        start = [n for n in notes if n[:2] == ("census", "census_start")]
        self.assertEqual(len(start), 1, notes)
        detail = start[0][2]
        self.assertEqual(detail["seated"], len(seated))
        self.assertEqual(detail["start"]["kind"], "street")
        self.assertEqual(detail["start"]["place"], "Thornhallow")
        self.assertGreater(detail["people"], 0)
        self.assertTrue(detail["map"])

    def test_the_street_list_is_in_order_and_capped_and_the_met_come_first(self):
        from app import census_play, day_plan
        from app.db import connect

        _set_clock(12 * 60)
        with _census_on(), connect().closing() as conn:
            spot = census_play.spot_of(conn)
            minute = census_play._minute(conn)
            ordered = census_play._order(conn, census_play.people_at(conn, spot, minute), spot)
            self.assertGreater(len(ordered), census_play.SEAT_MAX, "a town street at noon has more than the cap in view")
            ranks = [day_plan.VIEW_RANK[p["view"]] for p in ordered]
            self.assertEqual(ranks, sorted(ranks))
            self.assertEqual(ordered[0]["view"], "venue")
            self.assertTrue(any(p["view"] == "standing" for p in ordered), ordered)
            census_play.seat_turn(conn)
            conn.commit()
            state = census_play.load_state(conn)
            seated = [r["cast_id"] for r in conn.execute(
                "SELECT cast_id FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id").fetchall()]
            self.assertEqual(seated, [p["id"] for p in ordered[:census_play.SEAT_MAX]])
            # Outdoors, with nobody dealt with yet, only STREET_HANDED_MAX are handed in detail (row 182).
            cap = census_play.STREET_HANDED_MAX
            self.assertEqual(len(state["doing"]), cap)
            self.assertEqual(state["others"], census_play.others_line(ordered[cap:]))
            # Twenty minutes on: whoever of them is still in view comes before anyone not yet met.
            later = census_play._order(conn, census_play.people_at(conn, spot, minute + 20), spot)
            met = [i for i, p in enumerate(later) if int(p.get("npc_id") or 0)]
            self.assertTrue(met, later[:10])
            self.assertEqual(met, list(range(len(met))))
            # Heavy rain keeps the idle householders in; the street trades still work.
            conn.execute("INSERT INTO settings (key, value) VALUES ('world_weather', ?) ON CONFLICT(key) "
                         "DO UPDATE SET value = excluded.value", (json.dumps({"kind": "rain", "strength": 0.8}),))
            wet = census_play.people_at(conn, spot, minute)
            self.assertFalse([p for p in wet if p.get("at") == "out" and p.get("role") == "household"
                              and p["doing"] not in census_play.STREET_WORK_DOINGS])
            dry_trades = {p["id"] for p in ordered if p["doing"] in census_play.STREET_WORK_DOINGS}
            self.assertTrue(dry_trades)
            self.assertEqual({p["id"] for p in wet if p["doing"] in census_play.STREET_WORK_DOINGS}, dry_trades)

    def test_walking_into_the_inn_lands_in_a_plotted_venue_kept_by_the_census_keeper(self):
        from app import census

        with _census_on():
            _opening()
            _play("I walk into the inn.", "You push open the door of the inn. Warm air and the smell of ale.")
        here = _here()
        self.assertEqual(here["kind"], "inn")
        self.assertTrue(here["plot_id"])
        keeper = _rows("SELECT * FROM npcs WHERE id = ?", int(here["keeper_npc_id"]))[0]
        self.assertTrue(keeper["cast_id"])
        person = _rows("SELECT * FROM cast WHERE id = ?", keeper["cast_id"])[0]
        self.assertEqual(person["role"], "keeper")
        spot = _spot()
        self.assertEqual(int(person["workplace"]), int(spot["plot"]))
        from app.db import connect

        with connect().closing() as conn:
            self.assertIsNotNone(census.tile_numbers(conn, spot["city_id"], spot["cx"], spot["cy"]))

    def test_a_venue_the_narrator_names_takes_the_nearest_plot_of_its_kind_and_its_census_keeper(self):
        from app import world
        from app.db import connect

        with _census_on(), _notes() as notes:
            _opening()
            _play("I look around.", "To your left is The Red Hart, a busy inn with its door open. Carts pass.",
                  locations=[{"name": "The Red Hart", "summary": "A busy inn on the square."}])
            row = _rows("SELECT * FROM locations WHERE name = 'The Red Hart'")[0]
            self.assertEqual(row["kind"], "inn")
            self.assertTrue(row["plot_id"], "the story's inn is a plot of the grid")
            self.assertEqual(row["city_id"], _position()["city_id"])
            plotted = [n for n in notes if n[:2] == ("census", "venue_plotted")]
            self.assertTrue(plotted, notes)
            with connect().closing() as conn:
                keeper_id = world.bind_venue_keeper(conn, int(row["id"]))
            keeper = _rows("SELECT * FROM npcs WHERE id = ?", keeper_id)[0]
            person = _rows("SELECT * FROM cast WHERE id = ?", keeper["cast_id"])[0]
            self.assertEqual(person["role"], "keeper")
            n = int(row["plot_id"].rsplit(".", 1)[1])
            self.assertEqual(int(person["workplace"]), n)
            # The player goes in by the story's name and is in that plot.
            _play("I go into The Red Hart.", "You push open the door of The Red Hart and step inside.",
                  player={"move_to_location": "The Red Hart"})
        here = _here()
        self.assertEqual(int(here["id"]), int(row["id"]))
        self.assertEqual(_position()["inside"], row["plot_id"])

    def test_a_venue_named_again_in_other_words_is_the_same_venue_on_its_grid_plot(self):
        """Census run 5 (same map): T12 filed "Twice-Blessed Spindle Ironworks" (its grid plot) and T16 "Twice-Blessed
        Spindle Smithy" made a second smithy on the plot "Thornhallow Ironworks"; T22 filed "Red Thimble Inn" on "The
        Copper Ladle" and T24 "The Red Thimble" on "The Ox and Mermaid", while the grid's own "Red Thimble Tavern"
        (where the player was walked, held at its closed door before eleven) had no row. A new name whose words,
        less articles, the town's name and kind words, are a venue's of the same kind family is that venue."""
        from app import town_grid as tg
        from app import world
        from app.db import connect
        from app.tile_world import get_map

        pos = _position()
        with connect().closing() as conn:
            town = tg.stored_cell(conn, get_map(None, conn=conn), int(pos["cx"]), int(pos["cy"]))
        by_name = {str(p.get("name") or ""): p for p in town["plots"]}
        self.assertIn("Red Thimble Tavern", by_name, "the run's tavern stands in this cell")
        self.assertIn("Twice-Blessed Spindle Ironworks", by_name)
        tavern = by_name["Red Thimble Tavern"]
        settle = _settlement_id()
        with _census_on(), _notes() as notes:
            with connect().closing() as conn:
                inn = world._upsert_location(conn, "Red Thimble Inn", "", parent_id=settle, kind="inn")
                again = world._upsert_location(conn, "The Red Thimble", "", parent_id=settle, kind="inn")
                smithy = world._upsert_location(conn, "Twice-Blessed Spindle Ironworks", "", parent_id=settle,
                                                kind="smithy")
                smithy_again = world._upsert_location(conn, "Twice-Blessed Spindle Smithy", "", parent_id=settle,
                                                      kind="smithy")
                by_grid = world._find_location_id(conn, "Red Thimble Tavern")
                by_alias = world._find_location_id(conn, "The Red Thimble")
                other = world._upsert_location(conn, "The Gilded Goose", "", parent_id=settle, kind="inn")
                conn.commit()
        self.assertEqual(again, inn)
        self.assertEqual(smithy_again, smithy)
        self.assertEqual((by_grid, by_alias), (inn, inn), "the grid's name and the second wording both find it")
        row = _rows("SELECT * FROM locations WHERE id = ?", inn)[0]
        self.assertEqual(row["name"], "Red Thimble Inn", "the story's name is the display name")
        self.assertEqual(row["plot_id"], str(tavern["id"]), "the invented name took the grid plot of the same words")
        self.assertEqual(row["kind"], "tavern", "the grid's tavern keeps a tavern's kind")
        self.assertEqual(int(row["open_minute"]), 11 * 60, "and a tavern's hours: closed on the morning of day one")
        self.assertEqual(_rows("SELECT plot_id FROM locations WHERE id = ?", smithy)[0]["plot_id"],
                         str(by_name["Twice-Blessed Spindle Ironworks"]["id"]))
        self.assertEqual(_scalar("SELECT COUNT(*) FROM locations WHERE name LIKE '%Thimble%' OR name LIKE '%Spindle%'"),
                         2)
        self.assertNotEqual(other, inn, "a venue with other words is another venue")
        self.assertNotEqual(_rows("SELECT plot_id FROM locations WHERE id = ?", other)[0]["plot_id"], row["plot_id"])
        same = [n[2] for n in notes if n[:2] == ("place", "venue_same_words")]
        self.assertEqual([s["known"] for s in same], ["Red Thimble Inn", "Twice-Blessed Spindle Ironworks"], notes)
        rules = [n[2].get("rule") for n in notes if n[:2] == ("census", "venue_plotted")]
        self.assertEqual(rules[:2], ["grid_name", "grid_name"], notes)

    def test_a_venue_with_no_plot_of_its_kind_here_is_noted_and_kept_as_today(self):
        from app import town_grid as tg
        from app import world
        from app.db import connect
        from app.tile_world import get_map

        pos = _position()
        with connect().closing() as conn:
            town = tg.stored_cell(conn, get_map(None, conn=conn), int(pos["cx"]), int(pos["cy"]))
        present = {str(p.get("vk") or "") for p in town["plots"]}
        kind = next(k for k in ("temple", "library", "bathhouse", "clinic", "guild_hall", "stable", "scribe")
                    if k not in present)
        with _census_on(), _notes() as notes:
            with connect().closing() as conn:
                venue = world._upsert_location(conn, "Hall of Echoes", "", parent_id=_settlement_id(), kind=kind)
        row = _rows("SELECT * FROM locations WHERE id = ?", venue)[0]
        self.assertEqual(row["plot_id"] or "", "")
        self.assertEqual(row["kind"], kind)
        self.assertTrue(any(n[:2] == ("census", "venue_unplotted") for n in notes), notes)


class StartWithoutAMap(unittest.TestCase):
    def test_a_new_game_with_no_map_rolls_one_that_fits_the_setup(self):
        from app import census
        from app.tile_world import get_map

        got = _start("nomap-on.db", with_map=False, census=True)
        made = [n for n in got["notes"] if n[:2] == ("census", "census_map_made")]
        self.assertEqual(len(made), 1, got["notes"])
        self.assertEqual(made[0][2]["preset"], census.preset_for_options(got["setup"]))
        chart = get_map(None)
        self.assertEqual(chart["scale"], "world")
        self.assertEqual(str(chart["id"]), made[0][2]["map"])
        self.assertEqual(_scalar("SELECT value FROM settings WHERE key = 'campaign_world_map_id'"), chart["id"])
        self.assertGreater(_scalar("SELECT COUNT(*) FROM cast"), 0)
        self.assertTrue(_position())
        self.assertIsNotNone(_spot())
        written = [n for n in got["notes"] if n[:2] == ("census", "census_written")]
        self.assertIn("map_seconds", written[0][2])

    def test_the_preset_follows_the_setups_world(self):
        from app import census

        self.assertEqual(census.preset_for_options(_setup()), "forest_march")
        self.assertEqual(census.preset_for_options({"world_style": "post-apocalyptic wasteland"}), "ash_plain")
        self.assertEqual(census.preset_for_options({"world_style": "space opera", "tech_level": "interstellar"}),
                         "star_lane")


class HarnessFlags(unittest.TestCase):
    def test_roll_world_map_rolls_the_map_and_names_it_in_the_setup(self):
        from api_bridge_playtest import roll_world_map
        from app.tile_world import get_map

        _new_db("harness.db")
        out = roll_world_map({"player_name": "Wren"}, "mountain_pass", 77)
        chart = get_map(out["world_map_id"])
        self.assertEqual(chart["preset_id"], "mountain_pass")
        self.assertEqual(int(chart["seed"]), 77)
        self.assertEqual(get_map(None)["id"], out["world_map_id"], "the roll is the active map, as on the setup page")
        fitting = roll_world_map({"world_style": "post-apocalyptic wasteland"}, "", 78)
        self.assertEqual(get_map(fitting["world_map_id"])["preset_id"], "ash_plain")

    def test_the_flags_reach_the_roll(self):
        import api_bridge_playtest as bridge

        src = Path(bridge.__file__).read_text(encoding="utf-8")
        self.assertIn('"--world-preset"', src)
        self.assertIn('"--map-seed"', src)
        self.assertIn("roll_world_map(setup, args.world_preset, args.map_seed)", src)


class DeathAndRewind(unittest.TestCase):
    def setUp(self):
        _base_game()

    def _into_the_inn(self) -> dict:
        _play("I walk into the inn.", "You push open the door of the inn. Warm air and the smell of ale.")
        here = _here()
        return _rows("SELECT * FROM npcs WHERE id = ?", int(here["keeper_npc_id"]))[0]

    def test_a_seated_person_who_dies_in_play_is_dead_in_the_census_and_a_rewind_takes_it_back(self):
        from app import world
        from app.db import connect

        with _census_on():
            _opening()
            keeper = self._into_the_inn()
            person = _rows("SELECT * FROM cast WHERE id = ?", keeper["cast_id"])[0]
            tile = _rows("SELECT * FROM cast_tiles WHERE city_id = ? AND cx = ? AND cy = ?",
                         person["city_id"], person["cx"], person["cy"])[0]

            def kill():
                with connect().closing() as conn:
                    conn.execute("UPDATE npcs SET dead = 1, died_turn = 99 WHERE id = ?", (int(keeper["id"]),))

            from app import census_play

            real_after = census_play.after_turn

            def after(conn, **kwargs):
                kill()
                return real_after(conn, **kwargs)

            with mock.patch.object(census_play, "after_turn", side_effect=after):
                _play("I watch the room.", "The room goes quiet.",
                      npcs=[{"code": keeper["code"], "name": keeper["name"]}])
            dead = _rows("SELECT * FROM cast WHERE id = ?", person["id"])[0]
            self.assertGreater(int(dead["died_day"]), 0)
            after_tile = _rows("SELECT * FROM cast_tiles WHERE city_id = ? AND cx = ? AND cy = ?",
                               person["city_id"], person["cx"], person["cy"])[0]
            self.assertEqual(after_tile["population"], tile["population"] - 1)
            self.assertEqual(after_tile["died"], tile["died"] + 1)
            self.assertEqual(_scalar("SELECT COUNT(*) FROM cast_history WHERE person_id = ? AND kind = 'death'",
                                     person["id"]), 1)
            world.rewind_last_turn()
            back = _rows("SELECT * FROM cast WHERE id = ?", person["id"])[0]
            self.assertEqual(int(back["died_day"]), 0)
            self.assertEqual(int(_scalar("SELECT died_turn FROM npcs WHERE id = ?", keeper["id"]) or 0), 0)
            back_tile = _rows("SELECT * FROM cast_tiles WHERE city_id = ? AND cx = ? AND cy = ?",
                              person["city_id"], person["cx"], person["cy"])[0]
            self.assertEqual((back_tile["population"], back_tile["died"]), (tile["population"], tile["died"]))
            self.assertEqual(_scalar("SELECT COUNT(*) FROM cast_history WHERE person_id = ?", person["id"]), 0)

    def test_a_rewind_puts_back_a_person_the_seating_moved_after_a_move(self):
        from app import census, census_play, day_plan, world
        from app import town_moves as tm
        from app.db import connect
        from app.tile_world import get_map

        with _census_on():
            _opening()
            with connect().closing() as conn:
                chart = get_map(None, conn=conn)
                pos = tm.get_position(conn)
                view = tm._CityView(conn, chart, tm.city_by_id(chart, pos["city_id"]), pos,
                                    tm._CellSource(conn, chart, generate=False))
                _status, found = tm.find_kind(view, "inn", lookup=False)
                cx, cy, plot = found
                # A drinker, not one of the inn's own people (theirs ride the town walk's record already).
                guest, minute = None, 0
                for m in range(10 * 60, 22 * 60, 10):
                    here_now = day_plan.who_is_at(conn, pos["city_id"], cx, cy, int(plot["n"]), m)
                    guest = next((p for p in here_now if int(p.get("workplace") if p.get("workplace") is not None else -1)
                                  != int(plot["n"]) and int(p.get("until") or 0) >= m % 1440 + 60), None)
                    if guest is not None:
                        minute = m
                        break
                self.assertIsNotNone(guest, "someone drinks at the inn on day 1")
                world.init_world_clock(conn, day=1, minute=minute)
                person = census.person(conn, guest["id"])
                elsewhere = _settlement_id()
                npc_id = census_play.seat(conn, person, elsewhere)
            self.assertTrue(npc_id)
            _play("I walk into the inn.", "You push open the door of the inn. Warm air and the smell of ale.")
            self.assertEqual(int(_scalar("SELECT location_id FROM npcs WHERE id = ?", npc_id)), int(_here()["id"]),
                             "the seating after the move put the drinker in the inn")
            world.rewind_last_turn()
        self.assertEqual(int(_scalar("SELECT location_id FROM npcs WHERE id = ?", npc_id)), elsewhere)

    def test_the_seating_state_of_a_turn_begun_off_any_tile_is_rewound(self):
        from app import world
        from app.db import connect

        with _census_on():
            _opening()
            with connect().closing() as conn:
                conn.execute("DELETE FROM settings WHERE key = 'census_seating'")
                cur = conn.execute("INSERT INTO locations (code, name, summary) VALUES ('L90', 'Lonely Moor', '')")
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (int(cur.lastrowid),))
            _play("I look at the moor.", "Wind moves over the heather.")
            self.assertIsNotNone(_scalar("SELECT value FROM settings WHERE key = 'census_seating'"))
            world.rewind_last_turn()
        self.assertIsNone(_scalar("SELECT value FROM settings WHERE key = 'census_seating'"))


FORGE, RED_THIMBLE, BAKERY, JEWELLER = "C45.1.1.1270", "C45.1.1.1274", "C45.1.1.1265", "C45.1.1.1262"


def _seated_staff(plot_ref: str) -> list[dict]:
    """The census people seated at the player's place who work the plot ``plot_ref``."""
    n = int(plot_ref.rsplit(".", 1)[1])
    return [p for p in _rows("SELECT c.* FROM npcs n JOIN player pl ON pl.id = 1 JOIN cast c ON c.id = n.cast_id "
                             "WHERE n.location_id = pl.current_location_id") if p["workplace"] is not None
            and int(p["workplace"]) == n]


class CensusRun6Walks(unittest.TestCase):
    """Census run 6 (2026-12-05, Hermes 8B, this map): every walk ended at a door or not at all, so the save stood
    the player on the street for 20 turns while the prose went to counters and doors (M1 of the run's faults)."""

    def setUp(self):
        _base_game()

    def _walk(self, line: str, narration: str, minute: int) -> None:
        _set_clock(minute)
        _play(line, narration)

    def test_a_walk_then_talk_goes_in_and_the_keeper_is_there(self):
        """T1 "I walk to Hazelrigg's Forge and greet the smith.", T7 "I walk to Cropper's Bakery and ask the person
        at the counter their name.", T10 "I walk back to Hazelrigg's Forge and see who is with me there." and T14
        "I walk to the jeweller's, or another shop I have not visited, and ask the keeper's name.": each walked to
        the door only (town_contract "at the door"), the prose went to the counter, and the save kept the player on
        the street. The walk is made first and the talk is had inside, with the place's own people seated."""
        with _census_on():
            _set_clock(9 * 60 + 30)
            _opening()
            for line, plot in (
                ("I walk to Hazelrigg's Forge and greet the smith.", FORGE),
                ("I walk to Cropper's Bakery and ask the person at the counter their name.", BAKERY),
                ("I walk back to Hazelrigg's Forge and see who is with me there.", FORGE),
                ("I walk to the jeweller's, or another shop I have not visited, and ask the keeper's name.", JEWELLER),
            ):
                self._walk(line, "You step inside. Someone looks up from the counter.", 10 * 60)
                here = _here()
                self.assertEqual(here["plot_id"], plot, line)
                self.assertEqual(_position()["inside"], plot, line)
                self.assertTrue(_seated_staff(plot), f"{line}: the place's own keeper or staff are seated")

    def test_a_short_name_walks_to_the_grid_venue(self):
        """T4 "Thank you, Efa. I walk to the Red Thimble." (the grid's "Red Thimble Tavern", named in the narrator's
        places_here) planned nothing (travel_unresolved); the knock of T5 was then told at the tavern's door while
        the save stood the player at the forge. A walk alone goes to the door; the tavern opens at eleven."""
        with _census_on():
            _set_clock(8 * 60)
            _opening()
            self._walk("I walk to Hazelrigg's Forge.", "You walk to the forge.", 8 * 60 + 2)
            self.assertEqual(_position()["plot"], FORGE)
            _learn("Efa Knight")
            self._walk("Thank you, Efa. I walk to the Red Thimble.", "You walk down to the tavern's door.", 8 * 60 + 10)
            self.assertEqual(_position()["plot"], RED_THIMBLE)
            self.assertFalse(_position()["inside"], "a walk alone stops at the door")
            # "Cropper's" alone is Cropper's Bakery; a kind word reaches the nearest of its kind family.
            self._walk("I walk over to Cropper's.", "You cross to the bakery.", 9 * 60)
            self.assertEqual(_position()["plot"], BAKERY)

    def test_a_closed_place_stops_the_walk_at_its_door(self):
        """T17 "I go back into the jeweller's shop and ask for the keeper, Marjorie Stafford, by name." at dusk: the
        jeweller (09:00-17:00) is closed, so the walk ends at its door, as the run's save had it."""
        with _census_on(), _notes() as notes:
            _set_clock(9 * 60 + 30)
            _opening()
            self._walk("I walk to the jeweller's and ask the keeper's name.", "You step inside.", 10 * 60)
            self.assertEqual(_here()["plot_id"], JEWELLER)
            self._walk("I leave and wait on the street until evening.", "You step out and wait.", 10 * 60 + 5)
            _learn("Marjorie Stafford")
            self._walk("I go back into the jeweller's shop and ask for the keeper, Marjorie Stafford, by name.",
                       "The shop is dark.", 18 * 60 + 30)
        self.assertNotEqual(_here()["plot_id"], JEWELLER)
        self.assertEqual(_position()["plot"], JEWELLER)
        self.assertFalse(_position()["inside"])

    def test_off_the_walk_then_talk_goes_in_too(self):
        """The walk-then-talk rule is the town grid's, not the census's: with the switch off the same line goes in.
        The short name ("the Red Thimble") is read with the census on only. (Off, the opening's fake street reads
        no shop's name, so the line names the bakery by its kind.)"""
        _start("off-walk.db", with_map=True, census=False)
        _set_clock(9 * 60 + 30)
        _opening()
        self._walk("I walk to the bakery and ask the person at the counter their name.", "You step inside.",
                   10 * 60)
        self.assertEqual(_here()["plot_id"], BAKERY)
        self.assertEqual(_position()["inside"], BAKERY)


def _handed(seen: dict) -> list[dict]:
    """The people rows the narrator was handed (the place view of the context the draft read)."""
    from app import prompts

    return list((prompts._place_view(seen["context"]) or {}).get("people") or [])


def _npc(name: str) -> dict:
    return _rows("SELECT * FROM npcs WHERE name = ?", name)[0]


class CensusRun7Hands(unittest.TestCase):
    """Census run 7 (2026-12-05, Hermes 8B, this map): the save was right and the story put people where they
    were not, because the narrator was handed the people of the place a walk left (P1, P2), the engine minted a
    name for the smith (P3), the clerk sold bread from the smith (P4), a wait did not move the clock (P5) and a
    knock from inside the forge stayed inside (P6)."""

    FORGE_T1 = ('You walk to Hazelrigg\'s Forge. Efa Knight [[{c}]] looks up from the anvil. "Good morrow," she says.')
    FORGE_T2 = ('Efa Knight [[{c}]] wipes her brow. "The Red Thimble, just south down Stag Way," she says. '
                '"Closed this hour, mind."')

    def setUp(self):
        _base_game()

    def _to_the_forge(self) -> str:
        """T1 and T2 of the run: into the forge, talking with the smith. Returns her code."""
        _set_clock(8 * 60 + 5)
        _opening()
        _set_clock(8 * 60 + 5)
        _play("I walk to the forge and greet the smith, asking her name.", "You walk to the forge. The smith looks up.")
        self.assertEqual(_here()["plot_id"], FORGE)
        code = _npc("Efa Knight")["code"]
        _set_clock(8 * 60 + 11)
        _play("I ask the smith what the nearest tavern is called.", self.FORGE_T2.format(c=code))
        return code

    def test_p1_the_walk_into_the_bakery_hands_the_bakerys_people_not_the_smith(self):
        """T3 "I go to the bakery and ask the person at the counter their name." was handed the forge's people with
        Efa Knight as the one the player was talking to; the prose put her at the bakery's counter, the arrival
        rule filed her there, the hold kept her "with you" and T4 "I buy a bread roll for 2 copper." bought from
        her. The people handed are the bakery's (its keeper first); the smith is in no list, nobody answers for
        her, and the story showing her at the counter does not carry her."""
        with _census_on(), _notes() as notes:
            code = self._to_the_forge()
            seen: dict = {}
            _set_clock(8 * 60 + 16)
            _play("I go to the bakery and ask the person at the counter their name.",
                  f"You walk to Cropper's Bakery. Efa Knight [[{code}]] stands behind the counter and smiles.", seen)
            handed = _handed(seen)
            names = [p["name"] for p in handed]
            self.assertNotIn("Efa Knight", names, handed)
            self.assertIn("Amabilia Draper", names, handed)
            baker = next(p for p in handed if p["name"] == "Amabilia Draper")
            self.assertEqual(baker.get("works_at"), "Cropper's Bakery", baker)
            talk = seen["context"]["conversation_turn"]
            self.assertNotIn(code, talk.get("addressed") or [], talk)
            self.assertNotIn(code, talk.get("present") or [], talk)
            self.assertEqual(_here()["plot_id"], BAKERY)
            self.assertNotEqual(int(_npc("Efa Knight")["location_id"]), int(_here()["id"]),
                                "the story showing the smith at the counter does not carry her")
            self.assertTrue([n for n in notes if n[:2] == ("census", "walk_end_handed")], notes)
            seen4: dict = {}
            _set_clock(8 * 60 + 24)
            _play("I buy a bread roll for 2 copper.", "Amabilia Draper hands you a warm roll.", seen4)
            self.assertNotIn("Efa Knight", [p["name"] for p in _handed(seen4)])
        efa = int(_npc("Efa Knight")["id"])
        assumed = [n for n in notes if n[:2] == ("clerk", "clerk_stock_assumed")]
        self.assertFalse([n for n in assumed if int(n[2].get("seller") or 0) == efa], assumed)

    def test_p2_out_of_the_shop_the_baker_is_inside_behind_you_and_keepers_are_at_their_doors(self):
        """T6 "I step out onto the street and ask the first person I see their name and trade.": the baker the
        player had just left was told as the street's first person; T9 outside the jeweller's she "approaches from
        Cropper's Bakery" and T10 "calls out from across the forge". Out of the shop she is inside it, behind the
        player; seen from a street point a keeper is at their shop's door, with how far and which way, and is
        nobody the line falls to by memory; inside the forge the street's people are not handed."""
        with _census_on():
            _set_clock(8 * 60 + 16)
            _opening()
            _set_clock(8 * 60 + 16)
            _play("I go to the bakery and ask the person at the counter their name.",
                  'You step into Cropper\'s Bakery. Amabilia Draper looks up. "Amabilia," she says.')
            self.assertEqual(_here()["plot_id"], BAKERY)
            seen: dict = {}
            _set_clock(8 * 60 + 34)
            _play("I step out onto the street and ask the first person I see their name and trade.",
                  "You step out onto the street.", seen)
            handed = _handed(seen)
            baker = [p for p in handed if p["name"] == "Amabilia Draper"]
            if baker:
                self.assertTrue(str(baker[0].get("doing") or "").startswith("inside "), baker)
                self.assertNotEqual(handed[0]["name"], "Amabilia Draper", "she is not the first person on the street")
            self.assertFalse(_position()["inside"])
            # From the jeweller's door every open shop's keeper in view is at their own door, metres away.
            seen9: dict = {}
            _set_clock(9 * 60 + 5)
            _play("I go to the jeweller's.", "You walk to the jeweller's door.")
            self.assertEqual(_position()["plot"], JEWELLER)
            _set_clock(9 * 60 + 10)
            _play("I ask the old man what he sells and for how much.", "The old man shrugs.", seen9)
            doors = [p for p in _handed(seen9) if str(p.get("doing") or "").startswith("at the door of ")]
            self.assertTrue(doors, _handed(seen9))
            for p in doors:
                if not p["doing"].endswith("beside you"):
                    self.assertRegex(p["doing"], r", \d+ m [a-z]+$", p)
            talk = seen9["context"]["conversation_turn"]
            away = {p.get("code") for p in doors if not p["doing"].endswith("beside you")}
            self.assertFalse(away & set(talk.get("addressed") or []), talk)
            seen10: dict = {}
            _set_clock(9 * 60 + 15)
            _learn("Efa Knight")
            _play("I leave the shop and walk back to the forge to greet Efa Knight.",
                  "You walk back to the forge.", seen10)
            names = [p["name"] for p in _handed(seen10)]
            self.assertIn("Efa Knight", names)
            self.assertNotIn("Amabilia Draper", names)
            self.assertEqual(_here()["plot_id"], FORGE)

    def test_p3_the_smiths_name_is_her_own_and_an_invented_one_is_swapped(self):
        """T1 "I walk to the forge and greet the smith, asking her name." minted "Jasper" (subject "knight", read
        from the engine's footer naming Efa Knight) and "The name is Jasper." was added on T1, T13 and T14. T2's
        retried draft proposed NPC_NEW "Leofric" ROLE "blacksmith" and wrote '"Leofric," you greet her.'. With the
        census on the name asked for is the smith's own, nothing is minted, and the invented name wears hers."""
        from app import world

        with _census_on(), _notes() as notes:
            _set_clock(8 * 60 + 5)
            _opening()
            seen: dict = {}
            _set_clock(8 * 60 + 5)
            # Stell, 2026-12-15: the asked name is handed to the narrator and comes out when she gives it; the engine
            # no longer adds "The name is X." to a draft that leaves it out (that made her known here before). The
            # draft gives it, so T2's invented name is for someone known and is swapped as before.
            out = _play("I walk to the forge and greet the smith, asking her name.",
                        "You walk to the forge. The smith looks up from her anvil and nods. \"Efa Knight,\" she says.",
                        seen)
            contract = seen["context"].get("naming_contract")
            if contract:
                self.assertEqual(contract["name"], "Efa Knight", contract)
            self.assertNotIn("Jasper", str(out.get("narration") or ""))
            self.assertFalse(_rows("SELECT * FROM name_ledger WHERE source = 'minted'"))
            _set_clock(8 * 60 + 11)
            out2 = _play("I ask the smith what the nearest tavern is called.",
                         '"Leofric," you greet her. She points south. "The Red Thimble," she says.',
                         npcs=[{"name": "Leofric", "role": "blacksmith", "location": "L2"}])
            text = world._narration_text_of(out2) if isinstance(out2, dict) else ""
            if not text:
                text = str(_rows("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")[0]["content"])
        self.assertNotIn("Leofric", text)
        self.assertIn("Efa", text)
        self.assertTrue([n for n in notes if n[:2] == ("census", "invented_name_dropped")], notes)

    def test_p4_the_clerk_buys_from_the_venues_keeper_and_a_smith_stocks_no_bread(self):
        """T4 in the bakery, "I buy a bread roll for 2 copper.": clerk_stock_assumed {item: bread roll, seller: Efa
        Knight, why: "their trade"} and "Efa wants 50 silver for that one". The counterparty is the bakery's keeper
        (seated here), never the remembered partner from elsewhere; a smith's trade stocks no bread."""
        from app import clerk

        with _census_on():
            self.assertFalse(clerk._trade_stocks("smith", "bread roll"))
            self.assertTrue(clerk._trade_stocks("baker", "bread roll"))
            self.assertTrue(clerk._trade_stocks("shopkeeper", "bread roll"))
            self.assertTrue(clerk._trade_stocks("smith", "odd trinket"))
        self.assertTrue(clerk._trade_stocks("smith", "bread roll"), "switch off: as before")
        with _census_on(), _notes() as notes:
            self._to_the_forge()
            _set_clock(8 * 60 + 16)
            _play("I go to the bakery and ask the person at the counter their name.",
                  "You walk into Cropper's Bakery. The baker looks up from the counter.")
            self.assertEqual(_here()["plot_id"], BAKERY)
            _set_clock(8 * 60 + 24)
            with mock.patch.dict(os.environ, {"AI_RPG_CLERK": "on"}):
                _play("I buy a bread roll for 2 copper.", "The baker takes your coins and hands you a roll.")
        efa = int(_npc("Efa Knight")["id"])
        baker = int(_npc("Amabilia Draper")["id"])
        sellers = [int(n[2].get("seller") or 0) for n in notes if n[:2] == ("clerk", "clerk_stock_assumed")]
        self.assertNotIn(efa, sellers, notes)
        offers = _rows("SELECT * FROM trade_offers ORDER BY id")
        for row in offers:
            self.assertNotEqual(int(row.get("npc_id") or 0), efa, row)
        if sellers:
            self.assertEqual(sellers, [baker])

    def test_p5_a_wait_until_the_tavern_opens_moves_the_clock_and_the_next_go_in_enters(self):
        """T15 "I wait until the tavern opens." at the Red Thimble's door at 09:33 moved the clock five minutes; T16
        "I go into the Red Thimble and ask the keeper their name." was refused (closed until 11:00) and the save
        stayed on the street to T18 while the prose went in and out. The wait ends when the place opens."""
        from app import world
        from app.db import connect

        with _census_on():
            _set_clock(9 * 60 + 17)
            _opening()
            _set_clock(9 * 60 + 17)
            _play("I walk to the Red Thimble tavern and ask whoever is at the door or inside their name.",
                  "The tavern's doors are barred.")
            self.assertEqual(_position()["plot"], RED_THIMBLE)
            self.assertFalse(_position()["inside"])
            _set_clock(9 * 60 + 33)
            _play("I wait until the tavern opens.", "You wait outside until the doors open.")
            with connect().closing() as conn:
                now = world.get_world_time(conn)
            self.assertEqual(int(now["minute"]), 11 * 60)
            _play("I go into the Red Thimble and ask the keeper their name.", "You step into the tavern.")
        self.assertEqual(_here()["plot_id"], RED_THIMBLE)
        self.assertEqual(_position()["inside"], RED_THIMBLE)

    def test_p6_a_knock_at_a_house_nearby_from_inside_the_forge_steps_out_first(self):
        """T12 "I knock on the door of a house nearby and ask whoever answers their name." from inside the forge:
        the save stayed in the forge and nobody was bound. The knock asks for the street first; the one who
        answers is bound to a household near the player."""
        with _census_on(), _notes() as notes:
            self._to_the_forge()
            _set_clock(9 * 60 + 7)
            _play("I knock on the door of a house nearby and ask whoever answers their name.",
                  "You knock on the wooden front gate of a small house. A tall, stern-looking woman in a black "
                  'dress and apron opens it. "State your business," she says curtly.')
        self.assertFalse(_position()["inside"], "stepped out of the forge")
        self.assertNotEqual(_here()["plot_id"], FORGE)
        self.assertTrue([n for n in notes if n[:2] == ("movement", "steps_out_to_knock")], notes)
        bound = [n for n in notes if n[:2] == ("census", "figure_bound")]
        self.assertTrue(bound, [n for n in notes if n[0] == "census"])


def _purse_units() -> int:
    from app import purse
    from app.db import connect

    with connect().closing() as conn:
        return int(purse.purse_units(conn))


def _done(seen: dict) -> list[str]:
    """The clerk's done facts the narrator was handed this turn."""
    mech = seen["context"].get("mechanics_context") or {}
    return list(((mech.get("clerk") or {}).get("done")) or [])


def _yes(phase, prompt, max_tokens):
    return "yes"


class CensusRun8Facts(unittest.TestCase):
    """Census run 8 (2026-12-05, Hermes 8B, this map): the save was right; no purchase settled (S1), the narrator
    picked who answered an unspecified address (S2), an alias swap rewrote the forge's name (S3) and a locked
    person's pronouns were missed across a paragraph or in speech (S4). The engine decides each fact before the
    draft and hands it as a fact."""

    def setUp(self):
        _base_game()
        from app import clerk_read

        clerk_read.ASK_OVERRIDE[0] = _yes

    def tearDown(self):
        from app import clerk_read

        clerk_read.ASK_OVERRIDE[0] = None

    def _into_bakery(self) -> None:
        _set_clock(8 * 60 + 16)
        _opening()
        _set_clock(8 * 60 + 16)
        _play("I go to the bakery and ask the person at the counter their name.",
              'You step into Cropper\'s Bakery. Amabilia Draper looks up. "Amabilia," she says.')
        self.assertEqual(_here()["plot_id"], BAKERY)

    def test_s1_a_price_asked_is_handed_as_a_fact_and_filed_and_a_buy_at_it_settles(self):
        """T4 "I ask Amabilia how much a bread roll costs.": the narrator, handed no price, said one silver; T5 "I buy a
        bread roll for one silver coin." was haggled at the reference and nothing settled. The engine's asking price
        is handed as a done fact ($ units) and filed as her offer; a buy at that price moves the purse by exactly it
        and the roll is the player's."""
        from app import trade

        with _census_on(), mock.patch.dict(os.environ, {"AI_RPG_CLERK": "on"}), _notes() as notes:
            self._into_bakery()
            baker = _npc("Amabilia Draper")
            seen: dict = {}
            _set_clock(8 * 60 + 20)
            _play("I ask Amabilia how much a bread roll costs.",
                  'Amabilia Draper smiles. "A single roll is just one silver coin. A pair goes for two."', seen)
            price = int(trade.reference_price("bread roll", _currency_set()))
            fact = f"Amabilia Draper [[{baker['code']}]] asks ${price} for a bread roll."
            self.assertIn(fact, _done(seen))
            offers = _rows("SELECT * FROM trade_offers WHERE status IN ('offered', 'countered')")
            self.assertEqual([(o["item_name"], int(o["total_price"]), int(o["seller_npc_id"])) for o in offers],
                             [("bread roll", price, int(baker["id"]))], offers)
            self.assertTrue([n for n in notes if n[:2] == ("clerk", "clerk_quote")], notes)
            before = _purse_units()
            seen5: dict = {}
            _set_clock(8 * 60 + 24)
            _play(f"I buy a bread roll for ${price}.", "Amabilia hands you a warm roll across the counter.", seen5)
        self.assertEqual(_purse_units(), before - price)
        held = _rows("SELECT name, quantity FROM inventory WHERE name LIKE '%roll%' AND quantity > 0")
        self.assertTrue(held, _rows("SELECT name, quantity FROM inventory"))
        self.assertTrue(any("bread roll" in d and "Amabilia Draper" in d for d in _done(seen5)), _done(seen5))
        self.assertFalse([n for n in notes if n[:2] == ("clerk", "clerk_offer_answered") and n[2].get("item") == "bread roll"],
                         "no haggle at the quoted price")

    def test_s1_a_lower_bid_after_the_quote_goes_to_the_haggle(self):
        """A bid under the engine's quote is a haggle as before (trade.answer_from_line), not a settlement."""
        with _census_on(), mock.patch.dict(os.environ, {"AI_RPG_CLERK": "on"}), _notes() as notes:
            self._into_bakery()
            _set_clock(8 * 60 + 20)
            _play("I ask Amabilia how much a bread roll costs.", "Amabilia Draper names her price.")
            before = _purse_units()
            _set_clock(8 * 60 + 24)
            _play("I buy a bread roll for one silver coin.", "Amabilia frowns at the coin.")
        self.assertTrue([n for n in notes if n[:2] == ("clerk", "clerk_offer_answered")
                         or (n[0] == "clerk" and n[1] == "clerk_on" and (n[2].get("answer") or {}).get("action") == "haggle")],
                        [n for n in notes if n[0] == "clerk"])
        self.assertLessEqual(before - _purse_units(), 100)

    def test_s1_the_scenes_two_is_no_thing(self):
        """T4's scene, "A single roll is just one silver coin. A pair goes for two.", filed an offer for an item "two";
        T5's accept of the bread roll was dropped as "another thing than the offer's two". A count is never a thing."""
        from app import clerk_read

        cset = _currency_set()
        for noun in ("two", "a pair", "both", "one", "a few more", "12"):
            self.assertTrue(clerk_read.is_count_only(noun), noun)
            self.assertFalse(clerk_read._is_thing(noun, cset), noun)
        self.assertTrue(clerk_read._is_thing("bread roll", cset))
        self.assertFalse(clerk_read.is_count_only("two loaves"))

    def test_s5_the_nearest_tavern_asked_is_handed_from_the_town_grid(self):
        """T2 "I ask Efa what the nearest tavern is called.": the town block listed Fowler and Daughters, a few steps
        north, closed (11:00-02:00), and the scene never named it. The grid's answer is one of the clerk's facts."""
        from app import world

        town = {"places_here": [
            {"name": "Fowler and Daughters", "kind": "tavern", "where": "a few steps north", "open": False,
             "hours": "11:00-02:00"},
            {"name": "Hazelrigg's Forge", "kind": "smithy", "where": "1 min west", "open": True}]}
        fact = world._town_place_answer({"town_contract": town}, "I ask Efa what the nearest tavern is called.")
        self.assertEqual(fact, "the nearest tavern: Fowler and Daughters, a few steps north, closed (hours 11:00-02:00).")
        self.assertEqual(world._town_place_answer({"town_contract": town}, "I ask Efa her name."), "")
        with _census_on(), mock.patch.dict(os.environ, {"AI_RPG_CLERK": "on"}):
            _set_clock(8 * 60 + 5)
            _opening()
            _set_clock(8 * 60 + 5)
            seen: dict = {}
            _play("I ask the passer-by where the nearest tavern is.", "They point down the street.", seen)
        places = [p for p in (seen["context"].get("town_contract") or {}).get("places_here") or []
                  if p.get("kind") == "tavern"]
        self.assertTrue(places, (seen["context"].get("town_contract") or {}).get("places_here"))
        self.assertTrue(any(d.startswith("the nearest tavern: " + places[0]["name"]) for d in _done(seen)),
                        _done(seen))

    def _picked(self, seen: dict, notes: list) -> tuple[dict, dict]:
        picks = [n for n in notes if n[:2] == ("census", "addressed_picked")]
        self.assertEqual(len(picks), 1, [n for n in notes if n[0] == "census"])
        conv = seen["context"].get("conversation_turn") or {}
        first = (seen["context"].get("current_location") or {}).get("npcs")[0]
        self.assertEqual(conv.get("addressed"), [first["code"]], conv)
        self.assertEqual(conv.get("rule"), "chosen")
        self.assertEqual(first["name"], picks[0][2]["person"])
        return picks[0][2], first

    def test_s2_whoever_answers_a_knocked_house_is_picked_from_its_household_before_the_draft(self):
        """T11 "I knock on the door of a house nearby and ask whoever answers their name." (outside the bakery): the
        narrator was handed nobody and had Amabilia, the baker at her shop door, open a house. The engine picks a
        member of the nearest house's household, adult first, and hands them as the one spoken to."""
        with _census_on(), _notes() as notes:
            _set_clock(9 * 60)
            _opening()
            _set_clock(9 * 60)
            seen: dict = {}
            _play("I knock on the door of a house nearby and ask whoever answers their name.",
                  "You knock. A woman opens the door.", seen)
        pick, entry = self._picked(seen, notes)
        self.assertEqual(pick["kind"], "knock")
        self.assertIs(entry.get("name_known"), False)
        self.assertNotIn("Amabilia", entry["name"])
        bound = [n for n in notes if n[:2] == ("census", "figure_bound")]
        self.assertTrue(not bound or bound[0][2].get("person") == pick["person"] or bound[0][2].get("rule") == "picked",
                        bound)

    def test_s2_a_patron_in_the_tavern_is_a_guest_not_the_staff(self):
        """T18 in the Red Thimble "I turn to a patron and ask their name and trade.": handed only the keeper and the
        server, the narrator had a "gruff man" answer. The engine picks someone inside who does not work there."""
        with _census_on(), _notes() as notes:
            _set_clock(18 * 60)
            _opening()
            _set_clock(18 * 60)
            _play("I go into the Red Thimble tavern.", "You step into the tavern.")
            self.assertEqual(_here()["plot_id"], RED_THIMBLE)
            seen: dict = {}
            _set_clock(18 * 60 + 5)
            _play("I turn to a patron and ask their name and trade.", "A man at the bar looks up.", seen)
        picks = [n for n in notes if n[:2] in (("census", "addressed_picked"), ("census", "addressed_none_here"))]
        self.assertTrue(picks, [n for n in notes if n[0] == "census"])
        self.assertEqual(picks[0][1], "addressed_picked", picks)
        pick, entry = self._picked(seen, notes)
        self.assertEqual(pick["kind"], "patron")
        from app.db import connect

        with connect().closing() as conn:
            from app import census

            person = census.person(conn, str(entry["cast_id"]))
        self.assertNotEqual(str(person.get("workplace")), RED_THIMBLE, "a patron is not the staff")

    def test_s2_the_first_person_i_see_is_a_street_person_not_a_keeper_at_a_door(self):
        """T7 "I step out onto the street and ask the first person I see their name and trade.": the engine picks the
        nearest person in the street not yet met who is no keeper at a shop's door."""
        with _census_on(), _notes() as notes:
            _set_clock(10 * 60)
            _opening()
            _set_clock(10 * 60)
            seen: dict = {}
            _play("I ask the first person I see their name and trade.", "A man stops.", seen)
        pick, entry = self._picked(seen, notes)
        self.assertEqual(pick["kind"], "street")
        from app.census_play import at_a_door

        self.assertFalse(at_a_door(entry.get("doing")), entry)


def _currency_set() -> dict:
    from app import currency
    from app.db import connect

    with connect().closing() as conn:
        return currency.active_set(conn)


class SwitchOff(unittest.TestCase):
    def test_off_a_new_game_writes_no_census_stands_nobody_and_plots_no_named_venue(self):
        from app import world
        from app.db import connect

        got = _start("off.db", with_map=True, census=False)
        self.assertEqual(_scalar("SELECT COUNT(*) FROM cast"), 0)
        self.assertIsNone(_position(), "no town position before the first turn, as before")
        self.assertFalse([n for n in got["notes"] if n[0] == "census"])
        with _notes() as notes:
            _opening()
        self.assertFalse([n for n in notes if n[0] == "census"])
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE COALESCE(cast_id, '') != ''"), 0)
        self.assertIsNone(_scalar("SELECT value FROM settings WHERE key = 'census_seating'"))
        with connect().closing() as conn:
            venue = world._upsert_location(conn, "The Red Hart", "", parent_id=_settlement_id(), kind="inn")
        self.assertEqual(_rows("SELECT plot_id FROM locations WHERE id = ?", venue)[0]["plot_id"] or "", "")

    def test_off_a_new_game_with_no_map_rolls_none(self):
        _start("off-nomap.db", with_map=False, census=False)
        self.assertIsNone(_scalar("SELECT value FROM settings WHERE key = 'active_world_map_id'"))


if __name__ == "__main__":
    unittest.main()
