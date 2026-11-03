"""The Clerk live, stage 3 (the third 15-turn run on Hermes 3 8B, 2026-11-03), the scene, stock and pricing side:
the fault classes F-S, F-T, F-V, F-W, F-Y, F-AF, F-AG, F-AH, F-U and F-AA, from the recorded turns of
~/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage3-2026-11-03/ (the line and the narration verbatim, read from the run
dir when it is on this machine, else the same text inline). docs/Clerk.md "Built" 8b.

F-S   T01's "empty bottle caps" was dropped "not a thing" and the draft granted it as an item. Now a find that is
      the coin is the place's coin holding (clerk_scene.coin_find: the count the scene states, else rolled on the
      engine's seeded dice, `clerk_coin_find_rolled`), the draft's op for it is dropped, and the next line's take
      goes to the purse.
F-T   T01's "rusted multimeter" was dropped "held" against "father's pre-war multimeter". Now a find is held only
      when every one of its own words is in a held row's name (clerk_scene._held).
F-V   T03 "look around the square for a trader" ran the list ask and filed salvage / tech / trinkets as the ground's.
      Now a look around for a person is no search (clerk_scene.is_search_line), a bare category word is no thing
      (is_category), and a thing the scene shows as someone's wares is that person's holding (wares_of).
F-W   T04's stock ask said "Does Sofia Osei have coil of wiring to sell here?" over a sentence that said "wiring".
      Now the ask uses the scene's own words with the scene's article (clerk_scene.scene_phrase, shown_before["phrase"]).
F-Y   T05's stock check quoted the engine's own T04 refusal as the previous scene. Now the engine's inserted lines
      are never evidence (clerk_line.is_engine_line; shown_before, person_shown_before skip them).
F-AF  T10's '"It'll cost you twenty though."' filed nothing. Now a quote with the thing as "it" or none is a price
      cue, the thing is the player's offer's or line's, and a pronoun carries its speaker across paragraphs.
F-AG  T12 refused a whiskey from Pavel whose stock was on no record at all. Now that is `clerk_stock_unknown`: a
      proposal told to the narrator, no must-show line, the offer filed; a refusal only against a stock on record
      or a scene that was asked and said no.
F-AH  T08 / T14 sold at any sum under the retail reference with no roll. Now a buyer's price is half the reference
      (trade.buying_price): a sum at or under it is taken, above it the haggle rolls.
F-U   T01's finds were filed at the place the draft then left. Now they go with the player (world._clerk_rehome_finds).
F-AA  "the father's pre-war multimeter": a possessive name takes no article (clerk_line.the / a / article_free).

Run:  cd tests && ../.venv/bin/python -m unittest test_clerk_stage3_scene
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-stage3-scene-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}
RUN = Path("/home/stelliro/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage3-2026-11-03")

PURSE = 1200
SOFIA = {"code": "A", "name": "Sofia Osei", "id": 1}
PAVEL = {"code": "B", "name": "Pavel Garcia", "id": 2}
PEOPLE = [SOFIA, PAVEL]
PLACE = {"id": 2, "code": "L2", "name": "Market Square"}
LIST_ASK_TAIL = "What things lie here that the player could pick up? One per line, short names. Write none if nothing."
FATHERS = {"code": "I4", "name": "father's pre-war multimeter", "quantity": 1}

T01_LINE = "I search the market square for anything useful lying around."
T01_NARR = (
    "The sun climbs higher as morning wears on in the market square of Rustwater [[L1]]. You're a salvage runner, here "
    "to see what might be found among the stalls and tables. The vendors are mostly set up by now, laying out their "
    "wares. You stroll around, eyes open for anything useful.\n\nA few things catch your attention:\n\n"
    "* A rusted pre-war multimeter, half-buried in one pile of junk. Salvageable parts.\n"
    "* Some empty bottle caps, scattered across another stall's floor. Not much, but enough to be worth scavenging up.\n"
    "* A couple of tattered books on electronics, sitting open on a table. Might have useful info.\n\n"
    "You keep looking, taking your time. There are no immediate threats here in the market square - just you and a "
    "few other shoppers poking through the goods for sale."
)
T01_REPLY = "* Rusted multimeter\n* Empty bottle caps\n* Tattered electronics books\n* None"
T03_LINE = "I look around the square for a trader and ask who here sells salvage."
T03_NARR = (
    "You take a moment to survey the bustling Market Square [[L2]]. Vendors' stalls line the cobblestone streets, each "
    "offering their own wares: food, tools, salvage and more. The square bustles with activity as people go about "
    "their day. You see several traders who might have salvage.\n\n"
    "There's Monique Costa, a street musician playing an old tune on her acoustic guitar. She takes breaks between "
    "songs to hawk small trinkets and baubles.\n\n"
    "Sofia Osei [[A]] is the driver of the bus parked at the square's edge. She sells spare parts from her tow truck "
    "as well. Her vehicle is filled with all kinds of odds and ends - you could likely find salvage there.\n\n"
    "Pavel Garcia [[B]], a bartender, stands outside The Static Cassette pub. He has a few bits of tech salvaged from "
    "inside the bar for sale, like old multimeters and rusty tools.\n\n"
    "\"Excuse me,\" you call out to Sofia, \"I'm looking for someone who sells salvage here in the square. Do you have "
    "any parts or gear for sale?\"\n\n"
    "Sofia looks up from her truck. \"Sure do, traveler. I've got all sorts of odds and ends - circuitry, wiring, some "
    "pre-war gadgets still kicking. Pull up a seat if you're interested.\""
)
T03_REPLY = "* None\n* Salvage\n* Trinkets\n* Baubles\n* Spare parts\n* Tech\n* Multimeters\n* Rusty tools"
T03_WIRING_SENTENCE = ("\"Sure do, traveler. I've got all sorts of odds and ends - circuitry, wiring, some pre-war gadgets "
                       "still kicking. Pull up a seat if you're interested.\"")
T04_LINE = "I offer @A twenty caps for a coil of wiring."
T04_REFUSAL = "Sofia Osei [[A]] has no coil of wiring on offer."
T04_NARR = (
    "You approach Sofia Osei [[A]], who is surrounded by a collection of salvaged tech. " + T04_REFUSAL + " \"Sure do, "
    "traveler,\" she says with a nod.\n\n"
    "She gestures to the tech scattered about. \"The coil of wiring is over there on the left.\" Sofia eyes your patched "
    "tunic as she waits for your offer."
)
T10_LINE = "I offer @A ten caps to buy back my father's pre-war multimeter."
T10_NARR = (
    "Market Square [[L2]] bustles with early morning trade. Vendors set out their wares and barter with customers.\n"
    "You see Sofia Osei [[A]] nearby, driving a tow truck.\n\n"
    "Sofia Osei [[A]] says, \"Ah, just in-\"\n\n"
    "You interrupt her, offering ten bottle caps to buy back your father's rusty multimeter [[I5]]. She considers the "
    "offer.\n\n"
    "\"Alright,\" she agrees after a moment's thought. \"It'll cost you twenty though.\"\n\n"
    "You hand over 20 bottle caps and take the well-worn but serviceable pre-war salvage tool."
)
T12_LINE = "I offer @B fifteen caps for a bottle of whiskey."
T12_NARR = (
    "The bartender, Pavel Garcia [[B]], looks over at you with a wry smile. \"Well, well,\" he says. \"What brings you in "
    "so early?\" He eyes your patched tunic and wool trousers warily. He gestures at the empty shelves behind him.\n\n"
    "\"Here,\" you say, holding up the cap. \"Fifteen for a whiskey if you've got one.\"\n\n"
    "Pavel Garcia [[B]] looks at the cap, then back at you, considering the trade."
)
T14_LINE = "I offer to sell @A my tattered electronics books for fifty caps."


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
    if turn == 10:
        # The run's record holds the engine's own done lines; the draft is the test's subject.
        for beat in ("Sofia Osei [[A]] has the rusty multimeter now, and 30 bottle caps are yours. ",
                     "You count out 30 bottle caps; Sofia Osei [[A]] hands over the rusty multimeter."):
            text = text.replace(beat, "")
    if turn == 12:
        text = text.replace("Pavel Garcia [[B]] has no bottle of whiskey on offer. ", "")
    return text


def _draft(turn: int, default: str) -> str:
    """The narration without the engine's inserted line (the draft the test plays)."""
    text = _narr(turn, default)
    if turn == 4:
        text = text.replace(T04_REFUSAL + " ", "").replace(T04_REFUSAL, "")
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


