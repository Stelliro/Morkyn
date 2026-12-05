"""The Clerk, stage 3b: the scene reader, proposals only (docs/Clerk.md "After the draft").

After the draft the engine reads the narration for what the scene introduced, and files records,
never moves: a price quoted becomes an open trade offer (app/trade.py), a thing a person here
holds out becomes that person's holding and a gift offer, a thing lying in the place after the
player searched or looked becomes the place's holding. Nothing reaches the purse or the inventory
here: a find becomes a ``take`` only when the player's next line takes it (stage 2 then sees the
holdings row and clerk.check passes).

Engine first: candidates by keyword over the narration's sentences and the engine's own records
(the people here, the rows the player holds, the world's coin words through app.currency, the
player's own offer from the line). One yes/no per candidate in the interpreter's plain shape, at
most MAX_ASKS; "no" drops; no answer drops (the scene has no codes to lean on). The player's own
offer (confirmed before the draft by stage 2) is filed without an ask; the other side's answer
with a sum becomes a counter (trade.counter_offer) after one ask.

After a search line (the player's line matches _SEARCHED_RE) the find cues are too few for a scene
that simply lists what lies about (stage1 F-B: "There's an old radio ..., some rusted tools ... and
several lengths of frayed electrical wire" filed nothing, and "The items are scattered" filed
``items are``). So a search turn gets one **list ask** over the narration in the same plain shape
(``list_ask_text``): what things lie here the player could pick up, one per line, none if nothing.
The engine keeps the answers that name a thing (``list_finds``: not scenery, not a person, not held,
not junk, at most four words, at most MAX_LIST), files them ``by "find_list"`` and skips the regex
candidates the list already named. Every find candidate, regex or list, passes the junk guard in
``_is_thing``: a noun whose last word is a verb, auxiliary or adverb, or that is a bare pronoun or
determiner, is never a thing.

``shown_before`` (stage1 F-C) is the pre-draft side: the sentences of the previous scene that name
a thing the player's line takes, and the one yes/no over them (``shown_ask_text``); world's
``_clerk_reconcile_take`` files the holding on a yes so the take goes through instead of refused.
Stage 7 (clerk-stage2) adds its two mirrors: ``person_shown_before`` / ``present_ask_text`` (F-O: the other
side of a pay or trade is on record elsewhere; the previous scene has them with the player) and
``stock_ask_text`` (F-K: a buy of a thing the seller has no holding for; the previous scene showed their
stock). The list ask runs only on a search-class line (``_LIST_SEARCH_RE``: search, rummage, look around,
go through, check the drawer), never on a handling line ("take out", "pull", "reach": F-P filed a
bystander's cigarette as a holding of the street); the regex cues keep ``_SEARCHED_RE``.

``proposals_from_scene`` is pure (no database); ``file_proposals`` writes the records. Tests set
ASK_OVERRIDE[0]; the game leaves it None.

Run the tests:  .venv/bin/python -m unittest tests.test_clerk_scene
"""
from __future__ import annotations

import re
import sqlite3
from typing import Any, Callable

from app import clerk, currency, trade, turn_ledger
from app import clerk_read

Ask = Callable[[str, str, int], str]

ASK_OVERRIDE: list[Ask | None] = [None]
MAX_ASKS = 6
MAX_CANDIDATES = 8
MAX_LIST = 6
MAX_LIST_WORDS = 4
LIST_ASK_TOKENS = 64
GIFT_NOTE = "gift"
FIND_LIST = "find_list"
# A coin lying in the scene with no count stated (stage 8b, F-S): the engine rolls a small pile, seeded like
# the plural roll (unnamed.roll_count), never below two.
COIN_FIND_DICE = "2d6"
COIN_FIND_ROLL_TAG = "clerk_coin_find"

_PRICE_CUE_RE = re.compile(
    r"\b(?:for|costs?|worth|price|give\s+you|pay\s+you|take|sell|buy|asking|charge|yours\s+for|make\s+it|call\s+it|"
    r"I['’]ll\s+go|say|each|apiece|a\s+piece|the\s+lot|all\s+in|flat|"
    # A counter with the thing as "it" or none at all (stage 8b, F-AF: "It'll cost you twenty though").
    r"cost\s+you|that['’]ll\s+be|it['’]ll\s+be|it['’]s\s+yours|and\s+it['’]s\s+yours|I\s+want|I['’]d\s+want|"
    r"I['’]ll\s+take|I\s+need|I['’]d\s+need|I['’]ll\s+let\s+it\s+go|let\s+it\s+go\s+for)\b",
    re.I,
)
# The counter's sentence names the thing by a pronoun or not at all: the player's line or the open offer says
# what it is (F-AF).
_PRONOUN_PRICED_RE = re.compile(
    r"\b(?:cost\s+you|that['’]ll\s+be|it['’]ll\s+be|it['’]s\s+yours|make\s+it|call\s+it|I\s+want|I['’]d\s+want|I['’]ll\s+take|"
    r"I\s+need|I['’]d\s+need|let\s+it\s+go|for\s+(?:it|that|this|them|those|these|the\s+(?:one|thing|lot)))\b",
    re.I,
)
_COSTS_RE = re.compile(
    r"(?:a|an|the|this|that|these|those|my|his|her|their)\s+(?P<noun>[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,2})\s+"
    r"(?:costs?|is\s+worth|will\s+cost|goes\s+for|is\s+yours\s+for|runs?|will\s+run\s+you|sells?\s+for|for)\b",
    re.I,
)
# A thing and its price joined by "is" ("Her bowl is 2 silver a serving": staged-full9 2026-11-23, persist T2 filed no
# offer, so the buy next turn was refused as stock unknown). Grammar: a copula with a sum right after it.
_IS_PRICED_RE = re.compile(
    # "One measure of my finest beans is 10 silver": the measure and what it holds, both (staged-full9, factions T7).
    r"(?:(?P<lead>[a-z]+)\s+of\s+)?"
    r"(?:a|an|the|this|that|these|those|my|his|her|their|its|our|your)\s+(?P<noun>[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3}?)\s+"
    r"(?:is|are|was|were|comes\s+to|goes\s+for|sells\s+for)\s+(?P<rest>[^.;!?]{1,40})", re.I)
_HANDED_RE = re.compile(
    r"(?<![A-Za-z])(?P<verb>hands?|handed|handing|holds?\s+out|held\s+out|holding\s+out|offers?|offered|offering|"
    r"pass(?:es|ed|ing)?|giv(?:es|ing)|gave|toss(?:es|ed|ing)?|slid(?:es|ing)?|press(?:es|ed|ing)?|push(?:es|ed|ing)?|"
    r"sets?|places?|drops?|lays?|produc(?:es|ed|ing)|pulls?\s+out|draws?\s+out|fish(?:es|ed)\s+out|dig(?:s)?\s+out)\s+"
    r"(?:you\s+|(?:it|them|one)\s+(?:to|toward|towards|at|over\s+to|across\s+to)\s+you\s+|out\s+|over\s+|across\s+)?"
    r"(?P<obj>(?:a|an|the|some|two|three|four|five|six|\d+|one|another|his|her|their)\s+[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3})",
    re.I,
)
_HERE_TAKE_RE = re.compile(r"\b(?:here|take\s+(?:it|this|these))[,.]?\s+(?:take\s+)?(?P<obj>(?:a|an|the|this|these|some)\s+[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3})", re.I)
# The other side's own "here, take ..." inside their speech (staged-full 2026-11-18, items T11: '"Here then - take
# this bundle of dried herbs ..."'): an imperative take with its thing, after a "here" that opens the speech.
_SPOKEN_TAKE_RE = re.compile(
    r"(?:^|[\"“‘]\s*)(?:here(?:\s+(?:then|now|you\s+go|you\s+are))?\s*[,.!—–-]*\s*)?"
    r"take\s+(?P<obj>(?:a|an|the|this|these|some)\s+[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3})",
    re.I,
)
# "here" as the hand-over word opens the speech or the clause; "Who else is here this morning?" is a place word
# (staged-full 2026-11-18, people T1 filed "morning" as a gift).
_HANDOVER_HERE_BEFORE_RE = re.compile(r"(?:^|[\"“‘(—–-]|[.!?,;:])\s*$")
# A hand-over whose thing is "it" or "them", named in a sentence before ("pulls out a worn leather waterskin. He
# holds it out to you."; "reaches for a sealed letter on her desk. Handing it to you, ..."; staged-full
# 2026-11-18, items T5, factions T6).
_HANDED_IT_RE = re.compile(
    r"\b(?:hands?|handed|handing|holds?|held|holding|gives?|gave|giving|offers?|offered|offering|pass(?:es|ed|ing)?|"
    r"slid(?:es|ing)?|slides?|press(?:es|ed|ing)?|toss(?:es|ed|ing)?|push(?:es|ed|ing)?)\s+(?:you\s+)?(?:it|them)\b"
    r"(?:\s+(?:out|over|across))?",
    re.I,
)
_PRODUCED_RE = re.compile(
    r"\b(?:(?:pulls?|pulled|pulling|draws?|drew|drawing|fish(?:es|ed)?|digs?|dug|takes?|took|taking)\s+out|"
    r"produc(?:es|ed|ing)|reach(?:es|ed)?\s+(?:for|into\s+[^.;]{0,40}?\s+for)|retriev(?:es|ed|ing)|picks?\s+up|"
    r"picked\s+up|lifts?|lifted|holds?\s+up|held\s+up|unwraps?|unwrapped|brings?\s+out|brought\s+out)\s+"
    r"(?P<obj>(?:a|an|the|some|two|three|four|five|six|\d+|one|another|his|her|their)\s+[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3})",
    re.I,
)
# A word a scene uses for when, never for a thing (people T1 "morning").
_TIME_WORDS = {
    "morning", "mornings", "evening", "evenings", "afternoon", "night", "nights", "day", "days", "dawn", "dusk", "noon",
    "midday", "midnight", "sunrise", "sunset", "twilight", "hour", "hours", "week", "weeks", "month", "months", "year",
    "years", "today", "tonight", "tomorrow", "yesterday", "season", "winter", "summer", "spring", "autumn", "time",
}
# The player's own things looked over ("I open my pack and look over everything I have on me", "I check what is in
# my pack", "I look through my inventory"): an inventory check, never a search of the place (staged-full
# 2026-11-18, items T1/T16/T30/T46 filed the ivy, the masonry and the front desk as finds).
_OWN_GEAR_RE = re.compile(
    r"\b(?:my|our)\s+(?:own\s+)?(?:pack|backpack|bag|bags|satchel|pouch|pouches|pockets?|inventory|belongings|gear|"
    r"things|purse|kit|sack|rucksack|knapsack|haversack|items|stuff|supplies|possessions|equipment)\b|"
    r"\bwhat\s+(?:i|we)(?:['’]m|\s+am|\s+are)?\s+(?:carry|carrying|have|hold|holding|own|got)\b|"
    r"\b(?:everything|all)\s+(?:i|we)\s+(?:carry|have|hold|own)\b|\bon\s+me\b",
    re.I,
)
# A thing shown in someone else's hands, not given: "<he/she/they/the man/Name> holds up / lifts / shows you
# <a X>" (stage1 T10, the Keeper's pre-war receiver granted to the player). Grammar by class (a third-person
# subject, a showing verb, an object), not the one sentence; a hand-over verb aimed at you (_GIVEN_TO_YOU_RE)
# in the same sentence makes it a gift and _HANDED_RE's business instead.
_SHOWN_IN_HAND_RE = re.compile(
    r"(?<![\w'’])(?P<subj>[Hh]e|[Ss]he|[Tt]hey|[Tt]he\s+[a-z][\w'’-]*|[A-Z][\w'’-]+(?:\s+[A-Z][\w'’-]+)?)\s+"
    r"(?P<verb>holds?\s+(?:up|out|aloft)|held\s+(?:up|out|aloft)|holding\s+(?:up|out|aloft)|lifts?|lifted|raises?|raised|"
    r"shows?\s+you|showed\s+you|showing\s+you|brandish(?:es|ed|ing)?|displays?|displayed|turns?\s+over|turned\s+over|"
    r"cradles?|cradled|clutch(?:es|ed|ing)?|grips?|gripped|gripping)\s+"
    r"(?P<obj>(?:a|an|the|this|that|some|two|three|four|five|six|\d+|one|another|his|her|their)\s+"
    r"[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3})",
)
_GIVEN_TO_YOU_RE = re.compile(
    r"\b(?:hands?|handed|handing|gives?|gave|giving|pass(?:es|ed|ing)?|toss(?:es|ed|ing)?|slid(?:es|ing)?|press(?:es|ed|ing)?|"
    r"offers?|offered|offering|drops?|dropped)\b[^.;!?]{0,40}\byou(?:r)?\b|\b(?:to|toward|towards|into)\s+you(?:r\s+hands?|r\s+palm)?\b",
    re.I,
)
_TO_YOU_RE = re.compile(r"\b(?:you|your|yours)\b", re.I)
_PERSON_SUBJECT_RE = re.compile(r"^\W*(?:he|she|they|the\s+\w+|[A-Z][\w'’-]+)", re.I)
_THIRD_PERSON_RE = re.compile(r"\b(?:he|she|they|him|her|them|his|their|hers|theirs)\b", re.I)
# The player's own speech tag ('"Here," you say'): the quote beside it is the player's words, never the scene's showing.
_PLAYER_SPEECH_RE = re.compile(
    r"\byou\s+(?:say|said|ask|asked|call|called|tell|told|reply|replied|offer|offered|add|added|answer|answered|"
    r"murmur|muttered?|shout|shouted|whisper|whispered|go\s+on|press|pressed|suggest|suggested|propose|proposed|"
    r"name|named|quote|quoted|counter|countered|haggle|haggled|bargain|bargained)\b",
    re.I,
)
# A quote the player's own speech tag sits right beside: '"...," you say', 'you ask her, "..."'.
_PLAYER_TAGGED_QUOTE_RE = re.compile(
    r"[\"”]\s*,?\s*you\s+(?:say|said|ask|asked|tell|told|reply|replied|offer|offered|add|added|answer|answered|"
    r"counter|countered|propose|proposed|suggest|suggested|call|called)\b|"
    r"\byou\s+(?:say|said|ask|asked|tell|told|reply|replied|offer|offered|add|added|answer|answered|counter|countered|"
    r"propose|proposed|suggest|suggested|call|called)\b[^\"“”]{0,30}[,:]\s*[\"“]",
    re.I,
)
_FIND_AFTER_RE = re.compile(
    r"\byou\s+(?:find|spot|notice|see|uncover|dig\s+out|pry\s+(?:loose|free|out)|catch\s+sight\s+of|come\s+across|turn\s+up|"
    r"make\s+out|discover|pull\s+out|fish\s+out|tug\s+free|work\s+free|pull\s+free|pluck|lift|pick\s+up|take|grab|snatch|"
    r"scoop\s+up|gather|collect|pocket|retrieve|recover|reach\s+for|close\s+your\s+hand\s+on|pull|tug|work|pry|wrench|"
    r"lever|dig|drag|ease|yank|haul)\s+"
    r"(?P<obj>(?:a|an|the|some|two|three|four|five|six|\d+|one|another)\s+[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3}?)"
    r"(?=\s+(?:free|loose|clear|out|up|from|out\s+of|off|into|in|and|,|\.|;|$))",
    re.I,
)
_FREED_CUE_RE = re.compile(r"\b(?:free|loose|clear)\b", re.I)
_FIND_BEFORE_RE = re.compile(
    r"(?:a|an|the|some|two|three|four|five|six|\d+|one|another)\s+(?P<obj>[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,2}?)\s+"
    r"(?:lying|lies|lie|sits|sit|rests|rest|half-buried|buried|scattered|wedged|tucked|stuffed|hidden|forgotten|abandoned|"
    # "left" as the verb ("a pack left behind", "a coin left on the step"), never the side ("a solid left hook":
    # staged-full4 2026-11-23, skills T12 filed "solid").
    r"left(?=\s+(?:behind|on|in|by|at|under|beside|near|there|here|over|lying|abandoned|for|out)\b)|"
    r"waits|waiting|glints|glinting|gleams|gleaming|catches\s+your\s+eye|catches\s+the\s+light)\b",
    re.I,
)
_FIND_PLACE_RE = re.compile(
    r"\b(?:on\s+the\s+(?:floor|ground|counter|table|shelf|bench|tile|tiles|step|steps|stone|stones|boards?|deck|planks?)|"
    r"in\s+the\s+(?:rubble|dirt|muck|mud|dust|debris|wreckage|ash|ashes|drawer|crate|box|chest|corner|gutter|weeds|grass|"
    r"snow|sand|silt|slurry)|at\s+your\s+feet|from\s+the\s+(?:ground|floor|rubble|muck|mud|dirt|wreck|wreckage|pile|heap|"
    r"tile|tiles)|under\s+the|beneath\s+the|among\s+the|amid\s+the|half-buried)\b",
    re.I,
)
_COIN_WORD_RE = re.compile(r"\b(?:coins?|coinage|change|money|cash|currency|purse|tender)\b", re.I)
# A verb right after an article is a noun ("to get a look over the rooftops": staged-full6 2026-11-23, magic T8 ran
# the list ask on a climb): grammar, not another word.
_NOT_AFTER_ARTICLE = r"(?<!\ba\s)(?<!\ban\s)(?<!\bthe\s)"
_SEARCHED_RE = re.compile(
    _NOT_AFTER_ARTICLE + r"\b(?:look\w*|search\w*|dig\w*|rummag\w*|scan\w*|check\w*|examin\w*|sift\w*|comb\w*|forag\w*|scaveng\w*|tak\w*|took|"
    r"pick\w*|grab\w*|find|finds|pull\w*|tug\w*|pry\w*|gather\w*|collect\w*|loot\w*|scoop\w*|reach\w*|feel\w*|prob\w*|"
    r"root\w*|hunt\w*|scour\w*|inspect\w*|peer\w*|pok\w*|lift\w*|turn\w*\s+over|open\w*|sweep\w*|salvag\w*|retriev\w*|"
    r"snatch\w*|pocket\w*|recover\w*)\b",
    re.I,
)
# The search-class line the list ask runs on (stage 7, F-P): a search of the place, never a handling of a thing.
_CONTAINER = (r"(?:drawer|crate|box|chest|cupboard|cabinet|shelf|shelves|pile|heap|rubble|debris|wreck|wreckage|corner|"
              r"room|floor|ground|counter|table|bench|stall|bag|pack|sack|pouch|locker|trunk|desk|bin|barrel|cask|body|"
              r"corpse|pocket|pockets|car|truck|vehicle|ruin|ruins|shed|hut|tent|cart|wagon|nook|alcove|vault|safe|"
              r"cache|stash|bundle|bag|basket|bucket|jar|tin|can|case|footlocker|cupboards|drawers|boxes|crates|"
              r"shelving|rack|racks|remains|wreck|hold|cargo|area|place|site|stalls|market|lot|yard|floorboards|"
              r"glovebox|dashboard|backpack|satchel|clothes|coat|jacket|belongings|supplies|stock|wares|goods|"
              r"inventory|tunnel|cellar|basement|attic|loft|ditch|gutter|grave|mound|nest|den|lair|camp|campsite)s?")
