"""The Clerk, stage 4 (docs/Clerk.md): trading end to end through the clerk, the NPC purse, debts, found coin.

From the recorded qwen30-waste100 run (2026-11-02), lines read from its inbox/ and turns/ when the run
dir is on this machine, else the same text verbatim:
  T40 "offer her five caps for the board": refused (no price on record), filed by the scene reader as the
      player's offer; Rosa's "half what it's worth" names no sum, so it stays offered.
  T42 "five caps is fine and hand her the circuit board": the stated sum meets the offer on record ->
      board -1, purse +5, Rosa's purse -5, offer settled, the `done` line. A bare "Deal." accepts the same way.
  T24 / T49 / T68 / T94: four payments to Bisi against the backstory's 200-cap debt -> 170, 150, 120, 80,
      each `done` line naming the remainder.
  T45 the six caps on the tile, then "I pick up the caps": purse +6, the holding gone, no inventory row.
A haggle below the asking price runs the engine's check (resolve_haggle stubbed to each decision) and the
three outcomes leave consistent records; a decline closes the offer; a sale to someone whose purse is short
is refused `clerk_cannot_pay` naming them; offers expire after 3 turns; get_state carries
`open_trade_offers` and the debt; shadow mode moves offer records only, never purse or inventory.

Run:  .venv/bin/python -m unittest tests.test_clerk_trade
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-trade-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}
RUN = Path("/home/stelliro/STELLIROS_WORKSHOP/morkyn-runs/qwen30-waste100-2026-11-02")

BACKSTORY = (
    "Juno grew up in Rustwater, a trading post built into a dry dam on the old interstate, sixty years after the "
    "bombs. She runs salvage out of the dead suburbs for the Ledger, the family that holds the dam's water rights, "
    "and owes them two hundred caps for a water filter she broke on her last run. Her brother Teo went north with "
    "a caravan to the Glassfields a month ago and never came back."
)
LINES = {
    24: "I count out thirty caps and hand them to Bisi, and ask her to mark them against my debt.",
    40: "I take the circuit board, and ask the woman her name, and offer her five caps for the board.",
    41: "I tell Rosa Teo is my brother, not my father, and ask her what she knows about him. Then I ask if she will "
        "buy the circuit board for eight caps.",
    42: "I tell Rosa five caps is fine and hand her the circuit board.",
    45: "I pick up the six caps from the tile and put them in my pocket, then thank Rosa.",
    49: "I walk up to the Ledger counter at #L1 and hand @E twenty caps toward my 200-cap debt.",
    68: "I walk back to the Ledger counter and pay @E thirty caps toward my debt.",
    94: "I take the discs, thank Teresa, then walk to @E Bisi and pay forty caps toward my two hundred cap debt.",
}
NARRATION = {
    40: ("The circuit board lies on the scarred wooden counter, its copper traces etched with the ghost of pre-war tech. "
         "You snatch it up—cold, slightly pitted—and turn to the woman behind the deli counter. “What’s your "
         "name?” you ask, voice low but firm.\n\n“Rosa,” she says, finally. Not loud. She shifts slightly, and your "
         "eye catches the name tag: Rosa Jansen. “You want five? That’s… half what it’s worth.” Her voice is "
         "dry but not unkind."),
    45: ("Snow falls steadily over Rustwater [[L1]], a fine white mist that clings to the edges of rooftops. You reach "
         "down, pluck the single tile from the ground—its surface worn smooth by years of foot traffic—and slide the "
         "stack of bottle-cap coinage into your pocket. They press warm through your breeches.\n\nRosa Jansen [[J]] "
         "watches, her hands tucked into the sleeves of her thick wool coat."),
}
PURSE = 610
BOARD_PRICE = 5
DEBT = 200
SETUP_DEBTS: list[dict] = []


def _turn_file(turn: int) -> dict:
    path = RUN / "turns" / f"{turn:03d}.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


def _line(turn: int) -> str:
    path = RUN / "inbox" / f"{turn:03d}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return str(_turn_file(turn).get("player_line") or LINES[turn])


def _narration(turn: int) -> str:
    return str(_turn_file(turn).get("narration") or NARRATION[turn])


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CLERK"]})
    os.environ.update(_ENV)
    from app import db, world
    from app.db import connect

    db.init_db()
    world.start_playthrough({"player_name": "Juno Vasquez", "player_public_name": "Juno", "start_location": "Rustwater",
                             "special_ability_origin": "none", "dice_checks_enabled": False, "currency_set": "caps",
                             "character_backstory": BACKSTORY})
    with connect().closing() as conn:
        SETUP_DEBTS.extend(dict(r) for r in conn.execute("SELECT * FROM debts").fetchall())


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

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.prompts.append(prompt)
        return self.reply


class _Case(unittest.TestCase):
    """A caps wasteland: Juno at Rustwater with 610 caps and the circuit board; Rosa, Bisi, Teresa and Glen here."""

    def setUp(self):
        from app import clerk, clerk_read, clerk_scene, currency, purse, trade
        from app.db import connect

        self.connect = connect
        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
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
            conn.execute("UPDATE pacing SET value = '40' WHERE key = 'turn'")
            purse.write_purse(conn, PURSE, currency.active_set(conn))
            self.ids: dict[str, int] = {}
            for code, name, role in (("J", "Rosa Jansen", "scrap trader"), ("E", "Bisi Fontaine", "ledger clerk"),
                                     ("D", "Teresa Silva", "guard"), ("G", "Glen", "water hauler")):
                cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES (?, ?, ?, ?)",
                                   (code, self.here, name, role))
                self.ids[code] = int(cur.lastrowid)
            conn.execute("INSERT INTO inventory (code, name, quantity) VALUES ('I1', 'worn boots', 1), ('I2', 'circuit board', 1)")
            conn.commit()
        self.people = [{"code": "J", "name": "Rosa Jansen", "id": self.ids["J"]}, {"code": "E", "name": "Bisi Fontaine", "id": self.ids["E"]},
                       {"code": "D", "name": "Teresa Silva", "id": self.ids["D"]}, {"code": "G", "name": "Glen", "id": self.ids["G"]}]
        self.context = {"player": {"public_name": "Juno", "name": "Juno Vasquez"}, "npcs": self.people, "skills": [],
                        "settings": {"playthrough_options": {"dice_checks_enabled": False}}}

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    # --- helpers ---

    def _turn(self, turn: int) -> None:
        with self.connect().closing() as conn:
            conn.execute("UPDATE pacing SET value = ? WHERE key = 'turn'", (str(turn),))
            conn.commit()

    def _read(self, line: str) -> dict:
        from app import world

        return world._clerk_requests_for_line(line, self.context, [], []) or {}

    def _scene(self, pack: dict, narration: str, line: str) -> dict:
        from app import world

        with self.connect().closing() as conn:
            out = world._clerk_scene_read(conn, {"_clerk": pack}, narration, line, "player") or {}
            conn.commit()
        return out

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

    def _open_sell(self, item: str, price: int, seller: str = "J", turn: int = 40, kind: str = "sell") -> int:
        from app import currency, trade

        with self.connect().closing() as conn:
            offer = trade.open_offer(conn, trade.make_offer(
                kind=kind, item_name=item, quantity=1, unit_price=price, cset=currency.active_set(conn),
                seller_npc_id=self.ids[seller], location_id=self.here, turn=turn,
            ))
            conn.commit()
            return int(offer["id"])

    def _debts(self) -> list[dict]:
        with self.connect().closing() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM debts ORDER BY id").fetchall()]

    def _owe(self, creditor, amount: int, note: str = "") -> dict:
        from app import clerk

        with self.connect().closing() as conn:
            row = clerk.owe(conn, creditor, amount, note=note, turn=0)
            conn.commit()
            return row or {}


# ---------------------------------------------------------------------------
# T40-T45: the board sold to Rosa, end to end
# ---------------------------------------------------------------------------


class BoardSale(_Case):
    def setUp(self):
        super().setUp()
        # The line is to the woman at the counter: the scene record has Rosa addressed (as the run's did).
        self.context["conversation_turn"] = {"addressed": ["J"]}

    def test_t40_the_offer_is_filed_and_rosas_answer_leaves_it_offered(self):
        before = (self._purse(), self._inventory(), self._npc_purse("J"))
        pack = self._read(_line(40))
        self.assertEqual([(r["act"], r["amount"]) for r in pack["requests"]], [("take", None), ("buy", 5)])
        # Stage 5: a buy of a thing the other side does not hold on record is clerk_not_held (was clerk_no_offer);
        # stage 8b (F-AG): with Rosa's stock on no record at all it is clerk_stock_unknown, a proposal, not a refusal.
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_not_held", "clerk_stock_unknown"])
        self.assertEqual(len(pack["done"]), 1, pack)
        self.assertIn("offers", pack["done"][0])
        self.assertTrue(pack["done"][0].endswith("'s."), pack["done"])
        self.assertEqual(len(pack["refused"]), 1, pack["refused"])
        self.assertTrue(pack["refused"][0].endswith("board here to take"), pack["refused"])
        self._scene(pack, _narration(40), _line(40))
        offers = self._offers()
        self.assertEqual([(o["kind"], o["item_name"], o["total_price"], o["status"], o["seller_npc_id"]) for o in offers],
                         [("buy", "board", 5, "offered", self.ids["J"])])
        self.assertEqual((self._purse(), self._inventory(), self._npc_purse("J")), before)

    def test_t41_a_question_answers_no_offer(self):
        self._read(_line(40))
        self._scene(self._read(_line(40)), _narration(40), _line(40))
        self._turn(41)
        pack = self._read(_line(41))
        self.assertNotIn("answer", pack)
        self.assertEqual(pack["requests"], [])
        self.assertEqual(self._offers()[0]["status"], "offered")

    def test_t42_the_stated_sum_meets_the_offer_on_record_and_settles_the_sale(self):
        pack = self._read(_line(40))
        self._scene(pack, _narration(40), _line(40))
        self._turn(42)
        pack = self._read(_line(42))
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_ok"])
        self.assertEqual(pack["done"], ["the circuit board to Rosa Jansen [[J]], for 5 bottle caps"])
        self.assertEqual(self._purse(), PURSE + BOARD_PRICE)
        self.assertEqual(self._inventory().get("circuit board", 0), 0)
        rosa = self._npc_purse("J")
        self.assertIsNotNone(rosa)
        with self.connect().closing() as conn:
            from app import clerk

            rolled = clerk.npc_purse(conn, self.ids["J"], store=False)
        # The purse stored is the rolled one less the five caps paid.
        self.assertEqual(rosa, rolled)
        self.assertGreaterEqual(rolled, 0)
        offer = self._offers()[0]
        self.assertEqual((offer["status"], offer["total_price"]), ("settled", BOARD_PRICE))
        self.assertEqual(pack["applied"][0]["npc_purse"], {self.ids["J"]: -BOARD_PRICE})

    def test_a_bare_deal_accepts_the_offer_on_record(self):
        self._open_sell("circuit board", BOARD_PRICE)
        rosa_before = None
        with self.connect().closing() as conn:
            from app import clerk

            rosa_before = clerk.npc_purse(conn, self.ids["J"])
            conn.commit()
        pack = self._read("Deal.")
        self.assertEqual(pack["answer"]["action"], "accept")
        self.assertEqual([(r["act"], r["amount"], r["offer_id"]) for r in pack["requests"]], [("sell", BOARD_PRICE, self._offers()[0]["id"])])
        self.assertEqual(pack["done"], ["the circuit board to Rosa Jansen [[J]], for 5 bottle caps"])
        self.assertEqual(self._purse(), PURSE + BOARD_PRICE)
        self.assertEqual(self._inventory().get("circuit board", 0), 0)
        self.assertEqual(self._npc_purse("J"), rosa_before - BOARD_PRICE)
        self.assertEqual(self._offers()[0]["status"], "settled")

    def test_a_decline_closes_the_offer_and_moves_nothing(self):
        self._open_sell("circuit board", BOARD_PRICE)
        before = (self._purse(), self._inventory())
        pack = self._read("No deal, Rosa. I'll keep it.")
        self.assertEqual(pack["answer"]["decision"], "declined")
        self.assertEqual(pack["requests"], [])
        self.assertEqual(self._offers()[0]["status"], "declined")
        self.assertEqual((self._purse(), self._inventory()), before)
        self.assertTrue(pack["done"] and "declined" in pack["done"][0], pack["done"])

    def test_a_sale_to_someone_whose_purse_is_short_is_refused_naming_them(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.set_npc_purse(conn, self.ids["G"], 3)
            conn.commit()
        self._open_sell("circuit board", BOARD_PRICE, seller="G")
        before = (self._purse(), self._inventory(), self._npc_purse("G"))
        pack = self._read("I sell Glen the circuit board for five caps.")
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_cannot_pay"])
        self.assertEqual(pack["refused"], ["Glen [[G]] cannot pay 5 bottle caps"])
        self.assertEqual((self._purse(), self._inventory(), self._npc_purse("G")), before)
        self.assertEqual(self._offers()[0]["status"], "offered")


# ---------------------------------------------------------------------------
# Haggling: the engine's check decides, three outcomes
# ---------------------------------------------------------------------------


def _decision(decision: str, price: int):
    def fake(offer, *, bid, check, relationship, keeper_row, cset, multiplier=None):
        return {"decision": decision, "price": price, "floor": 8, "ceiling_pct": 0.2, "mood": "neutral", "band": "Neutral",
                "outcome": "success", "round": 1, "rounds_left": 1, "relationship_event": None, "line": ""}
    return fake


class Haggling(_Case):
    def setUp(self):
        super().setUp()
        with self.connect().closing() as conn:
            conn.execute("UPDATE inventory SET quantity = 0 WHERE name = 'circuit board'")
            conn.commit()
        # Rosa offers the board at ten; the player bids eight.
        self.offer_id = self._open_sell("circuit board", 10, kind="buy")
        self.rosa_before = None
        with self.connect().closing() as conn:
            from app import clerk

            self.rosa_before = clerk.npc_purse(conn, self.ids["J"])
            conn.commit()

    def test_accepted_the_haggled_price_settles_the_purchase(self):
        from app import trade

        with mock.patch.object(trade, "resolve_haggle", _decision("accept", 8)):
            pack = self._read("I offer Rosa eight caps for the circuit board.")
        self.assertEqual(pack["answer"]["action"], "haggle")
        self.assertEqual(pack["answer"]["decision"], "accepted")
        self.assertEqual([(r["act"], r["amount"], r["offer_id"]) for r in pack["requests"]], [("buy", 8, self.offer_id)])
        self.assertEqual(pack["done"], ["the circuit board from Rosa Jansen [[J]], for 8 bottle caps"])
        self.assertEqual(self._purse(), PURSE - 8)
        self.assertEqual(self._inventory().get("circuit board", 0), 1)
        self.assertEqual(self._npc_purse("J"), self.rosa_before + 8)
        offer = self._offers()[0]
        self.assertEqual((offer["status"], offer["total_price"]), ("settled", 8))

    def test_countered_the_offer_stands_at_the_new_price_and_nothing_moves(self):
        from app import trade

        with mock.patch.object(trade, "resolve_haggle", _decision("counter", 9)):
            pack = self._read("I offer Rosa eight caps for the circuit board.")
        self.assertEqual(pack["answer"]["decision"], "countered")
        self.assertEqual(pack["requests"], [])
        self.assertEqual(pack["done"], ["Rosa Jansen [[J]] will not go below 9 bottle caps for the circuit board."])
        offer = self._offers()[0]
        self.assertEqual((offer["status"], offer["counter_price"], offer["rounds"], offer["last_player_bid"]), ("countered", 9, 1, 8))
        self.assertEqual((self._purse(), self._inventory().get("circuit board", 0), self._npc_purse("J")), (PURSE, 0, self.rosa_before))
        # The countered price is now the price on record: a buy at nine settles it.
        pack = self._read("I buy the circuit board from Rosa for nine caps.")
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_ok"])
        self.assertEqual(self._purse(), PURSE - 9)
        self.assertEqual(self._offers()[0]["status"], "settled")

    def test_withdrawn_the_offer_is_refused_and_nothing_moves(self):
        from app import trade

        with mock.patch.object(trade, "resolve_haggle", _decision("insulted", 11)):
            pack = self._read("I offer Rosa eight caps for the circuit board.")
        self.assertEqual(pack["answer"]["decision"], "withdrawn")
        self.assertEqual(pack["requests"], [])
        self.assertIn("withdraws the circuit board", pack["done"][0])
        self.assertEqual(self._offers()[0]["status"], "refused")
        self.assertEqual((self._purse(), self._inventory().get("circuit board", 0), self._npc_purse("J")), (PURSE, 0, self.rosa_before))

    def test_the_check_is_fed_the_players_stats_and_a_seeded_rng(self):
        from app import trade

        seen: dict = {}

        def fake_check(**kwargs):
            seen.update(kwargs)
            return {"outcome": "success", "enabled": True}

        with mock.patch.object(trade, "resolve_check", side_effect=fake_check), \
                mock.patch.object(trade, "resolve_haggle", _decision("counter", 9)):
            self._read("I offer Rosa eight caps for the circuit board.")
        self.assertEqual(seen.get("skill_code"), "persuasion")
        self.assertEqual(seen["opposition"]["name"], "Rosa Jansen")
        self.assertIsNotNone(seen.get("rng"))
        self.assertIn("dice_checks_enabled", seen.get("settings") or {})


# ---------------------------------------------------------------------------
# Debts: T24, T49, T68, T94 against the 200-cap debt
# ---------------------------------------------------------------------------


class Debts(_Case):
    def test_the_backstory_debt_is_read_and_filed_at_setup(self):
        from app import clerk, currency

        found = clerk.debt_from_backstory(BACKSTORY, currency.custom_set("bottle cap", "bottle caps", 25))
        self.assertEqual((found["creditor"], found["units"]), ("Ledger", DEBT))
        self.assertIn("water filter", found["note"])
        self.assertEqual([(d["creditor_kind"], d["creditor_name"], d["amount_units"]) for d in SETUP_DEBTS],
                         [("name", "Ledger", DEBT)])

    def test_four_payments_reduce_the_debt_in_order_and_the_done_line_names_the_remainder(self):
        self._owe("Ledger", DEBT, note="a water filter")
        expected = [(24, 30, 170), (49, 20, 150), (68, 30, 120), (94, 40, 80)]
        purse = PURSE
        bisi = None
        for turn, paid, left in expected:
            self._turn(turn)
            pack = self._read(_line(turn))
            pays = [(r, v) for r, v in zip(pack["requests"], pack["verdicts"]) if r["act"] == "pay"]
            self.assertEqual(len(pays), 1, (turn, pack["requests"], pack["verdicts"]))
            req, verdict = pays[0]
            self.assertEqual((req["other"], req["amount"], verdict["reason"]), ("E", paid, "clerk_ok"), (turn, verdict))
            self.assertIn(f"{paid} bottle caps to Bisi Fontaine [[E]]; {left} bottle caps still owed.", pack["done"], (turn, pack["done"]))
            purse -= paid
            self.assertEqual(self._purse(), purse, turn)
            debts = self._debts()
            self.assertEqual([(d["creditor_kind"], d["creditor_id"], d["amount_units"]) for d in debts], [("npc", self.ids["E"], left)], turn)
            now = self._npc_purse("E")
            if bisi is not None:
                self.assertEqual(now, bisi + paid)
            bisi = now
            self.assertTrue(pack.get("debts"), pack)
            self.assertEqual(pack["debts"], [f"Juno owes Bisi Fontaine [[E]] {left} bottle caps."])

    def test_a_payment_that_clears_the_debt_says_so(self):
        self._owe(self.ids["E"], 20)
        pack = self._read("I pay @E twenty caps toward my debt.")
        self.assertEqual(pack["done"], ["20 bottle caps to Bisi Fontaine [[E]]; the debt is cleared."])
        self.assertEqual(self._debts()[0]["amount_units"], 0)
        self.assertNotIn("debts", pack)

    def test_a_payment_to_someone_not_owed_touches_no_debt(self):
        self._owe("Ledger", DEBT)
        pack = self._read("I pay Rosa five caps.")
        self.assertEqual(pack["done"], ["5 bottle caps to Rosa Jansen [[J]]"])
        self.assertEqual([(d["creditor_kind"], d["amount_units"]) for d in self._debts()], [("name", DEBT)])


# ---------------------------------------------------------------------------
# Found coin reaches the purse by a take
# ---------------------------------------------------------------------------


class FoundCoin(_Case):
    def test_t45_the_caps_on_the_tile_then_picked_up(self):
        self._turn(44)
        self._scene({}, _narration(45), _line(45))
        with self.connect().closing() as conn:
            rows = [(r["owner_kind"], r["item_name"], r["qty"]) for r in conn.execute("SELECT * FROM holdings")]
        self.assertEqual(rows, [("place", "bottle caps", 6)])
        self._turn(45)
        pack = self._read("I pick up the caps.")
        self.assertEqual([(r["act"], (r["item"] or {}).get("name"), (r["item"] or {}).get("qty")) for r in pack["requests"]],
                         [("take", "bottle caps", 6)])
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_ok"])
        self.assertEqual(pack["done"], ["6 bottle caps, picked up"])
        self.assertEqual(self._purse(), PURSE + 6)
        self.assertNotIn("bottle caps", self._inventory())
        with self.connect().closing() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM holdings").fetchone()[0], 0)
        self.assertEqual(pack["applied"][0]["coin"], {"name": "bottle caps", "qty": 6, "units": 6})

    def test_a_counted_take_leaves_the_rest(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.here, "bottle caps", 6, 44)
            conn.commit()
        pack = self._read("I take two caps from the pile.")
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_ok"])
        self.assertEqual(self._purse(), PURSE + 2)
        with self.connect().closing() as conn:
            self.assertEqual(conn.execute("SELECT qty FROM holdings").fetchone()[0], 4)


# ---------------------------------------------------------------------------
# State, expiry, shadow mode
# ---------------------------------------------------------------------------


class StateAndExpiry(_Case):
    def test_get_state_carries_open_offers_the_debt_and_the_npc_purse(self):
        from app import clerk, world

        self._open_sell("circuit board", BOARD_PRICE)
        self._owe(self.ids["E"], DEBT, note="a water filter")
        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.here, "valve", 1, 40)
            clerk.set_npc_purse(conn, self.ids["J"], 300)
            conn.commit()
        state = world.get_state()
        self.assertEqual([(o["kind"], o["item_name"], o["units"], o["status"]) for o in state["open_trade_offers"]],
                         [("sell", "circuit board", BOARD_PRICE, "offered")])
        self.assertEqual([(d["creditor"], d["creditor_code"], d["units"]) for d in state["clerk"]["debts"]], [("Bisi Fontaine", "E", DEBT)])
        self.assertEqual(state["clerk"]["holdings_here"], [{"owner": "place", "item_name": "valve", "qty": 1}])
        rosa = next(n for loc in state["locations"] for n in loc.get("npcs") or [] if n.get("code") == "J")
        self.assertEqual(rosa["purse_units"], 300)
        self.assertIn("open_quest_offers", state)

    def test_offers_expire_after_three_turns(self):
        self._open_sell("circuit board", BOARD_PRICE, turn=40)
        self._turn(42)
        self._read("I look around.")
        self.assertEqual(self._offers()[0]["status"], "offered")
        self._turn(43)
        pack = self._read("Deal.")
        self.assertEqual(self._offers()[0]["status"], "expired")
        self.assertNotIn("answer", pack)
        self.assertEqual(self._purse(), PURSE)

    def test_shadow_mode_moves_offer_records_only(self):
        from app import trade

        os.environ["AI_RPG_CLERK"] = "shadow"
        self._open_sell("circuit board", BOARD_PRICE)
        pack = self._read("No deal, Rosa. I'll keep it.")
        self.assertEqual(pack["mode"], "shadow")
        self.assertEqual(self._offers()[0]["status"], "declined")
        self.assertNotIn("done", pack)
        self._open_sell("circuit board", 10, kind="buy")
        with self.connect().closing() as conn:
            conn.execute("UPDATE inventory SET quantity = 0 WHERE name = 'circuit board'")
            conn.commit()
        with mock.patch.object(trade, "resolve_haggle", _decision("accept", 8)):
            pack = self._read("I offer Rosa eight caps for the circuit board.")
        self.assertEqual(pack["answer"]["decision"], "accepted")
        self.assertEqual([v["reason"] for v in pack["verdicts"]], ["clerk_ok"])
        self.assertEqual(self._offers()[-1]["status"], "accepted")
        self.assertEqual((self._purse(), self._inventory().get("circuit board", 0), self._npc_purse("J")), (PURSE, 0, None))


class ThePacket(_Case):
    def test_on_mode_sends_done_and_debts_and_no_trade_offer_line(self):
        from app import world
        from app.turn_dsl import build_dsl_user_prompt

        self._owe(self.ids["E"], DEBT)
        pack = self._read("I pay @E twenty caps toward my debt.")
        context = dict(self.context)
        context["mechanics_context"] = {"clerk": {k: pack[k] for k in ("mode", "requests", "verdicts", "done", "refused", "debts") if k in pack}}
        prompt = build_dsl_user_prompt(context, "I pay @E twenty caps toward my debt.")
        packet = json.loads(prompt)
        self.assertEqual(packet["done"], ["20 bottle caps to Bisi Fontaine [[E]]; 180 bottle caps still owed."])
        self.assertEqual(packet["debts"], ["Juno owes Bisi Fontaine [[E]] 180 bottle caps."])
        self.assertNotIn("trade_offer", packet)
        # On mode with only the player's offer on a stock nobody recorded (stage 8b, F-AG: a proposal told as a
        # done fact, not a refusal): the clerk owns the offer, so no trade_offer line either.
        pack = self._read("I offer Rosa five caps for the valve.")
        context["mechanics_context"] = {"clerk": {k: pack[k] for k in ("mode", "requests", "verdicts", "done", "refused") if k in pack}}
        packet = json.loads(build_dsl_user_prompt(context, "I offer Rosa five caps for the valve."))
        self.assertNotIn("trade_offer", packet)
        self.assertFalse(packet.get("refused"))
        # Staged-full3 2026-11-22: Rosa's trade (scrap trader) says she has stock to sell, so the clerk now answers
        # the offer with her price instead of filing a bare proposal; either is a done fact naming the valve.
        self.assertTrue(any(("offers" in line or "wants" in line) and "valve" in line for line in packet.get("done") or []),
                        packet.get("done"))
        self.assertIsNotNone(world)


if __name__ == "__main__":
    unittest.main()
