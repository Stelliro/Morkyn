"""Health, checks and standing, from the eighth full staged 8B run (2026-11-23).

Evidence: playtest-runs/2026-11-23-full8/stage_<name>/run1/data*/model_traces (trace file number = turn + 1).

fighting T12 (FAIL): "I throw a hard right hook at Osric Sallow @B." with the op "HP -2" took the player
                     20 -> 18; the prose shows no harm to the player.
items T17, T33; factions T2; persist T2: a plain price question, a side asked, a job asked for, each
                     scored "rude" by the tone ask (affinity -3).
relationships T10:   "I stand quietly and watch the crowd" rolled stealth.
persist T7:          "I keep my guard up against @F" rolled defense and made a Defense skill row.
magic T11:           "ATTITUDE opposed to Toll Wardens." made bystander Bryony opposed to the player.
relationships T9:    shoving and punching Ned with fighting off moved no standing.
relationships T5:    trust written with no npc_player_relationships row.
fighting T17:        "sleep for eight hours" beside a hostile foe, the fight still on, healed and passed 8 hours.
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
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged8-checks-")))

from app import kind_acts, turn_dsl, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.encounter_board import save_encounter  # noqa: E402
from app.skill_checks import infer_check_from_action  # noqa: E402


def _start():
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": "Cinderford Market",
                             "special_ability_origin": "none"})


class Notes:
    def __init__(self):
        self.calls: list[tuple] = []

    def __call__(self, area, decision, **detail):
        self.calls.append((area, decision, detail))

    def decisions(self):
        return [c[1] for c in self.calls]


def _person(conn, code, name, *, attitude="neutral", trust=0, role="porter"):
    here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0] or 1)
    conn.execute("DELETE FROM npcs WHERE code = ?", (code,))
    conn.execute(
        "INSERT INTO npcs (code, location_id, name, role, attitude, trust, health, max_health, attack_min,"
        " attack_max, defense, dodge) VALUES (?, ?, ?, ?, ?, ?, 21, 21, 2, 6, 3, 3)",
        (code, here, name, role, attitude, trust),
    )
    row = conn.execute("SELECT id FROM npcs WHERE code = ?", (code,)).fetchone()
    conn.execute("DELETE FROM npc_player_relationships WHERE npc_id = ?", (int(row["id"]),))
    return int(row["id"])


# --------------------------------------------------------------- 1. a health loss needs a cause

FIGHT_T12 = "I throw a hard right hook at Osric Sallow @B."
FIGHT_T12_PROSE = (
    "The young alchemist's runner looks up from his book, startled by your approach.\n\n"
    "You throw a hard right hook at Osric Sallow [[B]], connecting solidly with his jaw. Your blow finds its mark "
    "on Osric Sallow [[B]]. The force of the punch sends him stumbling backward, holding his mouth and glaring "
    "daggers at you as the bouncer moves in to grab you from across the room."
)


class AHealthLossNeedsACause(unittest.TestCase):
    """fighting T12: the model's damage band stands only on harm to the player in the kept prose."""

    def setUp(self):
        _start()

    def _resolve(self, line, result):
        notes = Notes()
        with connect().closing() as conn, mock.patch("app.turn_ledger.note", notes):
            world.resolve_turn_bands(conn, result, turn=13, options={}, player_input=line)
        return notes

    def test_the_hook_at_osric_costs_the_player_nothing(self):
        result = {"player": {"health_delta": -2, "health_band": "-small"}, "narration": FIGHT_T12_PROSE}
        notes = self._resolve(FIGHT_T12, result)
        self.assertNotIn("health_delta", result["player"])
        self.assertIn("health_loss_dropped_no_cause", notes.decisions())

    def test_a_blow_on_the_player_or_a_hurt_shown_still_costs(self):
        for prose in ("Osric's fist slams into your jaw.", "He punches you in the gut.",
                      "You wince as pain shoots up your arm.", "The wolf bites your leg."):
            result = {"player": {"health_band": "-small"}, "narration": prose}
            self._resolve(FIGHT_T12, result)
            self.assertLess(result["player"].get("health_delta", 0), 0, prose)

    def test_a_miss_or_the_players_own_blow_is_no_harm(self):
        for prose in ("He swings at you but misses.", "Your blow connects with the toll warden [[C]].",
                      "The toll warden's hand closes around your arm."):
            self.assertEqual(world._harm_to_player_in_prose(prose), "", prose)

    def test_a_server_authored_injury_is_not_asked(self):
        result = {"player": {"health_delta": -3}, "_server_authored": ["player.health_delta"],
                  "narration": "You climb the wall."}
        self._resolve("I climb the wall.", result)
        self.assertEqual(result["player"]["health_delta"], -3)


# --------------------------------------------------------------- 2. no rude verdict without a judgment

ITEMS_T17 = 'I say to Tilda @C, "I am thirsty. Name your price for one cup of wine, in copper."'
ITEMS_T33 = 'I say to Maud Hooper @F, "How much for three wooden pegs? Name your price for the three."'
FACTIONS_T2 = ('"Which side do you stand with, @A, the River Guild or the Toll Wardens? I would rather stand with '
               'honest river folk," I say.')
