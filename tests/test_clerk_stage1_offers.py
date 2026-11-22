"""The Clerk, stage 5: the first live run's F-G, F-F and F-H, from its recorded lines
(docs/showcase/clerk-stage1-findings-2026-11-03.md; the run dir's turns/NNN.json when it is on this machine,
else the same text verbatim). Rustwater, bottle caps, Keeper 1 [[A]] and Tomas Lambert [[B]] here.

F-G  The ask names the roster person, the line shows the code: the 8B said no to "Does the player pay
     Tomas Lambert 40 bottle caps" over "I pay @B forty caps". Now the line an ask shows carries the roster
     names (clerk_read.shown_line) and a candidate built from a code is not asked at all. T006 "I pay Bisi
     twenty caps" with no Bisi here builds nothing (clerk_name_unknown).
F-F  A player-first price was refused (clerk_no_offer), never answered. Now the player's offer is filed and
     the engine answers for the other side with the haggle check (clerk.propose_price): accept applies it,
     counter and refuse reach the narrator as done facts, and "Deal." next turn settles the counter.
F-H  "offer her thirty caps for it" was a payment of 30 for nothing. Now it is a buy of the thing the line
     priced earlier (the ancient-looking device), and "offer" never builds a bare pay.

Run:  cd tests && ../.venv/bin/python -m unittest test_clerk_stage1_offers
"""
from __future__ import annotations

import json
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-stage5-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}
RUN = Path("/home/stelliro/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage1-2026-11-03")

LINES = {
    3: "I offer @A twenty caps for the knife.",
    5: "I sell one of my spare knives to @A for thirty caps.",
    6: "I pay Bisi twenty caps toward my debt.",
    9: "I offer the gate keeper @A ten caps for the radio's parts, no wait, I sell him the radio for fifteen caps.",
    10: "Deal at fifteen caps? I hold out the radio to @A and wait for his answer.",
    11: "I hand @A my rope.",
    14: "I ask the keeper in the Ledger's office what she wants for the ancient-looking device on her shelf, "
        "then offer her thirty caps for it.",
    15: "I pay @B forty caps toward my debt.",
}
PURSE = 1200
DEBT = 200


def _line(turn: int) -> str:
    path = RUN / "turns" / f"{turn:03d}.json"
    if path.exists():
        try:
            recorded = str(json.loads(path.read_text(encoding="utf-8")).get("player_line") or "").strip()
            if recorded:
                return recorded
        except (OSError, ValueError):
            pass
    return LINES[turn]


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CLERK"]})
    os.environ.update(_ENV)
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Juno Vasquez", "player_public_name": "Juno", "start_location": "Rustwater",
                             "special_ability_origin": "none", "dice_checks_enabled": False, "currency_set": "caps"})


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


class Scripted:
    def __init__(self, reply="yes"):
        self.reply = reply
        self.prompts: list[str] = []

    def __call__(self, phase, prompt, max_tokens):
        self.prompts.append(prompt)
        return self.reply


def _decision(decision: str, price: int):
    def fake(offer, *, bid, check, relationship, keeper_row, cset, multiplier=None):
        return {"decision": decision, "price": price, "floor": 8, "ceiling_pct": 0.2, "mood": "neutral", "band": "Neutral",
                "outcome": "success", "round": 1, "rounds_left": 1, "relationship_event": None, "line": ""}
    return fake


