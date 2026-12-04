"""Does the draft tell the opposite of what a check rolled? (playtest #129; the staged runs' PROSE notes)

The dice are rolled before the draft and the narrator is told the outcome, yet
the prose still writes a failed check as a success: the 7B Saltmarrow runs had
failed searches find hidden passages and failed climbs go smoothly; every
staged 8B run of November lists "failed checks narrated as successes" first
among its PROSE notes (hermes-staged-full8/full11-findings-2026-11-23.md).
Attacks already have the engine's own result line (app/attack_line.py, put in
by interpreter.show_attacks); this is the same answer for every other rolled
check: climbing, sneaking, searching, mending, picking a lock.

The engine already holds the roll, what it was for (the declared act, or the
clause of the player's line the roll's skill came from) and its outcome. After
the draft, ``tells_opposite`` reads the draft against that one held outcome:

    "Does the text show it working?"                 (the outcome's opposite)
    "Does the text show it going wrong or falling short?"   must be no

worded the other way round for a check that succeeded. The second ask is the
interpreter's confirmation pattern: a model that answers yes (or no) to
anything changes nothing. Only on a confirmed yes is each sentence after the
attempt asked about on its own ("Does the sentence ... say that it worked?",
the wording the refused-death repair measured best). The answer is the
engine's: which outcome the draft tells and which sentences tell it. It is the
one function a later checker (CLAUDE.md, "The narrator calls the last roll; the
checker holds the answer", 2026-12-05) can call to know what to fix.

``hold_prose_to_checks`` (app/world.py) is today's repair: for a check that did
not succeed, the sentences that tell the success are cut, a narrow repair that
keeps the rest of the scene. The scene's first sentence (the attempt as
narrated) and the player's own quoted words always stay; a cut that would leave
too little is not made, and the roll is marked unrepaired. No model rewrite, no
narrator prompt text, and nothing regenerated.
"""
from __future__ import annotations

import time
from typing import Any, Callable

PHASE_SHOWN = "check_outcome"
PHASE_SHOWN_CHECK = "check_outcome_check"
PHASE_WHICH = "check_outcome_which"

# Checks read in one turn, sentences asked about per check, asks per check.
MAX_CHECKS = 2
MAX_UNITS = 12
MAX_ASKS = 16
PASSAGE_CHARS = 2400

NOT_SUCCEEDED = ("failure", "critical_failure", "partial")
SUCCEEDED = ("success", "critical_success")

# What the narrated result is when it is the opposite of the roll.
TOLD_SUCCESS = "success"
TOLD_FAILURE = "failure"

# Rolls whose result the engine already writes itself: a blow's line
# (app/attack_line.py) and a fight's own skills.
_ATTACK_SKILLS = frozenset({"melee", "ranged", "weapon_art", "defense", "tactics"})

# One ask: (phase, prompt, max_tokens) -> raw reply text (the interpreter's shape).
Ask = Callable[[str, str, int], Any]
_ASK_OVERRIDE: list[Ask | None] = [None]


def set_outcome_ask(ask: Ask | None) -> Ask | None:
    """Use ``ask`` for the outcome asks (None: the turn's own model). Returns the previous one."""
    previous = _ASK_OVERRIDE[0]
    _ASK_OVERRIDE[0] = ask
    return previous


def override_ask() -> Ask | None:
    return _ASK_OVERRIDE[0]


def model_ask(result: dict[str, Any]) -> Ask | None:
    """The turn's own model through _chat_text, on the turn's usage and trace; None when no model wrote it.

    A fallback turn, a harness stub or a test turn carries no model request in
    its trace and never reaches for a model (where_ended._model_ask's rule).
    """
    trace = (result or {}).get("_model_trace")
    if not isinstance(trace, list) or not any(isinstance(e, dict) and e.get("event") == "request" for e in trace):
        return None
    usage = result.get("_model_usage")
    if not isinstance(usage, list):
        usage = []
        result["_model_usage"] = usage

    def ask(phase: str, prompt: str, max_tokens: int) -> str:
        from app import llm
        from app.interpreter import SYSTEM_PROMPT

        return llm._chat_text(
            SYSTEM_PROMPT, prompt, timeout=llm._model_timeout(30, 90, "AI_RPG_CHECK_OUTCOME_TIMEOUT"),
            usage=usage, phase=phase, max_tokens=max_tokens, trace=trace, temperature=0.0,
        )

    return ask


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------


def skill_code(check: dict[str, Any]) -> str:
    skill = check.get("skill") if isinstance(check.get("skill"), dict) else {}
    return str(skill.get("code") or check.get("skill_code") or "").strip().lower()


def attempt_of(check: dict[str, Any]) -> str:
    """What the roll decided, in the player's words ("" when the check carries none)."""
    for key in ("act", "for"):
        value = " ".join(str((check or {}).get(key) or "").split())
        if value:
            return value[:160]
    return ""


def is_reviewable(check: Any) -> bool:
    """A rolled, non-social, non-attack check that says what it was for."""
    if not isinstance(check, dict) or check.get("natural") is None or check.get("enabled") is False:
        return False
    if check.get("social") or check.get("social_attitude") or check.get("attack") or check.get("routine"):
        return False
    if skill_code(check) in _ATTACK_SKILLS:
        return False
    return str(check.get("outcome") or "") in NOT_SUCCEEDED + SUCCEEDED and bool(attempt_of(check))


