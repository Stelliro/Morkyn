"""
Who a figure the narrator invents becomes (app/census_play.py bind_figure; C2 and C5 of
docs/showcase/hermes-census-runs-2026-12-05.md).

In census run 2 (Hermes 8B, forest_march seed 4242, Larkby) every figure the model put
in an empty dawn street was refused ("nobody here fits 'cellarman'"), the one bind tied
"Cuthbert Dale", written as a man, to Albreda Butler, a woman, and the pawn shop's
keeper was never handed. These tests hold the binder's order (memory, name, a-f), the
sex and age the prose shows, one person per figure a turn, the same figure across
turns (and its rewind), the bound person handed next turn, the trade left in the prose
and noted, the knock answered by someone of the house, and the keeper at hand. The game
is the one the census-start tests play: Thornhallow on map forest_march 4242, the census
written for the start city (the same people as the run). No model runs.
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-census-bind-"))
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
TAVERN_DOOR = "C45.1.1.1269"   # Fowler and Daughters, where the run's player stood from T2 on
DAWN = 8 * 60 + 6              # the run's T2 (the knock): the tavern opens at eleven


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


def _play(text: str, narration: str, seen: dict | None = None, **extra) -> dict:
    from app import world

    with mock.patch.dict(os.environ, WRITER_OFF), \
            mock.patch.object(world, "generate_turn", side_effect=_fake(narration, seen, **extra)):
        return world.play_turn(text)


def _rows(sql: str, *args) -> list[dict]:
    from app.db import connect

    with connect().closing() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _scalar(sql: str, *args):
    from app.db import connect

    with connect().closing() as conn:
        row = conn.execute(sql, args).fetchone()
    return row[0] if row else None


@contextlib.contextmanager
def _start_city_only():
    from app import census
    from app import town_grid as tg
    from app import town_moves as tm

    real = census.write_world

    def one_city(conn, world, *args, **kwargs):
        located = tg._locate(world, *tm.player_cell(world))
        return real(conn, {**world, "cities": [located[0]] if located else []}, *args, **kwargs)

    with mock.patch.object(census, "write_world", side_effect=one_city):
        yield


_BASE: dict[str, Path] = {}
_COPIES = [0]


def _base_game() -> None:
    """A copy of a game started with the switch on (the census-start tests' game), before the opening."""
    import json as _json

    from app import day_plan, town_grid as tg, world
    from app.db import init_db

    if "on" not in _BASE:
        from api_bridge_playtest import roll_world_map

        os.environ["AI_RPG_DB"] = str(_TMP / "base-on.db")
        tg.clear_caches()
        day_plan.clear_caches()
        init_db()
        setup = _json.loads((ROOT / "docs" / "showcase" / "thornhallow-setup.json").read_text(encoding="utf-8"))
        setup = roll_world_map(setup, MAP_PRESET, MAP_SEED)
        with _census_on(), _start_city_only():
            world.start_playthrough(setup)
        _BASE["on"] = Path(os.environ["AI_RPG_DB"])
    _COPIES[0] += 1
    target = _TMP / f"copy-{_COPIES[0]}.db"
    shutil.copy(_BASE["on"], target)
    os.environ["AI_RPG_DB"] = str(target)
    tg.clear_caches()
    day_plan.clear_caches()


def _set_clock(minute: int, day: int = 1) -> None:
    from app import world
    from app.db import connect

    with connect().closing() as conn:
        world.init_world_clock(conn, day=day, minute=minute)


def _at_tavern_door(minute: int = DAWN) -> None:
    """The run's save from T2 on: the player in the street at Fowler and Daughters' door."""
    from app import town_moves as tm
    from app.db import connect

    with connect().closing() as conn:
        assert tm.arrive_at_plot(conn, TAVERN_DOOR) is not None
        town = conn.execute("SELECT id FROM locations WHERE COALESCE(city_id, '') != '' AND COALESCE(kind, '') = '' "
                            "AND COALESCE(parent_id, 0) = 0 ORDER BY id LIMIT 1").fetchone()
        conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (int(town[0]),))
        conn.commit()
    _set_clock(minute)


def _here() -> int:
    return int(_scalar("SELECT current_location_id FROM player WHERE id = 1") or 0)


def _spot() -> dict:
    from app import census_play
    from app.db import connect

    with connect().closing() as conn:
        return census_play.spot_of(conn)


def _plot_folk(n: int) -> list[dict]:
    from app import census
    from app.db import connect

    spot = _spot()
    with connect().closing() as conn:
        return census.people_of_plot(conn, spot["city_id"], spot["cx"], spot["cy"], int(n))


