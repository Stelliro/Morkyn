"""Go in on a street plot is the turn, not a sentence to send (playtest #84).

The player chose the action, so there is nothing to type: townGoIn sends the
turn like the Attack button does, and what is already typed in the box stays.
Checked on the script text; the node-run town UI tests skip where node is missing.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

APP_JS = (Path(__file__).resolve().parent.parent / "static" / "app.js").read_text(encoding="utf-8")


def _function(name: str) -> str:
    start = APP_JS.index(f"function {name}(")
    depth = 0
    for i in range(APP_JS.index(") {", start) + 2, len(APP_JS)):
        depth += {"{": 1, "}": -1}.get(APP_JS[i], 0)
        if depth == 0:
            return APP_JS[start : i + 1]
    raise AssertionError(name)


class GoInTests(unittest.TestCase):
    def test_go_in_sends_the_turn_and_keeps_the_box(self):
        body = _function("townGoIn")
        self.assertIn("requestTurn(line, { keepInput: true })", body)
        self.assertIn("enqueueAiTask(", body)
        # Busy with another turn: the sentence waits in the box instead.
        self.assertRegex(body, r"if \(aiBusy\) \{\s*insertRawToken\(line\);")

    def test_request_turn_clears_the_box_unless_asked_to_keep_it(self):
        body = _function("requestTurn")
        self.assertRegex(body, r"if \(turnInput && !options\.keepInput\) \{\s*turnInput\.value = \"\";")


if __name__ == "__main__":
    unittest.main()
