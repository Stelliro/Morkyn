"""Jobs, from the seventh full staged 8B run (2026-11-23).

Evidence: playtest-runs/2026-11-23-full7/stage_<name>/run1/data*/model_traces (trace file = turn + 1).

magic T5/T7:   Eldridge named twenty silver for the job the player proposed; the check answered in_text "no" while
               its own why said Eldridge asks the player to do it. No row; T7's handshake paid an unknown job.
persist T3:    "We can pay you 2 silver bits for the job" filed as a buy of "letters tied"; the player's rope buy
               made Wulfstan "trading this turn" and the letters job was refused.
factions T3:   "I will deliver the packages for two silver." filed as a buy of "packages"; accepting @Q2 minted a
               second "Package Delivery".
skills T15:    Helewise's "You'll have to pay the toll yourself now!" filed as the job "Pay Toll".
items T19/T39: Osbert's price for the player's cheese and rye filed as "Counting Supplies"; "I accept it gladly"
               said to Giselle @E about a compress took Osbert's job.
factions T2:   one unnamed shopkeeper's two lines filed two jobs; the stated one stood owed while only offered.

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full7_jobs_2026_11_23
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

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged7-jobs-")))

from app import local_intel, quest_offers as qo, quest_parser as qp, quests, world  # noqa: E402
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


def _cset():
    from app import currency

    return currency.theme_set("coin_medieval")


# ---------------------------------------------------------------------------
# Recorded lines and the 8B's recorded answers
# ---------------------------------------------------------------------------
MAGIC_T5_LINE = ("\"What will you pay me to saddle this horse and lead it out to the trail, @A? Name the coin and I "
                 "accept the job.\"")
MAGIC_T5_PROSE = ("You call out to Eldridge [[A]] as he tends a stable of horses. \"What will you pay me to saddle "
                  "this horse and lead it out to the trail, Eldridge? Name the coin and I accept the job,\" you say.\n\n"
                  "Eldridge [[A]] looks up from his work and considers your proposal. \"I've got a steady customer "
                  "coming in soon who'll need this one saddled by mid-morning,\" he says. \"Twenty silver pieces for "
                  "the job, no strings attached. What do you say?\"")
# model_trace, phase quest_fill and quest_check (turn-a6bbe26e-000006-player.json).
MAGIC_T5_FILL = {"task": "saddle this horse and lead it out to the trail", "title": "Saddle Horse",
                 "place": "Silk Road Caravanserai", "pay": "Twenty silver pieces", "gold": 0}
MAGIC_T5_CHECK = {"who_does_it": "the player", "in_text": "no",
                  "why": "Eldridge asks the player to saddle the horse and lead it out for twenty silver pieces, "
                         "indicating the player is to do this task"}

PERSIST_T3_WAGE = "\"We can pay you 2 silver bits for the job, and I'll throw in a meal on the road too.\""
PERSIST_T3_ROPE_WAGE = ("\"Here's half now - let me know when you arrive. And... do us a favor and pick up a coil of "
                        "rope while you're out. We can pay you another 3 silver for it.\"")
FACTIONS_T3_ECHO = "\"I will deliver the packages for two silver.\""
FACTIONS_T3_LINE = "\"I accept @Q2, @A. I will deliver the small packages for two silver,\" I say."
FACTIONS_T3_PROSE = ("Behind it stands a figure, probably the shopkeeper. \"I accept deliver small packages, Figure 1. "
                     "I will deliver the small packages for two silver,\" you say. \"I will deliver the packages for "
                     "two silver.\" The figure nods at you. \"Agreed then. You'll have your silver after each "
                     "delivery.\" He hands you a list of addresses and package sizes. It seems simple enough.")

SKILLS_T15_PROSE = ("Helewise [[R]] watches from her window across the street, a stern look on her face. She calls to "
                    "you:\n\n\"Traveler! Did you just chase away my toll collector? You'll have to pay the toll "
                    "yourself now!\"")
SKILLS_T15_LINE = "I step back from @P with my hands open. \"Enough. Take yourself off and I will let you be.\""

ITEMS_T19_OSBERT = ("A silver each, for the cheese and the rye. I'll throw in a dozen eggs to make it worth your "
                    "while.")
ITEMS_T39_LINE = ("I say to Giselle Swift @E, \"Thank you for the compress of herbs, Giselle. I accept it gladly.\" "
                  "I take the compress of herbs from her.")

FACTIONS_T2_PROSE = (
    "The shopkeeper frowns slightly as he considers your question. \"It's slow this morn,\" he admits. \"I might "
    "have use of someone to run messages.\"\n\n"
    "\"Messages?\" You tilt your head inquiringly. \"What kind?\"\n\n"
    "\"Gage here sends out supplies and news to our valley contacts,\" the shopkeeper explains. \"There's a few "
    "errands that need tending, if you're up for it. Not too far, but there are paths less traveled. You'd have to "
    "take care.\"\n\n"
    "\"Paths less traveled sound alright by me.\" \"How many messages would I be carrying? What kind of supplies?\"\n\n"
    "The shopkeeper strokes his beard thoughtfully. \"Four, maybe five small packages,\" he says at last. \"I'll "
    "need them delivered to different homes around the glade by nightfall. No heavy crates - mostly letters and "
    "such. But you'll have to watch for river tolls, and pay a copper toll to each house. I'll give you two silver "
    "for the job.\""
)
FACTIONS_T2_LINE = ("I step up to the counter of the shop and greet the shopkeeper. \"Good morning. I am Maren. Is "
                    "there any paid work going here, an errand or a delivery I could do for you?\"")


def _ask_with(fill: dict, check: dict):
    calls: list[dict] = []

    def ask(system, user, *, max_tokens, phase):
        calls.append({"phase": phase, "user": json.loads(user)})
        return dict(fill) if phase == qo.FILL_PHASE else dict(check)

    return ask, calls


def _proposal(title: str, giver: str, evidence: str, summary: str = "") -> dict:
    return {"title": title, "giver": giver, "summary": summary or title,
            "steps": [{"title": summary or title, "description": summary or title}],
            "reward": {"gold": 0, "xp": 0, "items": [], "text": ""}, "evidence": evidence, "offer_line": evidence,
            "status": "offered", "_checked": {"asked": True}}


# ---------------------------------------------------------------------------
class TheEngineDecidesInText(unittest.TestCase):
    """magic T5: whether the task is said is read off the exchange, not asked."""

    def test_the_players_proposal_answered_with_pay_is_a_job(self):
        candidates, _ = qo.find_offer_candidates(MAGIC_T5_PROSE, MAGIC_T5_LINE,
                                                 npcs=[{"code": "A", "name": "Eldridge", "role": "ostler"}],
                                                 took_on_work=True)
        self.assertTrue(candidates, candidates)
        self.assertTrue(qo.task_in_exchange(MAGIC_T5_FILL, candidates[0], MAGIC_T5_LINE))
        ask, calls = _ask_with(MAGIC_T5_FILL, MAGIC_T5_CHECK)
        report = qo.run_offer_pass(MAGIC_T5_PROSE, MAGIC_T5_LINE,
                                   npcs=[{"code": "A", "name": "Eldridge", "role": "ostler"}], ask=ask,
                                   took_on_work=True)
        self.assertEqual([p["title"] for p in report["new"]], ["Saddle Horse"], report)
        check_ask = next(c for c in calls if c["phase"] == qo.CHECK_PHASE)["user"]
        self.assertNotIn("in_text", check_ask["questions"])

    def test_a_card_that_adds_work_is_not_in_the_text(self):
        candidate = {"line": "I've got a steady customer who'll need this one saddled by mid-morning.",
                     "paragraph": "", "speaker": {"code": "A", "name": "Eldridge", "role": "ostler"}}
        card = {"task": "saddle the horse, then ride to the capital and slay the wolves in the forest"}
        self.assertFalse(qo.task_in_exchange(card, candidate, ""))


class OneSumOneReader(unittest.TestCase):
    """persist T3, factions T3: pay for doing work is the job reader's, never a buy offer."""

    def test_direction_decides(self):
        for wage in (PERSIST_T3_WAGE, PERSIST_T3_ROPE_WAGE, FACTIONS_T3_ECHO,
                     "\"Twenty silver pieces for the job, no strings attached.\""):
            self.assertTrue(qp.pays_for_work(wage), wage)
        for price in ("\"Five silver for the lantern.\"", "\"I'll sell you the rope for 3 silver.\"",
                      "\"That'll be two copper.\"", "\"I'll give you this knife for five silver.\""):
            self.assertFalse(qp.pays_for_work(price), price)

    def test_the_scene_reader_files_no_buy_for_a_wage(self):
        from app import clerk_scene

        people = [{"code": "A", "name": "Wulfstan Trask", "id": 1}]
        for narr in (f"Wulfstan Trask [[A]] nods. {PERSIST_T3_WAGE}",
                     f"Wulfstan Trask [[A]] nods. {PERSIST_T3_ROPE_WAGE}",
                     f"Wulfstan Trask [[A]] nods. {FACTIONS_T3_ECHO} The figure nods at you."):
            report: dict = {}
            out = clerk_scene.proposals_from_scene(
                narr, player_name="Maren", player_line="I accept the job.", people_here=people, inventory_rows=[],
                place={"id": 1, "code": "L1", "name": "Shop"}, cset=_cset(), ask=lambda *a, **k: "Yes",
                report=report, kinds=("offer",))
            self.assertFalse([p for p in out if p.get("kind") == "offer"], (narr, out))
            self.assertFalse(clerk_scene.spoken_prices(narr, _cset()), narr)
        # A real price still files.
        report = {}
        out = clerk_scene.proposals_from_scene(
            "Wulfstan Trask [[A]] taps the coil. \"That rope costs 3 silver.\"", player_name="Maren",
            player_line="How much is the rope?", people_here=people, inventory_rows=[],
            place={"id": 1, "code": "L1", "name": "Shop"}, cset=_cset(), ask=lambda *a, **k: "Yes", report=report,
            kinds=("offer",))
        self.assertTrue([p for p in out if p.get("kind") == "offer"], out)