class _Case(unittest.TestCase):
    """Juno at Rustwater with 1200 caps, three knives and a radio; Keeper 1 [[A]] and Tomas Lambert [[B]] here;
    200 caps owed to the Ledger."""

    def setUp(self):
        from app import clerk, clerk_read, clerk_scene, currency, purse, trade
        from app.db import connect

        self.connect = connect
        self.ask = Scripted("yes")
        clerk_read.ASK_OVERRIDE[0] = self.ask
        clerk_scene.ASK_OVERRIDE[0] = Scripted("yes")
        os.environ["AI_RPG_CLERK"] = "on"
        with connect().closing() as conn:
            trade.ensure_schema(conn)
            clerk.ensure_schema(conn)
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "debts", "journal"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM settings WHERE key = 'currency_config'")
            currency.update_currency_config(conn, {"set": "custom", "coin": "bottle cap", "coin_plural": "bottle caps", "rate": 25})
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            conn.execute("UPDATE player SET public_name = 'Juno' WHERE id = 1")
            conn.execute("UPDATE pacing SET value = '3' WHERE key = 'turn'")
            purse.write_purse(conn, PURSE, currency.active_set(conn))
            self.ids: dict[str, int] = {}
            for code, name, role in (("A", "Keeper 1", "keeper"), ("B", "Tomas Lambert", "clerk")):
                cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES (?, ?, ?, ?)",
                                   (code, self.here, name, role))
                self.ids[code] = int(cur.lastrowid)
            conn.execute("INSERT INTO inventory (code, name, quantity) VALUES ('I6', 'knife', 3), ('I7', 'radio', 1)")
            clerk.set_npc_purse(conn, self.ids["A"], 1420)
            clerk.owe(conn, "Ledger", DEBT, note="water filter", turn=0)
            conn.commit()
        self.people = [{"code": "A", "name": "Keeper 1", "id": self.ids["A"]}, {"code": "B", "name": "Tomas Lambert", "id": self.ids["B"]}]
        self.context = {"player": {"public_name": "Juno", "name": "Juno Vasquez"}, "npcs": self.people, "skills": [],
                        "settings": {"playthrough_options": {"dice_checks_enabled": False}},
                        "conversation_turn": {"addressed": ["A"]}}

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _turn(self, turn: int) -> None:
        with self.connect().closing() as conn:
            conn.execute("UPDATE pacing SET value = ? WHERE key = 'turn'", (str(turn),))
            conn.commit()

    def _read(self, line: str) -> dict:
        from app import world

        return world._clerk_requests_for_line(line, self.context, [], []) or {}

    def _purse(self) -> int:
        from app import purse

        with self.connect().closing() as conn:
            return purse.purse_units(conn)

    def _inventory(self) -> dict[str, int]:
        with self.connect().closing() as conn:
            return {r["name"]: int(r["quantity"]) for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}

    def _npc_purse(self, code: str) -> int | None:
        with self.connect().closing() as conn:
            row = conn.execute("SELECT purse_units FROM npcs WHERE code = ?", (code,)).fetchone()
            return None if row is None or row[0] is None else int(row[0])

    def _offers(self) -> list[dict]:
        from app import trade

        with self.connect().closing() as conn:
            return [trade._decode_offer(r) for r in conn.execute("SELECT * FROM trade_offers ORDER BY id").fetchall()]

    def _hold(self, code: str, name: str, qty: int = 1) -> None:
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "npc", self.ids[code], name, qty, 2)
            conn.commit()

    def _debt(self) -> int:
        with self.connect().closing() as conn:
            row = conn.execute("SELECT amount_units FROM debts ORDER BY id LIMIT 1").fetchone()
            return int(row[0]) if row else 0


# ---------------------------------------------------------------------------
# F-G: the ask shows the roster name; a code-built candidate is not asked
# ---------------------------------------------------------------------------


