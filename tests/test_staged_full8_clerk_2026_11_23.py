"""Items and the Clerk, from the eighth staged full run on Hermes 3 8B with AI_RPG_CLERK=on (2026-11-23,
playtest-runs/2026-11-23-full8: stage_items_x9, stage_map_y9, stage_factions, stage_magic_k10, stage_skills_z10,
stage_persist). The lines and scenes are the recorded ones; the small asks are mocked.

1  Offers only from a priced thing spoken by its seller, never the trade just settled told again (items T9 "Six
   silver for this fine piece?", T34 the pegs just bought, T42 the blanket just sold), never a half-read phrase as the
   thing (factions T20 "river guild pay a"), one quote one ledger row (factions T8), no gift from a person the line
   asks a price of (magic T6), the speaker by a whole name over one word of another's (items T44 "Tilda, the wine
   merchant"), a participle is no part of the name (items T16 "small ceramic cup filled"), a sum on record for
   another thing is not this thing's spoken price (map T5).
2  A list reply that is a sentence about the text names nothing (magic T4 "based").
3  A buy-back is capped at what the player paid that seller (items T41-T42).
4  A bid far under a category guess is no cause for a counter at the guess (magic T7: 600000 for a fox charm).
5  A thing the player gave this turn is not handed straight back by the scene (persist T10, the tin lantern).
6  One and many are one name everywhere the clerk matches ("wooden peg" / "wooden pegs", items T43).
7  "put my leather boots !I1 back on my feet" is worn: the code no longer breaks the put ... on span (items T14).
8  A drink *from* a thing leaves the thing held (map T9, the waterskin).
9  A take refused for want of the thing, then the find read filing it here the same turn, is settled then
   (skills T15, magic T10).

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full8_clerk_2026_11_23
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full8-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

ITEMS_T9_LINE = 'I say to Roger Bellamy @A, "Agreed. I will buy one woven blanket at that price." I pay him and take the blanket.'
ITEMS_T9_NARR = ('“Agreed. I will buy one woven blanket at that price,” you say. Roger Bellamy [[A]], the weaver in his market '
                 'stall, nods at your agreement. He hands you a sturdy woven blanket, finely dyed dark blue and black, with '
                 'hints of red. The blanket is warm to the touch; it will keep out the chill of an iron age night. You hand '
                 'him six silver coins, which he pockets with a satisfied grin. "Six silver for this fine piece? A bargain for '
                 'you today then," he says. "I hope you find your travels warmer than I do my loom." You step away from his '
                 'stall with the blanket draped over your arm, ready to continue exploring Cinderford Market [[L1]] as '
                 'morning turns to afternoon.')
ITEMS_T34_LINE = 'I say to Maud Hooper @F, "Agreed. I will buy three wooden pegs at that price." I pay her and take the pegs.'
ITEMS_T34_NARR = ('“Agreed. I will buy three wooden pegs at that price,” you say. You count out 3 copper; Maud Hooper [[F]] '
                  'hands over the wooden pegs. Inside, the air smells of wood and sawdust. Maud Hooper [[F]] looks up from a '
                  'half-finished chair. "Well then," she says with a smile. "What can I do for you this fine morning?" "I\'m '
                  'looking for some wooden pegs," you say. "Ah yes, we\'ve got just what you need," Maud replies. "A set of '
                  'good sturdy oak pegs costs me five copper coins."')
FACTIONS_T20_LINE = ('"Then tell me, @F, what toll do the Toll Wardens charge on this road, and what does the River Guild pay a '
                     'courier?" I ask.')
FACTIONS_T20_NARR = ('You question her about their practices. Alditha [[G]] frowns at your questions but answers civilly '
                     'enough. "The Toll Wardens collect \'tolls\' from anyone traveling these roads," she explains. "For '
                     'individuals like myself or merchants with small caravans, it\'s a flat fee of 2 silver pieces per '
                     'crossing. Larger caravans pay 5 for each crossing."')
MAGIC_T6_LINE = '"I would like one of your charms for the road, @A. What would you sell me one for?" I ask, reaching for my purse.'
MAGIC_T6_NARR = ('“I would like one of your charms for the road, Clemence Lacey. What would you sell me one for?” you ask. You '
                 'reach into your purse, ready to pay for one of Clemence\'s charms. She smiles at you, pleased that you\'re '
                 'interested in her wares. "I have just the charm for you. It\'ll bring you good fortune on the road." '
                 'Clemence pulls out a small silver pendant hanging from a leather cord. The charm depicts a running fox, its '
                 'bushy tail held high as it races through the night. "For a small fee, I can secure this fine talisman to '
                 'your pack," she says. "The fox brings speed and cunning, qualities every traveler should possess." She holds '
                 'out the charm, waiting for you to make up your mind. The price is right, but do you trust in her luck?')
ITEMS_T44_NARR = ('The morning bustle continues as vendors and shoppers go about their business. Roger Bellamy [[A]], a weaver, '
                  'holds up a piece of finely-woven cloth for you to admire. "This is a rare find," he says proudly, gesturing '
                  'to his wares. Tilda [[C]], the wine merchant, catches your eye as she pours a small cup filled with her '
                  'finest vintage. She smiles warmly and offers you a taste.')
ITEMS_T16_NARR = ('Tilda [[C]] chuckles softly. "Many do. Feel free to browse, Maren. I\'m happy to answer any questions you '
                  'might have." She offers you a small ceramic cup filled with a clear liquid. "Try some of my special ginger '
                  'ale - it\'s a favorite among travelers."')
MAGIC_T4_REPLY = ("Based on the given text, there are no explicit items mentioned that the player could pick up. The scene is "
                  "focused on the interaction between the player character and Clemence Lacey, a charm seller, who mentions "
                  "having a task that might interest the player.")
ITEMS_T41_SENT = ('"I\'m flattered that you remember the blanket I sold you last month, but this is not my finest weaving. A '
                  'fair price would be twenty silver coins."')
MAGIC_T7_LINE = "I buy the fox charm from @A for $500 and count the coins into her hand."
PERSIST_T10_LINE = ('I step back with my hands open and lowered. "Forgive me, @F, that was a fool\'s temper. Take this back as '
                    'amends," I say, and I give him my tin lantern !I4. Then I try to persuade him to tell me where the toll '
                    'gate stands.')
PERSIST_T10_NARR = ('You step away from Madoc [[F]], hands open and palms facing him. "Forgive me, Madoc, that was a fool\'s '
                    'temper. Take this back as amends," You pull the lantern!a worn item from your belt pouch and offer it to '
                    'him. Madoc [[F]] takes the lantern and frowns at its dented side. "You\'ve got a lot of nerve, thief," he '
                    'says, but there is less heat in his words now than before. "I suppose I should thank you for returning my '
                    'wares. But this isn\'t over."')
ITEMS_T43_LINE = "I pick the wooden peg back up from the ground and put it in my pack."
ITEMS_T14_LINE = "I put my leather boots !I1 back on my feet."
MAP_T9_LINE = "I stop at the side of the road, sit down on a milestone, and drink from my waterskin while I look over the fields."
SKILLS_T15_LINE = "I pick up a stout fallen branch from the ground to use as a walking staff."
MAGIC_T10_LINE = ("I search the roadside ditch for a stout fallen branch I can use as a walking staff, and take it if I find "
                  "one.")

PURSE = 120000
PEOPLE = [("A", "Roger Bellamy", "weaver"), ("C", "Tilda", "wine merchant"), ("D", "Merchant 1", "merchant"),
          ("F", "Maud Hooper", "carpenter"), ("G", "Alditha", "rider")]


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


def _people() -> list[dict]:
    return [{"code": code, "name": name, "id": i + 1} for i, (code, name, _role) in enumerate(PEOPLE)]


def _scene(narr: str, line: str, people=None, rows=None, kinds=("offer", "handed")) -> list[dict]:
    from app import clerk_scene

    return clerk_scene.proposals_from_scene(
        narr, player_name="Maren", inventory_rows=rows or [], people_here=people or _people(),
        place={"id": 1, "code": "L1"}, cset=_cset(), ask=Answers("Yes"), report={}, player_line=line, kinds=kinds)


# ---------------------------------------------------------------------------
# Pure reads
# ---------------------------------------------------------------------------


class F1PureReads(unittest.TestCase):
    def test_factions_t20_a_half_read_question_is_no_thing_on_offer(self):
        out = _scene(FACTIONS_T20_NARR, FACTIONS_T20_LINE,
                     people=[{"code": "G", "name": "Alditha", "id": 7}, {"code": "F", "name": "Rider 2", "id": 6}])
        self.assertFalse([p for p in out if p["kind"] == "offer" and "guild" in p["item"]], out)

    def test_items_t44_a_taste_is_no_thing_and_tilda_is_the_one_who_offers(self):
        from app import clerk_read

        out = _scene(ITEMS_T44_NARR, "I take off my patched tunic !I2 and put it in my pack.")
        self.assertFalse([p for p in out if p["item"] == "taste"], out)
        who = clerk_read._named_person("tilda [[c]], the wine merchant, catches your eye.", _people())
        self.assertEqual(who["code"], "C")

    def test_items_t16_the_cup_is_named_without_its_participle(self):
        out = _scene(ITEMS_T16_NARR, 'I walk over to Tilda @C and say, "Good day. I am Maren. What do you trade in?"')
        self.assertEqual([p["item"] for p in out if p["kind"] == "holding"], ["small ceramic cup"])


class F2StrictList(unittest.TestCase):
    def test_magic_t4_a_sentence_about_the_text_names_nothing(self):
        from app import clerk_scene

        self.assertEqual(clerk_scene._list_answers(MAGIC_T4_REPLY), [])

    def test_a_list_still_is(self):
        from app import clerk_scene

        self.assertEqual(clerk_scene._list_answers("walking staff\nnone"), ["walking staff"])
        self.assertEqual(clerk_scene._list_answers("rope, a small knife and two apples"), ["rope", "a small knife", "two apples"])


class F6OneAndMany(unittest.TestCase):
    def test_items_t43_peg_and_pegs_are_one_name(self):
        from app import clerk, clerk_scene

        self.assertTrue(clerk._name_matches("wooden peg", "wooden pegs"))
        self.assertTrue(clerk._name_matches("wooden pegs", "wooden peg"))
        self.assertEqual(clerk_scene._fold("pegs"), "peg")
        self.assertFalse(clerk._name_matches("small leather pouch", "leather boots"))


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

    def _carry(self, code: str, name: str, qty: int = 1, item_type: str = "misc"):
        with self.connect().closing() as conn:
            conn.execute("INSERT INTO inventory (code, name, quantity, item_type) VALUES (?, ?, ?, ?)", (code, name, qty, item_type))
            conn.commit()

    def _offers(self) -> list[tuple[str, str, int, str]]:
        with self.connect().closing() as conn:
            return [(r["kind"], r["item_name"], int(r["unit_price"]) * max(1, int(r["quantity"])), str(r["note"] or ""))
                    for r in conn.execute("SELECT * FROM trade_offers ORDER BY id")]

    def _qty(self, name: str) -> int:
        with self.connect().closing() as conn:
            row = conn.execute("SELECT quantity FROM inventory WHERE name = ?", (name,)).fetchone()
            return int(row[0]) if row else 0

    def _read(self, narration: str, line: str, applied: list[dict], kinds=("offer", "handed")):
        from app import world

        pack = {"mode": "on", "requests": [], "verdicts": [], "applied": applied}
        with self.connect().closing() as conn:
            out = world._clerk_scene_read(conn, {"_clerk": pack}, narration, line, "player", kinds=kinds)
            conn.commit()
        return out


class F1SettledTradeToldAgain(_DbCase):
    def test_items_t9_six_silver_for_this_fine_piece_after_the_buy_is_no_offer(self):
        self._carry("I5", "woven blanket")
        self._read(ITEMS_T9_NARR, ITEMS_T9_LINE, [{"act": "buy", "_who": "player", "_other": "A", "offer": 0,
                                                   "inventory": [{"name": "woven blanket", "quantity_delta": 1}],
                                                   "purse_delta": -600}])
        self.assertEqual(self._offers(), [])

    def test_items_t34_the_pegs_just_bought_are_no_sell_offer(self):
        self._carry("I7", "wooden pegs", 3)
        self._read(ITEMS_T34_NARR, ITEMS_T34_LINE, [{"act": "buy", "_who": "player", "_other": "F", "offer": 0,
                                                     "inventory": [{"name": "wooden pegs", "quantity_delta": 3}],
                                                     "purse_delta": -3}])
        self.assertEqual(self._offers(), [])

    def test_with_nothing_settled_a_quote_is_still_an_offer(self):
        self._read(ITEMS_T9_NARR, "I look at the blankets.", [])
        self.assertTrue([o for o in self._offers() if o[2] == 600], self._offers())


class F1GiftAfterPriceAsk(_DbCase):
    def test_magic_t6_the_charm_held_out_after_a_price_ask_is_no_gift(self):
        with self.connect().closing() as conn:
            conn.execute("UPDATE npcs SET name = 'Clemence Lacey' WHERE code = 'A'")
            conn.commit()
        self._read(MAGIC_T6_NARR, MAGIC_T6_LINE, [])
        self.assertFalse([o for o in self._offers() if o[3] == "gift"], self._offers())

    def test_a_hand_over_with_no_trade_talk_is_still_a_gift(self):
        with self.connect().closing() as conn:
            conn.execute("UPDATE npcs SET name = 'Clemence Lacey' WHERE code = 'A'")
            conn.commit()
        self._read(MAGIC_T6_NARR, '"Good morning, @A," I say.', [])
        self.assertTrue([o for o in self._offers() if o[3] == "gift"], self._offers())


class F1Ledger(_DbCase):
    def test_factions_t8_one_quote_said_twice_is_one_ledger_row(self):
        from app import clerk_scene

        owner = {"kind": "npc", "code": "A", "name": "Roger Bellamy", "id": self.ids["A"]}
        props = [{"kind": "offer", "by": "price", "offer_kind": "buy", "item": "eel", "qty": 1, "unit_price": 3, "owner": owner,
                  "evidence": '"For you I\'ll part with it for three coppers."'},
                 {"kind": "offer", "by": "price", "offer_kind": "buy", "item": "eel", "qty": 1, "unit_price": 3, "owner": owner,
                  "evidence": '"Three coppers," she confirms as you take the fish.'}]
        with self.connect().closing() as conn:
            clerk_scene.file_proposals(conn, props, turn=8, cset=_cset(), here_id=self.here)
            conn.commit()
            rows = conn.execute("SELECT COUNT(*) FROM price_ledger WHERE item_name = 'eel'").fetchone()[0]
        self.assertEqual(rows, 1)

    def test_map_t5_a_sum_on_record_for_another_thing_is_not_this_things_price(self):
        from app import trade, world

        with self.connect().closing() as conn:
            trade.record_price(conn, item_name="waterskin", unit_price=200, npc_id=self.ids["D"], location_id=self.here,
                               turn=1, source="quote")
            conn.commit()
            self.assertEqual(world._clerk_sum_quoted_for_other(conn, self.ids["D"], 200, "leather pack"), "waterskin")
            self.assertEqual(world._clerk_sum_quoted_for_other(conn, self.ids["D"], 200, "waterskin"), "")
            self.assertEqual(world._clerk_sum_quoted_for_other(conn, self.ids["D"], 500, "leather pack"), "")


class F3BuyBack(_DbCase):
    def test_items_t41_the_buy_back_is_capped_at_the_price_paid(self):
        from app import clerk_scene, trade

        self._carry("I5", "woven blanket")
        owner = {"kind": "npc", "code": "A", "name": "Roger Bellamy", "id": self.ids["A"]}
        with self.connect().closing() as conn:
            trade.record_price(conn, item_name="woven blanket", unit_price=600, npc_id=self.ids["A"], location_id=self.here,
                               turn=9, source="clerk_buy")
            clerk_scene.file_proposals(conn, [{"kind": "offer", "by": "price", "offer_kind": "sell", "item": "woven blanket",
                                               "qty": 1, "unit_price": 2000, "owner": owner, "evidence": ITEMS_T41_SENT}],
                                       turn=41, cset=_cset(), here_id=self.here)
            conn.commit()
        self.assertEqual([(o[0], o[2]) for o in self._offers()], [("sell", 600)])

    def test_a_sell_offer_for_a_thing_not_bought_there_stands(self):
        from app import clerk_scene

        self._carry("I5", "woven blanket")
        owner = {"kind": "npc", "code": "A", "name": "Roger Bellamy", "id": self.ids["A"]}
        with self.connect().closing() as conn:
            clerk_scene.file_proposals(conn, [{"kind": "offer", "by": "price", "offer_kind": "sell", "item": "woven blanket",
                                               "qty": 1, "unit_price": 2000, "owner": owner, "evidence": ITEMS_T41_SENT}],
                                       turn=41, cset=_cset(), here_id=self.here)
            conn.commit()
        self.assertEqual([(o[0], o[2]) for o in self._offers()], [("sell", 2000)])


class F4UnanchoredCounter(_DbCase):
    def test_magic_t7_a_bid_under_a_category_guess_is_not_countered_at_the_guess(self):
        from app import clerk, currency

        with self.connect().closing() as conn:
            clerk.hold(conn, "npc", self.ids["A"], "fox charm", 1, 6)
            conn.commit()
            req = clerk.make_request(act="buy", item={"name": "fox charm", "code": None, "qty": 1}, other="A", amount=500,
                                     source="line", evidence=MAGIC_T7_LINE)
            out = clerk.propose_price(conn, req, turn=7, cset=currency.active_set(conn), line=MAGIC_T7_LINE)
            conn.commit()
        self.assertEqual(out["decision"], "stock_unknown", out)
        self.assertEqual(out["verdict"]["reason"], clerk.STOCK_UNKNOWN)
        self.assertFalse([o for o in self._offers() if o[2] >= 600000])


class F5GiftNotHandedBack(_DbCase):
    def test_persist_t10_the_lantern_given_is_not_taken_back(self):
        from app import clerk, world

        with self.connect().closing() as conn:
            conn.execute("UPDATE npcs SET name = 'Madoc' WHERE code = 'F'")
            clerk.hold(conn, "npc", self.ids["F"], "tin lantern", 1, 10)
            conn.commit()
        pack = {"mode": "on", "requests": [], "verdicts": [],
                "applied": [{"act": "give", "_who": "player", "_other": "F", "offer": 0,
                             "inventory": [{"name": "tin lantern", "quantity_delta": -1}]}]}
        self.assertTrue(world._clerk_settled_away(pack, "lantern", "F"))
        with self.connect().closing() as conn:
            taken = world._clerk_hand_over_early(conn, {"_clerk": pack}, PERSIST_T10_NARR, PERSIST_T10_LINE, "player")
            conn.commit()
        self.assertEqual(taken, [])
        self.assertEqual(self._qty("tin lantern"), 0)


class F6PegBackUp(_DbCase):
    def test_items_t43_the_peg_lying_here_as_pegs_is_taken(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.here, "wooden pegs", 1, 42)
            conn.commit()
            self.assertIsNotNone(clerk.holding_row(conn, "place", self.here, "wooden peg"))
            req = clerk.make_request(act="take", item={"name": "wooden peg", "code": None, "qty": 1}, other=None,
                                     amount=None, source="line", evidence=ITEMS_T43_LINE)
            out = clerk.check(conn, req)
        self.assertTrue(out["ok"], out)


class F7Wear(_DbCase):
    def test_items_t14_the_boots_put_back_on_are_worn(self):
        from app import clerk

        self._carry("I1", "leather boots", 1, "armor")
        with self.connect().closing() as conn:
            req = clerk.make_request(act="use", item={"name": "leather boots", "code": "I1", "qty": 1}, other=None,
                                     amount=None, source="line", evidence=ITEMS_T14_LINE)
            out = clerk.apply(conn, req, turn=14)
            conn.commit()
        self.assertTrue(out["ok"], out)
        self.assertIn("equipped", out["applied"], out["applied"])


class F8DrinkFrom(_DbCase):
    def test_map_t9_a_drink_from_the_waterskin_keeps_it(self):
        from app import clerk

        self._carry("I4", "waterskin")
        with self.connect().closing() as conn:
            req = clerk.make_request(act="consume", item={"name": "waterskin", "code": "I4", "qty": 1}, other=None,
                                     amount=None, source="line", evidence=MAP_T9_LINE)
            out = clerk.apply(conn, req, turn=9)
            conn.commit()
        self.assertTrue(out["ok"], out)
        self.assertEqual(self._qty("waterskin"), 1)

    def test_a_drink_of_the_thing_still_uses_it_up(self):
        from app import clerk

        self._carry("I6", "cup of water")
        with self.connect().closing() as conn:
            req = clerk.make_request(act="consume", item={"name": "cup of water", "code": "I6", "qty": 1}, other=None,
                                     amount=None, source="line", evidence="I drink the cup of water.")
            clerk.apply(conn, req, turn=9)
            conn.commit()
        self.assertEqual(self._qty("cup of water"), 0)


class F9TakeOnFind(_DbCase):
    def _find(self, name: str) -> dict:
        from app import clerk

        with self.connect().closing() as conn:
            row = clerk.hold(conn, "place", self.here, name, 1, 15)
            conn.commit()
        return {"filed": [{"what": "holding", "owner": f"place:{self.here}", "item": name, "qty": 1,
                           "id": int(row["id"]), "by": "find"}]}

    def test_skills_t15_the_refused_take_settles_on_the_branch_filed_here(self):
        from app import clerk, world

        scene = self._find("stout fallen branch")
        req = clerk.make_request(act="take", item={"name": "stout fallen branch", "code": None, "qty": 1}, other=None,
                                 amount=None, source="line", evidence=SKILLS_T15_LINE)
        pack = {"mode": "on", "requests": [req], "verdicts": [{"ok": False, "reason": clerk.NOT_HELD, "facts": {}}],
                "applied": []}
        with self.connect().closing() as conn:
            taken = world._clerk_settle_take_on_find(conn, {"_clerk": pack}, scene, SKILLS_T15_LINE)
            conn.commit()
        self.assertEqual(taken, ["stout fallen branch"])
        self.assertEqual(self._qty("stout fallen branch"), 1)
        self.assertTrue(pack["verdicts"][0]["ok"])

    def test_magic_t10_take_it_if_i_find_one_takes_the_one_find(self):
        from app import world

        scene = self._find("walking staff")
        pack = {"mode": "on", "requests": [], "verdicts": [], "applied": []}
        with self.connect().closing() as conn:
            taken = world._clerk_settle_take_on_find(conn, {"_clerk": pack}, scene, MAGIC_T10_LINE)
            conn.commit()
        self.assertEqual(taken, ["walking staff"])
        self.assertEqual(self._qty("walking staff"), 1)

    def test_a_search_with_no_take_leaves_the_find_lying_here(self):
        from app import world

        scene = self._find("walking staff")
        pack = {"mode": "on", "requests": [], "verdicts": [], "applied": []}
        with self.connect().closing() as conn:
            taken = world._clerk_settle_take_on_find(conn, {"_clerk": pack}, scene, "I search the roadside ditch.")
            conn.commit()
        self.assertEqual(taken, [])


if __name__ == "__main__":
    unittest.main()