def _bump_turn(conn) -> int:
    turn = int(_scalar("SELECT value FROM pacing WHERE key = 'turn'") or 0) + 1
    conn.execute("INSERT INTO pacing (key, value) VALUES ('turn', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                 (str(turn),))
    return turn


@contextlib.contextmanager
def _turn(narration: str, line: str = ""):
    """One turn around a direct binder call: seated as play_turn seats, the prose set, after_turn after."""
    from app import census_play
    from app.db import connect

    with connect().closing() as conn:
        census_play.seat_turn(conn)
        turn = _bump_turn(conn)
        census_play.set_turn_text(narration, line)
        yield conn
        census_play.after_turn(conn, player_input=line, narration=narration, turn=turn)
        conn.commit()


def _bind(conn, **kw) -> dict | None:
    from app import census_play

    return census_play.bind_figure(conn, _here(), **kw)


def _person_of(conn, npc_id: int) -> dict:
    return dict(conn.execute("SELECT c.* FROM npcs n JOIN cast c ON c.id = n.cast_id WHERE n.id = ?",
                             (int(npc_id),)).fetchone())


def _in_view(conn) -> tuple[list[dict], list[dict]]:
    """(handed, in view and not handed) at the player's spot now, as the binder sees them."""
    from app import census_play

    spot = census_play.spot_of(conn)
    handed = census_play._handed_people(conn, int(spot["location_id"]))
    ids = {p["id"] for p in handed}
    view = [p for p in census_play.people_at(conn, spot) + census_play.passing_near(conn, spot)
            if p["id"] not in ids and p.get("doing") != "sleeping"]
    return handed, view


class TheRungs(unittest.TestCase):
    def setUp(self):
        _base_game()

    def test_a_the_model_renaming_someone_handed_binds_to_them(self):
        _set_clock(12 * 60)
        with _census_on(), _turn("A broad woman sells rags from a barrow.") as conn:
            handed, _view = _in_view(conn)
            target = next(p for p in handed if str(p.get("trade") or "").strip() and " " not in p["trade"])
            sex = "she" if target["sex"] == "female" else "he"
            from app import census_play

            census_play.set_turn_text(f"The {target['trade']} Garrick looks up. {sex.title()} nods to you.", "")
            with _notes() as notes:
                got = _bind(conn, name="Garrick", role=target["trade"], source="npc_op")
            self.assertEqual(got["rule"], "a", notes)
            self.assertEqual(_person_of(conn, got["bound"])["id"], target["id"])

    def test_b_someone_in_view_not_handed_of_that_trade(self):
        from app import census_play

        _set_clock(12 * 60)
        with _census_on(), _turn("The street is busy.") as conn:
            handed, view = _in_view(conn)
            spot = census_play.spot_of(conn)
            tile = census_play._tile_map(conn, spot)

            def fits(p: dict, trade: str) -> bool:
                words = census_play._words(trade)
                kinds = census_play._role_kinds(conn, words, trade)
                wk = str(tile.kind.get(int(p["workplace"]), "")) if p.get("workplace") is not None else ""
                return census_play._trade_fits(p, words, kinds, wk)

            target = next(p for p in view if str(p.get("trade") or "").strip() and " " not in p["trade"]
                          and p.get("age_band") != "child" and not any(fits(h, p["trade"]) for h in handed))
            got = _bind(conn, role=target["trade"], source="npc_op", name="Hob")
            self.assertEqual(got["rule"], "b")
            self.assertTrue(fits(_person_of(conn, got["bound"]), target["trade"]))
            self.assertNotIn(_person_of(conn, got["bound"])["id"], {p["id"] for p in handed})

    def test_c_a_knock_at_the_closed_tavern_is_answered_by_someone_of_the_house(self):
        """Census run 2, T2: "I walk up to the door of Fowler and Daughters and knock" (closed until eleven);
        the voice behind the door ("He ushers you inside") was refused as a 'carter' the engine guessed."""
        from app import census_play

        _at_tavern_door()
        narration = ("You approach the door of Fowler and Daughters, a closed tavern. You knock loudly on the wooden "
                     "door. After a moment, the door opens a crack. \"We're closed,\" comes the muffled voice from "
                     "behind it. \"But mind yourself - this is my home, not an inn.\" He ushers you inside.")
        line = "I walk up to the door of Fowler and Daughters and knock, hoping someone inside is already awake."
        with _census_on(), _turn(narration, line) as conn:
            tile = census_play._tile_map(conn, census_play.spot_of(conn))
            self.assertFalse(tile.open_at(1269, DAWN), "the tavern is closed at dawn")
            got = _bind(conn, role="carter", source="shell")
            person = _person_of(conn, got["bound"])
        self.assertEqual(got["rule"], "c")
        self.assertIn(1269, (int(person["workplace"] or -1), int(person["home"] or -1)))
        self.assertEqual(person["sex"], "male", "the prose's 'He' is kept: the keeper here is a woman")

    def test_d_someone_of_that_trade_from_along_the_street(self):
        from app import census, census_play, day_plan

        _set_clock(12 * 60)
        with _census_on(), _turn("The street is busy.") as conn:
            spot = census_play.spot_of(conn)
            handed, view = _in_view(conn)
            plot = census_play._faced_plot(conn, spot)
            belongs = census_play._belonging(conn, spot, plot, census_play._minute(conn))
            near = handed + view + belongs
            tile = census_play._tile_map(conn, spot)

            def nobody_near_fits(trade: str) -> bool:
                words = census_play._words(trade)
                kinds = census_play._role_kinds(conn, words, trade)
                return not any(census_play._trade_fits(p, words, kinds, str(tile.kind.get(int(p["workplace"]), ""))
                                                       if p.get("workplace") is not None else "") for p in near)

            tile_people = census.people_of_tile(conn, spot["city_id"], spot["cx"], spot["cy"])
            trade = next(p["trade"] for p in tile_people if str(p.get("trade") or "") and " " not in p["trade"]
                         and p.get("age_band") != "child" and nobody_near_fits(p["trade"]))
            with _notes() as notes:
                got = _bind(conn, role=trade, name="Wat", source="npc_op")
            person = _person_of(conn, got["bound"])
            self.assertIn(got["rule"], ("d", "d_tile"), notes)
            self.assertTrue(census_play._trade_fits(person, [trade], census_play._role_kinds(conn, [trade], trade),
                                                    str(tile.kind.get(int(person["workplace"]), ""))
                                                    if person.get("workplace") is not None else ""), person)
            # Taken out of their day, seated with the player.
            self.assertIn(person["id"], day_plan.away_ids(conn, census_play._minute(conn)))
            self.assertEqual(conn.execute("SELECT location_id FROM npcs WHERE id = ?", (got["bound"],)).fetchone()[0],
                             _here())

    def test_e_a_pilgrim_and_a_peddler_from_away_are_outsiders(self):
        _set_clock(12 * 60)
        with _census_on():
            from app import world
            from app.db import connect

            with connect().closing() as conn:
                from app import census_play

                census_play.seat_turn(conn)
                census_play.set_turn_text("A pilgrim in a dusty cloak rests by the well. A peddler from another town "
                                          "hawks ribbons.", "")
                pilgrim = world._upsert_npc(conn, {"name": "Odo", "role": "pilgrim"})
                peddler = world._upsert_npc(conn, {"name": "Lamb", "role": "peddler",
                                                   "summary": "A peddler from another town hawks ribbons."})
                conn.commit()
        rows = {r["id"]: r for r in _rows("SELECT * FROM npcs WHERE id IN (?, ?)", pilgrim, peddler)}
        # A stranger the prose names is an outsider the engine makes with a registry name (census run 9, U1),
        # never the model's name.
        self.assertEqual(rows[pilgrim]["cast_id"], "")
        self.assertEqual(int(rows[pilgrim]["outsider"]), 1)
        self.assertEqual(rows[pilgrim]["role"], "pilgrim")
        self.assertEqual(int(rows[peddler]["outsider"]), 1)
        self.assertEqual(rows[peddler]["role"], "peddler")
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE name IN ('Odo', 'Lamb')"), 0)

    def test_f_a_trade_nobody_has_binds_someone_in_view_and_the_prose_keeps_its_word(self):
        _set_clock(12 * 60)
        narration = ("A man in a flying coat calls himself an airship pilot. He tips his cap to you. "
                     "\"Name's Bertram,\" he says.")
        with _census_on(), _notes() as notes:
            _play("I look around.", narration, npcs=[{"name": "Bertram Vole", "role": "airship pilot"}])
        bound = [n[2] for n in notes if n[:2] == ("census", "figure_bound")]
        self.assertEqual(bound[0]["rule"], "f", bound)
        self.assertEqual(bound[0]["person_sex"], "male")
        differs = [n[2] for n in notes if n[:2] == ("census", "bound_trade_differs")]
        self.assertTrue(differs, notes)
        told = _scalar("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")
        self.assertIn("airship pilot", told, "the trade the prose gave is not rewritten")
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE name = 'Bertram Vole'"), 0)

    def test_a_name_that_is_a_census_persons_own_binds_to_them(self):
        _set_clock(12 * 60)
        with _census_on(), _turn("The street is busy.") as conn:
            _handed, view = _in_view(conn)
            target = view[-1]
            got = _bind(conn, name=target["name"], role="", source="npc_op")
            self.assertEqual(_person_of(conn, got["bound"])["id"], target["id"])
            self.assertTrue(got["rule"].startswith("name"))


class SexAndAge(unittest.TestCase):
    def setUp(self):
        _base_game()

    def test_a_man_the_prose_shows_is_never_bound_to_a_woman(self):
        """Census run 2, T5: "a middle-aged man in a well-worn leather apron ... "I'm Cuthbert Dale."" was bound
        to Albreda Butler, a woman, a porter."""
        narration = ("The street is quiet at this early hour, the only other person around a middle-aged man in a "
                     "well-worn leather apron.\n\n\"Good mornin' to you,\" he calls over, looking up from his work. "
                     "\"I'm Cuthbert Dale. Who might you be askin'?\"")
        _at_tavern_door(8 * 60 + 22)
        with _census_on(), _turn(narration, "Good morning to you. I'm Wren.") as conn:
            with _notes() as notes:
                got = _bind(conn, name="Cuthbert Dale", role="", source="shell")
            person = _person_of(conn, got["bound"])
        self.assertEqual(person["sex"], "male")
        self.assertIn(person["age_band"], ("adult", "older"), "middle-aged")
        bound = [n[2] for n in notes if n[:2] == ("census", "figure_bound")][0]
        self.assertEqual(bound["sex"], "male")

    def test_the_sex_from_pronouns_alone_and_unknown_binds_anyone(self):
        from app import census_play

        _set_clock(12 * 60)
        with _census_on(), _turn("The street is busy.") as conn:
            handed, view = _in_view(conn)
            # A trade only women hold here, in view.
            trades: dict[str, set[str]] = {}
            for p in handed + view:
                if str(p.get("trade") or "").strip() and " " not in p["trade"]:
                    trades.setdefault(p["trade"], set()).add(p["sex"])
            trade = next(t for t, sexes in trades.items() if sexes == {"female"})
            census_play.set_turn_text(f"Garrick the {trade} waves. He grins at you.", "")
            got = _bind(conn, name="Garrick", role=trade, source="npc_op")
            if got and got.get("bound"):
                self.assertEqual(_person_of(conn, got["bound"])["sex"], "male")
            census_play.set_turn_text(f"Wenna the {trade} waves at you.", "")
            again = _bind(conn, name="Wenna", role=trade, source="npc_op")
            self.assertEqual(_person_of(conn, again["bound"])["trade"], trade, "unknown sex: anyone of the trade")

    def test_an_old_woman_is_an_older_woman(self):
        _set_clock(12 * 60)
        with _census_on(), _turn("An old woman sits on a step, shelling peas.") as conn:
            got = _bind(conn, kind="woman", summary="An old woman sits on a step, shelling peas.", source="shell")
            person = _person_of(conn, got["bound"])
        self.assertEqual((person["sex"], person["age_band"]), ("female", "older"))

    def test_two_figures_in_one_turn_are_two_people(self):
        _set_clock(12 * 60)
        narration = ("Tom Reed and Hal Reed, two carters, argue over the road. Tom Reed spits; Hal Reed shrugs and "
                     "says, \"Suit yourself.\"")
        with _census_on(), _notes() as notes:
            _play("I watch the carters.", narration,
                  npcs=[{"name": "Tom Reed", "role": "carter"}, {"name": "Hal Reed", "role": "carter"}])
        bound = [n[2]["person"] for n in notes if n[:2] == ("census", "figure_bound")]
        self.assertEqual(len(bound), 2, notes)
        self.assertNotEqual(bound[0], bound[1])


class TheSameFigure(unittest.TestCase):
    def setUp(self):
        _base_game()

    def test_the_stocky_man_of_one_turn_is_the_same_person_later(self):
        """Census run 2, T0 and T4: "A stocky man with graying hair steps out of the shadows" at the opening, and
        "a stocky man with graying hair approaches from down the street" four turns on."""
        first_seen = "A stocky man with graying hair steps out of the shadows from behind Fowler and Daughters."
        _at_tavern_door(8 * 60)
        people = []
        with _census_on():
            for minute, narration, line in (
                (8 * 60, first_seen + " \"Morning,\" he says with a nod.", ""),
                (8 * 60 + 6, "As you look around, a stocky man with graying hair approaches. He walks with a limp.",
                 "I ask the stocky man with graying hair who keeps the tavern."),
                (8 * 60 + 12, "A dog barks somewhere. The street is quiet.", "I wait."),
                (8 * 60 + 17, "The stocky man with graying hair shrugs. \"Couldn't say,\" he mutters.",
                 "Thanks. Do you know when it opens?"),
            ):
                _set_clock(minute)
                with _turn(narration, line) as conn:
                    if "stocky" in narration:
                        sentence = next(s for s in narration.split(". ") if "stocky" in s)
                        got = _bind(conn, kind="man", summary=sentence, source="shell")
                        people.append(_person_of(conn, got["bound"])["id"])
        self.assertEqual(len(people), 3)
        self.assertEqual(len(set(people)), 1, people)

    def test_a_name_the_model_gave_is_the_same_person_next_turn(self):
        """Census run 2, T6: "NPC_NEW: Cuthbert" after "Cuthbert Dale" the turn before was refused as 'the figure'."""
        _at_tavern_door(8 * 60 + 22)
        with _census_on():
            with _turn("A middle-aged man in a leather apron waves. \"I'm Cuthbert Dale,\" he says.") as conn:
                first = _bind(conn, name="Cuthbert Dale", source="npc_op")
            _set_clock(8 * 60 + 28)
            with _turn("Cuthbert chuckles softly.") as conn:
                again = _bind(conn, name="Cuthbert", source="npc_op")
        self.assertEqual(again["bound"], first["bound"])
        self.assertEqual(again["rule"], "memory")

    def test_figures_are_forgotten_after_the_player_is_away_a_few_turns(self):
        from app import census_play
        from app.db import connect

        _at_tavern_door(8 * 60)
        with _census_on():
            with _turn("A stocky man waves. He grins.") as conn:
                _bind(conn, kind="man", summary="A stocky man waves.", source="shell")
                place = census_play.figure_place(census_play.spot_of(conn))
            with connect().closing() as conn:
                self.assertIn(place, census_play.load_figures(conn)["places"])
                turn = census_play._turn_now(conn)
                census_play.forget_figures(conn, None, turn + census_play.FIGURES_FORGET_TURNS + 1)
                self.assertNotIn(place, census_play.load_figures(conn)["places"])

    def test_a_rewind_takes_the_figure_memory_back(self):
        from app import census_play, world
        from app.db import connect

        _set_clock(12 * 60)
        with _census_on():
            _play("I look around.", "A man in a flying coat says he is an airship pilot. He grins.",
                  npcs=[{"name": "Bertram Vole", "role": "airship pilot"}])
            with connect().closing() as conn:
                self.assertTrue(census_play.load_figures(conn)["places"])
            world.rewind_last_turn()
        self.assertIsNone(_scalar("SELECT value FROM settings WHERE key = ?", census_play.FIGURES_KEY))


class HandedNextTurn(unittest.TestCase):
    def setUp(self):
        _base_game()

    def test_the_bound_person_is_handed_next_turn_with_the_name_not_known(self):
        from app import prompts

        _set_clock(12 * 60)
        with _census_on(), _notes() as notes:
            _play("I look around.", "A man in a flying coat says he is an airship pilot. He grins.",
                  npcs=[{"name": "Bertram Vole", "role": "airship pilot"}])
            person = [n[2]["person"] for n in notes if n[:2] == ("census", "figure_bound")][0]
            _set_clock(12 * 60 + 10)
            seen: dict = {}
            _play("I ask the pilot where he flew from.", "The pilot laughs.", seen=seen)
        view = prompts._place_view(seen["context"]) or {}
        people = {p.get("name"): p for p in view.get("people") or []}
        self.assertIn(person, people)
        self.assertIs(people[person].get("name_known"), False)


class KeeperAtHand(unittest.TestCase):
    def setUp(self):
        _base_game()

    def test_inside_an_open_shop_its_keeper_is_handed_though_their_day_has_them_out(self):
        from app import census_play, day_plan, town_moves as tm
        from app.db import connect
        from app.tile_world import get_map

        _set_clock(12 * 60)
        with _census_on(), connect().closing() as conn:
            spot = census_play.spot_of(conn)
            tile = census_play._tile_map(conn, spot)
            n = next(n for n in sorted(tile.venue_plots) if tile.kind.get(n) == "general_store" and tile.open_at(n, 12 * 60)
                     and any(p.get("role") == "keeper" for p in _plot_folk(n)))
            ref = f"{spot['city_id']}.1.1.{n}"
            tm.arrive_at_plot(conn, ref)
            venue = tm.realize_plot(conn, get_map(None, conn=conn), ref)
            tm.mark_inside(conn, ref)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (venue,))
            conn.commit()
            keeper = next(p for p in _plot_folk(n) if p.get("role") == "keeper" and int(p["workplace"]) == n)
            with mock.patch.object(day_plan, "who_is_at", return_value=[]):
                census_play.seat_turn(conn)
            conn.commit()
            seated = [r[0] for r in conn.execute("SELECT cast_id FROM npcs WHERE location_id = ?", (venue,))]
        self.assertIn(keeper["id"], seated)

    def test_the_shop_the_story_walked_the_player_to_has_its_keeper_at_hand_next_turn(self):
        """Census run 2, T7: "you soon come across Larkby Pawn Shop, its open doors and lit windows ... The
        pawnbroker, Albreda Butler [[A]], steps out" while the save kept the player at the tavern's door (seven
        tiles off, past the 40 m view): only Albreda, a porter of that shop held with the player, was handed."""
        from app import census_play, prompts, world
        from app.db import connect

        _at_tavern_door(8 * 60 + 34)
        narration = ("You thank Cuthbert and decide to look for a bakery or general store while you wait. Heading "
                     "towards the sound of commerce, you soon come across Larkby Pawn Shop, its open doors and lit "
                     "windows a welcoming sight at this hour.")
        line = "Thanks, Cuthbert. I'll head to the nearest bakery or general store while I wait."
        with _census_on():
            # The turn as the run had it: the model's LOC_NEW files the shop under the town
            # (a plot of its kind), the player is not moved ("travel_unresolved").
            with _turn(narration, line) as conn:
                town = _here()
                world._upsert_location(conn, "Larkby Pawn Shop", "A pawn shop.", parent_id=town, kind="general_store")
            self.assertEqual(_here(), town, "the player stayed at the tavern's door")
            row = _rows("SELECT * FROM locations WHERE name = 'Larkby Pawn Shop'")[0]
            self.assertTrue(row["plot_id"], "the story's shop takes a plot of the grid")
            n = int(row["plot_id"].rsplit(".", 1)[1])
            keeper = next(p for p in _plot_folk(n) if p.get("role") == "keeper" and int(p["workplace"]) == n)
            with connect().closing() as conn:
                spot = census_play.spot_of(conn)
                tile = census_play._tile_map(conn, spot)
                far = census_play._cheb(tile, census_play._centre(tile, spot, None), tile.front.get(n))
            _set_clock(8 * 60 + 49)
            seen: dict = {}
            _play("Good morrow. Do you sell bread here?", "The shop is quiet.", seen=seen)
        names = [p.get("name") for p in (prompts._place_view(seen["context"]) or {}).get("people") or []]
        self.assertIn(keeper["name"], names, f"the shop's door is {far} tiles off")