def _read(narration, *, line, ask, people=PEOPLE, inventory=None, player_offers=None, open_offers=None):
    from app import clerk_scene

    report: dict = {"asks": []}
    out = clerk_scene.proposals_from_scene(narration, player_name="Juno", inventory_rows=inventory or [], people_here=people,
                                           place=PLACE, cset=_cset(), ask=ask, report=report, player_line=line,
                                           player_offers=player_offers, open_offers=open_offers, seed=7, turn=1)
    return out, report


# ---------------------------------------------------------------------------
# F-S: coin lying in the scene is the place's coin holding
# ---------------------------------------------------------------------------


class CoinFinds(unittest.TestCase):
    def test_t01_the_list_keeps_the_caps_as_a_coin_holding_with_a_rolled_count(self):
        from app import clerk_scene

        listing: dict = {}
        (kept, notes) = _recorded(lambda: clerk_scene.list_finds(
            T01_REPLY, cset=_cset(), people=PEOPLE, inventory_rows=[FATHERS], report=listing,
            narration=_narr(1, T01_NARR), seed=7, turn=1))
        names = {k[0]: k[1] for k in kept}
        self.assertIn("bottle caps", names, listing)
        self.assertGreaterEqual(names["bottle caps"], 2)
        self.assertLessEqual(names["bottle caps"], 12)
        self.assertEqual(listing["coins"]["bottle caps"]["rolled"], True)
        self.assertEqual(listing["coins"]["bottle caps"]["units"], names["bottle caps"])
        self.assertEqual([n["coin"] for n in notes if n.get("decision") == "clerk_coin_find_rolled"], ["bottle caps"])
        self.assertNotIn("empty bottle caps", [d["name"] for d in listing["dropped"]])
        # The same seed rolls the same pile.
        again = clerk_scene.list_finds(T01_REPLY, cset=_cset(), people=PEOPLE, inventory_rows=[FATHERS],
                                       narration=_narr(1, T01_NARR), seed=7, turn=1)
        self.assertEqual({k[0]: k[1] for k in again}["bottle caps"], names["bottle caps"])

    def test_a_count_the_scene_states_is_the_count(self):
        from app import clerk_scene

        text = "You search the floor. Six bottle caps lie scattered under the stall, and a rusted key beside them."
        listing: dict = {}
        kept = clerk_scene.list_finds("* bottle caps\n* rusted key", cset=_cset(), people=PEOPLE, inventory_rows=[],
                                      report=listing, narration=text, seed=7, turn=1)
        self.assertEqual(kept, [("bottle caps", 6), ("rusted key", 1)])
        self.assertEqual(listing["coins"]["bottle caps"], {"count": 6, "units": 6, "rolled": False})

    def test_the_regex_path_files_coin_the_scene_shows_lying_here(self):
        # The run's T01 listed the caps after a comma ("Some empty bottle caps, scattered ..."), which the regex
        # cues do not read (the list ask did); a plain shape reaches the cues.
        text = "You search the stall. Some empty bottle caps lie scattered across the floor, and a rusted key beside them."
        out, report = _read(text, line=_line(1, T01_LINE), ask=Answers(default="yes", listing="none"))
        coins = [p for p in out if p.get("item") == "bottle caps"]
        self.assertEqual(len(coins), 1, report)
        self.assertEqual(coins[0]["owner"]["kind"], "place")
        self.assertGreaterEqual(int(coins[0]["coin_units"]), 2)
        self.assertGreaterEqual(len(report["asks"]), 1)

    def test_coin_find_names_the_denomination(self):
        from app import clerk_scene

        found = clerk_scene.coin_find("empty bottle caps", "Some empty bottle caps, scattered across the floor.", _cset(), seed=1, turn=2)
        self.assertEqual(found[0], "bottle caps")
        self.assertGreaterEqual(found[1], 2)
        self.assertIsNone(clerk_scene.coin_find("rusted key", "A rusted key.", _cset()))


