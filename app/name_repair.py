"""
A name the narrator writes for nobody here (docs/PremadePeople.md 4.5, 6.1; slice C).

Stell (2026-12-05): "if the llm inputs a name without @C (can use name databases
to check instead of relying on checkers or chance) it should re-ask specifically
pointing out the fault and editing just that part ... getting the llm read that
part, parties involved and filling in the text with the prefixed name"; on a
wrong answer: "yes, cut it and log it".

After the draft, behind ``AI_RPG_CENSUS`` and only where the player stands in a
census tile (elsewhere today's rules stand):

0. **A figure the engine bound keeps no other name** (no ask). When the census
   binds a figure the model proposed to one of its people (census_play's
   ``bound`` pairs), every mention of the proposed name in that turn's prose
   becomes the person's name (``swap_bound``, run inside apply_turn before the
   prose is filed), and the pair is kept as an alias (settings ``name_aliases``)
   so later turns swap it too, before the lookup. An alias ends when a real
   person of that name is seated here. He/she words are mended with
   prose_state.repair_pinned_pronouns (only where the figure is the one person).
   A word of an alias inside another run of name words is never swapped
   (census run 5, F5); this turn's bound figure takes the fuller name the
   prose wrote, kept as an alias too.
1. **Find it by lookup, no ask.** A name word is a capitalised word in the
   given or family lists of the name registries (app/name_registry.py) or of
   a census person of this tile, that is also used as a name (``detect``):
   - never a function word, pronoun, greeting or title (``_HARD``), a
     contraction of one ("He's", "You'll"), any contraction that is not a
     possessive "'s" ("Don't", "Won't"), the player's own name, or a word
     inside a place's name (a place on record, the tile's streets, plots and
     wards, the world's towns, "X and Daughters", "X's Tavern", "X Alley");
   - a place said by its name words alone is a place: "Cropper's" for
     Cropper's Bakery, a possessive owning nothing, a shop or sign words
     ("head to Hazelrigg's and see", "Hazelrigg's smithy", "\"Cropper's Bread &
     Pastries\""), a name after a place noun and "of" ("the hills of X");
   - a name before a landmark noun ("the Northcott Guildhall"), after a
     preposition of going or being somewhere ("bound for X", "to the X",
     "in X"), or a one-letter slip of a place on record or typed by the player
     ("Halfpenny Bride") is a place (census run 5, F2);
   - a word English also uses as a plain word (``_COMMON``: modals, months,
     days, a few hundred everyday words) is a name at the start of a sentence
     or quote only with evidence: a second name word joined to it, an
     introducing frame ("I'm X", "name is X", "called X", "says X"), a speech
     or action verb after it ("X says"), a possessive "X's" or a comma of
     address; elsewhere its capital is the evidence;
   - a trade word (venues/cast trades, trade family names: Fowler, Butler,
     Porter) or a word of a place's name is a name only next to a given name
     or in an introducing frame ("Mind your manners, Porter" is not a name).
   Not a fault: a person handed to the narrator this turn, a person on record
   in ``npcs`` (any part of their name), a census person anywhere named in full,
   a word the player typed (this turn, or capitalised in their recent lines),
   a name followed by its code ("[[C]]").
   **A cut removes story**, so a fault is asked about only when it is sure
   (``_sure``): a census name of the tile, or a name introduced, joined, said
   as an address, followed by a verb, owning a thing, or a name-only word
   inside a sentence. Otherwise it is left and noted ``left_not_a_name``.
2. **One small ask per sentence** (the interpreter's style, temperature 0):
   the sentence, the people here as a numbered list (name, trade, he or she),
   the fault said plainly, one question; the answer is a number, 0 for none.
   **An utterance is no address** (census run 5, H2): a word that is a whole
   quote its speaker says ('"Hail," she says') has no comma of address, and a
   greeting or interjection (``_UTTERANCES``: hail, ho, grace, mercy and the
   like, the ones a registry also holds as names) is a plain word that a comma
   after it never makes a name.
3. **The engine fills it in**: only the name's own words in that sentence
   become the picked person's name with their code ("Hal Brenner [[A]]"); a
   possessive keeps its "'s"; a second mention in the same sentence gets the
   given name. Nothing else in the turn changes. A pick who is the one speaking
   the quote the name stands in (the sentence's "she says" / "says Efa", outside
   the quotes) is never filled into their own speech as an address: the
   sentence is left and noted ``left_speaker_own_name``; a self-introduction
   ("I'm X") is still theirs.
4. **Answer 0, a number not listed, or no usable reply**: the sentence is cut
   (the interpreter's cut with its floor; the scene's first sentence and the
   player's own words are never cut; below the floor the prose stands) and
   ``turn_ledger.note("name_repair", ...)`` records the name, the sentence and
   what was done.
5. **Nobody here** (no living person handed to the narrator): nothing to pick,
   so nothing is cut; ``name_repair/unbound_name`` notes the name and sentence.
   A name this turn's own ops propose for a new person (in full or in part)
   is the binder's to settle (step 0), never asked about: ``left_for_binder``;
   so is someone saying their own name ("I'm X"), whom the prose readers
   propose (census run 5, F2).
6. **The player's own words** (a sentence holding their quoted words, or five
   words in a row of their line retold) are never cut or rewritten here. The
   quoted words the story wrote for the player (a quote tagged "you say", or a
   bare quote after a sentence opening on "You") are never cut either: a name
   there that is only an address is dropped ('"Morning, Lucette."' ->
   '"Morning."', ``address_dropped``), else the sentence stays
   (``player_speech_left``) (census run 12, T18).
7. **Another given name on a right family name** (``swap_wrong_given``, before
   any of the above): "Nesta Knight" for Efa Knight, "Lucette Cropper" in
   Cropper's Bakery for its baker; the person's own name goes in, no ask.

At most MAX_REPAIRS asks a turn. Asks only when the turn's trace holds a real
model request (check_outcome / where_ended's rule); the ask is injectable
(``set_pick_ask``) and replaces only the transport.
"""
from __future__ import annotations

import contextlib
import json
import re
import time
from typing import Any, Callable, Iterable, Iterator

from app import turn_ledger

PHASE = "name_repair"
MAX_REPAIRS = 3
MAX_TOKENS = 6
# The introduction pick offers people by what can be seen ("an old man (A)"), and the 8B then answers in a sentence
# ("The sentence is about number 5"): six tokens cut it before the number (controlled run b-202 T5, 2026-12-15).
INTRO_PICK_TOKENS = 16
ALIAS_KEY = "name_aliases"

Ask = Callable[[str, str, int], Any]
_ASK_OVERRIDE: list[Ask | None] = [None]

# Never a name on its own: pronouns, articles, prepositions, conjunctions, the
# verbs be/have/do, wh-words, interjections and greetings, titles, numbers. A
# name registry holds "He", "She", "You" (family names of other lands).
_HARD = frozenset("""
i you he she it we they me him her us them my your his its our their mine yours hers ours theirs
myself yourself himself herself itself ourselves themselves ye thee thou thy
a an the this that these those some any all each every both either neither no none another other such
what which who whom whose why how where when whether whatever whoever
of to in on at by with from into onto over under after before behind beside besides between beyond
through across along around about above below near past since until till upon within without against
among toward towards off out up down
and or nor but yet so for if as because though although unless while whereas than then once
is are was were be been being am have has had having do does did done
not yes yeah aye nay oh ah eh ha hm hmm well still just even only also again ever never always sometimes
perhaps maybe here there now soon already quite very too rather indeed
hello hullo hi hey welcome greetings morning mornin evening evenin afternoon night goodbye farewell
thanks thank please sorry good cheers
master mistress mister missus goodman goodwife sir dame lady lord captain sergeant father mother
brother sister uncle aunt elder widow reeve doctor madam maam mr mrs ms miss
one two three four five six seven eight nine ten first second third last next
""".split())

# Everyday English words a name registry also holds. Hand-compiled for this
# module from the commonest words of English prose (function words aside, which
# are _HARD), the modals, months and days, and the virtue, flower, weather and
# landscape words that double as given or family names; built in, nothing is
# downloaded. A word here opening a sentence or a quote is a name only with
# evidence (module doc, 1).
_COMMON = frozenset("""
will would shall should may might must can could
january february march april june july august september october november december
monday tuesday wednesday thursday friday saturday sunday
spring summer autumn fall winter dawn dusk eve noon midnight day week year
north south east west
hope grace faith joy mercy patience prudence honor honour charity constance chastity verity temperance
rose lily ivy hazel holly heather daisy iris violet poppy fern laurel olive myrtle willow rowan ash oak
pearl ruby amber crystal jade opal garnet coral
sky rain storm snow frost sun moon star river brook dale glen heath cliff hill wood stone moor marsh lake
mark bill sue jack frank pat rob grant hunter art ray chase drew gene guy harry lance miles nick pierce
reed rich rod wade ward penny sterling sunny earl duke king prince baron knight bishop dean
time people way thing man woman child world life hand part place case week company system program
question work government number point home water room mother area money story fact month lot right
study book eye job word business issue side kind head house service friend power hour game line end
member law car city name president team minute idea kid body information back parent face others level
office door health person art war history party result change morning reason research girl guy moment
air teacher force education foot boy age policy everything process music market sense nation plan
college interest death experience effect use class control care field development role effort rate
heart drug show leader light voice wife police mind price report decision son view relationship town
road arm difference value building action model season society tax director position player record
paper space ground form event official matter center couple site project activity star table need court
oil situation cost industry figure street image phone data picture practice piece land product doctor
wall patient worker news test movie north love support technology step baby computer type attention
film tree source organization hair window evidence population truth bed
say get make go know take see come think look want give use find tell ask seem feel try leave call
keep let begin help talk turn start show hear play run move like live believe hold bring happen write
provide sit stand lose pay meet include continue set learn lead understand watch follow stop create
speak read allow add spend grow open walk win offer remember consider appear buy wait serve die send
expect build stay fall cut reach kill remain suggest raise pass sell require decide pull carry break
listen nod smile grin laugh sigh shrug wave drink eat sleep rest
new old great high small large long young little big different important bad early late real best
better sure free full special easy clear recent whole strong poor black white red green blue brown
gray grey dark bright warm cold hot cool fair true dear fine quick slow hard soft rough smooth
also often never really almost later enough far together alone else ago
come go look see stay wait listen stop let thank please sorry good fine right sure true dear
just still
""".split())