# Census run 3 (Hermes 8B, the same game: Thornhallow on forest_march 4242), the recorded prose.
RUN3_OPENING = ("You stand in the Copper Market ward of Thornhallow, a border town. The market street bustles with "
                "morning business. Several other townsfolk are out and about - a tinker paces along the side street "
                "to your left, two porters argue with each other as they haul a crate toward the market square, and "
                "a bailiff on watch nods solemnly in your direction.")
RUN3_T1 = ("Lapo Darcy [[J]] looks you over with a practiced eye before answering.\n\nAs he talks, other people stir "
           "at their jobs: Sabine Botfield [[I]] greets a customer with a cheery \"morning!\" from her cart, while "
           "Amabilia Draper [[A]] slides fresh loaves into the Cropper's Bakery oven. At Hazelrigg's Forge, Efa "
           "Knight [[B]] is already hammering away at a new blade.")
RUN3_T2_LINE = ("\"Pleased to meet you, Lapo. Do you know the woman selling from the cart over there? What can you "
                "tell me about her?\"")
RUN3_T2 = (RUN3_T2_LINE + " you ask.\nLapo regards you appraisingly. \"Ah, that would be Elara. She's a wandering "
           "herb-woman, but I hear she's more than meets the eye. Dealing in potions and poisons as well as herbs.\" "
           "He leans closer.\nSabine Botfield overhears Lapo's warning with a smirk. \"Oh come now, Lapo.\" She gives "
           "Elara's cart an amused glance.")
RUN3_T4 = ("Entering the warm light of the bakery, you find it filled with the rich aromas of breads and pastries. The "
           "counter is staffed by an older woman in a white apron, her grey hair tied back.\n\n\"Good morrow,\" she "
           "says with a smile. \"What can I get for you?\"")
BAKERY = 1265  # Cropper's Bakery's plot in the run (C45.1.1.1265): Amabilia Draper keeps it, Austin Truelove its oven hand


def _street_turns_to_t2() -> None:
    """The run's opening and T1 on the start street: the tinker and the bailiff bound, the prose's words kept."""
    _set_clock(8 * 60)
    with _turn(RUN3_OPENING) as conn:
        _bind(conn, role="tinker", kind="tinker", source="shell")
        _bind(conn, role="bailiff", kind="bailiff", source="shell")
    _set_clock(8 * 60 + 6)
    with _turn(RUN3_T1, "I look around the street, then nod to the bailiff on watch."):
        pass
    _set_clock(8 * 60 + 12)


def _inside_bakery() -> None:
    from app import census_play, town_moves as tm
    from app.db import connect
    from app.tile_world import get_map

    with connect().closing() as conn:
        spot = census_play.spot_of(conn)
        ref = f"{spot['city_id']}.1.1.{BAKERY}"
        tm.arrive_at_plot(conn, ref)
        venue = tm.realize_plot(conn, get_map(None, conn=conn), ref)
        tm.mark_inside(conn, ref)
        conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (venue,))
        conn.commit()


