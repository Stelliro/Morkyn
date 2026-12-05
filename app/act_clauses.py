"""Which parts of the player's own line are things the player does now.

One reading, by grammar, for every engine reader that turns the player's line
into an act: the dice (skill_checks), the body's cost (player_resources), the
clock and the act families (prose_state.declared_act), and whether the line
asks to go somewhere (world._unasked_unshown_move).

The line is split into clauses and each clause is judged by its form, not by
its verb (fault log F153, F171, F179):

- speech: words inside the player's quotes are said, not done;
- condition: a clause led by if / unless / once / whether / when / before /
  until is a case or a goal, not the act ("when the reef comes in sight",
  "until I find him", "before I agree to anything");
- plan: a modal or a wish ("I could", "I should", "I want to", "I plan to"),
  or a future with a later time ("I'll polish them after lunch");
- reported: what follows tell / ask / order / promise / let ... to / that /
  I'll is someone else's act or a message ("tell Nell I'll take the matter to
  the reeve", "ask Rafe to hold the skiff");
- question: a narrated question ("is this the reeve's office?");
- mental: an act whose object is placed in the mind ("fix it in my memory",
  "commit the name to memory");
- denied: a clause the player negates ("I don't draw my knife").

A bare future with no later time ("I'll take the crate up") is how many
players write what they do now; it counts as now unless another clause of the
same line is plainly done now, in which case it is the plan after the act.
Where that stays undecided, an optional injected ask (one yes/no question)
can settle it; it is off by default and tests use a fake.

Blanked clauses are replaced with spaces, so offsets into the line still hold.
"""
from __future__ import annotations

import re
from typing import Any, Callable

_AP = "['’]"

# Quoted speech: straight or curly, never across a blank line.
_QUOTE_RE = re.compile(r'"[^"\n]*(?:"|$)|“[^”\n]*(?:”|$)', re.M)
_MASK = "\x01"

# Clause boundaries inside a sentence.
_HARD_STOP_RE = re.compile(r"[.!?;\n]+|:\s|\s[-–—]+\s|—")
_COMMA_RE = re.compile(r",")
_SUBORDINATOR = (
    r"if|unless|once(?!\s+(?:more|again|over))|whether|when|whenever|before|until|till|"
    r"as\s+soon\s+as|in\s+case|so\s+that"
)
_COORDINATOR = r"and\s+then|and|then|but|or|so|while"
_LEAD_RE = re.compile(rf"^\s*(?:(?P<sub>{_SUBORDINATOR})|(?P<co>{_COORDINATOR}))\b", re.I)
# A connector inside a stretch starts a new clause.
_CONNECTOR_RE = re.compile(rf"\s(?=(?:{_SUBORDINATOR}|{_COORDINATOR})\b)", re.I)
_PLAYER_SUBJECT_RE = re.compile(r"\b(?:i|we)\b(?!" + _AP + r"(?:d|ve)\b)", re.I)
_ANY_SUBJECT_START_RE = re.compile(
    r"^\s*(?:i|we|you|he|she|they|it|there|the|a|an|this|that|[A-Z][\w'’-]*)\b"
)

