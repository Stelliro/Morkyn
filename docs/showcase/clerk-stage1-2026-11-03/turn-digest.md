
## T1 (9.07s, 0 calls)
  > I look around the camp and search the stall nearest my tent for anything useful.
  at Rustwater | gold 12 | hp 20 | energy 16 | +15 min
  inv + ['matches x1']
  die item:matches item_count small 1=1
  die check:perception check success 1d20=13
  · {"decision": "noun_is_no_figure", "kind": "nearby", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "sign", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "unfinished_tail_repaired", "why": "unfinished_tail", "text": "After searching for a bit, you manage to find:\n\n- A small metal container of mat"}
  prose end: enged goods. There are pre-war books, tools, electronics - anything that wasn't completely destroyed in the apocalypse seems to have ended up here. You methodically look through a few piles, keeping an eye out for anything that might be useful on your journey.

## T2 (7.58s, 0 calls)
  > I ask the stall keeper what the knife on his table costs.
  at Rustwater | gold 12 | hp 20 | energy 16 | +5 min
  new rows: {"npcs": {"rows": ["#1 Keeper 1"], "writes": [12, 13, 35]}}
  die check:persuasion check critical_success 1d20=20
  · {"decision": "ask_weight_rated", "weight": "free", "difficulty": "trivial", "attitude": "", "person": "", "why": "Most shoppers would ask about the price of an item."}
  · {"decision": "noun_is_no_figure", "kind": "stall", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "knife", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "particularly", "by": "ask", "first": false, "check": null}
  · {"decision": "quote_said_by_a_person", "quote": "Looking for a new blade, are ya?"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "band_money_voided", "model": -150, "why": "no sum stated in the line or the prose; the die does not size money"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "hand-forged hunting knife", "quantity": 1}
  · {"decision": "coin_amount_not_an_item", "item": "bottle caps", "amount": "bottle caps", "coin": "bottle caps"}
  · {"decision": "refused", "item": {"name": "hand-forged hunting knife", "tokens": ["hand", "forged", "hunting", "knife"], "outcome": "gain", "taken_unasked": true}}
  · {"decision": "figure_is_one_here", "kind": "keeper", "names": ["Keeper 1"]}
  · {"decision": "pencilled_in", "names": ["Keeper 1"]}
  prose end: ght up at your interest. "That's a beauty, ain't it? It's hand-forged and sharpened to a razor's edge." "Aye, I crafted it myself," he boasts. "It'll set ya back 150 bottle caps though." You fish out your wallet and count out the money. The knife is yours now.

## T3 (8.77s, 0 calls)
  > I offer @A twenty caps for the knife.
  at Rustwater | gold 12 | hp 20 | energy 15 | +6 min
  inv + ['knife x1']
  new rows: {"npcs": {"rows": ["#2 Tomas Lambert"], "writes": [13, 22, 43, 44]}}
  die player.health_delta 1d4=2 (turn_bands)
  die item:knife item_count small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "name_is_a_person", "name": "Tomas Lambert", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "smile", "by": "ask", "first": false, "check": null}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes"}
  · {"decision": "placed_in_scene", "name": "Tomas Lambert", "unknown_place": "[[L1]]", "place": "L1"}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.2, "gold_delta": 0, "money_delta": 0}}
  · {"decision": "figure_is_one_here", "kind": "keeper", "names": ["Keeper 1"]}
  · {"decision": "pencilled_in", "names": ["Tomas Lambert"]}
  · {"decision": "sketch_confirmed", "name": "Keeper 1", "evidence": "ops"}
  prose end: looks at the bottle caps, then back up at you. A slight smile plays on their lips as they take the offered payment and hand over the sheathed knife to you. Nothing is settled on the knife's price. "An agreeable deal," they murmur, "I appreciate your business."

## T4 (9.95s, 0 calls)
  > Deal. I hand over twenty caps and take the knife, if @A agrees.
  at Rustwater | gold 12 -> 11 | hp 20 | energy 15 | +6 min
  inv + ['knife x3']
  inv - ['knife x1']
  die item:knife item_count small 1=1
  die item:knife item_count small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"I see you've noticed my blade. It's quite fine, isn't it? I'm sure we could come to an agreement.\"", "\"An agreeable deal, I appreciate your business.\""]}
  · {"decision": "name_is_a_person", "name": "unnamed keeper", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "role_name_is_the_holder", "role": "unnamed keeper", "name": "Keeper 1"}
  · {"decision": "repeated_grant_dropped", "item": "knife"}
  · {"decision": "figure_is_one_here", "kind": "keeper", "names": ["Keeper 1"]}
  prose end: he greets you with a nod. "Twenty caps for the knife," you offer, holding up the bottle cap money. The keeper considers your offer, then nods slowly in agreement. "Very well. Here you go - take the knife." He hands over the blade as he pockets the twenty caps.