class WhoTheSceneMeans(unittest.TestCase):
    """Census run 3, T2 and T4: a figure is who the scene already has, by its words and the venue's counter."""

    def setUp(self):
        _base_game()

    def test_the_woman_selling_from_the_cart_is_the_tinker_at_her_cart(self):
        """Census run 3, T2: "Do you know the woman selling from the cart over there?" ... "Ah, that would be Elara.
        She's a wandering herb-woman" (NPC_NEW Elara, wandering herb-woman) was bound to Amabilia Draper, the baker
        in her bakery (rung f), and the bailiff was made to call the baker a poisoner. T1's prose had Sabine
        Botfield, the tinker, "greets a customer ... from her cart"."""
        with _census_on():
            _street_turns_to_t2()
            with _turn(RUN3_T2, RUN3_T2_LINE) as conn, _notes() as notes:
                got = _bind(conn, name="Elara", role="wandering herb-woman", source="npc_op")
                person = _person_of(conn, got["bound"])
        self.assertEqual((person["name"], person["trade"]), ("Sabine Botfield", "tinker"), notes)
        self.assertEqual(got["rule"], "a")
        bound = [n[2] for n in notes if n[:2] == ("census", "figure_bound")][0]
        self.assertIn("cart", bound["pointer"])

    def test_rung_f_never_makes_a_handed_baker_a_herb_woman(self):
        """Census run 3, T2, with nothing pointing at anyone: the only woman in view is the baker working in her
        bakery. The figure is refused and noted rather than the baker rewritten; someone in view with no trade of
        her own is taken first when there is one."""
        from app import census, census_play

        with _census_on():
            _set_clock(8 * 60)
            with _turn("The street is busy.") as conn:
                handed, _view = _in_view(conn)
                baker = next(p for p in handed if p.get("trade") == "baker")
                spot = census_play.spot_of(conn)
                plain = next(p for p in census.people_of_tile(conn, spot["city_id"], spot["cx"], spot["cy"])
                             if p["sex"] == "female" and p["age_band"] == "adult" and not str(p.get("trade") or "")
                             and p["id"] not in {h["id"] for h in handed})
                census_play.set_turn_text("\"Ah, that would be Elara. She's a wandering herb-woman.\"", "")
                with mock.patch.object(census_play, "_handed_people", return_value=[baker]), \
                        mock.patch.object(census_play, "people_at", return_value=[]), \
                        mock.patch.object(census_play, "passing_near", return_value=[]), \
                        mock.patch.object(census_play, "_street_trade", return_value=([], [])), _notes() as notes:
                    refused = _bind(conn, name="Elara", role="wandering herb-woman", source="npc_op")
                self.assertIn("refused", refused, notes)
                note = [n[2] for n in notes if n[:2] == ("census", "figure_refused")][0]
                self.assertIn("Amabilia Draper (baker)", note["contradicted"])
                self.assertFalse([n for n in notes if n[:2] == ("census", "figure_bound")])
                with mock.patch.object(census_play, "_handed_people", return_value=[baker]), \
                        mock.patch.object(census_play, "people_at", return_value=[plain]), \
                        mock.patch.object(census_play, "passing_near", return_value=[]), \
                        mock.patch.object(census_play, "_street_trade", return_value=([], [])):
                    got = _bind(conn, name="Elara", role="wandering herb-woman", source="npc_op")
                self.assertEqual((got["rule"], _person_of(conn, got["bound"])["id"]), ("f", plain["id"]))

    def test_the_bakery_counter_woman_is_the_baker(self):
        """Census run 3, T4, in Cropper's Bakery: "The counter is staffed by an older woman in a white apron" with
        NPC_NEW "Petronel, cook" was bound to Orenge Bouchard, the keeper of a tavern down the street (rung d),
        while the bakery's keeper, held with the player since T2's bad bind, was left out."""
        from app import day_plan

        for held in (False, True):
            with self.subTest(held=held):
                _base_game()
                _set_clock(8 * 60 + 20)
                _inside_bakery()
                if held:
                    from app.db import connect

                    keeper = next(p for p in _plot_folk(BAKERY) if p.get("role") == "keeper")
                    with connect().closing() as conn:
                        day_plan.mark_elsewhere(conn, keeper["id"], "with the player at 1", until=9 * 60)
                        conn.commit()
                with _census_on(), _turn(RUN3_T4, "I head to Cropper's Bakery and step inside.") as conn:
                    got = _bind(conn, name="Petronel", role="cook", sex="female", source="npc_op")
                    person = _person_of(conn, got["bound"])
                self.assertEqual((person["name"], person["trade"], int(person["workplace"])),
                                 ("Amabilia Draper", "baker", BAKERY))
                self.assertEqual(got["rule"], "v")

    def test_a_customer_who_walks_in_may_come_from_elsewhere(self):
        _set_clock(8 * 60 + 20)
        _inside_bakery()
        narration = ("The door swings open and a woman walks in, a cook from down the street by her floury sleeves. "
                     "She asks for two loaves.")
        with _census_on(), _turn(narration, "I wait.") as conn:
            got = _bind(conn, role="cook", kind="woman", sex="female", source="npc_op",
                        summary="A woman walks in, a cook from down the street.")
            person = _person_of(conn, got["bound"])
        self.assertNotEqual(int(person["workplace"] if person["workplace"] is not None else -1), BAKERY)
        self.assertIn(got["rule"], ("d", "d_tile"))
        self.assertEqual(person["sex"], "female")

    def test_the_trade_families(self):
        from app import census_play as cp

        self.assertEqual(cp.trade_families(cp._words("tavern keeper")), {"barkeep"})
        self.assertIn("seller", cp.trade_families(cp._words("wandering herb-woman")))
        self.assertIn("healer", cp.trade_families(cp._words("wandering herb-woman")))
        for a, b in (("tinker", "rag seller"), ("hawker", "tinker"), ("cook", "baker"), ("cook", "oven hand"),
                     ("barkeep", "tavern keeper"), ("server", "tavern keeper"), ("bailiff", "guard"),
                     ("herbalist", "apothecary"), ("carter", "porter")):
            self.assertTrue(cp._trade_fits({"trade": b}, cp._words(a), set(), ""), (a, b))
            self.assertFalse(cp._trade_fits({"trade": b}, cp._words(a), set(), "", family=False), (a, b))
        for a, b in (("cook", "smith"), ("wandering herb", "baker"), ("bailiff", "tinker")):
            self.assertFalse(cp._trade_fits({"trade": b}, cp._words(a), set(), ""), (a, b))
        fig = {"words": cp._words("wandering herb")}
        self.assertTrue(cp._contradicts({"trade": "baker"}, fig, set(), "bakery"))
        self.assertFalse(cp._contradicts({"trade": "tinker"}, fig, set(), ""))
        self.assertFalse(cp._contradicts({"trade": ""}, fig, set(), ""), "a resident with no trade may be anyone")
        self.assertFalse(cp._contradicts({"trade": "baker"}, {"words": cp._words("airship pilot")}, set(), "bakery"))


RUN5_T23_LINE = "Thanks, Efa. I walk down Crooked Badger Street to the Red Thimble Tavern and go inside."
RUN5_T23 = ("You approach the closed doors of the Red Thimble Tavern. Its sign creaks gently in the breeze.\n\n"
            "Efa Knight [[B]] calls out to you from her forge a few steps away. \"Good luck at the tavern, mage's "
            "apprentice! If you need any smithing done while you're here, I can get it done right.\"\n\n"
            "They open easily under your touch and swing wide. The dim interior is warm and fragrant with the smell "
            "of bread from Cropper's Bakery [[L2]] next door.\n\n"
            "A man in a long coat stands up from a chair by the doorway as you enter. \"Welcome to Thornhallow,\" he "
            "says. \"I'm Paulin Hulme, the knife grinder.\"\n\n"
            "You thank him and step inside further. The tavern is mostly empty at this hour. A few patrons sit at "
            "tables nursing tankards, their conversation low. A barmaid with a flour-dusted apron leans over the "
            "counter to take your order.\n\n"
            "The door man behind you closes it firmly as he follows you in. \"I don't think we've met,\" he says, "
            "extending a hand. \"I'm Swein Courtenay, the water carrier. I'll be here through dawn if you need "
            "anything.\"\n\n"
            "You shake his hand and continue into the tavern proper. The barmaid greets you warmly, asking what "
            "you'd like to drink.")


class VenueRoleAtTheDoor(unittest.TestCase):
    """Census run 5, T23 (trace 000024): at the closed door of the Red Thimble Tavern, 10:40 on day one, with the
    smith Efa Knight handed beside the player, the op's "familiar keeper" (named Nell, she) was bound by rung a to
    Efa (her census role is "keeper"), and the alias then gave the smith Nell's lines."""

    def setUp(self):
        _base_game()

    def _at_the_tavern_door(self) -> tuple[dict, int]:
        from app import census, census_play, town_grid as tg, town_moves as tm
        from app.db import connect
        from app.tile_world import get_map

        with connect().closing() as conn:
            pos = tm.get_position(conn)
            town = tg.stored_cell(conn, get_map(None, conn=conn), int(pos["cx"]), int(pos["cy"]))
            plot = next(p for p in town["plots"] if p.get("name") == "Red Thimble Tavern")
            assert tm.arrive_at_plot(conn, str(plot["id"])) is not None
            settle = conn.execute("SELECT id FROM locations WHERE COALESCE(city_id, '') != '' AND COALESCE(kind, '') = '' "
                                  "AND COALESCE(parent_id, 0) = 0 ORDER BY id LIMIT 1").fetchone()
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (int(settle[0]),))
            spot = census_play.spot_of(conn)
            smith = next(p for p in census.people_of_tile(conn, spot["city_id"], spot["cx"], spot["cy"])
                         if p["name"] == "Efa Knight")
            conn.commit()
        _set_clock(10 * 60 + 40)
        return smith, int(str(plot["id"]).rsplit(".", 1)[1])

    @staticmethod
    def _hand(conn, smith: dict) -> None:
        """The smith stands with the player, handed to the narrator (the run's T22 talk went on at the door)."""
        from app import census_play

        if smith["id"] not in {p["id"] for p in census_play._handed_people(conn, _here())}:
            census_play.seat(conn, smith, _here())
        assert smith["id"] in {p["id"] for p in census_play._handed_people(conn, _here())}

    def test_a_keeper_of_other_work_is_not_the_smith_whose_role_is_keeper(self):
        from app import census_play

        smith, tavern = self._at_the_tavern_door()
        self.assertEqual((smith["trade"], smith["role"], smith["sex"]), ("smith", "keeper", "female"))
        with _census_on(), _turn(RUN5_T23, RUN5_T23_LINE) as conn, _notes() as notes:
            self._hand(conn, smith)
            got = _bind(conn, name="Nell", role="familiar keeper", sex="female", source="npc_op")
            barmaid = _bind(conn, role="barmaid", kind="barmaid", sex="female", source="shell")
            bound = _person_of(conn, got["bound"])["id"] if got and got.get("bound") else None
            server = _person_of(conn, barmaid["bound"])
        self.assertNotEqual(bound, smith["id"], notes)
        self.assertEqual(barmaid["rule"], "v", notes)
        self.assertEqual(int(server["workplace"]), tavern, "the barmaid at the counter works at this tavern")

    def test_a_venue_role_at_the_door_is_the_venues_own(self):
        """The same door: "the innkeeper" (a venue role of the tavern's work) is the tavern's keeper or staff, at
        its door as inside; a role word alone never makes the handed smith a keeper of other work."""
        from app import census_play

        smith, tavern = self._at_the_tavern_door()
        narration = ("You approach the closed doors of the Red Thimble Tavern. The innkeeper catches sight of you "
                     "and approaches.")
        with _census_on(), _turn(narration, RUN5_T23_LINE) as conn, _notes() as notes:
            self._hand(conn, smith)
            got = _bind(conn, role="innkeeper", kind="innkeeper", source="shell")
            person = _person_of(conn, got["bound"])
        self.assertEqual(got["rule"], "v", notes)
        self.assertEqual(int(person["workplace"]), tavern)
        self.assertTrue(census_play.shares_work({"keeper"}, ["keeper"]), "a bare 'keeper' is any keeper")
        self.assertFalse(census_play.shares_work({"smith", "keeper"}, ["familiar", "keeper"]))
        self.assertTrue(census_play.shares_work({"tavern", "keeper"}, ["tavern", "keeper"]))