# Moods.
_MODAL_RE = re.compile(
    r"^\s*(?:i|we)\s+(?:would|could|should|might|may|must|can|ought\s+to)\b"
    r"|^\s*(?:i|we)" + _AP + r"d\b(?!\s+(?:better|rather)\b)",
    re.I,
)
_WISH_RE = re.compile(
    r"^\s*(?:i|we)\s+(?:(?:really|still|just)\s+)?(?:plan|planned|intend|intended|mean|meant|hope|hoped|want|wanted|"
    r"wish|wished|would\s+like|" r"am\s+planning|am\s+hoping|am\s+meaning|'m\s+planning|'m\s+hoping)\s+to\b",
    re.I,
)
_FUTURE_RE = re.compile(
    r"^\s*(?:i|we)(?:" + _AP + r"ll|\s+will|\s+shall|\s+am\s+going\s+to|" + _AP + r"m\s+going\s+to|"
    r"\s+are\s+going\s+to|" + _AP + r"re\s+going\s+to|\s+am\s+gonna|" + _AP + r"m\s+gonna)\b",
    re.I,
)
_LATER_RE = re.compile(
    r"\b(?:later|tomorrow|tonight|soon|someday|one\s+day|next\s+\w+|after\s+(?:lunch|dinner|supper|breakfast|dark|dusk|"
    r"this|that|the\s+\w+)|in\s+the\s+morning|at\s+(?:first\s+light|dawn|dusk|sundown|sunset|noon|midnight|low\s+tide|"
    r"high\s+tide)|by\s+(?:dusk|nightfall|morning|tomorrow))\b",
    re.I,
)
_NOW_WORD_RE = re.compile(r"\b(?:now|right\s+away|at\s+once|immediately|straight\s+away|here\s+and\s+now)\b", re.I)
_SUBORDINATE_IN_RE = re.compile(r"\b(?:if|unless|once(?!\s+(?:more|again|over))|whether|in\s+case)\b", re.I)
_QUESTION_LEAD_RE = re.compile(
    r"^\s*(?:is|are|was|were|am|do|does|did|can|could|will|would|should|shall|may|might|have|has|had|"
    r"who|whom|whose|what|where|when|why|how|which)\b",
    re.I,
)
# What follows a word of telling, asking or allowing is the message or the
# other's act: "tell Nell I'll take the matter to the reeve", "ask Rafe to
# hold the skiff", "let me know when it's done".
_REPORTED_RE = re.compile(
    r"\b(?:tell|tells|told|telling|ask|asks|asked|asking|order|orders|ordered|beg|begs|begged|urge|urges|urged|"
    r"remind|reminds|reminded|warn|warns|warned|promise|promises|promised|instruct\w*|"
    r"let|lets|say|says|said|swear|swore|agree|agrees|agreed|offer|offers|offered)\b"
    # The one told may be a code and a place code ("tell @A in #L1 that I will sell him
    # the dried meat tomorrow", fantasy100 T98).
    r"(?:\s+(?!(?:to|that|if|whether|i|we|and|then|but|or|while)\b)[@#!&]?[\w'’-]+){0,4}?"
    r"\s+(?=(?:to|that|if|whether|what|where|when|why|how|i|we|i" + _AP + r"ll|we" + _AP + r"ll)\b)",
    re.I,
)
# "to" before the one spoken to is no message: "I say goodbye to Amabilia and step back out
# onto the street" (census run 4, T8) blanked the step out as what was said, and the player
# stayed in the bakery. A message is "to" and a verb ("ask Rafe to hold the skiff"); the
# hearer is "to" and a name, a code or a determiner or object pronoun.
_TO_HEARER_RE = re.compile(
    r"to\s+(?:[@#][\w]|[A-Z]|(?i:the|a|an|my|your|his|her|their|our|its|him|them|us|me|everyone|everybody|all|each)\b)"
)
_LET_ME_KNOW_RE = re.compile(r"\blet\s+(?:me|us)\s+(?:know|hear)\b", re.I)
# The act after letting or watching someone is theirs (grammar: the object's
# bare infinitive): "I let him leave", "I watch her go", "allow @B to pass"
# (staged run 2026-11-23 full6, magic T14: "I let him leave" read as the player
# travelling and walked the marker four tiles). Only a person as the object; a
# tail that takes the player along ("let him lead me to the inn") stays.
_OTHERS_ACT_RE = re.compile(
    r"\b(?:let|lets|letting|allow|allows|allowed|allowing|permit|permits|permitted|watch|watches|watched|watching)\s+"
    r"(?:him|her|them|@[A-Za-z]\w*|(?-i:[A-Z][\w'’-]+))\s+",
    re.I,
)
# The same grammar with a thing as the object (staged full7 magic T2: "letting a small flame dance on my
# fingertips" rolled the player's performance, opposed, and its botch lowered trust). What the thing does
# is the thing's act. Only let / allow / permit: "watch the road" is the player's own looking.
_THINGS_ACT_RE = re.compile(
    r"\b(?:let|lets|letting|allow|allows|allowed|allowing|permit|permits|permitted)\s+(?:a|an|the|some|its)\s+",
    re.I,
)
# A purpose told with "to <verb>": why the player does the act, not a second
# act ("sleep through the night, eight hours, to mend"). acts_now blanks it after
# a rest verb, so the dice do not roll the purpose (player_resources.recovery_kind
# already keeps it out of the body's cost).
# Grammar: the purpose opens its own clause (after a comma, or "in order to" / "so as to"); a "to" inside the
# clause is where the act goes ("at first light go down to Rafe's boat") or its object and stays.
PURPOSE_RE = re.compile(r"(?:(?<=,)\s*|\b(?:in\s+order|so\s+as)\s+)to\s+(?-i:[a-z]+)\b(?!\s*['’]s)", re.I)