## T5 (8.48s, 0 calls)
  > I sell one of my spare knives to @A for thirty caps.
  at Rustwater | gold 11 | hp 20 | energy 15 | +6 min
  new rows: {"npcs": {"rows": ["#3 Vikram"], "writes": [9, 12, 16, 37]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "name_is_a_place", "name": "Kim Park", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "spare", "by": "ask", "first": false, "check": null}
  · {"decision": "quote_said_by_a_person", "quote": "Alright, what have ya got?"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "name_fits_the_sex_shown", "given": "Kim Park", "drawn": "Vikram", "shown": "male"}
  · {"decision": "placed_in_scene", "name": "Vikram", "unknown_place": "Rustwater Pharmacy", "place": "L1"}
  · {"decision": "give_taken_from_line", "item": "knife"}
  · {"decision": "given_as_asked", "item": "knife", "quantity": 1}
  · {"decision": "trade_held_one_sided", "items": ["knife"], "price": "thirty caps", "price_units": 30, "counterpart": "coin", "money_delta": 0, "why": "no coin reached the player"}
  · {"decision": "figure_referred_back_none_here", "kind": "bartender"}
  · {"decision": "pencilled_in", "names": ["Vikram"]}
  prose end:  You reach into your pack and pull out a spare hunting dagger. "I'll take thirty cap for it." The bartender examines the dagger, turning it over in his hands. He nods slowly. "Thirty it is." With that, he sets down twenty cap on the bar along with your weapon.

## T6 (10.21s, 0 calls)
  > I pay Bisi twenty caps toward my debt.
  at Rustwater | gold 11 | hp 20 | energy 15 | +6 min
  new rows: {"npcs": {"rows": ["#4 Pete"], "writes": [12, 19, 21, 23, 40]}, "locations": {"rows": ["#2 Rustwater market entrance"], "writes": [11]}}
  die item:short sword item_count small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"Quite fine, isn't it? I'm sure we could come to an agreement...\""]}
  · {"decision": "name_is_a_person", "name": "unnamed keeper", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "gain_op_on_an_offer_dropped", "stated": 20, "offer": 0.2}
  · {"decision": "player_paid_outright", "amount": 0.2, "line": "I pay Bisi twenty caps toward my debt."}
  · {"decision": "role_figure_is_known_person", "name": "unnamed keeper", "known": "Keeper 1"}
  · {"decision": "job_dropped_from_name", "name": "1", "job": "Keeper"}
  · {"decision": "held_not_gained", "item": "short sword"}
  · {"decision": "loss_not_shown", "gold_delta": -0.2, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "refused", "item": {"name": "short sword", "tokens": ["short", "sword"], "outcome": "gain", "taken_unasked": false}}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "player_paid", "gold_delta": 0, "offer": 0.2, "model": null, "money_delta": 0, "stated_delta": -0.2, "changed_by": "loss_not_shown"}}
  · {"decision": "unfinished_tail_repaired", "why": "unfinished_tail", "text": "==="}
  · {"decision": "figure_is_one_here", "kind": "keeper", "names": ["Keeper 1"]}
  · {"decision": "filed_at_player_place", "code": "D", "name": "Pete", "was": 2, "now": 1, "why": "filed_here"}
  · {"decision": "pencilled_in", "names": ["Pete"]}
  prose end:  Their voice trails off suggestively, leaving the rest unsaid. It's a good find - better than the rusty old cutlass you sold to buy passage here. For now, at least. Your debt is paid for now... but there's still much work ahead in this city of rust and shadow.

## T7 (9.14s, 0 calls)
  > I search the stalls and the ground near the market entrance.
  at Rustwater | gold 11 | hp 20 | energy 14 | +15 min
  new rows: {"gm_events": {"rows": ["#1 Vikram pursues private business that may matter later."], "writes": [25]}}
  die check:perception check success 1d20=19
  · {"decision": "absent_not_an_opponent", "names": ["Tomas Lambert", "Vikram", "Pete"], "named_in_line": false}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "noun_is_no_figure", "kind": "stall", "by": "ask", "first": false, "check": null}
  · {"decision": "quote_said_by_a_person", "quote": "Looking for something specific?"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "figure_referred_back_none_here", "kind": "woman"}
  prose end: t looks delicate and precious amidst all this junk. Curiosity piqued, you carefully pocket the vial before standing back up. The old woman watches you intently from beneath her worn hat. "Find what you're looking for?" she asks, a glint of mischief in her eye.