class LockedPronounsInProse(unittest.TestCase):
    def setUp(self):
        _base_game()

    def test_he_for_a_census_woman_is_mended_where_she_is_alone_in_the_sentence(self):
        """Census run 3, T8: "Orenge Bouchard [[M]], the tavern keeper from Fowler and Daughters, waving at you as he
        jogs over. He's got a big smile on his face" for Orenge, she in the census and the save. The pin flip
        was refused in the save (identity_refused, kept she, given he) but the prose kept "he"."""
        from app import census_play
        from app.db import connect

        _set_clock(8 * 60 + 40)
        orenge = next(p for p in _plot_folk(1269) if p.get("role") == "keeper")
        self.assertEqual((orenge["name"], orenge["sex"]), ("Orenge Bouchard", "female"))
        with _census_on():
            with connect().closing() as conn:
                census_play.seat_turn(conn)
                census_play.seat(conn, orenge, _here())
                conn.commit()
            narration = ("\"Ahoy there!\" calls out a friendly voice from around the corner.\n\nYou turn to see Orenge "
                         "Bouchard, the tavern keeper from Fowler and Daughters, waving at you as he jogs over. He's got "
                         "a big smile on his face despite the early hour. \"Been out for an early run,\" says Orenge, "
                         "wiping sweat from his brow with one arm.\n\nOrenge waves to Amabilia Draper as he passes "
                         "the bakery.")
            with _notes() as notes:
                _play("I step out and look for Lapo to greet him again.", narration)
        told = _scalar("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")
        self.assertIn("waving at you as she jogs over", told)
        self.assertIn("She's got a big smile on her face", told)
        self.assertIn("wiping sweat from her brow", told)
        self.assertIn("as he passes the bakery", told, "two people in the sentence: left as written")
        self.assertEqual(_scalar("SELECT pronouns FROM npcs WHERE name = 'Orenge Bouchard'"), "she")
        self.assertFalse([n for n in notes if n[1] == "pronoun_pin_flipped_to_prose"], notes)
        fixed = [n[2] for n in notes if n[:2] == ("census", "pronouns_fixed")]
        self.assertEqual(len(fixed), 3, fixed)
        self.assertTrue([n for n in notes if n[:2] == ("census", "pronouns_left")], notes)


def _seat_here(*names: str) -> dict[str, dict]:
    """The named census people seated at the player's place, as the run had them."""
    from app import census, census_play
    from app.db import connect

    out: dict[str, dict] = {}
    here = _here()
    with connect().closing() as conn:
        census_play.seat_turn(conn)
        spot = census_play.spot_of(conn)
        folk = census.people_of_tile(conn, spot["city_id"], spot["cx"], spot["cy"])
        for name in names:
            person = next(p for p in folk if p["name"] == name)
            npc_id = census_play.seat(conn, person, here)
            out[name] = dict(conn.execute("SELECT * FROM npcs WHERE id = ?", (int(npc_id),)).fetchone())
        conn.commit()
    return out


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


# Census run 4 (Hermes 8B, the same game), the recorded prose and lines.
RUN4_T7_LINE = "Thank you, Amabilia. Tell me, what do you think of Efa Knight, the smith at Hazelrigg's Forge?"
RUN4_T7 = ("Amabilia pauses, considering your question. She wipes her hands on her apron before answering.\n\n"
           "\"Efa? The smith? He's quite skilled, though a bit rough around the edges. I've seen his work; he's "
           "talented with metal. But... well, he can be stubborn and blunt at times.\"")
RUN4_T8_LINE = ("I say goodbye to Amabilia and step back out onto the street, looking for the smith. Efa, hello "
                "again!")
RUN4_T8 = ("You say goodbye to Amabilia and step out onto the street, looking for Efa. \"Efa,\" you greet him "
           "again, as he works at his anvil.\n\n\"Ah! Welcome!\" Efa says with a grin. He sets aside the hammer in "
           "his hand. \"What bringeth thee hither today?\"")
RUN4_T6_LINE = "I'm Wren, a hedge-mage's apprentice. I'd like to buy one bread roll. I hand over 2 copper."


class LockedPronounsInSpeech(unittest.TestCase):
    """Census run 4: Efa Knight is "she"; the narration pass read no speech and no "you" sentence."""

    def setUp(self):
        _base_game()

    def test_speech_about_a_locked_person_and_a_greeting_to_her_are_mended(self):
        """Census run 4, T7: the baker on Efa, "Efa? The smith? He's quite skilled ... I've seen his work; he's
        talented ... he can be stubborn"; T8: "\\"Efa,\\" you greet him again, as he works at his anvil." (left)
        while "He sets aside the hammer in his hand." was mended."""
        _set_clock(8 * 60 + 37)
        _inside_bakery()
        with _census_on():
            seated = _seat_here("Amabilia Draper", "Efa Knight")
            self.assertEqual(seated["Efa Knight"]["pronouns"], "she")
            _learn("Amabilia Draper", "Efa Knight")
            with _notes() as notes:
                _play(RUN4_T7_LINE, RUN4_T7)
            told = _scalar("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")
            self.assertIn("She's quite skilled", told)
            self.assertIn("I've seen her work; she's talented with metal", told)
            self.assertIn("she can be stubborn", told)
            self.assertIn("She wipes her hands on her apron", told)
            fixed = [n[2] for n in notes if n[:2] == ("census", "pronouns_fixed")]
            self.assertEqual(len(fixed), 3, fixed)
            _set_clock(8 * 60 + 43)
            _play(RUN4_T8_LINE, RUN4_T8)
        told = _scalar("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")
        self.assertIn("\"Efa,\" you greet her again, as she works at her anvil.", told)
        self.assertIn("She sets aside the hammer in her hand.", told)

    def test_two_candidates_or_a_possible_speaker_are_left(self):
        from app import prose_state

        cast = [{"names": ["Efa Knight", "Efa"], "key": "she", "census": True, "role": "smith"}]
        for text in ("\"Efa? Ask Hal, he knows him better than I do.\"",
                     "\"Efa,\" you call, and the man beside her turns his head.",
                     "Efa Knight says, \"Efa is my name, and he is my brother.\""):
            out, fixes = prose_state.repair_pinned_pronouns(text, cast, others=["Hal Brenner", "Hal"])
            self.assertEqual((out, fixes), (text, []))
        # Not a census person (switch off): speech is not read, as before.
        plain = [{"names": ["Efa Knight", "Efa"], "key": "she", "role": "smith"}]
        text = "\"Efa? The smith? He's quite skilled.\""
        self.assertEqual(prose_state.repair_pinned_pronouns(text, plain), (text, []))


class LeavingAVenue(unittest.TestCase):
    """Census run 4, T8: the line and the prose stepped out of Cropper's Bakery; the save kept the player inside
    and T9 was told in the bakery."""

    def setUp(self):
        _base_game()

    def test_the_line_is_read_as_the_players_way_out(self):
        """The "say goodbye to Amabilia" took "to" for a message ("tell Nell to ...") and blanked the step out."""
        from app import world

        acts = world._line_acts(RUN4_T8_LINE)[1]
        self.assertIn("step back out onto the street", acts)
        self.assertEqual(world.venue_move_intent(world._travel_scoring_text(acts)), "exit")
        # A message is still a message: "ask Rafe to step outside" is Rafe's step.
        self.assertNotIn("step outside", world._line_acts("I ask Rafe to step outside with me.")[1])

    def test_looking_for_a_trade_is_no_walk_there_but_going_to_it_is(self):
        """T8's "looking for the smith" planned a walk to a forge that was then held as untied (no move at all);
        a line that goes to the trade's place still walks there."""
        from app import town_moves as tm
        from app.db import connect

        _set_clock(8 * 60 + 43)
        _inside_bakery()
        with connect().closing() as conn:
            plan = tm.plan_turn(conn, RUN4_T8_LINE)["plan"]
            self.assertEqual((plan["kind"], plan["rule"]), ("exit", "town_exit"))
            plan = tm.plan_turn(conn, "I step out of the bakery to the smithy.")["plan"]
            self.assertEqual(plan["kind"], "walk")

    def test_saying_goodbye_and_stepping_out_moves_the_player_to_the_street(self):
        for on in (True, False):
            with self.subTest(census=on):
                _base_game()
                _set_clock(8 * 60 + 43)
                _inside_bakery()
                bakery = _here()
                parent = int(_scalar("SELECT parent_id FROM locations WHERE id = ?", bakery) or 0)
                self.assertTrue(parent)
                env = {"AI_RPG_CENSUS": "on"} if on else {}
                with mock.patch.dict(os.environ, env):
                    if on:
                        _seat_here("Amabilia Draper")
                        _learn("Amabilia Draper", "Efa Knight")
                    _play(RUN4_T8_LINE, RUN4_T8)
                self.assertEqual(_here(), parent, "out of the bakery, onto its street")


