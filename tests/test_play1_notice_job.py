"""
Talking with a stranger rolls a low perception check that may show their job (Stell, 2026-12-15).

Asked "Should talking with someone be enough to show their trade?": "no, talking is enough to roll a low level
perception check in which you may get some simple information like a job."

app/notice_job.py rolls it after the turn (perception, the engine's "easy" difficulty, seeded by the turn and the
person, once per person per in-game day); a success is kept in the census seating state and app/shown_as.py then keeps
that person's job fields (SEEN_JOB_FIELDS) in what the page reads; the name and everything else stay hidden.

No model runs: the drafts are fakes, as in tests/test_play1_shown_as.py.
"""
from __future__ import annotations

import contextlib
import json
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402
import test_play1_road as R  # noqa: E402
import test_play1_shown_as as A  # noqa: E402


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


class _Fixed(random.Random):
    """Every randint at its top (a natural 20) or its bottom (a natural 1)."""

    def __init__(self, high: bool):
        super().__init__(1)
        self.high = high

    def randint(self, a, b):
        return b if self.high else a


@contextlib.contextmanager
def _notice_rolls(high: bool | None):
    """Force the notice roll's die (None: the seeded die as it falls); record every notice roll made."""
    from app import skill_checks

    real = skill_checks.resolve_check
    made: list[dict] = []

    def spy(*args, **kwargs):
        notice = str(kwargs.get("context_note") or "").startswith("Noticing")
        if notice and high is not None:
            kwargs["rng"] = _Fixed(high)
        out = real(*args, **kwargs)
        if notice:
            made.append({**out, "_rng": kwargs.get("rng")})
        return out

    with mock.patch.object(skill_checks, "resolve_check", side_effect=spy):
        yield made


def _talk_line(code: str) -> str:
    return f'I ask @{code}, "Good morning. How is trade today?"'


def _audit() -> list[dict]:
    return S._rows("SELECT * FROM dice_rolls WHERE source = 'notice_job' ORDER BY id")


def _record() -> dict:
    from app import census_play, notice_job
    from app.db import connect

    with connect().closing() as conn:
        return notice_job.noticed(census_play.load_state(conn))


def _shown(code: str) -> tuple[dict, str]:
    with S._census_on():
        view, raw = A._page()
    return A._people_by_code(view)[code.upper()], raw


