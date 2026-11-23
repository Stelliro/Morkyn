"""
Quest offers, engine first: the engine finds the line, one small ask fills the
card, a second small ask checks it, and the engine decides the rest.

Why this exists (2026-10-18)
----------------------------
The one-shot quest parser read a whole turn and had to decide, in one JSON
reply, whether work was offered, by whom, what the task was, its steps, its pay,
whether the player took it, and whether it duplicated an open job. Over 141 8B
runs it proposed a job in 355 of 360 calls; 112 were created and a rule was
added after it almost every run (docs/showcase/saltmarrow-8b-findings.md). That
is the shape of a task too hard for the model (CLAUDE.md: simplify the failing
task; engine first, checkers not narrator prompt lines).

The split
---------
1. ``find_offer_candidates``: the engine, with no model, finds the spoken lines
   that could offer work: someone other than the player speaks them
   (``conversation.spoken_lines``), they carry job language (the parser's own
   ``_JOB_RE`` / ``_GIVER_OFFERS_JOB_RE`` vocabulary), they are not a refusal,
   and the known hard shapes (a question back about what work is wanted, a
   bare demand to prove oneself) are dropped here. The speaker is the giver.
2. ``build_fill_prompt``: one small ask per candidate line fills the card from
   *that line alone*: does it offer work, what is the task (in the line's own
   words), a title, the place and pay the line names. No steps: the job's one
   open step is the task as said, and the rest is written as play happens
   (quests.log_job_progress; 8B run 150, T39 filed four invented steps from
   "I've got a job for you, if you're up for it"). It never sees the roster,
   the open quests or the player's acceptance; those are the engine's.
   ``names_a_task``: the engine, not a model, then asks whether the card
   names a thing, place or act that the offering line itself says. A line
   that names none ("a job for you", "you'll be paid well") is no job yet.
3. ``build_check_prompt``: a second small ask answers one question against
   the paragraph: who is to do this task (the player, or the giver). Whether the
   task is in the text is the engine's (``task_in_exchange``): the 8B's "no" lost a
   job its own why described (staged full7, magic T5). The giver doing it, or a task
   not in the exchange, drops the card (staged full5: the
   old "does the giver offer it" said yes to a sales pitch, a welcome, a gift). (The old third question,
   "is it a specific piece of work", said yes to bare offers run after run;
   the engine's naming test above replaced it, 2026-10-22.)
4. The surviving cards go to ``quest_parser.validate_quest_changes`` in the
   legacy proposal shape with ``_checked`` set: grounding, giver resolution,
   duplicates, retold offers, reward caps and the player's own acceptance stay
   where they were.

``run_offer_pass`` and ``run_progress_pass`` take an ``ask(system, user,
max_tokens, phase)`` callable so this module never talks to the model itself;
app/llm.py supplies ``_chat_json``.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from app import quest_parser as qp

FILL_PHASE = "quest_fill"
CHECK_PHASE = "quest_check"
PROGRESS_PHASE = "quest_progress_check"
DEED_PHASE = "quest_deed"
DEED_MAX_TOKENS = 40
FILL_MAX_TOKENS = 260
CHECK_MAX_TOKENS = 90
CANDIDATE_CAP = 3
PROGRESS_CAP = 2

Ask = Callable[..., Any]

# The giver setting the task for one who asked: "You'll need to clear a full
# load" (8B run 47, T2). Working off one's own debt, paying, waiting and proving
# oneself set no task (runs 74, 132).
_SETS_TASK_RE = re.compile(
    r"\byou['’]ll\s+(?:need|have)\s+to\s+(?!work\s+(?:it|that|this|the\s+debt|your\s+debt)\s+off)"
    r"(?!pay\b|wait\b|be\s+careful|prove|show|choose|pick|select|decide)[a-z]+",
    re.I,
)
# A list to choose from is not a task yet: "The guild has a list of tasks.
# You'll need to choose one that fits your skills" filed "Choose a Task" with
# the steps "Choose dockside salvage", "Choose warehouse inventory" (8B run
# 143, T2). The job is the one the player picks, offered when the giver names it.
_CHOOSE_ONE_RE = re.compile(
    r"\b(?:choose|pick|select|decide\s+on|take\s+your\s+pick)\s+(?:one|which|whichever|the\s+one|a\s+task|a\s+job|"
    r"from|between|among|what\s+suits|one\s+that)\b",
    re.I,
)
# A bare demand to prove oneself names no task (8B run 132, T2).
_PROVE_ONLY_RE = re.compile(
    r"\byou(?:['’]ll|\s+will|['’]d|\s+would)?\s+(?:have|need|got)\s+to\s+(?:prove|show)\s+"
    r"(?:yourself|your\s+worth|your\s+mettle|you(?:['’]re|\s+are)\s+worth\s+it)\b",
    re.I,
)
_YES_RE = re.compile(r"^\s*(?:y|yes|true|1)\b", re.I)


def _yes(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value >= 1
    return bool(_YES_RE.match(str(value or "")))


def _paragraph_of(narration: str, line: str) -> str:
    """The paragraph that holds the spoken line; the whole text when none does."""
    probe = qp._ws(line)[:40]
    for paragraph in re.split(r"\n\s*\n", str(narration or "")):
        if probe and probe in qp._ws(paragraph):
            return re.sub(r"\s+", " ", paragraph).strip()
    return re.sub(r"\s+", " ", str(narration or "")).strip()


def _npc_label(npc: dict[str, Any] | None, stranger: str = "", kind: str = "spoken") -> str:
    if kind == "posted":
        return "a posted notice"
    if npc:
        name = str(npc.get("name") or "").strip()
        role = str(npc.get("role") or "").strip()
        return f"{name} ({role})" if role else name or "someone"
    return stranger or "someone the engine does not know yet"


# "You'll find her where the wreckage still floats", "You'll find them at the
# docks": directions to a person or thing, not work (8B runs 111, 48, 55, 99).
_FIND_POINTER_RE = re.compile(
    r"\byou(?:['’]ll|\s+will|\s+might|\s+may|\s+can|\s+should)\s+find\s+(?:him|her|them|it)\b", re.I
)


# Pointed at, not the speaker's own house: "the guild has jobs that pay against
# the ledger" from the guild's tallyman is his offer (8B run 146, T2).
_WORK_ELSEWHERE_RE = re.compile(
    r"\b(?:they|he|she|(?-i:[A-Z][a-z][\w'’-]+))(?:['’]ll|\s+will|\s+might|\s+may|\s+should|\s+could|['’]s|\s+has|\s+have|\s+usually)?\s*"
    r"(?:have|has|got|be\s+(?:hiring|looking\s+for))\s+(?:some\s+|a\s+bit\s+of\s+)?(?:work|a\s+job|jobs|something|hands|runners)\b",
    re.I,
)
_OWN_OFFER_RE = re.compile(
    r"\b(?:i|we)(?:['’]ve|\s+have|['’]ve\s+got|\s+got|['’]d|\s+could|\s+can|\s+need)\s+(?:use\s+)?(?:a\s+|some\s+)?"
    r"(?:job|work|task|errand|hand|someone|you)\b",
    re.I,
)


def _code_veto(line: str, *, asked_for_work: bool) -> str:
    """Why a job-worded line still offers nothing, decided in code; "" when it may."""
    cleaned = qp._offer_text(line)
    if qp._NO_WORK_RE.search(line):
        return "refusal"
    if qp._ASKS_WHICH_WORK_RE.search(line) and not qp._GIVER_OFFERS_JOB_RE.search(line):
        return "asks_what_work"
    if _PROVE_ONLY_RE.search(line) and not qp._GIVER_OFFERS_JOB_RE.search(line) and not qp._JOB_RE.search(cleaned):
        return "prove_only"
    if _CHOOSE_ONE_RE.search(line) and not qp._GIVER_OFFERS_JOB_RE.search(cleaned):
        return "asks_to_choose"
    # The player paying for a service is no job for them (8B run 106, T7:
    # "you're paying for the risk"; runs 82, 96: "if you're willing to pay").
    if qp._PLAYER_PAYS_RE.search(line) and not qp._PAYS_THE_PLAYER_RE.search(line) and not qp._GIVER_OFFERS_JOB_RE.search(cleaned):
        return "player_pays"
    # Work someone else holds: "That's the guild hall. They'll have work for
    # you" filed the speaker's job (8B run 152d, T1). Unless the speaker offers
    # work of their own in the same line.
    if _WORK_ELSEWHERE_RE.search(cleaned) and not _OWN_OFFER_RE.search(cleaned):
        return "work_held_by_someone_else"
    without_pointer = _FIND_POINTER_RE.sub(" ", cleaned)
    if _FIND_POINTER_RE.search(cleaned) and not qp._JOB_RE.search(without_pointer) and not qp._GIVER_OFFERS_JOB_RE.search(cleaned):
        return "pointer_to_someone"
    # A suggestion is no assignment: "Now, let's see if there's anything else
    # worth salvaging ... You might find the name board in there" from the
    # ferryman filed a second wreck job (8B run 147, T29). Nobody who says
    # "let's" or "you might" is handing out work unless they also name pay.
    if _SUGGESTION_RE.search(cleaned) and not qp._GIVER_OFFERS_JOB_RE.search(cleaned) and not _names_pay(cleaned):
        return "suggestion_not_task"
    # A debt read out of a ledger is a fact, not a task: "The guild owes the
    # reeve a sum of thirty gold for the work done on the wreck" filed "Record
    # the Guild's Debt" with invented steps (8B run 148, T75). Only an errand
    # on that debt (collect it, bring it, deliver it) is work.
    if _DEBT_STATEMENT_RE.search(cleaned) and not qp._GIVER_OFFERS_JOB_RE.search(cleaned) and not _ERRAND_VERB_RE.search(cleaned):
        return "debt_statement"
    # A word on work under way is no new job: "You're doing good work,
    # Flat-runner. The guild needs more hands, and you're helping out" from a
    # passing hand filed "Helping Out at the Guild" while the crates were being
    # loaded (8B run 150, T46).
    if _PRAISE_OF_WORK_RE.search(cleaned) and not qp._GIVER_OFFERS_JOB_RE.search(cleaned) and not _names_pay(cleaned):
        return "praise_of_work"
    return ""


_DEBT_STATEMENT_RE = re.compile(
    r"\b(?:owes?|owed|is\s+owed|are\s+owed|in\s+debt\s+to|the\s+debt\s+(?:stands|is|comes)\s+(?:at|to))\b", re.I
)
_PRAISE_OF_WORK_RE = re.compile(
    r"\b(?:good\s+work|well\s+done|keep\s+(?:it|that)\s+up|nice\s+work|fine\s+work|"
    r"you(?:['’]re|\s+are)\s+(?:doing|helping|working|pulling|earning)\b)",
    re.I,
)
_ERRAND_VERB_RE = re.compile(
    r"\b(?:bring|fetch|collect|deliver|find|take|carry|haul|go|get|recover|settle|pay\s+(?:it|him|her|them)|"
    r"call\s+(?:it|the\s+debt)\s+in|see\s+(?:it|that)\s+(?:paid|settled))\b",
    re.I,
)


def _names_pay(text: str) -> bool:
    """The line pays the player or names a sum of coin."""
    if qp._PAYS_THE_PLAYER_RE.search(text):
        return True
    from app import currency, prose_state

    if prose_state.coin_mentions(text):
        return True
    # The coin grammar reads what the prose readers skip: "a copper each way" (staged full3, magic T4).
    found = currency.parse_amount(text, currency.current_set())
    return bool(found and int(found["units"]) > 0)


_SUGGESTION_RE = re.compile(
    # "We could use" / "we might need" is the speaker's own need, not a shared plan: the reeve's "Truth be told, we
    # could use an extra pair of hands ... The River Guild is looking for someone to run some errands" was dropped as
    # a suggestion, so the errand put to the player had no row until the accept (staged full10, persist T1). A
    # suggestion proposes an act ("we could look", "you might find"); a modal before a verb of needing proposes none.
    r"\b(?:let['’]s|let\s+us|we\s+could(?!\s+(?:really\s+)?(?:use|do\s+with)\b)|we\s+might(?!\s+(?:use|need)\b)|"
    r"you\s+might|you\s+could|maybe|perhaps|why\s+don['’]t\s+(?:we|you)|"
    r"shall\s+we|how\s+about|"
    # "You should speak to the guildmaster. He'll know the details" filed a
    # job "Clear Credit with Guild" on the player's own question (8B run 148,
    # T59): advice on whom to see is no assignment.
    r"you\s+should|you['’]d\s+(?:best|better|do\s+well\s+to)|you\s+ought\s+to|your\s+best\s+bet)\b",
    re.I,
)


# A question asked for the speaker's own sake offers nothing: Silas's "Got a
# job for me?" made his next lines a job (8B run 152c, T2). "Want a job?" or
# "Got a job for you, if you want it?" still offers.
_ASKS_FOR_SELF_RE = re.compile(r"[^.!?\"“”]*\b(?:for\s+(?:me|us)|i\s+could\s+use)\b[^.!?\"“”]*\?", re.I)


def _carries_offer(line: str, *, asked_for_work: bool, took_on_work: bool = False, known_speaker: bool = False) -> str:
    """The job language the line carries, as the reason it is a candidate; "" when none."""
    cleaned = _ASKS_FOR_SELF_RE.sub(" ", qp._offer_text(line))
    if qp._GIVER_OFFERS_JOB_RE.search(cleaned):
        return "giver_offers_job"
    if qp._JOB_RE.search(cleaned):
        return "job_words"
    if asked_for_work:
        if qp._AGREES_RE.search(line):
            return "agrees_to_ask"
        if _SETS_TASK_RE.search(cleaned):
            return "sets_the_task"
        # The answer to the player's ask, put to the player, is where the job is
        # whatever its words: Margery's "If you're offering to replace what we
        # lost, that'd be a help" to "is there another job I can do for you"
        # (staged full run 2026-11-22, factions T18) carried no job word and was
        # filed as a world fact. The fill, the naming test and the check decide.
        # Only a person on record: an unknown voice's "You're late" answers nothing.
        if known_speaker and qp._ADDRESS_RE.search(cleaned):
            return "answers_ask_for_work"
    if took_on_work:
        # The player took on work no job on record can be (accepts_unrecorded_work):
        # the other side's answer is where the job's terms are, whatever its
        # words. Edith's "Very well then. First thing to do is clean out the
        # stables" carries no job word (fantasy100 T90). The fill, the naming
        # test and the check still decide.
        return "answers_acceptance"
    return ""


# An unnamed speaker as the narration calls them: "the shopkeeper explains", "The shopkeeper strokes his beard",
# "says the guard". Only a subject before a verb or after a speech verb counts, so "the glade" does not.
_UNNAMED_SUBJECT_RE = re.compile(r"\b[Tt]he\s+([a-z]{3,})\s+(?:[a-z]+ly\s+)?(?:[a-z]+(?:s|ed))\b")
_UNNAMED_AFTER_SPEECH_RE = re.compile(
    r"\b(?:says|said|explains|explained|adds|added|replies|replied|answers|answered|asks|asked|admits|admitted|"
    r"continues|continued|offers|offered)\s+the\s+([a-z]{3,})\b")


def _unnamed_voices(paragraph: str) -> set[str]:
    """The common-noun speakers named outside the quotes of one paragraph ("shopkeeper"), or an empty set."""
    outside = re.sub(r"\[\[[^\]]*\]\]", " ", qp._SPEECH_RE.sub(" ", str(paragraph or "")))
    return set(_UNNAMED_SUBJECT_RE.findall(outside)) | set(_UNNAMED_AFTER_SPEECH_RE.findall(outside))


def _speaker_goes_on(text: str, paragraph: str, last: dict[str, Any]) -> dict[str, Any] | None:
    """The last candidate, when this paragraph is a quotation standing alone right after it; else None. No model.

    A paragraph that is nothing but a quotation is the last speaker going on, as prose sets it: the woman at the
    lodge's "We've been needing someone to fetch supplies ..." and, the next paragraph alone in quotes, "Market
    deliveries can be made early tomorrow ... Pay is a copper piece per trip" were two candidates, so the pay was
    read for neither job and the filed one took the engine's 30500 (staged full9, persist T1).
    """
    if last.get("speaker") is not None or last.get("kind") != "spoken":
        return None
    outside = re.sub(r"[\W_]+", "", qp._SPEECH_RE.sub(" ", str(paragraph or "")))
    if outside or not paragraph:
        return None
    previous = str(last.get("paragraph") or "").split("\n\n")[-1]
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", str(text or "")) if p.strip()]
    for i in range(1, len(paragraphs)):
        if paragraphs[i] == paragraph and paragraphs[i - 1] == previous:
            return last
    return None


def find_offer_candidates(
    narration: str,
    player_input: str = "",
    *,
    npcs: list[dict[str, Any]] | None = None,
    locations: list[dict[str, Any]] | None = None,
    marks: list[dict[str, Any]] | None = None,
    asked_for_work: bool = False,
    took_on_work: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    (candidates, dropped). Each candidate: {"line", "speaker", "stranger", "kind",
    "paragraph", "why"}; each dropped row: {"line", "why"}. No model.

    A candidate is one speaker's quoted speech in one unit of the prose; the
    unit keeps a quotation spanning several sentences together, so "There's a
    job at the docks. A shipment of salted fish needs unloading." is one line.
    """
    text = str(narration or "")
    rows = [n for n in npcs or [] if isinstance(n, dict) and str(n.get("code") or "").strip()]
    by_code = {str(n.get("code") or "").strip(): n for n in rows}
    place_names = [str(p.get("name") or "") for p in locations or [] if isinstance(p, dict)]
    candidates: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _add(line: str, *, code: str, kind: str, why: str, quote: str = "") -> None:
        flat = re.sub(r"\s+", " ", str(line or "")).strip()
        quote = re.sub(r"\s+", " ", str(quote or flat)).strip()
        key = qp._norm(flat)[:80]
        if not flat or key in seen:
            return
        veto = _code_veto(flat, asked_for_work=asked_for_work)
        if veto:
            seen.add(key)
            dropped.append({"line": flat[:240], "why": veto})
            return
        speaker = by_code.get(code) if code else None
        stranger = ""
        if speaker is None and kind != "posted":
            stranger = qp._unknown_offer_speaker(text, quote, rows, place_names)
        seen.add(key)
        voices: set[str] = set()
        if speaker is None and kind == "spoken":
            # One voice the roster has no row for yet, called the same in two paragraphs ("the shopkeeper"
            # explains, "The shopkeeper" strokes his beard), is one person making one offer, as a known speaker's
            # lines across the turn are: "There's a few errands that need tending" and, a paragraph on, "Four,
            # maybe five small packages ... two silver for the job" filed "tend errands" and "deliver small
            # packages" (staged full7, factions T2). A different voice in the other paragraph keeps them apart.
            paragraph = _paragraph_of(text, quote)
            voices = {stranger.lower()} if stranger else _unnamed_voices(paragraph)
            same = next((c for c in candidates if c.get("speaker") is None and c.get("kind") == "spoken"
                         and voices and voices == c.get("_voices")), None)
            if same is None and not voices and candidates:
                same = _speaker_goes_on(text, paragraph, candidates[-1])
            if same is not None:
                same["line"] = f"{same['line']} {flat}"
                if len(quote) > len(str(same.get("quote") or "")):
                    same["quote"] = quote
                paragraph = _paragraph_of(text, quote)
                if paragraph not in same["paragraph"]:
                    same["paragraph"] = f"{same['paragraph']}\n\n{paragraph}"
                return
        candidates.append(
            {
                "line": flat,
                "quote": quote,
                "speaker": speaker,
                "stranger": stranger,
                "kind": kind,
                "paragraph": _paragraph_of(text, quote),
                "why": why,
                "_voices": voices,
            }
        )

    try:
        from app.conversation import spoken_lines

        spoken = spoken_lines(text, rows, player_input)
    except Exception:
        spoken = []
    # One speaker's lines in one paragraph are one offer: Garrick's '"A job,"
    # ... "You'll be fetching salvage from the docks ..."' is read together, and
    # the longest piece is the quote the engine grounds (8B run 103, T4).
    # A known speaker's lines across the whole turn are one candidate too: the
    # tallyman's "You'll need to work it off ..." and, a paragraph on, "There's
    # the salvage contracts ..." cost two fills and two checks (8B run 146, T2).
    # Lines with no known speaker stay per paragraph, since two strangers may speak.
    groups: list[dict[str, Any]] = []
    for entry in spoken:
        line = str(entry.get("line") or "")
        code = str(entry.get("code") or "")
        paragraph = _paragraph_of(text, line)
        same = next(
            (g for g in groups if g["code"] == code and (code or g["paragraph"] == paragraph)), None
        ) if code else (groups[-1] if groups and groups[-1]["code"] == code and groups[-1]["paragraph"] == paragraph else None)
        if same is not None:
            same["lines"].append(line)
            if paragraph not in same["paragraph"]:
                same["paragraph"] = f"{same['paragraph']}\n\n{paragraph}"
        else:
            groups.append({"code": code, "paragraph": paragraph, "lines": [line]})
    for group in groups:
        joined = " ".join(group["lines"])
        why = _carries_offer(joined, asked_for_work=asked_for_work, took_on_work=took_on_work,
                             known_speaker=bool(group["code"]) and group["code"] in by_code)
        if why:
            _add(joined, code=group["code"], kind="spoken", why=why, quote=max(group["lines"], key=len))
    # A posting read aloud: "You read the details aloud: 'Lifting supplies ...'"
    for sentence in qp._SENTENCE_SPLIT.split(text):
        if qp._READ_POSTING_RE.search(sentence) and qp._JOB_RE.search(qp._offer_text(sentence)):
            _add(sentence, code="", kind="posted", why="posting_read")
    # The narrator's own QUEST marks are hints to look at a line, never a card
    # on their own (they carry no quote: 0 of 95 in the 8B runs). The mark's
    # giver's spoken lines, when no candidate is theirs yet, go through the
    # same fill and check as any other line; a mark with no spoken line behind
    # it is dropped, which is where "Salvage Contract" from "You're late,
    # Flat-runner" came from (8B run 44, T1).
    for mark in marks or []:
        if not isinstance(mark, dict) or str(mark.get("op") or "").upper() != "QUEST":
            continue
        giver = qp._resolve_npc(str(mark.get("giver") or ""), rows)
        code = str((giver or {}).get("code") or "")
        if code and any((c.get("speaker") or {}).get("code") == code for c in candidates):
            continue
        if not code and candidates:
            # A giver met this turn is not in the roster yet; their spoken
            # offer is already a candidate under an unknown speaker.
            continue
        theirs = [g for g in groups if code and g["code"] == code]
        if not theirs:
            dropped.append({"line": str(mark.get("title") or "")[:80], "why": "mark_without_a_spoken_line"})
            continue
        group = max(theirs, key=lambda g: len(" ".join(g["lines"])))
        _add(" ".join(group["lines"]), code=code, kind="mark", why="narrator_mark", quote=max(group["lines"], key=len))
    return candidates[:CANDIDATE_CAP], dropped


