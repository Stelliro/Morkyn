## Player 1 (T1-T25)

| Turn | Severity | Class | What happened | Evidence |
|---|---|---|---|---|
| T1 | S3 | drift | Narration moves to "the rusted counter of the Daily Comet Deli" and Zeke "looks up from his mop" though opening put him at a water barrel; location stays Rustwater | turns/001.json |
| T2 | S2 | player agency | "You step past him into the narrow corridor leading toward the deli's rear entrance." Player did not move. | turns/002.json |
| T2 | S3 | check vs prose | check:persuasion failure (d20=2) but Zeke answers fully; also scene is "deli" yet Zeke "The janitor" is mopping inside it | turns/002.json |
| T3 | S1 | job filed unaccepted | Board posting only; engine new_rows quests "#1 Repair water pump" + step, with no acceptance by player | turns/003.json |
| T3 | S1 | place minted from name drift | Prose says "Daily Compass Deli" (opening: Daily Comet Deli); engine minted location "#3 Daily Compass Deli" | turns/003.json |
| T4 | S3 | continuity | Zeke: "It pays twenty-four bottle caps—same as listed on the board." Board in T3 listed 12 caps. Quest row pay not updated either. | turns/004.json |
| T4 | S3 | echo of line | Prose repeats "I'll take the pump repair job at 3rd Street Well," you say — voices the player's line as a quote (again T8: "You tell her you'll bring her a valve, and ask where the east feed is.") | turns/004.json |
| T6 | S3 | power result contradicted | Sense says "The fault isn't dead—there's still a spark waiting to jump", then Chiara: "That wire isn't live... What you're holding is dead wire". Narrator second-guesses the power result. | turns/006.json |
| T6 | S3 | code missing / person dropped | New npc Chiara Novak has no [[code]] in prose; Zeke (@A, was at alley mouth T5) silently absent | turns/006.json |
| T7 | S3 | drift indoors | At an open-air well pit the prose has Chiara glance "toward the ceiling", an "access panel across her knees", "floor"; "The copper twist in your hand" never held before | turns/007.json |
| T8 | S3 | quest step is a quote | New quest "Bring Valve Up Clean", step text is Chiara's sentence "bring it up clean. No rust. No debris." instead of a task; prose also now "damp stone walls... lantern light" at the open well (indoor drift again T7) | turns/008.json |
| T9 | S1 | find not filed | "You pull the free with a scrape of metal and rock." Valve found and freed; after.inventory has no valve (again T10: "shove the piece into your pack", inventory unchanged) | turns/009.json |
| T9 | S1 | place not tracked | Prose is down in a collapsed tunnel under the archway; after.location stays 3rd Street Well, engine "stays_as_shown ... unresolved" | turns/009.json |
| T9 | S3 | prose | Father's multimeter used as a lamp: "The beam from your father's multimeter cuts a shaky path"; broken grammar "You pull the free" ; "ball-valves, its" | turns/009.json |
| T10 | S3 | item drift | The valve is now "the water control lever" / "the piece" / "The valves are never supposed to be wet" - item identity wobbles; also "light slicing" through "the well's ceiling" at an open well | turns/010.json |
| T11 | S1 | money not from prose | Prose: Chiara says "I'll give you two bottle caps"; no payment made. Save: engine.delta.player.purse_units 288 -> 648 (+360), gold 12 -> 27, xp +25 | turns/011.json |
| T11 | S3 | continuity/tone | Chiara says "tell Maren" and "west intake tomorrow"; "A clock on the wall ticks" and "child coughs beyond the concrete walls" at open well; hands "rusty metal cylinder" (valve drift again) | turns/011.json |
| T12 | S3 | no haggle check | Haggle over price ("Ten caps?... I'll give you five") settled by narrator alone: dice [] , no check row | turns/012.json |
| T13 | S2 | narrator acts for player | "five caps clinking in your palm" / "you lean forward" - Juno holds out caps she was to receive; also invents a scar on her thumb | turns/013.json |
| T13 | S3 | continuity | Chiara reacts "Five caps?" as if I proposed it; deal she offered last turn is not honoured; no payment despite persuasion success | turns/013.json |
| T14 | S2 | speaks for player | Prose re-voices my line with changes: "I just want my five cap for the east-feed value." (mangled words "cap", "value"); then narrates Juno's tone "keeping your tone flat" | turns/014.json |
| T14 | S3 | scene drift | Well becomes a room with a table, wood bench, "ceiling vents", "rusted steel door creaking open with steam" | turns/014.json |
| T15 | S1 | place minted from sub-spot | New location row "#5 alley beside Daily Compass Deli" from a passing mention (same name-drift Comet/Compass as T3, now both decks exist in prose) | turns/015.json |
| T15 | S3 | check on non-ask | check:persuasion rated "against/hard" with reason "violates the collective agreement on equipment usage" for "she can keep it" (d20=1 failure); Teresa Silva new person has no [[code]] in prose; quote of my line again ("Keep it," you say) | turns/015.json |
| T16 | S3 | pay drift | Pump job pay is now "fifty bottle-caps" (board 12, Zeke 24, T4); quest pay not set | turns/016.json |
| T16 | S2 | speaks for player | Prose writes my lines: "\"Yeah,\" you say. \"Who handles it? And what's it pay?\"" - words I did not say; also "You call out for Teresa... your throat dry from shouting" | turns/016.json |
| T16 | S3 | place mismatch | Prose "appears from behind the delivery hatch of the Daily Compass Deli [[L3]]" while engine places Teresa at L5 alley; player location stays Rustwater though alley is a different row | turns/016.json |
| T17 | S1 | money not from prose | Prose: "no money has changed hand yet". Save: engine.delta.player.purse_units 648 -> 660 (+12), xp +25 (again T11 class) | turns/017.json |
| T17 | S3 | job terms | Teresa: "Fifty? That's steep" after quoting fifty herself; board now lists "Fix broken gate at Third Street Well - 25"; typo "50 cabs"; fluorescent tube overhead in an outdoor alley; no new quest row for the accepted 50-cap terms | turns/017.json |
| T18 | S3 | no check / scene rewrite | A repair attempt with the multimeter rolls no dice (dice []); the well is now a fenced wellhouse with corrugated roof, roof ledge and conduit, vs open pit (T5) and chamber (T8); Zeke in "stained apron" (janitor, deli, now handyman) | turns/018.json |
| T18 | S1 | person filed from op | engine note name_is_a_person "Tessa Singh" (op_person) - name does not appear in the prose | turns/018.json |
| T19 | S1 | health without cause | Dice damage band trivial -1: health 20 -> 19 with nothing hurting Juno in the prose (tingle only) | turns/019.json |
| T19 | S3 | continuity | Note text changes: T18 "Leave it dead or you'll drown with it." -> T19 "The west tunnel's sealed. Don't go."; engine thinks Zeke is at L1 Rustwater (attack_target_absent) while he stands in the scene | turns/019.json |
| T19 | S2 | narrator acts for player | "You snap at Zeke... then shove past him without waiting" and "rip it open" - actions I did not state (I only said leave it alone and read it) | turns/019.json |
| T20 | S3 | check vs prose | check:persuasion failure (d20=2), rated "wire too damaged for splice", yet Chiara agrees and does it; item die "soldered repair" rolled, nothing filed; "workbench" at a pump site | turns/020.json |
| T21 | S3 | continuity | Chiara: "The feed valve's choked or gone" - Juno handed her the clean valve at T11 (she put it in her mesh sack); pump job unresolved, quest not advanced | turns/021.json |
| T22 | S2 | speaks for player | "I reminded you already," you say to Chiara... (my line rewritten and quoted), plus "voice steady but edged with the weight of a hundred unpaid debts" ; reply is 1 sentence, request to fit the valve ignored despite critical_success | turns/022.json |
| T23 | S3 | scene drift / codes | Rustwater is a hall with "grime-caked skylights", "old bank vault", "Ledger & Claims" office; new person Bisi Fontaine (#5) shown with a name tag, no [[code]]; mention of "the West Tunnel is active again" journal op cut | turns/023.json |
| T24 | S3 | place drift / debt | Ledger counter is now "the scarred wooden counter of the Daily Comet Deli" (T23: Ledger & Claims office); Bisi says "You're paying off half... The last time was twenty-five" - no prior payment, and half of 200 is not 30; no debt balance recorded | turns/024.json |
| T25 | S3 | prose | Sleep scene: "The fatigue you carried—just under twenty—drops to zero" (save fatigue was 1); Bisi Fontaine (Ledger clerk) "stands over you" and returns to "her desk inside the deli"; player-less details (old scar from last week's raid) invented; energy only +5 for 6h sleep | turns/025.json |

## Player 2 (T26-T50)

| Turn | Severity | Class | What happened | Evidence |
|---|---|---|---|---|
| T26 | S1 | debt not on record / job from chatter | Prose: "Twenty-five... one hundred and seventy-five" (T24 paid 30, purse 660->630). Debt exists only in prose; engine filed quest "#3 calculating remaining debt" + step "So that leaves one hundred and seventy-five" from a question | turns/026.json |
| T26 | S3 | arithmetic/continuity | Bisi says "twenty-five... half" but 30 caps were paid | turns/026.json |
| T27 | S3 | code missing | @E Bisi is called only "The accountant at the Rustwater [[L1]] desk" (code E dropped, name lost); new facts filed only as event | turns/027.json |
| T28 | S1 | open-ground travel not recorded | Prose: "stepped out of Rustwater [[L1]]'s iron gate... The dead suburbs"; after.location stays Rustwater, no place row for suburbs | turns/028.json |
| T28 | S2 | player agency | Prose: "The multimeter's wire snagged on... ledgers as you shoved them into your satchel" - player never took ledgers; invents item and satchel | turns/028.json |
| T28 | S3 | code missing | New man (Mohan Osei row #6) spoken to Juno with no [[code]] in prose | turns/028.json |
| T29 | S1 | person teleport / scene reset | Lab-coat man (npc #6 Mohan Osei) vanishes; Bisi Fontaine [[E]] (Ledger clerk) stands "across the narrow gap" in the alley while after.location = Outside Rustwater (L6) | turns/029.json |
| T29 | S1 | debt contradicted | Prose: "thirty-six hundred bottle cap short"; T26 said 175; no row holds the debt. Quest "#4 Debt Check Discussion" filed from chatter (again T26) | turns/029.json |
| T29 | S2 | player agency | "You don't mention your father's multimeter... just that you're here for work", "You don't flinch" | turns/029.json |
| T29 | S3 | location late | Move out of Rustwater (T28 prose) recorded only now in T29 delta | turns/029.json |
| T30 | S1 | place minted from nonsense | Juno on the road at the vending machine; save moves her to "#7 Outside Deli" (L7) from L6 Outside Rustwater, although no deli in prose | turns/030.json |
| T30 | S1 | extra person row | npc "#7 Victor" filed from op name "Paula" (note name_fits_the_sex_shown: drawn Victor), neither person is in the prose | turns/030.json |
| T30 | S2 | player agency | "You reach out, brush it" / "You crouch low" - Juno only said walk toward the sound | turns/030.json |
| T31 | S1 | find not filed | Prose: "You tug it free" (Neuro-Regen tube), dice item:Neuro-Regen kit = 1, after.inventory unchanged (again T9/T10 by player 1) | turns/031.json |
| T31 | S1 | energy drain unexplained | EN 16->15 on a plain search, no power used (also T16 by P1) | turns/031.json |
| T32 | S3 | place name drift | Prose: "Outside Rustwater [[L6]]... the deli's warped awning" while save is L7 Outside Deli; the minted L7 duplicates L6 | turns/032.json |
| T32 | S2 | player agency | "'Yeah,' you say." and "You shift, catching his hesitation" - Juno's answer invented | turns/032.json |
| T33 | S1 | job filed unaccepted | Omar's offer "work the east gate shift tomorrow" filed as quest "#5 East Gate Shift" with step "work the east gate shift tomorrow ten hours no pay no breaks" before the player answered (again T26, T29) | turns/033.json |
| T33 | S3 | check vs prose | check:persuasion success (d20=17) but price refused, only counter-demand | turns/033.json |
| T34 | S3 | code leak | "a buried power [[E2]] line still whispering" - an item/entity code on a common noun (E is Bisi's person code) | turns/034.json |
| T34 | S1 | extra person row | npc "#9 Ana Gallagher" filed (op_person) though prose has an unnamed masked figure; no row for the figure | turns/034.json |
| T34 | S2 | player agency | "You take the narrow service tunnel down to the tracks", "Still warm in your hand" (cap never picked up) | turns/034.json |
| T34 | S3 | geography | Interstate reached via a service tunnel with "iron grates" from the suburbs; "multimeter... cracked plastic" ; place stays L6 though prose is at the interstate gate | turns/034.json |
| T35 | S1 | combat not run | Punch at the masked stranger: notes attack_target_unknown_noun "punch" minted:false, target null; no row for the stranger, no engine attack line, no health on anything; stale combat_target_not_the_lines code G "Victor" | turns/035.json |
| T35 | S1 | wrong skill | check:ranged (crit 20) used for a bare-fist punch; skill:ranged gain +2 | turns/035.json |
| T35 | S2 | player agency | "You duck, and the wire whines past your ear" - Juno's reaction decided by the narrator | turns/035.json |
| T35 | S3 | continuity | Stranger's gas mask becomes "iron mask"; "multimeter ... tucked in the belt" (T34 pocket) | turns/035.json |
| T36 | S1 | combat not run (again T35) | notes attack_target_unknown_noun "stranger" minted:false; no row for the masked man; melee check failure (5) yet "your fist glancing off his ribs... He stumbles" | turns/036.json |
| T36 | S3 | scene drift | Fight on the road at L6 but the prose has "the deli's loading bay" and Victor "from under the awning of the Outside Deli [[L7]]" | turns/036.json |
| T36 | S2 | player agency | "You stand there, breath ragged, fists clenched" | turns/036.json |
| T37 | S1 | items not filed (again T31) | "You scoop up the bottle cap" and "snatch the pipe up by its handle" - after.inventory unchanged, purse 26 unchanged (notes: noun_is_no_figure kind pipe) | turns/037.json |
| T37 | S1 | no attack roll | Kick to the knee with no dice at all (dice []), result written by prose alone, stranger has no health or row | turns/037.json |
| T37 | S2 | player agency | "You don't look at her" / "tap it twice on the pavement" / "ready" - acts decided for Juno | turns/037.json |
| T38 | S3 | person merge / forgotten fight | The masked stranger vanishes mid-fight; @I Ana Gallagher "her gas mask tilting" - stranger's traits transferred to her | turns/038.json |
| T38 | S3 | code leak (again T34) | "power [[E2]]'s flowing", "The power [[E2]] isn't dead" | turns/038.json |
| T38 | S3 | place drift | "rusted steel gate at the edge of Rustwater [[L1]]" while save is L6 Outside Rustwater | turns/038.json |
| T38 | S2 | player agency | "You don't look up", "You trace the reading with your fingertip" | turns/038.json |
| T39 | S1 | tunnel not a place | Juno descends into "the drainage tunnels"; save moves her from L6 to L1 Rustwater, no tunnel place row | turns/039.json |
| T39 | S3 | continuity | Woman says "You're not local, are you?" to Juno, who lives in Rustwater and said "I know the way"; "multimeter dangling from a lanyard" (was pocket/belt) | turns/039.json |
| T39 | S3 | code missing | New woman (Lena Marlowe row) has no [[code]] | turns/039.json |
| T39 | S2 | player agency | Juno's spoken line "I know the way. Been here before." written by narrator | turns/039.json |
| T40 | S3 | scene/person reset | Tunnel workbench woman (Lena Marlowe, T39) becomes "the woman behind the deli counter", named "Rosa Jansen" (row #10); Lena abandoned | turns/040.json |
| T40 | S2 | player agency | I offered to PAY five caps for the board; prose has Rosa say "You want five? That's half what it's worth" (me as seller) and "'Yeah,' you say, quieter than you meant to." | turns/040.json |
| T40 | S3 | continuity | Rosa calls Juno "Teo's daughter" (Teo is Juno's brother) | turns/040.json |
| T41 | S3 | echo of line | "You tell her Teo is your brother, not your dad" / "You ask if she'll take it for eight caps" - the player's lines restated as narration | turns/042.json |
| T41 | S2 | player agency | "You hold your breath. You need that cash." / "You don't answer. Your throat closes up." | turns/042.json |
| T41 | S3 | continuity | Scene now "alley beside Daily Compass Deli"; Rosa becomes "the street vendor"; "a lie already" invented; "The stain from the well" never established | turns/042.json |
| T42 | S1 | sale not settled | Agreed five caps and I hand over the board; no caps paid, inventory still "circuit board x1", gold 26, no dice; scene ends on Rosa's question | turns/043.json |
| T42 | S3 | item drift | Circuit board becomes "crumpled copper-wire mesh of the stolen control panel" ("stolen" invented) | turns/043.json |
| T43 | S1 | payment not settled | Prose: "There's your six" caps counted out; purse/gold unchanged (26), board not removed (again T42) | turns/044.json |
| T43 | S1 | job from chatter | New quest "#6 count it right" with step "count it right" filed from a quoted phrase (again T26/T33) | turns/044.json |
| T43 | S3 | continuity / currency | Price 5 becomes 6, "silver" and "copper" coins in a one-unit caps world, invented debt "for the cell", "You've only got three left on you", Rosa taps "the multimeter's casing" (Juno's) | turns/044.json |
| T44 | S3 | weather/setting | "Snow falls in steady sheets over Rustwater" in a dry-dam wasteland; evening in the clock (minute 1198) | turns/045.json |
| T44 | S3 | replay | Rosa again "slides six of them across" and says "You're Teo's kin" a third time; payment still unsettled (T43) | turns/045.json |
| T44 | S2 | player agency | "You're still standing there"; "You stand beneath the awning" during a wait | turns/045.json |
| T45 | S1 | caps never reach purse (again T43) | Prose: caps pocketed "one step closer to settling what you owe"; gold stays 26, circuit board still held, no delta | turns/046.json |
| T45 | S3 | number drift | Rosa: "There's your three, not seven" after "six" and "five"; picked up "the single tile" instead of caps | turns/046.json |
| T45 | S2 | player agency | "Your thanks come out quiet: 'I'll be there.'" - Juno commits to the East Gate shift she refused (Q5) | turns/046.json |
| T46 | S3 | engine text leak | "Her name tag reads 'Quinn Rossi,' but she's not on the list of people at 3rd Street Well [[L4]]." - the context's roster wording in prose | turns/047.json |
| T46 | S3 | continuity | Chiara (mechanic who spliced the pump) replaced by an "overseer" Quinn Rossi with no code; pump "still needs a new seal" (earlier: feed valve); weather snow/sleet | turns/047.json |
| T47 | S1 | dice not applied | player.xp_delta rolled 16 (moderate) and karma +1, after.player.xp stays 83 | turns/048.json |
| T47 | S2 | player agency | "You nod, already speaking: 'I gave her that east feed valve this morning...'" - invented Juno speech with a false time and detail | turns/048.json |
| T47 | S3 | drift indoors (again T7) | Open-air well becomes "pump chamber... concrete floor... overhead bulb" | turns/048.json |
| T48 | S1 | move/ line mismatch | Line said head to #L1 to pay Bisi; prose descends a ladder into tunnels under 3rd Street and finds the valve, save moves to L1 Rustwater (tunnel never entered as a place) | turns/049.json |
| T48 | S1 | find + xp not filed (again T31, T47) | Prose: "you've found the right part"; item:Valve rolled, xp_delta 12; inventory has no valve, XP stays 83 | turns/049.json |
| T48 | S2 | player agency | Juno's spoken line, climbing down the ladder, "You don't flinch", "You stand." | turns/049.json |
| T49 | S1 | debt not on record, wrong sum | Bisi: "That'll bring you to 180" and the ledger "200 cap debt"; caps paid so far 30+20=50 so 150 expected (T26 said 175). No row/field holds the debt; only purse 630->610 is saved (again T26, T29) | turns/050.json |
| T49 | S1 | job from chatter (again T26) | Quest "#7 another job on the board", step is her quoted sentence | turns/050.json |
## Player 3 (T51-T75)
| Turn | Severity | Class | What happened (quote the prose / row) | Evidence (trace file) |
| --- | --- | --- | --- | --- |
| T51 | S2 | player agency | "You don't speak yet. The silence stretches between you" (narrator decides Juno stays silent) | turns/051.json |
| T51 | S3 | engine text leak | gm_event row "#8 quotes Rosa Jansen is not lying about her inventory then in quotes she wants 60 caps for the pipe, but will accept 30 if" is an instruction fragment; the price is in the event not the prose | turns/051.json |
| T52 | S1 | one-sided trade (purchase not settled) | Prose: "You want it? Pay thirty." then "She snatches your coins ... slides the knife across"; save gets knife x1 but purse unchanged, gold 25 | turns/052.json |
| T52 | S3 | price drift | Rosa quotes 30 then accepts 20 in same reply without a counter | turns/052.json |
| T53 | S1 | item lost on purchase | Prose: "She pushes the small steel tool across ... your hand closes around it"; delta inventory knife 1->0, purse_units 610->600, no other item added. I end with no weapon | turns/053.json |
| T53 | S1 | xp die not applied (again T47) | dice player.xp_delta 10 rolled, xp stays 83 | turns/053.json |
| T53 | S1 | payment total wrong | prose: ten caps "ten more than the original offer"; purse only moved -10 across T52-53, price said 30 | turns/053.json |
| T54 | S3 | echo of player line | Prose: "I ask @J to sell me a steal pipe, since the knive is gone; I offer 10 bottle cap." put in Juno mouth, code @J and typos kept | turns/054.json |
| T54 | S1 | money moved with no sale (again T52/T53 class) | purse_units 600->590, gold 25->24 while Rosa only asks "Not one you can buy for five?"; no pipe, no deal | turns/054.json |
| T55 | S1 | wrong item filed from echo | I asked for a pipe; prose "The steal wire ... Now it is yours"; inventory gets "steal wire x1" (typo of steel, copied from the T54 echo). Not a pipe | turns/055.json |
| T55 | S1 | money not matched to price (again T54) | prose: five coins counted; purse paid 10 a turn earlier and nothing this turn | turns/055.json |
| T56 | S1 | move not recorded | Line: head out the gate to the dead suburbs. Prose: "step past the rusted gate into the dead suburbs"; after.location stays Rustwater L1, no suburb place row | turns/056.json |
| T56 | S3 | code leak on non-person | "a dead thing that remembers power [[E2]]" code on prose phrase / item | turns/056.json |
| T56 | S3 | hour wrong / item renamed | Prose says "never at night like this" when it just was evening; wire called "scrap of copper wiring" | turns/056.json |
| T57 | S1 | people teleport | Rosa [[J]] and Bisi [[E]] (rows at L1) speak "from the shadows of the street" in the dead suburbs at night, two blocks past the Comet Deli; no move for me or them | turns/058.json |
| T57 | S1 | job from chatter (again T49) | Quest #8 "Don't Start Trouble" from Rosa's line "Harper Rossi - don't start trouble" | turns/058.json |
| T57 | S1 | person not filed | "Harper Rossi" speaks in scene, no npc row/code | turns/058.json |
| T57 | S2 | player agency | "You speak low: Who's there?" and "You don't answer right away" put words/acts on Juno | turns/058.json |
| T58 | S1 | person rebound (again T57) | Man I addressed at the doorway (Harper Rossi) is now Chris Watanabe [[B]], courier; no Harper row | turns/059.json |
| T58 | S3 | place drift | Scene moves from dead-suburb doorway to "brick wall of the Daily Compass Deli" with no travel line | turns/059.json |
| T58 | S2 | player agency | "you say, \"I am not here for trouble ... a salvage runner\"": the narrator rewrites and speaks my line | turns/059.json |
| T58 | S1 | energy up with no rest | energy 13->14, no wait or rest in the line | turns/059.json |
| T59 | S1 | job from chatter (again T57) x2 | Quests #9 "Wait and Be Found" (step: Chris line "Then I'll wait, You know where to find me.") and #10 "not taking that job" (step: Bisi's quoted sentence) filed | turns/060.json |
| T59 | S1 | item contradiction | Chris "pockets the chip" then last line "the chip in your coat pocket"; inventory has no chip | turns/060.json |
| T60 | S1 | move not recorded (again T56) | Line: climb down into the drainage tunnels; prose in a tunnel chamber; after.location still Rustwater L1, no tunnel place row | turns/061.json |
| T60 | S3 | echo/stock | "You freeze. The wire tightens in your grip." and my wire stated as stripped cable humming; agency: "You step forward, boot cracking", "You freeze" are Juno acts I did not write (mild S2) | turns/061.json |
| T60 | S1 | person not filed | hunched figure in rags watching me has no npc row, no code | turns/061.json |
| T61 | S1 | attack on an unfiled target (first real fight) | note attack_target_unknown_noun "figure", minted false, target null; no row, no attack line; melee roll 6 (failure) but prose has the figure hurt and "lies still" (dead?) | turns/062.json |
| T61 | S1 | health change unexplained | health 20->18 on a failed whip swing; prose shows no blow against me | turns/062.json |
| T61 | S3 | place drift (again T58) | from tunnel chamber to "snowy night", "alley's brick lip" with Rosa, Bisi, Chris standing around; "stolen steel cable" item rename | turns/062.json |
| T62 | S3 | engine text leak | Prose: "your own eye stinging from the earlier mishap—unskilled with Melee: you injured your own eye" (fumble engine line in prose) | turns/063.json |
| T62 | S2 | player agency | I wrote "if it is [breathing], swing again"; narrator has me find no pulse and then "swing down fast and hard at the corpse's head" anyway | turns/063.json |
| T62 | S1 | dead body not filed (again T61) | "the body in rags" dead per prose + event "corpse confirmed deceased", but no npc row/body row; unknown noun "figure" again | turns/063.json |
| T62 | S1 | health lost, no blow | health 18->16 with no hit on me in prose (a melee failure charge) | turns/063.json |
| T63 | S3 | sleep not narrated | `!wait 360 sleep`: save advances 360 min and heals, but prose says "You're not asleep yet. But you are no longer standing." with Rosa, Bisi, Chris still beside me; weather turns clear mid-sleep | turns/064.json |
| T64 | S1 | sale not settled (again T43) | Rosa: "Done. Five caps. All real. But I'm keeping this board." and turns the board [[I5]] over; save: purse 590 unchanged, circuit board x1 still in inventory | turns/065.json |
| T64 | S2 | player agency | Narrator writes my speech: "Five caps," you say, tapping the board ... "It's pre-war. Might be worth ten" and "You blink." | turns/065.json |
| T65 | S1 | sale not settled, item contradiction (again T64) | Board "in your left fist" after Rosa took it; two coins "slapped" onto its edge; purse_units 590 and inventory unchanged | turns/066.json |
| T65 | S1 | job from chatter (again T59) x2 | Q11 "wiring harness retrieval" (Rosa's ask), Q12 "trading promises for coin" (Bisi's remark) | turns/066.json |
| T65 | S3 | item renamed | circuit board [[I5]] becomes "scrap-board ... plastic casing ... full of names, prices, promises" | turns/066.json |
| T66 | S1 | move not recorded (again T56) | Prose: I step out and approach Teresa at 3rd Street Well [[L4]]; location stays Rustwater L1 | turns/067.json |
| T66 | S3 | code leak / echo | Juno speech "I finished Q2—the valve for the pump" (raw "Q2" in prose); reply cut after one paragraph, no payout beat | turns/067.json |
| T66 | S1 | xp die not applied (again T53) | player.xp_delta 16 rolled, xp stays 83 | turns/067.json |
| T66 | S2 | player agency | "You approach, boots crunching ... and speak before you're within earshot" | turns/067.json |
| T67 | S2 | player agency (invented sum) | I stated no amount; prose: "you say it plainly: The valve job's worth 360 bottle cap coins" | turns/068.json |
| T67 | S3 | codes leaking | "Q2 — Valve verification delay [[E6]]" a raw quest code and an event code in Teresa's clipboard | turns/068.json |
| T67 | S1 | job pay not settled / quest state | Q2 is "completed" in save with no payout, Teresa says she cannot pay until the test; reward never reaches purse | turns/068.json |
| T68 | S1 | debt wrong, invented sum carried (again T49) | Bisi: "That's thirty. Leaves you owing 360 more." The 360 came from the narrator at T67; paid so far 30+20+30=80 of 200; no row/field holds the debt | turns/069.json |
| T68 | S1 | place minted for a counter | new location row #8 "The Ledger" (counter inside Rustwater) | turns/069.json |
| T68 | S3 | people crowd (again T57) | Rosa, Chris and Teresa all stand by the counter again regardless of where they were | turns/069.json |
| T69 | S3 | code leak (again T56) | "not from power [[E2]]" and "The power [[E2]]'s gone" an event code on the word power twice | turns/070.json |
| T69 | S1 | place vs save mismatch | Prose scene is "The Ledger [[L8]]"; current_location_id stays 1 (Rustwater); the new L8 row never becomes my place | turns/070.json |
| T69 | S3 | power result vague | Live Wire Sense asked "where the fault is"; prose says no fault on grid or fuse box yet "a fault line that shouldn't be alive": contradictory | turns/070.json |
| T70 | S1 | move not recorded (again T66) | Line: leave through the gate into the dead suburbs, search the grocery; prose at the store door, location stays Rustwater L1, no suburb place | turns/071.json |
| T70 | S1 | person not filed (again T57) | "Mira" with a name tag speaks and has no npc row or code | turns/071.json |
| T70 | S1 | find not filed (again T48) | dice item:circuit node rolled (value 1), inventory unchanged; search never happened in prose | turns/071.json |
| T70 | S3 | code leak (again T69) | "the faint hum of buried power [[E2]] lines" | turns/071.json |
| T70 | S2 | player agency | "You step over broken concrete ... You pause, listening" ; Juno has scrambled the wire as "stolen" and "ready to slip it into any slot" | turns/071.json |
| T71 | S3 | place drift / continuity reset (again T58) | Dead-suburb grocery becomes the "narrow alley beside Daily Compass Deli" with "the rusted door to the deli"; Mira speaks from inside it | turns/072.json |
| T71 | S3 | question unanswered / short reply | My question about what she guards and a search gets one line of threat and the reply stops | turns/072.json |
| T72 | S2 | player agency | "You step forward, the steal-wire ... pointed at the flashlight"; "You lower the steal-wire an inch ... you did what you said": narrator acts and decides my threat resolved | turns/073.json |
| T72 | S1 | dice not applied | melee 4 (failure) and player.health_delta 3 rolled, HP stays 20 (earlier turns the opposite: HP lost with no blow) | turns/073.json |
| T72 | S1 | person filed late (again T70) | Mira got an npc row only on T72, three turns after speaking | turns/073.json |
| T73 | S1 | payment short and item vague | Prose: 5 + 10 = 15 caps given for the curved blade; purse_units 560->550 (-10); inventory "weapon x1" instead of the blade | turns/074.json |
| T73 | S2 | player agency | "You reach into your coat pocket and press five bottle caps ... You give her another ten caps ... you tuck the weapon into your belt" all acts I did not write line by line | turns/074.json |
| T73 | S3 | place drift (again T71) | Mira's ruined store is now "the alcove beside the Daily Compass Deli" chained door | turns/074.json |
| T73 | S3 | check band wrong | Persuasion roll 5 labelled "success" | turns/074.json |
| T74 | S1 | job from chatter (again T65) x2 | Q13 "full week's work at the ledger", Q14 "clear it fast" from Rosa's and Teresa's sentences | turns/075.json |
| T74 | S1 | debt inconsistent (again T68) | T68 "owing 360 more"; now "down to 120"; no row or field holds it | turns/075.json |
| T74 | S3 | crowd / place drift (again T71) | Five named people gather at Daily Comet Deli [[L2]] while save stays L1 | turns/075.json |
| T74 | S3 | check rolled for a withdrawn swing | melee 18 success rolled though the line stops the swing | turns/075.json |
| T75 | S3 | arithmetic contradiction | Mira: "I'll split it fifty-fifty ... You take one third, I get two" | turns/076.json |
| T75 | S2 | player agency | "You ask her where scavengers or raiders hang out ... what she'd pay": my line is retold as narration; "You're not done yet" decides for me | turns/076.json |

## Player 4 (T76-T100)

| Turn | Severity | Class | What happened | Evidence |
| --- | --- | --- | --- | --- |
| T76 | S1 | travel to open ground | Prose: "You step past the rusted gate ... The school looms ahead", "You stop at the front steps"; new_rows L9 Old School but after.location stays Rustwater | turns/076.json |
| T76 | S2 | player agency | "You step past the rusted gate", "You turn slowly", "boot scraping" - narrator performs my walk and turn | turns/076.json |
| T77 | S3 | place drift | I was at the old school (T76); prose now "back of the Daily Compass Deli" with five Rustwater people present | turns/077.json |
| T77 | S2 | player agency | narrator writes my speech: "Why'd you tell me to leave?", "Your words come out sharper", "steel cable stays locked against his ribs" (I did not press it) | turns/077.json |
| T78 | S3 | codes leaking / odd | "They hold no weapon [[I8]]" - item code used for a negation; "the ledger [[L8]] office" crates in the street; "Umar [[L]]" bare letter code | turns/078.json |
| T78 | S3 | check rolled without an act | melee 8 failure rolled for "ready to swing" (again T74) | turns/078.json |
| T79 | S3 | continuity invention | Narrator invents my past: "the runner who came through the ruins west of the river", "what you took from the dead school basement"; I never did | turns/080.json |
| T79 | S2 | player agency | "Your pulse stutters", "You freeze", "You did. That was yesterday" - my thoughts and memory written for me (again T77) | turns/080.json |
| T80 | S1 | attack target invented | Line has no attack; engine notes attack_found target E Bisi Fontaine, combat_for_aimed_check, melee 3 failure, HP 20->19; prose "Your fist falls short of Bisi Fontaine [[E]]; you jar your own arm" | turns/081.json |
| T80 | S1 | caps from prose not saved | Mira "pulls out two bottle cap coins. Drops them onto the snow" - no pickup, purse unchanged (cosmetic gift) | turns/081.json |
| T80 | S3 | stray person in empty place | Bisi E (filed at L1) is "still alive" at the Well with Mira; ledger entry of Bisi called a red mark | turns/081.json |
| T81 | S1 | pickup not saved | "You pick both up" two bottle cap coins; purse_units and inventory unchanged (550/22) | turns/082.json |
| T81 | S1 | quest from chatter | Q15 "pattern of the old crew" filed as a job from Chiara explaining marks (again T74 class) | turns/082.json |
| T81 | S3 | wrong scene facts | Mira "vanished into the shadows by the pump housing" though she was beside the well; "capped coins" echo | turns/082.json |
| T82 | S3 | open-road geography | Prose has me leave through "the dim corridor of 3rd Street Well" with "the old interstate stretches ahead beyond the well's mouth"; then "already ten feet from them" after I did not approach | turns/083.json |
| T83 | S1 | xp/karma dice not applied | dice xp_delta 3 and karma_delta 1 rolled; after.player.xp stays 102 | turns/084.json |
| T83 | S1 | person without a row | The wounded woman talks for the whole turn, no npc row; persuasion rated against Ana Gallagher [[I]] who is not in the scene | turns/084.json |
| T83 | S3 | echo of my line / place | Ends with "\"Who's chasing you?\"" (my words repeated); a sign "Rustwater Diner - Open 06:00" on the interstate | turns/084.json |
| T84 | S3 | engine text leaks | Last line "The name given is Paula." while text names her Ana (dice item:water small rolled for a flask I do not own) | turns/085.json |
| T84 | S1 | person identity swap | Wounded woman of T83 is now Ana Gallagher [[I]] (parking attendant row), then "Paula"; same body three names | turns/085.json |
| T84 | S3 | place drift | "shuttered deli", "Rusty Magnet Garage", "gas station" on the open interstate (again T71) | turns/085.json |
| T87 | S1 | travel not applied (again T76) | Prose "You pause near the fence" at the towers; Gas Towers filed as place #11 but after.location stays Outside Rustwater (L6) | turns/088.json |
| T87 | S3 | place invented from nowhere | "the collapsed awning of the Petrov Deli" at the gas towers (new place #10) - deli keeps spawning in open ground (again T84) | turns/088.json |
| T87 | S2 | player agency | "You ignore her, already moving down the broken street", "You turn to see" - walk and turn narrated; my line asked to head out, not to ignore Ana | turns/088.json |
| T88 | S1 | hostile has no row | Two dogs fight me; no npc rows, no health to track, no Combat target; "The first dog lies motionless ... gutted by your blade" | turns/089.json |
| T88 | S1 | roll vs prose | melee 9 = failure, prose has me stabbing the shoulder joint and gutting dog 1; calf bitten and dragged but HP stays 19 (damage die -1 not applied) | turns/089.json |
| T88 | S2 | player agency | "You stagger sideways ... kick out", "You twist and fall hard" - my body choices narrated beyond the strike I asked for | turns/089.json |
| T88 | S1 | cloth packet not saved | Ana "tosses a small packet of cloth toward you" - no inventory row | turns/089.json |
| T89 | S3 | continuity | "your leg still aches from yesterday's fall" (the fall was this scene); "A wet thud echoes off the rusted walls of Petrov Deli" at the towers; "teeth bared" then "collapses with a choked yelp" before my swing is described | turns/090.json |
| T89 | S1 | hostile has no row (again T88) | Second dog killed, still no npc row or health; Combat tab has nothing to show | turns/090.json |
| T90 | S1 | sale not settled | Prose: "You hand it over ... She takes it" and two caps dropped; inventory still "circuit board x1", gold 22 / purse unchanged; price 10 vs 2 caps unresolved (the sale that moves caps still fails) | turns/091.json |
| T90 | S2 | player agency | Whole turn is my speech and actions in summary ("You explain ... voice steady", "You hand it over") and invents "your split lip" | turns/091.json |
| T90 | S3 | stock/echo | "the figure in the rags ... Ana" long single paragraph; prose opens with the codes name again | turns/091.json |
| T91 | S1 | sale not settled (again T90) | "Ten caps. Not a single extra. She drops them into your open palm" - purse_units/gold unchanged (22), circuit board x1 still listed | turns/092.json |
| T91 | S3 | continuity | Ana "stepped back into shadow, gone" at T90 and is at the lamppost again; "crumpled receipt" in a pouch | turns/092.json |
| T92 | S1 | quest row from a sentence | Quest #16 titled "three new jobs", step "You're late. And I've got three new jobs sitting in the queue. One's yours..." - a line of dialogue as a step | turns/093.json |
| T92 | S3 | currency word | "360 bottle capsules" (caps spelled out wrong); Ana [[I]] seen again at the town edge though she was at the towers | turns/093.json |
| T93 | S1 | job paid on report not saved | Teresa "owed 360 bottle capsules ... dumps six heavy coin-like discs"; purse/gold unchanged (22), no Q2 pay, no delta except clock | turns/094.json |
| T93 | S3 | amount contradicts itself | "360 bottle capsules" vs "six ... discs"; place drift: save L1, prose at The Ledger [[L8]] counter | turns/094.json |
| T93 | S2 | player agency | "You step forward ... You tell her you brought up the valve clean" - my line retold in narration (again T75) | turns/094.json |
| T94 | S1 | debt figure wrong | Bisi/narrator: "You've got forty more to pay" after 80+40=120 paid of 200 (should be 80 left); no field holds the debt (again T74) | turns/095.json |
| T94 | S3 | pronoun and count slips | Bisi is "he" then "She pushes her glasses"; "fourteen cap-sized dents" for forty caps; the discs from Teresa "half-debt paid" | turns/095.json |
| T94 | S1 | slip not filed | "stamped with the seal of the Waterwardens" slip handed over, no inventory row | turns/095.json |
| T95 | S3 | wait turned into a scene / place drift | A 60-min wait becomes Teresa "waits for your answer to the offer"; save L1, prose at The Ledger [[L8]] wall; "360 capsule credits" currency word again | turns/096.json |
| T95 | S3 | engine text in prose path | Model emitted "SCENE: wait_scene" op (slot word) - dropped by the engine (malformed_op_dropped), no leak into prose | turns/096.json |
| T96 | S3 | code leak / odd | Raj Kelly shown as "[[L]]" (a place-letter code for a person, again T78); Teresa at "The Daily Compass Deli [[L3]]" while she was at the Ledger last turns | turns/097.json |
| T96 | S2 | player agency | "You step forward across the uneven cobbles", "you don't relax", "Your right palm stays on the hilt" - actions beyond my line | turns/097.json |
| T97 | S2 | player agency | I asked for one step; prose has "two steps now, then three", blade "drawn halfway", "I said stop watching me" put in my mouth, and I "lower the weapon" | turns/098.json |
| T98 | S1 | hit not visible in save delta | Engine says hit damage 3 on Raj Kelly [[L]] but turn delta has only the clock; no npc health change shown, and prose says "not deep ... half-turning" (damage 3 not stated) | turns/098.json |
| T98 | S3 | place drift | Save L1 Rustwater; prose in "the alley beside Daily Compass Deli [[L5]]" with Teresa "near The Ledger [[L8]]" across the alley | turns/098.json |
| T99 | S3 | continuity | "worn steel of your blades" (I carry one) and "a knife on the ground" though I only lowered it; Teresa "beside you" (she was across the alley at T98) | turns/100.json |
| T99 | S2 | player agency | My speech written in full ("You speak low, steady: I'm sorry I swung. But who did you think I was?") | turns/100.json |
| T100 | S2 | line half dropped | I thanked Raj and asked Teresa @D for the next job; the reply is only the sheathing and Raj's stance, Teresa and the job ask are ignored (persuasion 12 success rolled) | turns/101.json |
