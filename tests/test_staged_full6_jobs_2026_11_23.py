"""Jobs and the journal, from the sixth full staged 8B run (2026-11-23).

Evidence: playtest-runs/2026-11-23-full6/stage_<name>/run1/data/model_traces (trace file = turn + 1).

fighting T5:  "Who else in this market should I know?" opened the gate as an answer to last turn's line and filed
              Aubrey's gossip as "watch for tinker with tools", 48900 owed for a job that named no pay.
map T5:       the seller's remark on the player's own purchase filed "Sell waterskin".
map T9:       a bandit's "Pay the toll or we take what we want!" and "I'll teach you some manners!" filed as jobs.
              The check answered "the player" for each.
factions T3:  '"@Q1 is done. What do you pay?"' activated the open offer Q2 "Fetch supplies"; the prose echoed "@Q1".
fighting T33: "I will carry crates for you all afternoon" took the one open offer "watch for tinker with tools".
journal:      factions T19 arrested; relationships T3 carpenter; map T5 waterskin; fighting T31 purse and knife;
              magic T11 coins.
magic T11/14: 'EVENT: TITLE "Toll Warden Showdown"' and 'EVENT: title "Herb Gathering Spot"' filed events "TITLE"
              and "title".

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full6_jobs_2026_11_23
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

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged6-jobs-")))

from app import local_intel, prose_state, quest_offers as qo, quest_parser as qp, quests, turn_dsl, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def _start():
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": "Cinderford Market",
                             "special_ability_origin": "none"})


def _here(conn) -> int:
    return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])


def _person(conn, name: str, role: str) -> dict:
    shell = world.create_shell_npc(conn, _here(conn), presence="event_worthy", role=role)
    conn.execute("UPDATE npcs SET name = ? WHERE code = ?", (name, shell["code"]))
    return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (shell["code"],)).fetchone())


# ---------------------------------------------------------------------------
# Recorded lines
# ---------------------------------------------------------------------------
FIGHT_T4_LINE = ("I say to @A, \"If you ever want a hand carrying crates, I would gladly help. I would like us to "
                 "be friends.\"")
FIGHT_T5_LINE = ("I ask Aubrey Draper @A, \"Who else in this market should I know? Is there anyone here I ought to "
                 "be careful of?\"")
FIGHT_T33_LINE = ("I say to Aubrey Draper @A, \"Let me make it up to you. I will carry crates for you all afternoon, "
                  "without pay, if you will have me.\"")
FACTIONS_T3_LINE = ("\"The rooms are swept, the hearth is tended and the supplies are in, @A, as you asked,\" I say. "
                    "\"@Q1 is done. What do you pay for the day's work?\"")
FACTIONS_T3_PROSE = ("“The rooms are swept, the hearth is tended and the supplies are in, Rosamund Lowther, as you "
                     "asked,” you say. “@Q1 is done. What do you pay for the day's work?” You finish your "
                     "chores at Gilchrist's Lodge [[L3]].")
MAP_T9_PROSE = ("A bandit steps out of the trees. \"You there! Hold, traveler! Pay the toll or we take what we want!\" "
                "You punch him in the jaw. \"Stupid peasant! I'll teach you some manners!\"")
MAP_T5_PROSE = ("The lamplighter looks it over. \"Two gold for a simple waterskin? You'll not find better in "
                "Stookworth.\" He hands you the waterskin across the counter.")

# The 8B's recorded answers to the offer check (model_trace, phase quest_offer_check).
FIGHT_T5_CHECK = {"who_does_it": "the player", "in_text": "yes",
                  "why": "Aubrey Draper suggests the player should keep an eye out for the tinker's stand with fine "
                         "tools."}
MAP_T9_TOLL_CHECK = {"who_does_it": "the player", "in_text": "yes",
                     "why": "The bandit says to pay the toll or they will take what they want."}
MAP_T5_CHECK = {"who_does_it": "the player", "in_text": "yes",
                "why": "The player pays two copper for a simple waterskin and takes it."}


def _proposal(title: str, giver: str, evidence: str, gold: int = 0) -> dict:
    return {"title": title, "giver": giver, "description": title, "steps": [{"title": title, "description": title}],
            "gold": gold, "evidence": evidence, "checked": True}


class AnAnswerIsNotAQuestion(unittest.TestCase):
    """fighting T5: a question put to the same person is not a late answer to last turn's line."""

    def test_a_question_does_not_open_the_late_answer_gate(self):
        self.assertTrue(qp.player_asks_for_work(FIGHT_T4_LINE))
        self.assertFalse(qp.answers_last_ask(FIGHT_T5_LINE, FIGHT_T4_LINE, True))
        gate = qp.quest_parse_gate("Aubrey smiles.", FIGHT_T5_LINE, previous_input=FIGHT_T4_LINE,
                                   talking_to_someone=True)
        self.assertNotEqual(gate, "answer_to_last_ask")

    def test_a_plain_answer_still_opens_it(self):
        self.assertTrue(qp.answers_last_ask("I go into the forge with @A.", FIGHT_T4_LINE, True))
        self.assertFalse(qp.answers_last_ask("I go into the forge with @A.", FIGHT_T4_LINE, False))