_FILL_SYSTEM = (
    "You fill in one job card for a role-playing game engine from one spoken line. "
    "Return JSON only, one object. Copy words from the line; never add work the line does not name."
)
_CHECK_SYSTEM = (
    "You check one job card against a passage of story for a game engine. "
    "Answer each question yes or no from the passage alone. Return JSON only, one object."
)
_PROGRESS_SYSTEM = (
    "You check whether a passage of story shows a piece of work finished, for a game engine. "
    "Answer yes or no from the passage alone. Return JSON only, one object."
)
# F195: the work a not-finished job got this turn, as a few words. One question.
_DEED_SYSTEM = "You name work done in a passage of story, for a game engine. Return JSON only, one object."

# No yes/no in the fill: whether the line offers the work is the check's
# "offered" question, asked against the passage. The fill's own offers_work
# flag answered "false" to "There's a job posted for a runner to deliver a
# crate of salvaged tools to the shipwrights" and lost the job (8B run 152b, T8).
FILL_SHAPE: dict[str, Any] = {
    "task": "the work itself, in the speaker's own words",
    "title": "three to eight words naming the work",
    "place": "where the work is, when the line says; else empty",
    "pay": "what is promised for it, in the line's words; else empty",
    "gold": "a number only when the line names an amount of coin, else 0",
}