_LIST_SEARCH_RE = re.compile(
    _NOT_AFTER_ARTICLE + r"\b(?:search\w*|rummag\w*|dig\w*|sift\w*|comb\w*|forag\w*|scaveng\w*|scour\w*|loot\w*|ransack\w*|"
    r"look\w*\s+(?:around|about|through|for|over|under|behind|inside|in)\b|"
    r"(?:go|goes|going|went|sort\w*|root\w*|rifl\w*|pick\w*|hunt\w*)\s+through\b|"
    r"(?:check\w*|examin\w*|inspect\w*|open\w*|empty\w*|turn\w*\s+out|turn\w*\s+over)\s+"
    r"(?:the|a|an|its|his|her|their|this|that|each|every|those|these|my|our|some|any)?\s*(?:[\w'’-]+\s+){0,2}?" + _CONTAINER + r"\b)",
    re.I,
)
_TAKE_CLASS_RE = re.compile(
    r"\b(?:take(?!\s+stock)|takes|taking|took|pick\w*\s+up|grab\w*|snatch\w*|scoop\w*|gather\w*|collect\w*|loot\w*|"
    r"(?<!\bmy\s)(?<!\bour\s)(?<!\bthe\s)pocket\w*|retriev\w*|pull\w*\s+(?:free|loose|out\s+of\s+the))\b",
    re.I,
)
# Something besides the player's own things is searched: the place, or a container that is not theirs.
_PLACE_SEARCH_RE = re.compile(
    r"\b(?:around|about|here|room|area|ground|floor|place|surroundings|nearby)\b|"
    r"\b(?:the|a|an|this|that|his|her|their|its|each|every|those|these)\s+(?:[\w'’-]+\s+){0,2}?" + _CONTAINER + r"\b",
    re.I,
)
# A look around *for a person* is no search of the ground (stage 8b, F-V: "I look around the square for a
# trader" ran the list ask and filed the vendors' wares as the square's). The object of the look decides:
# someone, a role word, or a person by code.
_PERSON_WORDS = (r"(?:someone|anyone|somebody|anybody|people|person|persons|folk|faces?|friends?|help|company|"
                 r"traders?|merchants?|vendors?|sellers?|dealers?|buyers?|shopkeepers?|keepers?|peddlers?|hawkers?|"
                 r"guards?|guardsmen|watchmen|soldiers?|officers?|men|man|women|woman|boys?|girls?|kids?|child|children|"
                 r"strangers?|smiths?|healers?|doctors?|medics?|bartenders?|barkeeps?|innkeepers?|guides?|fixers?|"
                 r"riders?|horsem[ae]n|figures?|wardens?|bandits?|thie(?:f|ves)|"
                 r"brokers?|contacts?|partners?|companions?|mechanics?|scavengers?|runners?|couriers?|cooks?|farmers?|"
                 r"fishers?|hunters?|priests?|captains?|workers?|clerks?|bankers?|lenders?|crew|gang|locals?|"
                 r"survivors?|travell?ers?|wanderers?|owners?|bosses|boss|leaders?|elders?|chiefs?|mayors?|sheriffs?)")
_LOOK_FOR_PERSON_RE = re.compile(
    r"\blook\w*\s+(?:around|about|over|up|out)?\s*(?:(?:the|a|an|this|that|my|our)\s+[\w'’-]+\s+)?for\s+"
    r"(?:(?:a|an|the|some|any|my|our|another|other)\s+)?(?:(?:[\w'’-]+\s+){0,2}?" + _PERSON_WORDS + r"\b|@[A-Za-z]{1,3}\b|\[\[[A-Z]{1,3}\]\])",
    re.I,
)
# A category or mass word is never a thing to file (stage 8b, F-V: T03 filed "salvage", "tech" and "trinkets"
# as the square's holdings). Bare: "scrap" is a category, "scrap metal" a thing.
_CATEGORY_WORDS = {
    "salvage", "tech", "goods", "wares", "supplies", "stuff", "items", "things", "junk", "odds and ends", "scrap",
    "loot", "gear", "merchandise", "stock", "inventory", "provisions", "produce", "valuables", "treasures", "treasure",
    "equipment", "materials", "parts", "pieces", "bits", "bits and pieces", "bits and bobs", "trinkets", "baubles",
    "curios", "knick-knacks", "knickknacks", "sundries", "essentials", "necessities", "offerings", "selection",
    "assortment", "collection", "haul", "pickings", "finds", "leftovers", "remains", "refuse", "rubbish", "trash",
    "garbage", "detritus", "debris", "wreckage", "everything", "anything", "nothing", "something", "more",
}
# A thing the scene shows as someone's wares (F-V): "She sells spare parts", "hawk small trinkets", "has a few
# bits of tech ... for sale". Files to that person, never to the ground.
_WARES_RE = re.compile(
    r"\b(?:sells?|selling|sold|offers?|offering|hawks?|hawking|peddles?|peddling|deals?\s+in|dealing\s+in|trades?\s+in|"
    r"trading\s+in|stocks?|stocking|carries|carrying|has|have|had|got|keeps?|keeping)\b[^.;!?]*?\bfor\s+sale\b|"
    r"\b(?:sells?|selling|sold|hawks?|hawking|peddles?|peddling|deals?\s+in|dealing\s+in|trades?\s+in|trading\s+in|"
    r"offers?\s+for\s+sale|has\s+for\s+sale|have\s+for\s+sale|stocks?|stocking)\b",
    re.I,
)
# Scenery the find patterns may land on: never a thing to carry.
_SCENERY = {
    "floor", "ground", "wall", "walls", "door", "doors", "doorway", "light", "shadow", "shadows", "air", "smell", "sound",
    "step", "steps", "road", "street", "sky", "snow", "rain", "water", "mud", "muck", "dirt", "dust", "rubble", "debris",
    "corner", "room", "hall", "tunnel", "shaft", "well", "wind", "cold", "heat", "silence", "noise", "crowd", "distance",
    "edge", "edges", "surface", "stone", "stones", "glow", "mist", "fog", "smoke", "crack", "cracks", "tile", "tiles",
    "counter", "table", "shelf", "bench", "chair", "bed", "stall", "booth", "fire", "flame", "flames", "glass", "window",
    "ceiling", "roof", "beam", "beams", "pile", "heap", "stack", "line", "row", "way", "path", "track", "trail", "moment",
    "weight", "shape", "shapes", "figure", "figures", "man", "woman", "boy", "girl", "child", "stranger", "voice", "voices",
    "eyes", "eye", "face", "hand", "hands", "feet", "foot", "head", "back", "breath", "grip", "pack", "pocket", "pockets",
    "belt", "sleeve", "coat", "boots", "ribs", "heart", "frame", "street", "avenue", "gate", "town", "city", "block",
    # The land itself (staged-full3 2026-11-22, map T9 filed "earth" as a find by the road).
    "earth", "soil", "grass", "sand", "puddle", "puddles", "sheen", "forest", "trees", "field", "fields", "horizon",
    "cobblestones", "cobbles",
    # The sky and its light (staged-full5 2026-11-23, map T2 filed "sun" from "the sun glinting off your boots").
    "sun", "moon", "star", "stars", "sunlight", "moonlight", "starlight", "daylight", "sunshine", "cloud", "clouds",
    "dawn", "dusk", "twilight", "marsh", "swamp", "bog", "river", "lake", "sea", "shore", "hill", "hills", "valley",
}
# The junk guard (stage1 F-B): a find candidate's last word that is a verb, an auxiliary or an adverb, not a
# noun ("items are", "tools scattered", "a radio lying"); and a first word that is a bare pronoun or determiner.
_JUNK_TAIL = {
    "are", "is", "was", "were", "be", "been", "being", "am", "has", "have", "had", "do", "does", "did", "can", "could",
    "will", "would", "shall", "should", "may", "might", "must", "scattered", "lying", "lies", "lie", "lay", "sitting",
    "sits", "sit", "resting", "rests", "rest", "strewn", "piled", "stacked", "spread", "left", "waiting", "waits",
    "here", "there", "now", "then", "still", "too", "also", "very", "just", "not", "no", "yes", "none", "nothing",
    "something", "anything", "everything", "else", "more", "less", "only", "even", "away", "about", "around",
    "nearby", "beneath", "under", "over", "inside", "outside", "and", "or", "of", "with", "from", "to", "in", "on",
    "at", "by", "as", "than", "that", "which", "who", "it", "them", "they", "this", "these", "those", "the", "a", "an",
}
_JUNK_HEAD = {
    "it", "them", "they", "this", "that", "these", "those", "the", "a", "an", "some", "any", "one", "you", "he", "she",
    "we", "i", "me", "him", "her", "us", "his", "its", "their", "our", "your", "my", "something", "anything",
    "nothing", "everything", "someone", "anyone", "nobody", "none", "no", "yes", "there", "here", "what", "which",
    "who", "whatever", "each", "every", "all", "both", "either", "neither", "such", "else", "more", "most", "many",
    "much", "few", "several", "other", "another",
}
_LIST_SPLIT_RE = re.compile(r"[\n;]+|,\s*|\s+and\s+(?=\S)", re.I)
_LIST_LEAD_RE = re.compile(r"^\s*(?:[-*•·]+|\d{1,2}\s*[.):]|\(\d{1,2}\))\s*")
_LIST_TRAIL_RE = re.compile(r"\s*(?:\([^)]*\)|[.!?:]+)\s*$")
_LIST_DET_RE = re.compile(
    r"^(?:(?:a|an|the|some|several|many|various|assorted|plenty\s+of|lots?\s+of|a\s+few|few|a\s+lot\s+of|a\s+pile\s+of|"
    r"a\s+bunch\s+of|a\s+handful\s+of|a\s+heap\s+of|a\s+stack\s+of|lengths?\s+of|pieces?\s+of|bits?\s+of|scraps?\s+of|"
    r"a\s+length\s+of|a\s+piece\s+of|a\s+bit\s+of)\s+)+",
    re.I,
)


def _norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _plain(text: str) -> str:
    from app.interpreter import plain

    return plain(text)


def _sentences(text: str) -> list[tuple[int, int, str]]:
    from app.interpreter import units

    return [u for u in units(str(text or "")) if u[2].strip()]


def _same_paragraph(body: str, a: tuple[int, int, str], b: tuple[int, int, str]) -> bool:
    lo, hi = (a[1], b[0]) if a[0] <= b[0] else (b[1], a[0])
    return "\n\n" not in body[lo:hi]


def _person_in(sentence: str, people: list[dict[str, Any]]) -> dict[str, Any] | None:
    found = clerk_read._named_person(sentence.lower(), people)
    if not found:
        for m in re.finditer(r"\[\[([A-Z]{1,3})\]\]", sentence):
            for p in people:
                if str(p.get("code") or "").upper() == m.group(1).upper():
                    found = {"code": m.group(1).upper(), "name": str(p.get("name") or ""), "kind": "npc"}
                    break
            if found:
                break
    if not found:
        return None
    for p in people:
        if str(p.get("code") or "").upper() == found["code"]:
            return {"code": found["code"], "name": str(p.get("name") or ""), "id": int(p.get("id") or 0)}
    return {"code": found["code"], "name": found["name"], "id": 0}