# Trade family names: names only next to a given name or in an introducing frame
# (they join the trades of venues._ROLE_KINDS and cast's staff, read at use).
_TRADE_FAMILY = frozenset("""
fowler butler smith carter porter cooper baker miller mason taylor tailor turner fisher hunter archer
weaver thatcher tanner fletcher chandler draper sawyer shepherd walker wright webster brewer cook dyer
glover potter slater spencer steward stewart tucker waller warden barker bowman carver collier farmer
forester gardener harper hayward marshal mercer palmer parker sexton skinner thresher wheeler
keeper smith page knight squire bishop abbot dean chapman cartwright wainwright plowman ploughman
""".split())
# Words that name a person but are no name: "the Stranger", "Guard".
_PERSON_NOUNS = frozenset("""
man woman boy girl lad lass child stranger figure fellow person guard keeper innkeeper barkeep traveller
traveler patron customer drinker local
""".split())
# A capitalised word before one of these is part of a place's name: "Hill Street", "Rose Inn".
_PLACE_WORDS = frozenset("""
street lane road square gate inn tavern market hall court row way bridge alley yard hill quay wharf dock
house manor tower keep chapel temple shrine well green common field farm mill wood woods forest river
brook ford cross end close place walk circus terrace avenue district ward quarter town city village
hills mountains mountain valley vale moor moors marsh fen fens downs coast sea lake bay isle island islands
plains wastes peaks peak ridge pass highlands lowlands woodland
""".split())
# Titles stay in front of a name that is filled in: "Master Garrick" -> "Master Hal Brenner".
_TITLES = frozenset("""
master mistress mister missus goodman goodwife sir dame lady lord old young little big captain sergeant
father mother brother sister uncle aunt elder widow reeve doctor
""".split())
# Speech and action verbs whose subject a name is ("Will says", "says Will").
_VERBS = frozenset("""
says said asks asked replies replied answers answered calls called adds added mutters muttered
whispers whispered shouts shouted cries cried laughs laughed chuckles chuckled grins grinned smiles
smiled nods nodded shrugs shrugged sighs sighed frowns frowned scowls scowled snaps snapped growls
growled greets greeted waves waved points pointed looks looked glances glanced turns turned steps
stepped walks walked leans leaned pours poured wipes wiped hands handed takes took gives gave sets
set stands stood sits sat comes came goes went cuts scolds scolded insists insisted explains
explained continues continued begins began offers offered winks winked gestures gestured
""".split())
_STREET_NOUNS = (
    "Alley|Way|Lane|Street|Road|Row|Gate|Square|Market|Bridge|Yard|Hill|Cross|Court|Close|Walk|Quay|Wharf|"
    "Green|Ward|Quarter|District|End|Place|Terrace|Avenue|Circus|Steps|Stairs|Gardens|Commons|Mews"
)
_VENUE_NOUNS = (
    "Tavern|Inn|Shop|Rest|Hall|Forge|Smithy|Store|Bakery|Bakehouse|Mill|Stables?|Arms|House|Lodge|Emporium|"
    "Goods|Wares|Den|Hearth|Table|Kitchen|Cellar|Guild|Chandlery|Provisions|Exchange|Reliquary|Cistern|"
    "Jeweller|Herbalist|Joiner|Apothecary|Tannery|Livery|Shambles|Post|Bathhouse|Brewery|Taproom"
)
# Buildings and landmarks a name may stand before (census run 5, F2: "the Northcott Guildhall" was cut as a person).
_LANDMARK_NOUNS = (
    "Guildhall|Abbey|Priory|Keep|Castle|Fort|Fortress|Cathedral|Church|Chapel|Temple|Shrine|Minster|Barracks|Gaol|"
    "Jail|Prison|Docks?|Harbou?r|Port|Ford|Tower|Manor|Library|Academy|College|School|Hospital|Almshouse|Workhouse|"
    "Hamlet|Village|Town|City|Bridgeways?"
)
_CAP = r"[A-Z][\w’'-]*"
_PLACE_SHAPES = (
    # "Fowler and Daughters", "Padgett & Sons", "Marlow and Co"
    re.compile(rf"\b{_CAP}(?:\s+{_CAP}){{0,2}}\s+(?:and|&)\s+(?:Daughters?|Sons?|Co\b\.?|Company|Brothers|Sisters|Kin)\b"),
    # "Rendle's Bakehouse", "The Boar's Rest", "Chandler's Guild"
    re.compile(rf"\b(?:{_CAP}\s+){{0,2}}{_CAP}['’]s\s+(?:{_CAP}\s+)?(?:{_VENUE_NOUNS})\b"),
    # "Rooke Alley", "King's Road", "the Copper Market", "the Northcott Guildhall"
    re.compile(rf"\b(?:{_CAP}(?:['’]s)?\s+){{1,3}}(?:{_STREET_NOUNS}|{_VENUE_NOUNS}|{_LANDMARK_NOUNS})\b"),
)
# A name governed by a preposition of going or being somewhere is a place (census run 5, F2: "I'm bound
# for Halfpenny Bride" was cut as a person): "bound for X", "the road to X", "walk to X", "to the X",
# "at the X", "in the X", "from the X", and "in X" / "from X". A person after one of these is left,
# never cut: a cut removes story.
_PLACE_PREP_RE = re.compile(
    r"(?:\bbound\s+for|\bheaded\s+for|\bmaking\s+for|\bheading\s+(?:for|to|towards?)|"
    r"\b(?:road|way|path|route|track|lane|trail|journey|gate|gates)\s+(?:to|towards?|for)|"
    r"\b(?:go|goes|going|gone|went|walk|walks|walked|walking|travel|travels|travelled|traveled|travelling|traveling|"
    r"ride|rides|rode|riding|journey|journeys|journeyed|head|heads|headed|march|marches|marched|sail|sails|sailed|"
    r"return|returns|returned|returning|deliver\w*(?:\s+[a-z]+){0,4})\s+(?:back\s+)?(?:to|towards?|for)|"
    r"\b(?:to|at|in|into|from|near|past|towards?|outside|inside|beyond)\s+the|\bin|\bfrom)\s+$",
    re.I)
_TOKEN_RE = re.compile(r"[A-Z][a-z]+(?:['’-][A-Za-z]+)?")
_CODE_AFTER_RE = re.compile(r"\s*\[\[[A-Z]{1,3}\]\]")
# Written text: what a sign, board, plaque, label, letter or inscription reads, says, has painted or carved,
# proclaims (census run 6, T14: 'A sign above the door reads "Thornhallow Jeweller - Fine Jewelry and
# Artisanal Goods."' had "Fine Jewelry" filled with the jeweller's name). The quoted span is words on a
# thing, never a person.
_WRITTEN_RE = re.compile(
    r"\b(?:sign|signs|signboard|signpost|board|boards|plaque|plate|label|labels|letter|letters|lettering|note|notice|"
    r"placard|poster|banner|inscription|inscriptions|engraving|carving|writing|motto|legend|scroll|ledger|lintel)\b"
    # The words between hold no one who could be speaking ("a letter and says", "the note, he says").
    r"(?:(?!\b(?:and|he|she|they|you|i|we|then|while|who)\b)[^.!?\"“”\n]){0,60}?"
    r"\b(?:reads?|reading|said|says|saying|is\s+painted|are\s+painted|painted|is\s+carved|"
    r"are\s+carved|carved|is\s+written|written|is\s+inscribed|inscribed|proclaims?|proclaiming|announces?|"
    r"declares?|bears?|bearing|spells?\s+out|is\s+lettered|lettered|is\s+etched|etched|stamped)\b"
    r"[^\"“\n]{0,24}?(?P<quote>\"[^\"\n]*\"|“[^”\n]*”)",
    re.I,
)
# A venue named, then the rest of its title after a dash or colon ("Thornhallow Jeweller - Fine Jewelry").
_TITLE_TAIL_RE = re.compile(r"\s*[-–—:]\s*$")


def written_spans(text: str) -> list[tuple[int, int]]:
    """The quoted spans that are words written on a thing (``_WRITTEN_RE``)."""
    return [(m.start("quote"), m.end("quote")) for m in _WRITTEN_RE.finditer(str(text or ""))]
_POSSESSIVE_RE = re.compile(r"['’]s\b")
_CONTRACTION_RE = re.compile(r"^([A-Za-z]+)['’](s|re|ll|d|ve|m|t)$")
_FRAME_BEFORE_RE = re.compile(
    r"(?:\bI['’]m|\bI am|\bname['’]s|\bname is|\bnamed|\bcalled|\bcall me|\bthis is|\bthat['’]s|\bknown as|"
    r"\b(?:says|said|asks|asked|replies|replied|adds|added|answers|answered|mutters|whispers))[ \t]+$",
    re.I,
)
# Someone saying their own name: "I'm Bertram Jessop", "my name is X" (census run 5, F2).
_SELF_FRAME_RE = re.compile(r"(?:\bI['’]m|\bI am|\bname['’]s|\bname is|\bcall me)[ \t]+$", re.I)
# The player's line asks someone's name (census run 9, U5).
_ASKS_NAME_RE = re.compile(
    r"\b(?:ask\w*|what(?:['’]s|\s+is)|tell\s+me|learn|get)\b[^.?!]{0,40}?\bnames?\b|\bwho\s+(?:are|is)\s+(?:you|they|he|she)\b",
    re.I)
_AT_SERVICE_RE = re.compile(r",?\s+at\s+your\s+service\b", re.I)


_SELF_INTRO_IN_QUOTE_RE = re.compile(r"\b(?:I['’]m|I\s+am|my\s+name\s+is|my\s+name['’]s|name['’]s|call\s+me)\s+[A-Z]")


def _in_self_intro(text: str, start: int) -> bool:
    """The name stands in a quote whose speaker has already introduced themselves in it: a nickname or second name
    they give ('"I'm Marjorie Cropper, but most folks call me Marjorie or just 'Mags' these days."', census run 11,
    T12, where "Mags" cut the whole introduction). The speaker's own names are the binder's, never cut."""
    before = text[:start]
    straight = before.rfind('"') if before.count('"') % 2 == 1 else -1
    curly = before.rfind("“") if before.rfind("“") > before.rfind("”") else -1
    opened = max(straight, curly)
    if opened < 0:
        return False
    intro = None
    for intro in _SELF_INTRO_IN_QUOTE_RE.finditer(before, opened):
        pass
    if intro is None:
        return False
    # The name is given as another name of theirs: "call me", "known as", "go by", "or just" between (within 80).
    between = before[intro.end():]
    return len(between) <= 80 and bool(_NICKNAME_CUE_RE.search(between))


_NICKNAME_CUE_RE = re.compile(r"\b(?:call(?:s|ed)?\s+me|known\s+as|go(?:es)?\s+by|or\s+(?:just|simply)|nicknamed?)\b",
                              re.I)


def _answers_a_name(text: str, start: int, end: int, run_tokens: list[str], asks_name: bool) -> bool:
    """A name given as an answer inside a quote (census run 9, U5: '"Tilda, dearie. Tilda Glover. And who might you
    be?"' was cut): "X Y, at your service"; or the name is a clause of its own, opening the quote or a sentence in
    it and closed by a comma or a stop, when the player's line asked a name or the quote repeats the given name
    with a family name ("Tilda, dearie. Tilda Glover.")."""
    before = text[:start]
    in_quote = before.count('"') % 2 == 1 or before.rfind("“") > before.rfind("”")
    if not in_quote:
        return False
    after = text[end:end + 60]
    if _AT_SERVICE_RE.match(after):
        return True
    if not re.search(r"(?:[\"“]|[.!?;]\s)\s*$", before[-8:]) or not re.match(r"\s*[,.!;—–]", after):
        return False
    if asks_name:
        return True
    first = re.escape(run_tokens[0]) if run_tokens else ""
    return bool(first and len(run_tokens) == 1
                and re.match(r"[^\"”]{0,30}?[.!?,]\s+" + first + r"\s+[A-Z][a-z]{2,}\b", after))
# Greetings and interjections, said rather than addressed (census run 5, H2: '"Hail," she says' had
# "Hail", a registry name, filled with the speaker's own name). Those a registry also holds as a name
# (hail, ho, grace, mercy, faith, peace ...) are plain words here: a comma after one is no address.
_UTTERANCES = frozenset("""
hail ho oi oy ahoy hallo halloo hark halt alas hush lo behold fie bah pah pshaw tush zounds huzzah hurrah
whoa yo hey hello hullo well aye nay morning mornin evening evenin welcome greetings farewell peace mercy
grace faith blessings bless gods heavens enough quiet steady easy careful cheers thanks
""".split())
# The quote just closed is said by its speaker: '"Hail," she says', '"Hail!" calls Efa'.
_SAID_AFTER_RE = re.compile(r"^[,.!?…]*[\"”]\s+(?:[A-Za-z][\w’'-]*\s+){0,3}?(?:" + "|".join(sorted(_VERBS)) + r")\b")
_SPEAKER_RE = re.compile(
    r"(?:\b(?P<pro>he|she)\b|(?P<name>\b[A-Z][\w’'-]+(?:\s+[A-Z][\w’'-]+)?))\s+(?:\w+ly\s+)?(?:" + "|".join(sorted(_VERBS))
    + r")\b|\b(?:" + "|".join(sorted(_VERBS)) + r")\s+(?:(?P<pro2>he|she)\b|(?P<name2>[A-Z][\w’'-]+(?:\s+[A-Z][\w’'-]+)?))")
_PLAYER_RUN = 5  # words in a row of the player's line that make a sentence theirs
_EARLIER_LINES = 30  # the player's earlier lines whose capitalised words are theirs
_FINITE = frozenset("is was has had does did".split())
# After a possessive, a word that makes "X's" a shop or a home ("Hazelrigg's smithy").
_SHOP_NOUNS = frozenset(w.lower() for w in _VENUE_NOUNS.replace("?", "").split("|")) | _PLACE_WORDS | frozenset(
    "shop stall booth workshop smithy bakery forge store stables premises door doorstep front".split())
# After a possessive, words that show nothing is owned: "head to Hazelrigg's and see".
_NOTHING_OWNED = frozenset("and or but then where when tonight today tomorrow later now instead first".split())
# "the hills of Greywold", "the town of X": a name after a place noun and "of" is a place.
_PLACE_OF_RE = re.compile(r"\b(?:" + "|".join(sorted(_PLACE_WORDS)) + r"|kingdom|realm|lands?|duchy|county|barony)"
                          r"\s+of\s+(?:the\s+)?$", re.I)


def set_pick_ask(ask: Ask | None) -> Ask | None:
    """Use ``ask`` for the pick (None: the turn's own model). Returns the previous one."""
    previous = _ASK_OVERRIDE[0]
    _ASK_OVERRIDE[0] = ask
    return previous


def model_wrote(result: dict[str, Any]) -> bool:
    trace = (result or {}).get("_model_trace")
    return isinstance(trace, list) and any(isinstance(e, dict) and e.get("event") == "request" for e in trace)


def model_ask(result: dict[str, Any]) -> Ask | None:
    """The turn's own model through _chat_text, on the turn's usage and trace; None when no model wrote it."""
    if not model_wrote(result):
        return None
    trace = result["_model_trace"]
    usage = result.get("_model_usage")
    if not isinstance(usage, list):
        usage = []
        result["_model_usage"] = usage

    def ask(phase: str, prompt: str, max_tokens: int) -> str:
        from app import llm
        from app.interpreter import SYSTEM_PROMPT

        return llm._chat_text(
            SYSTEM_PROMPT, prompt, timeout=llm._model_timeout(30, 90, "AI_RPG_NAME_REPAIR_TIMEOUT"),
            usage=usage, phase=phase, max_tokens=max_tokens, trace=trace, temperature=0.0,
        )

    return ask


# ---------------------------------------------------------------------------
# The ask (one question, fewest plain words, no examples)
# ---------------------------------------------------------------------------