class AskShowsNames(_Case):
    def test_the_line_an_ask_shows_carries_the_roster_names_not_the_codes(self):
        from app import clerk_read

        inv = [{"code": "I6", "name": "knife", "quantity": 3}, {"code": "I7", "name": "radio", "quantity": 1}]
        shown = clerk_read.shown_line(_line(15), self.people, inv)
        self.assertEqual(shown, "I pay Tomas Lambert forty caps toward my debt.")
        self.assertNotIn("@B", shown)
        self.assertEqual(clerk_read.shown_line(_line(5), self.people, inv), "I sell one of my spare knives to Keeper 1 for thirty caps.")
        self.assertEqual(clerk_read.shown_line("I sell !I6 to @A for $30.", self.people, inv), "I sell knife to Keeper 1 for $30.")
        # A code after its own name is dropped, not doubled; a code nobody holds is left alone.
        self.assertEqual(clerk_read.shown_line("I hand Tomas [[B]]'s caps back to Tomas [[B]].", self.people, inv),
                         "I hand Tomas's caps back to Tomas.")
        self.assertEqual(clerk_read.shown_line("I nod to @Z.", self.people, inv), "I nod to @Z.")

    def test_t009_the_ask_over_a_name_built_sale_shows_keeper_1_and_no_code(self):
        pack = self._read(_line(9))
        self.assertEqual(len(self.ask.prompts), 1, self.ask.prompts)
        prompt = self.ask.prompts[0]
        self.assertIn("I sell him the radio for fifteen caps", prompt)
        # "the gate keeper @A": the code after its own name is dropped, not doubled.
        self.assertIn("I offer the gate keeper ten caps", prompt)
        self.assertNotIn("@A", prompt)
        self.assertTrue(prompt.endswith("Does the player sell the radio to Keeper 1 in this line? Answer yes or no."), prompt)
        # The "no wait" takes the parts offer back: one candidate, the sale, answered by the engine (F-F).
        self.assertEqual([(c["act"], c["item"]["name"], c["amount"], c["by"]) for c in pack["candidates"]], [("sell", "radio", 15, "name")])

    def test_t015_a_payment_by_code_is_not_asked_and_is_paid_against_the_debt(self):
        self.ask.reply = "no"
        self._turn(15)
        pack = self._read(_line(15))
        self.assertEqual(self.ask.prompts, [])
        self.assertEqual([u["phrase"] for u in pack["unasked"]], ["pay Tomas Lambert 40 bottle caps"])
        self.assertEqual(pack["dropped"], [])
        self.assertEqual([(r["act"], r["other"], r["amount"]) for r in pack["requests"]], [("pay", "B", 40)])
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_ok"])
        self.assertEqual(self._purse(), PURSE - 40)
        self.assertEqual(self._debt(), DEBT - 40)
        self.assertEqual(pack["done"], ["40 bottle caps to Tomas Lambert [[B]]; 160 bottle caps still owed."])

    def test_t005_a_sale_by_code_at_a_stated_price_is_not_asked_and_the_keeper_answers_it(self):
        self.ask.reply = "no"
        self._turn(5)
        pack = self._read(_line(5))
        self.assertEqual(self.ask.prompts, [])
        self.assertEqual([u["phrase"] for u in pack["unasked"]], ["sell the knife to Keeper 1"])
        # Thirty caps for a knife that sells at fifty: the keeper buys at half that (stage 8b, F-AH: a buyer's
        # price is below the reference), so thirty is over the buying price and the haggle rolls; never taken
        # outright at the player's sum.
        offered = pack["offers"][0]
        self.assertEqual((offered["act"], offered["item"], offered["stated"], offered["asking"], offered["basis"]),
                         ("sell", "knife", 30, 25, "reference"))
        self.assertIn(offered["decision"], ("countered", "refused", "withdrawn"))
        self.assertNotEqual(offered["outcome"], "not_rolled")
        self.assertEqual(pack["requests"], [])
        self.assertEqual(len(pack["done"]), 1, pack["done"])
        self.assertIn("Keeper 1 [[A]]", pack["done"][0])
        self.assertEqual(self._purse(), PURSE)
        self.assertEqual(self._inventory().get("knife"), 3)
        self.assertEqual(self._npc_purse("A"), 1420)
        offer = self._offers()[0]
        self.assertEqual((offer["kind"], offer["item_name"], offer["asking_price"]), ("sell", "knife", 25))
        self.assertIn(offer["status"], ("countered", "offered", "withdrawn", "declined"))

    def test_t006_a_name_nobody_here_holds_builds_nothing_against_the_one_addressed(self):
        pack = self._read(_line(6))
        self.assertEqual(pack["candidates"], [])
        self.assertEqual(pack["requests"], [])
        self.assertEqual(self.ask.prompts, [])
        self.assertEqual(len(pack["dropped"]), 1, pack["dropped"])
        self.assertIn("clerk_name_unknown: Bisi", pack["dropped"][0]["why"])
        self.assertEqual(self._purse(), PURSE)

    def test_t011_a_give_by_code_is_not_asked_and_refused_on_the_record(self):
        self.ask.reply = "no"
        pack = self._read(_line(11))
        self.assertEqual(self.ask.prompts, [])
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_not_held"])
        self.assertEqual(pack["refused"], ["Juno has no rope"])


# ---------------------------------------------------------------------------
# F-F: the player's price is filed as their offer and answered by the engine
# ---------------------------------------------------------------------------