def _speaker(every: list[tuple[int, int, str]], i: int, body: str, people: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Who the sentence is by or about: named in it, else in the two sentences before it in the same paragraph,
    else the one person here."""
    here = _person_in(every[i][2], people)
    if here:
        return here
    for j in (i - 1, i - 2):
        if j < 0 or not _same_paragraph(body, every[j], every[i]):
            break
        before = _person_in(every[j][2], people)
        if before:
            return before
    # A pronoun carries its person across paragraphs (stage 8b, F-AF: '"Alright," she agrees ... "It'll cost
    # you twenty though."' two paragraphs after "Sofia Osei [[A]] says"): the last person named before it. The
    # pronoun may sit in the sentence itself or in one before it in the same paragraph (the speech tag).
    pronoun = bool(_THIRD_PERSON_RE.search(every[i][2]))
    for j in range(i - 1, -1, -1):
        if pronoun or not _same_paragraph(body, every[j], every[i]):
            break
        if _THIRD_PERSON_RE.search(every[j][2]):
            pronoun = True
    if pronoun:
        for j in range(i - 1, -1, -1):
            before = _person_in(every[j][2], people)
            if before:
                return before
    live = [p for p in people if p.get("code")]
    if len(live) == 1:
        p = live[0]
        return {"code": str(p.get("code") or "").upper(), "name": str(p.get("name") or ""), "id": int(p.get("id") or 0)}
    return None


def is_junk(noun: str) -> bool:
    """The junk guard (stage1 F-B): a noun whose last word is a verb, auxiliary or adverb ("items are"), or
    that is a bare pronoun or determiner ("it", "something else"), never names a thing."""
    words = [w.lower() for w in str(noun or "").split()]
    if not words:
        return True
    if words[-1] in _JUNK_TAIL or words[0] in _JUNK_HEAD:
        return True
    # A contracted verb is no noun ("those crossroads ain't for the faint of heart" filed "crossroads ain't";
    # staged-full 2026-11-18, magic T8): "ain't", "isn't", "they're", "it'll", "we've", "he'd", "I'm".
    if any(re.search(r"(?:n['’]t|['’](?:re|ll|ve|d|m))$", w) for w in words):
        return True
    return len(words) == 1 and (words[0].endswith("ly") and len(words[0]) > 4)


def is_category(noun: str) -> bool:
    """A bare category or mass word ("salvage", "tech", "odds and ends", "scrap"): never a thing to file (F-V)."""
    text = " ".join(str(noun or "").lower().split())
    return bool(text) and text in _CATEGORY_WORDS


def _is_thing(noun: str, cset: dict[str, Any], people: list[dict[str, Any]]) -> bool:
    words = noun.split()
    if not words or words[-1] in _SCENERY or is_junk(noun) or is_category(noun) or not clerk_read._is_thing(noun, cset):
        return False
    if words[-1].lower() in _TIME_WORDS:
        # A time word is when, never a thing (staged-full 2026-11-18, people T1 "this morning").
        return False
    names = {w.lower() for p in people for w in clerk_read._name_words(str(p.get("name") or ""))}
    return not any(w in names for w in words)


_FIND_DET_WORDS = {"a", "an", "the", "some", "few", "several", "many", "two", "three", "four", "five", "six"}


def _fold(word: str) -> str:
    # One shared one-or-many fold for the clerk's name matches (staged-full8 2026-11-23, items T43: "peg"/"pegs").
    return clerk.singular_form(re.sub(r"['’]s$", "", str(word or "").lower()))


def _held(noun: str, inventory_rows: list[dict[str, Any]]) -> bool:
    """Is this find a thing the player already holds (stage 8b, F-T)? Only when every word of the find's own
    name is in a held row's name (plurals folded): "rusted multimeter" is not "father's pre-war multimeter",
    "multimeters" is. A code in the text still names its row. Coin rows never count."""
    text = str(noun or "").strip()
    if not text:
        return False
    if clerk_read._ITEM_CODE_RE.search(text) and clerk_read.held_item_in(text, inventory_rows) is not None:
        return True
    words = [_fold(w) for w in re.findall(r"[\w'’-]+", text.lower()) if w not in _FIND_DET_WORDS]
    if not words:
        return False
    for row in inventory_rows or []:
        if not isinstance(row, dict) or int(row.get("quantity") or 1) <= 0:
            continue
        name = str(row.get("name") or "")
        if not name or clerk_read._is_coin(name):
            continue
        have = {_fold(w) for w in re.findall(r"[\w'’-]+", name.lower())}
        if all(w in have for w in words):
            return True
    return False


def _passage(every: list[tuple[int, int, str]], i: int, body: str) -> str:
    parts = [every[i][2]]
    if i > 0 and _same_paragraph(body, every[i - 1], every[i]):
        parts.insert(0, every[i - 1][2])
    return _plain(" ".join(_norm(p) for p in parts))


def coin_holding(units: int, cset: dict[str, Any]) -> tuple[str, int]:
    """A sum found as a holding row: (the coin's name, how many) when it is a whole count of one denomination
    ("bottle caps", 6), else (the amount as words, 1)."""
    parts = currency.breakdown(cset, int(units))
    if len(parts) == 1:
        label = currency.format_amount(int(units), cset, "largest")
        name = re.sub(r"^[\d,]+\s+", "", label).strip()
        if name:
            return name, int(parts[0]["count"])
    return currency.format_amount(int(units), cset), 1


def _coin_name_of(text: str, cset: dict[str, Any]) -> str:
    """The coin a find names, as the holding row calls it: the denomination's plural ("bottle caps" for
    "empty bottle caps"), else the bare coin word the old matcher knows ("coins"); "" when it is no coin."""
    bare = _LIST_DET_RE.sub("", " ".join(str(text or "").lower().split())).strip()
    if not bare or not clerk.is_coin_name(bare, cset):
        return ""
    words = bare.split()
    for ref in (bare, words[-1], " ".join(words[-2:])):
        denom = currency.denomination(cset, ref)
        if denom is not None:
            return str(denom.get("plural") or denom.get("singular") or ref)
    return words[-1]


_MONEY_NOUN_RE = re.compile(r"\b(?:coins?|coinage|money|cash|currency|purse|pieces?|bits?|change)\b", re.I)


def money_noun(text: str, cset: dict[str, Any]) -> bool:
    """Is the find named as money? A word of money in it ("gold coins", "a few coins", "silver pieces"), or a coin
    word that means only the coin: one whose singular and plural differ ("bottle caps", "credits") or a form of it
    that is not the bare metal ("coppers", "crowns"). A bare metal word ("gold", "amber gold") is a colour or a
    material unless the sentence counts it (coin_find's stated sum)."""
    bare = _LIST_DET_RE.sub("", " ".join(str(text or "").lower().split())).strip()
    if not bare:
        return False
    if _MONEY_NOUN_RE.search(bare):
        return True
    ambiguous = set()
    for denom in (cset or {}).get("denominations") or []:
        singular = str(denom.get("singular") or "").lower()
        if singular and singular == str(denom.get("plural") or "").lower():
            ambiguous.add(singular)
    last = bare.split()[-1]
    return last not in ambiguous


def coin_find(text: str, sentence: str, cset: dict[str, Any], *, seed: int = 0, turn: int = 0,
              report: dict[str, Any] | None = None) -> tuple[str, int, int] | None:
    """A coin lying in the scene (stage 8b, F-S): (the holding's name, how many, units) for a find that names
    the coin ("empty bottle caps", "a few coins"), the count the sentence states, else a small pile rolled on
    the engine's seeded dice (COIN_FIND_DICE, the plural roll's shape), noted ``clerk_coin_find_rolled``.
    None when the text names no coin."""
    name = _coin_name_of(text, cset)
    if not name:
        return None
    stated = [u for u in clerk_read.amounts_in(str(sentence or ""), cset) if u > 0]
    if not stated and not money_noun(text, cset):
        # "amber gold" (honey), "the silver of the river": the coin's word as a colour or a metal, not money
        # (staged-full7 2026-11-23, factions T8 filed 8 gold rolled from a jar of honey).
        turn_ledger.note("clerk", "clerk_coin_find_not_money", text=_norm(text)[:80], sentence=_norm(sentence)[:200],
                         why="the coin's word with no count and no word of money: a colour or a metal")
        return None
    if stated:
        held_name, qty = coin_holding(stated[0], cset)
        return held_name, qty, stated[0]
    from app import rng

    detail = rng.roll_dice(COIN_FIND_DICE, rng.rng_for(COIN_FIND_ROLL_TAG, turn=int(turn or 0), seed=int(seed or 0), salt=name))
    qty = max(2, int(detail["total"]))
    units = clerk.coin_units_of(name, qty, cset)
    turn_ledger.note("clerk", "clerk_coin_find_rolled", coin=name, count=qty, units=units, notation=COIN_FIND_DICE,
                     rolls=detail.get("rolls"), sentence=_norm(sentence)[:200],
                     why="the scene shows coin lying here with no count; the engine rolled the pile")
    if report is not None:
        report.setdefault("coins", {})[name] = {"count": qty, "units": units, "rolled": True}
    return name, qty, units


# ---------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------


# A speaker turning a sum down: "I can't afford to pay that much", "won't pay", or the haggle's decline words.
_SUM_REFUSED_RE = re.compile(r"\b(?:can['’]?t|cannot|can\s+not|couldn['’]?t|could\s+not|won['’]?t|will\s+not|wouldn['’]?t|"
                             r"would\s+not|don['’]?t|do\s+not)\s+(?:afford|pay|spend)\b", re.I)
# A floor or a cap is a price, not a refusal: "can't take less than 3 gold", "won't pay more than two silver".
_SUM_BOUND_RE = re.compile(r"\b(?:less|more|lower|higher)\s+than\b|\bat\s+(?:least|most)\b", re.I)


def _sum_not_offered(sentence: str, units: int, cset: dict[str, Any]) -> str:
    """Why the sum in this sentence is not the speaker's offer, else "": they refuse it in the same breath ("3 gold? I
    can't afford to pay that much."). Read by grammar on the sentence's own pieces; a floor or cap ("not less than 3
    gold") is a price and stands. A sum asked back alone is no refusal ("Six silver for this fine piece? A bargain")."""
    text = _norm(re.sub(r"[\"“”]", " ", str(sentence or "")))
    pieces = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    for k, piece in enumerate(pieces):
        if units not in quoted_sums(piece, cset):
            continue
        asked_back = piece.endswith("?")
        near = [piece] + ([pieces[k + 1]] if asked_back and k + 1 < len(pieces) else [])
        for part in near:
            if _SUM_BOUND_RE.search(part):
                continue
            from app import trade

            if _SUM_REFUSED_RE.search(part) or trade._DECLINE_WORDS_RE.search(part):
                return "refused in the same breath"
        return ""
    return ""


def _offer_candidates(every, body, people, inventory_rows, cset, line_items: list[str] | None = None,
                      line_sums: list[int] | None = None, asked: str | None = None) -> list[dict[str, Any]]:
    """A price quoted in the scene. ``line_items`` are the things the player's line or the open offers name:
    a quote with the thing as "it" or no thing at all ("It'll cost you twenty though", stage 8b F-AF) is for
    the first of them."""
    from app.interpreter import _has_quote, players_own

    out: list[dict[str, Any]] = []
    for i, (_s, _e, sent) in enumerate(every):
        sums = quoted_sums(sent, cset)
        bare_answer = False
        is_priced = priced_by_is(sent, cset) if sums else None
        if sums and not (_PRICE_CUE_RE.search(sent) or _COSTS_RE.search(sent) or is_priced):
            # The answer to the price the line asked is a quote with no cue word ('"Five silvers. It's got a sharp
            # edge."', staged-full3 2026-11-22, factions T9): spoken, by someone here, for the thing asked about.
            bare_answer = bool(asked and _has_quote(sent))
        if not sums or not (bare_answer or _PRICE_CUE_RE.search(sent) or _COSTS_RE.search(sent) or is_priced):
            # "A good billhook runs 12 gold pieces" is a quote too (staged-full 2026-11-22, skills T10).
            continue
        if players_own(sent) and not _has_quote(sent):
            # The player's own act ("You ..., offering ten bottle caps") is the player's offer, not a quote.
            continue
        if _is_wage(sent):
            # Pay for doing work is the job reader's sum, never a price of goods (staged full7, persist T3: "We can
            # pay you 2 silver bits for the job" filed a buy of "letters tied" and lost the job).
            from app import turn_ledger

            turn_ledger.note("clerk", "clerk_scene_wage_left_to_jobs", sentence=_norm(sent)[:200])
            continue
        refused = _sum_not_offered(sent, sums[0], cset)
        if refused:
            # "but 3 gold? I can't afford to pay that much.": a sum the speaker asks back or refuses is not their offer
            # (staged-full10 2026-11-23, items T44 filed a buy offer at 3 gold and set the pelt's price index).
            from app import turn_ledger

            turn_ledger.note("clerk", "clerk_scene_sum_not_offered", units=int(sums[0]), why=refused,
                             sentence=_norm(sent)[:200])
            continue
        if _PLAYER_TAGGED_QUOTE_RE.search(sent):
            # The player's own words told back ('"Three silver for the belt knife, then," you say to her'): an offer
            # comes from the seller or the engine's counter, never the player's bid (staged-full 2026-11-22, magic T9).
            continue
        if line_sums and sums[0] in line_sums and re.search(r"\?\s*[\"”’]?", sent):
            # The player's own sum asked back ('"Two copper for this lemon?" she says'): the bid echoed, never
            # the seller's quote (staged-full 2026-11-22, items T44).
            continue
        who = _speaker(every, i, body, people)
        if not who:
            continue
        price = sums[0]
        held = clerk_read.held_item_in(sent, inventory_rows)
        if held:
            out.append({"kind": "offer", "by": "price", "offer_kind": "sell", "item": held["name"], "qty": 1,
                        "unit_price": price, "owner": {"kind": "npc", **who}, "evidence": _norm(sent), "index": i})
            continue
        noun = clerk_read.thing_for(sent, cset)
        if not noun:
            m = _COSTS_RE.search(sent)
            noun = _norm(m.group("noun")).lower() if m else None
        if not noun and is_priced:
            noun = is_priced
            if asked and _same_item(noun, asked) and len(asked) > len(noun) and _is_thing(asked, cset, people):
                # "Her bowl is 2 silver" after "what a bowl of her stew costs": the thing asked about, in full; the
                # possessive inside it says whose, not what ("bowl of stew").
                noun = " ".join(w for i, w in enumerate(asked.split())
                                if not (i and w.lower() in {"her", "his", "their", "your", "my", "our", "its"}))
        if noun and not _is_thing(noun, cset, people):
            noun = None
        # The line's thing and the asked thing pass the same thing test as a noun read here (staged-full8
        # 2026-11-23, factions T20: "what does the River Guild pay a courier" gave "river guild pay a").
        if not noun and line_items and _PRONOUN_PRICED_RE.search(sent) and _is_thing(line_items[0], cset, people):
            noun = line_items[0]
        if not noun and asked and _is_thing(asked, cset, people):
            noun = asked
        if not noun and i > 0 and _same_paragraph(body, every[i - 1], every[i]):
            noun = _presented_thing(every, i - 1, body, people, inventory_rows, cset, who)
        if not noun:
            continue
        if clerk.stand_in_name(noun) or clerk_read.pitch_name(noun):
            # "Twenty silver for a fine set", "For a strong traveler such as yourself? ... two silver": the quote's noun
            # stands in for the thing; the thing the player's line asked about, else the line's own, is what is priced
            # (staged-full10 2026-11-23, items T7, factions T7). With neither, the writer decides (file_proposals).
            # A sales name with a noun of its own ("the freshest bread") gives way only to the asked thing it names.
            junk = clerk.stand_in_name(noun)
            better = next((t for t in (asked, *(line_items or [])) if t and _is_thing(t, cset, people)
                           and not clerk.stand_in_name(t) and (junk or _same_item(t, noun))), None)
            if better:
                from app import turn_ledger

                turn_ledger.note("clerk", "clerk_scene_quote_names_asked", item=noun, to=better, sentence=_norm(sent)[:200])
                noun = better
        noun, qty, unit = _counted(noun, sent, price, cset, people)
        out.append({"kind": "offer", "by": "price", "offer_kind": "buy", "item": noun, "qty": qty, "unit_price": unit,
                    "owner": {"kind": "npc", **who}, "evidence": _norm(sent), "index": i})
    return out


# A sum per one of the things: "a copper piece each", "two silver apiece", "a copper a piece", "per egg".
_UNIT_PRICE_RE = re.compile(r"\b(?:each|apiece|a\s+piece(?!\s+of)|per\s+(?!cent\b)[a-z]+)\b", re.I)
_COUNT_LEAD_RE = re.compile(r"^(?P<count>\d{1,3}|two|three|four|five|six|seven|eight|nine|ten|a\s+pair\s+of|a\s+couple\s+of)\s+"
                            r"(?P<rest>.+)$", re.I)


def _counted(noun: str, sentence: str, price: int, cset: dict[str, Any], people: list[dict[str, Any]]) -> tuple[str, int, int]:
    """(thing, count, price of one) for a quote whose thing is counted ("three eggs"). The count is the offer's
    quantity and the name is the thing's own (staged-full9 2026-11-23, items T29: "three eggs ... a copper piece each"
    was filed as one "three eggs" for one copper, so three eggs cost one copper). With "each" / "apiece" / "per" in
    the sentence the sum is the price of one and the engine multiplies; without, the sum is the lot's, split evenly
    when it divides, else the quote stays as said (one lot at the sum)."""
    m = _COUNT_LEAD_RE.match(str(noun or "").strip())
    if not m:
        return noun, 1, price
    raw = m.group("count").lower()
    count = int(raw) if raw.isdigit() else clerk_read._NUMBER_WORDS.get(" ".join(raw.split()), 1)
    rest = _norm(m.group("rest"))
    if count < 2 or not _is_thing(rest, cset, people):
        return noun, 1, price
    if _UNIT_PRICE_RE.search(sentence):
        return rest, count, price
    if price % count == 0:
        return rest, count, price // count
    return noun, 1, price


# A seller pointing out a thing: "gestures towards a coil of rope on her barge", "points at the lantern".
_PRESENTED_RE = re.compile(
    r"\b(?:gestur(?:es|ed|ing)|point(?:s|ed|ing)?|nod(?:s|ded|ding)?|motion(?:s|ed|ing)?|indicat(?:es|ed|ing)|"
    r"tap(?:s|ped|ping)?|pat(?:s|ted|ting)?)\s+(?:to|towards?|at|toward)\s+"
    r"(?P<obj>(?:a|an|the|some|two|three|four|five|six|\d+|one|another|his|her|their)\s+[a-z][\w'’-]*(?:\s+[a-z][\w'’-]*){0,3})",
    re.I,
)


def _presented_thing(every, j: int, body: str, people, inventory_rows, cset, who: dict[str, Any]) -> str | None:
    """The thing the same speaker brought out, held up or pointed at in the sentence before a quote that names no
    thing (staged-full5 2026-11-23, magic T6: 'Matilda gestures towards a coil of rope on her barge. "That'll be five
    silver coins."' filed no offer, and the buy at that price was refused the next turn). None when that sentence is
    another person's or shows no thing."""
    sent = every[j][2]
    prior = _speaker(every, j, body, people)
    if not prior or str(prior.get("code") or "") != str((who or {}).get("code") or ""):
        return None
    # A thing held out to the player is shown too ('offering you a bright crimson fruit. "A penny for one."': staged-full9
    # 2026-11-23, map T8 filed the apple as a gift at 0 beside the price said for it).
    shown = [*_PRESENTED_RE.finditer(sent), *_PRODUCED_RE.finditer(sent), *_SHOWN_IN_HAND_RE.finditer(sent),
             *_HANDED_RE.finditer(sent)]
    if not shown:
        return None
    last = max(shown, key=lambda m: m.start())
    noun = clerk_read.noun_after(" " + last.group("obj"), cset, people)
    if not noun or not _is_thing(noun[0], cset, people) or _held(noun[0], inventory_rows):
        return None
    return noun[0]


def priced_by_is(sentence: str, cset: dict[str, Any]) -> str | None:
    """The thing a sentence prices with "<thing> is <sum>" ("Her bowl is 2 silver a serving" -> "bowl"), else None."""
    for m in _IS_PRICED_RE.finditer(str(sentence or "")):
        try:
            found = currency.parse_all_amounts(m.group("rest"), cset)
        except Exception:
            found = []
        lead = re.match(r"\s*\$\d", m.group("rest"))
        if not lead and not (found and int((found[0].get("span") or [99])[0]) == 0 and int(found[0].get("units") or 0) > 0):
            continue
        noun = _norm(m.group("noun")).lower()
        lead = str(m.group("lead") or "").lower()
        if noun and lead and lead not in {"one", "some", "any", "each", "all", "most", "none", "both", "half", "price", "cost"}:
            noun = f"{lead} of {noun}"
        if noun:
            return noun
    return None


def _is_wage(sentence: str) -> bool:
    """The sum in this sentence is pay for doing work: quest_parser.pays_for_work decides, for both readers."""
    from app.quest_parser import pays_for_work

    return pays_for_work(_norm(sentence))


def quoted_sums(sentence: str, cset: dict[str, Any]) -> list[int]:
    """The sums a sentence quotes: the coin amounts it names, else (stage 8b, F-AF) a bare number beside a price
    cue ("It'll cost you twenty though.") read in the world's smallest coin."""
    sums = [s for s in clerk_read.amounts_in(sentence, cset) if s > 0]
    if sums or not _PRICE_CUE_RE.search(sentence):
        return sums
    m = re.search(currency._START_RE + r"(" + currency._AMOUNT_RE + r")(?![\w-])", sentence, re.I)
    if not m:
        return []
    try:
        value = currency._amount_value(m.group(1))
    except Exception:
        value = None
    if value is None or value <= 0:
        return []
    unit = max(1, int((currency._smallest(cset) or {}).get("value") or 1))
    return [int(value) * unit]


def _asked_thing(player_line: str, cset: dict[str, Any]) -> str | None:
    try:
        return clerk_read.asked_price_thing(_norm(player_line), cset)
    except Exception:
        return None


def _line_items(player_line: str, player_offers: list[dict[str, Any]] | None, open_offers: list[dict[str, Any]] | None,
                inventory_rows: list[dict[str, Any]], people: list[dict[str, Any]], cset: dict[str, Any]) -> list[str]:
    """The things a quote with no thing in it can be for (F-AF): the player's own offers first, then what the
    player's line names, then the open offers on record."""
    out: list[str] = []

    def add(name: Any) -> None:
        text = str(name or "").strip()
        if text and text.lower() not in {o.lower() for o in out}:
            out.append(text)

    for offer in player_offers or []:
        item = offer.get("item") if isinstance(offer, dict) else None
        add(item.get("name") if isinstance(item, dict) else item)
    line = _norm(player_line)
    if line:
        try:
            # The thing a price question names comes first: the seller's bare answer ("Five silvers.") is for it
            # (staged-full3 2026-11-22, factions T9, magic T6, map T6).
            add(clerk_read.asked_price_thing(line, cset))
        except Exception:
            pass
        try:
            for form in clerk_read.candidates(line, inventory_rows=inventory_rows, people_here=people, cset=cset):
                if form.get("act") in ("buy", "sell", "take") and isinstance(form.get("item"), dict):
                    add(form["item"].get("name"))
        except Exception:
            pass
    for offer in open_offers or []:
        if isinstance(offer, dict):
            add(offer.get("item_name") or offer.get("item"))
    return out


# "you" as the subject of a clause: at the start, after a clause mark or a joining word. "looks at you warily, then"
# has "you" as an object and is no act of the player's (staged-full4 2026-11-23, items T28: "Wymarc looks at you
# warily, then fishes out a length of twine ... and hands it over" was read as the player's own hand-over).
_SUBJECT_YOU_RE = re.compile(r"(?:^|[,;:\"“”—–(]\s*|\b(?:and|then|as|while|when|so|but|before|after)\s+)you\b", re.I)


def _player_is_subject(before: str, people: list[dict[str, Any]] | None = None) -> bool:
    """The clause the verb ends is the player's: its last subject "you" has no he / she / they or person here's
    name after it."""
    found = list(_SUBJECT_YOU_RE.finditer(before or ""))
    if not found:
        return False
    rest = before[found[-1].end():]
    if re.search(r"[.;!?]", rest) or re.search(r"\b(?:he|she|they)\b", rest, re.I):
        return False
    names = {w.lower() for p in people or [] for w in clerk_read._name_words(str((p or {}).get("name") or ""))}
    return not any(w.lower() in names for w in re.findall(r"[A-Z][\w'’-]+", rest))


# A hand-over with no one named to receive it: "She hands over the pouch." In second-person narration the thing goes
# to the player (staged-full5 2026-11-23, items T4: the gift was never filed and the next line's take was refused).
_HANDED_OVER_RE = re.compile(
    r"\b(?:hands?|handed|handing)\s+"
    r"(?:over|across)\s+(?:a|an|the|some|his|her|their|one|two|three)\s+[a-z][\w'’-]*[^.;!?]*", re.I)


def _handed_over_unnamed(sent: str) -> bool:
    """The sentence hands a thing "over" with no receiver named, or with "to you"."""
    m = _HANDED_OVER_RE.search(sent)
    if not m:
        return False
    return not re.search(r"\b(?:to|toward|towards)\s+(?!you\b|your\b)\w+", m.group(0), re.I)


# A chore's verbs: the line works with the thing rather than keeping it.
_CHORE_VERB_RE = re.compile(r"\b(?:carry|carries|carrying|carried|wash|washes|washing|washed|clean|cleans|cleaning|scrub|"
                            r"scrubs|scrubbing|serve|serves|serving|stack|stacks|stacking|clear|clears|clearing|polish|"
                            r"polishing|dry|drying|haul|hauls|hauling|sweep|sweeping|scour|scouring|mend|mending)\b", re.I)


def _worked_on(player_line: str, item: str) -> bool:
    """Does the player's line do a chore with this thing ("carry the breakfast plates to the tables")?"""
    line = str(player_line or "")
    if not item or not line:
        return False
    for m in _CHORE_VERB_RE.finditer(line):
        tail = re.split(r"[.;!?]|\b(?:and|then)\b", line[m.end():m.end() + 60])[0]
        if clerk_read._mentions(tail.lower(), item.lower()):
            return True
    return False


def _handed_candidates(every, body, people, inventory_rows, cset) -> list[dict[str, Any]]:
    from app.interpreter import players_own

    out: list[dict[str, Any]] = []
    for i, (_s, _e, sent) in enumerate(every):
        if not _TO_YOU_RE.search(sent) and not _HERE_TAKE_RE.search(sent) and not _SPOKEN_TAKE_RE.search(sent) \
                and not _handed_over_unnamed(sent):
            continue
        # The player's own words ('You look around and call out, "Who else is here this morning?"') hand nothing
        # to the player (staged-full 2026-11-18, people T1).
        own_speech = bool(_PLAYER_SPEECH_RE.search(sent) or re.search(r"\byou\s+(?:call|calls|called)\s+out\b", sent, re.I))
        matches = [*_HANDED_RE.finditer(sent), *_HERE_TAKE_RE.finditer(sent), *_SPOKEN_TAKE_RE.finditer(sent)]
        found = None
        for m in matches:
            before = sent[:m.start()]
            # The player's own act ("You hand her ...") is no gift to the player.
            if _player_is_subject(before, people) and m.re is _HANDED_RE:
                continue
            if m.re is not _HANDED_RE and (own_speech or players_own(sent)):
                continue
            if m.re is _HERE_TAKE_RE and m.group(0).lower().startswith("here") \
                    and not _HANDOVER_HERE_BEFORE_RE.search(before):
                # "is here this morning": a place word, not the hand-over "Here, take this".
                continue
            obj = m.group("obj")
            noun = clerk_read.noun_after(obj, cset, people)
            after = sent[m.end():]
            if noun:
                # The words right after the noun, not after the regex's object span: "hands you a drawstring bag filled
                # with coarse white crystals" read "drawstring bag filled" with "coarse" after it, so the participle
                # stayed in the name (staged-full10 2026-11-23, factions T15).
                after = _after_noun(sent, m.start("obj"), noun[0], after)
                trimmed = _trim_participle(noun[0], after)
                if trimmed != noun[0]:
                    noun = (trimmed, *noun[1:])
            if not noun or not _is_thing(noun[0], cset, people) or _held(noun[0], inventory_rows):
                continue
            if _cut_short(noun[0], after):
                # A fragment, not a thing: "her produce cart past", "a sample of his finest" (staged-full
                # 2026-11-22, items T1/T8 filed both as holdings).
                continue
            tail = sent[m.end():m.end() + 60]
            # "you" counts beside the hand-over only as its object (the verb's own "you"), not as "calls out to you
            # as she pushes her cart past" (items T1).
            if m.re is _HANDED_RE and not (_TO_YOU_RE.search(tail) or re.search(r"\byou\b", m.group(0), re.I)
                                           or re.search(r"\b(?:out|over|across)\b", m.group(0), re.I)):
                continue
            who = _speaker(every, i, body, people)
            if not who:
                continue
            found = {"kind": "holding", "by": "handed", "item": noun[0], "qty": noun[1], "owner": {"kind": "npc", **who},
                     "evidence": _norm(sent), "index": i}
            break
        if found is not None:
            out.append(found)
            continue
        if own_speech or not _TO_YOU_RE.search(sent):
            continue
        found = _handed_it(every, i, body, people, inventory_rows, cset)
        if found is not None and not any(_same_item(found["item"], o["item"]) and o["owner"].get("code") == found["owner"].get("code")
                                         for o in out):
            out.append(found)
    return out


_DANGLING_WORDS = {"past", "by", "along", "over", "out", "away", "back", "up", "down", "off", "through", "around",
                   "across", "aside", "toward", "towards", "of", "his", "her", "their", "its", "my", "your", "our"}


def _after_noun(sent: str, start: int, noun: str, default: str) -> str:
    """The text of ``sent`` right after the noun read from ``start`` on (its last word's first match there)."""
    words = str(noun or "").split()
    if not words:
        return default
    m = re.compile(r"\b" + re.escape(words[-1]) + r"\b", re.I).search(sent, start)
    return sent[m.end():] if m else default


def _trim_participle(noun: str, after: str) -> str:
    """The thing without a participle that starts its description ("small ceramic cup filled" | "with a clear
    liquid" is the "small ceramic cup": staged-full8 2026-11-23, items T16). Grammar, not a word list: a last word
    in -ed with a preposition right after it describes the thing before it."""
    words = str(noun or "").split()
    nxt = re.match(r"\s+([a-z][\w'’-]*)", after or "", re.I)
    if len(words) > 1 and words[-1].lower().endswith("ed") and nxt \
            and nxt.group(1).lower() in {"with", "by", "in", "of", "from", "on", "into"}:
        return " ".join(words[:-1])
    if len(words) > 1 and nxt and re.fullmatch(r"(?:i|you|he|she|it|we|they)(?:['’](?:re|s|ve|ll|d|m))?",
                                               nxt.group(1).lower()):
        # The last word opens the next clause, whose subject follows it ("a grateful smile once | they're set down":
        # staged-full9 2026-11-23, skills T2 filed "grateful smile once"): the thing ends before it.
        return " ".join(words[:-1])
    return str(noun or "")


def _cut_short(noun: str, after: str) -> bool:
    """The noun phrase read is a cut-off fragment: it ends on a direction or a possessive ("produce cart past"),
    or on a superlative with the phrase running on past the word cap ("sample of his finest" | "saddle hides")."""
    words = noun.lower().split()
    if not words:
        return True
    if words[-1] in _DANGLING_WORDS:
        return True
    nxt = re.match(r"\s+([a-z][\w'’-]*)", after or "")
    runs_on = bool(nxt) and not re.fullmatch(clerk_read._STOP, nxt.group(1), re.I)
    return runs_on and ("of" in words or words[-1].endswith("est"))


def _same_item(a: str, b: str) -> bool:
    return clerk_read._same_thing(str(a or ""), str(b or ""))


def _handed_it(every, i: int, body: str, people, inventory_rows, cset) -> dict[str, Any] | None:
    """A hand-over to the player whose thing is "it" / "them", named as brought out in the sentence before, or the
    one before that, in the same paragraph ("Pollard reaches into his saddlebags and pulls out a worn leather
    waterskin. He holds it out to you."; staged-full 2026-11-18, items T5 and factions T6). The giver is the one
    the sentence is by; the evidence is both sentences. None when no such pair."""
    sent = every[i][2]
    m = _HANDED_IT_RE.search(sent)
    if not m:
        return None
    before = sent[:m.start()]
    if _player_is_subject(before, people):
        return None  # "You hand it to her": the player's own act
    tail = sent[m.end():m.end() + 40]
    if not (re.search(r"\b(?:to|toward|towards|at)\s+you\b", tail, re.I) or re.search(r"\byou\b", m.group(0), re.I)
            or re.search(r"\b(?:out|over|across)\b", m.group(0), re.I)):
        return None
    for j in (i, i - 1, i - 2):
        if j < 0 or (j != i and not _same_paragraph(body, every[j], every[i])):
            break
        text = every[j][2] if j != i else before
        produced = list(_PRODUCED_RE.finditer(text))
        if not produced:
            continue
        noun = clerk_read.noun_after(produced[-1].group("obj"), cset, people)
        if not noun or not _is_thing(noun[0], cset, people) or _held(noun[0], inventory_rows):
            return None
        who = _speaker(every, i, body, people)
        if not who:
            return None
        evidence = _norm(sent) if j == i else _norm(f"{every[j][2]} {sent}")
        return {"kind": "holding", "by": "handed", "item": noun[0], "qty": noun[1], "owner": {"kind": "npc", **who},
                "evidence": evidence, "index": i}
    return None


# The search verbs that stand without an object ("I look around", "I search", "I forage"); every other verb of
# _SEARCHED_RE needs one ("open" with nothing after it is a state: "with my hands open").
_BARE_SEARCH_VERB_RE = re.compile(r"(?:look|search|dig|rummag|scan|forag|scaveng|hunt|root|scour|peer|prob|feel|comb|"
                                  r"sift|loot|ransack)\w*$", re.I)
_SEARCH_PARTICLE_RE = re.compile(r"^(?:\s*(?:around|about|through|over|for|at|in|into|inside|under|underneath|behind|"
                                 r"beneath|up|out|across|among|amid|along)\b)+", re.I)
_LOOK_VERB_RE = re.compile(r"(?:look|peer|scan|gaz|stare|watch)\w*$", re.I)
_OBJECT_DET_RE = re.compile(r"^(?:(?:the|a|an|some|this|that|these|those|its|his|her|their|each|every|any)\s+)+", re.I)


def _search_counts(text: str, verb_start: int, verb: str, inventory_rows: list[dict[str, Any]] | None) -> bool:
    """Does this search verb search the place? The verb's own object decides (grammar, not another word): none is a
    search only for a verb that stands alone; the player's own things ("check my pack") or a thing they hold ("open
    the jar of honey" just bought) are no search of the place; a look over scenery ("look over the fields") is a
    view (staged-full7 2026-11-23: factions T8, map T9, magic T15, items T50 filed finds from such lines)."""
    rest = text[verb_start + len(verb):]
    obj = re.split(r"[.,;:!?]|\s+(?:and|then|but|while|as|before|after|to)\s+", rest, maxsplit=1)[0]
    lead = _SEARCH_PARTICLE_RE.match(obj)
    particle = lead.group(0).strip().lower() if lead else ""
    obj = _SEARCH_PARTICLE_RE.sub("", obj).strip()
    if not obj:
        return bool(_BARE_SEARCH_VERB_RE.match(verb))
    # "take off my boots", "put back my knife": the particle before the object leaves it the player's own thing
    # (staged-full9 2026-11-23, skills T5 ran the find read on a boots-off line and filed "bar" from the room).
    if re.match(r"(?:(?:off|on|back|down|away|out|up)\s+)*(?:the\s+contents\s+of\s+)?(?:my|our)\b", obj, re.I):
        return False
    if re.search(r"\bfor\b", particle):
        # A look for work, a job or help seeks no thing lying here ("looking for honest work": round 8's note on
        # is_search_line). The object's head decides, by the clerk's own non-things (clerk_read._NOT_A_THING).
        head = _OBJECT_DET_RE.sub("", obj.lower()).split()
        if head and head[-1] in clerk_read._NOT_A_THING:
            return False
    if inventory_rows and re.match(r"(?:the|this|that|these|those)\b", obj, re.I) \
            and clerk_read.held_item_in(obj, inventory_rows) is not None:
        return False
    if _LOOK_VERB_RE.match(verb) and not re.search(r"\b(?:under|underneath|beneath|behind|in|into|inside|through|"
                                                     r"among|amid|for)\b", particle):
        # A look over, at or across the land is a view; a look under, behind or into it is a search.
        head = _OBJECT_DET_RE.sub("", obj.lower()).split()
        last = head[-1] if head else ""
        if last in _SCENERY and not re.fullmatch(_CONTAINER, last, re.I):
            return False
    return True


def _verb_word(match: re.Match[str]) -> tuple[int, str]:
    """The verb word a search match starts with, and where."""
    first = re.match(r"\s*([\w'’-]+)", match.group(0))
    word = first.group(1) if first else match.group(0)
    return match.start() + (first.start(1) if first else 0), word


def searched_or_took(line: str, inventory_rows: list[dict[str, Any]] | None = None) -> bool:
    """Does the player's line itself search or take (the finds' gate)? Only their own acts count: words they say
    aloud and their questions are no search ('"who do I take it to?" I ask': staged-full6 2026-11-23, factions T12
    filed the drover as a find), and a chore is no search ("sweep out the rooms": factions T2 filed the floorboards;
    the chore verbs are _CHORE_VERB_RE's). Each verb's own object decides (_search_counts)."""
    from app.venues import strip_speech

    text = strip_speech(_norm(line))
    text = " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if not s.rstrip().endswith("?"))
    chores = [m.span() for m in _CHORE_VERB_RE.finditer(text)]
    for m in _SEARCHED_RE.finditer(text):
        if any(a <= m.start() < b for a, b in chores):
            continue
        at, verb = _verb_word(m)
        if not _search_counts(text, at, verb, inventory_rows):
            continue
        return True
    return False


def _find_candidates(every, body, people, inventory_rows, cset, place, player_line, *, seed: int = 0, turn: int = 0,
                     report: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    line = _norm(player_line)
    if line and not searched_or_took(line, inventory_rows):
        return out
    if line and is_own_gear_check(line):
        # Looking over their own things is no search of the place (staged-full 2026-11-18, items T30 "front desk").
        if report is not None:
            report.setdefault("dropped", []).append({"kind": "holding", "by": "find", "why": "an inventory check, not a search"})
        return out
    owner = {"kind": "place", "id": int((place or {}).get("id") or 0), "code": str((place or {}).get("code") or ""),
             "name": str((place or {}).get("name") or "")}
    seen: set[str] = set()

    def add(noun: str, qty: int, sent: str, i: int, coin: int = 0) -> None:
        key = noun.lower()
        if key in seen:
            return
        if own_gear_sentence(sent, body):
            # The player's own things listed are no find here (staged-full3 2026-11-22, map T9).
            return
        seen.add(key)
        entry = {"kind": "holding", "by": "find", "item": noun, "qty": max(1, qty), "owner": owner, "evidence": _norm(sent), "index": i}
        if coin:
            entry["coin_units"] = coin
        out.append(entry)

    # The things the player's own line took or searched for, when the scene has them.
    if line:
        line_forms = clerk_read.candidates(line, inventory_rows=inventory_rows, people_here=people, cset=cset)
        bought = [str(f["item"].get("name") or "") for f in line_forms
                  if f.get("act") in ("buy", "pay") and isinstance(f.get("item"), dict)]
        for form in line_forms:
            if form.get("act") != "take" or not form.get("item"):
                continue
            name = str(form["item"].get("name") or "")
            if not name or _held(name, inventory_rows):
                continue
            if form.get("other") or any(clerk_read._same_thing(name, b) for b in bought if b):
                # Taken from a person ("take the package from her"), or the thing the line buys ("pay @G the six
                # silver ... and take the waterskin"): that person's to hand over, never a find lying here
                # (staged-full4 2026-11-23, factions T6 and map T6 filed both at the place, and map T15 then took
                # the place's waterskin beside the one bought).
                continue
            for i, (_s, _e, sent) in enumerate(every):
                if _GIVEN_TO_YOU_RE.search(sent) and _person_in(sent, people) is not None:
                    continue  # a person hands it over: not lying here
                if clerk_read._mentions(sent.lower(), name.lower()) and (_FIND_PLACE_RE.search(sent) or _FIND_AFTER_RE.search(sent)
                                                                         or _FIND_BEFORE_RE.search(sent) or re.search(r"\byou\b", sent, re.I)):
                    add(name, int(form["item"].get("qty") or 1), sent, i)
                    break
        # The sums the line pays, gives or bids are the clerk's to move: never coin lying here (staged-full9 2026-11-23,
        # persist T4: "I count two silver onto the counter. I pay @A $200 ..." filed the two silver as a find at the inn
        # on top of the 200 paid to the innkeeper).
        moved = {int(f.get("amount") or 0) for f in line_forms if f.get("act") in ("buy", "pay", "sell", "give")}
        for units_found in clerk_read.amounts_in(line, cset):
            if units_found in moved:
                if report is not None:
                    report.setdefault("dropped", []).append({"kind": "holding", "by": "find", "units": units_found,
                                                             "why": "the line's own payment, not coin lying here"})
                continue
            coin_re = re.compile(r"\b(?:" + currency.coin_pattern(cset) + r")", re.I)
            for i, (_s, _e, sent) in enumerate(every):
                if (coin_re.search(sent) or _COIN_WORD_RE.search(sent) or re.search(r"\b\w+-cap\b", sent, re.I)) \
                        and (_FIND_PLACE_RE.search(sent) or _FIND_AFTER_RE.search(sent) or _FIND_BEFORE_RE.search(sent)):
                    name, qty = coin_holding(units_found, cset)
                    add(name, qty, sent, i, coin=units_found)
                    break
    # What the scene itself shows lying here. Words someone says are no thing lying here (staged-full5 2026-11-23,
    # magic T9: "The marsh is fulla hidden treasures" in a speech filed "marsh is fulla" at the dock).
    from app.venues import strip_speech

    for i, (_s, _e, sent) in enumerate(every):
        shown = strip_speech(sent)
        for m in [*_FIND_AFTER_RE.finditer(shown), *_FIND_BEFORE_RE.finditer(shown)]:
            if m.re is _FIND_AFTER_RE and not (_FIND_PLACE_RE.search(shown) or _FIND_BEFORE_RE.search(shown)
                                               or _FREED_CUE_RE.search(shown[m.end():m.end() + 24])
                                               or re.search(r"\byou\s+(?:find|spot|notice|uncover|discover|come\s+across|turn\s+up)\b", shown, re.I)):
                continue
            noun = clerk_read.noun_after(m.group("obj"), cset, people) if m.re is _FIND_AFTER_RE else \
                clerk_read.noun_after(f"the {m.group('obj')}", cset, people)
            if noun is None:
                # Coin lying here (stage 8b, F-S): a coin holding of the place, counted or rolled, never dropped.
                coin = coin_find(m.group("obj"), sent, cset, seed=seed, turn=turn, report=report)
                if coin is not None:
                    add(coin[0], coin[1], sent, i, coin=coin[2])
                continue
            if not _is_thing(noun[0], cset, people) or _held(noun[0], inventory_rows):
                continue
            add(noun[0], noun[1], sent, i)
    return out


# ---------------------------------------------------------------------------
# The asks
# ---------------------------------------------------------------------------


def ask_text(candidate: dict[str, Any], passage: str, cset: dict[str, Any]) -> str:
    from app.clerk_line import a as a_, the

    who = str((candidate.get("owner") or {}).get("name") or "").strip() or "the person"
    item = str(candidate.get("item") or "")
    if candidate["kind"] == "offer":
        coins = currency.format_amount(int(candidate.get("unit_price") or 0) * int(candidate.get("qty") or 1), cset)
        if candidate.get("by") == "counter":
            question = f"Does {who} ask {coins} for {the(item)}"
        elif candidate.get("offer_kind") == "sell":
            question = f"Does {who} offer {coins} for {the(item)}"
        else:
            question = f"Does {who} offer {the(item)} for {coins}"
    elif candidate.get("by") == "handed":
        question = f"Does {who} hold out {the(item)}"
    elif candidate.get("coin_units"):
        question = f"Are there {currency.format_amount(int(candidate['coin_units']), cset)} here to take"
    else:
        question = f"Is there {a_(item)} here to take"
    return f"Read this.\n\n{passage}\n\n{question} in this text? Answer yes or no."


def list_ask_text(narration: str) -> str:
    """The one list ask of a search turn (stage1 F-B): the plain shape, one question."""
    return (f"Read this.\n\n{_plain(_norm(narration))}\n\n"
            "What things lie here that the player could pick up? One per line, short names. Write none if nothing.")


def _list_answers(reply: Any) -> list[str]:
    """The lines of a list reply as plain lower-case names: bullets, numbering, trailing stops and brackets
    stripped; "none" / "nothing" lines dropped."""
    from app.interpreter import _reply_text

    out: list[str] = []
    lines: list[str] = []
    for line in re.split(r"[\n;]+", _reply_text(reply)):
        # Parsed strictly: a line that is a sentence about the text, not a list of names, gives nothing (staged-full8
        # 2026-11-23, magic T4: "Based on the given text, there are no explicit items" filed "based"). Grammar, not
        # a word list: a list of names has no copula and no negation in it.
        bare_line = _LIST_LEAD_RE.sub("", _norm(line)).strip().lower()
        if len(bare_line.split()) > MAX_LIST_WORDS + 1 and re.search(r"\b(?:is|are|was|were|isn['’]t|aren['’]t|no|not)\b", bare_line):
            continue
        lines.append(line)
    for raw in _LIST_SPLIT_RE.split("\n".join(lines)):
        text = _LIST_TRAIL_RE.sub("", _LIST_LEAD_RE.sub("", _norm(raw))).strip().lower()
        text = re.sub(r"[\"'“”‘’]+", "", text).strip()
        if not text or text in ("none", "nothing", "no", "n/a", "nothing else"):
            continue
        out.append(text)
    return out


def _sentence_naming(every: list[tuple[int, int, str]], name: str) -> int | None:
    """The index of the first sentence that names the thing, else None."""
    bare = clerk_read._bare(name)
    if not bare:
        return None
    # The sentence with the whole name first ("rusty tools" over "food, tools, salvage"), then the first that
    # names it by its words.
    for i, (_s, _e, sent) in enumerate(every):
        if re.search(r"(?<![\w'’])" + re.escape(bare) + r"(?![\w])", sent.lower()):
            return i
    for i, (_s, _e, sent) in enumerate(every):
        if clerk_read._mentions(sent.lower(), bare):
            return i
    return None


def wares_of(every: list[tuple[int, int, str]], body: str, index: int, people: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Does the sentence show the thing as someone's wares (stage 8b, F-V: "She sells spare parts", "has a few bits
    of tech for sale")? {"owner": the person here it resolves to or None, "sentence"} when it does, else None."""
    sent = every[index][2]
    if not _WARES_RE.search(sent):
        return None
    return {"owner": _speaker(every, index, body, people), "sentence": _norm(sent)}


def _body_feature(sentence: str, name: str) -> bool:
    """The thing named is how a body part looks: "<face / eyes / hair ...> with <name>"."""
    from app.unnamed import BODY_PARTS

    parts = "|".join(sorted({p for p in BODY_PARTS} | {p + "s" for p in BODY_PARTS}, key=len, reverse=True))
    return bool(re.search(r"\b(?:" + parts + r")\s+with\s+(?:[\w'’-]+\s+){0,2}?" + re.escape(name.lower()) + r"\b",
                          str(sentence or "").lower()))


# The player finding or seeing the thing, and a thing shown inside or on something (presence and containment).
_SHOWN_FIND_RE = re.compile(
    r"\byou\s+(?:\w+\s+)?(?:find|found|spot|spotted|notice|noticed|see|saw|uncover|uncovered|discover|discovered|"
    r"come\s+across|came\s+across|turn\s+up|turned\s+up|spy|glimpse|make\s+out|unearth|unearthed|pick|picked|take|took|"
    r"grab|grabbed|gather|gathered|collect|collected|pull|pulled|fish|fished|dig|dug|pry|pried)\b", re.I)
_SHOWN_HELD_IN_RE = re.compile(
    r"\b(?:there\s+(?:is|are|was|were)|there['’]s|holds?|held|contains?|contained|full\s+of|filled\s+with|stocked\s+with|"
    r"piled\s+with|strewn\s+with|littered\s+with|heaped\s+with|"
    # Where a thing lies, in the participle that follows it ("A couple of tattered books, sitting open on a table").
    r"sitting|lying|resting|half-buried|scattered|strewn|piled|stacked|tucked|wedged|hidden|propped|hanging|leaning|"
    r"(?:on|atop|upon)\s+(?:a|an|the|one|another)\s+[a-z])", re.I)
_LIST_CONTINUES_RE = re.compile(r"(?:(?:and|or)\s+)?(?:a|an|the|some|two|three|four|five|six|several|a\s+few|few|\d+)\b", re.I)


def _clause_shows(clause: str) -> bool:
    return bool(_SHOWN_FIND_RE.search(clause) or _SHOWN_HELD_IN_RE.search(clause) or _FIND_PLACE_RE.search(clause)
                or _FIND_BEFORE_RE.search(clause) or _FIND_AFTER_RE.search(clause))


def shown_loose(sentence: str, name: str) -> bool:
    """Does the sentence show this thing as one to take: the clause that names it (or the one right after, which
    tells where it lies) has the player finding or seeing it, the thing lying somewhere, or the thing in or on
    something ("you find a few wild onions and a handful of sour berries", "A rusted multimeter, half-buried in one
    pile of junk", "the shelves hold jars of preserves")? A thing only in a clause about how something looks ("its
    weathered wooden planks bleached by years in the sun", "with occasional hoofprints and cart wheels marking its
    surface") or heard ("you can hear the faint sounds of activity") is not (staged-full9 2026-11-23, skills T20
    filed all four at the cabin). A clause that is only more of a list ("..., a coil of wire and a canteen") goes
    with the clause before it. True when no clause names the thing (nothing to judge by)."""
    clauses = [c for c in re.split(r"\s*[,;:()—–]\s*|\s+-\s+", str(sentence or "")) if c.strip()]
    cue = False
    named = False
    for at, clause in enumerate(clauses):
        cue = _clause_shows(clause) or (cue and bool(_LIST_CONTINUES_RE.match(clause.strip())))
        if clerk_read._mentions(clause.lower(), name.lower()):
            named = True
            if cue or (at + 1 < len(clauses) and _clause_shows(clauses[at + 1])):
                return True
    return not named


def list_finds(reply: Any, *, cset: dict[str, Any], people: list[dict[str, Any]], inventory_rows: list[dict[str, Any]],
               already: list[str] | None = None, report: dict[str, Any] | None = None, narration: str = "",
               seed: int = 0, turn: int = 0) -> list[tuple[str, int]]:
    """The things a list reply names that the engine keeps: (name, qty) each, the determiners stripped, at most
    MAX_LIST_WORDS words, passing _is_thing (scenery, a person, junk, a category word, a sum) and not held or
    already found. A coin named is kept as the coin's holding (coin_find: the count the scene states, else
    rolled; stage 8b F-S). With ``narration``, a thing the scene shows as someone's wares is that person's
    (``report["wares"]``: name -> owner) or dropped when they are nobody here (F-V). ``report`` (optional) also
    gets "answers", "kept", "dropped" (name, why) and "coins" (name -> count, units)."""
    rows = [r for r in inventory_rows or [] if isinstance(r, dict)]
    kept: list[tuple[str, int]] = []
    dropped: list[dict[str, str]] = []
    wares: dict[str, dict[str, Any]] = {}
    coins: dict[str, dict[str, Any]] = {}
    seen = [a.lower() for a in already or [] if a]
    answers = _list_answers(reply)
    body = str(narration or "")
    every = _sentences(body) if body else []

    def same(a: str, b: str) -> bool:
        return a == b or clerk_read._mentions(a, b) or clerk_read._mentions(b, a)

    for answer in answers:
        text = _LIST_DET_RE.sub("", answer).strip()
        if not text:
            dropped.append({"name": answer, "why": "no name"})
            continue
        if len(text.split()) > MAX_LIST_WORDS + 1:
            dropped.append({"name": answer, "why": "too long"})
            continue
        if _coin_name_of(text, cset):
            at = _sentence_naming(every, text)
            sentence = every[at][2] if at is not None else ""
            listing: dict[str, Any] = {}
            coin = coin_find(text, sentence, cset, seed=seed, turn=turn, report=listing)
            if coin is None:
                dropped.append({"name": answer, "why": "not a thing"})
                continue
            name, qty, units = coin
            if any(same(name, s) for s in seen):
                dropped.append({"name": answer, "why": "already found"})
                continue
            if len(kept) >= MAX_LIST:
                dropped.append({"name": answer, "why": "list cap"})
                continue
            seen.append(name)
            kept.append((name, qty))
            coins[name] = {"count": qty, "units": units, "rolled": bool((listing.get("coins") or {}).get(name))}
            continue
        noun = clerk_read.noun_after(f"the {text}", cset, people)
        name, qty = (noun[0], noun[1]) if noun else (text, 1)
        if len(name.split()) > MAX_LIST_WORDS:
            dropped.append({"name": answer, "why": "too long"})
            continue
        if is_category(name):
            dropped.append({"name": answer, "why": "category"})
            continue
        if not noun or not _is_thing(name, cset, people):
            dropped.append({"name": answer, "why": "not a thing"})
            continue
        if _held(name, rows):
            dropped.append({"name": answer, "why": "held"})
            continue
        if any(same(name, s) for s in seen):
            dropped.append({"name": answer, "why": "already found"})
            continue
        if re.fullmatch(_PERSON_WORDS, name.split()[-1], re.I):
            # A person by a kind word ("hooded rider"): a figure, never a thing lying here (staged-full4
            # 2026-11-23, skills T6).
            dropped.append({"name": answer, "why": "a person"})
            continue
        owner = None
        if every:
            at = _sentence_naming(every, name)
            if at is not None and _body_feature(every[at][2], name):
                # "a woman's face with sharp angles": how someone looks, not a thing (skills T6).
                dropped.append({"name": answer, "why": "a feature of someone"})
                continue
            if at is not None and own_gear_sentence(every[at][2], body):
                dropped.append({"name": answer, "why": "the player's own gear"})
                continue
            if at is not None and not shown_loose(every[at][2], name) and wares_of(every, body, at, people) is None:
                # Listed, but the scene shows it only as how something looks or sounds: no thing to take.
                dropped.append({"name": answer, "why": "not shown as a thing to take"})
                continue
            shown = wares_of(every, body, at, people) if at is not None else None
            if shown is not None:
                owner = shown.get("owner")
                if not owner or not owner.get("code"):
                    dropped.append({"name": answer, "why": "someone's wares"})
                    continue
        if len(kept) >= MAX_LIST:
            dropped.append({"name": answer, "why": "list cap"})
            continue
        seen.append(name)
        kept.append((name, qty))
        if owner:
            wares[name] = owner
    if report is not None:
        report["answers"] = answers
        report["kept"] = [k[0] for k in kept]
        report["dropped"] = dropped
        report["wares"] = wares
        report["coins"] = coins
    return kept


_SCENE_DET_RE = re.compile(r"(?:\b(?:a|an|the|this|that|these|those|some|several|many|his|her|their|your|my|our|few|"
                           r"a\s+few|a\s+couple\s+of|two|three|four|five|six|\d+)\s+)?$", re.I)
_BARE_DET_WORDS = {"some", "several", "many", "few", "a few", "a couple of", "two", "three", "four", "five", "six"}


def scene_phrase(sentence: str, item_name: str) -> str:
    """The thing as the scene's own words name it (stage 8b, F-W): the whole name when the sentence has it, else
    the words of the name it does have, in the name's order ("wiring" for "coil of wiring" in "circuitry, wiring,
    some pre-war gadgets"); with an article only as the scene gives one ("a radio" / "an old radio"; "wiring",
    "rusted pipes" bare; "the radio" -> "a radio"). "" when the sentence names none of it."""
    from app.unnamed import is_plural
    from app.world import _item_name_tokens, _token_forms

    name = clerk_read._bare(str(item_name or ""))
    low = str(sentence or "").lower()
    if not name or not low:
        return ""
    if re.search(r"(?<![\w'’])" + re.escape(name) + r"(?![\w])", low):
        words = name
    else:
        tokens = _item_name_tokens(name)
        present = [tok for tok in tokens if any(re.search(r"(?<![\w'’])" + re.escape(f) + r"(?![\w])", low) for f in _token_forms(tok))]
        if not present:
            return ""
        ordered = [w for w in name.split() if _fold(w) in {_fold(t) for t in present}]
        words = " ".join(ordered) if ordered else " ".join(present)
    m = re.search(r"(?<![\w'’])" + re.escape(words.split()[0]) + r"\w*", low)
    before = low[:m.start()] if m else ""
    found = _SCENE_DET_RE.search(before)
    det = " ".join((found.group(0) if found else "").split())
    if det in _BARE_DET_WORDS or not det or is_plural(words.split()[-1]):
        # "some pre-war gadgets", "rusted pipes", "circuitry, wiring": as the scene has it, no article.
        return words
    return f"{'an' if words[:1] in 'aeiou' else 'a'} {words}"


def _players_sentence(every: list[tuple[int, int, str]], i: int, body: str) -> bool:
    """Is sentence ``i`` the player's own (their act, their speech tag, or a bare quote right after one)?"""
    from app.interpreter import _has_quote, players_own

    sent = every[i][2]
    if players_own(sent) or _PLAYER_SPEECH_RE.search(sent):
        return True
    # A bare quote follows its speech tag: the player's when the sentence before it is the player's.
    if _has_quote(sent) and not _THIRD_PERSON_RE.search(_plain(sent)) and i > 0 \
            and _same_paragraph(body, every[i - 1], every[i]):
        return _players_sentence(every, i - 1, body)
    return False


def spoken_prices(narration: str, cset: dict[str, Any], limit: int = 4) -> list[dict[str, Any]]:
    """The sums someone other than the player says aloud in a scene, newest first: {"units", "sentence",
    "passage"} for each quoted sentence (not the player's, not the engine's own line) that names a sum; the last
    sum of the sentence is the one it settles on ("Two silver, but for you, three copper"). ``passage`` is the
    sentence with the one before it, so the thing priced ("this beauty") has its context. Pure; no model."""
    from app.clerk_line import is_engine_line
    from app.interpreter import _has_quote

    body = str(narration or "")
    every = _sentences(body)
    out: list[dict[str, Any]] = []
    for i in range(len(every) - 1, -1, -1):
        sent = every[i][2]
        if is_engine_line(sent) or _players_sentence(every, i, body):
            continue
        sums = quoted_sums(sent, cset)
        if not _has_quote(sent) and not (sums and priced_by_is(sent, cset)):
            # Said aloud, or told by the scene as the thing's price ("Her bowl is 2 silver a serving": staged-full9
            # 2026-11-23, persist T2-T3).
            continue
        if not sums or _is_wage(sent):
            continue
        before = every[i - 1][2] if i > 0 and _same_paragraph(body, every[i - 1], every[i]) else ""
        out.append({"units": int(sums[-1]), "sentence": _norm(sent), "passage": _plain(_norm(f"{before} {sent}"))})
        if len(out) >= limit:
            break
    return out


def spoken_price_ask_text(coins: str, item_name: str, passage: str) -> str:
    """The one yes/no of a spoken price: is this sum the price asked for this thing (who said it does not matter)."""
    name = clerk_read._bare(str(item_name or ""))
    thing = f"{'an' if name[:1] in 'aeiou' else 'a'} {name}"
    return f"Read this.\n\n{passage}\n\nIs {coins} the price asked for {thing} in this text? Answer yes or no."


def shown_before(narration: str, item_name: str, limit: int = 3, skip_player: bool = False) -> dict[str, Any] | None:
    """Does the previous scene name this thing (stage1 F-C)? {"passage": the sentence(s) that mention it, plain;
    "sentences": them as written; "phrase": the thing in the scene's own words (scene_phrase)} for the first
    ``limit`` sentences that do, else None. The engine's own inserted lines (clerk_line.is_engine_line: a refusal,
    a done line, an attack line) are never evidence (stage 8b, F-Y). With ``skip_player`` the player's own
    sentences and their quoted words ("Fifteen for a whiskey if you've got one.") are left out too: a seller's
    stock is shown by the scene, never by the player's asking (F-AG). Pure."""
    from app.clerk_line import is_engine_line

    name = clerk_read._bare(str(item_name or ""))
    if not name:
        return None
    every = _sentences(str(narration or ""))
    body = str(narration or "")
    hits = [_norm(sent) for i, (_s, _e, sent) in enumerate(every)
            if clerk_read._mentions(sent.lower(), name) and not is_engine_line(sent)
            and not (skip_player and _players_sentence(every, i, body))]
    if not hits:
        return None
    hits = hits[:limit]
    phrase = next((p for p in (scene_phrase(h, name) for h in hits) if p), "")
    return {"passage": _plain(" ".join(hits)), "sentences": hits, "phrase": phrase}


def shown_ask_text(item_name: str, passage: str, phrase: str = "") -> str:
    """The one yes/no of a take the previous scene showed (stage1 F-C), in the plain shape; ``phrase`` is the
    thing in the scene's own words (shown_before's), else the name with an article."""
    name = clerk_read._bare(str(item_name or ""))
    thing = _norm(phrase) or f"{'an' if name[:1] in 'aeiou' else 'a'} {name}"
    return f"Read this.\n\n{passage}\n\nIs there {thing} here the player could pick up? Answer yes or no."


def is_search_line(line: str, inventory_rows: list[dict[str, Any]] | None = None) -> bool:
    """Does the player's line search the place (the list ask's gate, stage 7 F-P)? Search, rummage, dig, sift,
    comb, forage, scavenge, scour, loot, "look around / through / for", "go / sort through", "check / examine /
    inspect / open the <container or place thing>"; never take, pick up, grab, pull, draw, take out, reach, and
    never a look around *for a person* (stage 8b, F-V: "look around the square for a trader")."""
    text = _norm(line)
    if not text:
        return False
    from app.prose_state import strip_negated_clauses

    kept = strip_negated_clauses(text)
    m = _LIST_SEARCH_RE.search(kept)
    if not m:
        return False
    if m.group(0).lower().startswith("look") and _LOOK_FOR_PERSON_RE.search(kept):
        return False
    if is_own_gear_check(kept):
        return False
    # Each search verb's own object decides (_search_counts): the player's own pack, a thing they hold, a look over
    # the fields are no search of the place (staged-full7 2026-11-23, factions T8, map T9, items T50).
    for found in _LIST_SEARCH_RE.finditer(kept):
        at, verb = _verb_word(found)
        if _search_counts(kept, at, verb, inventory_rows):
            return True
    return False


_OWN_LIST_INTRO_RE = re.compile(
    r"\b(?:survey|check|checks|checking|go\s+through|look\s+(?:in|into|through|over)|count|rummage\s+through|inspect|"
    r"take\s+stock\s+of|pause\s+to\s+check|sort\s+through)\s+(?:the\s+contents\s+of\s+)?(?:your|my)\s+"
    r"(?:pack|bag|satchel|supplies|gear|belongings|kit|pockets?|things|provisions|inventory)\b", re.I)
_LIST_LINE_RE = re.compile(r"(?m)(?:^|:)\s*(?:[-*•]|\d+[.)])\s+")
_HELD_CODE_RE = re.compile(r"\[\[I\d+\]\]|!I\d+\b")


def own_gear_sentence(sentence: str, narration: str = "") -> bool:
    """The sentence lists the player's own things, not the place's (staged-full3 2026-11-22: items T8's pack
    listing "- Small loaf from Elias Lacey" became the bakery's holding; map T9's "You pause to check your supplies:
    water skin, coil of rope, patched clothing" filed them as finds by the road): it carries a held item's code, it is
    itself a look through the player's things, or it is a list line in a scene that is one."""
    sent = str(sentence or "")
    if _HELD_CODE_RE.search(sent) or _OWN_LIST_INTRO_RE.search(sent):
        return True
    return bool(_LIST_LINE_RE.search(sent) and _OWN_LIST_INTRO_RE.search(str(narration or "")))


def is_own_gear_check(line: str) -> bool:
    """The player looks over their own things ("I open my pack and list every item I am carrying", "I check what is
    in my pack"): an inventory check, no search of the place, so the scene's walls and fittings are never finds
    (staged-full 2026-11-18, items T1/T16/T30/T46). A line that also searches the place or a container that is not
    theirs ("I search the room and my pack") is still a search."""
    text = _norm(line)
    if not text or not _OWN_GEAR_RE.search(text):
        return False
    if _TAKE_CLASS_RE.search(text):
        # "I pick up the coin and put it in my pack": a take of something here, read as one.
        return False
    rest = _OWN_GEAR_RE.sub(" ", text)
    return not _PLACE_SEARCH_RE.search(rest)


# The player looks over their own money (census run 10, T49/T74/T75 "I count my coins." got no number).
_PURSE_CHECK_RE = re.compile(
    r"\b(?:count(?:s|ing|ed)?|check(?:s|ing|ed)?|tall(?:y|ies|ying|ied)|weigh(?:s|ing|ed)?|"
    r"look(?:s|ing|ed)?\s+(?:at|in|into|through|over)|go(?:es|ing)?\s+through|empt(?:y|ies|ying)\s+out)\s+"
    r"(?:up\s+)?(?:my|our)\s+(?:own\s+)?(?:remaining\s+|last\s+|few\s+)?(?:coins?|coin\s*purse|purse|money|funds|savings|"
    r"wallet|{coins})\b|"
    r"\bhow\s+much\s+(?:money|coin|{coins})\s+(?:do\s+)?(?:i|we)\s+(?:have|carry|hold|got)\b",
)


def is_purse_check(line: str, cset: dict[str, Any] | None = None) -> bool:
    """The player's line counts or checks their own money ("I count my coins", "I check my purse", "how much gold do
    I have"): the engine hands the purse as a fact. Read with the world's coin words (app.currency)."""
    words = [re.escape(w) for w in currency.coin_words(cset or currency.current_set()) if str(w or "").strip()]
    coins = "|".join(sorted(set(words), key=len, reverse=True)) or "gold"
    pattern = _PURSE_CHECK_RE.pattern.replace("{coins}", coins)
    return bool(re.search(pattern, _norm(line), re.I))


def person_shown_before(narration: str, name: str, code: str = "", limit: int = 3) -> dict[str, Any] | None:
    """Does the previous scene mention this person (stage 7, F-O)? By the ``[[code]]`` tag or a word of the name,
    read as _named_person reads the line. {"passage": the sentence(s) as the model sees them, plain;
    "sentences": them as written} for the first ``limit`` sentences that do, else None. Pure."""
    from app.clerk_line import is_engine_line

    words = [w.lower() for w in clerk_read._name_words(str(name or ""))]
    tag = f"[[{str(code or '').strip().upper()}]]" if str(code or "").strip() else ""
    if not words and not tag:
        return None
    hits: list[str] = []
    for _s, _e, sent in _sentences(str(narration or "")):
        low = sent.lower()
        if is_engine_line(sent):
            # The engine's own line of the turn before ("Maya [[A]] is not here.") is no evidence (F-Y).
            continue
        if (tag and tag in sent) or str(name or "").lower() in low or any(
            re.search(r"(?<![\w'])" + re.escape(w) + r"(?![\w])", low) for w in words
        ):
            hits.append(_norm(sent))
    if not hits:
        return None
    hits = hits[-limit:]  # the scene's end decides where they stand
    return {"passage": _plain(" ".join(hits)), "sentences": hits}


def present_ask_text(name: str, passage: str) -> str:
    """The one yes/no of a person the previous scene had with the player (stage 7, F-O), in the plain shape."""
    return f"Read this.\n\n{passage}\n\nIs {_norm(name)} here with the player? Answer yes or no."


def stock_ask_text(name: str, item_name: str, passage: str, phrase: str = "") -> str:
    """The one yes/no of a seller's stock the previous scene showed (stage 7, F-K), in the plain shape. ``phrase``
    is the thing in the scene's own words (shown_before's; stage 8b F-W: "wiring", not "coil of wiring")."""
    thing = _norm(phrase) or clerk_read._bare(str(item_name or ""))
    return f"Read this.\n\n{passage}\n\nDoes {_norm(name)} have {thing} to sell here? Answer yes or no."


def held_by_other(narration: str, item_name: str, people_here: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Does the scene show this thing in someone else's hands, not given to the player? The first sentence where
    a third-person subject holds up / lifts / shows you the thing with no hand-over aimed at you:
    {"sentence", "verb", "holder": the person here it resolves to (code, name, id) or None}. Pure."""
    from app.world import _bare_item_name, _item_name_tokens, _sentence_mentions_item

    want = _bare_item_name(item_name)
    if not want:
        return None
    body = str(narration or "")
    every = _sentences(body)
    people = [p for p in people_here or [] if isinstance(p, dict) and p.get("code")]
    tokens = _item_name_tokens(want)
    for i, (_s, _e, sent) in enumerate(every):
        for m in _SHOWN_IN_HAND_RE.finditer(sent):
            obj = _norm(m.group("obj")).lower()
            obj_bare = _bare_item_name(obj)
            if not (_sentence_mentions_item(obj_bare, want, tokens)
                    or _sentence_mentions_item(want, obj_bare, _item_name_tokens(obj_bare))):
                continue
            if _GIVEN_TO_YOU_RE.search(sent):
                break
            subj = _norm(m.group("subj")).lower()
            if subj in ("you", "your"):
                break
            holder = _speaker(every, i, body, people)
            return {"sentence": _norm(sent), "verb": _norm(m.group("verb")).lower(), "subject": subj, "holder": holder}
    return None


_ECHO_WORDS = 5


def _echo_words(text: str) -> list[str]:
    plain = re.sub(r"\[\[[A-Z]{1,3}\d*\]\]|[@#!&][A-Z]{1,3}\d*\b", " ", str(text or ""))
    return re.findall(r"[a-z0-9][a-z0-9'’]*", plain.lower())


def _echoes_line(sentence: str, player_line: str) -> bool:
    """A quoted sentence that tells back the player's own line: it has a quote, some run of _ECHO_WORDS words of it
    is in the line word for word, and nearly all its words are the line's. A seller answering in the line's words
    ("A small sack of birdseed costs two silver") brings words of their own and is no echo."""
    if not player_line or not re.search(r"[\"“”]", sentence or ""):
        return False
    said = _echo_words(sentence)
    words = _echo_words(player_line)
    line = " " + " ".join(words) + " "
    if len(said) < _ECHO_WORDS or len(line) < 10:
        return False
    if sum(1 for w in said if w in set(words)) < 0.8 * len(said):
        return False
    return any(" " + " ".join(said[i:i + _ECHO_WORDS]) + " " in line for i in range(len(said) - _ECHO_WORDS + 1))


def _scaled_echo(said: int, bid: int, asking: int = 0) -> bool:
    """Is ``said`` the bid times a power of ten (10, 100, 1000, 10000) while the bid already meets what the engine
    holds the thing worth (``asking``, the ledger or the reference)? Then it is the bid misread, not a counter. With
    no asking price known, a sum ten times the bid may be a real counter to a low bid, and it stands."""
    try:
        said, bid, asking = int(said), int(bid), int(asking or 0)
    except (TypeError, ValueError):
        return False
    if said <= bid or bid <= 0 or asking <= 0 or bid < asking:
        return False
    return said % bid == 0 and said // bid in (10, 100, 1000, 10000)


def proposals_from_scene(
    narration: str,
    *,
    player_name: str,
    inventory_rows: list[dict[str, Any]],
    people_here: list[dict[str, Any]],
    place: dict[str, Any] | None,
    cset: dict[str, Any],
    ask: Ask | None,
    report: dict[str, Any],
    player_line: str = "",
    player_offers: list[dict[str, Any]] | None = None,
    skip_sentences: list[str] | None = None,
    open_offers: list[dict[str, Any]] | None = None,
    seed: int = 0,
    turn: int = 0,
    kinds: tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """The records the scene proposes, nothing applied: offers (a price quoted; the player's own offer with the
    other side's counter) and holdings (a thing held out by a person here; a thing lying here after the player
    searched or looked; coin lying here as the place's coin holding). ``report`` gets "candidates", "asks",
    "dropped", "capped". ``skip_sentences`` are the beats the must-show contradicted
    (clerk_line.contradicted_sentences): no candidate is read from them. ``open_offers`` are the trade offers on
    record here (a quote with no thing in it is for one of them, F-AF); ``seed`` and ``turn`` seed the coin roll.
    ``kinds`` (default all) limits the read to some of "offer", "handed" and "find": the turn reads the finds
    before the draft's things are applied and the offers and hand-overs after the scene's people are filed
    (staged-full4 2026-11-23, map T5 / factions T9: the shopkeeper first seen in the scene had no row yet)."""
    from app.interpreter import _ask, _has_quote, players_own, yes_no

    wanted = set(kinds or ("offer", "handed", "find"))
    report.setdefault("asks", [])
    report.setdefault("dropped", [])
    body = str(narration or "")
    every = _sentences(body)
    people = [p for p in people_here or [] if isinstance(p, dict) and p.get("code")]
    rows = [r for r in inventory_rows or [] if isinstance(r, dict)]
    out: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    skip = {_norm(s) for s in skip_sentences or [] if _norm(s)}
    # The player's own words told back in the scene ('"Here, a gift for your kindness."' for the line's own
    # "Here, a gift for your kindness."): never the scene's showing (staged-full4 2026-11-23, map T17 filed "gift").
    skip |= {_norm(s) for _a, _b, s in every if _echoes_line(s, player_line)}

    # The player's own offer from the line (stage 2 confirmed it): filed as it stands; the answer may counter.
    for offer in (player_offers or []) if "offer" in wanted else []:
        if not isinstance(offer, dict) or offer.get("act") not in ("buy", "sell"):
            continue
        item = str(((offer.get("item") or {}).get("name") if isinstance(offer.get("item"), dict) else offer.get("item")) or "")
        try:
            amount = int(offer.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0
        code = str(offer.get("other") or "").upper()
        who = next((p for p in people if str(p.get("code") or "").upper() == code), None)
        if not item or amount <= 0 or who is None:
            continue
        owner = {"kind": "npc", "code": code, "name": str(who.get("name") or ""), "id": int(who.get("id") or 0)}
        proposal = {"kind": "offer", "by": "player_offer", "offer_kind": offer["act"], "item": item, "qty": 1,
                    "unit_price": amount, "owner": owner, "counter": None, "evidence": _norm(player_line)[:300]}
        if int(offer.get("asking") or 0) > 0:
            proposal["asking"] = int(offer["asking"])
        out.append(proposal)
        # A sum the other side names in answer is a counter candidate (one ask).
        for i, (_s, _e, sent) in enumerate(every):
            sums = [s for s in quoted_sums(sent, cset) if s != amount]
            if not sums or (players_own(sent) and not _has_quote(sent)):
                continue
            speaker = _speaker(every, i, body, people)
            if not speaker or speaker["code"] != code:
                continue
            if _scaled_echo(sums[0], amount, int(offer.get("asking") or 0)):
                # Narrow repair, called that: the bid told back with its digits in the wrong coin ("$20000" = 2 gold
                # answered "That'll be 20 gold pieces"; staged-full7 2026-11-23, magic T8 filed a counter of ten times
                # the bid, above the purse). A sum that is the bid times or over a power of ten is the bid misread,
                # never the seller's counter; the offer stands at the bid.
                turn_ledger.note("clerk", "clerk_counter_scale_echo", item=item, bid=amount, said=sums[0],
                                 sentence=_norm(sent)[:200], why="the bid's digits in another coin; not a counter")
                break
            candidates.append({"kind": "offer", "by": "counter", "offer_kind": offer["act"], "item": item, "qty": 1,
                               "unit_price": sums[0], "owner": owner, "evidence": _norm(sent), "index": i, "counter_of": proposal})
            break

    if every and "offer" in wanted:
        line_items = _line_items(player_line, player_offers, open_offers, rows, people, cset)
        candidates.extend(_offer_candidates(every, body, people, rows, cset, line_items,
                                            line_sums=clerk_read.amounts_in(_norm(player_line), cset),
                                            asked=_asked_thing(player_line, cset)))
    if every and "handed" in wanted:
        handed = _handed_candidates(every, body, people, rows, cset)
        for cand in handed:
            if _worked_on(player_line, str(cand.get("item") or "")):
                # The thing is what the player's own line works with ("carry the breakfast plates to the tables"):
                # handed over for the chore, never a gift to keep (staged-full5 2026-11-23, factions T2 filed the
                # plates as a buy at 0).
                turn_ledger.note("clerk", "clerk_scene_chore_prop", item=cand.get("item"), phrase=_norm(cand.get("evidence"))[:200])
                continue
            candidates.append(cand)
    if every and "find" in wanted:
        candidates.extend(_find_candidates(every, body, people, rows, cset, place, player_line, seed=seed, turn=turn, report=report))
    # A beat the must-show contradicted (the clerk refused it, or it says otherwise than the settled form) is
    # no evidence for a record (stage1 F-D).
    if skip:
        kept: list[dict[str, Any]] = []
        for cand in candidates:
            if _norm(cand.get("evidence")) in skip:
                label = {k: v for k, v in cand.items() if k not in ("counter_of", "index")}
                report.setdefault("skipped", []).append({**label, "why": "the must-show contradicted this beat"})
                turn_ledger.note("clerk", "clerk_scene_skipped_contradicted", kind=cand.get("kind"), by=cand.get("by"),
                                 item=cand.get("item"), sentence=str(cand.get("evidence") or "")[:300])
                continue
            kept.append(cand)
        candidates = kept
    # A price the scene quotes for the item and person of the player's own offer is that offer's answer.
    filed_pairs = {(p["owner"]["code"], p["item"].lower()) for p in out if p["kind"] == "offer"}
    deduped: list[dict[str, Any]] = []
    for cand in candidates:
        if cand["kind"] == "offer" and cand.get("by") == "price" and (cand["owner"]["code"], cand["item"].lower()) in filed_pairs:
            base = next((p for p in out if p["kind"] == "offer" and p["owner"]["code"] == cand["owner"]["code"]
                         and p["item"].lower() == cand["item"].lower()), None)
            if base is not None and _scaled_echo(cand["unit_price"], base["unit_price"], int(base.get("asking") or 0)):
                continue  # the bid misread in another coin (magic T8): no counter, no second offer
            if base is not None and cand["unit_price"] != base["unit_price"] and not any(
                    c.get("by") == "counter" and c.get("counter_of") is base for c in deduped):
                cand = {**cand, "by": "counter", "counter_of": base}
            else:
                continue
        deduped.append(cand)
    candidates = deduped[:MAX_CANDIDATES]
    report["candidates"] = [{k: v for k, v in c.items() if k not in ("counter_of", "index")} for c in candidates]

    asked = 0
    for cand in candidates:
        passage = _passage(every, int(cand.get("index") or 0), body) if every else ""
        label = {k: v for k, v in cand.items() if k not in ("counter_of", "index")}
        if ask is None:
            report["dropped"].append({**label, "why": "no model"})
            continue
        if asked >= MAX_ASKS:
            report["capped"] = int(report.get("capped") or 0) + 1
            report["dropped"].append({**label, "why": "ask cap"})
            continue
        asked += 1
        reply = _ask(ask, report, f"clerk_scene_{cand.get('by')}", ask_text(cand, passage, cset))
        answer = yes_no(reply)
        if answer is not True:
            report["dropped"].append({**label, "why": "the model says no" if answer is False else "no answer"})
            continue
        if cand.get("by") == "counter":
            base = cand.get("counter_of")
            if isinstance(base, dict):
                base["counter"] = int(cand["unit_price"])
                base["counter_evidence"] = cand["evidence"]
            continue
        out.append(label)
    # A search turn gets one list ask over the whole scene after the cues (stage1 F-B): the things it names
    # that the regex path did not find are filed as the place's holdings with no further ask. It counts
    # toward the ask cap like any other.
    line = _norm(player_line)
    if every and ask is not None and line and is_search_line(line, rows) and "find" in wanted:
        found_already = [str(c.get("item") or "") for c in candidates if c.get("kind") == "holding" and c.get("by") == "find"]
        if asked >= MAX_ASKS:
            report["list"] = {"asked": False, "why": "ask cap", "answers": [], "kept": [], "dropped": []}
            turn_ledger.note("clerk", "clerk_scene_list", asked=False, why="ask cap", answers=[], kept=[], dropped=[])
            return out
        asked += 1
        owner = {"kind": "place", "id": int((place or {}).get("id") or 0), "code": str((place or {}).get("code") or ""),
                 "name": str((place or {}).get("name") or "")}
        listing: dict[str, Any] = {}
        reply = _ask(ask, report, f"clerk_scene_{FIND_LIST}", list_ask_text(body), LIST_ASK_TOKENS)
        found = list_finds(reply, cset=cset, people=people, inventory_rows=rows, already=found_already, report=listing,
                           narration=body, seed=seed, turn=turn) if reply is not None else []
        listed = [name for name, _qty in found]
        wares = listing.get("wares") or {}
        coins = listing.get("coins") or {}
        for name, qty in found:
            proposal = {"kind": "holding", "by": FIND_LIST, "item": name, "qty": max(1, int(qty)), "owner": owner,
                        "evidence": _norm(body)[:300]}
            if name in wares:
                # Someone's wares (F-V): that person's holding, not the ground's.
                proposal["owner"] = {"kind": "npc", **wares[name]}
                proposal["wares"] = True
            if name in coins:
                proposal["coin_units"] = int(coins[name].get("units") or 0)
            out.append(proposal)
        report["list"] = {"asked": reply is not None, "answers": listing.get("answers") or [], "kept": listed,
                          "dropped": listing.get("dropped") or [], "wares": {k: v.get("code") for k, v in wares.items()},
                          "coins": coins}
        turn_ledger.note("clerk", "clerk_scene_list", asked=reply is not None, reply=str(reply or "")[:300],
                         answers=listing.get("answers") or [], kept=listed, dropped=listing.get("dropped") or [],
                         wares={k: v.get("code") for k, v in wares.items()}, coins=coins)
    return out


# ---------------------------------------------------------------------------
# Filing: records only
# ---------------------------------------------------------------------------


def _bought_from(conn: sqlite3.Connection, npc_id: int, name: str) -> int | None:
    """The unit price the player last paid this person for this thing through the clerk (price_ledger
    source 'clerk_buy'), or None."""
    try:
        rows = conn.execute(
            "SELECT item_name, unit_price FROM price_ledger WHERE source = 'clerk_buy' AND npc_id = ? ORDER BY id DESC",
            (int(npc_id),),
        ).fetchall()
    except sqlite3.Error:
        return None
    for row in rows:
        if _same_item(str(row[0] or ""), name) or clerk._name_matches(name, str(row[0] or "")):
            return int(row[1] or 0) or None
    return None


def _holding_named_by(conn: sqlite3.Connection, kind: str, owner_id: int, stand_in: str) -> str:
    """The one thing the holder has on record that a stand-in names by its own content word ("pair" -> "pair of fur
    mittens"), else "". Describing, sales and function words name nothing; two matches are none."""
    if not owner_id:
        return ""
    words = {w for w in re.findall(r"[a-z][a-z'’-]*", stand_in.lower())
             if w not in clerk._FUNCTION_TAIL and w not in clerk._BARE_DESCRIBING and w not in clerk_read._PITCH_WORDS}
    if not words:
        return ""
    found = []
    for h in clerk.holdings_of(conn, kind, owner_id):
        held = str(h.get("item_name") or "")
        if clerk.stand_in_name(held) or clerk.is_coin_name(held):
            continue
        held_words = set(re.findall(r"[a-z][a-z'’-]*", held.lower()))
        held_words |= {clerk.singular_form(w) for w in held_words}
        if words & held_words or {clerk.singular_form(w) for w in words} & held_words:
            found.append(held)
    return found[0] if len(found) == 1 else ""


def file_proposals(conn: sqlite3.Connection, proposals: list[dict[str, Any]], *, turn: int, cset: dict[str, Any],
                   here_id: int = 0, decided_offers: set[int] | None = None,
                   price_asked: set[int] | None = None) -> list[dict[str, Any]]:
    """Write the proposals as records: holdings rows (clerk.hold) and open offers (trade.open_offer, a counter
    through trade.counter_offer). Nothing touches the purse or the inventory. Returns what was filed.
    ``decided_offers`` are the offer ids the clerk answered before the draft this turn: the scene never re-prices
    them (staged-full7 2026-11-23, persist T4: the engine's counter of 1 gold 50 silver was replaced by a "3 silver"
    the scene said for another thing, and the player's payment of the counter settled at 3 silver)."""
    decided = {int(i) for i in decided_offers or set() if i}
    filed: list[dict[str, Any]] = []
    clerk.ensure_schema(conn)
    trade.ensure_schema(conn)
    for p in proposals:
        owner = p.get("owner") or {}
        kind = str(owner.get("kind") or "place")
        owner_id = int(owner.get("id") or (here_id if kind == "place" else 0))
        name = str(p.get("item") or "").strip()
        if not name:
            continue
        if clerk.stand_in_name(name):
            # The one check at the writer (brief rule 1): a stand-in ("pair", "fine set", "strong traveler such") is
            # never filed as a thing's name. The holder's one holding it names takes its place; else nothing is filed.
            better = _holding_named_by(conn, kind, owner_id, name)
            if not better:
                # "Six silver for this fine piece?" said of the blanket the same scene hands over: the one thing this
                # owner shows in the same read names it (staged-full8 items T9 keeps its offer at 6 silver).
                shown = {str(q.get("item") or "").strip() for q in proposals
                         if q is not p and (q.get("owner") or {}).get("id") == owner.get("id")
                         and str((q.get("owner") or {}).get("kind") or "place") == kind
                         and str(q.get("item") or "").strip() and not clerk.stand_in_name(str(q.get("item")))}
                better = shown.pop() if len(shown) == 1 else ""
            turn_ledger.note("clerk", "clerk_scene_stand_in_named" if better else "clerk_scene_stand_in_dropped",
                             item=name, to=better or "", kind=str(p.get("kind") or ""),
                             sentence=str(p.get("evidence") or "")[:200],
                             why="a stand-in is not a thing's name" + ("; the holder's own holding names it" if better else ""))
            if not better:
                continue
            name = better
        if p.get("kind") == "holding":
            if not owner_id:
                continue
            if clerk.holding_row(conn, kind, owner_id, name) is not None:
                filed.append({"what": "holding", "owner": f"{kind}:{owner_id}", "item": name, "already": True})
                continue
            row = clerk.hold(conn, kind, owner_id, name, int(p.get("qty") or 1), turn)
            filed.append({"what": "holding", "owner": f"{kind}:{owner_id}", "item": name, "qty": int(p.get("qty") or 1),
                          "id": int((row or {}).get("id") or 0), "by": p.get("by")})
            if p.get("by") == "handed" and kind == "npc":
                # A gift held out: an offer at no price, so the clerk's buy at 0 or a take from the holder passes.
                priced = [o for o in trade.open_offers(conn, limit=50)
                          if int(o.get("seller_npc_id") or 0) == owner_id and clerk._offer_price(o) > 0]
                if owner_id in (price_asked or set()):
                    # The player's line asked this person a price or bought from them: what they hold out is shown
                    # for sale, not given (staged-full8 2026-11-23, magic T6: "What would you sell me one for?" and
                    # the charm held out was filed as a gift at 0). The cause on record is the line's price ask.
                    turn_ledger.note("clerk", "clerk_gift_offer_skipped_price_asked", item=name, seller=owner_id)
                elif priced:
                    # A seller who priced a thing holds it out to be paid for, never as a gift: a 0 offer beside the
                    # quote let "I pay him" settle at no copper (staged-full3 2026-11-22, factions T10-T11, map T6).
                    turn_ledger.note("clerk", "clerk_gift_offer_skipped", item=name, seller=owner_id,
                                     priced=[int(o.get("id") or 0) for o in priced][:4])
                elif clerk._offer_for(conn, "buy", name, owner_id) is None:
                    offer = trade.open_offer(conn, trade.make_offer(
                        kind="buy", item_name=name, quantity=int(p.get("qty") or 1), unit_price=0, cset=cset,
                        seller_npc_id=owner_id, location_id=here_id, turn=turn, note=GIFT_NOTE,
                    ))
                    filed.append({"what": "offer", "kind": "buy", "item": name, "price": 0, "id": int(offer["id"]), "note": GIFT_NOTE})
            continue
        if p.get("kind") != "offer":
            continue
        offer_kind = str(p.get("offer_kind") or "buy")
        qty = max(1, int(p.get("qty") or 1))
        unit_price = max(0, int(p.get("unit_price") or 0))
        if offer_kind == "sell" and kind == "npc" and owner_id and unit_price > 0:
            paid = _bought_from(conn, owner_id, name)
            if paid is not None and unit_price > paid:
                # A seller buying back what the clerk sold the player pays at most what the player paid
                # (staged-full8 2026-11-23, items T41-T42: a blanket bought for 6 silver was bought back at a
                # quoted 20). The price on record is the cause; the quote above it has none.
                turn_ledger.note("clerk", "clerk_buyback_capped", item=name, seller=owner_id, quoted=unit_price,
                                 capped=paid, sentence=str(p.get("evidence") or "")[:200])
                unit_price = paid
        existing = clerk._offer_for(conn, offer_kind, name, owner_id if kind == "npc" else 0)
        if existing is not None and int(clerk._offer_price(existing)) == unit_price * qty:
            entry = {"what": "offer", "kind": offer_kind, "item": name, "price": unit_price * qty, "id": int(existing["id"]), "already": True}
        elif existing is not None and int(existing.get("id") or 0) in decided:
            turn_ledger.note("clerk", "clerk_scene_reprice_skipped", offer_id=int(existing["id"]), item=name,
                             price=int(clerk._offer_price(existing)), scene_price=unit_price * qty,
                             sentence=str(p.get("evidence") or "")[:200],
                             why="the clerk answered this offer before the draft; the engine's price stands")
            entry = {"what": "offer", "kind": offer_kind, "item": name, "price": int(clerk._offer_price(existing)),
                     "id": int(existing["id"]), "already": True, "decided": True}
            filed.append(entry)
            continue
        elif (existing is not None and kind == "npc" and unit_price * qty > 0 and not p.get("counter")
              and existing.get("status") in trade.OPEN_STATES and str(existing.get("note") or "") != GIFT_NOTE):
            # The same seller names a new price for the same thing: it replaces the one on the table as a counter,
            # never a second open offer beside it (staged-full 2026-11-22, magic T9/T10: two offers for one knife,
            # and the player's "pay $40000" settled the cheaper one).
            countered = trade.counter_offer(conn, int(existing["id"]), price=unit_price * qty, turn=turn)
            entry = {"what": "offer", "kind": offer_kind, "item": name, "price": unit_price * qty, "id": int(existing["id"]),
                     "by": p.get("by"), "replaced": int(clerk._offer_price(existing)), "countered": countered is not None}
        else:
            offer = trade.open_offer(conn, trade.make_offer(
                kind=offer_kind, item_name=name, quantity=qty, unit_price=unit_price, cset=cset,
                seller_npc_id=owner_id if kind == "npc" else 0, location_id=here_id, turn=turn,
                note=str(p.get("by") or ""),
            ))
            existing = offer
            entry = {"what": "offer", "kind": offer_kind, "item": name, "price": unit_price * qty, "id": int(offer["id"]), "by": p.get("by")}
        if p.get("by") == "price" and kind == "npc" and offer_kind == "buy" and unit_price > 0 and not entry.get("already"):
            # The same quote told again is not a second price on record (staged-full8, factions T8).
            # A seller's quote is also the price on record for that thing, so the buy that comes after the offer
            # expired still settles at it (staged-full3 2026-11-22, magic T10: the bread priced at T7 was gone
            # by T10 and the buy was told "the answer is hers").
            try:
                trade.record_price(conn, item_name=name, unit_price=unit_price, quantity=1, npc_id=owner_id,
                                   location_id=here_id, turn=turn, source="quote",
                                   currency_set=str((cset or {}).get("id") or ""))
                entry["ledger"] = unit_price
            except Exception as exc:
                turn_ledger.note("clerk", "clerk_quote_ledger_failed", item=name, error=f"{type(exc).__name__}: {exc}"[:200])
        counter = p.get("counter")
        if counter and int(counter) > 0 and existing.get("status") in trade.OPEN_STATES:
            countered = trade.counter_offer(conn, int(existing["id"]), price=int(counter), turn=turn, bid=unit_price * qty)
            if countered is not None:
                entry["counter"] = int(counter)
        filed.append(entry)
    return filed