# ---------------------------------------------------------------------------
# F-T: a find is held only by all its words
# ---------------------------------------------------------------------------


class HeldByAllWords(unittest.TestCase):
    def test_t01_rusted_multimeter_is_not_the_fathers(self):
        from app import clerk_scene

        rows = [FATHERS, {"code": "I2", "name": "rusty tools", "quantity": 1}]
        self.assertFalse(clerk_scene._held("rusted multimeter", rows))
        self.assertTrue(clerk_scene._held("multimeters", rows))
        self.assertTrue(clerk_scene._held("father's pre-war multimeter", rows))
        self.assertTrue(clerk_scene._held("pre-war multimeter", rows))
        self.assertTrue(clerk_scene._held("rusty tools", rows))
        self.assertFalse(clerk_scene._held("old tools", rows))
        self.assertFalse(clerk_scene._held("bottle caps", rows))

    def test_t01_the_list_keeps_the_rusted_multimeter(self):
        from app import clerk_scene

        listing: dict = {}
        kept = clerk_scene.list_finds(T01_REPLY, cset=_cset(), people=PEOPLE, inventory_rows=[FATHERS], report=listing,
                                      narration=_narr(1, T01_NARR), seed=7, turn=1)
        self.assertEqual([k[0] for k in kept], ["rusted multimeter", "bottle caps", "tattered electronics books"])
        self.assertEqual(listing["dropped"], [])


# ---------------------------------------------------------------------------
# F-V: a look for a person is no search; category words; wares are the seller's
# ---------------------------------------------------------------------------


