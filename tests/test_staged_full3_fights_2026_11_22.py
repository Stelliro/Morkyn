"""Fight and engine-vs-prose faults from the third full staged 8B run (Hermes 3, build e35dfa4, 2026-11-22).

The lines, codes, names and prose below are the run's own (stage_fighting_b, stage_items_b, stage_map_c,
stage_factions_b, stage_magic_b, stage_relationships_b, stage_persist_c; brief turn T = trace file number - 1).

1. The engine's attack line stood beside a sentence saying the opposite ("You punch the merchant [[H]] in
   the ribs. You are too spent to land a blow on the merchant [[H]]."; map T11 "You punch the bandit
   squarely in the jaw" on a miss). Putting the line in takes the contradicting sentence out; a kick is
   "Your kick", never "Your fist".
2. A person at health 0 (knocked out, not dead) kept acting and speaking, and blows at him still rolled.
3. "Enough. I yield. I will not fight you any more." left the fight open until the quiet timeout.
4. Wrong checks: "throw a hard right hook" rolled ranged; "drive my elbow into the jaw" added vehicles; "as
   @A asked" rolled persuasion; with fighting off a punch rolled melee and cost energy.
5. "punch him hard in the face" found no target ("face"); "A bandit steps out ... punch the bandit hard"
   read "step" and "hard" as the nouns.
6. A fight closing raised Davlin from wary to friendly though the player had stabbed at him twice.
7. Codes and engine text in the prose: "the merchant [[H]] @H", the player's "@A" echoed, "worn boots
   [[I1]]!a worn item", "It's 09:51 in the morning on Day 1 of frontier fantasy where hedge magic is an."
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

_ENV = isolated_data_env(tempfile.mkdtemp(prefix="morkyn-full3-fights-"))
_SAVED_ENV: dict[str, str | None] = {}


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in _ENV})
    os.environ.update(_ENV)
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Maren", "player_public_name": "Maren", "start_location": "Stookworth",
                             "special_ability_origin": "none", "dice_checks_enabled": False})


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


from app import attack_intent as A  # noqa: E402
from app import attack_line  # noqa: E402
from app import interpreter  # noqa: E402
from app import world  # noqa: E402


def _row(id_: int, code: str, name: str, location_id: int, *, kind: str = "", number: int = 0, role: str = "",
         health: int = 21) -> dict:
    return {"id": id_, "code": code, "name": name, "location_id": location_id, "kind": kind, "kind_number": number,
            "role": role or (kind.lower() if kind else "villager"), "race": "human", "rank": "F",
            "attitude": "neutral", "health": health, "max_health": 21, "attack_min": 2, "attack_max": 6,
            "defense": 3, "dodge": 3, "died_turn": 0, "dead": 0, "stat_profile": {}}


def _state(here: dict, rows: list[dict], *, present: list[str], names: dict, addressed: list[str] | None = None,
           last: str = "", encounter: dict | None = None) -> dict:
    return {
        "current_location": dict(here),
        "locations": [{**here, "npcs": [copy.deepcopy(r) for r in rows]}],
        "player": {"level": 1, "health": 20, "max_health": 20},
        "inventory": [],
        "settings": {"playthrough_options": {}, **({"active_encounter": encounter} if encounter else {})},
        "active_encounter": encounter or {},
        "conversation_turn": {"addressed": addressed or [], "present": present,
                              "listening": [c for c in present if c not in (addressed or [])], "names": names},
        "last_narration": last,
    }


class Notes:
    def __init__(self):
        self.rows: list[dict] = []

    def __call__(self, area, decision, **detail):
        self.rows.append({"area": area, "decision": decision, **detail})

    def named(self, decision: str) -> list[dict]:
        return [r for r in self.rows if r["decision"] == decision]


class Asks:
    def __init__(self, reply: str = "No."):
        self.reply = reply
        self.calls: list[str] = []

    def __call__(self, phase, prompt, max_tokens):
        self.calls.append(phase)
        return self.reply


# The fighting stage's market (L1): Merchant 3 [[H]], Hugh [[K]], Avice Quarrel [[I]].
MERCH3 = _row(8, "H", "Merchant 3", 1, kind="Merchant", number=3, role="merchant")
HUGH = _row(11, "K", "Hugh", 1, role="merchant")
AVICE = _row(9, "I", "Avice Quarrel", 1, role="gravedigger")


def _spent(prose: str, line: str) -> tuple[str, Notes]:
    records = {"people": [dict(MERCH3), dict(HUGH), dict(AVICE)], "places": [], "player_line": line}
    notes = Notes()
    with mock.patch.object(interpreter, "_note", lambda event, **f: notes("interpreter", event, **f)):
        out = interpreter.show_spent_attack(prose, {"_spent_attack": {"code": "H", "name": "Merchant 3"}},
                                            interpreter.Matcher(records["people"], []), {}, records)
    return out, notes


def _rolled(prose: str, line: str, outcome: str, people: list[dict], code: str) -> tuple[str, dict, Notes]:
    records = {"people": [dict(p) for p in people], "places": [], "player_line": line}
    check = {"skill": {"code": "melee"}, "outcome": outcome, "natural": 3 if outcome.endswith("failure") else 17,
             "total": 5, "attack": {"code": code, "name": next(p["name"] for p in people if p["code"] == code)}}
    turn = {"skill_checks": [check], "_deterministic_combat": {"status": "resolved_player_attack",
                                                                "player_attack": {"weapon": "unarmed"},
                                                                "target": {"code": code}}}
    notes = Notes()
    report: dict = {}
    with mock.patch.object(interpreter, "_note", lambda event, **f: notes("interpreter", event, **f)):
        out = interpreter.show_attacks(prose, turn, interpreter.Matcher(records["people"], []), report, records, [])
    return out, report, notes


# --- 1. the engine's line replaces the sentence that says the opposite --------------------------------


FIGHT_T16 = "I punch Merchant 3 @H in the ribs."
FIGHT_T16_PROSE = (
    "You punch the merchant [[H]] in the ribs. He grunts and staggers back, clutching his side. \"Thief!\" he cries "
    "out. \"I'll have you hang for this!\"\n\nThe other merchants turn to look at the commotion."
)
FIGHT_T17 = "I strike Merchant 3 @H across the jaw with my fist."
FIGHT_T17_PROSE = (
    "You strike the merchant [[H]] across the jaw with your fist. The force of your blow sends him stumbling back "
    "into a stall stacked high with bolts of brightly colored fabric. The market erupts into shocked silence."
)
FIGHT_T18 = "I punch Merchant 3 @H again."
FIGHT_T18_PROSE = (
    "You land a solid punch on the merchant [[H]], who stumbles backwards and then glares at you, furious.\n\n"
    "The crowd around you murmurs angrily, but no one steps forward to make good on his threat yet."
)
FIGHT_T33 = "I punch Merchant 3 @H once more."
FIGHT_T33_PROSE = (
    "You punch the merchant [[H]] once more. Your fist connects solidly with their jaw, sending them reeling back "
    "against the stall behind them. The impact jars your own arm, leaving it aching and bruised.\n\n"
    "Around you, the market bustles as before."
)
FIGHT_T10 = "I kick Merchant 3 @H in the knee."
MAP_T11 = ("A bandit steps out of the trees, blocks the track and reaches for my purse. "
           "I punch the bandit hard in the jaw.")
MAP_T11_PROSE = (
    "You punch the bandit squarely in the jaw. The blow lands with a satisfying crack, and the bandit staggers back, "
    "clutching at his face as he trips over a root and falls hard on the muddy ground. You've got his attention now."
    "\n\nThe other bandits have seen enough."
)
BANDIT1 = _row(4, "C", "Bandit 1", 2, kind="Bandit", number=1, role="bandit")


class TheLineReplacesTheContradiction(unittest.TestCase):
    def test_fighting_t16_t18_the_spent_line_takes_the_landed_punch_out(self):
        for prose, line, landed in (
            (FIGHT_T16_PROSE, FIGHT_T16, "You punch the merchant [[H]] in the ribs."),
            (FIGHT_T17_PROSE, FIGHT_T17, "You strike the merchant [[H]] across the jaw with your fist."),
            (FIGHT_T18_PROSE, FIGHT_T18, "You land a solid punch on the merchant [[H]]"),
        ):
            out, notes = _spent(prose, line)
            self.assertIn("You are too spent to land a blow on", out, line)
            self.assertNotIn(landed, out, line)
            self.assertTrue(notes.named("spent_attack_line_added")[0]["replaced"], line)
        # Nothing else is cut: the reaction and the rest of the scene stay.
        out, _notes = _spent(FIGHT_T16_PROSE, FIGHT_T16)
        self.assertTrue(out.startswith("You are too spent to land a blow on the merchant [[H]]."))
        self.assertIn("He grunts and staggers back", out)
        self.assertIn("The other merchants turn to look", out)

    def test_fighting_t33_a_miss_takes_out_both_landing_sentences_only(self):
        out, report, notes = _rolled(FIGHT_T33_PROSE, FIGHT_T33, "failure", [MERCH3, HUGH], "H")
        self.assertNotIn("You punch the merchant [[H]] once more.", out)
        self.assertNotIn("Your fist connects solidly", out)
        self.assertIn("The impact jars your own arm", out)
        self.assertIn("Around you, the market bustles", out)
        beat = report["attack_beats"][0]["beat"]
        self.assertTrue(out.startswith(beat), out)
        self.assertEqual(len(report["attack_beats"][0]["replaced"]), 2)

    def test_map_t11_the_bandits_landed_punch_on_a_miss(self):
        out, report, _notes = _rolled(MAP_T11_PROSE, MAP_T11, "failure", [BANDIT1], "C")
        self.assertNotIn("You punch the bandit squarely in the jaw.", out)
        self.assertNotIn("The blow lands with a satisfying crack", out)
        self.assertIn("The other bandits have seen enough.", out)
        self.assertEqual(report["attack_beats"][0]["state"], "contradicted")

    def test_a_tried_blow_and_a_hit_are_left_alone(self):
        prose = "You swing a powerful haymaker at the startled merchant [[H]]. He ducks aside."
        out, report, _ = _rolled(prose, FIGHT_T18, "failure", [MERCH3], "H")
        self.assertIn("You swing a powerful haymaker", out)
        out, report, _ = _rolled(FIGHT_T16_PROSE, FIGHT_T16, "success", [MERCH3], "H")
        self.assertIn("You punch the merchant [[H]] in the ribs.", out)

    def test_fighting_t10_a_kick_is_named_a_kick(self):
        self.assertEqual(attack_line.blow_word(FIGHT_T10), "kick")
        check = {"skill": {"code": "melee"}, "outcome": "critical_failure", "natural": 1, "total": 2}
        line = attack_line.line_for(check, "the merchant [[H]]", "", attack_line.blow_word(FIGHT_T10))
        self.assertTrue(line.startswith("Your kick "), line)
        self.assertEqual(attack_line.blow_word("I drive my elbow into the jaw of Merchant 3 @H."), "elbow")
        # A punch keeps the old wording pool.
        self.assertIn(attack_line.senders("melee", "", attack_line.blow_word(FIGHT_T16))[0],
                      {"Your blow", "Your fist", "Your strike"})


# --- 2. knocked out is a state the narrator is told, and a blow at it rolls nothing ----------------------


class KnockedOutIsAState(unittest.TestCase):
    def _down_state(self) -> dict:
        down = {**MERCH3, "health": 0}
        return _state({"id": 1, "code": "L1", "name": "Market"}, [down, HUGH], present=["H", "K"],
                      names={"H": "Merchant 3", "K": "Hugh"})

    def test_the_narrator_gets_down_1_and_its_one_line(self):
        state = self._down_state()
        context = copy.deepcopy(state)
        interpreter.hold_context(state, context)
        self.assertEqual([p["code"] for p in context["the_down"]], ["H"])
        facts = interpreter.facts(context)
        self.assertTrue(any(f.endswith(interpreter.DOWN_FLAG) and "[[H]]" in f for f in facts), facts)
        self.assertEqual(interpreter.flag_rules(facts), [interpreter.DOWN_RULE])
        # The living carry no flag; a dead=0 person with health left is no one down.
        self.assertFalse(any("[[K]]" in f for f in facts))
        self.assertFalse(interpreter.is_down(HUGH))
        self.assertFalse(interpreter.is_down({**MERCH3, "health": 0, "max_health": 0}))
        self.assertFalse(interpreter.is_down({**MERCH3, "health": 0, "dead": 1}))

    def test_the_dsl_prompt_carries_the_rule_only_with_the_flag(self):
        from app import turn_dsl

        facts = ["The merchant [[H]] down=1"]
        self.assertIn(interpreter.DOWN_RULE, interpreter.flag_rules(facts))
        self.assertEqual(interpreter.flag_rules(["It is morning, 09:00."]), [])
        self.assertTrue(hasattr(turn_dsl, "facts_to_keep"))

    def test_a_blow_at_a_downed_person_is_noted_with_no_roll(self):
        from app import db

        notes = Notes()
        with db.connect().closing() as conn:
            conn.execute("INSERT INTO npcs (code, name, location_id, health, max_health, died_turn, dead) "
                         "VALUES ('ZD', 'Downed Dan', 1, 0, 21, 0, 0)")
            conn.commit()
        try:
            check = {"skill_code": "melee", "attack": {"code": "ZD", "name": "Downed Dan"}}
            other = {"skill_code": "persuasion", "social": True}
            with mock.patch("app.turn_ledger.note", notes):
                out = world._checks_without_downed(check, other, None, {})
            self.assertEqual(out, (None, other, None))
            self.assertTrue(notes.named("blow_at_downed_no_roll"))
            # The fight block on them is taken off too.
            mech = {"combat": {"status": "resolved_player_attack", "target": {"code": "ZD"}}}
            with mock.patch("app.turn_ledger.note", notes):
                off = world._combat_off_unmade_blow(mech, {}, False)
            self.assertEqual(off["combat"]["status"], "not_combat")
            self.assertEqual(notes.named("combat_off_unmade_blow")[0]["why"], "target_down")
        finally:
            with db.connect().closing() as conn:
                conn.execute("DELETE FROM npcs WHERE code = 'ZD'")
                conn.commit()


# --- 3. standing down closes the fight ------------------------------------------------------------------


FIGHT_T43 = 'I lower my fists, step back from Agnes Joliffe @M and say, "Enough. I yield. I will not fight you any more."'
MAGIC_T13 = 'I step back from @C with my hands open. "Enough. I\'ve no wish to fight further. Go your way." I let him leave.'


class StandingDownClosesTheFight(unittest.TestCase):
    def _turn(self, line: str, status: str = "not_combat") -> dict:
        from app.encounter_board import empty_board, merge_encounter

        board = empty_board() | {"active": True, "foes": [{"code": "M", "name": "Agnes Joliffe", "health": 9,
                                                           "health_known": True, "notes": [], "abilities": []}],
                                 "allies": [], "quiet_turns": 0}
        with mock.patch("app.turn_ledger.note", Notes()):
            return merge_encounter(board, {"turn": 44, "combat": {"status": status}, "moved": False,
                                           "player": {"name": "Maren", "health": 20, "max_health": 20},
                                           "present": [{"code": "M", "name": "Agnes Joliffe", "health": 9,
                                                        "max_health": 21}],
                                           "attempted": False, "narration": "Agnes lowers her fists.",
                                           "player_input": line})

    def test_fighting_t43_and_magic_t13_close_now(self):
        for line in (FIGHT_T43, MAGIC_T13):
            board = self._turn(line)
            self.assertFalse(board["active"], line)
            self.assertEqual(board["outcome"], "You stood down.")

    def test_a_foe_still_attacking_keeps_it_open(self):
        board = self._turn(FIGHT_T43, status="resolved_npc_attack")
        self.assertTrue(board["active"])

    def test_a_shout_to_yield_or_a_refusal_is_no_yield(self):
        from app.act_clauses import stands_down

        for line in ('"Yield!" I shout at the bandit.', "I will never yield.", "I yield the floor to Agnes.",
                     "I punch Merchant 3 @H again."):
            self.assertFalse(stands_down(line), line)


# --- 4. the check is the act's ---------------------------------------------------------------------------


class TheCheckIsTheActs(unittest.TestCase):
    def test_a_thrown_hook_is_no_ranged_roll(self):
        from app.skill_checks import infer_check_from_action

        for line in ("I throw a hard right hook at Merchant 3 @H.", "I throw a hard right hook at Elsabet @A."):
            self.assertNotEqual((infer_check_from_action(line, {}) or {}).get("skill_code"), "ranged", line)
        self.assertEqual(infer_check_from_action("I throw a stone at the bandit.", {})["skill_code"], "ranged")

    def test_driving_an_elbow_is_no_vehicles_roll(self):
        from app.skill_checks import infer_check_from_action

        self.assertNotEqual((infer_check_from_action("I drive my elbow into the jaw of Merchant 3 @H.", {}) or {})
                            .get("skill_code"), "vehicles")
        self.assertEqual(infer_check_from_action("I drive the cart to the mill.", {})["skill_code"], "vehicles")

    def test_as_at_a_asked_is_no_persuasion(self):
        from app.skill_checks import infer_check_from_action

        line = ("I take my post by the gate and watch the road carefully for bandits or anything out of place, "
                "as @A asked.")
        self.assertNotEqual((infer_check_from_action(line, {}) or {}).get("skill_code"), "persuasion")

    def test_fighting_off_drops_the_attack_roll(self):
        notes = Notes()
        off = {"fighting_enabled": False}
        attack = {"skill_code": "melee", "attack": {"code": "H"}}
        talk = {"skill_code": "persuasion", "social": True}
        with mock.patch("app.turn_ledger.note", notes):
            self.assertEqual(world._checks_without_fighting(attack, talk, None, off), (None, talk, None))
            self.assertEqual(world._checks_without_fighting(attack, talk, None, {}), (attack, talk, None))
        self.assertTrue(notes.named("attack_check_dropped_fighting_off"))
        pack = {"ok": True, "blocked": False, "kind": "general", "reasons": [],
                "before": {"energy": 0, "max_energy": 16, "fatigue": 10, "max_fatigue": 20}}
        self.assertIsNone(world._attack_spend_gate(pack, {"target": {"code": "H"}}, off))


# --- 5. a pronoun is the foe or the one being talked to; a body part is never the target -------------


ITEMS_T24 = "I walk up to Merchant 1 @E and punch him hard in the face."


class APronounFindsItsPerson(unittest.TestCase):
    MERCH1 = _row(5, "E", "Merchant 1", 1, kind="Merchant", number=1)
    BERT = _row(2, "B", "Bertram", 1, role="smith")
    AGNES = _row(3, "C", "Agnes", 1, role="baker")

    def test_items_t24_the_coded_man_off_the_scene_record(self):
        state = _state({"id": 1, "code": "L1", "name": "Market"}, [self.MERCH1, self.BERT], present=["B"],
                       names={"B": "Bertram"})
        check, report = A.decide(ITEMS_T24, state, None, Asks())
        self.assertEqual(check["attack"]["code"], "E")
        self.assertNotEqual(report.get("unknown_noun"), "face")

    def test_him_is_the_foe_else_the_one_addressed(self):
        rows = [self.MERCH1, self.BERT, self.AGNES]
        names = {"B": "Bertram", "C": "Agnes", "E": "Merchant 1"}
        here = {"id": 1, "code": "L1", "name": "Market"}
        fight = _state(here, rows, present=["B", "C", "E"], names=names,
                       encounter={"active": True, "foes": [{"code": "C", "name": "Agnes"}]})
        check, report = A.decide("I punch him hard in the face.", fight, None, Asks())
        self.assertEqual(check["attack"]["code"], "C")
        talk = _state(here, rows, present=["B", "C", "E"], names=names, addressed=["E"])
        check, _ = A.decide("I punch him hard in the face.", talk, None, Asks())
        self.assertEqual(check["attack"]["code"], "E")

    def test_map_t11_nouns_by_grammar(self):
        self.assertEqual(A.object_nouns(MAP_T11), ["bandit", "tree", "track", "bandit"])
        self.assertEqual(A.object_nouns("I punch the bandit squarely in the jaw."), ["bandit"])
        self.assertNotIn("face", A.object_nouns("punch him hard in the face"))
        # A description is kept: "the elderly woman", "the city guards in the yard".
        self.assertEqual(A.object_nouns("the elderly woman and the holy man"), ["woman", "man"])
        self.assertEqual(A.object_nouns("the city guards in the yard"), ["guard", "yard"])


# --- 6. a fight never warms someone the player struck ----------------------------------------------------


class AFightNeverWarmsTheStruck(unittest.TestCase):
    def test_factions_t16_davlin_stays_wary(self):
        from app import db
        from app.encounter_board import save_encounter

        notes = Notes()
        with db.connect().closing() as conn:
            conn.execute("INSERT INTO npcs (code, name, location_id, health, max_health, attitude) "
                         "VALUES ('ZF', 'Davlin', 1, 18, 21, 'wary')")
            save_encounter(conn, {"active": True, "foes": [{"code": "ZF", "name": "Davlin", "notes": ["hit"]}],
                                  "allies": [], "closed_turn": 0})
            conn.commit()
            row = conn.execute("SELECT * FROM npcs WHERE code = 'ZF'").fetchone()
            try:
                with mock.patch("app.turn_ledger.note", notes):
                    self.assertEqual(world._attitude_not_warmed_by_blows(conn, row, "friendly"), "wary")
                    self.assertEqual(world._attitude_not_warmed_by_blows(conn, row, "hostile"), "hostile")
                self.assertTrue(notes.named("attitude_raise_refused_struck"))
                save_encounter(conn, {"active": False, "foes": [], "allies": [], "closed_turn": 0})
                self.assertEqual(world._attitude_not_warmed_by_blows(conn, row, "friendly"), "friendly")
            finally:
                conn.execute("DELETE FROM npcs WHERE code = 'ZF'")
                save_encounter(conn, {"active": False, "foes": [], "allies": [], "closed_turn": 0})
                conn.commit()


# --- 7. codes and engine text in the prose -----------------------------------------------------------------


class CodesAndEngineText(unittest.TestCase):
    def test_the_runs_shapes_are_put_back(self):
        from app.prose_state import repair_meta_leaks

        names = {"A": "Theobald", "H": "Merchant 3"}
        out, fixes = repair_meta_leaks("You punch the merchant [[H]] @H once more. You back away from the merchant "
                                       "[[H]], @H, who keeps shouting.", names=names)
        self.assertNotIn("@H", out)
        self.assertIn("the merchant [[H]], who keeps shouting", out)
        out, _ = repair_meta_leaks('"No more fire, @A, my word on it," you say. Theobald [[A]] takes the worn boots '
                                   '[[I1]]!a worn item, looking you up and down.', names=names)
        self.assertIn('"No more fire, Theobald, my word on it,"', out)
        self.assertIn("the worn boots [[I1]], looking you up and down.", out)
        out, fixes = repair_meta_leaks(
            "You head toward a large house with River Guild banners hanging out front. It's 09:51 in the morning on "
            "Day 1 of frontier fantasy where hedge magic is an.\n\nAs you approach, a guard nods.", names=names)
        self.assertNotIn("Day 1", out)
        self.assertIn("River Guild banners", out)
        self.assertIn("As you approach", out)
        self.assertTrue(any(f["why"] == "engine_clock_line" for f in fixes))

    def test_unknown_codes_and_speech_about_days_stay(self):
        from app.prose_state import repair_meta_leaks

        out, _ = repair_meta_leaks('She says, "Meet me on Day 3 at 09:00." You nod. Ask @Q later.', names={})
        self.assertIn("Day 3 at 09:00", out)
        self.assertIn("@Q", out)


if __name__ == "__main__":
    unittest.main()
