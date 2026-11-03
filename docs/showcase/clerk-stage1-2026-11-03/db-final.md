# World database: final

Exported 2026-11-03T18:22:58 from `world.db` (read-only).

## player (1)

| name | level | xp | gold | health | max_health | energy | max_energy | current_location_id |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Juno Vasquez | 1 | 43 | 11 | 20 | 20 | 14 | 16 | 1 |

## locations (3)

| id | code | name | kind |
| --- | --- | --- | --- |
| 1 | L1 | Rustwater |  |
| 2 | L2 | Rustwater market entrance |  |
| 3 | L3 | Rustwater Ledger's Office |  |

## npcs (4)

| code | name | role | location_id | attitude | trust | knows_player_name | purse_units |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | Keeper 1 | keeper | 1 | cordial | 5 | 0 | 1450 |
| B | Tomas Lambert | building super | 1 | neutral | 0 | 0 | 120 |
| D | Pete | keeper | 1 | neutral | 0 | 0 |  |
| E | Toma 1 | building super | 1 | neutral | 0 | 0 |  |

## inventory (8)

| name | quantity | item_type | rarity | equipped_slot |
| --- | --- | --- | --- | --- |
| leather boots | 1 | clothing | common | FEET |
| wool tunic | 1 | clothing | uncommon | TORSO |
| rough breeches | 1 | clothing | common | LEGS |
| father's pre-war multimeter | 1 | misc | common |  |
| matches | 1 | misc | common |  |
| knife | 3 | misc | common |  |
| radio | 1 | misc | common |  |
| ancient-looking device | 1 | misc | common |  |

## holdings (2)

| owner_kind | owner_id | item_name | qty | turn |
| --- | --- | --- | --- | --- |
| place | 1 | items are | 1 | 8 |
| place | 1 | old radio | 1 | 9 |

## debts (1)

| creditor_kind | creditor_id | creditor_name | amount_units | note | turn |
| --- | --- | --- | --- | --- | --- |
| npc | 2 | Ledger | 180 | a water filter she broke on her last run | 13 |

## trade_offers (2)

| code | status | kind | item_name | quantity | total_price | counter_price | seller_npc_id | offered_turn |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T1 | settled | buy | knife | 1 | 20 | 0 | 1 | 4 |
| T2 | expired | sell | radio | 1 | 15 | 0 | 1 | 10 |

## abilities (1)

| name | locked | cost | power_type |
| --- | --- | --- | --- |
| Live Wire Sense | 0 | 1 energy | soft_cap |

## player_skills (0)

_none_

## quests (0)

_none_

## quest_steps (0)

_none_

## npc_player_relationships (0)

_none_

## dice_rolls (19)

| turn | tag | kind | band | notation | value | source |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | player.xp_delta | xp | trivial | 1d3 | 2 | turn_bands |
| 2 | item:matches | item_count | small | 1 | 1 | turn_bands |
| 2 | check:perception | check | success | 1d20 | 13 | skill_check |
| 3 | check:persuasion | check | critical_success | 1d20 | 20 | skill_check |
| 4 | player.xp_delta | xp | large | 3d8+16 | 38 | turn_bands |
| 4 | player.health_delta | damage | small | 1d4 | 2 | turn_bands |
| 4 | player.karma_delta | karma | small | 1d2+1 | 3 | turn_bands |
| 4 | item:knife | item_count | small | 1 | 1 | turn_bands |
| 5 | item:knife | item_count | small | 1 | 1 | turn_bands |
| 5 | item:knife | item_count | small | 1 | 1 | turn_bands |
| 7 | player.xp_delta | xp | small | 1d6+2 | 3 | turn_bands |
| 7 | item:short sword | item_count | small | 1 | 1 | turn_bands |
| 8 | check:perception | check | success | 1d20 | 19 | skill_check |
| 9 | item:radio | item_count | small | 1 | 1 | turn_bands |
| 10 | item:radio | item_count | small | 1 | 1 | turn_bands |
| 11 | item:the ancient-looking device | item_count | small | 1 | 1 | turn_bands |
| 15 | check:persuasion | check | critical_success | 1d20 | 20 | skill_check |
| 16 | item:180 | item_count | trivial | 1 | 1 | turn_bands |
| 16 | item:40 | item_count | trivial | 1 | 1 | turn_bands |

## journal, engine entries (58 of 89)

