"""The Clerk, items and money, from the fifth staged full run on Hermes 3 8B with AI_RPG_CLERK=on (2026-11-23,
playtest-runs/2026-11-23-full5: stage_items_e, stage_magic_d, stage_map_e, stage_factions_f). The lines and scenes
are the recorded ones; the small asks are mocked. No model is loaded.

F1  A shared word moved another thing (items T8/T9: "the small leather pouch" dropped the leather boots):
    clerk._name_matches needs the head nouns to agree; world._bare_name_notes matches an item on its head noun.
F2  A hand-over with no "you" in it ("She hands over the pouch", items T4) is read (clerk_scene._HANDED_OVER_RE); a
    take of a thing already handed over is not asked again (world._clerk_take_already_given). A quote with no noun
    is for the thing the speaker just pointed at ("gestures towards a coil of rope ... That'll be five silver",
    magic T6: clerk_scene._presented_thing); a quote on record skips the stock ask (world._clerk_reconcile_stock).
F3  Apples (items T12-T17, T42-T44): "one"/"one more" counts the thing; a verb ends the noun ("apple is a fair");
    an offer filed under sales words ("finest fruit") is accepted by a buy of the line's thing at that price; a
    line that names another thing binds no other offer, by a pay with no sum or a haggle.
F4  Half a loaf eaten keeps the loaf (factions T13); a row at quantity 0 is held by no one (map T16).
F5  Junk: a find from speech ("marsh is fulla", magic T9), the sky ("sun", map T2), plates handed over for the
    player's own chore filed as a gift (factions T2), "first payment" as a thing handed over.
F6  The seller's withdrawal line is shown (factions T9); a wrong sum in the draft is rewritten as the settled one
    (magic T8: "You pay Matilda 500 silver" beside "for 5 silver").

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full5_clerk_2026_11_23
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full5-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

ITEMS_T4_LINE = 'I say to Yolande @A, "Might I have a spare horseshoe nail to carry for luck? I would be grateful."'
ITEMS_T4_NARR = ('"Might I have a spare horseshoe nail to carry for luck?" you ask politely. "I would be grateful."\n\n'
                 'Yolande [[A]] smiles and reaches into her apron pocket. "Of course," she says, pulling out a small '
                 'leather pouch. "Take this. It\'s only right that travelers like yourself take what good fortune they '
                 'can find." She hands over the pouch.')
MAGIC_T6_LINE = ("\"Then I'll need a coil of rope for the marsh, @A. What would you sell me one for?\" I ask, reaching "
                 "for my purse.")
MAGIC_T6_NARR = ("“Then I'll need a coil of rope for the marsh, Matilda. What would you sell me one for?” you ask. "
                 "Matilda [[A]] watches you curiously. The dock is bustling with activity. \"Ah, I see you've taken my "
                 "offer seriously.\" Matilda [[A]] gestures towards a coil of rope on her barge. \"That'll be five "
                 "silver coins.\"")
MAGIC_T8_NARR = ('You approach Matilda [[A]], the bargeman. "Five silver, as you said," you tell her.\n\nYou pay Matilda '
                 '[[A]] 500 silver and take the promised length of heavy-duty hempen sailing-rop\n\nMatilda [[A]] looks '
                 'pleased with the transaction and steps back to tend to her barge.')
MAGIC_T9_NARR = ('"If ya can find any new plants or herbs that be worth sellin\', bring \'em on back. The marsh is fulla '
                 'hidden treasures if ya know where to look."')
MAGIC_T9_LINE = "I climb the tall mooring post at the end of the dock to look over the rooftops toward the marsh."
MAP_T2_LINE = ('"Thank you, Eda, you\'ve been kind to a stranger. Let me help you carry those hedging tools across the '
               'yard before I go." I pick up her bundle and look around.')
MAP_T2_NARR = ("She waves and turns back into the compound, leaving you standing alone at the wall's base, the sun "
               "glinting off your boots.")
FACTIONS_T2_LINE = ('"I\'ll take the work, @A. I accept @Q1," I say, and I roll up my sleeves, carry the breakfast plates '
                    'to the tables and wash the dishes until the morning rush is done.')
FACTIONS_T2_NARR = ('"I\'m glad to have an extra hand this busy time of day," he says, handing you some breakfast '
                    'plates.')
FACTIONS_T13_LINE = "I tear the loaf of bread in half and eat one half at the bar."
ITEMS_T16_LINE = 'I say to Margery Heddle @G, "I will buy one more apple at your price of two coppers."'
ITEMS_T42_LINE = 'I say to Margery Heddle @G, "How much for one apple? Name your price and I will pay it."'
ITEMS_T43_LINE = "I buy one apple from Margery Heddle @G and pay her 2 copper."
ITEMS_T12_QUOTE = '"A copper for an apple is a fair price," Margery Heddle [[G]] says.'

PURSE = 120000
PEOPLE = [("A", "Yolande", "smith"), ("G", "Margery Heddle", "fruit seller")]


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


def _offer(oid: int, name: str, price: int, code: str) -> dict:
    return {"id": oid, "kind": "buy", "item_name": name, "total_price": price, "status": "offered",
            "seller_code": code, "seller_name": dict((c, n) for c, n, _r in PEOPLE).get(code, ""), "quantity": 1}


def _scene(narr: str, line: str, codes=("A",), kinds=None, rows=None, ask=None) -> tuple[list, dict]:
    from app import clerk_scene

    report: dict = {}
    out = clerk_scene.proposals_from_scene(narr, player_name="Ashbound", player_line=line, people_here=_people(*codes),
                                           inventory_rows=rows or [], place={"id": 1, "code": "L1", "name": "Dock"},
                                           cset=_cset(), ask=ask or (lambda *a, **k: "Yes"), report=report, kinds=kinds)
    return out, report


class F1HeadNounsAgree(unittest.TestCase):
    def test_items_t8_the_pouch_is_not_the_boots(self):
        from app import clerk

        self.assertFalse(clerk._name_matches("small leather pouch", "leather boots"))
        self.assertTrue(clerk._name_matches("leather pouch", "small leather pouch"))

    def test_items_t17_the_apple_is_not_a_sentence(self):
        from app import clerk

        self.assertFalse(clerk._name_matches("apple", "apple is a fair"))


class F2HandedAndQuoted(unittest.TestCase):
    def test_items_t4_she_hands_over_the_pouch(self):
        out, _ = _scene(ITEMS_T4_NARR, ITEMS_T4_LINE, kinds=("offer", "handed"))
        handed = [(p["item"], p["owner"]["code"]) for p in out if p.get("by") == "handed"]
        self.assertEqual(handed, [("pouch", "A")], out)

    def test_magic_t6_the_quote_is_for_the_rope_she_pointed_at(self):
        out, _ = _scene(MAGIC_T6_NARR, MAGIC_T6_LINE, kinds=("offer", "handed"))
        offers = [(p["item"], p["unit_price"] * p["qty"]) for p in out if p.get("kind") == "offer"]
        self.assertEqual(offers, [("coil of rope", 500)], out)


class F3Apples(unittest.TestCase):
    def _read(self, line, offers):
        from app import clerk_read

        report: dict = {}
        out = clerk_read.candidates(line, inventory_rows=[], people_here=_people("G"), cset=_cset(),
                                    open_offers=offers, report=report)
        return _shape(out), report

    def test_one_counts_the_apple(self):
        from app import clerk_read

        self.assertEqual(clerk_read.noun_after("one more apple at your price", _cset()), ("apple", 1))
        self.assertEqual(clerk_read.thing_for(ITEMS_T42_LINE, _cset()), "apple")

    def test_items_t12_a_verb_ends_the_thing(self):
        from app import clerk_read

        self.assertEqual(clerk_read.thing_for(ITEMS_T12_QUOTE, _cset()), "apple")

    def test_items_t16_one_more_apple_is_a_buy(self):
        shape, _ = self._read(ITEMS_T16_LINE, [_offer(5, "finest fruit", 2, "G")])
        self.assertEqual(shape, [("buy", "apple", "G", 2)])

    def test_items_t42_a_pay_with_no_sum_binds_no_clay_cup(self):
        shape, _ = self._read(ITEMS_T42_LINE, [_offer(7, "clay cup", 300, "G")])
        self.assertFalse([s for s in shape if s[1] == "clay cup"], shape)

    def test_items_t43_the_apple_is_bought_at_two_copper(self):
        shape, _ = self._read(ITEMS_T43_LINE, [_offer(7, "clay cup", 300, "G")])
        self.assertIn(("buy", "apple", "G", 2), shape)
        self.assertFalse([s for s in shape if s[1] == "clay cup"], shape)

    def test_a_sales_word_offer_takes_the_lines_name(self):
        from app import clerk_read

        self.assertTrue(clerk_read.pitch_name("finest fruit"))
        self.assertTrue(clerk_read.pitch_name("fine treat"))
        self.assertFalse(clerk_read.pitch_name("clay cup"))
        report: dict = {}
        out = clerk_read.requests_from_line(ITEMS_T16_LINE, inventory_rows=[], people_here=_people("G"),
                                            purse_units=PURSE, cset=_cset(), ask=lambda *a, **k: "Yes",
                                            report=report, open_offers=[_offer(5, "finest fruit", 2, "G")])
        buys = [(f["act"], f["item"]["name"], f.get("amount"), f.get("offer_id")) for f in out if f.get("act") == "buy"]
        self.assertEqual(buys, [("buy", "apple", 2, 5)], report)

    def test_items_t43_the_line_is_no_bid_on_the_clay_cup(self):
        from app import clerk_read

        report: dict = {}
        out = clerk_read.requests_from_line(ITEMS_T43_LINE, inventory_rows=[], people_here=_people("G"),
                                            purse_units=PURSE, cset=_cset(), ask=lambda *a, **k: "Yes",
                                            report=report, open_offers=[_offer(7, "clay cup", 300, "G")])
        self.assertFalse([f for f in out if (f.get("item") or {}).get("name") == "clay cup"], out)
        self.assertNotEqual((report.get("answer") or {}).get("action"), "haggle", report.get("answer"))
        self.assertIn(("buy", "apple", "G", 2), _shape(out))


class F4PartAndZero(unittest.TestCase):
    def test_factions_t13_half_a_loaf_keeps_the_loaf(self):
        from app import clerk_read

        rows = [{"code": "I4", "name": "loaf of bread", "quantity": 1}]
        out = clerk_read.candidates(FACTIONS_T13_LINE, inventory_rows=rows, people_here=[], cset=_cset(), report={})
        self.assertFalse([f for f in out if f["act"] == "consume"], out)

    def test_eating_the_whole_loaf_still_uses_it_up(self):
        from app import clerk_read

        rows = [{"code": "I4", "name": "loaf of bread", "quantity": 1}]
        out = clerk_read.candidates("I eat the loaf of bread at the bar.", inventory_rows=rows, people_here=[],
                                    cset=_cset(), report={})
        self.assertEqual([f["act"] for f in out], ["consume"])


class F5Junk(unittest.TestCase):
    def test_magic_t9_speech_is_no_find(self):
        out, _ = _scene(MAGIC_T9_NARR, MAGIC_T9_LINE + " I look around.", kinds=("find",),
                        ask=lambda *a, **k: "None.")
        self.assertFalse([p for p in out if "marsh" in p["item"]], out)

    def test_map_t2_the_sun_is_no_find(self):
        out, _ = _scene(MAP_T2_NARR, MAP_T2_LINE, kinds=("find",), ask=lambda *a, **k: "None.")
        self.assertFalse([p for p in out if p["item"] == "sun"], out)

    def test_factions_t2_plates_for_the_chore_are_no_gift(self):
        out, _ = _scene(FACTIONS_T2_NARR, FACTIONS_T2_LINE, kinds=("offer", "handed"))
        self.assertFalse([p for p in out if "plate" in str(p.get("item"))], out)

    def test_a_payment_is_no_thing(self):
        from app import clerk_read

        self.assertFalse(clerk_read._is_thing("first payment", _cset()))


class F6Lines(unittest.TestCase):
    def test_factions_t9_the_withdrawal_is_shown(self):
        from app import clerk_line

        beat = "Arnulf Gilchrist [[A]] is insulted by 6 silver and withdraws the belt knife."
        pack = {"mode": "on", "requests": [], "verdicts": [], "cset": _cset(),
                "answer": {"action": "haggle", "decision": "withdrawn", "item": "belt knife", "line": beat}}
        report: dict = {}
        out = clerk_line.show('"Welcome to Gilchrist\'s Lodge," Arnulf says with a wry grin.', pack, report)
        self.assertTrue(out.endswith(beat), out)
        shown = clerk_line.show("Arnulf withdraws the belt knife with a scowl.", pack, {})
        self.assertNotIn(beat, shown)

    def test_magic_t8_the_wrong_sum_becomes_the_settled_one(self):
        from app import clerk_line

        form = {"who": "player", "act": "buy", "item": {"name": "coil of rope", "code": None, "qty": 1},
                "other": "A", "amount": 500, "source": "line", "evidence": "", "offer_id": 0}
        pack = {"mode": "on", "requests": [form], "verdicts": [{"ok": True, "reason": "clerk_ok", "facts": {}}],
                "cset": _cset()}
        report: dict = {}
        out = clerk_line.show(MAGIC_T8_NARR, pack, report, records={"people": [{"code": "A", "name": "Matilda"}]})
        self.assertNotIn("500 silver", out)
        self.assertIn("You pay Matilda [[A]] 5 silver", out)


if __name__ == "__main__":
    unittest.main()