class PlayerOfferAnswered(_Case):
    def setUp(self):
        super().setUp()
        self._hold("A", "knife")

    def test_t003_countered_the_counter_is_on_record_and_deal_next_turn_settles_it(self):
        from app import trade

        with mock.patch.object(trade, "resolve_haggle", _decision("counter", 25)):
            pack = self._read(_line(3))
        self.assertEqual([(o["act"], o["item"], o["stated"], o["decision"], o["price"], o["basis"]) for o in pack["offers"]],
                         [("buy", "knife", 20, "countered", 25, "reference")])
        self.assertEqual(pack["requests"], [])
        self.assertEqual(pack["refused"], [])
        self.assertEqual(pack["done"], ["Keeper 1 [[A]] wants 25 bottle caps for the knife, not 20 bottle caps."])
        offer = self._offers()[0]
        self.assertEqual((offer["kind"], offer["status"], offer["counter_price"], offer["last_player_bid"], offer["seller_npc_id"]),
                         ("buy", "countered", 25, 20, self.ids["A"]))
        self.assertEqual((self._purse(), self._inventory().get("knife"), self._npc_purse("A")), (PURSE, 3, 1420))
        # T004's shape: "Deal." answers the counter through the stage-4 path.
        self._turn(4)
        pack = self._read("Deal. I hand over the caps and take the knife.")
        self.assertEqual(pack["answer"]["action"], "accept")
        self.assertEqual([(r["act"], r["amount"], r["offer_id"]) for r in pack["requests"]], [("buy", 25, offer["id"])])
        self.assertEqual(pack["done"], ["the knife from Keeper 1 [[A]], for 25 bottle caps"])
        self.assertEqual((self._purse(), self._inventory().get("knife"), self._npc_purse("A")), (PURSE - 25, 4, 1420 + 25))
        self.assertEqual(self._offers()[0]["status"], "settled")

    def test_t003_accepted_the_buy_is_applied_now(self):
        from app import trade

        with mock.patch.object(trade, "resolve_haggle", _decision("accept", 20)):
            pack = self._read(_line(3))
        self.assertEqual(pack["offers"][0]["decision"], "accepted")
        self.assertEqual([(r["act"], r["amount"]) for r in pack["requests"]], [("buy", 20)])
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_ok"])
        self.assertEqual(pack["done"], ["the knife from Keeper 1 [[A]], for 20 bottle caps"])
        self.assertEqual((self._purse(), self._inventory().get("knife"), self._npc_purse("A")), (PURSE - 20, 4, 1440))
        offer = self._offers()[0]
        self.assertEqual((offer["status"], offer["total_price"]), ("settled", 20))

    def test_t003_refused_the_fact_reaches_the_narrator_and_the_offer_stays_open(self):
        from app import trade

        with mock.patch.object(trade, "resolve_haggle", _decision("refuse", 50)):
            pack = self._read(_line(3))
        self.assertEqual(pack["offers"][0]["decision"], "refused")
        self.assertEqual(pack["requests"], [])
        self.assertEqual(pack["done"], ["Keeper 1 [[A]] will not sell the knife for 20 bottle caps."])
        offer = self._offers()[0]
        self.assertEqual((offer["status"], offer["rounds"], offer["last_player_bid"]), ("offered", 1, 20))
        self.assertEqual(self._purse(), PURSE)

    def test_t003_unpatched_the_engine_rolls_and_a_low_sum_against_the_reference_is_countered_not_an_insult(self):
        pack = self._read(_line(3))
        offered = pack["offers"][0]
        self.assertEqual((offered["act"], offered["stated"], offered["asking"], offered["basis"]), ("buy", 20, 50, "reference"))
        self.assertIn(offered["decision"], ("countered", "accepted"))
        self.assertGreaterEqual(offered["price"], 20)
        self.assertLessEqual(offered["price"], 50)
        self.assertEqual(len(self._offers()), 1)
        if offered["decision"] == "countered":
            self.assertEqual(self._purse(), PURSE)
            self.assertEqual(self._offers()[0]["status"], "countered")
        else:
            self.assertEqual(self._purse(), PURSE - offered["price"])

    def test_a_buy_of_a_thing_the_keeper_does_not_hold_is_refused_not_held_and_files_no_offer(self):
        with self.connect().closing() as conn:
            conn.execute("DELETE FROM holdings")
            conn.commit()
        # The keeper's stock is on record (a rope) and lacks the knife: refused. With no holdings at all it would
        # be a proposal instead (stage 8b, F-AG; tests/test_clerk_stage3_scene.py).
        self._hold("A", "rope")
        pack = self._read(_line(3))
        self.assertEqual(pack["offers"][0]["decision"], "not_held")
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_not_held"])
        self.assertEqual(pack["refused"], ["Keeper 1 has no knife to sell"])
        self.assertEqual(self._offers(), [])
        self.assertEqual(self._purse(), PURSE)

    def test_t009_a_sale_at_a_stated_price_is_answered_and_applied(self):
        self._turn(9)
        pack = self._read(_line(9))
        self.assertEqual([(o["act"], o["item"], o["stated"], o["decision"], o["price"]) for o in pack["offers"]],
                         [("sell", "radio", 15, "accepted", 15)])
        self.assertEqual(pack["done"], ["the radio to Keeper 1 [[A]], for 15 bottle caps"])
        self.assertEqual(pack["refused"], [])
        self.assertEqual((self._purse(), self._inventory().get("radio", 0), self._npc_purse("A")), (PURSE + 15, 0, 1420 - 15))
        self.assertEqual(self._offers()[0]["status"], "settled")

    def test_a_sale_above_the_buyers_purse_is_countered_at_what_they_have(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.set_npc_purse(conn, self.ids["A"], 10)
            conn.commit()
        pack = self._read("I sell him the radio for fifteen caps.")
        self.assertEqual((pack["offers"][0]["decision"], pack["offers"][0]["price"]), ("countered", 10))
        self.assertEqual(pack["done"], ["Keeper 1 [[A]] will pay 10 bottle caps for the radio, not 15 bottle caps."])
        self.assertEqual((self._purse(), self._inventory().get("radio"), self._npc_purse("A")), (PURSE, 1, 10))
        self.assertEqual(self._offers()[0]["counter_price"], 10)

    def test_a_sale_with_no_sum_stays_clerk_no_offer(self):
        pack = self._read("I sell him the radio.")
        self.assertEqual(pack["offers"], [])
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_no_offer"])
        self.assertEqual(self._offers(), [])

    def test_shadow_mode_files_the_offer_and_the_answer_but_moves_nothing(self):
        from app import trade

        os.environ["AI_RPG_CLERK"] = "shadow"
        with mock.patch.object(trade, "resolve_haggle", _decision("accept", 20)):
            pack = self._read(_line(3))
        self.assertEqual(pack["mode"], "shadow")
        self.assertEqual(pack["offers"][0]["decision"], "accepted")
        self.assertNotIn("done", pack)
        offer = self._offers()[0]
        self.assertEqual((offer["status"], offer["total_price"]), ("accepted", 20))
        self.assertEqual((self._purse(), self._inventory().get("knife"), self._npc_purse("A")), (PURSE, 3, 1420))


# ---------------------------------------------------------------------------
# F-H: "offer N caps for it" is a buy, never a pay
# ---------------------------------------------------------------------------


class OfferForIt(_Case):
    def test_t014_offer_her_thirty_caps_for_it_buys_the_device_the_line_priced(self):
        from app import trade

        self._hold("A", "ancient-looking device")
        self._turn(14)
        with mock.patch.object(trade, "resolve_haggle", _decision("accept", 30)):
            pack = self._read(_line(14))
        self.assertEqual([(c["act"], c["item"]["name"], c["other"], c["amount"]) for c in pack["candidates"]],
                         [("buy", "ancient-looking device", "A", 30)])
        self.assertEqual(len(self.ask.prompts), 1)
        self.assertIn("buy a ancient-looking device from Keeper 1", self.ask.prompts[0])
        self.assertEqual([(o["act"], o["decision"], o["price"]) for o in pack["offers"]], [("buy", "accepted", 30)])
        self.assertEqual(pack["done"], ["the ancient-looking device from Keeper 1 [[A]], for 30 bottle caps"])
        self.assertEqual(self._purse(), PURSE - 30)
        self.assertEqual(self._inventory().get("ancient-looking device"), 1)

    def test_for_it_binds_to_the_keepers_one_holding_when_the_line_priced_nothing(self):
        from app import clerk_read

        self._hold("A", "ancient-looking device")
        with self.connect().closing() as conn:
            from app import clerk

            holdings = {"A": [h["item_name"] for h in clerk.holdings_of(conn, "npc", self.ids["A"])]}
        found = clerk_read.candidates("I offer her thirty caps for it.", inventory_rows=[], people_here=self.people,
                                      cset=_cset(), addressed="A", npc_holdings=holdings)
        self.assertEqual([(f["act"], f["item"]["name"], f["amount"]) for f in found], [("buy", "ancient-looking device", 30)])

    def test_with_nothing_to_bind_there_is_no_request_and_never_a_pay(self):
        pack = self._read("I offer her thirty caps for it.")
        self.assertEqual(pack["candidates"], [])
        self.assertEqual(pack["requests"], [])
        self.assertEqual(pack["dropped"][0]["why"], "nothing to bind 'it' to")
        self.assertEqual(self._purse(), PURSE)

    def test_offer_with_no_thing_is_never_a_payment_but_give_and_pay_are(self):
        from app import clerk_read

        self.assertEqual(clerk_read.candidates("I offer @A thirty caps.", inventory_rows=[], people_here=self.people, cset=_cset()), [])
        found = clerk_read.candidates("I give @A thirty caps.", inventory_rows=[], people_here=self.people, cset=_cset())
        self.assertEqual([(f["act"], f["amount"]) for f in found], [("pay", 30)])
        found = clerk_read.candidates("I hand over thirty caps to @A.", inventory_rows=[], people_here=self.people, cset=_cset())
        self.assertEqual([(f["act"], f["amount"]) for f in found], [("pay", 30)])


def _cset():
    from app import currency

    cset = currency.custom_set("bottle cap", "bottle caps", 25)
    cset.setdefault("generic_words", [])
    return cset


if __name__ == "__main__":
    unittest.main()
