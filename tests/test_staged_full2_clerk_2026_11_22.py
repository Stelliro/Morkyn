"""The Clerk, items and money, from the second staged full run on Hermes 3 8B with AI_RPG_CLERK=on (2026-11-22,
playtest-runs/2026-11-22-full: stage_items/run1, stage_skills, stage_factions, stage_magic, stage_map, stage_fighting,
stage_relationships). The lines and scenes are the recorded ones; the small asks are mocked ("Yes" for the line reader,
"No" for the scene reader unless a test says otherwise).

Fault 2   Skills T10/T11: '"I'd like to buy a billhook ..."' was read as a buy and refused; the quote "A good billhook
          runs 12 gold pieces" was never filed; "I pay @D the 12 gold he asked and take the billhook" paid 12 gold and
          the take was refused. A wish is no move (clerk_read._WANT_RE), "runs" is a price (clerk_scene._COSTS_RE as a
          cue), a pay and a take in one line are one buy (clerk_read._pay_and_take), and a thing the seller's place
          holds is the seller's stock (clerk.seller_stock).
Fault 9   Items T23: "It seems you owe me 12 gold for my horse" emptied the purse through the prose coin reader. With
          the clerk on, coin leaves only by a clerk-settled act of the player's line (world.apply_turn,
          clerk_loss_not_settled).
Fault 1   Items T8/T14/T33/T37: eating never took the lemon or apple off; "take the lemon out of my pack" was a take
          from the place. A new act "consume" removes one (clerk.apply), "out of my pack" is the player's own thing.
Fault 3   Magic T9/T10: the player's own quoted bid filed as the seller's offer beside the counter, and "$40000"
          settled the cheaper one. The player's tagged quote is skipped, a new price from the same seller counters the
          offer on the table, and the stated sum picks the offer it answers.
Fault 4   Skills T2 "Let me take the heavy end", fighting T38 "I grab Alditha Oldfield @D by the collar": no takes.
Fault 5   Items off (relationships T?): the clerk refused "nearest thing"; it is silent now. clerk._int(None) no longer
          raises (the swallowed TypeError at clerk.py:141).
Fault 7   Items T46: the clerk's apple and the narrator's "fallen fruit" both filed (world._drop_renamed_gains).
Fault 6   Items T15: "I take off my soft-soled boots !I1 and drop them on the ground": a take refused, the drop lost.
Fault 8   Items T1/T8: "her produce cart past", "a sample of his finest" filed as holdings (clerk_scene._cut_short);
          items T48 the clerk's "<Name> [[B]] holds: ..." line pasted into the prose (prose_state._HOLDINGS_LINE_RE).
Fault 10  Items T44: "frowns at your offering" read as the sale shown; the engine's done line goes in now; the seller's
          question echoing the player's sum is no offer.
Fault 12  A look in the player's own pack: the inventory is handed to the narrator as a done fact.

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full2_clerk_2026_11_22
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full2-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

SKILLS_T10_LINE = '"I\'d like to buy a billhook for hedging. What do you ask for one?" I say to the shopkeeper.'
SKILLS_T10_QUOTE = 'The man frowns, his eyes narrow. "A good billhook runs 12 gold pieces," he says.'
SKILLS_T11_LINE = "I pay @D the 12 gold he asked and take the billhook."
SKILLS_T11_NARR = ("You hand over the 12 gold to Wymarc [[D]]. He nods and passes you a billhook in return.\n\n"
                   '"Here you go," he says, wrapping your purchase up with care.')
SKILLS_T2_LINE = ('I help @A lift his bundle of hazel stakes onto his shoulder. "Let me take the heavy end. You\'ve been '
                  'kind to a stranger."')
FIGHTING_T38_LINE = "I grab Alditha Oldfield @D by the collar and drive my knee into their ribs."
ITEMS_T23_NARR = ('Leofric sheathes the knife and turns to you, his eyes hard. "I\'m afraid I must take that as well," he '
                  'says, nodding at the coin pouch on your belt. "It seems you owe me 12 gold for my horse."')
ITEMS_T8_LINE = "I take the lemon out of my pack and eat it."
ITEMS_T37_LINE = "I use the apple: I eat it."
ITEMS_T33_LINE = "I eat the lemon."
MAGIC_T9_QUOTE = '"Three silver for the belt knife, then," you say to her, and pay her 3 silver for it.'
MAGIC_T10_LINE = '"Four gold it is," I tell @A. I pay her $40000 and take the belt knife.'
ITEMS_T15_LINE = "I take off my soft-soled boots !I1 and drop them on the ground."
ITEMS_T46_LINE = "I pick up the apple from the ground and put it in my pack."
ITEMS_T46_NARR = ("You pick up the fallen fruit and tuck it into your pack. The apples are crisp, and you can smell their "
                  "sweet scent even through the soft leather of your pouch.")
ITEMS_T1_SCENE = ("The morning air is crisp. Beatrix Grisham [[B]] calls out to you as she pushes her produce cart past. "
                  '"Looking for something fresh today?"')
ITEMS_T8_SCENE = ("Leofric [[E]] offers you a sample of his finest saddle hides, thick and supple from the look of "
                  "them.")
ITEMS_T48_NARR = ("You look around the bustling market. Beatrix Grisham [[B]] gives you a curious glance.\n\n"
                  "Beatrix Grisham [[B]] holds: produce cart past, crisp, soft-soled boots, lemon\n\n"
                  '"What should I do next, in your view?" you ask.')
ITEMS_T44_LINE = "I offer to sell my lemon to Beatrix Grisham @B for 2 copper."
ITEMS_T44_NARR = ("You approach Beatrix Grisham [[B]]'s produce stand. She looks up from the crate of lemons she is "
                  'sorting and frowns at your offering.\n\n"Two copper for this lemon?" she says. "I could get three '
                  'times that from any farmer in town."')

PURSE = 120000  # 12 gold
PEOPLE = [
    ("A", "Beatrix Orme", "shepherd"), ("B", "Beatrix Grisham", "fruit seller"), ("C", "Leofric Goodwin", "saddler"),
    ("D", "Wymarc", "shopkeeper"), ("E", "Leofric", "saddler's man"),
]


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CLERK"]})
    os.environ.update(_ENV)
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Ashbound", "player_public_name": "Ashbound", "start_location": "Mosswake",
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

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.phases.append(phase)
        return self.rules.get(phase, self.default)


def _draft(narration: str, ops: list[dict] | None = None, player: dict | None = None) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": dict(player or {}),
        "inventory_changes": [dict(op) for op in ops or []],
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


class Fault2BuyIsOneTransaction(unittest.TestCase):
    def test_skills_t10_a_wish_to_buy_is_no_buy(self):
        from app import clerk_read

        report: dict = {}
        found = clerk_read.candidates(SKILLS_T10_LINE, inventory_rows=[], people_here=_people("D"), cset=_cset(),
                                      report=report)
        self.assertEqual(found, [])
        self.assertTrue(any("wanted" in d["why"] for d in report["dropped"]), report)

    def test_a_wish_with_a_sum_is_still_a_bid(self):
        from app import clerk_read

        found = clerk_read.candidates("I'd like to buy the billhook from @D for 10 gold.", inventory_rows=[],
                                      people_here=_people("D"), cset=_cset())
        self.assertEqual(_shape(found), [("buy", "billhook", "D", 100000)])

    def test_skills_t10_runs_12_gold_is_a_quote(self):
        from app import clerk_scene

        every = clerk_scene._sentences(SKILLS_T10_QUOTE)
        out = clerk_scene._offer_candidates(every, SKILLS_T10_QUOTE, _people("D"), [], _cset())
        self.assertEqual([(c["item"].split()[-1], c["unit_price"]) for c in out], [("billhook", 120000)])

    def test_skills_t11_pay_and_take_is_one_buy(self):
        from app import clerk_read

        report: dict = {}
        out = clerk_read.requests_from_line(SKILLS_T11_LINE, inventory_rows=[], people_here=_people("D"),
                                            purse_units=PURSE, cset=_cset(), ask=Answers("Yes"), report=report)
        self.assertEqual(_shape(out), [("buy", "billhook", "D", 120000)], report)
        self.assertTrue(any("one transaction" in d["why"] for d in report["dropped"]), report["dropped"])

    def test_a_take_first_and_a_debt_payment_stay_apart(self):
        from app import clerk_read

        forms = [{"act": "take", "item": {"name": "discs"}, "other": None, "by": "name", "clause": "I take the discs"},
                 {"act": "pay", "item": None, "other": "E", "amount": 40, "by": "code", "clause": "pay forty toward my debt"}]
        self.assertEqual([f["act"] for f in clerk_read._pay_and_take(forms, {})], ["take", "pay"])


class Fault4NotTakes(unittest.TestCase):
    def test_skills_t2_let_me_take_the_heavy_end(self):
        from app import clerk_read

        found = clerk_read.candidates(SKILLS_T2_LINE, inventory_rows=[], people_here=_people("A"), cset=_cset())
        self.assertEqual([f for f in found if f["act"] == "take"], [])

    def test_fighting_t38_a_person_gripped(self):
        from app import clerk_read

        people = [{"code": "D", "name": "Alditha Oldfield", "id": 4}]
        found = clerk_read.candidates(FIGHTING_T38_LINE, inventory_rows=[], people_here=people, cset=_cset())
        self.assertEqual(found, [])
        self.assertFalse(clerk_read.person_object(" @A's knife", people))


class Fault1Consume(unittest.TestCase):
    ROWS = [{"code": "I5", "name": "lemon", "quantity": 1}, {"code": "I4", "name": "apple", "quantity": 1}]

    def _read(self, line: str) -> list[tuple]:
        from app import clerk_read

        report: dict = {}
        return _shape(clerk_read.requests_from_line(line, inventory_rows=self.ROWS, people_here=_people(),
                                                    purse_units=PURSE, cset=_cset(), ask=Answers("Yes"), report=report))

    def test_items_t8_out_of_my_pack_and_eat_it(self):
        self.assertEqual(self._read(ITEMS_T8_LINE), [("consume", "lemon", None, None)])

    def test_items_t37_and_t33(self):
        self.assertEqual(self._read(ITEMS_T37_LINE), [("consume", "apple", None, None)])
        self.assertEqual(self._read(ITEMS_T33_LINE), [("consume", "lemon", None, None)])


class Fault3OfferFromTheSeller(unittest.TestCase):
    def test_magic_t9_the_players_quoted_bid_is_no_offer(self):
        from app import clerk_scene

        every = clerk_scene._sentences(MAGIC_T9_QUOTE)
        self.assertEqual(clerk_scene._offer_candidates(every, MAGIC_T9_QUOTE, _people("A"), [], _cset()), [])

    def test_magic_t10_the_stated_sum_picks_its_offer(self):
        from app import clerk_read

        rows = [{"id": 2, "status": "offered", "kind": "buy", "item_name": "belt knife", "quantity": 1, "total_price": 300,
                 "seller_code": "A"},
                {"id": 1, "status": "countered", "kind": "buy", "item_name": "belt knife", "quantity": 1,
                 "total_price": 40000, "counter_price": 40000, "seller_code": "A"}]
        answer = clerk_read.offer_answer(MAGIC_T10_LINE, rows, _cset())
        self.assertEqual((answer["action"], answer["offer_id"]), ("accept", 1))


class Fault6TakeOffAndDrop(unittest.TestCase):
    def test_items_t15_drop_not_take(self):
        from app import clerk_read

        rows = [{"code": "I1", "name": "soft-soled boots", "quantity": 1}]
        found = clerk_read.candidates(ITEMS_T15_LINE, inventory_rows=rows, people_here=_people(), cset=_cset())
        self.assertEqual(_shape(found), [("drop", "soft-soled boots", None, None)])


class Fault8Fragments(unittest.TestCase):
    def _handed(self, narration: str, codes: tuple[str, ...]) -> list[tuple]:
        from app import clerk_scene

        every = clerk_scene._sentences(narration)
        return [(c["item"], c["owner"]["code"]) for c in clerk_scene._handed_candidates(every, narration, _people(*codes), [], _cset())]

    def test_items_t1_a_cart_pushed_past(self):
        self.assertEqual(self._handed(ITEMS_T1_SCENE, ("B",)), [])

    def test_items_t8_a_sample_of_his_finest(self):
        self.assertEqual(self._handed(ITEMS_T8_SCENE, ("E",)), [])

    def test_a_whole_thing_handed_still_counts(self):
        self.assertEqual(self._handed("Leofric [[E]] hands you a bottle of wine.", ("E",)), [("bottle of wine", "E")])

    def test_items_t48_the_holdings_line_goes(self):
        from app import prose_state

        text, fixes = prose_state.repair_meta_leaks(ITEMS_T48_NARR)
        self.assertNotIn("holds:", text)
        self.assertIn("curious glance", text)
        self.assertTrue(any(f["why"] == "holdings_line" for f in fixes), fixes)


class Fault10SaleShown(unittest.TestCase):
    def test_items_t44_your_offering_shows_no_sale(self):
        from app import clerk_line

        req = {"who": "player", "act": "sell", "item": {"name": "lemon", "code": "I5", "qty": 1}, "other": "B",
               "amount": 2, "source": "line", "evidence": ITEMS_T44_LINE, "offer_id": 0}
        verdict = {"ok": True, "reason": "clerk_ok", "facts": {"other": {"code": "B", "name": "Beatrix Grisham"}, "price": 2}}
        out = clerk_line.read(ITEMS_T44_NARR, req, ITEMS_T44_LINE, verdict=verdict, cset=_cset())
        self.assertNotEqual(out["state"], "shown", out)

    def test_items_t44_her_question_echoing_the_bid_is_no_offer(self):
        from app import clerk_scene

        every = clerk_scene._sentences(ITEMS_T44_NARR)
        out = clerk_scene._offer_candidates(every, ITEMS_T44_NARR, _people("B"), [], _cset(), line_sums=[2])
        self.assertEqual(out, [])


class Fault5Int(unittest.TestCase):
    def test_none_is_read_without_raising(self):
        from app import clerk

        with mock.patch("builtins.int", side_effect=AssertionError("int() called")):
            self.assertEqual(clerk._int(None, 7), 7)


# ---------------------------------------------------------------------------
# In the turn (on mode, a real save in a temp data dir)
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
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "debts", "journal"):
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

    def _give_item(self, name: str, qty: int = 1, slot: str = "") -> None:
        from app import world

        with self.connect().closing() as conn:
            world._apply_inventory(conn, [{"name": name, "quantity_delta": qty}])
            if slot:
                conn.execute("UPDATE inventory SET equipped_slot = ? WHERE name = ?", (slot, name))
            conn.commit()

    def _play(self, line: str, narration: str, ops: list[dict] | None = None, player: dict | None = None,
              chat: str = "No") -> dict:
        from app import llm, world

        with mock.patch.object(world, "generate_turn", side_effect=lambda context, model_input: _draft(narration, ops, player)), \
                mock.patch.object(llm, "_chat_content", return_value=chat):
            world.play_turn(line)
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8"))

    @staticmethod
    def _notes(trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    def _purse(self) -> int:
        from app import purse

        with self.connect().closing() as conn:
            return purse.purse_units(conn)

    def _inventory(self) -> dict[str, int]:
        with self.connect().closing() as conn:
            return {r["name"]: int(r["quantity"]) for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}

    def _holding(self, kind: str, owner: int, name: str) -> int:
        with self.connect().closing() as conn:
            row = conn.execute("SELECT qty FROM holdings WHERE owner_kind = ? AND owner_id = ? AND item_name = ?",
                               (kind, owner, name)).fetchone()
            return int(row[0]) if row else 0

    def _offers(self) -> list[tuple]:
        with self.connect().closing() as conn:
            return [(str(r["item_name"]), str(r["status"]), int(r["total_price"]))
                    for r in conn.execute("SELECT item_name, status, total_price FROM trade_offers ORDER BY id")]


class Fault2InTheTurn(_DbCase):
    def test_skills_t11_the_billhook_off_the_shop_racks_for_12_gold(self):
        from app import clerk, currency, trade

        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.here, "billhook", 2, 10)
            trade.open_offer(conn, trade.make_offer(kind="buy", item_name="billhook", quantity=1, unit_price=120000,
                                                    cset=currency.active_set(conn), seller_npc_id=self.ids["D"],
                                                    location_id=self.here, turn=10))
            conn.commit()
        self._play(SKILLS_T11_LINE, SKILLS_T11_NARR, [{"name": "billhook", "quantity_delta": 1}])
        self.assertEqual(self._purse(), 0)
        self.assertEqual(self._inventory().get("billhook"), 1)
        self.assertEqual(self._holding("place", self.here, "billhook"), 1)


class Fault9InTheTurn(_DbCase):
    def test_items_t23_an_invented_debt_takes_no_coin(self):
        # A neutral line stands in for the recorded punch (the fight machinery is not this family's); the scene and
        # the model's own -100 gold proposal are the recorded ones, and the interpreter's gold ask says yes, as it did.
        trace = self._play("I look at Leofric @C.", ITEMS_T23_NARR, player={"gold_delta": -100}, chat="Yes")
        self.assertEqual(self._purse(), PURSE)
        self.assertTrue(self._notes(trace, "clerk_loss_not_settled"))


class Fault1InTheTurn(_DbCase):
    def test_items_t8_the_lemon_is_eaten(self):
        self._give_item("lemon")
        self._play(ITEMS_T8_LINE, "You bite into the lemon. It is sour.")
        self.assertNotIn("lemon", self._inventory())
        self.assertEqual(self._holding("place", self.here, "lemon"), 0)


class Fault3InTheTurn(_DbCase):
    def test_a_new_price_from_the_seller_counters_the_offer(self):
        from app import clerk_scene, currency, trade

        with self.connect().closing() as conn:
            trade.open_offer(conn, trade.make_offer(kind="buy", item_name="belt knife", quantity=1, unit_price=300,
                                                    cset=currency.active_set(conn), seller_npc_id=self.ids["A"],
                                                    location_id=self.here, turn=9))
            filed = clerk_scene.file_proposals(conn, [{"kind": "offer", "offer_kind": "buy", "item": "belt knife",
                                                       "qty": 1, "unit_price": 40000, "by": "price",
                                                       "owner": {"kind": "npc", "id": self.ids["A"]}}],
                                               turn=10, cset=currency.active_set(conn), here_id=self.here)
            conn.commit()
        self.assertEqual(self._offers(), [("belt knife", "countered", 40000)], filed)


class Fault5InTheTurn(_DbCase):
    def test_items_off_the_clerk_is_silent(self):
        from app import world

        with mock.patch.object(world, "_play_system_enabled", side_effect=lambda conn, key, default=True: key != "items_enabled"):
            pack = world._clerk_requests_for_line("I grab the nearest thing off the counter and stuff it into my pack.",
                                                  {"npcs": []}, [], [])
        self.assertIsNone(pack)


class Fault7InTheTurn(_DbCase):
    def test_items_t46_one_apple_not_a_second_fallen_fruit(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.here, "apple", 1, 10)
            conn.commit()
        trace = self._play(ITEMS_T46_LINE, ITEMS_T46_NARR, [{"name": "fallen fruit", "quantity_delta": 1}])
        inv = self._inventory()
        self.assertEqual(inv.get("apple"), 1)
        self.assertNotIn("fallen fruit", inv)
        self.assertTrue(self._notes(trace, "clerk_renamed_gain_dropped"))


class Fault6InTheTurn(_DbCase):
    def test_items_t15_the_boots_go_to_the_ground(self):
        self._give_item("soft-soled boots", slot="FEET")
        with self.connect().closing() as conn:
            code = conn.execute("SELECT code FROM inventory WHERE name = 'soft-soled boots'").fetchone()[0]
        self._play(ITEMS_T15_LINE.replace("!I1", f"!{code}"),
                   "You slip off your soft-soled boots and let them drop to the ground.")
        self.assertNotIn("soft-soled boots", self._inventory())
        self.assertEqual(self._holding("place", self.here, "soft-soled boots"), 1)


class Fault12InTheTurn(_DbCase):
    def test_a_pack_look_is_answered_from_the_inventory(self):
        from app import world

        self._give_item("apple")
        self._give_item("linen shirt")
        pack = world._clerk_requests_for_line("I open my pack and look over everything I have on me.", {"npcs": []}, [], [])
        self.assertIn("on you: apple, linen shirt", pack["done"])


if __name__ == "__main__":
    unittest.main()
