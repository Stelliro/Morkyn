# World database: final

Exported 2026-11-03T19:34:05 from `world.db` (read-only).

## player (1)

| name | level | xp | gold | health | max_health | energy | max_energy | current_location_id |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Juno Vasquez | 1 | 2 | 11 | 20 | 20 | 8 | 16 | 2 |

## locations (3)

| id | code | name | kind |
| --- | --- | --- | --- |
| 1 | L1 | Rustwater |  |
| 2 | L2 | Market Square |  |
| 3 | L3 | The Static Cassette | tavern |

## npcs (2)

| code | name | role | location_id | attitude | trust | knows_player_name | purse_units |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | Sofia Osei | tow truck driver | 2 | neutral | 0 | 0 | 270 |
| B | Pavel Garcia | bartender | 2 | neutral | 0 | 0 | 350 |

## inventory (9)

| name | quantity | item_type | rarity | equipped_slot |
| --- | --- | --- | --- | --- |
| soft-soled boots | 1 | clothing | common | FEET |
| patched tunic | 1 | clothing | common | TORSO |
| wool trousers | 1 | clothing | common | LEGS |
| father's pre-war multimeter | 1 | misc | common |  |
| rusty multimeter | 1 | misc | common |  |
| empty bottle caps | 1 | misc | common |  |
| tattered electronics books | 0 | misc | common |  |
| wiring you mentioned | 1 | misc | common |  |
| 20 | 1 | misc | common |  |

## holdings (7)

| owner_kind | owner_id | item_name | qty | turn |
| --- | --- | --- | --- | --- |
| place | 1 | tattered electronics books | 1 | 2 |
| place | 2 | salvage | 1 | 4 |
| place | 2 | trinkets | 1 | 4 |
| place | 2 | baubles | 1 | 4 |
| place | 2 | spare parts | 1 | 4 |
| place | 2 | tech | 1 | 4 |
| npc | 1 | tattered electronics books | 1 | 14 |

## debts (1)

| creditor_kind | creditor_id | creditor_name | amount_units | note | turn |
| --- | --- | --- | --- | --- | --- |
| npc | 2 | Ledger | 150 | a water filter she broke on her last run | 13 |

## trade_offers (4)

| code | status | kind | item_name | quantity | total_price | counter_price | seller_npc_id | offered_turn |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T1 | settled | buy | coil of wiring | 1 | 20 | 0 | 1 | 5 |
| T2 | settled | sell | father's pre-war multimeter | 1 | 30 | 0 | 1 | 8 |
| T3 | offered | buy | bottle of whiskey | 1 | 15 | 0 | 2 | 13 |
| T4 | settled | sell | tattered electronics books | 1 | 50 | 0 | 1 | 14 |

## abilities (1)

| name | locked | cost | power_type |
| --- | --- | --- | --- |
| Live Wire Sense | 0 | 1 energy | soft_cap |

## player_skills (6)

| name |
| --- |
| Electronics |
| Scavenging |
| Drain Tunnel Navigation |
| Water Filter Repair |
| Cap Trading |
| Athletics |

## quests (0)

_none_

## quest_steps (0)

_none_

## npc_player_relationships (1)

| npc_id | affinity | fear | respect |
| --- | --- | --- | --- |
| 1 | 5 | 0 | 3 |

## dice_rolls (12)

| turn | tag | kind | band | notation | value | source |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | player.xp_delta | xp | trivial | 1d3 | 2 | turn_bands |
| 2 | item:empty bottle caps | item_count | small | 1 | 1 | turn_bands |
| 2 | check:perception | check | failure | 1d20 | 7 | skill_check |
| 3 | skill:Hacking / Systems | skill_gain | trivial | 1 | 1 | turn_bands |
| 4 | check:persuasion | check | success | 1d20 | 10 | skill_check |
| 6 | item:wiring | item_count | small | 1 | 1 | turn_bands |
| 8 | skill:Athletics | skill_gain | trivial | 1 | 1 | turn_bands |
| 8 | check:athletics | check | success | 1d20 | 15 | skill_check |
| 11 | item:father's | item_count | trivial | 1 | 1 | turn_bands |
| 11 | item:20 | item_count | trivial | 1 | 1 | turn_bands |
| 12 | item:multimeter | item_count | small | 1 | 1 | turn_bands |
| 12 | skill:0 | skill_gain | small | 1 | 1 | turn_bands |