class ATradePartyMayStillOfferOtherWork(unittest.TestCase):
    """persist T3: the rope seller's letters job is a job; work about the thing traded is not (run 6 map T5)."""

    def setUp(self):
        _start()

    def _validate(self, conn, prop, prose, line, **kw):
        npcs = [dict(r) for r in conn.execute("SELECT * FROM npcs").fetchall()]
        return qp.validate_quest_changes({"new": [prop]}, narration=prose, player_input=line, npcs=npcs,
                                         existing=[], **kw)

    def test_other_work_files_and_the_trade_itself_does_not(self):
        with connect().closing() as conn:
            wulf = _person(conn, "Wulfstan Trask", "merchant")
            prose = (f"Wulfstan Trask [[{wulf['code']}]] looks up from a stack of letters. \"There's a job for you: "
                     f"carry the letters and supplies to my factor in Cloakmarsh. {PERSIST_T3_WAGE[1:]}")
            prop = _proposal("Letter and Supply Delivery", wulf["code"],
                             "There's a job for you: carry the letters and supplies to my factor in Cloakmarsh.",
                             summary="carry the letters and supplies to my factor in Cloakmarsh")
            barred = {wulf["code"]: "giver_is_trading_this_turn"}
            line = ("\"I accept the job: I will carry the letters and supplies to your factor in Cloakmarsh for 2 "
                    "silver,\" I say. \"Sell me a coil of rope as well.\"")
            _, rejected = self._validate(conn, prop, prose, line, not_givers=barred, traded_items=["coil of rope"])
            self.assertFalse(any("giver_is_trading_this_turn" in r["reasons"] for r in rejected), rejected)
            sell = _proposal("Sell waterskin", wulf["code"], "Two gold for a simple waterskin?")
            _, rejected = self._validate(
                conn, sell, f"Wulfstan Trask [[{wulf['code']}]] says, \"Two gold for a simple waterskin?\"",
                "I pay two copper for a simple waterskin.", not_givers=barred, traded_items=["simple waterskin"])
            self.assertTrue(any("giver_is_trading_this_turn" in r["reasons"] for r in rejected), rejected)

    def test_the_summary_lists_the_traded_things(self):
        summary = world._clerk_applied_summary(
            {"candidates": [{"act": "buy", "other": "A", "item": {"name": "coil of rope"}}], "requests": [],
             "applied": []})
        self.assertEqual(summary["parties"], ["A"])
        self.assertEqual(summary["traded_items"], ["coil of rope"])


