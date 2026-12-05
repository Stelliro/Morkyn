"""
The census in play (docs/PremadePeople.md 4.2, 4.4, 4.5; app/census_play.py, slice C).

Stell (2026-12-05): "the llm can never re-gender, re-name or re-occupy somoene,
said people are spawned into buildings and such". These tests hold the slice:
with AI_RPG_CENSUS off nothing changes; on, the people at the player's place
are seated from the census and handed to the narrator through the context it
already reads, a figure the model proposes is bound to someone the engine made
(or numbered as an outsider, or refused), a census person's identity cannot
be changed by any writer, people follow their day unless held, the dead are
not seated, and a rewind and a save slot carry the seating. No model runs.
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-census-play-"))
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


TAVERN_MINUTE = 19 * 60
_BASES: dict[bool, tuple[Path, dict]] = {}
_COPIES = [0]


def _build_base(with_census: bool) -> tuple[Path, dict]:
    """A world with the player inside a tavern of a town cell at 19:00; the census of that cell written or not."""
    from app import census, town_grid as tg, town_moves as tm, world
    from app.db import connect, init_db
    from app.tile_world import _save_map_payload, generate_scaled_world, get_map

    path = _TMP / f"base-{int(with_census)}.db"
    os.environ["AI_RPG_DB"] = str(path)
    init_db()
    generate_scaled_world(preset_id="forest_march", seed=20261008, density_percent=60, notice_percent=40)
    chart = get_map(None)
    city, _cell = tg._locate(chart, *tm.player_cell(chart))
    found = None
    with connect().closing() as conn:
        for c in tg._city_cells(city).values():
            town = tg.get_cell(conn, chart, int(c["x"]), int(c["y"]), create=True)
            tavern = next((p for p in town["plots"] if p.get("vk") in ("tavern", "inn") and p.get("f")), None)
            shop = next((p for p in town["plots"] if p.get("vk") in ("bakery", "smithy", "tailor", "general_store")
                         and p.get("f")), None)
            if tavern and shop:
                found = (c, tavern, shop)
                break
        conn.commit()
    assert found, "the test world has a cell with a tavern and a shop"
    cell, tavern, shop = found
    chart = get_map(None)
    chart["player"] = {"x": int(cell["x"]), "y": int(cell["y"])}
    with connect().closing() as conn:
        _save_map_payload(chart, conn=conn)
        tm.enter_town(conn, chart, None)
        if with_census:
            census.write_world(conn, {**chart, "cities": [dict(city, cells=[cell])]}, "preindustrial", "common", "")
        tm.arrive_at_plot(conn, tavern["id"])
        venue = tm.realize_plot(conn, chart, tavern["id"])
        tm.mark_inside(conn, tavern["id"])
        conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (venue,))
        world.init_world_clock(conn, day=1, minute=TAVERN_MINUTE)
        conn.commit()
    return path, {"tavern": tavern, "shop": shop, "cell": cell, "city_id": str(city["id"]), "venue": venue}


def _fresh(with_census: bool = True) -> dict:
    from app import day_plan, town_grid as tg

    if with_census not in _BASES:
        _BASES[with_census] = _build_base(with_census)
    base, info = _BASES[with_census]
    _COPIES[0] += 1
    target = _TMP / f"copy-{_COPIES[0]}.db"
    shutil.copy(base, target)
    os.environ["AI_RPG_DB"] = str(target)
    tg.clear_caches()
    day_plan.clear_caches()
    return dict(info)


def _fake(narration: str, seen: dict | None = None, **extra):
    def generate(context, model_input):
        if seen is not None:
            seen["context"] = context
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


_PROSE = "You lean on the bar and look over the room. The fire crackles and the talk is loud."


def _play(text: str = "I look around the room.", narration: str = _PROSE, seen: dict | None = None, **extra) -> dict:
    from app import world

    with mock.patch.dict(os.environ, WRITER_OFF), \
            mock.patch.object(world, "generate_turn", side_effect=_fake(narration, seen, **extra)):
        db = os.environ["AI_RPG_DB"]
        out = world.play_turn(text)
        os.environ["AI_RPG_DB"] = db
        return out


@contextlib.contextmanager
def _census_on():
    with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "on"}):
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


def _rows(sql: str, *args) -> list[dict]:
    from app.db import connect

    with connect().closing() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _scalar(sql: str, *args):
    from app.db import connect

    with connect().closing() as conn:
        row = conn.execute(sql, args).fetchone()
    return row[0] if row else None


def _set_clock(day: int, minute: int) -> None:
    from app import world
    from app.db import connect

    with connect().closing() as conn:
        world.init_world_clock(conn, day=day, minute=minute)


def _seat() -> dict | None:
    from app import census_play
    from app.db import connect

    with connect().closing() as conn:
        return census_play.seat_turn(conn)


def _upsert(npc: dict) -> int | None:
    from app import world
    from app.db import connect

    with connect().closing() as conn:
        return world._upsert_npc(conn, npc)


def _tavern_keeper(info: dict) -> dict:
    from app import census
    from app.db import connect

    with connect().closing() as conn:
        folk = census.people_of_plot(conn, info["city_id"], info["cell"]["x"], info["cell"]["y"], int(info["tavern"]["n"]))
    return next(p for p in folk if p.get("role") == "keeper" and int(p.get("workplace") or -1) == int(info["tavern"]["n"]))


class SwitchOff(unittest.TestCase):
    def test_off_a_turn_reads_and_writes_what_it_did_without_a_census(self):
        from app import prompts

        def run(with_census: bool) -> tuple[dict, list, list]:
            _fresh(with_census)
            seen: dict = {}
            _play(seen=seen)
            view = prompts._place_view(seen["context"])
            people = _rows("SELECT code, name, role, location_id, cast_id FROM npcs ORDER BY id")
            keys = [r["key"] for r in _rows("SELECT key FROM settings ORDER BY key")]
            return view, people, keys

        baseline = run(False)
        with_census = run(True)
        self.assertEqual(with_census, baseline)
        view, people, keys = with_census
        self.assertNotIn("others_here", view or {})
        self.assertFalse(any(p["cast_id"] for p in people))
        self.assertNotIn("census_seating", keys)
        self.assertEqual(_scalar("SELECT COUNT(*) FROM cast WHERE npc_id != 0"), 0)


class SeatingAndContext(unittest.TestCase):
    def setUp(self):
        self.info = _fresh()

    def test_entering_a_tavern_seats_its_keeper_and_staff_and_the_narrator_is_handed_them(self):
        from app import prompts

        keeper = _tavern_keeper(self.info)
        seen: dict = {}
        with _census_on(), _notes() as notes:
            _play(seen=seen)
        view = prompts._place_view(seen["context"])
        people = view.get("people") or []
        names = [p["name"] for p in people]
        self.assertIn(keeper["name"], names)
        first = next(p for p in people if p["name"] == keeper["name"])
        self.assertEqual(first.get("doing"), "working")
        self.assertIs(first.get("name_known"), False)
        self.assertLessEqual(len(people), 8)
        self.assertTrue(view.get("others_here"), view)
        rows = _rows("SELECT * FROM npcs WHERE COALESCE(cast_id, '') != ''")
        self.assertEqual(len(rows), len(people))
        for row in rows:
            linked = _scalar("SELECT npc_id FROM cast WHERE id = ?", row["cast_id"])
            self.assertEqual(linked, row["id"])
            census_name = _scalar("SELECT name FROM cast WHERE id = ?", row["cast_id"])
            self.assertEqual(row["name"], census_name)
        staff = _rows("SELECT name FROM cast WHERE npc_id != 0 AND workplace = ? AND role = 'staff'", int(self.info["tavern"]["n"]))
        self.assertTrue(all(s["name"] in names for s in staff))
        seated = [n for n in notes if n[:2] == ("census", "seated")]
        self.assertEqual(len(seated), 1, notes)
        self.assertTrue(seated[0][2].get("seated"))

    def test_moving_to_another_plot_seats_that_plots_people(self):
        from app import town_moves as tm
        from app.db import connect
        from app.tile_world import get_map

        with _census_on():
            _seat()
            _set_clock(2, 11 * 60)
            with connect().closing() as conn:
                shop_venue = tm.realize_plot(conn, get_map(None, conn=conn), self.info["shop"]["id"])
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (shop_venue,))
            _seat()
        here = _rows("SELECT n.name, c.workplace, c.role FROM npcs n JOIN cast c ON c.id = n.cast_id "
                     "WHERE n.location_id = ?", shop_venue)
        self.assertTrue(here, "the shop's people are seated")
        self.assertTrue(any(int(r["workplace"] or -1) == int(self.info["shop"]["n"]) for r in here), here)


class Binding(unittest.TestCase):
    def setUp(self):
        self.info = _fresh()

    def test_a_named_bartender_binds_to_the_census_and_files_no_new_person(self):
        with _census_on():
            _seat()
            before = _scalar("SELECT COUNT(*) FROM npcs")
            with _notes():
                got = _upsert({"name": "Garrick", "role": "bartender", "attitude": "friendly"})
            row = _rows("SELECT * FROM npcs WHERE id = ?", got)[0]
        self.assertTrue(row["cast_id"])
        self.assertNotEqual(row["name"], "Garrick")
        self.assertEqual(row["attitude"], "friendly")
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs"), before)
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE name LIKE 'Garrick%'"), 0)
        workplace = _scalar("SELECT workplace FROM cast WHERE id = ?", row["cast_id"])
        self.assertEqual(int(workplace), int(self.info["tavern"]["n"]))

    def test_a_bartender_through_a_turn_binds_too(self):
        with _census_on():
            _play(narration="A broad man behind the bar nods at you. The fire crackles and the talk is loud.",
                  npcs=[{"name": "Garrick", "role": "bartender", "summary": "behind the bar"}])
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE name LIKE 'Garrick%'"), 0)
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE COALESCE(cast_id, '') = '' AND COALESCE(kind_number, 0) = 0"), 0)

    def test_no_fit_at_an_inn_makes_a_numbered_outsider(self):
        with _census_on():
            _seat()
            got = _upsert({"name": "Bertram Vole", "role": "airship pilot"})
            row = _rows("SELECT * FROM npcs WHERE id = ?", got)[0]
        self.assertEqual(row["cast_id"], "")
        # Named by the engine from the registries, the trade the op gave (census run 9, U1).
        self.assertEqual(int(row["outsider"]), 1)
        self.assertEqual(row["role"], "airship pilot")
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE name = 'Bertram Vole'"), 0)

    def test_a_creature_is_an_outsider_and_a_hostile_one_too(self):
        from app import world
        from app.db import connect

        with _census_on():
            _seat()
            with connect().closing() as conn:
                ghoul = world.create_shell_npc(conn, int(self.info["venue"]), kind="ghoul", presence="event_worthy")
            raider = _upsert({"name": "Sly Tom", "role": "raider", "attitude": "hostile"})
        self.assertEqual(ghoul["name"], "Ghoul 1")
        self.assertEqual(_rows("SELECT name FROM npcs WHERE id = ?", raider)[0]["name"], "Raider 1")

    def test_no_fit_where_strangers_make_no_sense_binds_someone_here_and_notes_the_trade(self):
        # The binding order of 2026-12-05 (app/census_play.py, rung f): a figure
        # whose trade nobody has, where strangers make no sense, is someone in
        # view (the trade noted, the prose left); refused only when nobody is.
        from app import town_moves as tm
        from app.db import connect
        from app.tile_world import get_map

        with _census_on():
            _set_clock(2, 11 * 60)
            with connect().closing() as conn:
                shop_venue = tm.realize_plot(conn, get_map(None, conn=conn), self.info["shop"]["id"])
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (shop_venue,))
            _seat()
            before = _scalar("SELECT COUNT(*) FROM npcs WHERE COALESCE(cast_id, '') = ''")
            with _notes() as notes:
                got = _upsert({"name": "Bertram Vole", "role": "airship pilot"})
        row = _rows("SELECT * FROM npcs WHERE id = ?", got)[0]
        self.assertTrue(row["cast_id"])
        # Someone in view not yet handed comes first (census run 3), seated now: no row of the model's.
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE COALESCE(cast_id, '') = ''"), before)
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE name = 'Bertram Vole'"), 0)
        self.assertTrue(any(n[:2] == ("census", "bound_trade_differs") for n in notes), notes)
        bound = [n[2] for n in notes if n[:2] == ("census", "figure_bound")]
        self.assertEqual(bound[0]["rule"], "f", bound)

    def test_no_one_at_all_is_refused_and_noted(self):
        from app import census_play, town_moves as tm
        from app.db import connect
        from app.tile_world import get_map

        with _census_on():
            _set_clock(2, 11 * 60)
            with connect().closing() as conn:
                shop_venue = tm.realize_plot(conn, get_map(None, conn=conn), self.info["shop"]["id"])
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (shop_venue,))
            before = _scalar("SELECT COUNT(*) FROM npcs")
            with _notes() as notes, mock.patch.object(census_play, "people_at", return_value=[]), \
                    mock.patch.object(census_play, "passing_near", return_value=[]), \
                    mock.patch.object(census_play, "_belonging", return_value=[]):
                got = _upsert({"name": "Bertram Vole", "role": "airship pilot"})
        self.assertIsNone(got)
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs"), before)
        refused = [n[2] for n in notes if n[:2] == ("census", "figure_refused")]
        self.assertTrue(refused, notes)
        self.assertIn("nobody here fits", refused[0]["why"])

    def test_a_plotted_venues_keeper_is_the_census_keeper(self):
        from app import census, town_moves as tm, world
        from app.db import connect
        from app.tile_world import get_map

        with _census_on():
            with connect().closing() as conn:
                venue = tm.realize_plot(conn, get_map(None, conn=conn), self.info["shop"]["id"])
                conn.execute("UPDATE locations SET keeper_npc_id = 0 WHERE id = ?", (venue,))
                keeper_id = world.bind_venue_keeper(conn, venue)
                folk = census.people_of_plot(conn, self.info["city_id"], self.info["cell"]["x"],
                                             self.info["cell"]["y"], int(self.info["shop"]["n"]))
        row = _rows("SELECT * FROM npcs WHERE id = ?", keeper_id)[0]
        person = next(p for p in folk if p["id"] == row["cast_id"])
        self.assertEqual(person["role"], "keeper")
        self.assertEqual(int(person["workplace"]), int(self.info["shop"]["n"]))
        self.assertEqual(_scalar("SELECT keeper_npc_id FROM locations WHERE id = ?", venue), keeper_id)

    def test_off_tile_places_keep_todays_rules(self):
        from app.db import connect

        with _census_on():
            with connect().closing() as conn:
                cur = conn.execute("INSERT INTO locations (code, name, summary) VALUES ('L90', 'Lonely Moor', '')")
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (int(cur.lastrowid),))
                moor = int(cur.lastrowid)
            got = _upsert({"name": "Bertram Vole", "role": "airship pilot", "location": "Lonely Moor"})
            raider = _upsert({"name": "Sly Tom", "role": "raider", "attitude": "hostile", "location": "Lonely Moor"})
        # Off any census tile the model still never makes a person (census run 9, U1): the named figure stays in
        # the prose; a hostile is numbered by the engine.
        self.assertFalse(got)
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE name = 'Bertram Vole'"), 0)
        row = _rows("SELECT * FROM npcs WHERE id = ?", raider)[0]
        self.assertEqual(row["name"], "Raider 1")
        self.assertEqual(int(row["location_id"]), moor)


class IdentityLock(unittest.TestCase):
    def setUp(self):
        self.info = _fresh()

    def test_rename_regender_and_rerole_are_refused_and_noted(self):
        from app import census_play
        from app.db import connect

        keeper = _tavern_keeper(self.info)
        with _census_on():
            _seat()
            npc_id = _scalar("SELECT npc_id FROM cast WHERE id = ?", keeper["id"])
            before = _rows("SELECT name, pronouns, role, workplace_plot FROM npcs WHERE id = ?", npc_id)[0]
            with connect().closing() as conn:
                conn.execute("UPDATE npcs SET name = 'Garrick', pronouns = 'she', role = 'smith', attitude = 'warm', "
                             "workplace_plot = 'X.0.0.1' WHERE id = ?", (npc_id,))
            after = _rows("SELECT name, pronouns, role, workplace_plot, attitude FROM npcs WHERE id = ?", npc_id)[0]
            # Through the op path as well: the job a model op gives is not written.
            code = _scalar("SELECT code FROM npcs WHERE id = ?", npc_id)
            _upsert({"code": code, "name": before["name"], "role": "fishmonger", "attitude": "friendly"})
            with _notes() as notes, connect().closing() as conn:
                refused = census_play.refusals_to_ledger(conn)
        self.assertEqual({k: after[k] for k in before}, before)
        self.assertEqual(after["attitude"], "warm", "free fields still change")
        self.assertEqual(_rows("SELECT role FROM npcs WHERE id = ?", npc_id)[0]["role"], before["role"])
        fields = {r["field"] for r in refused}
        self.assertTrue({"name", "pronouns", "role", "workplace_plot"} <= fields, refused)
        self.assertTrue(any(n[:2] == ("census", "identity_refused") for n in notes))


class FollowingTheDay(unittest.TestCase):
    def setUp(self):
        self.info = _fresh()

    def test_a_drinker_leaves_by_plan_unless_held(self):
        from app import census_play
        from app.db import connect

        with _census_on():
            _seat()
            drinkers = _rows("SELECT n.id FROM npcs n JOIN cast c ON c.id = n.cast_id WHERE c.role != 'keeper' "
                             "AND (c.workplace IS NULL OR c.workplace != ?) ORDER BY n.id", int(self.info["tavern"]["n"]))
            self.assertGreaterEqual(len(drinkers), 2)
            held, free = drinkers[0]["id"], drinkers[1]["id"]
            with connect().closing() as conn:
                state = census_play.load_state(conn)
                state["held"] = {str(held): int(self.info["venue"])}
                census_play.save_state(conn, state)
            _set_clock(2, 4 * 60)  # the small hours: everyone is home asleep
            _seat()
        venue = int(self.info["venue"])
        self.assertEqual(_scalar("SELECT location_id FROM npcs WHERE id = ?", held), venue)
        self.assertNotEqual(_scalar("SELECT location_id FROM npcs WHERE id = ?", free), venue)

    def test_a_dead_census_person_is_not_seated_again(self):
        keeper = _tavern_keeper(self.info)
        with _census_on():
            _seat()
            npc_id = _scalar("SELECT npc_id FROM cast WHERE id = ?", keeper["id"])
            from app.db import connect

            with connect().closing() as conn:
                conn.execute("UPDATE npcs SET dead = 1, died_turn = 1 WHERE id = ?", (npc_id,))
                conn.execute("DELETE FROM settings WHERE key = 'census_seating'")
            _seat()
            from app.db import connect as _c

            with _c().closing() as conn:
                from app import census_play

                state = census_play.load_state(conn)
        self.assertNotIn(str(npc_id), state.get("doing") or {})
        # The body stays where it lies.
        self.assertEqual(_scalar("SELECT location_id FROM npcs WHERE id = ?", npc_id), int(self.info["venue"]))
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE cast_id = ?", keeper["id"]), 1)


class RewindAndSlots(unittest.TestCase):
    def setUp(self):
        self.info = _fresh()

    def test_rewind_takes_the_seating_back(self):
        from app import world

        with _census_on():
            _play()
            self.assertGreater(_scalar("SELECT COUNT(*) FROM npcs WHERE COALESCE(cast_id, '') != ''"), 0)
            world.rewind_last_turn()
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE COALESCE(cast_id, '') != ''"), 0)
        self.assertEqual(_scalar("SELECT COUNT(*) FROM cast WHERE npc_id != 0"), 0)
        self.assertIsNone(_scalar("SELECT value FROM settings WHERE key = 'census_seating'"))

    def test_a_slot_carries_the_seated_people_and_their_links(self):
        from app import world

        with _census_on():
            _seat()
            links = _rows("SELECT id, cast_id, name FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id")
            self.assertTrue(links)
            world.save_campaign_slot("census-play-slot")
            _set_clock(2, 4 * 60)
            _seat()
            world.load_campaign_slot("census-play-slot")
            again = _rows("SELECT id, cast_id, name FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id")
            self.assertEqual(again, links)
            for row in again:
                self.assertEqual(_scalar("SELECT npc_id FROM cast WHERE id = ?", row["cast_id"]), row["id"])
            self.assertEqual(_scalar("SELECT COUNT(*) FROM cast WHERE npc_id != 0"), len(again))


if __name__ == "__main__":
    unittest.main()
