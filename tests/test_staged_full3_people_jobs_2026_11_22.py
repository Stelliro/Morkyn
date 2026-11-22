"""People rows, jobs and save slots from the third full staged 8B run (build e35dfa4, 2026-11-22).

Evidence: playtest-runs/2026-11-22-full3/stage_<name>_b|_c/run1 (trace "turn" field used for turn numbers).

fighting T3-T47: lines to Gravedigger 1 @A were answered by four new gravedigger rows (Nichola, Odelia,
           Avice Quarrel, Nicolina); T9 "Merchant 3" became "3" and a drawn "Lowen"; T11 "the merchant
           named Hugh" while kicking Merchant 3 @H minted Hugh; T46 a faded person's code N was handed out again.
map T6:    Abner Gage, shopkeeper, beside the keeper Man 1 @B; T13 the bandit's name "Maron" became "Rolf".
items T1:  'NAME - Elias Lacey; ROLE - Baker' filed a second Elias Lacey called "- Elias Lacey".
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

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged3-people-jobs-")))

from app import unnamed, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def _start():
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": "Cinderford Market",
                             "special_ability_origin": "none"})


def _here(conn) -> int:
    return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])


def _numbered(conn, kind: str, role: str = "") -> dict:
    shell = world.create_shell_npc(conn, _here(conn), presence="event_worthy", role=role or kind.lower(), kind=kind)
    return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (shell["code"],)).fetchone())


def _count(conn, role: str) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM npcs WHERE LOWER(role) = ?", (role,)).fetchone()[0])


FIGHT_T3_PROSE = (
    "You stride over to the gravedigger, a weathered man with calloused hands. \"Good day,\" you greet him, "
    "smiling warmly. \"I am Maren, new in town. What is your name?\"\n\nThe gravedigger looks up at you, "
    "squinting under his wide-brimmed hat. \"I'm Drogo Dunmore,\" he says. He sizes you up, taking in your "
    "travel-worn boots and worn leather cloak."
)
FIGHT_T47_PROSE = (
    "You approach the gravedigger, Nicolina, and apologize for your earlier rudeness. \"I have behaved badly "
    "today,\" you say. \"You were right to be angry with me.\" The gravedigger regards you coolly but says nothing."
)
FIGHT_T11_PROSE = (
    "You lunge forward and kick the merchant named Hugh hard in the knee with your boot. The blow lands solidly "
    "but his leg doesn't buckle. \"Watch it!\" he snaps at you."
)


class OnePersonOneRow(unittest.TestCase):
    """fighting T3-T47, T9, T11; map T6, T13."""

    def test_a_numbered_label_is_that_row_never_a_drawn_name(self):
        _start()
        with connect().closing() as conn:
            merchants = [_numbered(conn, "Merchant") for _ in range(3)]
            third = merchants[2]
            got = world._upsert_npc(conn, {"name": "Merchant 3", "role": "merchant", "location": "L1"})
            coded = world._upsert_npc(conn, {"name": "Merchant 3", "code": third["code"], "role": "merchant"})
            self.assertEqual(got, third["id"])
            self.assertEqual(coded, third["id"])
            self.assertEqual(_count(conn, "merchant"), 3)

    def test_the_op_name_for_the_addressed_row_renames_it(self):
        """fighting T3: role_figure_is_known_person bound "Drogo" to A, then the label came back and a new B was drawn."""
        _start()
        with connect().closing() as conn:
            a = _numbered(conn, "Gravedigger")
            ops = [{"name": "Drogo", "role": "gravedigger", "location": "L1"}]
            shown = world._npcs_shown_in_prose(conn, ops, FIGHT_T3_PROSE)
            for npc in shown:
                world._upsert_npc(conn, npc)
            row = conn.execute("SELECT * FROM npcs WHERE id = ?", (a["id"],)).fetchone()
            self.assertEqual((row["code"], row["name"]), (a["code"], "Drogo"))
            self.assertEqual(_count(conn, "gravedigger"), 1)
            alias = conn.execute("SELECT entity_code FROM aliases WHERE alias = 'Gravedigger 1'").fetchone()
            self.assertEqual(alias["entity_code"], a["code"])

    def test_a_coded_op_with_a_name_renames_a_numbered_row(self):
        _start()
        with connect().closing() as conn:
            a = _numbered(conn, "Bandit")
            got = world._upsert_npc(conn, {"name": "Maron", "code": a["code"], "role": "bandit", "attitude": "wary"})
            self.assertEqual(got, a["id"])
            self.assertEqual(conn.execute("SELECT name FROM npcs WHERE id = ?", (a["id"],)).fetchone()[0], "Maron")
            self.assertEqual(_count(conn, "bandit"), 1)

    def test_a_new_op_in_the_addressed_rows_trade_is_that_row(self):
        """fighting T7 (Avice Quarrel for @A), map T6 (Abner Gage, shopkeeper, for the keeper Man 1 @B)."""
        _start()
        with connect().closing() as conn:
            a = _numbered(conn, "Gravedigger")
            keeper = _numbered(conn, "Man", role="shopkeeper")
            ops = [{"name": "Avice Quarrel", "role": "gravedigger", "location": "L1"},
                   {"name": "Abner Gage", "role": "shopkeeper", "location": "L1"}]
            bound = world._bind_new_to_numbered(conn, ops, unnamed.focus_codes(conn, f"I tell @{a['code']} and @{keeper['code']}"))
            self.assertEqual(sorted(bound), sorted([a["code"], keeper["code"]]))
            for npc in ops:
                world._upsert_npc(conn, npc)
            names = {r["code"]: r["name"] for r in conn.execute("SELECT code, name FROM npcs").fetchall()}
            self.assertEqual(names[a["code"]], "Avice Quarrel")
            self.assertEqual(names[keeper["code"]], "Abner Gage")
            self.assertEqual(len(names), 2)

    def test_no_focus_or_a_named_row_binds_nothing(self):
        _start()
        with connect().closing() as conn:
            a = _numbered(conn, "Gravedigger")
            ops = [{"name": "Avice Quarrel", "role": "gravedigger", "location": "L1"}]
            self.assertEqual(world._bind_new_to_numbered(conn, ops, set()), [])
            conn.execute("UPDATE npcs SET name = 'Drogo' WHERE id = ?", (a["id"],))
            self.assertEqual(world._bind_new_to_numbered(conn, ops, {a["code"]}), [])
            # Another trade is someone else.
            b = _numbered(conn, "Merchant")
            ops = [{"name": "Wilf Barrow", "role": "carter", "location": "L1"}]
            self.assertEqual(world._bind_new_to_numbered(conn, ops, {b["code"]}), [])

    def test_a_name_said_in_the_figures_own_line_is_told(self):
        _start()
        with connect().closing() as conn:
            a = _numbered(conn, "Gravedigger")
            got = unnamed.rename_told(conn, FIGHT_T3_PROSE, "Drogo Dunmore", _here(conn))
            self.assertEqual(got and got["code"], a["code"])

    def test_the_foe_among_several_takes_the_told_name(self):
        """fighting T11: kick Merchant 3 @H, "the merchant named Hugh" with three merchants here."""
        _start()
        with connect().closing() as conn:
            merchants = [_numbered(conn, "Merchant") for _ in range(3)]
            third = merchants[2]
            self.assertIsNone(unnamed.rename_told(conn, FIGHT_T11_PROSE, "Hugh", _here(conn)))
            focus = unnamed.focus_codes(conn, f"I kick Merchant 3 @{third['code']} in the knee.")
            got = unnamed.rename_told(conn, FIGHT_T11_PROSE, "Hugh", _here(conn), focus)
            self.assertEqual(got and got["code"], third["code"])
            self.assertEqual(_count(conn, "merchant"), 3)

    def test_the_scene_naming_the_addressed_one_files_no_twin(self):
        """fighting T47: "the gravedigger, Nicolina" while the player speaks to Gravedigger 1 @A."""
        _start()
        with connect().closing() as conn:
            a = _numbered(conn, "Gravedigger")
            result = {"npcs": []}
            world._ensure_npcs_from_narration(conn, result, FIGHT_T47_PROSE, _here(conn), focus={a["code"]})
            self.assertEqual(_count(conn, "gravedigger"), 1)
            self.assertEqual(conn.execute("SELECT name FROM npcs WHERE id = ?", (a["id"],)).fetchone()[0], "Nicolina")


    def test_role_drift_names_a_numbered_holder_instead_of_writing_its_label(self):
        """fighting T47 replayed: the drift repair turned "the gravedigger, Nicolina" into "..., Gravedigger 1"."""
        _start()
        with connect().closing() as conn:
            a = _numbered(conn, "Gravedigger")
            text, changes = world._repair_role_name_drift(conn, FIGHT_T47_PROSE)
            self.assertNotIn("Gravedigger 1", text)
            self.assertIn("Nicolina", text)
            self.assertEqual(conn.execute("SELECT name FROM npcs WHERE id = ?", (a["id"],)).fetchone()[0], "Nicolina")


class ListMarksAreNoName(unittest.TestCase):
    """items T1: 'NPC_NEW: "NAME - Elias Lacey; ROLE - Baker; LOC - [[L1]]"'."""

    def test_the_parser_drops_the_dashes(self):
        from app import turn_dsl

        turn = turn_dsl.parse_dsl_turn('===NAR===\nYou approach Elias Lacey, the baker.\n===OPS===\n'
                                       'NPC_NEW: "NAME - Elias Lacey; ROLE - Baker; LOC - [[L1]]"\n')
        npcs = [n for n in turn.get("npcs") or [] if isinstance(n, dict)]
        self.assertTrue(npcs)
        self.assertEqual(npcs[0].get("name"), "Elias Lacey")
        self.assertEqual(npcs[0].get("role"), "Baker")

    def test_upsert_strips_them_and_finds_the_known_person(self):
        _start()
        with connect().closing() as conn:
            first = world._upsert_npc(conn, {"name": "Elias Lacey", "role": "baker", "location": "L1"})
            again = world._upsert_npc(conn, {"name": "- Elias Lacey", "role": "- Baker", "location": "L1"})
            self.assertEqual(first, again)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM npcs").fetchone()[0], 1)


class FadedCodeIsKept(unittest.TestCase):
    """fighting T46: Linnet Warrender's N went to a new "Nicolina" after she faded."""

    def test_a_new_row_never_takes_a_faded_code(self):
        from app import sketches

        _start()
        with connect().closing() as conn:
            ids = [world._upsert_npc(conn, {"name": n, "role": "mason", "location": "L1"})
                   for n in ("Linnet Warrender", "Ulric Wainwright")]
            last = conn.execute("SELECT * FROM npcs WHERE id = ?", (ids[-1],)).fetchone()
            faded_code = str(last["code"])
            sketches._fade(conn, last, 35, {"faded": []})
        with connect().closing() as conn:
            new_id = world._upsert_npc(conn, {"name": "Nicolina Hart", "role": "gravedigger", "location": "L1"})
            new_code = conn.execute("SELECT code FROM npcs WHERE id = ?", (new_id,)).fetchone()[0]
            self.assertNotEqual(new_code, faded_code)
            got = sketches.revive_named_by_player(conn, f"I wave to @{faded_code}.", 47)
        self.assertEqual(got, ["Ulric Wainwright"])


