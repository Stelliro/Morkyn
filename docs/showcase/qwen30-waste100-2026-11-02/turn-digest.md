
## T1 (55.43s, 0 calls)
  > I walk up to Zeke and ask him what he means, I live here and run salvage for the Ledger.
  at Rustwater | gold 12 | hp 20 | energy 16 | +8 min
  die check:persuasion check success 1d20=11
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Zeke Gupta", "why": "He's just asking for clarification."}
  · {"decision": "name_is_a_person", "name": "Wen Costa", "by": "ask", "why": "op_person"}
  · {"decision": "destination_is_a_person", "name": "Zeke"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*live*"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: the words. “But the Ledger don’t pay people like you. Not unless they’re dead.” He leans forward slightly, voice dropping. “They send runners who don’t come back. Or they do—but not with what they brought.” A pause. Then: “You know why they call it ‘salvage’?”

## T2 (38.19s, 0 calls)
  > I tell @A I do not know, and ask him where I can find the salvage board.
  at Rustwater | gold 12 | hp 20 | energy 16 | +5 min
  die check:persuasion check failure 1d20=2
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Zeke Gupta", "why": "He is a janitor and likely has no knowledge of the salvage board."}
  · {"decision": "noun_is_no_figure", "kind": "eyebrow", "by": "ask", "first": false, "check": null}
  · {"decision": "unshown_named_move_dropped", "destination": "Daily Comet Deli", "line": "i tell @a i do  , and  .", "why": "prose_only_points_at_it"}
  · {"decision": "where_ended_not_confirmed", "answer": "at Daily Comet Deli", "confirm": "Yes."}
  prose end: ough a grimy window. The air smells of old coffee and rusted metal. A half-empty bottle lies near the trash bin, its label peeled to reveal only “Comet” in faded green letters. You step past him into the narrow corridor leading toward the deli’s rear entrance.

## T3 (42.53s, 0 calls)
  > I look at the salvage board and read what jobs are posted.
  at Rustwater | gold 12 | hp 20 | energy 15 | +15 min
  new rows: {"locations": {"rows": ["#3 Daily Compass Deli"], "writes": [10, 11]}, "quests": {"rows": ["#1 Repair water pump"], "writes": [35, 36, 37, 38]}, "quest_steps": {"rows": ["#1 Repair broken water pump at 3rd Street Well"], "writes": [39]}}
  die check:investigation check failure 1d20=4
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "quote_not_said_by_a_person", "quote": "Repair broken water pump at 3rd Street Well \u2014 pay: 12 bottle caps,"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "named_in_passing_recorded", "name": "Daily Compass Deli", "kind": "diner", "parent": 1}
  · {"decision": "quote_seeds_no_one", "quote": "Repair broken water pump at 3rd Street Well \u2014 pay: 12 bottle caps,"}
  · {"decision": "giver_is_the_speaker", "title": "Repair water pump", "parser_giver": "", "speaker": "Zeke Gupta"}
  · {"decision": "pay_owed", "quest": "Q1", "gold": 1, "giver": "Zeke Gupta", "promised": "12 bottle caps"}
  prose end: t line is barely legible, smudged by rain or something darker. Zeke Gupta [[A]], the janitor, leans against the wall nearby with his broom resting on the ground, watching you without moving. His eyes flicker toward your hands as you read, but he doesn’t speak.

## T4 (65.93s, 0 calls)
  > I tell @A I will take the pump repair job at 3rd Street Well, and ask what it pays.
  at Rustwater | gold 12 | hp 20 | energy 15 | +15 min
  die check:persuasion check critical_success 1d20=20
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "dismissive", "person": "Zeke Gupta", "why": "It's a dangerous job with no safety gear provided."}
  · {"decision": "noun_is_no_figure", "kind": "rhythm", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "coin_amount_not_an_item", "item": "24 bottle caps", "amount": "24 bottle caps", "coin": "bottle caps", "units": 24}
  · {"decision": "sketch_confirmed", "name": "Chris Watanabe", "evidence": "prose_code"}
  prose end: ing either. Chris Watanabe [[B]], the young courier in his faded jacket, leans silently by the door, watching. The only sound now is Zeke’s breath as he watches you decide whether to turn and walk out—or stay where you are, already halfway into your next move.