def ask_pick(sentence: str, name: str, people: list[dict[str, Any]]) -> str:
    listed = "\n".join(f"{i}. {p['name']}, {p['trade']}, {p['pronoun']}" for i, p in enumerate(people, 1))
    return (
        f'Read this sentence.\n\n"{sentence}"\n\n'
        f'"{name}" is nobody here. The people here are:\n{listed}\n\n'
        "Which number is the sentence about? Answer with the number, or 0 for none."
    )


def read_pick(raw: Any, count: int) -> int | None:
    """The number picked, 0 for none; None when the reply holds no number or two different ones.

    census4 T10 answered "0 for none. The sentence" (the ask's own words echoed after
    the answer): the first number is the answer. A reply naming two different numbers
    ("1 or 2", the list echoed back) is no answer.
    """
    from app.interpreter import _reply_text

    numbers = [int(n) for n in re.findall(r"\d+", _reply_text(raw))]
    if not numbers or len(set(numbers)) > 1:
        return None
    value = numbers[0]
    return value if 0 <= value <= count else None


# ---------------------------------------------------------------------------
# Word lists (lookup only)
# ---------------------------------------------------------------------------


_REGISTRY_WORDS: list[frozenset[str]] = []
_GIVEN_WORDS: list[frozenset[str]] = []
_TRADE_WORDS: list[frozenset[str]] = []


def registry_words() -> frozenset[str]:
    if not _REGISTRY_WORDS:
        from app import name_registry

        words: set[str] = set()
        for part in name_registry.all_name_parts():
            for w in re.findall(r"[A-Za-z][a-z'’-]+", str(part or "")):
                words.add(w.lower())
        _REGISTRY_WORDS.append(frozenset(words))
    return _REGISTRY_WORDS[0]


def given_words() -> frozenset[str]:
    """Every given name of every registry, lowercased."""
    if not _GIVEN_WORDS:
        from app import name_registry

        words: set[str] = set()
        for reg in name_registry.registries():
            for names in (reg.get("given") or {}).values():
                for name in names:
                    words |= {w.lower() for w in re.findall(r"[A-Za-z][a-z'’-]+", str(name or ""))}
        _GIVEN_WORDS.append(frozenset(words))
    return _GIVEN_WORDS[0]


def trade_words() -> frozenset[str]:
    """Single words of the game's trades (venues, cast staff and keepers, census figure words) and trade family names."""
    if not _TRADE_WORDS:
        from app import cast, census_play, venues

        phrases: list[str] = []
        for words in venues._ROLE_KINDS.values():
            phrases.extend(words)
        for words in cast._STAFF_ROLES.values():
            phrases.extend(words)
        phrases.extend(cast._KEEPER_FALLBACK.values())
        for pair in cast._SEX_PAIRS:
            phrases.extend(pair)
        phrases.extend(venues.VENUE_KINDS)
        found = set(_TRADE_FAMILY) | set(census_play.HOSTILE_WORDS) | set(census_play.GENERIC_WORDS) | set(_PERSON_NOUNS)
        for phrase in phrases:
            found |= {w for w in re.findall(r"[a-z]+", str(phrase).lower()) if len(w) > 2}
        _TRADE_WORDS.append(frozenset(found))
    return _TRADE_WORDS[0]