class ADemandToPayIsNoJob(unittest.TestCase):
    """skills T15: work that is only the player paying is a demand."""

    def setUp(self):
        _start()

    def test_pay_toll_is_refused(self):
        self.assertTrue(qp._work_is_paying(["pay the toll yourself now", "Pay Toll"]))
        self.assertFalse(qp._work_is_paying(["pay a visit to the miller", "Visit the miller"]))
        self.assertFalse(qp._work_is_paying(["deliver small packages"]))
        with connect().closing() as conn:
            helewise = _person(conn, "Helewise", "familiar keeper")
            prose = SKILLS_T15_PROSE.replace("[[R]]", f"[[{helewise['code']}]]")
            evidence = ("Traveler! Did you just chase away my toll collector? You'll have to pay the toll yourself "
                        "now!")
            prop = _proposal("Pay Toll", helewise["code"], evidence, summary="pay the toll yourself now")
            npcs = [dict(r) for r in conn.execute("SELECT * FROM npcs").fetchall()]
            accepted, rejected = qp.validate_quest_changes({"new": [prop]}, narration=prose,
                                                           player_input=SKILLS_T15_LINE, npcs=npcs, existing=[])
            self.assertFalse(accepted["new"], accepted)
            self.assertTrue(any("demand_to_pay_not_a_job" in r["reasons"] for r in rejected), rejected)