def others_acts_after_let_blanked(text: str) -> str:
    """``text`` with the act after "let/allow/watch <person>" blanked (offsets kept), unless it takes the player
    along. The same reading acts_now applies, for readers that need the rest of the line whole."""
    source = str(text or "")
    chars = list(source)
    things = list(_THINGS_ACT_RE.finditer(source))
    for m in list(_OTHERS_ACT_RE.finditer(source)) + things:
        tail_end = _clause_end(source, m.end())
        if m in things:
            # The thing's act ends where the player's next act starts: "let the rope down the well and
            # climb after it" keeps the climb.
            joined = re.search(r"\s+(?:and|then)\s+", source[m.end():tail_end], re.I)
            if joined:
                tail_end = m.end() + joined.start()
            if not source[m.end():tail_end].strip():
                continue
            for i in range(m.end(), tail_end):
                if not chars[i].isspace():
                    chars[i] = " "
            continue
        if not re.search(r"\b(?:me|us|myself|ourselves)\b", source[m.end():tail_end], re.I):
            for i in range(m.end(), tail_end):
                if not chars[i].isspace():
                    chars[i] = " "
    return "".join(chars)


def purpose_blanked(text: str) -> str:
    """``text`` with its "to <verb>" purpose clauses blanked (offsets kept)."""
    return PURPOSE_RE.sub(lambda m: " " * len(m.group(0)), str(text or ""))


def _rest_verb_end(text: str) -> int:
    """Where the line's first rest, sleep, meditation or wait verb ends, or -1."""
    try:
        from app.player_resources import _MEDITATE_RE, _REST_RE, _SLEEP_RE, _WAIT_RE
    except Exception:
        return -1
    low = str(text or "").lower()
    ends = [m.end() for rx in (_SLEEP_RE, _REST_RE, _MEDITATE_RE, _WAIT_RE) for m in [rx.search(low)] if m]
    return min(ends) if ends else -1


# An act whose object is put in the mind: "fix it in my memory", "commit the name to memory".
_MENTAL_RE = re.compile(
    r"\b(?:fix|set|hold|keep|lock|burn|etch|sear|commit|file|store|carve|press|stamp|engrave|lodge|tuck)\w*"
    r"(?:\s+[\w'’-]+){0,4}?\s+(?:in|into|to|on)\s+(?:(?:my|our|his|her|their|your)\s+)?(?:own\s+)?"
    r"(?:memory|memories|mind|head|heart|thoughts)\b",
    re.I,
)

# A gerund that describes a thing or a time is no act now: "search the hold for
# anything worth hauling back" rolled athletics for "hauling back" (8B run 152e,
# T8). Not "for": "I head out for fishing" is the act.
_GERUND_COMPLEMENT_RE = re.compile(
    r"\b(?:worth|without|instead\s+of|besides|before|after)\s+[\w'’-]+ing\b"
    r"(?:\s+(?:back|up|out|down|off|away|over|in|on|home))?",
    re.I,
)

# An act the player stops is no act now: "I sheathe my knife ... stop fighting"
# rolled an attack and charged a fight (full2 factions T16). The verb of ceasing
# and the gerund it takes go; the rest of the clause (the sheathing) stays.
_CEASE_RE = re.compile(
    r"\b(?:stop|stops|stopped|stopping|cease|ceases|ceased|quit|quits|break\s+off|breaks\s+off|"
    r"give\s+up|gives\s+up|leave\s+off|no\s+more)\s+(?:all\s+(?:the\s+)?|the\s+|this\s+|our\s+|my\s+)?[\w'’-]+ing\b",
    re.I,
)