class PayingInAVenue(unittest.TestCase):
    """Census run 4, T6 in Cropper's Bakery: the coins went to the oven hand, the conversation's newcomer, while
    the baker served the player."""

    def setUp(self):
        _base_game()

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None

    def _conversation(self, target: str, why: str) -> None:
        from app.db import connect

        here = _rows("SELECT code FROM locations WHERE id = ?", _here())[0]["code"]
        codes = [r["code"] for r in _rows("SELECT code FROM npcs WHERE location_id = ?", _here())]
        state = {"version": 1, "turn": 6, "location": here, "here": codes, "present": codes, "target": [target],
                 "group": False, "why": why, "revealed": codes if why == "revealed" else [], "last_speaker": "",
                 "partner": [], "chosen": False}
        with connect().closing() as conn:
            conn.execute("INSERT INTO settings (key, value) VALUES ('conversation', ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value", (json.dumps(state),))
            conn.commit()

    def _pay(self, why: str) -> tuple[dict, dict, list]:
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = lambda phase, prompt, max_tokens: "yes"
        clerk_scene.ASK_OVERRIDE[0] = lambda phase, prompt, max_tokens: "none" if "List" in prompt else "no"
        _set_clock(8 * 60 + 31)
        _inside_bakery()
        narration = ("You step up to the counter where Amabilia works, flour dusting her apron. \"Two copper, eh? "
                     "One fresh-baked roll then.\"")
        with _census_on(), mock.patch.dict(os.environ, {"AI_RPG_CLERK": "on"}):
            seated = _seat_here("Amabilia Draper", "Austin Truelove")
            from app import census_play
            from app.db import connect

            with connect().closing() as conn:
                # The run's keeper was pinned on the bakery when the player came in (T5).
                self.assertEqual(census_play.venue_keeper(conn, _here()), seated["Amabilia Draper"]["id"])
                conn.commit()
            self._conversation(seated["Austin Truelove"]["code"], why)
            with _notes() as notes:
                _play(RUN4_T6_LINE, narration)
        return seated["Amabilia Draper"], seated["Austin Truelove"], notes

    def test_a_payment_naming_nobody_goes_to_the_keeper_not_the_newcomer(self):
        keeper, hand, notes = self._pay("revealed")
        self.assertEqual(_scalar("SELECT keeper_npc_id FROM locations WHERE id = ?", _here()), keeper["id"])
        paid = _scalar("SELECT content FROM journal WHERE kind = 'trade' ORDER BY id DESC LIMIT 1")
        self.assertEqual(paid, "Paid 2 copper to Amabilia Draper.", notes)
        applied = [n[2]["applied"] for n in notes if n[:2] == ("clerk", "clerk_applied")]
        self.assertEqual((applied[0]["npc_purse"], applied[0]["purse_delta"]), ({keeper["id"]: 2}, -2))
        self.assertTrue([n for n in notes if n[:2] == ("clerk", "clerk_payee_keeper")])

    def test_the_one_the_player_speaks_with_keeps_the_payment(self):
        _keeper, hand, _notes_ = self._pay("last_speaker")
        paid = _scalar("SELECT content FROM journal WHERE kind = 'trade' ORDER BY id DESC LIMIT 1")
        self.assertEqual(paid, "Paid 2 copper to Austin Truelove.")


class OneTownName(unittest.TestCase):
    """Census run 3: "Thornhallow [[L1]], inside Larkby [[L2]]": the setup's start name and the map's town name
    both reached the narrator, and the story used both."""

    def test_the_start_town_wears_the_setups_name_everywhere_it_is_read(self):
        from app import census_play, prompts, town_grid as tg, town_moves as tm
        from app.db import connect

        _base_game()
        towns = _rows("SELECT * FROM locations WHERE COALESCE(kind, '') = '' AND COALESCE(plot_id, '') = ''")
        self.assertEqual([(t["name"], t["city_id"], int(t["parent_id"] or 0)) for t in towns],
                         [("Thornhallow", "C45", 0)], "one row: the town itself, no start place filed inside it")
        self.assertEqual(_scalar("SELECT COUNT(*) FROM locations WHERE name LIKE '%Larkby%'"), 0)
        with _census_on(), connect().closing() as conn:
            chart = tm.world_chart(conn)
            city = tm.city_by_id(chart, "C45")
            self.assertEqual((city["name"], city["map_name"]), ("Thornhallow", "Larkby"))
            spot = census_play.spot_of(conn)
            self.assertEqual(spot["kind"], "street")
            town = tg.get_cell(conn, chart, spot["cx"], spot["cy"])
            names = [str(p.get("name") or "") for p in town["plots"]] + list(town["streets"])
            self.assertFalse([n for n in names if "Larkby" in n])
            self.assertTrue([n for n in names if "Thornhallow" in n], "the grid's '<Town> Bakery' names wear it")
            view = tg.town_view(conn, chart)
            self.assertEqual(view.get("name"), "Thornhallow")
        # The map's own record keeps its name, also when the map is saved again.
        from app.tile_world import _save_map_payload, get_map

        sql = "SELECT meta_json FROM world_maps WHERE id = (SELECT value FROM settings WHERE key = 'active_world_map_id')"
        before = json.loads(_scalar(sql))
        with _census_on():
            chart = get_map(None)
            shown = {c.get("id"): c for c in chart.get("settlements_meta") or []}
            self.assertEqual(shown["C45"]["name"], "Thornhallow")
            _save_map_payload(chart)
        meta = json.loads(_scalar(sql))
        stored = {c.get("id"): c for c in meta.get("cities") or []}
        self.assertEqual(stored["C45"]["name"], "Larkby")
        self.assertEqual(meta["cities"], before["cities"])
        self.assertEqual(meta["settlements_meta"], before["settlements_meta"])
        _set_clock(8 * 60)
        seen: dict = {}
        with _census_on():
            _play("I look around.", "The street is busy.", seen=seen)
        text = prompts.build_user_prompt(seen["context"], "I look around.")
        self.assertIn("Thornhallow", text)
        self.assertNotIn("Larkby", text)

    def test_the_census_is_the_same_with_and_without_the_start_name(self):
        """Naming the town changes no seeded thing: the same people, plots and ids."""
        import json as _json

        from app import census_play, day_plan, town_grid as tg, world
        from app.db import connect, init_db
        from api_bridge_playtest import roll_world_map

        _base_game()
        named = Path(os.environ["AI_RPG_DB"])
        os.environ["AI_RPG_DB"] = str(_TMP / "unnamed-start.db")
        tg.clear_caches()
        day_plan.clear_caches()
        init_db()
        setup = _json.loads((ROOT / "docs" / "showcase" / "thornhallow-setup.json").read_text(encoding="utf-8"))
        setup = roll_world_map(setup, MAP_PRESET, MAP_SEED)
        with _census_on(), _start_city_only(), mock.patch.object(census_play, "_name_start_town", return_value=False):
            world.start_playthrough(setup)
        plain = Path(os.environ["AI_RPG_DB"])
        self.assertEqual(_scalar("SELECT name FROM locations WHERE city_id = 'C45' AND COALESCE(parent_id, 0) = 0 "
                                 "AND COALESCE(kind, '') = ''"), "Larkby", "the map's name, as before")

        def dump(path: Path) -> tuple:
            import sqlite3

            conn = sqlite3.connect(str(path))
            try:
                people = conn.execute("SELECT * FROM cast ORDER BY id").fetchall()
                cells = conn.execute("SELECT cx, cy, city_id, gen_version, side, roads, segments, streets, plots "
                                     "FROM town_cells ORDER BY cx, cy").fetchall()
                tiles = conn.execute("SELECT * FROM cast_tiles ORDER BY city_id, cx, cy").fetchall()
            finally:
                conn.close()
            return people, cells, tiles

        a, b = dump(named), dump(plain)
        self.assertGreater(len(a[0]), 0)
        self.assertEqual(a[0], b[0], "the same people")
        self.assertEqual(a[1], b[1], "the same stored town cells: plots, ids and names as drawn")
        self.assertEqual(a[2], b[2], "the same tiles")

    def test_no_name_from_the_setup_keeps_the_maps_name(self):
        from app import census_play, town_moves as tm, world
        from app.db import connect

        _base_game()
        with _census_on(), connect().closing() as conn:
            conn.execute("UPDATE locations SET name = ?, city_id = '', settlement_size = '' WHERE id = 1",
                         (world._START_LOCATION_LAST_RESORT,))
            conn.execute("DELETE FROM settings WHERE key = ?", (census_play.TOWN_NAMES_KEY,))
            self.assertFalse(census_play._name_start_town(conn, tm.world_chart(conn)))
            self.assertEqual(tm.city_by_id(tm.world_chart(conn), "C45")["name"], "Larkby")


def _far_door(from_plot: int = 1269) -> str:
    """The ref of the nearest plot whose door is well past a street hold's reach from ``from_plot``'s door."""
    from app import census_play, town_grid as tg
    from app.db import connect

    with connect().closing() as conn:
        spot = census_play.spot_of(conn)
        tile = census_play._tile_map(conn, spot)
        r = tg.metres_to_tiles(census_play.BIND_STREET_METRES, tile.side)
        here = tile.front[from_plot]
        far = sorted((census_play._cheb(tile, here, f), n) for n, f in tile.front.items()
                     if census_play._cheb(tile, here, f) > 2 * r)
    return TAVERN_DOOR.rsplit(".", 1)[0] + f".{far[0][1]}"


def _walk_to(plot_ref: str) -> None:
    from app import town_moves as tm
    from app.db import connect

    with connect().closing() as conn:
        assert tm.arrive_at_plot(conn, plot_ref) is not None
        conn.commit()