- T0 `setup` Playthrough started: {"difficulty": "normal", "narration_detail": "balanced", "world_style": "custom", "custom_style": "Post-apocalyptic wasteland sixty years after the bombs: a trading post in a dry dam on the old interstate, dead suburbs, raiders on the roads, mutated animals, scavenged tech that 
- T0 `system` Initialization phase pending: on the first model turn, establish base play assumptions, respect immutable ability base descriptions, do not seed default player skills beyond any recorded weak skill seed, and set any model-decided ability costs or prerequisites through ability_updates.
- T0 `backstory` known/known: Juno grew up in Rustwater, a trading post built into a dry dam on the old interstate, sixty years after the bombs. She runs salvage out of the dead suburbs for the Ledger, the family that holds the dam's water rights, and owes them two hundred caps for a water filter she broke on her la
- T1 `opening` Opening scene: the model introduced the initial situation before the player acted.
- T1 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 3 sentence(s) or clause(s) where the narration acted, thought or decided for the player."], "reference_check": "Engine checks: entity
- T2 `system` Prose matched to state: {"why": "unfinished_tail", "text": "After searching for a bit, you manage to find:\n\n- A small metal container of mat"}
- T2 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene where the player's requested trip arrived; the prose had gone on to choose and move for them.", "Dropped 1 sentence(s) or cla
- T2 `dice` xp (trivial): 1d3 [2] = 2 · item_count (small): 1 +1 = 1
- T2 `fact` searched Strom's tent for useful items
- T2 `skill_check` You rolled 13 with your base of 10 (wisdom) and a modifier of +0 (attr +0 + skill +0 (untrained)). Total: 13  ·  Base success (DC): 11 Result: success (barely)  ·  margin +2 You just barely scrape through.
- T3 `inventory_reject` Rejected unearned gain: hand-forged hunting knife x1 (named=True, prose_says_arrived=False, prose_outcome=gain, owned=False, taken_without_player_asking=True)
- T3 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 1 line(s) of speech the narration gave the player that the player did not say."], "reference_check": "Engine checks: entity_reference
- T3 `skill_check` You rolled 20 with your base of 10 (charisma) and a modifier of +0 (attr +0 + skill +0 (untrained)). Total: 20  ·  Base success (DC): 5 Result: critical success (critical success)  ·  margin +15 You make it look effortless — clean, complete, and then some.
- T4 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them.", "Dropped 2 sentence(s) or clause(s) where the narrati
- T4 `system` MOVE to street_heart [[L2]] dropped: the player did not ask to go there and the prose does not show the player going.
- T4 `dice` xp (large): 3d8+16 [7, 8, 7] +16 = 38 · damage (small): 1d4 [2] = 2 · karma (small): 1d2+1 [2] +1 = 3 · item_count (small): 1 +1 = 1
- T4 `weather` Weather shifts to Cloudy.
- T4 `trade` Bought knife x1 from Keeper 1 for 20 bottle caps.
- T5 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration."], "reference_check": "Engine checks: entity_references, explicit_reference_resolution, scene_plan_shape, narration_depth, draft_self_check.", "
- T5 `dice` item_count (small): 1 +1 = 1 · item_count (small): 1 +1 = 1
- T6 `system` Prose matched to state: let go of knife x1 (as asked; no REMOVE)
- T6 `system` Trade held: knife for thirty caps (no coin reached the player).
- T6 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 1 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Dropped 2 line(s) of speech the narration gave the player that the player did not say.", "D
- T7 `inventory_reject` Rejected unearned gain: short sword x1 (named=True, prose_says_arrived=True, prose_outcome=gain, owned=False)
- T7 `system` Prose matched to state: {"why": "gain_refused", "item": "short sword", "sentences": ["They press a wicked-looking short sword into your hands and step back, watching as you heft its weight."]}
- T7 `system` Prose matched to state: {"why": "unfinished_tail", "text": "==="}
- T7 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 1 line(s) of speech the narration gave the player that the player did not say.", "Dropped 1 sentence(s) or clause(s) where the narrat
- T7 `dice` xp (small): 1d6+2 [1] +2 = 3 · item_count (small): 1 +1 = 1 · gold loss refused (-0.2): the scene shows no money leaving you
- T8 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 1 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Skipped model verifier at certainty 1.0 after deterministic checks.", "Dropped 2 sentence(s
- T8 `fact` The old woman watches you intently from beneath her worn hat.
- T8 `skill_check` You rolled 19 with your base of 10 (wisdom) and a modifier of +0 (attr +0 + skill +0 (untrained)). Total: 19  ·  Base success (DC): 11 Result: success (success)  ·  margin +8 It works as intended.
- T9 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 1 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them.", "Dr
- T9 `system` MOVE to Rustwater market [[L1]] dropped: the player did not ask to go there and the prose does not show the player going.
- T9 `dice` item_count (small): 1 +1 = 1
- T9 `weather` The cloudy breaks; sky eases toward clear.
- T10 `inventory_reject` Rejected unearned gain: radio x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=True)
- T10 `system` Prose matched to state: let go of radio x1 (as asked; no REMOVE)
- T10 `system` Trade held: radio for fifteen caps (no coin reached the player).
- T10 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 1 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them and 1 
- T10 `system` Map walk dropped: the player did not ask to walk and the prose does not show the player going.
- T10 `dice` item_count (small): 1 +1 = 1
- T11 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 2 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Dropped 1 sentence(s) or clause(s) where the narration acted, thought or decided for the pl
- T11 `dice` item_count (small): 1 +1 = 1
- T12 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them.", "Dropped 1 sentence(s) or clause(s) where the narrati
- T12 `trade` Used knife.
- T13 `system` Prose matched to state: {"why": "period_before_tag", "text": "e.\" he says"}
- T13 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 2 sentence(s) or clause(s) where the narration acted, thought or decided for the player."], "reference_check": "Engine checks: entity
- T13 `fact` Sat by river and checked the knife, talked to Tomas
- T13 `trade` Paid 20 bottle caps to Tomas Lambert against the debt; 180 bottle caps still owed.
- T14 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration. Replaced non-person labels: 'Tomas Lambert (B, building super, keeper, working, has already said hello, human)'\u2192'Ines'", "Dropped 1 line(s)
- T14 `trade` Paid 30 bottle caps to Keeper 1.
- T15 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 1 sentence(s) or clause(s) where the narration acted, thought or decided for the player."], "reference_check": "Engine checks: entity
- T15 `skill_check` You rolled 20 with your base of 10 (charisma) and a modifier of +0 (attr +0 + skill +0 (untrained)). Total: 20  ·  Base success (DC): 6  ·  vs Keeper 1 power 6 Result: critical success (critical success)  ·  margin +14 Outstanding. The result exceeds what you were aiming for.
- T16 `inventory_reject` Rejected unearned gain: 180 x1 (named=False, prose_says_arrived=False, prose_outcome=None, owned=False)
- T16 `inventory_reject` Rejected unearned gain: 40 x1 (named=False, prose_says_arrived=False, prose_outcome=None, owned=False)
- T16 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 2 sentence(s) or clause(s) where the narration acted, thought or decided for the player."], "reference_check": "Engine checks: entity
- T16 `dice` item_count (trivial): 1 +1 = 1 · item_count (trivial): 1 +1 = 1
- T16 `fact` Paid 40 towards 180 cap debt to Tomas.

## Row counts

| table | rows |
| --- | --- |
| abilities | 1 |
| aliases | 0 |
| content_pack_entries | 0 |
| content_packs | 0 |
| conversations | 2 |
| debts | 1 |
| dice_rolls | 19 |
| entity_titles | 0 |
| equipment_slots | 13 |
| events | 0 |
| faded_people | 1 |
| gm_events | 2 |
| gm_notes | 1 |
| holdings | 2 |
| inventory | 8 |
| inventory_capacity_modifiers | 0 |
| journal | 89 |
| karma_history | 0 |
| locations | 3 |
| model_logs | 178 |
| name_ledger | 5 |
| npc_agendas | 0 |
| npc_family_ties | 0 |
| npc_player_relationships | 0 |
| npc_private_feelings | 0 |
| npcs | 4 |
| pacing | 4 |
| party_members | 0 |
| player | 1 |
| player_aliases | 0 |
| player_name_history | 1 |
| player_proficiencies | 0 |
| player_skills | 0 |
| price_index | 1 |
| price_ledger | 1 |
| quest_clocks | 4 |
| quest_steps | 0 |
| quests | 0 |
| relationships | 0 |
| response_drafts | 0 |
| setting_templates | 26 |
| settings | 20 |
| sqlite_sequence | 21 |
| tile_image_run_disable | 0 |
| tile_images | 0 |
| tile_states | 38 |
| titles | 15 |
| town_cells | 0 |
| town_seen | 0 |
| trade_offers | 2 |
| turn_snapshots | 16 |
| turn_summaries | 16 |
| verification_memory | 0 |
| watched_npcs | 0 |
| world_facts | 10 |
| world_maps | 0 |
| world_presets | 8 |
| world_races | 1 |
