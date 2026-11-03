
## T1 (7.93s, 0 calls)
  > I walk over to Wanda's grill and search the area around her stall for anything useful.
  at Rustwater | gold 12 | hp 20 | energy 16 | +15 min
  inv + ['multi-tool x1']
  die check:perception check success 1d20=15
  · {"decision": "name_is_a_person", "name": "Abigail Ito", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "sketch_confirmed", "name": "Maya", "evidence": "conversation"}
  prose end:  a pile of rusted pipes. You pull out an old multi-tool, its handle worn but the blades still sharp. It's not much, but in these times, every little bit helps. You tuck it into your pocket and continue to search, hoping to find more treasures among the rubble.

## T2 (9.14s, 0 calls)
  > I pick up the scrap metal from the ground.
  at Rustwater | gold 12 | hp 20 | energy 15 | +6 min
  inv + ['scrap metal x1']
  new rows: {"locations": {"rows": ["#2 Maya's General Store"], "writes": [10, 11, 12]}}
  · {"decision": "noun_is_no_figure", "kind": "handful", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "band_money_voided", "model": -100, "why": "no sum stated in the line or the prose; the die does not size money"}
  · {"decision": "new_place_not_shown", "name": "QUOTE"}
  · {"decision": "refused", "item": {"name": "rusted pipes (here)", "tokens": ["rusted", "pipes", "here"], "outcome": null, "taken_unasked": false}}
  · {"decision": "figure_is_listed_person", "hint": "a single figure"}
  prose end: r homes, holed up against the early chill. You glance north along the road that leads out of town towards the coast. But for now, it's quiet. You're just a single figure, framed in the doorway of Maya's General Store, as morning light spills across the street.

## T3 (10.54s, 0 calls)
  > I knock on Maya's shutter and ask @A what she has for sale.
  at Rustwater -> inside Maya's General Store | gold 12 | hp 20 | energy 15 | +5 min
  new rows: {"locations": {"rows": ["#3 inside Maya's General Store"], "writes": [13, 14, 15]}}
  die item:multi-tool item_count small 1=1
  die check:persuasion check success 1d20=12
  · {"decision": "attack_target_absent", "absent": {"code": "A", "name": "Maya", "place": "L2", "place_name": "Maya's General Store", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "A few people might be uncomfortable with the direct approach and assuming Maya is selling something witho
  · {"decision": "name_is_a_person", "name": "Bisi Varga", "by": "ask", "why": "op_person"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "rusted pipes", "quantity": 1}
  · {"decision": "refused", "item": {"name": "multi-tool", "tokens": ["multi", "tool"], "outcome": null, "taken_unasked": false}}
  · {"decision": "refused", "item": {"name": "rusted pipes", "tokens": ["rusted", "pipe"], "outcome": null, "taken_unasked": false}}
  prose end: r runs along one side, behind which Maya [[A]] starts sorting through boxes. "I've got this," she says pointing to a multi-tool in a plastic bag on the counter. "And these," picking up a few pieces of junk metal from a pile. "You want anything else?" she asks.

## T4 (6.84s, 0 calls)
  > I offer @A five caps for the pieces of junk metal on her counter.
  at inside Maya's General Store | gold 12 | hp 20 | energy 15 | +6 min
  die item:pieces of junk metal item_count small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"Who's there at this hour?\" she asks, her voice tired but curious."]}
  · {"decision": "stays_as_shown", "place": "inside Maya's General Store", "status": "not_travel"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "pieces of junk metal", "quantity": 1}
  · {"decision": "refused", "item": {"name": "pieces of junk metal", "tokens": ["pieces", "junk", "metal"], "outcome": null, "taken_unasked": false}}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.05, "gold_delta": 0, "money_delta": 0}}
  prose end:  dimly lit room lined with shelves of salvaged goods. You carry no pieces of junk metal. The scent of stale smoke and musty metal fills your nostrils. At the counter sits Maya [[A]], eyeing you curiously. "Looking for something in particular or just browsing?"

## T5 (10.88s, 0 calls)
  > I ask @A to name her price for the scrap she showed me.
  at inside Maya's General Store | gold 12 | hp 20 | energy 15 | +5 min
  die check:persuasion check success 1d20=13
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Maya", "why": "Most people in Maya's position would be willing to sell the scrap for a reasonable price, but 
  · {"decision": "speech_said_before_dropped", "lines": ["\"Looking for something in particular or just browsing?\" she asks.", "\"Who's there at this hour?\""]}
  · {"decision": "stays_as_shown", "place": "inside Maya's General Store", "status": "not_travel"}
  · {"decision": "loss_not_shown", "gold_delta": -0.2, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "prose", "gold_delta": 0, "offer": null, "model": -20, "money_delta": 0, "stated_delta": -0.2, "changed_by": "loss_not_shown"}}
  prose end: he steel." Maya [[A]] nods and reaches for a jar of bottle caps on the counter behind her. She starts counting them out into your hand one by one. "Here you go," she says, pushing the pile across to you once she's counted twenty. "That scrap is all yours now."