MAGIC_T5_OFFER = ("If you can carry a message to the River Guild and back, I'll pay you a copper each way. "
                  "They're just across the square, in that tall house with the banners.")
MAGIC_T7_LINE = '"Then I\'ll take one loaf," I say to @A, and I pay her the price she named and take the loaf of bread.'
MAGIC_T7_PROSE = (
    "Alditha wipes her hands on her apron and leans towards you, lowering her voice. \"If you can carry a note to "
    "the head of the local chapter of the Toll Wardens across the square here, and bring back their answer, I'll "
    "pay you two coppers for it.\"\n\n\"Then I'll take one loaf,\" you say, pointing to the round loaves.\n\n"
    "\"Two coppers for the bread,\" she says. \"And two more when you return with their answer.\""
)
MAGIC_T15_LINE = "I sit down on a bench out of the way and meditate for an hour to recover my mana."
MAGIC_T15_PROSE = (
    "You sit down on a bench out of the way and begin to meditate. At last, after about an hour, you feel fully "
    "restored.\n\nEadric [[F]] nods back. \"Care for a bit of work?\"\n\nYou consider it for a moment as he goes on: "
    "\"We've got a message that needs delivering to the guild's outpost downriver. Not too far.\""
)
FACTIONS_T16_LINE = ('"@A, I kept the watch on the road as you asked and saw off the trouble at the gate. The shift '
                     'is done; I\'ll take the two silver you promised."')
