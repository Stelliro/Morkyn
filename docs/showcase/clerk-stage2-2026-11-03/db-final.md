# World database: final

Exported 2026-11-03T19:06:48 from `world.db` (read-only).

## player (1)

| name | level | xp | gold | health | max_health | energy | max_energy | current_location_id |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Juno Vasquez | 1 | 0 | 11 | 20 | 20 | 11 | 16 | 4 |

## locations (4)

| id | code | name | kind |
| --- | --- | --- | --- |
| 1 | L1 | Rustwater |  |
| 2 | L2 | Maya's General Store | general_store |
| 3 | L3 | inside Maya's General Store | general_store |
| 4 | L4 | The street outside |  |

## npcs (2)

| code | name | role | location_id | attitude | trust | knows_player_name | purse_units |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | Maya | shop clerk | 2 | neutral | 3 | 0 | 309 |
| B | Man 1 | shop clerk | 4 | neutral | 0 | 0 |  |

## inventory (6)

| name | quantity | item_type | rarity | equipped_slot |
| --- | --- | --- | --- | --- |
| worn boots | 1 | clothing | common | FEET |
| patched tunic | 1 | clothing | common | TORSO |
| rough breeches | 1 | clothing | common | LEGS |
| father's pre-war multimeter | 1 | misc | common |  |
| multi-tool | 0 | misc | common |  |
| scrap metal | 1 | misc | common |  |

## holdings (5)

| owner_kind | owner_id | item_name | qty | turn |
| --- | --- | --- | --- | --- |
| place | 1 | multi-tool | 1 | 2 |
| place | 1 | rusted pipes | 1 | 2 |
| place | 1 | junk | 1 | 2 |
| npc | 1 | multi-tool | 1 | 7 |
| place | 4 | cigarette | 1 | 15 |

## debts (1)

| creditor_kind | creditor_id | creditor_name | amount_units | note | turn |
| --- | --- | --- | --- | --- | --- |
| npc | 1 | Ledger | 183 | a water filter she broke on her last run | 12 |

## trade_offers (3)

| code | status | kind | item_name | quantity | total_price | counter_price | seller_npc_id | offered_turn |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T1 | expired | buy | pieces of junk metal | 1 | 5 | 0 | 1 | 5 |
| T2 | declined | buy | steel | 1 | 20 | 0 | 1 | 6 |
| T3 | settled | sell | multi-tool | 1 | 8 | 0 | 1 | 7 |

## abilities (1)

| name | locked | cost | power_type |
| --- | --- | --- | --- |
| Live Wire Sense | 0 | 1 energy | soft_cap |

## player_skills (6)

| name |
| --- |
| Electronics |
| Mechanics |
| Navigation |
| Survival |
| Stealth |
| Athletics |

## quests (0)

_none_

## quest_steps (0)

_none_

## npc_player_relationships (1)

| npc_id | affinity | fear | respect |
| --- | --- | --- | --- |
| 1 | 0 | 0 | 0 |

## dice_rolls (14)

| turn | tag | kind | band | notation | value | source |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | check:perception | check | success | 1d20 | 15 | skill_check |
| 4 | item:multi-tool | item_count | small | 1 | 1 | turn_bands |
| 4 | check:persuasion | check | success | 1d20 | 12 | skill_check |
| 5 | item:pieces of junk metal | item_count | small | 1 | 1 | turn_bands |
| 6 | check:persuasion | check | success | 1d20 | 13 | skill_check |
| 7 | player.xp_delta | xp | trivial | 1d3 | 1 | turn_bands |
| 7 | skill:persuasion | skill_gain | small | 1 | 1 | turn_bands |
| 8 | item:multi-tool | item_count | small | 1 | 1 | turn_bands |
| 11 | item:bottle cap bundle | item_count | trivial | 1 | 1 | turn_bands |
| 11 | item:bottle cap bundle | item_count | trivial | 1 | 1 | turn_bands |
| 12 | skill:persuasion | skill_gain | trivial | 1 | 1 | turn_bands |
| 13 | item:183 cap payment from Maya [[A]] | item_count | trivial | 1 | 1 | turn_bands |
| 15 | skill:Athletics | skill_gain | trivial | 1 | 1 | turn_bands |
| 15 | check:athletics | check | success | 1d20 | 16 | skill_check |

