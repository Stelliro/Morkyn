# The clerk's shadow read of the qwen30 waste100 run (stage 2, no model)

`tools/clerk_shadow_replay.py /home/stelliro/STELLIROS_WORKSHOP/morkyn-runs/qwen30-waste100-2026-11-02`, 2026-11-03:
the keyword candidates app/clerk_read.py builds from each recorded player line and the turn's `before` state,
with the yes/no ask returning None (no model loaded). People here come from the newest `db/turn-0N0.md`
export at or before the turn, so a person minted in the last nine turns is "nobody named" here; the live
turn sees them. Buy and sell say "price stated" because the replay has no offer records.

## Summary

1. 23 of 96 player lines built a candidate (27 candidates; 4 of the 100 turns were `!wait` commands). With no model, only the code-built ones (T49 `@E`, T64 `!I5 @J`, T68 `@E`, T94 `@E`) would survive; every name-built one needs its one yes/no.
2. Known fault turns, right candidate: T42 sell circuit board to Rosa at 5 (the T42-45 sale, never settled live); T52 buy knife from Rosa at 20 and T53 pay Rosa 10 + take knife (the T52-55 knife, paid wrong live); T49 pay Bisi 20, T68 pay Bisi 30, T94 pay Bisi 40 (not here: she was elsewhere, which is right) and T24 pay 30 (Bisi was minted that very turn, so the replay's export has nobody; the live turn has her). 7 of the 10 fault turns with a move in the line got the right form.
3. Misses: T43 "ask Rosa to count out my five caps" and T55 "ask her to hand me the pipe" build nothing by design (asked for is the other side's act); T54 reads "I offer ten caps" as a pay to Rosa, not a buy of the pipe (the pipe is in the asked clause); T45 "pick up the six caps from the tile" is coin lying there, a scene find for stage 3's reader, not a line move.
4. T56 and T60 (listed as takes) carry no item move in the line ("tuck the wire into my belt", "with the wire in my fist"): no candidate, and that is right; their faults were unrecorded moves. T40 builds take circuit board + buy board at 5 with nobody named (the woman was not on record yet): the clerk would refuse the buy as `clerk_not_here` until Rosa is filed that turn.
5. What the clerk would newly show: T11 "hand the valve to @C" is `not_held` because T10's take never filed the valve (the record's fault, now visible); T32 "I offer it for ten caps" is read as a pay because the medical tube was never filed either. Nothing in the replay wrote anything.

## Every turn

```
T001 | I walk up to Zeke and ask him what he means, I live here and run salvage for the Ledger. | -
T002 | I tell @A I do not know, and ask him where I can find the salvage board. | -
T003 | I look at the salvage board and read what jobs are posted. | -
T004 | I tell @A I will take the pump repair job at 3rd Street Well, and ask what it pays. | -
T005 | I head out to the 3rd Street Well to look at the pump. | -
T006 | I use Live Wire Sense on the wire coil beneath the pump. | -
T007 | I ask Chiara what she would do if the wire were live, and whether she will help me fix the pump for a cut of t | -
T008 | I tell @C I will bring her a valve, and ask where the east feed is. | -
T009 | I climb down into the collapsed tunnel under the archway to look for the missing valve. | -
T010 | I take the valve, put it in my pack, and climb back up to Chiara. | take / valve / - / - [no holdings record in replay]
T011 | I hand the valve to @C and tell her it is clean, and ask what she will give me for it. | give / valve / C Chiara Novak / - [not_held, here]
T012 | I tell @C two caps is too little, I want ten caps for the valve. | -
T013 | I tell @C five caps is fair, and ask her to pay me now. | -
T014 | I pull my hand back and say I do not know what the scar is, and I just want my five caps for the valve. | -
T015 | I leave the single cap on the bench, tell @C she can keep it, and head back to #L1 to ask about the pump job p | -
T016 | I stop and ask Teresa Silva if she handles the pump repair job and what it pays. | -
T017 | I tell @D I accept the pump job at fifty caps, and ask her to write it down on her clipboard. | -
T018 | I head to #L4 and try to get the seized pump working, using the multimeter on the wiring. | use / father's pre-war multimeter (I4) / - / - [held]
T019 | I tell @A to leave the note alone and read it myself, then I use Live Wire Sense on the cut wire at the juncti | -
T020 | I ask @C if she can splice the cut wire back together while I hold the multimeter on it. | -
T021 | I try the pump handle to see if water comes now. | -
T022 | I remind @C that I already gave her the clean valve, and ask her to fit it into the pump. | -
T023 | I leave the pump for now and head to #L1 to find a Ledger clerk and pay 30 caps toward my 200-cap water filter | pay / - / - / 30 bottle caps [nobody named, can_pay]
T024 | I count out thirty caps and hand them to Bisi, and ask her to mark them against my debt. | pay / - / - / 30 bottle caps [nobody named, can_pay]
T025 | !wait 360 sleep | (skipped: command or empty)
T026 | I walk to the Ledger counter and ask @E how much of my 200-cap debt is still owed. | -
T027 | I ask @E whether the Ledger has heard anything about a caravan that went north to the Glassfields a month ago, | -
T028 | I pack my multimeter, leave the Ledger and head out of Rustwater into the dead suburbs to look for salvage. | -
T029 | I keep my hand away from my pack and tell the man in the lab coat I am Juno, a salvage runner from Rustwater,  | -
T030 | I look around the road for anything that wants to hurt me, and walk toward the thumping sound behind the broke | -
T031 | I search the vending machine and the rubble around it for anything worth salvaging. | -
T032 | I tell @H I found a medical tube, and ask if he wants to buy it. I offer it for ten caps. | pay / - / H Omar Laurent / 10 bottle caps [here, can_pay]
T033 | I tell @H it was under the vending machine down the road, and ask if he will take five caps for it. | -
T034 | I tell @H no, I will not work ten hours for nothing, I take the tube back and walk up the old interstate looki | take / tube / - / - [no holdings record in replay]
T035 | I step toward the masked stranger and throw a punch at his head. | -
T036 | I swing my fist at the masked stranger's ribs again and try to knock him down. | -
T037 | I pick up the bottle cap at my feet, then kick the masked stranger in the knee as he raises the pipe. | -
T038 | I use Live Wire Sense on the buried power line humming under the interstate gate. | -
T039 | I head down into the drainage tunnels under the dam, where I know the way, to search for salvage. | -
T040 | I take the circuit board, and ask the woman her name, and offer her five caps for the board. | take / circuit board / - / - [no holdings record in replay] ; buy / board / - / 5 bottle caps [nobody named, can_pay, price stated]
T041 | I tell Rosa Teo is my brother, not my father, and ask her what she knows about him. Then I ask if she will buy | -
T042 | I tell Rosa five caps is fine and hand her the circuit board. | sell / circuit board (I5) / J Rosa Jansen / 5 bottle caps [held, here, price stated]
T043 | I ask Rosa to count out my five caps now that she has the board. | -
T044 | !wait 60 wait | (skipped: command or empty)
T045 | I pick up the six caps from the tile and put them in my pocket, then thank Rosa. | -
T046 | I head to #L4 to see whether the pump at the well is working yet. | -
T047 | I ask Quinn where Chiara Novak is, and tell her I already gave Chiara a valve for this pump. | -
T048 | I tell @C I will look for the right valve in the tunnels, and head back to #L1 to pay @E some of my debt. | -
T049 | I walk up to the Ledger counter at #L1 and hand @E twenty caps toward my 200-cap debt. | pay / - / E Bisi Fontaine / 20 bottle caps [here, can_pay]
T050 | I thank @E and ask her if she knows who left a note about Teo in the river tunnels west of the dam. | -
T051 | I ask @J if she has a weapon for sale, a pipe or a knife, and what she wants for it. | -
T052 | I offer Rosa twenty caps for the knife. | buy / knife / J Rosa Jansen / 20 bottle caps [here, can_pay, price stated]
T053 | I pay Rosa the extra ten caps she asked for, and take the knife. | pay / - / J Rosa Jansen / 10 bottle caps [here, can_pay] ; take / knife / - / - [held already]
T054 | I ask @J to sell me a steel pipe, since the knife is gone; I offer ten caps. | pay / - / J Rosa Jansen / 10 bottle caps [here, can_pay]
T055 | I tell Rosa five caps is fine and ask her to hand me the pipe. | -
T056 | I tuck the wire into my belt, thank Rosa, and head out the gate toward the dead suburbs to salvage and see wha | -
T057 | I creep across the street toward the doorway and ask the shadow, quietly, who is there. | -
T058 | I show my empty hands, tell the man I am just a salvage runner and not looking for trouble, and ask what he wa | -
T059 | I tell @B I will look at the chip, and I tell @E that @Q8 is not a job I agreed to. | -
T060 | I leave them and climb down into the drainage tunnels under the dam, heading west along the River Tunnel with  | -
T061 | I swing the wire like a whip at the hunched figure in the rags. | -
T062 | I check whether the figure in the rags is still breathing and, if it is, I swing the wire at it again. | -
T063 | !wait 360 sleep | (skipped: command or empty)
T064 | I offer !I5 to @J for five caps and ask her to count them out. | sell / circuit board (I5) / J Rosa Jansen / 5 bottle caps [held, here, price stated]
T065 | I tell Rosa that is not a deal: either she hands me the five caps now or I take the board back. | take / board / J Rosa Jansen / - [held already]
T066 | I go to @D and tell her I finished @Q2, the valve for the pump, and ask her to pay me. | -
T067 | I ask Teresa again to pay me what is owed for the valve job, and I say how much I think it is worth. | -
T068 | I walk back to the Ledger counter and pay @E thirty caps toward my debt. | pay / - / E Bisi Fontaine / 30 bottle caps [here, can_pay]
T069 | I use Live Wire Sense with my multimeter on the flickering bulb above the Ledger counter. | use / father's pre-war multimeter (I4) / - / - [held]
T070 | I leave through the gate and go into the dead suburbs to search the ruined grocery store, keeping the wire rea | -
T071 | I lower the wire, keep my distance, and ask Mira what she is guarding in the store and whether I can search it | -
T072 | Mira, step back or I swing the wire at the flashlight in your hand to knock it away. | -
T073 | I ask Mira calmly whether she will sell me anything from the store, and I offer fifteen caps for whatever weap | buy / weapon / - / 15 bottle caps [nobody named, can_pay, price stated]
T074 | I swing my new blade at the practice post, no, I stop: I ask @E how much I still owe on the debt after the 80  | -
T075 | I ask @K where scavengers or raiders hide in the dead suburbs, and what she would pay me for a cut of anything | -
T076 | I tell @K thanks, then I walk out of Rustwater toward the old school on 3rd to look for raiders in the dead su | -
T077 | I keep my hand on the steel wire and ask the boy who he is and why I am not supposed to be here. | -
T078 | I step back from Umar and watch the street where the boots are coming from, ready to swing my curved blade at  | -
T079 | I turn to the man in the dark hooded coat by the deli wall and ask him sharply who he is and what he wants wit | -
T080 | I want to see that blood-red mark. I head to #L4. | -
T081 | I pick up the two caps Mira dropped, then I ask her plainly what the mark means and who left it. | -
T082 | I thank Chiara, then I leave the well and walk out of town along the old interstate to see if the crew left mo | -
T083 | I kneel by the figure under the sign, keep my blade sheathed, and ask who they are and who is chasing them. | -
T084 | I give her a sip from my water flask and ask her name, then I listen for whatever is coming. | -
T085 | I draw my curved blade, step in front of Ana, and face the sound of the machine. | -
T086 | I use Live Wire Sense with my multimeter on the red-eyed machine to see if it still has power and where the fa | use / father's pre-war multimeter (I4) / - / - [held]
T087 | I leave the machine alone, tell Ana to get back to Rustwater, and head for the gas towers where Mira said the  | -
T088 | A dog is close. I put my back to the fence, hold the blade ready, and strike the first dog that comes at me. | -
T089 | I pick up the cloth packet, bind my calf, then I step toward the limping dog and swing my blade at it. | take / cloth packet / - / - [no holdings record in replay]
T090 | I tell @I the dog was starving and I was bleeding, then I offer to sell her my spare circuit board for ten cap | sell / circuit board (I5) / I Ana Gallagher / 10 bottle caps [held, here, price stated]
T091 | I check my purse and say out loud: you said you would take the board, Ana, so pay me the full ten caps. | take / board / - / - [held already]
T092 | I put the caps away and head back to Rustwater, #L1, to find Teresa. | -
T093 | I tell @D I brought the valve up clean for @Q2 and ask her to pay me what the job is worth. | -
T094 | I take the discs, thank Teresa, then walk to @E Bisi and pay forty caps toward my two hundred cap debt. | take / discs / - / - [no holdings record in replay] ; pay / - / E / 40 bottle caps [not_here, can_pay]
T095 | !wait 60 wait | (skipped: command or empty)
T096 | I walk up to the hooded figure by the alley and ask Raj what he wants, one hand on my blade. | -
T097 | I tell Raj to stop watching me or I will swing my blade at him, and I take one step toward him. | -
T098 | Raj is turning away, so I swing my blade at Raj Kelly to cut him off. | -
T099 | I lower my blade and tell Raj I am sorry I swung, but I want to know who he thought I was. | -
T100 | I sheathe the blade, thank Raj for not fighting back, and ask Teresa @D for the next job on the board. | -

23 of 96 lines built a candidate.
```
