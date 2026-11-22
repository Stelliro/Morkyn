"""Save slots, jobs, people and checks from the second full staged 8B run (build 700e7e6, 2026-11-22).

Evidence: playtest-runs/2026-11-22-full/stage_<name>/run1 (trace file number = turn number + 1).

persist:   a slot saved and loaded lost trade_offers, price_index, price_ledger, dice_rolls (none in WORLD_TABLES).
fighting:  every turn swallowed JSONDecodeError in _json (plain-text settings), TypeError in _int_or_none,
           _float and _int_from_any (None fed to the converters).
magic T5:  accepting @Q2 also took Q1 (jobs bind by reference).
factions T18: "is there another job I can do for you" was not an ask, so Margery's answer became a world fact.
items T12, T40: "Leofric Goodwin's" (role 'followed by', an echoed op line) and a second "Leofric";
           T23-T25: @H named a faded sketch and the fight had no foe.
map T9, T12: "an unnamed man" copied from the engine's label; factions T6: attitude `wary"`.
skills T1, factions T2, T8: a greeting or plain question cooled the person on a low or partial roll.
magic T15: "meditate for an hour to recover my mana" recovered nothing in 6 minutes.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged2-save-jobs-people-")))

from app import model_limits, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def _start():
    world.start_playthrough({"player_name": "Ash", "start_location": "Low Gate", "special_ability_origin": "none"})


def _tables(conn) -> set[str]:
    return {str(r["name"]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}


class SlotCarriesEveryTable(unittest.TestCase):
    def test_every_schema_table_is_carried_or_listed_as_not_carried(self):
        init_db()
        _start()
        with connect().closing() as conn:
            names = _tables(conn)
        carried = set(world.WORLD_TABLES)
        excluded = set(world.SLOT_EXCLUDED_TABLES)
        self.assertFalse(carried & excluded, "a table cannot be both carried and not carried")
        missing = sorted(names - carried - excluded)
        self.assertEqual(missing, [], "tables a slot neither carries nor lists as not carried")
        for table in world.WORLD_TABLES:
            self.assertIn(table, world.RESTORE_ORDER, table)
        # The rewind record is deliberately not carried (see SLOT_EXCLUDED_TABLES).
        self.assertIn("turn_snapshots", excluded)

    def test_persist_tables_round_trip_through_a_slot(self):
        init_db()
        _start()
        with connect().closing() as conn:
            conn.execute("INSERT INTO dice_rolls (turn, tag, kind) VALUES (3, 'persuasion', 'check')")
            conn.execute(
                "INSERT INTO price_index (item_key, item_name, first_price, avg_price, min_price, max_price, "
                "last_price) VALUES ('rope', 'rope', 300, 300, 300, 300, 300)"
            )
            conn.execute("INSERT INTO trade_offers (code, status) VALUES ('T1', 'offered')")
        with connect().closing() as conn:
            before = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                      for t in ("dice_rolls", "price_index", "trade_offers")}
        world.save_campaign_slot("slotcheck")
        _start()  # a new game empties them
        with connect().closing() as conn:
            for table in ("dice_rolls", "price_index", "trade_offers"):
                self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0, table)
        world.load_campaign_slot("slotcheck")
        with connect().closing() as conn:
            after = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in before}
        self.assertEqual(after, before)


class ConvertersDoNotRaiseOnBlanks(unittest.TestCase):
    """Fighting stage: the routine swallowed exceptions on every turn."""

    def test_plain_text_and_cleared_settings_read_without_a_decode_error(self):
        self.assertEqual(world._setting_value("frontier fantasy market town"), "frontier fantasy market town")
        self.assertIsNone(world._setting_value("None"))
        self.assertIsNone(world._setting_value("null"))
        self.assertEqual(world._setting_value('{"a": 1}'), {"a": 1})
        self.assertEqual(world._setting_value("3"), 3)
        self.assertIs(world._setting_value("true"), True)

    def test_none_is_stored_as_json_null(self):
        init_db()
        with connect().closing() as conn:
            world._set_setting(conn, "weather_announce_pending", None)
        with connect().closing() as conn:
            raw = conn.execute("SELECT value FROM settings WHERE key = 'weather_announce_pending'").fetchone()[0]
        self.assertEqual(raw, "null")

    def test_converters_take_none_and_blank_without_raising(self):
        self.assertEqual(world._json("", {}), {})
        self.assertEqual(world._float(None, 1.5), 1.5)
        self.assertEqual(world._int_from_any(None, 4), 4)
        self.assertEqual(world._int_from_any("", 4), 4)
        self.assertIsNone(model_limits._int_or_none(None))
        self.assertEqual(model_limits._int_or_none("32"), 32)

    def test_settings_read_raises_nothing(self):
        init_db()
        with connect().closing() as conn:
            world._set_setting(conn, "world_epoch_label", "frontier fantasy market town")
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('weather_announce_pending', 'None')")
        with connect().closing() as conn:
            calls = []
            real = json.loads

            def spy(value, *a, **k):
                calls.append(value)
                return real(value, *a, **k)

            json.loads = spy
            try:
                got = world._settings(conn)
            finally:
                json.loads = real
        self.assertEqual(got["world_epoch_label"], "frontier fantasy market town")
        self.assertIsNone(got["weather_announce_pending"])
        self.assertNotIn("frontier fantasy market town", calls)
        self.assertNotIn("None", calls)


MAGIC_T5_LINE = ('"I\'ll take the goat work, @E. I accept @Q2: I will help tend your goats and watch the herd '
                 'tonight," I tell him.')
# What the parser saw after the code was written out (the recorded update's evidence).
MAGIC_T5_SEEN = ('"I\'ll take the goat work, @E. I accept Goat Herd Helper [[Q2]]: I will help tend your goats and '
                 'watch the herd tonight," I tell him.')
Q1 = {"id": 1, "code": "Q1", "title": "Carry Message, Run Errand", "status": "offered"}
Q2 = {"id": 2, "code": "Q2", "title": "Goat Herd Helper", "status": "offered"}


class AcceptBindsByReference(unittest.TestCase):
    """magic T5: accepting @Q2 from Bardolph also set Beatrix's Q1 from offered to active."""

    def test_the_typed_accept_takes_only_the_named_code(self):
        from app import quest_offers as qo

        for line in (MAGIC_T5_LINE, MAGIC_T5_SEEN):
            # Q1 the only offer listed (as on the turn): the line names Q2, so nothing is taken from it.
            self.assertEqual(qo.typed_accepts(line, [Q1]), [])
            got = qo.typed_accepts(line, [Q1, Q2])
            self.assertEqual([u["quest"] for u in got], ["Q2"])

    def test_the_parser_check_refuses_the_other_job(self):
        from app import quest_parser as qp

        for line in (MAGIC_T5_LINE, MAGIC_T5_SEEN):
            self.assertFalse(qp.player_takes_job(Q1, line, [Q1]))
            self.assertFalse(qp._means_this_offer(Q1, [Q1], line))
            self.assertTrue(qp.player_takes_job(Q2, line, [Q1, Q2]))
        # A line naming no code still takes the one offer open.
        self.assertTrue(qp.player_takes_job(Q1, "I'll take the job.", [Q1]))