class NoJobFromAFoeOrATrade(unittest.TestCase):
    """map T5, T9: the engine's records (the fight, hostility, the Clerk's buy) decide before any wording."""

    def setUp(self):
        _start()

    def _validate(self, conn, prop, prose, line, **kw):
        npcs = [dict(r) for r in conn.execute("SELECT * FROM npcs").fetchall()]
        return qp.validate_quest_changes({"new": [prop]}, narration=prose, player_input=line, npcs=npcs,
                                         existing=[], **kw)

    def test_a_foe_offers_no_job(self):
        with connect().closing() as conn:
            bandit = _person(conn, "Bandit 1", "bandit")
            prop = _proposal("Pay the toll", bandit["code"], "Pay the toll or we take what we want!")
            # The bandit named as his row, so the giver resolves to the foe on the board.
            prose = MAP_T9_PROSE.replace("A bandit", "Bandit 1")
            _, rejected = self._validate(conn, prop, prose, "I punch the bandit hard in the jaw.",
                                         not_givers={bandit["code"]: "giver_is_a_foe"}, fight_on=True)
            self.assertTrue(any("giver_is_a_foe" in r["reasons"] for r in rejected), rejected)
            # As recorded ("A bandit", no row named): an unknown voice in a fight.
            _, rejected = self._validate(conn, prop, MAP_T9_PROSE, "I punch the bandit hard in the jaw.",
                                         fight_on=True)
            self.assertTrue(rejected, rejected)

    def test_an_unknown_voice_in_a_fight_offers_no_job(self):
        self.assertEqual(qp.not_a_giver(None, "the bandit", {}, True), "unknown_voice_in_a_fight")
        self.assertEqual(qp.not_a_giver(None, "the notice board", {}, True), "")
        self.assertEqual(qp.not_a_giver(None, "the bandit", {}, False), "")

    def test_the_seller_of_this_turns_buy_offers_no_job(self):
        with connect().closing() as conn:
            seller = _person(conn, "Humphrey Tapley", "lamplighter")
            prop = _proposal("Sell waterskin", seller["code"], "Two gold for a simple waterskin?")
            _, rejected = self._validate(conn, prop, MAP_T5_PROSE, "I pay @B two copper for a simple waterskin.",
                                         not_givers={seller["code"]: "giver_is_trading_this_turn"})
            self.assertTrue(any("giver_is_trading_this_turn" in r["reasons"] for r in rejected), rejected)

    def test_not_givers_read_from_the_records(self):
        with connect().closing() as conn:
            seller = _person(conn, "Humphrey Tapley", "lamplighter")
            rough = _person(conn, "Bandit 1", "bandit")
            conn.execute("UPDATE npcs SET attitude = 'hostile' WHERE code = ?", (rough["code"],))
            result = {"clerk_applied": world._clerk_applied_summary(
                {"candidates": [{"act": "buy", "other": seller["code"]}], "requests": [], "applied": []})}
            barred, fight_on = world._quest_not_givers(conn, result)
            self.assertEqual(barred.get(seller["code"]), "giver_is_trading_this_turn")
            self.assertEqual(barred.get(rough["code"]), "giver_is_hostile")
            self.assertFalse(fight_on)
            barred, fight_on = world._quest_not_givers(conn, {"_attack_attempted": True,
                                                              "_deterministic_combat": {"target": {"code": "Z"}}})
            self.assertTrue(fight_on)
            self.assertEqual(barred.get("Z"), "giver_attacked_this_turn")

    def test_a_friendly_giver_still_files(self):
        with connect().closing() as conn:
            foreman = _person(conn, "Rafe", "foreman")
            prose = "Rafe points at the stacks. \"Load the crates before the tide. Thirty gold when it's done.\""
            prop = _proposal("Load the crates", foreman["code"], "Load the crates before the tide.", gold=30)
            accepted, rejected = self._validate(conn, prop, prose, "I ask @A for work.",
                                                not_givers={"Z": "giver_is_a_foe"})
            self.assertFalse(any(r["reasons"] and "giver_is" in " ".join(r["reasons"]) for r in rejected), rejected)


