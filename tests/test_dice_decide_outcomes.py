"""The dice, not the prose, decide a check's outcome (playtest #129; app/check_outcome.py).

The 7B Saltmarrow runs had failed searches find hidden passages and failed
climbs narrated smooth; every staged 8B run of November lists "failed checks
narrated as successes" first among its PROSE notes (hermes-staged-full8 and
full11 findings, 2026-11-23). Attacks have the engine's own line
(app/attack_line.py); these are the other rolled checks.

Ported from the October branch work (4b3baed, "dice decide outcomes"), rebuilt
on today's interpreter asks: one question, a differently worded second one that
must disagree, then one question per sentence. No model runs here.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-dice-decide-")))

from app import check_outcome, turn_ledger  # noqa: E402
from app.world import _check_outcome_ask, hold_prose_to_checks  # noqa: E402

CLIMB_PROSE = (
    "You grip the rough stones and start up the wall, your fingers hunting for holds in the old mortar.\n\n"
    "The mortar is old and crumbles under your boots. Halfway up, a gust tugs hard at your cloak. "
    "You haul yourself over the top and drop lightly onto the walkway beyond. "
    "The guards below never look up, and the yard lies open before you.\n\n"
    "Lanterns sway in the wind along the far wall, throwing long shadows over the cobbles. What do you do?"
)
SUCCESS_MARKS = ("over the top", "yard lies open")

FAILED_PROSE = (
    "You grip the rough stones and start up the wall, your fingers hunting for holds in the old mortar.\n\n"
    "Halfway up a stone comes loose in your hand and you slide back down, scraping your palms raw. "
    "The wall stands as high as ever, and a dog starts barking somewhere in the yard beyond it.\n\n"
    "Lanterns sway in the wind along the far wall, throwing long shadows over the cobbles. What do you do?"
)


def _check(outcome="failure", **extra):
    out = {"enabled": True, "skill": {"code": "athletics", "name": "Athletics"}, "natural": 5, "total": 7,
           "dc": 12, "outcome": outcome, "degree": outcome, "for": "I climb the wall"}
    out.update(extra)
    return out


class Model:
    """A stand-in for the small asks: answers by phase, and by sentence for the pick."""

    def __init__(self, working="yes", short="no", marks=SUCCESS_MARKS, fail=False):
        self.working, self.short, self.marks, self.fail = working, short, marks, fail
        self.calls: list[tuple[str, str]] = []

    def __call__(self, phase, prompt, max_tokens):
        self.calls.append((phase, prompt))
        if self.fail:
            raise TimeoutError("model down")
        if phase == check_outcome.PHASE_SHOWN:
            return self.working
        if phase == check_outcome.PHASE_SHOWN_CHECK:
            return self.short
        if phase == check_outcome.PHASE_WHICH:
            sentence = prompt.split('Does the sentence "', 1)[1]
            return "Yes." if any(m in sentence.split('" say', 1)[0] for m in self.marks) else "No."
        return ""

    def phases(self):
        return [p for p, _ in self.calls]


class _Ledgered(unittest.TestCase):
    def setUp(self):
        self.ledger = turn_ledger.Ledger("test")
        self.token = turn_ledger._CURRENT.set(self.ledger)

    def tearDown(self):
        turn_ledger._CURRENT.reset(self.token)

    def decisions(self):
        return [n["decision"] for n in self.ledger.notes]


class TellsOppositeTests(unittest.TestCase):
    """The reader a later checker reuses: the draft against one held outcome."""

    def test_a_failed_climb_told_as_a_success_is_read_with_its_sentences(self):
        model = Model()
        read = check_outcome.tells_opposite(CLIMB_PROSE, _check(), model)
        self.assertIs(read["opposite"], True)
        self.assertEqual(read["told"], "success")
        picked = [s for _a, _b, s in read["sentences"]]
        self.assertEqual(len(picked), 2)
        self.assertTrue(all(any(m in s for m in SUCCESS_MARKS) for s in picked))
        # The offsets point into the draft.
        for start, end, sentence in read["sentences"]:
            self.assertEqual(CLIMB_PROSE[start:end], sentence)
        # The attempt as narrated is never asked about.
        self.assertFalse(any("start up the wall" in p for ph, p in model.calls if ph == check_outcome.PHASE_WHICH))
        shown = model.calls[0][1]
        self.assertIn('The player tried this: "I climb the wall".', shown)
        self.assertIn("Does the text show it working?", shown)

    def test_a_scene_that_shows_the_failure_holds_and_asks_no_sentence(self):
        model = Model(working="no", short="yes")
        read = check_outcome.tells_opposite(FAILED_PROSE, _check(), model)
        self.assertIs(read["opposite"], False)
        self.assertEqual(read["told"], "failure")
        self.assertNotIn(check_outcome.PHASE_WHICH, model.phases())

    def test_a_model_that_says_yes_or_no_to_anything_reads_nothing(self):
        for answer in ("yes", "no", "maybe", ""):
            with self.subTest(answer=answer):
                model = Model(working=answer, short=answer)
                read = check_outcome.tells_opposite(CLIMB_PROSE, _check(), model)
                self.assertIsNone(read["opposite"])
                self.assertEqual(read["sentences"], [])
                self.assertNotIn(check_outcome.PHASE_WHICH, model.phases())

    def test_a_success_told_as_a_failure_is_the_opposite_too(self):
        model = Model(working="no", short="yes", marks=("slide back down",))
        read = check_outcome.tells_opposite(FAILED_PROSE, _check("success", natural=17, total=19), model)
        self.assertIs(read["opposite"], True)
        self.assertEqual(read["told"], "failure")
        self.assertTrue(any("slide back down" in s for _a, _b, s in read["sentences"]))
        self.assertTrue(any("say that it failed" in p for ph, p in model.calls if ph == check_outcome.PHASE_WHICH))

    def test_a_partial_asks_about_working_fully(self):
        model = Model(working="no", short="yes")
        check_outcome.tells_opposite(CLIMB_PROSE, _check("partial"), model)
        self.assertIn("Does the text show it fully working?", model.calls[0][1])
        self.assertIn("falling short in any way", model.calls[1][1])

    def test_codes_are_not_shown_to_the_model(self):
        model = Model(working="no", short="yes")
        check_outcome.tells_opposite("You climb past Beth [[B]] and the wall. " * 6, _check(), model)
        self.assertFalse(any("[[B]]" in p for _ph, p in model.calls))

    def test_the_asks_are_capped(self):
        model = Model(marks=("e",))
        report = {"asks": []}
        check_outcome.tells_opposite(CLIMB_PROSE * 6, _check(), model, report)
        self.assertLessEqual(len(model.calls), check_outcome.MAX_ASKS)


class WhichChecksAreReadTests(unittest.TestCase):
    def test_only_a_rolled_non_social_non_attack_check_with_an_attempt(self):
        self.assertTrue(check_outcome.needs_review(_check()))
        self.assertTrue(check_outcome.needs_review(_check("critical_failure")))
        self.assertTrue(check_outcome.needs_review(_check("partial")))
        self.assertTrue(check_outcome.needs_review({**_check(), "for": "", "act": "mend the net"}))
        for name, check in {
            "success": _check("success"),
            "social": _check(social_attitude="Dismissive"),
            "attack (the attack line's)": _check(attack={"code": "B"}),
            "melee": {**_check(), "skill": {"code": "melee"}},
            "unrolled": _check(natural=None),
            "disabled": _check(enabled=False),
            "routine": _check(routine=True),
            "no attempt": _check(**{"for": ""}),
        }.items():
            with self.subTest(name=name):
                self.assertFalse(check_outcome.needs_review(check))


class HoldProseToChecksTests(_Ledgered):
    def test_the_success_sentences_are_cut_and_the_attempt_stays(self):
        model = Model()
        result = {"narration": CLIMB_PROSE}
        check = _check()
        reviews = hold_prose_to_checks(result, [check], model)
        text = result["narration"]
        self.assertTrue(text.startswith("You grip the rough stones"))
        self.assertIn("crumbles under your boots", text)
        self.assertIn("What do you do?", text)
        for gone in SUCCESS_MARKS:
            self.assertNotIn(gone, text)
        self.assertEqual(reviews[0]["cut"], 2)
        self.assertEqual(check["prose_review"]["told"], "success")
        self.assertIn("unearned_success_cut", self.decisions())
        self.assertEqual(result["narration_segments"][0]["label"], "paragraph")

    def test_a_scene_that_shows_the_failure_is_left_alone(self):
        result = {"narration": FAILED_PROSE}
        hold_prose_to_checks(result, [_check()], Model(working="no", short="yes"))
        self.assertEqual(result["narration"], FAILED_PROSE)
        self.assertIn("outcome_held", self.decisions())

    def test_an_unread_or_broken_reply_changes_nothing(self):
        for model in (Model(working="yes", short="yes"), Model(fail=True)):
            with self.subTest(model=model.__dict__):
                result = {"narration": CLIMB_PROSE}
                hold_prose_to_checks(result, [_check()], model)
                self.assertEqual(result["narration"], CLIMB_PROSE)
        self.assertIn("outcome_unread", self.decisions())

    def test_no_sentence_picked_leaves_the_prose_and_marks_the_roll(self):
        check = _check()
        result = {"narration": CLIMB_PROSE}
        hold_prose_to_checks(result, [check], Model(marks=()))
        self.assertEqual(result["narration"], CLIMB_PROSE)
        self.assertTrue(check["prose_review"]["unrepaired"])
        self.assertIn("unearned_success_unrepaired", self.decisions())

    def test_a_cut_under_the_floor_is_not_made(self):
        check = _check()
        result = {"narration": CLIMB_PROSE}
        hold_prose_to_checks(result, [check], Model(marks=("a", "e", "o")))
        self.assertEqual(result["narration"], CLIMB_PROSE)
        self.assertTrue(check["prose_review"]["unrepaired"])

    def test_the_players_quoted_words_are_never_cut(self):
        prose = CLIMB_PROSE.replace(
            "The guards below never look up",
            '"Made it, over the top at last," you whisper as the guards below never look up',
        )
        model = Model()
        result = {"narration": prose}
        hold_prose_to_checks(result, [_check()], model, 'I climb the wall. "Made it, over the top at last"')
        self.assertIn("Made it, over the top at last", result["narration"])
        asked = [p.split('Does the sentence "', 1)[1] for ph, p in model.calls if ph == check_outcome.PHASE_WHICH]
        self.assertTrue(asked)
        self.assertFalse(any("Made it" in s for s in asked))

    def test_a_success_and_a_social_roll_are_not_asked(self):
        model = Model()
        result = {"narration": CLIMB_PROSE}
        hold_prose_to_checks(result, [_check("success"), _check(social_attitude="Dismissive")], model)
        self.assertEqual(model.calls, [])
        self.assertEqual(result["narration"], CLIMB_PROSE)

    def test_at_most_two_checks_a_turn(self):
        model = Model(working="no", short="yes")
        hold_prose_to_checks({"narration": CLIMB_PROSE}, [_check() for _ in range(4)], model)
        self.assertEqual(model.phases().count(check_outcome.PHASE_SHOWN), check_outcome.MAX_CHECKS)

    def test_no_ask_without_a_model_written_turn(self):
        # A harness, a fallback or a test turn never reaches for the model.
        previous = check_outcome.set_outcome_ask(None)
        try:
            self.assertIsNone(_check_outcome_ask({"narration": "x"}))
            self.assertIsNone(_check_outcome_ask({"narration": "x", "_model_trace": []}))
            self.assertIsNotNone(_check_outcome_ask({"narration": "x", "_model_trace": [{"event": "request"}]}))
            self.assertEqual(hold_prose_to_checks({"narration": CLIMB_PROSE}, [_check()], None), [])
        finally:
            check_outcome.set_outcome_ask(previous)


if __name__ == "__main__":
    unittest.main()
