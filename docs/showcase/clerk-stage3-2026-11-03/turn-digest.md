
## T1 (9.28s, 0 calls)
  > I search the market square for anything useful lying around.
  at Rustwater -> Market Square | gold 12 | hp 20 | energy 16 | +15 min
  inv + ['empty bottle caps x1', 'rusty multimeter x1']
  new rows: {"locations": {"rows": ["#2 Market Square"], "writes": [15, 16]}, "gm_events": {"rows": ["#1 Player finds a useful item."], "writes": [19]}}
  die item:empty bottle caps item_count small 1=1
  die check:perception check failure 1d20=7
  · {"decision": "name_is_a_person", "name": "Maya Tanaka", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "thing", "by": "ask", "first": false, "check": null}
  · {"decision": "take_of_unowned_read_as_gain", "item": "empty bottle caps", "quantity": 1}
  prose end: p. * A couple of tattered books on electronics, sitting open on a table. Might have useful info. You keep looking, taking your time. There are no immediate threats here in the market square - just you and a few other shoppers poking through the goods for sale.

## T2 (28.4s, 0 calls)
  > I pick up the tattered electronics books from the table.
  at Market Square | gold 12 | hp 20 | energy 15 | +6 min
  inv + ['tattered electronics books x1']
  die skill:Hacking / Systems skill_gain trivial 1=1
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "electronics books", "quantity": 1}
  · {"decision": "owned_item_not_new", "item": "electronics books", "owned": "tattered electronics books", "by": "head"}
  · {"decision": "owned_item_not_new", "item": "electronics books", "owned": "tattered electronics books"}
  prose end: war knowledge, catch your eye on an old wooden table. The tattered electronics books goes into your pack. They look well-read and worn from many hands over time. You carefully pick them up, grateful for their contents and eager to learn what secrets they hold.

## T3 (13.47s, 0 calls)
  > I look around the square for a trader and ask who here sells salvage.
  at Market Square | gold 12 | hp 20 | energy 15 | +5 min
  new rows: {"npcs": {"rows": ["#1 Sofia Osei", "#2 Pavel Garcia"], "writes": [12, 22, 26, 53, 54, 55, 59]}, "locations": {"rows": ["#3 The Static Cassette"], "writes": [10, 11, 25]}}
  die check:persuasion check success 1d20=10
  · {"decision": "ask_weight_rated", "weight": "ordinary", "difficulty": "easy", "attitude": "", "person": "", "why": "A few traders in a busy market square would likely have salvage to sell."}
  · {"decision": "name_is_a_person", "name": "Pavel Garcia", "by": "ask", "why": "prose"}
  · {"decision": "name_is_a_person", "name": "Sofia Osei", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "moment", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "square", "by": "ask", "first": false, "check": null}
  · {"decision": "noun_is_no_figure", "kind": "trader", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "named_in_passing_recorded", "name": "The Static Cassette", "kind": "tavern", "parent": 2}
  · {"decision": "placed_in_scene", "name": "Sofia Osei", "unknown_place": "Market Square [[L2]]", "place": "L2"}
  · {"decision": "refused", "item": {"name": "multimeter", "tokens": ["multimeter"], "outcome": null, "taken_unasked": false}}
  · {"decision": "introduced_in_prose", "name": "Pavel Garcia", "role": "bartender"}
  · {"decision": "pencilled_in", "names": ["Sofia Osei", "Pavel Garcia"]}
  · {"decision": "sketch_confirmed", "name": "Sofia Osei", "evidence": "conversation"}
  · {"decision": "sketch_confirmed", "name": "Pavel Garcia", "evidence": "locations.keeper_npc_id"}
  · {"decision": "pronouns_pinned_on_first_scene", "pinned": [{"name": "Sofia Osei", "pronouns": "she"}]}
  prose end: who sells salvage here in the square. Do you have any parts or gear for sale?" Sofia looks up from her truck. "Sure do, traveler. I've got all sorts of odds and ends - circuitry, wiring, some pre-war gadgets still kicking. Pull up a seat if you're interested."

## T4 (10.43s, 0 calls)
  > I offer @A twenty caps for a coil of wiring.
  at Market Square | gold 12 | hp 20 | energy 15 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"I've got all sorts of odds and ends - circuitry, wiring, some pre-war gadgets still kicking. Pull up a stool if you wan"]}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "loss_not_shown", "gold_delta": -0.2, "why": "the interpreter's confirmed gold ask found no money leaving the player"}
  · {"decision": "refused", "item": {"name": "coil of wiring", "tokens": ["coil", "wiring"], "outcome": null, "taken_unasked": false}}
  · {"decision": "spend_voided", "detail": true}
  · {"decision": "settled", "detail": {"source": "offer_accepted", "gold_delta": 0, "offer": 0.2, "model": null, "money_delta": 0, "stated_delta": -0.2, "changed_by": "loss_not_shown"}}
  prose end: on of salvaged tech. Sofia Osei [[A]] has no coil of wiring on offer. "Sure do, traveler," she says with a nod. She gestures to the tech scattered about. "The coil of wiring is over there on the left." Sofia eyes your patched tunic as she waits for your offer.

