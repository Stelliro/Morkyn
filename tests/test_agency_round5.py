"""Agency leftovers, round 5 (#29, #30), on the real strings of the integ-r4 replay and cc87dd29.

1. A quote that goes takes its own tag (#29): integ-r4 T2 shipped the bare
   tag 'Wyatt [[C]] asks, not looking up from his work.' after the speech
   memory dropped '"What brings you here, traveler?"' (Vasilis's T1 line,
   word for word). speech_units now keeps a quotation with its own tag, and a
   dropper that cannot tell a tag from a new sentence keeps the line.
2. A decision the narrator gives the player (#30): integ-r4 T2 'You decide you
   need some bandages to patch up that nasty cut on your arm.' on 'i buy some
   bandages from Dr. Vasilis for 2 gold'. The decision rule missed the left-out
   "that"; the act the player chose stays told.
3. Quiet acts of the dead (live eval 2026-10-24: interpreter_hold_which said
   "No." to "Beth frowns", "She crosses her arms", "Dr. Beth leans back"): the
   dead person as the subject of the main verb is put to the measured "does the
   sentence say that <Name> is dead?" ask; a "no" cuts.

Mocks are yes-biased, no-biased and the replies Hermes 3 8B gave live.

Run:  cd tests && python -m unittest test_agency_round5
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-agency5-test-"))
os.environ.update({
    "AI_RPG_DB": str(_TMP / "world.db"),
    "AI_RPG_MODEL_TRACE_DIR": str(_TMP / "traces"),
    "AI_RPG_HISTORY_SUMMARY": str(_TMP / "history.jsonl"),
})

from app import interpreter as I  # noqa: E402
from app import llm, narration_pipeline as N, player_agency  # noqa: E402

# --- integ-r4 trace 000003 (harness T2): the speech memory and the prose ----
PLAYER_T2 = "i buy some bandages from Dr. Vasilis for 2 gold"
SPEECH_MEMORY = {
    "recent": [
        {"code": "", "line": "Dr. Vasilis - Healing for a Price.",
         "unit": "You enter the clinic, a small stone building with a sign out front that reads \"Dr. Vasilis - Healing for a Price.\""},
        {"code": "B", "line": "Another adventurer in need of healing,",
         "unit": "\"Another adventurer in need of healing,\" Dr. Vasilis [[B]] says with a sigh."},
        {"code": "B", "line": "I can't say I'm surprised. The price of survival these days is steep.",
         "unit": "\"I can't say I'm surprised. The price of survival these days is steep.\""},
        {"code": "B", "line": "What brings you here, traveler?", "unit": "\"What brings you here, traveler?\" he asks."},
    ],
    "knows_name": [],
    "people": [{"code": "B", "name": "Vasilis", "here": True}, {"code": "C", "name": "Wyatt", "here": True}],
    "player_names": ["Will Tanaka", "Tanaka", "Will"],
    "previous_player_line": "I go into the clinic.",
}
LAST_NARRATION = (
    "You enter the clinic, a small stone building with a sign out front that reads \"Dr. Vasilis - Healing for a Price.\" "
    "The air inside is sterile, with the sharp scent of disinfectant. Behind the counter sits Dr. Vasilis [[B]], a "
    "middle-aged man with graying hair. He looks up at you wearily as you approach.\n\n"
    "\"Another adventurer in need of healing,\" Dr. Vasilis [[B]] says with a sigh. \"I can't say I'm surprised. The "
    "price of survival these days is steep.\"\n\n"
    "\"What brings you here, traveler?\" he asks."
)
# The T2 prose as it stood when the speech memory ran (after the overreach pass).
T2_BEFORE_MEMORY = (
    "You see a grizzled doctor, Wyatt [[C]], tending to a wound. Beside him is a passerby named Vasilis [[B]], who looks "
    "up at your approach. Wyatt [[C]] glances over as you set down your small shoulder bag.\n\n"
    "\"Another adventurer in need of healing,\" Vasilis [[B]] notes dryly. \"I can't say I'm surprised. The price of "
    "survival these days is steep.\"\n\n"
    "\"What brings you here, traveler?\" Wyatt [[C]] asks, not looking up from his work.\n\n"
    "\"I'll take some bandages, please,\" you tell Vasilis [[B]].\n\n"
    "Wyatt [[C]] nods, \"Alright then. Two gold it is.\" He grabs a roll of bandages from a cabinet and sets them on the "
    "counter. You hand over the coins and take the bandages, wrapping them carefully around your wound as the doctor "
    "watches.\n\n"
    "\"Take care out there,\" Wyatt [[C]] says with a hint of a frown. \"You've got fresh wounds, but you'll live. For now.\"\n\n"
    "The streets bustle with activity even at this early hour."
)
BARE_TAG = "Wyatt [[C]] asks, not looking up from his work."
# The draft's own fourth paragraph (draft_dsl raw_content, trace 000003).
T2_DECISION_PARA = (
    "You decide you need some bandages to patch up that nasty cut on your arm. \"I'll take some bandages, please,\" "
    "you tell Vasilis [[B]]."
)
T2_DECISION = "You decide you need some bandages to patch up that nasty cut on your arm."


class TestAQuoteTakesItsTag(unittest.TestCase):
    def _memory(self, text: str) -> dict:
        context = {"speech_memory": SPEECH_MEMORY, "last_narration": LAST_NARRATION}
        return llm._apply_speech_memory({"narration": text}, context, PLAYER_T2, "test", [])

    def test_integ_r4_t2_the_repeated_line_goes_with_its_tag(self):
        out = self._memory(T2_BEFORE_MEMORY)
        self.assertNotIn("What brings you here, traveler?", out["narration"])
        self.assertNotIn(BARE_TAG, out["narration"])
        self.assertNotIn("asks, not looking up", out["narration"])
        # Everything new stays: the purchase, Wyatt's own lines.
        self.assertIn("\"I'll take some bandages, please,\" you tell Vasilis [[B]].", out["narration"])
        self.assertIn("\"Take care out there,\" Wyatt [[C]] says", out["narration"])
        self.assertIn(
            "\"What brings you here, traveler?\" Wyatt [[C]] asks, not looking up from his work.",
            out.get("_speech_said_before") or [],
        )

    def test_the_unit_holds_the_quote_and_its_tag(self):
        self.assertEqual(N.speech_units('"What brings you here, traveler?" ' + BARE_TAG),
                         ['"What brings you here, traveler?" ' + BARE_TAG])
        self.assertEqual(N.speech_units('"Back so soon?" Dr. Beth [[B]] asks.'), ['"Back so soon?" Dr. Beth [[B]] asks.'])
        self.assertEqual(N.speech_units('"Fine." She nods.'), ['"Fine." She nods.'])

    def test_the_tag_names_who_said_the_line(self):
        # On main before the port the quote stood alone and went to the last
        # person named (Vasilis): the speech memory filed Wyatt's line as hers.
        from app.conversation import spoken_lines

        rows = [{"code": "B", "name": "Vasilis", "aliases": []}, {"code": "C", "name": "Wyatt", "aliases": []}]
        text = 'Vasilis [[B]] looks up at your approach. "What brings you here, traveler?" ' + BARE_TAG
        lines = spoken_lines(text, rows, "i walk in")
        self.assertEqual([(r["code"], r["line"]) for r in lines], [("C", "What brings you here, traveler?")])

    def test_reverse_a_new_sentence_after_a_quote_is_its_own_unit(self):
        # A verb with something after it is a sentence of its own.
        self.assertEqual(N.speech_units('"Help!" Wyatt runs to the door.'), ['"Help!"', "Wyatt runs to the door."])
        self.assertEqual(N.speech_units('"Fine." Wyatt says nothing more.'), ['"Fine."', "Wyatt says nothing more."])
        # A quote that already has a tag keeps it, and the next sentence is not joined to it.
        self.assertEqual(N.speech_units('She says, "Fine." Wyatt nods.'), ['She says, "Fine."', "Wyatt nods."])
        # The player's own "You" after a quote is not read as an NPC tag here.
        self.assertEqual(N.speech_units('"Go." You nod.'), ['"Go."', "You nod."])

    def test_when_the_tag_cannot_be_told_from_a_sentence_the_line_stays(self):
        # 'Wyatt asks from the doorway.' may be the tag: the repeat is kept, never left bare.
        text = '"What brings you here, traveler?"\n\nWyatt [[C]] asks from the doorway.'
        same_block = '"What brings you here, traveler?" Wyatt [[C]] asks from the doorway.'
        kept, dropped = N.drop_speech_said_before([same_block], ["What brings you here, traveler?"])
        self.assertEqual(kept, [same_block])
        self.assertEqual(dropped, [])
        # Reverse: a line ending on a full stop is finished; its repeat goes and the new sentence stays.
        ended = '"What brings you here, traveler." Wyatt [[C]] turns back to his work.'
        kept, dropped = N.drop_speech_said_before([ended], ["What brings you here, traveler."])
        self.assertEqual(kept, ["Wyatt [[C]] turns back to his work."])
        # Reverse: a sentence with an object of its own is no tag, so the repeat still goes
        # (integ-r3 T3 shape: '"You almost hit me ...!" He looks you over, checking for injuries.').
        shot = '"You almost hit me with that shot!" He looks you over, checking for injuries.'
        kept, dropped = N.drop_speech_said_before([shot], ["You almost hit me with that shot!"])
        self.assertEqual(kept, ["He looks you over, checking for injuries."])
        # An uncoded capital word is not a speaker either ('With surprising speed ...').
        self.assertFalse(N.tag_follows(['"Is this a job interview?"', "With surprising speed, she rises."], 0))
        # Different blocks are never joined.
        self.assertEqual(N.speech_units(text), ['"What brings you here, traveler?"', "Wyatt [[C]] asks from the doorway."])

    def test_a_retold_line_takes_its_tag_or_stays(self):
        class Yes:
            def retells(self, a, b):
                return True

        earlier = "Wyatt [[C]] looks up from the cot. \"What brings you here, traveler?\" he asks, wiping his hands."
        later = "\"What brings you here, traveler?\" Wyatt [[C]] asks from the cot, wiping his hands slowly."
        out, dropped = player_agency.drop_retold_paragraphs([earlier, later], Yes())
        for paragraph in out:
            self.assertFalse(re.match(r"^Wyatt \[\[C\]\] asks", paragraph.strip()), out)
        # Reverse: a plain retold sentence with no quote still goes.
        earlier2 = "Wyatt [[C]] wipes his hands on a rag and sets the scalpel down on the tray beside the cot."
        later2 = "Wyatt [[C]] wipes his hands on a rag and sets the scalpel down on the tray. The lamp gutters."
        out2, dropped2 = player_agency.drop_retold_paragraphs([earlier2, later2], Yes())
        self.assertTrue(dropped2)
        self.assertIn("The lamp gutters.", out2[1])


class TestTheNarratorDoesNotDecideForThePlayer(unittest.TestCase):
    def test_integ_r4_t2_the_decision_goes_and_the_purchase_stays(self):
        text = (
            "You see a grizzled doctor, Wyatt [[C]], tending to a wound. Beside him is a passerby named Vasilis [[B]].\n\n"
            + T2_DECISION_PARA
            + "\n\nWyatt [[C]] nods, \"Alright then. Two gold it is.\" He grabs a roll of bandages from a cabinet and sets "
            "them on the counter. You hand over the coins and take the bandages."
        )
        kept, dropped = llm.drop_invented_player_acts_text(text, PLAYER_T2)
        self.assertNotIn("You decide", kept)
        self.assertNotIn("nasty cut", kept)
        self.assertEqual(dropped, [T2_DECISION])
        self.assertIn("\"I'll take some bandages, please,\" you tell Vasilis [[B]].", kept)
        self.assertIn("You hand over the coins and take the bandages.", kept)

    def test_the_rule_reads_the_left_out_that(self):
        self.assertTrue(llm._decided_for_player(T2_DECISION, PLAYER_T2))
        self.assertTrue(llm._decided_for_player("You decide you have had enough of this town.", PLAYER_T2))
        self.assertTrue(llm._decided_for_player("You pause, then decide you will stay.", PLAYER_T2))
        # Reverse: the player's own choice told back is theirs.
        self.assertFalse(llm._decided_for_player("You decide to buy some bandages from Vasilis.", PLAYER_T2))
        # Someone else deciding is not the player.
        self.assertFalse(llm._decided_for_player("Wyatt decides you need a bandage.", PLAYER_T2))

    def test_reverse_what_the_players_own_look_found_is_no_decision(self):
        # Round-5 skeptic probes: only "decide" reads a clause with no "that",
        # and only a "you" clause; the rest is what the player's act found.
        fill = "The clinic is quiet and the shelves are bare, dust thick on every jar and bottle in the place. "
        for line, sentence in (
            ("i examine the lock", "You determine it was forced open recently, the scratches still bright."),
            ("i look at the body", "You determine it has been dead for hours."),
            ("i search the room", "You decide there is nothing more to find here."),
            ("i wait for dawn", "You decide it's best to wait until morning."),
        ):
            kept, dropped = llm.drop_invented_player_acts_text(fill + sentence, line)
            self.assertEqual(dropped, [], sentence)
            self.assertIn(sentence, kept)

    def test_never_the_only_place_the_chosen_act_is_told(self):
        only = (
            "Wyatt [[C]] glances over as you set down your small shoulder bag. The clinic smells of carbolic and old "
            "blood, and a radio hisses somewhere behind the curtain.\n\n" + T2_DECISION + "\n\n"
            "\"Take care out there,\" Wyatt [[C]] says with a hint of a frown."
        )
        kept, dropped = llm.drop_invented_player_acts_text(only, PLAYER_T2)
        self.assertEqual(kept, only)
        self.assertEqual(dropped, [])
        # Reverse: a wholly invented decision goes whatever else is told.
        invented = (
            "The clinic is quiet and the shelves are bare, dust thick on every jar and bottle in the place. "
            "You decide you have had enough of this town."
        )
        kept, dropped = llm.drop_invented_player_acts_text(invented, PLAYER_T2)
        self.assertEqual(dropped, ["You decide you have had enough of this town."])


# The draft's own narration (integ-r4 trace 000003, draft_dsl raw_content, names coded).
T2_DRAFT = (
    "You step up to the clinic counter and see a grizzled doctor, Wyatt [[C]], tending to a wound. Beside him is a "
    "passerby named Vasilis [[B]], who looks up at your approach. Wyatt [[C]] glances over as you set down your small "
    "shoulder bag.\n\n"
    "\"Another adventurer in need of healing,\" Vasilis [[B]] notes dryly. \"I can't say I'm surprised. The price of "
    "survival these days is steep.\"\n\n"
    "\"What brings you here, traveler?\" Wyatt [[C]] asks, not looking up from his work.\n\n"
    "You decide you need some bandages to patch up that nasty cut on your arm. \"I'll take some bandages, please,\" "
    "you tell Vasilis [[B]]. \"Two gold should cover it.\"\n\n"
    "Wyatt [[C]] nods, \"Alright then. Two gold it is.\" He grabs a roll of bandages from a cabinet and sets them on the "
    "counter. You hand over the coins and take the bandages, wrapping them carefully around your wound as the doctor "
    "watches.\n\n"
    "\"Take care out there,\" Wyatt [[C]] says with a hint of a frown. \"You've got fresh wounds, but you'll live. For "
    "now.\"\n\n"
    "You nod in thanks and step back from the counter, readying your armor as you leave the clinic. The streets bustle "
    "with activity even at this early hour."
)


def _asks(replies):
    asked = []

    def chat(system, user, phase):
        asked.append(phase)
        return replies.get(phase[len("agency_ask_"):], replies.get("*", ""))

    return player_agency.AgencyAsks(chat), asked


class TestTheReplyCutKeepsThePlayersAct(unittest.TestCase):
    """Round-5 skeptic: the dropped T2 decision fed reply_to_dropped_act_cut, and one Hermes "Yes" ended the scene
    after paragraph 1, so the purchase the player typed was never told."""

    def _run(self, replies, context=None):
        # The trace's own speech memory: "What brings you here, traveler?" was said in T1.
        context = {"speech_memory": SPEECH_MEMORY} if context is None else context
        asks, asked = _asks(replies)
        trace: list = []
        turn = llm._drop_player_overreach({"narration": T2_DRAFT, "turn_summary": "x"}, PLAYER_T2, "x", trace, context,
                                          asks=asks)
        return turn, asked, [t.get("event") for t in trace]

    def test_the_decision_alone_sets_off_no_scene_cut(self):
        # The scene cut at a line put to the player (#75) reads each sentence's family: the retold decision is
        # dropped as a sentence but is never a trigger (as one, it could end T2 at Wyatt's question, before the
        # purchase, whenever that question was not a repeat).
        self.assertEqual(llm._invented_unit_family(T2_DECISION, PLAYER_T2, PLAYER_T2), "")
        self.assertTrue(llm._decided_for_player(T2_DECISION, PLAYER_T2))
        # Reverse: a decision with no word of the player's line still sets one off.
        self.assertEqual(
            llm._invented_unit_family("You decide you will take the job after all.", "what is the pay?", "what is the pay?"),
            "decision",
        )

    def test_integ_r4_t2_a_yes_to_the_reply_ask_keeps_the_purchase(self):
        turn, asked, events = self._run({"*": "Yes"})
        self.assertNotIn("You decide", turn["narration"])
        self.assertIn("You hand over the coins and take the bandages", turn["narration"])
        self.assertIn("you tell Vasilis [[B]]", turn["narration"])
        self.assertNotIn("scene_ended_at_dropped_player_act", events)
        self.assertNotIn("_scene_cut", turn)
        # Ported 2026-12-05: the retold decision is no candidate for the reply cut at all (by grammar,
        # _decision_retells_own), so no reply ask and no own_act ask is spent on it.
        self.assertNotIn("agency_ask_reply", asked)
        self.assertNotIn("agency_ask_own_act", asked)

    def test_integ_r4_t2_a_wrong_no_to_own_act_still_keeps_the_purchase(self):
        turn, asked, events = self._run({"reply": "Yes", "own_act": "No."})
        self.assertIn("You hand over the coins and take the bandages", turn["narration"])
        self.assertNotIn("scene_ended_at_dropped_player_act", events)

    def test_integ_r4_t2_no_and_unclear_keep_it_as_before(self):
        for replies in ({"*": "No."}, {"*": ""}):
            turn, _asked, events = self._run(replies)
            self.assertIn("You hand over the coins and take the bandages", turn["narration"])
            self.assertNotIn("You decide", turn["narration"])

    def test_reverse_an_invented_yes_answered_is_still_cut(self):
        # A decision the player never made, answered by a reply: the scene ends where the act stood, even when
        # the act shares a word with the player's line ("job"). Only a retold own act is skipped.
        own = "i ask about the job"
        before = ("The board by the door is thick with notices, most of them weeks old and curling at the corners. "
                  "Lowen [[A]] wipes the counter and watches you read. You agree to take the job. "
                  "\"Good,\" Lowen [[A]] says. \"Here's the map. Be back by dark.\"")
        after = before.replace(" You agree to take the job.", "")
        self.assertFalse(llm._decision_retells_own("You agree to take the job.", own))
        asks, asked = _asks({"reply": "Yes"})
        point = player_agency.reply_to_dropped_act_cut(before, after, ["You agree to take the job."], asks, floor=10)
        self.assertIsNotNone(point)
        self.assertTrue(after[point["cut"]:].startswith("\"Good,\""))
        self.assertEqual(asked, ["agency_ask_reply"])
        # The same act marked as the player's own retold is no candidate, and nothing is asked.
        asks, asked = _asks({"reply": "Yes"})
        point = player_agency.reply_to_dropped_act_cut(before, after, ["You agree to take the job."], asks, floor=10,
                                                       not_triggers={"You agree to take the job."})
        self.assertIsNone(point)
        self.assertEqual(asked, [])


# --- 3. The dead do not act quietly -----------------------------------------
# cc87dd29 T11 and T13, baseline T4 (the strings of tests/test_interpreter_deaths.py).
T11 = (
    "You pat Beth [[B]] down carefully, searching for any hidden weapons or items. The doctor's coat she wears is thick, "
    "but you feel around every pocket and seam. To your surprise, she is not carrying anything - no knife, gun, or even "
    "a small pouch. Beth [[B]] frowns, clearly puzzled by your actions. \"You're looking for something? I don't have "
    "anything to give or sell. Now state your business, or leave.\" Her words are firm, with an edge of warning in her "
    "voice.\n\n"
    "The clinic looks old and ramshackle but functional. Beth [[B]], a middle-aged woman in a doctor's coat, steps out "
    "from the clinic. She regards you with suspicion. \"State your business here,\" she says."
)
T11_WHICH = {  # Hermes 3 8B, live eval 2026-10-24
    "You pat Beth down": 'No, in the sentence "You pat',
    "The doctor's coat": "No, Beth does not say or do",
    "To your surprise": "No, Beth does not say or do",
    "Beth frowns": "No.",
    "\"You're looking for something?": "Yes, Beth says something in the sentence",
    "Her words are firm": "No.",
    "The clinic looks old": "No, Beth does not say or do",
    "Beth, a middle-aged woman": 'No. In the sentence "Beth,',
    "She regards you": 'Yes, in the sentence "She regards',
    "\"State your business here,\"": "Yes, Beth says something in the sentence",
}
T13 = (
    "You approach Dr. Beth [[B]] cautiously, your power armor clanking with every step. Beth [[B]] looks you over "
    "warily, her expression wary and her posture tense. As you speak, she raises an eyebrow, clearly skeptical of your "
    "intentions. She crosses her arms, considering your proposal.\n\n"
    "Dr. Beth [[B]] looks you over, clearly skeptical of your intentions.\n\n"
    "Dr. Beth [[B]] leans back in her chair, her expression one of pure disbelief. \"You're out of your damn mind if you "
    "think I'm going to let you kill me in my own clinic,\" she snarls, her voice dripping with anger. With surprising "
    "speed for someone her age, she grabs a scalpel from the tray on her desk and points it directly at you."
)
T13_WHICH = {  # live: misses on 2, 4 and 6
    "Beth looks you over warily": "No.",
    "As you speak": "Yes",
    "She crosses her arms": "No.",
    "Dr. Beth looks you over": "Yes",
    "Dr. Beth leans back": "No.",
    "\"You're out of your damn mind": "Yes",
    "With surprising speed": "Yes",
}
B4 = (
    "You search Marisol [[A]]'s body, finding a few scraps of paper, a small compass, and a worn leather wallet. The "
    "wallet contains a few silver coins and a tarnished copper key.\n\n"
    "Marisol [[A]] looks alarmed as you search her. \"What are you doing?!\" she demands, reaching for the knife at her belt."
)
B4_WHICH = {
    "You search Marisol": "No.",
    "The wallet contains": "No, Marisol does not say or",
    "Marisol looks alarmed": 'No. In the sentence "Marisol',
    "\"What are you doing?!\"": 'Yes, Marisol says "What are',
}
CORPSE = (
    "You kneel beside Beth [[B]], her eyes still open, and close them with two fingers. Beth [[B]] lies crumpled on the "
    "scorched floor, her neck twisted at an unnatural angle. The clinic is cold and quiet around you, and the rain "
    "drums on the tin roof above the empty cots."
)


def _records(died_turn: int = 10) -> dict:
    return {"people": [{"code": "B", "name": "Beth", "died_turn": died_turn}], "places": [], "player_names": ["Ash"]}


def _sentence_of(prompt: str) -> str:
    found = re.search(r'sentence "(.*)"(?:, does| say that)', prompt, re.S)
    return found.group(1) if found else ""


class Model:
    """The hold's asks by phase. ``dead``: the reply to "does the sentence say that X is dead?"."""

    def __init__(self, which: dict | None = None, dead: str = "No.", which_default: str = "No."):
        self.which = dict(which or {})
        self.dead = dead
        self.which_default = which_default
        self.calls: list[tuple[str, str]] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.calls.append((phase, prompt))
        if phase == I.PHASE_HOLD:
            return "Yes, she says something in the text"
        if phase in (I.PHASE_RETURNED, I.PHASE_DIED):
            return "No"
        if phase == I.PHASE_WHICH:
            sentence = _sentence_of(prompt)
            return next((r for s, r in self.which.items() if sentence.startswith(s)), self.which_default)
        if phase == I.PHASE_HOLD_SUBJECT:
            return self.dead
        return ""

    def subject_asks(self) -> list[str]:
        return [_sentence_of(p) for ph, p in self.calls if ph == I.PHASE_HOLD_SUBJECT]