## journal, engine entries (50 of 81)

- T0 `setup` Playthrough started: {"difficulty": "normal", "narration_detail": "balanced", "world_style": "custom", "custom_style": "Post-apocalyptic wasteland sixty years after the bombs: a trading post in a dry dam on the old interstate, dead suburbs, raiders on the roads, mutated animals, scavenged tech that 
- T0 `system` Initialization phase pending: on the first model turn, establish base play assumptions, respect immutable ability base descriptions, do not seed default player skills beyond any recorded weak skill seed, and set any model-decided ability costs or prerequisites through ability_updates.
- T0 `backstory` known/known: Juno grew up in Rustwater, a trading post built into a dry dam on the old interstate, sixty years after the bombs. She runs salvage out of the dead suburbs for the Ledger, the family that holds the dam's water rights, and owes them two hundred caps for a water filter she broke on her la
- T1 `opening` Opening scene: the model introduced the initial situation before the player acted.
- T1 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the opening before the first line it gave the player.", "Dropped 2 sentence(s) or clause(s) where the narration acted, thought or decid
- T2 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration."], "reference_check": "Engine checks: entity_references, explicit_reference_resolution, scene_plan_shape, narration_depth, draft_self_check, low
- T2 `skill_check` You rolled 15 with your base of 10 (wisdom) and a modifier of +0 (attr +0 + skill +0 (untrained)). Total: 15  ·  Base success (DC): 10 Result: success (success)  ·  margin +5 You succeed cleanly.
- T2 `trade` Took scrap metal x1.
- T3 `inventory_reject` Rejected unearned gain: rusted pipes (here) x1 (named=False, prose_says_arrived=False, prose_outcome=None, owned=False)
- T3 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 1 sentence(s) or clause(s) where the narration acted, thought or decided for the player."], "reference_check": "Engine checks: entity
- T4 `inventory_reject` Rejected unearned gain: multi-tool x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=True)
- T4 `inventory_reject` Rejected unearned gain: rusted pipes x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=False)
- T4 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them."], "reference_check": "Engine checks: entity_references
- T4 `dice` item_count (small): 1 +1 = 1
- T4 `skill_check` You rolled 12 with your base of 10 (charisma) and a modifier of +0 (attr +0 + skill +0 (untrained)). Total: 12  ·  Base success (DC): 8 Result: success (success)  ·  margin +4 You succeed cleanly.
- T4 `weather` Weather shifts to Cloudy.
- T5 `inventory_reject` Rejected unearned gain: pieces of junk metal x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=False)
- T5 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them."], "reference_check": "Engine checks: entity_references
- T5 `dice` item_count (small): 1 +1 = 1
- T6 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them and 1 op(s) that rested on that answer were dropped.", "
- T6 `dice` gold loss refused (-0.2): the scene shows no money leaving you
- T6 `skill_check` You rolled 13 with your base of 10 (charisma) and a modifier of +0 (attr +0 + skill +0 (untrained)). Total: 13  ·  Base success (DC): 8  ·  vs Maya power 8 Result: success (success)  ·  margin +5 It works as intended.
- T7 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 2 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them and 2 
- T7 `dice` xp (trivial): 1d3 [1] = 1 · skill_gain (small): 1 +1 = 1 · gold loss refused (-0.1): the scene shows no money leaving you
- T7 `trade` Sold multi-tool x1 to Maya for 8 bottle caps.
- T8 `inventory_reject` Rejected unearned gain: multi-tool x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=True)
- T8 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration."], "reference_check": "Engine checks: entity_references, explicit_reference_resolution, scene_plan_shape, narration_depth, draft_self_check, low
- T8 `system` Travel action with no MOVE op; server moved the player to The street outside (new_location).
- T8 `dice` item_count (small): 1 +1 = 1
- T9 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them and 2 op(s) that rested on that answer were dropped."], 
- T10 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 1 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them.", "Dr
- T10 `fact` Paid Maya 50 cap toward my 200 cap debt to the Ledger.
- T10 `trade` Paid 10 bottle caps to Maya against the debt; 190 bottle caps still owed.
- T11 `inventory_reject` Rejected unearned gain: bottle cap bundle x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=False)
- T11 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 1 line(s) of speech the narration gave the player that the player did not say."], "reference_check": "Engine checks: entity_reference
- T11 `dice` item_count (trivial): 1 +1 = 1 · item_count (trivial): 1 +1 = 1
- T12 `inventory_reject` Rejected unearned gain: capstripon x1 (named=False, prose_says_arrived=False, prose_outcome=None, owned=False)
- T12 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 2 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them."], "r
- T12 `dice` skill_gain (trivial): 1 +1 = 1
- T12 `fact` fact: You owe money to the general store clerk, Maya. So far you've paid her 7 capstripons but she won't take them as full payment for your debt.
- T12 `trade` Paid 7 bottle caps to Maya against the debt; 183 bottle caps still owed.
- T13 `inventory_reject` Rejected unearned gain: 183 cap payment from Maya ] x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=False)
- T13 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 1 sentence(s) or clause(s) where the narration acted, thought or decided for the player."], "reference_check": "Engine checks: entity
- T13 `dice` item_count (trivial): 1 +1 = 1
- T13 `fact` You owe Maya [[A]] 183 cap.
- T14 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them."], "reference_check": "Engine checks: entity_references
- T15 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them."], "reference_check": "Engine checks: entity_references
- T15 `dice` skill_gain (trivial): 1 +1 = 1
- T15 `skill_check` You rolled 14 with your base of 10 (strength) and a modifier of +2 (attr +0 + skill +2 (Electronics (home ground), related)). Total: 16  ·  Base success (DC): 9 Result: success (success)  ·  margin +7 You succeed cleanly.
- T16 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them.", "Dropped 1 line(s) of speech the narration gave the p

