
## T1 (23.49s, 0 calls)
  > I ask the gate guard who runs the salvage board and whether there is any work today.
  at Rustwater | gold 12 | hp 20 | energy 16 | +5 min
  new rows: {"npcs": {"rows": ["#1 Glen"], "writes": [10, 39]}, "quests": {"rows": ["#1 Scout and pack"], "writes": [34, 35, 36]}, "quest_steps": {"rows": ["#1 scout and pack"], "writes": [37]}}
  die check:persuasion check success 1d20=16
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "The gate guard is obligated to provide basic information to those seeking work."}
  · {"decision": "offer_names_no_task", "title": "work", "line": "I could use some work,"}
  · {"decision": "kind_unread", "name": "Glen", "why": "op_person", "reply": "A place."}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "placed_in_scene", "name": "Glen", "unknown_place": "Rustwater [[L1]]", "place": "L1"}
  · {"decision": "figure_is_one_here", "kind": "guard", "names": ["Glen"]}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "pencilled_in", "names": ["Glen"]}
  prose end: clear-out," he says, leaning in closer. "You're gonna have to deal with some raiders who've been picking off our scavengers. Take a wrong turn and you might end up dead." She nods. "I can handle myself." She reaches for the clipboard, scanning the jobs listed.

## T2 (12.57s, 0 calls)
  > I tell @A I'll take a look, and ask where I can find Marcus the foreman.
  at Rustwater | gold 12 | hp 20 | energy 16 | +5 min
  die check:persuasion check critical_success 1d20=20
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Glen", "why": "A few people might be reluctant to get involved in a situation they don't fully understand, bu
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "sketch_confirmed", "name": "Glen", "evidence": "ops"}
  prose end: ight be in Rustwater [[L1]]. Glen [[A]] nods slowly. "A lot of risks out here. But good pay if you live long enough. Marcus is the one to speak with about jobs - foreman of our salvage operations. If anyone can use a new runner, it'll be him. Gate's that way."

## T3 (14.27s, 0 calls)
  > I head for the market to find Marcus the foreman.
  at Rustwater | gold 12 | hp 20 | energy 16 | +6 min
  new rows: {"quests": {"rows": ["#2 Scavenge for junk to resell"], "writes": [32, 33, 34]}, "quest_steps": {"rows": ["#2 scavenger work"], "writes": [35]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "quote_said_by_a_person", "quote": "Ah, another scavenger looking for work,"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: e early morning light filters through the patched tarp that serves as walls and ceiling. You approach and fall in step beside him, ready to see what jobs he has available today. The bustling sounds of the awakening market fill your ears as you walk towards it.

## T4 (20.07s, 0 calls)
  > I greet Marcus and ask what jobs he has open, and what they pay.
  at Rustwater | gold 12 | hp 20 | energy 16 | +5 min
  die check:persuasion check success 1d20=18
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Glen", "why": "The gate guard is used to people asking about jobs, so most are willing to at least discuss it
  · {"decision": "speech_said_before_dropped", "lines": ["\"A lot of risks out here. But good pay if you live long enough.\""]}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes"}
  prose end: ou're serious..." He steps aside, gesturing down the dirt track leading away from the gate and into the rust-colored hills beyond. "Best of luck." His eyes follow you as you start down the path towards Marco, the dust swirling around your boots with each step.

## T5 (11.74s, 0 calls)
  > I stop and tell Marco I am Juno, a runner for the Ledger, and ask him straight what work he has.
  at Rustwater | gold 12 | hp 20 | energy 16 | +5 min
  die check:persuasion check partial 1d20=9
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Glen", "why": "A few gate guards might question a runner from the Ledger, but most will accept the request wi
  · {"decision": "quote_said_by_a_person", "quote": "Salvage runner, huh? There's always demand for fresh blood in this line of busin"}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: ns." "Payment's on the ledger, of course," Marco warns. "But if you stay out of trouble and keep your nose clean... I might have some other opportunities for you down the line. If you prove yourself." He watches you closely, waiting to see what you'll do next.

## T6 (14.52s, 0 calls)
  > I walk down the dirt road to the Ledger offices to see about my 200 cap debt.
  at Rustwater | gold 12 | hp 20 | energy 16 | +6 min
  new rows: {"quests": {"rows": ["#3 Settle Debt or Lose Permit"], "writes": [34, 35, 36]}, "quest_steps": {"rows": ["#3 Pay the debt collector 200 caps or lose your salvage permit"], "writes": [37]}}
  die skill:Deception skill_gain huge 1d3+1=4
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "band_money_voided", "model": -200, "why": "no sum stated in the line or the prose; the die does not size money"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: man with an expensive coat and a pistol at his belt. He looks you up and down and frowns slightly. "Debt collector's fee," he says coldly. "200 cap debt. Pay it or lose your salvage permit." You feel the permit in your pocket, earned last run but still unpaid.

## T7 (12.27s, 0 calls)
  > I tell him I only have 12 caps right now, and offer him 10 caps toward the debt.
  at Rustwater | gold 12 -> 11 | hp 20 | energy 16 | +6 min
  new rows: {"gm_events": {"rows": ["#1 Local pressure builds quietly: supply, suspicion, or opportunity moves without the player present."], "writes": [23]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "speech_said_before_dropped", "lines": ["He says \"If you're half as good at running your mouth as you are at scavenging, you might survive out here.\""]}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "gain_op_on_an_offer_dropped", "stated": 10, "offer": 1}
  · {"decision": "take_of_unowned_read_as_gain", "item": "debt", "quantity": 10}
  · {"decision": "refused", "item": {"name": "debt", "tokens": ["debt"], "outcome": null, "taken_unasked": false}}
  · {"decision": "settled", "detail": {"source": "offer_accepted", "gold_delta": -1, "offer": 1, "model": null, "money_delta": -10}}
  · {"decision": "figure_is_known_person", "hint": "a guard"}
  · {"decision": "figure_is_one_here", "kind": "guard", "names": ["Glen"]}
  prose end: ]. He's a guard who seems to know you. You tell him you only have 12 bottle-caps and offer him 10 towards clearing your debt. He takes the 10 cap payment and pockets them with a smirk. "Alright then," he says. "You're still short 40, but I'll let you through."

## T8 (13.44s, 0 calls)
  > I ask Glen @A if the debt is now 190 and who I should see about the rest.
  at Rustwater | gold 11 | hp 20 | energy 16 | +20 min
  new rows: {"locations": {"rows": ["#2 Lucky Comet Garage"], "writes": [13, 14]}}
  die check:persuasion check success 1d20=19
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Glen", "why": "The gate guard might have some information about the debt, but likely refers the player to spe
  · {"decision": "speech_said_before_dropped", "lines": ["\"If you're half as good at running your mouth as you are at scavenging, you might survive out here.\""]}
  · {"decision": "offer_names_no_task", "title": "Explain Debt Status", "line": "Alright then, Your debt here is currently 190 bottle cap credits, To get it down to zero, you'll need to see the receptionist at the Lucky Come
  · {"decision": "name_is_a_person", "name": "Daniela Pereira", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "band_money_voided", "model": -40, "why": "no sum stated in the line or the prose; the die does not size money"}
  prose end:  you'll need to see the receptionist at the Lucky Comet Garage up the street and pay off what you owe there first." He points northeast with a worn boot. "The laundromat attendant can take your dirty clothes for bottle cap credits too if you're short on cash."

## T9 (12.2s, 0 calls)
  > I head to #L2 to find the receptionist.
  at Rustwater -> Lucky Comet Garage | gold 11 | hp 20 | energy 16 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "place_bound_by_reference", "code": "L2", "place": "Lucky Comet Garage", "words": "Lucky Comet Garage"}
  · {"decision": "player_code_travel", "code": "L2", "destination": "Lucky Comet Garage", "replaced": ""}
  · {"decision": "where_ended_disagrees", "status": "repaired", "rule": "player_code", "answer": "still in Rustwater", "destination": "Lucky Comet Garage"}
  prose end:  The Lucky Comet Garage receptionist doesn't start until 10:00." He frowns slightly. "Well, good luck with that. But let me ask - you wouldn't be interested in helping out around here, would you? We're always looking for extra hands to sort through the scrap."

## T10 (12.53s, 0 calls)
  > I look around the garage and ask for the receptionist.
  at Lucky Comet Garage | gold 11 | hp 20 | energy 16 | +5 min
  die check:persuasion check success 1d20=16
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "", "person": "", "why": "The player is simply asking a question, not making a request. Most people would be willing to answer a que
  · {"decision": "speech_said_before_dropped", "lines": ["\"Heading out already this early? The Lucky Comet receptionist doesn't start until 10:00.\""]}
  · {"decision": "name_is_a_person", "name": "Adrian Kelly", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "voice", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Lucky Comet Garage", "status": "not_travel"}
  · {"decision": "figure_referred_back_none_here", "kind": "man"}
  prose end: ]], the man who was talking earlier, sauntering over. He's in his late 50s with a grizzled beard and wearing grease-stained coveralls. His eyes crinkle with amusement as he approaches. "Ahh, you must be our early bird," he says with a smirk, crossing his arms.