## T5 (7.83s, 0 calls)
  > I offer @A twenty caps for the wiring you mentioned.
  at Market Square | gold 12 -> 11 | hp 20 | energy 14 | +6 min
  inv + ['wiring you mentioned x1']
  die item:wiring item_count small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"The coil of wiring is over there on the left.\""]}
  · {"decision": "name_is_a_person", "name": "Sofia", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "owned_item_not_new", "item": "wiring", "owned": "wiring you mentioned"}
  prose end: nt of approval in her eye as she pockets your caps. "Deal," she says, handing over the coiled wire. The Static Cassette [[L3]] is closed at this hour and its bartender Pavel Garcia [[B]] isn't around to serve drinks. But Sofia's tow truck is open for business.

## T6 (9.63s, 0 calls)
  > I pay @B twenty caps toward my debt.
  at Market Square | gold 11 | hp 20 | energy 14 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B", "A"]}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  prose end: Still owing me 180 after this?" he asks. "Still paying it off," you assure him. He grunts in acknowledgment, then turns to start pulling the first beers of the morning. There are some trinkets that might fetch a price back home, if they're not too expensive...

## T7 (9.46s, 0 calls)
  > I switch on my father's pre-war multimeter and sweep it over the nearest wall.
  at Market Square | gold 11 | hp 20 | energy 11 | +25 min
  new rows: {"gm_events": {"rows": ["#2 Off-screen movement continues around Market Square."], "writes": [26]}}
  die skill:Athletics skill_gain trivial 1=1
  die check:athletics check success 1d20=15
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "B"]}
  · {"decision": "noun_is_no_figure", "kind": "note", "by": "ask", "first": false, "check": null}
  · {"decision": "where_ended_not_confirmed", "answer": "outside Market Square, on the road or in the wilds", "confirm": "Yes."}
  prose end: father's pre-war multimeter over the nearest wall as you scan for hidden electronics. The multimeter beeps once, then falls silent - nothing much here. A tow truck rumbles past, kicking up dust on the cobblestones. You make a note to look along the coast road.

## T8 (7.5s, 0 calls)
  > I offer to sell @A my rusty multimeter for thirty caps.
  at Market Square | gold 11 | hp 20 | energy 11 | +6 min
  inv - ["father's pre-war multimeter x1"]
  · {"decision": "attack_ask_aim_only", "codes": ["A"]}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "refused", "item": {"name": "rusty multimeter", "tokens": ["rusty", "multimeter"], "outcome": null, "taken_unasked": false}}
  prose end: ach Sofia with an offer. "Hey there," you say, holding up your rusty multimeter [[I5]]. She eyes your multimeter. "Thirty bottle caps is a pretty penny for some rusted metal. It looks in decent shape though." Sofia pauses, considering the value of the salvage.

## T9 (10.57s, 0 calls)
  > I hand @B my coil of rope.
  at Market Square | gold 11 | hp 20 | energy 10 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B", "A"]}
  · {"decision": "speech_said_before_dropped", "lines": ["Still owing me 180 after this?"]}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  prose end: k at the goods on Pavel's stand. You can't help but chuckle at the two of them bargaining over your salvage. As Sofia Osei [[A]] walks away with a nod and a "Maybe next time", you're reminded that you should probably move on before the market gets too crowded.

## T10 (11.07s, 0 calls)
  > I offer @A ten caps to buy back my father's pre-war multimeter.
  at Market Square | gold 11 | hp 20 | energy 9 | +6 min
  inv + ['20 x1']
  die item:father's item_count trivial 1=1
  die item:20 item_count trivial 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "B"]}
  · {"decision": "noun_is_no_figure", "kind": "cap", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "20", "quantity": 1}
  · {"decision": "refused", "item": {"name": "father's", "tokens": ["father'"], "outcome": "loss", "taken_unasked": false}}
  · {"decision": "settled", "detail": {"source": "prose_paid", "gold_delta": -0.2, "offer": 0.1, "model": null, "money_delta": -20}}
  prose end: en bottle caps to buy back your father's rusty multimeter [[I5]]. She considers the offer. "Alright," she agrees after a moment's thought. "It'll cost you twenty though." You hand over 20 bottle caps and take the well-worn but serviceable pre-war salvage tool.