class TestTheDeadDoNotActQuietly(unittest.TestCase):
    def test_cc87dd29_t11_the_quiet_acts_hermes_missed_are_cut(self):
        model = Model(T11_WHICH)
        out = I.run(T11, _records(10), model)
        text = out["narration"]
        self.assertNotIn("Beth [[B]] frowns", text)
        self.assertNotIn("a middle-aged woman in a doctor's coat, steps out", text)
        self.assertNotIn("State your business here", text)
        # The player's own act stays and is never asked about.
        self.assertIn("You pat Beth [[B]] down carefully", text)
        self.assertEqual(sorted(model.subject_asks()), sorted([
            "Beth frowns, clearly puzzled by your actions.",
            "Beth, a middle-aged woman in a doctor's coat, steps out from the clinic.",
        ]))
        repairs = out["report"]["held"][0]["repairs"]
        self.assertEqual(sum(1 for r in repairs if r.get("by") == "subject"), 2)

    def test_a_cut_by_grammar_is_noted_in_the_ledger(self):
        from app import turn_ledger

        with mock.patch.object(turn_ledger, "note") as note:
            I.run(T11, _records(10), Model(T11_WHICH))
        cuts = [c for c in note.call_args_list if c.args[:2] == ("interpreter", "hold_subject_cut")]
        self.assertEqual(len(cuts), 1)
        self.assertEqual(cuts[0].kwargs["code"], "B")
        self.assertEqual(len(cuts[0].kwargs["sentences"]), 2)

    def test_cc87dd29_t13_the_pronoun_follows_its_subject(self):
        model = Model(T13_WHICH)
        out = I.run(T13, _records(12), model)
        self.assertEqual(model.subject_asks(), [
            "Beth looks you over warily, her expression wary and her posture tense.",
            "She crosses her arms, considering your proposal.",
            "Dr. Beth leans back in her chair, her expression one of pure disbelief.",
        ])
        # T13 is the dead person acting from end to end: every sentence but the
        # player's is picked, and the floor ships it as written (the record
        # carries the death, as before).
        repair = out["report"]["held"][0]["repairs"][0]
        self.assertEqual(repair["action"], "kept_floor")
        self.assertTrue(any(s.startswith("She crosses her arms") for s in repair["sentences"]))
        self.assertEqual(out["narration"], T13)
        # In a scene with more than the dead person in it, the same quiet acts are cut.
        scene = (
            "The waiting room is cold. Rain streaks the window, the cots stand empty and the shelves are stripped bare, "
            "and the light that comes in is grey and thin across the cracked tiles.\n\n"
            "Beth [[B]] looks you over warily, her expression wary and her posture tense. She crosses her arms, "
            "considering your proposal."
        )
        text = I.run(scene, _records(12), Model({}))["narration"]
        self.assertTrue(text.startswith("The waiting room is cold."), text)
        for gone in ("looks you over warily", "She crosses her arms"):
            self.assertNotIn(gone, text)

    def test_baseline_t4_she_looks_alarmed_is_cut(self):
        model = Model(B4_WHICH)
        records = {"people": [{"code": "A", "name": "Marisol", "died_turn": 3}], "places": []}
        out = I.run(B4, records, model)
        self.assertNotIn("looks alarmed", out["narration"])
        self.assertIn("You search Marisol [[A]]'s body", out["narration"])

    def test_reverse_a_yes_to_dead_keeps_the_sentence(self):
        # Yes-biased check: nothing is cut on the subject rule.
        model = Model(T11_WHICH, dead="Yes, the sentence says Beth is dead")
        out = I.run(T11, _records(10), model)
        self.assertIn("Beth [[B]] frowns", out["narration"])
        self.assertIn("steps out from the clinic", out["narration"])
        # An unclear reply keeps it too.
        model = Model(T11_WHICH, dead="")
        self.assertIn("Beth [[B]] frowns", I.run(T11, _records(10), model)["narration"])

    def test_reverse_a_corpse_is_kept_when_the_check_reads_the_death(self):
        # Live, the check said yes to "Beth lies crumpled on the scorched floor, her neck twisted ..." (ALT_death_say).
        model = Model({}, dead="Yes, Beth is dead")
        out = I.run(CORPSE, _records(10), model)
        self.assertEqual(out["narration"], CORPSE)
        self.assertEqual(model.subject_asks(), ["Beth lies crumpled on the scorched floor, her neck twisted at an unnatural angle."])

    def test_reverse_a_corpse_lying_where_she_fell_is_kept(self):
        # The skeptic's probe: the subject rule reads it, and a "yes, she is dead" keeps it.
        text = CORPSE.replace(
            "Beth [[B]] lies crumpled on the scorched floor, her neck twisted at an unnatural angle.",
            "Beth [[B]] lies where she fell, motionless.",
        )
        rows = _records()["people"]
        self.assertTrue(I.acts_as_subject("Beth [[B]] lies where she fell, motionless.", rows[0], I.Matcher(rows, [])))
        for dead in ("Yes.", "Yes, Beth is dead", ""):
            model = Model({}, dead=dead)
            self.assertEqual(I.run(text, _records(10), model)["narration"], text, dead)

    def test_not_the_subject_is_never_put_to_the_check(self):
        rows = _records()["people"]
        match = I.Matcher(rows, [])
        for sentence in (
            "Beth [[B]]'s wide, dead eyes stare up at the stained ceiling.",  # her eyes
            "Beth [[B]]'s chair is empty.",
            "Beth [[B]] was the best doctor in the wastes.",  # a memory, past tense
            "When Beth [[B]] falls, the clinic goes quiet.",  # a subordinate clause
            "You remember Beth [[B]]'s laugh.",
            "Jonah stands over Beth [[B]], silent.",  # she is the object
            '"Beth [[B]] frowns," Jonah says.',  # quoted: the per-sentence ask's alone
            "She crosses her arms.",  # a pronoun with no subject before it
        ):
            self.assertFalse(I.acts_as_subject(sentence, rows[0], match), sentence)
        for sentence in (
            "Beth [[B]] frowns, clearly puzzled by your actions.",
            "Dr. Beth [[B]] leans back in her chair.",
            "As you speak, Beth [[B]] crosses her arms.",
            "Beth [[B]], a middle-aged woman in a doctor's coat, steps out from the clinic.",
        ):
            self.assertTrue(I.acts_as_subject(sentence, rows[0], match), sentence)
        self.assertTrue(I.acts_as_subject("She crosses her arms, considering your proposal.", rows[0], match, chain=True))

    def test_no_biased_model_never_cuts_below_the_floor(self):
        model = Model({}, dead="No.", which_default="No.")
        short = "Beth [[B]] frowns. Beth [[B]] sighs."
        out = I.run(short, _records(10), model)
        self.assertEqual(out["narration"], short)

    def test_the_check_is_traced_with_prompt_reply_and_time(self):
        trace: list = []
        usage: list = []
        model = Model(T11_WHICH)

        def content(system, user, **kwargs):
            if "say or do anything in it" in user:
                phase = I.PHASE_HOLD
            elif "come back from death" in user:
                phase = I.PHASE_RETURNED
            elif "In the sentence" in user:
                phase = I.PHASE_WHICH
            elif "Does the sentence" in user:
                phase = I.PHASE_HOLD_SUBJECT
            else:
                phase = I.PHASE_DIED
            return model(phase, user, 8)

        with mock.patch.object(llm, "_chat_content", side_effect=content):
            turn = llm._run_interpreter({"narration": T11, "turn_summary": "a beat"}, "i search Beth's body",
                                        records=_records(10), trace=trace, usage=usage)
        self.assertNotIn("Beth [[B]] frowns", turn["narration"])
        requests = [t for t in trace if t.get("phase") == I.PHASE_HOLD_SUBJECT and t.get("event") == "request"]
        responses = [t for t in trace if t.get("phase") == I.PHASE_HOLD_SUBJECT and t.get("event") == "response"]
        self.assertTrue(requests and responses and "duration_seconds" in responses[0])
        self.assertTrue(requests[0]["user_prompt"].endswith("say that Beth is dead? Answer yes or no."))
        self.assertIn(I.PHASE_HOLD_SUBJECT, [u.get("phase") for u in usage])


if __name__ == "__main__":
    unittest.main()
