"""Buying and hand-overs, from the sixth staged full run on Hermes 3 8B with AI_RPG_CLERK=on (2026-11-23,
playtest-runs/2026-11-23-full6: stage_items_q, stage_factions_g, stage_magic_t, stage_map_r). The lines and scenes
are the recorded ones; the small asks are mocked.

S  The spoken price (mechanism): a buy with no price on record takes the price the seller said aloud in the last
   scenes, found by the engine (clerk_scene.spoken_prices) and confirmed by one yes/no on the one sentence
   (world._clerk_spoken_price); it is the asking price before any reference (clerk.propose_price ``spoken``) and goes
   into the ledger. Items T12/T13 ("Five copper for this beauty"), T27 ("at the price he named"), T34, factions T7,
   magic T7 ("10 silver pieces"), map T5.
Q  A question about a price is never a buy (items T11: the apple held out at no price was accepted).
G  A gift at no price never prices a buy at a stated sum (factions T9 paid nothing): clerk._price_on_record.
P  A pay with no sum "for the loaf" is the loaf's buy with the sum still open (factions T7).
O  One buy line, one buy (map T15 bought the waterskin twice): clerk_read._one_transaction / _pay_and_take.
H  The asked-for hand-over is decided once, before the item readers (items T4 whetstone, T8 apple):
   world._clerk_hand_over_early.
U  "use the whetstone to scrape ... my worn boots" uses the whetstone (items T29).
B  "pick the whetstone back up" with no record of it is not reconciled from a scene sentence (items T31).
F  Finds only on a line that searches or takes (factions T2 chore, T12 question, magic T8 "a look"); a thing a
   person here holds on record is no find lying here (magic T7).

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full6_clerk_2026_11_23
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full6-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

ITEMS_T4_LINE = ('I say to Sewal Yates @A, "Might I have a spare whetstone to carry with me? Hand it over and I would be '
                 'grateful."')
ITEMS_T4_NARR = ('You approach Sewal Yates [[A]], who is busy at his market stall. "Might I have a spare whetstone to carry '
                 'with me? Hand it over and I would be grateful," you say.\n\nSewal pauses in his work, looks you up and '
                 'down, then reaches beneath the counter. "Of course, you can have one of mine. Here." He tosses a small '
                 'whetstone wrapped in leather into your hands. "I\'m glad to see you again."')
ITEMS_T4_OP = {"name": "whetstone", "description": "", "item_type": "misc", "quantity_delta": 1}
ITEMS_T8_LINE = ('I walk to the fruit cart and say to Merchant 2 @B, "Good day. I am Maren. Could you spare an apple for a '
                 'hungry traveller? Hand it over and I will carry it with me."')
ITEMS_T8_NARR = ('At a fruit cart, you catch the eye of one of the merchant\'s assistants - a young woman with a kind '
                 'expression.\n\n"Good day. I am Maren. Could you spare an apple for a hungry traveller? Hand it over and I '
                 'will carry it with me," you say.\n\nThe young merchant\'s face softens.\n\n"Of course - here, take '
                 'this." She reaches into a basket of apples and pulls out one that appears ripe and juicy. "Best be on '
                 'your way then!"')
ITEMS_T11_LINE = 'I say to Merchant 2 @B, "How much for one apple? Name your price and I will pay it."'
ITEMS_T12_PREV = ('You stand in the market square of Cinderford, surrounded by farmers and peddlers hawking their wares.\n\n'
                  '"You have some apples?" you ask Merchant 2.\n"An honest price for a single autumn\'s gift? Five copper '
                  'for this beauty," they say, holding up a shiny red apple.')
ITEMS_T12_LINE = "I buy one apple from Merchant 2 @B and pay the price."
ITEMS_T13_LINE = "I pay Merchant 2 @B 5 copper for one more apple and take it."
ITEMS_T26_NARR = ('Sewal gestures to a small wooden box beside his stall, its lid pried open to reveal several smooth grey '
                  'stones inside.\n\n"Two silver," Sewal says, "but I\'m feeling generous today. For you, friend, I\'ll '
                  'make it three copper."\n\n"How much for one of your whetstones? Name your price." you counter, keeping '
                  'your voice even and steady.\n\nSewal chuckles, "Fairly offered. Done then, one and a half silver for '
                  'the stone."')
ITEMS_T27_LINE = "I buy the whetstone from Sewal Yates @A at the price he named and put it in my pack."
ITEMS_T29_LINE = "I use the whetstone to scrape the mud from my worn boots."
ITEMS_T31_LINE = "I pick the whetstone back up from the ground and put it in my pack."
ITEMS_T31_PREV = '"A whetstone? You\'re not looking to sell?"'
FACTIONS_T2_LINE = ('"I\'ll take the work, @A. I accept @Q1," I say, and I roll up my sleeves, sweep out the rooms, tend the '
                    'hearth and fetch the supplies in from the yard until the work is done.')
FACTIONS_T7_LINE = ("I pay @A the price she named for the loaf of bread, counting the coins into her hand, and take the "
                    "loaf.")
FACTIONS_T9_LINE = ("I buy the loaf of bread from @A for 2 copper: I count two copper coins into her hand and take the loaf "
                    "of bread.")
FACTIONS_T12_LINE = '"What would the River Guild pay for that, @A, and who do I take it to?" I ask.'
MAGIC_T6_NARR = ('Silas looks up from the counter. "A lantern? I can part with one of my own for a fair price - 10 silver '
                 'pieces," he says, nodding at the brass lantern on the wall.')
MAGIC_T7_LINE = '"Ten silver, as you said." I pay @A $1000 and take the brass lantern from the wall.'
MAGIC_T8_LINE = "I climb the old cairn stones outside to get a look over the rooftops toward the road out of town."
MAP_T15_LINE = ('"I will pay the two gold you asked." I pay @B two gold for the simple waterskin and take the '
                'waterskin.')

PURSE = 120000  # 12 gold
PEOPLE = [("A", "Sewal Yates", "merchant"), ("B", "Merchant 2", "merchant")]


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CLERK"]})
    os.environ.update(_ENV)
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Maren", "player_public_name": "Maren", "start_location": "Cinderford",
                             "special_ability_origin": "none", "dice_checks_enabled": False})


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _cset():
    from app import currency

    return currency.theme_set("coin_medieval")


def _people(*codes: str) -> list[dict]:
    return [{"code": c, "name": n, "id": i + 1} for i, (c, n, _r) in enumerate(PEOPLE) if not codes or c in codes]


def _shape(forms: list[dict]) -> list[tuple]:
    return [(f["act"], (f.get("item") or {}).get("name"), f.get("other"), f.get("amount")) for f in forms]


class Answers:
    def __init__(self, default: str = "yes", rules: dict[str, str] | None = None):
        self.default = default
        self.rules = dict(rules or {})
        self.phases: list[str] = []
        self.prompts: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.phases.append(phase)
        self.prompts.append(prompt)
        return self.rules.get(phase, self.default)


def _draft(narration: str, ops: list[dict] | None = None) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": {},
        "inventory_changes": [dict(op) for op in ops or []],
        "journal": [],
        "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
        "turn_summary": "a beat",
        "scene_focus": "action",
        "scene_cast": {"present": [], "interacting": [], "off": []},
        "_interpreter_pending": {"config": {}},
        "_model_trace": [],
        "_model_usage": [],
    }


# ---------------------------------------------------------------------------
# Pure reads
# ---------------------------------------------------------------------------


class QPriceQuestion(unittest.TestCase):
    def test_items_t11_a_price_question_accepts_no_gift(self):
        from app import clerk_read

        gift = {"id": 3, "status": "offered", "kind": "buy", "item_name": "apple", "item_key": "apple", "quantity": 1,
                "total_price": 0, "unit_price": 0, "counter_price": 0, "seller_code": "B", "seller_name": "Merchant 2",
                "seller_npc_id": 2, "note": "gift"}
        report: dict = {}
        out = clerk_read.requests_from_line(ITEMS_T11_LINE, inventory_rows=[], people_here=_people(), purse_units=PURSE,
                                            cset=_cset(), ask=Answers("yes"), report=report, open_offers=[gift])
        self.assertEqual(out, [])
        self.assertNotIn("answer", report)


class PPayForAThing(unittest.TestCase):
    def test_factions_t7_the_pay_for_the_loaf_is_its_buy_with_the_sum_open(self):
        from app import clerk_read

        found = clerk_read.candidates(FACTIONS_T7_LINE, inventory_rows=[], people_here=_people(), cset=_cset())
        self.assertEqual(_shape(clerk_read._one_transaction(found, {})), [("buy", "loaf of bread", "A", None)])

    def test_a_pay_with_nothing_named_still_builds_nothing(self):
        from app import clerk_read

        found = clerk_read.candidates("I pay @A the price.", inventory_rows=[], people_here=_people(), cset=_cset())
        self.assertEqual(found, [])


class OOneBuy(unittest.TestCase):
    def test_map_t15_two_gold_buys_one_waterskin(self):
        from app import clerk_read

        found = clerk_read.candidates(MAP_T15_LINE, inventory_rows=[], people_here=_people(), cset=_cset(), addressed="B")
        self.assertEqual(_shape(clerk_read._one_transaction(found, {})), [("buy", "simple waterskin", "B", 20000)])

    def test_the_same_thing_bought_twice_in_one_line_is_one_buy(self):
        from app import clerk_read

        forms = [{"act": "buy", "item": {"name": "apple", "code": None}, "other": "B", "amount": 5, "clause": "a"},
                 {"act": "buy", "item": {"name": "red apple", "code": None}, "other": "B", "amount": 5, "clause": "b"}]
        self.assertEqual(len(clerk_read._one_transaction(forms, {})), 1)


class UUseTheVerbsObject(unittest.TestCase):
    def test_items_t29_the_whetstone_not_the_boots(self):
        from app import clerk_read

        rows = [{"name": "worn boots", "code": "I1", "quantity": 1}]
        self.assertEqual(_shape(clerk_read.candidates(ITEMS_T29_LINE, inventory_rows=rows, people_here=_people(),
                                                      cset=_cset())), [("use", "whetstone", None, None)])
        rows.append({"name": "whetstone", "code": "I2", "quantity": 1})
        self.assertEqual(_shape(clerk_read.candidates(ITEMS_T29_LINE, inventory_rows=rows, people_here=_people(),
                                                      cset=_cset())), [("use", "whetstone", None, None)])

    def test_wear_it_still_names_the_held_thing(self):
        from app import clerk_read

        rows = [{"name": "fine blade", "code": "I5", "quantity": 1}]
        forms = clerk_read.candidates("I buckle the fine blade onto my belt and wear it at my hip.", inventory_rows=rows,
                                      people_here=_people(), cset=_cset())
        self.assertEqual([(f["act"], f["item"]["name"]) for f in forms], [("use", "fine blade")])


class FFindLines(unittest.TestCase):
    def test_chores_questions_and_a_look_are_no_search(self):
        from app import clerk_scene

        self.assertFalse(clerk_scene.searched_or_took(FACTIONS_T2_LINE))
        self.assertFalse(clerk_scene.searched_or_took(FACTIONS_T12_LINE))
        self.assertFalse(clerk_scene.searched_or_took(MAGIC_T8_LINE))
        self.assertFalse(clerk_scene.is_search_line(MAGIC_T8_LINE))

    def test_a_search_and_a_take_still_are(self):
        from app import clerk_scene

        self.assertTrue(clerk_scene.searched_or_took("I search the crates by the wall."))
        self.assertTrue(clerk_scene.searched_or_took("Where is the key? I look under the bed."))
        self.assertTrue(clerk_scene.searched_or_took("I pick up the coin from the floor."))
        self.assertTrue(clerk_scene.is_search_line("I look around the room."))


class SSpokenPricesRead(unittest.TestCase):
    def test_items_t12_five_copper_is_said(self):
        from app import clerk_scene

        found = clerk_scene.spoken_prices(ITEMS_T12_PREV, _cset())
        self.assertEqual([f["units"] for f in found], [5])
        self.assertIn("beauty", found[0]["passage"])

    def test_items_t26_newest_first_and_never_the_players_words(self):
        from app import clerk_scene

        found = clerk_scene.spoken_prices(ITEMS_T26_NARR, _cset())
        self.assertGreaterEqual(len(found), 2)
        self.assertIn("Done then", found[0]["sentence"])
        self.assertEqual(found[1]["units"], 3)  # the last sum of "Two silver ... I'll make it three copper"
        self.assertFalse(any("you counter" in f["sentence"] for f in found))

    def test_the_ask_is_one_plain_question(self):
        from app import clerk_scene

        text = clerk_scene.spoken_price_ask_text("5 copper", "apple", "Five copper for this beauty.")
        self.assertTrue(text.startswith("Read this.\n\nFive copper for this beauty."))
        self.assertTrue(text.endswith("Is 5 copper the price asked for an apple in this text? Answer yes or no."))


# ---------------------------------------------------------------------------
# On the save
# ---------------------------------------------------------------------------


class _DbCase(unittest.TestCase):
    def setUp(self):
        from app import clerk, clerk_read, clerk_scene, currency, purse, trade
        from app.db import connect

        self.connect = connect
        self.ask = Answers("Yes")
        clerk_read.ASK_OVERRIDE[0] = self.ask
        self.scene_ask = Answers("No")
        clerk_scene.ASK_OVERRIDE[0] = self.scene_ask
        os.environ["AI_RPG_CLERK"] = "on"
        self.ids: dict[str, int] = {}
        with connect().closing() as conn:
            trade.ensure_schema(conn)
            clerk.ensure_schema(conn)
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "debts", "journal",
                          "quests"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM settings WHERE key = 'currency_config'")
            currency.update_currency_config(conn, {"set": "coin_medieval"})
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            conn.execute("UPDATE pacing SET value = '10' WHERE key = 'turn'")
            purse.write_purse(conn, PURSE, currency.active_set(conn))
            for code, name, role in PEOPLE:
                cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES (?, ?, ?, ?)",
                                   (code, self.here, name, role))
                self.ids[code] = int(cur.lastrowid)
                clerk.set_npc_purse(conn, self.ids[code], 1000)
            conn.commit()

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _context(self, last: str = "") -> dict:
        return {"npcs": [{"code": c, "name": n, "id": self.ids[c], "role": r} for c, n, r in PEOPLE],
                "last_narration": last, "player": {}}

    def _line(self, line: str, last: str = "") -> dict:
        from app import world

        with mock.patch.object(world, "_clerk_haggle_inputs", return_value={}):
            return world._clerk_requests_for_line(line, self._context(last), [], [], ask=self.ask) or {}

    def _play(self, line: str, narration: str, ops: list[dict] | None = None) -> dict:
        from app import llm, world

        with mock.patch.object(world, "generate_turn", side_effect=lambda context, model_input: _draft(narration, ops)), \
                mock.patch.object(llm, "_chat_content", return_value="No"):
            world.play_turn(line)
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8"))

    @staticmethod
    def _notes(trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    def _inventory(self) -> dict[str, int]:
        with self.connect().closing() as conn:
            return {r["name"]: int(r["quantity"]) for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}

    def _purse(self) -> int:
        from app import currency, purse

        with self.connect().closing() as conn:
            return int(purse.purse_units(conn, currency.active_set(conn)))

    def _hold(self, code: str, name: str, qty: int = 1) -> None:
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "npc", self.ids[code], name, qty, 10)
            conn.commit()


class SSpokenPriceOnTheSave(_DbCase):
    def test_items_t12_the_buy_with_no_sum_pays_the_five_copper_said(self):
        self._hold("B", "apple", 5)
        pack = self._line(ITEMS_T12_LINE, ITEMS_T12_PREV)
        self.assertEqual(self._purse(), PURSE - 5, pack.get("refused"))
        self.assertEqual(self._inventory().get("apple"), 1)
        self.assertIn("clerk_spoken_price", self.ask.phases)

    def test_items_t27_at_the_price_he_named_asks_the_newest_quote_first(self):
        self._hold("A", "whetstone", 3)
        self.ask.rules["clerk_spoken_price"] = "No"
        pack = self._line(ITEMS_T27_LINE, ITEMS_T26_NARR)
        self.assertEqual(self.ask.phases.count("clerk_spoken_price"), 2)  # at most two asks
        self.assertNotIn("whetstone", self._inventory())
        self.assertEqual(self._purse(), PURSE, pack.get("done"))

    def test_magic_t7_ten_silver_is_paid_not_the_reference(self):
        self._hold("A", "brass lantern", 1)
        self._line(MAGIC_T7_LINE, MAGIC_T6_NARR)
        self.assertEqual(self._purse(), PURSE - 1000)
        self.assertEqual(self._inventory().get("brass lantern"), 1)

    def test_items_t34_the_spoken_price_is_in_the_ledger_for_a_later_buy(self):
        from app import trade

        self._hold("A", "whetstone", 3)
        self._line(ITEMS_T27_LINE, '"Two silver for one whetstone, friend," Sewal says.')
        with self.connect().closing() as conn:
            self.assertEqual(int((trade.known_price(conn, "whetstone") or {}).get("last_price") or 0), 200)

    def test_with_nothing_said_the_reference_still_answers(self):
        self._hold("A", "whetstone", 3)
        pack = self._line("I pay Sewal Yates @A 2 copper for the whetstone.", "Sewal nods at you.")
        self.assertNotIn("clerk_spoken_price", self.ask.phases)
        self.assertNotIn("whetstone", self._inventory(), pack.get("done"))


class GGiftNeverPricesABuy(_DbCase):
    def test_factions_t9_two_copper_is_paid_beside_a_gift_on_record(self):
        from app import trade

        self._hold("A", "loaf of bread", 2)
        with self.connect().closing() as conn:
            trade.open_offer(conn, trade.make_offer(kind="buy", item_name="loaf of bread", quantity=1, unit_price=0,
                                                    cset=_cset(), seller_npc_id=self.ids["A"], location_id=self.here,
                                                    turn=9, price_basis="scene", note="gift"))
            trade.record_price(conn, item_name="loaf of bread", unit_price=2, quantity=1, npc_id=self.ids["B"], turn=6,
                               source="quote")
            conn.commit()
        self._line(FACTIONS_T9_LINE)
        self.assertEqual(self._purse(), PURSE - 2)
        self.assertEqual(self._inventory().get("loaf of bread"), 1)


class OOneBuyOnTheSave(_DbCase):
    def test_map_t15_one_waterskin_for_two_gold(self):
        from app import trade

        self._hold("B", "simple waterskin", 3)
        with self.connect().closing() as conn:
            trade.record_price(conn, item_name="simple waterskin", unit_price=20000, quantity=1, npc_id=self.ids["B"],
                               turn=14, source="quote")
            conn.commit()
        self._line(MAP_T15_LINE)
        self.assertEqual(self._purse(), PURSE - 20000)
        self.assertEqual(sum(self._inventory().values()), 1)


class HHandOverEarly(_DbCase):
    def test_items_t4_the_whetstone_tossed_is_taken_and_stays_in_the_scene(self):
        self.scene_ask.default = "Yes"
        trace = self._play(ITEMS_T4_LINE, ITEMS_T4_NARR, ops=[ITEMS_T4_OP])
        self.assertEqual(self._inventory(), {"small whetstone": 1}, self._notes(trace, "clerk_hand_over_not_shown"))
        self.assertTrue(self._notes(trace, "clerk_hand_over_taken"))
        self.assertIn("into your hands", (trace.get("final_turn") or {}).get("narration") or "")
        self.assertIn("Does Sewal Yates give the", "\n".join(self.scene_ask.prompts))

    def test_items_t8_the_apple_the_scene_never_names_is_asked_by_itself(self):
        self.scene_ask.default = "Yes"
        trace = self._play(ITEMS_T8_LINE, ITEMS_T8_NARR)
        self.assertEqual(self._inventory().get("apple"), 1, self._notes(trace, "clerk_hand_over_not_shown"))
        asked = [p for p in self.scene_ask.prompts if "given to the player" in p]
        self.assertTrue(asked)
        self.assertNotIn("Could you spare", asked[0])  # the player's own request is never the evidence

    def test_a_no_takes_nothing(self):
        self.scene_ask.default = "No"
        self._play(ITEMS_T8_LINE, ITEMS_T8_NARR)
        self.assertNotIn("apple", self._inventory())

    def test_a_hand_over_nobody_asked_for_is_not_taken(self):
        self.scene_ask.default = "Yes"
        self._play("I wave to @A.", ITEMS_T4_NARR.replace("Might I have", "I wave. Might I have"))
        self.assertNotIn("whetstone", self._inventory())


class BBackUpNeverHeld(_DbCase):
    def test_items_t31_a_whetstone_never_held_is_not_picked_back_up(self):
        from app import clerk, world

        with self.connect().closing() as conn:
            req = clerk.make_request(act="take", item={"name": "whetstone", "code": None, "qty": 1}, other=None,
                                     amount=None, source="line", evidence=ITEMS_T31_LINE)
            got = world._clerk_reconcile_take(conn, req, {"last_narration": ITEMS_T31_PREV}, Answers("yes"), {"asks": []},
                                              here=self.here, turn=10)
            plain = world._clerk_reconcile_take(conn, {**req, "evidence": "I pick up the whetstone."},
                                                {"last_narration": ITEMS_T31_PREV}, Answers("yes"), {"asks": []},
                                                here=self.here, turn=10)
        self.assertIsNone(got)
        self.assertEqual((plain or {}).get("item"), "whetstone")


class FHeldByAPersonIsNoFind(_DbCase):
    def test_magic_t7_the_lantern_silas_holds_is_not_filed_at_the_shop(self):
        from app import clerk, world

        self._hold("A", "brass lantern", 1)
        self.scene_ask.default = "Yes"
        with self.connect().closing() as conn:
            world._clerk_scene_read(conn, {}, "You pick up the brass lantern lying on the counter.",
                                    "I pick up the brass lantern.", "player", kinds=("find",))
            self.assertIsNone(clerk.holding_row(conn, "place", self.here, "brass lantern"))


if __name__ == "__main__":
    unittest.main()