# The player standing down from a fight, in their own act or their own words: "I yield", "I will not fight
# you any more", "I've no wish to fight further", "I lower my fists" (full3 fighting T43, magic T13: the fight
# stayed open until the quiet timeout). First person only: "Yield!" said at a foe is no yield of theirs.
_STAND_DOWN_RE = re.compile(
    r"\b(?:i|i['’]ll|i\s+will|i\s+do|we)\s+(?:now\s+)?(?:yield|surrender|give\s+up|concede|submit|stand\s+down|back\s+down)\b"
    r"(?!\s+(?:the|your|my|his|her|their|a|an)\s)|"
    r"\b(?:i|we)\s*(?:['’]ve|\s+have)?\s+(?:got\s+)?no\s+(?:wish|desire|will|quarrel|reason|stomach)\s+to\s+(?:fight|keep\s+fighting|hurt)\b|"
    r"\b(?:i|we)\s+(?:will\s+not|won['’]t|do\s+not|don['’]t|shall\s+not|refuse\s+to)\s+(?:want\s+to\s+)?(?:fight|keep\s+fighting)\b|"
    r"\b(?:i|we)\s+(?:\w+\s+(?:and|,)\s+)?(?:lower|lowers|drop|drops|sheathe|sheathes|put\s+away|unclench)\s+(?:my|our)\s+"
    r"(?:fists?|hands?|guard|weapons?|blades?|swords?|knife|knives|axe|club|staff|dagger)\b|"
    r"\bwith\s+my\s+hands\s+open\b|"
    r"\b(?:i|we)\s+(?:stop|stopped|cease|quit)\s+fighting\b|"
    r"\bno\s+more\s+fighting\b",
    re.I,
)
_NOT_STANDING_DOWN_RE = re.compile(r"\b(?:never|not)\s+(?:yield|surrender|give\s+up|back\s+down|stand\s+down)\b", re.I)


def stands_down(line: str) -> bool:
    """The player's line stands down from the fight (yields, will not fight on, lowers their guard)."""
    text = str(line or "")
    if not text.strip() or _NOT_STANDING_DOWN_RE.search(text):
        return False
    return bool(_STAND_DOWN_RE.search(text))


NOW = "now"
SOFT_FUTURE = "soft_future"

NowAsk = Callable[[str, str], "bool | None"]
_now_ask: NowAsk | None = None


def set_now_ask(fn: NowAsk | None) -> None:
    """Install (or remove) the one-question ask for an undecided future.

    fn(line, clause) -> True (doing it now), False (not now) or None (no answer).
    Off by default; the question is NOW_QUESTION.
    """
    global _now_ask
    _now_ask = fn


NOW_QUESTION = "Is the player doing this now? Answer yes or no."


def _negated_spans(masked: str) -> list[tuple[int, int]]:
    try:
        from app.prose_state import _NEGATED_CLAUSE_RE
    except Exception:
        return []
    return [(m.start(), m.end()) for m in _NEGATED_CLAUSE_RE.finditer(masked)]


def _mask_speech(text: str) -> str:
    return _QUOTE_RE.sub(lambda m: _MASK * len(m.group(0)), text)


def _stretches(masked: str) -> list[tuple[int, int, bool]]:
    """(start, end, is_question) for each stretch between hard stops and commas."""
    out: list[tuple[int, int, bool]] = []
    pos = 0
    for stop in list(_HARD_STOP_RE.finditer(masked)) + [None]:
        end = stop.start() if stop else len(masked)
        sentence_q = bool(stop and "?" in stop.group(0))
        seg_start = pos
        for comma in list(_COMMA_RE.finditer(masked, pos, end)) + [None]:
            seg_end = comma.start() if comma else end
            out.append((seg_start, seg_end, sentence_q))
            seg_start = (comma.end() if comma else end)
        pos = stop.end() if stop else len(masked)
    return out