## journal, engine entries (50 of 81)

- T0 `setup` Playthrough started: {"difficulty": "normal", "narration_detail": "balanced", "world_style": "custom", "custom_style": "Post-apocalyptic wasteland sixty years after the bombs: a trading post in a dry dam on the old interstate, dead suburbs, raiders on the roads, mutated animals, scavenged tech that 
- T0 `system` Initialization phase pending: on the first model turn, establish base play assumptions, respect immutable ability base descriptions, do not seed default player skills beyond any recorded weak skill seed, and set any model-decided ability costs or prerequisites through ability_updates.
- T0 `backstory` known/known: Juno grew up in Rustwater, a trading post built into a dry dam on the old interstate, sixty years after the bombs. She runs salvage out of the dead suburbs for the Ledger, the family that holds the dam's water rights, and owes them two hundred caps for a water filter she broke on her la
- T1 `opening` Opening scene: the model introduced the initial situation before the player acted.
- T1 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 3 sentence(s) or clause(s) where the narration acted, thought or decided for the player."], "reference_check": "Engine checks: entity
- T2 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration."], "reference_check": "Engine checks: entity_references, explicit_reference_resolution, scene_plan_shape, narration_depth, draft_self_check, low
- T2 `dice` xp (trivial): 1d3 [2] = 2 · item_count (small): 1 +1 = 1
- T2 `fact` You're scavenging the market square for items to salvage.
- T2 `skill_check` You rolled 5 with your base of 10 (wisdom) and a modifier of +2 (attr +0 + skill +2 (Drain Tunnel Navigation (home ground), related)). Total: 7  ·  Base success (DC): 12 Result: failure (failure)  ·  margin -5 You fail. The moment offers nothing useful.
- T2 `trade` Took tattered electronics books x1.
- T3 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 1 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Dropped 10 sentence(s) already said earlier this turn."], "reference_check": "Engine checks
- T3 `dice` skill_gain (trivial): 1 +1 = 1
- T4 `inventory_reject` Rejected unearned gain: multimeter x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=False)
- T4 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them."], "reference_check": "Engine checks: entity_references
- T4 `skill_check` You rolled 10 with your base of 10 (charisma) and a modifier of +0 (attr +0 + skill +0 (untrained)). Total: 10  ·  Base success (DC): 7 Result: success (success)  ·  margin +3 It works as intended.
- T4 `weather` Weather shifts to Cloudy.
- T5 `inventory_reject` Rejected unearned gain: coil of wiring x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=False)
- T5 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration."], "reference_check": "Engine checks: entity_references, explicit_reference_resolution, scene_plan_shape, narration_depth, draft_self_check.", "
- T5 `dice` gold loss refused (-0.2): the scene shows no money leaving you
- T5 `trade` Bought wiring you mentioned x1 from Sofia Osei for 20 bottle caps.
- T6 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 2 sentence(s) or clause(s) where the narration acted, thought or decided for the player."], "reference_check": "Engine checks: entity
- T6 `dice` item_count (small): 1 +1 = 1
- T6 `trade` Paid 20 bottle caps to Pavel Garcia against the debt; 180 bottle caps still owed.
- T7 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["Ignored unparseable model-proposed state changes.", "Deterministic entity name/code repair applied to narration.", "Dropped 2 line(s) of speech the narration gave the player that the player did not say.", "Dropped 2 sentence(s) or clause(s) 
- T8 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration."], "reference_check": "Engine checks: entity_references, explicit_reference_resolution, scene_plan_shape, narration_depth, draft_self_check, low
- T8 `dice` skill_gain (trivial): 1 +1 = 1
- T8 `skill_check` You rolled 13 with your base of 10 (strength) and a modifier of +2 (attr +0 + skill +2 (Electronics (home ground), related)). Total: 15  ·  Base success (DC): 10 Result: success (success)  ·  margin +5 It works as intended.
- T8 `trade` Sold father's pre-war multimeter x1 to Sofia Osei for 30 bottle caps.
- T9 `inventory_reject` Rejected unearned gain: rusty multimeter x30 (named=True, prose_says_arrived=False, prose_outcome=None, owned=True)
- T9 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 1 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Dropped 1 line(s) of speech the narration gave the player that the player did not say."], "
- T10 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 2 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Dropped 3 sentence(s) or clause(s) where the narration acted, thought or decided for the pl
- T10 `trade` Sold rusty multimeter x1 to Sofia Osei for 30 bottle caps.
- T10 `trade` Bought rusty multimeter x1 from Sofia Osei for 30 bottle caps.
- T11 `inventory_reject` Rejected unearned gain: father's x1 (named=True, prose_says_arrived=False, prose_outcome=loss, owned=False)
- T11 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration."], "reference_check": "Engine checks: entity_references, explicit_reference_resolution, scene_plan_shape, narration_depth, draft_self_check.", "
- T11 `dice` item_count (trivial): 1 +1 = 1 · item_count (trivial): 1 +1 = 1
- T11 `weather` The weather worsens: now Overcast.
- T12 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Skipped 3 malformed op line(s); kept the rest.", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them and 6 
- T12 `dice` item_count (small): 1 +1 = 1 · skill_gain (small): 1 +1 = 1
- T13 `system` Prose matched to state: {"why": "the_player", "text": "the player -> you"}
- T13 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 2 sentence(s) or clause(s) where the narration acted, thought or decided for the player."], "reference_check": "Engine checks: entity
- T13 `trade` Paid 30 bottle caps to Pavel Garcia against the debt; 150 bottle caps still owed.
- T14 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them."], "reference_check": "Engine checks: entity_references
- T14 `trade` Sold tattered electronics books x1 to Sofia Osei for 50 bottle caps.
- T15 `inventory_reject` Rejected unearned gain: tattered electronics books x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=True)
- T15 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Dropped 1 line(s) of speech the narration gave the player that the player did not say."], "reference_check": "Engine checks: entity_reference
- T15 `trade` Bought father's pre-war multimeter x1 from Sofia Osei for 30 bottle caps.
- T16 `inventory_reject` Rejected unearned gain: father's pre-war multimeter x50 (named=True, prose_says_arrived=False, prose_outcome=None, owned=True)
- T16 `inventory_reject` Rejected unearned gain: salvage (here) x1 (named=True, prose_says_arrived=False, prose_outcome=None, owned=False)
- T16 `self_check` {"passed": true, "issues_found": [], "corrections_made": ["deterministic_turn_dsl_transcoder", "Deterministic entity name/code repair applied to narration.", "Ended the scene on the line spoken to the player; the prose had answered it for them."], "reference_check": "Engine checks: entity_references

## Row counts

| table | rows |
| --- | --- |
| abilities | 1 |
| aliases | 0 |
| content_pack_entries | 0 |
| content_packs | 0 |
| conversations | 7 |
| debts | 1 |
| dice_rolls | 12 |
| entity_titles | 0 |
| equipment_slots | 13 |
| events | 1 |
| faded_people | 0 |
| gm_events | 4 |
| gm_notes | 1 |
| holdings | 7 |
| inventory | 9 |
| inventory_capacity_modifiers | 0 |
| journal | 81 |
| karma_history | 0 |
| locations | 3 |
| model_logs | 184 |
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
| price_index | 4 |
| price_ledger | 6 |
| quest_clocks | 2 |
| quest_steps | 0 |
| quests | 0 |
| relationships | 0 |
| response_drafts | 1 |
| setting_templates | 26 |
| settings | 19 |
| sqlite_sequence | 25 |
| tile_image_run_disable | 0 |
| tile_images | 0 |
| tile_states | 38 |
| titles | 15 |
| town_cells | 0 |
| town_seen | 0 |
| trade_offers | 4 |
| turn_snapshots | 16 |
| turn_summaries | 16 |
| verification_memory | 0 |
| watched_npcs | 0 |
| world_facts | 7 |
| world_maps | 0 |
| world_presets | 8 |
| world_races | 1 |