## T5 (52.75s, 0 calls)
  > I head out to the 3rd Street Well to look at the pump.
  at Rustwater -> 3rd Street Well | gold 12 | hp 20 | energy 15 | +6 min
  new rows: {"locations": {"rows": ["#4 3rd Street Well"], "writes": [9, 10, 11]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "deed_not_a_task_phrase", "title": "Repair water pump", "why": "not_a_phrase", "answer": "head out to the 3rd Street Well to look at the pump", "sentence": "The silence between you two stretches too long."}
  · {"decision": "name_is_a_person", "name": "Gemma Tanaka", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "faint", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "cough", "by": "ask", "first": false, "check": null}
  · {"decision": "walk_inside_another_intent", "primary": "investigation", "destination": "(new place)"}
  prose end: anished.” His gaze lingers on your knees, then flicks to the pump again. You glance at the sky—still clear, but the sun is climbing higher now. The silence between you two stretches too long. Then Zeke shifts his weight. “You’re not gonna try anyway, are you?”

## T6 (46.07s, 0 calls)
  > I use Live Wire Sense on the wire coil beneath the pump.
  at 3rd Street Well | gold 12 | hp 20 | energy 14 | +6 min
  new rows: {"npcs": {"rows": ["#3 Chiara Novak"], "writes": [12, 18, 37, 38, 43]}}
  · {"decision": "name_is_a_person", "name": "Chiara Novak", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "shadow", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "not_travel"}
  · {"decision": "placed_in_scene", "name": "Chiara Novak", "unknown_place": "3rd Street Well [[L4]]", "place": "L4"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*were*"}
  · {"decision": "pencilled_in", "names": ["Chiara Novak"]}
  · {"decision": "sketch_identity_asked", "name": "Chiara Novak", "asked": ["B", "A"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Chiara Novak", "evidence": "locations.keeper_npc_id"}
  · {"decision": "pronouns_pinned_on_first_scene", "pinned": [{"name": "Chiara Novak", "pronouns": "she"}]}
  prose end: uckle. “This crack’s older than the well. The power line ran through here once, but that pipe got buried years ago. What you’re holding is dead wire—waste.” She pauses, then adds: “But if it were live… I’d know what to do.” Her gaze lingers on your multimeter.

## T7 (58.03s, 0 calls)
  > I ask Chiara what she would do if the wire were live, and whether she will help me fix the pump for a cut of the pay.
  at 3rd Street Well | gold 12 | hp 20 | energy 14 | +5 min
  new rows: {"gm_events": {"rows": ["#1 Rumors thicken away from the player; loyalties may shift before the next meeting."], "writes": [31]}}
  die item:valve item_count small 1=1
  die check:persuasion check success 1d20=12
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Chiara Novak", "why": "Risk of electrocution makes most reluctant"}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "not_travel"}
  · {"decision": "refused", "item": {"name": "valve", "tokens": ["valve"], "outcome": null, "taken_unasked": false}}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*was*"}
  · {"decision": "unowned_weapon_dropped", "why": "unowned_tool_phrase", "weapon": "crowbar", "text": "You look up from the tangled wires at Chiara Novak [[C]], who\u2019s leaned over the access panel with a crowbar resting 
  prose end: cing toward the ceiling. “You want a share? Then bring me what’s missing — a working valve from the east feed. That’s how it works here. No favors. Only trade.” The hum of the pumps stutters again—low and wet, as if the machine itself is coughing in its sleep.

## T8 (68.24s, 0 calls)
  > I tell @C I will bring her a valve, and ask where the east feed is.
  at 3rd Street Well | gold 12 | hp 20 | energy 14 | +5 min
  new rows: {"quests": {"rows": ["#2 Bring Valve Up Clean"], "writes": [38, 39, 40, 43]}, "quest_steps": {"rows": ["#2 bring it up clean. No rust. No debris."], "writes": [41]}}
  die check:persuasion check success 1d20=5
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Chiara Novak", "why": "It's a routine task for a mechanic"}
  · {"decision": "deed_not_a_task_phrase", "title": "Repair water pump", "why": "talk_is_not_work", "answer": "asked about east feed location", "sentence": "I\u2019ve seen a hundred valves clog with silt and call it \u2018re
  · {"decision": "name_is_a_person", "name": "Caleb Duarte", "by": "ask", "why": "op_person"}
  · {"decision": "taken_on_offer", "quest": "Q2", "title": "Bring Valve Up Clean"}
  prose end:  settle. You’re standing at a decision point: go down into the dark with no light but your own hand and what little faith you’ve got left—or wait for someone else to risk it. Chiara’s watching you now, not moving, not pushing. She knows which choice is harder.

## T9 (45.11s, 0 calls)
  > I climb down into the collapsed tunnel under the archway to look for the missing valve.
  at 3rd Street Well | gold 12 | hp 20 | energy 12 | +10 min
  die check:perception check critical_success 1d20=21
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "unresolved"}
  · {"decision": "refused", "item": {"name": "ball-valves", "tokens": ["ball", "valve"], "outcome": null, "taken_unasked": false}}
  · {"decision": "meta_leak_repaired", "why": "foreign_script", "text": "valv\u0435"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end:  find anything? That one’s not supposed to be buried.” You reach for the handle, your thumb brushing a faint scratch on the casing. The multimeter flickers once, then steadies. You pull the free with a scrape of metal and rock. It feels heavier than it should.

## T10 (52.93s, 0 calls)
  > I take the valve, put it in my pack, and climb back up to Chiara.
  at 3rd Street Well | gold 12 | hp 20 | energy 10 | +10 min
  die item:pressure gauge item_count small 1=1
  die check:athletics check success 1d20=14
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "noun_is_no_figure", "kind": "metal", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "unresolved"}
  · {"decision": "refused", "item": {"name": "pressure gauge", "tokens": ["pressure", "gauge"], "outcome": null, "taken_unasked": false}}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end:  waits—her hands braced on her hips, oil-stained overalls pulled tight across her frame. Her eyes flick to you, then down at your pack. You don’t speak first. She doesn’t need it. “You brought it up,” she says flatly, not a question. “No debris? No corrosion?”

## T11 (65.53s, 0 calls)
  > I hand the valve to @C and tell her it is clean, and ask what she will give me for it.
  at 3rd Street Well | gold 12 -> 27 | hp 20 | energy 10 | +5 min
  die skill:persuasion skill_gain trivial 1=1
  die check:persuasion check success 1d20=11
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Chiara Novak", "why": "The valve is valuable, and most mechanics would demand proof of cleanliness before acc
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "not_travel"}
  · {"decision": "model_reward_dropped", "quests": [2], "fields": ["xp_band", "gold_delta"], "why": "the quest parser finishes and pays this job"}
  · {"decision": "model_reward_dropped_for_quest_payout", "fields": ["xp_band", "gold_delta"]}
  · {"decision": "payout_refused", "quest": "Q1", "reasons": ["same_act_as:Q2"], "quote": "\u201cOr I could tell Maren it\u2019s cleaned up and get you in line for the next repair job.\u201d", "passive": false}
  · {"decision": "paid", "quest": "Q2", "action": "step_done", "paid": {"gold": 15, "xp": 25, "karma": 0, "items": [], "units": 1, "text": "+360 bottle caps, +25 XP", "money_units": 360, "settled": 15, "source": "parser"}, "
  prose end: d to help with the west intake tomorrow. That one’s not holding pressure.” She steps back, arms crossed, waiting. The clock on the wall ticks loudly. Somewhere beyond the concrete walls, a child coughs—dry and long. The well is quiet again, but full of weight.

## T12 (53.88s, 0 calls)
  > I tell @C two caps is too little, I want ten caps for the valve.
  at 3rd Street Well | gold 27 | hp 20 | energy 10 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "deed_not_a_task_phrase", "title": "Repair water pump", "why": "not_in_text", "answer": "negotiated price", "sentence": "\u201cThe last time I paid ten caps for scrap, I lost a whole barrel of filtered water
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "not_travel"}
  · {"decision": "band_money_voided", "model": 5, "why": "no sum stated in the line or the prose; the die does not size money"}
  prose end: i trucks coughs to life down on 3rd Street, its engine sputtering like a dying dog. Dust floats in the morning light through the high grate overhead. You’ve said your piece. Chiara isn’t smiling anymore. She’s waiting—not for you to beg, but for you to decide.

## T13 (45.8s, 0 calls)
  > I tell @C five caps is fair, and ask her to pay me now.
  at 3rd Street Well | gold 27 | hp 20 | energy 10 | +5 min
  die check:persuasion check success 1d20=9
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "neutral", "person": "Chiara Novak", "why": "it's unethical to demand payment without work done"}
  · {"decision": "noun_is_no_figure", "kind": "cap", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "not_travel"}
  prose end:  above. "Fine," she says, stepping toward you, slow. Not hostile. Calculating. She reaches for your palm—not to take the caps, but to press her own index finger into the seam of your thumb where a scar runs thin. “You know what this is?” she asks, voice lower.

## T14 (43.23s, 0 calls)
  > I pull my hand back and say I do not know what the scar is, and I just want my five caps for the valve.
  at 3rd Street Well | gold 27 | hp 20 | energy 10 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "not_travel"}
  · {"decision": "coin_amount_not_an_item", "item": "bottle cap", "amount": "bottle cap", "coin": "bottle cap"}
  prose end:  on the bench between you two. “This was in the pump housing,” she says. “Not yours. But if I give you this—no questions—you leave me with what’s mine.” She doesn’t look up. The offer sits there. The cap. The silence. The door still breathing steam behind her.

## T15 (64.11s, 0 calls)
  > I leave the single cap on the bench, tell @C she can keep it, and head back to #L1 to ask about the pump job pay.
  at 3rd Street Well -> Rustwater | gold 27 | hp 20 | energy 10 | +5 min
  new rows: {"npcs": {"rows": ["#4 Teresa Silva"], "writes": [12, 44]}, "locations": {"rows": ["#5 alley beside Daily Compass Deli"], "writes": [10, 11, 15]}, "gm_events": {"rows": ["#2 Rumors thicken away from the player; loyalties may shift before the next meeting."], "writes": [36]}}
  die check:persuasion check failure 1d20=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "ask_weight_rated", "weight": "against", "difficulty": "hard", "attitude": "", "person": "", "why": "It violates the collective agreement on equipment usage."}
  · {"decision": "deed_not_a_task_phrase", "title": "Repair water pump", "why": "not_a_phrase", "answer": "left cap, told @C to keep it, returned to #L1", "sentence": "The street is narrow and choked with debris\u2014crates,
  · {"decision": "place_bound_by_reference", "code": "L1", "place": "Rustwater", "words": "Rustwater"}
  · {"decision": "name_is_a_person", "name": "Teresa Silva", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "hum", "by": "ask", "first": false, "check": null}
  · {"decision": "player_code_travel", "code": "L1", "destination": "Rustwater", "replaced": ""}
  · {"decision": "figure_is_listed_person", "hint": "a figure"}
  · {"decision": "filed_at_player_place", "code": "D", "name": "Teresa Silva", "was": 5, "now": 5, "why": "shown_elsewhere"}
  · {"decision": "pencilled_in", "names": ["Teresa Silva"]}
  prose end: e Compass Deli—Teresa Silva, her arms crossed, a clipboard tucked under her elbow. She’s wearing a faded red vest with a patch that reads “Dispatcher” and has a sharp look about her. Her gaze lingers on you as you pass, then she says nothing. You keep walking.

## T16 (64.09s, 0 calls)
  > I stop and ask Teresa Silva if she handles the pump repair job and what it pays.
  at Rustwater | gold 27 | hp 20 | energy 11 | +15 min
  die check:persuasion check success 1d20=10
  · {"decision": "attack_target_absent", "absent": {"code": "D", "name": "Teresa Silva", "place": "L5", "place_name": "alley beside Daily Compass Deli", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "", "person": "", "why": "It's a routine work inquiry"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "gain_without_coin_dropped", "stated": 50, "why": "the prose shows no coin reaching the player"}
  · {"decision": "settled", "detail": {"source": "gain_without_coin_dropped", "gold_delta": 0, "offer": null, "money_delta": 0}}
  · {"decision": "sketch_identity_asked", "name": "Teresa Silva", "asked": ["C", "B", "A"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Teresa Silva", "evidence": "ops"}
  prose end: swer. "Yeah," you say. "Who handles it? And what’s it pay?" She taps the clipboard once, then looks up. "I’m the dispatcher. That means I assign jobs, and I decide pay. The 3rd Street Well is broken—pump seized, no flow. You fix it, you get fifty bottle-caps."

## T17 (68.78s, 0 calls)
  > I tell @D I accept the pump job at fifty caps, and ask her to write it down on her clipboard.
  at Rustwater | gold 27 | hp 20 | energy 12 | +5 min
  die check:persuasion check failure 1d20=5
  · {"decision": "absent_not_an_opponent", "names": ["Zeke Gupta", "Chris Watanabe"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["D"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Teresa Silva", "why": "It's a routine task for a dispatcher to document assignments."}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*Clean gutters at Dustbowl Alley \u2013 10, Fix broken gate at Third Street Well \u2013 25*, *Juno Vasquez \u2013 50 cabs \u2013 Repair 3rd St Well*"}
  · {"decision": "paid", "quest": "Q1", "action": "step_done", "paid": {"gold": 1, "xp": 25, "karma": 0, "items": [], "units": 1, "text": "+12 bottle caps, +25 XP", "money_units": 12, "settled": 1, "source": "parser"}, "quot
  prose end: to be a work shirt. The silence between them stretches—then he gives a single nod, as if confirming that the job is now official, even if no money has changed hand yet. A breeze slips through the alley from the west, stirring dust in loose piles near the wall.

## T18 (58.25s, 0 calls)
  > I head to #L4 and try to get the seized pump working, using the multimeter on the wiring.
  at Rustwater -> 3rd Street Well | gold 27 | hp 20 | energy 12 | +6 min
  new rows: {"events": {"rows": ["#1 Seized Water-Pump Note Found"], "writes": [10, 13]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["D"]}
  · {"decision": "place_bound_by_reference", "code": "L4", "place": "3rd Street Well", "words": "3rd Street Well"}
  · {"decision": "name_is_a_person", "name": "Tessa Singh", "by": "ask", "why": "op_person"}
  · {"decision": "player_code_travel", "code": "L4", "destination": "3rd Street Well", "replaced": ""}
  · {"decision": "where_ended_disagrees", "status": "repaired", "rule": "player_code", "answer": "still in Rustwater", "destination": "3rd Street Well"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*\u201cLeave it dead or you\u2019ll drown with it.\u201d*"}
  prose end: a folded scrap of paper, yellowed and brittle, stuck beneath a bolt with a twist of wire. The words are scrawled in sharp, uneven script: “Leave it dead or you’ll drown with it.” Zeke watches your face, arms crossed. “You want to read it? Or should I burn it?”

## T19 (40.87s, 0 calls)
  > I tell @A to leave the note alone and read it myself, then I use Live Wire Sense on the cut wire at the junction.
  at 3rd Street Well | gold 27 | hp 19 (-1) | energy 11 | +15 min
  new rows: {"events": {"rows": ["#2 Power"], "writes": [17]}}
  die player.health_delta 1=-1 (turn_bands)
  die skill:Live skill_gain trivial 1=1
  · {"decision": "attack_target_absent", "absent": {"code": "A", "name": "Zeke Gupta", "place": "L1", "place_name": "Rustwater", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "noun_is_no_figure", "kind": "thread", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "unresolved"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*\u201cThe west tunnel\u2019s sealed. Don\u2019t go.\u201d*, *deliberately*"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: ed, then taped over with warped insulation that smells of burnt plastic. Whoever did this wanted it to stay broken—but didn’t know about the multimeter. Chiara Novak [[C]] watches you from her stool near the generator panel, eyes narrowed, a wrench in her lap.

## T20 (58.01s, 0 calls)
  > I ask @C if she can splice the cut wire back together while I hold the multimeter on it.
  at 3rd Street Well | gold 27 | hp 19 | energy 11 | +5 min
  die item:soldered repair item_count small 1=1
  die check:persuasion check failure 1d20=2
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C", "A"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Chiara Novak", "why": "The wire is too damaged for a reliable splice without proper tools."}
  · {"decision": "where_ended_not_confirmed", "answer": "still in 3rd Street Well", "confirm": "No."}
  · {"decision": "refused", "item": {"name": "soldered repair", "tokens": ["soldered", "repair"], "outcome": null, "taken_unasked": false}}
  prose end: his whole grid's been bleeding power since the east feed valve went dark. If this thing fails again, we're back in blackout by noon." A beat of quiet—then Zeke mutters under his breath: “Guess that means someone’s gonna have to go down there.” The hum deepens.

## T21 (37.01s, 0 calls)
  > I try the pump handle to see if water comes now.
  at 3rd Street Well | gold 27 | hp 19 | energy 11 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C", "A"]}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "not_travel"}
  prose end: gone. Probably both." Zeke Gupta [[A]] shifts his weight by the wall, arms crossed, watching you without moving. The air smells of burnt insulation and damp stone. A slow drip from a cracked pipe taps out a rhythm against the far wall—once every three seconds.

## T22 (55.29s, 0 calls)
  > I remind @C that I already gave her the clean valve, and ask her to fit it into the pump.
  at 3rd Street Well | gold 27 | hp 19 | energy 11 | +5 min
  die check:persuasion check critical_success 1d20=20
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C", "A"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "dismissive", "person": "Chiara Novak", "why": "It's her duty to install the valve she received."}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "not_travel"}
  prose end: sn’t flinch. Her fingers tighten on the wrench still clutched in her hand, knuckles pale beneath grime. The light from the high slit window glints off the multimeter hanging at your belt—the one thing you’ve kept that wasn’t junk. “You did,” she says, finally.

## T23 (60.46s, 0 calls)
  > I leave the pump for now and head to #L1 to find a Ledger clerk and pay 30 caps toward my 200-cap water filter debt.
  at 3rd Street Well -> Rustwater | gold 27 | hp 19 | energy 11 | +6 min
  new rows: {"npcs": {"rows": ["#5 Bisi Fontaine"], "writes": [9, 41, 42, 47]}, "gm_events": {"rows": ["#3 Rumors thicken away from the player; loyalties may shift before the next meeting."], "writes": [33]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C", "A"]}
  · {"decision": "place_bound_by_reference", "code": "L1", "place": "Rustwater", "words": "Rustwater"}
  · {"decision": "name_is_a_person", "name": "Bisi Fontaine", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "sign", "by": "ask", "first": false, "check": null}
  · {"decision": "player_code_travel", "code": "L1", "destination": "Rustwater", "replaced": "Rustwater [[L1]]"}
  · {"decision": "place_only_spoken_of", "place": "Ledger & Claims", "person": "Bisi Fontaine"}
  · {"decision": "loss_not_shown", "gold_delta": -1.25, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": 0, "offer": 1.25, "model": -30, "money_delta": 0, "stated_delta": -1.25, "changed_by": "loss_not_shown"}}
  · {"decision": "filed_at_player_place", "code": "E", "name": "Bisi Fontaine", "why": "spoken_of"}
  · {"decision": "pencilled_in", "names": ["Bisi Fontaine"]}
  · {"decision": "sketch_identity_asked", "name": "Bisi Fontaine", "asked": ["D", "C", "B", "A"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Bisi Fontaine", "evidence": "conversation"}
  · {"decision": "pronouns_pinned_on_first_scene", "pinned": [{"name": "Bisi Fontaine", "pronouns": "she"}]}
  prose end:  nook for stacked crates, then pause at the counter where a woman in a stained apron leans over a ledger. Her name tag says Bisi Fontaine. She glances up, eyes sharp but not unkind. “Debt payment?” she asks, already reaching for her tally sheet. “Thirty caps?”

## T24 (57.23s, 0 calls)
  > I count out thirty caps and hand them to Bisi, and ask her to mark them against my debt.
  at Rustwater | gold 27 -> 26 | hp 19 | energy 11 | +5 min
  die check:persuasion check success 1d20=14
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Bisi Fontaine", "why": "Standard procedure"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "settled", "detail": {"source": "prose_paid", "gold_delta": -1.25, "offer": 1.25, "model": -30, "money_delta": -30}}
  prose end: unsmiling, assessing. The morning light slants through the high, dusty window, catching the dust motes and making the ledger’s edges glow faintly amber. “You’re paying off half,” she says flatly, not a question. Her pen hovers. “The last time was twenty-five.”

## T25 (50.95s, 0 calls)
  > !wait 360 sleep
  at Rustwater | gold 26 | hp 20 (+1) | energy 16 | +360 min
  die player.health_delta 2d6=6 (turn_bands)
  · {"decision": "noun_is_no_figure", "kind": "itch", "by": "ask", "first": false, "check": null}
  prose end:  folded under your head, the blanket tucked tight around your shoulders. The sky is darker now, stars pricking through thin cloud above. Your body remembers every second of rest—the kind that doesn’t come from waiting or hiding, but from being allowed to stop.

## T26 (53.69s, 0 calls)
  > I walk to the Ledger counter and ask @E how much of my 200-cap debt is still owed.
  at Rustwater | gold 26 | hp 20 | energy 16 | +5 min
  new rows: {"quests": {"rows": ["#3 calculating remaining debt"], "writes": [34, 35, 36]}, "quest_steps": {"rows": ["#3 So that leaves one hundred and seventy-five"], "writes": [37]}}
  die check:persuasion check partial 1d20=3
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Bisi Fontaine", "why": "Routine financial inquiry"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  prose end: beyond the counter, Chris Watanabe [[B]] mutters under his breath as he checks his pack, then steps out into the fading light without looking up. You don’t move. The number hangs in the space between you: one hundred and seventy-five. Not zero. Not even close.

## T27 (54.76s, 0 calls)
  > I ask @E whether the Ledger has heard anything about a caravan that went north to the Glassfields a month ago, my brother Teo was with it.
  at Rustwater | gold 26 | hp 20 | energy 16 | +5 min
  new rows: {"events": {"rows": ["#3 Ridge watch report of fire near Glassfields"], "writes": [15]}}
  die check:persuasion check success 1d20=16
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "dismissive", "person": "Bisi Fontaine", "why": "Ledger records are confidential and not accessible to outsiders"}
  · {"decision": "noun_is_no_figure", "kind": "pause", "by": "ask", "first": false, "check": null}
  · {"decision": "quote_said_by_a_person", "quote": "Teo Vasquez,"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*Northern Routes \u2013 Discrepancies*, *They\u2019re not dead.*"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: ompass Deli. Then she adds: “But… there was something odd.” She flips the page again, then taps a single line near the bottom of a log. “A note tucked under a stone at the lookout post. Only three words.” You lean in. “They’re not dead.” The room feels colder.

## T28 (54.54s, 0 calls)
  > I pack my multimeter, leave the Ledger and head out of Rustwater into the dead suburbs to look for salvage.
  at Rustwater | gold 26 | hp 20 | energy 16 | +6 min
  new rows: {"npcs": {"rows": ["#6 Mohan Osei"], "writes": [10, 13, 35]}}
  die check:perception check success 1d20=14
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E"]}
  · {"decision": "name_is_a_person", "name": "Mohan Osei", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "broken-down", "by": "ask", "first": false, "check": null}
  · {"decision": "unshown_named_move_dropped", "destination": "Lindqvist's Garage", "line": "i pack my multimeter,   and head out of rustwater into the dead suburbs to look for salvage.", "why": "prose_stays_here"}
  · {"decision": "where_ended_disagrees", "status": "dropped_unshown", "rule": "prose_stays_here", "answer": "outside Rustwater, on the road or in the wilds", "destination": ""}
  · {"decision": "placed_in_scene", "name": "Mohan Osei", "unknown_place": "Lindqvist's Garage", "place": "L1"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*thump-thump*"}
  · {"decision": "pencilled_in", "names": ["Mohan Osei"]}
  prose end: d toward you, then scanned the rubble around your feet. “You’re not from here,” he said flatly. “No boots with that kind of wear come in clean.” The wind rustled through a tangle of wires overhead—sudden and sharp—and somewhere behind you, a door slammed shut.

## T29 (59.44s, 0 calls)
  > I keep my hand away from my pack and tell the man in the lab coat I am Juno, a salvage runner from Rustwater, and ask what he wants.
  at Rustwater -> Outside Rustwater | gold 26 | hp 20 | energy 16 | +5 min
  new rows: {"locations": {"rows": ["#6 Outside Rustwater"], "writes": [9, 12]}, "quests": {"rows": ["#4 Debt Check Discussion"], "writes": [41, 42, 43]}, "quest_steps": {"rows": ["#4 the debt check was due yesterday. But I'm here to talk about it. Not just pay."], "writes": [44]}, "events": {"rows": ["#4 Teo V
  die check:persuasion check failure 1d20=4
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva", "Mohan Osei"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E"]}
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "", "person": "", "why": "They distrust strangers with no credentials"}
  · {"decision": "outside_place_made", "name": "Outside Rustwater", "outside_of": "Rustwater"}
  · {"decision": "move_from_prose", "destination": "Outside Rustwater", "kind": "outside", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*Teo Vasquez \u2013 17th Day \u2013 Caravan to Glassfields*"}
  prose end: t just pay.” She studies you a beat longer. Then she pulls a folded sheet from her pocket—crumpled, taped at the edges—and slides it across the concrete. It’s not a receipt. A list. Names. Dates. One entry says: Teo Vasquez – 17th Day – Caravan to Glassfields.

## T30 (43.0s, 0 calls)
  > I look around the road for anything that wants to hurt me, and walk toward the thumping sound behind the broken vending machine.
  at Outside Rustwater -> Outside Deli | gold 26 | hp 20 | energy 16 | +6 min
  new rows: {"npcs": {"rows": ["#7 Victor", "#8 Omar Laurent"], "writes": [10, 13, 21, 25, 41, 42]}, "locations": {"rows": ["#7 Outside Deli"], "writes": [14, 15, 16, 24]}}
  die check:perception check success 1d20=20
  · {"decision": "name_is_a_person", "name": "Omar Laurent", "by": "ask", "why": "prose"}
  · {"decision": "name_is_a_person", "name": "Paula", "by": "ask", "why": "op_person"}
  · {"decision": "name_fits_the_sex_shown", "given": "Paula", "drawn": "Victor", "shown": "male"}
  · {"decision": "place_only_spoken_of", "place": "Outside Deli", "person": "Victor"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*clank*"}
  · {"decision": "meta_leak_repaired", "why": "unknown_code", "codes": ["P6"]}
  · {"decision": "introduced_in_prose", "name": "Omar Laurent", "role": "crossing guard"}
  · {"decision": "filed_at_player_place", "code": "G", "name": "Victor", "why": "spoken_of"}
  · {"decision": "pencilled_in", "names": ["Victor", "Omar Laurent"]}
  · {"decision": "sketch_identity_asked", "name": "Omar Laurent", "asked": ["G"], "answer": "G", "raw": "{'answer': 'G'}"}
  · {"decision": "sketch_merge_unsupported", "name": "Omar Laurent", "answered": "G", "known": "Victor"}
  · {"decision": "sketch_confirmed", "name": "Omar Laurent", "evidence": "locations.keeper_npc_id"}
  prose end: t. You glance up. Omar Laurent [[H]], the crossing guard from Golden Atlas Repairs, stands at attention by the rusted traffic signal, hands folded over his clipboard. His uniform is clean but frayed at the cuffs, and he’s watching you with a calm, steady look.

## T31 (44.43s, 0 calls)
  > I search the vending machine and the rubble around it for anything worth salvaging.
  at Outside Deli | gold 26 | hp 20 | energy 15 | +15 min
  new rows: {"gm_events": {"rows": ["#4 A delayed consequence of recent public actions continues off-screen."], "writes": [27]}}
  die item:Neuro-Regen kit item_count small 1=1
  die check:perception check success 1d20=14
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["H"]}
  · {"decision": "noun_is_no_figure", "kind": "shadow", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Outside Deli", "status": "not_travel"}
  · {"decision": "refused", "item": {"name": "Neuro-Regen kit", "tokens": ["neuro", "regen", "kit"], "outcome": null, "taken_unasked": false}}
  prose end: ue-gray lenses. He doesn’t speak right away—only waits, his hands tucked into the pockets of a frayed coat that’s seen better days. You straighten up slowly, the tube clutched in your fist. “Found something useful?” he asks finally, voice quiet but not unkind.

## T32 (45.74s, 0 calls)
  > I tell @H I found a medical tube, and ask if he wants to buy it. I offer it for ten caps.
  at Outside Deli | gold 26 | hp 20 | energy 15 | +5 min
  die check:persuasion check failure 1d20=2
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["H"]}
  · {"decision": "ask_weight_rated", "weight": "against", "difficulty": "hard", "attitude": "neutral", "person": "Omar Laurent", "why": "Not his responsibility"}
  · {"decision": "noun_is_no_figure", "kind": "land", "by": "ask", "first": false, "check": null}
  · {"decision": "where_ended_not_confirmed", "answer": "in Outside Rustwater, outside Outside Deli", "confirm": "Yes."}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*have*"}
  prose end: ps for scrap.” You shift, catching his hesitation—this wasn’t a transaction he was ready to make. He taps the tube against his palm once. “But if you found it… maybe it’s worth more than caps.” He looks down the street again, then back at you. “Tell me where.”

## T33 (58.18s, 0 calls)
  > I tell @H it was under the vending machine down the road, and ask if he will take five caps for it.
  at Outside Deli | gold 26 | hp 20 | energy 15 | +5 min
  new rows: {"quests": {"rows": ["#5 East Gate Shift"], "writes": [38, 39, 40, 46]}, "quest_steps": {"rows": ["#5 work the east gate shift tomorrow ten hours no pay no breaks"], "writes": [41]}}
  die check:persuasion check success 1d20=17
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["H"]}
  · {"decision": "ask_weight_rated", "weight": "against", "difficulty": "hard", "attitude": "dismissive", "person": "Omar Laurent", "why": "It's against his duty to trade caps for stolen items"}
  · {"decision": "noun_is_no_figure", "kind": "wind", "by": "ask", "first": true, "check": false}
  · {"decision": "where_ended_not_confirmed", "answer": "in Outside Rustwater, outside Outside Deli", "confirm": "Yes."}
  · {"decision": "sketch_faded", "name": "Mohan Osei", "made": 29, "unmentioned_turns": 5}
  prose end: for caps. You work the east gate shift tomorrow—ten hours. No pay, no breaks. If you’re late or skip it, I keep the thing.” He jerks his chin toward a metal shelf stacked with empty water jugs and worn rags. “And if you bring me back proof—that’s what counts.”

## T34 (58.29s, 0 calls)
  > I tell @H no, I will not work ten hours for nothing, I take the tube back and walk up the old interstate looking for trouble.
  at Outside Deli -> Outside Rustwater | gold 26 | hp 20 | energy 15 | +6 min
  new rows: {"npcs": {"rows": ["#9 Ana Gallagher"], "writes": [12, 35]}}
  die check:perception check partial 1d20=7
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["H"]}
  · {"decision": "name_is_a_person", "name": "Ana Gallagher", "by": "ask", "why": "op_person"}
  · {"decision": "placed_in_scene", "name": "Ana Gallagher", "unknown_place": "near toppled lamppost", "place": "Outside Rustwater"}
  · {"decision": "pencilled_in", "names": ["Ana Gallagher"]}
  prose end: . They stop ten paces away. Hold up a single bottle cap between two fingers. Then drop it onto the asphalt. It rolls toward your feet. Then—nothing. Just silence. And the slow drip from a broken pipe overhead. You look down at the cap. Still warm in your hand.

## T35 (53.38s, 0 calls)
  > I step toward the masked stranger and throw a punch at his head.
  at Outside Rustwater | gold 26 | hp 20 | energy 14 | +6 min
  die skill:ranged skill_gain large 1d2+1=2
  die check:ranged check critical_success 1d20=20
  · {"decision": "combat_target_not_the_lines", "code": "G", "name": "Victor", "line": "I step toward the masked stranger and throw a punch at his head."}
  · {"decision": "attack_target_unknown_noun", "noun": "punch", "minted": false, "target": null, "not_the_lines": null}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": []}
  · {"decision": "name_is_a_person", "name": "Silas", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "punch", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "not_travel"}
  · {"decision": "refused", "item": {"name": "father's pre-war multimeter", "tokens": ["father's", "multimeter"], "outcome": null, "taken_unasked": false}}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*crack*, *twang*, *stares*"}
  · {"decision": "figure_referred_back_none_here", "kind": "man"}
  · {"decision": "sketch_confirmed", "name": "Victor", "evidence": "ops"}
  prose end: fore a storm you can’t see. Somewhere beyond the rusted railings, a loose shutter slams shut with no one around to make it move. But the wire is coiled again in his grip, ready. And your father’s multimeter hums faintly—like it knows its own name being called.

## T36 (46.0s, 0 calls)
  > I swing my fist at the masked stranger's ribs again and try to knock him down.
  at Outside Rustwater | gold 26 | hp 20 | energy 14 | +6 min
  die item:bottle-cap item_count small 1=1
  die check:melee check failure 1d20=5
  · {"decision": "attack_target_unknown_noun", "noun": "stranger", "minted": false, "target": null, "not_the_lines": null}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": []}
  · {"decision": "noun_is_no_figure", "kind": "bottle-cap", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "not_travel"}
  · {"decision": "gain_without_coin_dropped", "stated": 10, "why": "the prose shows no coin reaching the player"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "bottle-cap", "quantity": 1}
  · {"decision": "refused", "item": {"name": "bottle-cap", "tokens": ["bottle", "cap"], "outcome": null, "taken_unasked": false}}
  · {"decision": "settled", "detail": {"source": "gain_without_coin_dropped", "gold_delta": 0, "offer": null, "money_delta": 0}}
  · {"decision": "figure_is_listed_person", "hint": "The masked stranger"}
  · {"decision": "figure_referred_back_none_here", "kind": "stranger"}
  · {"decision": "figure_referred_back_none_here", "kind": "figure"}
  · {"decision": "sketch_identity_asked", "name": "Ana Gallagher", "asked": ["H"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Ana Gallagher", "evidence": "prose_code"}
  prose end: fast through his mouthpiece. He holds a rusted pipe in one gloved fist now—no more running. You stand there, breath ragged, fists clenched. The air smells of burnt wiring and damp stone. A single bottle-cap glints under a flickering streetlight near your foot.

## T37 (34.59s, 0 calls)
  > I pick up the bottle cap at my feet, then kick the masked stranger in the knee as he raises the pipe.
  at Outside Rustwater | gold 26 | hp 20 | energy 12 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["I"]}
  · {"decision": "noun_is_no_figure", "kind": "pipe", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "not_travel"}
  · {"decision": "coin_amount_not_an_item", "item": "bottle cap", "by": "prose", "amount": "bottle cap", "coin": "bottle cap"}
  · {"decision": "figure_referred_back_none_here", "kind": "figure"}
  prose end: ce on the pavement. The sound cuts through the evening hum of distant generators, sharp as a knife. You don’t look at her. The stranger’s breath comes in shallow bursts. His hand claws at his knee. You press the pipe’s end into the dirt beside your foot—ready.

## T38 (54.13s, 0 calls)
  > I use Live Wire Sense on the buried power line humming under the interstate gate.
  at Outside Rustwater | gold 26 | hp 20 | energy 11 | +6 min
  new rows: {"gm_events": {"rows": ["#5 triggers after event \u2014 check if they scuttle toward player or flee"], "writes": [14]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["I"]}
  · {"decision": "role_was_a_note", "name": "Ana Gallagher", "note": "works at Outside Rustwater"}
  · {"decision": "noun_is_no_figure", "kind": "flicker", "by": "word_class", "why": "act noun"}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "not_travel"}
  prose end: eatures dart from beneath the gate’s foundation—black fur, eyes like glass beads, and tails that crackle with static. They pause just long enough to sniff at the humming earth before vanishing into the dark underpass. The power [[E2]] isn’t dead. It’s waiting.

## T39 (58.49s, 0 calls)
  > I head down into the drainage tunnels under the dam, where I know the way, to search for salvage.
  at Outside Rustwater -> Rustwater | gold 26 | hp 20 | energy 10 | +15 min
  new rows: {"gm_events": {"rows": ["#6 A delayed consequence of recent public actions continues off-screen."], "writes": [30]}}
  die item:circuit board item_count small 1=1
  die check:perception check success 1d20=18
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["I"]}
  · {"decision": "name_is_a_person", "name": "Lena Marlowe", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "salvage", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "wrench", "by": "ask", "first": false, "check": null}
  · {"decision": "venue_kind_only_names_the_owner", "kind": "salvage_yard", "head": ["search"]}
  · {"decision": "move_from_prose", "destination": "Rustwater", "kind": "known", "status": "unresolved"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "circuit board", "quantity": 1}
  · {"decision": "refused", "item": {"name": "circuit board", "tokens": ["circuit", "board"], "outcome": null, "taken_unasked": false}}
  · {"decision": "refused", "item": {"name": "worn boots", "tokens": ["worn", "boot"], "outcome": null, "taken_unasked": false}}
  prose end: d a narrow alcove where a flickering LED lantern glows against the wall. A makeshift workbench sits there—wires coiled, tools scattered, and half of a drone’s chassis propped up beside it. “You want salvage,” she says over her shoulder, “then earn your share.”

## T40 (66.55s, 0 calls)
  > I take the circuit board, and ask the woman her name, and offer her five caps for the board.
  at Rustwater | gold 26 | hp 20 | energy 10 | +5 min
  inv + ['circuit board x1']
  new rows: {"npcs": {"rows": ["#10 Rosa Jansen"], "writes": [11, 19, 36, 43]}}
  die item:circuit board item_count small 1=1
  die check:persuasion check critical_success 1d20=20
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "", "person": "", "why": "The woman sees the board as essential to her work, not a commodity for trade."}
  · {"decision": "name_is_a_person", "name": "Rosa Jansen", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.20833333333333334, "gold_delta": 0, "money_delta": 0}}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*Rosa Jansen*"}
  · {"decision": "figure_referred_back_none_here", "kind": "woman"}
  · {"decision": "filed_at_player_place", "code": "J", "name": "Rosa Jansen", "was": 5, "now": 1, "why": "filed_here"}
  · {"decision": "pencilled_in", "names": ["Rosa Jansen"]}
  · {"decision": "pronouns_pinned_on_first_scene", "pinned": [{"name": "Rosa Jansen", "pronouns": "she"}]}
  prose end: ard in your hands, then toward the door where a shadow stirs—Chris Watanabe [[B]], the courier from earlier, now leaning against the frame with his arms crossed. He says nothin’. Then Rosa leans in slightly, voice dropping: “You’re Teo’s daughter, aren’t you?”

## T41 (69.24s, 0 calls)
  > I tell Rosa Teo is my brother, not my father, and ask her what she knows about him. Then I ask if she will buy the circuit board for eight caps.
  at Rustwater | gold 26 | hp 20 | energy 10 | +5 min
  new rows: {"events": {"rows": ["#5 hidden note found"], "writes": [15]}}
  die check:persuasion check partial 1d20=10
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva", "Bisi Fontaine"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Rosa Jansen", "why": "She distrusts strangers asking about her brother"}
  · {"decision": "noun_is_no_figure", "kind": "shutter", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "coin_amount_not_an_item", "item": "five bottle caps", "amount": "five bottle caps", "coin": "bottle caps", "units": 5}
  · {"decision": "take_of_unowned_read_as_gain", "item": "circuit breaker", "quantity": 1}
  · {"decision": "held_not_gained", "item": "circuit breaker"}
  · {"decision": "loss_not_shown", "gold_delta": -0.3333333333333333, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "refused", "item": {"name": "circuit breaker", "tokens": ["circuit", "breaker"], "outcome": "gain", "taken_unasked": false}}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "prose", "gold_delta": 0, "offer": 0.3333333333333333, "model": -5, "money_delta": 0, "stated_delta": -0.3333333333333333, "changed_by": "loss_not_shown"}}
  · {"decision": "sketch_identity_asked", "name": "Rosa Jansen", "asked": ["E", "D", "C", "B", "A"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Rosa Jansen", "evidence": "ops"}
  prose end: aper with a name scrawled on it. “Found this last week,” she says, not looking at you. “Left by someone who didn’t want to be found.” She shuts the hatch. “If Teo’s out there… he’ll need more than caps.” The wind shifts. A loose shutter creaks above your head.

## T42 (47.9s, 0 calls)
  > I tell Rosa five caps is fine and hand her the circuit board.
  at Rustwater | gold 26 | hp 20 | energy 10 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  prose end: in?" she says, quieter this time, almost to herself. The air between you thickens, a pause that carries more than words: the way her gaze flicks toward the alley beyond, where a broken fence leans in two directions. A single rusted nail glints among the weeds.

## T43 (56.96s, 0 calls)
  > I ask Rosa to count out my five caps now that she has the board.
  at Rustwater | gold 26 | hp 20 | energy 10 | +5 min
  new rows: {"quests": {"rows": ["#6 count it right"], "writes": [36, 37, 38]}, "quest_steps": {"rows": ["#6 count it right"], "writes": [39]}}
  die check:persuasion check success 1d20=11
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva", "Bisi Fontaine"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "dismissive", "person": "Rosa Jansen", "why": "It's a simple, routine task within her capability."}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "loss_not_shown", "gold_delta": -0.20833333333333334, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": 0, "offer": 0.20833333333333334, "model": -5, "money_delta": 0, "stated_delta": -0.20833333333333334, "changed_by": "loss_not_shown"}}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*Daily Compass Deli*"}
  prose end: est—the kind that roll in without warning. Across the street, someone shuts a shutter with a sharp snap. You look down at the tray. Four of the six bottle cap coins are worn silver; two are dull copper, scraped thin from use. You’ve only got three left on you.

## T44 (45.4s, 0 calls)
  > !wait 60 wait
  at Rustwater | gold 26 | hp 20 | energy 13 | +60 min
  · {"decision": "speech_said_before_dropped", "lines": ["\u201cSo I\u2019ll count it right.\u201d"]}
  · {"decision": "wait_turn_not_read", "gate_reason": "open_quest_progress"}
  prose end:  The only sound now is snow settling and the occasional creak from old pipes beneath the pavement. No one else moves. The six bottle-caps lie where they fell—small change, but enough to make her point. She’s not owed anything else. You’re still standing there.

## T45 (44.57s, 0 calls)
  > I pick up the six caps from the tile and put them in my pocket, then thank Rosa.
  at Rustwater | gold 26 | hp 20 | energy 13 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "noun_is_no_figure", "kind": "moment", "by": "ask", "first": false, "check": null}
  · {"decision": "unshown_named_move_dropped", "destination": "3rd Street Well", "line": "i pick up the six caps from the tile and put them in my pocket, then thank rosa.", "why": "prose_stays_here"}
  · {"decision": "gain_without_coin_dropped", "stated": 3, "why": "the prose shows no coin reaching the player"}
  · {"decision": "settled", "detail": {"source": "gain_without_coin_dropped", "gold_delta": 0, "offer": null, "money_delta": 0}}
  prose end: should head up toward the East Gate soon if you’re planning to work that shift.” Your thanks come out quiet: “I’ll be there.” You straighten your back, check your belt where your tools hang loose, and turn toward the main avenue. The snow thickens as you walk.

## T46 (61.41s, 0 calls)
  > I head to #L4 to see whether the pump at the well is working yet.
  at Rustwater -> 3rd Street Well | gold 26 | hp 20 | energy 13 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J"]}
  · {"decision": "place_bound_by_reference", "code": "L4", "place": "3rd Street Well", "words": "3rd Street Well"}
  · {"decision": "name_is_a_place", "name": "Street Well", "by": "ask", "why": "prose"}
  · {"decision": "name_is_a_person", "name": "Quinn Rossi", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "creak", "by": "ask", "first": false, "check": null}
  · {"decision": "player_code_travel", "code": "L4", "destination": "3rd Street Well", "replaced": ""}
  · {"decision": "where_ended_disagrees", "status": "repaired", "rule": "player_code", "answer": "still in Rustwater", "destination": "3rd Street Well"}
  · {"decision": "name_only_spoken_of", "name": "Quinn Rossi"}
  prose end:  by dawn, we’ll be rationing from the second well—unless someone steps up.” You glance at her face—not unkind, but firm with duty. She doesn’t offer anything else. Doesn’t ask for help or give a job. But she’s watching you now, waiting to see what you do next.

## T47 (52.31s, 0 calls)
  > I ask Quinn where Chiara Novak is, and tell her I already gave Chiara a valve for this pump.
  at 3rd Street Well | gold 26 | hp 20 | energy 13 | +5 min
  new rows: {"events": {"rows": ["#6 Valve verification delay"], "writes": [16]}, "gm_events": {"rows": ["#7 Zeke Gupta pursues private business that may matter later."], "writes": [28]}}
  die check:persuasion check partial 1d20=2
  · {"decision": "absent_not_an_opponent", "names": ["Zeke Gupta"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "cordial", "person": "Chiara Novak", "why": "The information is freely shared among the team."}
  · {"decision": "quote_said_by_a_person", "quote": "You\u2019re looking for Chiara?"}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*\u2018you brought me a valve\u2019*"}
  prose end:  Her eyes lock onto you—sharp, assessing—but not unkind. “You’re sure it was the east feed?” she asks. “Because I’ve been running diagnostics all night and the valve that came in… it didn’t match the specs.” Her tone isn’t accusation. It’s a challenge. A test.

## T48 (62.1s, 0 calls)
  > I tell @C I will look for the right valve in the tunnels, and head back to #L1 to pay @E some of my debt.
  at 3rd Street Well -> Rustwater | gold 26 | hp 20 | energy 13 | +6 min
  die item:Valve: Green Band, Brass Ring item_count small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "place_bound_by_reference", "code": "L1", "place": "Rustwater", "words": "Rustwater"}
  · {"decision": "noun_is_no_figure", "kind": "junction", "by": "ask", "first": false, "check": null}
  · {"decision": "player_code_travel", "code": "L1", "destination": "Rustwater", "replaced": "Rustwater [[L1]]"}
  · {"decision": "where_ended_not_confirmed", "answer": "still in 3rd Street Well", "confirm": "No"}
  · {"decision": "refused", "item": {"name": "Valve: Green Band, Brass Ring", "tokens": ["valve", "green", "band", "brass", "ring"], "outcome": null, "taken_unasked": false}}
  prose end: tal box with four valves stuck in its side. You crouch and run your thumb over the green-ringed brass piece. It’s cool, unmarked by corrosion. Not what came in from the delivery. But it fits. You stand. The debt is not paid yet—but you’ve found the right part.

## T49 (60.07s, 0 calls)
  > I walk up to the Ledger counter at #L1 and hand @E twenty caps toward my 200-cap debt.
  at Rustwater | gold 26 -> 25 | hp 20 | energy 13 | +6 min
  new rows: {"quests": {"rows": ["#7 another job on the board"], "writes": [32, 33, 34]}, "quest_steps": {"rows": ["#7 You've got another job on the board, If you want to pay faster."], "writes": [35]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": -0.8333333333333334, "offer": 0.8333333333333334, "model": -20, "money_delta": -20}}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*Vasquez, Juno \u2014 200 cap debt*, *180 cap debt*"}
  · {"decision": "meta_leak_repaired", "why": "packet_key", "text": "bottle_caps"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: light flickers once, then steadies under its frosty glass dome. The silence stretches; you can hear your own breathing in the hollow space behind her desk. Then she looks up. “You’ve got another job on the board,” she says quietly. “If you want to pay faster.”

## T50 (57.73s, 0 calls)
  > I thank @E and ask her if she knows who left a note about Teo in the river tunnels west of the dam.
  at Rustwater | gold 25 | hp 20 | energy 13 | +5 min
  die check:persuasion check failure 1d20=3
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva", "Rosa Jansen"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E"]}
  · {"decision": "ask_weight_rated", "weight": "against", "difficulty": "hard", "attitude": "neutral", "person": "Bisi Fontaine", "why": "She's an accountant, not a detective."}
  · {"decision": "noun_is_no_figure", "kind": "breath", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end:  along the bottom. She slides it across the desk. “Found this near the collapsed rail bridge. No name on it. But it had your father’s initials in the corner—‘TV’—written sideways.” The wind shifts outside, rattling the back door of the deli with a hollow thud.

## T51 (63.55s, 0 calls)
  > I ask @J if she has a weapon for sale, a pipe or a knife, and what she wants for it.
  at Rustwater | gold 25 | hp 20 | energy 13 | +5 min
  new rows: {"gm_events": {"rows": ["#8 quotes Rosa Jansen is not lying about her inventory then in quotes she wants 60 caps for the pipe, but will accept 30 if"], "writes": [14]}}
  die check:persuasion check failure 1d20=1
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J", "E"]}
  · {"decision": "ask_weight_rated", "weight": "against", "difficulty": "hard", "attitude": "neutral", "person": "Rosa Jansen", "why": "Illicit trade violates her principles"}
  · {"decision": "quote_said_by_a_person", "quote": "Pipe or knife?"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  prose end: hes from a few paces back, her hands folded in front as if holding invisible ledgers. Her mouth twitches once—almost a smile—but she says nothing. Rosa shifts on her feet, leaning forward slightly. “You want it? Then tell me what you’re bringing to the table.”

## T52 (50.97s, 0 calls)
  > I offer Rosa twenty caps for the knife.
  at Rustwater | gold 25 | hp 20 | energy 13 | +6 min
  inv + ['knife x1']
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J", "E"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "give_not_applied", "why": "the prose hands it back or refuses it"}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.8333333333333334, "gold_delta": 0, "money_delta": 0}}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*clack*, *clack*"}
  prose end: es your coins—no handover, just a quick grab—and slides the knife across the table toward you. It lands with a dull thud. The crowd around you shifts. Bisi Fontaine [[E]] watches from two steps back, her fingers twitching over a notepad. No word. Just silence.

## T53 (49.53s, 0 calls)
  > I pay Rosa the extra ten caps she asked for, and take the knife.
  at Rustwater | gold 25 | hp 20 | energy 13 | +6 min
  inv - ['knife x1']
  die check:persuasion check critical_success 1d20=20
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J", "E"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "dismissive", "person": "Rosa Jansen", "why": "Rosa is a street vendor who expects fair payment for her goods."}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "payment_shown_over_gain_op", "paid": 0.4166666666666667, "stated": 10}
  · {"decision": "settled", "detail": {"source": "prose_paid_over_gain", "gold_delta": -0.4166666666666667, "offer": null, "model": 10, "money_delta": -10}}
  prose end: Her pen pauses mid-sentence when you take the weapon. She does not speak—no nod, no comment—but her pencil hovers as if waiting for something to be written down that didn’t need writing before. The air smells of wet wool and old oil, and the snow keeps coming.

## T54 (62.57s, 0 calls)
  > I ask @J to sell me a steel pipe, since the knife is gone; I offer ten caps.
  at Rustwater | gold 25 -> 24 | hp 20 | energy 13 | +5 min
  die check:persuasion check success 1d20=12
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J", "E"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "cordial", "person": "Rosa Jansen", "why": "steel pipes are scarce and valuable"}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": -0.4166666666666667, "offer": 0.4166666666666667, "model": -10, "money_delta": -10}}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*a*"}
  prose end:  head snaps up. Not angry—curious. She glances at her wares: a half-dozen bent pipes, a cracked wrench, a bundle of wire wrapped in oilcloth. “Steal pipe?” she repeats, testing the word as if it’s foreign. Then: “You mean a pipe? Not one you can buy for five?”

## T55 (55.63s, 0 calls)
  > I tell Rosa five caps is fine and ask her to hand me the pipe.
  at Rustwater | gold 24 | hp 20 | energy 13 | +5 min
  inv + ['steal wire x1']
  new rows: {"gm_events": {"rows": ["#9 Local pressure builds quietly: supply, suspicion, or opportunity moves without the player present."], "writes": [34]}}
  die check:persuasion check success 1d20=13
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J", "E"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Rosa Jansen", "why": "Rosa values fairness and would hesitate to accept less than agreed"}
  · {"decision": "noun_is_no_figure", "kind": "flake", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "refused", "item": {"name": "worn boots", "tokens": ["worn", "boot"], "outcome": "unshown_loss"}}
  prose end: already written the transaction in red ink. The steal wire is cold in your palm. It hums faintly when you press it to your thumb, not from electricity but from memory. Your father used to say a working tool was one that remembered its last job. Now it’s yours.

## T56 (48.17s, 0 calls)
  > I tuck the wire into my belt, thank Rosa, and head out the gate toward the dead suburbs to salvage and see what is out there.
  at Rustwater | gold 24 | hp 20 | energy 13 | +6 min
  new rows: {"events": {"rows": ["#7 Flicker at Com's Store"], "writes": [10]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J", "E"]}
  · {"decision": "name_is_a_person", "name": "Monique Tiwari", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "cold", "by": "ask", "first": false, "check": null}
  · {"decision": "model_move_dropped", "destination": "Rustwater Outskirts [[L2]]", "why": "not_a_place"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: hing that remembers power [[E2]]. A shadow shifts in the doorway across the street. Not moving toward you. Just… still. You don’t wait to see what it is. The salvage comes first. The dead suburbs breathe with secrets. And tonight, they’re whispering your name.

## T57 (64.17s, 0 calls)
  > I creep across the street toward the doorway and ask the shadow, quietly, who is there.
  at Rustwater | gold 24 | hp 20 | energy 13 | +5 min
  new rows: {"quests": {"rows": ["#8 Don't Start Trouble"], "writes": [35, 36, 37]}, "quest_steps": {"rows": ["#8 don\u2019t start trouble"], "writes": [38]}}
  die check:stealth check success 1d20=12
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E", "J"]}
  · {"decision": "name_is_a_person", "name": "HARPER ROSSI", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "name_only_spoken_of", "name": "HARPER ROSSI"}
  · {"decision": "figure_referred_back_none_here", "kind": "man"}
  prose end: etween two leaning crates, her hands folded across her chest. Her glance flicks to you. “Wait,” Bisi Fontaine [[E]] says quietly, stepping forward too—but not toward Harper. Toward you. “You’ve been listening.” The air tightens. The storm outside doesn’t slow.

## T58 (59.19s, 0 calls)
  > I show my empty hands, tell the man I am just a salvage runner and not looking for trouble, and ask what he wants with me.
  at Rustwater | gold 24 | hp 20 | energy 14 | +5 min
  new rows: {"events": {"rows": ["#8 East Side Signal Tower Anomaly"], "writes": [11]}}
  die check:persuasion check success 1d20=13
  · {"decision": "absent_not_an_opponent", "names": ["Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B", "E", "J"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "Most are focused on survival, not confrontation"}
  · {"decision": "noun_is_no_figure", "kind": "cold", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  prose end:  passes. The sound of distant engines—maybe a generator truck, maybe scavengers—rumbles through the frost-laced streets. Rosa snorts softly and takes a sip from her thermos. Bisi doesn’t react. Chris waits. The chip glows faintly in his grip, as if it’s alive.

## T59 (64.28s, 0 calls)
  > I tell @B I will look at the chip, and I tell @E that @Q8 is not a job I agreed to.
  at Rustwater | gold 24 | hp 20 | energy 14 | +6 min
  new rows: {"quests": {"rows": ["#9 Wait and Be Found", "#10 not taking that job"], "writes": [36, 37, 38, 41, 42, 43]}, "quest_steps": {"rows": ["#9 Then I'll wait, You know where to find me.", "#10 You\u2019re not taking that job, I know what you said. I\u2019m not asking again."], "writes": [39, 44]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B", "E", "J"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "checked_offer_kept", "title": "Wait and Be Found", "keyword_verdict": "no_offer_in_exchange"}
  · {"decision": "checked_offer_kept", "title": "Wait and Be Found", "keyword_verdict": "no_offer_in_exchange"}
  prose end: s back into the deeper shadow of the wall, gone before you can answer. The silence settles again. The wind whines through a broken gutter overhead. You’re alone with the weight of what’s not said—and the chip in your coat pocket, warm from being held too long.

## T60 (57.5s, 0 calls)
  > I leave them and climb down into the drainage tunnels under the dam, heading west along the River Tunnel with the wire in my fist.
  at Rustwater | gold 24 | hp 20 | energy 13 | +10 min
  die check:athletics check critical_success 1d20=21
  · {"decision": "absent_not_an_opponent", "names": ["Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E", "J", "B"]}
  · {"decision": "name_is_a_person", "name": "Hana", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "stone", "by": "ask", "first": false, "check": null}
  · {"decision": "model_move_dropped", "destination": "River Tunnel [[L2]]", "why": "not_a_place"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*plink\u2026 plink\u2026*, *are*"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: ng something from a pile of junked wiring. They’re not moving toward you. But they are watching. You can’t tell if it’s someone who knows what this wire was meant for—or someone who’s been waiting for it to come back. The multimeter buzzes once—then goes dark.

## T61 (44.42s, 0 calls)
  > I swing the wire like a whip at the hunched figure in the rags.
  at Rustwater | gold 24 | hp 18 (-2) | energy 12 | +6 min
  new rows: {"events": {"rows": ["#9 Failed melee strike"], "writes": [11]}}
  die check:melee check failure 1d20=6
  · {"decision": "absent_not_an_opponent", "names": ["Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_target_unknown_noun", "noun": "figure", "minted": false, "target": null, "not_the_lines": null}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": []}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "figure_referred_back_none_here", "kind": "figure"}
  prose end: earby, fingers tapping rhythmically on her ledger as if tallying up your mistake. Chris Watanabe [[B]], still in his courier’s gear, hesitates near the mouth of the alley—half ready to run, half curious. The figure beneath the rags gasps once, then lies still.

## T62 (57.65s, 0 calls)
  > I check whether the figure in the rags is still breathing and, if it is, I swing the wire at it again.
  at Rustwater | gold 24 | hp 16 (-2) | energy 12 | +6 min
  new rows: {"events": {"rows": ["#10 corpse confirmed deceased"], "writes": [11]}}
  die check:melee check failure 1d20=6
  · {"decision": "absent_not_an_opponent", "names": ["Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_target_unknown_noun", "noun": "figure", "minted": false, "target": null, "not_the_lines": null}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": []}
  · {"decision": "noun_is_no_figure", "kind": "shiver", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "stare", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "same_name_other_spelling", "name": "Daily Compass Deli\u2019s", "known": "Daily Compass Deli"}
  prose end: rom foot to foot, then tucks her gloves deeper into her sleeves. Chris Watanabe [[B]], hunched in his threadbare jacket, stares at the snow where your swing landed. No words come. No approval, no judgment. The body lies there, half-buried, silent as the night.

## T63 (57.94s, 0 calls)
  > !wait 360 sleep
  at Rustwater | gold 24 | hp 20 (+4) | energy 15 | +-1080 min
  new rows: {"gm_events": {"rows": ["#10 A delayed consequence of recent public actions continues off-screen."], "writes": [39]}}
  · {"decision": "wait_turn_not_read", "gate_reason": "player_names_job"}
  · {"decision": "noun_is_no_figure", "kind": "layer", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "cap", "by": "ask", "first": false, "check": null}
  prose end: our boot. You kick it aside. It clinks once, then stops. Then the world settles into a rhythm again—your own breathing, the distant hum of buried systems, the quiet ache in your joints after hours on foot. You’re not asleep yet. But you are no longer standing.

## T64 (74.07s, 0 calls)
  > I offer !I5 to @J for five caps and ask her to count them out.
  at Rustwater | gold 24 | hp 20 | energy 15 | +5 min
  die check:persuasion check success 1d20=18
  · {"decision": "absent_not_an_opponent", "names": ["Teresa Silva"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J", "E", "B"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Rosa Jansen", "why": "Common practice in street trade"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "coin_amount_not_an_item", "item": "bottle cap", "amount": "bottle cap", "coin": "bottle cap"}
  · {"decision": "refused", "item": {"name": "circuit board", "tokens": ["circuit", "board"], "outcome": "unshown_loss"}}
  · {"decision": "agreed_price_set", "code": "Q6", "from": 15, "to": 1, "how": "player_terms_agreed", "per_day": false}
  prose end: eaning on the alley’s brick edge, mutters under his breath: “She’s always doing this—takes what she wants and calls it ‘trade.’” Rosa ignores them both, already turning the circuit board [[I5]] over in her palms. The metal flickers faintly in the lantern glow.

## T65 (82.63s, 0 calls)
  > I tell Rosa that is not a deal: either she hands me the five caps now or I take the board back.
  at Rustwater | gold 24 | hp 20 | energy 15 | +6 min
  new rows: {"quests": {"rows": ["#11 wiring harness retrieval", "#12 trading promises for coin"], "writes": [39, 40, 41, 44, 45, 46]}, "quest_steps": {"rows": ["#11 bring me that wiring harness from the old reactor grid. The one with the red splice", "#12 You don\u2019t trade promises for coin in the dark"], "
  coins in prose: ['two coins']
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["J", "E", "B"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "checked_offer_kept", "title": "trading promises for coin", "keyword_verdict": "no_offer_in_exchange"}
  prose end: she says, still without looking up. Her pencil hovers over a page. “You don’t trade promises for coin in the dark.” Chris snorts once—soft, dry—as if that were the joke of the night. The wind stirs the paper scraps clinging to the gutter. The city breathes on.

## T66 (63.03s, 0 calls)
  > I go to @D and tell her I finished @Q2, the valve for the pump, and ask her to pay me.
  at Rustwater | gold 24 | hp 20 | energy 15 | +5 min
  new rows: {"events": {"rows": ["#11 Pump repair verified"], "writes": [18]}}
  die check:persuasion check success 1d20=16
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["D", "E", "J", "B"]}
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "dismissive", "person": "Teresa Silva", "why": "It's not the dispatcher's job to pay workers directly"}
  · {"decision": "noun_is_no_figure", "kind": "air", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "gain_without_coin_dropped", "stated": 360, "why": "the prose shows no coin reaching the player"}
  · {"decision": "settled", "detail": {"source": "gain_without_coin_dropped", "gold_delta": 0, "offer": null, "money_delta": 0}}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "payout_refused", "quest": "wiring harness retrieval", "reasons": ["evidence_not_in_text", "illegal_transition:offered->complete"], "quote": "", "passive": false}
  prose end: ts crunching over frost-laced gravel, and speak before you’re even fully within earshot: “I finished Q2—the valve for the pump—done and tested.” She looks up, face unreadable under the brim of her hat, then nods once. “You did? The pump’s been dry since dawn.”

## T67 (59.9s, 0 calls)
  > I ask Teresa again to pay me what is owed for the valve job, and I say how much I think it is worth.
  at Rustwater | gold 24 | hp 20 | energy 15 | +5 min
  die check:persuasion check success 1d20=10
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["D", "E", "J", "B"]}
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "neutral", "person": "Teresa Silva", "why": "It's not her job to pay mechanic fees"}
  · {"decision": "noun_is_no_figure", "kind": "cloud", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "flake", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "**Q2 \u2014 Valve verification delay [[E6]]**"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*after*"}
  prose end: ne else. Someone who hasn’t paid yet. A beat passes. A single flake lands on your boot. Then Teresa speaks again, quiet but firm: “I can’t pay you until the pump is confirmed working. And that means after the test.” You hold her stare. The night holds its own.

## T68 (55.91s, 0 calls)
  > I walk back to the Ledger counter and pay @E thirty caps toward my debt.
  at Rustwater | gold 24 -> 23 | hp 20 | energy 15 | +6 min
  new rows: {"locations": {"rows": ["#8 The Ledger"], "writes": [6, 7]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E", "J", "B", "D"]}
  · {"decision": "named_building_requested", "place": "The Ledger", "kind": "", "made": true}
  · {"decision": "venue_requested_made", "destination": "The Ledger"}
  · {"decision": "move_held_where_ended_confirmed", "destination": "The Ledger", "answer": "still in Rustwater", "rule": "venue_requested"}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": -1.25, "offer": 1.25, "model": -30, "money_delta": -30}}
  prose end: gaze steady on your back. “You’re not walking away from this,” Bisi says quietly. “Not without paying in full.” Then she adds, almost under her breath: “And don’t think I’ve forgotten what you did at the Well last week.” The words hang like a knot in the cold.

## T69 (52.83s, 0 calls)
  > I use Live Wire Sense with my multimeter on the flickering bulb above the Ledger counter.
  at Rustwater | gold 23 | hp 20 | energy 14 | +6 min
  new rows: {"events": {"rows": ["#12 Wall Circuit Awakening"], "writes": [13]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E", "J", "B", "D"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*in*"}
  prose end: e—no fault on the grid or the fuse box—but something in the wall is fighting to stay alive. Not broken. Not dead. Something trying to wake up. A single wire dangles from a hole in the ceiling where the bulb was mounted. It pulses once, faintly blue at the tip.

## T70 (61.16s, 0 calls)
  > I leave through the gate and go into the dead suburbs to search the ruined grocery store, keeping the wire ready.
  at Rustwater | gold 23 | hp 20 | energy 13 | +15 min
  die item:circuit node item_count small 1=1
  die check:perception check success 1d20=11
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E", "J", "B", "D"]}
  · {"decision": "name_is_a_person", "name": "Mira", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "store", "by": "ask", "first": false, "check": null}
  · {"decision": "model_move_dropped", "destination": "Rustwater [[L1]].exit", "why": "not_a_place"}
  · {"decision": "venue_kind_only_names_the_owner", "kind": "general_store", "head": ["suburbs"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "unresolved"}
  · {"decision": "name_only_spoken_of", "name": "Mira"}
  · {"decision": "refused", "item": {"name": "circuit node", "tokens": ["circuit", "node"], "outcome": null, "taken_unasked": false}}
  · {"decision": "figure_referred_back_none_here", "kind": "figure"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: y and sharp. "Usable? You’ve got wire in your hand. That’s all anyone wants anymore." The flashlight wavers as she steps closer. Her name tag reads “Mira” beneath a torn pocket. She squints at the multimeter in your belt. “You’re not just scavenging, are you?”

## T71 (51.2s, 0 calls)
  > I lower the wire, keep my distance, and ask Mira what she is guarding in the store and whether I can search it.
  at Rustwater | gold 23 | hp 20 | energy 13 | +15 min
  new rows: {"gm_events": {"rows": ["#11 Rumors thicken away from the player; loyalties may shift before the next meeting."], "writes": [30]}}
  die check:persuasion check partial 1d20=7
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E", "J", "B", "D"]}
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "dismissive", "person": "Bisi Fontaine", "why": "It breaches financial confidentiality and trust"}
  · {"decision": "quote_said_by_a_person", "quote": "You\u2019re poking around where you don\u2019t belong."}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  prose end: ur distance, fingers brushing the multimeter at your belt—its cracked casing humming weakly with residual charge. Inside, Mira’s voice cuts through the quiet: sharp, steady, not quite angry but far from welcoming. “You’re poking around where you don’t belong.”

## T72 (49.0s, 0 calls)
  > Mira, step back or I swing the wire at the flashlight in your hand to knock it away.
  at Rustwater | gold 23 | hp 20 | energy 13 | +6 min
  new rows: {"npcs": {"rows": ["#11 Mira"], "writes": [12, 18, 38, 39, 45]}}
  die player.health_delta 1d4=3 (turn_bands)
  die check:melee check failure 1d20=4
  · {"decision": "attack_ask_aim_only", "codes": ["E", "J", "B", "D"]}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": []}
  · {"decision": "name_is_a_person", "name": "Mira", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "inch", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "same_name_other_spelling", "name": "alley besides Daily Compass Deli", "known": "alley beside Daily Compass Deli"}
  · {"decision": "same_name_other_spelling", "name": "alley besides Daily Compass Deli", "known": "alley beside Daily Compass Deli"}
  · {"decision": "same_name_other_spelling", "name": "alley besides Daily Compass Deli", "known": "alley beside Daily Compass Deli"}
  · {"decision": "filed_at_player_place", "code": "K", "name": "Mira", "was": 5, "now": 1, "why": "filed_here"}
  · {"decision": "pencilled_in", "names": ["Mira"]}
  · {"decision": "sketch_identity_asked", "name": "Mira", "asked": ["D", "C", "A"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Mira", "evidence": "conversation"}
  · {"decision": "pronouns_pinned_on_first_scene", "pinned": [{"name": "Mira", "pronouns": "she"}]}
  prose end:  The beam trembles, cutting across the snow-slick bricks. Then she steps back — slow, deliberate — and the moment hangs. You lower the steal-wire an inch. It’s enough. She didn’t flinch. But you did what you said. The silence stretches, thin as a frayed cable.

## T73 (73.63s, 0 calls)
  > I ask Mira calmly whether she will sell me anything from the store, and I offer fifteen caps for whatever weapon she has.
  at Rustwater | gold 23 -> 22 | hp 20 | energy 13 | +5 min
  inv + ['weapon x1']
  die check:persuasion check success 1d20=5
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["K", "E", "J", "B"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Mira", "why": "The price is too low for a valuable weapon."}
  · {"decision": "noun_is_no_figure", "kind": "cap", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "held_not_gained", "item": "curved blade"}
  · {"decision": "refused", "item": {"name": "curved blade", "tokens": ["curved", "blade"], "outcome": "gain", "taken_unasked": false}}
  · {"decision": "settled", "detail": {"source": "prose_paid", "gold_delta": -0.4166666666666667, "offer": 0.625, "model": -15, "money_delta": -10}}
  prose end: edge nicked but sharpened clean. You give her another ten caps from the plastic scrap. She pockets them without counting. “Next time,” she says, “bring a real offer.” The snow settles deeper as you tuck the weapon into your belt—its weight pulling at your hip.

## T74 (82.57s, 0 calls)
  > I swing my new blade at the practice post, no, I stop: I ask @E how much I still owe on the debt after the 80 caps I have paid.
  at Rustwater | gold 22 | hp 20 | energy 13 | +5 min
  new rows: {"quests": {"rows": ["#13 full week's work at the ledger", "#14 clear it fast"], "writes": [42, 43, 44, 47, 48, 49]}, "quest_steps": {"rows": ["#13 a full week\u2019s work at the ledger", "#14 clear it fast"], "writes": [45, 50]}}
  die check:melee check success 1d20=18
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E", "J", "B", "D"]}
  · {"decision": "offer_names_no_task", "title": "keep paying", "line": "You\u2019re short on coin, But not so short you can\u2019t afford to keep paying."}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  prose end: eels heavier than the falling flakes. You have your answer—120 left—but now, standing there with the blade still in your grasp and that number hanging in the silence, something else clicks: payment isn’t just coin. It’s trust. And you’ve already spent it once.

## T75 (74.16s, 0 calls)
  > I ask @K where scavengers or raiders hide in the dead suburbs, and what she would pay me for a cut of anything I bring back.
  at Rustwater | gold 22 | hp 20 | energy 13 | +5 min
  die check:persuasion check failure 1d20=5
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["K", "E", "J", "B"]}
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "neutral", "person": "Mira", "why": "She'd fear betrayal and danger from sharing secrets with a scavenger."}
  · {"decision": "noun_is_no_figure", "kind": "air", "by": "ask", "first": false, "check": null}
  · {"decision": "quote_said_by_a_person", "quote": "Raiders don\u2019t *hide*,"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*hide*, *move*, *works*"}
  prose end:  Teresa keeps her head down, writing in a ledger. The air stays heavy and cold. You’re not done yet—there’s no pause, no waiting for you to speak again. Mira [[K]] has said what she will. The offer hangs between you, clear as the frozen breath on the pavement.

## T76 (58.45s, 0 calls)
  > I tell @K thanks, then I walk out of Rustwater toward the old school on 3rd to look for raiders in the dead suburbs.
  at Rustwater | gold 22 | hp 20 | energy 14 | +6 min
  new rows: {"locations": {"rows": ["#9 The Old School"], "writes": [6, 7]}}
  die check:perception check failure 1d20=5
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["K", "E", "J", "B"]}
  · {"decision": "name_is_a_person", "name": "Isaac Jenkins", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "flake", "by": "ask", "first": false, "check": null}
  · {"decision": "walk_inside_another_intent", "primary": "conversation", "destination": "(new place)"}
  · {"decision": "model_move_dropped", "destination": "Rustwater [[L1]]", "why": "not_a_place"}
  · {"decision": "civic_building_requested", "place": "The Old School", "made": true}
  · {"decision": "venue_requested_made", "destination": "The Old School"}
  · {"decision": "move_held_where_ended_confirmed", "destination": "The Old School", "answer": "still in Rustwater", "rule": "venue_requested"}
  prose end: eone dragged their boot through mud after a thaw. Then a voice cuts out of nowhere: “You’re not supposed to be here.” It’s young—a boy maybe sixteen—but his tone is older than that. You turn slowly. A figure stands in the doorway behind you, blocking the exit.

## T77 (77.55s, 0 calls)
  > I keep my hand on the steel wire and ask the boy who he is and why I am not supposed to be here.
  at Rustwater | gold 22 | hp 20 | energy 14 | +5 min
  new rows: {"npcs": {"rows": ["#12 Umar"], "writes": [10, 41]}, "events": {"rows": ["#13 Approaching footsteps from north-west"], "writes": [16]}}
  die check:persuasion check failure 1d20=4
  · {"decision": "attack_target_unknown_noun", "noun": "boy", "minted": false, "target": null, "not_the_lines": null}
  · {"decision": "ask_weight_rated", "weight": "against", "difficulty": "hard", "attitude": "", "person": "", "why": "The request challenges authority and disrupts order."}
  · {"decision": "name_is_a_person", "name": "Umar", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "cable", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*at what\u2019s coming*"}
  · {"decision": "meta_leak_repaired", "why": "script_label", "text": "Then"}
  · {"decision": "figure_referred_back_none_here", "kind": "boy"}
  · {"decision": "pencilled_in", "names": ["Umar"]}
  prose end: ding?” The boy looks past you now—toward the street beyond the alcove. A flicker of fear in his eyes, not at you, but at what’s coming. No sound. No shape. But then—the scrape of boots on wet concrete, two blocks down. Umar flinches again. The cable stays put.

## T78 (62.25s, 0 calls)
  > I step back from Umar and watch the street where the boots are coming from, ready to swing my curved blade at whoever shows.
  at Rustwater | gold 22 | hp 20 | energy 14 | +6 min
  new rows: {"npcs": {"rows": ["#13 Jonah Reyes"], "writes": [10, 13, 16, 17, 23, 46, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 140]}, "events": {"rows": ["#14 Footsteps at dawn"], "writes": [20, 53, 54, 101, 102]}}
  die check:melee check failure 1d20=8
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["L", "E", "J", "B"]}
  · {"decision": "name_is_a_person", "name": "Jonah Reyes", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "unowned_weapon_dropped", "why": "unowned_weapon", "weapon": "knife", "text": "But your knife is out."}
  · {"decision": "unnamed_figure_numbered", "name": "Figure 1", "code": "N", "attitude": "neutral", "by": "record"}
  · {"decision": "filed_at_player_place", "code": "M", "name": "Jonah Reyes", "was": 4, "now": 1, "why": "filed_here"}
  · {"decision": "pencilled_in", "names": ["Jonah Reyes", "Figure 1"]}
  · {"decision": "merged_person", "merged": "Figure 1, figure, Someone at the edge of the scene.", "into": "Jonah Reyes, locksmith, A man in dark wool, face half-hidden beneath a hooded coat, standing tall and motionless b"}
  · {"decision": "sketch_twin_collapsed", "name": "Figure 1", "kept": "Jonah Reyes", "why": "beyond_figures_shown"}
  · {"decision": "sketch_identity_asked", "name": "Umar", "asked": ["J", "E", "D", "C", "B"], "answer": "J", "raw": "{'answer': 'J'}"}
  · {"decision": "merged_person", "merged": "Umar, street vendor", "into": "Rosa Jansen, street vendor, owes her six bottle cap coins; counting this as partial payment. owes her six bottle-cap c"}
  · {"decision": "sketch_is_known_person", "name": "Umar", "known": "Rosa Jansen", "by": "asked", "evidence": "ops"}
  prose end: , Bisi, Chris, Teresa, Mira [[K]]—have all turned toward the new speaker now. No movement from the man in the hood at the deli. You’re not sure who’s speaking to you, or why they care. The wind stirs again. The sky above Rustwater [[L1]] holds its gray weight.

## T79 (72.94s, 0 calls)
  > I turn to the man in the dark hooded coat by the deli wall and ask him sharply who he is and what he wants with me.
  at Rustwater | gold 22 | hp 20 | energy 14 | +5 min
  new rows: {"npcs": {"rows": ["#15 Xavier"], "writes": [10, 13, 19, 40]}, "gm_events": {"rows": ["#12 If Juno investigates the well, a clue appears"], "writes": [16]}}
  die check:persuasion check success 1d20=14
  · {"decision": "absent_not_an_opponent", "names": ["Jonah Reyes"], "named_in_line": false}
  · {"decision": "attack_target_unknown_noun", "noun": "man", "minted": false, "target": null, "not_the_lines": null}
  · {"decision": "ask_weight_rated", "weight": "against", "difficulty": "hard", "attitude": "", "person": "", "why": "They perceive the question as a threat to order and safety."}
  · {"decision": "place_bound_by_reference", "code": "L2", "place": "Daily Comet Deli", "words": "the deli"}
  · {"decision": "name_is_a_person", "name": "Whitney Eriksen", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "cold", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "know", "by": "ask", "first": false, "check": null}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes."}
  · {"decision": "name_fits_the_sex_shown", "given": "Whitney Eriksen", "drawn": "Xavier", "shown": "male"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*you*"}
  · {"decision": "figure_referred_back_none_here", "kind": "man"}
  · {"decision": "filed_at_player_place", "code": "N", "name": "Xavier", "was": 5, "now": 1, "why": "filed_here"}
  · {"decision": "pencilled_in", "names": ["Xavier"]}
  prose end:  collar up and melts into the shadow of the alley’s mouth—gone in three strides, leaving only a faint trail of footprints in the frost. Mira [[K]] watches him vanish, then turns to you. Her gaze is sharp, not unkind, but firm: “You’ve got something they want.”

## T80 (54.76s, 0 calls)
  > I want to see that blood-red mark. I head to #L4.
  at Rustwater -> 3rd Street Well | gold 22 | hp 19 (-1) | energy 14 | +6 min
  die check:melee check failure 1d20=3
  · {"decision": "attack_found", "target": {"code": "E", "name": "Bisi Fontaine"}, "source": "ask", "skill": "melee", "people": ["E", "J", "B", "D"]}
  · {"decision": "combat_for_aimed_check", "code": "E", "was": "not_combat"}
  · {"decision": "combat_follows_attack_check", "code": "E", "check_outcome": "failure", "was": "hit", "now": "miss", "damage": 0}
  · {"decision": "place_bound_by_reference", "code": "L4", "place": "3rd Street Well", "words": "3rd Street Well"}
  · {"decision": "player_code_travel", "code": "L4", "destination": "3rd Street Well", "replaced": ""}
  · {"decision": "where_ended_disagrees", "status": "repaired", "rule": "player_code", "answer": "still in Rustwater", "destination": "3rd Street Well"}
  prose end: into her pocket and pulls out two bottle cap coins. Drops them onto the snow beside the mark. No words. Just the weight of it: not payment. A warning. The well’s rusted iron groans once in the breeze, echoing down its shaft. Bisi Fontaine [[E]] is still alive.

## T81 (56.82s, 0 calls)
  > I pick up the two caps Mira dropped, then I ask her plainly what the mark means and who left it.
  at 3rd Street Well | gold 22 | hp 19 | energy 14 | +5 min
  new rows: {"quests": {"rows": ["#15 pattern of the old crew"], "writes": [33, 34, 35]}, "quest_steps": {"rows": ["#15 signal who'd crossed over without permission"], "writes": [36]}}
  die check:persuasion check partial 1d20=9
  · {"decision": "attack_target_absent", "absent": {"code": "K", "name": "Mira", "place": "L1", "place_name": "Rustwater", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "ask_weight_rated", "weight": "personal", "difficulty": "normal", "attitude": "", "person": "", "why": "It threatens the established order"}
  · {"decision": "noun_is_no_figure", "kind": "chill", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "3rd Street Well", "status": "unresolved"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*pattern*, *here*"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: dn’t pay tribute?” Chiara asks, her jaw tight. “They left those marks where they walked—on anything that stayed quiet long enough.” She steps closer. “And you’re asking about them in here?” A chill crawls up your spine. The well isn’t empty. It’s been watched.

## T82 (53.89s, 0 calls)
  > I thank Chiara, then I leave the well and walk out of town along the old interstate to see if the crew left more marks and whether any raiders are about.
  at 3rd Street Well -> Outside Rustwater | gold 22 | hp 19 | energy 14 | +6 min
  new rows: {"events": {"rows": ["#15 Message in snow"], "writes": [10, 13]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["C"]}
  · {"decision": "name_is_a_person", "name": "Diane", "by": "ask", "why": "op_person"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "**\u201cWe were here.\u201d**"}
  · {"decision": "figure_referred_back_none_here", "kind": "figure"}
  prose end:  young. You freeze, your breath catching. The hand twitches again—a weak wave, then goes limp. A second later, the figure coughs—dry and ragged—and whispers, “Please… not alone.” The snow keeps falling. The road is empty. And you’re already ten feet from them.

## T83 (65.22s, 0 calls)
  > I kneel by the figure under the sign, keep my blade sheathed, and ask who they are and who is chasing them.
  at Outside Rustwater | gold 22 | hp 19 | energy 14 | +5 min
  new rows: {"events": {"rows": ["#16 unseen pursuit detected"], "writes": [17]}, "gm_events": {"rows": ["#13 A mechanical threat approaches; player hears it before seeing it. No further action yet."], "writes": [18]}}
  die check:persuasion check success 1d20=17
  · {"decision": "ask_weight_rated", "weight": "against", "difficulty": "hard", "attitude": "neutral", "person": "Ana Gallagher", "why": "They're not a person of authority or relevance to her duties."}
  · {"decision": "speech_said_before_dropped", "lines": ["\u201cThey came from the north,\u201d she says, her whisper barely audible over a distant engine."]}
  · {"decision": "name_is_a_person", "name": "Lena Rostova", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "unresolved"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*Rustwater Diner \u2014 Open 06:00*"}
  · {"decision": "travel_unresolved", "note": "Followed them with no place named; the player stayed in Outside Rustwater."}
  · {"decision": "sketch_faded", "name": "Jonah Reyes", "made": 79, "unmentioned_turns": 5}
  prose end: into the slush. “They wear black suits with no faces. They don’t talk. They… unmake things.” Her fingers curl toward your chest—then freeze. “You’re not from here,” she says. “You smell… different.” A flicker in her eye: recognition? Fear? “Who’s chasing you?”

## T84 (44.68s, 0 calls)
  > I give her a sip from my water flask and ask her name, then I listen for whatever is coming.
  at Outside Rustwater | gold 22 | hp 19 | energy 14 | +5 min
  die item:water item_count small 1=1
  die check:persuasion check success 1d20=9
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Ana Gallagher", "why": "It's a simple, harmless gesture that doesn't conflict with her duties."}
  · {"decision": "noun_is_no_figure", "kind": "pause", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "sliver", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "not_travel"}
  · {"decision": "source_not_taken", "item": "water"}
  · {"decision": "sketch_faded", "name": "Xavier", "made": 80, "unmentioned_turns": 5}
  prose end: ator noise comes again—closer this time—and a sliver of motion slips past the edge of your vision: a glint in the side window of Rusty Magnet Garage. Then silence. The kind that settles when you’re not alone, but no one’s speaking yet. The name given is Paula.

## T85 (48.81s, 0 calls)
  > I draw my curved blade, step in front of Ana, and face the sound of the machine.
  at Outside Rustwater | gold 22 | hp 19 | energy 14 | +6 min
  new rows: {"events": {"rows": ["#17 Machine stalling"], "writes": [10]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["I"]}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "unresolved"}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end: t from deeper in the debris-stacked lot. It’s not a raiders’ engine, no, this is worse: mechanical, slow, and broken. A single red eye glows near what was once a delivery van, its front half crushed under fallen concrete. Smoke curls from a ruptured fuel line.

## T86 (77.03s, 0 calls)
  > I use Live Wire Sense with my multimeter on the red-eyed machine to see if it still has power and where the fault is.
  at Outside Rustwater | gold 22 | hp 19 | energy 13 | +6 min
  die skill:Live skill_gain trivial 1=1
  · {"decision": "attack_ask_aim_only", "codes": ["I"]}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "not_travel"}
  prose end: ut your breath catches for half a second before you exhale. Not long ago. And whoever did it didn’t want to leave traces. You don’t look up. The machine is silent again—except for the faintest sizzle from behind its casing, like static clinging to a dead wire.

## T87 (57.61s, 0 calls)
  > I leave the machine alone, tell Ana to get back to Rustwater, and head for the gas towers where Mira said the dogs and raiders hide.
  at Outside Rustwater | gold 22 | hp 19 | energy 10 | +10 min
  new rows: {"npcs": {"rows": ["#16 Figure 1"], "writes": [14, 15, 18, 42]}, "locations": {"rows": ["#10 Petrov Deli", "#11 Gas Towers"], "writes": [10, 11, 19]}, "events": {"rows": ["#18 dogs on patrol"], "writes": [20]}, "gm_events": {"rows": ["#14 trigger: stay near towers for more than two turns"], "writes"
  die check:stealth check partial 1d20=10
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["I"]}
  · {"decision": "name_is_a_person", "name": "Zoe Ibrahim", "by": "ask", "why": "op_person"}
  · {"decision": "walk_inside_another_intent", "primary": "claim_check", "destination": "Rustwater"}
  · {"decision": "server_move_not_shown", "destination": "Rustwater", "rule": "player_input"}
  · {"decision": "named_in_passing_recorded", "name": "Petrov Deli", "kind": "diner", "parent": 6}
  · {"decision": "refused", "item": {"name": "father's pre-war multimeter", "tokens": ["father's", "multimeter"], "outcome": "unshown_loss"}}
  · {"decision": "pencilled_in", "names": ["Figure 1"]}
  prose end: g of the Petrov Deli. A young woman in a patched coat, her hands tucked in sleeves too thin for winter. She’s not Ana. “You don’t belong here,” she says. “Not even if you’ve got Mira’s name on your lips.” A dog barks—close now—from the east side of the towers.

## T88 (50.81s, 0 calls)
  > A dog is close. I put my back to the fence, hold the blade ready, and strike the first dog that comes at me.
  at Outside Rustwater | gold 22 | hp 19 | energy 8 | +6 min
  new rows: {"events": {"rows": ["#19 Dog attack"], "writes": [16]}}
  die player.health_delta 1=-1 (turn_bands)
  die check:melee check failure 1d20=9
  · {"decision": "combat_target_not_the_lines", "code": "I", "name": "Ana Gallagher", "line": "A dog is close. I put my back to the fence, hold the blade ready, and strike the first dog that comes at me.\n\nResolved player r
  · {"decision": "absent_not_an_opponent", "names": ["Figure 1"], "named_in_line": false}
  · {"decision": "attack_target_unknown_noun", "noun": "dog", "minted": false, "target": null, "not_the_lines": null}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": []}
  · {"decision": "noun_is_no_figure", "kind": "dog", "by": "ask", "first": true, "check": false}
  · {"decision": "noun_is_no_figure", "kind": "tooth", "by": "word_class", "why": "body part"}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "not_travel"}
  prose end: oat, then tosses a small packet of cloth toward you. “Clean it yourself,” she says. “I’m not stitching strangers.” A cold wind stirs through the alley, lifting flakes of white from the rooftops and swirling them around your boots. The sky remains low and gray.

## T89 (54.28s, 0 calls)
  > I pick up the cloth packet, bind my calf, then I step toward the limping dog and swing my blade at it.
  at Outside Rustwater | gold 22 | hp 20 (+1) | energy 8 | +6 min
  die player.health_delta 1=1 (turn_bands)
  die check:melee check critical_success 1d20=20
  · {"decision": "absent_not_an_opponent", "names": ["Figure 1"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["I"]}
  · {"decision": "noun_is_no_figure", "kind": "eye", "by": "word_class", "why": "body part"}
  · {"decision": "noun_is_no_figure", "kind": "edge", "by": "word_class", "why": "act noun"}
  · {"decision": "noun_is_no_figure", "kind": "cold", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "not_travel"}
  · {"decision": "unowned_weapon_dropped", "why": "unowned_weapon", "weapon": "knife", "text": "You swing your knife down without hesitation, the edge biting through muscle and tendon in a single strike."}
  prose end: ven in morning sun. “You’ll get better at this,” Ana says, still not looking at you. She kicks the corpse’s leg once—just enough to make sure it stays down. “Or you’ll die.” The sky clears above, a pale blue thread cutting through the last of the morning haze.

## T90 (46.76s, 0 calls)
  > I tell @I the dog was starving and I was bleeding, then I offer to sell her my spare circuit board for ten caps.
  at Outside Rustwater | gold 22 | hp 20 | energy 8 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["I"]}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "unresolved"}
  · {"decision": "band_money_voided", "model": -10, "why": "no sum stated in the line or the prose; the die does not size money"}
  · {"decision": "refused", "item": {"name": "circuit board", "tokens": ["circuit", "board"], "outcome": null, "taken_unasked": false}}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  prose end:  line. That’s where they’re holed up now—dogs and men. The Waterwardens are watching.” Her voice drops lower. “They won’t let you pass unless you pay tribute or work for it.” She doesn’t look at you. Just turns, steps back into shadow under the lamppost, gone.

## T91 (46.48s, 0 calls)
  > I check my purse and say out loud: you said you would take the board, Ana, so pay me the full ten caps.
  at Outside Rustwater | gold 22 | hp 20 | energy 8 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["I"]}
  · {"decision": "stays_as_shown", "place": "Outside Rustwater", "status": "not_travel"}
  · {"decision": "band_money_voided", "model": 10, "why": "no sum stated in the line or the prose; the die does not size money"}
  prose end: ders shift—just slightly—as if bracing. Then, from beneath her layered rags, she pulls out a small pouch. It jingles faintly when she sets it on the edge of the rusted lamppost. Ten caps. Not a single extra. She drops them into your open palm with a dull thud.

## T92 (63.65s, 0 calls)
  > I put the caps away and head back to Rustwater, #L1, to find Teresa.
  at Outside Rustwater -> Rustwater | gold 22 | hp 20 | energy 8 | +6 min
  new rows: {"quests": {"rows": ["#16 three new jobs"], "writes": [37, 38, 39, 45]}, "quest_steps": {"rows": ["#16 You're late. And I've got three new jobs sitting in the queue. One's yours\u2014unless you've changed your mind."], "writes": [40]}, "events": {"rows": ["#20 Job"], "writes": [9, 10, 12, 15]}}
  · {"decision": "attack_target_absent", "absent": {"code": "D", "name": "Teresa Silva", "place": "L1", "place_name": "Rustwater", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "place_bound_by_reference", "code": "L1", "place": "Rustwater", "words": "Rustwater", "how": "typed_and_named"}
  · {"decision": "quote_not_said_by_a_person", "quote": "Deliveries"}
  · {"decision": "player_code_travel", "code": "L1", "destination": "Rustwater", "replaced": ""}
  · {"decision": "where_ended_not_confirmed", "answer": "still in Outside Rustwater", "confirm": "No."}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "**Clear it fast**"}
  · {"decision": "quote_seeds_no_one", "quote": "Deliveries"}
  · {"decision": "sketch_faded", "name": "Figure 1", "made": 88, "unmentioned_turns": 5}
  prose end: gers for half a beat before she speaks. She says, not unkindly. “You’re late. And I’ve got three new jobs sitting in the queue. One’s yours—unless you’ve changed your mind.” The screen glows faintly, displaying a job title: Clear it fast — 360 bottle capsules.

## T93 (68.26s, 0 calls)
  > I tell @D I brought the valve up clean for @Q2 and ask her to pay me what the job is worth.
  at Rustwater | gold 22 | hp 20 | energy 8 | +5 min
  die check:persuasion check success 1d20=19
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Bisi Fontaine", "Rosa Jansen", "Mira"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["D"]}
  · {"decision": "ask_weight_rated", "weight": "against", "difficulty": "hard", "attitude": "neutral", "person": "Teresa Silva", "why": "It's against protocol to bypass payment through dispatch"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "gain_without_coin_dropped", "stated": 360, "why": "the prose shows no coin reaching the player"}
  · {"decision": "settled", "detail": {"source": "gain_without_coin_dropped", "gold_delta": 0, "offer": null, "money_delta": 0}}
  prose end: Then she reaches into a locked drawer beneath the counter, pulls out a small pouch of gray fabric, and dumps six heavy coin-like discs onto the surface. They clink, each one bearing an old logo stamped with a sunburst. “Here,” she says. “Take it. No receipts.”

## T94 (63.25s, 0 calls)
  > I take the discs, thank Teresa, then walk to @E Bisi and pay forty caps toward my two hundred cap debt.
  at Rustwater | gold 22 -> 21 | hp 20 | energy 8 | +6 min
  new rows: {"quest_steps": {"rows": ["#17 no progress on that job yet"], "writes": [37, 38]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["E", "D"]}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes."}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": -1.6666666666666667, "offer": 1.6666666666666667, "model": -40, "money_delta": -40}}
  · {"decision": "travel_unresolved", "note": "Travel action with no MOVE op and no resolvable destination; player stayed put."}
  · {"decision": "offer_retold", "quest": "Q10", "title": "no progress on that job"}
  prose end: d rail bridge,” he says. “They’re checking IDs now—no cap-free passes.” The wind tugs at your patched tunic as it rolls through the alley’s mouth. Teresa watches from a distance, arms folded. You’ve got forty more to pay—but someone’s already watching for you.

## T95 (55.83s, 0 calls)
  > !wait 60 wait
  at Rustwater | gold 21 | hp 20 | energy 10 | +60 min
  new rows: {"npcs": {"rows": ["#17 Raj Kelly"], "writes": [11, 17, 35]}}
  · {"decision": "name_is_a_person", "name": "Raj Kelly", "by": "ask", "why": "op_person"}
  · {"decision": "filed_at_player_place", "code": "L", "name": "Raj Kelly", "was": 5, "now": 1, "why": "filed_here"}
  · {"decision": "pencilled_in", "names": ["Raj Kelly"]}
  prose end:  menace, not with curiosity. With calculation. Teresa’s head tilts slightly toward them, then back to the wall. She says nothing. But her jaw tightens. The offer remains open. And the silence stretches like a wire between what is said and what might come next.

## T96 (55.48s, 0 calls)
  > I walk up to the hooded figure by the alley and ask Raj what he wants, one hand on my blade.
  at Rustwater | gold 21 | hp 20 | energy 10 | +5 min
  new rows: {"gm_events": {"rows": ["#15 Raj's insight about Juno's work habits is accurate; his warning tone hints at a deeper watch, not an immediate threat."], "writes": [16]}}
  die check:persuasion check success 1d20=19
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Rosa Jansen", "Mira"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["L"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Raj Kelly", "why": "They're wary of sudden moves near weapons"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*I\u2019m not here for your coin or your kind of work.*"}
  · {"decision": "sketch_identity_asked", "name": "Raj Kelly", "asked": ["K", "J", "E", "C", "B"], "answer": "B", "raw": "{'answer': 'B'}"}
  · {"decision": "sketch_merge_unsupported", "name": "Raj Kelly", "answered": "B", "known": "Chris Watanabe"}
  · {"decision": "sketch_confirmed", "name": "Raj Kelly", "evidence": "ops"}
  prose end:  don’t need to ask me what I want. You already know.” His words hang like dust in the wind. There’s no offer, no demand—only a quiet challenge, and a look that says: I’m not here for your coin or your kind of work. The silence stretches. The sun climbs higher.

## T97 (51.97s, 0 calls)
  > I tell Raj to stop watching me or I will swing my blade at him, and I take one step toward him.
  at Rustwater | gold 21 | hp 20 | energy 11 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["L", "D"]}
  · {"decision": "noun_is_no_figure", "kind": "step", "by": "ask", "first": false, "check": null}
  prose end: er second before he turns away. The moment breaks. You lower the weapon, not fully sheathed, but held at your side. The street is quiet again—only the faint hum of a failing generator down by the well and the rustle of dry leaves skittering across the cobbles.

## T98 (53.95s, 0 calls)
  > Raj is turning away, so I swing my blade at Raj Kelly to cut him off.
  at Rustwater | gold 21 | hp 20 | energy 11 | +6 min
  die check:melee check success 1d20=10
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Rosa Jansen", "Mira"], "named_in_line": false}
  · {"decision": "attack_ask_aim_only", "codes": ["D"]}
  · {"decision": "attack_found", "target": {"code": "L", "name": "Raj Kelly"}, "source": "ask", "skill": "melee", "people": ["L"]}
  · {"decision": "combat_for_aimed_check", "code": "L", "was": "not_combat"}
  · {"decision": "combat_follows_attack_check", "code": "L", "check_outcome": "success", "was": "miss", "now": "hit", "damage": 3}
  · {"decision": "unowned_weapon_dropped", "why": "unowned_weapon", "weapon": "knife", "text": "He\u2019s turning away\u2014toward the Daily Compass Deli entrance\u2014but you swing your knife low and fast, aiming to cut him
  prose end: acks away slowly—still facing you, still with hands up. “You’re not supposed to be here,” he says again. “Not after what happened.” The words hang between you and the alley’s damp walls. The only thing moving is a scrap of paper flapping against a rusted pipe.

## T99 (54.47s, 0 calls)
  > I lower my blade and tell Raj I am sorry I swung, but I want to know who he thought I was.
  at Rustwater | gold 21 | hp 20 | energy 11 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["L", "D"]}
  · {"decision": "noun_is_no_figure", "kind": "wind", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "meta_leak_repaired", "why": "markdown", "text": "*her*"}
  prose end:  it as if that’s a relief. Or maybe the opposite. A gust of light westward winds ruffles the dust at your feet, lifts the corner of your tunic, and then dies. The moment holds—two people standing in an alley with a knife on the ground and a ghost between them.

## T100 (51.92s, 0 calls)
  > I sheathe the blade, thank Raj for not fighting back, and ask Teresa @D for the next job on the board.
  at Rustwater | gold 21 | hp 20 | energy 11 | +5 min
  die check:persuasion check success 1d20=12
  · {"decision": "absent_not_an_opponent", "names": ["Chris Watanabe", "Rosa Jansen", "Mira"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["D", "L"]}
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "neutral", "person": "Teresa Silva", "why": "routine task completion"}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes."}
  prose end: You slide the knife into its sheath with a soft click, the sound swallowed by the morning breeze rustling through the alley. Raj Kelly [[L]] stands motionless in the shadows, his layered synth-leather shifting as he exhales—no threat, just caution.

100 turns: median 55.9s mean 56.5s max 82.6s; model calls median 0.0