class APriceForThingsIsNoJob(unittest.TestCase):
    """items T19: a sum for things, no errand, nobody asked for work: the Clerk's."""

    def test_osberts_price_is_not_a_job(self):
        self.assertTrue(qo.is_a_price_not_a_wage(ITEMS_T19_OSBERT))
        self.assertFalse(qo.is_a_price_not_a_wage(ITEMS_T19_OSBERT, asked_for_work=True))
        self.assertFalse(qo.is_a_price_not_a_wage("Bring me five herbs from the marsh. A silver each for them."))
        self.assertFalse(qo.is_a_price_not_a_wage("Twenty silver pieces for the job, no strings attached."))
        prose = f"Osbert Vane [[B]] watches you from across the market. \"{ITEMS_T19_OSBERT}\""
        ask, calls = _ask_with({"task": "count", "title": "Counting Supplies"}, {"who_does_it": "the player"})
        report = qo.run_offer_pass(prose, "I open my pack and look at what I am carrying, then count my coin.",
                                   npcs=[{"code": "B", "name": "Osbert Vane", "role": "merchant"}], ask=ask)
        self.assertFalse(report["new"], report)
        self.assertFalse(calls, calls)


class AnAcceptToSomeoneElse(unittest.TestCase):
    """items T39: "I accept it gladly" said to @E is no yes to @B's job."""

    def test_the_line_addressed_by_code_to_another_takes_nothing(self):
        row = {"id": 1, "code": "Q1", "title": "Counting Supplies", "description": "", "giver": "Osbert Vane",
               "giver_code": "B"}
        self.assertIsNone(local_intel.typed_offer_choice([row], ITEMS_T39_LINE))
        self.assertTrue(qp.addressed_to_another(ITEMS_T39_LINE, "B"))
        self.assertFalse(qp.addressed_to_another(ITEMS_T39_LINE, "E"))
        # Said to the giver, the one offer is still taken.
        self.assertIs(local_intel.typed_offer_choice([row], "I say to Osbert @B, \"I accept it gladly.\""), row)

    def test_accept_offered_quest_reads_the_givers_code(self):
        _start()
        with connect().closing() as conn:
            osbert = _person(conn, "Osbert Vane", "merchant")
            quests.create_quest(conn, title="Counting Supplies", steps=[{"title": "count"}], status="offered",
                                giver_npc_id=int(osbert["id"]))
            line = ITEMS_T39_LINE.replace("@E", "@ZZ")
            self.assertIsNone(local_intel.accept_offered_quest(conn, line, 39))
            said = local_intel.accept_offered_quest(conn, f"I say to Osbert @{osbert['code']}, \"I accept it gladly.\"", 39)
            self.assertIsNotNone(said)


