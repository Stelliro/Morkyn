"""Op lines that are no op (the waste100 run, Hermes 3 8B, 2026-10-29).

T61: "MOVE: None - still at L1." minted a place called "None - still at L1".
T88/T91: the op list's own wording written back as an op line filed people and places named after
the instructions. Fixed by class in app/turn_dsl.py: an empty value with an aside is empty, and a
run of the op list's own words is cut, keeping any real part before it.

Run:  cd tests && ../.venv/bin/python -m unittest test_waste100_op_junk
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.turn_dsl import cut_contract_echo, parse_ops_detailed  # noqa: E402


def _parse(block: str):
    placeholders: list[str] = []
    echoes: list[str] = []
    ops, _ = parse_ops_detailed(block, placeholders, echoes)
    return ops, placeholders, echoes


class AnEmptyValueWithAnAside(unittest.TestCase):
    def test_t61_none_still_at_l1_is_no_move(self):
        ops, placeholders, _ = _parse("SCENE: conversation\nMOVE: None - still at L1.")
        self.assertEqual([o["op"] for o in ops], ["SCENE"])
        self.assertEqual(placeholders, ["MOVE: None - still at L1."])

    def test_other_asides_too(self):
        for line in ("LOC_NEW: None (the player stays)", "EVENT: nothing; quiet turn", "MOVE: none."):
            with self.subTest(line=line):
                ops, placeholders, _ = _parse("SCENE: travel\n" + line)
                self.assertEqual([o["op"] for o in ops], ["SCENE"])

    def test_real_names_that_start_like_one_stay(self):
        for line in ('LOC_NEW: "None Such Inn" "a low tavern"', 'MOVE: "Nothing\'s End"', "MOVE: Nonesuch Quay"):
            with self.subTest(line=line):
                ops, placeholders, _ = _parse(line)
                self.assertEqual(len(ops), 1)
                self.assertEqual(placeholders, [])

    def test_a_band_of_none_is_still_a_band(self):
        ops, _, _ = _parse("GOLD: none - nothing paid")
        self.assertEqual([o["op"] for o in ops], ["GOLD"])


class TheOpListEchoedBack(unittest.TestCase):
    def test_t88_an_echo_alone_is_dropped(self):
        line = "NPC_NEW: ROLE followed by their job, the word NAME followed by a person's name in quotes."
        ops, placeholders, echoes = _parse("SCENE: conversation\n" + line)
        self.assertEqual([o["op"] for o in ops], ["SCENE"])
        self.assertEqual(echoes, [line[:120]])

    def test_t91_the_real_name_before_the_echo_stays(self):
        line = ('NPC_NEW: "Carlos Lindqvist" ROLE followed by their job, the word LOC followed by a known '
                "place's code or a place name in quotes. May add ATTITUDE, RACE and RANK, each followed by one word.")
        ops, _, echoes = _parse(line)
        self.assertEqual(len(ops), 1)
        self.assertEqual(ops[0]["raw"], 'NPC_NEW: "Carlos Lindqvist"')
        self.assertIn("Carlos Lindqvist", ops[0]["args"])
        self.assertEqual(len(echoes), 1)

    def test_t1_real_values_mixed_into_the_echo_stay(self):
        line = ('QUEST: "Salvage runner job", GIVER and the giver\'s code or name in quotes "The Ledger", '
                'STEP and the first thing to do in quotes "Meet contact at the gate"')
        ops, _, echoes = _parse(line)
        self.assertEqual(ops[0]["args"], ["Salvage runner job"])
        self.assertEqual(ops[0]["flags"], {"GIVER": "The Ledger", "STEP": "Meet contact at the gate"})
        self.assertEqual(len(echoes), 1)

    def test_t89_the_whole_list_printed_back_files_nothing(self):
        block = "\n".join((
            "NPC_NOTE: a person's code, then in quotes, a fact about them that will stay true.",
            "TAKE: an item lost, used up or handed over: its name in quotes, then QTY and a band (what they got is GRANT).",
            "XP, HP: a band. A minus sign written right before the band makes it a loss.",
            "JOURNAL: 1 of fact, quest, rumor, event, system, then the entry in quotes.",
            "LOC_NEW: the new place's name in quotes, then a description of it in quotes.",
            "SCENE: conversation",
        ))
        ops, _, echoes = _parse(block)
        self.assertEqual([o["op"] for o in ops], ["SCENE"])
        self.assertEqual(len(echoes), 5)

    def test_real_ops_are_untouched(self):
        for line in (
            'NPC_NEW: NAME "Mara Vell" ROLE trader LOC L1 ATTITUDE wary',
            'QUEST: "Find the pump part" GIVER A STEP "Search the old mall" REWARD "200 caps"',
            'SUMMARY: "The player asked the person\'s name in quotes and the word followed by their job"',
            "CAST: interacting A",
            'NOTE: "The trader keeps a ledger of every debt."',
        ):
            with self.subTest(line=line):
                self.assertEqual(cut_contract_echo(line), (line, ""))


if __name__ == "__main__":
    unittest.main()