class WaresAndCategories(unittest.TestCase):
    def test_t03_a_look_around_for_a_trader_is_no_search_line(self):
        from app import clerk_scene

        self.assertFalse(clerk_scene.is_search_line(_line(3, T03_LINE)))
        self.assertFalse(clerk_scene.is_search_line("I look around for someone who sells salvage."))
        self.assertFalse(clerk_scene.is_search_line("I look around the square for @A."))
        self.assertTrue(clerk_scene.is_search_line("I look around the square for anything useful."))
        self.assertTrue(clerk_scene.is_search_line(_line(1, T01_LINE)))
        self.assertTrue(clerk_scene.is_search_line("I look around for a crowbar."))

    def test_t03_no_list_ask_runs_on_the_look_for_a_trader(self):
        ask = Answers(default="no", listing=T03_REPLY)
        out, report = _read(_narr(3, T03_NARR), line=_line(3, T03_LINE), ask=ask)
        self.assertEqual(ask.list_prompts(), [])
        self.assertEqual([p["item"] for p in out if p["kind"] == "holding"], [])

    def test_category_words_are_no_thing(self):
        from app import clerk_scene

        for word in ("salvage", "tech", "goods", "wares", "supplies", "stuff", "items", "things", "junk", "odds and ends", "scrap"):
            self.assertTrue(clerk_scene.is_category(word), word)
            self.assertFalse(clerk_scene._is_thing(word, _cset(), PEOPLE), word)
        for word in ("scrap metal", "spare parts", "rusted key", "coil of wiring"):
            self.assertFalse(clerk_scene.is_category(word), word)
            self.assertTrue(clerk_scene._is_thing(word, _cset(), PEOPLE), word)

    def test_t03_the_list_files_wares_to_the_seller_and_drops_the_categories(self):
        from app import clerk_scene

        listing: dict = {}
        kept = clerk_scene.list_finds(T03_REPLY, cset=_cset(), people=PEOPLE, inventory_rows=[FATHERS], report=listing,
                                      narration=_narr(3, T03_NARR), seed=7, turn=3)
        why = {d["name"]: d["why"] for d in listing["dropped"]}
        self.assertEqual(why.get("salvage"), "category")
        self.assertEqual(why.get("tech"), "category")
        self.assertEqual(why.get("multimeters"), "held")
        self.assertNotIn("salvage", [k[0] for k in kept])
        self.assertIn("spare parts", [k[0] for k in kept])
        self.assertEqual(listing["wares"]["spare parts"]["code"], "A")
        self.assertEqual(listing["wares"].get("rusty tools", {}).get("code"), "B")
        for name in ("trinkets", "baubles"):
            self.assertIn(why.get(name), ("category", "someone's wares"), (name, why))

    def test_a_search_turn_files_the_wares_to_the_seller_not_the_ground(self):
        ask = Answers(default="no", listing=T03_REPLY)
        out, report = _read(_narr(3, T03_NARR), line="I search the square for anything useful.", ask=ask, inventory=[FATHERS])
        holdings = {p["item"]: p["owner"] for p in out if p["kind"] == "holding"}
        self.assertEqual(holdings.get("spare parts", {}).get("code"), "A")
        self.assertEqual(holdings.get("spare parts", {}).get("kind"), "npc")
        self.assertNotIn("salvage", holdings)
        self.assertNotIn("tech", holdings)
        self.assertEqual([n for n, o in holdings.items() if o.get("kind") == "place"], [])

    def test_wares_of_reads_a_seller_subject(self):
        from app import clerk_scene

        body = _narr(3, T03_NARR)
        every = clerk_scene._sentences(body)
        at = clerk_scene._sentence_naming(every, "spare parts")
        shown = clerk_scene.wares_of(every, body, at, PEOPLE)
        self.assertEqual(shown["owner"]["code"], "A")
        self.assertIsNone(clerk_scene.wares_of(every, body, clerk_scene._sentence_naming(every, "acoustic guitar"), PEOPLE))


# ---------------------------------------------------------------------------
# F-W: the stock ask names the thing by the scene's word
# ---------------------------------------------------------------------------