class HoldStaysWhereMade(unittest.TestCase):
    """Census run 5, F4 (trace 000082, T81): "Giles", a boy, was bound by rung f to Swein Courtenay, an older water
    carrier; the hold, kept by the town's one street row, followed the player to the forge, the bakery at night and
    the jeweller's, and the narrator had him answer for each ("a water carrier with you", T88)."""

    def setUp(self):
        _base_game()

    def _bind_stranger(self) -> tuple[int, str]:
        from app import census_play, day_plan

        with _census_on(), _turn("A stocky man with graying hair leans on the wall by the tavern door.") as conn:
            got = _bind(conn, kind="man", source="shell", appearance="stocky graying")
            self.assertTrue(got and got.get("bound"), got)
            person = _person_of(conn, got["bound"])
            entry = day_plan._away(conn).get(str(person["id"]))
            self.assertEqual((entry or {}).get("at", {}).get("place"), census_play.figure_place(census_play.spot_of(conn)))
        return int(got["bound"]), str(person["id"])

    def test_a_bound_person_stays_at_the_street_stretch_and_goes_back_to_their_day_when_the_player_walks_on(self):
        from app import census_play, day_plan

        _at_tavern_door(12 * 60)
        npc_id, pid = self._bind_stranger()
        with _census_on(), _turn("He nods to you.") as conn:
            self.assertEqual(census_play.load_state(conn)["doing"].get(str(npc_id)), "with you", "held while here")
        _walk_to(_far_door())
        with _census_on(), _notes() as notes, _turn("You walk on down the street.") as conn:
            state = census_play.load_state(conn)
            away = day_plan.away_ids(conn, census_play._minute(conn))
        self.assertNotEqual(state["doing"].get(str(npc_id)), "with you")
        self.assertNotIn(pid, away, "back to their own day")
        ended = [n for n in notes if n[:2] == ("census", "hold_ended")]
        self.assertTrue(ended, notes)

    def test_someone_spoken_with_on_the_walk_is_not_held_at_the_new_spot(self):
        """T82-T84: "I give up on the forge for now and walk to Cropper's Bakery": a person talked with during the
        walk is not held at the spot the walk ends on."""
        from app import census_play
        from app.db import connect

        _at_tavern_door(12 * 60)
        npc_id, _pid = self._bind_stranger()
        with _census_on():
            with connect().closing() as conn:
                census_play.seat_turn(conn)
                turn = _bump_turn(conn)
                conn.commit()
            _walk_to(_far_door())
            with connect().closing() as conn:
                conn.execute("INSERT INTO conversations (npc_id, turn, summary) VALUES (?, ?, 'Aye.')", (npc_id, turn))
                census_play.after_turn(conn, player_input="I walk on.", narration="He walks with you.", turn=turn)
                state = census_play.load_state(conn)
                conn.commit()
        self.assertNotIn(str(npc_id), state.get("held") or {})

    def test_a_party_member_keeps_the_hold(self):
        from app import census_play, day_plan
        from app.db import connect

        _at_tavern_door(12 * 60)
        npc_id, pid = self._bind_stranger()
        with connect().closing() as conn:
            conn.execute("INSERT INTO party_members (npc_id, npc_name, joined_turn) VALUES (?, 'x', 1)", (npc_id,))
            conn.commit()
        _walk_to(_far_door())
        with _census_on(), _turn("You walk on down the street.") as conn:
            self.assertIn(pid, day_plan.away_ids(conn, census_play._minute(conn)))

    def test_a_boy_is_never_bound_to_a_grown_man(self):
        """T81: NPC_NEW "Giles", role "drover", "a young boy emerges from around the side of the building" at the
        closed forge at night; rung f took Swein Courtenay (older). A child word needs a child or young person."""
        _at_tavern_door(3 * 60 + 1)
        narration = ("You approach the closed gates, calling out a greeting. Instead, a young boy emerges from around "
                     "the side of the building. \"Oi! You there!\" he calls, hurrying over to you.")
        with _census_on(), _notes() as notes, _turn(narration, "Good morning. Do you know the smith?") as conn:
            got = _bind(conn, name="Giles", role="drover", sex="male", source="npc_op",
                        summary="A young boy who works the yard.")
            person = _person_of(conn, got["bound"]) if got and got.get("bound") else None
        if person is not None:
            self.assertIn(person["age_band"], ("child", "young"))
        else:
            refused = [n for n in notes if n[:2] == ("census", "figure_refused")]
            self.assertEqual(refused[-1][2].get("child_word"), "boy", refused)


class KnockAtAHouse(unittest.TestCase):
    """Census run 5, F7 (trace 000072): "I walk down a side street to a small house and knock on its door, waiting to
    see who answers."; the prose had "an old man" answer, "I am Elias Hobb, sage of Thornhallow", and the save had no
    row for him (no op reached the binder: the walk was not made)."""

    LINE = "I walk down a side street to a small house and knock on its door, waiting to see who answers."
    NARRATION = ("You make your way down a narrow side street, footsteps echoing on the cobblestones as you approach "
                 "a small, unremarkable house. Knocking softly on the wooden door, you wait with bated breath for an "
                 "answer. The door slowly creaks open, revealing an old man with a thick grey beard and twinkling "
                 "eyes. \"Ah, fresh faces,\" he greets you warmly. \"Welcome to my humble abode,\" he introduces "
                 "himself proudly. \"I am Elias Hobb, sage of Thornhallow.\"")

    def setUp(self):
        _base_game()

    def test_the_one_who_answers_is_of_a_household_of_the_nearest_houses_and_wears_their_own_name(self):
        from app import cast, census_play, name_repair, world
        from app.db import connect

        _at_tavern_door(17 * 60)
        with _census_on(), _notes() as notes, _turn(self.NARRATION, self.LINE) as conn:
            spot = census_play.spot_of(conn)
            tile = census_play._tile_map(conn, spot)
            houses = census_play._houses_knocked(spot, tile, census_play._faced_plot(conn, spot), self.LINE)
            got = census_play.bind_knock_answer(conn, self.LINE, self.NARRATION)
            self.assertTrue(got and got.get("bound"), notes)
            person = _person_of(conn, got["bound"])
            result = {"narration": self.NARRATION, "narration_segments": [{"label": "scene", "text": self.NARRATION}]}
            name_repair.swap_bound(conn, result, self.LINE, _turn_now(conn))
        self.assertEqual(got["rule"], "house_c")
        self.assertIn(int(person["home"]), houses)
        self.assertIn(str(tile.plots[int(person["home"])].get("k")), cast.HOUSE_PLOT_KINDS)
        self.assertEqual(person["sex"], "male")
        self.assertEqual(person["age_band"], "older", "the prose's 'old man'")
        shipped = world._narration_text_of(result)
        self.assertNotIn("Elias Hobb", shipped)
        self.assertIn(person["name"], shipped)

    def test_no_answer_in_the_prose_binds_nobody_and_a_venue_door_is_no_house(self):
        from app import census_play

        _at_tavern_door(17 * 60)
        quiet = "You knock on the door of the small house. Nobody comes; the windows stay dark."
        with _census_on(), _turn(quiet, self.LINE) as conn:
            self.assertIsNone(census_play.bind_knock_answer(conn, self.LINE, quiet))
            self.assertIsNone(census_play.bind_knock_answer(conn, "I knock on the tavern door.", self.NARRATION))
        self.assertFalse(census_play.knocks_at_house("I knock at the door of the Copper House."))


def _turn_now(conn) -> int:
    from app import census_play

    return census_play._turn_now(conn)


START_STREET, FORGE_DOOR, BAKERY_DOOR = "C45.1.1.1279", "C45.1.1.1270", "C45.1.1.1265"


def _on_street_at(plot_ref: str, minute: int) -> None:
    """The player on the town's street before ``plot_ref``'s door, as the run's save had them (never inside)."""
    _at_tavern_door(minute)
    _walk_to(plot_ref)