class UnstatedPayIsNotOwed(unittest.TestCase):
    """fighting T5: a job that named no pay stood as 48900 owed."""

    def test_default_pay_is_not_owed_but_stated_pay_is(self):
        _start()
        with connect().closing() as conn:
            aubrey = _person(conn, "Aubrey Draper", "merchant")
            quiet = quests.create_quest(conn, title="watch for tinker with tools",
                                        steps=[{"title": "watch", "description": "watch"}],
                                        giver_npc_id=int(aubrey["id"]))
            paid = quests.create_quest(conn, title="Load the crates", steps=[{"title": "load", "description": "load"}],
                                       giver_npc_id=int(aubrey["id"]), reward_gold=30)
            quiet_row = dict(conn.execute("SELECT * FROM quests WHERE id = ?", (quiet,)).fetchone())
            paid_row = dict(conn.execute("SELECT * FROM quests WHERE id = ?", (paid,)).fetchone())
            self.assertGreater(int(quiet_row["reward_gold"] or 0), 0)  # still pays on completion
            self.assertEqual(quests.pay_owed(quiet_row), 0)
            self.assertGreater(quests.pay_owed(paid_row), 0)


class OnlyTheLineThatNamesTheJobTakesIt(unittest.TestCase):
    """factions T3, fighting T33."""

    def test_a_named_code_takes_only_that_offer(self):
        rows = [{"id": 2, "code": "Q2", "title": "Fetch supplies", "description": "", "giver": "Rosamund"}]
        self.assertIsNone(local_intel.typed_offer_choice(rows, FACTIONS_T3_LINE))
        self.assertIsNone(local_intel.typed_offer_choice(rows, "I accept @Q1."))
        self.assertIs(local_intel.typed_offer_choice(rows, "I accept @Q2."), rows[0])

    def test_other_work_does_not_take_the_one_offer(self):
        offer = {"id": 1, "code": "Q1", "title": "watch for tinker with tools", "status": "offered",
                 "description": "keep an eye out for the tinker's stand"}
        self.assertTrue(qp.names_other_work(FIGHT_T33_LINE, offer))
        self.assertEqual(qo.typed_accepts(FIGHT_T33_LINE, [offer]), [])
        self.assertTrue(qo.accepts_unrecorded_work(FIGHT_T33_LINE, [offer]))
        rows = [{"id": 1, "code": "Q1", "title": offer["title"], "description": offer["description"], "giver": ""}]
        self.assertIsNone(local_intel.typed_offer_choice(rows, FIGHT_T33_LINE))

    def test_a_plain_yes_still_takes_the_one_offer(self):
        offer = {"id": 1, "code": "Q1", "title": "watch for tinker with tools", "status": "offered",
                 "description": "keep an eye out for the tinker's stand"}
        self.assertFalse(qp.names_other_work("\"I'll take it,\" I say to @A.", offer))
        self.assertFalse(qp.names_other_work("\"I'll watch for the tinker,\" I say.", offer))
        self.assertTrue(qo.typed_accepts("\"I'll take the job,\" I say to @A.", [offer]))


