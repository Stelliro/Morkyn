"""Staged full run 10 (2026-11-23), family "Items and the Clerk": each test is built from the recorded line and reply.

1  factions T10: "I pay @A 2 silver for one pouch of salt and take the pouch of salt from him." The take named its
   owner, so it was kept beside the buy; the buy came back unanchored and the take moved the pouch free.
2  items T43: "I have an otter pelt to sell. What will you give me for it? Name your price." sold the pelt at the
   ledger's price. items T44: '"but 3 gold? I can't afford to pay that much."' was filed as a buy offer at 3 gold.
3  names: a quote's "fine set" (items T7) and "strong traveler such" (factions T7), a handed "pair" (items T20) filed as
   things; a gift at no price journalled "Bought pair x1 for no copper" (items T21).
4  factions T15: a hand-over read at the place the player had left; "drawstring bag filled" kept the participle.
   persist T5: "so @B can see my craft" counted as a making act and kept the draft's lantern.
5  persist T4: the player's own unanswered bid of $150 was "the offer on record" for a new $15000 payment.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full10-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

FACTIONS_T10_LINE = "I pay @A 2 silver for one pouch of salt and take the pouch of salt from him."
ITEMS_T43_LINE = 'I say to Merchant 1 @D, "I have an otter pelt to sell. What will you give me for it? Name your price."'
ITEMS_T44_SENT = '"This is a fine pelt," he admits, "but 3 gold? I can\'t afford to pay that much."'
ITEMS_T6_LINE = 'I say to Madoc Westcott @A, "How much for one pair of fur mittens? Name your price."'
ITEMS_T6_NARR = ('"Ah, I see you\'ve got an eye for quality," Madoc says, nodding at the pelt in your hand. "Those are prime '
                 'rabbit. If you\'re looking to keep the chill off, a pair of my mittens will serve well. Twenty silver for '
                 'a fine set."')
FACTIONS_T7_LINE = ('"Before I start, @A, I would buy a small pouch of salt for myself. How much do you ask for one pouch of '
                    'salt?" I say.')
FACTIONS_T7_NARR = ('Eadric grins and nods towards a burlap sack at his feet. "For a strong traveler such as yourself? A small '
                    'pouch of the best sea salt, just two silver pieces."')
ITEMS_T20_NARR = "Madoc extends an arm, offering you the pair."
FACTIONS_T15_LINE = "I walk to #L3 to start on the salt bags."
FACTIONS_T15_NARR = "Eadric Vane [[A]] hands you a drawstring bag filled with coarse white crystals."
PERSIST_T5_LINE = ('I cast Ember Spark to light the wick of the cold harbour lantern hanging on the landing post so @B can '
                   'see my craft. "Hedge magic, nothing more," I tell her.')
PERSIST_T3_LINE = "I pay @B $150 for a coil of mooring rope and take it."
PERSIST_T4_LINE = '"Your price then, Master Tully," I say. I pay @B $15000 for the coil of mooring rope and take it.'

PURSE = 120000
PEOPLE = [("A", "Eadric Vane", "salt carrier"), ("B", "Tully", "chandler"), ("D", "Merchant 1", "merchant")]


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


class Answers:
    def __init__(self, default: str = "yes"):
        self.default = default
        self.phases: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.phases.append(phase)
        return self.default


def _people(people=None) -> list[dict]:
    return [{"code": code, "name": name, "id": i + 1} for i, (code, name, _role) in enumerate(people or PEOPLE)]


def _scene(narr: str, line: str, people=None, rows=None, kinds=("offer", "handed")) -> list[dict]:
    from app import clerk_scene

    return clerk_scene.proposals_from_scene(
        narr, player_name="Maren", inventory_rows=rows or [], people_here=people or _people(),
        place={"id": 1, "code": "L1"}, cset=_cset(), ask=Answers("Yes"), report={}, player_line=line, kinds=kinds)


def _requests(line: str, rows=None, report=None) -> list[dict]:
    from app import clerk_read

    return clerk_read.requests_from_line(line, inventory_rows=rows or [], people_here=_people(), purse_units=PURSE,
                                         cset=_cset(), ask=Answers("yes"), report=report if report is not None else {})


# ---------------------------------------------------------------------------
# 1  A take from the one paid is the purchase's hand-over
# ---------------------------------------------------------------------------


class F1TakeFromTheSeller(unittest.TestCase):
    def test_factions_t10_the_take_from_him_is_the_buy(self):
        report: dict = {}
        out = _requests(FACTIONS_T10_LINE, report=report)
        acts = [r["act"] for r in out]
        self.assertNotIn("take", acts, (out, report))
        self.assertIn("buy", acts, (out, report))
        buy = next(r for r in out if r["act"] == "buy")
        self.assertEqual(int(buy.get("amount") or 0), 200)

    def test_a_take_from_someone_else_still_stands(self):
        out = _requests("I pay @A 2 silver for one pouch of salt and take the knife from @B.")
        self.assertIn("take", [r["act"] for r in out], out)


# ---------------------------------------------------------------------------
# 2  A price asked is no sale; a sum refused is no offer
# ---------------------------------------------------------------------------


class F2PriceQuestion(unittest.TestCase):
    ROWS = [{"code": "I3", "name": "otter pelt", "quantity": 1}]

    def test_items_t43_a_question_about_a_price_is_never_a_sale(self):
        from app import clerk_read

        self.assertTrue(clerk_read.asks_a_price(ITEMS_T43_LINE))
        report: dict = {}
        out = _requests(ITEMS_T43_LINE, rows=self.ROWS, report=report)
        self.assertFalse([r for r in out if r["act"] in ("sell", "buy")], (out, report))

    def test_a_price_word_in_a_statement_is_no_ask(self):
        from app import clerk_read

        self.assertFalse(clerk_read.asks_a_price("I sell the otter pelt to @D at that price."))
        self.assertFalse(clerk_read.asks_a_price("I hand over the coin at the price he named."))

    def test_a_stated_sale_still_sells(self):
        out = _requests("I sell my otter pelt to @D for 3 silver.", rows=self.ROWS)
        self.assertIn("sell", [r["act"] for r in out], out)

    def test_items_t44_a_sum_refused_is_no_offer(self):
        from app import clerk_scene

        self.assertEqual(clerk_scene._sum_not_offered(ITEMS_T44_SENT, 30000, _cset()), "refused in the same breath")
        people = [("D", "Merchant 1", "merchant")]
        out = [p for p in _scene(ITEMS_T44_SENT, "I hand the pelt to @D. \"3 gold, then.\"", people=_people(people))
               if p["kind"] == "offer"]
        self.assertFalse(out, out)

    def test_a_floor_is_still_a_price(self):
        from app import clerk_scene

        self.assertEqual(clerk_scene._sum_not_offered("\"I can't take less than 3 gold for it.\"", 30000, _cset()), "")
        self.assertEqual(clerk_scene._sum_not_offered("\"3 gold, and not a copper less.\"", 30000, _cset()), "")


# ---------------------------------------------------------------------------
# 3  A stand-in is never a thing's name
# ---------------------------------------------------------------------------


class F3StandIns(unittest.TestCase):
    def test_the_stand_in_shapes(self):
        from app import clerk

        for junk in ("fine set", "pair", "strong traveler such", "the one", "fine piece"):
            self.assertTrue(clerk.stand_in_name(junk), junk)
        for name in ("pair of fur mittens", "pouch of salt", "set of lockpicks", "otter pelt", "fine pelt"):
            self.assertFalse(clerk.stand_in_name(name), name)

    def test_items_t6_twenty_silver_for_a_fine_set_prices_the_mittens(self):
        people = [("A", "Madoc Westcott", "furrier")]
        out = [p for p in _scene(ITEMS_T6_NARR, ITEMS_T6_LINE, people=_people(people)) if p["kind"] == "offer"]
        self.assertTrue(out, out)
        self.assertEqual(out[0]["item"], "pair of fur mittens")
        self.assertEqual(int(out[0]["unit_price"]) * int(out[0].get("qty") or 1), 2000)

    def test_factions_t7_the_salt_is_priced_not_the_traveler(self):
        people = [("A", "Eadric Vane", "salt carrier")]
        out = [p for p in _scene(FACTIONS_T7_NARR, FACTIONS_T7_LINE, people=_people(people)) if p["kind"] == "offer"]
        self.assertTrue(out, out)
        self.assertNotIn("such", out[0]["item"])
        self.assertIn("salt", out[0]["item"])


# ---------------------------------------------------------------------------
# On the save
# ---------------------------------------------------------------------------


class _DbCase(unittest.TestCase):
    def setUp(self):
        from app import clerk, clerk_scene, currency, purse, trade
        from app.db import connect

        self.connect = connect
        clerk_scene.ASK_OVERRIDE[0] = Answers("Yes")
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
        from app import clerk_scene

        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)


class F3NamesOnTheSave(_DbCase):
    def test_items_t20_the_pair_handed_is_the_sellers_mittens(self):
        from app import clerk, clerk_scene

        with self.connect().closing() as conn:
            clerk.hold(conn, "npc", self.ids["A"], "pair of fur mittens", 2, 10)
            conn.commit()
            filed = clerk_scene.file_proposals(conn, [{"kind": "offer", "by": "handed", "offer_kind": "buy", "item": "pair",
                                                       "qty": 1, "unit_price": 0, "evidence": ITEMS_T20_NARR,
                                                       "owner": {"kind": "npc", "id": self.ids["A"], "code": "A"}}],
                                               turn=10, cset=_cset(), here_id=self.here)
            conn.commit()
            names = [h["item_name"] for h in clerk.holdings_of(conn, "npc", self.ids["A"])]
        self.assertNotIn("pair", names)
        self.assertTrue(all(f.get("item") != "pair" for f in filed), filed)

    def test_a_stand_in_with_nothing_to_name_files_nothing(self):
        from app import clerk, clerk_scene

        with self.connect().closing() as conn:
            filed = clerk_scene.file_proposals(conn, [{"kind": "holding", "item": "fine set", "qty": 1,
                                                       "owner": {"kind": "npc", "id": self.ids["A"], "code": "A"}}],
                                               turn=10, cset=_cset(), here_id=self.here)
            conn.commit()
            names = [h["item_name"] for h in clerk.holdings_of(conn, "npc", self.ids["A"])]
        self.assertEqual(names, [])
        self.assertEqual(filed, [])

    def test_items_t21_a_buy_stores_the_sellers_name_and_a_gift_is_journalled_as_given(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "npc", self.ids["A"], "pair of fur mittens", 1, 10)
            conn.commit()
            req = clerk.make_request(act="buy", item={"name": "pair of mittens", "code": None, "qty": 1}, other="A",
                                     amount=0, source="line", evidence="I take the mittens Madoc offers.")
            with unittest.mock.patch.object(clerk, "_price_on_record",
                                            return_value={"basis": "offer", "offer_id": 0, "offer": None, "price": 0}):
                out = clerk.apply(conn, req, turn=10)
            conn.commit()
            inv = [r[0] for r in conn.execute("SELECT name FROM inventory WHERE quantity > 0")]
            journal = " ".join(str(r[0]) for r in conn.execute("SELECT content FROM journal"))
        self.assertTrue(out.get("ok"), out)
        self.assertIn("pair of fur mittens", inv)
        self.assertNotIn("for no copper", journal)
        self.assertIn("Given pair of fur mittens", journal)


class F4PlaceAndMaking(_DbCase):
    def test_factions_t15_the_bag_keeps_its_name(self):
        out = [p for p in _scene(FACTIONS_T15_NARR, "I ask @A for the salt.", people=_people([PEOPLE[0]]), kinds=("handed",))]
        names = [p["item"] for p in out]
        self.assertTrue(names, out)
        self.assertNotIn("filled", " ".join(names))
        self.assertIn("drawstring bag", names[0])

    def test_factions_t15_a_trip_reads_the_scene_where_the_player_went(self):
        from app import world

        with self.connect().closing() as conn:
            other = conn.execute("SELECT id FROM locations WHERE id != ? ORDER BY id LIMIT 1", (self.here,)).fetchone()
            if other is None:
                cur = conn.execute("INSERT INTO locations (code, name, summary, visit_count, parent_id) VALUES "
                                   "('L3', 'Salt Sheds', 'Long sheds by the pans.', 1, ?)", (self.here,))
                other = (int(cur.lastrowid),)
            old_here = self.here
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (int(other[0]),))
            conn.commit()
            try:
                world._clerk_scene_read(conn, {"_clerk": {"mode": "on", "requests": []}}, FACTIONS_T15_NARR,
                                        FACTIONS_T15_LINE, "player", kinds=("offer", "handed"), place_id=old_here,
                                        people_after=1 << 40)
                conn.commit()
                offers = conn.execute("SELECT * FROM trade_offers").fetchall()
                held = conn.execute("SELECT * FROM holdings WHERE owner_kind = 'npc'").fetchall()
            finally:
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (old_here,))
                conn.commit()
        self.assertEqual(len(offers), 0, [dict(r) for r in offers])
        self.assertEqual(len(held), 0, [dict(r) for r in held])

    def test_persist_t5_my_craft_makes_nothing(self):
        from app import world

        self.assertFalse(world._line_makes(PERSIST_T5_LINE))
        self.assertTrue(world._line_makes("I craft a small lantern from the scrap tin."))
        kept = world._drop_item_moves_no_clerk_act([{"name": "lantern", "quantity_delta": 1}], {"applied": []},
                                                   PERSIST_T5_LINE)
        self.assertEqual(kept, [])


class F5OwnBidSuperseded(_DbCase):
    def test_persist_t4_a_new_sum_replaces_the_players_own_bid(self):
        from app import clerk, trade

        with self.connect().closing() as conn:
            trade.open_offer(conn, trade.make_offer(kind="buy", item_name="coil of mooring rope", quantity=1,
                             unit_price=150, cset=_cset(), seller_npc_id=self.ids["B"],
                             location_id=self.here, turn=9, note="player_offer"))
            conn.commit()
            record = clerk._price_on_record(conn, "buy", "coil of mooring rope", 1, self.ids["B"], stated=15000)
        self.assertTrue(record is None or record.get("basis") != "offer" or int(record.get("price") or 0) == 15000, record)

    def test_a_sellers_offer_still_caps_an_overbid(self):
        from app import clerk, trade

        with self.connect().closing() as conn:
            trade.open_offer(conn, trade.make_offer(kind="buy", item_name="coil of mooring rope", quantity=1,
                             unit_price=5000, cset=_cset(), seller_npc_id=self.ids["B"],
                             location_id=self.here, turn=9, note="price"))
            conn.commit()
            record = clerk._price_on_record(conn, "buy", "coil of mooring rope", 1, self.ids["B"], stated=15000)
        self.assertEqual((record or {}).get("basis"), "offer", record)
        self.assertEqual(int(record["price"]), 5000)


import unittest.mock  # noqa: E402  (used inside a test)

if __name__ == "__main__":
    unittest.main()