FACTIONS_T18_LINE = ("\"@A, I'm sorry about the knife. Let me make it right: is there another job I can do for you "
                     "today, and what would it pay?\"")
FACTIONS_T18_PROSE = (
    "You approach the drover Margery [[A]], who looks up at you warily from her seat atop a mule.\n\n"
    "Margery [[A]] eyes you carefully for a moment. Then she sighs and hops down from her seat. \"Well, we lost a "
    "lot of cord cutting those logs,\" she says, gesturing to the mule's load. \"If you're offering to replace what "
    "we lost, that'd be a help.\""
)


class SecondJobIsAnOffer(unittest.TestCase):
    """factions T18: Margery's answer to "another job" was filed as the fact 'Replace stolen cord'."""

    def test_another_job_asks_for_work(self):
        from app import quest_parser as qp

        self.assertTrue(qp.player_asks_for_work(FACTIONS_T18_LINE))
        self.assertTrue(qp.player_asks_for_work("Is there anything else I can do for you?"))
        self.assertFalse(qp.player_asks_for_work("I tear up the other letter."))

    def test_the_answer_is_a_candidate_and_files_with_a_checked_card(self):
        from app import quest_offers as qo

        npcs = [{"code": "A", "name": "Margery", "role": "drover"}]
        cands, _dropped = qo.find_offer_candidates(FACTIONS_T18_PROSE, FACTIONS_T18_LINE, npcs=npcs, asked_for_work=True)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["why"], "answers_ask_for_work")
        replies = iter([
            {"task": "replace the cord we lost", "title": "Replace the lost cord", "place": "", "pay": "", "gold": 0},
            {"offered": "yes", "in_text": "yes"},
        ])
        report = qo.run_offer_pass(FACTIONS_T18_PROSE, FACTIONS_T18_LINE, npcs=npcs, asked_for_work=True,
                                   ask=lambda *a, **k: next(replies))
        self.assertEqual(len(report["new"]), 1, report)

    def test_no_ask_no_candidate(self):
        from app import quest_offers as qo

        npcs = [{"code": "A", "name": "Margery", "role": "drover"}]
        cands, _ = qo.find_offer_candidates(FACTIONS_T18_PROSE, "I nod to her.", npcs=npcs, asked_for_work=False)
        self.assertEqual(cands, [])