## T8 (7.81s, 0 calls)
  > I pick up the old radio from the blanket.
  at Rustwater | gold 11 | hp 20 | energy 14 | +6 min
  inv + ['radio x1']
  die item:radio item_count small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "new_place_not_shown", "name": "Rustwater market"}
  · {"decision": "role_kept", "name": "Tomas Lambert", "kept": "building super", "given": "local"}
  · {"decision": "figure_ambiguous", "kind": "keeper", "here": ["Pete", "Keeper 1"]}
  · {"decision": "figure_is_one_here", "kind": "keeper", "names": ["Pete", "Keeper 1"]}
  · {"decision": "sketch_confirmed", "name": "Tomas Lambert", "evidence": "ops"}
  · {"decision": "sketch_identity_asked", "name": "Pete", "asked": ["A", "C", "B"], "answer": "B", "raw": "{'answer': 'B'}"}
  · {"decision": "sketch_merge_unsupported", "name": "Pete", "answered": "B", "known": "Tomas Lambert"}
  · {"decision": "sketch_confirmed", "name": "Pete", "evidence": "ops"}
  prose end: ght trade for the parts." He motions with his head towards Rustwater [[L1]] proper. "If you're looking to sell, there's always someone at the market who'll give you a price. If it's salvage you need, there's a few places in town that might have what you want."

## T9 (12.21s, 0 calls)
  > I offer the gate keeper @A ten caps for the radio's parts, no wait, I sell him the radio for fifteen caps.
  at Rustwater | gold 11 | hp 20 | energy 14 | +15 min
  die item:radio item_count small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "D"]}
  · {"decision": "noun_is_no_figure", "kind": "radio", "by": "ask", "first": false, "check": null}
  · {"decision": "give_taken_from_line", "item": "radio"}
  · {"decision": "given_as_asked", "item": "radio", "quantity": 1}
  · {"decision": "trade_held_one_sided", "items": ["radio"], "price": "fifteen caps", "price_units": 15, "counterpart": "coin", "money_delta": 0, "why": "no coin reached the player"}
  · {"decision": "refused", "item": {"name": "radio", "tokens": ["radio"], "outcome": null, "taken_unasked": false}}
  prose end: r away. No price is agreed for the radio. "Morning," calls a voice from behind you. You turn to find the gatekeeper, a man in his fifties with graying hair and a stern expression, emerging from the guardhouse. "You've got some nerve trying to bargain with me."

## T10 (10.15s, 0 calls)
  > Deal at fifteen caps? I hold out the radio to @A and wait for his answer.
  at Rustwater | gold 11 | hp 20 | energy 14 | +15 min
  inv + ['ancient-looking device x1']
  die item:the ancient-looking device item_count small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "D"]}
  · {"decision": "noun_is_no_figure", "kind": "shop", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "step", "by": "ask", "first": false, "check": null}
  · {"decision": "quote_not_said_by_a_person", "quote": "Canned Goods - 10 c per can."}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "quote_seeds_no_one", "quote": "Canned Goods - 10 c per can."}
  · {"decision": "figure_referred_back_none_here", "kind": "man"}
  · {"decision": "sketch_faded", "name": "Vikram", "made": 6, "unmentioned_turns": 5}
  prose end: lling this rare item," he calls out to the onlookers, "for just fifteen cap pieces! Make an offer." You pause a few steps away from him, the offered price and deal still hanging in your thoughts. The man notices you approaching and looks up at you expectantly.

## T11 (9.65s, 0 calls)
  > I hand @A my rope.
  at Rustwater | gold 11 | hp 20 | energy 14 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "D"]}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  prose end: d [[A]] looks up at you from behind a cluttered desk, morning light streaming through the window beside them. The room is small but filled with shelves of dusty books and parchments. "Salutations," says the keeper, "what brings you to Rustwater this fine day?"

