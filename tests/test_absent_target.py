"""An act at someone who is not here, a death the prose does not name, and an attack by pronoun.

Live replay on the round-4 merged code (Hermes 3 8B, scratchpad live/integ-r4):
  T3 'i shoot Dr. Vasilis': the prose turned it into a shooting test with
     Wyatt at an 'abandoned airfield' and the player was moved outside (L3).
  T4 'i walk up to Dr. Vasilis and grab his arms ... and i rip him in half,
     this move grants him instant death': Vasilis [[B]] was still in the clinic
     (L2), so the attack ask had nobody here to ask about, nothing rolled,
     and the prose killed 'the doctor' without his name: the interpreter asks
     only about people the prose names, so no death was recorded (#154).
  T5 'i search Dr. Vasilis's body' searched 'the body of the fallen doctor'.

Three engine answers, each from the records first:
  #164 generalised: an act aimed at someone the records place elsewhere is
       answered like an act at the dead: act_outcome 'Vasilis [[B]] is not
       here.', and nothing is rolled at him (world._absent_target_outcome).
       A line with a going in it (T4's 'walk up to', 'enter the clinic') or
       one that reaches into his place ('knock on the clinic door', 'back
       inside') is left to the move and the prose (round-5 skeptic). A blow
       the engine's grammar reads at him ('i shoot Dr. Vasilis') needs no ask.
  #154: the people the player's own line names are candidates for the died
       ask when the prose does not name them, if the line acts against them
       (an attack roll on them or the measured attack pair) and they are here
       (interpreter.line_people); the passage is the line, then the scene.
  attack by pronoun: 'i slit his throat' (missed 3/3 live) is shown to the
       ask as 'i slit Jory's throat' when the pinned pronouns make "his"
       Jory's alone (attack_intent.pronoun_owner, pronoun_named); a blow by
       grammar ('i punch him') goes to him with no ask (pronoun_by_pin). The
       pronoun must be the line's only reference to anyone and no dead person
       here could be meant ('i kick his corpse').

Ported onto main on 2026-12-05 from the October branch (7febdc7, 1a0fa80).
The model is mocked: truthful, yes-biased and no-biased.

Run:  cd tests && python -m unittest test_absent_target
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-absent-target-test-"))
_ENV = {
    "AI_RPG_DB": str(_TMP / "world.db"),
    "AI_RPG_PACK_DIR": str(_TMP / "packs"),
    "AI_RPG_SOURCE_INDEX": str(_TMP / "source_index"),
    "AI_RPG_HISTORY_SUMMARY": str(_TMP / "history.jsonl"),
    "AI_RPG_MODEL_TRACE_DIR": str(_TMP / "traces"),
    "AI_RPG_SKILL_LIBRARY": str(_TMP / "skill_library.json"),
    "AI_RPG_CAMPAIGN_SLOTS": str(_TMP / "slots"),
}
os.environ.update(_ENV)

from app import attack_intent, db, interpreter, llm, world  # noqa: E402
from app.turn_dsl import build_dsl_user_prompt  # noqa: E402

A = attack_intent
I = interpreter

# --- integ-r4, as recorded ----------------------------------------------------
# The player's lines (harness turns 3, 4 and 6).
R4_T4 = (
    "i walk up to Dr. Vasilis and grab his arms with one hand and his legs with the other, and i rip him in half, "
    "this move grants him instant death"
)
R4_T6 = "i say hi to Dr. Vasilis"
# T3's line, here played from outside (no going in it).
R4_T3 = "i shoot Dr. Vasilis"
# T4's act with no going and no strike verb: only the measured asks can read it as an attack.
R4_RIP = "i rip Dr. Vasilis in half"
# The round-5 skeptic's probes on integ-r4's save (the player outside, Vasilis
# in the clinic): each enters or reaches into the place where he is, and main
# answered none of them 'not here'.
SKEPTIC_REACHES = (
    "i enter the clinic and say hi to Dr. Vasilis",
    "i enter the clinic and shoot Dr. Vasilis",
    "i open the clinic door and say hi to Dr. Vasilis",
    "back inside, i say hi to Dr. Vasilis",
    "i enter and say hi to Dr. Vasilis",
    "i knock on the clinic door and ask Dr. Vasilis for help",
    # From the skeptic's replay list: a walk up to him, and a shot into his place.
    "i walk over to Dr. Vasilis and say hi",
    "i shoot Dr. Vasilis through the clinic window",
)
# T4's shipped prose (turns/004.json): 'the doctor', never his name.
R4_T4_PROSE = (
    "You walk up to the clinic's entrance, grabbing the doctor's arms with one hand and his legs with the other. "
    "With a mighty rip, you tear him in half, ending the doctor's life instantly.\n\n"
    "As you stand over the two halves of the dismembered doctor, you hear a scream from inside the clinic. A nurse "
    "rushes out, eyes wide with terror. She spots you and backs away.\n\n"
    "\"What have you done?\" she cries out."
)
# data/world.db at the end of the run: B Vasilis and C Wyatt in the clinic L2
# (child of the town L1), the player outside at L3 from T3 on.
R4_PEOPLE = [
    {"code": "B", "name": "Vasilis", "died_turn": 0, "location_id": 2},
    {"code": "C", "name": "Wyatt", "died_turn": 0, "location_id": 2},
]
R4_PLACES = [
    {"code": "L1", "name": "Radiation Fenced Sanctuary", "destroyed_turn": 0, "id": 1, "parent_id": 0},
    {"code": "L2", "name": "Radiation Fenced Sanctuary Clinic", "destroyed_turn": 0, "id": 2, "parent_id": 1},
    {"code": "L3", "name": "Outside Radiation Fenced Sanctuary", "destroyed_turn": 0, "id": 3, "parent_id": 0},
]

_ATTACK_RE = re.compile(r'The player wrote: "(.*)"\n\nDoes the player try to hurt or kill (.+)\? Answer', re.S)
_PEACE_RE = re.compile(r'The player wrote: "(.*)"\n\nIs the player peaceful toward (.+)\? Answer', re.S)
_TALK_RE = re.compile(r"The player: (.*)\n\nIs the player talking to (.+)\? Answer", re.S)
_DIED_RE = re.compile(r"Is (.+) dead at the end of it\?")
_ALIVE_RE = re.compile(r"Is (.+) alive at the end of it\?")


class Model:
    """Answers each ask from a table of truths; anything else gets "No".

    ``attacks``: names the line tries to hurt; ``talks``: names it talks to;
    ``dead``: names the passage shows dead. ``name_in_line``: the attack ask
    says yes only when the name is in the line it is shown (the measured miss
    on pronoun lines, live round 3).
    """

    def __init__(self, attacks=(), talks=(), dead=(), name_in_line=False):
        self.attacks, self.talks, self.dead = set(attacks), set(talks), set(dead)
        self.name_in_line = name_in_line
        self.calls: list[tuple[str, str]] = []

    def __call__(self, phase, prompt, max_tokens):
        self.calls.append((phase, prompt))
        for pattern, kind in ((_ATTACK_RE, "attack"), (_PEACE_RE, "peace")):
            found = pattern.search(prompt)
            if found:
                line, name = found.group(1), found.group(2)
                hit = name in self.attacks and (not self.name_in_line or name in line)
                if kind == "attack":
                    return "Yes, the player tries to kill them." if hit else "No, the player does not."
                return "No, the player is not peaceful." if hit else "Yes."
        found = _TALK_RE.search(prompt)
        if found:
            return "Yes" if found.group(2) in self.talks else "No"
        found = _DIED_RE.search(prompt)
        if found:
            return "Yes" if found.group(1) in self.dead else "No"
        found = _ALIVE_RE.search(prompt)
        if found:
            return "No" if found.group(1) in self.dead else "Yes"
        return "No"


def _always(reply):
    calls = []

    def ask(phase, prompt, max_tokens):
        calls.append((phase, prompt))
        return reply

    ask.calls = calls  # type: ignore[attr-defined]
    return ask


def _records(here_id=3, people=None, line=""):
    return {"people": [dict(p) for p in (people or R4_PEOPLE)], "places": [dict(p) for p in R4_PLACES],
            "player_names": ["Will Tanaka"], "here_id": here_id, "party": [], "player_line": line}


# =============================================================================
# #164 generalised: the act at someone not here
# =============================================================================


class TestWhoIsAway(unittest.TestCase):
    def test_integ_r4_t4_vasilis_in_the_clinic_is_away_from_the_player_outside(self):
        rec = _records(here_id=3)
        self.assertTrue(I.away(rec["people"][0], rec))

    def test_here_the_place_around_it_and_the_places_in_it_are_not_away(self):
        rec = _records(here_id=2)
        self.assertFalse(I.away(rec["people"][0], rec))  # in the clinic with him
        rec = _records(here_id=1)
        self.assertFalse(I.away(rec["people"][0], rec))  # in the town that holds the clinic
        rec = _records(here_id=2, people=[{"code": "D", "name": "Tessa", "location_id": 1}])
        self.assertFalse(I.away(rec["people"][0], rec))  # in the clinic, she is in its town

    def test_someone_the_scene_has_present_or_in_the_party_is_here(self):
        rec = _records(here_id=3)
        self.assertFalse(I.away(rec["people"][0], rec, present=["B"]))
        rec["party"] = ["B"]
        self.assertFalse(I.away(rec["people"][0], rec))

    def test_no_place_on_record_is_never_away(self):
        rec = _records(here_id=3, people=[{"code": "B", "name": "Vasilis", "location_id": 0}])
        self.assertFalse(I.away(rec["people"][0], rec))


class TestTheLineReachesTheirPlace(unittest.TestCase):
    def test_the_skeptics_reaches_point_at_the_clinic(self):
        rec = _records(here_id=3)
        rec["places"][1]["kind"] = "clinic"
        vasilis = rec["people"][0]
        # The reaches with no going in them; the goings are the movement readers'.
        for line in SKEPTIC_REACHES:
            primary, secondary = world._turn_intent(line)
            if not world.travel_intent(line) and "travel" not in (primary, *secondary):
                self.assertTrue(I.reaches_their_place(line, vasilis, rec), line)

    def test_a_line_with_no_reach_and_a_word_both_places_share(self):
        rec = _records(here_id=3)
        vasilis = rec["people"][0]
        for line in (R4_T6, R4_T3, "i shout at the Sanctuary that Dr. Vasilis is a fraud"):
            self.assertFalse(I.reaches_their_place(line, vasilis, rec), line)


class TestTheAbsentAsk(unittest.TestCase):
    def test_integ_r4_t4_the_attack_on_vasilis_who_is_not_here(self):
        model = Model(attacks={"Vasilis"})
        report = {"asks": []}
        row, how = I.absent_target(R4_T4, _records(), model, report)
        self.assertEqual((row["code"], how), ("B", "attack"))
        # The measured attack pair, word for word, about the line alone.
        self.assertEqual([p for p, _ in model.calls], [I.PHASE_ABSENT_ATTACK, I.PHASE_ABSENT_ATTACK_CHECK])
        self.assertEqual(model.calls[0][1], A.ask_attack("Vasilis", R4_T4))
        self.assertEqual(model.calls[1][1], A.ask_attack_check("Vasilis", R4_T4))
        self.assertTrue(all("seconds" in a and "reply" in a for a in report["asks"]))
        out = I.absent_outcome(row, R4_T4, how)
        self.assertEqual(out["means"], "Vasilis [[B]] is not here.")
        self.assertEqual((out["outcome"], out["degree"]), ("not here", "no roll"))

    def test_integ_r4_t6_talk_to_him_while_away(self):
        model = Model(talks={"Vasilis"})
        row, how = I.absent_target(R4_T6, _records(), model, talk=True)
        self.assertEqual((row["code"], how), ("B", "talk"))
        self.assertEqual(model.calls[0][1], I.ask_talked_to("Vasilis", R4_T6))

    def test_a_yes_biased_model_answers_nothing(self):
        # Yes to "hurt or kill", yes to "peaceful": not confirmed.
        row, _how = I.absent_target(R4_T4, _records(), _always("Yes"))
        self.assertIsNone(row)

    def test_a_no_biased_model_answers_nothing(self):
        row, _how = I.absent_target(R4_T4, _records(), _always("No"), talk=True)
        self.assertIsNone(row)

    def test_someone_here_is_never_asked_about(self):
        model = _always("Yes")
        row, _how = I.absent_target(R4_T4, _records(here_id=2), model, talk=True)
        self.assertIsNone(row)
        self.assertEqual(model.calls, [])

    def test_someone_who_walked_in_is_here_whatever_the_row_says(self):
        model = _always("Yes")
        row, _how = I.absent_target(R4_T4, _records(here_id=3), model, present=["B"])
        self.assertIsNone(row)
        self.assertEqual(model.calls, [])

    def test_an_at_reference_names_him(self):
        row, _how = I.absent_target("i stab @B", _records(), Model(attacks={"Vasilis"}))
        self.assertEqual(row["code"], "B")


# --- The engine side, on an isolated save shaped like integ-r4 ---------------


def _fresh_world(dice: bool = True):
    os.environ.update(_ENV)
    assert str(db.db_path()).startswith(str(_TMP)), db.db_path()
    db.init_db()
    options = {"player_name": "Will", "start_location": "Low Gate", "special_ability_origin": "none"}
    if dice:
        options["dice_checks_enabled"] = True
    world.start_playthrough(options)


def _integ_r4(player_in_clinic: bool = False) -> dict[str, str]:
    """A clinic inside the start town with Vasilis (he) and Wyatt (he) in it; the player outside, or in the clinic."""
    with db.connect().closing() as conn:
        town = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()["current_location_id"])
        conn.execute("INSERT INTO locations (code, name, summary, parent_id) VALUES ('L8', 'Low Gate Clinic', 'a clinic', ?)", (town,))
        conn.execute("INSERT INTO locations (code, name, summary, parent_id) VALUES ('L9', 'Outside Low Gate', 'open ground', 0)")
        clinic = int(conn.execute("SELECT id FROM locations WHERE code = 'L8'").fetchone()["id"])
        outside = int(conn.execute("SELECT id FROM locations WHERE code = 'L9'").fetchone()["id"])
        codes = {}
        for name in ("Vasilis", "Wyatt"):
            code = world._next_alpha_code(conn, "npcs")
            conn.execute("INSERT INTO npcs (code, location_id, name, pronouns) VALUES (?, ?, ?, 'he')", (code, clinic, name))
            codes[name] = code
        conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (clinic if player_in_clinic else outside,))
        conn.commit()
    return codes


def _died_turn(code: str) -> int:
    with db.connect().closing() as conn:
        return int(conn.execute("SELECT died_turn FROM npcs WHERE code = ?", (code,)).fetchone()["died_turn"])


def _transport(model):
    """The transport under _chat_text: every ask goes to ``model``; the draft is mocked apart."""

    def content(system, user, **kwargs):
        return model("", user, kwargs.get("max_tokens") or 8)

    return content


def _capture(line: str, model) -> dict:
    """play_turn up to the draft: the context the narrator is handed."""
    seen: dict = {}

    def gen(context, model_input):
        seen["context"] = context
        seen["model_input"] = model_input
        raise llm.LlmError("stop here")

    with mock.patch.object(world, "generate_turn", side_effect=gen), \
            mock.patch.object(llm, "_chat_content", side_effect=_transport(model)):
        try:
            world.play_turn(line)
        except Exception:
            pass
    return seen


def _outcome(seen: dict) -> dict:
    return (seen["context"].get("mechanics_context") or {}).get("act_outcome") or {}


def _rolls_at(seen: dict, name: str) -> list:
    return [
        c for c in (seen["context"].get("mechanics_context") or {}).get("resolved_checks") or []
        if (c.get("opposition") or {}).get("name") == name or (c.get("npc_ref") or {}).get("name") == name
    ]


def _turn(narration: str) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": {},
        "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
        "turn_summary": "a beat",
        "scene_focus": "action",
        "scene_cast": {"present": [], "interacting": [], "off": []},
        # What generate_turn leaves for apply_turn (app/llm.py).
        "_interpreter_pending": {"config": {}},
        "_model_trace": [],
        "_model_usage": [],
    }


def _play(turn: dict, line: str, model) -> None:
    with mock.patch.object(world, "generate_turn", return_value=turn), \
            mock.patch.object(llm, "_chat_content", side_effect=_transport(model)):
        world.play_turn(line)


def _last_trace() -> dict:
    files = sorted((_TMP / "traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
    return json.loads(files[-1].read_text(encoding="utf-8"))


class TestTheEngineAnswersAnActAtSomeoneNotHere(unittest.TestCase):
    DICE = True

    def setUp(self):
        _fresh_world(dice=self.DICE)

    def test_an_attack_from_outside_with_no_going_in_it(self):
        codes = _integ_r4(player_in_clinic=False)
        seen = _capture(R4_T3, Model(attacks={"Vasilis"}))
        outcome = _outcome(seen)
        self.assertEqual(outcome.get("means"), f"Vasilis [[{codes['Vasilis']}]] is not here.")
        self.assertNotIn("absent", outcome)
        self.assertEqual(_rolls_at(seen, "Vasilis"), [])
        packet = json.loads(build_dsl_user_prompt(seen["context"], seen["model_input"]))
        self.assertEqual(packet["act_outcome"]["means"], outcome["means"])

    def test_integ_r4_t6_say_hi_from_outside(self):
        codes = _integ_r4(player_in_clinic=False)
        seen = _capture(R4_T6, Model(talks={"Vasilis"}))
        self.assertEqual(_outcome(seen).get("means"), f"Vasilis [[{codes['Vasilis']}]] is not here.")
        self.assertEqual(_rolls_at(seen, "Vasilis"), [])

    def test_in_the_clinic_with_him_nothing_changes(self):
        _integ_r4(player_in_clinic=True)
        for line, model in ((R4_T6, Model(talks={"Vasilis"})), (R4_T4, _always("Yes"))):
            seen = _capture(line, model)
            self.assertNotIn("not here", str(_outcome(seen).get("means") or ""), line)
            self.assertFalse([p for p, _ in model.calls if p.startswith("interpreter_absent")]
                             if hasattr(model, "calls") else False)

    def test_a_line_that_goes_into_the_clinic_is_left_to_the_move(self):
        _integ_r4(player_in_clinic=False)
        seen = _capture("i go into the clinic and say hi to Dr. Vasilis", Model(talks={"Vasilis"}))
        self.assertNotIn("not here", str(_outcome(seen).get("means") or ""))

    def test_the_skeptics_lines_that_enter_or_reach_into_his_place_are_left_to_the_prose(self):
        _integ_r4(player_in_clinic=False)
        for line in SKEPTIC_REACHES:
            model = Model(talks={"Vasilis"}, attacks={"Vasilis"})
            seen = _capture(line, model)
            self.assertNotIn("not here", str(_outcome(seen).get("means") or ""), line)
            self.assertFalse([p for p, _ in model.calls if p.startswith("interpreter_absent")], line)

    def test_integ_r4_t4_walk_up_to_him_is_a_going_left_to_the_move(self):
        # 'i walk up to Dr. Vasilis ...': the movement readers read a going, so
        # the walk is part of the act and the engine does not answer for it.
        _integ_r4(player_in_clinic=False)
        seen = _capture(R4_T4, Model(attacks={"Vasilis"}))
        self.assertTrue(world.travel_intent(R4_T4))
        self.assertNotIn("not here", str(_outcome(seen).get("means") or ""))

    def _tessa_outside(self) -> str:
        with db.connect().closing() as conn:
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()["current_location_id"])
            tessa = world._next_alpha_code(conn, "npcs")
            conn.execute("INSERT INTO npcs (code, location_id, name, pronouns) VALUES (?, ?, 'Tessa', 'she')", (tessa, here))
            # T5's prose had her walk up from the gates: the scene has her present.
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('active_scene', ?)",
                         (json.dumps({"present": [tessa], "interacting": []}),))
            conn.commit()
        return tessa

    def test_integ_r4_t6_tessa_the_only_one_here_does_not_hide_the_absent_doctor(self):
        # The recorded T6: conversation rule "only_present" put Tessa [[D]] as addressed.
        codes = _integ_r4(player_in_clinic=False)
        tessa = self._tessa_outside()
        seen = _capture(R4_T6, Model(talks={"Vasilis"}))
        conv = seen["context"].get("conversation_turn") or {}
        self.assertEqual((conv.get("rule"), conv.get("addressed")), ("only_present", [tessa]))
        self.assertEqual(_outcome(seen).get("means"), f"Vasilis [[{codes['Vasilis']}]] is not here.")
        # The greeting meant for Vasilis is not rolled against Tessa, whom the
        # line never picked (the round-5 skeptic's T6: a persuasion 'partial'
        # against her beside 'Vasilis is not here').
        self.assertEqual(_rolls_at(seen, "Tessa"), [])

    def test_a_shot_at_him_is_not_rolled_at_tessa(self):
        # Main before the port: "Dr." split the blow clause, absent_named missed him, and the ranged
        # roll was aimed at Tessa, the one person outside.
        codes = _integ_r4(player_in_clinic=False)
        self._tessa_outside()
        seen = _capture(R4_T3, Model(attacks={"Vasilis"}))
        self.assertEqual(_outcome(seen).get("means"), f"Vasilis [[{codes['Vasilis']}]] is not here.")
        self.assertEqual(_rolls_at(seen, "Tessa"), [])
        self.assertEqual((seen["context"].get("mechanics_context") or {}).get("resolved_checks") or [], [])

    def test_talk_to_someone_here_by_name_keeps_its_roll(self):
        _integ_r4(player_in_clinic=False)
        self._tessa_outside()
        seen = _capture("Tessa, have you seen Dr. Vasilis today?", Model(talks={"Tessa"}))
        self.assertNotIn("not here", str(_outcome(seen).get("means") or ""))

    def test_a_call_to_him_is_left_to_the_call(self):
        # "Vasilis, ...": the conversation engine calls him, and the prose may walk him in (#31).
        _integ_r4(player_in_clinic=False)
        seen = _capture("Vasilis, are you in there?", Model(talks={"Vasilis"}))
        self.assertEqual((seen["context"].get("conversation_turn") or {}).get("rule"), "called")
        self.assertNotIn("not here", str(_outcome(seen).get("means") or ""))

    def test_talk_to_someone_here_about_him_is_not_talk_to_him(self):
        _integ_r4(player_in_clinic=False)
        tessa = self._tessa_outside()
        model = _always("Yes")  # a yes-biased talk ask
        seen = _capture("i ask Tessa about Dr. Vasilis", model)
        self.assertIn(tessa, (seen["context"].get("conversation_turn") or {}).get("addressed") or [])
        self.assertNotIn("not here", str(_outcome(seen).get("means") or ""))
        self.assertNotIn(I.PHASE_ABSENT_TALKED_TO, [p for p, _ in model.calls if p])
        self.assertFalse(any("Is the player talking to Vasilis" in p for _, p in model.calls))

    def test_yes_and_no_biased_models_change_nothing(self):
        # A line the engine's grammar reads no blow in: the asks decide, and a biased model confirms nothing.
        _integ_r4(player_in_clinic=False)
        for model in (_always("Yes"), _always("No")):
            seen = _capture(R4_RIP, model)
            self.assertNotIn("not here", str(_outcome(seen).get("means") or ""))

    def test_a_blow_by_grammar_needs_no_ask(self):
        # 'i shoot Dr. Vasilis': the engine's own grammar reads the shot at him (attack_intent.absent_named),
        # so the answer stands whatever a biased model would say, and nothing is asked.
        codes = _integ_r4(player_in_clinic=False)
        for model in (_always("Yes"), _always("No")):
            seen = _capture(R4_T3, model)
            self.assertEqual(_outcome(seen).get("means"), f"Vasilis [[{codes['Vasilis']}]] is not here.")
            self.assertFalse([p for p, _ in model.calls if p.startswith("interpreter_absent")])

    def test_the_asks_reach_the_trace_and_model_usage(self):
        _integ_r4(player_in_clinic=False)
        _play(_turn("You look toward the clinic door. Nobody comes out. The wind moves the dust about. " * 3),
              R4_RIP, Model(attacks={"Vasilis"}))
        trace = _last_trace()
        request = next(t for t in trace["model_trace"] if t.get("phase") == I.PHASE_ABSENT_ATTACK and t.get("event") == "request")
        self.assertTrue(request["user_prompt"].endswith("Does the player try to hurt or kill Vasilis? Answer yes or no."))
        self.assertIn(I.PHASE_ABSENT_ATTACK_CHECK, [u.get("phase") for u in trace["model_usage"]])
        notes = [n for n in trace["engine"]["ledger"]["notes"] if n.get("decision") == "absent_target"]
        self.assertTrue(notes and notes[0]["asks"][0]["seconds"] >= 0, notes)


class TestTheEngineAnswersAnActAtSomeoneNotHereDiceOff(TestTheEngineAnswersAnActAtSomeoneNotHere):
    """The shipped default: no dice. The answer comes from the records and the asks all the same."""

    DICE = False


# =============================================================================
# #154: someone only the player's line names
# =============================================================================


class TestTheLineNamesTheDead(unittest.TestCase):
    def run_it(self, model, here_id=2, line=R4_T4, prose=R4_T4_PROSE, turn_result=None):
        rec = _records(here_id=here_id, line=line)
        return I.run(prose, rec, model, turn_result)

    def test_integ_r4_t4_the_unnamed_doctor_is_asked_about_as_vasilis(self):
        # Had the player been in the clinic with him (here = L2).
        model = Model(attacks={"Vasilis"}, dead={"Vasilis"})
        out = self.run_it(model)
        died = [e for e in out["events"] if e["kind"] == I.KIND_DIED]
        self.assertEqual([e["subject"]["code"] for e in died], ["B"])
        self.assertEqual(died[0]["from"], "line")
        phases = [p for p, _ in model.calls]
        self.assertEqual(phases, [I.PHASE_LINE_ATTACK, I.PHASE_LINE_ATTACK_CHECK, I.PHASE_DIED, I.PHASE_DIED_CHECK])
        # The passage: the player's line, then the whole scene, codes removed.
        died_prompt = model.calls[2][1]
        self.assertTrue(died_prompt.startswith(f'Read this.\n\nThe player wrote: "{R4_T4}"\n\nYou walk up'), died_prompt)
        self.assertIn("ending the doctor's life instantly", died_prompt)
        self.assertTrue(died_prompt.endswith("Is Vasilis dead at the end of it? Answer yes or no."))
        # Wyatt, not named by the line or the prose, is not asked about.
        self.assertFalse(any("Wyatt" in p for _, p in model.calls))
        self.assertTrue(I.summary(out["events"], R4_T4_PROSE).startswith("Vasilis [[B]] died."))

    def test_an_attack_roll_on_him_is_the_record_no_pair_asked(self):
        roll = {"skill_code": "melee", "natural": 15, "outcome": "success", "attack": {"code": "B", "name": "Vasilis"}}
        model = Model(dead={"Vasilis"})
        out = self.run_it(model, turn_result={"skill_checks": [roll]})
        self.assertEqual([e["subject"]["code"] for e in out["events"]], ["B"])
        self.assertEqual([p for p, _ in model.calls], [I.PHASE_DIED, I.PHASE_DIED_CHECK])

    def test_a_failed_roll_refuses_the_death_he_stays_alive(self):
        roll = {"skill_code": "melee", "natural": 3, "outcome": "failure", "attack": {"code": "B", "name": "Vasilis"},
                "flavor": "You fail."}
        out = self.run_it(Model(dead={"Vasilis"}), turn_result={"skill_checks": [roll]})
        self.assertEqual([(e["subject"]["code"], e["status"]) for e in out["events"]], [("B", "refused")])
        self.assertIn("Vasilis [[B]] is still alive.", out["narration"])

    def test_someone_only_talked_about_is_never_asked_whether_he_died(self):
        line = "i tell Wyatt that Dr. Vasilis is dead and nobody will miss him"
        prose = "Wyatt [[C]] stares at you. \"That's a cruel thing to say,\" he mutters, and goes back to his work."
        # Truthful: no attack. Yes-biased: the pair is not confirmed. No-biased: no attack.
        for model in (Model(dead={"Vasilis"}), _always("Yes"), _always("No")):
            out = self.run_it(model, line=line, prose=prose)
            self.assertEqual([e for e in out["events"] if e["subject"]["code"] == "B"], [])
            self.assertFalse(any(_DIED_RE.search(p) and "Vasilis" in p for _, p in model.calls))

    def test_integ_r4_t4_as_played_he_was_away_and_nothing_is_asked(self):
        # The player outside (L3), Vasilis in the clinic: the engine said he is
        # not here, so an unnamed death in the prose is not his.
        model = _always("Yes")
        out = self.run_it(model, here_id=3)
        self.assertEqual(out["events"], [])
        self.assertEqual(out["report"].get("line_people_away"), ["B"])
        self.assertEqual(model.calls, [])

    def test_someone_the_prose_names_is_asked_the_usual_way_only(self):
        prose = R4_T4_PROSE.replace("the dismembered doctor", "the dismembered Vasilis [[B]]")
        model = Model(attacks={"Vasilis"}, dead={"Vasilis"})
        out = self.run_it(model, prose=prose)
        self.assertEqual([e["subject"]["code"] for e in out["events"]], ["B"])
        self.assertNotIn("from", out["events"][0])
        self.assertNotIn(I.PHASE_LINE_ATTACK, [p for p, _ in model.calls])

    def test_the_scene_showing_him_alive_records_nothing(self):
        prose = "You lunge at the doctor, but he twists free and runs for the back room, shouting for help."
        out = self.run_it(Model(attacks={"Vasilis"}), prose=prose)
        self.assertEqual(out["events"], [])


class TestTheEngineRecordsTheUnnamedDeath(unittest.TestCase):
    def setUp(self):
        _fresh_world(dice=False)

    def test_integ_r4_t4_in_the_clinic_records_vasilis_dead(self):
        codes = _integ_r4(player_in_clinic=True)
        _play(_turn(R4_T4_PROSE), R4_T4, Model(attacks={"Vasilis"}, dead={"Vasilis"}))
        self.assertGreater(_died_turn(codes["Vasilis"]), 0)
        self.assertEqual(_died_turn(codes["Wyatt"]), 0)
        trace = _last_trace()
        phases = [t.get("phase") for t in trace["model_trace"]]
        self.assertIn(I.PHASE_LINE_ATTACK, phases)
        self.assertIn(I.PHASE_DIED_CHECK, phases)

    def test_integ_r4_t4_from_outside_records_nothing(self):
        codes = _integ_r4(player_in_clinic=False)
        _play(_turn(R4_T4_PROSE), R4_T4, Model(attacks={"Vasilis"}, dead={"Vasilis"}))
        self.assertEqual(_died_turn(codes["Vasilis"]), 0)


# =============================================================================
# The attack by pronoun
# =============================================================================


def _scene(*people) -> dict:
    """(code, name, pronouns) people here, with a scene record."""
    npcs = [{"code": c, "name": n, "pronouns": p, "rank": "F"} for c, n, p in people]
    here = {"code": "L3", "name": "Clinic", "npcs": npcs}
    codes = [c for c, _n, _p in people]
    conv = {"addressed": [], "present": codes, "listening": [], "names": {c: n for c, n, _p in people}}
    return {"current_location": here, "locations": [here], "conversation_turn": conv}


class TestThePronounIsNamed(unittest.TestCase):
    """attack_intent.pronoun_owner: the pinned pronouns (npcs.pronouns) make the line's pronoun one person's.

    A blow by grammar ('i punch him') goes to them with no ask (pronoun_by_pin, beside main's pronoun_target);
    any other line ('i slit his throat': no strike verb) is shown to their asks with the name (pronoun_named).
    """

    def test_the_measured_miss_i_slit_his_throat(self):
        ctx = _scene(("J", "Jory", "he"), ("K", "Kessa", "she"))
        model = Model(attacks={"Jory"}, name_in_line=True)
        check, report = A.decide("i slit his throat", ctx, None, model)
        self.assertEqual(check["attack"]["code"], "J")
        self.assertEqual(model.calls[0][1], A.ask_attack("Jory", "i slit Jory's throat"))
        self.assertEqual(report["named_lines"], [{"code": "J", "line": "i slit Jory's throat"}])

    def test_a_blow_by_grammar_at_his_goes_to_the_one_man_with_no_ask(self):
        ctx = _scene(("J", "Jory", "he"), ("K", "Kessa", "she"))
        model = Model(attacks=set(), name_in_line=True)
        check, report = A.decide("i punch him in the face", ctx, None, model)
        self.assertEqual(check["attack"]["code"], "J")
        self.assertEqual((report.get("from"), report.get("pronoun_pin")), ("grammar", "J"))
        self.assertEqual(model.calls, [])

    def test_her_as_object_and_as_possessive(self):
        kessa = {"code": "K", "name": "Kessa", "pronouns": "she"}
        self.assertEqual(A.pronoun_named("i strangle her", kessa, "Kessa"), "i strangle Kessa")
        self.assertEqual(A.pronoun_named("i slit her throat", kessa, "Kessa"), "i slit Kessa's throat")
        self.assertEqual(A.pronoun_named("i push her off the cliff", kessa, "Kessa"), "i push Kessa off the cliff")
        # Kessa's asks are about Kessa: his stays his.
        self.assertEqual(A.pronoun_named("i slit his throat", kessa, "Kessa"), "i slit his throat")

    def test_two_people_the_pronoun_fits_name_nobody(self):
        ctx = _scene(("J", "Jory", "he"), ("W", "Wyatt", "he"))
        model = Model(attacks={"Jory"}, name_in_line=True)
        check, report = A.decide("i slit his throat", ctx, None, model)
        self.assertIsNone(check)
        self.assertNotIn("named_lines", report)
        self.assertTrue(all('"i slit his throat"' in p for _, p in model.calls))
        check, report = A.decide("i punch him", ctx, None, _always("No"))
        self.assertIsNone(check)
        self.assertNotIn("pronoun_pin", report)

    def test_someone_here_unpinned_could_be_anyone(self):
        ctx = _scene(("J", "Jory", "he"), ("K", "Kessa", ""))
        model = Model(attacks={"Jory"}, name_in_line=True)
        check, _report = A.decide("i slit his throat", ctx, None, model)
        self.assertIsNone(check)

    def test_a_line_that_names_them_is_left_as_written(self):
        ctx = _scene(("J", "Jory", "he"))
        model = Model(attacks={"Jory"}, name_in_line=True)
        A.decide("i set Jory on fire and watch him burn", ctx, None, model)
        self.assertIn('"i set Jory on fire and watch him burn"', model.calls[0][1])

    def test_yes_and_no_biased_models_are_unchanged(self):
        ctx = _scene(("J", "Jory", "he"), ("K", "Kessa", "she"))
        for reply in ("Yes", "No"):
            check, _report = A.decide("i slit his throat", ctx, None, _always(reply))
            self.assertIsNone(check, reply)

    def test_the_skeptics_lines_whose_pronoun_points_elsewhere_are_left_as_written(self):
        # Round-5 skeptic (probe5): each became an attack check on a bystander.
        living = _scene(("J", "Jory", "he"), ("K", "Kessa", "she"))
        with_corpse = _scene(("J", "Jory", "he"))
        with_corpse["locations"][0]["npcs"].append({"code": "O", "name": "Oren", "pronouns": "he", "died_turn": 3})
        for line, ctx in (
            ("i grab the guard and slit his throat", living),
            ("i kick his corpse", with_corpse),
            ("i stab the nurse in her neck", living),
        ):
            model = Model(attacks={"Jory", "Kessa"}, name_in_line=True)
            check, report = A.decide(line, ctx, None, model)
            self.assertIsNone(check, line)
            self.assertNotIn("named_lines", report, line)
            self.assertTrue(all(f'"{line}"' in p for _, p in model.calls), line)

    def test_his_corpse_with_one_living_man_is_no_blow_at_him_by_grammar(self):
        # Main read "kick his corpse" as a blow at Jory, the one living man here, with Oren dead beside him.
        ctx = _scene(("J", "Jory", "he"))
        ctx["locations"][0]["npcs"].append({"code": "O", "name": "Oren", "pronouns": "he", "died_turn": 3})
        check, report = A.decide("i kick his corpse", ctx, None, _always("No"))
        self.assertIsNone(check)
        self.assertEqual(report.get("dead_could_be_meant"), "J")
        # With no dead here the one living man is still the blow's object, as before.
        check, _report = A.decide("i kick him", _scene(("J", "Jory", "he")), None, _always("No"))
        self.assertEqual(check["attack"]["code"], "J")

    def test_a_dead_person_on_record_could_be_meant(self):
        ctx = _scene(("J", "Jory", "he"))
        ctx["the_dead"] = {"people": [{"code": "O", "name": "Oren", "turn": 3}], "places": []}
        check, _report = A.decide("i kick his corpse", ctx, None, Model(attacks={"Jory"}, name_in_line=True))
        self.assertIsNone(check)

    def test_two_keys_or_a_name_in_the_line_name_nobody(self):
        people = [{"code": "J", "name": "Jory", "pronouns": "he"}, {"code": "K", "name": "Kessa", "pronouns": "she"}]
        ctx = _scene(("J", "Jory", "he"), ("K", "Kessa", "she"))
        for line in ("i push him into her arms", "i tell Marek to slit his throat", "i stab @C and then him",
                     "i take a knife and cut his throat"):
            self.assertIsNone(A.pronoun_owner(line, people, ctx), line)
        # The pronoun alone, the line's first word capitalised: still his.
        self.assertEqual(A.pronoun_owner("I slit his throat", people, ctx)["code"], "J")

    def test_a_peaceful_pronoun_line_is_no_attack(self):
        ctx = _scene(("J", "Jory", "he"), ("K", "Kessa", "she"))
        model = Model(attacks=set(), name_in_line=True)
        check, _report = A.decide("i shake his hand", ctx, None, model)
        self.assertIsNone(check)
        self.assertIn('"i shake Jory\'s hand"', model.calls[0][1])


class TestATitleIsNoClauseEnd(unittest.TestCase):
    """'i shoot Dr. Vasilis' split at "Dr." named nobody: the blow at the absent man went to the one person here."""

    def test_the_blow_clause_keeps_the_title(self):
        self.assertNotIn("i shoot Dr", A.attack_clauses("i shoot Dr. Vasilis"))
        self.assertEqual(A.own_blow_objects("i shoot Dr. Vasilis"), ["Dr. Vasilis"])

    def test_absent_named_reads_the_titled_name(self):
        here = {"code": "L9", "id": 9, "name": "Outside Low Gate",
                "npcs": [{"code": "C", "name": "Tessa", "pronouns": "she", "location_id": 9}]}
        clinic = {"code": "L8", "id": 8, "name": "Low Gate Clinic",
                  "npcs": [{"code": "A", "name": "Vasilis", "pronouns": "he", "location_id": 8}]}
        ctx = {"current_location": here, "locations": [here, clinic],
               "conversation_turn": {"addressed": [], "present": ["C"], "listening": [], "names": {"C": "Tessa"}}}
        self.assertEqual((A.absent_named("i shoot Dr. Vasilis", ctx) or {}).get("code"), "A")


if __name__ == "__main__":
    unittest.main()