FACTIONS_T16_PROSE = (
    "“@A, I kept the watch on the road as you asked and saw off the trouble at the gate. The shift is done; I'll "
    "take the two silver you promised,” you say. You stand down from the Barracks gate, your shift over. The guard "
    "Sibyl [[A]] regards you with a mixture of weariness and curiosity. \"Two silver,\" she says. \"I'll get it for "
    "you.\"\n\nThis night's patrol was uneventful but long. Sibyl [[A]] returns with two silver coins in her palm. "
    "She hands them over as you thank her and start walking back out of the barracks gates towards town."
)


def _giver(conn, name: str, role: str) -> dict:
    shell = world.create_shell_npc(conn, _here(conn), presence="event_worthy", role=role)
    conn.execute("UPDATE npcs SET name = ? WHERE code = ?", (name, shell["code"]))
    return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (shell["code"],)).fetchone())


def _job(conn, title: str, giver: dict, **kw) -> dict:
    from app import quests

    qid = quests.create_quest(conn, title=title, steps=[{"title": title, "description": title}],
                              giver_npc_id=int(giver["id"]), **kw)
    return dict(conn.execute("SELECT * FROM quests WHERE id = ?", (qid,)).fetchone())


class PayIsTheStatedSum(unittest.TestCase):
    """magic T4/T6: "a copper each way" was filed as the die's 9 gold 43 silver; "two coppers for it" became 1 gold."""

    def test_offer_line_sum_in_base_units(self):
        from app import currency, quest_parser as qp

        _start()
        self.assertEqual(qp.offered_pay_units(MAGIC_T5_OFFER), [2])
        self.assertEqual(qp.stated_pay_units(MAGIC_T5_OFFER), 2)
        self.assertEqual(int(currency.parse_amount("a silver coin", currency.current_set())["units"]), 100)
        self.assertIsNone(currency.parse_amount("a gold ring", currency.current_set()))

    def test_the_card_keeps_a_named_sum(self):
        from app import quest_offers as qo

        _start()
        self.assertTrue(qo._names_pay("a copper each way"))

    def test_agreed_price_writes_the_exact_sum(self):
        from app import quest_parser as qp

        _start()
        with connect().closing() as conn:
            alditha = _giver(conn, "Alditha Moorcroft", "baker")
            job = _job(conn, "Carry a note to the Toll Wardens", alditha, reward_gold=9)
            change = qp.settle_agreed_price(conn, narration=MAGIC_T7_PROSE, player_input=MAGIC_T7_LINE,
                                            touched_codes={str(job["code"])})
            row = conn.execute("SELECT reward_gold, reward_units FROM quests WHERE id = ?", (job["id"],)).fetchone()
        self.assertIsNotNone(change)
        self.assertEqual(int(row[1]), 2)  # exact; reward_gold is only the whole-gold mirror