ITEMS_T12_DSL = (
    "===NAR===\nYou stand in the heart of Cinderford Market. Leofric Goodwin's leather wares catch your eye.\n"
    "===OPS===\nSCENE: action\n"
    "NPC_NEW: ROLE followed by Leofric Goodwin's job, LOC followed by his code\n"
)


class PeopleFromFragments(unittest.TestCase):
    """items T12/T40: "Leofric Goodwin's" (role 'followed by') and later a second Leofric; T23 @H faded."""

    def test_the_echoed_op_line_files_no_one(self):
        from app import turn_dsl

        kept, echo = turn_dsl.cut_contract_echo(
            "NPC_NEW: ROLE followed by Leofric Goodwin's job, LOC followed by his code")
        self.assertIn("followed", echo)
        self.assertNotIn("Goodwin", kept)
        turn = turn_dsl.parse_dsl_turn(ITEMS_T12_DSL)
        self.assertEqual([n.get("name") for n in turn.get("npcs") or []], [])
        # A real line keeps its values.
        kept, echo = turn_dsl.cut_contract_echo('NPC_NEW: NAME "Bo Hart" ROLE baker LOC L1')
        self.assertEqual(echo, "")

    def test_a_possessive_and_a_first_name_are_the_known_person(self):
        init_db()
        _start()
        with connect().closing() as conn:
            first = world._upsert_npc(conn, {"name": "Leofric Goodwin", "role": "saddler", "location": "L1"})
            again = world._upsert_npc(conn, {"name": "Leofric Goodwin's", "role": "saddler", "location": "L1"})
            bare = world._upsert_npc(conn, {"name": "Leofric", "role": "saddler", "location": "L1"})
            count = conn.execute("SELECT COUNT(*) FROM npcs WHERE name LIKE 'Leofric%'").fetchone()[0]
        self.assertEqual(first, again)
        self.assertEqual(first, bare)
        self.assertEqual(count, 1)

    def test_a_faded_person_the_player_names_by_code_comes_back(self):
        from app import sketches

        init_db()
        _start()
        with connect().closing() as conn:
            npc_id = world._upsert_npc(conn, {"name": "Mattias Heddle", "role": "mason", "location": "L1"})
            row = conn.execute("SELECT * FROM npcs WHERE id = ?", (npc_id,)).fetchone()
            code = str(row["code"])
            sketches._fade(conn, row, 21, {"faded": []})
        with connect().closing() as conn:
            self.assertIsNone(conn.execute("SELECT 1 FROM npcs WHERE id = ?", (npc_id,)).fetchone())
            self.assertEqual(sketches.revive_named_by_player(conn, "I punch the guard.", 23), [])
            got = sketches.revive_named_by_player(conn, f"I walk up to him @{code} and punch him hard in the face.", 23)
        self.assertEqual(got, ["Mattias Heddle"])
        with connect().closing() as conn:
            back = conn.execute("SELECT code, name FROM npcs WHERE id = ?", (npc_id,)).fetchone()
            self.assertEqual((back["code"], back["name"]), (code, "Mattias Heddle"))
            self.assertIsNone(conn.execute("SELECT 1 FROM faded_people WHERE npc_id = ?", (npc_id,)).fetchone())