class StockAskWords(unittest.TestCase):
    def test_t04_the_ask_says_wiring(self):
        from app import clerk_scene

        shown = clerk_scene.shown_before(_narr(3, T03_NARR), "coil of wiring")
        self.assertEqual(shown["sentences"], [T03_WIRING_SENTENCE])
        self.assertEqual(shown["phrase"], "wiring")
        self.assertTrue(clerk_scene.stock_ask_text("Sofia Osei", "coil of wiring", shown["passage"], shown["phrase"]).endswith(
            "\n\nDoes Sofia Osei have wiring to sell here? Answer yes or no."))

    def test_the_scene_phrase_keeps_the_scenes_article(self):
        from app import clerk_scene

        self.assertEqual(clerk_scene.scene_phrase("There is an old radio on the shelf.", "old radio"), "an old radio")
        self.assertEqual(clerk_scene.scene_phrase("The radio sits on the shelf.", "old radio"), "a radio")
        self.assertEqual(clerk_scene.scene_phrase("Shelves hold rusted pipes and old tools.", "rusted pipes"), "rusted pipes")
        self.assertEqual(clerk_scene.scene_phrase("She has some pre-war gadgets.", "pre-war gadgets"), "pre-war gadgets")
        self.assertEqual(clerk_scene.scene_phrase("Nothing here.", "old radio"), "")
        self.assertEqual(clerk_scene.shown_ask_text("old radio", "x", "an old radio"),
                         "Read this.\n\nx\n\nIs there an old radio here the player could pick up? Answer yes or no.")
        self.assertEqual(clerk_scene.shown_ask_text("old radio", "x"),
                         "Read this.\n\nx\n\nIs there an old radio here the player could pick up? Answer yes or no.")


# ---------------------------------------------------------------------------
# F-Y: the engine's own lines are no evidence
# ---------------------------------------------------------------------------


class EngineLines(unittest.TestCase):
    def test_the_clerks_and_the_attack_lines_are_known(self):
        from app import clerk_line

        self.assertTrue(clerk_line.is_engine_line(T04_REFUSAL))
        self.assertTrue(clerk_line.is_engine_line("Maya [[A]] is not here."))
        self.assertTrue(clerk_line.is_engine_line("You count out 20 bottle caps; Sofia Osei [[A]] hands over the wiring."))
        self.assertTrue(clerk_line.is_engine_line("Sofia Osei [[A]] has the rusty multimeter now, and 30 bottle caps are yours."))
        self.assertTrue(clerk_line.is_engine_line("Your shot hits Ghoul 1 [[C]]."))
        self.assertTrue(clerk_line.is_engine_line("Your fist goes wide of Peregrine [[H]]; your own hand takes the hurt."))
        self.assertFalse(clerk_line.is_engine_line("She sells spare parts from her tow truck as well."))
        self.assertFalse(clerk_line.is_engine_line("\"The coil of wiring is over there on the left.\""))
        self.assertFalse(clerk_line.is_engine_line(""))

    def test_t05_the_previous_scene_is_read_without_the_refusal(self):
        from app import clerk_scene

        shown = clerk_scene.shown_before(_narr(4, T04_NARR), "coil of wiring")
        self.assertIsNotNone(shown)
        self.assertNotIn(T04_REFUSAL, shown["sentences"])
        self.assertTrue(any("over there on the left" in s for s in shown["sentences"]), shown)
        self.assertNotIn("has no coil of wiring", shown["passage"])
        self.assertIsNone(clerk_scene.shown_before(T04_REFUSAL, "coil of wiring"))
        self.assertIsNone(clerk_scene.person_shown_before("Maya [[A]] is not here.", "Maya", "A"))


# ---------------------------------------------------------------------------
# F-AF: a quoted counter is filed
# ---------------------------------------------------------------------------


class QuotedCounter(unittest.TestCase):
    def test_price_cues(self):
        from app import clerk_scene

        for text in ("It'll cost you twenty though.", "That'll be fifty caps.", "Thirty and it's yours.",
                     "I want forty for it.", "Make it twenty."):
            self.assertTrue(clerk_scene._PRICE_CUE_RE.search(text), text)

    def test_t10_sofias_counter_is_filed_against_the_players_offer(self):
        offer = {"act": "buy", "item": {"name": "father's pre-war multimeter"}, "other": "A", "amount": 10}
        out, report = _read(_narr(10, T10_NARR), line=_line(10, T10_LINE), ask=Answers(default="yes"), player_offers=[offer])
        mine = [p for p in out if p.get("by") == "player_offer"]
        self.assertEqual(len(mine), 1, report)
        self.assertEqual(mine[0]["counter"], 20)
        self.assertIn("cost you twenty", mine[0]["counter_evidence"])
        counters = [c for c in report["candidates"] if c.get("by") == "counter"]
        self.assertEqual([(c["unit_price"], c["owner"]["code"]) for c in counters], [(20, "A")])
        asked = [p for p in [a.get("reply") for a in report["asks"]]]
        self.assertTrue(asked)

    def test_t10_with_no_offer_on_record_the_quote_is_a_price_for_the_lines_thing(self):
        out, report = _read(_narr(10, T10_NARR), line=_line(10, T10_LINE), ask=Answers(default="yes"),
                            inventory=[{"code": "I5", "name": "rusty multimeter", "quantity": 1}])
        quoted = [p for p in out if p["kind"] == "offer" and p.get("by") == "price"]
        self.assertEqual(len(quoted), 1, report)
        self.assertEqual((quoted[0]["unit_price"], quoted[0]["owner"]["code"]), (20, "A"))
        self.assertIn("multimeter", quoted[0]["item"])

    def test_a_pronoun_carries_its_speaker_across_paragraphs(self):
        from app import clerk_scene

        body = _narr(10, T10_NARR)
        every = clerk_scene._sentences(body)
        at = next(i for i, u in enumerate(every) if "cost you twenty" in u[2])
        self.assertEqual(clerk_scene._speaker(every, at, body, PEOPLE)["code"], "A")