## T6 (14.01s, 0 calls)
  > Twenty is too much. I offer @A ten caps for the steel.
  at inside Maya's General Store | gold 12 | hp 20 | energy 14 | +6 min
  die skill:persuasion skill_gain small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "stays_as_shown", "place": "inside Maya's General Store", "status": "not_travel"}
  · {"decision": "loss_not_shown", "gold_delta": -0.1, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "offer", "gold_delta": 0, "offer": 0.1, "model": -10, "money_delta": 0, "stated_delta": -0.1, "changed_by": "loss_not_shown"}}
  prose end:  through the grimy windows of Maya's General Store [[L2]]. You stand across from Maya [[A]], who eyes you suspiciously behind wire-rimmed glasses. "I'm not interested in your offer," she says flatly. "It's not common to come across anything like that anymore."

## T7 (10.44s, 0 calls)
  > I shrug and let the steel go. I want to sell my multi-tool to @A for eight caps.
  at inside Maya's General Store -> The street outside | gold 12 | hp 20 | energy 14 | +6 min
  inv - ['multi-tool x1']
  new rows: {"locations": {"rows": ["#4 The street outside"], "writes": [24, 26, 29]}, "gm_events": {"rows": ["#1 Local pressure builds quietly: supply, suspicion, or opportunity moves without the player present."], "writes": [39]}}
  die item:multi-tool item_count small 1=1
  · {"decision": "attack_ask_aim_only", "codes": ["A"]}
  · {"decision": "name_is_a_person", "name": "Sasha", "by": "ask", "why": "op_person"}
  · {"decision": "refused", "item": {"name": "multi-tool", "tokens": ["multi", "tool"], "outcome": null, "taken_unasked": false}}
  · {"decision": "new_place_in_town", "place": "The street outside", "town": "Rustwater"}
  prose end: tay close if you want a piece of that price." With that, she grabs an old rifle from under the cash register and moves towards the door. You follow her lead, readying your weapon as the first customers burst in, looking for whatever it was they heard breaking.

## T8 (15.38s, 0 calls)
  > I pay @A five caps toward my debt to the Ledger.
  at The street outside | gold 12 | hp 20 | energy 14 | +6 min
  · {"decision": "attack_target_absent", "absent": {"code": "A", "name": "Maya", "place": "L3", "place_name": "inside Maya's General Store", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "where_ended_not_confirmed", "answer": "in Rustwater, outside The street outside", "confirm": "Yes, you are"}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.05, "gold_delta": 0, "money_delta": 0}}
  prose end:  along the road. Maya [[A]] steps out from Maya's General Store [[L2]] and sees you approaching. She looks tired but alert. "Ah, good to see you," she says, nodding at you as she steps out onto the sidewalk. "I hope that job in the ruins is treating you well."

## T9 (7.54s, 0 calls)
  > I pay @A five caps toward my debt to the Ledger, since she is right here.
  at The street outside | gold 12 | hp 20 | energy 14 | +6 min
  · {"decision": "attack_target_absent", "absent": {"code": "A", "name": "Maya", "place": "L3", "place_name": "inside Maya's General Store", "dead": false}, "rolled": false, "not_the_lines": null}
  · {"decision": "stays_as_shown", "place": "The street outside", "status": "not_travel"}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.05, "gold_delta": 0, "money_delta": 0}}
  prose end: sers heading to the bakeries and markets. You've been meaning to pay down some of your debt to the Ledger, who runs the city's records and loans. Maya [[A]] emerges from the shop behind you. "Oh!" she calls out cheerfully. "Good to see you're not avoiding me!"

## T10 (15.69s, 0 calls)
  > I turn to Maya and pay her ten caps toward my debt.
  at The street outside | gold 12 -> 11 | hp 20 | energy 14 | +6 min
  die item:bottle cap bundle item_count trivial 1=1
  die item:bottle cap bundle item_count trivial 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "offer_names_no_task", "title": "pay off debt", "line": "About time, I was starting to think you didn't want to pay me back."}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "bottle cap bundle", "quantity": 1}
  · {"decision": "repeated_grant_dropped", "item": "bottle cap bundle"}
  · {"decision": "refused", "item": {"name": "bottle cap bundle", "tokens": ["bottle", "bundle"], "outcome": null, "taken_unasked": false}}
  prose end: [[A]] smiles, gathering up your debt with one hand while reaching for a pack of cigarettes with the other. "About time," she says, lighting one up as she counts out the cap bundles into two neat stacks. "I was starting to think you didn't want to pay me back."