_FILL_PLACEHOLDERS = qp._shape_strings(FILL_SHAPE)


# A field the fill answered with "there is none": "Task not named", "not specified", "empty", "none" (staged
# full8: magic T4 filed the job "Task not named"; fighting T8's pay was "not specified", persist T10's "empty").
# The reply says the field is empty, so it is empty, as a pasted shape is. Not a list of phrasings of work:
# only the ways of writing "no value".
_SAYS_EMPTY_RE = re.compile(
    r"^\W*(?:none|n/?a|nil|empty|nothing|unknown|unnamed|unspecified|not\s+(?:named|specified|stated|given|mentioned|said)|"
    r"(?:the\s+)?\w+\s+(?:is\s+)?(?:not|never)\s+(?:named|specified|stated|given|mentioned|said))\W*$",
    re.I,
)


def _drop_fill_placeholders(node: Any) -> Any:
    """A field filled with the shape's own wording, or with words for "none", is empty (the 8B pastes shapes back; 8B run 92, T2)."""
    if isinstance(node, dict):
        return {k: _drop_fill_placeholders(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_drop_fill_placeholders(v) for v in node]
    if isinstance(node, str) and (node.strip().lower() in _FILL_PLACEHOLDERS or _SAYS_EMPTY_RE.match(node)):
        return ""
    return node


def build_fill_prompt(
    candidate: dict[str, Any], player_input: str = "", *, locations: list[dict[str, Any]] | None = None
) -> tuple[str, str]:
    """(system, user) for the fill ask: one line, one card."""
    import json

    speaker = _npc_label(candidate.get("speaker"), candidate.get("stranger") or "", candidate.get("kind") or "spoken")
    places = [str(p.get("name") or "") for p in locations or [] if isinstance(p, dict) and p.get("name")][:8]
    payload = {
        "speaker": speaker,
        "line": str(candidate.get("line") or "")[:600],
        "around": str(candidate.get("paragraph") or "")[:700],
        "player_said": qp._player_own_line(str(player_input or ""))[:300],
        "known_places": places,
        "return": FILL_SHAPE,
        "rules": ["Read only the line and what is around it."],
    }
    return _FILL_SYSTEM, json.dumps(payload, ensure_ascii=True)


def _whole_words(text: str, limit: int) -> str:
    """The first sentence when it fits, else whole words up to ``limit``.

    A cut mid-word ("without a bit of pr") went into the job's step, the
    narrator saw it every turn and its people began speaking in cut words ("you
    need a name, a reco.", 8B run 152c, T3).
    """
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    first = re.match(r"(.+?[.!?])(?:\s|$)", text)
    if first and len(first.group(1)) <= limit:
        return first.group(1)
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut or text[:limit]


def parse_fill(raw: Any) -> dict[str, Any] | None:
    """The filled card, or None when the line offers no work or the reply is unusable."""
    data = raw if isinstance(raw, dict) else None
    if data is None:
        try:
            data = qp._loads_loose(str(raw or ""))
        except Exception:
            data = None
    if not isinstance(data, dict):
        return None
    data = _drop_fill_placeholders(qp._drop_placeholders(data))
    # An offers_work flag a reply still carries is not read (see FILL_SHAPE).
    task = re.sub(r"\s+", " ", str(data.get("task") or "")).strip()
    title = re.sub(r"\s+", " ", str(data.get("title") or "")).strip(" .\"'")
    if not task and not title:
        return None
    gold = qp._int(data.get("gold"), 0)
    # Steps a reply still carries are not read: the job's one open step is the
    # task as the line says it, and the rest is written as play happens.
    return {
        "task": task[:400],
        "title": (title or task)[:80],
        "steps": [_whole_words(task or title, 120)],
        "place": re.sub(r"\s+", " ", str(data.get("place") or "")).strip()[:100],
        "pay": re.sub(r"\s+", " ", str(data.get("pay") or "")).strip()[:200],
        "gold": max(0, gold),
    }


# Words that name no thing, place or act of their own: who is spoken to, being
# willing, getting and having, pay and its size, time, and the job words
# themselves (quest_parser._GENERIC_JOB_STEMS). "I've got a job for you, if
# you're up for it" and "You'll be paid well for this" are made of nothing else.
_NO_NAMING_WORDS = frozenset({
    "i've", "i'll", "i'd", "i'm", "you've", "you'll", "you'd", "you're", "we've", "we'll", "we're", "it's", "that's",
    "there's", "here's", "what's", "let's", "don't", "won't", "can't", "isn't", "aren't",
    "got", "get", "gets", "getting", "have", "has", "had", "having", "need", "needs", "needed", "want", "wants",
    "like", "would", "could", "should", "might", "must", "shall", "may", "can", "does", "did", "done", "doing",
    "make", "makes", "made", "say", "said", "tell", "told", "know", "think", "reckon", "suppose", "see", "look",
    "mind", "fancy", "willing", "ready", "interested", "keen", "able", "game", "sure", "maybe", "perhaps",
    "someone", "somebody", "anyone", "anybody", "something", "anything", "nothing", "everything", "everyone",
    "around", "here", "there", "now", "today", "tonight", "tomorrow", "soon", "later", "day", "days", "while",
    "before", "after", "when", "until", "last", "once", "again",
    "only", "even", "also", "too", "very", "really", "quite", "rather", "much", "many", "more", "most", "less",
    "little", "lot", "lots", "bit", "few", "kind", "sort", "way", "well", "good", "fine", "fair", "decent",
    "easy", "hard", "rough", "quick", "steady", "honest", "proper", "right", "real",
    "paid", "pays", "paying", "wage", "wages", "coin", "coins", "gold", "silver", "copper", "money", "reward",
    "rewarded", "price", "worth", "cut", "share", "fee", "hire", "hiring", "hired", "hand", "hands",
    "yes", "aye", "okay", "please", "thanks", "if", "for", "with", "this", "that", "these", "those",
    "yours", "mine", "ours", "theirs", "myself", "yourselves", "ourselves", "lass", "lad", "friend",
    "offer", "offering", "need", "use", "used", "keep", "kept", "busy",
})


def _naming_stems(text: str, drop: set[str] | None = None) -> set[str]:
    """The stems in ``text`` that could name a thing, place or act."""
    out: set[str] = set()
    for word in re.findall(r"[a-z][a-z'’]+", str(text or "").lower().replace("’", "'")):
        if len(word) < 3 or word in _NO_NAMING_WORDS:
            continue
        stem = qp._stem(word)
        if stem in qp._QUEST_STOP_STEMS or stem in qp._GENERIC_JOB_STEMS or (drop and stem in drop):
            continue
        out.add(stem)
    return out


# The speaker's own duty in the first person, with no one else to do it: "I've
# got to see the name on the delivery" was filed as the player's job (the check
# said "offered: yes", 8B run 152b, T12). "I need you to ..." or "I need someone
# to ..." is an ask and stays a candidate.
_OWN_DUTY_RE = re.compile(
    r"^\W*(?:but\s+|and\s+|so\s+)?(?:i|we)(?:['’]ve\s+got\s+to|\s+have\s+got\s+to|\s+have\s+to|\s+need\s+to|\s+must|"
    r"['’]ll\s+have\s+to|\s+got\s+to|['’]d\s+better|\s+should)\s+\w",
    re.I,
)
_SOMEONE_ELSE_RE = re.compile(r"\b(?:you|your|someone|somebody|anyone|a\s+(?:hand|runner|pair\s+of\s+hands))\b", re.I)


def speakers_own_task(task: str) -> bool:
    """The card's task is the speaker's own first-person duty, not work handed to the player."""
    return bool(_OWN_DUTY_RE.search(task or "")) and not _SOMEONE_ELSE_RE.search(task or "")


# What the player must have, not what they are to do: "You need a name, a record,
# and a bit of coin to get started" was filed as a job (8B run 152c, T2). "You
# need to haul the nets in" names an act and stays a task.
_REQUIREMENT_RE = re.compile(
    r"^\W*(?:but\s+|first,?\s+)?you(?:['’]ll|\s+will|['’]d)?\s+(?:need|must\s+have|have\s+to\s+have|require|want)\s+"
    r"(?!to\b)(?:a|an|the|some|your|proof|papers|coin|money|gold|silver|experience|references?|a\s+name)\b",
    re.I,
)


# Proving one's worth is the gate to work, not work: "prove they're worth the
# trouble" was filed as "Prove Your Worth" (8B run 152d, T2).
_PROVING_TASK_RE = re.compile(
    r"^\W*(?:(?:you(?:['’]ll|\s+will)?\s+)?(?:have\s+to|need\s+to|must|got\s+to)\s+)?(?:"
    r"(?:prove|show)\s+(?:me\s+|us\s+|them\s+)?"
    r"(?:yourself|your\s+(?:worth|mettle)|(?:you|they|he|she)(?:['’]re|\s+are|['’]s|\s+is)\s+worth|(?:that\s+)?you\s+can\b)"
    # "earn your place" (8B run 155, T4).
    r"|(?:earn|win)\s+(?:your|a)\s+(?:place|spot|keep|seat|way\s+in|trust)\b)",
    re.I,
)


def requirement_not_task(task: str) -> bool:
    """The card's task only says what the player must have (a name, coin, proof) or must prove."""
    return bool(_REQUIREMENT_RE.search(task or "") or _PROVING_TASK_RE.search(task or ""))


def names_a_task(card: dict[str, Any], candidate: dict[str, Any]) -> list[str]:
    """
    The words of the card that name a thing, place or act and that the
    offering line itself says; [] when there are none (no job yet). No model.

    Replaces the check's "is it a specific piece of work" question, which said
    yes to "I've got a job for you, if you're up for it" (8B run 150, T39) and
    to "You'll be paid well for this" (T72). The task, title and place the
    fill wrote are read against the line: a task the line names is a job; a
    card about crates the line never mentions is the fill's own idea.
    """
    line = str(candidate.get("line") or "")
    speaker = candidate.get("speaker") if isinstance(candidate.get("speaker"), dict) else {}
    # The speaker's own name and trade are who offers, not what is to be done.
    drop = {qp._stem(w) for w in re.findall(r"[a-z]{3,}", f"{speaker.get('name') or ''} {speaker.get('role') or ''}".lower())}
    said = _naming_stems(line, drop)
    if not said:
        return []
    # The task or title has to name it; a place alone is where, not what:
    # "There's always need for helping hands in a town like this" filed
    # "helping hands" on the one word "town" the fill put in its place field
    # (fantasy100 T5).
    proposed = _naming_stems(f"{card.get('task') or ''} {card.get('title') or ''}", drop)
    return sorted(proposed & said)


_WORK_NOUN_RE = re.compile(r"\b(?:work|job|jobs|errands?|tasks?|shifts?|labour|labor|(?:a|extra|spare)\s+hands?)\b", re.I)


def is_a_price_not_a_wage(line: str, *, asked_for_work: bool = False, took_on_work: bool = False) -> bool:
    """The line's sum is a price for things (the Clerk's), not pay for work (the job reader's). No model.

    Direction decides which reader owns a spoken sum (quest_parser.pays_for_work): a sum named for things,
    with no errand put to the player and no work asked for or taken on this turn, is a trade. Osbert's "A silver
    each, for the cheese and the rye. I'll throw in a dozen eggs to make it worth your while." during a pack
    check was filed as the job "Counting Supplies" with a silver owed (staged full7, items T19).
    """
    if asked_for_work or took_on_work:
        return False
    whole = str(line or "")
    text = qp._offer_text(whole)
    if not _names_pay(text):
        return False
    # Work put to the player anywhere in the speaker's lines makes the sum a wage: Ermengarde's debt talk ("Five
    # silvers... That will cover half of what you owe me") and, later, "I could always use an extra hand with the
    # candle-dipping ... Five silvers a day" are one candidate (fantasy100 T55).
    return not (qp.pays_for_work(whole) or _ERRAND_VERB_RE.search(whole) or _SETS_TASK_RE.search(whole)
                or qp._GIVER_OFFERS_JOB_RE.search(whole) or _WORK_NOUN_RE.search(whole))


def task_in_exchange(card: dict[str, Any], candidate: dict[str, Any], player_input: str = "") -> bool:
    """The card's task is said in this exchange (the giver's passage or the player's own line), not added. No model.

    At least half of the task's naming words have to be found in the passage or in what
    the player said to it: a task the player proposed and the giver answered
    with pay is said; a card that grows work neither side named is not.
    """
    speaker = candidate.get("speaker") if isinstance(candidate.get("speaker"), dict) else {}
    drop = {qp._stem(w) for w in re.findall(r"[a-z]{3,}", f"{speaker.get('name') or ''} {speaker.get('role') or ''}".lower())}
    task = _naming_stems(str(card.get("task") or card.get("title") or ""), drop)
    if not task:
        return False
    exchange = " ".join((
        str(candidate.get("paragraph") or ""), str(candidate.get("line") or ""),
        qp._player_own_line(str(player_input or "")),
    ))
    found = task & _naming_stems(exchange)
    # Half is enough: fills retell ("recover the Shattered Tides' cargo" for "a salvage contract ... the
    # Shattered Tides"), and a card that adds work names more that is not there.
    return len(found) * 2 >= len(task)


# The task is the job word itself: "a task that may interest one of your... capabilities" (staged full8, magic
# T4, filed as "Task not named"). What follows the job word is a relative clause or nothing, so no act is named.
_JOB_WORD_TASK_RE = re.compile(
    r"^\W*(?P<pre>(?:[\w'’]+\s+){0,3}?)(?:task|job|work|errand|matter|favou?r|business|offer)s?\b"
    r"(?P<post>\s*(?:(?:that|which)\b.*|(?:for\s+(?:you|someone|somebody|one)|of\s+(?:sorts|some\s+kind))?\W*))$",
    re.I,
)


def task_not_named(card: dict[str, Any]) -> bool:
    """The card's task names no work: it is empty, or it is only the job word ("a task that may interest you"). No model.

    A job row needs a task that can be named from the giver's sentence (the round-8 rule). The fill copies "a task
    that may interest one of your capabilities" as the task when the line names none, and its title said so
    ("Task not named"); the naming test passed on "interest" and "capabilities". The shape decides, not the words:
    a task whose head is the job word with nothing but a relative clause after it is no task yet.
    """
    task = str(card.get("task") or card.get("title") or "").strip()
    if not task:
        return True
    match = _JOB_WORD_TASK_RE.match(task)
    return bool(match) and not _naming_stems(match.group("pre"))


# Grammar that puts work to the one spoken to: "if you can give them a heave", "could you take this", "you'll need
# to haul", "I need you to", "for me". A closed class of address forms, not phrasings of any one job: the engine has
# no record of whom a sentence is said to, and the who-does-it ask answered "the player" for every line put to it
# in staged full8 (fighting T8's "they'll need help unloading", the opening's "We pay taxes to the guild, not you!").
_PUT_TO_YOU_RE = re.compile(
    r"\b(?:if|when|once|unless)\s+you\b"
    r"|\b(?:would|could|can|will|might|won['’]t|wouldn['’]t|couldn['’]t)\s+you\b"
    r"|\byou(?:['’]ll|['’]d|\s+(?:will|would|could|can|might|must|should|need\s+to|have\s+to|got\s+to|are\s+to|"
    r"ought\s+to))\b"
    r"|\b(?:need|needs|want|wants|ask|asking|hire|hiring|pay|paying|get|send|sending)\s+you\b"
    r"|\bfor\s+(?:me|us)\b"
    r"|\b(?:i|we)(?:['’]d|['’]ll|\s+will|\s+would|\s+could)?\s+(?:need|want|like|use)\s+(?!to\b)\w",
    re.I,
)
# The player as the one who wants a thing, not the one who does work: "If you need a pair of mittens while you're out
# and about in this weather, come see me" is a seller's pitch; its "if you" put the mittens to the player as a task
# and Madoc's sales chatter was filed as the job "Fur Salesman" (staged full10, items T38). By grammar, in the same
# closed class as the address forms: "you" as the subject of a want verb with a thing (not "to" + an act) after it is
# the player being served. Such a clause is no address form; "if you want to help, carry these" still is one.
_PLAYERS_WISH_RE = re.compile(
    r"\b(?:if|when|whenever|should)\s+you\s+(?:ever\s+)?(?:need|want|require|fancy|wish\s+for|"
    r"(?:are|['’]re)\s+(?:after|in\s+need\s+of|looking\s+for))\s+(?!to\b)[^,.;!?]*",
    re.I,
)


def put_to_player(card: dict[str, Any], candidate: dict[str, Any], named: list[str] | None = None) -> bool:
    """A sentence of the giver's own line that names the task puts it to the one spoken to. No model.

    The sentence that names the work (holds a naming word the card and the line share) has to be said to the
    player: an address form (``_PUT_TO_YOU_RE``), or it opens on the task's own act, as an order does ("Meet me at
    the gate", "Take this to the mill"). "The merchant caravans are arriving today, and they'll need help
    unloading" names work and puts it to nobody (staged full8, fighting T8).
    """
    speaker = candidate.get("speaker") if isinstance(candidate.get("speaker"), dict) else {}
    drop = {qp._stem(w) for w in re.findall(r"[a-z]{3,}", f"{speaker.get('name') or ''} {speaker.get('role') or ''}".lower())}
    task_stems = _naming_stems(f"{card.get('task') or ''} {card.get('title') or ''}", drop)
    wanted = set(named or []) or task_stems
    for sentence in qp._SENTENCE_SPLIT.split(str(candidate.get("line") or "")):
        flat = re.sub(r"\s+", " ", sentence).strip()
        if not flat or not (_naming_stems(flat, drop) & wanted):
            continue
        if _PUT_TO_YOU_RE.search(_PLAYERS_WISH_RE.sub(" ", flat)):
            return True
        first = re.match(r"\W*([a-z][a-z'’]+)", flat.lower())
        if first and qp._stem(first.group(1)) in task_stems:
            return True
    return False


def players_own_deed(card: dict[str, Any], candidate: dict[str, Any], player_input: str = "") -> bool:
    """The player's own line, in what it does (outside its quotes), already does the card's task. No model.

    Work the player's line acts out this turn is the player's deed, not work someone hands over: Ambrose's "If you
    can give them a good heave" answered "let me help. I put my shoulder to the sagging crates ... and heave them
    back" (staged full8, skills T3), and "Then I try to persuade him to tell me where the toll gate stands" was
    filed as Madoc's job "persuade location of toll gate" (persist T10). At least half the task's naming words in
    the player's acts makes it theirs.
    """
    speaker = candidate.get("speaker") if isinstance(candidate.get("speaker"), dict) else {}
    drop = {qp._stem(w) for w in re.findall(r"[a-z]{3,}", f"{speaker.get('name') or ''} {speaker.get('role') or ''}".lower())}
    task = _naming_stems(str(card.get("task") or card.get("title") or ""), drop)
    if not task:
        return False
    acts = qp._QUOTED_RE.sub(" ", qp._player_own_line(str(player_input or "")))
    found = task & _naming_stems(acts, drop)
    return len(found) * 2 >= len(task)


def build_check_prompt(
    candidate: dict[str, Any], card: dict[str, Any], player_input: str = "",
    open_jobs: list[dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """(system, user) for the check ask: who is to do the task, and is it in the paragraph.

    With ``open_jobs`` (the jobs already offered or taken, by code), a fourth
    question asks which of them, if any, this line tells again: a job retold
    under another name binds by its reference, not by title similarity
    (Stell, 2026-10-18).
    """
    import json

    giver = _npc_label(candidate.get("speaker"), candidate.get("stranger") or "", candidate.get("kind") or "spoken")
    passage = str(candidate.get("paragraph") or candidate.get("line") or "")[:900]
    own = qp._player_own_line(str(player_input or ""))[:300]
    # Who is to do the work, not "does the giver offer it": the 8B said yes to
    # "offer" for a smith's sales pitch ("In need of some work done on your
    # gear?"), an innkeeper's welcome and a gift handed back (staged full5,
    # items T9, factions T6, map T16), since a service, a welcome and a gift
    # are all offered. A job is work the player does; the giver doing it is no
    # job. One plain question with two answers, no new rule.
    payload: dict[str, Any] = {
        "passage": passage,
        "player_said": own,
        "card": {"giver": giver, "title": card.get("title"), "task": card.get("task")},
        "questions": {
            "who_does_it": f"Who is to do this task: the player, or {giver}?",
        },
        "return": {"who_does_it": f"the player, or {_short_label(giver)}", "why": "one short sentence"},
    }
    jobs = [
        {"code": str(j.get("code") or ""), "title": str(j.get("title") or "")[:80], "giver": str(j.get("giver") or "")[:60]}
        for j in open_jobs or [] if isinstance(j, dict) and j.get("code") and j.get("title")
    ][:8]
    if jobs:
        payload["open_jobs"] = jobs
        payload["questions"]["same_job"] = (
            "Is this task one of open_jobs told again, in other words or more detail? If so, which code; if it is new work, none."
        )
        payload["return"]["same_job"] = "a code from open_jobs, or none"
    return _CHECK_SYSTEM, json.dumps(payload, ensure_ascii=True)


def parse_check(raw: Any) -> dict[str, Any]:
    """{"ok": bool, "offered", "in_text", "why"}; an unusable reply is not ok.

    ``offered`` is read from the who-does-it answer (the player is to do the
    work); a reply in the older yes/no shape is still read by its "offered".

    Whether the task is specific is the engine's (``names_a_task``); a
    "specific" key a reply still carries is not read.
    """
    data = raw if isinstance(raw, dict) else None
    if data is None:
        try:
            data = qp._loads_loose(str(raw or ""))
        except Exception:
            data = None
    if not isinstance(data, dict):
        return {"ok": False, "offered": False, "in_text": False, "why": "unusable reply", "same_job": ""}
    verdict = {key: _yes(data.get(key)) for key in ("offered", "in_text")}
    # Only words answer who does it. A JSON true or false (or a number) names nobody: "who_does_it": true was read as
    # the word "True", which names neither side, so Eadric's "If you can carry those bags up to our stockyard, we'll pay
    # you well. Twenty silver for a full cartload" was refused and the job was filed a turn later from the accept, at
    # the engine's 28800 instead of the said 2000 (staged full10, factions T5-T6). Such a reply is undecided.
    raw_who = data.get("who_does_it")
    who = raw_who.strip() if isinstance(raw_who, str) else ""
    if who:
        # The work is offered to the player when the player is the one to do it.
        verdict["offered"] = player_does_it(who)
    same = re.search(r"\bQ\d+\b", str(data.get("same_job") or ""), re.I)
    out = {"ok": all(verdict.values()), **verdict, "why": str(data.get("why") or "")[:200],
           "same_job": same.group(0).upper() if same else ""}
    if who:
        out["who_does_it"] = who[:80]
    # No answer to who does it: the key missing or not words (the 8B wrote false), or the question's own two
    # choices pasted back ("the player, or Benedict"). That decides nothing either way.
    if "offered" not in data and (not who or re.search(r"\bor\b", who, re.I)):
        out["undecided"] = True
    return out


def _short_label(label: str) -> str:
    """The giver's name without the trade in brackets: "Yolande (smith)" -> "Yolande"."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", str(label or "")).strip() or str(label or "")


_PLAYER_DOES_RE = re.compile(r"\b(?:the\s+player|player|you|both|together)\b", re.I)


def player_does_it(answer: str) -> bool:
    """The who-does-it answer names the player (alone, or with the giver); the giver alone is no job for the player.

    An answer that still says "or" is the question's own shape pasted back (the
    8B does that), which decides nothing: no job.
    """
    text = str(answer or "")
    if re.search(r"\bor\b", text, re.I):
        return False
    return bool(_PLAYER_DOES_RE.search(text))


def _verified_retell(code: str, open_jobs: list[dict[str, Any]] | None, candidate: dict[str, Any]) -> str:
    """The open job's code the check named, when it is listed and its giver fits this line's speaker; else ""."""
    code = str(code or "").strip().upper()
    if not code:
        return ""
    job = next((j for j in open_jobs or [] if isinstance(j, dict) and str(j.get("code") or "").upper() == code), None)
    if job is None:
        return ""
    speaker = candidate.get("speaker") if isinstance(candidate.get("speaker"), dict) else None
    giver = str(job.get("giver") or "").strip().lower()
    if speaker and giver:
        who = {str(speaker.get("name") or "").lower(), str(speaker.get("code") or "").lower()}
        first = str(speaker.get("name") or "").split()[0].lower() if str(speaker.get("name") or "").split() else ""
        if giver not in who and (not first or not giver.startswith(first)):
            return ""
    return code


_PAY_IN_OTHER_UNIT_RE = re.compile(r"\b(?:\d+|[a-z]+)(?:[\s-]+[a-z]+)?\s+(?:silver|silvers|copper|coppers|pennies|marks)\b", re.I)
_PAY_IN_GOLD_RE = re.compile(r"\b(?:gold|crowns?)\b", re.I)


def card_to_proposal(candidate: dict[str, Any], card: dict[str, Any], check: dict[str, Any]) -> dict[str, Any]:
    """The legacy proposal shape validate_quest_changes reads, marked as checked."""
    speaker = candidate.get("speaker") if isinstance(candidate.get("speaker"), dict) else None
    if candidate.get("kind") == "posted":
        giver = "the notice board"
    elif speaker:
        giver = str(speaker.get("code") or speaker.get("name") or "")
    else:
        giver = str(candidate.get("stranger") or "")
    quote = str(candidate.get("quote") or candidate.get("line") or "")
    gold = int(card.get("gold") or 0)
    if gold and _PAY_IN_OTHER_UNIT_RE.search(str(candidate.get("line") or "")) and not _PAY_IN_GOLD_RE.search(
            str(candidate.get("line") or "")):
        # "A hundred silver for the job" was owed as 100 gold (8B run 153, T5).
        # The purse is gold; how silver and copper count is not decided, so a
        # sum named in them is no gold owed.
        from app import turn_ledger

        turn_ledger.note("quest", "pay_in_another_unit", title=card.get("title"), gold=gold)
        gold = 0
    return {
        "title": card["title"],
        "summary": card["task"] or card["title"],
        "giver": giver,
        "status": "offered",
        "steps": [{"title": s, "description": s, "location": card.get("place") or ""} for s in card["steps"]],
        # A pay field that names no pay is empty ("They'll want to sign for it",
        # 8B run 152b, T12).
        "reward": {"gold": gold, "xp": 0, "items": [],
                   "text": card.get("pay") if card.get("pay") and _names_pay(str(card.get("pay"))) else ""},
        "difficulty": "normal",
        "timer_turns": 0,
        "offer_line": quote[:300],
        "evidence": quote[:300],
        "_checked": {"why": check.get("why") or "", "found_by": candidate.get("why") or "", "kind": candidate.get("kind")},
        # One step, the task as said; the rest is written as play happens.
        "_steps_from_play": True,
    }


def why_not_a_job(card: dict[str, Any], candidate: dict[str, Any], *, asked_for_work: bool = False,
                  took_on_work: bool = False, player_input: str = "") -> tuple[str, list[str]]:
    """The one condition a job row needs, decided in code before the check is asked: ("", named) when it holds.

    A job row is WORK THE GIVER'S OWN WORDS NAME AND PUT TO THE PLAYER:
      1. a task named from the giver's line (``task_not_named``, ``names_a_task``), which is neither the speaker's own
         duty nor only what the player must have (``speakers_own_task``, ``requirement_not_task``);
      2. put to the player by a cause on record: the player asked for work or took it on this exchange
         (``quest_parser.player_asks_for_work`` / ``answers_last_ask``, ``accepts_unrecorded_work``), it is a posting,
         the giver's line names pay, or a sentence of the giver's line that names the task is said to the player
         (``put_to_player``); and not the player's own deed already done in their line (``players_own_deed``).
    Every quest row made from play comes through here: the offer pass reads spoken lines, an accept of unrecorded
    work reads the answer to it (``took_on_work``), and the narrator's QUEST marks are only hints to a spoken line
    (``find_offer_candidates``; checked mode drops the marks themselves in ``marks_to_merge``). The chatter jobs of
    staged full10 (relationships T7, items T38) met it only through two misread inputs, both fixed at their reader.

    Returns (why_not, named stems); a failure is noted on the turn ledger under the reason's own name.
    """
    from app import turn_ledger

    line = str(candidate.get("line") or "")
    asked = bool(asked_for_work or took_on_work)
    why_not = ""
    if task_not_named(card):
        why_not = "task_not_named"
    elif not asked and players_own_deed(card, candidate, player_input):
        why_not = "players_own_deed"
    elif not (asked or candidate.get("kind") == "posted" or _names_pay(line)) and not put_to_player(card, candidate):
        why_not = "not_put_to_player"
    if why_not:
        turn_ledger.note("quest", f"offer_{why_not}", title=card.get("title"), task=str(card.get("task") or "")[:200],
                         line=line[:200])
        return why_not, []
    # The line has to name what is to be done: a thing, a place or an act the giver's own words say. "I've got a job
    # for you, if you're up for it" filed "Loading the Cargo Crates" (8B run 150, T39) and Nell's "You'll be paid well
    # for this" filed steps out of the player's own line (T72): neither line names anything, so neither is a job yet.
    named = names_a_task(card, candidate)
    if not named:
        turn_ledger.note("quest", "offer_names_no_task", title=card.get("title"), line=line[:200])
        return "no_thing_named", []
    for veto, why in ((speakers_own_task, "speakers_own_task"), (requirement_not_task, "requirement_not_task")):
        if veto(str(card.get("task") or "")):
            turn_ledger.note("quest", f"offer_is_{why}", task=str(card.get("task") or "")[:200])
            return why, named
    return "", named


def run_offer_pass(
    narration: str,
    player_input: str = "",
    *,
    npcs: list[dict[str, Any]] | None = None,
    locations: list[dict[str, Any]] | None = None,
    marks: list[dict[str, Any]] | None = None,
    asked_for_work: bool = False,
    ask: Ask | None = None,
    open_jobs: list[dict[str, Any]] | None = None,
    took_on_work: bool = False,
) -> dict[str, Any]:
    """
    Find, fill, check. Returns {"new": [proposals], "candidates", "dropped", "fills", "checks"}.

    ``open_jobs`` (code, title, giver) are the jobs already offered or taken;
    the check names the one a line tells again, and the proposal carries it as
    ``retells`` so the parser binds by reference.

    ``took_on_work``: the player's line took on work no job on record can be
    (accepts_unrecorded_work); the other side's spoken answer is a candidate.

    ``ask(system, user, max_tokens=..., phase=...)`` returns the model's JSON
    (a dict) or raises. With no ``ask`` nothing is proposed: the engine never
    guesses a card from keywords alone.
    """
    candidates, dropped = find_offer_candidates(
        narration, player_input, npcs=npcs, locations=locations, marks=marks, asked_for_work=asked_for_work,
        took_on_work=took_on_work,
    )
    report: dict[str, Any] = {
        "new": [],
        "candidates": [
            {"line": c["line"][:240], "speaker": str((c.get("speaker") or {}).get("name") or c.get("stranger") or ""),
             "kind": c["kind"], "why": c["why"]}
            for c in candidates
        ],
        "dropped": dropped,
        "fills": [],
        "checks": [],
    }
    if not candidates or ask is None:
        return report
    for candidate in candidates:
        if is_a_price_not_a_wage(str(candidate.get("line") or ""), asked_for_work=asked_for_work,
                                 took_on_work=took_on_work):
            from app import turn_ledger

            report["dropped"].append({"line": str(candidate.get("line") or "")[:240], "why": "price_not_a_wage"})
            turn_ledger.note("quest", "offer_is_a_price", line=str(candidate.get("line") or "")[:200])
            continue
        system, user = build_fill_prompt(candidate, player_input, locations=locations)
        try:
            raw = ask(system, user, max_tokens=FILL_MAX_TOKENS, phase=FILL_PHASE)
        except Exception as exc:
            report["fills"].append({"line": candidate["line"][:120], "error": f"{exc.__class__.__name__}: {exc}"[:200]})
            continue
        card = parse_fill(raw)
        report["fills"].append({"line": candidate["line"][:120], "card": card})
        if card is None:
            continue
        # The task has to be the giver's, not the player's own words said back:
        # Hamon's "Most of them would've asked for a cut" filled a card whose
        # task was the player's "Take me out to the wreck and show me what is
        # buried" (8B run 146, T34).
        own = qp._player_own_line(str(player_input or ""))
        # Unless the giver's own line names the pay: the player asking "whether
        # the guild wants that bread debt collected from Dunmore, and what it
        # pays" and Mira answering "a silver for every coin you bring in, plus
        # a bonus" is a real offer in the player's words (8B run 147, T89).
        # Or unless the player's line took the work on and the giver's answer names it back: "I will carry your
        # message across the bridge to the Rising Tide, @A. What will you pay me for it?" and Juetta's "I'll need
        # that message delivered by day's end" is the job, in the player's words (staged full8, factions T6: the
        # sum, "a soft silver piece", was not read, so the job was dropped and T7's accept took another).
        if (
            (card.get("task") and qp.evidence_found(card["task"], own))
            or (card.get("title") and len(card["title"]) >= 12 and qp.evidence_found(card["title"], own))
        ) and not _names_pay(str(candidate.get("line") or "")) and not (took_on_work and names_a_task(card, candidate)):
            report["fills"][-1]["dropped"] = "task_is_the_players_words"
            continue
        why_not, named = why_not_a_job(card, candidate, asked_for_work=asked_for_work, took_on_work=took_on_work,
                                       player_input=player_input)
        if named:
            report["fills"][-1]["named"] = named
        if why_not:
            report["fills"][-1]["dropped"] = why_not
            continue
        system, user = build_check_prompt(candidate, card, player_input, open_jobs=open_jobs)
        try:
            raw = ask(system, user, max_tokens=CHECK_MAX_TOKENS, phase=CHECK_PHASE)
        except Exception as exc:
            report["checks"].append({"title": card["title"], "error": f"{exc.__class__.__name__}: {exc}"[:200]})
            continue
        check = parse_check(raw)
        if check.pop("undecided", False) and (asked_for_work or took_on_work) and _names_pay(
                str(candidate.get("line") or "")):
            # The check left who does it undecided (staged full9, magic T8: "the player, or Benedict" pasted back
            # for "is there work at your stable for me today? Tell me the task and the pay" answered by "Mostly
            # tending horses, mucking stalls ... Pays a silver piece per day"; the job was lost with no note and
            # the player's accept two turns on had nothing to take). The engine has the answer on record: the
            # player asked for or took on the work this exchange, and the giver's own words name a task and its
            # pay. The task gates above already passed, so the work goes to the one who asked for it.
            from app import turn_ledger

            turn_ledger.note("quest", "offer_check_undecided_asked_and_paid", title=card.get("title"))
            check["offered"] = True
            check["who_does_it"] = "the player (engine: asked for, pay named)"
        # Whether the task is in the text is the engine's: it holds the giver's
        # passage and the player's own line, and reads the card's naming words
        # against them. The 8B answered "in_text": "no" to "saddle this horse and
        # lead it out to the trail" while its own why said "Eldridge asks the
        # player to saddle the horse and lead it out for twenty silver pieces"
        # (staged full7, magic T5): the work was the player's proposal and the
        # giver's line set the pay, so the job was lost and T7's handshake paid
        # an unknown job. The ask keeps its one question, who does the work.
        check["in_text"] = task_in_exchange(card, candidate, player_input)
        check["ok"] = bool(check.get("offered")) and check["in_text"]
        # The engine checks the reference: the code has to be a listed open job,
        # and its giver this line's speaker when both are known.
        retells = _verified_retell(check.get("same_job") or "", open_jobs, candidate)
        if retells and took_on_work:
            # The engine already found that the player's line takes on work no job on record can be
            # (accepts_unrecorded_work), so the answer to it is not an open job told again: "I will carry your
            # deliveries at dawn every day this week" retitled Q1 "Unload Merchant Caravans" to "Deliver
            # packages" and set it active on the check's "same_job: Q1" (staged full8, fighting T44).
            from app import turn_ledger

            turn_ledger.note("quest", "retell_refused_new_work", same_job=retells, title=card.get("title"))
            retells = ""
        check["same_job"] = retells
        report["checks"].append({"title": card["title"], **check})
        if not check["ok"] and not (retells and check.get("in_text")):
            from app import turn_ledger

            # A card the check turned down is dropped on the record, not silently (staged full9, magic T8).
            turn_ledger.note("quest", "offer_check_refused", title=card.get("title"),
                             who_does_it=str(check.get("who_does_it") or "")[:80], in_text=bool(check.get("in_text")))
            continue
        proposal = card_to_proposal(candidate, card, check)
        # The player asked for or took on work in this exchange: the engine's
        # own sign of an offer, which validate_quest_changes reads when its
        # keyword judge finds none in the giver's words (fantasy100 T29, T70).
        proposal["_checked"]["asked"] = bool(asked_for_work or took_on_work)
        if retells:
            proposal["retells"] = retells
        report["new"].append(proposal)
        if len(report["new"]) >= qp.MAX_NEW_PER_TURN:
            break
    return report


def _yes_not_to_giver(line: str, offer: dict[str, Any], npcs: list[dict[str, Any]] | None) -> bool:
    """A bare yes said by code to someone other than this offer's giver (qp.bare_accept_not_to_giver).

    Judged only for an offer row that carries its giver (the engine's lists do: list_open_offers, _open_jobs).
    """
    if "giver_code" not in offer and "giver" not in offer:
        return False
    return qp.bare_accept_not_to_giver(line, giver_code=str(offer.get("giver_code") or ""),
                                       giver_name=str(offer.get("giver") or ""), npcs=npcs)


def typed_accepts(player_input: str, open_offers: list[dict[str, Any]] | None,
                  npcs: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """
    The player's own typed yes to the one offer it can mean, as an update for
    validate_quest_changes (which still checks player_takes_job).

    In legacy mode the one-shot parser proposed these; the checked flow
    proposes no updates of its own, so '"The captain's ledger, then. I'll find
    it."' left the offer standing (8B run 146, T14). A refusal is the engine's
    already (quest_parser.settle_player_answer).
    """
    line = qp._player_own_line(str(player_input or ""))
    offers = [o for o in open_offers or [] if isinstance(o, dict) and str(o.get("status") or "offered") == "offered"]
    if not offers or not qp.player_accepts(line) or qp.player_refuses(line):
        return []
    picked = None
    codes = qp.named_quest_codes(line)
    if codes:
        # The line names the job by code: that job or none (magic T5, 2026-11-22:
        # "I accept @Q2" took Q1, the one offer listed).
        named = [o for o in offers if qp.quest_code_of(o) in codes]
        picked = named[0] if len(named) == 1 else None
    elif len(offers) == 1:
        # The one offer is what a yes means, not what a line offering other work
        # means (staged full6, fighting T33: carrying crates took "watch for tinker"),
        # nor a yes said by code to someone who did not offer it (staged full8, factions T7).
        one = offers[0]
        picked = None if qp.names_other_work(line, one) or _yes_not_to_giver(line, one, npcs) else one
    else:
        named = [o for o in offers if qp._means_this_offer(o, offers, line)]
        picked = named[0] if len(named) == 1 else None
    if picked is None:
        return []
    code = str(picked.get("code") or (f"Q{picked['id']}" if picked.get("id") else picked.get("title") or ""))
    return [{"quest": code, "action": "accept", "evidence": line[:300], "_typed": True}]


def accepts_unrecorded_work(player_input: str, open_jobs: list[dict[str, Any]] | None,
                            npcs: list[dict[str, Any]] | None = None) -> bool:
    """
    The player's own line takes on work that no open job on record can be: the
    giver's answer is then read as the offer, as for a line asking for work.

    An acceptance the engine can bind (the one open offer, a job the line names
    by ``@Qn`` or by its title words) is that job's, and reads nothing new
    (fantasy100 T7 took Q1, T90 named "the skilled labor"). With none, the job
    the player took had no row at all.
    """
    line = qp._player_own_line(str(player_input or ""))
    if not line or not qp.player_accepts(line) or qp.player_refuses(line):
        return False
    jobs = [j for j in open_jobs or [] if isinstance(j, dict)]
    offered = [j for j in jobs if str(j.get("status") or "offered") == "offered"]
    if len(offered) == 1 and not qp.names_other_work(line, offered[0]) and not _yes_not_to_giver(line, offered[0], npcs):
        # The one offer, said to its giver (or to nobody by code), is what the yes takes.
        return False
    refs = {f"Q{n}" for n in re.findall(r"@Q(\d+)\b", line, re.I)}
    if any(str(j.get("code") or "").upper() in refs for j in jobs):
        return False
    words = set(re.findall(r"[a-z]{4,}", line.lower()))
    return not any(qp._title_words(str(j.get("title") or "")) & words for j in jobs)


def marks_to_merge(marks: list[dict[str, Any]] | None, mode: str) -> list[dict[str, Any]]:
    """
    The narrator marks the engine may still fold in after the offer pass.

    In checked mode a QUEST mark was already read as a hint to a spoken line
    (find_offer_candidates) and never becomes a card on its own, so only the
    QUEST_DONE / QUEST_UPDATE marks remain to merge, and validate_quest_changes
    holds those to the same evidence as any other update. The 8B run 142 T2
    showed the apply step merging a bare "Salvage Contract" mark after the
    offer pass had already decided; both merge points use this one rule.
    """
    rows = [m for m in marks or [] if isinstance(m, dict)]
    if str(mode or "") != "checked":
        return rows
    return [m for m in rows if str(m.get("op") or "").upper() != "QUEST"]


# ---------------------------------------------------------------------------
# Progress: a step of an active job shown finished in the prose
# ---------------------------------------------------------------------------
# A step whose result is another's agreement.
_CONSENT_STEP_RE = re.compile(
    r"\b(?:convinc\w*|persuad\w*|talk\s+(?:\w+\s+){0,3}?into|get\s+(?:\w+\s+){0,3}?to\s+(?:agree|let|allow|give|hand|part)|"
    r"win\s+(?:\w+\s+){0,2}?over|bargain\w*|negotiat\w*|make\s+(?:\w+\s+){0,3}?agree|secure\s+(?:\w+\s+){0,2}?(?:agreement|consent|blessing|leave))\b",
    re.I,
)
# Someone other than the player saying yes, in speech or in the narration.
_CONSENT_SHOWN_RE = re.compile(
    r"\b(?:agree[sd]?|agreed|very\s+well|all\s+right|alright|so\s+be\s+it|you\s+may|you\s+can\s+(?:have|take)|"
    r"take\s+it(?:,|\.|\s+then)|it['’]s\s+yours|(?:we|you)\s+have\s+a\s+deal|deal\b|done\b|"
    r"i['’]ll\s+(?:allow|let|permit)|(?:nods|nodding)\s+(?:once|slowly|his|her|their)?\s*(?:assent|agreement|yes)?|"
    r"relent\w*|gives?\s+(?:in|way)|consent\w*|yes\b)",
    re.I,
)


def _others_consent(narration: str, player_input: str = "") -> bool:
    """Does anyone but the player say or show yes in this passage?"""
    text = str(narration or "")
    own = [re.sub(r"\s+", " ", (a or b)).strip().lower()
           for a, b in re.findall(r"\"([^\"]+)\"|“([^”]+)”", qp._player_own_line(str(player_input or "")))]
    for match in re.finditer(r"\"([^\"]+)\"|“([^”]+)”", text):
        quote = (match.group(1) or match.group(2) or "").strip()
        if any(q[:40] in quote.lower() for q in own):
            continue
        tail = text[match.end(): match.end() + 60]
        if re.match(r"\s*,?\s*you\s+(?:say|said|ask|reply|add|answer|offer|tell)\b", tail, re.I):
            continue
        if _CONSENT_SHOWN_RE.search(quote):
            return True
    unspoken = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", text)
    for sentence in qp._SENTENCE_SPLIT.split(unspoken):
        if re.search(r"\byou\b", sentence, re.I) and not re.search(r"\b(?:he|she|they)\b", sentence, re.I):
            continue
        if re.search(r"\b(?:agrees?|agreed|relents?|relented|consents?|consented|nods\s+(?:his|her|their)\s+assent|gives\s+(?:in|way)|hands\s+(?:it|them)\s+over)\b", sentence, re.I):
            return True
    return False


_GENERIC_DONE_RE = re.compile(
    r"\b(?:the|this|that|your|our)\s+(?:work|job|task|errand)(?:['’]s|\s+is|\s+was|\s+has\s+been)\s+"
    r"(?:done|finished|complete|completed|over)\b|\b(?:job|work)\s+well\s+done\b",
    re.I,
)


def find_progress_candidates(
    narration: str, player_input: str = "", *, active: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """
    Sentences that may show a step of an active job done: a result word that is
    not a purpose or a promise (quest_parser._shows_result) in a sentence that
    shares a word with the job's title or its current step. No model.
    """
    out: list[dict[str, Any]] = []
    text = str(narration or "")
    # The player's own words said back by the prose are no result: '"Forty-five
    # gold for the deep dive ... Done," you say' finished "Join a team for a
    # deep dive" (8B run 145, T38). Only what the world shows counts.
    own_quotes = [
        re.sub(r"\s+", " ", (a or b)).strip().lower()
        for a, b in re.findall(r"\"([^\"]+)\"|“([^”]+)”", qp._player_own_line(str(player_input or "")))
        if len((a or b).strip()) >= 12
    ]
    active_now = [q for q in active or [] if isinstance(q, dict) and str(q.get("status") or "active") == "active"]
    for quest in active or []:
        if not isinstance(quest, dict) or str(quest.get("status") or "active") != "active":
            continue
        title = str(quest.get("title") or "")
        step = str(quest.get("current_objective") or quest.get("current_step_title") or "")
        # Words that name every job ("work", "labor", "skilled") tell none: "It's
        # not easy work, but it pays" was work on "Seeking skilled labor! Good
        # pay for honest work" and the offered candle-dipping became its step
        # (fantasy100 T55); "I use my Old Script skill" was work on "skilled
        # labor" and reading a coin became its step (T62).
        words = {w for w in qp._title_words(title) if qp._stem(w) not in qp._GENERIC_JOB_STEMS} | {
            w for w in qp._stems(step) if len(w) >= 4 and w not in qp._GENERIC_JOB_STEMS}
        if not words:
            continue
        handed = _hand_in_paid(quest, words, text, player_input)
        if handed:
            out.append({"quest": quest, "sentence": handed[:400], "step": step, "title": title, "hand_in": True})
            if len(out) >= PROGRESS_CAP:
                break
            continue
        for sentence in qp._SENTENCE_SPLIT.split(text):
            flat = re.sub(r"\s+", " ", sentence).strip()
            # A question inside its closing quote is still one: 'Who wants
            # what, and what it pays?"' was logged as work (sonnet100 T22).
            if not flat or flat.rstrip("\"'”’ ").endswith("?"):
                continue
            if any(q[:40] in flat.lower() for q in own_quotes):
                continue
            # A sentence tagged as the player's speech is theirs however it was split.
            if re.search(r"\byou\s+(?:say|said|ask|asked|reply|replied|add|added|mutter|muttered|call|called|tell|told)\b", flat, re.I):
                continue
            # A result word that is not a purpose ("to find the ship" finds
            # nothing), or the parser's own progress vocabulary ("counts out",
            # "handed over", "pays you").
            if not (qp._shows_result(flat) or qp._PROGRESS_RE.search(flat)):
                continue
            stems = qp._stems(flat) | set(re.findall(r"[a-z]{4,}", flat.lower()))
            # With one job going, "the work is done" is that job: Eda's "The work
            # is done" for "Retrieve the Black Tide's Cargo" named nothing of its
            # title and the job stayed open (8B run 153, T7).
            sole_job_done = len(active_now) == 1 and bool(_GENERIC_DONE_RE.search(flat))
            if not (words & stems) and not any(w in flat.lower() for w in words if len(w) >= 5) and not sole_job_done:
                continue
            # A step that needs someone's yes is done only when they give it:
            # "Convince the Drowned Hand to let you take it" was finished on
            # "You hand the journal over to Rolf" while Veyra had said "Not
            # without a price" (8B run 146, T70). The check is not asked.
            if _CONSENT_STEP_RE.search(step or title) and not _others_consent(text, player_input):
                from app import turn_ledger

                turn_ledger.note("quest", "consent_step_without_a_yes", title=title, step=step)
                break
            out.append({"quest": quest, "sentence": flat[:400], "step": step, "title": title})
            break
        else:
            # The player's own act names the job's work: "push it along the dock
            # to Warehouse 7" on a job "hauling goods from the docks to the
            # warehouses" made no candidate, as the prose said "wagon" and
            # "inside" (8B run 152f, T7). The check still decides finished.
            last = _act_names_the_job(player_input, words, text)
            if last and not (_CONSENT_STEP_RE.search(step or title) and not _others_consent(text, player_input)):
                out.append({"quest": quest, "sentence": last[:400], "step": step, "title": title, "from_act": True})
        if len(out) >= PROGRESS_CAP:
            break
    return out


# The player reports the work done and asks for the pay: "The shift is done; I'll take the two silver you promised."
_REPORTS_DONE_RE = re.compile(
    r"\b(?:done|finished|complete|completed|over)\b|\bi['’]ll\s+take\s+(?:the|my|what)\b|\bpay\s+me\b|"
    r"\b(?:owed|promised)\b|\bhand(?:ing)?\s+(?:it\s+)?in\b",
    re.I,
)
# Someone hands coin over: "She hands them over", "counts out two silver", "presses a purse into your hand".
_HANDS_OVER_RE = re.compile(
    r"\b(?:hands?|handed|gives?|gave|pays?|paid|counts?\s+out|counted\s+out|press(?:es|ed)|drops?|dropped|"
    r"toss(?:es|ed)|slides?|slid|pass(?:es|ed))\b",
    re.I,
)
_COIN_WORD_RE = re.compile(r"\b(?:coins?|purse|pouch|payment|wages?|pay)\b", re.I)


def _hand_in_paid(quest: dict[str, Any], words: set[str], narration: str, player_input: str) -> str:
    """The sentence where coin is handed over for this job, when the player's line just reported it done; else "".

    staged full3, factions T16: "@A, I kept the watch on the road as you asked
    ... The shift is done; I'll take the two silver you promised." and Sibyl
    "returns with two silver coins in her palm. She hands them over". The whole
    line was speech, the prose named no word of "Road Watch" next to a result
    word, and the job stayed open until it was handed in again the next turn.
    The line names the job (its code, or two words of its title or step, in
    the speech too), says it is done, and the prose shows coin handed over.
    """
    own = qp._player_own_line(str(player_input or ""))
    if not own.strip() or qp._PLAYER_NOT_DONE_RE.search(own) or not _REPORTS_DONE_RE.search(own):
        return ""
    code = str(quest.get("code") or "").strip()
    named = bool(code and re.search(rf"@{re.escape(code)}\b", own, re.I))
    if not named:
        stems = qp._stems(own) | set(re.findall(r"[a-z]{4,}", own.lower()))
        named = len({w for w in words if w in stems}) >= 2
    if not named:
        return ""
    unspoken = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", str(narration or ""))
    sentences = [re.sub(r"\s+", " ", s).strip() for s in qp._SENTENCE_SPLIT.split(unspoken)]
    try:
        from app import currency

        cset = currency.current_set()
    except Exception:
        currency, cset = None, None
    for i, sentence in enumerate(sentences):
        if not sentence or not _HANDS_OVER_RE.search(sentence):
            continue
        # The coin may be named one sentence before: "returns with two silver coins in her palm. She hands them over".
        near = f"{sentences[i - 1] if i else ''} {sentence}"
        coin = bool(_COIN_WORD_RE.search(near))
        if not coin and currency is not None:
            try:
                coin = int((currency.parse_amount(near, cset) or {}).get("units") or 0) > 0
            except Exception:
                coin = False
        # Coin the player hands someone is not the pay.
        if coin and not re.match(r"\s*you\b", sentence, re.I):
            return sentence
    return ""


def _act_names_the_job(player_input: str, words: set[str], narration: str) -> str:
    """The prose's last sentence about "you", when the player's act now shares two words with the job; else ""."""
    try:
        from app.act_clauses import acts_now

        own = acts_now(qp._player_own_line(str(player_input or "")))
    except Exception:
        own = qp._player_own_line(str(player_input or ""))
    stems = qp._stems(own) | set(re.findall(r"[a-z]{4,}", own.lower()))
    if len({w for w in words if w in stems or any(s.startswith(w[:5]) for s in stems if len(w) >= 5)}) < 2:
        return ""
    unspoken = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", str(narration or ""))
    yours = [re.sub(r"\s+", " ", s).strip() for s in qp._SENTENCE_SPLIT.split(unspoken)
             if re.search(r"\byou\b", s, re.I) and not s.strip().endswith("?")]
    return yours[-1] if yours else ""


# "you <verb>" where the player is the one acting; "to see you." is not.
_YOU_ACT_RE = re.compile(r"(?<!\bto\s)(?<!\bat\s)(?<!\bsee\s)\byou\s+([a-z]+)(?:\s+([a-z]+ing)\b)?", re.I)
# Talking and going are not work on a job's task.
_NOT_WORK_VERBS = frozenset({
    "say", "ask", "reply", "answer", "tell", "add", "mutter", "call", "nod", "shrug", "smile", "agree", "promise",
    "set", "walk", "head", "leave", "go", "travel", "stride", "start", "begin", "continue", "keep", "make", "turn",
    "pause", "rise", "stand", "follow", "move", "step", "return", "arrive", "reach", "approach", "hear", "see",
    "notice", "feel", "have", "are", "were", "can", "could", "will", "would", "must", "might", "know", "think",
    "wonder", "hope", "want", "plan", "decide", "intend", "try", "need", "don", "do",
})


def _deed_in_passage(deed: str, passage: str) -> bool:
    """The deed's verb is one the passage holds ("Cleared the shed" over "you clear the last of the shed")."""
    words = re.findall(r"[a-z]{3,}", str(deed or "").lower())
    if not words:
        return False
    verb = qp._stem(words[0])
    probe = verb[:5] if len(verb) >= 5 else verb
    return any(qp._stem(w).startswith(probe) for w in re.findall(r"[a-z]{3,}", str(passage or "").lower()))


def _you_work_in(sentence: str) -> bool:
    """The sentence shows the player doing something other than talking, going or sensing."""
    for match in _YOU_ACT_RE.finditer(str(sentence or "")):
        verb = match.group(1).lower()
        gerund = (match.group(2) or "").lower()
        if verb in {"start", "begin", "keep", "continue"} and gerund:
            verb = gerund[:-3]
            if verb in _NOT_WORK_VERBS or gerund in {"walking", "traveling", "travelling", "heading", "striding"}:
                continue
            return True
        stem = re.sub(r"(?:es|s)$", "", verb) if len(verb) > 4 else verb
        if verb in _NOT_WORK_VERBS or stem in _NOT_WORK_VERBS:
            continue
        return True
    return False


def build_progress_prompt(candidate: dict[str, Any], narration: str, player_input: str = "") -> tuple[str, str]:
    import json

    payload = {
        "passage": _paragraph_of(narration, candidate["sentence"])[:900],
        "player_did": qp._player_own_line(str(player_input or ""))[:300],
        "job": {"title": candidate["title"], "current_step": candidate["step"] or candidate["title"]},
        "question": "Does the passage show this step finished, with its result, by the player? "
                    "Setting out, planning, being told about the work, or work still going on is no.",
        "return": {"finished": "yes or no", "why": "one short sentence"},
    }
    return _PROGRESS_SYSTEM, json.dumps(payload, ensure_ascii=True)


def build_deed_prompt(candidate: dict[str, Any], narration: str, player_input: str = "") -> tuple[str, str]:
    import json

    payload = {
        "passage": _paragraph_of(narration, candidate["sentence"])[:900],
        "player_did": qp._player_own_line(str(player_input or ""))[:300],
        "job": candidate["title"],
        "question": "What work on this job did the player do here? A few words starting with the verb, or none.",
        "return": {"work": "a few words, or none"},
    }
    return _DEED_SYSTEM, json.dumps(payload, ensure_ascii=True)


def ask_deed(
    candidate: dict[str, Any], narration: str, player_input: str = "", *, ask: Ask | None = None
) -> tuple[str, str, str]:
    """The work a not-finished job got, as a task phrase: (phrase, refusal, raw answer).

    The engine found the sentence (find_progress_candidates); one small ask
    names the work in a few words; the engine keeps the phrase only when it is
    one (quest_parser.task_phrase_problem: no question, not the player's voice,
    no sentence about the scene, words the text holds). sonnet100: the found
    sentence itself was the step ("He looks at you, his eyes glinting in the
    candlelight.", T37).
    """
    if ask is None:
        return "", "no_ask", ""
    system, user = build_deed_prompt(candidate, narration, player_input)
    try:
        raw = ask(system, user, max_tokens=DEED_MAX_TOKENS, phase=DEED_PHASE)
    except Exception as exc:
        return "", f"ask_failed:{exc.__class__.__name__}", ""
    data = raw if isinstance(raw, dict) else None
    if data is None:
        try:
            data = qp._loads_loose(str(raw or ""))
        except Exception:
            data = None
    answer = str((data or {}).get("work") or "").strip() if isinstance(data, dict) else ""
    problem = qp.task_phrase_problem(answer, narration, player_input, quest=candidate.get("quest"))
    if problem:
        return "", problem, answer[:200]
    return qp.task_phrase(answer), "", answer[:200]


def run_progress_pass(
    narration: str,
    player_input: str = "",
    *,
    active: list[dict[str, Any]] | None = None,
    ask: Ask | None = None,
) -> dict[str, Any]:
    """Find, check. Returns {"updates": [{"quest", "action": "step_done", "evidence"}], "worked", "candidates", "checks"}.

    ``worked``: work on a job the prose shows and the check found not yet
    finished, as {"quest", "evidence", "deed"}; the engine writes the deed (a
    task phrase from ask_deed, one small ask) into a from-play job's steps
    (quest_parser.log_worked). A deed refused as no task phrase is noted and
    nothing is written: the job keeps its open task (F195).
    """
    candidates = find_progress_candidates(narration, player_input, active=active)
    report: dict[str, Any] = {
        "updates": [],
        "worked": [],
        "candidates": [{"title": c["title"], "sentence": c["sentence"][:240]} for c in candidates],
        "checks": [],
    }
    handed = [c for c in candidates if c.get("hand_in")]
    candidates = [c for c in candidates if not c.get("hand_in")]
    for candidate in handed:
        # The player said the job is done and its pay is handed over: that is
        # the hand-in, settled by the engine without the finished? ask.
        from app import turn_ledger

        quest = candidate["quest"]
        ref = str(quest.get("code") or (f"Q{quest['id']}" if quest.get("id") else candidate["title"]))
        report["checks"].append({"title": candidate["title"], "finished": True, "why": "hand_in_paid"})
        # Bound by reference (validate_quest_changes reads ``_bound``): the
        # player's line named this job and said it is done, so the coin sentence
        # is this job's pay without naming the job itself. The done check's "is
        # the quote about this job" refused "he counts out a small pile of coins
        # from his till" for "@Q1 ... The work is finished; I'll take my pay"
        # (staged full5, factions T5). The player's own "not yet" still stands.
        report["updates"].append({"quest": ref, "action": "complete", "evidence": candidate["sentence"][:300],
                                  "_checked": {"why": "reported done and paid"}, "_bound": "hand_in"})
        turn_ledger.note("quest", "hand_in_paid", quest=ref, sentence=candidate["sentence"][:200])
    if not candidates or ask is None:
        return report
    for candidate in candidates:
        system, user = build_progress_prompt(candidate, narration, player_input)
        try:
            raw = ask(system, user, max_tokens=CHECK_MAX_TOKENS, phase=PROGRESS_PHASE)
        except Exception as exc:
            report["checks"].append({"title": candidate["title"], "error": f"{exc.__class__.__name__}: {exc}"[:200]})
            continue
        data = raw if isinstance(raw, dict) else None
        if data is None:
            try:
                data = qp._loads_loose(str(raw or ""))
            except Exception:
                data = None
        finished = isinstance(data, dict) and _yes(data.get("finished"))
        why = str((data or {}).get("why") or "")[:200] if isinstance(data, dict) else "unusable reply"
        report["checks"].append({"title": candidate["title"], "finished": bool(finished), "why": why})
        quest = candidate["quest"]
        if not finished:
            if candidate.get("from_act") and not _you_work_in(candidate["sentence"]):
                # The sentence came from the player's act, not from prose that
                # shows work on the job, and in it the player only talks, goes
                # or does nothing: it is good for asking "finished?", but it
                # holds no deed. The deed ask then named the player's plan as
                # done: "Delivered letter, left town" on "you say, nodding at
                # the parchment", "Walked" on Nicol stepping out, "Tracked to
                # mansion" on "You set out along the forked track" (factions
                # stage 2026-11-18, T11, T16, T17). "You start searching
                # through the debris" is work and still asks (sonnet100 T24).
                # A finish still needs the check's yes.
                from app import turn_ledger

                report["checks"][-1]["deed_refused"] = "no_work_shown"
                turn_ledger.note("quest", "deed_not_shown", title=candidate["title"],
                                 sentence=candidate["sentence"][:200])
                continue
            if isinstance(data, dict):
                deed, problem, answer = ask_deed(candidate, narration, player_input, ask=ask)
                report["checks"][-1]["deed"] = deed or ""
                if problem:
                    from app import turn_ledger

                    report["checks"][-1]["deed_refused"] = problem
                    turn_ledger.note("quest", "deed_not_a_task_phrase", title=candidate["title"], why=problem,
                                     answer=answer, sentence=candidate["sentence"][:200])
                    continue
                if not candidate.get("from_act") and not _deed_in_passage(
                        deed, _paragraph_of(narration, candidate["sentence"])):
                    # The deed is the work the found passage shows. "Meditated"
                    # came from the player's line while the passage only had
                    # Eadric telling of a message to carry, and it was filed as
                    # a done step on the message job (staged full3, magic T15).
                    from app import turn_ledger

                    report["checks"][-1]["deed_refused"] = "not_in_passage"
                    turn_ledger.note("quest", "deed_not_in_passage", title=candidate["title"], deed=deed,
                                     sentence=candidate["sentence"][:200])
                    continue
                report["worked"].append({
                    "quest": str(quest.get("code") or (f"Q{quest['id']}" if quest.get("id") else candidate["title"])),
                    "evidence": candidate["sentence"][:300],
                    "deed": deed,
                })
            continue
        report["updates"].append(
            {
                "quest": str(quest.get("code") or (f"Q{quest['id']}" if quest.get("id") else candidate["title"])),
                "action": "step_done",
                "evidence": candidate["sentence"][:300],
                "_checked": {"why": why},
            }
        )
    return report
