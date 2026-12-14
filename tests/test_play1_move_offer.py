"""
The held move, offered on screen (Stell, 2026-12-15: "yes, add a prompt on screen for held moves").

Stell's playtest 2026-12-14, T6: an ambush event's draft walked the player to a "ruined tower" it made up. The move is
held (tests/test_play1_road.py, row 171); this file checks the offer that hold leaves for the page:

1. the engine keeps one offer (name, code when on record, turn, where the player stood) in the ``held_move_offer``
   settings row; a rewind of the holding turn takes it back; a newer hold replaces it;
2. it ends on No, on a change of place, on the player's next own turn and with a new game;
3. get_state carries ``move_offer`` (label, place, the line Yes sends);
4. No is POST /api/move-offer/dismiss; Yes is an ordinary turn whose line the engine resolves as the player's own
   asked move (a place on record by its code, a story-made place by name, made on that turn by the normal path);
5. the page draws the prompt from state.move_offer with Yes and No.

No model runs: the drafts are fakes.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402
import test_play1_road as R  # noqa: E402

APP_JS = ROOT / "static" / "app.js"
INDEX = ROOT / "static" / "index.html"


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


MILL_HELD = ("The wind turns and you hear the mill's wheel creak. With a determined stride you set off towards the old "
             "mill, leaving the road behind, and reach the Old Mill, its door hanging open.")


def _offer() -> dict | None:
    from app import move_offer
    from app.db import connect

    with connect().closing() as conn:
        return move_offer._read(conn)


_LAST: dict = {}


def _held_on_event() -> int:
    """T6: the ambush event's draft walks to a ruined tower; the move is held. Returns the road's id."""
    road = R._road(True)
    with S._census_on():
        travel = R._encounter("bandit_ambush", 400952)
        _LAST["event"] = R._event(travel, R.T6_PROSE, player={"move_to_location": "ruined tower"},
                                  locations=[{"name": "ruined tower", "summary": "Discovered location: ruined tower"}])
    return road


def _held_on_record() -> tuple[int, int]:
    """A Continue turn's draft walks to the Old Mill, a place on record; the move is held."""
    from app import world
    from app.db import connect

    road = R._road(True)
    with connect().closing() as conn:
        cur = conn.execute("INSERT INTO locations (code, name, summary) VALUES ('L92', 'Old Mill', 'A mill by the road.')")
        mill = int(cur.lastrowid)
    with S._census_on(), mock.patch.dict(os.environ, S.WRITER_OFF), \
            mock.patch.object(world, "generate_turn", side_effect=S._fake(
                MILL_HELD, None,
                player={"move_to_location": "Old Mill"},
                locations=[{"name": "Old Mill", "summary": "A mill by the road."}])):
        world.play_continue_turn()
    return road, mill


class TheEngineKeepsTheOffer(unittest.TestCase):
    def test_the_held_ambush_move_is_kept_as_one_offer_and_shown_on_the_state(self):
        from app import world

        with S._notes() as notes:
            road = _held_on_event()
        self.assertEqual(R._here_id(), road)
        offer = _offer()
        self.assertIsNotNone(offer, notes[-30:])
        self.assertEqual(offer["name"].lower(), "ruined tower")
        self.assertEqual(offer["code"], "", "the made-up place is not stored, so it has no code")
        self.assertEqual(offer["at_location_id"], road)
        self.assertGreater(offer["turn"], 0)
        self.assertTrue([n for n in notes if n[:2] == ("movement", "held_move_offer_kept")])
        view = world.get_state()["move_offer"]
        self.assertEqual(view["label"], "Walk to the Ruined Tower?")
        self.assertEqual(view["line"], "I go to the ruined tower")
        self.assertNotIn("held_move_offer", world.get_state()["settings"])
        self.assertEqual(_LAST["event"]["state"]["move_offer"], view, "the turn response carries it too")

    def test_a_place_on_record_is_offered_by_its_code(self):
        from app import world

        road, _mill = _held_on_record()
        self.assertEqual(R._here_id(), road)
        offer = _offer()
        self.assertEqual((offer["name"], offer["code"]), ("Old Mill", "L92"))
        self.assertEqual(world.get_state()["move_offer"]["line"], "#L92")
        self.assertEqual(world.get_state()["move_offer"]["label"], "Walk to Old Mill?")

    def test_a_rewind_to_before_the_hold_takes_the_offer_back(self):
        from app import world

        _held_on_event()
        self.assertIsNotNone(_offer())
        world.rewind_last_turn()
        self.assertIsNone(_offer())
        self.assertIsNone(world.get_state()["move_offer"])

    def test_a_newer_hold_replaces_the_offer(self):
        from app import move_offer
        from app.db import connect

        _held_on_event()
        with connect().closing() as conn, S._notes() as notes:
            move_offer.after_turn(conn, {"status": "dropped_unshown", "held_offer": "Old Well"}, input_kind="event",
                                  turn=99)
        offer = _offer()
        self.assertEqual((offer["name"], offer["turn"]), ("Old Well", 99))
        kept = [n[2] for n in notes if n[:2] == ("movement", "held_move_offer_kept")]
        self.assertEqual(kept[-1]["replaced"].lower(), "ruined tower")

    def test_a_report_with_no_held_offer_stores_nothing(self):
        from app import move_offer
        from app.db import connect

        R._road(True)
        with connect().closing() as conn:
            move_offer.after_turn(conn, {"status": "dropped_unshown", "held_offer": ""}, input_kind="event", turn=3)
            move_offer.after_turn(conn, {"status": "model"}, input_kind="player", turn=4)
        self.assertIsNone(_offer())