# ---------------------------------------------------------------------------
# F-AA: no article on a possessive name
# ---------------------------------------------------------------------------


class ArticleFree(unittest.TestCase):
    def test_the_and_a(self):
        from app import clerk_line

        self.assertEqual(clerk_line.the("father's pre-war multimeter"), "father's pre-war multimeter")
        self.assertEqual(clerk_line.the("Sofia's wrench"), "Sofia's wrench")
        self.assertEqual(clerk_line.the("my old coat"), "my old coat")
        self.assertEqual(clerk_line.the("knife"), "the knife")
        self.assertEqual(clerk_line.the("Excalibur"), "Excalibur")
        self.assertEqual(clerk_line.a("old radio"), "an old radio")
        self.assertEqual(clerk_line.a("father's pre-war multimeter"), "father's pre-war multimeter")

    def test_t08_the_done_line_has_no_the_before_the_fathers(self):
        from app import clerk_line

        request = {"who": "player", "act": "sell", "item": {"name": "father's pre-war multimeter", "code": "I4", "qty": 1},
                   "other": "A", "amount": 30, "source": "line", "evidence": "", "offer_id": 2}
        facts = {"other": {"kind": "npc", "code": "A", "name": "Sofia Osei"}, "item": {"name": "father's pre-war multimeter"}, "price": 30}
        line = clerk_line.line_for(request, {"ok": True, "reason": "clerk_ok", "facts": facts}, cset=_cset())
        self.assertIn("father's pre-war multimeter", line)
        self.assertNotIn("the father's", line)
        self.assertNotIn("a father's", line)
        refusal = clerk_line.line_for({**request, "act": "give"}, {"ok": False, "reason": "clerk_not_held", "facts": facts}, cset=_cset())
        self.assertNotIn("the father's", refusal)


# ---------------------------------------------------------------------------
# In the turn (on mode)
# ---------------------------------------------------------------------------


def _turn(narration: str, ops: list[dict], player: dict | None = None) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": dict(player or {}),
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
            self.ids: dict[str, int] = {}
            for code, name, role in (("A", "Sofia Osei", "tow truck driver"), ("B", "Pavel Garcia", "bartender")):
                cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES (?, ?, ?, ?)", (code, self.here, name, role))
                self.ids[code] = int(cur.lastrowid)
            conn.execute("INSERT INTO inventory (code, name, quantity) VALUES ('I4', ?, 1)", (FATHERS["name"],))
            clerk.set_npc_purse(conn, self.ids["A"], 2000)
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

    def _offers(self):
        with self.connect().closing() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM trade_offers ORDER BY id")]

    def _play(self, line: str, narration: str, ops: list[dict], player: dict | None = None) -> dict:
        from app import llm, world

        def gen(context, model_input):
            return _turn(narration, ops, player)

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


class CoinFindsInTheTurn(_DbCase):
    def test_t01_the_caps_are_the_places_coin_and_the_next_line_pockets_them(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing=T01_REPLY)
        trace = self._play(_line(1, T01_LINE), _narr(1, T01_NARR),
                           [{"name": "empty bottle caps", "quantity_delta": 1, "item_type": "misc"},
                            {"name": "rusty multimeter", "quantity_delta": 1, "item_type": "tool"}])
        filed = self._trace_notes(trace, "clerk_scene_filed")
        self.assertEqual(len(filed), 1, trace.get("engine"))
        held = self._holdings("place", self.here)
        self.assertEqual(held.get("rusted multimeter"), 1, held)
        self.assertEqual(held.get("tattered electronics books"), 1, held)
        self.assertGreaterEqual(held.get("bottle caps", 0), 2, held)
        count = held["bottle caps"]
        self.assertEqual(len(self._trace_notes(trace, "clerk_coin_find_rolled")), 1)
        skipped = sorted(n["item"] for n in self._trace_notes(trace, "clerk_find_filed"))
        self.assertEqual(skipped, ["empty bottle caps", "rusty multimeter"], trace.get("engine"))
        inv = self._inventory()
        self.assertEqual(inv, {FATHERS["name"]: 1}, inv)
        # The next line pockets the caps: to the purse, never an item.
        before = self._purse()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play("I pick up the caps.", "You scoop up the caps and pocket them.", [])
        on = self._trace_notes(trace, "clerk_on")
        self.assertEqual([v["reason"] for v in on[0]["verdicts"]], ["clerk_ok"], on)
        self.assertEqual(self._purse(), before + count)
        self.assertEqual(self._holdings("place", self.here).get("bottle caps", 0), 0)
        self.assertEqual(self._inventory(), {FATHERS["name"]: 1})