class TheNamedJobIsTheOneRetold(unittest.TestCase):
    """factions T3: a line naming @Q2 binds the scene's card to Q2; the parser sees the offers' codes."""

    def setUp(self):
        _start()

    def test_no_second_job_for_the_named_one(self):
        with connect().closing() as conn:
            figure = _person(conn, "Figure 1", "shopkeeper")
            qid = quests.create_quest(conn, title="deliver small packages", steps=[{"title": "deliver"}],
                                      status="offered")
            existing = [dict(r) for r in conn.execute("SELECT * FROM quests").fetchall()]
            line = FACTIONS_T3_LINE.replace("@A", f"@{figure['code']}").replace("@Q2", f"@Q{qid}")
            prose = FACTIONS_T3_PROSE.replace("Figure 1.", f"Figure 1 [[{figure['code']}]].")
            prop = _proposal("Package Delivery", figure["code"], "Agreed then. You'll have your silver after each "
                             "delivery.", summary="deliver small packages")
            npcs = [dict(r) for r in conn.execute("SELECT * FROM npcs").fetchall()]
            accepted, rejected = qp.validate_quest_changes({"new": [prop]}, narration=prose, player_input=line,
                                                           npcs=npcs, existing=existing)
            self.assertFalse(accepted["new"], accepted)
            self.assertEqual(qp._job_the_line_names(line, existing, figure)["id"], qid)

    def test_parser_offers_carry_codes(self):
        from app import llm

        ctx = {"open_offers": [{"id": 2, "title": "deliver small packages", "giver": "", "status": "accepted_now"}],
               "open_quest_offers": [{"id": 2, "code": "Q2", "title": "deliver small packages", "giver": "Figure 1"}]}
        rows = llm._parser_open_offers(ctx)
        self.assertEqual((rows[0]["code"], rows[0]["giver"], rows[0]["status"]), ("Q2", "Figure 1", "accepted_now"))


class OneVoiceOneOffer(unittest.TestCase):
    """factions T2: one unnamed shopkeeper's two lines across paragraphs are one candidate."""

    def test_the_shopkeepers_lines_are_one_candidate(self):
        candidates, _ = qo.find_offer_candidates(FACTIONS_T2_PROSE, FACTIONS_T2_LINE, npcs=[], asked_for_work=True)
        spoken = [c for c in candidates if c["kind"] == "spoken"]
        self.assertEqual(len(spoken), 1, [c["line"] for c in candidates])
        self.assertIn("errands", spoken[0]["line"])
        self.assertIn("two silver", spoken[0]["line"])


class PayIsOwedOnceTakenOn(unittest.TestCase):
    """factions T2: stated pay is promised while offered, owed from the accept."""

    def setUp(self):
        _start()

    def test_promised_then_owed(self):
        with connect().closing() as conn:
            qid = quests.create_quest(conn, title="deliver small packages", steps=[{"title": "deliver"}],
                                      reward_units=200, status="offered")
            quest = quests.get_quest(conn, qid)
            self.assertEqual(quest["pay_status"], quests.PAY_PROMISED)
            self.assertEqual(quests.pay_owed(quest), 0)
            quests.accept_offered(conn, qid, turn=4)
            quest = quests.get_quest(conn, qid)
            self.assertEqual(quest["pay_status"], quests.PAY_OWED)
            lines = [r[0] for r in conn.execute("SELECT content FROM journal WHERE kind = 'quest'").fetchall()]
            self.assertTrue(any(line.startswith("Pay owed:") and "deliver small packages" in line for line in lines),
                            lines)

    def test_a_promise_turned_down_is_void(self):
        with connect().closing() as conn:
            qid = quests.create_quest(conn, title="tend errands", steps=[{"title": "tend"}], reward_gold=5,
                                      status="offered")
            quests.decline_offered(conn, qid, turn=3)
            self.assertEqual(quests.get_quest(conn, qid)["pay_status"], quests.PAY_VOID)


if __name__ == "__main__":
    unittest.main()