## T11 (12.12s, 0 calls)
  > I search the pile of rusted scrap by the workbench for anything useful.
  at Lucky Comet Garage | gold 11 | hp 20 | energy 15 | +15 min
  die check:perception check critical_success 1d20=20
  · {"decision": "name_is_a_person", "name": "Kenji Lindqvist", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "radio", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Lucky Comet Garage", "status": "not_travel"}
  prose end: You search the pile of rusted scrap by the workbench for anything useful. The metal is old, but among it you find a small pre-war radio. It's dusty and caked with grime, but seems to still have power.

## T12 (14.45s, 0 calls)
  > I pick up the radio and use Live Wire Sense on it with my multimeter.
  at Lucky Comet Garage | gold 11 | hp 20 | energy 13 | +6 min
  · {"decision": "name_is_a_person", "name": "Beth Hughes", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Lucky Comet Garage", "status": "not_travel"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "radio", "quantity": 1}
  · {"decision": "refused", "item": {"name": "radio", "tokens": ["radio"], "outcome": "loss", "taken_unasked": false}}
  prose end: s of scattered tools and half-repaired machines. Rustwater [[L1]]'s gritty air hangs heavy inside the space, carrying the scent of burnt oil and metal shavings. You set the dead radio down and turn back to the pile of salvaged parts waiting for your attention.

## T13 (10.48s, 0 calls)
  > I look for the receptionist's desk and wait until she opens at ten.
  at Lucky Comet Garage | gold 11 | hp 20 | energy 13 | +15 min
  die check:perception check failure 1d20=4
  · {"decision": "name_is_a_person", "name": "Kenji Weber", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Lucky Comet Garage", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "engine_clock", "count": 1}
  prose end: its warmth. Every so often, another gust sends a chill through the room, reminding you that time is passing. Your eyes flick to the clock on the wall. The receptionist will arrive soon and your shift begins at ten. For now, there's nothing left to do but wait.

## T14 (10.71s, 0 calls)
  > !wait 20 wait
  at Lucky Comet Garage | gold 11 | hp 20 | energy 14 | +20 min
  · {"decision": "text_note_dropped", "lines": ["[600 characters]"]}
  · {"decision": "wait_turn_not_read", "gate_reason": "marks"}
  · {"decision": "name_is_a_person", "name": "Jade Santos", "by": "ask", "why": "op_person"}
  · {"decision": "wait_turn_offer_dropped", "new": [], "marks": ["Scout and pack"]}
  prose end: er. Will you: - Accept a job scouting and packing cargo? - Try scavenging for junk to resell? - Settle an old gambling loss by taking delivery jobs? Your choices are displayed as button options below. Click one or type in the blank space to make your decision.

## T15 (15.91s, 0 calls)
  > It is past ten. I knock on the receptionist's door and ask her about my 200 cap debt.
  at Lucky Comet Garage | gold 11 | hp 20 | energy 14 | +5 min
  new rows: {"gm_events": {"rows": ["#2 Rumors thicken away from the player; loyalties may shift before the next meeting."], "writes": [20]}}
  die check:persuasion check failure 1d20=3
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "Most receptionists would help with a simple payment question, even late at night."}
  · {"decision": "where_ended_not_confirmed", "answer": "in Rustwater, outside Lucky Comet Garage", "confirm": "Yes"}
  · {"decision": "unshown_known_person_stays", "name": "Glen", "place": "L1"}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: What about your debt?" You explain that you've been waiting for payment since yesterday morning now. The receptionist sighs and opens the door wider, gesturing for you to come in. "I suppose this has gone on long enough," she says. "Come on back to my office."

## T16 (9.58s, 0 calls)
  > I follow her into the office and put 5 caps on her desk toward the debt.
  at Lucky Comet Garage | gold 11 | hp 20 | energy 14 | +6 min
  new rows: {"npcs": {"rows": ["#2 Tessa"], "writes": [10, 14, 32, 33]}}
  · {"decision": "quote_said_by_a_person", "quote": "You've got 150 caps in debt,"}
  · {"decision": "where_ended_not_confirmed", "answer": "in Rustwater, outside Lucky Comet Garage", "confirm": "Yes, you are"}
  · {"decision": "player_paid_outright", "amount": 0.5, "line": "I follow her into the office and put 5 caps on her desk toward the debt."}
  · {"decision": "loss_not_shown", "gold_delta": -0.5, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "player_paid", "gold_delta": 0, "offer": 0.5, "model": null, "money_delta": 0, "stated_delta": -0.5, "changed_by": "loss_not_shown"}}
  · {"decision": "travel_unresolved", "note": "Followed her with no place named; the player stayed in Lucky Comet Garage."}
  · {"decision": "pencilled_in", "names": ["Tessa"]}
  · {"decision": "sketch_identity_asked", "name": "Tessa", "asked": ["A"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Tessa", "evidence": "locations.keeper_npc_id"}
  prose end: s for you to take a seat at the threadbare desk. A stained ceiling fan spins slowly overhead. "You've got 150 caps in debt," she says, tapping an index card on the desk. "Or I'll have your salvage permit revoked." She picks them up and pockets them with a nod.

## T17 (10.49s, 0 calls)
  > I ask Tessa @B whether she has any salvage work, and say I'll take a job if the pay is fair.
  at Lucky Comet Garage | gold 11 | hp 20 | energy 14 | +5 min
  die check:persuasion check success 1d20=15
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Tessa", "why": "Most mechanics are happy to take on salvage work when they can get it."}
  · {"decision": "stays_as_shown", "place": "Lucky Comet Garage", "status": "not_travel"}
  prose end: nds. "Heya," she greets you without looking up from her work. "Salvage job?" you ask hopefully, glancing around at the scattered parts and tools. Tessa [[B]] surveys you with a critical eye. "I might have somethin'." She lowers her voice. "If the pay is fair."

## T18 (17.02s, 0 calls)
  > Tessa, I'll take the scouting job. How many caps does it pay, and what do I have to bring back?
  at Lucky Comet Garage | gold 11 | hp 20 | energy 15 | +6 min
  new rows: {"quests": {"rows": ["#4 scouting gig"], "writes": [30, 31, 32, 36]}, "quest_steps": {"rows": ["#4 We're paying 200 caps for it - not too shabby for a day's work out in the flats."], "writes": [33]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes"}
  · {"decision": "pay_owed", "quest": "Q4", "gold": 200, "giver": "Tessa", "promised": "200 caps"}
  · {"decision": "taken_on_offer", "quest": "Q4", "title": "scouting gig"}
  prose end: Tessa [[B]] looks up from her tools. "Ah, I was hoping you'd be interested in that scouting gig. We're paying 200 caps for it - not too shabby for a day's work out in the flats." "Good pay," you say.

## T19 (19.64s, 0 calls)
  > Tessa, where do I scout and what exactly am I looking for? I'll head out as soon as you tell me.
  at Lucky Comet Garage | gold 11 | hp 20 | energy 15 | +6 min
  new rows: {"events": {"rows": ["#1 Scout"], "writes": [13]}, "gm_events": {"rows": ["#3 Juno successfully completes the scouting job and returns with salvage."], "writes": [14]}}
  die skill:all skill_gain small 1=1
  die check:perception check failure 1d20=5
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "name_is_a_person", "name": "Kenji Wong", "by": "ask", "why": "op_person"}
  · {"decision": "band_label_not_an_item", "item": "small", "label": "small"}
  prose end: h her grease-stained finger. "Scout 'em out and pack up anything salvageable. I need you to be careful - don't get yourself killed out there." She hands over a small radio transmitter. "Take this. You check in when you're done, or if you run into any trouble."

## T20 (11.1s, 0 calls)
  > I leave the garage and head west out of Rustwater toward the dead suburbs to scout the buildings.
  at Lucky Comet Garage -> west of Rustwater flats | gold 11 | hp 20 | energy 15 | +6 min
  new rows: {"npcs": {"rows": ["#3 Whitnie Olsen"], "writes": [11, 14, 43]}, "locations": {"rows": ["#3 Overpass", "#4 west of Rustwater flats"], "writes": [10, 16, 17]}, "events": {"rows": ["#2 encounter"], "writes": [18, 20]}, "gm_events": {"rows": ["#4 and abandoned buildings"], "writes": [21]}}
  die item:building item_count trivial 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "place_left_not_destination", "place": "Rustwater"}
  · {"decision": "place_left_not_destination", "place": "Rustwater"}
  · {"decision": "name_is_a_person", "name": "Whitnie Olsen", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "rain", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "raindrop", "by": "ask", "first": false, "check": null}
  · {"decision": "place_left_not_destination", "place": "Rustwater"}
  · {"decision": "where_ended_disagrees", "status": "model", "rule": "", "answer": "outside Rustwater, on the road or in the wilds", "destination": ""}
  · {"decision": "placed_in_scene", "name": "Whitnie Olsen", "unknown_place": "under the overpass", "place": "west of Rustwater flats"}
  · {"decision": "place_only_spoken_of", "place": "west of Rustwater flats", "person": "Whitnie Olsen"}
  · {"decision": "refused", "item": {"name": "building", "tokens": ["building"], "outcome": null, "taken_unasked": false}}
  · {"decision": "new_place_outside_town", "place": "west of Rustwater flats", "town": "Rustwater"}
  · {"decision": "filed_at_player_place", "code": "C", "name": "Whitnie Olsen", "why": "spoken_of"}
  · {"decision": "pencilled_in", "names": ["Whitnie Olsen"]}
  prose end: pe for scavenging. Raindrops patter on your hood as you make out movement in the shadows under an overpass: two figures huddled against the wall. They don't notice you approaching until you're just steps away. A young woman looks up, startled by your presence.

## T21 (11.65s, 0 calls)
  > I stop a few steps away, keep my hand on my pipe, and ask the young woman who she is and what she is doing here.
  at west of Rustwater flats | gold 11 | hp 20 | energy 15 | +5 min
  new rows: {"npcs": {"rows": ["#4 Esther"], "writes": [10, 37, 38]}}
  die check:persuasion check failure 1d20=2
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "", "person": "", "why": "The player's line is polite and appropriate for the situation. Asking about the person's identity and purp
  · {"decision": "name_is_a_person", "name": "Esther", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "step", "by": "ask", "first": false, "check": null}
  · {"decision": "where_ended_not_confirmed", "answer": "outside west of Rustwater flats, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "figure_is_listed_person", "hint": "the young woman"}
  · {"decision": "figure_referred_back_none_here", "kind": "woman"}
  · {"decision": "pencilled_in", "names": ["Esther"]}
  · {"decision": "sketch_confirmed", "name": "Esther", "evidence": "conversation"}
  prose end: y money," Esther says with a shrug. "But it's bad for business. My aunt gets nervous when they come around. I'm keeping an eye out." She grins. "I've got to be, out here in the wasteland. You wouldn't believe some of the places I've been and things I've seen."

## T22 (14.57s, 0 calls)
  > I thank Esther and tell her I'll watch for raiders. Then I walk toward the crumbling mall and search the rubble for salvage.
  at west of Rustwater flats | gold 11 -> 211 | hp 20 | energy 16 | +15 min
  inv + ['cracked drywall fragment x2', 'rusty hinge x1']
  die check:perception check success 1d20=17
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["D"]}
  · {"decision": "name_is_a_person", "name": "Zeke Kelly", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "eye", "by": "word_class", "why": "body part"}
  · {"decision": "noun_is_no_figure", "kind": "piece", "by": "ask", "first": false, "check": null}
  · {"decision": "model_move_dropped", "destination": "[[L4]] to [[L3]]", "why": "not_a_place"}
  · {"decision": "model_reward_dropped", "quests": [4], "fields": ["xp_band", "gold_delta"], "why": "the quest parser finishes and pays this job"}
  · {"decision": "new_place_not_shown", "name": "crumbling mall entrance"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "rusty hinge", "quantity": 1}
  · {"decision": "take_of_unowned_read_as_gain", "item": "cracked drywall fragment", "quantity": 2}
  · {"decision": "take_of_unowned_read_as_gain", "item": "metal sign", "quantity": 1}
  · {"decision": "refused", "item": {"name": "metal sign", "tokens": ["metal", "sign"], "outcome": "loss", "taken_unasked": false}}
  · {"decision": "model_reward_dropped_for_quest_payout", "fields": ["xp_band", "gold_delta"]}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "paid", "quest": "Q4", "action": "step_done", "paid": {"gold": 200, "xp": 25, "karma": 0, "items": [], "units": 1, "text": "+2,000 caps, +25 XP", "money_units": 2000, "settled": 200, "source": "parser"}, "qu
  prose end: odds and ends - a rusty hinge here, a cracked but salvageable piece of drywall there. A weathered metal sign bearing the words "Rustwater Mall" is propped up against one wall. With no signs of raiders or other dangers, you finish your scouting gig by the mall.

## T23 (17.67s, 0 calls)
  > I walk back toward Rustwater to report to Tessa at the Lucky Comet Garage, #L2.
  at west of Rustwater flats -> Rustwater | gold 211 | hp 20 | energy 16 | +6 min
  new rows: {"gm_events": {"rows": ["#5 A delayed consequence of recent public actions continues off-screen."], "writes": [28]}}
  · {"decision": "attack_target_absent", "absent": {"code": "B", "name": "Tessa", "place": "L2", "place_name": "Lucky Comet Garage", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "place_bound_by_reference", "code": "L2", "place": "Lucky Comet Garage", "words": "Lucky Comet Garage", "how": "typed_and_named"}
  · {"decision": "quote_said_by_a_person", "quote": "Hey! You're not allowed back here without permission,"}
  · {"decision": "player_code_travel", "code": "L2", "destination": "Lucky Comet Garage", "replaced": "#L2 Lucky Comet Garage"}
  · {"decision": "where_ended_not_confirmed", "answer": "outside west of Rustwater flats, on the road or in the wilds", "confirm": "Yes, the player"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "permit", "quantity": 1}
  · {"decision": "refused", "item": {"name": "permit", "tokens": ["permit"], "outcome": null, "taken_unasked": false}}
  · {"decision": "figure_is_one_here", "kind": "guard", "names": ["Glen"]}
  prose end: gns. As you approach, a rough-looking guard steps out from behind a stack of tires. "Hey! You're not allowed back here without permission," he growls, his hand resting on the pistol at his hip. "State your business with Tessa or I'll have to ask you to leave."

## T24 (21.6s, 0 calls)
  > I tell the guard I'm Juno Vasquez, I'm here to report back to Tessa about the scouting job, and I ask him to let me through.
  at Rustwater | gold 211 | hp 20 | energy 16 | +5 min
  die check:persuasion check success 1d20=10
  · {"decision": "absent_not_an_opponent", "names": ["Whitnie Olsen"], "named_in_line": true}
  · {"decision": "attack_target_absent", "absent": {"code": "B", "name": "Tessa", "place": "L2", "place_name": "Lucky Comet Garage", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Glen", "why": "A few guards might question a stranger claiming to be a scout for Tessa, but most would let th
  · {"decision": "name_is_a_person", "name": "Arjun Novak", "by": "ask", "why": "op_person"}
  prose end: ly. "Gonna be some questions before I let anyone through," he says. "I'm Juno Vasquez, here to report back to Tessa about the scouting job," you say. Glen [[A]] raises an eyebrow but steps aside from the gate. "Alright then, go on in. See Tessa at the garage."

## T25 (11.77s, 0 calls)
  > I head to #L2, find Tessa @B and tell her the scouting is done and ask her for my pay.
  at Rustwater -> Lucky Comet Garage | gold 211 | hp 20 | energy 16 | +5 min
  die check:persuasion check critical_success 1d20=20
  · {"decision": "absent_not_an_opponent", "names": ["Whitnie Olsen"], "named_in_line": true}
  · {"decision": "attack_target_absent", "absent": {"code": "B", "name": "Tessa", "place": "L2", "place_name": "Lucky Comet Garage", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "A few might feel it's too direct or entitled to ask for pay immediately after scouting."}
  · {"decision": "place_bound_by_reference", "code": "L2", "place": "Lucky Comet Garage", "words": "Lucky Comet Garage"}
  · {"decision": "player_code_travel", "code": "L2", "destination": "Lucky Comet Garage", "replaced": ""}
  · {"decision": "where_ended_not_confirmed", "answer": "at Lucky Comet Garage", "confirm": "Yes, you are"}
  · {"decision": "placed_at_arrival", "name": "Whitnie Olsen", "place": "Lucky Comet Garage"}
  · {"decision": "role_kept", "name": "Whitnie Olsen", "kept": "street musician", "given": "local"}
  · {"decision": "payout_refused", "quest": "Scout and Pack", "reasons": ["evidence_not_in_text", "illegal_transition:offered->step_done"], "quote": "", "passive": false}
  · {"decision": "sketch_confirmed", "name": "Whitnie Olsen", "evidence": "ops"}
  prose end: e on her guitar. The notes drift through the crisp morning air. You spot Tessa [[B]] by the garage office. "Scouting job's done," you tell her as you close in. Tessa [[B]] considers for a moment before gesturing towards her office. "Come on in and let's talk."

## T26 (7.98s, 0 calls)
  > I sit down in Tessa's office and pay 100 caps toward my 200-cap debt to the Ledger.
  at Lucky Comet Garage | gold 211 | hp 20 | energy 16 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "stays_as_shown", "place": "Lucky Comet Garage", "status": "not_travel"}
  · {"decision": "loss_not_shown", "gold_delta": -10, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": 0, "offer": 10, "model": -10, "money_delta": 0, "stated_delta": -10, "changed_by": "loss_not_shown"}}
  prose end: a [[B]]'s cluttered desk, stacks of papers and spare parts spread out between you. She looks up at you with a tired but curious expression. "Takes a cap to get a seat, I see," she says with a wry smile. "I was hoping you'd make it here without needing to sit."

## T27 (14.95s, 0 calls)
  > I say Tessa, I am handing you 100 caps for the Ledger debt. Please count them and tell me what I still owe.
  at Lucky Comet Garage | gold 211 | hp 20 | energy 16 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"Come on in and let's talk.\"", "I was hoping you'd make it here without needing to sit."]}
  · {"decision": "name_is_a_person", "name": "Rosa Vaughn", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Lucky Comet Garage", "status": "not_travel"}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: bt. Tessa [[B]] nods, pocketing your cap money. She picks up her wrench again, turning it over thoughtfully as she speaks. "You know, if you're looking for more work to pad your pockets between debts... I could always use an extra pair of hands in the garage."

## T28 (11.71s, 0 calls)
  > I thank Tessa and ask her if she knows anything about my brother Teo, who left north with a caravan to the Glassfields.
  at Lucky Comet Garage | gold 211 | hp 20 | energy 16 | +5 min
  die check:persuasion check success 1d20=13
  · {"decision": "absent_not_an_opponent", "names": ["Whitnie Olsen"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Tessa", "why": "Tessa might know something helpful about the player's brother, so it's reasonable for the pla
  · {"decision": "where_ended_not_confirmed", "answer": "in Rustwater, outside Lucky Comet Garage", "confirm": "Yes"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end:  you know anything about my brother Teo? He left north with a caravan to Glassfields." Tessa [[B]] shakes her head, wiping more oil off her cheek. "Can't say I do. But the caravans headed out early today. If he was with one, they'd be through the pass by now."

## T29 (10.89s, 0 calls)
  > I ask Tessa if she has any spare wire or tools to sell, and offer five caps for a coil of copper wire.
  at Lucky Comet Garage | gold 211 | hp 20 | energy 16 | +5 min
  die check:persuasion check success 1d20=12
  · {"decision": "absent_not_an_opponent", "names": ["Whitnie Olsen"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Tessa", "why": "A mechanic might have some spare wire or tools to sell to another adventurer."}
  · {"decision": "where_ended_not_confirmed", "answer": "in Rustwater, outside Lucky Comet Garage", "confirm": "Yes, you are"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "copper wire", "quantity": 1}
  · {"decision": "repeated_grant_dropped", "item": "copper wire"}
  · {"decision": "refused", "item": {"name": "copper wire", "tokens": ["copper", "wire"], "outcome": null, "taken_unasked": false}}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.5, "gold_delta": 0, "money_delta": 0}}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: ou might have a coil of spare wire for sale," you call out. Tessa [[B]] looks up, a wry smile on her face. "Can't sell what I don't got. But help yourself to the free advice: if your engine's running on luck and prayers, it's time to swap out the spark plugs."

## T30 (6.97s, 0 calls)
  > I offer to sell Tessa my rusty hinge for three caps.
  at Lucky Comet Garage | gold 211 | hp 20 | energy 16 | +6 min
  inv - ['rusty hinge x1']
  · {"decision": "attack_ask_aim_only", "codes": ["B"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"Can't sell what I don't got,\" she says with a wry smile.", "\"But help yourself to the free advice: if your engine's running on luck and prayers, it's time for a t
  · {"decision": "stays_as_shown", "place": "Lucky Comet Garage", "status": "not_travel"}
  · {"decision": "gain_without_coin_dropped", "stated": 3, "why": "the prose shows no coin reaching the player"}
  · {"decision": "item_phrase_no_head_noun", "item": "rusty", "phrase": "rusty"}
  · {"decision": "offered_and_taken", "item": "rusty hinge"}
  · {"decision": "trade_settled", "kind": "sale", "items": ["rusty hinge"], "price_units": 3, "price": "3 caps", "price_from": "line", "money_delta": 3, "gold_delta": 0, "was": 0, "gold_changed": true}
  · {"decision": "settled", "detail": {"source": "gain_without_coin_dropped", "gold_delta": 0.3, "offer": null, "money_delta": 3, "stated_delta": 0, "changed_by": "trade"}}
  prose end: the hinge, turning it over in her gloved hands. After a moment she nods. "Three's fair for an old piece like this. Deal." She hands you the caps and sets the hinge down on the workbench. "You look like someone who knows their way around. Need any other parts?"

## T31 (8.18s, 0 calls)
  > I leave the garage and head back to the dam to find the way down into the drainage tunnels I know.
  at Lucky Comet Garage | gold 211 | hp 20 | energy 16 | +6 min
  new rows: {"gm_events": {"rows": ["#6 Local pressure builds quietly: supply, suspicion, or opportunity moves without the player present."], "writes": [20]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "model_move_dropped", "destination": "Dam stairs [[@Sddam_stairs]]", "why": "not_a_place"}
  · {"decision": "resolved_to_known", "rule": "kind_suffix", "name": "Rustwater Garage", "known": "Lucky Comet Garage"}
  · {"decision": "where_ended_disagrees", "status": "repaired", "rule": "venue_opened", "answer": "in Rustwater, outside Lucky Comet Garage", "destination": "Lucky Comet Garage"}
  prose end: er ventured down into its depths before now. Making your way along the base of the wall, you look for a way in. A heavy steel door is set into one side, rusted shut but with a padlock that seems newer. Nearby, a narrow concrete stairway descends into darkness.

## T32 (11.76s, 0 calls)
  > I take the concrete stairway down into the drainage tunnels, listening for anything moving.
  at Lucky Comet Garage -> Drainage Tunnel | gold 211 | hp 20 | energy 15 | +6 min
  new rows: {"locations": {"rows": ["#5 Drainage Tunnel"], "writes": [9, 10]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "name_is_a_person", "name": "Freya", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_disagrees", "status": "repaired", "rule": "new_location", "answer": "outside Rustwater, on the road or in the wilds", "destination": ""}
  · {"decision": "part_of_place", "name": "Drainage Tunnel", "parent": "Lucky Comet Garage"}
  prose end: mewhere in the dark. There seems to be a faint glow in the distance ahead, maybe from another junction or opening up ahead. But for now, you're alone with only your footsteps and the dripping echoes to keep you company as you pick your way through the shadows.

## T33 (13.48s, 0 calls)
  > I walk toward the faint glow, pull out my multimeter and use Live Wire Sense on any cable or panel I find there.
  at Drainage Tunnel -> Lucky Comet Garage | gold 211 | hp 20 | energy 14 | +6 min
  new rows: {"events": {"rows": ["#3 TITLE"], "writes": [19, 21]}, "gm_events": {"rows": ["#7 Investigate further or leave the area?"], "writes": [22]}}
  die skill:Live Wire Sense skill_gain small 1=1
  · {"decision": "name_is_a_person", "name": "Luca Fontaine", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_disagrees", "status": "model", "rule": "", "answer": "still in Drainage Tunnel", "destination": "Lucky Comet Garage"}
  · {"decision": "owned_item_not_new", "item": "multimeter", "owned": "father's pre-war multimeter"}
  prose end: l carries power. There's a damp musty smell coming from the pipes themselves - they haven't been used in years. You try probing deeper with your senses, hoping to get a clearer read on their state. The multimeter's display flickers as you focus your ability...

## T34 (11.27s, 0 calls)
  > I head to #L5, back into the drainage tunnel, and probe the control panel with my multimeter to see if it has power.
  at Lucky Comet Garage -> Drainage Tunnel | gold 211 | hp 20 | energy 13 | +6 min
  · {"decision": "attack_ask_aim_only", "codes": ["B"]}
  · {"decision": "place_bound_by_reference", "code": "L5", "place": "Drainage Tunnel", "words": "Drainage Tunnel", "how": "typed_and_named"}
  · {"decision": "noun_is_no_figure", "kind": "plug", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "junction", "by": "ask", "first": false, "check": null}
  · {"decision": "player_code_travel", "code": "L5", "destination": "Drainage Tunnel", "replaced": ""}
  · {"decision": "unowned_weapon_dropped", "why": "unowned_weapon", "weapon": "lantern", "text": "The tunnel is dark but for the small beam of light from your lantern."}
  · {"decision": "unowned_weapon_dropped", "why": "unowned_weapon", "weapon": "lantern", "text": "and probably enough to recharge your lantern or any other drained batteries you might have, if you can find a plug."}
  prose end: downpour outside has most people staying in out of the weather. You reach a junction in the pipes - one path goes left to head under Rustewater itself, while the other continues straight towards the exit on the outskirts of town. Which direction will you take?

## T35 (11.96s, 0 calls)
  > I take the left path under Rustwater, moving slowly with my pipe-less hands ready, and call out to see if anyone is down here.
  at Drainage Tunnel | gold 211 | hp 20 | energy 13 | +6 min
  new rows: {"npcs": {"rows": ["#5 Figure 1"], "writes": [10, 11, 32, 33]}}
  · {"decision": "name_is_a_person", "name": "Marisol", "by": "ask", "why": "op_person"}
  · {"decision": "server_move_not_shown", "destination": "Rustwater", "rule": "player_input"}
  · {"decision": "pencilled_in", "names": ["Figure 1"]}
  · {"decision": "sketch_identity_asked", "name": "Figure 1", "asked": ["C", "B"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Figure 1", "evidence": "conversation"}
  prose end: er. "Hello?" you call out into the gloom. "Is anyone down here?" There's a pause, then a figure emerges from around a bend up the tunnel - an older man with a grizzarly beard and a worn leather vest over his tattered shirt. He eyes you warily as he approaches.

## T36 (14.85s, 0 calls)
  > I keep my distance and ask the old man who he is and what he is doing down in the tunnels.
  at Drainage Tunnel | gold 211 | hp 20 | energy 13 | +5 min
  new rows: {"npcs": {"rows": ["#6 Kurt Mendes"], "writes": [13, 34]}}
  die check:persuasion check success 1d20=17
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "A few people might be suspicious of an old man in the tunnels, but most would still be willing to talk to
  · {"decision": "name_is_a_person", "name": "Kurt Mendes", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "back", "by": "word_class", "why": "body part"}
  · {"decision": "stays_as_shown", "place": "Drainage Tunnel", "status": "not_travel"}
  · {"decision": "figure_is_one_here", "kind": "figure", "names": ["Figure 1"]}
  · {"decision": "pencilled_in", "names": ["Kurt Mendes"]}
  prose end: The unnamed figure eyes you warily as he pats the rusted pipe in his hands. "I'm just here to keep an eye on things, missy," he says. "This is my patch, see? Been keeping it clear of riffraff like yourself for years." You take a step back and cross your arms.

## T37 (12.98s, 0 calls)
  > I tell him I am only passing through to the exit and try to walk past him.
  at Drainage Tunnel | gold 211 | hp 20 | energy 13 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F", "E"]}
  · {"decision": "stays_as_shown", "place": "Drainage Tunnel", "status": "unresolved"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "sketch_identity_asked", "name": "Kurt Mendes", "asked": ["E", "C", "B"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Kurt Mendes", "evidence": "ops"}
  prose end: th. "Not so fast," Kurt Mendes [[F]] says with a smirk. "I know every inch of these tunnels. I won't let some scavenger pass through unchallenged." Kurt takes another step closer, and you can see the grime on his boots. He's clearly not one to be trifled with.

## T38 (12.4s, 0 calls)
  > He is blocking me, so I shove @F hard out of my way and swing my fist at Kurt Mendes.
  at Drainage Tunnel | gold 211 | hp 20 | energy 12 | +6 min
  new rows: {"npcs": {"rows": ["#7 Predator 1"], "writes": [1, 13, 14, 17, 19, 21, 22, 42]}}
  die check:melee check failure 1d20=2
  · {"decision": "attack_found", "target": {"code": "E", "name": "Figure 1"}, "source": "trigger", "skill": "", "people": []}
  · {"decision": "combat_follows_attack_check", "code": "E", "check_outcome": "failure", "was": "hit", "now": "miss", "damage": 0}
  · {"decision": "speech_said_before_dropped", "lines": ["\"You're not so tough, scavenger! I know every inch of these tunnels. I won't let some newcomer pass through unchallenged"]}
  · {"decision": "unshown_injury_not_applied", "skill": "melee", "summary": "Unskilled with Melee: you injure your own side.", "health_delta": -1, "lasting": false}
  · {"decision": "name_is_a_person", "name": "Vanessa Torres", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "punch", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_a_figure", "kind": "predator", "by": "ask", "first": true, "check": true}
  · {"decision": "figure_hostile", "kind": "predator"}
  · {"decision": "noun_is_no_figure", "kind": "fist", "by": "word_class", "why": "body part"}
  · {"decision": "stays_as_shown", "place": "Drainage Tunnel", "status": "not_travel"}
  · {"decision": "unnamed_figure_numbered", "name": "Predator 1", "code": "G", "attitude": "hostile", "by": "ask"}
  · {"decision": "pencilled_in", "names": ["Predator 1"]}
  prose end: t from beneath a tattered sleeve. You stand your ground, fists clenched at your sides as you catch your breath. The tunnel seems to close in around you both, the air heavy with tension. Kurt's smirk slowly fades and he shifts his stance, preparing for a fight.

## T39 (10.27s, 0 calls)
  > I swing my fist at Kurt Mendes again, aiming for his jaw.
  at Drainage Tunnel | gold 211 | hp 20 | energy 11 | +6 min
  new rows: {"gm_events": {"rows": ["#8 Off-screen movement continues around Drainage Tunnel."], "writes": [29]}}
  die skill:melee skill_gain small 1=1
  die check:melee check success 1d20=14
  · {"decision": "attack_found", "target": {"code": "F", "name": "Kurt Mendes"}, "source": "ask", "skill": "melee", "people": ["F", "E", "G"]}
  · {"decision": "combat_for_aimed_check", "code": "F", "was": "not_combat"}
  · {"decision": "stays_as_shown", "place": "Drainage Tunnel", "status": "not_travel"}
  · {"decision": "figure_is_one_here", "kind": "figure", "names": ["Figure 1"]}
  · {"decision": "figure_is_one_here", "kind": "predator", "names": ["Predator 1"]}
  · {"decision": "sketch_confirmed", "name": "Predator 1", "evidence": "ops"}
  prose end: permeates the air. Kurt Mendes [[F]] scowls at you as he catches himself. "You're persistent," he grumbles. "I'll give you that." The unnamed figure watches the exchange closely, saying nothing. The predator remains focused on its prey, waiting for an opening.

## T40 (14.51s, 0 calls)
  > I hit Kurt Mendes again with a hard right hand.
  at Drainage Tunnel | gold 211 | hp 20 | energy 11 | +6 min
  die item:flower item_count small 1=1
  die skill:performance skill_gain huge 1d3+1=2
  die skill:performance skill_gain huge 1d3+1=2
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F", "E", "G"]}
  · {"decision": "name_is_a_person", "name": "Valeria Rahman", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "gaze", "by": "word_class", "why": "body part"}
  · {"decision": "band_money_voided", "model": -150, "why": "no sum stated in the line or the prose; the die does not size money"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "flower", "quantity": 1}
  · {"decision": "repeated_grant_dropped", "item": "bloody lip"}
  · {"decision": "refused", "item": {"name": "bloody lip", "tokens": ["bloody", "lip"], "outcome": null, "taken_unasked": false}}
  · {"decision": "refused", "item": {"name": "flower", "tokens": ["flower"], "outcome": null, "taken_unasked": false}}
  · {"decision": "figure_is_one_here", "kind": "predator", "names": ["Predator 1"]}
  · {"decision": "figure_is_one_here", "kind": "figure", "names": ["Figure 1"]}
  prose end: etermination despite the pain, and the predator crouches low, muscles tensing like it's about to spring at any moment. The unnamed figure remains poised on their crate, watching the action unfold with a watchful gaze that flicks between you and your opponents.

## T41 (13.65s, 0 calls)
  > I swing my fist at @F Kurt Mendes once more, aiming at his ribs.
  at Drainage Tunnel | gold 211 | hp 17 (-3) | energy 10 | +6 min
  new rows: {"events": {"rows": ["#4 The Fight for the Florist"], "writes": [16]}, "gm_events": {"rows": ["#9 Consider adding more consequences for drawing a weapon against an NPC"], "writes": [17]}}
  die skill:Unarmed skill_gain moderate 1d2=2
  die check:melee check critical_failure 1d20=1
  · {"decision": "attack_found", "target": {"code": "F", "name": "Kurt Mendes"}, "source": "ask", "skill": "melee", "people": ["F", "E", "G"]}
  · {"decision": "combat_for_aimed_check", "code": "F", "was": "not_combat"}
  · {"decision": "combat_follows_attack_check", "code": "F", "check_outcome": "critical_failure", "was": "hit", "now": "miss", "damage": 0}
  · {"decision": "name_is_a_person", "name": "Noor Iqbal", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_not_confirmed", "answer": "in Lucky Comet Garage, outside Drainage Tunnel", "confirm": "Yes, you are"}
  · {"decision": "band_money_voided", "model": -50, "why": "no sum stated in the line or the prose; the die does not size money"}
  · {"decision": "new_place_not_shown", "name": "Rustwater DESCRIPTION"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "knife", "quantity": 1}
  · {"decision": "refused", "item": {"name": "knife", "tokens": ["knife"], "outcome": null, "taken_unasked": false}}
  prose end: You really are determined to ruin my day aren't ya? Alright then, have it your way..." He reaches into his boot and pulls out a rusty blade. "I guess this is how it's gonna be then." Kurt raises the knife menacingly as you prepare yourself for the fight ahead.

## T42 (8.96s, 0 calls)
  > I back away from the knife with my hands up and tell Kurt I do not want to hurt him; I only want to leave.
  at Drainage Tunnel | gold 211 | hp 17 | energy 10 | +6 min
  · {"decision": "attack_ask_aim_only", "codes": ["E", "G"]}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F"]}
  · {"decision": "quote_said_by_a_person", "quote": "Is that so?"}
  · {"decision": "where_ended_not_confirmed", "answer": "in Lucky Comet Garage, outside Drainage Tunnel", "confirm": "Yes, you are"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: s apron is stained with dirt and sweat, his hair plastered to his forehead under the single bulb hanging from the tunnel ceiling. "Is that so?" he asks skeptically. "Well I guess you better make yourself useful then. Help me out here, yeah? We're shorthanded."

## T43 (12.67s, 0 calls)
  > I ask Kurt what help he needs down here and how many caps he would pay me for it.
  at Drainage Tunnel | gold 211 | hp 17 | energy 10 | +5 min
  new rows: {"quests": {"rows": ["#5 Flower Preparer"], "writes": [36, 37, 38]}, "quest_steps": {"rows": ["#5 trimming and sorting flowers, cut out wilting blooms"], "writes": [39]}}
  die check:persuasion check success 1d20=14
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F", "E", "G"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Kurt Mendes", "why": "Kurt Mendes, the florist, may appreciate the offer of help and some extra caps for it."
  · {"decision": "stays_as_shown", "place": "Drainage Tunnel", "status": "not_travel"}
  · {"decision": "role_kept", "name": "Kurt Mendes", "kept": "florist", "given": "local"}
  prose end: estures to some nearby buckets filled with murky water. "I've got these flowers that need trimming and sorting. The roots are good for a few more days but the blooms are starting to wilt. Could use someone to cut them out so they're ready for tomorrow's sale."

## T44 (10.48s, 0 calls)
  > I agree to trim the flowers for Kurt, but first I ask him to name his price in caps.
  at Drainage Tunnel | gold 211 | hp 17 | energy 10 | +5 min
  die check:persuasion check failure 1d20=6
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F", "E", "G"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Kurt Mendes", "why": "The player's request is polite and reasonable, so most people would agree to trim the f
  · {"decision": "speech_said_before_dropped", "lines": ["\"About ready to take my stock down for the night,\" Kurt sighs, wiping sweat from his brow.", "\"But I suppose I could use an extra pair of hands.\"", "\"I've got th
  · {"decision": "where_ended_not_confirmed", "answer": "in Lucky Comet Garage, outside Drainage Tunnel", "confirm": "Yes."}
  · {"decision": "role_kept", "name": "Kurt Mendes", "kept": "florist", "given": "local"}
  prose end: dank drainage tunnel [[L5]]. The air is thick with humidity from the greenhouse plants around you. The florist gestures to a table piled high with flowers in various states of decay. Roots are still good for a few more days but the blooms are starting to wilt.

## T45 (13.31s, 0 calls)
  > !wait 360 sleep
  at Drainage Tunnel | gold 211 | hp 20 (+3) | energy 16 | +360 min
  die player.health_delta 1d4=2 (turn_bands)
  die skill:Constitution skill_gain trivial 1=1
  die skill:Hacking / Systems skill_gain trivial 1=1
  · {"decision": "wait_turn_not_read", "gate_reason": "narration_offer"}
  · {"decision": "quote_said_by_a_person", "quote": "That's a good deal of work,"}
  · {"decision": "coin_grant_dropped", "why": "the prose shows no coin reaching the player", "grants": ["150 caps"]}
  prose end:  extra set of hands to get this done more quickly... If you're looking to make some bottle caps tonight." You size up the task: piles of roots and wilting blooms that need to be sorted, trimmed, and prepared for sale. It's not glamorous work but it'd pay well.

## T46 (17.26s, 0 calls)
  > I wake up, stretch, and ask Kurt Mendes to tell me his price in caps for trimming the flowers before I start.
  at Drainage Tunnel | gold 211 | hp 20 | energy 16 | +5 min
  die skill:Perception skill_gain large 1d2+1=2
  die check:persuasion check critical_success 1d20=20
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F", "E", "G"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Kurt Mendes", "why": "Most people would politely ask about the price without demanding it in all caps."}
  · {"decision": "where_ended_not_confirmed", "answer": "in Lucky Comet Garage, outside Drainage Tunnel", "confirm": "Yes, you are"}
  · {"decision": "band_money_voided", "model": -50, "why": "no sum stated in the line or the prose; the die does not size money"}
  · {"decision": "new_place_not_shown", "name": "flower storage alcove"}
  · {"decision": "refused", "item": {"name": "stock", "tokens": ["stock"], "outcome": null, "taken_unasked": false}}
  · {"decision": "fair_weather_dropped", "why": "fair_weather", "kind": "rain", "text": "Dust motes float lazily in the still air."}
  prose end: d but sharp as he looks over the blooms. "About 50 caps per bundle, plus 20 caps to sort 'em out and cut out the wilting ones." Kurt gestures at the roots piled next to the flowers. "The roots are good for a few days yet, but the blooms are starting to droop."

## T47 (14.9s, 0 calls)
  > I accept: I will trim and sort the flowers for Kurt at 50 caps for the bundle.
  at Drainage Tunnel | gold 211 | hp 20 | energy 16 | +6 min
  new rows: {"events": {"rows": ["#5 New Job Start"], "writes": [11]}, "gm_events": {"rows": ["#10 Local pressure builds quietly: supply, suspicion, or opportunity moves without the player present."], "writes": [25]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E", "F", "G"]}
  · {"decision": "name_is_a_person", "name": "KURT", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_not_confirmed", "answer": "in Lucky Comet Garage, outside Drainage Tunnel", "confirm": "Yes, you are"}
  prose end: st nod in response and keep working. "Though I suppose if you were running contraband up from Drainwater, you'd need to be able to move pretty quickly on your feet," Kurt muses, watching you trim. "So what brings you to Rustwater anyway? Just passing through?"

## T48 (15.12s, 0 calls)
  > I finish trimming the last of the flowers, show Kurt the bundle and ask him to pay me the 50 caps.
  at Drainage Tunnel | gold 211 -> 226 | hp 20 | energy 16 | +5 min
  die item:QUANTITY=2 item_count trivial 1=1
  die check:persuasion check failure 1d20=2
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F", "E", "G"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Kurt Mendes", "why": "Kurt is likely to pay, as he requested the flowers be trimmed."}
  · {"decision": "name_is_a_person", "name": "Wyatt Ito", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_not_confirmed", "answer": "in Lucky Comet Garage, outside Drainage Tunnel", "confirm": "Yes, you are"}
  · {"decision": "model_reward_dropped", "quests": [5], "fields": ["xp_band", "gold_delta"], "why": "the quest parser finishes and pays this job"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "QUANTITY=2", "quantity": 1}
  · {"decision": "refused", "item": {"name": "QUANTITY=2", "tokens": ["quantity"], "outcome": null, "taken_unasked": false}}
  · {"decision": "model_reward_dropped_for_quest_payout", "fields": ["xp_band", "gold_delta"]}
  · {"decision": "paid", "quest": "Q5", "action": "step_done", "paid": {"gold": 15, "xp": 25, "karma": 0, "items": [], "units": 1, "text": "+150 caps, +25 XP", "money_units": 150, "settled": 15, "source": "parser"}, "quote":
  prose end:  up the flower preparation, cutting out any wilting blossoms and neatly bundling the fresh ones together. Kurt Mendes [[F]] eyes your handi-work with a critical eye. "Alright," he says grudgingly, "you've done well enough here. 50 bottle-caps for this bundle."

## T49 (21.9s, 0 calls)
  > I offer Kurt 10 caps for one of the finished flower bundles.
  at Drainage Tunnel | gold 226 | hp 20 | energy 16 | +6 min
  die item:1 item_count trivial 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F", "E", "G"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"Alright, 50 bottle-caps for this bundle,\" he says, picking up one of the best finished ones.", "\"You're not bad at this manual labor gig, are you? Most folks who 
  · {"decision": "name_is_a_person", "name": "Imani Nakamura", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_not_confirmed", "answer": "in Lucky Comet Garage, outside Drainage Tunnel", "confirm": "Yes, you are"}
  · {"decision": "loss_not_shown", "gold_delta": -1, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": 0, "offer": 1, "model": -10, "money_delta": 0, "stated_delta": -1, "changed_by": "loss_not_shown"}}
  prose end: You approach Kurt with a smile, holding up ten bottle-caps. "Mind if I add one to my haul for a small fee?" Kurt raises an eyebrow and takes a long drag from his cigarette.

## T50 (14.44s, 0 calls)
  > I take the 50 caps I earned, thank Kurt, and ask him whether he has heard anything about a caravan going north to the Glassfields.
  at Drainage Tunnel | gold 226 | hp 20 | energy 16 | +5 min
  die check:persuasion check failure 1d20=4
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F", "E", "G"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "dismissive", "person": "Kurt Mendes", "why": "A few people might be hesitant to directly ask Kurt about a caravan, as it could be 
  · {"decision": "name_is_a_person", "name": "Wanda Sutton", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_not_confirmed", "answer": "in Lucky Comet Garage, outside Drainage Tunnel", "confirm": "Yes, you are"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: You thank Kurt for the job and take your pay. "Thanks," you say, handing him 50 bottle-caps. "You've got a head for this, kid," he says, not unkindly. He wipes his brow with the back of his hand. "What's next? Looking for anything in particular?"

## T51 (13.14s, 0 calls)
  > I tell Kurt thanks, and head out of the tunnel to #L3, the overpass.
  at Drainage Tunnel -> Overpass | gold 226 | hp 20 | energy 16 | +6 min
  new rows: {"npcs": {"rows": ["#8 Teresa"], "writes": [9, 39]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["F"]}
  · {"decision": "place_bound_by_reference", "code": "L3", "place": "Overpass", "words": "Overpass", "how": "typed_and_named"}
  · {"decision": "name_is_a_person", "name": "Teresa", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "hand", "by": "word_class", "why": "body part"}
  · {"decision": "player_code_travel", "code": "L3", "destination": "Overpass", "replaced": ""}
  · {"decision": "pencilled_in", "names": ["Teresa"]}
  prose end: stepped on my foot." The other figure, cloaked and hooded so you can't see their face, keeps walking without acknowledging you at all. The first one steps in front of you, blocking the path. "What's your hurry?" she asks. "And where do you think you're going?"

## T52 (9.69s, 0 calls)
  > I stop and look the woman in the eye. I tell her I'm Juno, a salvage runner heading to Rustwater, and ask who she is.
  at Overpass -> Rustwater | gold 226 | hp 20 | energy 16 | +5 min
  die check:persuasion check success 1d20=10
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["H"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "intense interest", "person": "Teresa", "why": "Teresa is a follower and follower's initial loyalty would be to Juno. However, she 
  · {"decision": "walk_inside_another_intent", "primary": "conversation", "destination": "Rustwater"}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Overpass, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "figure_referred_back_none_here", "kind": "woman"}
  · {"decision": "sketch_confirmed", "name": "Teresa", "evidence": "prose_code"}
  prose end: the rain easing to a light drizzle around you. Teresa [[H]] falls into step beside you. "I'm Juno," you say, "A salvage runner heading to Rustwater." The woman eyes you warily as she replies. "Teresa. I follow the rivers. These days, that's where the life is."

## T53 (13.14s, 0 calls)
  > I ask around Rustwater for someone selling clean water, and offer five caps for a flask.
  at Rustwater | gold 226 | hp 20 | energy 16 | +5 min
  coins in prose: ['Five pieces']
  die check:persuasion check failure 1d20=4
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Glen", "why": "Some people in Rustwater might have water to sell, but not many. The gate guard might know whe
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "refused", "item": {"name": "water", "tokens": ["water"], "outcome": null, "taken_unasked": false}}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "prose_paid", "gold_delta": 0, "offer": 0.5, "model": -5, "money_delta": 0, "stated_delta": -0.5, "changed_by": "voided"}}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: t don't make it a habit or folks'll think you're trying to drink yourself to death." He ducks into the garage office and returns with an unmarked flask of murky water. "Don't tell me you plan on drinking this swill. Better luck scavving something less poison."

## T54 (12.35s, 0 calls)
  > I hand Glen the five caps and take the flask of water, then check what I'm holding.
  at Rustwater | gold 226 -> 225 | hp 20 | energy 15 | +6 min
  new rows: {"events": {"rows": ["#6 not"], "writes": [13]}, "gm_events": {"rows": ["#11 raised yet"], "writes": [14]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "noun_is_no_figure", "kind": "flask", "by": "ask", "first": false, "check": null}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "settled", "detail": {"source": "prose_paid", "gold_delta": -0.5, "offer": 0.5, "model": null, "money_delta": -5}}
  · {"decision": "unfinished_tail_repaired", "why": "unfinished_tail", "text": "Checking your pack reveals:\n- The salvaged parts you scavenged earlier\n- A few b"}
  prose end: You hand Glen [[A]] the five cap pieces and he nods, handing over a half-full flask of water in return. "Alright kid," he says with a wry smile, "you've got yourself a deal."

## T55 (14.12s, 0 calls)
  > I ask Glen @A where the Ledger collector is, because I want to pay down my 200-cap debt.
  at Rustwater | gold 225 | hp 20 | energy 15 | +5 min
  new rows: {"gm_events": {"rows": ["#12 A delayed consequence of recent public actions continues off-screen."], "writes": [24]}}
  die check:persuasion check critical_success 1d20=20
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Glen", "why": "The gate guard has no reason to refuse a request about the location of a Ledger collector, as i
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: Glen [[A]] eyes you over, then glances down at the bottle cap pieces in his hand. "Half a canteen of clean river-water for highway robbery rates," he sighs. "I'm beginning to think I'm getting robbed here." "What can I do for you, scavenger?" he asks.

## T56 (18.05s, 0 calls)
  > Glen, I owe the Ledger 200 caps. I want to pay 50 of it today. Who do I hand it to?
  at Rustwater | gold 225 | hp 20 | energy 15 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "noun_is_no_figure", "kind": "cap", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "band_money_voided", "model": -50, "why": "no sum stated in the line or the prose; the die does not size money"}
  prose end:  and glances around, making sure no one else is listening in. "The paymaster's usually at his desk during evening shift change," he says. "That'd be Darryl. His office is inside the main gate, past the records room on your left." Glen [[A]] gives a curt smile.

## T57 (12.34s, 0 calls)
  > I head inside the main gate to Darryl's office and tell him I'm Juno Vasquez and I'm here to pay 50 caps toward my Ledger debt.
  at Rustwater | gold 225 | hp 20 | energy 15 | +6 min
  new rows: {"quests": {"rows": ["#6 Next Job"], "writes": [29, 30, 31]}, "quest_steps": {"rows": ["#6 waiting at the board by the door"], "writes": [32]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "walk_inside_another_intent", "primary": "conversation", "destination": "(new place)"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 5, "gold_delta": 0, "money_delta": 0}}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: s. "You'll get another payment when that's complete." With that, you rise from the chair and step out of Darryl's office. The evening shift change is underway as paymasters record debts and disbursements. You make your way to the job board hanging on the wall.

## T58 (12.2s, 0 calls)
  > I stay at Darryl's desk and ask him how much I still owe the Ledger after my 50 caps.
  at Rustwater | gold 225 | hp 20 | energy 15 | +5 min
  new rows: {"npcs": {"rows": ["#9 Man 1"], "writes": [9, 11, 17, 18, 21, 39]}}
  die check:persuasion check success 1d20=6
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Glen", "why": "Glen might know about the ledger, but likely won't mind the player asking Darryl"}
  · {"decision": "quote_said_by_a_person", "quote": "Alright Juno,"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "pencilled_in", "names": ["Man 1"]}
  prose end: h grease and oil. "Alright Juno," Daryl says, "what can I do for ya tonight?" He leans back in his chair, folding his arms across his chest. "You're not here to settle up early, are ya? 'Cause I ain't gonna tell you how much you owe if you don't pay me first."

## T59 (17.13s, 0 calls)
  > I count out 50 caps onto the desk and tell Darryl to take them off my Ledger debt and write down what is left.
  at Rustwater | gold 225 -> 220 | hp 20 | energy 15 | +6 min
  inv + ['paper x1']
  new rows: {"npcs": {"rows": ["#10 Darryl"], "writes": [9, 15, 37, 41]}}
  · {"decision": "attack_ask_aim_only", "codes": ["A"]}
  · {"decision": "offer_names_no_task", "title": "Task", "line": "Take your pick, I'll pay 150 for the first one you complete."}
  · {"decision": "name_is_a_person", "name": "Darryl", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "bottle", "by": "ask", "first": false, "check": null}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "place_only_spoken_of", "place": "inside the main gate, past the records room on your left", "person": "Darryl"}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": -5, "offer": 5, "model": -50, "money_delta": -50}}
  · {"decision": "filed_at_player_place", "code": "J", "name": "Darryl", "why": "spoken_of"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "pencilled_in", "names": ["Darryl"]}
  · {"decision": "pronouns_pinned_on_first_scene", "pinned": [{"name": "Darryl", "pronouns": "he"}]}
  prose end: w - where you go and what you find out there, beyond the gate. Darryl watches you warily as you stand up to leave, like a dog not sure if you're going to come back or run off. "You better not take nothing that ain't yours," he calls after you as you walk away.

## T60 (22.58s, 0 calls)
  > I take out the paper from Darryl and read the list. I pick the first job and tell Darryl I'll do it and be back for the 150 caps.
  at Rustwater | gold 220 | hp 20 | energy 15 | +15 min
  new rows: {"quests": {"rows": ["#7 Assassination"], "writes": [35, 36, 37]}, "quest_steps": {"rows": ["#7 You're on then. Be careful in there."], "writes": [38]}}
  · {"decision": "routine_read_no_check", "line": "I take out the paper from Darryl and read the list. I pick the first job and tell Darryl."}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J", "A"]}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "checked_offer_kept", "title": "Assassination", "keyword_verdict": "no_offer_in_exchange"}
  · {"decision": "checked_offer_kept", "title": "Assassination", "keyword_verdict": "no_offer_in_exchange"}
  · {"decision": "pay_owed", "quest": "Q7", "gold": 150, "giver": "Darryl", "promised": "150 caps"}
  · {"decision": "sketch_identity_asked", "name": "Darryl", "asked": ["I", "C", "B"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Darryl", "evidence": "quests.giver_npc_id"}
  prose end: ots something down. "You're on then. Be careful in there." He hands over the paper with a map scrawled on one side. Outside, Glen [[A]] watches you intently as you fold up the note. "Clearing warehouses again?" he asks. "It's not exactly a tourist attraction."

## T61 (10.75s, 0 calls)
  > I leave Rustwater by the main gate and walk out along the old interstate toward the dead suburbs to find that warehouse.
  at Rustwater -> None - still at L1. | gold 220 | hp 20 | energy 15 | +6 min
  new rows: {"locations": {"rows": ["#6 None - still at L1."], "writes": [9, 10]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "J"]}
  · {"decision": "noun_is_no_figure", "kind": "overpass", "by": "ask", "first": false, "check": null}
  · {"decision": "where_ended_disagrees", "status": "model", "rule": "", "answer": "outside Rustwater, on the road or in the wilds", "destination": ""}
  · {"decision": "new_place_outside_town", "place": "None - still at L1.", "town": "Rustwater"}
  prose end: symbols. There's no sign of life around it. You approach cautiously. You reach the main entrance and find it boarded up tight. No windows or doors are left open to slip through. The only way in is to break through the heavy planking barring the big metal door.

## T62 (14.58s, 0 calls)
  > I walk around the warehouse looking for a broken vent or window I can climb through, and search the ground by the walls.
  at None - still at L1. -> Warehouse Interior | gold 220 | hp 20 | energy 15 | +15 min
  new rows: {"locations": {"rows": ["#7 Warehouse Interior"], "writes": [14, 17]}, "events": {"rows": ["#7 Vent Squeeze"], "writes": [18, 20]}, "gm_events": {"rows": ["#13 The grate creaks alarmingly as you pull yourself through. If it gives way under your weight, you fall back outside into "], "writes": [21]}}
  die skill:perception skill_gain small 1=1
  die check:perception check success 1d20=19
  · {"decision": "name_is_a_person", "name": "Joanna Ibrahim", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "grate", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "leg", "by": "word_class", "why": "body part"}
  · {"decision": "where_ended_disagrees", "status": "model", "rule": "", "answer": "outside None - still at L1., on the road or in the wilds", "destination": ""}
  · {"decision": "refused", "item": {"name": "cracked drywall fragment", "tokens": ["cracked", "drywall", "fragment"], "outcome": null, "taken_unasked": false}}
  · {"decision": "refused", "item": {"name": "father's pre-war multimeter", "tokens": ["father's", "multimeter"], "outcome": "unshown_loss"}}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: ge, dimly lit storage room inside the warehouse. Rain drums against the roof above but the walls block most of the wind. You drop down from the vent onto an old wooden floor stained with grease and water stains. Crates and boxes are stacked in rows around you.

## T63 (9.06s, 0 calls)
  > I open the crates and boxes one by one and search them for anything worth salvaging.
  at Warehouse Interior | gold 220 | hp 20 | energy 15 | +15 min
  inv + ['antique pistol x1', 'rusted tools x1']
  die check:perception check success 1d20=18
  · {"decision": "name_is_a_person", "name": "Keiko Tiwari", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "thing", "by": "ask", "first": false, "check": null}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Warehouse Interior, on the road or in the wilds", "confirm": "Yes"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "antique pistol", "quantity": 1}
  · {"decision": "sketch_faded", "name": "Man 1", "made": 59, "unmentioned_turns": 5}
  prose end: r attention briefly. You pause to listen, hearing footsteps fading away into the night. Your search turns up no more major treasures here, but it's been worth a few bottle cap credits. With nothing else to find you make your quiet exit back towards the street.

## T64 (14.5s, 0 calls)
  > I stay low, creep back to the vent, and peer out to see who was walking outside. I keep the antique pistol ready.
  at Warehouse Interior | gold 220 | hp 20 | energy 14 | +6 min
  new rows: {"npcs": {"rows": ["#11 Figure 2"], "writes": [14, 15, 34]}}
  · {"decision": "noun_is_no_figure", "kind": "eye", "by": "word_class", "why": "body part"}
  · {"decision": "stays_as_shown", "place": "Warehouse Interior", "status": "unresolved"}
  · {"decision": "refused", "item": {"name": "antique pistol", "tokens": ["antique", "pistol"], "outcome": "unshown_loss"}}
  · {"decision": "figure_is_one_here", "kind": "figure", "names": ["Figure 2"]}
  · {"decision": "figure_referred_back_none_here", "kind": "stranger"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "pencilled_in", "names": ["Figure 2"]}
  prose end: at they might reveal next from their actions alone. The air is cool and still, the only sound is the distant hushed footsteps of the stranger pacing back and forth before you. You hold your position and await any further developments with caution and patience.

## T65 (8.3s, 0 calls)
  > I step out of the shadows, level the pistol at the figure, and tell it to stop and say who it is.
  at Warehouse Interior | gold 220 | hp 20 | energy 14 | +6 min
  new rows: {"npcs": {"rows": ["#12 Lucia Fischer"], "writes": [10, 16, 17, 34, 35]}}
  die check:melee check critical_failure 1d20=1
  · {"decision": "attack_found", "target": {"code": "K", "name": "Figure 2"}, "source": "ask", "skill": "melee", "people": ["K"]}
  · {"decision": "combat_for_aimed_check", "code": "K", "was": "not_combat"}
  · {"decision": "combat_follows_attack_check", "code": "K", "check_outcome": "critical_failure", "was": "hit", "now": "miss", "damage": 0}
  · {"decision": "unshown_injury_not_applied", "skill": "melee", "summary": "Unskilled with Melee: you injure your own arm.", "health_delta": -3, "lasting": true}
  · {"decision": "name_is_a_person", "name": "Lucia Fischer", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Warehouse Interior, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "figure_is_one_here", "kind": "figure", "names": ["Figure 2"]}
  · {"decision": "pencilled_in", "names": ["Lucia Fischer"]}
  · {"decision": "sketch_confirmed", "name": "Figure 2", "evidence": "ops"}
  prose end: our weapon. The figure raises its own empty arms in surrender. It's hard to see much more than a hooded shape, but it seems unarmed. You can't afford trouble here, not so close to the coast road and whatever bounty or dangers might lie down that darkened path.

## T66 (16.02s, 0 calls)
  > Keeping the pistol on @K, I ask who she is, what she is doing in here, and tell her to keep her hands where I can see them.
  at Warehouse Interior | gold 220 | hp 20 | energy 14 | +5 min
  die check:persuasion check partial 1d20=4
  · {"decision": "absent_not_an_opponent", "names": ["Lucia Fischer"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["K"]}
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "neutral", "person": "Figure 2", "why": "Most ordinary people, even if they are local, would not point a gun at someone and deman
  · {"decision": "quote_said_by_a_person", "quote": "Your eyes,"}
  · {"decision": "stays_as_shown", "place": "Warehouse Interior", "status": "not_travel"}
  · {"decision": "figure_is_one_here", "kind": "figure", "names": ["Figure 2"]}
  prose end: by your demands, interrupting with a smirk. "Your eyes," they say mockingly. You narrow your eyes suspiciously but lower the gun slightly, still ready to act if needed. The mysterious intruder seems unperturbed by its presence as they stand there in the gloom.

## T67 (9.94s, 0 calls)
  > I'm sick of the games. I hit @K across the jaw with the butt of the pistol.
  at Warehouse Interior | gold 220 | hp 20 | energy 14 | +6 min
  new rows: {"npcs": {"rows": ["#13 Hank"], "writes": [6, 13, 19, 20, 26, 42, 43]}}
  die item:a rusty wrench from the unnamed  item_count trivial 1=1
  die skill:melee skill_gain small 1=1
  die check:melee check critical_success 1d20=20
  · {"decision": "attack_found", "target": {"code": "K", "name": "Figure 2"}, "source": "ask", "skill": "melee", "people": ["K"]}
  · {"decision": "combat_for_aimed_check", "code": "K", "was": "not_combat"}
  · {"decision": "name_is_a_person", "name": "Hank", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Warehouse Interior", "status": "not_travel"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "a rusty wrench from the unnamed figure's pocket ]", "quantity": 1}
  · {"decision": "refused", "item": {"name": "a rusty wrench from the unnamed figure's pocket ]", "tokens": ["rusty", "from", "unnamed", "figure's", "pocket", "wrench"], "outcome": null, "taken_unasked": false}}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  · {"decision": "pencilled_in", "names": ["Hank"]}
  · {"decision": "sketch_identity_asked", "name": "Lucia Fischer", "asked": ["K"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Lucia Fischer", "evidence": "prose_name"}
  prose end: gainst a wall, holding his jaw. Your blow catches the figure [[K]] full on. Behind her, a large Rottweiler strains at its leash, eyeing you warily. You turn your attention to the unnamed figure. Blood trickles from the corner of his mouth as he winces in pain.

## T68 (10.68s, 0 calls)
  > I keep the pistol on @K and tell the dog walker to hold her Rottweiler back. Then I ask the man on the ground what he wanted in here.
  at Warehouse Interior | gold 220 | hp 20 | energy 14 | +5 min
  die check:persuasion check success 1d20=10
  · {"decision": "absent_not_an_opponent", "names": ["Lucia Fischer"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["K"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "Most people in the situation would not object to being asked what they were doing in the store."}
  · {"decision": "quote_said_by_a_person", "quote": "Hold your Rottweiler, lady! I don't need a fight right now."}
  · {"decision": "stays_as_shown", "place": "Warehouse Interior", "status": "not_travel"}
  · {"decision": "figure_is_one_here", "kind": "figure", "names": ["Figure 2"]}
  · {"decision": "sketch_identity_asked", "name": "Hank", "asked": ["L", "K"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Hank", "evidence": "figure_alias"}
  prose end: parse overhead lights. Lucia hesitates for a moment, then calls her pet over and takes its leash. "Alright," the unnamed figure says with a shrug, as if this encounter was nothing more than a minor inconvenience. "I was just passing through. What do you want?"

## T69 (11.6s, 0 calls)
  > I lower the pistol and ask the man if he saw a caravan headed north to the Glassfields a month ago, my brother Teo was with it.
  at Warehouse Interior | gold 220 | hp 20 | energy 14 | +5 min
  die check:persuasion check success 1d20=17
  · {"decision": "absent_not_an_opponent", "names": ["Lucia Fischer"], "named_in_line": false}
  · {"decision": "attack_target_unknown_noun", "noun": "man", "minted": false, "target": null, "not_the_lines": null}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "A few people might recognize the name Teo or the description of the caravan. Most would not have any info
  · {"decision": "where_ended_not_confirmed", "answer": "outside Warehouse Interior, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "figure_is_known_person", "hint": "an older man"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end:  nods grimly. "Plenty of trouble out there. The usual - raiders, scavengers, even a couple of rival gangs trying to move in on each other's turf. I'd steer clear if I were you." As the conversation ends, Hank [[M]] steps away from you and returns to his crate.

## T70 (12.3s, 0 calls)
  > I thank Hank, put the pistol away, and leave the warehouse, heading back to Rustwater #L1 to report to Darryl.
  at Warehouse Interior -> Rustwater | gold 220 | hp 20 | energy 14 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["M", "K"]}
  · {"decision": "place_bound_by_reference", "code": "L1", "place": "Rustwater", "words": "Rustwater", "how": "typed_and_named"}
  · {"decision": "noun_is_no_figure", "kind": "call", "by": "ask", "first": false, "check": null}
  · {"decision": "player_code_travel", "code": "L1", "destination": "Rustwater", "replaced": "#L1"}
  prose end: ll their hauls. You pass the usual mix of people out for an evening stroll or headed home from work. As you near Darryl [[J]]'s place, you see his neon sign flickering in the distance above the door: "CAPS & CARGO: WE MOVE WHAT YOU Gotta" You head on inside...

## T71 (12.11s, 0 calls)
  > I walk up to Darryl @J, tell him I got into the warehouse and searched it, found no one dangerous, and ask him for the 150 caps for the job.
  at Rustwater | gold 220 | hp 20 | energy 14 | +5 min
  die check:persuasion check success 1d20=13
  · {"decision": "absent_not_an_opponent", "names": ["Glen"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Darryl", "why": "Darryl is satisfied with the report and pays as expected."}
  · {"decision": "offer_names_no_task", "title": "Warehouse Search", "line": "No one dangerous was there. So what about those 150 caps for the job?"}
  · {"decision": "common_noun_names_known_place", "noun": "warehouse", "place": "Warehouse Interior"}
  · {"decision": "common_noun_names_known_place", "noun": "warehouse", "place": "Warehouse Interior"}
  · {"decision": "common_noun_names_known_place", "noun": "warehouse", "place": "Warehouse Interior"}
  · {"decision": "common_noun_names_known_place", "noun": "warehouse", "place": "Warehouse Interior"}
  · {"decision": "server_move_not_shown", "destination": "Warehouse Interior", "rule": "player_input"}
  prose end: You approach Darryl [[J]], who stands at the paymaster's table. "I made it into that warehouse and searched it," you tell him. "No one dangerous was there." He listens, his expression neutral. "So what about those 150 caps for the job?"

## T72 (9.49s, 0 calls)
  > Darryl, the job is done. Count out the 150 caps you promised and hand them to me.
  at Rustwater | gold 220 | hp 20 | energy 14 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 15, "gold_delta": 0, "money_delta": 0}}
  · {"decision": "payout_refused", "quest": "CAPS & CARGO: WE MOVE WHAT YOU Gotta (accept)", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: g out 150 caps on a greasy palm, sorting through bottlecaps glinting in the lamplight. He flips one up and catches it deftly as you approach. "Here you go then," he says, pressing the cap into your hand with exaggerated care. "I'm not made of money, you know."

## T73 (14.52s, 0 calls)
  > I look at what he gave me. I say that was one cap, not 150, and ask Darryl to pay me the full 150 for clearing the warehouse as agreed.
  at Rustwater | gold 220 | hp 20 | energy 14 | +5 min
  die check:persuasion check success 1d20=12
  · {"decision": "absent_not_an_opponent", "names": ["Glen"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Darryl", "why": "Most paymasters would honor the agreed payment, but a few might try to shortchange the worke
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "period_before_tag", "text": "r.\" you say"}
  prose end: y either," you say. Darryl [[J]] frowns but reaches into his pocket, pulling out more caps. "I'll give you the rest once you show me proof that warehouse is clear." He hands over a few more caps, making your total payment about half what he originally offered.

## T74 (14.24s, 0 calls)
  > I tell Darryl I will show him the pistol I found and take it out, then I use Live Wire Sense on the lamp over his table to see if it has power.
  at Rustwater | gold 220 | hp 20 | energy 14 | +6 min
  die skill:Live Wire Sense skill_gain small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"I'll give you the rest once you show me proof that warehouse is clear,\" he says, eyeing the pistol you've just pulled o"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  prose end: ch. You hold it up for him to see and then carefully examine the lamp hanging over his table with your father's multimeter. The bulb flickers but holds a charge. Darryl [[J]] raises an eyebrow at your find. "A working lamp like that is worth some extra coins."

## T75 (16.41s, 0 calls)
  > I offer to sell Darryl the rusted tools for twelve caps.
  at Rustwater | gold 220 | hp 20 | energy 14 | +6 min
  · {"decision": "attack_target_absent", "absent": {"code": "J", "name": "Darryl", "place": "L2", "place_name": "Lucky Comet Garage", "dead": false}, "rolled": false, "not_the_lines": null}
  prose end: en better days." "In this world, scrap goes far. Or don't I get paid what we discussed for this job?" He chuckles darkly. "I'll pay well enough once you show me that scum's blood on your hands. Now where's the rest of the tools like these you claimed to have?"

## T76 (21.04s, 0 calls)
  > I ask Darryl @J to pay the rest of the 150 caps for the warehouse job, since I cleared it and searched it.
  at Rustwater | gold 220 | hp 20 | energy 14 | +20 min
  die check:persuasion check success 1d20=19
  · {"decision": "absent_not_an_opponent", "names": ["Glen"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Darryl", "why": "A few others might refuse, as they don't want to pay up without getting more details on the 
  · {"decision": "speech_said_before_dropped", "lines": ["\"Look what the storm dragged in,\" he says with a smirk."]}
  · {"decision": "offer_names_no_task", "title": "Clear Warehouse", "line": "You've completed the job, but the danger check is unresolved."}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  prose end: yl [[J]] spots you and saunters over, eyeing your patched tunic. "You've completed the job, but the danger check is unresolved." He looks at you expectantly. You sense there's some tension here - this paymaster seems to have a lot riding on these salvage runs.

## T77 (15.01s, 0 calls)
  > I tell Darryl I'll go out and deal with whatever danger is in the dead suburbs, and ask what I should look for.
  at Rustwater | gold 220 | hp 20 | energy 15 | +5 min
  new rows: {"events": {"rows": ["#8 Stormy Night"], "writes": [16]}, "gm_events": {"rows": ["#14 The player accepts the unresolved danger check and goes out into the stormy night to resolve it."], "writes": [17]}}
  die check:persuasion check success 1d20=16
  · {"decision": "absent_not_an_opponent", "names": ["Glen"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Darryl", "why": "A few brave souls might take on the dangerous task, but most would refuse due to the high ri
  · {"decision": "speech_said_before_dropped", "lines": ["\"Well now,\" he says, \"look what the storm dragged in. You've completed the job, but the danger check is unresolved.\""]}
  · {"decision": "name_is_a_person", "name": "Mara", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "received_coin_counted", "amount": 150, "span": "hands you 150 bottle-cap coins from a grimy pouch"}
  · {"decision": "received_coin_unsummed_held", "size": null, "over_cap": 150, "span": "hands you 150 bottle-cap coins from a grimy pouch"}
  · {"decision": "coin_amount_not_an_item", "item": "bottle-cap coins", "amount": "bottle-cap coins", "coin": "coins"}
  · {"decision": "settled", "detail": {"source": "received_coin_unsummed_held", "gold_delta": 0, "offer": null, "money_delta": 0}}
  prose end: ings out there too. Scavengers, mutants - they all come sniffing around when the rains start." He hands you 150 bottle-cap coins from a grimy pouch. "This should cover the rest of your fee," he says. "And maybe keep some bullets to spare. Good luck out there."

## T78 (8.74s, 0 calls)
  > I leave Rustwater by the main gate and walk the old interstate into the dead suburbs, looking for raiders or anything dangerous, pistol in hand.
  at Rustwater -> Outside Rustwater | gold 220 | hp 20 | energy 15 | +6 min
  new rows: {"locations": {"rows": ["#8 Outside Rustwater"], "writes": [9, 11]}}
  die check:perception check success 1d20=18
  · {"decision": "absent_not_an_opponent", "names": ["Glen"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "narration_code_skipped", "code": "L1", "why": "origin_or_denied"}
  · {"decision": "outside_place_made", "name": "Outside Rustwater", "outside_of": "Rustwater"}
  · {"decision": "move_from_prose", "destination": "Outside Rustwater", "kind": "outside", "status": "unresolved"}
  prose end: d suburbs. The occasional hoot of an owl or rustle in the brush is your only company. Your pistol feels solid in hand as you scan the gloom for any signs of movement - raiders or scavengers out past curfew. There's no telling what dangers lurk here after dark.

## T79 (13.31s, 0 calls)
  > I follow the interstate north, checking the wrecked cars and the ditches for movement, and call out to see if anything answers.
  at Outside Rustwater | gold 220 | hp 20 | energy 15 | +6 min
  new rows: {"npcs": {"rows": ["#14 Olivia Haddad"], "writes": [9, 34]}}
  · {"decision": "name_is_a_person", "name": "Olivia Haddad", "by": "ask", "why": "op_person"}
  · {"decision": "place_only_spoken_of", "place": "Outside Garage", "person": "Olivia Haddad"}
  · {"decision": "dropped_move_place_unstored", "name": "Outside Garage"}
  · {"decision": "filed_at_player_place", "code": "N", "name": "Olivia Haddad", "why": "spoken_of"}
  · {"decision": "pencilled_in", "names": ["Olivia Haddad"]}
  prose end: ting up as it beats down on your worn boots. You call out into the darkness but there is only the sound of the rain to reply. There's movement in the ditch ahead - a figure huddled under a tarpaulin. "Who goes there?" they shout, raising their head cautiously.

## T80 (15.59s, 0 calls)
  > I keep the pistol on the figure in the ditch and say I'm Juno from Rustwater, and ask who she is and if she has seen raiders or a caravan from the Glassfields.
  at Outside Rustwater | gold 220 | hp 20 | energy 15 | +5 min
  new rows: {"gm_events": {"rows": ["#15 The scavenger seems wary of you despite your friendly tone. She's hungry and tired, but not a threat."], "writes": [14]}}
  die check:persuasion check success 1d20=17
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "Most people in this situation would be too afraid or distracted to refuse a stranger's request, especiall
  · {"decision": "place_left_not_destination", "place": "Rustwater"}
  · {"decision": "place_left_not_destination", "place": "Rustwater"}
  · {"decision": "name_is_a_person", "name": "Jenna", "by": "ask", "why": "op_person"}
  · {"decision": "place_left_not_destination", "place": "Rustwater"}
  · {"decision": "place_left_not_destination", "place": "Rustwater"}
  · {"decision": "place_left_not_destination", "place": "Rustwater"}
  · {"decision": "gain_without_coin_dropped", "stated": "none", "why": "the prose shows no coin reaching the player"}
  · {"decision": "name_only_spoken_of", "name": "Jenna"}
  · {"decision": "settled", "detail": {"source": "gain_without_coin_dropped", "gold_delta": 0, "offer": null, "money_delta": 0}}
  · {"decision": "figure_referred_back_none_here", "kind": "figure"}
  · {"decision": "sketch_confirmed", "name": "Olivia Haddad", "evidence": "conversation"}
  prose end: een either," she continues, gesturing vaguely towards Glassfields with her chin before lowering her hands back to her lap. "Just scavvied this ditch to stay out of the rain." She shivers, hugging her elbows as if to ward off a chill despite the storm's warmth.

## T81 (14.16s, 0 calls)
  > I lower the pistol, thank Jenna, and tell her I'm heading north up the interstate toward the Glassfields to find my brother Teo.
  at Outside Rustwater | gold 220 | hp 20 | energy 15 | +6 min
  new rows: {"quests": {"rows": ["#8 Garbage Collection"], "writes": [28, 29, 30]}, "quest_steps": {"rows": ["#8 clearing out the old factory west of here"], "writes": [31]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["N"]}
  · {"decision": "new_place_not_shown", "name": "the old interstate north of Rustwater"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "pay_owed", "quest": "Q8", "gold": 150, "giver": "Olivia Haddad", "promised": "150 caps"}
  prose end: call back to her, "but I'm in a hurry. Maybe next time!" Olivia Haddad [[N]] nods and waves you off as you turn and continue up the interstate. The rain keeps falling and you push on into the night towards the Glassfields, pistol at your side and radio silent.

## T82 (9.88s, 0 calls)
  > I keep walking north along the interstate, staying near the wrecks, and watch for raiders or mutated animals ahead.
  at Outside Rustwater | gold 220 | hp 20 | energy 15 | +6 min
  new rows: {"gm_events": {"rows": ["#16 Consider revealing a dangerous encounter or interesting find that moves the investigation forward."], "writes": [11]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["N"]}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: re. They haven't stirred at your approach. Perhaps they're asleep or just don't want any trouble. Ahead, you see lights flickering in the distance - probably headlights on one of the vehicles pulled off onto the shoulder. The road winds on into the darkness...

## T83 (15.35s, 0 calls)
  > I creep toward the flickering lights on the shoulder, keeping low behind the wrecks, and look to see who or what is there.
  at Outside Rustwater | gold 220 | hp 20 | energy 14 | +6 min
  die check:stealth check critical_failure 1d20=3
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["N"]}
  · {"decision": "gain_without_coin_dropped", "stated": "small", "why": "the prose shows no coin reaching the player"}
  · {"decision": "settled", "detail": {"source": "gain_without_coin_dropped", "gold_delta": 0, "offer": null, "money_delta": 0}}
  · {"decision": "figure_is_listed_person", "hint": "A figure"}
  prose end: as proof of good intent. Olivia's eyes flicker over the bits of metal before she nods once and steps back into her hiding spot. "Safe journey then." She pauses thoughtfully. "You wouldn't happen to have any spare food, would you? I haven't had a meal in days."

## T84 (17.69s, 0 calls)
  > I keep my hand off the trigger, tell @N I have no food and I won't pay a toll to walk a public road, and ask her to put her weapon down.
  at Outside Rustwater | gold 220 | hp 20 | energy 14 | +5 min
  new rows: {"npcs": {"rows": ["#15 Daniela"], "writes": [6, 8, 15, 18, 19, 38]}}
  die skill:weapon_art skill_gain trivial 1=1
  die check:persuasion check success 1d20=15
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["N"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Olivia Haddad", "why": "A garbage collector would likely not refuse the request, as it is within their job dut
  · {"decision": "name_is_a_person", "name": "Eli Young", "by": "ask", "why": "op_person"}
  · {"decision": "name_fits_the_sex_shown", "given": "Eli Young", "drawn": "Daniela", "shown": "female"}
  · {"decision": "placed_in_scene", "name": "Daniela", "unknown_place": "[[L8]]", "place": "L8"}
  · {"decision": "pencilled_in", "names": ["Daniela"]}
  prose end: guard slightly. She's in her forties, but still quick on her feet. You sense she could be a valuable contact if you get past her initial hostility. "Alright then," she says at last. "No caps, no food. But I won't let you walk through my patch for free either."

## T85 (11.32s, 0 calls)
  > She won't let me pass, so I swing the butt of my pistol at @N to knock her down and get by.
  at Outside Rustwater | gold 220 | hp 20 | energy 14 | +6 min
  new rows: {"events": {"rows": ["#9 The garbage collector challenges you to fight for passage"], "writes": [17]}}
  die skill:melee skill_gain small 1=1
  die check:melee check success 1d20=17
  · {"decision": "absent_not_an_opponent", "names": ["Daniela"], "named_in_line": false}
  · {"decision": "attack_found", "target": {"code": "N", "name": "Olivia Haddad"}, "source": "ask", "skill": "melee", "people": ["N"]}
  · {"decision": "combat_for_aimed_check", "code": "N", "was": "not_combat"}
  · {"decision": "sketch_confirmed", "name": "Daniela", "evidence": "prose_code"}
  prose end: oks over at Daniela [[O]] and nods towards you. "I told you we'd have trouble with types like her." She turns her attention fully on you now. "Last chance before I get serious, scavenger," Olivia says through gritted teeth. "Are you paying for passage or not?"

## T86 (13.91s, 0 calls)
  > I refuse to pay and swing the butt of my pistol at @N again.
  at Outside Rustwater | gold 220 | hp 20 | energy 14 | +6 min
  new rows: {"gm_events": {"rows": ["#17 yet. Keep an eye on the developing conflict."], "writes": [13]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["N"]}
  · {"decision": "meta_leak_repaired", "why": "script_label", "text": "Olivia Haddad [[N]], Olivia Haddad [[N]]"}
  prose end: hance before I-" She cuts off as a gunshot echoes from up the alley. Two more shots follow in quick succession. Olivia crouches lower under her tarp, motioning for you to do the same. Olivia Haddad [[N]] says, "Sounds like things are getting lively out there."

## T87 (11.72s, 0 calls)
  > I leave Olivia and move toward the gunshots, pistol ready, staying behind cover, to see who is shooting.
  at Outside Rustwater | gold 220 | hp 19 (-1) | energy 14 | +6 min
  inv - ['antique pistol x1']
  new rows: {"npcs": {"rows": ["#16 Figure 3", "#17 Figure 4"], "writes": [14, 15, 18, 19, 37]}}
  die check:ranged check failure 1d20=5
  · {"decision": "absent_not_an_opponent", "names": ["Daniela"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["N"]}
  · {"decision": "name_is_a_person", "name": "Carlos Ito", "by": "ask", "why": "op_person"}
  · {"decision": "give_taken_from_line", "item": "antique pistol"}
  · {"decision": "given_as_asked", "item": "antique pistol", "quantity": 1}
  · {"decision": "unnamed_figure_numbered", "name": "Figure 3", "code": "P", "attitude": "neutral", "by": "record"}
  · {"decision": "unnamed_figure_numbered", "name": "Figure 4", "code": "Q", "attitude": "neutral", "by": "record"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "payout_refused", "quest": "accept", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  · {"decision": "pencilled_in", "names": ["Figure 3", "Figure 4"]}
  prose end: ted altercation. One is armed with what appears to be a modified assault rifle, while the other clutches a makeshift shiv fashioned from scrap metal. Their voices are raised in anger, and it's clear that this confrontation could quickly escalate into violence.

## T88 (17.16s, 0 calls)
  > I shout at the man with the assault rifle to drop it, then rush him and punch him in the face.
  at Outside Rustwater | gold 220 | hp 19 | energy 12 | +6 min
  new rows: {"npcs": {"rows": ["#18 in quotes."], "writes": [1, 2, 15, 27, 28, 33, 53]}, "locations": {"rows": ["#10 With A Place Code"], "writes": [22]}, "events": {"rows": ["#10 a"], "writes": [23]}, "gm_events": {"rows": ["#18 quotes what would trigger it then in quotes a private note for later."], "writes":
  die item:in quotes then item_count trivial 1=1
  die item:in quotes then item_count trivial 1=1
  die skill:in quotes then skill_gain small 1=1
  · {"decision": "attack_target_unknown_noun", "noun": "man", "minted": false, "target": null, "not_the_lines": null}
  · {"decision": "kind_unread", "name": "in quotes.", "why": "op_person", "reply": "In this text,"}
  · {"decision": "noun_is_no_figure", "kind": "square", "by": "ask", "first": false, "check": null}
  · {"decision": "new_place_not_shown", "name": "in quotes then a"}
  · {"decision": "repeated_grant_dropped", "item": "in quotes then", "via": "take_read_as_gain"}
  · {"decision": "refused", "item": {"name": "in quotes then", "tokens": ["quotes", "then"], "outcome": null, "taken_unasked": false}}
  · {"decision": "figure_referred_back_none_here", "kind": "man"}
  · {"decision": "pencilled_in", "names": ["in quotes."]}
  prose end: oyed. "Bloody hell! You really think I'm going to stand for this kind of thing? I've got no use for you causing trouble!" The two figures exchange a look. It seems they are not [[E6]] eager to press their luck against your weapon after being caught in the act.

## T89 (8.36s, 0 calls)
  > I grab the dropped rifle from the ground and keep it aimed at the two figures, telling them to back off.
  at Outside Rustwater | gold 220 | hp 19 | energy 12 | +6 min
  inv + ['rifle aimed x1']
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["P", "Q"]}
  prose end:  But there's plenty more where that came from. You really think it's safe to just... rifle in hand?" She pauses and frowns slightly. "I suppose I should thank you for keeping watch. Or is there a charge for the service?" Her tone is dry, but her eyes are wary.

## T90 (17.82s, 0 calls)
  > I aim the rifle at the figure with the scrap shiv and pull the trigger.
  at Outside Rustwater | gold 220 | hp 19 | energy 11 | +-1434 min
  new rows: {"quests": {"rows": ["#9 A name to ask after"], "writes": [18, 19, 20]}, "quest_steps": {"rows": ["#9 A name to ask after"], "writes": [21]}}
  die check:melee check success 1d20=14
  · {"decision": "attack_found", "target": {"code": "P", "name": "Figure 3"}, "source": "ask", "skill": "melee", "people": ["P", "Q"]}
  · {"decision": "combat_for_aimed_check", "code": "P", "was": "not_combat"}
  · {"decision": "offer_names_no_task", "title": "Work for Keep", "line": "I've got nothing left to trade, But I'll do work for my keep."}
  · {"decision": "noun_is_no_figure", "kind": "cautiously", "by": "ask", "first": false, "check": null}
  · {"decision": "role_kept", "name": "Olivia Haddad", "kept": "garbage collector", "given": "local"}
  · {"decision": "figure_ambiguous", "kind": "figure", "here": ["Figure 3", "Figure 4"]}
  · {"decision": "figure_is_one_here", "kind": "figure", "names": ["Figure 3", "Figure 4"]}
  · {"decision": "payout_refused", "quest": "step_done", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  · {"decision": "sketch_identity_asked", "name": "Figure 3", "asked": ["O", "N"], "answer": "N", "raw": "{'answer': 'N'}"}
  · {"decision": "sketch_merge_unsupported", "name": "Figure 3", "answered": "N", "known": "Olivia Haddad"}
  · {"decision": "sketch_confirmed", "name": "Figure 3", "evidence": "ops"}
  · {"decision": "sketch_identity_asked", "name": "Figure 4", "asked": ["O", "N"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Figure 4", "evidence": "ops"}
  prose end: 'll get started right away," they say, starting to turn towards the warehouse entrance. "You can watch me work from there?" You keep your gun up and your eyes on them until they disappear into the shadows of the old building. Your strike hits the figure [[P]].

## T91 (11.0s, 0 calls)
  > I fire the rifle at @P again, aiming for his leg, to stop him.
  at Outside Rustwater | gold 220 | hp 19 | energy 10 | +6 min
  new rows: {"npcs": {"rows": ["#19 in quotes. May add"], "writes": [10, 15, 16, 19, 23, 24, 39, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83]}}
  die check:ranged check partial 1d20=12
  · {"decision": "absent_not_an_opponent", "names": ["Daniela", "in quotes."], "named_in_line": false}
  · {"decision": "attack_ask_aim_only", "codes": ["N", "Q"]}
  · {"decision": "attack_found", "target": {"code": "P", "name": "Figure 3"}, "source": "ask", "skill": "ranged", "people": ["P"]}
  · {"decision": "combat_for_aimed_check", "code": "P", "was": "not_combat"}
  · {"decision": "combat_follows_attack_check", "code": "P", "check_outcome": "partial", "was": "hit", "now": "glancing_hit", "damage": 2}
  · {"decision": "name_is_a_person", "name": "in quotes. May add", "by": "ask", "why": "op_person"}
  · {"decision": "placed_in_scene", "name": "in quotes. May add", "unknown_place": "followed by a known place's code", "place": "L8"}
  · {"decision": "unnamed_figure_numbered", "name": "Figure 5", "code": "T", "attitude": "neutral", "by": "record"}
  · {"decision": "pencilled_in", "names": ["in quotes. May add", "Figure 5"]}
  · {"decision": "merged_person", "merged": "Figure 5, figure, Someone at the edge of the scene.", "into": "in quotes. May add, followed by their job"}
  · {"decision": "sketch_twin_collapsed", "name": "Figure 5", "kept": "in quotes. May add", "why": "beyond_figures_shown"}
  prose end: r aim shifts, taking into account the new threat, and you carefully line up your sights on this newcomer who has boldly stepped out to confront you. You squeeze the trigger - The gun clicks as it runs out of ammo. The second figure lunges for you with a knife.

## T92 (13.03s, 0 calls)
  > I dodge the knife and punch the figure with the knife, Figure 4 @Q, hard in the stomach.
  at Outside Rustwater | gold 220 | hp 19 | energy 8 | +6 min
  die skill:melee skill_gain small 1=1
  die check:melee check failure 1d20=7
  · {"decision": "attack_found", "target": {"code": "Q", "name": "Figure 4"}, "source": "ask", "skill": "melee", "people": ["P", "Q"]}
  · {"decision": "combat_target_cleared", "code": "P", "name": "Figure 3", "why": "roll_aimed_elsewhere", "now": "Q"}
  · {"decision": "combat_for_aimed_check", "code": "Q", "was": "needs_target"}
  · {"decision": "combat_follows_attack_check", "code": "Q", "check_outcome": "failure", "was": "hit", "now": "miss", "damage": 0}
  · {"decision": "offer_names_no_task", "title": "Garbage Collect", "line": "Oi! That's my work! No one touches my patch without my say-so."}
  · {"decision": "name_is_a_person", "name": "Felipe Ibrahim", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "knife", "by": "ask", "first": false, "check": null}
  · {"decision": "band_money_voided", "model": -110, "why": "no sum stated in the line or the prose; the die does not size money"}
  · {"decision": "figure_ambiguous", "kind": "figure", "here": ["Figure 3", "Figure 4"]}
  · {"decision": "figure_is_one_here", "kind": "figure", "names": ["Figure 3", "Figure 4"]}
  prose end: lms to show you mean no harm. The shadows cast by the abandoned buildings loom over the tense scene. Olivia remains on guard, her hand still clutching a knife of her own. The night air is cool against your skin as you stand firm, ready for whatever comes next.

## T93 (12.39s, 0 calls)
  > I swing my fist at Figure 3 @P again to finish him off.
  at Outside Rustwater | gold 220 | hp 18 (-1) | energy 8 | +6 min
  new rows: {"locations": {"rows": ["#11 dumpster alley SUMMARY:"], "writes": [13, 41]}, "events": {"rows": ["#11 You were led deeper into the dumpsters by Olivia Haddad after knocking out an unnamed figure."], "writes": [14]}}
  die player.health_delta 1d4=-1 (turn_bands)
  die check:melee check success 1d20=18
  · {"decision": "absent_not_an_opponent", "names": ["Daniela", "in quotes.", "in quotes. May add"], "named_in_line": true}
  · {"decision": "attack_ask_aim_only", "codes": ["N", "Q"]}
  · {"decision": "attack_found", "target": {"code": "P", "name": "Figure 3"}, "source": "ask", "skill": "melee", "people": ["P"]}
  · {"decision": "combat_for_aimed_check", "code": "P", "was": "not_combat"}
  · {"decision": "name_is_a_person", "name": "garbage collector", "by": "ask", "why": "op_person"}
  · {"decision": "band_money_voided", "model": -110, "why": "no sum stated in the line or the prose; the die does not size money"}
  · {"decision": "refused", "item": {"name": "cracked drywall fragment", "tokens": ["cracked", "drywall", "fragment"], "outcome": "unshown_loss"}}
  · {"decision": "sketch_faded", "name": "in quotes.", "made": 89, "unmentioned_turns": 5}
  prose end: eels down to check their pulse. "Still breathing," she notes. "But they'll have a nasty concussion by morning if they don't get medical attention soon." She looks up at you. "I'm guessing this isn't the first time you've had to settle a score with your fists?"

## T94 (16.78s, 0 calls)
  > I leave the fight and head back to Rustwater #L1 to get some rest and pay the Ledger.
  at Outside Rustwater -> Rustwater | gold 220 | hp 18 | energy 7 | +8 min
  die check:melee check success 1d20=17
  · {"decision": "absent_not_an_opponent", "names": ["Daniela", "in quotes. May add"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["N", "Q"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"Well that's quite the racket,\" she remarks, gesturing to your still bandaged ribs.", "\"I suppose I should be grateful you didn't wake the whole neighborhood.\""]}
  · {"decision": "place_bound_by_reference", "code": "L1", "place": "Rustwater", "words": "Rustwater", "how": "typed_and_named"}
  · {"decision": "player_code_travel", "code": "L1", "destination": "Rustwater", "replaced": ""}
  · {"decision": "where_ended_not_confirmed", "answer": "at Rustwater", "confirm": "Yes, you are"}
  · {"decision": "role_kept", "name": "Olivia Haddad", "kept": "garbage collector", "given": "local"}
  prose end: r to where she's set down her trash. "Help me finish up here and I'll buy you a drink. That's the deal," she says, taking another puff from her cigarette. "But if you're just gonna run off like last time - no hard feelings but I ain't playing that game again."

## T95 (11.26s, 0 calls)
  > I tell Olivia no thanks, then go find Darryl @J and count out 40 caps to pay down my Ledger debt.
  at Rustwater | gold 220 -> 216 | hp 18 | energy 7 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "settled", "detail": {"source": "prose_paid", "gold_delta": -4, "offer": 4, "model": -4, "money_delta": -40}}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "declined_by_player", "quest": "Q3", "was": "offered"}
  prose end: nces at it and nods once. "Ledger's not gonna like this much," he comments, tucking the caps into his pocket. "But I'm a man of my word." He pushes over a ledger book with a stamp that reads 'Salvage Run Payments'. "You'll need to sign here next to your name,"

## T96 (15.23s, 0 calls)
  > I ask Glen @A for a flask of clean water and offer him eight caps for it.
  at Rustwater | gold 216 | hp 18 | energy 7 | +5 min
  die item:a flask of clean water item_count small 1=1
  die check:persuasion check success 1d20=18
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "J"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Glen", "why": "Glen is usually willing to help travelers for a price, but not with something as basic as wate
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "refused", "item": {"name": "a flask of clean water", "tokens": ["clean", "water", "flask"], "outcome": null, "taken_unasked": false}}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.8, "gold_delta": 0, "money_delta": 0}}
  · {"decision": "sketch_faded", "name": "in quotes. May add", "made": 92, "unmentioned_turns": 5}
  prose end: You approach Glen [[A]], the gate guard. "Glen," you say, "I could really use a flask of clean water. How about eight caps for it?" He considers your offer. Glen [[A]] = Glen [[A]] (@Cglen, A, NPC)

## T97 (13.93s, 0 calls)
  > I hand Glen @A the eight caps and take the flask of clean water from him.
  at Rustwater | gold 216 | hp 18 | energy 5 | +25 min
  die check:athletics check failure 1d20=2
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "J"]}
  · {"decision": "noun_is_no_figure", "kind": "drink", "by": "word_class", "why": "act noun"}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes"}
  · {"decision": "give_not_applied", "why": "the prose hands it back or refuses it"}
  · {"decision": "settled", "detail": {"source": "prose_paid", "gold_delta": -0.8, "offer": null, "model": null, "money_delta": -8}}
  prose end: finish drinking. "You know," he says thoughtfully, "the water here is better than some folks would have you believe. But then, they wouldn't want too many knowing that now, would they?" He chuckles and shakes his head. "This life...it's got its ups and downs."

## T98 (10.17s, 0 calls)
  > !wait 480 sleep
  at Rustwater | gold 216 | hp 20 (+2) | energy 15 | +480 min
  · {"decision": "wait_turn_not_read", "gate_reason": "marks"}
  · {"decision": "noun_is_no_figure", "kind": "room", "by": "ask", "first": false, "check": null}
  · {"decision": "figure_is_one_here", "kind": "guard", "names": ["Glen"]}
  · {"decision": "wait_turn_offer_dropped", "new": [], "marks": ["Scavenge for junk"]}
  prose end: o seems particularly eager to greet you or make conversation. Making your way past the sleeping forms and the early risers, you reach the edge of town where a guard stands watch at the entrance. "Morning," he says with a nod as you approach him. "Heading out?"

## T99 (14.33s, 0 calls)
  > I tell the guard I'm looking for my brother Teo, who left a month ago with the caravan to the Glassfields, and ask if he has heard anything.
  at Rustwater | gold 216 | hp 20 | energy 15 | +5 min
  die check:persuasion check success 1d20=7
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "J"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Glen", "why": "The guard Glen is unlikely to refuse a request from someone looking for a missing family membe
  · {"decision": "name_is_a_person", "name": "Sofia Kaur", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: 'm looking for my brother Teo. He left a month ago with the caravan to the Glassfields. Have you heard anything?" Glen [[A]] shakes his head. "Can't say I have," he replies. "The caravans come through every week or so, but I don't keep track of who's on them."

## T100 (8.63s, 0 calls)
  > I use Live Wire Sense with my multimeter on the gate's wiring to see if it still has power.
  at Rustwater | gold 216 | hp 20 | energy 14 | +6 min
  · {"decision": "noun_is_no_figure", "kind": "barrier", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "current", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "figure_is_listed_person", "hint": "The gate guard"}
  prose end: ostile this time. The green LED on the multimeter lights up and you can feel a weak electrical current flowing through the gate's wiring. It's still live but barely - probably enough to keep the gates open when powered, but not [[E6]] enough for anything else.

100 turns: median 13.0s mean 13.4s max 23.5s; model calls median 0.0