class UnknownStockInTheTurn(_DbCase):
    def test_t12_a_buy_from_a_seller_on_no_record_is_a_proposal_not_a_refusal(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        before = self._purse()
        trace = self._play(_line(12, T12_LINE), _narr(12, T12_NARR),
                           [{"name": "bottle of whiskey", "quantity_delta": 1, "item_type": "drink"}])
        self.assertEqual(self._trace_notes(trace, "clerk_not_held"), [])
        self.assertEqual(len(self._trace_notes(trace, "clerk_stock_unknown")), 1, trace.get("engine"))
        on = self._trace_notes(trace, "clerk_on")
        self.assertEqual([v["reason"] for v in on[0]["verdicts"]], ["clerk_stock_unknown"], on)
        self.assertEqual(on[0]["refused"], [])
        self.assertEqual(on[0]["done"], ["Juno offers Pavel Garcia [[B]] 15 bottle caps for a bottle of whiskey; the answer is Pavel Garcia's."])
        self.assertEqual(self._trace_notes(trace, "clerk_line_inserted"), [])
        self.assertNotIn("has no bottle of whiskey", self._last_narration())
        self.assertEqual(self._purse(), before)
        self.assertNotIn("bottle of whiskey", self._inventory())
        offers = [(o["kind"], o["item_name"], o["total_price"], o["status"], o["seller_npc_id"]) for o in self._offers()]
        self.assertEqual(offers, [("buy", "bottle of whiskey", 15, "offered", self.ids["B"])])
        # The draft's own grant waits for the deal: it never reaches the pack (asserted above).

    def test_a_seller_whose_stock_is_on_record_still_refuses_what_they_lack(self):
        from app import clerk, clerk_read, clerk_scene

        with self.connect().closing() as conn:
            clerk.hold(conn, "npc", self.ids["B"], "warm beer", 2, 1)
            conn.commit()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(_line(12, T12_LINE), _narr(12, T12_NARR), [])
        self.assertEqual(len(self._trace_notes(trace, "clerk_not_held")), 1, trace.get("engine"))
        self.assertEqual(self._trace_notes(trace, "clerk_stock_unknown"), [])
        self.assertEqual(self._trace_notes(trace, "clerk_on")[0]["refused"], ["Pavel Garcia has no bottle of whiskey to sell"])
        inserted = self._trace_notes(trace, "clerk_line_inserted")
        self.assertEqual(len(inserted), 1)
        self.assertIn("Pavel Garcia", inserted[0]["beat"])


class StockAskInTheTurn(_DbCase):
    def _after_t03(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing=T03_REPLY)
        self._play(_line(3, T03_LINE), _narr(3, T03_NARR), [])
        self.assertEqual(clerk_scene.ASK_OVERRIDE[0].list_prompts(), [], "a look around for a trader is no search")
        self.assertEqual(self._holdings("place", self.here), {})
        self.assertIn("wiring", self._last_narration())

    def test_t04_the_ask_says_wiring_and_a_no_keeps_the_refusal(self):
        from app import clerk_read, clerk_scene

        self._after_t03()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes", rules={"to sell here": "no"})
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(_line(4, T04_LINE), _draft(4, T04_NARR), [])
        asked = [p for p in clerk_read.ASK_OVERRIDE[0].prompts if "to sell here" in p]
        self.assertEqual(len(asked), 1, clerk_read.ASK_OVERRIDE[0].prompts)
        self.assertTrue(asked[0].endswith("\n\nDoes Sofia Osei have wiring to sell here? Answer yes or no."), asked[0])
        self.assertIn("circuitry, wiring, some pre-war gadgets", asked[0])
        not_shown = self._trace_notes(trace, "clerk_stock_not_shown")
        self.assertEqual(len(not_shown), 1)
        self.assertEqual(not_shown[0]["phrase"], "wiring")
        # Sofia's stock is on no record, but the scene was asked and said no: the refusal stands (F-W, not F-AG).
        self.assertEqual(len(self._trace_notes(trace, "clerk_not_held")), 1, trace.get("engine"))
        self.assertEqual(self._trace_notes(trace, "clerk_stock_unknown"), [])
        inserted = self._trace_notes(trace, "clerk_line_inserted")
        self.assertEqual(len(inserted), 1)
        self.assertIn("coil of wiring", inserted[0]["beat"])
        self.assertIn("coil of wiring", self._last_narration())

    def test_t05_the_engines_own_refusal_is_not_the_previous_scene(self):
        from app import clerk_read, clerk_scene

        self._after_t03()
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes", rules={"to sell here": "no"})
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        self._play(_line(4, T04_LINE), _draft(4, T04_NARR), [])
        stored = self._last_narration()
        self.assertIn("has no coil of wiring", stored, "the engine's line is in the stored scene")
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play("I offer @A twenty caps for the coil of wiring.", "Sofia Osei [[A]] weighs it up.", [])
        asked = [p for p in clerk_read.ASK_OVERRIDE[0].prompts if "to sell here" in p]
        self.assertEqual(len(asked), 1, clerk_read.ASK_OVERRIDE[0].prompts)
        self.assertNotIn("has no coil of wiring", asked[0])
        self.assertIn("over there on the left", asked[0])
        reconciled = self._trace_notes(trace, "clerk_stock_reconciled")
        self.assertEqual(len(reconciled), 1, trace.get("engine"))
        self.assertNotIn("has no coil of wiring", reconciled[0]["sentence"])
        self.assertEqual(self._trace_notes(trace, "clerk_not_held"), [])


class BuyingPriceInTheTurn(_DbCase):
    def setUp(self):
        super().setUp()
        with self.connect().closing() as conn:
            conn.execute("INSERT INTO inventory (code, name, quantity) VALUES ('I7', 'tattered electronics books', 1)")
            conn.commit()

    def _sell(self, line: str, narration: str) -> dict:
        from app import clerk_read, clerk_scene, trade

        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        with mock.patch.object(trade, "reference_price", return_value=800):
            return self._play(line, narration, [])

    def test_t14_fifty_against_a_reference_of_eight_hundred_is_under_the_buying_price_and_taken(self):
        before = self._purse()
        trace = self._sell(_line(14, T14_LINE), "Sofia Osei [[A]] takes the books and counts out the caps.")
        answered = self._trace_notes(trace, "clerk_offer_answered")
        self.assertEqual(len(answered), 1, trace.get("engine"))
        self.assertEqual((answered[0]["act"], answered[0]["stated"], answered[0]["asking"], answered[0]["basis"]),
                         ("sell", 50, 400, "reference"))
        self.assertEqual((answered[0]["answer"], answered[0]["price"], answered[0]["outcome"]), ("accepted", 50, "not_rolled"))
        self.assertEqual(self._purse(), before + 50)
        self.assertNotIn("tattered electronics books", self._inventory())

    def test_five_hundred_is_over_the_buying_price_and_rolls(self):
        before = self._purse()
        trace = self._sell("I offer to sell @A my tattered electronics books for 500 caps.",
                           "Sofia Osei [[A]] looks at the books and thinks.")
        answered = self._trace_notes(trace, "clerk_offer_answered")
        self.assertEqual(len(answered), 1, trace.get("engine"))
        self.assertEqual((answered[0]["stated"], answered[0]["asking"]), (500, 400))
        self.assertNotEqual((answered[0]["answer"], answered[0]["outcome"]), ("accepted", "not_rolled"))
        self.assertNotEqual(answered[0]["outcome"], "not_rolled")
        if answered[0]["answer"] == "accepted":
            self.assertLess(answered[0]["price"], 500)
        else:
            self.assertEqual(self._purse(), before)
            self.assertIn("tattered electronics books", self._inventory())

    def test_buying_price_is_half(self):
        from app import trade

        self.assertEqual(trade.buying_price(800), 400)
        self.assertEqual(trade.buying_price(1), 1)
        self.assertEqual(trade.buying_price(0), 1)


class FindsRehomed(_DbCase):
    def test_t01_finds_filed_before_the_move_go_with_the_player(self):
        from app import clerk, world

        with self.connect().closing() as conn:
            row = clerk.hold(conn, "place", self.here, "tattered electronics books", 1, 1)
            cur = conn.execute("INSERT INTO locations (code, name, parent_id) VALUES ('L88', 'Market Square', 0)")
            square = int(cur.lastrowid)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (square,))
            conn.commit()
            (moved, notes) = _recorded(lambda: world._clerk_rehome_finds(
                conn, {"find_ids": [int(row["id"])], "place_id": self.here}, self.here))
            self.assertEqual(moved, [int(row["id"])])
            self.assertEqual([n["place"] for n in notes if n.get("decision") == "clerk_finds_rehomed"], [square])
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (self.here,))
            conn.commit()
        self.assertEqual(self._holdings("place", square), {"tattered electronics books": 1})
        self.assertEqual(self._holdings("place", self.here), {})
        with self.connect().closing() as conn:
            self.assertEqual(world._clerk_rehome_finds(conn, {"find_ids": [1], "place_id": self.here}, self.here), [])


if __name__ == "__main__":
    unittest.main()