PERSIST_T2 = ('"A delivery, @A," I say. "Do you have a message or a parcel that needs carrying for the River Guild '
              'past the toll wardens? Name the job and the wage and I will do it."')
INSULT = ('I sneer at Ned and say, "On second thought, you are a lazy, stupid oaf, and your family should be '
          'ashamed of you."')


class NoRudeVerdictWithoutAJudgment(unittest.TestCase):
    """The 8B answered "rude" to a price question; the engine finds whether the words can be rude."""

    def setUp(self):
        _start()
        self.asked: list[str] = []

        def ask(system, user):
            self.asked.append(system)
            return "Rude."

        self.previous = kind_acts.set_ask(ask)

    def tearDown(self):
        kind_acts.set_ask(self.previous)

    def _record(self, line, code):
        with connect().closing() as conn:
            npc_id = _person(conn, code, f"Seller {code}", trust=0)
            conn.commit()
            written = kind_acts.record(conn, {"narration": "She thinks."}, line, {"addressed": [code]})
            rel = conn.execute("SELECT affinity FROM npc_player_relationships WHERE npc_id = ?", (npc_id,)).fetchone()
        return written, rel

    def test_plain_questions_and_asks_are_never_rude(self):
        for line, code in ((ITEMS_T17, "C"), (ITEMS_T33, "F"), (FACTIONS_T2, "A"), (PERSIST_T2, "A")):
            self.asked.clear()
            written, rel = self._record(line, code)
            self.assertEqual(written, [], line)
            self.assertIsNone(rel, line)
            self.assertNotIn("rude", self.asked[0], line)

    def test_an_insult_still_reads_rude(self):
        written, rel = self._record(INSULT, "A")
        self.assertEqual(written[0]["kind"], "rude")
        self.assertLess(int(rel["affinity"]), 0)

    def test_the_judgment_reader(self):
        self.assertTrue(kind_acts.judges_person("Your toll is theft."))
        self.assertTrue(kind_acts.judges_person("Frankly, I think your stable is filthy."))
        self.assertTrue(kind_acts.judges_person("You have the look of a cutpurse."))
        self.assertFalse(kind_acts.judges_person("Name your price for the three."))


# --------------------------------------------------------------- 3. a check needs its cause

RELATIONSHIPS_T10 = "I stand quietly and watch the crowd pass through the market for a while."
PERSIST_T7 = ('I keep my guard up against @F but call to the guard. "@A, you said the River Guild always needs '
              'extra hands. Give me one job to carry past the toll wardens and name its pay, and I will take it."')
PERSIST_T6_PROSE = (
    "The tinker stares at you, his eyes wide with shock. He clutches at his jaw, wincing in pain as he stumbles "
    "back.\n\n\"Th-thieving bilge rat!\" Madoc [[F]] sputters. Your fist hits Madoc [[F]]. \"What's gotten into "
    "you?\"\n\nYou stand your ground, fists still raised.\n\nMadoc [[F]] glares at you, but after a tense moment he "
    "reaches for his money pouch. He pulls out several coins and tosses them at your feet.\n\n\"Here, take it!\" "
    "Madoc [[F]] snarls as the coins clink on the ground. \"But this isn't over, thief!\"\n\nYou let the coins lie "
    "where they fall, not lowering your guard as you eye the tinker warily."
)


class ACheckNeedsItsCause(unittest.TestCase):

    def test_standing_quietly_rolls_no_stealth(self):
        self.assertNotEqual((infer_check_from_action(RELATIONSHIPS_T10, {}) or {}).get("skill_code"), "stealth")

    def test_a_stated_aim_or_a_quiet_move_still_rolls_stealth(self):
        for line in ("I step off the road and creep quietly through the bracken, trying to move without being "
                     "seen or heard.", "I move quietly along the hedge.", "I edge along the wall to pass unnoticed."):
            self.assertEqual((infer_check_from_action(line, {}) or {}).get("skill_code"), "stealth", line)

    def test_a_guard_up_with_no_blow_coming_rolls_no_defense(self):
        ctx = {"npcs": [{"code": "F", "name": "Madoc"}, {"code": "A", "name": "Crider"}],
               "last_narration": PERSIST_T6_PROSE}
        inferred = infer_check_from_action(PERSIST_T7, ctx)
        self.assertEqual((inferred or {}).get("skill_code"), "defense")
        notes = Notes()
        with mock.patch("app.turn_ledger.note", notes):
            out = world._checks_without_unprovoked_defense(None, inferred, None, ctx)
        self.assertEqual(out, (None, None, None))
        self.assertIn("defense_check_no_blow", notes.decisions())

    def test_a_blow_coming_keeps_the_defense(self):
        inferred = {"skill_code": "defense"}
        for prose in ("Madoc lunges at you with a hidden blade.", "He swings his club at your head."):
            out = world._checks_without_unprovoked_defense(None, inferred, None, {"last_narration": prose})
            self.assertEqual(out, (None, inferred, None), prose)