class MeditatingIsNoStep(unittest.TestCase):
    """magic T15: meditating was written as a done step "Meditated" on the message job."""

    def test_deed_not_in_the_passage_is_refused(self):
        from app import quest_offers as qo

        _start()
        active = [{"code": "Q1", "title": "Message to River Guild", "status": "active",
                   "current_objective": "carry the message to the River Guild"}]
        replies = iter([{"finished": "no", "why": "told about it"}, {"work": "Meditated"}])
        report = qo.run_progress_pass(MAGIC_T15_PROSE, MAGIC_T15_LINE, active=active,
                                      ask=lambda *a, **k: next(replies))
        self.assertEqual(report["worked"], [], report)

    def test_a_deed_the_passage_shows_is_kept(self):
        from app import quest_offers as qo

        self.assertTrue(qo._deed_in_passage("Delivered the message", "You deliver the message to the clerk."))
        self.assertFalse(qo._deed_in_passage("Meditated", "We've got a message that needs delivering."))


class PaidForReportedWorkIsTheHandIn(unittest.TestCase):
    """factions T16: Sibyl handed over the two silver for the road watch just reported done; the job stayed open."""

    def test_hand_in_completes_without_an_ask(self):
        from app import quest_offers as qo

        _start()
        active = [{"code": "Q1", "title": "Road Watch", "status": "active", "current_objective": "Road Watch"}]

        def no_ask(*a, **k):
            raise AssertionError("no ask for a hand-in")

        report = qo.run_progress_pass(FACTIONS_T16_PROSE, FACTIONS_T16_LINE, active=active, ask=no_ask)
        self.assertEqual([u["action"] for u in report["updates"]], ["complete"], report)
        self.assertIn("hands them over", report["updates"][0]["evidence"])

    def test_the_job_is_finished_and_paid(self):
        from app import quest_parser as qp

        _start()
        with connect().closing() as conn:
            sibyl = _giver(conn, "Sibyl", "guard")
            job = _job(conn, "Road Watch", sibyl, reward_units=200)
            before = int(conn.execute("SELECT purse_units FROM player WHERE id = 1").fetchone()[0])
            changes = {"updates": [{"quest": str(job["code"]), "action": "complete",
                                    "evidence": "She hands them over as you thank her and start walking back out "
                                                "of the barracks gates towards town."}]}
            qp.apply_quest_changes(conn, changes, narration=FACTIONS_T16_PROSE, player_input=FACTIONS_T16_LINE, turn=16)
            status = conn.execute("SELECT status FROM quests WHERE id = ?", (job["id"],)).fetchone()[0]
            after = int(conn.execute("SELECT purse_units FROM player WHERE id = 1").fetchone()[0])
        self.assertEqual(status, "completed")
        self.assertEqual(after - before, 200)

    def test_no_report_no_hand_in(self):
        from app import quest_offers as qo

        active = [{"code": "Q1", "title": "Road Watch", "status": "active", "current_objective": "Road Watch"}]
        found = qo.find_progress_candidates(FACTIONS_T16_PROSE, "I ask @A about the road watch.", active=active)
        self.assertFalse(any(c.get("hand_in") for c in found), found)


