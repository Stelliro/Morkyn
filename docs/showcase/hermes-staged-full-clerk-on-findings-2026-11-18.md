# Full staged run on the 8B, Clerk on: findings (2026-11-18)

All ten stages of the staged playtest in one round, report only: Hermes 3 (Llama 3.1 8B, Q4_K_M), context
16384, `AI_RPG_CLERK=on`, dice checks on, a Fable agent as the player, a temp save per stage, build d4144ce.
205 turns; no exception, no fallback and narration on every turn of every stage. A stage is marked failed when
its player found wrong state in a system under test, so "failed" here means faults were found, not a crash.
The run folders were in the session scratchpad and are not kept. Fights, movement, the Clerk and money, and jobs
and people were fixed the same day from the recorded turns (CHANGELOG, tests/test_staged_full_*_2026_11_18.py);
not yet re-run live.

| Stage | Turns | Verdict |
|---|---|---|
| settings | 0 | passed |
| people | 5 | faults found |
| relationships | 15 | passed |
| fighting | 50 | faults found |
| items | 50 | faults found |
| map | 20 | faults found |
| skills | 20 | passed |
| factions | 20 | faults found |
| magic | 15 | faults found |
| persist | 10 | passed |

## settings

Settings stage passed. Three random setups (fresh seeds, built from the local example pools and field contracts, no live server) each started in their own temp database on Hermes 3 8B at context 16384, and each opening returned model narration with no fallback and no traceback (13.6 s, 10.2 s, 13.2 s). Run 2 used the seven-label rank list and its stored rule names all seven. Clerk ran as "on" in-process; the traces carry a clerk block but no mode string.

## people

People stage, 5 turns on Hermes 8B (context 16384, Clerk on, dice on), build d4144ce: FAILED. No exception, no fallback, narration every turn (7.9-12.7 s), people present, and the target followed a named person at T2 (A to B) and T5 (back to A). But with items off, the Clerk filed an item holding and a trade offer at T1 from the player's own words ("this morning"). At T4 the target jumped to a person who was only asked about. Trust and attitude on a person's row also moved at T1 with relationships off. No fight, pack empty, relationship tables at 0.

- T1 (turn-91631904-000002-player.json): with items_enabled false, the Clerk scene read (clerk_scene_filed, by 'handed') filed holdings row 'morning' x1 for Oswin Bexley and trade_offers row T1 (gift 'morning') from the player's line "Who else is here this morning?"; holdings 0 -> 1, trade_offers 0 -> 1. The offer expired at T5.
- T4 (turn-91631904-000005-player.json): the player, still talking to Aldwyn (B), asked "And Warden Thistle, what sort of captain is he to serve under?"; the target moved B -> D (why 'revealed') and the prose had Thistle, said at T1 to be absent and pinned 'he', answer as a woman standing beside the player.
- T1 (turn-91631904-000002-player.json): with relationships_enabled false, a persuasion success still wrote npcs.trust 0 -> 3 (world.py:1503 adjust_npc_trust) and attitude wary -> neutral for Oswin Bexley; adjust_npc_trust has no relationships switch. The relationship tables themselves stayed at 0 rows.

## relationships

Relationships stage, 15 turns on Hermes 8B, Clerk on: passed. No exception, no fallback, narration every turn. Trust moved after talk (Milo 0 to 3 at T1, 3 to 6 at T12; Yolande 0 to 3 at T11) and the switch-gated relationship writer filed a player bond for Yolande at T13. No fight resolved: a punch at T6 changed no health, encounter or combat row. The pack stayed empty (inventory 0 rows all run; a ledger grab at T8 was refused by the Clerk). Caveats, not stage failures: the trust write is not gated by relationships_enabled, npc_player_relationships and relationships stayed at 0 rows, and several prose/record faults were seen (listed in evidence). The driver used the same pack activation as tools/harness_with_packs.py in its own process, because that wrapper only launches api_bridge_playtest. No repository file changed, nothing committed.

## fighting