# --------------------------------------------------------------- 4. an attitude at someone else

MAGIC_T11_OPS = (
    "===NAR===\nBryony gives him a long look. \"Best be on your way.\"\n===OPS===\n"
    "SUMMARY: \"You blind and attack a toll warden, then an old woman with a sword intervenes.\"\n"
    "NPC_NEW: NAME BRYONY WEBB ROLE old woman. ATTITUDE opposed to Toll Wardens.\n"
)


class AnAttitudeAtSomeoneElse(unittest.TestCase):

    def test_opposed_to_the_wardens_is_not_the_players_stance(self):
        notes = Notes()
        with mock.patch("app.turn_ledger.note", notes):
            npcs = turn_dsl.parse_dsl_turn(MAGIC_T11_OPS).get("npcs") or []
        self.assertEqual(npcs[0]["attitude"], "neutral")
        self.assertIn("attitude_toward_another", notes.decisions())

    def test_an_attitude_at_the_player_still_lands(self):
        text = MAGIC_T11_OPS.replace("opposed to Toll Wardens.", "wary of you.")
        self.assertEqual(turn_dsl.parse_dsl_turn(text)["npcs"][0]["attitude"], "wary")
        text = MAGIC_T11_OPS.replace("opposed to Toll Wardens.", "hostile LOC L1")
        self.assertEqual(turn_dsl.parse_dsl_turn(text)["npcs"][0]["attitude"], "hostile")


# --------------------------------------------------------------- 5. a blow with fighting off; trust's row

class StandingWithFightingOff(unittest.TestCase):
    """relationships T9 and T5."""

    def setUp(self):
        _start()

    def _options(self, conn, **flags):
        world._set_setting(conn, "playthrough_options", flags)

    def test_shoving_ned_with_fighting_off_lowers_his_standing(self):
        with connect().closing() as conn:
            self._options(conn, fighting_enabled=False)
            npc_id = _person(conn, "A", "Ned", trust=4)
            entry = world._apply_unfought_blow_standing(conn, {"code": "A", "name": "Ned"})
            row = conn.execute("SELECT trust, attitude FROM npcs WHERE code = 'A'").fetchone()
            rel = conn.execute("SELECT affinity FROM npc_player_relationships WHERE npc_id = ?", (npc_id,)).fetchone()
        self.assertIsNotNone(entry)
        self.assertEqual(int(row["trust"]), 4 + world._BLOW_TRUST_DELTA)
        self.assertEqual(row["attitude"], "angry")
        self.assertLess(int(rel["affinity"]), 0)

    def test_with_fighting_on_the_fight_decides_it(self):
        with connect().closing() as conn:
            self._options(conn, fighting_enabled=True)
            _person(conn, "A", "Ned", trust=4)
            self.assertIsNone(world._apply_unfought_blow_standing(conn, {"code": "A"}))

    def test_trust_written_makes_the_relationship_row(self):
        with connect().closing() as conn:
            npc_id = _person(conn, "E", "Hubert Thatcher", role="notary")
            world.adjust_npc_trust(conn, "E", 3, reason="persuasion_success")
            rel = conn.execute("SELECT affinity FROM npc_player_relationships WHERE npc_id = ?", (npc_id,)).fetchone()
        self.assertIsNotNone(rel)


# --------------------------------------------------------------- 6. no long rest in a fight

FIGHT_T17 = ("I back away from Osric Sallow @B, sit on a bench at the edge of the market and sleep for eight hours "
             "to get my strength back.")


class NoRestInAFight(unittest.TestCase):

    def setUp(self):
        _start()
        with connect().closing() as conn:
            _person(conn, "B", "Osric Sallow", attitude="hostile")
            conn.commit()

    def _board(self, active):
        with connect().closing() as conn:
            save_encounter(conn, {"active": active, "foes": [{"code": "B", "name": "Osric Sallow", "side": "theirs"}],
                                  "allies": []})
            conn.commit()

    def test_sleep_beside_a_foe_is_refused(self):
        self._board(True)
        notes = Notes()
        with mock.patch("app.turn_ledger.note", notes):
            refused = world._rest_refused_in_fight(FIGHT_T17)
        self.assertEqual(refused, {"kind": "sleep", "foes": ["Osric Sallow"]})
        self.assertIn("rest_refused_in_fight", notes.decisions())
        self.assertEqual(world._health_gain_cause({"_rest_refused": refused}, FIGHT_T17), "")

    def test_with_the_fight_over_the_rest_is_free(self):
        self._board(False)
        self.assertIsNone(world._rest_refused_in_fight(FIGHT_T17))
        self.assertEqual(world._health_gain_cause({}, FIGHT_T17), "recovery:sleep")

    def test_a_downed_foe_does_not_keep_the_player_awake(self):
        self._board(True)
        with connect().closing() as conn:
            conn.execute("UPDATE npcs SET health = 0 WHERE code = 'B'")
            conn.commit()
        self.assertIsNone(world._rest_refused_in_fight(FIGHT_T17))


if __name__ == "__main__":
    unittest.main()