def _sentence_around(masked: str, start: int, end: int) -> str:
    """The whole sentence a comma-stretch sits in (stops, not commas)."""
    left = max(masked.rfind(ch, 0, start) for ch in ".!?;\n")
    stops = [i for i in (masked.find(ch, end) for ch in ".!?;\n") if i >= 0]
    return masked[left + 1: min(stops) if stops else len(masked)]


def _split_connectors(masked: str, start: int, end: int) -> list[tuple[int, int]]:
    cuts = [start]
    for m in _CONNECTOR_RE.finditer(masked, start, end):
        if m.end() > start + 1:
            cuts.append(m.end())
    cuts.append(end)
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if b > a]


def _split_subordinate(masked: str, start: int, end: int) -> list[tuple[int, int]]:
    """A clause led by when/if/until runs to the main clause's own "I":
    "When the reef comes in sight I ask Rafe" is two clauses."""
    piece = masked[start:end]
    lead = _LEAD_RE.match(piece)
    if not lead or not lead.group("sub"):
        return [(start, end)]
    rest_at = lead.end()
    subjects = list(_PLAYER_SUBJECT_RE.finditer(piece, rest_at))
    if subjects and not piece[rest_at: subjects[0].start()].strip():
        subjects = subjects[1:]  # "until I find him": the clause's own subject
    if not subjects:
        return [(start, end)]
    cut = start + subjects[0].start()
    return [(start, cut), (cut, end)]


def read_clauses(line: str) -> list[dict[str, Any]]:
    """Each clause of the player's own line with its mood.

    [{"start", "end", "text", "mood"}], mood one of now, soft_future, plan,
    condition, reported, question, mental, denied, speech.
    """
    text = str(line or "")
    masked = _mask_speech(text)
    clauses: list[dict[str, Any]] = []
    for s_start, s_end, is_q in _stretches(masked):
        main_mood = NOW
        for c_start, c_end in _split_connectors(masked, s_start, s_end):
            for a, b in _split_subordinate(masked, c_start, c_end):
                body = masked[a:b]
                if not body.strip(" \t" + _MASK):
                    if _MASK in body:
                        clauses.append({"start": a, "end": b, "text": text[a:b], "mood": "speech"})
                    continue
                lead = _LEAD_RE.match(body)
                core = body[lead.end():] if lead else body
                fresh_subject = bool(_ANY_SUBJECT_START_RE.match(core.replace(_MASK, " ").lstrip()))
                if lead and lead.group("sub"):
                    mood = "condition"
                elif is_q and _QUESTION_LEAD_RE.match(core.replace(_MASK, " ")):
                    mood = "question"
                elif _MODAL_RE.match(core) or _WISH_RE.match(core):
                    mood = "plan"
                elif _FUTURE_RE.match(core):
                    sentence = _sentence_around(masked, s_start, s_end)
                    if _NOW_WORD_RE.search(core):
                        mood = NOW  # "I'll pay the three gold now"
                    elif _LATER_RE.search(sentence) or _SUBORDINATE_IN_RE.search(sentence):
                        # A later time, or a case it waits on ("If the guard sees me I'll run").
                        mood = "plan"
                    else:
                        mood = SOFT_FUTURE
                elif lead and lead.group("co") and not fresh_subject:
                    mood = main_mood  # "I'll go down and ask him": the ask shares the future
                else:
                    mood = NOW
                if mood != "condition":
                    main_mood = mood
                clauses.append({"start": a, "end": b, "text": text[a:b], "mood": mood})
    return clauses


def _blank(chars: list[str], start: int, end: int, keep_speech: bool, masked: str) -> None:
    for i in range(max(0, start), min(len(chars), end)):
        if keep_speech and masked[i] == _MASK:
            continue
        if chars[i] != "\n":
            chars[i] = " "