## T12 (60.87s, 0 calls)
  > I draw the knife and check its edge.
  at Rustwater | gold 11 | hp 20 | energy 14 | +6 min
  new rows: {"npcs": {"rows": ["#5 Toma 1"], "writes": [7, 11, 14, 15, 18, 39]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "D"]}
  · {"decision": "op_name_is_a_kind", "name": "Tomas", "kind": "Toma"}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Rustwater, on the road or in the wilds", "confirm": "Yes, you are"}
  · {"decision": "op_figure_is_a_kind", "name": "Tomas", "kind": "Toma"}
  · {"decision": "meta_leak_repaired", "why": "period_before_tag", "text": "e.\" he says"}
  · {"decision": "unnamed_figure_numbered", "name": "Toma 1", "code": "E", "attitude": "neutral", "by": "op"}
  · {"decision": "pencilled_in", "names": ["Toma 1"]}
  prose end: th your sleeve just in case. It's an important tool for a salvage runner like yourself. Tomas walks over to you as you're checking the edge. "Nice blade there," he says, nodding at the knife [[I6]]. "You ever need work on that kind of thing, I may know a guy."

## T13 (11.87s, 0 calls)
  > I pay @B twenty caps toward my debt to the Ledger, he says he knows the Ledger's collector.
  at Rustwater | gold 11 | hp 20 | energy 14 | +6 min
  new rows: {"locations": {"rows": ["#3 Rustwater Ledger's Office"], "writes": [16, 17]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B", "A", "D", "E"]}
  · {"decision": "name_is_a_person", "name": "Ines", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "named_in_passing_recorded", "name": "Rustwater Ledger's Office", "kind": "", "parent": 1}
  · {"decision": "coin_amount_not_an_item", "item": "20 bottle caps", "amount": "20 bottle caps", "coin": "bottle caps", "units": 20}
  · {"decision": "coin_amount_not_an_item", "item": "180 bottle caps", "amount": "180 bottle caps", "coin": "bottle caps", "units": 180}
  · {"decision": "figure_ambiguous", "kind": "keeper", "here": ["Pete", "Keeper 1"]}
  · {"decision": "figure_is_one_here", "kind": "keeper", "names": ["Pete", "Keeper 1"]}
  · {"decision": "payout_refused", "quest": "Find a missing person or object", "reasons": ["unknown_quest", "evidence_not_in_text"], "quote": "", "passive": false}
  prose end: e keeper says bluntly. "We've been patient but our patience has limits." Tomas interjects before you can respond. "Nah, we got an understanding. Juno here might be able to help us find that collector we're looking for." He gestures at you with a knowing smirk.

## T14 (12.15s, 0 calls)
  > I ask the keeper in the Ledger's office what she wants for the ancient-looking device on her shelf, then offer her thirty caps for it.
  at Rustwater | gold 11 | hp 20 | energy 14 | +5 min
  die check:persuasion check critical_success 1d20=20
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "D"]}
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "neutral", "person": "Keeper 1", "why": "The keeper might be interested in selling her unique, ancient-looking device for the right
  · {"decision": "noun_is_no_figure", "kind": "factory", "by": "ask", "first": false, "check": null}
  · {"decision": "quote_said_by_a_person", "quote": "Where did you come by this? I've seen nothing like it since before the bombs fel"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "figure_ambiguous", "kind": "keeper", "here": ["Pete", "Keeper 1"]}
  · {"decision": "figure_is_one_here", "kind": "keeper", "names": ["Pete", "Keeper 1"]}
  prose end: hirty bottle caps is a good price for it. But if I were you, I'd be asking more, given what's inside." She hands the device back to you, but doesn't let go immediately as she eyes you. "Careful out there, salvage runner. Rustwater can be dangerous after dark."

## T15 (73.48s, 0 calls)
  > I pay @B forty caps toward my debt.
  at Rustwater | gold 11 | hp 20 | energy 14 | +6 min
  new rows: {"gm_events": {"rows": ["#2 Rumors thicken away from the player; loyalties may shift before the next meeting."], "writes": [35]}}
  die item:180 item_count trivial 1=1
  die item:40 item_count trivial 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B", "A", "D", "E"]}
  · {"decision": "name_is_a_person", "name": "Daniela Osei", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Rustwater", "status": "not_travel"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "180", "quantity": 1}
  · {"decision": "refused", "item": {"name": "180", "tokens": ["180"], "outcome": null, "taken_unasked": false}}
  · {"decision": "refused", "item": {"name": "40", "tokens": [], "outcome": null, "taken_unasked": false}}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.4, "gold_delta": 0, "money_delta": 0}}
  prose end:  Lambert [[B]], the building super, looks up from his desk as you enter. "Ah," he greets you, "back to pay your dues?" "I pay forty, towards my one-eighty debt." Tomas considers this. He's been patient but our patience has limits. Nah, we got an understanding.

15 turns: median 9.9s mean 17.4s max 73.5s; model calls median 0
