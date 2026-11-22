"""Fights, people and prose from the fifth full staged 8B run (build 061aade, 2026-11-23).

Evidence: playtest-runs/2026-11-23-full5/stage_<name>/run1/data/model_traces (trace file number = turn + 1).

relationships T10: fighting off, the punch's check was dropped, yet the damage band die took 2 health.
factions T18:      the glancing hit's 2 damage met a row with no combat profile yet and was dropped.
fighting T42:      "sleep through the night, eight hours, to mend" was costed as mending work, blocked, healed nothing.
skills T10:        the model's "##### OPS" header left the whole op block in the stored prose.
factions T19/T13:  "You see: / a woman (H) - H: 19/20"; a markdown link with an outside address.
relationships T7:  "The weaver C watches" (a bare code after the role).
map T6:            NPC_NEW "Edmund Lightfoot", "familiar keeper", "on the path [[L2]]" stored that as the role.
relationships T1:  SKILL: DELTA 0, band fresh filed a skill "Band"; Woman 1, who said "I'm Idony Lacey" to the
                   player who asked her name, stayed Woman 1 beside a new row for Idony.
magic T11:         "Stunned, the toll warden stumbles" renamed Toll Warden 1 "Stunned".
skills T13:        the ragged cutpurse @F stood at the last place; "a ragged cutpurse" here filed Cutpurse 1;
                   "She lunged forward suddenly, kicking him hard in the ribs" for the player's kick.
map T12:           "She walks west ... out of Stookworth" for "I walk west along the road ... of Stookworth".
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged5-fights-")))

from app import narration_pipeline, prose_state, turn_dsl, unnamed, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.player_resources import action_kind_from_text, apply_action_spend, recovery_kind  # noqa: E402


def _start():
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": "Cinderford Market",
                             "special_ability_origin": "none"})


def _here(conn) -> int:
    return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])


def _numbered(conn, kind: str, role: str = "", location_id: int | None = None) -> dict:
    shell = world.create_shell_npc(conn, location_id or _here(conn), presence="event_worthy",
                                   role=role or kind.lower(), kind=kind)
    return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (shell["code"],)).fetchone())


class FightingOffNoDamageBand(unittest.TestCase):
    """relationships T10."""

    def _result(self):
        return {"narration": "You punch the merchant [[E]] hard in the face.",
                "player": {"health_band": "-small", "karma_band": "-small"}}

    def test_with_fighting_off_the_damage_band_moves_no_health(self):
        _start()
        with connect().closing() as conn:
            result = self._result()
            world.resolve_turn_bands(conn, result, turn=11, options={"fighting_enabled": False},
                                     player_input="I draw back my fist and punch Merchant 1 hard in the face.")
            self.assertNotIn("health_delta", result["player"])
            self.assertIn("karma_delta", result["player"])

    def test_with_fighting_on_the_band_still_rolls(self):
        _start()
        with connect().closing() as conn:
            result = self._result()
            # A loss from the band stands on harm the prose shows (full8 fighting T12).
            result["narration"] += " He swings back and his fist catches your cheek."
            world.resolve_turn_bands(conn, result, turn=11, options={}, player_input="I punch him.")
            self.assertLess(result["player"]["health_delta"], 0)


class DamageMeetsAProfile(unittest.TestCase):
    """factions T18."""

    def test_a_hit_on_a_row_with_no_profile_yet_takes_health(self):
        _start()
        with connect().closing() as conn:
            woman = _numbered(conn, "Woman")
            conn.execute("UPDATE npcs SET health = 0, max_health = 0, attack_min = 0, attack_max = 0 WHERE id = ?",
                         (woman["id"],))
            combat = {"status": "resolved_player_attack", "action_kind": "player_attack",
                      "player_attack": {"weapon": "unarmed"},
                      "target": {"code": woman["code"], "name": woman["name"]},
                      "resolution": {"outcome": "glancing_hit", "damage": 2}}
            world._apply_deterministic_combat(conn, combat, 19)
            row = conn.execute("SELECT health, max_health FROM npcs WHERE id = ?", (woman["id"],)).fetchone()
            self.assertGreater(int(row["max_health"]), 2)
            self.assertEqual(int(row["health"]), int(row["max_health"]) - 2)
            self.assertEqual(combat["applied"]["health_after"], int(row["health"]))


FIGHTING_T42 = "I lie down on the bench by the weaver's stall and sleep through the night, eight hours, to mend."


class SleepToMend(unittest.TestCase):
    """fighting T42."""

    def test_the_purpose_is_no_second_act(self):
        self.assertEqual(recovery_kind(FIGHTING_T42), "sleep")
        self.assertEqual(action_kind_from_text(FIGHTING_T42), "sleep")

    def test_work_done_now_still_vetoes_a_rest(self):
        self.assertEqual(recovery_kind("I sleep, then climb the wall."), "")

    def test_the_night_heals_and_restores(self):
        _start()
        with connect().closing() as conn:
            conn.execute("UPDATE player SET health = 3, max_health = 20, energy = 2 WHERE id = 1")
            spend = apply_action_spend(conn, kind=action_kind_from_text(FIGHTING_T42), minutes=715)
            self.assertTrue(spend["ok"])
            row = conn.execute("SELECT health, energy FROM player WHERE id = 1").fetchone()
            self.assertGreater(int(row["health"]), 3)
            self.assertGreater(int(row["energy"]), 2)


SKILLS_T10_RAW = (
    "===NAR===\nYou walk east along the lane, away from the cairn.\n\nAn iron sign catches your eye:\n\n"
    "##### Stookworth\nTo [[L5]]: 1 mile  \nTo [[L6]]: 2 miles\n\nYou press onward. \n\n##### OPS\nWALK east  \n"
    "LOC_NEW \"coast road\"  \nGOAL: Find shelter or a place to rest before the coast road  \nSCENE: travel  \n"
    "SUMMARY: Walked east into forest past Stookworth.  \n"
    "JOURNAL: fact \"You are in Outside Stookworth [[L4]].\" \"It is morning, 09:33.\""
)


class OpsHeaderInAnotherDress(unittest.TestCase):
    """skills T10."""

    def test_the_markdown_header_splits_the_ops(self):
        narration, ops = turn_dsl.split_nar_ops(SKILLS_T10_RAW)
        self.assertNotIn("WALK", narration)
        self.assertNotIn("OPS", narration)
        self.assertTrue(ops.startswith("WALK east"))
        self.assertIn("##### Stookworth", narration)

    def test_a_heading_word_in_the_prose_is_not_the_header(self):
        narration, ops = turn_dsl.split_nar_ops("===NAR===\nThe ops of the guild are secret.\n")
        self.assertEqual(ops, "")


MAP_T6_RAW = ('===NAR===\nYou step through the gate onto the path.\n\n===OPS===\nWALK:east\n'
              'NPC_NEW:"Edmund Lightfoot", "familiar keeper", "on the path [[L2]]"\n')


class PlacePhraseIsNoRole(unittest.TestCase):
    """map T6."""

    def test_the_place_phrase_leaves_the_role(self):
        npc = turn_dsl.parse_dsl_turn(MAP_T6_RAW)["npcs"][0]
        self.assertEqual(npc["name"], "Edmund Lightfoot")
        self.assertEqual(npc["role"], "familiar keeper")
        self.assertNotIn("[[", npc["role"])


class LeakedEngineShapes(unittest.TestCase):
    """factions T19, T13; relationships T7; skills T10."""

    def test_the_stat_line_and_its_header_go(self):
        text = ("The woman recoils from your second punch, staggering backwards.\nYou see:\n"
                "a woman (H) - H: 19/20\nThe woman looks up at you with a glare of anger mixed with pain.")
        out, fixes = prose_state.repair_meta_leaks(text, names={"H": "Woman 1"})
        self.assertNotIn("19/20", out)
        self.assertNotIn("You see:", out)
        self.assertIn("glare of anger", out)

    def test_a_markdown_link_keeps_its_words_only(self):
        text = ("You enter the lodge. Behind the counter stands an older\n\n[ Arnulf Gilchrist [[A]] ]"
                "(https://doc.example.com/view/x/Lodge%20-%20People.md), a middle-aged innkeeper.")
        out, _ = prose_state.repair_meta_leaks(text, names={"A": "Arnulf Gilchrist"})
        self.assertNotIn("http", out)
        self.assertIn("Arnulf Gilchrist [[A]], a middle-aged innkeeper", out)

    def test_a_code_after_the_role_becomes_its_tag(self):
        text = "Is there someone here you care for?\nThe weaver C watches the exchange with mild interest."
        out, _ = prose_state.repair_meta_leaks(text, names={"B": "Idony Lacey", "C": "Payne Wick"})
        self.assertIn("The weaver [[C]] watches", out)

    def test_a_letter_label_after_its_noun_stays(self):
        text = "You pass the gate B and the ward C on your way."
        out, _ = prose_state.repair_meta_leaks(text, names={"B": "Idony Lacey", "C": "Payne Wick"})
        self.assertEqual(out, text)

    def test_header_marks_go_and_the_words_stay(self):
        out, _ = prose_state.repair_meta_leaks("A sign:\n\n##### Stookworth\nYou go on.", names={})
        self.assertIn("\nStookworth\n", out)
        self.assertNotIn("#", out)


class EngineWordIsNoSkill(unittest.TestCase):
    """relationships T1."""

    def test_band_is_no_skill(self):
        turn = turn_dsl.parse_dsl_turn("===NAR===\nYou greet her.\n\n===OPS===\nSKILL: DELTA 0, band fresh\n")
        self.assertEqual(turn["skill_changes"], [])

    def test_a_real_skill_still_lands(self):
        turn = turn_dsl.parse_dsl_turn('===NAR===\nYou haggle.\n\n===OPS===\nSKILL: "haggling" DELTA small\n')
        self.assertEqual([s["name"] for s in turn["skill_changes"]], ["haggling"])


class AModifierIsNoName(unittest.TestCase):
    """magic T11."""

    def test_stunned_the_toll_warden_keeps_the_label(self):
        _start()
        with connect().closing() as conn:
            warden = _numbered(conn, "Toll Warden", role="toll warden")
            text = ("You drive your fist into the warden's jaw. Stunned, the toll warden stumbles backwards a step "
                    "before catching himself.")
            world._repair_role_name_drift(conn, text)
            row = conn.execute("SELECT name FROM npcs WHERE id = ?", (warden["id"],)).fetchone()
            self.assertEqual(row["name"], warden["name"])

    def test_an_apposition_still_names_the_holder(self):
        _start()
        with connect().closing() as conn:
            digger = _numbered(conn, "Gravedigger", role="gravedigger")
            world._repair_role_name_drift(conn, "Nicolina, the gravedigger, leans on her spade.")
            row = conn.execute("SELECT name FROM npcs WHERE id = ?", (digger["id"],)).fetchone()
            self.assertEqual(row["name"], "Nicolina")


RELATIONSHIPS_T1_PROSE = (
    "You approach the stall of dried herbs and spices. A woman in a weaver's apron looks up from her wares.\n\n"
    "\"Good morning,\" you greet her with a smile. \"I am Maren, new to Cinderford. May I ask your name?\"\n\n"
    "The woman sets down her spindle. \"Welcome to our market.\"\n\n"
    "She eyes you appraisingly. \"I'm Idony Lacey. What brings a traveler like you to town this early?\""
)


class ASelfToldNameNamesTheOneAsked(unittest.TestCase):
    """relationships T1."""

    def test_the_op_person_binds_to_the_woman_asked(self):
        _start()
        with connect().closing() as conn:
            woman = _numbered(conn, "Woman", role="spice seller")
            conn.execute("UPDATE npcs SET role = '' WHERE id = ?", (woman["id"],))
            npcs = [{"name": "Idony Lacey", "role": "spice seller", "code": None}]
            bound = world._bind_new_to_numbered(conn, npcs, set(), narration=RELATIONSHIPS_T1_PROSE,
                                                addressed={woman["code"]})
            self.assertEqual(bound, [woman["code"].upper()])
            self.assertEqual(npcs[0]["code"], woman["code"])

    def test_the_players_own_line_tells_no_name(self):
        self.assertFalse(world._name_self_told('"I am Maren, new here," you say.', "Maren"))
        self.assertTrue(world._name_self_told(RELATIONSHIPS_T1_PROSE, "Idony Lacey"))

    def test_no_one_addressed_binds_nothing(self):
        _start()
        with connect().closing() as conn:
            _numbered(conn, "Woman")
            npcs = [{"name": "Idony Lacey", "role": "spice seller", "code": None}]
            self.assertEqual(world._bind_new_to_numbered(conn, npcs, set(), narration=RELATIONSHIPS_T1_PROSE), [])


class TheNamedFoeFollows(unittest.TestCase):
    """skills T13."""

    def test_the_cutpurse_the_line_names_is_the_one_shown_here(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            other = int(conn.execute("SELECT id FROM locations WHERE id != ? ORDER BY id LIMIT 1", (here,)).fetchone()[0]) \
                if conn.execute("SELECT 1 FROM locations WHERE id != ?", (here,)).fetchone() else None
            if other is None:
                conn.execute("INSERT INTO locations (code, name) VALUES ('L9', 'Outside')")
                other = int(conn.execute("SELECT id FROM locations WHERE code = 'L9'").fetchone()[0])
            cut = _numbered(conn, "Ragged Cutpurse", role="cutpurse", location_id=other)
            before = int(conn.execute("SELECT COUNT(*) FROM npcs").fetchone()[0])
            result = {"npcs": [], "_figures": {"cutpurse": {"figure": True, "hostile": True}}}
            prose = ("As you stand there considering your next move, a ragged cutpurse approaches from behind you, "
                     "eyeing you hungrily.")
            created = unnamed.file_figures(conn, result, prose, here, before, turn=14, focus={cut["code"]})
            self.assertEqual(created, [])
            self.assertEqual(int(conn.execute("SELECT COUNT(*) FROM npcs").fetchone()[0]), before)
            row = conn.execute("SELECT location_id FROM npcs WHERE id = ?", (cut["id"],)).fetchone()
            self.assertEqual(int(row["location_id"]), here)


class ThePlayersActGivenBack(unittest.TestCase):
    """map T12, skills T13; map T7 is left (a whole scene in the third person)."""

    def test_she_walks_west_is_you(self):
        out, changed = narration_pipeline.narrator_voice_to_second_person(
            "She walks west, following the main trade route out of Stookworth [[L2]]. You reach the gate.",
            "I walk west along the road until I reach the east gate of Stookworth and go in.")
        self.assertTrue(out.startswith("You walk west, following"))
        self.assertEqual(len(changed), 1)

    def test_she_lunged_kicking_him_is_you(self):
        out, _ = narration_pipeline.narrator_voice_to_second_person(
            "A ragged cutpurse approaches.\n\nShe lunged forward suddenly, kicking him hard in the ribs with a booted "
            "foot. The cutpurse stumbled back.", "I kick @F hard in the ribs.")
        self.assertIn("You lunged forward suddenly, kicking him hard in the ribs", out)

    def test_an_act_with_no_shared_words_is_left(self):
        text = "She walks down the main avenue of Stookworth [[L2]], lined with shops and inns."
        out, changed = narration_pipeline.narrator_voice_to_second_person(text, "I keep walking east along the road.")
        self.assertEqual(out, text)
        self.assertEqual(changed, [])

    def test_someone_else_doing_another_thing_is_left(self):
        text = "She kicked the bucket over with a clang."
        out, _ = narration_pipeline.narrator_voice_to_second_person(text, "I kick @F hard in the ribs.")
        self.assertEqual(out, text)


if __name__ == "__main__":
    unittest.main()
