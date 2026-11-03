| Turn | Severity | Class | What happened | Evidence |
|---|---|---|---|---|
| T02 | S2 | narrator decides for player | Prose: "You fish out your wallet and count out the money. The knife is yours now." after only asking the price | turns/002.json narration |
| T03 | S1 | item granted though Clerk refused | clerk_no_offer ok=false, yet inventory gained knife x1 (delta.inventory.knife 0->1, write 19) and gold stays 12 (no payment) | turns/003.json engine.delta, clerk notes |
| T03 | S3 | engine line contradicts prose | clerk_line_contradicted inserted "Nothing is settled on the knife's price." right after prose "take the offered payment and hand over the sheathed knife" | turns/003.json narration |
| T04 | S1 | duplicate grant | Bought one knife (clerk_applied quantity_delta 1) but inventory knife x1 -> x3 (delta.inventory.knife 1->3); T03's phantom knife stays | turns/004.json engine.delta |
| T04 | S3 | code leak in engine line | clerk_line_inserted beat "Keeper 1 [[A]] hands over the knife." shows raw [[A]] in prose; also line placed before the player's own offer speech | turns/004.json notes |
| T04 | S1 | currency scale | purse_units 1200 -> 1180 for 20 caps: 12 'gold' mirror = 1200 units, so purse is 1200 caps not 12 (coordinator says 1 cap = 100 units; delta shows -20 units = 20 caps) | turns/004.json engine.delta |
| T05 | S1 | sale not settled | Prose: "Thirty it is." he "sets down twenty cap on the bar along with your weapon"; save unchanged (gold 11, knife x3); Clerk candidate sell knife->A 30 dropped, why "the model says no" | turns/005.json notes clerk_on |
| T05 | S3 | prose contradicts itself/line | Agreed 30, handed 20; scene jumped to a tavern and bartender instead of keeper A; [[I1]] code leaked on "leather boots" | turns/005.json narration |
| T06 | S1 | debt payment not settled | Prose "Your debt is paid for now" and keeper "takes the tokens"; gold 11 -> 11, no debt change, no clerk_debt_paid; Clerk bound "Bisi" to Keeper 1 and dropped it "the model says no" | turns/006.json notes |
| T06 | S3 | prose invents | "20 worn capsule halves", "the rusty old cutlass you sold to buy passage here" (player never sold one); code [[L1]] leaked | turns/006.json narration |
| T07 | S1 | junk holding filed | clerk_scene_filed proposal holding item "items are" (from "The items are scattered about haphazardly"); real finds (radio, tools, wire, vial) not filed | turns/007.json clerk_scene_filed |
| T07 | S2 | narrator acts for player | "you carefully pocket the vial" though I only searched; save inventory unchanged | turns/007.json narration |
| T08 | S1 | refused take still granted | clerk_not_held ok=false for "old radio", yet inventory radio 0->1 (delta write 12); the scene filing came after the check so the holding existed only post hoc | turns/008.json notes/delta |
| T08 | S3 | contradiction line reads wrong | Inserted "There is no old radio here to take." between "You pick up the radio" and "You stuff it into your pack" | turns/008.json narration |
| T09 | S3 | prose contradicts save | Narration: radio "sits at your feet", but inventory holds radio x1 (not dropped) | turns/009.json narration |
| T09 | S3 | narrator speaks for NPC against intent | gatekeeper says "You've got some nerve trying to bargain with me" with no counter on record | turns/009.json narration |
| T10 | S1 | item from nowhere | inventory ancient-looking device 0->1 while prose has another man selling it for 15 caps; I did nothing | turns/010.json engine.delta |
| T10 | S1 | offer on record not accepted (again T05/T06) | candidate sell radio A 15 by offer_id 2, asked, dropped "the model says no" | turns/010.json clerk_on |
| T11 | S3 | no refusal shown | Give of an unheld rope was dropped quietly by the candidate ask; no clerk_not_held, no line telling the player; prose silent on the rope | turns/011.json clerk_on |
| T12 | S3 | code leak | "pull out the knife [[I6]]" and "nodding at the knife [[I6]]" left in player-facing prose (clerk_line_shown quoted the code) | turns/012.json narration |
| T13 | S1 | wrong creditor | clerk_debt_paid creditor "Tomas Lambert" (the person I named with @B as go-between), not the Ledger; the 20 caps went to B's purse (npc_purse {"2":20}) while prose has the keeper stating the debt | turns/013.json notes |
| T13 | S3 | code leak (again T04) | inserted "You pay Tomas Lambert [[B]] 20 bottle caps." | turns/013.json clerk_line_inserted |
| T14 | S1 | offer read as a payment | "offer her thirty caps for it" became act pay, 30 caps taken (1160->1130) for nothing; no item, no offer record, no debt change | turns/014.json clerk_applied |
| T14 | S3 | code leak (again T04) | inserted "for Keeper 1 [[A]]" | turns/014.json clerk_line_inserted |
| T15 | S1 | clear payment dropped | "I pay @B forty caps toward my debt." candidate pay B 40 dropped "the model says no"; no purse move, no debt move; prose put my words in my mouth ("I pay forty, towards my one-eighty debt") | turns/015.json clerk_on |
| T15 | S2 | narrator speaks for player | narration contains quoted line "I pay forty, towards my one-eighty debt." | turns/015.json narration |
| T15 | S3 | slow turns | T12 60.9 s, T15 73.5 s vs ~9 s typical | turns/012.json, 015.json seconds |