def needs_review(check: Any) -> bool:
    """A reviewable check that did not succeed: the one whose success in the prose is cut."""
    return is_reviewable(check) and str(check.get("outcome") or "") in NOT_SUCCEEDED


# ---------------------------------------------------------------------------
# The asks (one question each, fewest plain words)
# ---------------------------------------------------------------------------


def _tried(attempt: str) -> str:
    return f'The player tried this: "{attempt}".'


def ask_shown(attempt: str, passage: str, *, partial: bool) -> str:
    how = "fully working" if partial else "working"
    return f"{_tried(attempt)} Read this.\n\n{passage}\n\nDoes the text show it {how}? Answer yes or no."


def ask_shown_check(attempt: str, passage: str, *, partial: bool) -> str:
    how = "falling short in any way" if partial else "going wrong or falling short"
    return f"{_tried(attempt)} Read this.\n\n{passage}\n\nDoes the text show it {how}? Answer yes or no."


def ask_which(attempt: str, paragraph: str, sentence: str, told: str) -> str:
    said = "it worked" if told == TOLD_SUCCESS else "it failed"
    return (
        f"{_tried(attempt)} Read this.\n\n{paragraph}\n\n"
        f'Does the sentence "{sentence}" say that {said}? Answer yes or no.'
    )


def _ask(ask: Ask, report: dict[str, Any], phase: str, prompt: str, max_tokens: int = 8) -> Any:
    if len(report["asks"]) >= MAX_ASKS:
        report["capped"] = int(report.get("capped") or 0) + 1
        return None
    started = time.time()
    entry: dict[str, Any] = {"phase": phase}
    try:
        reply = ask(phase, prompt, max_tokens)
    except Exception as exc:  # the model is down or slow: no answer, no action
        entry["error"] = f"{type(exc).__name__}: {exc}"[:200]
        reply = None
    entry["reply"] = str(reply if reply is not None else "")[:200]
    entry["seconds"] = round(time.time() - started, 3)
    report["asks"].append(entry)
    return reply


# ---------------------------------------------------------------------------
# The reader
# ---------------------------------------------------------------------------


def _passage(text: str) -> str:
    from app.interpreter import plain

    body = plain(text)
    return body[-PASSAGE_CHARS:] if len(body) > PASSAGE_CHARS else body


def tells_opposite(draft: str, check: dict[str, Any], ask: Ask | None, report: dict[str, Any] | None = None) -> dict[str, Any]:
    """Does ``draft`` tell the opposite of the outcome ``check`` rolled? The engine's answer.

    Returns {"opposite": True | False | None, "told": "success" | "failure" |
    "", "outcome", "attempt", "sentences": [(start, end, sentence)], "asks"}.
    ``opposite`` is True only on a confirmed yes; None when nothing could be
    asked or a reply was unusable (no action is taken on None). On True,
    ``sentences`` are the draft's sentences (offsets into ``draft``) that tell
    the opposite outcome, never the scene's first sentence (the attempt as
    narrated) and never one holding the player's quoted words
    (``report["player_quotes"]``).
    """
    from app.interpreter import _paragraph_of, plain, units, yes_no

    report = report if isinstance(report, dict) else {}
    report.setdefault("asks", [])
    outcome = str((check or {}).get("outcome") or "")
    attempt = attempt_of(check or {})
    told = TOLD_SUCCESS if outcome in NOT_SUCCEEDED else TOLD_FAILURE
    out: dict[str, Any] = {"opposite": None, "told": "", "outcome": outcome, "attempt": attempt,
                           "sentences": [], "asks": report["asks"]}
    text = str(draft or "")
    if ask is None or not text.strip() or not is_reviewable(check):
        return out
    partial = outcome == "partial"
    passage = _passage(text)
    first = yes_no(_ask(ask, report, PHASE_SHOWN, ask_shown(attempt, passage, partial=partial)))
    second = yes_no(_ask(ask, report, PHASE_SHOWN_CHECK, ask_shown_check(attempt, passage, partial=partial)))
    # Shown working and not shown falling short: the draft tells a success.
    # Shown falling short and not working: it tells a failure. Both or neither: unread.
    if first is None or second is None or first == second:
        out["unconfirmed"] = {"working": first, "short": second}
        return out
    shown = TOLD_SUCCESS if first else TOLD_FAILURE
    out["told"] = shown
    if shown != told:
        out["opposite"] = False
        return out
    out["opposite"] = True
    every = units(text)
    quotes = [q.lower() for q in report.get("player_quotes") or [] if q]
    candidates = [u for u in every[1:] if not any(q in plain(u[2]).lower() for q in quotes)][:MAX_UNITS]
    for start, end, sentence in candidates:
        paragraph = plain(_paragraph_of(text, start))
        if yes_no(_ask(ask, report, PHASE_WHICH, ask_which(attempt, paragraph, plain(sentence), told))) is True:
            out["sentences"].append((start, end, sentence))
    return out


def cut_sentences(text: str, picked: list[tuple[int, int, str]]) -> tuple[str, bool]:
    """``text`` with the picked sentences cut, or unchanged (False) when the rest would fall under the floor."""
    from app.interpreter import FLOOR_CHARS, FLOOR_SHARE, _cut, plain

    if not picked:
        return text, False
    cut = text
    for start, end, _sentence in sorted(picked, reverse=True):  # back to front, so offsets hold
        cut = _cut(cut, start, end)
    before, after = len(plain(text)), len(plain(cut))
    if after < FLOOR_CHARS or after < before * FLOOR_SHARE:
        return text, False
    return cut, True