## T11 (10.16s, 0 calls)
  > I pay @A seven more caps toward my debt.
  at The street outside | gold 11 | hp 20 | energy 15 | +6 min
  die skill:persuasion skill_gain trivial 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"Oh! I was starting to think you didn't \u2013\" She takes a look at you and seems to notice for the first time that you're no"]}
  · {"decision": "name_is_a_person", "name": "Eldred", "by": "ask", "why": "op_person"}
  · {"decision": "where_ended_not_confirmed", "answer": "still in The street outside", "confirm": "No."}
  · {"decision": "gain_without_coin_dropped", "stated": 7, "why": "the prose shows no coin reaching the player"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "capstripon", "quantity": 1}
  · {"decision": "refused", "item": {"name": "capstripon", "tokens": ["capstripon"], "outcome": null, "taken_unasked": false}}
  · {"decision": "settled", "detail": {"source": "gain_without_coin_dropped", "gold_delta": 0, "offer": null, "money_delta": 0}}
  prose end: eet outside [[L4]] is crowded this morning, people hurrying past without even glancing at you. You step up onto the porch and push open the screen door. Maya [[A]] looks up from where she's counting out some change at the cash register. "What do we have here?"

## T12 (7.23s, 0 calls)
  > I pay @A seven caps toward my debt.
  at The street outside | gold 11 | hp 20 | energy 15 | +6 min
  die item:183 cap payment from Maya [[A]] item_count trivial 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "noun_is_no_figure", "kind": "look", "by": "word_class", "why": "act noun"}
  · {"decision": "where_ended_not_confirmed", "answer": "still in The street outside", "confirm": "No."}
  · {"decision": "take_of_unowned_read_as_gain", "item": "183 cap payment from Maya ]", "quantity": 1}
  · {"decision": "refused", "item": {"name": "183 cap payment from Maya ]", "tokens": ["from", "maya", "payment"], "outcome": null, "taken_unasked": false}}
  prose end: difference now, leaving 176 more to go before your accounts are cleared. The door jingles again as another customer enters, looking for supplies and a bit of gossip. Maya [[A]] smiles at them before turning back to you with a look that says the deal is sealed.

## T13 (9.86s, 0 calls)
  > I hand @A my rope.
  at The street outside | gold 11 | hp 20 | energy 15 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "stays_as_shown", "place": "The street outside", "status": "not_travel"}
  prose end: n you to hand over. The street is quiet except for the occasional clop-clop of a passing horse. You're still a few paces from the shop when you notice Maya [[A]] watching you from the doorway. "About time," she says with a nod towards your rope. "You're late."

## T14 (14.63s, 0 calls)
  > I take out my father's multimeter and sweep it along the shop wall.
  at The street outside | gold 11 | hp 20 | energy 12 | +25 min
  new rows: {"npcs": {"rows": ["#2 Man 1"], "writes": [14, 15, 18, 37]}}
  die skill:Athletics skill_gain trivial 1=1
  die check:athletics check success 1d20=16
  · {"decision": "quote_said_by_a_person", "quote": "You know your way around electronics,"}
  · {"decision": "stays_as_shown", "place": "The street outside", "status": "not_travel"}
  · {"decision": "pencilled_in", "names": ["Man 1"]}
  prose end: hes your work from inside the glass front doors. He takes a drag from his cigarette, exhaling slowly as he considers you. "You know your way around electronics," he says at last, voice rough from years of smoking. "I might have some work for someone like you."

## T15 (8.96s, 0 calls)
  > I offer the man in the doorway three caps for his cigarette.
  at The street outside | gold 11 | hp 20 | energy 11 | +6 min
  new rows: {"gm_events": {"rows": ["#2 A delayed consequence of recent public actions continues off-screen."], "writes": [28]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "quote_not_said_by_a_person", "quote": "Three for one?"}
  · {"decision": "stays_as_shown", "place": "The street outside", "status": "not_travel"}
  · {"decision": "quote_seeds_no_one", "quote": "Three for one?"}
  · {"decision": "sketch_identity_asked", "name": "Man 1", "asked": ["A"], "answer": "new", "raw": "{'answer': 'new'}"}
  · {"decision": "sketch_confirmed", "name": "Man 1", "evidence": "player_name"}
  prose end: ou and the cigarette he's been enjoying throughout the early morning. After a moment, he pockets his half-finished drag. "Fine," he says, taking the coin from your outstretched palm. He hands over the cigarette in exchange, not meeting your eyes as he does so.

15 turns: median 10.2s mean 10.6s max 15.7s; model calls median 0