def acts_now(
    line: str,
    *,
    keep_speech: bool = False,
    keep_questions: bool = False,
    ask: NowAsk | None = None,
) -> str:
    """The player's line with every clause that is not done now blanked out.

    keep_speech=True keeps the quoted words (for readers that judge talk);
    otherwise speech is blanked too. keep_questions=True keeps a narrated
    question (the dice: "what is the ring worth?" is an appraisal asked).
    Offsets into the line are preserved.
    """
    text = str(line or "")
    if not text.strip():
        return text
    masked = _mask_speech(text)
    chars = list(text)
    clauses = read_clauses(text)
    any_now = any(c["mood"] == NOW and re.search(r"[a-z]{2,}", c["text"], re.I) for c in clauses)
    asker = ask if ask is not None else _now_ask
    for clause in clauses:
        mood = clause["mood"]
        if mood == "speech":
            if not keep_speech:
                _blank(chars, clause["start"], clause["end"], False, masked)
            continue
        if mood == SOFT_FUTURE:
            if any_now:
                mood = "plan"
            elif asker is not None:
                try:
                    answer = asker(text, clause["text"])
                except Exception:
                    answer = None
                if answer is False:
                    mood = "plan"
        if mood == "question" and keep_questions:
            continue
        if mood not in {NOW, SOFT_FUTURE}:
            _blank(chars, clause["start"], clause["end"], keep_speech, masked)
    out = "".join(chars)
    masked_out = "".join(_MASK if masked[i] == _MASK else ch for i, ch in enumerate(out))
    # Inside the kept clauses: the reported tail, "let me know", the mental act, the denied clause.
    spans: list[tuple[int, int]] = []
    for m in _REPORTED_RE.finditer(masked_out):
        if _TO_HEARER_RE.match(masked_out, m.end()):
            continue
        tail_end = _clause_end(masked_out, m.end())
        spans.append((m.end(), tail_end))
    for m in _LET_ME_KNOW_RE.finditer(masked_out):
        spans.append((m.start(), _clause_end(masked_out, m.start())))
    let_blanked = others_acts_after_let_blanked(masked_out)
    spans.extend((i, i + 1) for i, (a, b) in enumerate(zip(masked_out, let_blanked)) if a != b)
    for m in _MENTAL_RE.finditer(masked_out):
        spans.append((m.start(), m.end()))
    for m in _GERUND_COMPLEMENT_RE.finditer(masked_out):
        spans.append((m.start(), m.end()))
    for m in _CEASE_RE.finditer(masked_out):
        spans.append((m.start(), m.end()))
    rest_end = _rest_verb_end(masked_out)
    if rest_end >= 0:
        # The purpose after a rest verb is why the player rests, no act to roll
        # (staged run 2026-11-23 full6, fighting T41: "sleep ... eight hours, to
        # mend" rolled craft and its failure reached the prose).
        for m in PURPOSE_RE.finditer(masked_out, rest_end):
            spans.append((m.start(), m.end()))
    spans.extend(_negated_spans(masked_out))
    chars = list(out)
    for start, end in spans:
        _blank(chars, start, end, keep_speech, masked)
    if not keep_speech:
        # Speech inside a clause that is also narrated is still said, not done.
        for i, ch in enumerate(masked):
            if ch == _MASK and chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


# A clause whose subject is someone else: he / she / they, a person's code, or a
# noun phrase with its verb ("A bandit steps out of the trees", "The road leads
# west"). Names are not read here: a player may write their own character's name.
_OTHER_SUBJECT_RE = re.compile(r"^\s*(?:(?:he|she|they)\b|@[A-Za-z]\w*\s+[a-z]+(?:s|ed)\b)", re.I)
# A noun phrase as the subject only where a sentence starts: after a comma or an
# "and" it is as often a list ("the crates, the barrels and the sacks").
_OTHER_NOUN_SUBJECT_RE = re.compile(
    r"^\s*(?:a|an|the|this|that|his|her|their|its|some|two|three|four|several)\s+(?:[\w'’-]+\s+){0,3}?[a-z]+(?:s|ed)\b",
    re.I,
)
_PLAYER_START_RE = re.compile(r"^\s*(?:i|we|me|my|our|you)\b", re.I)