def _words_of(name: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z'’-]+", str(name or "")) if len(w) > 1}


def _base(token: str) -> str:
    """A token without its "'s" / "'ll" / "'re": "He's" -> "He", "Cuthbert's" -> "Cuthbert"."""
    m = _CONTRACTION_RE.match(token.replace("’", "'"))
    return m.group(1) if m else token


def _is_contraction(token: str) -> bool:
    """A word with an apostrophe that is not a possessive "'s" ("Don't", "Won't", "I'd", "They'll"): never a name.

    census4 T4: "Don't want to overstay your welcome." was read as the name "Don" and the
    sentence cut.
    """
    m = _CONTRACTION_RE.match(token.replace("’", "'"))
    return bool(m) and m.group(2) != "s"


def _place_words_of(name: str) -> set[str]:
    """The words of a place's name, a possessive's "'s" dropped: "Cropper's Bakery" -> {"cropper", "bakery"}."""
    return {_base(w).lower() for w in re.findall(r"[A-Za-z][A-Za-z'’-]+", str(name or "")) if len(w) > 1}


def place_phrases(conn, spot: dict[str, Any] | None) -> list[str]:
    """Names of places on record: locations, the world's towns, and the tile's streets, plots and wards."""
    out: set[str] = set()
    try:
        for (name,) in conn.execute("SELECT name FROM locations"):
            out.add(str(name or ""))
    except Exception:
        pass
    try:
        from app import town_grid as tg, town_moves as tm

        chart = tm.world_chart(conn)
        if chart is not None:
            for city in chart.get("cities") or []:
                if isinstance(city, dict):
                    out.add(str(city.get("name") or ""))
            if spot is not None:
                for district in (spot.get("cell") or {}).get("districts") or []:
                    if isinstance(district, dict):
                        out.add(str(district.get("name") or ""))
                town = tg.get_cell(conn, chart, int(spot["cx"]), int(spot["cy"]))
                if town:
                    out |= {str(s or "") for s in town.get("streets") or []}
                    out |= {str(p.get("name") or "") for p in town.get("plots") or [] if isinstance(p, dict)}
    except Exception as exc:
        turn_ledger.note("name_repair", "places_unread", error=f"{type(exc).__name__}: {exc}"[:160])
    return sorted((p.strip() for p in out if len(p.strip()) > 2), key=len, reverse=True)


def place_spans(text: str, phrases: Iterable[str]) -> list[tuple[int, int]]:
    """Where the text names a place: a place on record by its name, or a place's shape."""
    spans: list[tuple[int, int]] = []
    for phrase in phrases:
        bare = re.sub(r"^the\s+", "", phrase, flags=re.I)
        for m in re.finditer(r"(?<![\w])" + re.escape(bare) + r"(?![\w])", text):
            spans.append((m.start(), m.end()))
    for shape in _PLACE_SHAPES:
        for m in shape.finditer(text):
            spans.append((m.start(), m.end()))
    return spans


def _in_spans(at: int, spans: list[tuple[int, int]]) -> bool:
    return any(a <= at < b for a, b in spans)


class Lookup:
    """What counts as a name, and whose, for one turn."""

    def __init__(self, conn, handed: list[dict[str, Any]], player_input: str, spot: dict[str, Any] | None,
                 proposed: Iterable[str] = ()) -> None:
        from app import census

        self.conn = conn
        # The names the turn's own ops propose for new people are name words too
        # (the binder settles them, repair_turn leaves them to it).
        self.proposed = {w for name in proposed for w in _words_of(name)}
        self.registry = registry_words() | self.proposed
        self.given = given_words()
        self.trades = trade_words()
        self.tile_names: set[str] = set()
        if spot is not None:
            for p in census.people_of_tile(conn, spot["city_id"], spot["cx"], spot["cy"], alive=False):
                self.tile_names |= _words_of(p.get("given") or "") | _words_of(p.get("family") or "")
        self.not_names: set[str] = set()
        row = conn.execute("SELECT name FROM player WHERE id = 1").fetchone()
        if row:
            self.not_names |= _words_of(row[0])
        self.places = place_phrases(conn, spot)
        # The words of a place's name, short and possessive alike: "Cropper's" and
        # "Hazelrigg's" for Cropper's Bakery and Hazelrigg's Forge (census4 T5, T10).
        self.place_words: set[str] = set()
        for phrase in self.places:
            self.place_words |= _words_of(phrase) | _place_words_of(phrase)
        self.fine: set[str] = set()
        for person in handed:
            self.fine |= _words_of(person.get("name") or "")
        for (name,) in conn.execute("SELECT name FROM npcs"):
            self.fine |= _words_of(name)
        try:
            for (alias,) in conn.execute("SELECT alias FROM aliases WHERE entity_type = 'npc'"):
                self.fine |= _words_of(alias)
        except Exception:
            pass
        self.typed = _words_of(player_input)
        self.asks_name = bool(_ASKS_NAME_RE.search(str(player_input or "")))
        # A name the player wrote on an earlier turn is theirs too ("Hazelrigg's" asked
        # about in census4 T8): the capitalised words of their recent lines.
        try:
            for (line,) in conn.execute(
                    "SELECT content FROM journal WHERE kind = 'player' ORDER BY id DESC LIMIT ?", (_EARLIER_LINES,)):
                self.typed |= {_base(w).lower() for w in re.findall(r"\b[A-Z][A-Za-z'’-]+", str(line or ""))
                               if not _is_contraction(w)}
        except Exception:
            pass

    def is_name_word(self, word: str) -> bool:
        if _is_contraction(word):
            return False
        w = _base(word).lower()
        return (w in self.registry or w in self.tile_names) and w not in self.not_names and w not in _HARD

    def kind(self, word: str) -> str:
        """'strong' (a name and nothing else), 'common' (a plain word too), 'trade', or 'place' (a place's word)."""
        w = _base(word).lower()
        if w in self.trades:
            return "trade"
        if w in self.place_words:
            return "place"
        if (w in _COMMON or w in _UTTERANCES) and w not in self.proposed:
            return "common"
        return "strong"

    def slip_of_place(self, run: str) -> bool:
        """The run is a place on record (a town of the map, a street, a plot) or a place name the player typed,
        with at most a one-letter slip ("Halfpenny Bride" for the player's "Halfpenny Bridge"; census run 5, F2)."""
        low = run.strip().lower()
        if len(low) < 6 or " " not in low:
            return False
        for phrase in self.places:
            p = re.sub(r"^the\s+", "", phrase.strip().lower())
            if abs(len(p) - len(low)) <= 1 and _one_slip(p, low):
                return True
        words = low.split()
        typed = [w for w in words if w in self.typed]
        slips = [w for w in words if w not in self.typed]
        # Every word typed by the player but one, and that one a slip of a word they typed.
        return bool(typed) and len(slips) == 1 and len(slips[0]) >= 4 and any(
            abs(len(t) - len(slips[0])) <= 1 and _one_slip(t, slips[0]) for t in self.typed if len(t) >= 4)

    def census_full_name(self, full: str) -> bool:
        """A census person anywhere wears this full name: someone real, elsewhere."""
        if " " not in full.strip():
            return False
        try:
            return self.conn.execute("SELECT 1 FROM cast WHERE name = ? LIMIT 1", (full.strip(),)).fetchone() is not None
        except Exception:
            return False


def _one_slip(a: str, b: str) -> bool:
    """a and b differ by at most one letter added, dropped or changed."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    i = 0
    while i < len(short) and short[i] == long_[i]:
        i += 1
    return short[i:] == long_[i + 1:]


def _opens_sentence(text: str, at: int, unit_start: int = 0) -> bool:
    """The word at ``at`` begins a sentence or a quotation (read back to the paragraph's start)."""
    line_start = text.rfind("\n", 0, at) + 1
    before = text[line_start:at].rstrip()
    if not before:
        return True
    last = before[-1]
    if last in ".!?…:—–(":
        return True
    if last in "“‘":
        return True
    if last in "”’'":
        return before[-2:-1] in {".", "!", "?", "…"}
    if last == '"':
        # A straight quote opens when an odd number stand before it on the line.
        if before.count('"') % 2 == 1:
            return True
        return before[-2:-1] in {".", "!", "?", "…"}
    return False


def _evidence(text: str, start: int, end: int, run_tokens: list[str], opens: bool) -> dict[str, bool]:
    before = text[max(0, start - 30):start]
    after = text[end:end + 40]
    nxt = re.match(r"\s+([a-z]+)\b", after)
    last = run_tokens[-1].replace("’", "'")
    return {
        "joined": len(run_tokens) >= 2,
        "frame": bool(_FRAME_BEFORE_RE.search(before)),
        "verb": bool(nxt and nxt.group(1) in _VERBS),
        "possessive": last.endswith("'s"),
        "address": bool(re.match(r",", after)) or bool(re.search(r",[ \t]*$", before) and re.match(r"\s*[,.!?\"”]", after)),
        "mid": not opens,
    }


def _is_name_run(look: Lookup, kinds: list[str], tokens: list[str], ev: dict[str, bool]) -> bool:
    """Rule 1 of the module doc, on a run of capitalised words that holds a name word."""
    if "strong" in kinds:
        return True
    given_here = any(_base(t).lower() in look.given and k not in {"trade", "place"} for t, k in zip(tokens, kinds))
    if "trade" in kinds:
        return ev["frame"] or (ev["joined"] and given_here)
    if "place" in kinds:
        # A word of a place's name alone is the place ("at Marlow's"); with a verb it is a person.
        return ev["frame"] or ev["verb"] or (ev["joined"] and given_here)
    # Every word is also a plain English word.
    return ev["mid"] or ev["joined"] or ev["frame"] or ev["verb"] or ev["possessive"] or ev["address"]


def _possessive_place(text: str, end: int, run_tokens: list[str]) -> bool:
    """"X's" owning nothing, or a shop, or sign words: a place ("approach Cropper's, a red tile roof",
    "\"Cropper's Bread & Pastries\"", "head to Hazelrigg's and see", "Hazelrigg's smithy")."""
    if not run_tokens[-1].replace("’", "'").endswith("'s"):
        return False
    after = text[end:end + 40]
    if not after.strip() or re.match(r"\s*[,.;:!?\"”’)…—–-]", after):
        return True
    nxt = re.match(r"\s+([A-Za-z]+)", after)
    if not nxt:
        return False
    word = nxt.group(1)
    return word[0].isupper() or word.lower() in _SHOP_NOUNS or word.lower() in _NOTHING_OWNED


def _is_utterance(text: str, start: int, end: int) -> bool:
    """The run is a whole quote its speaker says ('"Hail," she says', '"Garrick!" calls Efa'): an utterance."""
    if not re.search(r"[\"“]$", text[max(0, start - 1):start]):
        return False
    return bool(_SAID_AFTER_RE.match(text[end:end + 60]))


def _in_quote(text: str, unit_start: int, at: int) -> bool:
    before = text[unit_start:at]
    return before.count('"') % 2 == 1 or before.count("“") > before.count("”")


def _speaker(sentence: str) -> dict[str, str] | None:
    """Who the sentence says is speaking, read outside its quotes: {"name": ...} or {"pronoun": "he" | "she"}."""
    bare = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", sentence)
    m = _SPEAKER_RE.search(bare)
    if not m:
        return None
    pro = (m.group("pro") or m.group("pro2") or "").lower()
    if pro:
        return {"pronoun": pro}
    name = m.group("name") or m.group("name2") or ""
    return {"name": name} if name and name.lower() not in _HARD else None


def speaks_own_name(sentence: str, fault: dict[str, Any], person: dict[str, Any], text: str, unit_start: int) -> bool:
    """The picked person is the one speaking the quote the name stands in: a fill would have them call
    themselves by name (census run 5, H2). A self-introduction ("I'm X") is theirs to say."""
    if fault.get("frame") or not _in_quote(text, unit_start, int(fault["start"])):
        return False
    who = _speaker(sentence)
    if not who:
        return False
    if "pronoun" in who:
        return who["pronoun"] == _pronoun_word(person)
    return bool(_words_of(who["name"]) & _words_of(person.get("name") or ""))


def _pronoun_word(person: dict[str, Any]) -> str:
    return str(person.get("pronoun") or "").strip().lower()


def _sure(look: Lookup, kinds: list[str], tokens: list[str], ev: dict[str, bool], text: str, end: int) -> bool:
    """Strong enough to cut a sentence for (module doc, 4): a cut removes story, so a bare capital at a
    sentence's start or a plain English word is not enough.

    Sure: a word of a census person of this tile; a name introduced ("I'm X", "called X"), joined to a
    second name word, followed by a speech verb or any verb in -s/-ed ("X raises a cup"), said as an
    address, or owning a thing ("X's apron"); or a name-only word ("strong") inside a sentence.
    """
    if any(_base(t).lower() in look.tile_names for t in tokens):
        return True
    # A run whose only name words are plain English words too ("Fine"), joined to words no registry
    # holds ("Jewelry"), is no one's name (census run 6, T14: "Fine Jewelry" was sure by "joined" alone,
    # the unknown "Jewelry" counted as a name-only word).
    names = [t for t in tokens if look.is_name_word(t)]
    if len(names) < len(tokens) and not any(look.kind(t) == "strong" for t in names):
        return False
    if ev["frame"] or ev["joined"] or ev["verb"] or ev["address"]:
        return True
    nxt = re.match(r"\s+([a-z]+)\b", text[end:end + 40])
    if nxt and "strong" in kinds:
        word = nxt.group(1)
        if ev["possessive"] or word in _FINITE or (
                len(word) > 3 and (word.endswith("ed") or (word.endswith("s") and not word.endswith("ss")))):
            return True
    return "strong" in kinds and ev["mid"]


def find_faults(text: str, units: list[tuple[int, int, str]], look: Lookup) -> list[dict[str, Any]]:
    """Name runs that are nobody's: [{"unit", "start", "end", "name", "sure"}], in text order, one per sentence.

    A sentence's first sure fault is the one returned; with none sure, its first fault, marked
    ``sure: False`` (left and noted, never asked: repair_turn).
    """
    out: list[dict[str, Any]] = []
    places = place_spans(text, look.places)
    spans = places + written_spans(text)
    for index, (u_start, u_end, _sentence) in enumerate(units):
        tokens = [t for t in _TOKEN_RE.finditer(text, u_start, u_end) if not _in_spans(t.start(), spans)]
        unsure: dict[str, Any] | None = None
        found = False
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if not look.is_name_word(tok.group(0)):
                i += 1
                continue
            # The run: capitalised words joined to this one by a space ("Garrick Stone"),
            # no function word, title or code among them.
            j = i
            while j + 1 < len(tokens) and text[tokens[j].end():tokens[j + 1].start()] == " " \
                    and _base(tokens[j + 1].group(0)).lower() not in _HARD \
                    and _base(tokens[j].group(0)) == tokens[j].group(0):
                j += 1
            k = i
            while k - 1 >= 0 and text[tokens[k - 1].end():tokens[k].start()] == " " \
                    and _base(tokens[k - 1].group(0)) == tokens[k - 1].group(0) \
                    and tokens[k - 1].group(0).lower() not in _TITLES \
                    and tokens[k - 1].group(0).lower() not in _HARD \
                    and tokens[k - 1].group(0).lower() not in _COMMON:
                k -= 1
            start, end = tokens[k].start(), tokens[j].end()
            run_tokens = [t.group(0) for t in tokens[k:j + 1]]
            i = j + 1
            run = text[start:end]
            after = text[end:end + 40]
            nxt = re.match(r"\s+([A-Za-z]+)", after)
            if _CODE_AFTER_RE.match(after) or (nxt and nxt.group(1).lower() in _PLACE_WORDS):
                continue
            if any(_is_contraction(t) for t in run_tokens):
                continue
            # A place, not a person (census run 5, F2): governed by a preposition of going or being
            # somewhere ("bound for X", "to the X"), or a place on record or typed by the player with a
            # one-letter slip ("Halfpenny Bride").
            if _PLACE_PREP_RE.search(text[max(0, start - 60):start]) or look.slip_of_place(_POSSESSIVE_RE.sub("", run)):
                continue
            # The rest of a venue's title after its name and a dash or colon ("Thornhallow Jeweller - Fine
            # Jewelry and Artisanal Goods"): the venue's words, not a person (census run 6, T14).
            if any(b <= start and not text[b:start].strip(" \t-–—:") and _TITLE_TAIL_RE.search(text[b:start])
                   for _a, b in places):
                continue
            words = {_base(w).lower() for w in run_tokens}
            if words & look.not_names:
                continue
            kinds =[look.kind(t) if look.is_name_word(t) else "strong" for t in run_tokens]
            opens = _opens_sentence(text, start, u_start)
            ev = _evidence(text, start, end, run_tokens, opens)
            if ev["address"] and (_is_utterance(text, start, end) or (
                    len(run_tokens) == 1 and _base(run_tokens[0]).lower() in _UTTERANCES)):
                # '"Hail," she says': the whole quote is what is said, not a name called (H2);
                # a greeting word is never a name on a comma alone.
                ev["address"] = False
            if not _is_name_run(look, kinds, run_tokens, ev):
                continue
            # A place said by its owner's name: "Cropper's" for the bakery, "the hills of Greywold".
            if not ev["frame"] and (_possessive_place(text, end, run_tokens) or _PLACE_OF_RE.search(text[max(0, start - 40):start])):
                continue
            # Typed by the player: every name word of the run ("Fowler" typed for the
            # tavern does not make "Baldric Fowler" the player's word).
            own = {_base(t).lower() for t, k in zip(run_tokens, kinds) if k in {"strong", "common"}} or words
            if words & look.fine or own <= look.typed or look.census_full_name(_POSSESSIVE_RE.sub("", run)):
                continue
            bare = _POSSESSIVE_RE.sub("", run)
            fault = {"unit": index, "start": start, "end": start + len(bare), "name": bare,
                     "sure": _sure(look, kinds, run_tokens, ev, text, end), "frame": ev["frame"],
                     "intro": bool(_SELF_FRAME_RE.search(text[max(0, start - 30):start]))
                     or _answers_a_name(text, start, start + len(bare), run_tokens, look.asks_name)
                     or _in_self_intro(text, start)}
            if fault["sure"]:
                out.append(fault)
                found = True
                break  # one fault per sentence: one ask
            if unsure is None:
                unsure = fault
        if not found and unsure is not None:
            out.append(unsure)
    return out


def detect(conn, text: str, *, handed: list[dict[str, Any]], player_input: str, spot: dict[str, Any] | None,
           proposed: Iterable[str] = ()) -> list[dict[str, Any]]:
    """The lookup alone (no ask, nothing written): the name faults of ``text``."""
    from app.interpreter import units

    look = Lookup(conn, handed, player_input, spot, proposed)
    return find_faults(text, units(text), look)


# ---------------------------------------------------------------------------
# The player's own words
# ---------------------------------------------------------------------------


def _word_seq(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", str(text or "").lower().replace("’", "'"))


def player_word_runs(player_line: str) -> tuple[list[str], set[tuple[str, ...]]]:
    """(the player's quoted lines, every run of _PLAYER_RUN words of their own line)."""
    from app.narration_pipeline import player_quotes

    line = str(player_line or "")
    if line.startswith("__"):
        return [], set()
    own = re.split(r"\n\s*\n", line, maxsplit=1)[0]
    quotes = [q.lower() for q in player_quotes(own) if q]
    seq = _word_seq(own)
    runs = {tuple(seq[i:i + _PLAYER_RUN]) for i in range(0, max(0, len(seq) - _PLAYER_RUN + 1))}
    return quotes, runs


def is_players_words(sentence: str, quotes: list[str], runs: set[tuple[str, ...]]) -> bool:
    """The sentence holds the player's quoted words, or retells five words in a row of their line."""
    from app.interpreter import plain

    low = plain(sentence).lower()
    if any(q in low for q in quotes):
        return True
    if not runs:
        return False
    seq = _word_seq(low)
    return any(tuple(seq[i:i + _PLAYER_RUN]) in runs for i in range(0, max(0, len(seq) - _PLAYER_RUN + 1)))


# ---------------------------------------------------------------------------
# A bound figure takes its person's name (no ask)
# ---------------------------------------------------------------------------


def load_aliases(conn) -> dict[str, dict[str, Any]]:
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (ALIAS_KEY,)).fetchone()
        data = json.loads(str(row[0] or "{}")) if row else {}
    except Exception:
        data = {}
    return data if isinstance(data, dict) else {}


def save_aliases(conn, aliases: dict[str, dict[str, Any]]) -> None:
    if not aliases:
        conn.execute("DELETE FROM settings WHERE key = ?", (ALIAS_KEY,))
        return
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (ALIAS_KEY, json.dumps(aliases, ensure_ascii=True, sort_keys=True)),
    )


def _looks_like_name(proposed: str) -> bool:
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", str(proposed or ""))
    if not words or not all(w[0].isupper() for w in words):
        return False
    lows = [w.lower() for w in words]
    return not any(w in _HARD or w in _PERSON_NOUNS for w in lows) and not all(w in trade_words() for w in lows)


def _name_forms(alias: str, person: str) -> list[str]:
    """The proposed name, its given name and its family name; not a word the person's own name has."""
    parts = alias.split()
    own = {w.lower() for w in person.split()}
    forms = [alias] + [p for p in (parts[0], parts[-1]) if len(parts) > 1 and len(p) > 2]
    return [f for f in dict.fromkeys(forms)
            if f.lower() not in _HARD and not (" " not in f and f.lower() in own)]


_RUN_WORD = r"[A-Z][a-z]+(?:-[A-Z][a-z]+)?"


def _name_run(text: str, start: int, end: int) -> tuple[int, int]:
    """The run of name words joined by single spaces around text[start:end] (census run 5, F5).

    A neighbour joins when it is capitalised, no function word, title, place
    word or plain English word, and either inside a sentence or a registry name
    ("I am Jory Colley": "Jory" joins "Colley"; "Then Colley nods" does not).
    """
    registry = registry_words()

    def joins(word: str, at: int) -> bool:
        low = word.lower()
        if low in _HARD or low in _TITLES or low in _PLACE_WORDS or low in _UTTERANCES:
            return False
        if not _opens_sentence(text, at):
            return low not in _COMMON or low in registry
        return low in registry and low not in _COMMON

    s, e = start, end
    while True:
        m = re.search(r"(?<![\w'’])(" + _RUN_WORD + r") $", text[max(0, s - 40):s])
        if not m or not joins(m.group(1), s - len(m.group(0))):
            break
        s -= len(m.group(0))
    while True:
        m = re.match(r" (" + _RUN_WORD + r")(?![\w])", text[e:e + 40])
        if not m or not joins(m.group(1), e + 1):
            break
        e += len(m.group(0))
    return s, e


def venue_words(phrases: Iterable[str]) -> set[str]:
    """The words of the places on record, lower case, possessives stripped ("Hazelrigg's Forge" -> hazelrigg, forge)."""
    out: set[str] = set()
    for phrase in phrases:
        for word in re.findall(r"[A-Za-z][A-Za-z-]+", re.sub(r"['’]s\b", "", str(phrase or ""))):
            if len(word) > 2:
                out.add(word.lower())
    return out


def _swap(text: str, alias: str, person: dict[str, Any], protected: list[tuple[int, int]],
          places: list[tuple[int, int]], *, grow: bool = False, grown: list[str] | None = None,
          place_words: set[str] | None = None) -> tuple[str, int]:
    """Every mention of ``alias`` (full, given, family, possessive) becomes the person's name; the count.

    An invented full name is replaced as a whole, once, and never word by word
    inside another name (census run 5, F5, T95: the alias "Reinald Colley" made
    "I am Jory Colley" into "Jory Fernando Lyle", and the binder then bound "Jory
    Fernando" and wrote "Aymer Brewster [[AZ]] Lyle [[BF]]"). A mention inside a
    longer run of name words that is not this alias is left. With ``grow`` (this
    turn's bound figure), a run that holds every word of the alias is the
    figure's own fuller name ("Bertram" proposed, "I'm Bertram Jessop" written):
    the whole run is replaced and put in ``grown``; a run that ends at another
    person's code is never grown.
    """
    forms = _name_forms(alias, person["name"])
    # A word of a place's name on record, where it stands as that place, is never swapped, in any turn (census run 8,
    # S3, T12-T13: the alias "Brida Hazelrigg" swapped its family form in "Hazelrigg's smithy", the forge the census
    # names "Hazelrigg's Forge", and the shop took a person's name). As the place: possessive ("Hazelrigg's") or
    # followed by another word of a place's name. The bare word used as a person ("Later Colley nods") is still theirs.
    venue_forms = {f.lower() for f in forms if " " not in f and f.lower() in (place_words or set())}
    if not forms:
        return text, 0
    pattern = re.compile(r"(?<![\w'’])(?:" + "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
                         + r")(?![\w])")
    code = str(person.get("code") or "")
    coded = bool(code) and f"[[{code}]]" in text
    given = person["name"].split()[0]
    alias_words = _words_of(alias)
    count = 0
    out: list[str] = []
    last = 0
    for m in pattern.finditer(text):
        if m.start() < last:
            continue
        start, end = m.start(), m.end()
        if _in_spans(start, protected) or _in_spans(start, places):
            continue
        if m.group(0).lower() in venue_forms:
            after = re.match(r"(['’]s\b)?\s*([A-Za-z-]+)?", text[end:end + 40])
            follow = str((after.group(2) if after else "") or "").lower()
            if (after and after.group(1)) or (follow and follow in (place_words or set())):
                turn_ledger.note("name_repair", "alias_form_is_a_venue_word", was=alias, form=m.group(0),
                                 person=person["name"], at=text[max(0, start - 20):end + 20][:80],
                                 why="a word of a place's name on record, standing as the place, is not swapped")
                continue
        run_start, run_end = _name_run(text, start, end)
        if (run_start, run_end) != (start, end):
            run = text[run_start:run_end]
            if not grow or not alias_words <= _words_of(run) or _CODE_AFTER_RE.match(text[run_end:run_end + 12]):
                continue  # a word of another name, not this alias
            start, end = run_start, run_end
            if grown is not None and run not in grown:
                grown.append(run)
        tail = text[end:end + 30]
        nxt = re.match(r"\s+([A-Za-z]+)", tail)
        if _CODE_AFTER_RE.match(tail) or (nxt and nxt.group(1).lower() in _PLACE_WORDS):
            continue
        count += 1
        if count == 1 and not coded:
            new = f"{person['name']} [[{code}]]" if code else person["name"]
        else:
            new = given if count > 1 else person["name"]
        out.append(text[last:start])
        out.append(new)
        last = end
    out.append(text[last:])
    return "".join(out), count


def _protected_spans(text: str, player_line: str) -> list[tuple[int, int]]:
    from app.interpreter import units

    quotes, runs = player_word_runs(player_line)
    if not quotes and not runs:
        return []
    return [(a, b) for a, b, s in units(text) if is_players_words(s, quotes, runs)]


def _mend_pronouns(conn, text: str, person: dict[str, Any], alias: str) -> str:
    """He/she after the person's swapped name, where they are the only person (prose_state's repair); noted."""
    from app import prose_state

    key = {"he": "he", "she": "she"}.get(str(person.get("pronouns") or "").split("/")[0].strip().lower(), "")
    if not key:
        return text
    names = [person["name"], person["name"].split()[0]]
    others = [str(r[0] or "") for r in conn.execute("SELECT name FROM npcs WHERE id != ?", (int(person["id"]),))]
    try:
        not_people = [str(r[0] or "") for r in conn.execute("SELECT name FROM locations")]
    except Exception:
        not_people = []
    fixed, fixes = prose_state.repair_pinned_pronouns(text, [{"names": names, "key": key}], not_people=not_people,
                                                      others=others)
    if fixes:
        turn_ledger.note("name_repair", "pronouns_fixed", person=person["name"], was=alias, sentences=len(fixes))
    left = prose_state.pronoun_evidence(fixed, names)
    other = "she" if key == "he" else "he"
    if left.get(other):
        turn_ledger.note("name_repair", "pronouns_left", person=person["name"], was=alias, wanted=key,
                         sentences=int(left[other]))
    return fixed


def _person_row(conn, *, npc_id: int = 0, name: str = "") -> dict[str, Any] | None:
    if npc_id:
        row = conn.execute("SELECT id, code, name, pronouns, location_id, dead FROM npcs WHERE id = ?", (int(npc_id),)).fetchone()
    else:
        row = conn.execute(
            "SELECT id, code, name, pronouns, location_id, dead FROM npcs WHERE name = ? "
            "AND (COALESCE(cast_id, '') != '' OR COALESCE(outsider, 0) = 1) ORDER BY id DESC LIMIT 1", (name,)).fetchone()
    return dict(row) if row is not None else None


# ---------------------------------------------------------------------------
# A name the story invents for someone whose name the player does not know (Stell, 2026-12-15)
# ---------------------------------------------------------------------------
#
# The narrator is handed what can be seen of a stranger, not their name (app/narrator_view.py), so a name it writes
# for one is its own invention. Every swap above would write the stranger's real name into the prose, and a name the
# story writes counts as told (census_play.note_names_written): the engine would be telling the name for her. So a
# swap to a person whose name is not known goes through ``unknown_swap_allowed``:
#   * the invented name is the person introducing themselves in their own quoted words ("I'm Maren"), and the engine
#     can tell it is them: their code ([[B]]) is the one stranger's code beside that quote, the engine picked them
#     to answer (``resolved``), or they are the only stranger in view. The real name goes in and is known from this
#     turn: ``census/invented_name_repaired``.
#   * otherwise the prose is left as the story wrote it, nothing is learned and the stored person is unchanged:
#     ``census/invented_name_unbound``.
# The stored row never takes the invented name (the identity lock); this only decides what the prose says.

_QUOTE_SPAN_RE = re.compile(r"\"([^\"]+)\"|“([^”]+)”")
_CODE_TOKEN_RE = re.compile(r"\[\[([A-Z]{1,4})(?:\|[^\]]*)?\]\]")


def _stranger(conn, npc_id: int) -> dict[str, Any] | None:
    """The npcs row of a person whose name the player does not know (census on), else None."""
    from app import census_play
    from app.shown_as import name_known

    if not census_play.active() or not int(npc_id or 0):
        return None
    row = conn.execute("SELECT id, code, name, cast_id, outsider, kind_number, location_id FROM npcs WHERE id = ?",
                       (int(npc_id),)).fetchone()
    if row is None:
        return None
    state = census_play.load_state(conn)
    known = {str(c) for c in state.get("known") or []}
    if name_known(dict(row), known, census_play._known_outsiders(state)):
        return None
    return dict(row)


def _stranger_by_code(code: Any) -> bool:
    """True when the person with this code is someone whose name the player does not know (census on)."""
    from app.db import connect

    code = str(code or "").strip().upper()
    if not code:
        return False
    try:
        with connect().closing() as conn:
            row = conn.execute("SELECT id FROM npcs WHERE UPPER(code) = ?", (code,)).fetchone()
            return row is not None and _stranger(conn, int(row["id"])) is not None
    except Exception:
        return False


def _strangers_in_view(conn) -> list[dict[str, Any]]:
    """The living people in view whose name the player does not know (census_play's own reading of 'in view')."""
    from app import census_play

    state = census_play.load_state(conn)
    here_row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    here = int((here_row[0] if here_row else 0) or 0)
    # Where the player stands now (and this turn's talk partners), not the place the turn began at.
    folk = census_play._written_people(conn, here, here,
                                       {str(c) for c in state.get("known") or []}, census_play._known_outsiders(state))
    return [p for p in folk if not p["known"]]


# The story telling that someone introduced themselves: "The stranger introduces herself as Freydis Thorvaldsdottir".
_REPORTED_INTRO_RE = re.compile(
    r"\bintroduc(?:es|ed|ing)\s+(?:her|him|them)sel(?:f|ves)\s+as\s+(?P<name>[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?)\b")
# Names the engine refused to put in this pass (unknown_swap_allowed): repair_turn leaves them, never asks or cuts.
_UNBOUND_THIS_PASS: set[str] = set()


def _self_intros(text: str) -> list[tuple[str, int, int]]:
    """(name, start, end) of each self-introduction: in someone's quoted words ("I'm Maren", "my name is Maren"),
    the quote's span; told by the story ("she introduces herself as Maren"), the words' span."""
    from app import world as W

    out: list[tuple[str, int, int]] = []
    for m in _QUOTE_SPAN_RE.finditer(text):
        quote = m.group(1) if m.group(1) is not None else m.group(2)
        for intro in W._SELF_NAMED_RE.finditer(quote):
            out.append((intro.group("name").strip(), m.start(), m.end()))
    for m in _REPORTED_INTRO_RE.finditer(text):
        if not any(a <= m.start() < b for a, b in ((q.start(), q.end()) for q in _QUOTE_SPAN_RE.finditer(text))):
            out.append((m.group("name").strip(), m.start(), m.end()))
    return out


def _introduces_self(text: str, alias: str) -> list[tuple[int, int]]:
    """Spans of the self-introductions in which someone says ``alias`` is their own name."""
    first = alias.split()[0].lower() if alias.split() else ""
    return [(a, b) for said, a, b in _self_intros(text)
            if said.lower() == alias.lower() or (first and said.split()[0].lower() == first)]


def _quote_window(text: str, start: int, end: int) -> str:
    """The sentence before the quote, the quote, and the rest of the sentence it ends in."""
    stops = ".!?\n"
    a = max(text.rfind(ch, 0, start) for ch in stops)
    if a > 0:
        a = max(text.rfind(ch, 0, a) for ch in stops)
    hits = [i for i in (text.find(ch, end) for ch in stops) if i >= 0]
    return text[max(a, 0):(min(hits) + 1) if hits else len(text)]


def _mark_known(conn, row: dict[str, Any]) -> None:
    from app import census_play

    state = census_play.load_state(conn)
    if str(row.get("cast_id") or ""):
        state["known"] = sorted({str(c) for c in state.get("known") or []} | {str(row["cast_id"])})
    else:
        state[census_play.KNOWN_OUTSIDERS_KEY] = sorted(census_play._known_outsiders(state) | {str(row["id"])})
    census_play.save_state(conn, state)


# The pick ask of this pass (repair_turn, swap_bound): set from the turn's own model, or a test's stand-in.
_PASS_ASK: list[Ask | None] = [None]


@contextlib.contextmanager
def _pass_ask(result: dict[str, Any] | None) -> Iterator[None]:
    previous = _PASS_ASK[0]
    _PASS_ASK[0] = _ASK_OVERRIDE[0] or (model_ask(result) if isinstance(result, dict) else None)
    try:
        yield
    finally:
        _PASS_ASK[0] = previous


def as_seen(conn, people: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The people for a pick ask as the player can see them: someone whose name is not known is their label ("a man
    (A)"), never their name (Stell, 2026-12-15). Census off: unchanged."""
    try:
        from app import shown_as

        folk = {p["code"]: p for p in shown_as.people(conn).values() if p["code"]}
    except Exception:
        return people
    out = []
    for p in people:
        seen = folk.get(str(p.get("code") or "").upper())
        out.append({**p, "name": seen["shown_as"]} if seen is not None and not seen["known"] else p)
    return out


def _ask_intro_pick(conn, text: str, alias: str, quotes: list[tuple[int, int]]) -> dict[str, Any] | None:
    """Whose introduction is it, when the engine's records cannot say: the existing pick ask (``ask_pick``, its
    words unchanged), the sentence and the strangers in view offered by what can be seen. One stranger picked:
    their row; no pick, an unclear reply, no model: None."""
    ask = _PASS_ASK[0]
    if ask is None or not quotes:
        return None
    strangers = _strangers_in_view(conn)
    if len(strangers) < 2:
        return None
    people = []
    for p in strangers:
        row = conn.execute("SELECT role, pronouns FROM npcs WHERE id = ?", (int(p["id"]),)).fetchone()
        people.append({"id": int(p["id"]), "code": p["code"], "name": p["name"],
                       "trade": str((row["role"] if row else "") or "person"), "pronoun": _pronoun(dict(row) if row else {})})
    people = as_seen(conn, people)
    from app.interpreter import plain

    start, end = quotes[0]
    sentence = plain(_quote_window(text, start, end)).strip().lstrip(".!? ").strip()
    started = time.time()
    try:
        reply = ask(PHASE, ask_pick(sentence, alias, people), INTRO_PICK_TOKENS)
    except Exception as exc:
        turn_ledger.note("name_repair", "intro_pick_failed", name=alias, error=f"{type(exc).__name__}: {exc}"[:200])
        return None
    picked = read_pick(reply, len(people))
    turn_ledger.note("name_repair", "intro_pick", name=alias, sentence=sentence[:200], reply=str(reply or "")[:60],
                     picked=(people[picked - 1]["code"] if picked else picked), offered=[p["name"] for p in people][:8],
                     seconds=round(time.time() - started, 3))
    return people[picked - 1] if picked else None


_HE_RE = re.compile(r"\b(?:he|him|his|himself)\b", re.IGNORECASE)
_SHE_RE = re.compile(r"\b(?:she|her|hers|herself)\b", re.IGNORECASE)


def _pointed_stranger(conn, text: str, quotes: list[tuple[int, int]]) -> dict[str, Any] | None:
    """The stranger in view the player's line pointed at this turn (narrator_view.addressed_code), when the words
    beside the introduction do not say the other sex; else None."""
    try:
        from app.narrator_view import addressed_code

        code = addressed_code()
    except Exception:
        code = ""
    if not code:
        return None
    found = [p for p in _strangers_in_view(conn) if str(p.get("code") or "").upper() == code]
    if not found:
        return None
    row = _stranger(conn, int(found[0]["id"]))
    if row is None:
        return None
    pronoun = _pronoun(_person_row(conn, npc_id=int(row["id"])) or {})
    start, end = quotes[0]
    around = _quote_window(text, start, end)
    around = around.replace(text[start:end], " ")  # what the narration says of the speaker, not the speech itself
    he, she = bool(_HE_RE.search(around)), bool(_SHE_RE.search(around))
    if (pronoun == "he" and she and not he) or (pronoun == "she" and he and not she):
        turn_ledger.note("census", "pointed_not_the_speaker", code=code, pronoun=pronoun,
                         why="the words beside the introduction are of the other sex")
        return None
    return row


def unknown_swap_allowed(conn, text: str, alias: str, person: dict[str, Any], decision: str,
                         *, resolved: bool = False) -> bool:
    """May ``alias`` in the prose become ``person``'s real name? True for anyone whose name is known; for a stranger
    only when it is their own self-introduction and the engine can tell it is them (module note above)."""
    target = _swap_target(conn, text, alias, person, decision, resolved=resolved)
    return target is not None and int(target["id"]) == int(person["id"])


def _swap_target(conn, text: str, alias: str, person: dict[str, Any], decision: str,
                 *, resolved: bool = False) -> dict[str, Any] | None:
    """Whose real name ``alias`` becomes: ``person`` when known or when their introduction is theirs by the engine's
    records; for an introduction the records cannot settle, the stranger the pick ask names (who may be someone
    other than the binder's guess); None: the prose is left and nothing is learned."""
    row = _stranger(conn, int(person.get("id") or 0))
    if row is None:
        return person
    code = str(row.get("code") or "").upper()
    quotes = _introduces_self(text, alias)
    how = ""
    try:
        from app.narrator_view import offered_codes

        if code in offered_codes():
            how = "offered"  # their name was asked for and handed to the narrator this turn: the story gives it
    except Exception:
        pass
    if quotes and not how:
        if resolved:
            how = "picked"
        else:
            strangers = _strangers_in_view(conn)
            stranger_codes = {p["code"] for p in strangers if p["code"]}
            for start, end in quotes:
                near = {c for c in _CODE_TOKEN_RE.findall(_quote_window(text, start, end)) if c in stranger_codes}
                if near == {code}:
                    how = "by_code"
                    break
            if not how and len(strangers) == 1 and int(strangers[0]["id"]) == int(row["id"]):
                how = "only_one_in_view"
    if how:
        _mark_known(conn, row)
        turn_ledger.note("census", "invented_name_repaired", was=alias, code=code, npc_id=int(row["id"]), how=how,
                         path=decision)
        return person
    if quotes:
        # The engine's own record first: the one stranger the player's line pointed at (a typed @code or a name) is
        # the one the narrator was told answers, so an introduction in that turn is theirs (controlled run b-202 T5:
        # "I study @A", the old man answers "I'm Thackeray", the binder had guessed a pie seller out of view). Not
        # when the words beside the quote are plainly of the other sex.
        pointed = _pointed_stranger(conn, text, quotes)
        if pointed is not None:
            _mark_known(conn, pointed)
            turn_ledger.note("census", "invented_name_repaired", was=alias, code=str(pointed["code"] or "").upper(),
                             npc_id=int(pointed["id"]), how="addressed", path=decision,
                             **({"bound_to": code} if int(pointed["id"]) != int(row["id"]) else {}))
            return person if int(pointed["id"]) == int(row["id"]) else _person_row(conn, npc_id=int(pointed["id"]))
        # Stell's standing rule for a name written without its code: one sentence, the people present, a pick, the
        # engine writes the name in (a-101 T1: "He introduces himself as Elric", two strangers in view).
        chosen = _ask_intro_pick(conn, text, alias, quotes)
        picked_row = _stranger(conn, int(chosen["id"])) if chosen else None
        if picked_row is not None:
            _mark_known(conn, picked_row)
            turn_ledger.note("census", "invented_name_repaired", was=alias, code=str(picked_row["code"] or "").upper(),
                             npc_id=int(picked_row["id"]), how="picked", path=decision,
                             **({"bound_to": code} if int(picked_row["id"]) != int(row["id"]) else {}))
            return _person_row(conn, npc_id=int(picked_row["id"]))
    _UNBOUND_THIS_PASS.add(alias)
    turn_ledger.note("census", "invented_name_unbound", was=alias, code=code, npc_id=int(row["id"]), path=decision,
                     why="not their own introduction the engine can tie to them: the prose is left, nothing learned"
                     if not quotes else "their introduction, but the engine cannot tell it is them")
    return None


def swap_self_intro(conn, text: str, player_line: str) -> str:
    """A stranger introducing themselves in their own quoted words under a name of the story's own ("I'm Maren," with
    the baker [[B]] the one stranger's code beside the quote, or the only stranger in view): the name the engine made
    for them goes in, it is known from this turn, and the story's name is kept as their alias (so a later "Maren" is
    them too). The narrow repair of module note "A name the story invents": nothing else is read as theirs."""
    from app.unmet_names import _ordinary

    strangers = _strangers_in_view(conn)
    if not strangers or not text.strip():
        return text
    by_code = {p["code"]: p for p in strangers if p["code"]}
    all_codes = {str(r[0] or "").upper() for r in conn.execute("SELECT code FROM npcs") if r[0]}
    player = {w for (n,) in conn.execute("SELECT name FROM player WHERE id = 1") for w in _words_of(str(n or ""))}
    ordinary = _ordinary()
    aliases = load_aliases(conn)
    todo: list[tuple[str, dict[str, Any]]] = []
    seen: set[str] = set()
    for name, start, end in _self_intros(text):
        if name in seen or name in aliases or not _looks_like_name(name) \
                or name.split()[0].lower() in ordinary or _words_of(name) & player:
            continue
        seen.add(name)
        if conn.execute("SELECT 1 FROM npcs WHERE name = ? COLLATE NOCASE", (name,)).fetchone() is not None:
            continue  # someone on record by that very name
        near = {c for c in _CODE_TOKEN_RE.findall(_quote_window(text, start, end)) if c in all_codes}
        if near:
            who = by_code.get(next(iter(near))) if len(near) == 1 else None
        else:
            who = strangers[0] if len(strangers) == 1 else None
        if who is None:
            continue
        person = _person_row(conn, npc_id=int(who["id"]))
        if person is not None:
            todo.append((name, person))
    if not todo:
        return text
    new_text = _apply_swaps(conn, text, todo, player_line, "self_intro_swapped")
    if new_text != text:
        for name, person in todo:
            aliases[name] = {"npc_id": int(person["id"]), "code": str(person.get("code") or ""),
                             "person": str(person["name"]), "turn": _turn_of(conn)}
        save_aliases(conn, aliases)
    return new_text


def _apply_swaps(conn, text: str, pairs: list[tuple[str, dict[str, Any]]], player_line: str,
                 decision: str, grown: dict[str, list[str]] | None = None, *, resolved: bool = False) -> str:
    """Swap each alias for its person, in order; with ``grown`` (this turn's binds), fuller names found go in it by alias.

    A person whose name the player does not know takes their name only where ``unknown_swap_allowed`` says so."""
    from app import census_play

    if not pairs:
        return text
    protected = _protected_spans(text, player_line)
    phrases = place_phrases(conn, census_play.spot_of(conn))
    places = place_spans(text, phrases)
    words_of_places = venue_words(phrases)
    for alias, person in pairs:
        fuller: list[str] = []
        new_text, count = _swap(text, alias, person, protected, places, grow=grown is not None, grown=fuller,
                                place_words=words_of_places)
        if not count:
            continue
        # The gate sits on what the swap would change, not on the alias written whole (run1 T3: "Beatrix
        # Fletcher" was gone from the prose, the swap still wrote "Aethelflaed Mercer" for two "Beatrix").
        target = _swap_target(conn, text, alias, person, decision, resolved=resolved)
        if target is None:
            continue
        if int(target["id"]) != int(person["id"]):
            person = target
            fuller = []
            new_text, count = _swap(text, alias, person, protected, places, grow=grown is not None, grown=fuller,
                                    place_words=words_of_places)
            if not count:
                continue
        if grown is not None and fuller:
            grown[alias] = fuller
        turn_ledger.note("name_repair", decision, was=alias, person=person["name"], code=str(person.get("code") or ""),
                         mentions=count, **({"fuller": fuller[:3]} if fuller else {}))
        text = _mend_pronouns(conn, new_text, person, alias)
        protected = _protected_spans(text, player_line)
        places = place_spans(text, phrases)
    return text


def swap_bound(conn, result: dict[str, Any], player_input: str = "", turn: int = 0) -> int:
    """This turn's bound figures wear their person's name in the prose, and are remembered (module doc, 0).

    Called inside apply_turn on its own connection, after the turn's people are
    filed and before the prose is. Returns how many names were swapped.
    """
    from app import census_play
    from app import world as W

    pairs = census_play.bound_this_turn()
    if not pairs or not isinstance(result, dict):
        return 0
    aliases = load_aliases(conn)
    todo: list[tuple[str, dict[str, Any]]] = []
    for proposed, person_name in pairs:
        if not _looks_like_name(proposed):
            continue
        person = _person_row(conn, name=person_name)
        if person is None or proposed.strip().lower() == str(person["name"]).lower():
            continue
        aliases[proposed.strip()] = {"npc_id": int(person["id"]), "code": str(person.get("code") or ""),
                                     "person": str(person["name"]), "turn": int(turn or 0)}
        turn_ledger.note("name_repair", "alias_made", was=proposed.strip(), person=person["name"], turn=int(turn or 0))
        todo.append((proposed.strip(), person))
    if not todo:
        return 0
    save_aliases(conn, aliases)
    text = W._narration_text_of(result)
    if not text.strip():
        return 0
    grown: dict[str, list[str]] = {}
    # Who opened a house door is the engine's own pick (census_play.bind_knock_answer: nobody in the house was in
    # view), so their introduction is theirs, as with a picked answerer; a bind guessed among people in view is not.
    # A bind the records settle (one candidate at the venue the prose names: census_play.SURE_RULES) is too.
    knock = census_play.bound_this_turn_by("knock") | census_play.bound_sure_this_turn()
    picked = [pair for pair in todo if pair[0] in knock]
    new_text = text
    with _pass_ask(result):
        if picked:
            new_text = _apply_swaps(conn, new_text, picked, W._player_line(player_input), "bound_swapped", grown,
                                    resolved=True)
        rest = [pair for pair in todo if pair[0] not in knock]
        if rest:
            new_text = _apply_swaps(conn, new_text, rest, W._player_line(player_input), "bound_swapped", grown)
    if grown:
        # The figure's fuller name in the prose ("Bertram" proposed, "Bertram Jessop" written) is its alias too.
        for alias, fuller in grown.items():
            rec = aliases.get(alias)
            for name in fuller:
                if rec and _looks_like_name(name) and name not in aliases:
                    aliases[name] = dict(rec)
                    turn_ledger.note("name_repair", "alias_made", was=name, person=rec.get("person"), turn=int(turn or 0))
        save_aliases(conn, aliases)
    if new_text != text:
        W._set_narration_text(result, new_text)
    return len(todo)


def swap_invented(conn, result: dict[str, Any], prompt_context: dict[str, Any] | None, player_input: str = "",
                  proposed: list[dict[str, Any]] | None = None) -> int:
    """An op's new name for a census person seated here, never filed: the prose's use of it wears their name.

    Census run 7, T2: at the forge, with the smith Efa Knight handed, the retried draft proposed NPC_NEW
    "Leofric" ROLE "blacksmith" and wrote '"Leofric," you greet her.'; the op was not filed (the name was
    only spoken), so no binder ran and the invented name stayed in the prose. Called in apply_turn after the
    binds and their swap: a proposal whose name is on no row and was bound to no one, and whose role is the
    work of exactly one census person handed here (and of no other unfiled proposal), is that person: the
    name is swapped for theirs (kept as an alias, like a bound figure's) and noted
    ``census/invented_name_dropped``. Returns how many names were swapped.
    """
    from app import census_play
    from app import world as W
    from app.prompts import _location_with_people

    if not isinstance(result, dict):
        return 0
    text = W._narration_text_of(result)
    if not text.strip():
        return 0
    source = _location_with_people(prompt_context or {}) if isinstance(prompt_context, dict) else {}
    seated = [n for n in (source or {}).get("npcs") or []
              if isinstance(n, dict) and str(n.get("cast_id") or "") and int(n.get("id") or 0)
              and not int(n.get("dead") or 0)]
    if not seated:
        return 0
    aliases = load_aliases(conn)
    bound = {str(p).strip().lower() for p, _person in census_play.bound_this_turn()}
    picks: list[tuple[str, dict[str, Any], str]] = []
    # ``proposed``: the ops' people before the readers dropped the unshown ones (apply_turn); else the turn's own.
    for npc in (proposed if proposed is not None else result.get("npcs") or []):
        if not isinstance(npc, dict) or str(npc.get("code") or "").strip():
            continue
        name = str(npc.get("name") or "").strip()
        if not name or not _looks_like_name(name) or name in aliases or name.lower() in bound:
            continue
        if not re.search(r"(?<![\w'])" + re.escape(name) + r"(?![\w])", text):
            continue
        if conn.execute("SELECT 1 FROM npcs WHERE name = ? COLLATE NOCASE", (name,)).fetchone() is not None:
            continue  # filed (bound or on record)
        families = census_play.trade_families(census_play._words(str(npc.get("role") or "")))
        if not families:
            continue
        fits = [n for n in seated
                if census_play.trade_families(census_play._words(str(n.get("role") or ""))) & families]
        if len(fits) != 1:
            continue
        person = _person_row(conn, npc_id=int(fits[0]["id"]))
        if person is None or person["name"].lower() == name.lower():
            continue
        picks.append((name, person, str(npc.get("role") or "")))
    # Two invented names for one person are two figures, not one renamed twice: left as they are.
    counts: dict[int, int] = {}
    for _name, person, _role in picks:
        counts[int(person["id"])] = counts.get(int(person["id"]), 0) + 1
    todo: list[tuple[str, dict[str, Any]]] = []
    for name, person, role in picks:
        if counts[int(person["id"])] != 1:
            continue
        aliases[name] = {"npc_id": int(person["id"]), "code": str(person.get("code") or ""),
                         "person": str(person["name"]), "turn": _turn_of(conn)}
        turn_ledger.note("census", "invented_name_dropped", name=name, person=person["name"],
                         role=role[:60], why="an op named a census person seated here anew")
        todo.append((name, person))
    if not todo:
        return 0
    save_aliases(conn, aliases)
    new_text = _apply_swaps(conn, text, todo, W._player_line(player_input), "invented_swapped")
    if new_text != text:
        W._set_narration_text(result, new_text)
    return len(todo)


def swap_picked_intro(conn, result: dict[str, Any], npc_id: int, player_input: str = "") -> str:
    """The one the engine picked to answer a name asked for says another name for themselves: that name is theirs.

    Census run 11, T12: "I go to the next stall and ask its keeper's name." was handed the picked Ilbert Grosvenor
    and the story's stall keeper said '"I'm Marjorie Cropper, but most folks call me Marjorie or just 'Mags' these
    days."'. A self-introduction ("I'm X", "my name is X", "call me X") inside a quote, with a name nobody on record
    wears in full and that is not the picked person's, is the picked person speaking: the name is swapped for theirs
    in the prose and kept as an alias (like a bound figure's), never cut. When the prose shows the speaker as the
    other sex than the picked person's, the speaker is someone else: nothing is swapped. Returns "swapped", "left"
    (an introduction under another name stands) or "" (none). Noted ``name_repair/picked_intro_swapped`` / ``_left``.
    """
    from app import census_play
    from app import world as W

    if not isinstance(result, dict) or not int(npc_id or 0):
        return ""
    person = _person_row(conn, npc_id=int(npc_id))
    if person is None:
        return ""
    text = W._narration_text_of(result)
    if not text.strip():
        return ""
    own = _words_of(person["name"])
    player = {w for (n,) in conn.execute("SELECT name FROM player WHERE id = 1") for w in _words_of(n)}
    names: list[str] = []
    for span in re.findall(r"\"([^\"]+)\"|“([^”]+)”", text):
        quote = span[0] or span[1]
        for m in W._SELF_NAMED_RE.finditer(quote):
            name = m.group("name").strip()
            words = _words_of(name)
            # Their own name or a part of it is no other name; a given name of theirs with another family name
            # ("Marjorie Cropper" said by Marjorie Stafford) is.
            if not words or words <= own or words & player or name in names:
                continue
            if conn.execute("SELECT 1 FROM npcs WHERE name = ? COLLATE NOCASE", (name,)).fetchone() is not None:
                continue  # someone on record by that very name
            names.append(name)
    if not names:
        return ""
    want = {"he": "male", "she": "female"}.get(_pronoun(person), "")
    flat = census_play._flat(text)
    todo: list[tuple[str, dict[str, Any]]] = []
    for name in names:
        shown = census_play._prose_sex(flat, [name, name.split()[0]])
        if want and shown and shown != want:
            turn_ledger.note("name_repair", "picked_intro_left", name=name, person=person["name"], shown=shown,
                             why="the prose shows the speaker as the other sex than the picked person")
            return "left"
        todo.append((name, person))
    aliases = load_aliases(conn)
    for name, _p in todo:
        aliases[name] = {"npc_id": int(person["id"]), "code": str(person.get("code") or ""),
                         "person": str(person["name"]), "turn": _turn_of(conn)}
    save_aliases(conn, aliases)
    new_text = _apply_swaps(conn, text, todo, W._player_line(player_input), "picked_intro_swapped", resolved=True)
    if new_text != text:
        W._set_narration_text(result, new_text)
    return "swapped"


# "Given Family": two capitalised words, the run the story wrote for someone (census run 12).
_FULL_RUN_RE = re.compile(r"(?<![\w'’])([A-Z][a-z]+(?:-[A-Z][a-z]+)?) ([A-Z][a-z]+)(?![\w'’])")
# Kin beside a name: "her father, Hywel Knight" is another person of that family, never her under another name.
_KIN_RE = re.compile(r"\b(?:father|mother|brother|sister|son|daughter|wife|husband|uncle|aunt|cousin|nephew|niece|"
                     r"grand\w+|widow\w*|kin|kinsman|kinswoman|twin|pa|ma|da|mam|papa|mama|late|"
                     r"ancestor|forebear|parents?|children|child)\b", re.I)


def _registry_sex(given: str) -> str:
    """The sex every registry gives a given name, when they agree; "" otherwise."""
    from app import name_registry

    sexes: set[str] = set()
    for reg in name_registry.registries():
        for sex, names in (reg.get("given") or {}).items():
            if given in names:
                sexes.add(str(sex))
    return next(iter(sexes)) if len(sexes) == 1 else ""


def _sentence_around(text: str, start: int, end: int) -> str:
    a = max(text.rfind(ch, 0, start) for ch in ".!?\n") + 1
    hits = [i for i in (text.find(ch, end) for ch in ".!?\n") if i >= 0]
    return text[a:(min(hits) + 1) if hits else len(text)]


def swap_wrong_given(conn, text: str, prompt_context: dict[str, Any] | None, player_line: str) -> str:
    """Someone here told under another given name with their own family name, or the name of the place they keep,
    wears their own name (no ask, nothing cut; census run 12).

    T1: Efa Knight, the smith the player greeted, was "Nesta Knight" (an engine rename then); T18: in Cropper's Bakery
    the baker Amabilia Draper was "Lucette Cropper", and the name repair asked about '"Morning, Lucette. ..."' (the
    story's own words for the player) and "Lucette's smile widens." one sentence at a time; the 8B said 0 to both and
    both were cut. A run "Given Family" whose given name is in the registries and on no one on record (nor typed by
    the player), whose family name is the family of a person handed here, or a word of the name of the place a
    person handed here works at, is that person: one candidate after the sex the prose (else the registry) gives the
    name, the one spoken with or the place's keeper when there are more. A run beside a kin word ("her father, X
    Knight") is someone else. Swapped by the alias swap (every mention, the given name too), kept as an alias, noted
    ``name_repair/wrong_given_swapped``.
    """
    from app import census_play
    from app.prompts import _location_with_people

    source = _location_with_people(prompt_context or {}) if isinstance(prompt_context, dict) else {}
    current = (prompt_context or {}).get("current_location") if isinstance(prompt_context, dict) else None
    here_id = int((current or {}).get("id") or 0) if isinstance(current, dict) else 0
    here_name = str((current or {}).get("name") or "") if isinstance(current, dict) else ""
    seated = [n for n in (source or {}).get("npcs") or []
              if isinstance(n, dict) and int(n.get("id") or 0) and str(n.get("name") or "").strip()
              and not int(n.get("dead") or 0)]
    if not seated or not text.strip():
        return text
    on_record = {w for (n,) in conn.execute("SELECT name FROM npcs") for w in _words_of(str(n or ""))}
    on_record |= {w for (n,) in conn.execute("SELECT name FROM player WHERE id = 1") for w in _words_of(str(n or ""))}
    typed = _words_of(player_line)
    conv = (prompt_context or {}).get("conversation_turn") if isinstance(prompt_context, dict) else None
    spoken = {str(c).upper() for c in ((conv or {}).get("addressed") or []) if c} if isinstance(conv, dict) else set()
    for t in ((conv or {}).get("talking_to") or []) if isinstance(conv, dict) else []:
        if isinstance(t, dict) and t.get("code"):
            spoken.add(str(t["code"]).upper())
    picked = census_play.picked_this_turn() or {}
    flat = census_play._flat(text)
    aliases = load_aliases(conn)
    todo: list[tuple[str, dict[str, Any]]] = []
    seen: set[str] = set()
    for m in _FULL_RUN_RE.finditer(text):
        given, family = m.group(1), m.group(2)
        full = f"{given} {family}"
        if full in seen or full in aliases:
            continue
        seen.add(full)
        low = given.lower()
        if low not in given_words() or low in on_record or low in typed or low in _HARD or low in _TITLES:
            continue
        if _KIN_RE.search(_sentence_around(text, m.start(), m.end())):
            turn_ledger.note("name_repair", "wrong_given_left", name=full, why="kin beside the name")
            continue
        fam = family.lower()
        cands = [n for n in seated if str(n["name"]).split()[-1].lower() == fam and str(n["name"]).split()[0] != given]
        by = "family"
        if not cands:
            by = "place"

            def works_at(n: dict[str, Any]) -> str:
                if n.get("workplace"):
                    return str(n["workplace"])
                return here_name if here_id and int(n.get("workplace_id") or 0) == here_id else ""

            cands = [n for n in seated if fam in _place_words_of(works_at(n))]
        if not cands:
            continue
        sex = census_play._prose_sex(flat, [full, given]) or _registry_sex(given)
        want = {"male": "he", "female": "she"}.get(sex, "")
        if want:
            cands = [n for n in cands if _pronoun(n) == want]
        if len(cands) > 1:
            pick = [n for n in cands if str(n.get("code") or "").upper() in spoken
                    or (picked.get("npc") and int(picked["npc"]) == int(n["id"]))]
            if len(pick) != 1:
                keepers = {int(r[0] or 0) for r in conn.execute(
                    "SELECT keeper_npc_id FROM locations WHERE COALESCE(keeper_npc_id, 0) != 0")}
                pick = [n for n in cands if int(n["id"]) in keepers]
            cands = pick
        if len(cands) != 1:
            turn_ledger.note("name_repair", "wrong_given_left", name=full, why="no one person", by=by,
                             candidates=len(cands))
            continue
        person = _person_row(conn, npc_id=int(cands[0]["id"]))
        if person is None or person["name"].lower() == full.lower():
            continue
        todo.append((full, person))
    if not todo:
        return text
    for name, person in todo:
        aliases[name] = {"npc_id": int(person["id"]), "code": str(person.get("code") or ""),
                         "person": str(person["name"]), "turn": _turn_of(conn)}
    save_aliases(conn, aliases)
    return _apply_swaps(conn, text, todo, player_line, "wrong_given_swapped")


def _turn_of(conn) -> int:
    from app import world as W

    try:
        return int(W._turn_value(conn))
    except Exception:
        return 0


def swap_aliases(conn, text: str, player_line: str) -> str:
    """Names kept from earlier bindings become their person's name (no ask); an alias a real person now wears ends."""
    aliases = load_aliases(conn)
    if not aliases:
        return text
    here_row = conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()
    here = int(here_row[0] or 0) if here_row else 0
    keep: dict[str, dict[str, Any]] = {}
    todo: list[tuple[str, dict[str, Any]]] = []
    for alias, rec in aliases.items():
        person = _person_row(conn, npc_id=int((rec or {}).get("npc_id") or 0))
        if person is None or int(person.get("dead") or 0):
            turn_ledger.note("name_repair", "alias_ended", was=alias, why="person gone")
            continue
        given = alias.split()[0].lower()
        real = conn.execute(
            "SELECT name FROM npcs WHERE location_id = ? AND id != ? AND COALESCE(dead, 0) = 0", (here, int(person["id"]))
        ).fetchall()
        if any(str(r[0] or "").lower() == alias.lower() or str(r[0] or "").lower().split()[:1] == [given]
               for r in real):
            turn_ledger.note("name_repair", "alias_ended", was=alias, why="a real person of that name is here")
            continue
        keep[alias] = rec
        todo.append((alias, person))
    if keep != aliases:
        save_aliases(conn, keep)
    if not todo:
        return text
    return _apply_swaps(conn, text, todo, player_line, "alias_swapped")


# ---------------------------------------------------------------------------
# The repair
# ---------------------------------------------------------------------------


def _pronoun(person: dict[str, Any]) -> str:
    p = str(person.get("pronouns") or "").strip().lower()
    return {"he": "he", "she": "she"}.get(p.split("/")[0], "they")


def handed_people(prompt_context: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The living people at the player's place in the context the narrator read: name, code, trade, he/she."""
    from app.prompts import _location_with_people

    out: list[dict[str, Any]] = []
    source = _location_with_people(prompt_context or {}) if isinstance(prompt_context, dict) else {}
    for npc in (source or {}).get("npcs") or []:
        if not isinstance(npc, dict) or not str(npc.get("name") or "").strip():
            continue
        if int(npc.get("dead") or 0) or int(npc.get("died_turn") or 0) > 0:
            continue
        out.append({"name": str(npc["name"]).strip(), "code": str(npc.get("code") or ""),
                    "trade": str(npc.get("role") or "person"), "pronoun": _pronoun(npc),
                    "kind": str(npc.get("kind") or ""), "kind_number": int(npc.get("kind_number") or 0)})
    return out


def label_for(person: dict[str, Any], *, opens: bool) -> tuple[str, str]:
    """(first mention with code, a later mention) for a person; a numbered outsider is 'the <kind>'."""
    from app import unnamed

    name, code = person["name"], person.get("code") or ""
    if person.get("kind") and person.get("kind_number") and name == unnamed.numbered(person["kind"], person["kind_number"]):
        said = unnamed.story_label(person["kind"], definite=True)
        if opens:
            said = said[:1].upper() + said[1:]
        return (f"{said} [[{code}]]" if code else said), said
    return (f"{name} [[{code}]]" if code else name), name.split()[0]


def _fill(text: str, start: int, end: int, unit_end: int, name: str, person: dict[str, Any], unit_start: int) -> str:
    """The fault's name words and any repeat of the same name in the same sentence, replaced; the rest untouched."""
    first, later = label_for(person, opens=_opens_sentence(text, start, unit_start))
    head, tail = text[:start], text[end:unit_end]
    rest = text[unit_end:]
    tail = re.sub(r"(?<![\w'])" + re.escape(name) + r"(?![\w])", later, tail)
    return head + first + tail + rest


_YOU_SAY_RE = re.compile(r"\byou\s+(?:\w+\s+){0,2}?(?:say|reply|greet|call|ask|answer|add|tell|offer|murmur|mutter|"
                         r"whisper|shout|begin|venture|respond|speak)\w*\b", re.I)
_QUOTED_RE = re.compile(r"\"[^\"]*\"|“[^”]*”")


def narrated_player_speech(spans: list[tuple[int, int, str]], i: int, text: str) -> bool:
    """The sentence is the player's quoted words the story wrote ('"Morning, Lucette." ' after "You smile.", or
    '"...," you say'): a quote whose own tag is "you", or a bare quote right after a sentence that opens on "You"."""
    sentence = spans[i][2]
    if not _QUOTED_RE.search(sentence):
        return False
    outside = _QUOTED_RE.sub(" ", sentence)
    if _YOU_SAY_RE.search(outside):
        return True
    if re.search(r"[A-Za-z]", outside) or i == 0:
        return False
    prev_start, prev_end, prev = spans[i - 1]
    if "\n" in text[prev_end:spans[i][0]]:
        return False
    return bool(re.match(r"\s*You\b", prev)) and not _QUOTED_RE.search(prev)


def drop_address(sentence: str, name: str) -> str | None:
    """The sentence with ``name`` taken out where it is only a name of address inside a quote ('"Morning, Lucette."'
    -> '"Morning."', '"Lucette, how are you?"' -> '"How are you?"'); None when the name stands otherwise too."""
    n = re.escape(name)
    out = re.sub(r",\s*" + n + r"(?=\s*[.!?,;:\"”])", "", sentence)
    out = re.sub(r"([\"“]\s*)" + n + r",\s*(\w)", lambda m: m.group(1) + m.group(2).upper(), out)
    if out == sentence or re.search(r"(?<![\w'’])" + n + r"(?![\w])", out):
        return None
    return out


def repair_turn(result: dict[str, Any], player_input: str, prompt_context: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Swap aliases, then find, ask, fill or cut (module doc). Writes the turn's prose back when it changed."""
    from app import census_play
    from app.db import connect
    from app.interpreter import FLOOR_CHARS, FLOOR_SHARE, _cut, plain, units
    from app import world as W

    text = W._narration_text_of(result)
    if not text.strip():
        return []
    player_line = W._player_line(player_input)
    _UNBOUND_THIS_PASS.clear()
    with connect().closing() as conn, _pass_ask(result):
        swapped = swap_aliases(conn, text, player_line)
        conn.commit()
        if swapped != text:
            W._set_narration_text(result, swapped)
            text = swapped
        # A stranger introducing themselves under a name of the story's own, whom the engine can tell (Stell,
        # 2026-12-15): their own name goes in and is known.
        introduced = swap_self_intro(conn, text, player_line)
        conn.commit()
        if introduced != text:
            W._set_narration_text(result, introduced)
            text = introduced
        spot = census_play.spot_of(conn)
        if spot is None:
            return []
        # Someone here under another given name keeps theirs, before anything is asked or cut (census run 12).
        renamed = swap_wrong_given(conn, text, prompt_context, player_line)
        conn.commit()
        if renamed != text:
            W._set_narration_text(result, renamed)
            text = renamed
        handed = handed_people(prompt_context)
        # The pick ask is shown the people as the player sees them: a stranger by their label, never their name.
        handed_seen = as_seen(conn, handed)
        proposed = [str(n.get("name") or "") for n in result.get("npcs") or []
                    if isinstance(n, dict) and not str(n.get("code") or "").strip()]
        look = Lookup(conn, handed, player_line, spot, proposed)
        spans = units(text)
        faults = find_faults(text, spans, look)
    if not faults:
        return []
    proposed_words = {w for name in proposed for w in _words_of(name)}
    quotes, runs = player_word_runs(player_line)
    open_faults: list[dict[str, Any]] = []
    for fault in faults:
        sentence = plain(spans[fault["unit"]][2])
        if is_players_words(spans[fault["unit"]][2], quotes, runs):
            turn_ledger.note("name_repair", "player_words_left", name=fault["name"], sentence=sentence[:200])
        elif _words_of(fault["name"]) and any(_words_of(fault["name"]) <= _words_of(u) for u in _UNBOUND_THIS_PASS):
            # The story's name for someone whose name the player does not know, which the engine would not swap
            # for their real one above: left as written, never asked about or cut (Stell, 2026-12-15).
            turn_ledger.note("name_repair", "left_name_not_known", name=fault["name"], sentence=sentence[:200])
        elif _words_of(fault["name"]) and _words_of(fault["name"]) & proposed_words:
            # The binder's to settle: a name an op of this turn proposes, in full or in part ("Bertram"
            # proposed, "I'm Bertram Jessop" written: census run 5, F2, T27, where the sentence was cut).
            turn_ledger.note("name_repair", "left_for_binder", name=fault["name"], sentence=sentence[:200],
                             why="proposed")
        elif not handed:
            turn_ledger.note("name_repair", "unbound_name", name=fault["name"], sentence=sentence[:240])
        elif fault.get("intro"):
            # Someone saying their own name is a figure the prose introduces, never cut: the prose
            # readers propose the self-named to the binder (world._self_named_people); bound, the swap
            # puts the person's name in; refused, the sentence stays and the binder notes it.
            turn_ledger.note("name_repair", "left_for_binder", name=fault["name"], sentence=sentence[:200],
                             why="introduced")
        elif not fault.get("sure", True):
            # Too weak to cut or fill for (module doc, 4): left, never asked.
            turn_ledger.note("name_repair", "left_not_a_name", name=fault["name"], sentence=sentence[:200])
        else:
            open_faults.append(fault)
    if not open_faults:
        return []
    if not model_wrote(result):
        turn_ledger.note("name_repair", "not_asked_no_model", names=[f["name"] for f in open_faults][:6])
        return []
    ask = _ASK_OVERRIDE[0] or model_ask(result)
    if ask is None:
        return []
    repairs: list[dict[str, Any]] = []
    to_cut: list[tuple[int, int, str]] = []
    fills: list[tuple[dict[str, Any], dict[str, Any]]] = []
    addresses: list[tuple[str, str]] = []
    for fault in open_faults[:MAX_REPAIRS]:
        u_start, u_end, sentence = spans[fault["unit"]]
        reply: Any = None
        started = time.time()
        error = ""
        try:
            reply = ask(PHASE, ask_pick(plain(sentence), fault["name"], handed_seen), MAX_TOKENS)
        except Exception as exc:  # the model is down or slow: no answer, the sentence is cut
            error = f"{type(exc).__name__}: {exc}"[:200]
        picked = read_pick(reply, len(handed))
        record = {"name": fault["name"], "sentence": plain(sentence)[:240], "reply": str(reply or "")[:60],
                  "seconds": round(time.time() - started, 3)}
        if error:
            record["error"] = error
        if picked and speaks_own_name(sentence, fault, handed[picked - 1], text, u_start):
            # The one speaking would say their own name as an address: the pick is the speaker,
            # not the one named. Left as written and noted (census run 5, H2).
            person = handed[picked - 1]
            record.update(done="left_speaker_own_name", person=person["name"], code=person["code"])
        elif picked and _stranger_by_code(handed[picked - 1].get("code")):
            # Filling in the real name of someone whose name the player does not know would tell it (Stell,
            # 2026-12-15): the sentence is left as the story wrote it, nothing is learned.
            person = handed[picked - 1]
            record.update(done="left_name_not_known", person=person["code"], code=person["code"])
            turn_ledger.note("census", "invented_name_unbound", was=fault["name"], code=person["code"],
                             path="pick_fill", why="the pick is someone whose name the player does not know")
        elif picked:
            person = handed[picked - 1]
            record.update(done="filled", person=person["name"], code=person["code"])
            fills.append((fault, person))
        elif narrated_player_speech(spans, fault["unit"], text):
            # The player's quoted words, even the ones the story wrote for them, are never cut (census run 12, T18:
            # '"Morning, Lucette. Just passing through but thought I'd say hello."' went, reply "0"): the name is
            # dropped where it is only an address, else the sentence stays as written.
            dropped = drop_address(sentence, fault["name"])
            if dropped is not None:
                record["done"] = "address_dropped"
                addresses.append((sentence, dropped))
            else:
                record["done"] = "player_speech_left"
        else:
            record["done"] = "cut"
            if fault["unit"] == 0:
                record["done"] = "kept_first_sentence"
            else:
                to_cut.append((u_start, u_end, sentence))
        repairs.append(record)
    # Fills back to front, so the earlier offsets hold; address drops and cuts after, on the filled text.
    new_text = text
    for fault, person in sorted(fills, key=lambda fp: -fp[0]["start"]):
        u_start, u_end, _s = spans[fault["unit"]]
        new_text = _fill(new_text, fault["start"], fault["end"], u_end, fault["name"], person, u_start)
    for was, now in addresses:
        if was in new_text:
            new_text = new_text.replace(was, now, 1)
    if to_cut:
        filled_spans = units(new_text)
        wanted = {plain(s).strip() for _a, _b, s in to_cut}
        picked_spans = [(a, b, s) for a, b, s in filled_spans if plain(s).strip() in wanted]
        cut = new_text
        for a, b, _s in sorted(picked_spans, reverse=True):
            cut = _cut(cut, a, b)
        before, after = len(plain(new_text)), len(plain(cut))
        if picked_spans and after >= FLOOR_CHARS and after >= before * FLOOR_SHARE:
            new_text = cut
        else:
            for record in repairs:
                if record.get("done") == "cut":
                    record["done"] = "kept_floor"
    for record in repairs:
        turn_ledger.note("name_repair", str(record.get("done") or ""), **{k: v for k, v in record.items() if k != "done"})
    if new_text != text:
        W._set_narration_text(result, new_text)
    return repairs