class SlotRestoresIntoANewDataDir(unittest.TestCase):
    """persist: trade_offers, price_index and price_ledger are made on first use, not by init_db, so a slot
    loaded into a brand-new data dir skipped them and the offers and prices were lost."""

    def test_every_carried_table_comes_back_in_a_fresh_data_dir(self):
        import shutil

        _start()
        with connect().closing() as conn:
            conn.execute("INSERT INTO dice_rolls (turn, tag, kind) VALUES (3, 'persuasion', 'check')")
            from app import trade

            trade.ensure_schema(conn)
            conn.execute("INSERT INTO price_index (item_key, item_name, first_price, avg_price, min_price, "
                         "max_price, last_price) VALUES ('rope', 'rope', 300, 300, 300, 300, 300)")
            conn.execute("INSERT INTO price_ledger (item_key, item_name, unit_price) VALUES ('rope', 'rope', 300)")
            conn.execute("INSERT INTO trade_offers (code, status) VALUES ('T1', 'offered')")
        with connect().closing() as conn:
            before = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                      for t in ("dice_rolls", "price_index", "price_ledger", "trade_offers", "npcs", "locations")}
        world.save_campaign_slot("freshdir")
        # A slot keeps its large strings in the shared _blobs store beside it (world.externalise_blobs), so a
        # save moves between data folders with its slots folder, blob store included, as it does here.
        old_slots = world.campaign_slots_dir()
        saved_env = {k: os.environ.get(k) for k in isolated_data_env(tempfile.mkdtemp())}
        fresh = isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged3-fresh-"))
        os.environ.update(fresh)
        try:
            init_db()
            with connect().closing() as conn:
                have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            self.assertNotIn("trade_offers", have, "the fresh dir must start without the first-use tables")
            shutil.copytree(old_slots, world.campaign_slots_dir(), dirs_exist_ok=True)
            world.load_campaign_slot("freshdir")
            with connect().closing() as conn:
                after = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in before}
        finally:
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        self.assertEqual(after, before)