Fighting stage, 50 turns on Hermes 8B, ran to the end with no exception, no fallback and narration every turn. Two fights reached 0 health (Guard 1 at T19, Traveler 1 at T46), Osbert is still present, 10 relationship rows exist and the pack never changed (items off held; three bogus item gains were refused). Marked not passed because fighting itself misfired: two plain attack lines ran no attack, a blow aimed at one man damaged another, an absent man lost health, the prose often contradicted the engine's hit, and the encounter never closed after a defeat or a yield.

- T11 and T12 (turn-fc3003fc-000012-player.json, turn-fc3003fc-000013-player.json): 'I hit @B once more, an elbow to the temple' and 'I slam my fist into @B' got attack_not_found (the attack ask answered No for every person), combat status not_combat, no damage, while the prose showed the blow landing and at T11 the guard unconscious at 8 health.
- T13 (turn-fc3003fc-000014-player.json): mid-fight the prose walked the player out of Mosswake Gate to a new place L2 without the player asking; the encounter closed with 'You left the place where the fight was'.
- T14 (turn-fc3003fc-000015-player.json): the ledger noted attack_target_absent for Guard 1 (at L1, player at L3) yet the attack still resolved and his health went 7 to 6.
- T15 (turn-fc3003fc-000016-player.json): the line attacked @B but Guard 3 (E), a bystander, took 4 damage (21 to 17) and got a hostile relationship row; Guard 1's row was also moved from L1 to L3.
- T17, T18, T38, T39, T40 (turn-fc3003fc-000018, -000019, -000039, -000040, -000041-player.json): the engine resolved a hit and took health off the target, but the narration showed no blow or the opposite (T38 'You pause mid-swing... lower your fist' while Traveler 1 lost 4 health).
- T32 (turn-fc3003fc-000033-player.json): engine text reached the prose ('It goes wrong or falls short: the work is not done', 'You attack I'), and "'s own ribs" was read as an item gain with a dice row tagged item (refused, pack unchanged).
- T40 (turn-fc3003fc-000041-player.json): a raw code '@I' appeared in the narration ('The unnamed traveler you attacked, @I, is back on his feet').
- T41-T50 (turn-fc3003fc-000042 to -000051-player.json): active_encounter stayed active after Traveler 1 yielded (T41), peace was made (T42-45) and he reached 0 health (T46); the foe list also still carried Guard 1 and Guard 3, who were at another place (L3).
- T47 (turn-fc3003fc-000048-player.json): the prose said 'You step away from the fallen beekeeper'; the fallen man was Traveler 1, Osbert was at 21 health.
- T49-T50 (turn-fc3003fc-000050, -000051-player.json): Osbert's attitude was written as 'dismissive' while trust stayed 9 and the scene was a warm farewell.
- T13 and T36 (turn-fc3003fc-000014, -000037-player.json): 'honeycomb tattoo' and 'unarmed boot' were read as item gains from the prose; both were refused only because items were off.

## items

Items stage, 50 turns on Hermes 8B, Clerk on: finished with no exception, narration every turn (shortest 211 characters), no fallbacks, median turn 11.4 s. Not a pass. What works: picking up, dropping, giving, selling and taking back things the engine has on record, with exact pack, holdings and purse accounting. What fails: an item a person holds out in the prose is never put on record, so taking it is refused; looking in the pack never lists the real pack; stray words enter the pack as items; a sold item can be taken back for free. Talk and relationships still respond. Fighting responds but hits the wrong person.

