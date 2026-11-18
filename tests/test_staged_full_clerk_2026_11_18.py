"""The Clerk, money and items, from the staged full run with AI_RPG_CLERK=on on Hermes 3 8B (2026-11-18,
docs/showcase/hermes-staged-full-clerk-on-findings-2026-11-18.md). The lines and scenes below are the recorded ones
(the stage traces: stage_factions/r3, stage_magic, stage_map/run1, stage_items/run1, stage_people/run2); the small
asks are mocked with the recorded replies where the trace has them, and an ask a fix newly makes is mocked and says so.

Fault 2  Factions T15 "I give @D two silver for the insult": the clerk refused a buy of "insult" (stock unknown), then
         the prose coin reader took 200 (offer_accepted). An insult is paid for, not bought (clerk_read._NOT_A_THING),
         and with the clerk on a coin form it refused or left to the other side keeps the older readers off
         (world._clerk_applied_summary coin_decided, the guards in apply_turn).
Fault 1  Factions T10 '"Five silver it is." I pay him five silver and take the knife': the accept bought the knife at
         500 and the bare pay took 500 again. One line is one transaction (clerk_read._one_transaction).
Fault 3  Map T10 "I pay @H three silver for the belt knife", magic T5 "Sell me a tin of boot wax ... Here are 20 copper
         for it", items T29 "I pay Hawise 100 copper for the jar of healing salve": coin with no item. A sum paid for a
         thing is a buy of it (clerk_read.candidates' pay branch, _referent's "sell me X"); a buy is both sides or none.
Fault 5  Stray words filed: people T1 "morning" (the player's own "is here this morning" read as a hand-over; and the
         items switch off must file nothing), items T49 "healing"/"empty" (the first word the op parser keeps of an unquoted name;
         now a describing word with no head noun, world._ITEM_QUALITY_WORDS),
         items T29 "pot"/"small pile" (the prose take reader beside a clerk form), items T1/T16/T30/T46 scenery filed on
         a look in the player's own pack, magic T8 "crossroads ain't" / "driving the bandits" as things for sale.
Fault 4  Things held out in prose never put on record: items T4 waterskin ("pulls out a worn leather waterskin. He holds
         it out to you."), items T11 dried herbs ('"Here then - take this bundle of dried herbs ..."'), factions T5
         sealed letter ("reaches for a sealed letter on her desk. Handing it to you, ..."); and a take from a person
         whose holding is not on record is reconciled from the previous scene like a take from the place.
Fault 6  Items T38 (a take from a person's holdings with no offer, clerk_ok) is theft, not built: no test here.

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full_clerk_2026_11_18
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

FACTIONS_T10_LINE = 'I say to @C, "Five silver it is." I pay him five silver and take the knife.'
FACTIONS_T10_NARR = ("“Five silver it is,” you say. You pay five silver to Sewal Yates [[C]] and receive the knife. The "
                     "transaction is done. Stepping out of Coldwell's Blacksmith [[L4]] into the morning light, you hold "
                     "the recently purchased blade in your hand.")
FACTIONS_T15_LINE = ('I lower my fists and step back. "Forgive me, Roger. That was a foul thing to do." I give @D two '
                     'silver for the insult.')
FACTIONS_T15_NARR = (
    'You lower your fists and step back. "Forgive me, Roger. That was a foul thing to do." You offer him two silver for '
    'the insult.\n\nRoger Sallow [[D]]\'s expression softens slightly at the apology, but he shakes his head. "No need for '
    'that," he says gruffly. "You\'re not the first traveler who came in swinging at dawn."\n\nHe pockets your silver and '
    'straightens up from where he was leaning against the wall of Moss\'s Guild Hall [[L3]]. "I told you the streets are '
    'dangerous this early," Roger reminds you. He glances around at the few early risers just starting to stir in '
    'Stookworth [[L2]].\n\n"Best mind your temper if you\'re going to make it through our frontier day," Roger advises. '
    '"Or maybe you\'d rather head back to town and take a more civilized route?"'
)
FACTIONS_T5_NARR = (
    'You approach Delia [[B]], the scribe at Moss\'s Guild Hall [[L3]]. Nothing here is a sealed letter. "I accept the '
    'job," you tell her with a nod.\n\nShe smiles and reaches for a sealed letter on her desk. Handing it to you, she '
    'says, "Then this is yours." You tuck the letter into your pack along with the other bits and bobs there: '
    'parchment, ledgers, ink and robes.\n\nDelia [[B]]\'s smile fades slightly as she hands over the first payment. "One '
    'gold," she reminds you in a neutral tone. You hand her the coin and step back from her desk, looking around for '
    'your next move.'
)
MAGIC_T5_LINE = ('I walk back to Tam Westcott at Mosswake Gate and say, "Sell me a tin of boot wax, cobbler. Here are 20 '
                 'copper for it." I count out 20 copper into his hand.')
MAGIC_T5_NARR = (
    'You walk back to Tam Westcott [[A]] at Mosswake Gate and say, "Sell me a tin of boot wax, cobbler. Here are 20 '
    'copper for it." You count out 20 copper into his hand.\n\nTam takes the coins and nods. "Aye, this\'ll do," he says, '
    'reaching under the counter. "Here you go then, one tin of our finest boot wax."\n\nHe hands over a small tin with a '
    'yellow label. "That should keep your boots supple in these dry months ahead."'
)
MAGIC_T8_LINE = 'I say to @C, "Five silver for driving the bandits off the crossroads is fair. I take the job."'
MAGIC_T8_NARR = (
    'You approach the unnamed guard on Hare Street. "Five silver for driving the bandits off the crossroads is fair. I '
    'take the job," you offer, your voice steady with determination.\n\nThe guard eyes you appraisingly. "Aye, you\'re '
    'no stranger to a bit of danger. But five silver? That\'s a hard bargain. The work at those crossroads ain\'t for '
    'the faint of heart."'
)
MAP_T10_LINE = "I pay @H three silver for the belt knife and take it."
MAP_T10_NARR = (
    "Rain pattered softly on the cobblestones as you entered Quarrel's Lodging House [[L3]], shaking off the droplets "
    "from your worn boots [[I1]]. Inside, the common room was warm and bustling with activity. An unnamed man stood "
    "behind the counter. You hand Man 1 [[H]] 3 silver.\n\n\"You're just in time for breakfast,\" he said with a smile. "
    "\"What can I get for you this morning?\"\n\nYou approached him, ready to negotiate for an item you had your eye on."
)
ITEMS_T4_NARR = (
    'You stand in the dim light of Mosswake Gate [[L1]], talking with Theobald Pollard [[D]]. He has a stern look but '
    'listens to your words.\n\n"Travellers like you help keep the roads safe," you say warmly, trying to put him at '
    'ease.\n\nHe nods curtly. "We all do what we can." His eyes linger on your worn tunic and breeches.\n\n"If you have an '
    'extra to spare..."\n\nPollard reaches into his saddlebags and pulls out a worn leather waterskin. He holds it out to '
    'you. "For the sake of the watch."'
)
ITEMS_T6_LINE = "I take the waterskin from Theobald's hand."
ITEMS_T11_NARR = (
    'You stand at the gate of Mosswake, a weary traveler in a city not yet awake. The guards are still settling their '
    'disputes from last night\'s watch, and the herbalist Hawise [[G]] is just opening her shop.\n\nThe gates loom '
    'overhead as you approach the guard standing sentry. "Can I help you?" he asks gruffly. You smile and ask him '
    'politely, "Do you have a bundle of dried herbs you could give me for the road?"\n\nThe guard frowns at you, then '
    'glances over at the small shop next to the gate.\n\nWith a nod of thanks, you turn from the guard and walk over to '
    'the little apothecary. A woman in her sixties is just unlocking the door, her gray hair tucked neatly under her '
    'cap. She looks up at you with a curious expression as you approach.\n\n"Good morning," she says warmly. "I\'m '
    'Hawise. Can I help you find something?"\n\nHawise [[G]] considers you for a moment, then smiles in return. "For you, '
    'my friend, I can part with some sage and thyme," she says with a chuckle. "I\'ll need to take payment though - I '
    'don\'t give away goods or services freely."\n\nYou reach into your pack and pull out two small silver coins.\n\n'
    'Hawise [[G]] takes the coins and weighs them in her palm for a moment, then smiles approvingly. "Very good," she '
    'says. "Here then - take this bundle of dried herbs to season your trail rations."'
)
ITEMS_T29_LINE = "I pay Hawise 100 copper for the jar of healing salve and take it."
ITEMS_T29_NARR = (
    'Behind it stands Hawise [[G]], an older woman whose graying hair is neatly hidden under her cap.\n\n"Hawise," you '
    'say, "I\'ll take that healing salve."\n\nHawise [[G]] eyes you appraisingly and nods. "Very well. It\'s worth 100 '
    'silver, but for a courier such as yourself I\'ll accept 100 coppers."\n\nYou pull out the small pile of coppers and '
    'place them on the counter. Hawise [[G]] takes them with a grunt, then reaches under the counter and retrieves a '
    'clay pot.\n\n"There you go," she says, handing it over to you.\n\nYou tuck the pot into your pouch and nod thanks. A '
    'young man leans against the wall nearby, watching the exchange with a curious eye.'
)
ITEMS_T30_LINE = "I check what is in my pack."
ITEMS_T30_NARR = (
    "You enter Hawise's Apothecary [[L3]], a shop smelling of dried herbs and spices. The shelves hold jars of powders, "
    "roots and liquids that promise healing or harm.\n\nAt the front desk sits an old, grey-haired herbalist in a white "
    "apron, sorting through small packets. She glances up at your arrival.\n\n\"Good morning,\" she says. \"What can I "
    "help you with today?\"\n\nThe warm light of early morning streams through the shop's front window, illuminating "
    "dusty shelves lined with ancient tomes and vials of bubbling liquids. On one shelf, a row of dried herbs hang from "
    "strings, their fragrant aromas filling the air.\n\nThe herbalist continues sorting her packets as you peruse the "
    "rows of goods in search of anything that might be useful or valuable. You check what is in your pack to see if "
    "there's anything you need or can discard to lighten its load for the journey ahead."
)
ITEMS_PACK_LINES = (
    "I check what I am carrying: I open my pack and look over everything I have on me.",  # T1
    "I look through my inventory and count what I carry.",  # T16
    ITEMS_T30_LINE,  # T30
    "I open my pack and list every item I am carrying.",  # T46
)
ITEMS_T49_DSL = ("===NAR===\nAgnes [[C]] gestures to her men. One steps forward and takes the empty jar from you.\n"
                 "===OPS===\nGRANT: healing salve\nTAKE: empty jar\nGOLD: 0")  # the recorded op lines
PEOPLE_T1_LINE = 'I look around the gate and ask aloud, "Who else is here this morning?"'
PEOPLE_T1_NARR = (
    'You look around the gate and call out, "Who else is here this morning?"\n\nOswin Bexley [[A]] frowns at you as he '
    'stamps a foot on the ground. "I am here, Ashbound. Who else should be about my business at this hour? This is no '
    'time for idle chatter."\n\nThe other bailiff, Aldwyn [[B]], nods curtly from his spot at the gate\'s far side. He '
    'doesn\'t look up or away from his work.\n\nThree travelers stand to the side of the gate, waiting with packs and '
    'bundles. They glance over but say nothing. One, a shingler by their tools, smokes a pipe and seems lost in '
    'thought.\n\nThe guard captain, Warden Thistle [[D]], is not here yet. The gates will open when he arrives.'
)

PURSE = 120000  # 12 gold, the run's starting purse
PEOPLE = [
    ("A", "Tam Westcott", "cobbler"), ("B", "Delia", "scribe"), ("C", "Sewal Yates", "blacksmith"),
    ("D", "Roger Sallow", "bailiff"), ("G", "Hawise", "herbalist"), ("H", "Man 1", "innkeeper"),
    ("P", "Theobald Pollard", "gate guard"),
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
    """A fake small ask: the reply for a phase from ``rules`` (the recorded reply), else ``default``."""

    def __init__(self, default: str = "yes", rules: dict[str, str] | None = None):
        self.default = default
        self.rules = dict(rules or {})
        self.phases: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.phases.append(phase)
        return self.rules.get(phase, self.default)


def _draft(narration: str, ops: list[dict] | None = None) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": {},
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


class Fault2InsultIsPaidNotBought(unittest.TestCase):
    def test_factions_t15_is_a_payment_of_two_silver_to_roger(self):
        from app import clerk_read

        found = clerk_read.candidates(FACTIONS_T15_LINE, inventory_rows=[], people_here=_people(), cset=_cset())
        self.assertEqual(_shape(found), [("pay", None, "D", 200)])

    def test_a_refused_coin_form_is_decided(self):
        from app import world

        pack = {"mode": "on", "requests": [{"act": "buy", "item": {"name": "tin of boot wax"}, "other": "A", "amount": 20}],
                "verdicts": [{"ok": False, "reason": "clerk_stock_unknown"}], "applied": [],
                "candidates": [{"act": "buy", "item": {"name": "tin of boot wax"}}]}
        done = world._clerk_applied_summary(pack)
        self.assertFalse(done["coin_acts"])
        self.assertTrue(done["coin_decided"])
        self.assertEqual(done["decided_items"], ["tin of boot wax"])
        self.assertEqual(done["refused"], ["clerk_stock_unknown"])
        # A pay the ask dropped is still the clerk's to settle: nothing reads the coin again.
        self.assertTrue(world._clerk_applied_summary({"candidates": [{"act": "pay"}]})["coin_decided"])
        self.assertFalse(world._clerk_applied_summary({"candidates": [{"act": "take"}]})["coin_decided"])


class Fault1OneLineOneTransaction(unittest.TestCase):
    def _offer(self) -> dict:
        return {"id": 1, "status": "offered", "kind": "buy", "item_name": "knife", "quantity": 1, "unit_price": 500,
                "total_price": 500, "seller_code": "C", "seller_name": "Sewal Yates"}

    def test_factions_t10_is_one_buy_of_the_knife(self):
        from app import clerk_read

        # The recorded replies: "Yes, the player buys a knife from ..." and "Yes, the player pays Sewal Yates".
        report: dict = {}
        out = clerk_read.requests_from_line(FACTIONS_T10_LINE, inventory_rows=[], people_here=_people(), purse_units=PURSE,
                                            cset=_cset(), ask=Answers("Yes"), report=report, open_offers=[self._offer()])
        self.assertEqual(_shape(out), [("buy", "knife", "C", 500)], report)
        self.assertEqual(out[0]["offer_id"], 1)
        self.assertTrue(any("one transaction" in d.get("why", "") for d in report["dropped"]), report["dropped"])

    def test_a_tip_of_another_sum_stands(self):
        from app import clerk_read

        found = clerk_read._one_transaction(
            [{"act": "buy", "item": {"name": "knife"}, "other": "C", "amount": 500},
             {"act": "pay", "item": None, "other": "C", "amount": 20}], {})
        self.assertEqual([f["act"] for f in found], ["buy", "pay"])


class Fault3SumForAThingIsABuy(unittest.TestCase):
    def test_map_t10_the_belt_knife(self):
        from app import clerk_read

        found = clerk_read.candidates(MAP_T10_LINE, inventory_rows=[], people_here=_people(), cset=_cset())
        self.assertEqual(_shape(found), [("buy", "belt knife", "H", 300)])

    def test_items_t29_the_jar_of_healing_salve(self):
        from app import clerk_read

        found = clerk_read.candidates(ITEMS_T29_LINE, inventory_rows=[], people_here=_people(), cset=_cset())
        self.assertEqual(_shape(found), [("buy", "jar of healing salve", "G", 100)])

    def test_magic_t5_the_tin_of_boot_wax_the_line_asked_for(self):
        from app import clerk_read

        found = clerk_read.candidates(MAGIC_T5_LINE, inventory_rows=[], people_here=_people(), cset=_cset())
        self.assertEqual(_shape(found), [("buy", "tin of boot wax", "A", 20)])

    def test_a_debt_or_a_service_stays_a_payment(self):
        from app import clerk_read

        for line in ("I pay @D two silver for the room.", "I pay @D two silver for his trouble.",
                     "I pay @D two silver for the insult."):
            found = clerk_read.candidates(line, inventory_rows=[], people_here=_people(), cset=_cset())
            self.assertEqual(_shape(found), [("pay", None, "D", 200)], line)


class Fault5StrayWords(unittest.TestCase):
    def test_people_t1_the_players_own_here_this_morning_is_no_hand_over(self):
        from app import clerk_scene

        every = clerk_scene._sentences(PEOPLE_T1_NARR)
        self.assertEqual(clerk_scene._handed_candidates(every, PEOPLE_T1_NARR, _people(), [], _cset()), [])
        self.assertFalse(clerk_scene._is_thing("morning", _cset(), []))
        # The hand-over "here" still reads: a person's own "Here, take this lantern."
        text = 'Oswin Bexley [[A]] nods. "Here, take this lantern for the road."'
        found = clerk_scene._handed_candidates(clerk_scene._sentences(text), text, _people("A"), [], _cset())
        self.assertEqual([c["item"] for c in found], ["lantern"])

    def test_items_t49_the_cut_describing_word_is_no_thing(self):
        # The op parser keeps an unquoted name's first word on purpose (cheat100 T87, sonnet100 T14: reading the
        # whole name re-grants things already held); the describing word it leaves is dropped by the name check,
        # as "fine" and "brass" are.
        from app import turn_dsl, world

        out = turn_dsl.parse_dsl_turn(ITEMS_T49_DSL, "")
        self.assertEqual([c["name"] for c in out["inventory_changes"]], ["healing", "empty"])
        for name in ("healing", "empty"):
            self.assertEqual((world._not_a_thing_name(name) or {}).get("decision"), "item_phrase_no_head_noun", name)
        for name in ("healing salve", "empty jar", "small knife"):
            self.assertIsNone(world._not_a_thing_name(name), name)

    def test_items_a_look_in_the_players_own_pack_is_no_search(self):
        from app import clerk_scene

        for line in ITEMS_PACK_LINES:
            self.assertTrue(clerk_scene.is_own_gear_check(line), line)
            self.assertFalse(clerk_scene.is_search_line(line), line)
        for line in ("I search the room and my pack.", "I search the market square for anything useful lying around."):
            self.assertTrue(clerk_scene.is_search_line(line), line)
        self.assertFalse(clerk_scene.is_own_gear_check("I pick up the coin and put it in my pack."))
        # T30: the find ask said "Yes, the text mentions 'At the front desk'"; the cue now never reaches it.
        report: dict = {}
        found = clerk_scene.proposals_from_scene(ITEMS_T30_NARR, player_name="Ashbound", inventory_rows=[],
                                                 people_here=_people("G"), place={"id": 3, "code": "L3", "name": "Apothecary"},
                                                 cset=_cset(), ask=Answers("Yes, the text mentions \"At the front desk\""),
                                                 report=report, player_line=ITEMS_T30_LINE)
        self.assertEqual([p for p in found if p.get("kind") == "holding"], [], report)

    def test_magic_t8_neither_the_job_nor_a_contraction_is_for_sale(self):
        from app import clerk_read, clerk_scene

        self.assertTrue(clerk_scene.is_junk("crossroads ain't"))
        self.assertFalse(clerk_read._is_thing("driving the bandits", _cset()))
        self.assertTrue(clerk_read._is_thing("riding boots", _cset()))
        every = clerk_scene._sentences(MAGIC_T8_NARR)
        self.assertEqual(clerk_scene._offer_candidates(every, MAGIC_T8_NARR, _people("C"), [], _cset(), []), [])


class Fault4HeldOutIsOnRecord(unittest.TestCase):
    def _handed(self, narration: str, codes: tuple[str, ...]) -> list[tuple]:
        from app import clerk_scene

        every = clerk_scene._sentences(narration)
        return [(c["item"], c["owner"]["code"]) for c in clerk_scene._handed_candidates(every, narration, _people(*codes), [], _cset())]

    def test_items_t4_the_waterskin_held_out_as_it(self):
        self.assertEqual(self._handed(ITEMS_T4_NARR.replace("[[D]]", "[[P]]"), ("P",)), [("worn leather waterskin", "P")])

    def test_items_t11_the_herbs_in_her_own_here_take(self):
        self.assertEqual(self._handed(ITEMS_T11_NARR, ("G",)), [("bundle of dried herbs", "G")])

    def test_factions_t5_the_sealed_letter_handed_as_it(self):
        self.assertEqual(self._handed(FACTIONS_T5_NARR, ("B",)), [("sealed letter", "B")])

    def test_the_players_own_hand_over_is_not_a_gift(self):
        text = "You pull out a worn leather waterskin. You hold it out to Delia [[B]]."
        self.assertEqual(self._handed(text, ("B",)), [])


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
        people = [{"code": c, "name": n, "id": self.ids[c]} for c, n, _r in PEOPLE]
        self.context = {"player": {"public_name": "Ashbound", "name": "Ashbound"}, "npcs": people, "skills": [],
                        "settings": {"playthrough_options": {"dice_checks_enabled": False}}}

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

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

    def _purse(self) -> int:
        from app import purse

        with self.connect().closing() as conn:
            return purse.purse_units(conn)

    def _npc_purse(self, code: str) -> int:
        with self.connect().closing() as conn:
            return int(conn.execute("SELECT purse_units FROM npcs WHERE id = ?", (self.ids[code],)).fetchone()[0])

    def _inventory(self) -> dict[str, int]:
        with self.connect().closing() as conn:
            return {r["name"]: int(r["quantity"]) for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}

    def _offers(self) -> list[str]:
        with self.connect().closing() as conn:
            return [str(r["item_name"]) for r in conn.execute("SELECT item_name FROM trade_offers")]


class Fault2InTheTurn(_DbCase):
    def test_factions_t15_two_silver_once_and_no_offer_for_an_insult(self):
        trace = self._play(FACTIONS_T15_LINE, FACTIONS_T15_NARR)
        self.assertEqual(self._purse(), PURSE - 200)
        self.assertEqual(self._npc_purse("D"), 1000 + 200)
        self.assertNotIn("insult", " ".join(self._offers()))
        self.assertTrue(self._notes(trace, "clerk_already_applied"))

    def test_a_refused_buy_moves_no_coin_from_the_prose(self):
        # Magic T5's scene ("You count out 20 copper into his hand. Tam takes the coins") with Tam's stock on no
        # record: the clerk leaves the answer to Tam (stock unknown), so neither side moves; the prose coin reader
        # (prose_paid in the run) stays off.
        trace = self._play(MAGIC_T5_LINE, MAGIC_T5_NARR)
        self.assertEqual(self._purse(), PURSE)
        self.assertNotIn("tin of boot wax", self._inventory())
        decided = [n for n in self._notes(trace, "clerk_already_decided") if n.get("reader") == "_settle_stated_gold"]
        self.assertTrue(decided, [n.get("decision") for n in ((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []])


class Fault1InTheTurn(_DbCase):
    def test_factions_t10_the_knife_at_five_silver_once(self):
        from app import currency, trade

        with self.connect().closing() as conn:
            trade.open_offer(conn, trade.make_offer(kind="buy", item_name="knife", quantity=1, unit_price=500,
                                                    cset=currency.active_set(conn), seller_npc_id=self.ids["C"],
                                                    location_id=self.here, turn=9))
            conn.commit()
        self._play(FACTIONS_T10_LINE, FACTIONS_T10_NARR, [{"name": "knife", "quantity_delta": 1}])
        self.assertEqual(self._purse(), PURSE - 500)
        self.assertEqual(self._inventory().get("knife"), 1)
        self.assertEqual(self._npc_purse("C"), 1000 + 500)


class Fault3InTheTurn(_DbCase):
    def test_map_t10_no_coin_without_the_belt_knife(self):
        self._play(MAP_T10_LINE, MAP_T10_NARR)
        purse_now, inventory = self._purse(), self._inventory()
        # Atomic: both sides or neither.
        self.assertIn((purse_now, "belt knife" in inventory), {(PURSE, False), (PURSE - 300, True)})


class Fault5InTheTurn(_DbCase):
    def test_items_t29_no_pot_and_no_small_pile_beside_the_clerks_buy(self):
        # The run's pay ask said "No, the player pays Hawise ..."; the line is now a buy, its ask mocked "Yes".
        trace = self._play(ITEMS_T29_LINE, ITEMS_T29_NARR)
        inventory = self._inventory()
        self.assertNotIn("pot", " ".join(inventory))
        self.assertNotIn("small pile", inventory)
        self.assertTrue([n for n in self._notes(trace, "clerk_already_decided") if n.get("reader") == "_grant_shown_takes"])
        self.assertIn((self._purse(), "jar of healing salve" in inventory), {(PURSE, False), (PURSE - 100, True)})

    def test_items_switched_off_the_scene_reader_files_nothing(self):
        from app import world

        # The recorded handed ask said "Yes, the text mentions 'this morning'".
        from app import clerk_scene

        clerk_scene.ASK_OVERRIDE[0] = Answers("Yes, the text mentions \"this morning\"")
        with self.connect().closing() as conn, \
                mock.patch.object(world, "_play_system_enabled", side_effect=lambda c, key, default=True: key != "items_enabled"):
            from app import turn_ledger

            notes: list[dict] = []

            @turn_ledger.recorded("test")
            def go():
                out = world._clerk_scene_read(conn, {"_clerk": {}}, PEOPLE_T1_NARR,PEOPLE_T1_LINE, "player")
                notes.extend(turn_ledger.current().notes)
                return out

            self.assertIsNone(go())
        self.assertIn("clerk_scene_items_off", [n.get("decision") for n in notes])
        with self.connect().closing() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM holdings").fetchone()[0], 0)


class Fault4InTheTurn(_DbCase):
    def test_items_t6_the_take_from_theobald_is_reconciled_from_the_scene_before(self):
        from app import clerk, world

        # The recorded clerk_take reply: "Yes, the player takes the waterskin". The reconcile ask (clerk_take_shown)
        # is new for a take from a person: mocked "Yes".
        context = {**self.context, "last_narration": ITEMS_T4_NARR.replace("[[D]]", "[[P]]")}
        pack = world._clerk_requests_for_line(ITEMS_T6_LINE, context, [], []) or {}
        self.assertEqual([v.get("reason") for v in pack.get("verdicts") or []], ["clerk_ok"], pack)
        self.assertIn("clerk_take_shown", self.ask.phases)
        self.assertEqual(self._inventory().get("waterskin"), 1)
        with self.connect().closing() as conn:
            self.assertEqual([h["item_name"] for h in clerk.holdings_of(conn, "npc", self.ids["P"])], [])

    def test_a_take_of_something_never_shown_is_still_refused(self):
        from app import world

        context = {**self.context, "last_narration": "Theobald Pollard [[P]] nods at you."}
        pack = world._clerk_requests_for_line(ITEMS_T6_LINE, context, [], []) or {}
        self.assertEqual([v.get("reason") for v in pack.get("verdicts") or []], ["clerk_not_held"], pack)
        self.assertNotIn("waterskin", self._inventory())


if __name__ == "__main__":
    unittest.main()