def others_acts_blanked(line: str) -> str:
    """The line with the acts of someone other than the player blanked (offsets kept).

    "A bandit steps out of the trees, blocks the road and reaches for my purse.
    I punch the bandit hard in the jaw." (staged run 2026-11-23 full4, map T10):
    the bandit's step "out of" read as the player leaving. A clause with another
    subject, and the clauses after it in its sentence that have no subject of
    their own, are that person's acts; a fresh "I" / "we" takes the act back.
    """
    text = str(line or "")
    if not text.strip():
        return text
    masked = _mask_speech(text)
    chars = list(text)
    for s_start, s_end, _q in _stretches_by_sentence(masked):
        owner = "player"
        for k, (c_start, c_end) in enumerate(_pieces(masked, s_start, s_end)):
            body = masked[c_start:c_end]
            lead = _LEAD_RE.match(body)
            core = body[lead.end():] if lead else body
            core = core.replace(_MASK, " ")
            if not core.strip():
                continue
            if _PLAYER_START_RE.match(core):
                owner = "player"
            elif _OTHER_SUBJECT_RE.match(core) or (k == 0 and not lead and _OTHER_NOUN_SUBJECT_RE.match(core)):
                owner = "other"
            elif _ANY_SUBJECT_START_RE.match(core) and not re.match(r"^\s*[A-Z][a-z]*\s", core):
                owner = "player"
            if owner == "other":
                _blank(chars, c_start, c_end, False, masked)
    return "".join(chars)


# A relative or embedded clause has its own subject, the pronoun: "to learn who has
# come through this morning" (staged run 2026-11-23 full7, skills T1: "come through"
# read as the player going in at the door), "the man who walked out", "see what lies
# beyond". Grammar, not a verb list: the pronoun, an optional helper verb, a verb.
_RELATIVE_CLAUSE_RE = re.compile(
    r"\b(?:who|whom|whoever|which|whichever|what|whatever)\s+"
    r"(?:(?:has|have|had|is|are|was|were|will|would|might|may|could|can|did|does|do|must|should)\s+)?"
    r"(?:(?:not|just|already|ever|never|recently|since)\s+)?(?:been\s+)?(?:[a-z]+ly\s+)?[a-z]+\b",
    re.I,
)


def relative_clauses_blanked(line: str) -> str:
    """``line`` with each who / which / what clause blanked to its clause end (offsets kept): what that clause
    says is done by its own subject, not by the player. For the movement readers (world._line_acts)."""
    text = str(line or "")
    masked = _mask_speech(text)
    chars = list(text)
    for m in _RELATIVE_CLAUSE_RE.finditer(masked):
        _blank(chars, m.start(), _clause_end(masked, m.start()), False, masked)
    return "".join(chars)


def _stretches_by_sentence(masked: str) -> list[tuple[int, int, bool]]:
    out: list[tuple[int, int, bool]] = []
    pos = 0
    for stop in list(_HARD_STOP_RE.finditer(masked)) + [None]:
        end = stop.start() if stop else len(masked)
        out.append((pos, end, bool(stop and "?" in stop.group(0))))
        pos = stop.end() if stop else len(masked)
    return out


def _pieces(masked: str, start: int, end: int) -> list[tuple[int, int]]:
    """A sentence cut at commas and at the connectors that start a clause."""
    out: list[tuple[int, int]] = []
    seg = start
    for comma in list(_COMMA_RE.finditer(masked, start, end)) + [None]:
        seg_end = comma.start() if comma else end
        out.extend(_split_connectors(masked, seg, seg_end))
        seg = comma.end() if comma else end
    return out


def _clause_end(masked: str, at: int) -> int:
    """Where the clause that starts at `at` ends: a stop, a comma, or a fresh
    "and I" / "then I" that takes the act back."""
    stop = re.compile(r"[.!?;,\n]|\s(?:and|then|but)\s+(?:then\s+)?(?:i|we)\b(?!" + _AP + r"ll)", re.I).search(masked, at)
    return stop.start() if stop else len(masked)


def is_all_speech(line: str) -> bool:
    """True when the line has quoted words and nothing narrated outside them."""
    text = str(line or "")
    return bool(_QUOTE_RE.search(text)) and not re.search(r"[a-z]{2,}", _mask_speech(text).replace(_MASK, " "), re.I)