class EngineLabelsOutOfProse(unittest.TestCase):
    def test_numbered_unnamed_rows_read_as_their_kind(self):
        from app import unnamed

        # map T9: the context said "an unnamed man [[E]], an unnamed man [[F]]" and the prose copied it.
        self.assertEqual(unnamed.story_label("Man"), "a man")
        self.assertEqual(unnamed.story_label("Ogre"), "an ogre")
        self.assertEqual(unnamed.story_label("Man", definite=True), "the man")
        names = unnamed.story_names({"npcs": [{"name": "Man 1", "kind": "Man", "kind_number": 1, "code": "E"}]})
        self.assertNotIn("unnamed", unnamed.story_view("Also present: Man 1 [[E]].", names))

    def test_attitude_loses_the_stray_quote(self):
        from app import turn_dsl

        # factions T6, the recorded op line.
        dsl = ("===NAR===\nAn older man looks up. \"Help you, then?\" he asks.\n===OPS===\n"
               "NPC_NEW: \"NAME:Bardolph Oakes\" ROLE:dairy hand LOC:here ATTITUDE:wary\"\n")
        npcs = turn_dsl.parse_dsl_turn(dsl).get("npcs") or []
        self.assertTrue(npcs)
        self.assertEqual(npcs[0]["attitude"], "wary")
        self.assertEqual(turn_dsl._clean_attitude('wary"'), "wary")
        self.assertEqual(turn_dsl._clean_attitude(""), "neutral")


class PlainTalkKeepsStanding(unittest.TestCase):
    """skills T1 (greeting, rolled 1) and factions T2, T8 (plain questions, partial) cooled the person."""

    def test_partial_never_lowers(self):
        self.assertEqual(world._social_attitude_held("neutral", "Dismissive", "partial", "personal"),
                         ("neutral", "partial_never_lowers"))

    def test_a_plain_ask_never_lowers(self):
        self.assertEqual(world._social_attitude_held("neutral", "Dismissive", "failure", "ordinary"),
                         ("neutral", "plain_ask_never_lowers"))
        self.assertEqual(world._social_attitude_held("", "Antagonistic", "critical_failure", "free")[0], "neutral")

    def test_a_favour_against_them_still_cools_and_success_still_warms(self):
        self.assertEqual(world._social_attitude_held("neutral", "Dismissive", "failure", "against"), ("Dismissive", ""))
        self.assertEqual(world._social_attitude_held("neutral", "Cordial", "success", "free"), ("Cordial", ""))


MAGIC_T15_LINE = "I sit down on a stone by the road and meditate for an hour to recover my mana."


class StatedRecovery(unittest.TestCase):
    """magic T15: a stated hour of meditation left mana 10/18 and moved the clock 6 minutes."""

    def test_meditation_is_recovery_for_the_stated_time(self):
        from app import player_resources as pr

        self.assertEqual(pr.recovery_kind(MAGIC_T15_LINE), "meditate")
        self.assertEqual(pr.typed_recovery_minutes(MAGIC_T15_LINE), 60)
        self.assertEqual(world.estimate_action_minutes(MAGIC_T15_LINE), 60)
        self.assertEqual(pr.recovery_kind("I rest to regain my strength."), "rest")
        self.assertEqual(pr.recovery_kind("I recover the sword from the mud."), "")

    def test_the_hour_restores_mana(self):
        from app import player_resources as pr

        init_db()
        _start()
        with connect().closing() as conn:
            conn.execute("UPDATE player SET mana = 10, max_mana = 18 WHERE id = 1")
        with connect().closing() as conn:
            spend = pr.apply_action_spend(conn, kind=pr.action_kind_from_text(MAGIC_T15_LINE), minutes=60,
                                          options={"magic_level": "high"})
        with connect().closing() as conn:
            mana = conn.execute("SELECT mana FROM player WHERE id = 1").fetchone()[0]
        self.assertGreater(int(mana), 10, spend)


if __name__ == "__main__":
    unittest.main()
