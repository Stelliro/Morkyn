"""Items and the Clerk, from the seventh staged full run on Hermes 3 8B with AI_RPG_CLERK=on (2026-11-23,
playtest-runs/2026-11-23-full7: stage_items_w, stage_map_x, stage_factions_h, stage_magic_z, stage_persist_z7). The
lines and scenes are the recorded ones; the small asks are mocked.

T  A transfer the clerk settled this turn, told again in prose, is never also the other side's holding and a gift
   (map T6 "smaller skin", factions T7 "squat glass jar", items T39/T41, persist T4 "prized bundle"): by the clerk's
   record of the parties (world._clerk_scene_read), not the thing's name.
R  An offer the clerk answered before the draft is never re-priced by the scene (persist T4: the 1 gold 50 silver
   counter replaced by a "3 silver", so the player's $15000 settled at 300): clerk_scene.file_proposals.
E  A scene sum ten times a bid that already meets the engine's price is the bid misread, not a counter (magic T8:
   "$20000" answered "That'll be 20 gold pieces", countered at 200000): clerk_scene._scaled_echo.
F  Finds only when a search verb's own object is the place (factions T8 the jar just bought, map T9 the fields,
   magic T15 "hands open", items T50 "my pack"), and a coin find needs a word of money (factions T8 "amber gold").
A  Acts by grammar: "I drink the cup of water" is a consume with no ask (items T6); "put my boots back on my feet"
   is a wear (items T26); "use it up" is a consume (items T40).
L  The done line for a wear says worn, and a plural name takes "are" (items T31, skills T6).
Q  A question commits to nothing, and "give me" asks to be given (persist T5: "what does it pay?" bought the letters).

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full7_clerk_2026_11_23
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full7-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

MAP_T6_LINE = "I pay @F three gold for the small waterskin and take the waterskin."
MAP_T6_NARR = ('You enter Gage\'s Shop [[L3]], a dimly lit space filled with the smell of leather and dried herbs. The '
               'shopkeeper, an older human woman named Gage [[F]], greets you from behind her counter.\n\n"Greetings," she '
               'says, eyeing your worn boots.\n\nShe reaches under the counter and pulls out two options - a medium and a '
               'small waterskin. You hand her three gold pieces.\n\n"Three? I usually charge more," she says, taking the '
               'coins but giving you the smaller skin. "It\'s yours."\n\nYou take the waterskin from Gage [[F]], testing '
               'its weight and looking it over.')
ITEMS_T41_LINE = 'I give the coil of rope to Ralf Rooke @A and say, "A gift, Ralf, for your kindness this morning."'
ITEMS_T41_NARR = ('"A gift, Ralf, for your kindness this morning," you say. You hand Ralf Rooke [[A]] the coil of rope. Ralf '
                  'smiles warmly in return and takes the coil of sturdy hemp from you. "You have a good eye and a generous '
                  'heart," he says, handing the coil back to you.')
PERSIST_T3_LINE = ('"I accept the job, @A: I will carry the letters and supplies to your factor in Cloakmarsh for 2 silver," I '
                   'say. "Sell me a coil of rope as well." I pay him $300 for the coil of rope and take it.')
PERSIST_T3_QUOTE = ('"Here\'s half now - let me know when you arrive. And... do us a favor and pick up a coil of rope while '
                    'you\'re out. We can pay you another 3 silver for it."')
PERSIST_T5_LINE = ('"Before you go, @A: what is the job you need done for the River Guild, and what does it pay?" I ask. '
                   '"Give me the letters for your factor in Cloakmarsh and I will carry them."')
MAGIC_T8_LINE = "I buy a brass lantern from @A for $20000."
MAGIC_T8_NARR = ('You stroll up to Eldridge [[A]], who is wiping down saddles at Tully\'s Stables. He looks it over and nods. '
                 '"That\'ll be 20 gold pieces," he says. "It\'s a good solid weight of brass and not likely to catch fire in '
                 'the stable."')
FACTIONS_T8_LINE = "I open the jar of Stookworth honey and eat a spoonful of it."
FACTIONS_T8_SENT = "The squat glass jar of local amber gold catches your eye."
MAP_T9_LINE = "I stop at the side of the road, sit down on a milestone, and drink from my waterskin while I look over the fields."
MAGIC_T15_LINE = ('I step back from @E with my hands open. "Enough. I have no wish to fight further. Go your way." Then I sit '
                  'on a stone by the roadside and meditate for an hour to recover my mana.')
ITEMS_T50_LINE = "I sit on a bench at the edge of the market, check my pack one last time, and rest."
ITEMS_T6_LINE = "I drink the cup of water."
ITEMS_T26_LINE = "I put my leather boots !I1 back on my feet."
ITEMS_T40_LINE = "I press the compress of herbs against my sore ribs and use it up."

PURSE = 120000
PEOPLE = [("A", "Ralf Rooke", "merchant"), ("F", "Gage", "shopkeeper")]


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


def _requests(line: str, rows: list[dict], ask: Answers, people=None, open_offers=None) -> tuple[list[dict], dict]:
    from app import clerk_read

    report: dict = {}
    people = people or [{"code": "A", "name": "Wulfstan Trask", "id": 1}]
    out = clerk_read.requests_from_line(line, inventory_rows=rows, people_here=people, purse_units=PURSE, cset=_cset(),
                                        ask=ask, report=report, open_offers=open_offers)
    return out, report


# ---------------------------------------------------------------------------
# Pure reads
# ---------------------------------------------------------------------------


class AActsByGrammar(unittest.TestCase):
    def test_items_t6_i_drink_the_cup_of_water_is_a_consume_with_no_ask(self):
        ask = Answers("No")
        out, report = _requests(ITEMS_T6_LINE, [{"code": "I4", "name": "cup of water", "quantity": 1}], ask)
        self.assertEqual([(r["act"], r["item"]["name"]) for r in out], [("consume", "cup of water")])
        self.assertEqual(ask.phases, [])
        self.assertEqual(report["unasked"][0].get("by"), "grammar")

    def test_items_t26_put_the_boots_back_on_my_feet_is_a_wear(self):
        ask = Answers("No")
        out, _report = _requests(ITEMS_T26_LINE, [{"code": "I1", "name": "leather boots", "quantity": 1}], ask)
        self.assertEqual([(r["act"], r["item"]["name"]) for r in out], [("use", "leather boots")])

    def test_items_t40_use_it_up_is_a_consume(self):
        ask = Answers("No")
        out, _report = _requests(ITEMS_T40_LINE, [{"code": "I6", "name": "compress of herbs", "quantity": 1}], ask)
        self.assertEqual([(r["act"], r["item"]["name"]) for r in out], [("consume", "compress of herbs")])

    def test_a_wish_is_still_no_act(self):
        out, _report = _requests("I would like to drink the cup of water.", [{"code": "I4", "name": "cup of water", "quantity": 1}],
                                 Answers("No"))
        self.assertEqual(out, [])


class QQuestionsAndGiveMe(unittest.TestCase):
    def test_persist_t5_what_does_it_pay_and_give_me_buy_nothing(self):
        offers = [{"id": 2, "code": "T2", "kind": "buy", "status": "offered", "item_name": "letters tied", "quantity": 1,
                   "unit_price": 200, "total_price": 200, "asking_price": 200, "seller_npc_id": 1, "seller_code": "A",
                   "seller_name": "Wulfstan Trask"}]
        out, _report = _requests(PERSIST_T5_LINE, [], Answers("Yes"), open_offers=offers)
        self.assertFalse([r for r in out if r["act"] in ("buy", "pay")], out)

    def test_a_question_that_states_a_sum_is_a_bid_on_the_open_offer(self):
        offers = [{"id": 3, "code": "T3", "kind": "buy", "status": "offered", "item_name": "coil of rope", "quantity": 1,
                   "unit_price": 1000, "total_price": 1000, "asking_price": 1000, "seller_npc_id": 1, "seller_code": "A",
                   "seller_name": "Wulfstan Trask"}]
        for line, bid in (('"Will you take 5 silver for the coil of rope, @A?" I ask.', 500),
                          ('"Would 2 copper do for the coil of rope, @A?"', 2)):
            _out, report = _requests(line, [], Answers("Yes"), open_offers=offers)
            self.assertEqual((report.get("answer") or {}).get("action"), "haggle", line)
            self.assertEqual((report.get("answer") or {}).get("bid"), bid, line)

    def test_a_question_with_a_sum_still_reads_the_pay_in_it(self):
        out, _report = _requests('"I pay @A $300 for the coil of rope, is that fair?"', [], Answers("Yes"))
        self.assertEqual([(r["act"], r["amount"]) for r in out], [("buy", 300)])

    def test_a_plain_pay_still_is(self):
        out, _report = _requests("I pay @A $300 for the coil of rope.", [], Answers("Yes"))
        self.assertEqual([(r["act"], r["amount"]) for r in out], [("buy", 300)])


class FFindLines(unittest.TestCase):
    def test_the_four_lines_search_nothing_here(self):
        from app import clerk_scene

        rows = [{"code": "I3", "name": "jar of stookworth honey", "quantity": 1},
                {"code": "I2", "name": "small waterskin", "quantity": 1}]
        for line in (FACTIONS_T8_LINE, MAP_T9_LINE, MAGIC_T15_LINE, ITEMS_T50_LINE):
            self.assertFalse(clerk_scene.searched_or_took(line, rows) and clerk_scene.is_search_line(line, rows), line)
            self.assertFalse(clerk_scene.is_search_line(line, rows), line)
        self.assertFalse(clerk_scene.searched_or_took(MAGIC_T15_LINE, rows))
        self.assertFalse(clerk_scene.searched_or_took(FACTIONS_T8_LINE, rows))

    def test_searches_still_are(self):
        from app import clerk_scene

        self.assertTrue(clerk_scene.is_search_line("I open the crate by the door."))
        self.assertTrue(clerk_scene.is_search_line("I look around."))
        self.assertTrue(clerk_scene.searched_or_took("I look under the bed."))
        self.assertTrue(clerk_scene.searched_or_took("I search."))

    def test_factions_t8_amber_gold_is_no_coin(self):
        from app import clerk_scene

        self.assertIsNone(clerk_scene.coin_find("amber gold", FACTIONS_T8_SENT, _cset(), seed=1, turn=8))
        self.assertIsNotNone(clerk_scene.coin_find("gold coins", "A few gold coins lie in the dust.", _cset(), seed=1, turn=8))
        self.assertIsNotNone(clerk_scene.coin_find("gold", "Three gold lie in the dust.", _cset(), seed=1, turn=8))
        self.assertTrue(clerk_scene.money_noun("coppers", _cset()))


class EScaledEcho(unittest.TestCase):
    def _read(self, asking: int):
        from app import clerk_scene

        report: dict = {}
        people = [{"code": "A", "name": "Eldridge", "id": 1}]
        offers = [{"act": "buy", "item": {"name": "brass lantern"}, "other": "A", "amount": 20000, "asking": asking}]
        return clerk_scene.proposals_from_scene(
            MAGIC_T8_NARR, player_name="Maren", inventory_rows=[], people_here=people, place={"id": 1, "code": "L1"},
            cset=_cset(), ask=Answers("Yes"), report=report, player_line=MAGIC_T8_LINE, player_offers=offers,
            kinds=("offer",))

    def test_magic_t8_twenty_gold_for_a_bid_of_two_that_meets_the_price_is_no_counter(self):
        out = self._read(20000)
        offers = [p for p in out if p["kind"] == "offer"]
        self.assertEqual([(p["unit_price"], p.get("counter")) for p in offers], [(20000, None)])

    def test_with_no_price_known_ten_times_may_be_a_real_counter(self):
        out = self._read(0)
        offers = [p for p in out if p["kind"] == "offer" and p.get("by") == "player_offer"]
        self.assertEqual(offers[0].get("counter"), 200000)


class LWearLine(unittest.TestCase):
    def test_items_t31_a_wear_says_worn_and_boots_are(self):
        from app import clerk_line

        request = {"who": "player", "act": "use", "item": {"name": "leather boots", "code": "I1", "qty": 1}}
        for seed_name in ("leather boots", "soft-soled boots"):
            request["item"]["name"] = seed_name
            beat = clerk_line.line_for(request, {"ok": True, "reason": "clerk_ok", "facts": {},
                                                 "equipped": {"name": seed_name, "slot": "FEET"}}, cset=_cset())
            self.assertNotIn("in your hand", beat)
            self.assertNotRegex(beat, r"boots is\b")

    def test_number_agreement(self):
        from app import clerk_line

        self.assertTrue(clerk_line.plural_name("leather boots"))
        self.assertFalse(clerk_line.plural_name("compress of herbs"))
        self.assertFalse(clerk_line.plural_name("coil of rope"))
        self.assertTrue(clerk_line.plural_name("bags of flour"))
        self.assertEqual(clerk_line._fill("The {I} is in your hand.", I="leather boots"), "The leather boots are in your hand.")


# ---------------------------------------------------------------------------
# On the save
# ---------------------------------------------------------------------------


class _DbCase(unittest.TestCase):
    def setUp(self):
        from app import clerk, clerk_scene, currency, purse, trade
        from app.db import connect

        self.connect = connect
        self.scene_ask = Answers("Yes")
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
            conn.commit()

    def tearDown(self):
        from app import clerk_scene

        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _holdings(self, code: str) -> list[str]:
        with self.connect().closing() as conn:
            return [r["item_name"] for r in conn.execute(
                "SELECT item_name FROM holdings WHERE owner_kind = 'npc' AND owner_id = ? AND qty > 0", (self.ids[code],))]

    def _gift_offers(self) -> list[str]:
        with self.connect().closing() as conn:
            return [r["item_name"] for r in conn.execute("SELECT item_name FROM trade_offers WHERE note = 'gift'")]


class TSettledTransferToldAgain(_DbCase):
    def _read(self, narration: str, line: str, applied: list[dict]):
        from app import world

        pack = {"mode": "on", "requests": [], "verdicts": [], "applied": applied}
        with self.connect().closing() as conn:
            world._clerk_scene_read(conn, {"_clerk": pack}, narration, line, "player", kinds=("offer", "handed"))
            conn.commit()

    def test_map_t6_the_smaller_skin_after_the_buy_is_filed_nowhere(self):
        self._read(MAP_T6_NARR, MAP_T6_LINE, [{"act": "buy", "_who": "player", "_other": "F", "offer": 0}])
        self.assertNotIn("smaller skin", self._holdings("F"))
        self.assertEqual(self._gift_offers(), [])

    def test_items_t41_the_coil_handed_back_after_the_give_is_filed_nowhere(self):
        self._read(ITEMS_T41_NARR, ITEMS_T41_LINE, [{"act": "give", "_who": "player", "_other": "A", "offer": 0}])
        self.assertNotIn("coil", self._holdings("A"))
        self.assertEqual(self._gift_offers(), [])

    def test_a_hand_over_with_nothing_settled_is_still_filed(self):
        self._read(MAP_T6_NARR, "I look at the waterskins.", [])
        self.assertIn("smaller skin", self._holdings("F"))


class RDecidedOfferNotRepriced(_DbCase):
    def _offer(self) -> int:
        from app import trade

        with self.connect().closing() as conn:
            offer = trade.open_offer(conn, trade.make_offer(kind="buy", item_name="coil of rope", quantity=1, unit_price=300,
                                                            cset=_cset(), seller_npc_id=self.ids["A"], location_id=self.here,
                                                            turn=3))
            trade.counter_offer(conn, int(offer["id"]), price=15000, turn=3, bid=300)
            conn.commit()
            return int(offer["id"])

    def _file(self, decided_this_turn: bool) -> int:
        from app import clerk, clerk_scene, trade

        oid = self._offer()
        decided = {oid} if decided_this_turn else set()
        proposal = {"kind": "offer", "by": "price", "offer_kind": "buy", "item": "coil of rope", "qty": 1, "unit_price": 300,
                    "owner": {"kind": "npc", "code": "A", "name": "Ralf Rooke", "id": self.ids["A"]},
                    "evidence": PERSIST_T3_QUOTE}
        with self.connect().closing() as conn:
            clerk_scene.file_proposals(conn, [proposal], turn=3, cset=_cset(), here_id=self.here, decided_offers=decided)
            conn.commit()
            return int(clerk._offer_price(trade.get_offer(conn, oid)))

    def test_persist_t3_the_engines_counter_stands_against_the_scenes_three_silver(self):
        self.assertEqual(self._file(True), 15000)

    def test_an_offer_not_answered_this_turn_is_still_repriced_by_the_seller(self):
        self.assertEqual(self._file(False), 300)


if __name__ == "__main__":
    unittest.main()