FIGHT_T44_LINE = 'I keep my hands open and say to Agnes Joliffe @M, "I was wrong to strike you. I am sorry."'
FIGHT_T44_PROSE = (
    "“I was wrong to strike you. I am sorry,” you say. Agnes Joliffe [[M]] looks at you for a long moment. "
    "Then, with an irritated huff, the merchant nods. \"Apology accepted,\" Agnes says shortly, still wary. \"But "
    "that doesn't fix my goods.\"\n\n\"I'll pay you for them,\" Maren says. \"What are they worth?\""
)
FIGHT_T49_LINE = "I pick up a loaf from the baker's stall and put it in my pack without paying."


class PlayerNameTagIsTheirVoice(unittest.TestCase):
    """fighting T44: '"I'll pay you for them," Maren says' gave the player words; T49 the narrator paid for them."""

    def test_name_tag_reads_as_you(self):
        from app.narration_pipeline import player_name_tags_to_you

        text, changed = player_name_tags_to_you(FIGHT_T44_PROSE, ["Maren Ostrel", "Maren"])
        self.assertIn('"I\'ll pay you for them," you say.', text)
        self.assertEqual(len(changed), 1)
        self.assertIn('Agnes says shortly', text)

    def test_the_invented_line_goes(self):
        from app import llm

        ctx = {"player": {"name": "Maren Ostrel"}, "current_location": {"npcs": [{"name": "Agnes Joliffe"}]}}
        out = llm._drop_player_overreach({"narration": FIGHT_T44_PROSE}, FIGHT_T44_LINE, "t", [], context=ctx)
        self.assertNotIn("I'll pay you for them", out["narration"])
        self.assertIn("Apology accepted", out["narration"])

    def test_a_name_someone_here_shares_is_left(self):
        from app import llm

        ctx = {"player": {"name": "Maren Ostrel"}, "current_location": {"npcs": [{"name": "Maren Hale"}]}}
        self.assertEqual(llm._player_tag_names(ctx), ["Maren Ostrel"])

    def test_without_paying_is_no_payment(self):
        from app import llm

        prose = ("The baker glances up as you approach her stall.\n\nYou hold up a silver coin instead, the only "
                 "thing of value you have on you right now.\n\nYou tuck the bread into your pack, feeling it "
                 "nestle next to your water skins and rations.")
        _kept, gone = llm.drop_invented_player_acts_text(prose, FIGHT_T49_LINE)
        self.assertTrue(any("silver coin" in g for g in gone), gone)
        _kept, gone = llm.drop_invented_player_acts_text(prose, "I pay her a silver coin for the loaf.")
        self.assertFalse(any("silver coin" in g for g in gone), gone)


if __name__ == "__main__":
    unittest.main()
