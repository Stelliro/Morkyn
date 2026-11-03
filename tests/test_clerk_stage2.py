"""The Clerk live, stage 2 (the second 15-turn run on Hermes 3 8B, 2026-11-03): the fault classes F-J to F-R,
from the recorded turns of ~/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage2-2026-11-03/ (the line and the narration
verbatim, read from the run dir when it is on this machine, else the same text inline).

F-J   the narrator's op duplicated a filed find: T01's list ask filed `multi-tool` as the place's holding and the
      draft's own op granted one too. Now every draft gain of a find the clerk filed this turn (regex or list) is
      dropped (world._skip_finds_the_clerk_filed, `clerk_find_filed`); the holding stays for the next line's take.
F-L   a refused buy read as the player's lack ("You carry no pieces of junk metal."). Now `not_held_buy` names the
      seller (clerk_line._REFUSALS).
F-M   T06 `Twenty is too much. I offer @A ten caps for the steel.` closed the offer as a decline. Now a sum under the
      price on the table is a haggle bid, refusal words or not; a decline is refusal words with no new sum
      (trade.answer_from_line).
F-N   T07's done line landed after the first sentence naming the item, before the player's own asking. Now the line
      lands at the end of the deal's passage in that paragraph (clerk_line._unshown_at).
F-O   T08 / T09: Maya's row was at the shop, the player on the street, the pay refused `clerk_not_here` while the
      previous scene had her with the player. Now one yes/no over that scene files her at the player's place
      (world._clerk_reconcile_presence, `clerk_present_reconciled`).
F-P   T14 `I take out my father's multimeter ...` ran the list ask and filed a bystander's cigarette. Now the list ask
      runs only on a search-class line (clerk_scene.is_search_line), and "take out / pull out <held>" is a `use`.
F-Q   T09's refused pay counted as shown by "The street is empty ...". Now a refused form with no item is shown only
      by a lack naming the other side or a coin; "empty" counts as empty hands / pockets / purse only.
F-G2  T15 asked "buy a cigarette from Man 1" over `I offer the man in the doorway three caps ...`. Now the ask uses
      the line's own words for a person bound by a kind word (clerk_read.described_person).
F-R   T11 `I pay @A seven more caps toward my debt.` built nothing. Now "seven more caps" is the plain sum
      (app.currency's filler word).
F-K   T03's scene showed Maya's stock (rusted pipes, old tools, crates) but nothing filed it. Now a buy of a thing the
      seller has no holding for looks at the previous scene (world._clerk_reconcile_stock, `clerk_stock_reconciled`).

Run:  cd tests && ../.venv/bin/python -m unittest test_clerk_stage2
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-stage2-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}
RUN = Path("/home/stelliro/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage2-2026-11-03")

PURSE = 1200
MAYA = [{"code": "A", "name": "Maya", "id": 1}]
PLACE = {"id": 1, "code": "L1", "name": "Rustwater"}
LIST_ASK_TAIL = "What things lie here that the player could pick up? One per line, short names. Write none if nothing."

T01_LINE = "I walk over to Wanda's grill and search the area around her stall for anything useful."
T01_NARR = (
    "The early morning sun casts long shadows across the muddy streets of Rustwater [[L1]]. You make your way towards "
    "Wanda's grill, a popular spot for scavengers and survivors alike. As you approach, you notice several people milling "
    "about, some perusing her offerings while others strike up conversations with Wanda herself.\n\n"
    "Seeing an opportunity to find something useful, you search the area around her stall. The ground is littered with "
    "various scraps of metal, old tools, and other junk - the byproduct of scavenging in a world ravaged by war and decay. "
    "After rummaging through the debris for several minutes, your fingers brush against something hidden beneath a pile "
    "of rusted pipes.\n\n"
    "You pull out an old multi-tool, its handle worn but the blades still sharp. It's not much, but in these times, every "
    "little bit helps. You tuck it into your pocket and continue to search, hoping to find more treasures among the rubble."
)
T03_LINE = "I knock on Maya's shutter and ask @A what she has for sale."
T03_NARR = (
    "You stand outside Maya's General Store [[L2]] in Rustwater [[L1]]. A few early-morning shoppers are about, but the "
    "street is quiet and still damp from a light drizzle that has passed. You knock on the shutter and call out to Maya "
    "[[A]].\n\n\"Who's there at this hour?\" comes her muffled voice from inside. \"I'm open!\"\n\n"
    "\"Good, I need some supplies,\" you reply. \"What've you got for sale?\"\n\n"
    "The shutter rattles as Maya [[A]] pulls it up, revealing her shop interior. \"Not much today - just a few odds and "
    "ends in the back. Come on in.\"\n\n"
    "You push through the door into the dimly lit store. Shelves line the walls, holding a jumble of scavenged goods: "
    "rusted pipes, old tools, some crates marked with mysterious logos. A counter runs along one side, behind which Maya "
    "[[A]] starts sorting through boxes.\n\n"
    "\"I've got this,\" she says pointing to a multi-tool in a plastic bag on the counter. \"And these,\" picking up a few "
    "pieces of junk metal from a pile.\n\n\"You want anything else?\" she asks."
)
T03_STOCK_SENTENCE = ("Shelves line the walls, holding a jumble of scavenged goods: rusted pipes, old tools, some crates "
                      "marked with mysterious logos.")
T04_LINE = "I offer @A five caps for the pieces of junk metal on her counter."
T06_LINE = "Twenty is too much. I offer @A ten caps for the steel."
T07_LINE = "I shrug and let the steel go. I want to sell my multi-tool to @A for eight caps."
T07_DONE = "Maya [[A]] has the multi-tool now, and 8 bottle caps are yours."
T07_NARR = (
    "You shrug and let the steel go, holding up the multi-tool. \"I'd like to sell this to you,\" you tell Maya [[A]]. "
    "\"How about eight bottle caps?\"\n\n"
    "Maya [[A]] eyes your tool with a critical gaze before looking back at you. You can see her weighing it in her mind, "
    "the price against the value.\n\n"
    "\"Eight is a bit steep for a multi-tool,\" she says finally. \"But I suppose we both know these aren't common anymore, "
    "and you've got good taste.\" She names a price: six bottle caps.\n\n"
    "You open your mouth to negotiate further when a sudden crash echoes from outside - the sound of shattering glass. "
    "Maya [[A]]'s eyes dart towards the door.\n\n"
    "\"Looks like more trouble,\" she says with a sigh. \"I'd offer you a better price, but I'm not sure how long we've got "
    "before they come in shooting.\"\n\n"
    "You tuck your multi-tool away and reach for the steel pipe again as the sound of shouting voices grows louder "
    "outside. Maya [[A]] nods at you.\n\n"
    "\"We'll have to see this through together,\" she says grimly. \"Stay close if you want a piece of that price.\"\n\n"
    "With that, she grabs an old rifle from under the cash register and moves towards the door. You follow her lead, "
    "readying your weapon as the first customers burst in, looking for whatever it was they heard breaking."
)
T08_LINE = "I pay @A five caps toward my debt to the Ledger."
T08_NARR = (
    "The street outside [[L4]] Maya's General Store [[L2]] is busy at this hour. You've made your way to Rustwater [[L1]], "
    "a sprawling metropolis built around the ruins of an ancient city. The air smells of smoke and ash, mingling with the "
    "scent of cooking from the shops along the road.\n\n"
    "Maya [[A]] steps out from Maya's General Store [[L2]] and sees you approaching. She looks tired but alert. \"Ah, good "
    "to see you,\" she says, nodding at you as she steps out onto the sidewalk. \"I hope that job in the ruins is treating "
    "you well.\""
)
T09_LINE = "I pay @A five caps toward my debt to the Ledger, since she is right here."
T09_NARR = (
    "The street is empty but for a few early risers heading to the bakeries and markets. You've been meaning to pay down "
    "some of your debt to the Ledger, who runs the city's records and loans.\n\n"
    "Maya [[A]] emerges from the shop behind you. \"Oh!\" she calls out cheerfully. \"Good to see you're not avoiding me!\""
)
T11_LINE = "I pay @A seven more caps toward my debt."
T14_LINE = "I take out my father's multimeter and sweep it along the shop wall."
T14_NARR = (
    "You sweep your father's pre-war multimeter [[I4]] along the wall of Maya's General Store [[L2]]. The metal case is "
    "worn from years of use, its edges nicked and dented. The meter clicks as you trace the circuitry etched into the "
    "shop's exterior, hunting for any weak points that could be exploited.\n\n"
    "The store's owner, a wiry man in his 50s with calloused hands and a sharp gaze, watches your work from inside the "
    "glass front doors. He takes a drag from his cigarette, exhaling slowly as he considers you. \"You know your way "
    "around electronics,\" he says at last, voice rough from years of smoking. \"I might have some work for someone like "
    "you.\""
)
T15_LINE = "I offer the man in the doorway three caps for his cigarette."


def _turn_file(turn: int) -> dict:
    path = RUN / "turns" / f"{turn:03d}.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


def _line(turn: int, default: str) -> str:
    return str(_turn_file(turn).get("player_line") or default)


def _narr(turn: int, default: str) -> str:
    text = str(_turn_file(turn).get("narration") or default)
    # The run's record holds the engine's inserted line; the draft is the test's subject.
    if turn == 7:
        text = text.replace(T07_DONE + " ", "").replace(T07_DONE, "")
    if turn == 8:
        text = text.replace("Maya [[A]] is not here. ", "").replace("Maya [[A]] is not here.", "")
    return text


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CLERK"]})
    os.environ.update(_ENV)
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Juno Vasquez", "player_public_name": "Juno", "start_location": "Rustwater",
                             "special_ability_origin": "none", "dice_checks_enabled": False})


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _cset():
    from app import currency

    cset = currency.custom_set("bottle cap", "bottle caps", 25)
    cset.setdefault("generic_words", [])
    return cset


def _recorded(fn):
    from app import turn_ledger

    notes: list[dict] = []

    @turn_ledger.recorded("test")
    def go():
        out = fn()
        notes.extend(turn_ledger.current().notes)
        return out

    return go(), notes


def _notes(notes, decision):
    return [n for n in notes if n.get("decision") == decision]


class Answers:
    """The fake ask: the list ask gets ``listing``, a yes/no whose question holds one of ``rules``' keys gets that
    reply, any other yes/no gets ``default``."""

    def __init__(self, default: str = "yes", listing: str = "none", rules: dict[str, str] | None = None):
        self.default = default
        self.listing = listing
        self.rules = rules or {}
        self.prompts: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.prompts.append(prompt)
        if prompt.endswith(LIST_ASK_TAIL):
            return self.listing
        for key, reply in self.rules.items():
            if key in prompt:
                return reply
        return self.default

    def list_prompts(self) -> list[str]:
        return [p for p in self.prompts if p.endswith(LIST_ASK_TAIL)]


# ---------------------------------------------------------------------------
# F-R: "seven more caps" is the plain sum
# ---------------------------------------------------------------------------


class MoreCaps(unittest.TestCase):
    def test_t11_seven_more_caps_reads_seven(self):
        from app import clerk_read, currency

        self.assertEqual(clerk_read.amounts_in("seven more caps", _cset()), [7])
        self.assertEqual(clerk_read.amounts_in("ten extra caps", _cset()), [10])
        self.assertEqual(clerk_read.amounts_in("another five caps", _cset()), [5])
        self.assertEqual(clerk_read.amounts_in(_line(11, T11_LINE), _cset()), [7])
        found = currency.parse_amount("seven more caps", _cset())
        self.assertEqual((found["units"], found["text"]), (7, "seven more caps"))

    def test_t11_the_line_builds_the_payment(self):
        from app import clerk_read

        report: dict = {}
        out = clerk_read.candidates(_line(11, T11_LINE), inventory_rows=[], people_here=MAYA, cset=_cset(), report=report)
        self.assertEqual([(f["act"], f["other"], f["amount"], f["by"]) for f in out], [("pay", "A", 7, "code")], report)


# ---------------------------------------------------------------------------
# F-G2: the ask uses the line's words for a person it describes
# ---------------------------------------------------------------------------


class DescribedPerson(unittest.TestCase):
    PEOPLE = [{"code": "A", "name": "Maya", "id": 1}, {"code": "B", "name": "Man 1", "id": 2}]

    def test_t15_the_ask_says_the_man_in_the_doorway_not_man_1(self):
        from app import clerk_read

        ask = Answers(default="yes")
        report: dict = {"asks": []}
        out = clerk_read.requests_from_line(_line(15, T15_LINE), inventory_rows=[], people_here=self.PEOPLE, purse_units=PURSE,
                                            cset=_cset(), ask=ask, report=report)
        self.assertEqual(len(ask.prompts), 1, report)
        prompt = ask.prompts[0]
        self.assertIn("Does the player buy a cigarette from the man in the doorway in this line?", prompt)
        self.assertNotIn("Man 1", prompt)
        self.assertIn(T15_LINE, prompt, "the shown line is left as it is")
        self.assertEqual([(r["act"], r["other"], r["amount"], r["item"]["name"]) for r in out], [("buy", "B", 3, "cigarette")])
        self.assertEqual(report["candidates"][0].get("other_words"), "the man in the doorway")

    def test_a_proper_name_keeps_the_roster_name(self):
        from app import clerk_read

        people = [{"code": "B", "name": "Tomas Lambert", "id": 2}]
        out = clerk_read.candidates("I pay Tomas twenty caps.", inventory_rows=[], people_here=people, cset=_cset())
        self.assertEqual(len(out), 1)
        self.assertNotIn("other_words", out[0])
        self.assertEqual(clerk_read.act_phrase(out[0], _cset()), "pay Tomas Lambert 20 bottle caps")

    def test_the_described_phrase_stops_at_the_sum_and_the_thing(self):
        from app import clerk_read

        self.assertEqual(clerk_read.described_person("offer the man in the doorway three caps for his cigarette", "man", _cset()),
                         "the man in the doorway")
        self.assertEqual(clerk_read.described_person("pay the old woman at the stall ten caps", "woman", _cset()),
                         "the old woman at the stall")
        self.assertEqual(clerk_read.described_person("hand the man the rope", "man", _cset()), "the man")
        self.assertIsNone(clerk_read.described_person("pay Tomas twenty caps", "Tomas", _cset()))


# ---------------------------------------------------------------------------
# F-P: the list ask only on a search line; "take out" is a use
# ---------------------------------------------------------------------------


class SearchLines(unittest.TestCase):
    def test_t14_take_out_is_no_search_line(self):
        from app import clerk_scene

        self.assertFalse(clerk_scene.is_search_line(_line(14, T14_LINE)))
        for line in ("I pick up the old radio from the blanket.", "I grab the knife.", "I pull out my pistol.",
                     "I draw the knife and check its edge.", "I reach for the steel pipe.", "I take the vial."):
            self.assertFalse(clerk_scene.is_search_line(line), line)

    def test_search_class_lines(self):
        from app import clerk_scene

        for line in (_line(1, T01_LINE), "I search the stalls and the ground near the market entrance.", "I rummage through the pile.",
                     "I look around the room.", "I look through the crates.", "I go through the drawers.", "I sort through the junk.",
                     "I check the drawer.", "I examine the crate.", "I open the chest.", "I dig in the rubble.", "I scavenge the wreck.",
                     "I loot the body.", "I inspect the shelves."):
            self.assertTrue(clerk_scene.is_search_line(line), line)

    def test_t14_no_list_ask_and_no_cigarette_filed(self):
        from app import clerk_scene

        ask = Answers(default="yes", listing="multimeter\ncigarette")
        inventory = [{"code": "I4", "name": "father's multimeter", "quantity": 1}]
        report: dict = {"asks": []}
        out = clerk_scene.proposals_from_scene(T14_NARR, player_name="Juno", inventory_rows=inventory, people_here=MAYA, place=PLACE,
                                               cset=_cset(), ask=ask, report=report, player_line=_line(14, T14_LINE))
        self.assertEqual(ask.list_prompts(), [])
        self.assertNotIn("cigarette", [p.get("item") for p in out], out)

    def test_t14_take_out_the_multimeter_is_a_use(self):
        from app import clerk_read

        inventory = [{"code": "I4", "name": "father's multimeter", "quantity": 1}]
        out = clerk_read.candidates(_line(14, T14_LINE), inventory_rows=inventory, people_here=MAYA, cset=_cset())
        self.assertEqual([(f["act"], f["item"]["code"], f["other"]) for f in out], [("use", "I4", None)], out)
        out = clerk_read.candidates("I pull out my father's multimeter.", inventory_rows=inventory, people_here=MAYA, cset=_cset())
        self.assertEqual([(f["act"], f["item"]["code"]) for f in out], [("use", "I4")], out)
        out = clerk_read.candidates("I take out the old radio from the crate.", inventory_rows=inventory, people_here=MAYA, cset=_cset())
        self.assertEqual([f["act"] for f in out], [], "nothing held: no use, no take of a thing after 'out'")


# ---------------------------------------------------------------------------
# F-M: a refusal with a new sum is a haggle
# ---------------------------------------------------------------------------


class HaggleOrDecline(unittest.TestCase):
    OFFER = [{"id": 2, "status": "offered", "item_name": "steel", "total_price": 20, "counter_price": 0, "kind": "buy"}]

    def test_t06_too_much_with_ten_caps_is_a_bid_of_ten(self):
        from app import clerk_read

        answer = clerk_read.offer_answer(_line(6, T06_LINE), [{**self.OFFER[0], "seller_code": "A", "seller_name": "Maya"}], _cset())
        self.assertEqual((answer["action"], answer["bid"], answer["offer_id"]), ("haggle", 10, 2), answer)

    def test_a_plain_no_is_a_decline(self):
        from app import clerk_read, trade

        answer = clerk_read.offer_answer("No, I don't want it.", [{**self.OFFER[0], "seller_code": "A", "seller_name": "Maya"}], _cset())
        self.assertEqual((answer["action"], answer["bid"]), ("decline", None), answer)
        self.assertEqual(trade.answer_from_line(self.OFFER, "Too much. I'll pass.", cset=_cset())["action"], "decline")
        self.assertEqual(trade.answer_from_line(self.OFFER, "Twenty is too much.", cset=_cset())["action"], "decline")

    def test_a_sum_at_the_price_still_accepts(self):
        from app import trade

        self.assertEqual(trade.answer_from_line(self.OFFER, "Deal, twenty caps for the steel.", cset=_cset())["action"], "accept")
        self.assertEqual(trade.answer_from_line(self.OFFER, "I offer twelve caps for the steel.", cset=_cset()),
                         {"offer_id": 2, "action": "haggle", "bid": 12})


# ---------------------------------------------------------------------------
# F-L, F-N, F-Q: the engine's line
# ---------------------------------------------------------------------------


class RefusedBuyLine(unittest.TestCase):
    def test_t04_a_refused_buy_names_the_seller_not_the_player(self):
        from app import clerk_line

        req = {"who": "player", "act": "buy", "item": {"name": "pieces of junk metal", "code": None, "qty": 1}, "other": "A", "amount": 5}
        verdict = {"ok": False, "reason": "clerk_not_held",
                   "facts": {"other": {"code": "A", "name": "Maya", "kind": "npc"}, "item": {"name": "pieces of junk metal", "held": 0}}}
        line = clerk_line.line_for(req, verdict, cset=_cset())
        self.assertIn(line, ("Maya [[A]] has no pieces of junk metal to sell.", "Maya [[A]] has no pieces of junk metal on offer.",
                             "There are no pieces of junk metal here to buy from Maya [[A]]."))
        self.assertNotIn("You carry", line)
        nobody = clerk_line.line_for({**req, "other": None}, {**verdict, "facts": {"item": {"name": "pieces of junk metal"}}}, cset=_cset())
        self.assertIn(nobody, ("There are no pieces of junk metal here to buy.", "No pieces of junk metal is on offer here."))


class DoneLinePlacement(unittest.TestCase):
    REQ = {"who": "player", "act": "sell", "item": {"name": "multi-tool", "code": "I5", "qty": 1}, "other": "A", "amount": 8}
    VERDICT = {"ok": True, "reason": "clerk_ok",
               "facts": {"other": {"code": "A", "name": "Maya", "kind": "npc"}, "item": {"name": "multi-tool"}, "price": 8}}

    def test_t07_the_done_line_lands_after_the_players_asking(self):
        from app import clerk_line
        from app.attack_line import insert_after

        narr = _narr(7, T07_NARR)
        self.assertNotIn(T07_DONE, narr)
        beat = clerk_line.line_for(self.REQ, self.VERDICT, cset=_cset())
        self.assertEqual(beat, T07_DONE)
        seen = clerk_line.read(narr, self.REQ, beat, records={"people": MAYA}, verdict=self.VERDICT, cset=_cset())
        self.assertEqual((seen["state"], seen["action"], seen["where"]), ("unshown", "inserted", "passage"), seen)
        asking_end = narr.index('"How about eight bottle caps?"') + len('"How about eight bottle caps?"')
        self.assertEqual(seen["after"], asking_end)
        out = insert_after(narr, int(seen["after"]), beat)
        self.assertLess(out.index('you tell Maya [[A]].'), out.index(T07_DONE))
        self.assertLess(out.index('"How about eight bottle caps?"'), out.index(T07_DONE))
        self.assertLess(out.index(T07_DONE), out.index("Maya [[A]] eyes your tool"))

    def test_a_lone_mention_still_takes_the_line_right_after_it(self):
        from app import clerk_line

        text = "You hold up the multi-tool. The rain keeps falling on the street outside. Nobody looks up."
        seen = clerk_line.read(text, self.REQ, T07_DONE, records={"people": MAYA}, verdict=self.VERDICT, cset=_cset())
        self.assertEqual((seen["where"], seen["after"]), ("target", len("You hold up the multi-tool.")))


class RefusedPayShown(unittest.TestCase):
    REQ = {"who": "player", "act": "pay", "item": None, "other": "A", "amount": 5}
    VERDICT = {"ok": False, "reason": "clerk_not_here",
               "facts": {"other": {"code": "A", "name": "Maya", "kind": "npc", "present": False}}}

    def _read(self, text):
        from app import clerk_line

        beat = clerk_line.line_for(self.REQ, self.VERDICT, cset=_cset())
        return beat, clerk_line.read(text, self.REQ, beat, records={"people": MAYA}, verdict=self.VERDICT, cset=_cset(), refused=True)

    def test_t09_the_empty_street_does_not_show_the_refusal(self):
        beat, seen = self._read(_narr(9, T09_NARR))
        self.assertEqual(beat, "Maya [[A]] is not here.")
        self.assertNotEqual(seen["state"], "shown", seen)
        self.assertNotEqual(seen.get("sentence"), "The street is empty but for a few early risers heading to the bakeries and markets.")

    def test_a_lack_naming_the_other_side_or_a_coin_shows_it(self):
        for text in ("Maya [[A]] is nowhere to be seen.", "There is no Maya here to pay.", "You have no caps on you to pay her.",
                     "Your purse is empty.", "You reach into empty pockets."):
            beat, seen = self._read(text)
            self.assertEqual(seen["state"], "shown", (text, seen))


# ---------------------------------------------------------------------------
# F-O and F-K, pure: the previous scene is looked at
# ---------------------------------------------------------------------------


class PreviousScene(unittest.TestCase):
    def test_t07_has_maya_with_the_player_and_the_ask_is_plain(self):
        from app import clerk_scene

        shown = clerk_scene.person_shown_before(_narr(7, T07_NARR), "Maya", "A")
        self.assertIsNotNone(shown)
        self.assertEqual(len(shown["sentences"]), 3)
        self.assertIn("Maya [[A]] nods at you.", shown["sentences"])
        self.assertTrue(clerk_scene.present_ask_text("Maya", shown["passage"]).endswith(
            "\n\nIs Maya here with the player? Answer yes or no."))
        self.assertNotIn("[[", shown["passage"])
        self.assertIsNone(clerk_scene.person_shown_before(T09_NARR.split("\n\n")[0], "Maya", "A"))

    def test_t03_shows_the_rusted_pipes_as_stock(self):
        from app import clerk_scene

        shown = clerk_scene.shown_before(_narr(3, T03_NARR), "rusted pipes")
        self.assertEqual(shown["sentences"], [T03_STOCK_SENTENCE])
        self.assertEqual(clerk_scene.stock_ask_text("Maya", "rusted pipes", shown["passage"]),
                         f"Read this.\n\n{T03_STOCK_SENTENCE}\n\nDoes Maya have rusted pipes to sell here? Answer yes or no.")


# ---------------------------------------------------------------------------
# In the turn (on mode)
# ---------------------------------------------------------------------------


def _turn(narration: str, ops: list[dict]) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": {},
        "inventory_changes": [dict(op) for op in ops],
        "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
        "turn_summary": "a beat",
        "scene_focus": "action",
        "scene_cast": {"present": [], "interacting": [], "off": []},
        "_interpreter_pending": {"config": {}},
        "_model_trace": [],
        "_model_usage": [],
    }


class _DbCase(unittest.TestCase):
    def setUp(self):
        from app import clerk, currency, purse, trade
        from app.db import connect

        self.connect = connect
        with connect().closing() as conn:
            trade.ensure_schema(conn)
            clerk.ensure_schema(conn)
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "debts"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM settings WHERE key = 'currency_config'")
            currency.update_currency_config(conn, {"set": "custom", "coin": "bottle cap", "coin_plural": "bottle caps", "rate": 25})
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            conn.execute("UPDATE player SET public_name = 'Juno' WHERE id = 1")
            purse.write_purse(conn, PURSE, currency.active_set(conn))
            cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES ('A', ?, 'Maya', 'shop clerk')", (self.here,))
            self.maya = int(cur.lastrowid)
            row = conn.execute("SELECT id FROM locations WHERE name = 'The Back Lane'").fetchone()
            if row is None:
                cur = conn.execute("INSERT INTO locations (code, name, parent_id) VALUES ('L77', 'The Back Lane', 0)")
                self.elsewhere = int(cur.lastrowid)
            else:
                self.elsewhere = int(row[0])
            conn.commit()
        os.environ["AI_RPG_CLERK"] = "on"

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _inventory(self):
        with self.connect().closing() as conn:
            return {r["name"]: r["quantity"] for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}

    def _holdings(self, kind, owner_id):
        from app import clerk

        with self.connect().closing() as conn:
            return {h["item_name"]: int(h["qty"]) for h in clerk.holdings_of(conn, kind, owner_id)}

    def _purse(self):
        from app import currency, purse

        with self.connect().closing() as conn:
            return purse.purse_units(conn, currency.active_set(conn))

    def _maya_place(self):
        with self.connect().closing() as conn:
            return int(conn.execute("SELECT location_id FROM npcs WHERE id = ?", (self.maya,)).fetchone()[0])

    def _play(self, line: str, narration: str, ops: list[dict]) -> dict:
        from app import llm, world

        def gen(context, model_input):
            return _turn(narration, ops)

        with mock.patch.object(world, "generate_turn", side_effect=gen), \
                mock.patch.object(llm, "_chat_content", return_value="No"):
            world.play_turn(line)
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8"))

    @staticmethod
    def _trace_notes(trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    @staticmethod
    def _last_narration() -> str:
        from app import world

        for row in world.get_state(include_hidden=True).get("history") or []:
            if isinstance(row, dict) and row.get("kind") == "narration":
                return str(row.get("content") or "")
        return ""


class FindsInTheTurn(_DbCase):
    def test_t01_the_drafts_op_defers_to_the_filed_find(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="multi-tool\nrusted pipes\nold tools\nscrap metal\njunk\nnone")
        trace = self._play(_line(1, T01_LINE), _narr(1, T01_NARR), [{"name": "multi-tool", "quantity_delta": 1, "item_type": "tool"}])
        filed = self._trace_notes(trace, "clerk_scene_filed")
        self.assertEqual(len(filed), 1, trace.get("engine"))
        self.assertIn("multi-tool", [f["item"] for f in filed[0]["filed"]])
        skipped = self._trace_notes(trace, "clerk_find_filed")
        self.assertEqual([n["item"] for n in skipped], ["multi-tool"], trace.get("engine"))
        self.assertEqual(self._holdings("place", self.here).get("multi-tool"), 1)
        self.assertFalse(any("multi-tool" in name for name in self._inventory()), self._inventory())
        # The next line takes it: once, from the holding.
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play("I pick up the multi-tool.", "You pick up the multi-tool and pocket it.", [])
        self.assertEqual([v["reason"] for v in self._trace_notes(trace, "clerk_on")[0]["verdicts"]], ["clerk_ok"])
        self.assertEqual(sum(q for name, q in self._inventory().items() if "multi-tool" in name), 1, self._inventory())
        self.assertEqual(self._holdings("place", self.here).get("multi-tool", 0), 0)


class PresenceInTheTurn(_DbCase):
    def _after_t07(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        self._play("I talk with @A about the weather.", _narr(7, T07_NARR), [])
        self.assertIn("Maya [[A]] nods at you.", self._last_narration())
        # The drift: the player's row went to the street, Maya's stayed at the shop (T07's record).
        with self.connect().closing() as conn:
            conn.execute("UPDATE npcs SET location_id = ? WHERE id = ?", (self.elsewhere, self.maya))
            conn.commit()
        self.assertEqual(self._maya_place(), self.elsewhere)

    def test_t08_maya_is_filed_here_from_the_previous_scene_and_the_pay_goes_through(self):
        from app import clerk_read, clerk_scene

        self._after_t07()
        before = self._purse()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(_line(8, T08_LINE), _narr(8, T08_NARR), [])
        reconciled = self._trace_notes(trace, "clerk_present_reconciled")
        self.assertEqual(len(reconciled), 1, trace.get("engine"))
        self.assertEqual((reconciled[0]["name"], reconciled[0]["code"], reconciled[0]["from_place"], reconciled[0]["place"]),
                         ("Maya", "A", self.elsewhere, self.here))
        self.assertEqual(self._trace_notes(trace, "clerk_not_here"), [])
        on = self._trace_notes(trace, "clerk_on")
        self.assertEqual([v["reason"] for v in on[0]["verdicts"]], ["clerk_ok"], on)
        self.assertEqual(on[0]["refused"], [])
        self.assertEqual(self._purse(), before - 5)
        self.assertNotIn("is not here", self._last_narration())
        asked = [p for p in clerk_read.ASK_OVERRIDE[0].prompts if "here with the player" in p]
        self.assertEqual(len(asked), 1, clerk_read.ASK_OVERRIDE[0].prompts)
        self.assertTrue(asked[0].startswith("Read this.\n\n"))
        self.assertTrue(asked[0].endswith("\n\nIs Maya here with the player? Answer yes or no."))
        self.assertIn("Maya nods at you.", asked[0])

    def test_t08_the_scene_answers_no_and_the_refusal_stands(self):
        from app import clerk_read, clerk_scene

        self._after_t07()
        before = self._purse()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes", rules={"here with the player": "no"})
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(_line(8, T08_LINE), _narr(8, T08_NARR), [])
        self.assertEqual(self._trace_notes(trace, "clerk_present_reconciled"), [])
        not_shown = self._trace_notes(trace, "clerk_present_not_shown")
        self.assertEqual(len(not_shown), 1, trace.get("engine"))
        self.assertEqual(len(self._trace_notes(trace, "clerk_not_here")), 1)
        self.assertEqual(self._trace_notes(trace, "clerk_on")[0]["refused"], ["Maya is not here"])
        self.assertEqual(self._purse(), before)

    def test_a_person_the_previous_scene_never_mentioned_is_not_asked_about(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        self._play("I look at the sky.", "The sky is grey over Rustwater [[L1]]. Nobody is about.", [])
        with self.connect().closing() as conn:
            conn.execute("UPDATE npcs SET location_id = ? WHERE id = ?", (self.elsewhere, self.maya))
            conn.commit()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        trace = self._play(_line(8, T08_LINE), _narr(8, T08_NARR), [])
        self.assertEqual(self._trace_notes(trace, "clerk_present_reconciled"), [])
        self.assertEqual([p for p in clerk_read.ASK_OVERRIDE[0].prompts if "here with the player" in p], [])
        self.assertEqual(len(self._trace_notes(trace, "clerk_not_here")), 1, trace.get("engine"))


class StockInTheTurn(_DbCase):
    BUY_LINE = "I offer @A ten caps for the rusted pipes."

    def _after_t03(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        self._play(_line(3, T03_LINE), _narr(3, T03_NARR), [])
        self.assertIn(T03_STOCK_SENTENCE, self._last_narration())
        self.assertEqual(self._holdings("npc", self.maya).get("rusted pipes", 0), 0)

    def test_t03_then_a_buy_of_the_pipes_files_her_stock_and_is_answered(self):
        from app import clerk_read, clerk_scene

        self._after_t03()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(self.BUY_LINE, "Maya [[A]] looks at the pipes and thinks about it.", [])
        reconciled = self._trace_notes(trace, "clerk_stock_reconciled")
        self.assertEqual(len(reconciled), 1, trace.get("engine"))
        self.assertEqual((reconciled[0]["item"], reconciled[0]["seller"], reconciled[0]["sentence"]), ("rusted pipes", "Maya", T03_STOCK_SENTENCE))
        self.assertEqual(self._trace_notes(trace, "clerk_not_held"), [])
        answered = self._trace_notes(trace, "clerk_offer_answered")
        self.assertEqual(len(answered), 1, trace.get("engine"))
        self.assertEqual((answered[0]["act"], answered[0]["item"], answered[0]["stated"]), ("buy", "rusted pipes", 10))
        self.assertIn(answered[0]["answer"], ("accepted", "countered", "refused", "withdrawn"))
        on = self._trace_notes(trace, "clerk_on")
        self.assertNotIn("Maya has no rusted pipes to sell", on[0]["refused"])
        asked = [p for p in clerk_read.ASK_OVERRIDE[0].prompts if "to sell here" in p]
        self.assertEqual(asked, [f"Read this.\n\n{T03_STOCK_SENTENCE}\n\nDoes Maya have rusted pipes to sell here? Answer yes or no."])
        if answered[0]["answer"] != "accepted":
            self.assertEqual(self._holdings("npc", self.maya).get("rusted pipes"), 1, "filed; the buy waits on the price")

    def test_t03_then_the_scene_answers_no_and_the_buy_is_refused(self):
        from app import clerk_read, clerk_scene

        self._after_t03()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes", rules={"to sell here": "no"})
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(self.BUY_LINE, "Maya [[A]] shakes her head.", [])
        self.assertEqual(self._trace_notes(trace, "clerk_stock_reconciled"), [])
        self.assertEqual(len(self._trace_notes(trace, "clerk_stock_not_shown")), 1, trace.get("engine"))
        self.assertEqual(len(self._trace_notes(trace, "clerk_not_held")), 1, trace.get("engine"))
        self.assertEqual(self._trace_notes(trace, "clerk_on")[0]["refused"], ["Maya has no rusted pipes to sell"])
        self.assertEqual(self._holdings("npc", self.maya).get("rusted pipes", 0), 0)

    def test_t04_a_thing_the_scene_never_showed_is_refused_with_the_sellers_line(self):
        from app import clerk, clerk_read, clerk_scene

        self._after_t03()
        # Maya's stock is on record (a tin of beans) and lacks the sextant: refused. On no record at all the
        # offer would be a proposal instead (stage 8b, F-AG; tests/test_clerk_stage3_scene.py).
        with self.connect().closing() as conn:
            clerk.hold(conn, "npc", self.maya, "tin of beans", 1, 3)
            conn.commit()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play("I offer @A five caps for the brass sextant on her counter.",
                           "Maya [[A]] frowns at you across the counter. \"Looking for something in particular?\"", [])
        self.assertEqual([p for p in clerk_read.ASK_OVERRIDE[0].prompts if "to sell here" in p], [], "never shown: no ask")
        self.assertEqual(len(self._trace_notes(trace, "clerk_not_held")), 1, trace.get("engine"))
        inserted = self._trace_notes(trace, "clerk_line_inserted")
        self.assertEqual(len(inserted), 1, trace.get("engine"))
        self.assertNotIn("You carry", inserted[0]["beat"])
        self.assertIn("brass sextant", inserted[0]["beat"])
        self.assertIn("Maya", inserted[0]["beat"])


if __name__ == "__main__":
    unittest.main()