class NoticeJob(unittest.TestCase):
    def setUp(self):
        self.seated = A._street_game()
        self.first = self.seated[0]
        self.code = self.first["code"].upper()
        self.assertTrue(self.first["role"] and self.first["summary"])

    def _talk(self, high: bool | None, line: str | None = None, seen: dict | None = None):
        with S._census_on(), _notice_rolls(high) as made:
            payload = S._play(line or _talk_line(self.code), seen=seen)
        return payload, made

    def test_a_talking_turn_rolls_once_easy_perception(self):
        from app.skill_checks import DIFFICULTY_DC_SHIFT

        _payload, made = self._talk(None)
        self.assertEqual(len(made), 1, made)
        check = made[0]
        self.assertEqual(check["skill"]["code"], "perception")
        self.assertEqual(check["difficulty"], "easy")
        self.assertIn("easy", DIFFICULTY_DC_SHIFT)
        self.assertIsNotNone(check["_rng"], "the roll is seeded")
        rows = _audit()
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(json.loads(rows[0]["inputs"])["code"], self.code)
        self.assertEqual(rows[0]["raw_total"], check["natural"])
        rec = _record()[str(self.first["id"])]
        self.assertEqual(rec["outcome"], check["outcome"])

    def test_a_success_shows_the_job_and_nothing_else_hidden(self):
        from app.shown_as import HIDDEN_FIELDS, SEEN_JOB_FIELDS

        payload, made = self._talk(True)
        self.assertIn(made[0]["outcome"], ("success", "critical_success"))
        self.assertEqual(_record()[str(self.first["id"])]["what"], ["job"])
        shown, raw = _shown(self.code)
        self.assertIs(shown.get("name_known"), False)
        self.assertEqual(shown["role"], self.first["role"])
        self.assertNotIn(self.first["name"], raw, "the name stays unknown")
        self.assertIn(A._base(shown["shown_as"]), A.LOOKS, "the label does not change")
        for key in HIDDEN_FIELDS:
            if key in shown and key not in SEEN_JOB_FIELDS:
                value = shown[key]
                if key == "known_facts":
                    value = [f for f in value if not str(f).startswith("To the player:")]
                self.assertIn(value, (None, "", 0, [], {}, False), key)
        for key in ("summary", "personality", "likes", "dislikes", "principles"):
            secret = str(self.first.get(key) or "")
            if len(secret) > 6:
                self.assertNotIn(secret, raw, key)
        # The response shows the roll after the turn's own checks; the turn's result does not carry it.
        notices = [c for c in payload["skill_checks"] if c.get("notice")]
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices[0]["notice"], {"code": self.code, "what": "job"})
        self.assertFalse([c for c in payload["turn"].get("skill_checks") or [] if c.get("notice")])
        # The others at the place are unchanged.
        for other in self.seated[1:]:
            got, _raw = _shown(other["code"])
            self.assertEqual(got.get("role", ""), "")

    def test_a_failure_reveals_nothing_and_its_roll_is_shown(self):
        payload, made = self._talk(False)
        self.assertNotIn(made[0]["outcome"], ("success", "critical_success"))
        self.assertEqual(_record()[str(self.first["id"])]["what"], [])
        shown, _raw = _shown(self.code)
        self.assertEqual(shown["role"], "")
        # Stell (2026-12-15), asked whether a failed roll should show: "show". It is in the response's rolls with its
        # own plain line and nothing noticed (tests/test_play1_answers4.py has the rest).
        notices = [c for c in payload["skill_checks"] if c.get("notice")]
        self.assertEqual([c["notice"] for c in notices], [{"code": self.code, "what": ""}])
        self.assertFalse([c for c in payload["turn"].get("skill_checks") or [] if c.get("notice")])
        self.assertEqual(len(_audit()), 1, "the roll is in the dice audit all the same")

    def test_no_second_roll_in_the_same_conversation(self):
        self._talk(False)
        _p, made = self._talk(True)
        self.assertEqual(made, [], "talking again the same day rolls nothing")
        _p, made = self._talk(True, f'I tell @{self.code}, "Thank you, that helps."')
        self.assertEqual(made, [])
        self.assertEqual(len(_audit()), 1)
        shown, _raw = _shown(self.code)
        self.assertEqual(shown["role"], "")

    def test_a_new_day_rolls_again_and_a_success_is_never_rolled_again(self):
        self._talk(False)
        from app import census_play
        from app.db import connect

        with connect().closing() as conn:
            state = census_play.load_state(conn)
            state["noticed"][str(self.first["id"])]["day"] -= 1  # yesterday's dealings
            census_play.save_state(conn, state)
            conn.commit()
        _p, made = self._talk(True)
        self.assertEqual(len(made), 1)
        with connect().closing() as conn:
            state = census_play.load_state(conn)
            state["noticed"][str(self.first["id"])]["day"] -= 5
            census_play.save_state(conn, state)
            conn.commit()
        _p, made = self._talk(False)
        self.assertEqual(made, [], "a job noticed stays noticed; no roll can lose it")

    def test_the_result_survives_a_reload(self):
        from app import world

        self._talk(True)
        with S._census_on():
            world.save_campaign_slot("notice-test")
            world.load_campaign_slot("notice-test")
        shown, _raw = _shown(self.code)
        self.assertEqual(shown["role"], self.first["role"])
        self.assertIs(shown.get("name_known"), False)

    def test_a_rewind_takes_it_back_and_the_regenerate_rolls_the_same(self):
        from app import world

        _p, first = self._talk(None)
        self.assertTrue(_record())
        with S._census_on():
            world.rewind_last_turn()
        self.assertEqual(_record(), {}, "the record is in the turn's rewind snapshot")
        self.assertEqual(_audit(), [])
        _p, again = self._talk(None)
        self.assertEqual(first[0]["natural"], again[0]["natural"])
        self.assertEqual(first[0]["dc"], again[0]["dc"])

    def test_a_turn_that_only_looks_rolls_nothing(self):
        for line in (f"I look at @{self.code} across the street.", "I look around the street.",
                     f"I watch @{self.code} for a while."):
            _p, made = self._talk(True, line)
            self.assertEqual(made, [], line)
        self.assertEqual(_audit(), [])

    def test_a_known_person_is_unchanged_and_not_rolled_for(self):
        from app import census_play
        from app.db import connect

        with connect().closing() as conn:
            state = census_play.load_state(conn)
            state["known"] = sorted(set(state.get("known") or []) | {str(self.first["cast_id"])})
            census_play.save_state(conn, state)
            conn.commit()
        _p, made = self._talk(True)
        self.assertEqual(made, [])
        shown, _raw = _shown(self.code)
        self.assertNotIn("name_known", shown)
        self.assertEqual(shown["summary"], self.first["summary"])

    def test_census_off_rolls_nothing(self):
        with _notice_rolls(True) as made:
            S._play(_talk_line(self.code))
        self.assertEqual(made, [])
        self.assertEqual(_audit(), [])

    def test_the_roll_never_reaches_the_narrators_packet(self):
        from app.prompts import build_user_prompt

        line = f'I ask @{self.code}, "Any news?"'
        seen_first: dict = {}
        self._talk(True, seen=seen_first)
        seen: dict = {}
        self._talk(True, line, seen=seen)
        # The turn that rolled handed the narrator nothing of it (the roll comes after the draft), and the next
        # turn's packet carries the same about this person as before: no roll, no record, no new line.
        for ctx in (seen_first["context"], seen["context"]):
            packet = build_user_prompt(ctx, line)
            self.assertNotIn('"noticed"', packet)
            self.assertNotIn("notice_job", packet)
            self.assertNotIn("for a living", packet)
            self.assertNotIn("Noticing what", packet)
        self.assertFalse([c for c in seen["context"].get("skill_checks") or [] if c.get("notice")])

    def test_the_turns_own_check_is_untouched(self):
        line = f'I try to persuade @{self.code} to lower the price, "Come now, two coppers less?"'
        with S._census_on(), _notice_rolls(True) as made:
            payload = S._play(line)
        own = [c for c in payload["turn"].get("skill_checks") or []]
        self.assertTrue(own, "the line rolls its own check")
        self.assertNotEqual(own[0]["skill"]["code"], "perception")
        self.assertEqual(payload["skill_checks"][:len(own)], own)
        self.assertEqual(len(payload["skill_checks"]), len(own) + 1)
        self.assertEqual(len(made), 1)
        self.assertFalse([c for c in own if c.get("notice")])
        audit = S._rows("SELECT * FROM dice_rolls WHERE source = 'skill_check'")
        self.assertTrue(audit, "the own check is in the audit as before")


