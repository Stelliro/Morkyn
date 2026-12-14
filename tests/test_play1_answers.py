"""
Stell's answers of 2026-12-15 to the questions after the play1 playtest (campaign 73037763, 2026-12-14). No model runs;
the lines are the traces' own where there are any.

1. "yes an alias should take priority in introductions": an active alias, then the public name, then the name.
2. An event is handed to one paragraph: "yes, and the same for combat, except one paragraph per event, attempt and
   reaction". T6 (travel_ambush) had the event request in every beat's player_intent and beat 1 told the ambush.
3. "no, it should not, however directions should count": a traveller event is no help (T2: karma 0 -> 3, area +3,
   the traveller's trust +8); a person who tells the player the way is.
4. Row 184: T7's draft held "[[L4]]Ruined Tower" and "[[Cbandit_1]]A bandit emerges ...", and the beats were
   handed them ("[[L4]]Ruined Tower\\nCbandit_1A bandit emerges ...").
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir and helpers)

from app import llm, naming, narration_pipeline as np_  # noqa: E402


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


_DBS = [0]


def _fresh_db(stem: str) -> None:
    _DBS[0] += 1
    S._new_db(f"{stem}-{_DBS[0]}.db")


PLAYER = {"name": "Hild Sigrunarson", "public_name": "Hildr Skyforge", "title": "Skyforge Enchantress", "sex": "female"}
T3_INPUT = (
    "i introduce myself to the traveler and ask where she is heading.\n\nResolved player references: Conversation "
    "(engine decided) - the player is talking to a traveler [[I]] (named in the player's line). Only a traveler [[I]] "
    "answers the player.; traveler = a traveler (@Ctraveler_1, I, NPC)"
)


# --- 1: an alias first in an introduction -----------------------------------------------------------------------

class AliasFirstInIntroductions(unittest.TestCase):
    def setUp(self):
        _fresh_db("answers-naming")

    def _resolve(self, state: dict) -> dict:
        from app import world

        with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "off"}):
            return world.resolve_turn_naming({"player": PLAYER, "pacing": {"turn": 3}, **state}, T3_INPUT)

    def test_an_active_alias_is_the_name_given(self):
        resolved = self._resolve({"active_player_alias": {"alias": "Grey Wren", "active": 1}})
        self.assertEqual(resolved["kind"], "self")
        self.assertEqual(resolved["name"], "Grey Wren")
        for other in ("Hild Sigrunarson", "Hildr Skyforge", "Grey Wren"):
            self.assertIn(other, resolved["also"])

    def test_without_an_active_alias_the_public_name_then_the_name(self):
        self.assertEqual(self._resolve({"active_player_alias": {"alias": "Grey Wren", "active": 0}})["name"],
                         "Hildr Skyforge")
        self.assertEqual(self._resolve({})["name"], "Hildr Skyforge")
        from app import world

        with mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "off"}):
            plain = world.resolve_turn_naming(
                {"player": {"name": "Hild Sigrunarson"}, "pacing": {"turn": 3}}, T3_INPUT)
        self.assertEqual(plain["name"], "Hild Sigrunarson")

    def test_yesterdays_rules_hold_under_the_alias(self):
        resolved = self._resolve({"active_player_alias": {"alias": "Grey Wren", "active": 1}})
        # Any of the player's names already given: no line is added (T3's prose gave the public name).
        prose = 'You nod. "I\'m Hildr Skyforge, enchantress," you say.'
        self.assertEqual(naming.enforce_named_answer(prose, resolved), (prose, False))
        # A wrong name in the "you give your name" sentence is mended to the alias, in that one sentence.
        fixed, repaired = naming.enforce_named_answer("You introduce yourself as Brenna Vale. The wind rises.", resolved)
        self.assertTrue(repaired)
        self.assertEqual(fixed, "You introduce yourself as Grey Wren. The wind rises.")
        # Nothing given: the engine's line has the alias.
        fixed, _ = naming.enforce_named_answer("You introduce yourself with a warm smile.", resolved)
        self.assertTrue(fixed.endswith("You give your name: Grey Wren."))
        # A name the player typed is theirs.
        typed = dict(resolved, player_line='i introduce myself as "Brenna Vale"')
        prose = '"I\'m Brenna Vale," you say.'
        self.assertIn("Brenna Vale", naming.enforce_named_answer(prose, typed)[0])


# --- 2: the event to one beat; a fight's event, attempt and reaction -------------------------------------------

T6_INPUT = (
    "__event_request__: kind=travel_ambush\nforce=1 immutable=1\nsummary: Bandits try the path — organized pressure "
    "on the road.\ntrigger: travel:bandit_ambush\nworld_time: medieval fantasy with cyberpunk elements · Day 2 "
    "· 07:42\npayload_keys: \nshells: none\nnpc_codes: \nconstraints: this event already happened in the world "
    "clock/RNG; narrate it now; do not cancel a force/immutable event"
)
T6_DRAFT = (
    "You have been walking for over two hours when you hear the sound of hooves on stone. A traveler in worn leather "
    "armor approaches, leading a weary horse.\n\n"
    "\"Traveler,\" you call out as they near, \"is that road safe?\"\n\n"
    "The traveler pulls up their mount and looks at you with weary eyes. \"Not particularly,\" they sigh. \"Bandits "
    "have been bold today. I only barely escaped.\"\n\n"
    "The traveler nods, urges their horse onward, and soon disappears down the road to Cyberforge Landing.\n\n"
    "You consider the ruins. There is no telling whether bandits truly lurk there or if it was merely a warning of "
    "caution. With a determined stride you set off towards them, leaving the road behind for now."
)
T6_CONTEXT = {"current_location": {"name": "Outside Cyberforge Landing", "code": "L3"}, "narration_detail": "rich"}
FIGHT_OPEN = {"on": True, "foes": [{"code": "J", "name": "Bandit 1", "health": "21/21"}]}

T7_INPUT = "i punch the bandit"
T7_DRAFT = (
    "The air is crisp and cool, the sky clear blue as you step out from under the tower's shadow. You are on a "
    "stretch of road that winds through open plains towards Cyberforge Landing in the north. The journey ahead looks "
    "long - about 8 km or two hours on foot.\n\n[[L4]]Ruined Tower\n[[Cbandit_1]]A bandit emerges from the brush "
    "near the ruins, sword drawn. \"Hands up!\" they demand.\n\"Who are you?\" you call back, keeping your hands "
    "visible as you gauge their stance and readiness for a fight. The road ahead is empty - no travelers or help in "
    "sight."
)
# A draft that tells the blow, from the T7 beats' own sentences.
T7_DRAFT_WITH_BLOW = (
    "A bandit emerges from the brush near the ruins, sword drawn. \"Hands up!\" they demand.\n\n"
    "You punch the bandit square in the jaw. Your fist connects solidly with their jaw.\n\n"
    "The bandit staggers back into the overgrown brush and raises the sword again. The two travelers keep their "
    "distance by the tower wall."
)
T7_CONTEXT = {
    "current_location": {"name": "Ruined Tower", "code": "L4"},
    "narration_detail": "rich",
    "mechanics_context": {"combat": {"status": "resolved_player_attack", "target": {"code": "J", "name": "Bandit 1"}},
                          "act_outcome": {"act": "punch the bandit", "outcome": "success", "means": "it works"}},
}


def _briefs(context: dict, player_input: str, draft_text: str) -> tuple[dict, list[dict]]:
    budget = np_.plan_paragraph_budget(context, player_input)
    with tempfile.TemporaryDirectory() as tmp:
        ledger = np_.NarrationLedger(turn=6, player_input=player_input, budget=budget)
        ledger.path = Path(tmp) / "ledger.json"
        briefs = np_.build_paragraph_briefs(budget, context, player_input, ledger, "", draft={"narration": draft_text})
    return budget, briefs


def _told_the_event(brief: dict) -> bool:
    return str(brief.get("player_intent") or "").startswith("__event_request__")


class EventToOneBeat(unittest.TestCase):
    def test_t6_the_event_goes_to_the_act_beat_only(self):
        budget, briefs = _briefs(T6_CONTEXT, T6_INPUT, T6_DRAFT)
        self.assertEqual(budget["beat_roles"][:2], ["establish", "act"])
        self.assertGreaterEqual(len(briefs), 3)
        self.assertEqual(budget["beat_parts"], [])
        told = [b["beat_index"] for b in briefs if _told_the_event(b)]
        self.assertEqual(told, [2], [b["player_intent"][:60] for b in briefs])
        self.assertEqual(briefs[0]["player_intent"], "", "the lead-up is not handed the event")
        self.assertNotIn("reply_status", briefs[0])
        for brief in briefs[2:]:
            self.assertEqual(brief["reply_status"], np_.REPLY_GIVEN_NOTE)
            self.assertTrue(brief["player_intent"].startswith("Already answered above: "))
        self.assertNotIn("reply_status", briefs[1])

    def test_two_beats_hand_the_event_to_the_last(self):
        self.assertEqual(np_.event_beat_index(["establish", "pressure"]), 1)
        self.assertEqual(np_.event_beat_index(["establish", "act", "react", "consequence", "pressure"]), 1)

    def test_a_player_turn_is_unchanged(self):
        _budget, briefs = _briefs({"current_location": {"name": "Ruined Tower", "code": "L4"}, "narration_detail": "rich"},
                                  "i look at the ruins", T6_DRAFT)
        self.assertTrue(all(b["player_intent"].startswith("i look at the ruins") for b in briefs))


class FightOneParagraphPerPart(unittest.TestCase):
    def test_an_ambush_turn_is_the_event_and_the_reaction(self):
        context = dict(T6_CONTEXT, mechanics_context={"fight_open": FIGHT_OPEN, "combat": {"status": "not_combat"}})
        budget, briefs = _briefs(context, T6_INPUT, T6_DRAFT)
        self.assertEqual(budget["beat_parts"], ["event", "reaction"])
        self.assertEqual(len(briefs), 2)
        self.assertTrue(_told_the_event(briefs[0]))
        self.assertEqual(briefs[1]["reply_status"], np_.REPLY_GIVEN_NOTE)

    def test_t7_the_blow_is_the_attempt_and_what_follows_is_the_reaction(self):
        # A blow is no craft act (prose_state.declared_act); a rolled act's outcome rides the same way, so the
        # handing is checked with one in place.
        with mock.patch("app.prose_state.declared_act", return_value={"phrase": "punch the bandit"}):
            budget, briefs = _briefs(T7_CONTEXT, T7_INPUT, T7_DRAFT_WITH_BLOW)
        self.assertEqual(budget["beat_parts"], ["attempt", "reaction"])
        self.assertEqual(budget["beat_roles"], ["act", "react"])
        attempt, reaction = briefs
        self.assertIn("You punch the bandit square in the jaw.", attempt["draft_slice"])
        self.assertIn("Your fist connects solidly with their jaw.", attempt["draft_slice"])
        self.assertTrue(reaction["draft_slice"].startswith("The bandit staggers back"))
        self.assertNotIn("punch", reaction["draft_slice"])
        self.assertEqual(attempt["player_act"], "punch the bandit")
        self.assertIn("act_outcome", attempt)
        self.assertTrue([c for c in attempt["must_cover"] if c.startswith("Respond to player intent")])
        for key in ("player_act", "act_outcome"):
            self.assertNotIn(key, reaction)
        self.assertEqual(reaction["reply_status"], np_.REPLY_GIVEN_NOTE)
        self.assertFalse([c for c in reaction["must_cover"] if c.startswith("Respond to player intent")])

    def test_a_draft_without_the_blow_is_cut_by_length(self):
        _budget, briefs = _briefs(T7_CONTEXT, T7_INPUT, T7_DRAFT)
        self.assertEqual(len(briefs), 2)
        self.assertTrue(all(b["draft_slice"] for b in briefs))

    def test_a_wait_during_a_fight_keeps_the_usual_plan(self):
        context = dict(T6_CONTEXT, mechanics_context={"fight_open": FIGHT_OPEN})
        self.assertIsNone(np_.fight_beat_parts(context, "__wait_request__: 30 minutes"))
        self.assertIsNone(np_.fight_beat_parts(T6_CONTEXT, T7_INPUT), "no fight: no fight plan")
        self.assertEqual(np_.fight_beat_parts(context, "i shout at the bandits to leave"), ["attempt", "reaction"])

    def test_the_fight_plan_is_not_sent_to_the_depth_retry(self):
        budget = np_.plan_paragraph_budget(T7_CONTEXT, T7_INPUT)
        floor = max(400, int(budget["soft_total_chars"] * 0.65))
        self.assertLessEqual(floor, 2 * budget["chars_per_paragraph"]["min"])


# --- 3: meeting a traveller is not help; directions are --------------------------------------------------------

class DirectionsAreHelp(unittest.TestCase):
    def setUp(self):
        _fresh_db("answers-help")
        from app.db import connect
        from app.world import create_shell_npc

        with connect().closing() as conn:
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            self.npc = create_shell_npc(conn, self.here, role="traveler")
            conn.commit()
        self.code = str(self.npc["code"])

    def _trust(self) -> int:
        return int(S._scalar("SELECT trust FROM npcs WHERE code = ?", self.code) or 0)

    def _karma(self) -> int:
        return int(S._scalar("SELECT karma FROM player WHERE id = 1") or 0)

    def _area(self) -> dict:
        from app import world
        from app.db import connect

        with connect().closing() as conn:
            return dict(world._settings(conn).get("area_reputation") or {})

    def test_t2_a_traveller_event_is_no_help(self):
        """T2, world event travel_traveler, no player line: karma 0 -> 3 and area +3 were written."""
        from app import world

        trust, area = self._trust(), self._area()
        payload = {"npc_code": self.code, "wary_not_evil": True,
                   "shells": [{"code": self.code, "role": "traveler", "attitude": "wary"}]}
        with S._notes() as notes:
            rep = world._maybe_apply_event_help_reputation(kind="travel_traveler", payload=payload)
        self.assertIsNone(rep)
        self.assertEqual(self._trust(), trust)
        self.assertEqual(self._area(), area)
        self.assertEqual(self._karma(), 0)
        self.assertTrue([n for n in notes if n[:2] == ("reputation", "event_meeting_not_help")], notes)

    def test_a_told_direction_is_the_tellers_help_once(self):
        sys.path.insert(0, str(ROOT / "tests"))
        import test_local_intel as LI
        from app.db import connect
        from app.local_intel import apply_turn_intel
        from app.tile_world import _save_map_payload, generate_scaled_world, get_map

        generate_scaled_world(preset_id="ash_plain", seed=4, density_percent=20, notice_percent=0)
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            px, py = int(chart["player"]["x"]), int(chart["player"]["y"])
            chart["theme"] = "medieval"
            chart["cities"] = [{"id": "C1", "name": "Harth", "cells": [
                LI._cell(px, py, 32, [LI._district("food", "Granary Ward", [4, 4], 2, ["food"])], seed=3)]}]
            _save_map_payload(chart, conn=conn)
            conn.commit()
        trust, area = self._trust(), self._area()
        with S._notes() as notes:
            with connect().closing() as conn:
                said = apply_turn_intel(conn, "where can I buy some food", 1)
                conn.commit()
        self.assertIn("map marks", said)
        self.assertEqual(self._trust(), trust + 8)
        moved = {k: v for k, v in self._area().items() if v != area.get(k)}
        self.assertEqual(list(moved.values()), [3], self._area())
        self.assertEqual(self._karma(), 0, "the player did not act: karma stays")
        self.assertTrue([n for n in notes if n[:2] == ("reputation", "direction_help_counted")], notes)
        # The same answer again marks nothing new and is not counted again.
        with connect().closing() as conn:
            apply_turn_intel(conn, "where can I buy some food", 2)
            conn.commit()
        self.assertEqual(self._trust(), trust + 8)

    def test_a_refused_direction_is_no_help(self):
        from app.local_intel import _count_direction_help

        self.assertIsNone(_count_direction_help(None, {"told": True, "teller": ""}))


# --- 4: row 184, engine text in the draft the beats are handed -------------------------------------------------

class Row184DraftEngineText(unittest.TestCase):
    def test_t7_the_heading_and_the_handle_are_cut(self):
        text, cut = np_.clean_draft_engine_text(T7_DRAFT)
        self.assertNotIn("[[L4]]Ruined Tower", text)
        self.assertNotIn("bandit_1", text)
        self.assertIn("\nA bandit emerges from the brush near the ruins, sword drawn.", text)
        self.assertIn("[[L4]]Ruined Tower", cut)
        self.assertIn("[[Cbandit_1]]", cut)

    def test_the_label_repairs_form_is_cut_too(self):
        """What the beats were handed: the label repair had unwrapped the handle into the next word."""
        text, _cut = np_.clean_draft_engine_text("[[L4]]Ruined Tower\nCbandit_1A bandit emerges from the brush.")
        self.assertEqual(text, "A bandit emerges from the brush.")
        text, _cut = np_.clean_draft_engine_text("Ruined Tower [[L4]]Ruined Tower\nThe tower [[L4]] leans.")
        self.assertEqual(text, "The tower [[L4]] leans.", "a sentence keeps its code")

    def test_the_label_repair_drops_a_handle_instead_of_unwrapping_it(self):
        out = llm._repair_prose_entity_labels("[[Cbandit_1]]A bandit emerges from the brush.", {"J": "Bandit 1"})
        self.assertNotIn("bandit_1", out)
        self.assertIn("A bandit emerges", out)
        self.assertIn("Bertram Yates", llm._repair_prose_entity_labels("[[Bertram Yates]] waves.", {}))

    def test_no_beat_is_handed_the_engine_text(self):
        _budget, briefs = _briefs(T7_CONTEXT, T7_INPUT, T7_DRAFT)
        for brief in briefs:
            for key in ("draft_slice", "scene_draft"):
                self.assertNotIn("bandit_1", brief[key])
                self.assertNotIn("[[L4]]Ruined Tower", brief[key])


if __name__ == "__main__":
    unittest.main()