class NotesHeldToTheSave(unittest.TestCase):
    """factions T19, map T5, fighting T31, magic T11; relationships T3."""

    NOTHING = {"items": set(), "coin": False}

    def test_legal_state_not_on_record(self):
        note = world._NOTE_LABEL_RE.sub("", "fact: You were arrested by a Toll Warden for assaulting a traveler and "
                                            "need to find a way out of it without paying a fine or getting fired.")
        self.assertTrue(note.startswith("You were arrested"))
        self.assertEqual(world._note_claims_unapplied(note, self.NOTHING), "legal_state_not_recorded")

    def test_holdings_the_engine_did_not_move(self):
        for note in ("Acquired a waterskin in Gage's Shop for 2 gold.",
                     "You took Theobald's coin purse and knife after searching him in the market.",
                     "Evaded toll warden and continued down the East Coast Highway. Took several silver and copper "
                     "coins from him."):
            self.assertEqual(world._note_claims_unapplied(note, self.NOTHING), "holding_not_applied", note)

    def test_holdings_the_engine_did_move_are_kept(self):
        self.assertEqual(world._note_claims_unapplied("You gave a whetstone to Alys Hobb.",
                                                      {"items": {"whetstone"}, "coin": False}), "")
        self.assertEqual(world._note_claims_unapplied("You bought a bag of birdseed from Tobin Hollis for two gold.",
                                                      {"items": set(), "coin": True}), "")

    def test_ordinary_notes_kept(self):
        for note in ("You took a moment to watch the crowd.", "Met Rosalind, a saddle maker.",
                     "Aubrey Draper warned you about pickpockets."):
            self.assertEqual(world._note_claims_unapplied(note, self.NOTHING), "", note)

    def test_carpenter_note_is_held_as_a_fact(self):
        prose = "You keep your hand on your purse as the thieves' lookout watches you from the alley."
        self.assertFalse(world._fact_shown("Find a good carpenter to fix your broken chair", prose,
                                           "I watch the alley for thieves."))


class EventLabelIsNoTitle(unittest.TestCase):
    """magic T11, T14."""

    def test_label_dropped(self):
        for line, title in (('EVENT: TITLE "Toll Warden Showdown" LOC L5 NPC B SUMMARY "You fight off a toll '
                             'warden and take his coins."', "Toll Warden Showdown"),
                            ('EVENT: title "Herb Gathering Spot"', "Herb Gathering Spot")):
            turn = turn_dsl.ops_to_turn("Some narration here.", turn_dsl.parse_ops(line))
            self.assertEqual([e["title"] for e in turn.get("events") or []], [title], line)

    def test_a_plain_title_unchanged(self):
        turn = turn_dsl.ops_to_turn("Some narration here.", turn_dsl.parse_ops('EVENT: "Herb Gathering Spot"'))
        self.assertEqual([e["title"] for e in turn.get("events") or []], ["Herb Gathering Spot"])


class RecordCodeEchoRepaired(unittest.TestCase):
    """factions T3: "@Q1 is done" left raw in the prose."""

    def test_job_code_in_speech_is_its_title(self):
        out, fixes = prose_state.repair_meta_leaks(FACTIONS_T3_PROSE, {"A": "Rosamund Lowther", "Q1": "Sweep the rooms"})
        self.assertNotIn("@Q1", out)
        self.assertIn("Sweep the rooms is done", out)

    def test_code_outside_speech_is_a_tag(self):
        out, _ = prose_state.repair_meta_leaks("You head for #L2 at dawn.", {"L2": "Stookworth"})
        self.assertNotIn("#L2", out)
        self.assertIn("[[L2]]", out)


if __name__ == "__main__":
    unittest.main()