class FoeOnTheRoad(unittest.TestCase):
    def test_a_foe_in_the_open_fight_is_not_rolled_for_and_stays_as_it_was(self):
        from app import notice_job
        from app.db import connect
        from app.world import get_state

        R._road(True)
        with S._census_on():
            travel = R._encounter("bandit_ambush", 400952)
            R._event(travel, R.T6_PROSE)
            bandits = R._bandits()
            self.assertTrue(R._board().get("active"))
            code = bandits[0]["code"].upper()
            with _notice_rolls(True) as made, connect().closing() as conn:
                got = notice_job.after_turn(conn, context=get_state(include_hidden=True),
                                            conversation_turn={"addressed": [code]},
                                            player_input=f'I shout at @{code}, "Drop it!"', turn=99)
                conn.commit()
            self.assertEqual(got, [])
            self.assertEqual(made, [])
            view, _raw = A._page()
        shown = A._people_by_code(view)[code]
        self.assertEqual(shown["role"], "bandit")
        self.assertEqual(shown["summary"], "")


class Rule(unittest.TestCase):
    def test_what_counts_as_talk(self):
        from app.conversation import talks

        for line in ('I ask @B, "How is trade?"', "Good morning, how are you?", "I buy a loaf from @B.",
                     "I wave to @B.", '"Hello there."', "Mara, come here."):
            self.assertTrue(talks(line), line)
        for line in ("I look at @B across the street.", "Look around.", "I walk to the well.",
                     "I watch @B for a while.", ""):
            self.assertFalse(talks(line), line)

    def test_hide_unmet_keeps_only_the_job_fields(self):
        from app.shown_as import HIDDEN_FIELDS, SEEN_JOB_FIELDS, hide_unmet

        record = {k: f"secret {k}" for k in HIDDEN_FIELDS}
        out = hide_unmet(dict(record), {"known": False, "job_seen": True, "foe_word": ""})
        for key in HIDDEN_FIELDS:
            self.assertEqual(out[key], record[key] if key in SEEN_JOB_FIELDS else "", key)
        self.assertEqual(set(SEEN_JOB_FIELDS) & {"summary", "rank", "workplace", "kind"}, set())
        foe = hide_unmet(dict(record), {"known": False, "job_seen": True, "foe_word": "bandit"})
        self.assertEqual(foe["role"], "bandit")
        self.assertEqual(foe["trade"], "")


if __name__ == "__main__":
    unittest.main()