## Row counts

| table | rows |
| --- | --- |
| abilities | 1 |
| aliases | 0 |
| content_pack_entries | 0 |
| content_packs | 0 |
| conversations | 5 |
| debts | 1 |
| dice_rolls | 14 |
| entity_titles | 0 |
| equipment_slots | 13 |
| events | 0 |
| faded_people | 0 |
| gm_events | 2 |
| gm_notes | 1 |
| holdings | 5 |
| inventory | 6 |
| inventory_capacity_modifiers | 0 |
| journal | 81 |
| karma_history | 0 |
| locations | 4 |
| model_logs | 147 |
| name_ledger | 2 |
| npc_agendas | 0 |
| npc_family_ties | 0 |
| npc_player_relationships | 1 |
| npc_private_feelings | 0 |
| npcs | 2 |
| pacing | 4 |
| party_members | 0 |
| player | 1 |
| player_aliases | 0 |
| player_name_history | 1 |
| player_proficiencies | 5 |
| player_skills | 6 |
| price_index | 1 |
| price_ledger | 1 |
| quest_clocks | 2 |
| quest_steps | 0 |
| quests | 0 |
| relationships | 0 |
| response_drafts | 0 |
| setting_templates | 26 |
| settings | 20 |
| sqlite_sequence | 23 |
| tile_image_run_disable | 0 |
| tile_images | 0 |
| tile_states | 38 |
| titles | 15 |
| town_cells | 0 |
| town_seen | 0 |
| trade_offers | 3 |
| turn_snapshots | 16 |
| turn_summaries | 16 |
| verification_memory | 0 |
| watched_npcs | 0 |
| world_facts | 9 |
| world_maps | 0 |
| world_presets | 8 |
| world_races | 1 |