class CensusRun6Figures(unittest.TestCase):
    """Census run 6 (2026-12-05, Hermes 8B, this map; M2 and M4 of its faults): the binder's memory merged a man of
    the opening, a lad and a man at a house door into one person, a lad "about ten years old" became a young
    bailiff, the kind word "lad" was filed as a creature, and the Red Thimble's keeper became the smith."""

    def setUp(self):
        _base_game()

    T9_LINE = "I step out onto the street and stop a child or young lad, if there is one, and ask their name."
    T9 = ("You step out onto the street and spot a young lad, about ten years old, walking ahead of you. He's dressed in "
          "rough clothing that appears to be worn but clean. You call out to him.\n\n\"Excuse me! Young man!\"\n\n"
          "The boy turns to look at you, a bit startled by being called out like that. He approaches you hesitantly.")

    def test_a_lad_about_ten_years_old_is_a_child_and_his_kind_word_no_creature(self):
        """T9 (trace 000010): NPC_NEW "Orabel Strand" (drawn again as "Ambrose"), ROLE "young lad", outside Cropper's
        Bakery, was bound by rung f to Lionel Hobson, a young bailiff; the figure reader's "lad" was filed as an
        outsider "a creature" (row "Lad 1"). An age under fourteen in years is a child only; a person noun is never
        a creature, and the one lad of the turn is one figure."""
        from app import census_play

        self.assertEqual(census_play.years_of("a young lad, about ten years old, walking"), 10)
        self.assertEqual(census_play.years_of("a lad of nine"), 9)
        self.assertIsNone(census_play.years_of("about ten paces away"))
        _on_street_at(BAKERY_DOOR, 9 * 60 + 40)
        with _census_on(), _notes() as notes, _turn(self.T9, self.T9_LINE) as conn:
            self.assertFalse(census_play._is_creature(conn, "lad"))
            self.assertFalse(census_play._is_creature(conn, "young lad"))
            got = _bind(conn, name="Ambrose", role="young lad", sex="male", source="npc_op")
            person = _person_of(conn, got["bound"]) if got and got.get("bound") else None
            again = _bind(conn, kind="lad", source="shell", summary="a young lad, about ten years old")
        self.assertIsNotNone(person, notes)
        self.assertEqual((person["age_band"], person["sex"]), ("child", "male"), person)
        self.assertEqual(again.get("bound"), got["bound"], "the turn's one lad")
        self.assertFalse([n for n in notes if n[:2] == ("census", "figure_outsider")], notes)
        bound = [n[2] for n in notes if n[:2] == ("census", "figure_bound")]
        self.assertEqual(bound[0]["age"], "child", "the age in years, not the softer 'young'")
        # With no child about, the lad is left unbound: a young person (the run's young bailiff) does not fit.
        _base_game()
        _on_street_at(BAKERY_DOOR, 9 * 60 + 40)
        real = census_play.people_at

        def no_children(conn, spot, minute=None):
            return [p for p in real(conn, spot, minute) if p.get("age_band") != "child"]

        with _census_on(), _notes() as notes, mock.patch.object(census_play, "people_at", side_effect=no_children), \
                mock.patch.object(census_play, "passing_near", return_value=[]), _turn(self.T9, self.T9_LINE) as conn:
            got = _bind(conn, name="Ambrose", role="young lad", sex="male", source="npc_op")
            person = _person_of(conn, got["bound"]) if got.get("bound") else None
        if person is not None:
            self.assertEqual(person["age_band"], "child", person)
        else:
            refused = [n[2] for n in notes if n[:2] == ("census", "figure_refused")]
            self.assertTrue(refused[-1].get("child_word"), refused)

    def test_a_bare_man_is_the_same_figure_only_by_a_shared_word_or_the_line_pointing_back(self):
        """Trace 000001: the opening's "another man carries a heavy load on his back" was bound to Donnchad Coldwell
        (rung b). Trace 000013 (T12): "Reinald Brooke", a man who steps out of a house door down the street, was
        bound to Donnchad again by memory (the same head noun "man"). A bare man word is the same figure only by a
        describing word in common, the same name, or the line pointing back."""
        _on_street_at(START_STREET, 8 * 60)
        opening = "A porter drags a sedan chair towards the bakery while another man carries a heavy load on his back."
        with _census_on(), _turn(opening) as conn:
            first = _bind(conn, kind="man", source="shell", summary="another man carries a heavy load on his back")
            self.assertTrue(first and first.get("bound"), first)
        _set_clock(8 * 60 + 20)
        later = "A man steps out of a doorway, shielding his eyes against the light rain. \"Morning,\" he says."
        with _census_on(), _turn(later, "I look around.") as conn:
            stranger = _bind(conn, name="Reinald Brooke", role="resident", sex="male", source="npc_op")
        self.assertNotEqual(stranger.get("rule"), "memory", stranger)
        self.assertNotEqual(stranger.get("bound"), first["bound"])
        _set_clock(8 * 60 + 30)
        back = "The man with the heavy load sets it down and wipes his brow."
        with _census_on(), _turn(back, "I ask the man from before where he is taking the load.") as conn:
            same = _bind(conn, kind="man", source="shell", summary="The man with the heavy load sets it down.")
        self.assertEqual(same.get("bound"), first["bound"])
        self.assertEqual(same.get("rule"), "memory")

    def test_a_knock_at_a_house_is_answered_by_its_household_before_memory(self):
        """T12 (trace 000013): "I walk along the street and knock on the door of a house, and ask whoever answers for
        their name."; the npc op ("Reinald Brooke", resident) reached the binder before bind_knock_answer (which then
        did nothing: a bind was made this turn), and memory, the first rung, took the opening's man. A knock answer
        goes to the households of the houses nearest (house_c) first."""
        line = "I walk along the street and knock on the door of a house, and ask whoever answers for their name."
        _on_street_at(FORGE_DOOR, 8 * 60)
        with _census_on(), _turn("A man carries a heavy load past you.") as conn:
            first = _bind(conn, kind="man", source="shell", summary="A man carries a heavy load")
        _set_clock(8 * 60 + 40)
        narration = ("As you reach Stag Street, a door opens ahead. A man steps out, shielding his eyes against the "
                     "light rain.\n\n\"Morning,\" he says with a nod. \"Looking for me?\"")
        with _census_on(), _turn(narration, line) as conn:
            got = _bind(conn, name="Reinald Brooke", role="resident", sex="male", source="npc_op")
        self.assertEqual(got.get("rule"), "house_c", got)
        self.assertNotEqual(got.get("bound"), (first or {}).get("bound"))

    def test_the_keeper_of_a_named_venue_is_of_that_venue_whatever_door_the_player_is_at(self):
        """T5 (trace 000006): "I knock at the Red Thimble's door and ask whoever is there for their name." with the
        save still at the forge's door (T4's walk was not made): NPC_NEW "Finn", ROLE "tavern keeper", at the Red
        Thimble Tavern, was bound by rung c to Efa Knight, the smith whose forge the player faced. A figure the prose
        places at a named venue is that venue's; closed with nobody there, it is left unbound and noted."""
        line = "I knock at the Red Thimble's door and ask whoever is there for their name."
        narration = ("The door to the Red Thimble Tavern creaks slowly as you knock. A moment later, you hear "
                     "footsteps approaching. The bolt slides back and the door swings wide.")
        from app import census_play

        tavern = int(RED_THIMBLE_PLOT.rsplit(".", 1)[1])
        _on_street_at(FORGE_DOOR, 8 * 60 + 20)
        with _census_on(), _turn(narration, line) as conn:
            got = _bind(conn, name="Finn", role="tavern keeper", source="npc_op")
            self.assertTrue(got and got.get("bound"), got)
            person = _person_of(conn, got["bound"])
        # Closed at twenty past eight, but its keeper is in the house: he answers, not the smith.
        self.assertEqual(got["rule"], "venue")
        self.assertEqual(int(person["workplace"]), tavern, person)
        self.assertNotEqual(person["trade"], "smith")
        # Closed with nobody there by the day plan: the figure is left unbound and noted.
        _base_game()
        _on_street_at(FORGE_DOOR, 8 * 60 + 20)
        with _census_on(), _notes() as notes, mock.patch.object(census_play, "day_plan_who_is_at", return_value=[]), \
                _turn(narration, line) as conn:
            got = _bind(conn, name="Finn", role="tavern keeper", source="npc_op")
        self.assertTrue(got.get("refused"), got)
        refused = [n[2] for n in notes if n[:2] == ("census", "figure_refused")]
        self.assertEqual(refused[-1].get("venue"), "Red Thimble Tavern", notes)
        self.assertIn("venue closed, nobody there", refused[-1]["why"])


RED_THIMBLE_PLOT = "C45.1.1.1274"


class WhereTheKnownPersonIs(unittest.TestCase):
    """Census run 5, F6 (trace 000086, T85): "I say goodbye to Swein and walk to the jeweller to greet Edgar Cotton."
    at half past three at night; Edgar (met on day one) was asleep at home and the narrator, told nothing of him,
    put another jeweller at the door. Edgar and the one who came (Moakad Stoarrhand) are two keepers of two jewellers'
    plots (1262 and 1127), not two shifts of one."""

    def setUp(self):
        _base_game()

    def test_a_met_person_not_here_is_a_fact_of_where_their_day_has_them(self):
        from app import census, census_play, turn_dsl, world

        _at_tavern_door(12 * 60)
        with _census_on(), _turn("The street is busy.") as conn:
            handed, view = _in_view(conn)
            person = next(p for p in view + handed if p.get("age_band") in ("adult", "older")
                          and p.get("home") is not None and p.get("home") != p.get("workplace"))
            npc_id = census_play.seat(conn, person, _here())
            code = conn.execute("SELECT code FROM npcs WHERE id = ?", (npc_id,)).fetchone()[0]
        _set_clock(3 * 60 + 30, day=2)
        _walk_to(_far_door())
        with _census_on(), _notes() as notes, _turn("The street is dark.") as conn:
            facts = census_play.whereabouts_facts(conn, [code])
            said = census_play.whereabouts(conn, census.person(conn, person["id"]))
        self.assertTrue(said, "the day plan says where they are")
        self.assertEqual(facts, [f"{person['name']} [[{code}]] is not here: {said}."], notes)
        self.assertTrue(any(n[:2] == ("census", "whereabouts_told") for n in notes))
        with _census_on():
            through = world._census_whereabouts(f"I go looking for {person['name']}.")
        self.assertEqual(through, facts)
        kept = turn_dsl.facts_to_keep({"census_whereabouts": through})
        self.assertIn(facts[0], kept)
        with _census_on():
            self.assertEqual(world._census_whereabouts("I look around."), [])
        self.assertEqual(world._census_whereabouts(f"I greet {person['name']}."), [], "off with the switch off")

    def test_someone_awake_at_the_place_the_line_walks_to_is_left_to_the_walk(self):
        """T85's line by day: "walk to the jeweller to greet Edgar Cotton" with Edgar at work there is a meeting the
        walk makes, not a fact that he is elsewhere; asleep there (the run's 03:30), the fact is told."""
        from app import census_play

        info = {"plot": 1262, "label": "Thornhallow Jeweller [[L8]]", "kind": "jeweller", "doing": "working"}
        line = "I say goodbye to Swein and walk to the jeweller to greet Edgar Cotton."
        self.assertTrue(census_play._line_goes_to(line, info))
        self.assertTrue(census_play._line_goes_to("I head to Thornhallow Jeweller.", info))
        self.assertFalse(census_play._line_goes_to("I go looking for Edgar Cotton.", info))

    def test_the_two_jewellers_of_the_run_keep_two_plots(self):
        from app import census
        from app.db import connect

        with connect().closing() as conn:
            rows = {r["name"]: dict(r) for r in conn.execute(
                "SELECT name, role, trade, workplace FROM cast WHERE name IN ('Edgar Cotton', 'Moakad Stoarrhand')")}
        if len(rows) == 2:  # the start city only is written here; the run's census had both
            self.assertNotEqual(rows["Edgar Cotton"]["workplace"], rows["Moakad Stoarrhand"]["workplace"])
            self.assertEqual({r["role"] for r in rows.values()}, {"keeper"})


class SettlementsNear(unittest.TestCase):
    """Census run 5, F8 (T86-T93): "which village or town is nearest to Thornhallow, and how do I get there?" got an
    invented "Halfpenny Bridge": the map's neighbours (map_space.places_in_reach) never reached the narrator's view."""

    SPACE = {"width": 16383, "height": 16383, "player": {"x": 5494, "y": 13837, "terrain": "city"},
             "places_in_reach": [{"name": "Greyby", "direction": "southwest", "distance": 547},
                                 {"name": "Vespercombe", "direction": "southeast", "distance": 1260},
                                 {"name": "Collhaven", "direction": "west", "distance": 1548},
                                 {"name": "Wrencombe", "direction": "east", "distance": 1671}]}

    def test_the_nearest_three_go_to_the_narrator_when_the_line_asks_after_them(self):
        from app import prompts

        line = "Evening. Also, which village or town is nearest to Thornhallow, and how do I get there?"
        with _census_on():
            view = prompts._map_view({"map_space": self.SPACE}, line) or {}
            quiet = prompts._map_view({"map_space": self.SPACE}, "I buy a loaf.") or {}
        near = view.get("settlements_near") or []
        self.assertEqual([p["name"] for p in near], ["Greyby", "Vespercombe", "Collhaven"])
        self.assertEqual(near[0]["direction"], "southwest")
        self.assertEqual(near[0]["distance"], "about 438 km, about 15 days on foot")
        self.assertNotIn("settlements_near", quiet)
        off = prompts._map_view({"map_space": self.SPACE}, line) or {}
        self.assertNotIn("settlements_near", off, "off with the switch off")


class SwitchOff(unittest.TestCase):
    def test_off_nothing_is_bound_or_remembered(self):
        from app import census_play

        _base_game()
        _set_clock(12 * 60)
        _play("I look around.", "A man in a flying coat says he is an airship pilot.",
              npcs=[{"name": "Bertram Vole", "role": "airship pilot"}])
        self.assertIsNone(_scalar("SELECT value FROM settings WHERE key = ?", census_play.FIGURES_KEY))
        self.assertEqual(_scalar("SELECT COUNT(*) FROM npcs WHERE COALESCE(cast_id, '') != ''"), 0)


if __name__ == "__main__":
    unittest.main()
