"""Places and people from the tenth full staged 8B run (Hermes 3, Clerk on, 2026-11-23), from its recorded turns.

Evidence: playtest-runs/2026-11-23-full10/stage_<name>/run1/data/model_traces (trace file number = turn + 1);
each RAW_/LINE_ pair below is the turn's recorded draft and the player's line, exactly as the trace has them.

A. one person, one row:   fighting T37 (Elric beside Master 1), T22 (Fellow 1 for Wat), T5 (Stranger 1 from the
                          player's own quote), map T17 (Figure 1 and Man 1), skills T18 (Randolph for a bandit op),
                          items T23 ("Quentin Heddle NPC").
B. stored text fields:    relationships T1/T5 (passerby for a scribe and a cooper; an op-only charm seller),
                          items T16 (a line to Tamsin Nettles fell to Madoc), settings setups 1 and 3 (codes in a
                          note; "Woman 1's Stable"), skills T6 (role "with"), people T1/T5 ("QUOTE", "GM note").
C. who is where:          fighting T20 (a punch moved the player outside), map T19 (Rolf walked into town),
                          persist T10 (Sarra walked along; Finnian's stance changed at the landing), magic T9
                          (Rosalind filed from "a stranger" who is the player), health 0 at creation.
D. small items:           "Velvet" beside "Velvet Stag Tannery".
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged10-people-")))

from app import conversation, entity_kinds, llm, place_guard, turn_dsl, turn_ledger, unnamed, where_ended, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402

# stage_fighting_x14/run1/data/model_traces/turn-8a5e2282-000038-player.json
LINE_T37 = 'I say to Master 1 @E, "Good day, dancing master. I am Maren. What is your name, and who do you teach here?"'
RAW_T37 = (
    '===NAR===\n'
    'You approach the master, a tall man with an air of calm authority. His hands are callused from years of work, '
    'and his tunic is stained with sweat and ink. He sees you approaching and raises an eyebrow in greeting.\n'
    '\n'
    '"Ah, another eager student? The dance is not for everyone," he says wryly. "I am Master Elric. I teach the art'
    ' of dance, swordplay and poise to those who can master it."\n'
    '\n'
    'You introduce yourself, explaining that you are Maren Ostrel.\n'
    '\n'
    '"Ah yes, one of our new students," he nods, recognizing your name. "Come then, let us see what you can do. Sho'
    'w me your stance and form - but be warned, the dance is not for the faint of heart!"\n'
    '\n'
    'He gestures to an open space between the stalls where several other students are practicing. You take a deep b'
    "reath and step forward, ready to show him what you're made of.\n"
    '\n'
    '===OPS===\n'
    'SUMMARY: "You introduce yourself to Master Elric and ask about his dancing lessons. He challenges you to demon'
    'strate your skills in a dance and sword form practice session."\n'
    'SCENE: action\n'
    'GOAL: "Prove your worth as a student by demonstrating your dance and sword skills for Master Elric."\n'
    'FOCUS: event, "demonstrate skill"\n'
    'QUEST: "Become a pupil of the master dancer", GIVER "Master Elric", STEP "Show him your stance and form". \n'
    'CAST: interacting E\n'
    'NPC_NEW: NAME "Master Elric", ROLE "master dancer", LOC [[L1]]\n'
    'QUEST_DONE: accept\n'
    'TALK: "E", "You introduce yourself to Master Elric and ask about his dancing lessons. He challenges you to dem'
    'onstrate your skills in a dance and sword form practice session."\n'
    'MOVE: L1\n'
    'SKILL: "Deception" DELTA 0, "Perception" DELTA +1, "Performance" DELTA +2 \n'
    'GOLD: -4\n'
    'XP: small band'
)

# stage_fighting_x14/run1/data/model_traces/turn-8a5e2282-000023-player.json
LINE_T22 = 'I kick Wat Westcott @B in the ribs.'
RAW_T22 = (
    '===NAR===\n'
    'You kick Wat Westcott hard in the ribs. He grunts and doubles over, gasping for breath. "Unfair!" he complains'
    ' as he rubs his side.\n'
    '\n'
    'The other cooper is a young man named Everard Hooper. "That\'s no way to treat a fellow craftsman," he says ste'
    'rnly from across the workbench.\n'
    '[[B]], [[Ceverard_hooper]]\n'
    '\n'
    'As you catch your breath, a short, stocky man steps out of Cinderford Market, wiping his hands on his apron. "'
    'I\'m Wat Westcott," he says. "If you\'ve got trouble with my wares, you can buy them or leave them be."\n'
    '\n'
    'He gestures to the barrels and crates piled outside the market stalls. "Everything here is for sale - food, dr'
    'ink, tools, hardware. I\'ve got casks of fine ale too." His eyes narrow at you. "I won\'t have customers fightin'
    'g in my market square."\n'
    '\n'
    '===OPS===\n'
    'GOAL: "Resolve a conflict with Wat Westcott over your kicking him."\n'
    'FOCUS: risk\n'
    'SUMMARY: "You and Wat Westcott argue after you kick him, but he lets you keep shopping in his market."\n'
    'QUEST_DONE: accept\n'
    'INDEX: npc, B\n'
    'SCENE: action'
)

# stage_fighting_x14/run1/data/model_traces/turn-8a5e2282-000006-player.json
LINE_T5F = 'I say to Tilda Whitlock @A, "Thank you for trusting a stranger. Who else in this market should I know, and is there anyone I ought to be careful of?"'
RAW_T5F = (
    '===NAR===\n'
    "The Velvet Stag Tannery looms just ahead, its high walls stained dark with cured hides. Inside the market's bu"
    'stle, Tilda Whitlock is a familiar face. She notices your interest in her trade.\n'
    '\n'
    '"You\'re not many folk who\'d offer their help," she smiles. "I\'m tending to these little ones." She gestures to'
    ' two small children playing near the tannery door. \n'
    '\n'
    '"Thank you for trusting a stranger. Who else in this market should I know, and is there anyone I ought to be c'
    'areful of?" you ask.\n'
    '\n'
    'Tilda nods towards an older man nearby. "That\'s Aldric. He runs things here. He\'s fair most days." She frowns '
    'slightly. "But watch out for his daughter Elara. She\'d cut your throat for a copper piece."\n'
    '\n'
    '"Most everyone else is honest folk trying to make their way," Tilda continues. "You\'ll find the usual crowd - '
    'traders, travelers, a few adventurers passing through. Just mind your own business and you\'ll do well enough."'
    '\n'
    '\n'
    '===OPS===\n'
    'FOCUS:location\n'
    'GOAL:"Navigate Cinderford Market while avoiding trouble."\n'
    'SUMMARY:"Tilda Whitlock offers advice for navigating the market\'s denizens."'
)

# stage_fighting_x14/run1/data/model_traces/turn-8a5e2282-000021-player.json
LINE_T20F = 'I walk up to Wat Westcott @B and punch him in the face.'
RAW_T20F = (
    '===NAR===\n'
    'You storm up to Wat Westcott, who is working at his carpenter\'s bench. "I\'ve had about enough of your sneering'
    '!" you shout. With that, you punch him squarely in the face.\n'
    '\n'
    'Wat reels back from the blow, holding a hand to his bleeding lip. He looks at you with shock and fury.\n'
    '\n'
    '===OPS===\n'
    'FOCUS:event\n'
    'GOAL:"You attack Wat Westcott after growing tired of his disdain."\n'
    'SUMMARY:"You confront and punch Wat Westcott, drawing blood and earning his ire."\n'
    'TALK:"B","Why did you attack me? I\'ve never seen you before in my life!"\n'
    'NPC_NOTE:A,"Wat is a skilled cooper. He\'s known for his temper and enjoys a drink."\n'
    'SKILL:"melee"\n'
    'RESOLVED_SUCCESS\n'
    'TAKE:"bloodstained cloth"\n'
    'GOLD:-0\n'
    'HP:downed\n'
    'KARMA:-1 local'
)

# stage_map_b19/run1/data/model_traces/turn-f7608a9e-000018-player.json
LINE_M17 = 'I leave the road and walk north across the open fields.'
RAW_M17 = (
    '===NAR===\n'
    'You leave the road and walk north across the open fields. The sun is just past its peak, casting long shadows '
    'as it begins to dip toward the western horizon. A cool breeze stirs the tall grass underfoot and you can see f'
    'or miles in every direction.\n'
    '\n'
    'As you crest a low hill, you spot a figure in the distance, walking along the road that winds southward toward'
    "s Stookworth. The person is wearing drab clothing and they carry a pack over one shoulder. You can't quite mak"
    "e out any details at this range but there's something about their gait that seems purposeful.\n"
    '\n'
    'You continue on, the road now visible in the distance as you navigate the fields. A hawk calls out overhead an'
    'd you spot it circling high above, its wings spread wide against the blue sky.\n'
    '\n'
    'The figure on the road appears to have noticed your approach - they pause for a moment and watch you as you wa'
    'lk towards them. You can see that their hair is long and dark under the brim of a worn hat.\n'
    '\n'
    'As you draw closer, you notice an old signpost at the side of the road with several arrows pointing in differe'
    'nt directions. One arrow points up a narrow track leading into the forest to the east - it bears an unfamiliar'
    ' symbol.\n'
    '\n'
    'The figure on the road has continued walking as you approached. You can now see that they are a man with a thi'
    'ck beard and weathered skin, his eyes lined from many days spent outdoors. He does not look your way but conti'
    'nues on at a steady pace.\n'
    '\n'
    'You reach the side of the road where the figure is walking. Up close you can see that he carries an old bow sl'
    'ung across his back and a quiver of arrows at his hip. A small patch of blood stains his sleeve near the wrist'
    '.\n'
    '\n'
    'He pauses and turns to regard you with piercing blue eyes. "Traveling far?" he asks, his voice rough from disu'
    'se.\n'
    '\n'
    '===OPS===\n'
    'WALK\n'
    'STEPS 2\n'
    'FOCUS sensory\n'
    'GOAL\n'
    'You continue on across the open fields towards the road, spotting a figure in the distance as the sun begins t'
    'o dip in the sky.\n'
    'SUMMARY\n'
    'Walked north through the fields toward the road where a man with a bow was walking. Spotted a signpost and an '
    'unfamiliar forest trail near Stookworth.\n'
    'SCENE\n'
    'travel\n'
    'JOURNAL \n'
    'fact: You are now following the road south from Outside Stookworth [[L4]] towards Stookworth.\n'
    'EVENT\n'
    'LOC: Road between fields and Stookworth\n'
    'NPC_NEW\n'
    'NAME "Beorn"\n'
    'ROLE woodcutter\n'
    'FOCUS event'
)

# stage_skills_m20/run1/data/model_traces/turn-b2f419a8-000019-player.json
LINE_S18 = 'I climb the nearest oak, hand over hand, to look out over the road ahead.'
RAW_S18 = (
    '===NAR===\n'
    'You climb the oak, grasping branches and hauling yourself up to see over the dusty trail ahead. A line of trav'
    "elers winds along it towards Stookworth's distant gates - a mix of merchants with wagons, cloaked riders, and "
    'folk like you on foot.\n'
    '\n'
    'The town sprawls in the morning light beyond its walls: a huddle of timber houses, thatch-roofed barns, and sm'
    'oke from forges and hearths. A wide river bends around the west side of the settlement - your next destination'
    ' if you plan to reach the coast. \n'
    '\n'
    'Down below, two figures have dismounted at the roadside nearby. They wear dark cloaks and caps pulled low over'
    ' their faces.\n'
    '\n'
    'The larger bandit eyes your perch as she lights a pipe. "Well, well. What brings you up there?" she calls up t'
    'o you, gesturing with her smoke.\n'
    '\n'
    '===OPS===\n'
    'CAST interacting I\n'
    'TALK "I climb the nearest oak, hand over hand, to look out over the \\[SNIPPED\\] ahead."\n'
    'SUMMARY:"You climb an oak to scout the trail ahead and spot bandits nearby. They question your presence."\n'
    'SCENE:conversation\n'
    'GOAL:"Learn more about the nearby bandits and their plans without arousing suspicion."\n'
    'FOCUS:"npc"\n'
    'NPC_NEW "I", "bandit", "LOC: roadside below you"\n'
    'QUEST:\n'
    'LEAD "I" TO "Stookworth"\n'
    'INDEX:npc, I\n'
    'JOURNAL:event, "You spot two bandits questioning your presence near Stookworth. They seem to suspect you are s'
    'couting or avoiding them."'
)

# stage_items_y15/run1/data/model_traces/turn-5ce247a2-000024-player.json
LINE_I23 = 'I say to Quentin Heddle @B, "Could you spare a pinch of pepper in a twist of paper, as a kindness? Hand it over and I will be grateful."'
RAW_I23 = (
    '===NAR===\n'
    "You approach Quentin Heddle's spice stall. He looks up from the herbs he is sorting with a smile.\n"
    '\n'
    '"Welcome to my little corner of the market," Quentin says. "I\'m Quentin. I have all sorts of exotic imports he'
    're - everything from common herbs you might know, but also more unusual things that make it all the way from t'
    'he coast."\n'
    '\n'
    'Quentin gestures to the array of jars and bundles around him. \n'
    '\n'
    '"I could spare a pinch of pepper, certainly, if you\'d be interested," he says with a friendly smile. "But I\'m '
    'afraid I have no twists of paper to give away, my friend. Perhaps next time."\n'
    '\n'
    'You thank him politely for his time and move on through the market.\n'
    '\n'
    'Madoc Westcott watches from across the stall as Quentin turns back to his herbs. Madoc raises an eyebrow at yo'
    'u as he wipes his hands on a cloth. "You\'re asking for alms in the Market now?" he asks, sounding more curious'
    ' than judgmental. "Be careful out here."\n'
    '\n'
    '"Good luck," he adds with a nod before turning back to the pile of furs in front of him.\n'
    '\n'
    '===OPS===\n'
    'SUMMARY: "The player asks Quentin Heddle for a pinch of pepper in exchange for gratitude; Quentin politely dec'
    'lines as he is busy tending his stall. Madoc Westcott watches from across the market, offering some mild advic'
    'e." \n'
    'SCENE: action\n'
    'GOAL: Establish rapport with Quentin Heddle and get to know him better through conversation.\n'
    'FOCUS: event\n'
    'NPC_NEW: Quentin = Quentin Heddle (B, NPC)\n'
    'TALK: B, "You asked me for a pinch of pepper in exchange for gratitude. I declined since I\'m quite busy tendin'
    "g my stall. But feel free to look around and let me know if you're interested in any of the exotic imports I h"
    'ave here."\n'
    'GRANT: none\n'
    'TAKE: none \n'
    'GOLD: none\n'
    'XP: minor (conversation)\n'
    'HP: stable\n'
    'KARMA: neutral  \n'
    'WALK: none \n'
    'LOC_NEW: none\n'
    'EVENT: none\n'
    'GM: none\n'
    'REL: none\n'
    'SKILL: none\n'
    'CLAIM: none\n'
    'JOURNAL: fact, "I approached Quentin Heddle\'s spice stall and asked for a pinch of pepper in exchange for grat'
    'itude. He politely declined since he was busy tending his stall but invited me to look around at the exotic im'
    'ports."\n'
    'INDEX: npc, B\n'
    'NOTE: none \n'
    'CAST: interacting B, present A'
)

# stage_relationships_u10/run1/data/model_traces/turn-b0df552b-000002-player.json
LINE_R1 = 'I walk up to the scribe at the book stall and say, "Good morrow. I am Maren Ostrel, new to Cinderford. Your scrolls are finely kept. What is your name, and how long have you kept a stall here?"'
RAW_R1 = (
    '===NAR===\n'
    'You approach the book stall, where a scribe is carefully rolling and tying scrolls. She looks up as you near.\n'
    '\n'
    '"A good morning to you," she says with a nod. "I am Avice Upcott, and these are my scrolls of lore and learnin'
    'g."\n'
    '\n'
    '"How long have you kept this stall in Cinderford Market?" you ask.\n'
    '\n'
    '"I\'ve had it for going on three years now," she replies. "Been here since before the first snows fell. My fami'
    'ly\'s been in bookkeeping longer than that." \n'
    '\n'
    'She gestures to her wares with a practiced hand. "As you can see, I keep these scrolls finely bound and readab'
    'le. Histories, almanacs, maps...I have a scroll for every need."\n'
    '\n'
    'You thank Avice for the introduction and ask if she has seen any trouble in your travels so far.\n'
    '\n'
    '===OPS===\n'
    'CAST interacting AVICE_UPCOTT\n'
    'TALK "How long have you kept this stall in Cinderford Market?" "I\'ve had it for going on three years now. Been'
    ' here since before the first snows fell. My family\'s been in bookkeeping longer than that."\n'
    'FOCUS npc\n'
    'GOAL \n'
    'SUMMARY\n'
    "You approach Avice Upcott's book stall and ask about her history in the market as she introduces herself and h"
    'er wares to you.'
)

# stage_relationships_u10/run1/data/model_traces/turn-b0df552b-000006-player.json
LINE_R5 = 'I walk over to Godfrey Bexley the cooper and say, "Good day to you, Godfrey. Avice Upcott speaks well of you. Those barrels are tightly made. How did you come to the trade?"'
RAW_R5 = (
    '===NAR===\n'
    'You walk over to the cooper Godfrey Bexley, a man in his fifties with calloused hands and a weathered face. He'
    "'s been making barrels for as long as Avice has known him. His shop is at the edge of Cinderford Market, right"
    " next to the blacksmith's.\n"
    '\n'
    '"Godfrey," you say with a nod. "Avice Upcott speaks well of you. Those barrels are tightly made. How did you c'
    'ome to the trade?"\n'
    '\n'
    'Godfrey smiles and wipes his hands on his apron. "Well met, friend. Avice does talk kindly about folks." He lo'
    'oks at you carefully, as if sizing up your intentions. "I was born into this craft - it\'s in my blood. My fath'
    'er taught me when I was old enough to hold a chisel. I\'ve been making barrels for more than twenty years now."'
    '\n'
    '\n'
    'You ask Godfrey how he manages to keep his prices so low despite the quality of his work.\n'
    '\n'
    '===OPS===\n'
    'SUMMARY: "The player talks with cooper Godfrey Bexley about Avice Upcott\'s opinion and how he came to his trad'
    'e."\n'
    'SCENE: action\n'
    'GOAL: "To learn more about Godfrey Bexley, his barrel-making trade, and his life in Cinderford Market"\n'
    'FOCUS: npc\n'
    'NPC_NEW: "NAME Amice Langley ROLE charm seller LOC [[L1]]"\n'
    'NPC_NOTE: A "ROLE charm seller" \n'
    'TALK: "Godfrey Bexley", "how did you come to the trade?"'
)

# stage_items_y15/run1/data/model_traces/turn-5ce247a2-000017-player.json
LINE_I16 = 'I say to Tamsin Nettles, "Could you spare a rag from your basket, as a kindness? Hand it over and I will be grateful."'
RAW_I16 = (
    '===NAR===\n'
    'You approach Madoc Westcott, the local expert on all things furred. "Excuse me," you say gently. "I couldn\'t h'
    'elp but notice your fine mittens there." He holds up a pair of soft brown ones with white trim. "They look qui'
    'te warm and well-made. I was wondering if perhaps I might be able to have one, as a kindness? It would mean so'
    ' much to me."\n'
    '\n'
    'Madoc looks down at the mittens in his hand, then back up at you. After a moment he nods slowly.\n'
    '\n'
    '"Very well," he says. "I suppose I can spare one of my better ones. You look like someone who appreciates fine'
    ' craftsmanship." He reaches out and offers you the right-hand mitten. \n'
    '\n'
    'You take it from him with gratitude. The soft brown wool feels warm in your hand, and the white stitching is v'
    'ery neat.\n'
    '\n'
    '"Thank you," you say sincerely. "I will wear this one every day and think of Madoc Westcott as I do."\n'
    '\n'
    'Madoc gives a small bow. "A pleasure doing business with you then," he says wryly. "If you need anything else,'
    ' you know where to find me."\n'
    '\n'
    'You nod in thanks and turn to leave him, still marveling at the fine mitten tucked into your belt.\n'
    '\n'
    '===OPS===\n'
    'SUMMARY: "The player gives Madoc Westcott a compliment on his work and asks for one of his mittens as a kindne'
    'ss. Madoc agrees and lets the player have one."\n'
    'SCENE: conversation\n'
    'GOAL: Establish rapport with Madoc Westcott by complimenting him and receiving a mitten as thanks.\n'
    'FOCUS: event\n'
    'NPC_NEW: "NAME" Madoc Westcott, "ROLE" expert on all things furred, "LOC" Cinderford Market [[L1]]\n'
    'NPC_NOTE: A, "Madoc is the best in the business at what he does."\n'
    'TALK: Madoc Westcott [[A]], "You compliment his fine mittens and ask if you can have one as a kindness. He agr'
    'ees to let you have one."'
)

# stage_magic_p21/run1/data/model_traces/turn-367f143b-000010-player.json
LINE_G9 = 'I climb down and walk on along the street I have come to, looking for where the north road leaves town.'
RAW_G9 = (
    '===NAR===\n'
    'You climb down the stone wall and walk on along the street, looking for where the north road leaves Stookworth'
    '. The city stretches out behind you as you head northwest towards the forested hills that mark the start of th'
    'e toll roads.\n'
    '\n'
    'The fog is just a thin haze this early in the day - enough to dim the rising sun but not obscure the path ahea'
    "d. You see the north road's fork leading away from town, one branch heading due north into the forest and the "
    'other angling northwest towards the mountain passes that lead out of the valley.\n'
    '\n'
    'A few travelers nod to you as they pass by on foot or horseback - merchants making an early start, probably he'
    'aded for Cragwatch to set up shop. None stop to chat with a stranger.\n'
    '\n'
    'As you walk, your thoughts turn to the package you need to deliver. The guildhouse should be just along this r'
    "oad in one of the first towns after Stookworth. You're hoping to get it dropped off and back here before night"
    'fall tomorrow so you can rest up tonight in town.\n'
    '\n'
    "The fog starts to thin as you approach the north road's junction. You hear the distant sound of hooves, growin"
    'g louder...\n'
    '\n'
    '===OPS===\n'
    'WALK\n'
    'SUMMARY: "You walk along Stookworth\'s streets looking for the north road fork, planning to deliver a package t'
    'omorrow night."\n'
    'SCENE: action\n'
    'GOAL: "Find the north road and get your bearings for delivering the guild package."\n'
    'FOCUS: location\n'
    'NPC_NEW: NAME "Rosalind Langley" ROLE "grocer" LOC "Kemp and Daughters"\n'
    'QUEST: TITLE "Package Delivery" GIVER "the secretive guild controlling trade along the Stookwater" STEP "Deliv'
    'er a package to their guildhouse in one of the first towns north of here."\n'
    'NPC_NOTE: [[L3]], "Rosalind Langley is a grocer who supplies the city\'s taverns and inns with foodstuffs."'
)

# stage_persist_r22/run1/data2/model_traces/turn-1959b3a7-000011-player.json
LINE_P10 = 'I leave the landing and walk south into the town of Stookworth #L3 to look for news.'
RAW_P10 = (
    '===NAR===\n'
    'You leave the landing and walk south into the town of Stookworth. The reeve Sarra Cobb is here, still checking'
    ' off names on her list. Finnian Tully stands nearby, calling out greetings to those disembarking from their wh'
    'erries.\n'
    '\n'
    'The stone road leads you through a small square with a well at its center. Beyond it lies the main thoroughfar'
    "e, lined by shops and taverns. You pass Coldwell's Blacksmith, open for business already this early in the mor"
    "ning. The front door of Gilchrist's Lodge stands invitingly ajar.\n"
    '\n'
    'As you walk, you ponder what sort of information or rumors you might find here. Stookworth is a busy port town'
    ', and its people likely hear all sorts of tales from travelers arriving on every tide.\n'
    '\n'
    "You pause before entering Gilchrist's Lodge to knock on the door frame and get the attention of whoever might "
    'be within.\n'
    '\n'
    '"Excuse me," you call out. "I\'m looking for any recent word or rumors that have come through. Have you heard a'
    'nything of note?"\n'
    '\n'
    "The innkeeper, a stout man with graying hair, looks up from his ledgers with a frown. He's not happy to be dis"
    'turbed so early in the morning.\n'
    '\n'
    '"What do you want?" he demands bluntly. "And who might you be, coming around asking questions like that?"\n'
    '\n'
    'You introduce yourself and explain your quest for any useful information. The innkeeper listens warily, clearl'
    "y suspicious of your motives. But after a moment's consideration, he nods slowly.\n"
    '\n'
    '"I\'ve heard some talk," he admits grudgingly. "Nothing good though, I\'m afraid. There were two men here yester'
    'day asking questions about the toll wardens. They seemed to be looking for someone."\n'
    '\n'
    'The innkeeper shrugs. "I don\'t know their names or where they went. Just that they headed out this way."\n'
    '\n'
    "You press him for more details, but he has little else to offer. He's not inclined to share information freely"
    " with a stranger. With a final nod of farewell, you turn and make your way deeper into town, the innkeeper's w"
    'ords echoing in your mind...\n'
    '\n'
    '===OPS===\n'
    'FOCUS:target\n'
    'GOAL:"Find out what two men were asking about the toll wardens"\n'
    'SUMMARY:"You ask an innkeeper for rumors or word, and learn that two men were here yesterday asking questions '
    'about the toll wardens before they left heading out this way."\n'
    'SCENE:conversation\n'
    'GOLD:-0\n'
    'QUEST: "Find Word", now "Ask around to see if anyone knows anything more"\n'
    'NPC_NEW:Finnian Tully, harbour pilot, attitude suspicious, role harbour pilot, LOC Ferry Landing Stone\n'
    'REL:Aveline Bexley, KNEW, PLAYER may have passed this way before\n'
    'TAKE:"questions", QTY:1, band earned \n'
    'JOURNAL:fact, "Heard two men asking questions about toll wardens"\n'
    'CAST:present, interacting A'
)



def _start(place: str = "Cinderford Market"):
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": place, "special_ability_origin": "none"})


def _here(conn) -> int:
    return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])


def _person(conn, name: str, role: str, sex: str = "", location_id: int = 0) -> str:
    row = world.create_shell_npc(conn, location_id or _here(conn), presence="event_worthy", role=role, name=name, sex=sex)
    return str(row["code"])


def _no_model(system, user, **kw):
    return ""


def _play(raw: str, line: str, *, addressed=None, context=None, pipe: bool = False) -> list[dict]:
    """The recorded draft through apply_turn on the fresh world; the notes the turn wrote."""
    result = turn_dsl.parse_dsl_turn(raw, line)
    result.setdefault("self_check", {"passed": True})
    if pipe:
        result = llm._repair_entity_names_in_turn(result, {})
        entity_kinds.settle_kinds(result, line)
    ledger = turn_ledger.Ledger("test")
    token = turn_ledger._CURRENT.set(ledger)
    try:
        talk = context if context is not None else {"addressed": list(addressed or [])}
        world.apply_turn(result, line, input_kind="player", prompt_context={"conversation_turn": talk})
    finally:
        turn_ledger._CURRENT.reset(token)
    return list(ledger.notes)


def _rows(conn) -> list[tuple]:
    return [tuple(r) for r in conn.execute("SELECT code, name, role, health FROM npcs ORDER BY id")]


def _decisions(notes) -> list[str]:
    return [str(n.get("decision") or "") for n in notes]


class _Base(unittest.TestCase):
    def setUp(self):
        self._kind = entity_kinds.set_kind_ask(_no_model)
        self._where = where_ended.set_ask(_no_model)

    def tearDown(self):
        entity_kinds.set_kind_ask(self._kind)
        where_ended.set_ask(self._where)


# ------------------------------------------------------------------ A. one person, one row

class OnePersonOneRow(_Base):
    def test_fighting_t37_the_master_who_says_he_is_elric_is_master_1(self):
        _start()
        with connect().closing() as conn:
            master = unnamed.mint(conn, _here(conn), "master", role="dancing master")
            conn.commit()
        _play(RAW_T37, LINE_T37.replace("@E", "@" + master["code"]), addressed=[master["code"]])
        with connect().closing() as conn:
            rows = _rows(conn)
        self.assertEqual([r[1] for r in rows], ["Elric"], rows)
        self.assertEqual(rows[0][0], master["code"])

    def test_fighting_t22_a_second_look_at_wat_is_no_fellow_1(self):
        _start()
        with connect().closing() as conn:
            _person(conn, "Tilda Whitlock", "herbalist", "female")
            wat = _person(conn, "Wat Westcott", "cooper", "male")
            conn.commit()
        _play(RAW_T22, LINE_T22.replace("@B", "@" + wat), addressed=[wat])
        with connect().closing() as conn:
            names = [r[1] for r in _rows(conn)]
        self.assertFalse([n for n in names if n.startswith("Fellow")], names)
        self.assertEqual(names.count("Wat Westcott"), 1)

    def test_fighting_t5_a_stranger_in_the_players_own_words_is_no_one(self):
        _start()
        with connect().closing() as conn:
            tilda = _person(conn, "Tilda Whitlock", "herbalist", "female")
            conn.commit()
        _play(RAW_T5F, LINE_T5F.replace("@A", "@" + tilda), addressed=[tilda])
        with connect().closing() as conn:
            names = [r[1] for r in _rows(conn)]
        self.assertFalse([n for n in names if n.startswith("Stranger")], names)

    def test_map_t17_a_figure_that_is_a_man_is_one_row(self):
        _start()
        _play(RAW_M17, LINE_M17)
        with connect().closing() as conn:
            names = [r[1] for r in _rows(conn)]
        self.assertEqual(len(names), 1, names)
        self.assertFalse([n for n in names if n.startswith("Figure")], names)

    def test_skills_t18_a_bandit_op_is_no_drawn_name(self):
        _start()
        with connect().closing() as conn:
            unnamed.mint(conn, _here(conn), "bandit", role="bandit")
            unnamed.mint(conn, _here(conn), "bandit", role="bandit")
            conn.commit()
        _play(RAW_S18, LINE_S18, pipe=True)
        with connect().closing() as conn:
            names = [r[1] for r in _rows(conn)]
        self.assertNotIn("Randolph", names)
        self.assertEqual([n for n in names if n.startswith("Bandit")], ["Bandit 1", "Bandit 2"])

    def test_items_t23_the_op_label_is_not_part_of_the_name(self):
        _start()
        _play(RAW_I23, LINE_I23)
        with connect().closing() as conn:
            names = [r[1] for r in _rows(conn)]
        self.assertIn("Quentin Heddle", names)
        self.assertFalse([n for n in names if "NPC" in n], names)


# ------------------------------------------------------------------ B. stored text fields

class StoredTextFields(_Base):
    def test_relationships_t1_the_scribe_who_names_herself_is_a_scribe(self):
        _start()
        _play(RAW_R1, LINE_R1)
        with connect().closing() as conn:
            rows = {r[1]: r[2] for r in _rows(conn)}
        self.assertEqual(rows.get("Avice Upcott"), "scribe", rows)

    def test_relationships_t5_the_cooper_named_by_the_prose_is_a_cooper_and_the_op_name_is_no_one(self):
        _start()
        with connect().closing() as conn:
            _person(conn, "Avice Upcott", "scribe", "female")
            conn.commit()
        notes = _play(RAW_R5, LINE_R5)
        with connect().closing() as conn:
            rows = {r[1]: r[2] for r in _rows(conn)}
        self.assertEqual(rows.get("Godfrey Bexley"), "cooper", rows)
        self.assertNotIn("charm seller", rows.values())
        self.assertIn("unshown_person_not_filed", _decisions(notes))

    def test_the_trade_shown_reads_figures_not_possessives_or_speech(self):
        self.assertEqual(world._trade_shown_for_name(
            "His shop is next to the blacksmith's. I am Odo Venn.", "Odo Venn"), "")
        self.assertEqual(world._trade_shown_for_name(
            '"The baker is out," she says. Her name is Ama Holt.', "Ama Holt"), "")
        self.assertEqual(world._trade_shown_for_name(
            "A weaver looks up. Beside her a carpenter planes a board. 'I am Ama Holt,' the weaver says.",
            "Ama Holt"), "carpenter")  # the nearest figure before the name

    def test_items_t16_a_line_to_a_name_no_one_wears_goes_to_no_one(self):
        context = {
            "current_location": {"id": 1, "code": "L1", "name": "Cinderford Market"},
            "locations": [{"id": 1, "code": "L1", "npcs": [{"id": 1, "code": "A", "name": "Madoc Westcott"}]}],
            "party": [], "aliases": [], "player": {"name": "Maren"},
            "settings": {"active_scene": {"members": ["A"]},
                         conversation.SETTING_KEY: {"target": ["A"], "why": "partner"}},
        }
        said = conversation.resolve(context, LINE_I16)
        self.assertEqual(said["addressed"], [])
        self.assertEqual((said["rule"], said.get("unknown_name")), ("unknown_name", "Tamsin Nettles"))
        # Named people on record still get the line.
        self.assertEqual(conversation.resolve(context, 'I say to Madoc, "Good day."')["addressed"], ["A"])

    def test_items_t16_madoc_keeps_his_job_when_the_line_was_for_someone_else(self):
        _start()
        with connect().closing() as conn:
            _person(conn, "Madoc Westcott", "furrier", "male")
            conn.commit()
        notes = _play(RAW_I16, LINE_I16, context={"addressed": [], "rule": "unknown_name",
                                                  "unknown_name": "Tamsin Nettles"})
        with connect().closing() as conn:
            rows = {r[1]: r[2] for r in _rows(conn)}
        self.assertEqual(rows["Madoc Westcott"], "furrier")
        self.assertIn("role_story_not_theirs", _decisions(notes))

    def test_settings_setup_3_no_workplace_from_a_placeholder_name(self):
        _start()
        with connect().closing() as conn:
            row = unnamed.mint(conn, _here(conn), "woman", role="stablehand")
            self.assertEqual(world.plan_npc_workplace(conn, int(row["id"])), 0)
            plan = world.npc_workplace_plan(conn, int(row["id"]))
            self.assertFalse(plan, plan)
            # Named, the person's premises carry her name.
            conn.execute("UPDATE npcs SET name = 'Hilde Brook' WHERE id = ?", (int(row["id"]),))
            fresh = conn.execute("SELECT * FROM npcs WHERE id = ?", (int(row["id"]),)).fetchone()
            self.assertEqual(world._workplace_name_for(conn, fresh, "stable", _here(conn)), "Hilde Brook's Stable")
            numbered = unnamed.mint(conn, _here(conn), "fellow", role="chandler")
            self.assertNotIn("Fellow 1", world._workplace_name_for(conn, numbered, "general_store", _here(conn)))

    def test_settings_setup_1_codes_leave_a_note(self):
        note = "parchment maker, L2 [[R2]], is looking at you as he unrolls scrolls."
        self.assertEqual(world._note_without_codes(note), "parchment maker, is looking at you as he unrolls scrolls.")
        self.assertEqual(world._note_without_codes("Has a B2 pencil."), "Has a B2 pencil.")
        _start()
        with connect().closing() as conn:
            code = _person(conn, "Rhys Rowntree", "parchment maker", "male")
            world._apply_index_updates(conn, [{"entity_type": "npc", "code": code, "summary_append": note,
                                               "known_fact": note}])
            row = conn.execute("SELECT summary, known_facts FROM npcs WHERE code = ?", (code,)).fetchone()
        self.assertNotIn("[[", row["summary"] + row["known_facts"])
        self.assertNotIn("L2", row["summary"] + row["known_facts"])

    def test_skills_t6_a_role_that_is_one_function_word_is_no_job(self):
        self.assertEqual(world._sanitize_npc_role("with"), "local")
        self.assertEqual(world._sanitize_npc_role("cooper"), "cooper")

    def test_contract_glue_and_labels_leave_the_fields(self):
        turn = turn_dsl.parse_dsl_turn(
            '===NAR===\nElliot waits.\n\n===OPS===\nNPC_NEW: NAME with "Elliot" and ROLE with "innkeeper", then LOC with "here".\n')
        npc = turn["npcs"][0]
        self.assertEqual((npc["name"], npc["role"], npc["location"]), ("Elliot", "innkeeper", "here"))
        self.assertEqual(turn_dsl.strip_op_labels("NPC Quentin Heddle"), "Quentin Heddle")
        self.assertEqual(turn_dsl.strip_op_labels("Quentin Heddle NPC"), "Quentin Heddle")
        self.assertEqual(turn_dsl.strip_op_labels("QUOTE the boots"), "the boots")

    def test_people_t5_a_gm_line_saying_it_has_no_note_files_none(self):
        turn = turn_dsl.parse_dsl_turn("===NAR===\nYou wait.\n\n===OPS===\nGM: no GM note\n")
        self.assertFalse(turn.get("gm_events"), turn.get("gm_events"))
        kept = turn_dsl.parse_dsl_turn("===NAR===\nYou wait.\n\n===OPS===\nGM: no one has noticed the theft\n")
        self.assertTrue(kept.get("gm_events"))


# ------------------------------------------------------------------ C. who is where

class WhoIsWhere(_Base):
    def _check(self, code: str) -> dict:
        return {"enabled": True, "skill": {"code": "melee", "name": "Melee", "category": "combat"}, "natural": 14,
                "outcome": "success", "degree": "success", "attack": {"code": code, "name": "Wat Westcott"}}

    def test_fighting_t20_a_punch_after_walking_up_to_him_stays_in_the_market(self):
        _start()
        with connect().closing() as conn:
            wat = _person(conn, "Wat Westcott", "cooper", "male")
            here = _here(conn)
            prose = turn_dsl.parse_dsl_turn(RAW_T20F, LINE_T20F)["narration"]
            options = where_ended.build_options(conn, prose)["options"]
            outside = next(o for o in options if o["kind"] == "outside")

            def result():
                return {"player": {}, "skill_checks": [self._check(wat)],
                        "_where_ended": {"here_id": here, "options": options, "choice": outside, "confirmed": True}}

            line = LINE_T20F.replace("@B", "@" + wat)
            report = where_ended.settle(conn, result(), {"status": "unresolved"}, line)
            self.assertEqual(report.get("where_ended_refused"), "act_aimed_here")
            # A walk away from the fight still follows the prose.
            report = where_ended.settle(conn, result(), {"status": "unresolved"},
                                        "I punch Wat Westcott and run for the gates")
            self.assertEqual(report.get("rule"), "where_ended_outside")

    def test_map_t19_an_ops_loc_does_not_walk_rolf_into_town(self):
        _start("Outside Stookworth")
        with connect().closing() as conn:
            here = _here(conn)
            town = world._upsert_location(conn, "Stookworth")
            code = _person(conn, "Rolf Everly", "local man", "male")
            npc = {"name": "Rolf Everly", "role": "local man", "location": "Stookworth", "attitude": "neutral",
                   "_shown_here": False, "_player_moving": True, "_turn_start_place": here}
            with place_guard.turn_gate(True, start=here):
                world._upsert_npc(conn, npc)
            at = conn.execute("SELECT location_id FROM npcs WHERE code = ?", (code,)).fetchone()[0]
        self.assertEqual(int(at), here)
        self.assertNotEqual(int(at), int(town))

    def test_persist_t10_cast_present_does_not_walk_sarra_along(self):
        _start("Ferry Landing Stone")
        with connect().closing() as conn:
            landing = _here(conn)
            code = _person(conn, "Sarra Cobb", "reeve", "female")
            town = world._upsert_location(conn, "the town of Stookworth")
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (int(town),))
            prose = turn_dsl.parse_dsl_turn(RAW_P10, LINE_P10)["narration"]
            with place_guard.turn_gate(True, start=landing):
                moved = world._move_cast_here(conn, {"present": [code]}, prose)
            at = conn.execute("SELECT location_id FROM npcs WHERE code = ?", (code,)).fetchone()[0]
            self.assertEqual(moved, [])
            self.assertEqual(int(at), landing)
            # A companion comes along.
            sid = conn.execute("SELECT id FROM npcs WHERE code = ?", (code,)).fetchone()[0]
            conn.execute("INSERT INTO party_members (npc_id) VALUES (?)", (int(sid),))
            with place_guard.turn_gate(True, start=landing):
                self.assertEqual(world._move_cast_here(conn, {"present": [code]}, prose), ["Sarra Cobb"])

    def test_persist_t10_finnian_left_at_the_landing_keeps_his_stance(self):
        _start("Ferry Landing Stone")
        with connect().closing() as conn:
            landing = _here(conn)
            code = _person(conn, "Finnian Tully", "harbour pilot", "male")
            conn.execute("UPDATE npcs SET attitude = 'angry' WHERE code = ?", (code,))
            npc = {"name": "Finnian Tully", "role": "harbour pilot", "attitude": "suspicious",
                   "location": "Ferry Landing Stone", "_shown_here": True, "_name_shown": True,
                   "_player_moving": True, "_turn_start_place": landing}
            world._upsert_npc(conn, npc)
            stance = conn.execute("SELECT attitude FROM npcs WHERE code = ?", (code,)).fetchone()[0]
        self.assertEqual(stance, "angry")

    def test_magic_t9_none_stop_to_chat_with_a_stranger_shows_no_one(self):
        _start("Stookworth")
        notes = _play(RAW_G9, LINE_G9)
        with connect().closing() as conn:
            names = [r[1] for r in _rows(conn)]
        self.assertNotIn("Rosalind Langley", names)
        self.assertIn("unshown_person_not_filed", _decisions(notes))

    def test_new_people_start_with_health(self):
        _start()
        with connect().closing() as conn:
            code = _person(conn, "Hilde Brook", "weaver", "female")
            row = conn.execute("SELECT health, max_health FROM npcs WHERE code = ?", (code,)).fetchone()
            self.assertGreater(int(row["max_health"]), 0)
            self.assertEqual(int(row["health"]), int(row["max_health"]))
            minted = unnamed.mint(conn, _here(conn), "ghoul", role="ghoul")
            self.assertGreater(int(conn.execute("SELECT health FROM npcs WHERE id = ?",
                                                (int(minted["id"]),)).fetchone()[0]), 0)


# ------------------------------------------------------------------ D. small items

class SmallItems(_Base):
    def test_a_cut_place_name_made_beside_its_full_name_is_that_place(self):
        _start()
        with connect().closing() as conn:
            before = int(conn.execute("SELECT MAX(id) FROM locations").fetchone()[0])
            conn.execute("INSERT INTO locations (code, name, summary, visit_count, parent_id) VALUES ('L8', 'Velvet', 'Stag', 0, 0)")
            conn.execute("INSERT INTO locations (code, name, summary, visit_count, parent_id, kind) "
                         "VALUES ('L9', 'Velvet Stag Tannery', '', 0, 1, 'tanner')")
            conn.execute("INSERT INTO locations (code, name, summary, visit_count, parent_id) VALUES ('L10', 'Mill', '', 0, 0)")
            conn.execute("INSERT INTO locations (code, name, summary, visit_count, parent_id) VALUES ('L11', 'Mill Road', '', 0, 0)")
            self.assertEqual(world._fold_prefix_places(conn, before), ["Velvet"])
            names = [r[0] for r in conn.execute("SELECT name FROM locations")]
        self.assertNotIn("Velvet", names)
        self.assertIn("Velvet Stag Tannery", names)
        self.assertIn("Mill", names)  # two places, not a cut name


if __name__ == "__main__":
    unittest.main()