- T6 (turn-5afe361b-000007-player.json) and T12 (turn-5afe361b-000013-player.json): a waterskin and dried herbs held out in the prose were never filed (T4 scene read: clerk_scene_none, no candidates), so the take was refused clerk_not_held. The engine line 'Nothing here is a waterskin' sits beside prose that shows it handed over and stowed; inventory stayed at 3 and 4 rows.
- T1 (turn-5afe361b-000002-player.json), T16 (-000017-), T30 (-000031-), T46 (-000047-): looking at what is carried never lists the real inventory. The narrator invents contents (letters, 9 silver, a map) and the scene reader files them and scenery as things lying at the place: holdings 0 to 3 on T1, and 'ivy', 'ancient masonry', 'guards footsteps', 'bedroll', 'front desk' later.
- T29 (turn-5afe361b-000030-player.json): the salve purchase settled correctly (purse 120000 to 119900, healing salve +1) but 'pot' (the same jar under another noun) and 'small pile' (the player's own coppers on the counter) also entered the pack, inventory 6 to 9 rows.
- T49 (turn-5afe361b-000050-player.json): asking Agnes to hand the jar back was read as the player giving a jar (refused), and the words 'healing' and 'empty' entered the pack as items, inventory 9 to 11 rows.
- T37-T38 (turn-5afe361b-000038-player.json, -000039-): 'small pile' was sold to Hawise for 20 copper (purse 119900 to 119920), then 'I take the small pile back from Hawise without paying' was applied clerk_ok with no check. The item returned and the coin was kept (theft is not built yet).
- T23 (turn-5afe361b-000024-player.json): the take from Theobald applied (map 0 to 1), but the same scene ends with Agnes confiscating the map and the player paying nine silver. The save keeps the map in the pack and the purse unchanged at 120000.
- T48 (turn-5afe361b-000049-player.json): 'I set the letters !I6 down on the ground' produced no Clerk request. The prose shows them set down and passed to Theobald; inventory still holds letters x1 and no holding was filed.
- T26 (turn-5afe361b-000027-player.json) and T45 (-000046-): putting the boots back on after the T14 drop and T15 pickup never re-equipped them. equipped_slot was FEET at opening and is '' at the end.
- T17, T18 (turn-5afe361b-000018-player.json, -000019-) and T34 (-000035-): blows aimed at @J Lambert and @K Kit were bound to Guard 1 (B, health 21 to 19 to 16) and Hawise (G). The named targets stayed at 21 and the relationship rows went to the bystanders (npc 2 and npc 7, affinity -30 each time).
- T43 (turn-5afe361b-000044-player.json): the attack ask found no attack, no dice row was written and the narration shows no blow, yet _apply_deterministic_combat set Guard 1's health 14 to 10. On T35 (-000036-) the reverse: the prose shows the fist connecting and nothing was rolled or applied.
- T7 (turn-5afe361b-000008-player.json): 'I pick up the bread' minted a place named 'None present' (L2, locations 1 to 2) and moved the player there, though the where-ended ask answered 'still in Mosswake Gate'.
- Smaller, state: the encounter stayed active after the player yielded (T19, T36, T44; closed only by leaving the place), and the player lost 1 health on each failed healing check when using salve (T31 20 to 19, T44 18 to 17, T50 17 to 16; -000032-, -000045-, -000051-).

## map

Map stage did not pass. The 20 turns finished with no exception, narration every turn, no fallbacks, Clerk on, and the map loaded after every turn. The player position did change by map step, story walk and typed code. People, relationships, fighting and items all responded. It fails on the rule that prose and stored position agree: four turns (T8, T12, T16, T18) put the player somewhere other than the scene shows, and a typed shop code did not go into the shop on T16-T18. Map steps move the marker but not the stored place, which is what later blocked the shop.

- T8 (turn-bb94e31c-000009-player.json): the player asked for Wulfric's knife shop on Mill Street and the prose enters it, but the engine (rule town_shown/town_enter) filed the player inside Quarrel's Lodging House (L3, inn) and the shopkeeper as its innkeeper.
- T12 (turn-bb94e31c-000013-player.json): asked to leave by the south gate and head south; the prose ends 'leaving Stookworth behind' and the where-ended ask confirmed 'outside', but the engine did a town_walk to 'the east gate' and kept location L2 Stookworth with the marker still at (11128,8463).
- T16 (turn-bb94e31c-000017-player.json): typed #L3 from the road landed in Stookworth (venue_redirect, 'the journey ends there'), not in the shop; the marker stopped at (11128,8465), two tiles short of the town with no town_position, while the stored place says Stookworth and the prose shows Stookworth 'in the distance'.
- T17 (turn-bb94e31c-000018-player.json): typed #L3 with the stored place already Stookworth was refused as venue_unreachable ('cannot be reached from here'), because the marker was still outside the town from T16.
- T18 (turn-bb94e31c-000019-player.json): #L3 refused again (venue_unreachable) while the prose says 'You enter Quarrel's Lodging House' and plays an innkeeper scene; stored place stayed L2 and a new 'Innkeeper 1' plus two guests were filed in the street.
- Map steps through the map route's own function (cmd_02, cmd_03) move the marker and clear town_position but leave player.current_location_id unchanged: after cmd_02 the place was still L1 Mosswake Gate at (11128,8465), and T4 then pinned the Mosswake Gate anchor to that forest tile instead of its town tile.
- T1 (turn-bb94e31c-000002-player.json): a question ('which road leads out of town') walked the player out of the South Gate (rule town_leave, marker 8463 to 8464, town_position cleared) without being asked, while the stored place stayed Mosswake Gate.
- T10 (turn-bb94e31c-000011-player.json): the Clerk took 3 silver for the belt knife (purse 120000 to 119700) but granted no knife (note trade_held_one_sided, item read as 'belt'); the knife only arrived on T11 after asking again, and T11's prose never shows it handed over.
- T6-T7 (turn-bb94e31c-000007-player.json, turn-bb94e31c-000008-player.json): Fulbert Kemp named himself and spoke for two turns and never got a person row, so the handshake and thanks moved no relationship; the warden on T1 was filed as 'Figure 1, apprentice'.

## skills

Skills stage, 20 turns on Hermes 8B, Clerk on: passed on the stated criteria. No exception, narration every turn, no fallbacks, median turn 10.3 s. Ten checks rolled; Lockpicking resolved twice with the player's own rank, Tracking once as a related skill. Talk, fight, item, coin and map steps all changed the temp save. No system was held off. Not clean, though: faults seen that the pass criteria do not cover are listed in evidence (prefixed FAULT). Worst: T12, a stab at an unfiled buck hit a tanner in another place; T1, T8, T10 and T14 moved the player unasked; no skill value changed in 20 turns; a kind word never moved trust or affinity.

## factions

Factions stage, 20 turns on Hermes 3 8B (16384 context, Clerk on, dice on): the run finished with no exception, narration and no fallback on every turn, and every system answered. The quest (Q1 from the guild scribe, 10 silver owed), the price (knife at 5 silver, price_index row) and the guild hall are in the state. Not passed, because the economy and quest systems under test wrote wrong state: one purchase was charged twice, a payment the Clerk refused was still taken by an older reader, and Q1 gained three "completed" steps for things that never happened. Smaller move, people and attitude faults are listed too.

- T10 (turn-c473b199-000011-player.json): 'I pay him five silver and take the knife' was read by the Clerk as both a buy (500) and a pay (500), both applied; the purse went 120000 -> 119000 for a knife offered at 500 (T1 offer), the smith's purse got 1000.
- T15 (turn-c473b199-000016-player.json): 'I give @D two silver for the insult' was read as buying an item named 'insult' and refused (clerk_stock_unknown), yet the older gold reader (source offer_accepted) still took 200 from the purse, Roger's purse got nothing, and trade offer T2 for item 'insult' was filed.
- T11, T16, T17 (turn-c473b199-000012/-000017/-000018-player.json): quest Q1 gained completed steps 'Delivered letter, left town', 'Walked' and 'Tracked to mansion' while the letter is still in the pack; T11's came from a line the narrator spoke for the player.
- T2 (turn-c473b199-000003-player.json): the player only asked where the guild hall is; the model's MOVE op was applied and the player was put inside Moss's Guild Hall (L3) with no move offer, and Nicol's spoken answer was cut as invented player speech.
- T1 (turn-c473b199-000002-player.json): walking up to the warden under the arch moved the location row from Mosswake Gate (L1) to Stookworth (L2) by town_walk although the where-ended ask confirmed 'still in Mosswake Gate'; the warden was filed as 'Nicol, rag picker'.
- T16 (turn-c473b199-000017-player.json): travel to Farnhill Manor, the quest's own destination, was unresolved (no place row, quest target_location_id null), so the player stayed put and the job cannot be finished; the fight with Roger stayed active after the player walked away.
- T11-T18: after leaving town the map cell was forest (11128,8465) while the location row stayed Stookworth (L2) and scenes were written in town; at T18 (turn-c473b199-000019-player.json) the typed code #L3 was refused as venue_unreachable while the prose walked the player past the guild hall.
- T7 (turn-c473b199-000008-player.json): a kind word to Delia made no relationship row, and the model's repeated NPC_NEW for her reset her attitude from friendly to neutral (world.py _upsert_npc).
- T5 (turn-c473b199-000006-player.json): the letter the quest hands over was not on record, so the Clerk refused the take and inserted 'Nothing here is a sealed letter.' while the prose showed Delia handing it over and the player paying 'one gold' (purse held).
- T10, T16, T17, T18 (e.g. turn-c473b199-000011-player.json): a non-routine swallowed KeyError 'description' at local_intel.py:1242 typed_offer_choice.
- T4 (turn-c473b199-000005-player.json): quest Q1 was filed with giver_npc_id null although Delia (B) offered it, and the narrator wrote the player's acceptance for them.

## magic

Magic stage, 15 turns on Hermes 8B (context 16384, Clerk on, dice on), finished with no exception, no fallback, and narration every turn (median 12.4 s). The magic rule is visible in the save: mana 18 -> 14 -> 8 -> 2, a third Ember Lance was blocked for insufficient mana, rest regenerated it, and ability use counts and XP rose. Death rule (lasting injuries) was stored but never triggered: health only fell to 15/20. Talk, skill checks, map step, fight rolls and relationships all responded. Not a pass: a purchase took coin and gave no item, the accepted job was never filed as a quest, attacks hit the wrong person, and blocked or failed casts were narrated as hits.

- T4 (turn-90e4f243-000005-player.json): a Tracking line that asked for no move shifted the player L1 Mosswake Gate -> L2 Stookworth without an offer; the where-ended ask was logged confirmed=false yet current_location_id was written.
- T5 (turn-90e4f243-000006-player.json): buying boot wax for 20 copper took the coin (purse 120000 -> 119980, source prose_paid) but the item was refused ('Rejected unearned gain'); inventory stayed 4 rows and the Clerk logged clerk_scene_none with 0 candidates because Tam was filed at L1 while the player was at L2.
- T6 (turn-90e4f243-000007-player.json): typed '#L1' was bound (place_bound_by_reference) but the player stayed at L2 (travel_unresolved), and a duplicate 'Guard 2' row was filed when @B was addressed.
- T7-T8 (turn-90e4f243-000008-player.json, turn-90e4f243-000009-player.json): the job was accepted twice and no quest row was filed (quests 0 -> 0); at T8 the Clerk filed the pay line as a trade offer T1 for an item named "crossroads ain't" at 500.
- T3 (turn-90e4f243-000004-player.json): casting Mend Flesh on oneself opened an encounter with Guard 1 as a foe although attack_not_found was logged.
- T10 (turn-90e4f243-000011-player.json): 'I attack @E: I cast Ember Lance at him' was resolved against Guard 2 (C), a bystander (attack_found source=trigger), rolled as melee, and filed affinity -30 / fear 20 on Guard 2.
- T11 (turn-90e4f243-000012-player.json): the engine line says the strike fell short and the player lost 5 health, but the same narration shows the lance burning Wulfstan, who then flees; his health stayed 21.
- T12 (turn-90e4f243-000013-player.json): the cast was blocked (insufficient_mana, mana stayed 2, uses stayed 2, Guard 2 health 21) yet the narration shows the lance engulfing the guard and leaving him badly burned.
- T15 (turn-90e4f243-000016-player.json): Mend Flesh spent 4 mana (6 -> 2, uses 1 -> 2) but the narration never mentions the spell and health stayed 15/20.
- Death rule not exercised: death_rules='lasting injuries' is stored, but health never reached 0 in 15 turns, so settings.player_downed and player_dead stayed empty.

## persist

Persist stage passed on the stated criteria: 6 turns, slot export, import into a second temp data dir, 4 more turns; no exception, no fallback, narration every turn, Clerk on throughout. People, relationships, the open fight, items, map position, quest, mana, conversation target and scene thread all read back identical and kept responding.

Not in the pass list but lost on reload (the slot does not carry these tables): dice_rolls 2 -> 0, trade_offers 3 -> 0 (one still "countered"), turn_snapshots 7 -> 0. The skill result survives only as journal rows.

Faults seen, not persist-related: T9 engine text (an NPC card) in the prose; T10 prose says "No waterskin is here" while the Clerk applied the give; T3 thanking the giver flipped quest Q1 to declined; T1 unasked move to L2.