## T11 (14.13s, 0 calls)
  > Deal. Here are twenty caps for my father's pre-war multimeter, @A.
  at Market Square | gold 11 | hp 20 | energy 9 | +6 min
  new rows: {"events": {"rows": ["#1 0"], "writes": [15]}, "gm_events": {"rows": ["#3 0"], "writes": [16]}}
  die item:multimeter item_count small 1=1
  die skill:0 skill_gain small 1=1
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "B"]}
  · {"decision": "name_is_a_place", "name": "nearby.", "by": "ask", "why": "op_person"}
  · {"decision": "noun_is_no_figure", "kind": "grin", "by": "ask", "first": false, "check": null}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "multimeter", "quantity": 1}
  · {"decision": "owned_item_not_new", "item": "multimeter", "owned": "rusty multimeter"}
  prose end: e tucks it into a pocket on her tow truck. "Alright then," Sofia says, turning back to you with a hand extended. "Twenty cap-" A flicker of annoyance crosses the woman's face but she quickly schools her expression into something more neutral. "Right. Alright."

## T12 (7.99s, 0 calls)
  > I offer @B fifteen caps for a bottle of whiskey.
  at Market Square | gold 11 | hp 20 | energy 9 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B", "A"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"I suppose it's better than nothing. Let's see...\""]}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "give_not_applied", "why": "the prose hands it back or refuses it"}
  · {"decision": "settled", "detail": {"source": "offer_unanswered", "offer": 0.15, "gold_delta": 0, "money_delta": 0}}
  · {"decision": "meta_leak_repaired", "why": "the_player", "text": "the player -> you"}
  prose end: s behind him. "Here," you say, holding up the cap. "Fifteen for a whiskey if you've got one." Pavel Garcia [[B]] looks at the cap, then back at you, considering the trade. Sofia Osei [[A]] raises an eyebrow at the exchange from where she sits in her tow truck.

## T13 (8.71s, 0 calls)
  > I pay Pavel Garcia thirty caps toward my debt.
  at Market Square | gold 11 | hp 20 | energy 9 | +6 min
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B", "A"]}
  · {"decision": "offer_names_no_task", "title": "Settle Debt", "line": "About time you showed, You owe me."}
  · {"decision": "where_ended_not_confirmed", "answer": "at The Static Cassette", "confirm": "Yes, you are"}
  · {"decision": "coin_amount_not_an_item", "item": "bottle caps", "amount": "bottle caps", "coin": "bottle caps"}
  prose end: ors setting up as dawn breaks. You find Pavel Garcia [[B]] behind the counter of The Static Cassette [[L3]], his eyes tracking your approach. 30 bottle caps pass from your hand to Pavel Garcia [[B]]. "About time you showed," he says with a smirk. "You owe me."

## T14 (16.08s, 0 calls)
  > I offer to sell @A my tattered electronics books for fifty caps.
  at Market Square | gold 11 | hp 20 | energy 9 | +6 min
  inv - ['tattered electronics books x1']
  · {"decision": "attack_ask_aim_only", "codes": ["A"]}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["B"]}
  · {"decision": "name_is_a_person", "name": "Jamal Ramos", "by": "ask", "why": "op_person"}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "refused", "item": {"name": "tattered electronics books", "tokens": ["tattered", "electronics", "book"], "outcome": null, "taken_unasked": false}}
  prose end: e caps. She gives you a nod as you approach. "I think I have what you were looking for. Fifty cap-" "You've got it," Sofia interrupts with a smile. "That'll be fifty bottle caps." You slide the stack of books across the counter, pocketing the caps in exchange.

## T15 (16.05s, 0 calls)
  > I offer @A one hundred caps for my father's pre-war multimeter.
  at Market Square | gold 11 | hp 20 | energy 8 | +6 min
  inv + ["father's pre-war multimeter x1"]
  new rows: {"gm_events": {"rows": ["#4 Rumors thicken away from the player; loyalties may shift before the next meeting."], "writes": [37]}}
  · {"decision": "attack_not_found", "target": null, "source": "ask", "skill": "", "people": ["A", "B"]}
  · {"decision": "speech_said_before_dropped", "lines": ["\"I think I have what you were looking for. Fifty cap-\""]}
  · {"decision": "stays_as_shown", "place": "Market Square", "status": "not_travel"}
  · {"decision": "take_of_unowned_read_as_gain", "item": "salvage (here)", "quantity": 1}
  · {"decision": "refused", "item": {"name": "father's pre-war multimeter", "tokens": ["father's", "multimeter"], "outcome": null, "taken_unasked": false}}
  · {"decision": "refused", "item": {"name": "salvage (here)", "tokens": ["salvage", "here"], "outcome": null, "taken_unasked": false}}
  prose end: all talk, Sof. I'd take that deal." Sofia sighed, clearly weighing your offer against her other options. Her tow truck and salvage were likely in high demand this morning - the perfect bargaining chip. "Fine, but don't come crying to me when it breaks on you."

15 turns: median 10.4s mean 12.0s max 28.4s; model calls median 0
