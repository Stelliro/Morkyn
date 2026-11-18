"""Jobs and people records from the full staged 8B run (Hermes 3, Clerk on, 2026-11-18), from its recorded turns.

Findings: docs/showcase/hermes-staged-full-clerk-on-findings-2026-11-18.md.

local_intel:  typed_offer_choice logged a swallowed KeyError 'description' on offer rows without one.
factions T11, T16, T17: a job's from-play steps were written from the player's plan ("Delivered letter,
     left town", "Walked", "Tracked to mansion") while the check said the step was not finished.
magic T7: the player's quote split in two read as a line put to the player, and the guard's line read as
     the player's thoughts, so the scene was cut before the guard's job offer.
factions T4: "The scribe looks up ... 'A courier, eh?'" was Delia [[B]]'s offer, filed with no giver.
factions T16: the job's own destination, Farnhill Manor, had no place row, so nobody could go there.
people T4: a person only asked about became the talk target; T7 a repeated NPC_NEW reset an attitude;
     T1 trust moved with relationships off. map T6: '"I am Fulbert Kemp," he says' filed no one.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged-jobs-people-")))

from app import conversation as cv  # noqa: E402
from app import llm, local_intel, quest_offers, quest_parser, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.narration_pipeline import _is_player_line, drop_invented_player_speech  # noqa: E402

COURIER = [{"title": "Courier", "current_objective": "carry a letter to Farnhill Manor by day's end",
            "status": "active", "code": "Q1"}]

T11_LINE = ("With the knife on my belt and the letter in my pack, I leave Stookworth through the gate and take "
            "the road toward Farnhill Manor.")
T11_PROSE = (
    "You leave Stookworth [[L2]] through the South Gate 2, which you passed through a few minutes ago. The road "
    "before you is empty and well-worn, leading north into the forested hills towards Farnhill Manor. You have "
    "plenty of daylight left to reach your destination by day's end.\n\n"
    'As you walk along the road, Sewal Yates [[C]] calls out from behind you. "Wait! Courier!" He jogs up to join '
    'you. "I\'ve got a letter for Coldwell that needs to go express."\n\n'
    "You pause and turn to face him. The blacksmith is out of breath as he approaches. His calloused, scarred arms "
    "are already crossed over his broad chest.\n\n"
    '"Mind carrying this one for me?" Sewal holds up an unsealed parchment. "I\'ve been working on a special '
    'commission but need it delivered by nightfall."\n\n'
    "The letter in your pack is meant to be Farnhill's surprise - you don't want competition. But you also can't "
    "turn down work from a fellow craftsman.\n\n"
    '"Alright, I\'ll take it," you say, nodding at the parchment.\n\n'
    'The smith nods in understanding and passes over the letter with a firm grip. "I appreciate it. Here\'s 10 '
    'silvers for your trouble. Take care on the road."'
)
T16_LINE = "I walk away from Roger and travel the road to Farnhill Manor to deliver the guild letter."
T16_PROSE = (
    "You walk away from Roger and start traveling down the forest path toward Farnhill Manor. The morning sun "
    "filters through the trees, dappling the forest floor in patches of light and shadow as you follow the winding "
    "trail. You have the letter for Farnhill Manor tucked safely inside your tunic. It's still a few hours' ride to "
    "reach the manor by day's [[E2]] end.\n\n"
    "As you walk, you hear twigs snapping up ahead - sounds like someone else is on the path. A moment later, "
    'Nicol [[A]] steps out from behind a tree, looking startled to see you. "Oh," they mutter, "it\'s just you."'
)
T17_LINE = ("I kneel on the forest track and use my Tracking skill to read the wheel ruts and hoof prints, trying "
            "to work out which fork leads to Farnhill Manor.")
T17_PROSE = (
    "You crouch by the forest track, studying the wheel ruts and hoof prints. A pair of riders passed this way not "
    "long ago - you can still make out the grooves from their iron-shod hooves. The tracks split here: one trail "
    "leads north into thicker woods, while another forks east towards a more open landscape.\n\n"
    "Following animal tracks, success! The ruts of wagon wheels are fresher - someone is using this trail today.\n\n"
    "The sun climbs higher, warming your back as you rise and dust off your knees. Ahead, the east trail winds up a "
    "gentle slope towards a dark smudge on the horizon. That must be Farnhill's manor house, surrounded by fields "
    "and orchards.\n\nYou set out along the forked track, striding east towards the looming mansion."
)
# The recorded replies: the check said "no" each time, then the deed ask named the plan.
RECORDED = [
    (T11_LINE, T11_PROSE, {"work": "delivered letter, left town"}),
    (T16_LINE, T16_PROSE, {"work": "walked"}),
    (T17_LINE, T17_PROSE, {"work": "tracked to mansion"}),
]

T7_LINE = ('I say to @C, "I track well and I throw fire. I accept the job: I will drive the bandits off the '
           'crossroads. What will the wardens pay me when it is done?"')
T7_DRAFT = (
    "You stride up to the unnamed guard, your leather-soled feet making soft tapping sounds on the cobblestones of "
    "Hare Lane. The early morning sun casts long shadows as you approach him at the entrance to Seal Court.\n\n"
    '"Good morrow," he greets you with a nod, his hand resting lightly on the hilt of his sword. "What brings you '
    'to Stookworth so early? Are you here to see the wardens about bandit troubles?"\n\n'
    '"I track well and I throw fire," you reply confidently. "I accept the job: I will drive the bandits off the '
    'crossroads. What will the wardens pay me when it is done?"\n\n'
    'The guard eyes you appraisingly, taking in your rough breeches and linen shirt. "A bold claim. We\'ve heard '
    "many promises from those passing through. The wardens are in their morning council at present - I would not "
    'disturb them. But if you can indeed clear the bandits, there will be a reward."\n\n'
    'He pauses, considering. "Five silvers for driving off the raiders, ten more when the crossroads are secure. '
    "It's dangerous work, and we've lost many to arrow and blade. Prove yourself, and coin is yours.\""
)

T4_LINE = ('I say to @B, "Yes. I carry letters and parcels for coin. Is there a delivery the guild needs made, and '
           'what does it pay?"')
T4_PROSE = (
    "The scribe looks up from her work. \"A courier, eh? The guild's always looking for swift hands and sure feet. "
    "We need a letter carried to Farnhill Manor by day's end. It pays two silver.\""
)

PEOPLE_T4_LINE = '"And Warden Thistle, what sort of captain is he to serve under?"'
PEOPLE_T4_PROSE = (
    "The gates of Mosswake stand open before you, the faintest rays of dawn just now lighting their iron curves. "
    "The watch captain, a woman in her middle years with graying hair and stern features, stands at your side. "
    "You've been speaking to Aldwyn [[B]] the bailiff but have yet to get much sense from him.\n\n"
    '"And Warden Thistle, what sort of captain is he to serve under?" you ask next, turning your attention to the '
    "watch officer. She regards you a moment before answering in a no-nonsense tone.\n\n"
    '"I report directly to Councilman Fenn. He\'s the one who keeps this gate running."'
)

MAP_T6_PROSE = (
    "The hooded man lowers his cowl, revealing a lined, kindly face. \"I am Fulbert Kemp,\" he says. \"I keep the "
    "waystation on the north road, and I have seen your kind before.\""
)


@contextmanager
def _tx(conn):
    """Commit on the way out; the connection is closed by its own ``closing()`` block."""
    yield conn
    conn.commit()


def _fresh_world():
    init_db()
    world.start_playthrough({"player_name": "Isk", "start_location": "Stookworth", "special_ability_origin": "none"})


class OfferRowsWithoutADescription(unittest.TestCase):
    def test_a_row_with_no_description_or_giver_is_read_without_a_key_error(self):
        rows = [{"code": "Q1", "title": "Courier"}, {"code": "Q2", "title": "Clear the Crossroads"}]
        self.assertEqual(local_intel._row_field(rows[0], "description"), None)
        chosen = local_intel.typed_offer_choice(rows, "I'll take the courier job.")
        self.assertIn(chosen, rows + [None])

    def test_a_present_field_is_still_read(self):
        self.assertEqual(local_intel._row_field({"giver": "Delia"}, "giver"), "Delia")


class APlanIsNoDeed(unittest.TestCase):
    def _run(self, line, prose, deed_reply):
        asked = []

        def ask(system, user, **kwargs):
            asked.append(kwargs.get("phase"))
            if len(asked) == 1:
                return {"finished": "no", "why": "The player is still on the road."}
            return deed_reply

        return quest_offers.run_progress_pass(prose, line, active=COURIER, ask=ask), asked

    def test_the_recorded_turns_write_no_step(self):
        for line, prose, deed in RECORDED:
            with self.subTest(line=line[:40]):
                cands = quest_offers.find_progress_candidates(prose, line, active=COURIER)
                self.assertTrue(cands and cands[0].get("from_act"))
                report, asked = self._run(line, prose, deed)
                self.assertEqual(report["worked"], [])
                self.assertEqual(report["updates"], [])
                self.assertEqual(report["checks"][0].get("deed_refused"), "no_work_shown")
                self.assertEqual(len(asked), 1)

    def test_work_the_prose_shows_still_asks_for_the_deed(self):
        self.assertTrue(quest_offers._you_work_in(
            "The rain soaks into your cloak as you start searching through the debris and wreckage."))
        self.assertFalse(quest_offers._you_work_in("You set out along the forked track, striding east."))
        self.assertFalse(quest_offers._you_work_in('"Alright, I\'ll take it," you say, nodding at the parchment.'))
        self.assertFalse(quest_offers._you_work_in("Nicol steps out from behind a tree, looking startled to see you."))

    def test_a_yes_on_the_act_still_finishes_the_step(self):
        def ask(system, user, **kwargs):
            return {"finished": "yes", "why": "delivered"}

        report = quest_offers.run_progress_pass(T16_PROSE, T16_LINE, active=COURIER, ask=ask)
        self.assertEqual(len(report["updates"]), 1)


class ASplitQuoteIsStillThePlayers(unittest.TestCase):
    def test_the_second_half_of_the_typed_line_is_the_players(self):
        said = re.findall(r'"([^"]+)"', T7_LINE)
        self.assertTrue(_is_player_line(
            "I accept the job: I will drive the bandits off the crossroads. What will the wardens pay me when it is "
            "done?", said))

    def test_the_scene_is_not_cut_before_the_guards_offer(self):
        self.assertIsNone(llm._scene_cut_point(T7_DRAFT, T7_LINE))

    def test_the_guards_answer_is_not_taken_for_the_players_thoughts(self):
        kept, spoken = drop_invented_player_speech(re.split(r"\n\s*\n", T7_DRAFT), T7_LINE)
        self.assertEqual(spoken, [])
        self.assertIn("Five silvers", "\n\n".join(kept))


class TheScribeIsTheOneScribeHere(unittest.TestCase):
    ROWS = [{"code": "A", "name": "Nicol", "role": "rag picker", "here": False},
            {"code": "B", "name": "Delia", "role": "scribe", "here": True}]

    def test_the_offer_is_delias(self):
        lines = cv.spoken_lines(T4_PROSE, self.ROWS, T4_LINE)
        self.assertTrue(lines)
        self.assertEqual({e["code"] for e in lines}, {"B"})

    def test_a_role_two_people_hold_names_neither(self):
        rows = self.ROWS + [{"code": "C", "name": "Osric", "role": "scribe", "here": True}]
        self.assertEqual({e["code"] for e in cv.spoken_lines(T4_PROSE, rows, T4_LINE)}, {""})

    def test_a_scribe_elsewhere_is_not_this_one(self):
        rows = [{"code": "B", "name": "Delia", "role": "scribe", "here": False}]
        self.assertEqual({e["code"] for e in cv.spoken_lines(T4_PROSE, rows, T4_LINE)}, {""})


class AskedAboutIsNotTalkedTo(unittest.TestCase):
    NPCS = [
        {"id": 1, "code": "A", "name": "Oswin Bexley", "role": "bailiff"},
        {"id": 2, "code": "B", "name": "Aldwyn", "role": "bailiff"},
        {"id": 3, "code": "C", "name": "Bertha", "role": "baker"},
        {"id": 4, "code": "D", "name": "Warden Thistle", "role": "guard captain"},
    ]

    def _ctx(self, settings):
        return {
            "current_location": {"id": 1, "code": "L1", "name": "Mosswake Gate"},
            "locations": [{"id": 1, "code": "L1", "name": "Mosswake Gate", "npcs": self.NPCS}],
            "settings": settings,
        }

    def test_thistle_is_not_made_the_target(self):
        scene = {"present": ["B"], "interacting": ["B"], "keywords": []}
        ctx = self._ctx({"active_scene": scene, "conversation": {"target": ["B"], "partner": "B"}})
        state = cv.next_state(
            cv.load_state(ctx["settings"]),
            context=ctx,
            resolution=cv.resolve(ctx, PEOPLE_T4_LINE),
            scene_before=scene,
            scene_after={"present": ["D"], "interacting": ["D"], "keywords": []},
            scene_cast={"present": ["D"], "interacting": ["D"], "off": [], "keywords": []},
            narration=PEOPLE_T4_PROSE,
            player_input=PEOPLE_T4_LINE,
            turn=4,
        )
        self.assertNotIn("D", state["target"])

    def test_someone_named_and_answering_is_still_brought_in(self):
        scene = {"present": ["B"], "interacting": ["B"], "keywords": []}
        ctx = self._ctx({"active_scene": scene, "conversation": {"target": ["B"], "partner": "B"}})
        prose = 'Warden Thistle [[D]] steps over. "I serve well enough," he says.'
        state = cv.next_state(
            cv.load_state(ctx["settings"]),
            context=ctx,
            resolution=cv.resolve(ctx, PEOPLE_T4_LINE),
            scene_before=scene,
            scene_after={"present": ["D"], "interacting": ["D"], "keywords": []},
            scene_cast={"present": ["D"], "interacting": ["D"], "off": [], "keywords": []},
            narration=prose,
            player_input=PEOPLE_T4_LINE,
            turn=4,
        )
        self.assertIn("D", state["target"])


class PeopleRecordsInTheSave(unittest.TestCase):
    def setUp(self):
        _fresh_world()

    def test_a_repeated_new_person_keeps_their_attitude(self):
        with connect().closing() as conn:
            with _tx(conn):
                world._upsert_npc(conn, {"name": "Delia", "role": "scribe", "attitude": "friendly",
                                         "location": "Stookworth"})
                world._upsert_npc(conn, {"name": "Delia", "role": "scribe", "location": "Stookworth"})
                row = conn.execute("SELECT attitude FROM npcs WHERE name = 'Delia'").fetchone()
        self.assertEqual(row["attitude"], "friendly")

    def test_a_named_attitude_still_lands(self):
        with connect().closing() as conn:
            with _tx(conn):
                world._upsert_npc(conn, {"name": "Delia", "role": "scribe", "attitude": "friendly",
                                         "location": "Stookworth"})
                world._upsert_npc(conn, {"name": "Delia", "role": "scribe", "attitude": "hostile",
                                         "location": "Stookworth"})
                row = conn.execute("SELECT attitude FROM npcs WHERE name = 'Delia'").fetchone()
        self.assertEqual(row["attitude"], "hostile")

    def _set_relationships(self, on: bool):
        with connect().closing() as conn:
            with _tx(conn):
                row = conn.execute("SELECT value FROM settings WHERE key = 'playthrough_options'").fetchone()
                options = json.loads(row["value"]) if row and row["value"] else {}
                options["relationships_enabled"] = on
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES ('playthrough_options', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (json.dumps(options),))

    def _trust_after(self, on: bool):
        self._set_relationships(on)
        with connect().closing() as conn:
            with _tx(conn):
                world._upsert_npc(conn, {"name": "Aldwyn", "role": "bailiff", "location": "Stookworth"})
                code = conn.execute("SELECT code FROM npcs WHERE name = 'Aldwyn'").fetchone()["code"]
                moved = world.adjust_npc_trust(conn, code, 3, reason="persuasion")
                trust = conn.execute("SELECT trust FROM npcs WHERE code = ?", (code,)).fetchone()["trust"]
        return moved, int(trust or 0)

    def test_trust_does_not_move_with_relationships_off(self):
        moved, trust = self._trust_after(False)
        self.assertIsNone(moved)
        self.assertEqual(trust, 0)
        self.assertFalse(world._relationships_on())

    def test_trust_moves_with_relationships_on(self):
        moved, trust = self._trust_after(True)
        self.assertIsNotNone(moved)
        self.assertEqual(trust, 3)


class SelfNamedSpeakerIsFiled(unittest.TestCase):
    def test_the_name_in_his_own_line_is_found(self):
        self.assertEqual([p["name"] for p in world._self_named_people(MAP_T6_PROSE, ["Isk"])], ["Fulbert Kemp"])

    def test_the_players_own_line_names_no_one_new(self):
        prose = '"I am Merrick Vane," you say, offering your hand.'
        self.assertEqual(world._self_named_people(prose, ["Isk"]), [])

    def test_a_known_name_is_no_one_new(self):
        self.assertEqual(world._self_named_people(MAP_T6_PROSE, ["Isk", "Fulbert Kemp"]), [])

    def test_a_row_is_filed_from_the_scene(self):
        _fresh_world()
        with connect().closing() as conn:
            with _tx(conn):
                loc = conn.execute("SELECT current_location_id FROM player").fetchone()[0]
                conn.execute("DELETE FROM npcs")
                world._ensure_npcs_from_narration(conn, {"npcs": []}, MAP_T6_PROSE, loc)
                names = [r[0] for r in conn.execute("SELECT name FROM npcs").fetchall()]
        self.assertIn("Fulbert Kemp", names)


class AJobsDestinationIsAPlace(unittest.TestCase):
    def test_the_named_destination_gets_a_row_and_the_job_its_target(self):
        _fresh_world()
        item = {"title": "Courier", "steps": [{"title": "carry a letter to Farnhill Manor by day's end",
                                               "location_code": "", "location_name": "Farnhill Manor"}]}
        with connect().closing() as conn:
            with _tx(conn):
                quest_parser._file_step_places(conn, item)
                row = conn.execute("SELECT code, parent_id FROM locations WHERE name = 'Farnhill Manor'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(item["steps"][0]["location_code"], row["code"])
        rows = [{"id": 9, "code": row["code"], "name": "Farnhill Manor"}, {"id": 1, "code": "L1", "name": "Stookworth"}]
        self.assertEqual(world._movement_destination_from_input(rows, T16_LINE, "Stookworth")["name"], "Farnhill Manor")

    def test_a_known_place_is_reused(self):
        _fresh_world()
        item = {"title": "Errand", "steps": [{"title": "go home", "location_code": "", "location_name": "Stookworth"}]}
        with connect().closing() as conn:
            with _tx(conn):
                before = conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
                quest_parser._file_step_places(conn, item)
                after = conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
        self.assertEqual(before, after)
        self.assertEqual(item["steps"][0]["location_code"], "L1")


if __name__ == "__main__":
    unittest.main()