class TheOfferEnds(unittest.TestCase):
    def test_the_players_own_turn_ends_it_whatever_it_says(self):
        with S._census_on(), S._notes() as notes:
            _held_on_event()
            S._play("I look at the bandits", R.T7_PROSE)
        self.assertIsNone(_offer())
        ended = [n[2] for n in notes if n[:2] == ("movement", "held_move_offer_ended")]
        self.assertEqual(ended[-1]["why"], "player_turn")

    def test_a_change_of_place_by_any_means_ends_it(self):
        from app import world
        from app.db import connect

        road = _held_on_event()
        with connect().closing() as conn:
            other = conn.execute("SELECT id FROM locations WHERE id != ? ORDER BY id LIMIT 1", (road,)).fetchone()[0]
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (other,))
        with S._notes() as notes:
            self.assertIsNone(world.get_state()["move_offer"])
        self.assertIsNone(_offer())
        ended = [n[2] for n in notes if n[:2] == ("movement", "held_move_offer_ended")]
        self.assertEqual(ended[-1]["why"], "place_changed")

    def test_a_new_game_clears_it(self):
        from app import world
        from app.db import connect

        _held_on_event()
        self.assertIn("held_move_offer", world.SNAPSHOT_SETTING_KEYS)
        with connect().closing() as conn:
            world._clear_playthrough(conn)
        self.assertIsNone(_offer())

    def test_no_ends_it_and_moves_nobody(self):
        from app import main

        road = _held_on_event()
        with mock.patch.object(main, "autosave_campaign"), S._notes() as notes:
            out = main.api_dismiss_move_offer()
        self.assertTrue(out["ok"])
        self.assertIsNone(out["state"]["move_offer"])
        self.assertIsNone(_offer())
        self.assertEqual(R._here_id(), road)
        ended = [n[2] for n in notes if n[:2] == ("movement", "held_move_offer_ended")]
        self.assertEqual(ended[-1]["why"], "dismissed")
        from fastapi import HTTPException

        with mock.patch.object(main, "autosave_campaign"), self.assertRaises(HTTPException) as caught:
            main.api_dismiss_move_offer()
        self.assertEqual(caught.exception.status_code, 409)


class YesIsTheMoveAsIfTyped(unittest.TestCase):
    def test_yes_to_a_place_on_record_walks_there_by_its_code(self):
        from app import world

        road, mill = _held_on_record()
        line = world.get_state()["move_offer"]["line"]
        with S._census_on(), S._notes() as notes:
            S._play(line, "You leave the road and walk to the old mill, and step inside its door.")
        self.assertEqual(R._here_id(), mill, notes[-40:])
        self.assertIsNone(_offer())
        ended = [n[2] for n in notes if n[:2] == ("movement", "held_move_offer_ended")]
        self.assertEqual(ended[-1]["why"], "answered_arrived")
        self.assertNotEqual(R._here_id(), road)

    def test_yes_to_the_story_made_place_makes_it_on_the_players_asked_turn(self):
        from app import world

        road = _held_on_event()
        self.assertFalse(S._rows("SELECT id FROM locations WHERE LOWER(name) = 'ruined tower'"),
                         "the held place was not stored")
        max_before = int(S._scalar("SELECT MAX(id) FROM locations") or 0)
        line = world.get_state()["move_offer"]["line"]
        with S._census_on(), S._notes() as notes:
            S._play(line, "You leave the road and walk across the heath to the ruined tower, and reach its broken door.",
                    player={"move_to_location": "ruined tower"},
                    locations=[{"name": "ruined tower", "summary": "A ruined tower off the road."}])
        here = S._rows("SELECT l.id, l.name FROM player p JOIN locations l ON l.id = p.current_location_id")[0]
        self.assertNotEqual(here["id"], road, notes[-40:])
        self.assertIn("ruined tower", here["name"].lower())
        self.assertGreater(here["id"], max_before, "made on the Yes turn by the normal player-asked path")
        self.assertFalse([n for n in notes if n[0] == "movement" and n[1].startswith("move_held")], notes[-40:])
        self.assertIsNone(_offer())


def _function(text: str, name: str) -> str:
    match = re.search(rf"^(?:async )?function {name}\(.*?^\}}\n", text, re.M | re.S)
    assert match, f"{name} missing from static/app.js"
    return match.group(0)


class ThePageShowsIt(unittest.TestCase):
    def test_the_page_reads_the_offer_from_the_state_and_has_yes_and_no(self):
        text = APP_JS.read_text(encoding="utf-8")
        body = _function(text, "renderHeldMoveOffer")
        self.assertIn("state?.move_offer", body)
        self.assertIn('data-held-move="yes"', body)
        self.assertIn('data-held-move="no"', body)
        self.assertIn("renderHeldMoveOffer()", _function(text, "renderMovePrompt"))
        self.assertIn("/api/move-offer/dismiss", text)
        self.assertRegex(text, r"requestTurn\(String\(offer\.line\)")
        self.assertIn('id="movePrompt"', INDEX.read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_prompt_is_drawn_only_while_the_state_carries_an_offer(self):
        text = APP_JS.read_text(encoding="utf-8")
        script = (
            "let state = {};\n" + _function(text, "escapeHtml") + _function(text, "renderHeldMoveOffer")
            + "const out = [];\n"
            + "state = {move_offer: {label: 'Walk to the <Ruined> Tower?', line: 'I go to the ruined tower'}};\n"
            + "out.push(renderHeldMoveOffer());\n"
            + "state = {move_offer: null};\nout.push(renderHeldMoveOffer());\n"
            + "process.stdout.write(JSON.stringify(out));\n"
        )
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        shown, gone = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertIn("Walk to the &lt;Ruined&gt; Tower?", shown)
        self.assertIn(">Yes<", shown)
        self.assertIn(">No<", shown)
        self.assertEqual(gone, "")


if __name__ == "__main__":
    unittest.main()
