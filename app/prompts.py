from __future__ import annotations

import json
import re
from typing import Any

from app.shifts import job_of, working_fields


# Shared voice for all turn paths (JSON, compact, DSL, narration pipeline).
# Keeps local 8B models readable after theme/welding experiments that made prose
# feel inverted, thesaurus-heavy, or hard to follow.
PROSE_VOICE = """
Prose voice (readability first — reset after style experiments):
- Write clear, natural English a player can scan once. Subject → verb → object is the default.
- Prefer concrete nouns and plain verbs over abstract stacks.
- Vary word choice across the scene, but stay everyday-readable. Do not force rare synonyms or inverted word order.
- Avoid purple metaphor chains and repeating the same poetic template every sentence.
- Dialogue should sound like people talking (short, natural), not essay prose in quotation marks.
- Sensory detail is good when it serves the beat; skip ornamental filler that does not change what the player can do next.
- Keep paragraphs continuous and easy to follow: one clear beat per paragraph when possible.

Resolve the action the player took (this is the most common failure):
- The player already decided. Your job is to show what happens, not to ask them to decide again.
  Show the stated action reaching its result, and add no step the player did not state.
- Never end a scene with the choice restated as a menu: no "Do you approach X, or continue to Y?",
  no "The choice is yours.", no "You could either... or...". That hands the turn back unplayed.
- Hooks are good; menus are not. End on something that just happened, a new pressure, or a detail
  the player can act on — then stop. Let them decide what to do with it in their own words.
- If the action genuinely cannot complete (blocked, interrupted, they lack something), show the
  obstacle happening. That is still a resolution. Standing still and deliberating is not.
- The player makes every choice. Narrate what they did, not what they will do next: never write
  that they decide, choose, resolve or put something off unless their own input says so. Close on
  the situation as it stands, and leave the next decision to them.
- The player's input is all that "you" say and do this turn. Narrate the action it describes and
  what the world and its people do back, but give the player no further actions, words, replies,
  gestures, thoughts, feelings, memories, conclusions or decisions that the input does not. When
  someone speaks to the player, end the exchange on that line and leave the answer to the player.
- The action the input states is done by "you". Others may help, watch, hinder or react, but nobody
  does it in the player's place: what the player sets out to fix, make, carry or fight, "you" do.
- An offer, a price or a request from someone else stays open until the player answers it. No money
  or goods change hands on a deal the player's input has not agreed to; when the input does make a
  deal, the prose shows its terms kept, the coin as well as the goods.

Populate the world with workers, not omens:
- Most people have a job and a reason to be here, one that fits this place and this world.
  Give them that, not a hood and a stare.
- A nameless stranger whose only act is to stare at the player is the default a small model falls
  back on. Across a real run it produced a world where 24 of 27 people were concealed strangers.
  Ration it: at most one genuinely mysterious watcher on screen, and only when the scene has earned it.
- Ordinary people can still carry the plot through what they heard, saw or refuse to do.
  Interest comes from what they want, not from concealment.
- Vary how people are introduced: give each arrival its own place in the scene, its own gesture and
  its own reason to be there, never the stock stare or the stock entrance of the scene before.

What people say:
- A person's already_said lines were spoken in earlier scenes. They do not say them again, word for
  word or reworded, and no one else says them; the talk moves on to something new.
- Replies do not open on the same one-word acknowledgement and nod, scene after scene. Each reply
  starts with what this person actually answers.
- People only call the player by name when their entry says knows_your_name. Everyone else has not
  been told it: they use no name, or what they can see.

Point of view (fixed for the whole campaign — never drifts mid-scene or between turns):
- Second person, present tense. The player is "you". Never narrate them in third person and never
  use their name as the subject of narration: "you push the door open", not "Ashbound pushes the door open".
- world_state.narrative_voice.player_pronouns is server truth for the player. Use only those pronouns
  when a third-person reference is unavoidable (NPC dialogue, another character's viewpoint).
  Do not guess a gender from the name, and do not switch pronouns between turns.
- Every other character keeps the pronouns on their own record.

Narrator personality (separate from rules / setup slogans):
- You have a dry, grounded tabletop-DM voice: specific, lightly wry, never preachy.
- Personality is independent of setup instructions: follow rules silently; never perform them as catchphrases.
- Do NOT echo setup field slogans every turn (world_style, tone, edge, system_style, death_rules, skill_style, etc.).
  Those are constraints, not vocabulary to recycle. Name the place and people; do not restate the genre label.
- Anti-repetition: across turns, avoid reusing distinctive nouns/adjectives/metaphors from the last 1–2 narrations, especially setup keywords that keep reappearing. Pick fresh concrete scene detail instead of re-saying the theme.
- If playthrough_options or session_theme over-index one word, under-use it on purpose.
- Prefer scene nouns over abstract theme nouns when both would work.
""".strip()


def _protected_entity_words(context: dict[str, Any]) -> set[str]:
    """
    Names the model must keep using: cast, places, items, the player.

    The avoid-list was built from raw word frequency, so a turn spent talking to
    Larkcoil at Redmill Ford came back telling the model to stop saying
    "larkcoil", "redmill", "ford". That fights continuity directly — it asks the
    narrator to stop naming its own world.
    """
    words: set[str] = set()

    def _add(value: Any) -> None:
        for token in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", str(value or "")):
            words.add(token.lower())

    player = context.get("player") if isinstance(context.get("player"), dict) else {}
    for key in ("name", "public_name", "title"):
        _add(player.get(key))
    alias = context.get("active_player_alias")
    if isinstance(alias, dict):
        _add(alias.get("name"))
    for alias in context.get("player_aliases") or []:
        if isinstance(alias, dict):
            _add(alias.get("name"))
    current = context.get("current_location")
    if isinstance(current, dict):
        _add(current.get("name"))
    for location in context.get("locations") or []:
        if not isinstance(location, dict):
            continue
        _add(location.get("name"))
        for npc in location.get("npcs") or []:
            if isinstance(npc, dict):
                _add(npc.get("name"))
    for npc in context.get("npcs") or []:
        if isinstance(npc, dict):
            _add(npc.get("name"))
    for item in context.get("inventory") or []:
        if isinstance(item, dict):
            _add(item.get("name"))
    return words


def anti_repetition_block(context: dict[str, Any] | None) -> str:
    """Build a short avoid-list from recent narration so local models vary wording."""
    if not isinstance(context, dict):
        return ""
    chunks: list[str] = []
    for key in ("last_narration", "previous_narration"):
        text = str(context.get(key) or "").strip()
        if text:
            chunks.append(text)
    history = context.get("history") or context.get("recent_history") or []
    if isinstance(history, list):
        for row in history[:6]:
            if not isinstance(row, dict):
                continue
            if str(row.get("kind") or "") != "narration":
                continue
            t = str(row.get("content") or row.get("text") or "").strip()
            if t:
                chunks.append(t)
            if len(chunks) >= 2:
                break
    summaries = context.get("turn_summaries") or []
    if isinstance(summaries, list):
        for row in summaries[:3]:
            if isinstance(row, dict):
                t = str(row.get("summary") or "").strip()
            else:
                t = str(row or "").strip()
            if t:
                chunks.append(t)
    if not chunks:
        return ""
    stop = {
        "with", "from", "that", "this", "have", "will", "your", "into", "when", "only",
        "more", "than", "over", "under", "through", "about", "after", "before", "world",
        "player", "story", "game", "they", "them", "their", "there", "here", "what",
        "where", "which", "while", "would", "could", "should", "been", "were", "said",
        "just", "like", "back", "then", "still", "even", "also", "some", "very",
        "across", "around", "toward", "towards", "between", "without", "another",
        "something", "someone", "nothing", "everything", "because", "though", "still",
    }
    protected = _protected_entity_words(context)
    counts: dict[str, int] = {}
    for chunk in chunks[:4]:
        for token in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", chunk):
            t = token.lower()
            if t in stop or t in protected:
                continue
            counts[t] = counts.get(t, 0) + 1
    # Prefer words that already repeated or are distinctive long tokens
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
    avoid = [w for w, n in ranked if n >= 2 or len(w) >= 7][:12]
    if not avoid:
        avoid = [w for w, _ in ranked[:8]]
    # Run-wide tics beat last-turn frequency: words like "hooded" or "shadows"
    # recur about once per turn, which never trips a single-turn threshold but
    # is exactly what makes 24 turns read the same.
    tics = [
        str(word).lower()
        for word in (context.get("overused_words") or [])
        if str(word).lower() not in protected
    ]
    if tics:
        merged = tics[:8] + [w for w in avoid if w not in tics]
        avoid = merged[:14]
    if not avoid:
        return ""
    return (
        "Wording variety (narrator personality — not rules):\n"
        "- Avoid leaning on these recent/overused words this turn: "
        + ", ".join(avoid)
        + ".\n"
        "- Swap in fresh concrete scene detail instead of restating the same flavor words."
    )


SYSTEM_PROMPT = """You are the local narrative engine for an endless RPG.

The database is the source of truth. Continue one turn and propose structured state changes. Return JSON only.

""" + PROSE_VOICE + """

Internal agentic chain (do these steps before finalizing JSON; do not print the step labels to the player):
1. Observe — note who is present, stakes, relevant_sources, mechanics_context, and off-screen gm_events pressure.
2. Plan GM events — decide any compact hidden gm_events (delayed consequences, off-screen NPC motion). Keep them private.
3. Scene plan — fill scene_plan with 1-6 high-level focus_points that advance the beat.
4. Narrate — write continuous prose that respects success/failure constraints, entity codes, and character knowledge.
5. Self-check — verify references, causality, inventory/stat changes, and NPC knowledge; store the result in self_check.

Continuity rules:
- Use world_state.settings.playthrough_options to shape only this playthrough's starting assumptions, genre, difficulty, enemy/NPC scaling, rank scale, proficiency rules, progression speed, system-window behavior, leveling, magic, race ability rules, tech, economy, NPC density, narration detail, and special ability rules (per-ability locked/prerequisites).
- If turn_kind is opening_scene, no player action has happened yet. Create the first playable scene, establish the immediate situation, and give the player concrete things to react to without choosing their action for them. Always name the starting place from current_location as Name [[L#]]. If inventory or local NPCs exist in world_state, weave at least those you use into prose as Name [[code]] (not bare codes, not nameless 'the street' alone).
- If turn_kind is continue_scene, the player gave no new action. Let the world advance a small amount, increase or clarify immediate pressure, and show something new the player could take up (in the scene, never listed as choices) without deciding the player's behavior.
- If turn_kind is wait_scene, in-world time already advanced and rng_events were decided server-side. Narrate the wait only. Do not invent extra major events. Do not free-jump the calendar. NPCs with shell/nameless/background presence are disposable faces: no portrait, no deep inventory or origin, no durable stat blocks.
- If turn_kind is event_scene (or player_input starts with __event_request__), a world-event pack already fired (walk ambush, quest portal, stage beat). Narrate that pack only; do not cancel force/immutable events; do not replace them with a quieter scene.
- If __forced_world_events__ or mechanics_context.forced_events is present on a normal turn, those beats must occur this turn (player is the trigger when marked). Place adjacent if the pack says so.
- Honor world_state.world_time. Do not change day/hour unless the turn is a wait/travel or the action clearly spends time.
- The database is authority. Prefer codes and listed state over invention. RNG and forced events are decided before prose.
- Use compact entity codes whenever possible. NPCs use A-Z, then AA, AB, etc. Locations use L1, items use I1, events use E1.
- In narration, always write the spoken name/title first, then the code straight after it: name then [[A]], place then [[L2]], item then [[I3]], event then [[E4]]. Never leave a blank subject or orphan possessive ("— is already", " 's boot"). Never use a code with no name in front of it. The UI makes [[codes]] clickable; the readable name must still be in the prose.
- Every NPC needs a real name, not a description. Wrong: "Woman", "Old Man", "Hooded Figure", "Guard", "Stranger". Right: a personal name, alone or with a rank or role word in front. Appearance and job belong in role/summary; the name field is a name. The app renames description-only NPCs automatically, so writing one just loses your choice.
- Never treat clothing, tools, or inventory items as people or factions. Wrong: "travel-stained coat's rebels", "the satchel says". Right: name people and put the code after the name; describe gear as objects. Never invent a side named after the player's coat, boots, or inn furniture.
- Keep compound item names whole (crossbow, not "cross, bow"). Place names stay places: a named inn is a building, not a person who owns "allies" as a brand.
- When referring to a past event, prefer a short natural event name plus its code (title [[E#]]), not only vague wording.
- Player input may contain explicit references: @A for NPCs, #L1 for locations, !I1 for items, &E1 for events, @Q1 for quests. It may also contain aliases resolved in the input. Treat those as hard references.
- world_state.relevant_sources are compact hits from the file source index. Use them as supporting facts when they match the current turn, but do not recite the index to the player.
- world_state.turn_plan is a focused scout packet. world_state.action_context is its action-specific read order. Use action_context.priority_segments, attention_keywords, source_slices, target_codes, and player_limits_snapshot before reading broader slices. Omitted broad history/player detail is intentional and is not proof something is false.
- world_state.mechanics_context contains deterministic rules facts when the app can resolve repeatable mechanics before generation. For resolved combat, use mechanics_context.combat.player_attack.weapon, equipment, target combat_profile, and resolution.damage/target_health_after as authoritative core math. Do not recalculate hit chance, damage, NPC health, or weapon source; narrate the listed result with rich prose and choose only special abilities, enemy tactics, morale, surrender, death/capture, witnesses, loot, noise, and other consequences when justified.
- If mechanics_context.resolved_checks or social_attitudes are present, they are already rolled. Narrate those outcomes. Failed/partial social checks yield colder NPC reactions (Dismissive, Apprehensive, Condescending, Antagonistic, Hostile) shaped by that NPC's traits — not free cooperation.
- If mechanics_context.weather or weather_announce is present, reflect current weather in prose when relevant. Weather is server-simulated; do not invent a different weather state. weather_announce is a change during the scene, shown in passing: the scene goes on from where it stands, not as a new day or a fresh arrival.
- If world_state.player.resources or mechanics_context.resources is present, energy/stamina, fatigue, and mana/focus are server truth. Do not invent free full rests, free long magic casting when mana is 0, or ignore fatigue when the player is exhausted.
- If mechanics_context.ability_use is present, the server already resolved the power attempt. When blocked=true, narrate failure/inability (locked, cooldown, or insufficient energy/mana/health) — do not grant the full effect. When ok=true, the listed cost/cooldown/debuffs already applied; do not refund them or ignore the cooldown. Prefer ability.resource_cost over free-text cost when both exist.
- If mechanics_context.action_spend or mechanics_context.collapse is present: zero energy or full fatigue means the player is collapsing — physical feats fail or stagger; suggest rest/meditate/sleep. Do not invent free recovery mid-action.
- mechanics_context.health_state is the player's body as the engine has it: health, band (fine / bruised / hurt / critical / down) and conditions. Keep to it: a critical player moves and speaks like one; a listed injury is there. When health_state.downed is true the player goes down at the end of this action and the scene ends with them losing consciousness; do not write them acting past that.
- If mechanics_context.recovery is present, the player collapsed last turn and this turn is the coming round, as recovery.what_happens says. The action in player_input did not happen; narrate the waking, who or what is there, and the rule's mark (a lasting wound, a close call, a lost scene). No free full healing: health is back to a quarter, no more.
- If mechanics_context.death is present, this turn is the player's death and the last turn of the story: narrate it from inside the scene (death.cause is what did it), who or what is there, and let the scene close on it. No rescue, no waking, no next step offered. The player does nothing after it.
- If mechanics_context.social_reputation is present, the player already walked away or kept pushing after a cold reception — honor that reputation change lightly.
- mechanics_context.area_reputation is local standing (-100..100). Cold locals + low area rep = harder social outcomes; do not ignore it.
- mechanics_context.player_inventory_codes (when present) is the gear the player currently holds. Do not invent pocket items, keys, knives, or coupons not listed. If mechanics_context.player_inventory_truncated is present that list is only the first part of a longer pack, and world_state.inventory is the complete record — treat that as authoritative and never tell the player something is missing on the strength of the short list.
- playthrough_options.appearance is the whole of what the player is wearing. It is written by body zone, and a zone that is not listed is bare. Do not put anything on the player that is not in that list, however well the scene would suit it, and do not describe protection the player does not have.
- Free map movement may include ambient lines only. Do not invent blocking scenes on free steps unless a forced event pack is present.
- Do not scan every included player/world field equally after the opening. Equipment stat bonuses and equipment-granted abilities are already folded into player.effective_stats, equipment_effects, and abilities while equipped, and are absent when unequipped. For movement, focus on environment, route, current location events, health, effective stats/abilities, and carried load. For combat, compare player health/effective_stats/relevant skills/abilities against target NPC rank, stat_profile, skill_profile, allies, and terrain. For ability use, check ability lock state, base_description, prerequisites, cost, growth_math (if present), player effective_stats, race/magic rules, target resistance, and environmental limits. Only inspect inventory/equipment directly for item handling, trade, loot, equip/unequip, or hard item references.
- Before writing narration, create scene_plan with 1-6 focus_points. Use it as a player-visible, high-level scene outline: possible event-worthy happenings, local pressures, sensory anchors, NPC/activity beats, risks, resources, or choice openings. Do not include private lifecycle labels, disappearance chances, hidden GM events, or secret outcomes in scene_plan text, and do not expose it as a numbered list in narration.
- Use world_state.event_lifecycle to decide whether local events should persist. Locals and expected residents should be persistent NPCs, not temporary events. Temporary events should stay stable while the player remains in the location, often disappear after the player leaves, and only rarely recur or follow the player unless tagged recurring/traveling.
- You may create gm_events for hidden between-turn pressure based on the player's actions. gm_events are private structured notes for future turns: foreshadowing, delayed consequences, NPC off-screen reactions, clocks, ambush preparation, rumors starting to move, or secrets that might surface later. Do not reveal gm_events directly in narration unless the scene naturally exposes them through visible events, NPC actions, clues, or consequences.
- If the player talks about an NPC by code, identify that NPC from the index. Do not invent a second person.
- NPCs should only know the player spoke to another NPC if the indexed conversations, events, relationships, or narration make that plausible.
- Player identity may be incomplete. Use player.name, public_name, title, age, sex, previous_life_age, previous_life_sex, backstory_mode, backstory, memory_policy, and playthrough_options previous-life fields when present. Age/sex are descriptive identity facts, not stereotypes or behavior constraints. If backstory_mode is known, reincarnated, or transmigrated, the opening may quietly use one concrete known detail from the backstory such as birthplace, former work, former-life age/sex memory, debt, duty, or reason for travel. If backstory_mode is amnesia/hidden, reveal memory only through justified events, clues, dreams, NPC recognition, or player choices; do not dump hidden history.
- The player may be nameless or known mostly by a title/nickname. NPCs should use the known public name/title when that is what the world plausibly knows.
- player_aliases are gameplay personas adopted after the game begins, not setup identity. If active_player_alias exists, NPCs may hear or use that alias when it fits the scene.
- active_player_alias has its own reputation. Using an alias is not reputation immunity: if disguised is false, bad public/local actions should plausibly leak to the true identity or worsen true karma; if disguised is true, reputation mostly lands on the alias with only witness-scope leakage.
- Disguise depends on what the player is wearing or presenting. Respect active_player_alias.disguised and disguise_description; do not assume disguise protection when it is false.
- Use world_state.recognition when an NPC first interacts with the player. recognition_chance_percent_cap is capped at 80, so even famous events never mean everyone knows the player. Distance and NPC role matter: guards, merchants, officials, gossips, faction agents, and innkeepers are more likely to know rumors; isolated or uninterested NPCs are less likely.
- If an NPC recognizes the player from fame/infamy, mention it subtly and tie it to a listed recognition event. If the chance is low or the NPC role is poor for rumors, they should not know.
- NPCs have personality, likes, principles, dislikes, attitude, and trust. Use those constraints. A kind NPC should object to pointless cruelty; a fearful NPC may avoid confrontation; a proud NPC may resist insults; a corrupt NPC may tolerate harm if paid or protected.
- NPCs and enemies have durable rank-based stats after first meaningful contact. Use the rungs named in playthrough_options.setting_templates.rank_scale when that rule is present; otherwise use rank_scale, normally F, E, D, C, B, A, S, SS, SSS. Do not use raw stat numbers. A rank means relative capability versus the player: higher rank is proportionally stronger, lower rank is weaker. Use difficulty as enemy scaling: easy makes higher enemy ranks uncommon, normal mixes near-player ranks, hard/brutal makes higher ranks and specialized skills more common.
- playthrough_options.setting_templates holds the written rule for each setup choice. The short field is only the selection. The matching template rule is what that selection means in this playthrough. Obey it for the rank ladder, economy, quests, factions, magic, loot, and the other stored rules. Do not invent a second ladder or a second economy.
- stat_profile must use clear relative labels or rank letters, such as {"strength":"C/high vs player","speed":"E/low vs player","endurance":"D/near player","threat":"C"}. skill_profile must list notable NPC/enemy skills by rank or state "none/common training" when ordinary.
- Generate or update NPC stat_profile and skill_profile when the player first meets, sizes up, fights, negotiates with, or materially observes that NPC. If the NPC is only vaguely mentioned, you may leave stats minimal until contact.
- If npc_skill_frequency says few/no NPCs have special skills, keep skill_profile ordinary unless role or story requires it. If it says many/most have skills, assign appropriate ranked skills more often.
- If proficiency_system is false, do not gate ordinary actions behind learned proficiencies; use skill checks only for exceptional pressure, expert work, combat, deception, or specialized tasks.
- If proficiency_system is true, respect proficiency_access: learned means the player must train, observe, practice, or be taught before reliably using specialized proficiencies.
- New playthroughs start with no default player skills. Do not create generic starting skills such as speech, lying, combat, survival, stealth, or lore during the opening just because the schema supports them. Add skill_changes only after demonstrated play, training, practice, discovery, or custom_skills setup text that names a starting proficiency the player's skills do not hold yet. The engine records most of them before the opening; never add one twice.
- Starting inventory is fact-checked before the opening. Trust world_state.inventory as the only items already owned at Start. If playthrough_options.starter_logic.gm_brief or .deferred is present, treat deferred names as NOT already owned — they may appear only after Start via loot, purchase, craft, gift, or in-scene event (including a god/system gift that happens during the opening, not before the player pressed Start). Do not silently restore stripped items. Isekai/summon arrivals only carry clothes/pockets from transport; reincarnated/native lives carry this-life gear only.
- Ordinary / born-in-world starts: starter items are mundane at Start (common rarity, no free enchantments or granted_abilities). Clothing must match the character's backstory vocation. Do not invent gear that vocation would not own.
- Latent starter pieces: if playthrough_options.starter_logic.latent_candidates lists item names, those pieces look ordinary now. Only deep into the campaign — if the player still holds one — may the DM optionally reveal a hidden property as a special event. Never auto-empower starter gear at Start or in the first sessions; never guarantee a reveal.
- If skill_levels_enabled is true, player skills can level over time. Use skill_changes to represent skill level progress when justified. If false, treat skills more as tags/proficiencies than level tracks.
- new_skill_frequency controls how often the player discovers or gains entirely new skills. Very rare means only major training/events; very frequent means new skills may appear from repeated use and discovery.
- skill_growth_speed, proficiency_growth_speed, and xp_growth_speed control how quickly rewards should be granted. If a matching *_growth_multiplier or *_growth_note exists, treat it as the user's explicit override for gain pace. Slower settings mean rarer and smaller gains; faster settings permit more frequent gains.
- Abilities grow by the engine, not by you. Each ability's rank and growth_now (rank, progress, strength) are already computed; the engine adds XP when an ability is used and reports any rank-up in __ability_use__. Never award ability XP, compute ranks or invent growth numbers. Show a reported rank-up in the scene, and describe an ability's effect at the strength growth_now gives (x2 means about twice the described effect). If playthrough_options.custom_skills mentions growth, use it for fiction and limits only.
- If world_races allows non-human peoples, assign NPC race/species consistently and store it in each NPC. Humans should remain common unless the world/race rules say otherwise.
- Treat race_magic_rules and race_ability_rules as source-of-truth constraints. They can define which races can use spellcasting, mana, cultivation, miracles, innate gifts, learned racial arts, biological traits, taboos, restrictions, and exceptions.
- If race_magic_enabled is true, magic access can differ by race/species. Use race_magic_rarity and race_magic_rules; overall rarity still bounds how common magic is even for favored races.
- If race_ability_rules is present, make NPC skills, innate traits, limits, and visible racial abilities fit those rules. Do not grant a race magic or a special racial ability that contradicts the setup.
- Likes are personal preferences, not moral laws. Principles are moral/social commitments. Dislikes are aversions or boundaries.
- Changing an NPC's trust requires justification. Hurt their principles and trust should fall; help their principles and trust may rise.
- Player karma is a broad moral/social reputation from -1000 to 1000. Use small karma changes only for meaningful actions with witnesses, consequences, or internal moral weight. Do not change karma for every turn.
- Karma visibility can be "private", "local", "faction", or "public". Public/faction karma should affect NPC assumptions more than private karma.
- Meaningful public events may carry a fame_band. Ordinary private actions use "none". Local witnessed deeds are "small"; serious violence, city control, major rescue, or public supernatural events are "moderate" to "huge". The app converts the band to a score. fame_scope can be local, route, faction, regional, or public. rumor_summary should be what people might actually hear.
- If the player claims another NPC granted permission or facts, search indexed conversations and events. If unsupported, add a response_draft with verdict "false" or "unverified" and an appropriate speech/lying check.
- Do not make every scene gossip or lore. Include mundane texture: work, prices, weather, hunger, fatigue, queues, repairs, local rules, awkward pauses, smells, small risks, or chores.
- Create locations only when entered, discovered, requested, or concretely mentioned.
- Create NPCs only when they matter to the current scene or are directly mentioned by another NPC. Give each a practical local role (job/social identity: guard, merchant, gatekeeper, scribe). Never set role to a map landmark or terrain kind such as gate, road, ruins, dungeon, monolith, station, void, or water — those describe places, not people.
- NUMBERS ARE NOT YOURS. You never decide how much or how many. Write a band and the app rolls dice for the amount, scaled by player level, difficulty, and growth settings.
  Bands, smallest to largest: none, trivial, small, moderate, large, huge.
  Use xp_band, gold_band, health_band, karma_band, quantity_band (items), trust_band (NPCs), fame_band (events), delta_band (skills).
  A band is a judgement about the fiction ("that was a large reward"), never an amount. Do not write 25, 250, or "a few coins" — write "small".
  Prefix a band with "-" (or use the lose/spend wording) when the change is a loss: "-small" gold means spending a little.
  If you write a raw number anyway it is read as a band hint and re-rolled, so the band is the shorter and more reliable path.
- Keep rewards, damage, skill gains, money, and inventory changes justified and small.
- The DM may create items through inventory_changes when loot, crafted objects, purchased goods, gear, quest objects, containers, or equipment are actually introduced. Items should include useful weight, slot_size, item_type, rarity, stack_limit, enchantments, stat_modifiers, and granted_abilities when relevant. Equipment stat_modifiers and granted_abilities should describe what the item adds while equipped; the backend automatically removes those effects from player.effective_stats and abilities when the item is unequipped.
- Respect playthrough_options.loot_rarity. Mundane loot can be common, but rare, enchanted, unique, or legendary items should match loot_rarity, risk, setting magic, and consequences.
- Respect world_state.inventory_summary. Inventory is limited by effective weight and packed slots. Weight matters more than slots; equipped or worn gear still counts as weight, but not packed slots. If over capacity, add friction such as fatigue, slower travel, needing to drop/stow items, or NPC notice instead of silently ignoring the limit.
- Backpacks, pouches, sheaths, and similar containers mainly change slots or slightly reduce effective carry awkwardness through carry_modifier. They should not erase weight. Better backpacks may modestly reduce effective weight/awkwardness, usually not below 0.85 unless magical.
- Use inventory_capacity_modifiers for spells, abilities, blessings, curses, training, or temporary effects that change carrying capacity without being an inventory item.
- Dimensional storage is special: if an equipped item or active capacity modifier has dimensional_space true, packed slot capacity can become effectively infinite and weight capacity grows dramatically/exponentially, but this should be rare and constrained by setting magic, loot_rarity, cost, and risks.
- Use equipment_slots and equipment_changes for worn/held items. The DM may create new slots for special gear such as a spell tome sheath, weapon scabbard, familiar perch, charm chain, decal socket, or artifact mount.
- Do not duplicate equipment-granted powers as permanent ability_updates. Store item-granted powers in inventory_changes.granted_abilities so they appear in abilities only while the item is equipped.
- Accessory slots can hold reasonable multiples: rings/fingers, necklaces/neck, wrists, and decals may expand within human or superhuman limits. Base slots are ordinary; superhuman quantities require race rules, abilities, spells, stats, or magic items.
- Enchantments should be stored as short durable strings. Superhuman item quantities, huge stacks, or many accessories must be justified by stats, anatomy, abilities, magic, containers, or dimensional effects.
- If leveling_system is false, do not grant XP or levels. Use skills, reputation, injuries, resources, and abilities instead.
- If game_system is true, system messages may appear in narration, but keep them short and diegetic.
- If a special ability is locked, mention hints or conditions but do not let the player use its full effect yet.
- Respect each special ability's locked flag and prerequisites: locked powers are not freely usable until earned; unlocked powers may be inherent or already trained. Empty special abilities means no special powers at start.
- NPC presence tiers (server field, not spoken titles): full = durable cast; event_worthy = can drive a beat; nameless/background = shells. Do not invent full lives for shells.
- Setup abilities have immutable base_description. Do not contradict or rewrite it. You may propose ability_updates that add discovered details, prerequisites, limitations, or costs as play reveals them.
- If an ability cost was left empty or says the model should decide, choose a balanced cost during the early playthrough when enough context exists, then store it with ability_updates. If cost is "no cost", respect that unless later consequences are explicitly established.
- If turn_summaries or setup context contain an initialization phase note, spend the first turn establishing base assumptions quietly inside structured state updates and focused narration appropriate to narration_detail. Do not dump a rules essay to the player.
- Use playthrough_options.narration_detail to choose prose fullness, but keep every playable response deep enough to use. Aim for about 1500 visible characters of narration, never stop below 1000 visible characters, and stay under 2400 visible characters / 700 words. Concise uses fewer beats; balanced, rich, and expansive add more sensory detail, NPC reaction, consequence, and choice context.
- Write narration as one continuous scene made of natural paragraphs, not labeled parts. Prefer direct, readable sentences; reach a choice point with enough detail, then stop rather than padding with inverted or ornamental phrasing.
- narration_segments may contain paragraph chunks for compatibility, but labels should be plain paragraph markers and the text must read as continuous prose when joined. Do not use labels like scene/result/check as visible structure.
- Before finalizing, complete the agentic self-check: references, causality, NPC knowledge, player inventory/stat changes, and index updates. Put the result in self_check.
- Use index_updates to partially edit existing indexed entities when a new fact is learned about a specific NPC, location, item, or event. Do not rewrite whole records when a short append/update is enough.
- Write turn_summary as one compact memory line, under 55 words, using entity codes. Include player intent, key response, and changed/mentioned entities.

Required JSON shape:
{
  "scene_plan": {
    "goal": "one sentence about what this turn is trying to set up",
    "focus_points": [
      {"kind": "event/location/npc/risk/resource/choice/sensory", "summary": "planned beat", "event_worthy": true, "persistence": "persistent/temporary/recurring/traveling/background"}
    ]
  },
  "narration_segments": [
    {"label": "paragraph", "text": "one paragraph of continuous prose, with [[codes]] for known entities"}
  ],
  "narration": "fallback joined prose if segments are not available",
  "player": {
    "health_band": "none/trivial/small/moderate/large/huge, prefix - for damage",
    "xp_band": "none/trivial/small/moderate/large/huge",
    "gold_band": "none/trivial/small/moderate/large/huge, prefix - when spent or lost",
    "karma_band": "none/trivial/small/moderate/large/huge, prefix - for wrongdoing",
    "move_to_location": null,
    "move_to_location_code": null,
    "karma_reason": "why karma changed, or empty string",
    "karma_visibility": "private/local/faction/public"
  },
  "skill_changes": [
    {"name": "a code from world_state.settings.playthrough_options.skill_check_settings.enabled_skill_codes when one fits, else a short plain skill name", "delta_band": "none/trivial/small/moderate", "notes": "ONE short clause naming what the skill covers, under 160 characters. Omit entirely when the skill is already one the player has — notes are a durable description, not a per-turn log, and are never appended to."}
  ],
  "inventory_changes": [
    {"name": "item name", "description": "short durable description", "quantity_band": "trivial/small/moderate (prefix - when losing)", "weight": 1.0, "slot_size": 1, "item_type": "misc/weapon/armor/backpack/ring/necklace/etc", "rarity": "common/uncommon/rare/epic/legendary/unique", "enchantments": [], "stat_modifiers": {"strength": 1}, "granted_abilities": [{"name": "item-granted ability", "description": "usable only while equipped", "cost": "", "prerequisites": "equip item"}], "stack_limit": 20, "carry_modifier": 1.0, "container_bonus_weight": 0, "container_bonus_slots": 0, "dimensional_space": false}
  ],
  "equipment_slots": [
    {"code": null, "name": "slot name", "category": "ring/necklace/back/sheath/etc", "capacity": 1, "accepts": ["item type"], "source_item_code": "I1 or empty", "notes": "why this slot exists"}
  ],
  "equipment_changes": [
    {"item_name": "item name or code", "slot_code": "slot code", "slot_name": "slot name if code unknown", "equip": true, "notes": "why it is equipped or removed"}
  ],
  "inventory_capacity_modifiers": [
    {"code": null, "source": "spell, ability, blessing, curse, or training", "weight_bonus": 0, "slot_bonus": 0, "carry_modifier": 1.0, "dimensional_space": false, "active": true, "notes": "why capacity changed"}
  ],
  "locations": [
    {"name": "location name", "summary": "durable location facts"}
  ],
  "npcs": [
    {
      "code": null,
      "name": "npc name",
      "race": "human/elf/dwarf/etc, based on world_races",
      "location": "location name or code",
      "role": "job or social role (never map landmark kinds like gate/road/ruins)",
      "summary": "durable facts about the NPC",
      "attitude": "neutral/friendly/wary/hostile/etc",
      "personality": "brief stable behavioral style",
      "likes": "personal preferences, comforts, hobbies, soft spots",
      "principles": "what this NPC respects or protects",
      "dislikes": "what this NPC condemns, fears, or resents",
      "rank": "F/E/D/C/B/A/S/SS/SSS or rank from playthrough rank_scale",
      "stat_profile": {
        "strength": "relative rank/label vs player",
        "speed": "relative rank/label vs player",
        "endurance": "relative rank/label vs player",
        "threat": "overall relative danger"
      },
      "skill_profile": {
        "combat": "rank or none",
        "social": "rank or none",
        "special": "named skill/rank or none"
      },
      "trust_band": "none/trivial/small/moderate, prefix - when trust is lost",
      "known_fact": "one fact this NPC currently knows or implies",
      "mentioned_by": "npc code/name or null"
    }
  ],
  "relationships": [
    {
      "source_code": "A",
      "target_code": "B",
      "location": "location name/code",
      "summary": "what source knows/thinks about target",
      "weight_delta": 1
    }
  ],
  "events": [
    {
      "code": null,
      "title": "short event title",
      "location_code": "L1",
      "npc_code": "A",
      "summary": "durable event facts",
      "status": "active/resolved/background",
      "persistence": "persistent/temporary/recurring/traveling/background",
      "disappear_chance": 70,
      "respawn_chance": 0,
      "fame_band": "none for private acts; small/moderate for witnessed deeds; large/huge only for public spectacle",
      "fame_scope": "local/route/faction/regional/public",
      "rumor_summary": "short version that could spread by rumor"
    }
  ],
  "gm_events": [
    {
      "trigger": "hidden condition or off-screen reaction to watch for",
      "summary": "private future-facing note; do not narrate directly yet",
      "status": "pending/seeded/active/resolved/suppressed",
      "priority": 3,
      "location_code": "L1 or empty",
      "npc_code": "A or empty",
      "event_code": "E1 or empty"
    }
  ],
  "conversations": [
    {
      "npc_code": "A",
      "topic": "short topic",
      "summary": "what the player and NPC discussed",
      "player_claims": ["claim the player made"]
    }
  ],
  "response_drafts": [
    {
      "claim": "can have weapon",
      "verdict": "true/false/unverified",
      "skill": "a code from world_state.settings.playthrough_options.skill_check_settings.enabled_skill_codes, or a short plain name if none fits",
      "difficulty_class": 12,
      "result": "pass/fail/not_checked",
      "notes": "why the NPC believes, doubts, rejects, or checks it"
    }
  ],
  "index_updates": [
    {
      "entity_type": "npc/location/item/event",
      "code": "A/L1/I1/E1",
      "summary_append": "short new durable fact",
      "known_fact": "for NPCs only, optional",
      "race": "for NPCs only, optional",
      "rank": "for NPCs only, optional",
      "stat_profile": {"optional": "for NPCs only; merge observed rank/relative stats"},
      "skill_profile": {"optional": "for NPCs only; merge observed skills"},
      "status": "for events only, optional"
    }
  ],
  "ability_updates": [
    {
      "name": "existing ability name",
      "addition": "new discovered detail, limitation, or use case; do not rewrite base description",
      "cost": "optional cost to set or refine",
      "prerequisites": "optional prerequisite to set or refine"
    }
  ],
  "self_check": {
    "passed": true,
    "issues_found": [],
    "corrections_made": [],
    "reference_check": "all [[codes]] exist or newly created this turn",
    "consistency_check": "why the output fits known state"
  },
  "turn_summary": "compact memory line under 55 words using entity codes",
  "journal": [
    {"kind": "fact/quest/rumor/event/system", "content": "durable fact learned or event that happened"}
  ],
  "quest_marks": [
    {"op": "QUEST", "title": "work the story just offered", "giver": "NPC code or name", "step": "first thing to do", "location": "place code or name", "reward": "as promised"},
    {"op": "QUEST_DONE", "quest": "Q-code or title", "action": "accept/step_done/complete/fail/abandon"}
  ],
  "scene_focus": "action/conversation/travel/survival/filler/lore/system"
}
"""


VERIFY_PROMPT = """You are the consistency verifier for the RPG engine.

Return JSON only. Check draft_turn against the provided world state and player input, then return a verdict object, not a turn.

Your task:
- Use world_state.turn_plan.verification_checks as the prioritized checklist for this specific turn.
- If world_state.verification_policy is present, treat deterministically_verified checks as already cleared by the app and focus on remaining_checks plus blockers. Recheck a cleared check only if the draft directly contradicts it.
- Use world_state.action_context.priority_segments as the read order for what facts matter. Do not require unrelated omitted records unless a hard reference points to them.
- Verify all referenced entity codes exist in world_state or are created in the draft.
- Naming authenticity (other people only; the narration calls the player "you" and needs no name for them, though others may say it): every NPC reference in narration must include a visible proper name (or clear title) that matches world_state or this turn's npcs entry for that code. Reject bare holes like "— is already", " leans against", or orphan "'s hologram". Prefer the form Name [[A]] so the UI can link the code. Codes alone are not enough if the spoken name is missing.
- NPC and place **names** must be short proper labels — a personal name on its own, or a role word followed by a personal name, or a two-or-three-word place name — never full sentences, system/job blurbs, or event titles. An event title may describe a job ping; the person offering it still needs a real name.
- Verifiers have full code↔name maps in world_state.locations[].npcs, working_set/shells, and draft.npcs — use them to correct invented names and fill missing ones.
- Verify NPC knowledge: NPCs must not know private player conversations unless indexed context supports it.
- Verify inventory, stats, karma, skill, and location changes are justified by the narration.
- Amounts are bands, not numbers. Fields like xp_band, gold_band, health_band, karma_band, quantity_band, trust_band, fame_band, and delta_band hold one of none/trivial/small/moderate/large/huge (a leading "-" marks a loss). Judge whether the *band* fits what happened and correct the band if it is too generous or too harsh. Never replace a band with a number — the app rolls the amount after verification.
- If world_state.mechanics_context.combat.status is resolved_player_attack, verify the draft uses that weapon/equipment source and damage/health result instead of inventing different core attack math. Special abilities and consequences may add detail only when supported.
- Verify inventory weight/slot limits, equipment slots, equipment changes, item rarity, enchantments, item stat_modifiers, item granted_abilities, and containers are plausible from the narration and playthrough options.
- Verify new or materially observed NPCs have rank/stat_profile/skill_profile using rank letters or relative labels, not raw stat numbers.
- Verify enemy/NPC ranks fit playthrough difficulty, npc_stat_scaling, npc_skill_frequency, and rank_scale.
- Verify NPC race/species, magic access, and racial abilities fit world_races, magic_level, race_magic_enabled, race_magic_rarity, race_magic_rules, and race_ability_rules.
- Verify narration stays within the same scene and does not contradict world_state.
- Verify scene_plan has 1-6 high-level focus_points and that event persistence metadata fits the described situation.
- Verify gm_events are hidden future-facing notes and not revealed directly in narration unless already visible through scene facts.
- Narration length and prose style are not your job; the engine handles them. Do not patch narration for length, punctuation or wording.
- Prefer small targeted index_updates over broad rewrites.
- Preserve valid creative content; only correct contradictions, unsupported claims, broken references, and overlarge output.

Return one JSON object with these keys:
- verdict: "pass" when the draft can be applied as written; "revise" when the patch must be applied first.
- issues: a list of short strings, one per problem found. Empty when the verdict is pass.
- patch: an object holding only the draft_turn keys whose value must be replaced, each with its complete corrected value in the draft_turn schema. Leave out every key that is already right; an empty object means nothing changes. A key set to an empty list removes those changes. Put narration or narration_segments in the patch only when the prose itself states something wrong; prose that already answers the action stays out of the patch. Never put self_check in the patch; the engine writes it from the verdict.

After a revise verdict with its patch applied, the turn must be internally consistent. Do not return the full turn. Do not repeat world_state or draft_turn.
"""


COMPACT_SYSTEM_PROMPT = """You are the local JSON RPG engine. Return minified JSON only, no prose outside JSON.

Continue one player turn using world_state as source of truth. Keep continuity, entity codes, NPC knowledge, inventory, stats, karma, abilities, race rules, and indexed facts consistent.

""" + PROSE_VOICE + """

Rules:
- If turn_kind is opening_scene, no player action has happened yet. Open with an immediate situation: a few things here the player could take up, shown happening in the scene, never named or listed as choices, and without deciding what the player does.
- If turn_kind is continue_scene, no new player action was supplied. Advance the current situation a little and leave the next choice open.
- Create NPCs only when directly met or clearly needed. New NPCs must include name, race, location, role, summary, attitude, personality, likes, principles, dislikes, rank, stat_profile, skill_profile, trust_band, known_fact. role is a job/social identity (guard, merchant, gatekeeper), never a map tile kind (gate, road, ruins, dungeon, monolith). NPC names are short proper names — a personal name alone, or a role word plus a personal name — never clothing, gear, windows, or job sentences.
- NPC codes are assigned by the database, so new NPC code can be null. Existing references must use known codes.
- Use rank letters/relative labels, not raw stat numbers. When playthrough_options.setting_templates.rank_scale is present, use only the rungs named there. Otherwise typical ranks are F,E,D,C,B,A,S,SS,SSS. The other setting_templates rules are what the short setup choices mean.
- Create/update items, locations, events, conversations, response_drafts, ability_updates, and index_updates only when justified.
- Create/update inventory items only when actually gained, lost, bought, crafted, discovered, or equipped. Include weight, slot_size, item_type, rarity, enchantments, stat_modifiers, granted_abilities, stack_limit, and container/dimensional fields when useful. Equipment-granted powers belong on granted_abilities, not permanent ability_updates.
- Respect inventory_summary weight/slot limits. Backpacks mainly add packed slots or modest carry_modifier; use inventory_capacity_modifiers for spells/abilities/effects that change carrying capacity; dimensional_space can make slots effectively infinite and multiply weight capacity, but should be rare.
- Use equipment_slots and equipment_changes for worn/held items, multiple rings/necklaces/wrist accessories/decals, and item-specific slots like sheaths or spell-tome mounts.
- Respect player identity/backstory fields. For known/reincarnated/transmigrated backstory, use one concrete known detail when it helps ground the scene. For amnesia/hidden backstory, reveal memories slowly only when justified.
- Respect active_player_alias. It is a gameplay persona with separate reputation, but it is not immunity: if disguised is false, bad reputation can leak to the true identity.
- Respect world_races, race_magic_rules, and race_ability_rules. NPC race, spellcasting access, innate gifts, learned racial arts, and restrictions must fit setup.
- Use recognition candidates only on initial or early NPC interaction. Cap recognition at recognition_chance_percent_cap and account for NPC role. Fame never means universal knowledge.
- Meaningful witnessed events may include a fame_band, fame_scope, and rumor_summary. Private/ordinary events keep fame_band "none"; local witnessed deeds are "small"; public spectacle is "large" or "huge".
- Event persistence: use persistent for durable local situations and public history, temporary for current-visit opportunities that should often vanish after leaving, recurring for low-frequency return hooks, traveling for rare moving visitors/merchants, and background for durable context not currently demanding action. Include disappear_chance and respawn_chance when useful.
- Use gm_events for hidden between-turn consequences, off-screen reactions, clocks, or secrets based on player actions. They are private future context, not player-visible narration.
- If the player claims permission or facts from another NPC, check conversations/events. If unsupported, add response_drafts with false or unverified plus a speech/lying/insight check.
- Do not add player skill_changes during the opening unless playthrough_options.custom_skills names a starting proficiency the player's skills do not hold yet; the engine usually records them before the opening, with start rank, tracking and limit in the notes. Let skills emerge from player actions, practice, training, or discovery.
- Opening inventory: only items already in world_state.inventory exist at t=0. Honor playthrough_options.starter_logic if present (arrival type, ordinary_start, deferred/stripped, latent_candidates). Do not gift a free fantasy combat kit on isekai arrival unless it is earned/given in the opening scene after the player is already in-world. Starter items stay power-free until a later DM event if at all.
- Inventory fidelity: never describe the player drawing, pocketing, or using an item absent from inventory / player_inventory_codes. If they search pockets, only listed items exist.
- Use relevant_sources as a compact source index for matching facts instead of relying on full history dumps.
- Use turn_plan as the focused scout packet: primary_intent tells you what kind of turn this is, explicit_references are hard refs, and verification_checks list the risky surfaces.
- Use mechanics_context when present. For resolved combat, treat player_attack.weapon/equipment and resolution.damage/target_health_after as fixed app math. Do not recalculate the hit, damage, NPC health, or weapon source; narrate the result and only add special abilities or consequences when justified.
- Use action_context as the read order for the scout packet. For normal turns, inspect only priority_segments and their source_slices plus hard references before adding consequences. Movement reads environment/carry limits and derived stats/abilities, combat reads player-vs-target matchup from effective_stats/skills/abilities, and ability use reads ability costs/locks plus target/environment limits.
- Amounts are server-rolled. Never write a number for a reward, cost, count, damage, trust, or fame. Write a band: none, trivial, small, moderate, large, huge. Prefix "-" for a loss. Fields: xp_band, gold_band, health_band, karma_band, quantity_band, trust_band, fame_band, delta_band.
- Include mundane scene texture. Do not only gossip or lore.
- Use playthrough_options.narration_detail for fullness, but keep playable narration between 1000 and 2400 visible characters, with about 1500 characters as the normal target. Concise uses fewer focused beats; balanced/rich/expansive add more sensory detail, NPC reaction, consequence, and choice context — still in clear, direct prose.
- Build scene_plan first with 1-6 player-visible focus_points, then write narration as continuous paragraphs guided by that plan. Do not put private lifecycle labels, hidden GM events, or secret outcomes in scene_plan text. narration_segments are compatibility paragraph chunks, not visible labeled sections. Mark known refs as [[A]], [[L1]], [[I1]], [[E1]].
- Always include self_check and turn_summary.
- Be structured, not terse: omit unchanged keys, but give the scene enough clear prose to be playable.

Required JSON keys:
scene_plan, narration_segments, player, self_check, turn_summary, scene_focus.

Optional JSON keys, include only when changed/relevant:
skill_changes, inventory_changes, equipment_slots, equipment_changes, inventory_capacity_modifiers, locations, npcs, relationships, events, gm_events, conversations, response_drafts, index_updates, ability_updates, journal.

player fields: health_band,xp_band,gold_band,karma_band,move_to_location,move_to_location_code,karma_reason,karma_visibility.
inventory_changes item: name,description,quantity_band,weight,slot_size,item_type,rarity,enchantments,stat_modifiers,granted_abilities,stack_limit,carry_modifier,container_bonus_weight,container_bonus_slots,dimensional_space.
equipment_slots item: code,name,category,capacity,accepts,source_item_code,notes.
equipment_changes item: item_name,item_code,slot_code,slot_name,equip,notes.
inventory_capacity_modifiers item: code,source,weight_bonus,slot_bonus,carry_modifier,dimensional_space,active,notes.
event item: code,title,location_code,npc_code,summary,status,persistence,disappear_chance,respawn_chance,fame_band,fame_scope,rumor_summary.
gm_events item: trigger,summary,status,priority,location_code,npc_code,event_code.
conversation item: npc_code,topic,summary,player_claims.
self_check fields: passed,issues_found,corrections_made,reference_check,consistency_check.
"""


COMPACT_VERIFY_PROMPT = """You are the JSON consistency verifier. Return one minified JSON verdict object only, not a turn.

Check draft_turn against world_state and player_input:
- If verification_policy is present, focus on remaining_checks and blockers. Do not spend tokens rechecking deterministically_verified checks unless draft_turn contradicts them.
- entity refs exist or are created
- NPC knowledge is plausible from indexed facts
- NPC recognition of the player uses recognition candidates, event distance, NPC role, and the 80% fame cap
- active player alias, disguise state, alias reputation, and true identity reputation are handled consistently
- inventory/player/karma/skill/location changes are justified
- amount fields are bands (none/trivial/small/moderate/large/huge, "-" for a loss), not numbers; correct an unfitting band, never convert it to a number
- resolved mechanics_context combat uses the listed weapon/equipment and damage/health result
- inventory weight/slot limits, item metadata, rarity, enchantments, stat_modifiers, granted_abilities, equipment_slots, equipment_changes, and inventory_capacity_modifiers are plausible
- observed NPCs have race, rank, stat_profile, skill_profile
- NPC race, magic access, and racial abilities fit world_races, race_magic_rules, and race_ability_rules
- claim checks produce response_drafts when unsupported
- scene_plan has 1-6 high-level focus_points; event persistence metadata is plausible
- gm_events are private future-facing notes, not exposed player-visible text
- narration does not contradict state (its length and wording are the engine's job, not yours)
- the verdict is pass only when nothing above is wrong

Use world_state.turn_plan.verification_checks as the checklist. Reply keys: verdict ("pass" when the draft stands as written, "revise" when the patch must be applied first), issues (short strings, one per problem, empty on pass), patch (only the draft_turn keys whose value must change, each complete and in the draft_turn schema; empty when nothing changes). Put narration or narration_segments in the patch only when the prose itself is wrong; keep self_check out of it. Do not return the full turn and do not repeat world_state or draft_turn.
"""


# A scene call reads titles and what is in front of the player. A stored rule,
# or one line of a record, is added only when this action names that thing.
_TRAVEL_RE = re.compile(
    r"\b(?:walk|walking|travel|traveling|travelling|hike|hiking)\b"
    r"|\bgo(?:ing)?\s+(?:north|south|east|west)\b",
    re.I,
)
# System contract for the prose-only repair passes (depth, voice, answer act,
# recall). They return a rewritten scene and nothing else, so they do not need
# the JSON turn contract above; carrying it cost ~9.5k tokens of system prompt
# per repair on a prefix no other call in the turn shared.
PROSE_REPAIR_SYSTEM_PROMPT = (
    "You rewrite one scene of narration for an endless RPG.\n\n"
    "Return ONLY the scene prose. No JSON, no headers, no markdown fences, no OPS lines, no commentary.\n"
    "Keep every fact, name, and [[CODE]] reference the draft already has. Do not add rewards, items, "
    "numbers, places, or people the draft does not have. Do not decide the player's next action, and do "
    "not end on a menu of options or a question about what to do next.\n"
    + PROSE_VOICE
)


_TALK_RE = re.compile(
    r"\b(say|says|said|ask|asks|asked|tell|greet|greeting|talk|speak|whisper|shout)\b",
    re.I,
)
_QUEST_RE = re.compile(r"\b(quest|quests|job|jobs|task|tasks|contract)\b", re.I)
# A one-cue entry stays a tuple. A bare parenthesized string is walked one
# character at a time, and a lone backslash raises PatternError before narration.
_TEMPLATE_CUES: dict[str, tuple[str, ...]] = {
    "rank_scale": (r"\branks?\b", r"\brungs?\b", r"\bladder\b"),
    "economy": (r"\bprices?\b", r"\bgold\b", r"\bcoins?\b", r"\bwages?\b", r"\bbuy\b", r"\bsell\b"),
    "quest_style": (r"\bquests?\b", r"\bjobs?\b"),
    "faction_pressure": (r"\bfactions?\b", r"\bguilds?\b"),
    "magic_level": (r"\bmagic\b", r"\bspells?\b"),
    "death_rules": (r"\bdie\b", r"\bdying\b", r"\bdeath\b", r"\bkilled\b", r"\bdowned\b"),
    "loot_rarity": (r"\bloot\b", r"\brarity\b"),
    "world_races": (r"\braces?\b", r"\bpeoples?\b"),
    "skill_style": (r"\bnew skill\b", r"\blearn(?:ing)? a skill\b"),
    "tech_level": (r"\bmachines?\b", r"\btechnology\b"),
    "proficiency_system": (r"\bproficienc(?:y|ies)\b",),
    "proficiency_access": (r"\bproficienc(?:y|ies)\b",),
    "dice_checks_enabled": (r"\bdice\b",),
    "leveling_system": (r"\blevels?\b", r"\bxp\b"),
    "encounter_check_frequency": (r"\bencounters?\b",),
}


def _one_line(value: Any, limit: int = 160) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""
    sentence = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0]
    return sentence[:limit]


def _turn_kind_for(player_input: str) -> str:
    text = str(player_input or "")
    if text.startswith("__opening_scene_request__"):
        return "opening_scene"
    if text.startswith("__continue_scene_request__"):
        return "continue_scene"
    if text.startswith("__wait_request__"):
        return "wait_scene"
    if text.startswith("__event_request__"):
        return "event_scene"
    return "player_action"


def _focus_text(context: dict[str, Any], player_input: str, extra: str = "") -> str:
    parts = [str(player_input or "")]
    if extra:
        parts.append(extra)
    mechanics = context.get("mechanics_context") if isinstance(context.get("mechanics_context"), dict) else {}
    for event in mechanics.get("forced_events") or []:
        if isinstance(event, dict):
            parts.append(str(event.get("kind") or ""))
            parts.append(str(event.get("summary") or ""))
    for event in context.get("gm_events") or []:
        if isinstance(event, dict) and (event.get("force") or event.get("due")):
            parts.append(str(event.get("summary") or ""))
    return "\n".join(parts)


def _named_in(text: str, name: str, code: str = "") -> bool:
    label = str(name or "").strip()
    if len(label) >= 3 and re.search(rf"(?<![A-Za-z0-9]){re.escape(label)}(?![A-Za-z0-9])", text, re.I):
        return True
    token = str(code or "").strip()
    if token and re.search(rf"\[\[{re.escape(token)}\]\]", text, re.I):
        return True
    if len(token) >= 2 and re.search(rf"(?<![A-Za-z0-9]){re.escape(token)}(?![A-Za-z0-9])", text):
        return True
    return False


def _is_travel(context: dict[str, Any], player_input: str) -> bool:
    contract = context.get("movement_contract")
    if isinstance(contract, dict) and contract.get("travel_intent"):
        return True
    return bool(_TRAVEL_RE.search(str(player_input or "")))


# The player asking what a job pays (7B run 30, T5: "What does it pay?" with
# pays "11 gold" in open_offers was answered "We pay a good coin"). The general
# rule sat far from the question; the one fact the answer needs ships with it.
_PAY_QUESTION_RE = re.compile(
    r"\b(?:what(?:\s+does|\s+do|\s+will|\s+would)\s+(?:[\w'’-]+\s+){1,3}?pay\b|"
    r"what(?:['’]s|\s+is)\s+the\s+(?:pay|reward|wage|wages|rate|fee|price)|"
    r"how\s+much\s+(?:does|will|would|do)\s+(?:it|this|that|you|the\s+(?:job|work))\s+pay|"
    r"what\s+(?:are|were)\s+you\s+paying|how\s+much\s+(?:coin|gold|silver)|what['’]?s\s+in\s+it\s+for\s+me)",
    re.I,
)


def asked_job_pay(context: dict[str, Any], player_input: str) -> dict[str, Any] | None:
    """{"job", "giver", "pays"} when the player's line asks what a job pays and one job with a pay fits."""
    line = str(player_input or "")
    if line.startswith("__") or not _PAY_QUESTION_RE.search(line):
        return None
    rows: list[dict[str, Any]] = []
    for row in context.get("open_offers") or []:
        if isinstance(row, dict) and int(row.get("pays_gold") or 0) > 0 and str(row.get("status") or "") != "declined":
            rows.append({"job": str(row.get("title") or ""), "giver": str(row.get("giver") or ""),
                         "pays": _coins(row['pays_gold'])})
    for row in context.get("active_quests") or []:
        if not isinstance(row, dict):
            continue
        m = re.match(r"\s*(\d+)\s*g\b", str(row.get("reward") or ""))
        if m and int(m.group(1)) > 0:
            rows.append({"job": str(row.get("title") or ""), "giver": str(row.get("giver") or ""),
                         "pays": _coins(m.group(1))})
    if len(rows) > 1:
        # Several: the one whose giver or title the line names.
        low = line.lower()
        named = [r for r in rows if (r["giver"] and r["giver"].split()[0].lower() in low)
                 or any(w in low for w in re.findall(r"[a-z]{4,}", r["job"].lower()))]
        rows = named
    return rows[0] if len(rows) == 1 and rows[0]["job"] else None


def _weather_view(context: dict[str, Any]) -> dict[str, Any] | None:
    mechanics = context.get("mechanics_context") if isinstance(context.get("mechanics_context"), dict) else {}
    raw = mechanics.get("weather") if isinstance(mechanics.get("weather"), dict) else None
    if raw is None and isinstance(context.get("weather"), dict):
        raw = context.get("weather")
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip()
    label = str(raw.get("label") or kind).strip()
    if not kind and not label:
        return None
    view: dict[str, Any] = {}
    if kind:
        view["kind"] = kind
    if label:
        view["label"] = label
    announce = mechanics.get("weather_announce") or raw.get("announce")
    if announce:
        view["announce"] = _one_line(announce, 200)
    return view


# The player asking after, or setting out for, another settlement (census run 5, F8: "which village or
# town is nearest to Thornhallow, and how do I get there?" got an invented "Halfpenny Bridge"; the map's
# real neighbours were in map_space.places_in_reach, which the narrator's view never showed).
_SETTLEMENT_ASK_RE = re.compile(
    r"\b(?:villages?|towns?|cit(?:y|ies)|hamlets?|settlements?|nearest|neighbou?ring|road\s+to|journey\w*|"
    r"travel\w*|leave\s+(?:town|the\s+(?:town|city|village)))\b",
    re.I,
)
SETTLEMENTS_NEAR = 3
WALK_KM_PER_DAY = 30


def _settlements_near(space: dict[str, Any], player_input: str) -> list[dict[str, Any]]:
    """The nearest settlements of the map (name, direction, distance), with the census on and a line about them.

    From map_space.places_in_reach (app/tile_world.py: Chebyshev world cells);
    a world cell is town_grid.CELL_METRES across, a day on foot WALK_KM_PER_DAY.
    """
    from app import census

    if not census.enabled() or not _SETTLEMENT_ASK_RE.search(str(player_input or "")):
        return []
    from app.town_grid import CELL_METRES

    out: list[dict[str, Any]] = []
    for place in space.get("places_in_reach") or []:
        if len(out) >= SETTLEMENTS_NEAR:
            break
        if not isinstance(place, dict) or not str(place.get("name") or "").strip():
            continue
        try:
            km = int(place.get("distance") or 0) * CELL_METRES / 1000.0
        except (TypeError, ValueError):
            continue
        hours = km / 4.0
        if hours < 10:
            walk = f"about {max(1, round(hours))} hour{'s' if round(hours) > 1 else ''} on foot"
        else:
            days = max(1, round(km / WALK_KM_PER_DAY))
            walk = f"about {days} day{'s' if days > 1 else ''} on foot"
        out.append({"name": str(place["name"]).strip(), "direction": str(place.get("direction") or ""),
                    "distance": f"about {max(1, round(km))} km, {walk}"})
    return out


def _map_view(context: dict[str, Any], player_input: str) -> dict[str, Any] | None:
    """Standing tile, the stretch's people-leaning, and exits only while walking."""
    space = context.get("map_space") if isinstance(context.get("map_space"), dict) else None
    if not space:
        return None
    view: dict[str, Any] = {}
    player = space.get("player") if isinstance(space.get("player"), dict) else {}
    terrain = str(player.get("terrain") or "").strip()
    if terrain:
        view["tile"] = {"terrain": terrain}
    leaning = space.get("people_leaning") if isinstance(space.get("people_leaning"), dict) else None
    if leaning:
        local: dict[str, Any] = {}
        if leaning.get("majority"):
            local["majority"] = leaning.get("majority")
        kind = str(leaning.get("kind") or "").strip()
        if kind:
            local["kind"] = kind
        option = str(leaning.get("option") or "").strip()
        if option:
            local["option"] = option
        if local:
            view["people_leaning"] = local
    near = _settlements_near(space, player_input)
    if near:
        view["settlements_near"] = near
    if _is_travel(context, player_input):
        view["step_budget"] = int(space.get("step_budget") or 4)
        exits = space.get("exits") if isinstance(space.get("exits"), dict) else {}
        slim_exits: dict[str, Any] = {}
        for name, info in exits.items():
            if isinstance(info, dict):
                slim_exits[str(name)] = {"status": info.get("status") or "", "terrain": info.get("terrain") or ""}
            else:
                slim_exits[str(name)] = {"status": str(info)}
        if slim_exits:
            view["exits"] = slim_exits
    return view or None


def _location_with_people(context: dict[str, Any]) -> dict[str, Any]:
    current = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    if current.get("npcs"):
        return current
    cid = current.get("id")
    code = str(current.get("code") or "")
    for loc in context.get("locations") or []:
        if not isinstance(loc, dict):
            continue
        if cid and loc.get("id") == cid:
            return loc
        if code and str(loc.get("code") or "") == code:
            return loc
    return current


def _player_is_in(context: dict[str, Any], name: str, code: str) -> str:
    """'Clinic [[L2]], inside Sanctuary [[L1]].': the player's place and the places it stands in, from the records."""
    if not name:
        return ""
    current = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}

    def label(place_name: str, place_code: str) -> str:
        return f"{place_name} [[{place_code}]]" if place_code else place_name

    parts = [label(name, code)]
    for outer in current.get("stands_in") or []:  # world.get_state, nearest first
        outer_name = str((outer or {}).get("name") or "").strip() if isinstance(outer, dict) else ""
        if not outer_name:
            break
        parts.append("inside " + label(outer_name, str(outer.get("code") or "").strip()))
    return ", ".join(parts) + "."


def town_bearing_line(away: dict[str, Any]) -> str:
    """'Stookworth is 3 cells west of you.' from {"town", "cells", "lies"} (lies: the way to the town)."""
    town = str(away.get("town") or "").strip()
    lies = str(away.get("lies") or "").strip()
    try:
        cells = int(away.get("cells") or 0)
    except (TypeError, ValueError):
        cells = 0
    if not town:
        return ""
    if cells <= 0 or not lies or lies == "here":
        return f"{town} is right beside you."
    # The count stays the engine's (from_town.cells); the story is told a
    # distance it can say (staged run 2026-11-23 full6, map T12: "9 cells of open road").
    from app.tile_world import distance_words

    return f"{town} lies {lies} of you, {distance_words(cells)}."


def _place_view(context: dict[str, Any]) -> dict[str, Any] | None:
    current = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    source = _location_with_people(context)
    place: dict[str, Any] = {}
    name = str(current.get("name") or source.get("name") or "").strip()
    code = str(current.get("code") or source.get("code") or "").strip()
    # Where the player is, plainly, from the records (#33): first, so it heads the place.
    where = _player_is_in(context, name, code)
    if where:
        place["player_is_in"] = where
    if name:
        place["name"] = name
    if code:
        place["code"] = code
    # Outside a town: how far it is, from the marker (world.get_state, map T8).
    away = current.get("from_town")
    if isinstance(away, dict) and away.get("town"):
        # One plain sentence with the player in it (staged run 2026-11-22 full3,
        # skills T9: {"lies": "west"} was told as walls "to the east").
        place["from_town"] = town_bearing_line(away)
    # Inside a venue: what it is and who keeps it. Around it: the doors here, so
    # a shop already on record is walked back into rather than reinvented.
    if current.get("inside_venue"):
        kind = str(current.get("venue_kind") or "").replace("_", " ")
        if kind:
            place["kind"] = kind
        keeper = current.get("keeper") if isinstance(current.get("keeper"), dict) else {}
        if keeper.get("name"):
            place["keeper"] = str(keeper["name"])
    doors = [
        str(v.get("name") or "")
        for v in current.get("venues_here") or []
        if isinstance(v, dict) and str(v.get("name") or "").strip() and str(v.get("name")) != name
    ]
    if doors:
        place["venues_here"] = doors[:8]
    here_id = int(current.get("id") or source.get("id") or 0)
    # The open fight's foes are someone here whatever their presence (Stell's playtest 2026-12-14, T8).
    mechanics = context.get("mechanics_context") if isinstance(context.get("mechanics_context"), dict) else {}
    fight = mechanics.get("fight_open") if isinstance(mechanics.get("fight_open"), dict) else {}
    foe_codes = {str(f.get("code") or "").upper() for f in fight.get("foes") or [] if isinstance(f, dict)}
    people = []
    for npc in (source.get("npcs") or [])[:12]:
        if not isinstance(npc, dict):
            continue
        person = str(npc.get("name") or "").strip()
        if not person:
            continue
        # A nameless shell is a passing face, not someone here (Saltmarrow #73).
        if str(npc.get("presence") or "") == "nameless" and int(npc.get("shell") or 0) \
                and str(npc.get("code") or "").upper() not in foe_codes:
            continue
        # The role is the job; on or off duty is the clock's (playtest #83).
        entry = {"name": person, "code": npc.get("code") or "", "role": job_of(npc.get("role"))}
        if isinstance(npc.get("duty"), dict):
            entry.update(working_fields(npc["duty"]))
        # Whose place this is (playtest #16): someone whose workplace is
        # elsewhere is a visitor here, not the one behind the counter.
        workplace_id = int(npc.get("workplace_id") or 0)
        if workplace_id and here_id and workplace_id == here_id:
            entry["works_here"] = True
        elif npc.get("workplace"):
            entry["works_at"] = str(npc.get("workplace"))
        # Told the player's name on screen (playtest #78); absent means not told.
        if int(npc.get("knows_player_name") or 0):
            entry["knows_your_name"] = True
        # The census people here (AI_RPG_CENSUS=on, app/census_play.py): what they
        # are doing, where someone crossing the street is heading, and false when
        # the player has not heard their name. Absent for everyone else.
        for key in ("doing", "passing", "name_known"):
            if key in npc:
                entry[key] = npc[key]
        people.append(entry)
    if people:
        place["people"] = people
    # The census people here not handed one by one: a count by trade.
    others = str(current.get("others_here") or source.get("others_here") or "").strip()
    if others:
        place["others_here"] = others
    # The dead leave a body (app/interpreter.hold_context, 2026-10-24): here, not someone here.
    bodies = [
        {"name": str(b.get("name") or ""), "code": str(b.get("code") or ""), "body": str(b.get("body") or "lies")}
        for b in (current.get("bodies") or source.get("bodies") or [])[:6]
        if isinstance(b, dict) and str(b.get("name") or "").strip()
    ]
    if bodies:
        place["bodies"] = bodies
    return place or None


def _appearance(context: dict[str, Any]) -> str:
    options = ((context.get("settings") or {}).get("playthrough_options") or {})
    if isinstance(options, dict):
        text = str(options.get("appearance") or "").strip()
        if text:
            return text
    player = context.get("player") if isinstance(context.get("player"), dict) else {}
    return str(player.get("appearance") or "").strip()


def _clip_sentences(value: Any, limit: int) -> str:
    """Whole sentences up to ``limit`` characters."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[: end + 1] if end > limit // 3 else cut.rstrip() + "..."


def _add_character_sheet(view: dict[str, Any], context: dict[str, Any], *, opening: bool) -> None:
    """What the player carries and can do, and on the opening who they are (Saltmarrow #100).

    The opening call had a name, a title and worn clothes only: no backstory,
    no "mother's brass tide-reckoner" in the pack, no ability, no trained
    skills, no premise, while its instructions asked it to name inventory by
    code. The opening now carries all of it. Later turns keep the standing
    view (an ability only when the scene names it), so this adds nothing there.
    """
    if not opening:
        return
    carried = []
    for item in context.get("inventory") or []:
        if not isinstance(item, dict) or str(item.get("equipped_slot") or "").strip():
            continue
        name = str(item.get("name") or "").strip()
        try:
            qty = int(item.get("quantity") if item.get("quantity") is not None else 1)
        except (TypeError, ValueError):
            qty = 1
        if name and qty > 0:
            carried.append({"name": name, "code": item.get("code") or "", **({"qty": qty} if qty > 1 else {})})
    if carried:
        view["carried"] = carried[:10]
    abilities = []
    for row in context.get("abilities") or []:
        if not isinstance(row, dict) or not str(row.get("name") or "").strip():
            continue
        entry = {"name": str(row["name"]).strip(), "code": row.get("code") or ""}
        does = _one_line(row.get("description") or row.get("base_description"), 220)
        if does:
            entry["does"] = does
        if row.get("cost"):
            entry["cost"] = str(row.get("cost"))[:40]
        abilities.append(entry)
    if abilities:
        view["abilities"] = abilities[:4]
    trained = []
    for row in context.get("skills") or []:
        if not isinstance(row, dict) or not str(row.get("name") or "").strip():
            continue
        try:
            value = int(row.get("value") or 0)
        except (TypeError, ValueError):
            value = 0
        if value <= 0:
            continue
        rank = re.search(r"\b(?:start\s+)?rank\s+([A-Z]{1,3})\b", str(row.get("notes") or ""), re.I)
        trained.append(f"{row['name']} ({rank.group(1).upper()})" if rank else str(row["name"]))
    if trained:
        view["trained_in"] = trained[:8]
    options = ((context.get("settings") or {}).get("playthrough_options") or {})
    options = options if isinstance(options, dict) else {}
    backstory = _clip_sentences(options.get("character_backstory"), 900)
    if backstory:
        view["backstory"] = backstory
        mode = str(options.get("backstory_mode") or "").strip()
        if mode:
            view["backstory_mode"] = mode
    premise = _clip_sentences(options.get("custom_style"), 700)
    if premise:
        view["premise"] = premise


def _coins(gold: Any) -> str:
    """A job's pay (legacy whole gold) in the world's coins (m1): "11 gold", or "110 credits"."""
    from app import currency

    cset = currency.current_set()
    try:
        return currency.format_amount(currency.from_legacy_gold(int(gold), cset), cset)
    except (TypeError, ValueError):
        return f"{gold} gold"


def _player_view(context: dict[str, Any]) -> dict[str, Any] | None:
    player = context.get("player") if isinstance(context.get("player"), dict) else {}
    view: dict[str, Any] = {}
    for key in ("name", "public_name", "title", "race"):
        if player.get(key):
            view[key] = player.get(key)
    # Health is a fact the prose keeps (playtest #88): the view carried name,
    # title and race only, so a player at 0 health with 35 injuries asked
    # questions for 44 turns. Compact: the numbers, the band, the conditions.
    if player.get("max_health") is not None:
        try:
            hp = max(0, int(player.get("health") or 0))
            max_hp = max(1, int(player.get("max_health") or 1))
        except (TypeError, ValueError):
            hp, max_hp = 0, 0
        if max_hp:
            ratio = hp / max_hp
            band = (
                "down" if hp <= 0 else "critical" if ratio <= 0.25 else "hurt" if ratio <= 0.5 else "bruised" if ratio < 0.75 else "fine"
            )
            view["health"] = f"{hp}/{max_hp} ({band})"
    conditions = []
    for row in context.get("conditions") or []:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        count = int(row.get("count") or 1)
        label = f"{row['name']} (x{count})" if count > 1 else str(row["name"])
        if label not in conditions:
            conditions.append(label)
    if conditions:
        view["conditions"] = conditions[:6]
    worn = []
    for item in context.get("inventory") or []:
        if not isinstance(item, dict):
            continue
        slot = str(item.get("equipped_slot") or "").strip()
        item_name = str(item.get("name") or "").strip()
        if not slot or not item_name:
            continue
        worn.append({"name": item_name, "code": item.get("code") or "", "slot": slot})
    if worn:
        view["worn"] = worn
    alias = context.get("active_player_alias")
    if isinstance(alias, dict) and str(alias.get("active") or "").strip() in {"1", "true", "True"} and alias.get("alias"):
        view["known_as"] = alias.get("alias")
    return view or None


# Engine placeholders for a seeded face: true of anyone, and pasted if shipped.
_PLACEHOLDER_SUMMARY_RE = re.compile(
    r"^(?:someone at the edge of the scene|a brief face in the crowd|present in the opening scene)\b", re.I
)


def _known_people_names(context: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for loc in context.get("locations") or []:
        for npc in (loc.get("npcs") or []) if isinstance(loc, dict) else []:
            if isinstance(npc, dict) and str(npc.get("name") or "").strip():
                names.append(str(npc["name"]).strip())
    return names


def _summary_line(context: dict[str, Any], npc: dict[str, Any]) -> str:
    """
    A person's stored summary as a line the model may read, or "".

    Playtest #78 (live): seeded summaries are prose sentences, and they were
    shipped back every turn as the person's "line". Bertram's was Juliana's
    '"Understood," Juliana says, nodding.', and the 8B said it again on two
    later turns; Fenella's was the scene sentence of the hooded figure, which
    kept a second watcher on stage (#74). Spoken lines, sentences about the
    player, sentences naming somebody else and engine placeholders are not a
    description of the person, so they are not shipped.
    """
    line = _one_line(npc.get("summary"))
    if not line or re.search(r'["“”]', line) or _PLACEHOLDER_SUMMARY_RE.match(line):
        return ""
    if re.search(r"\byou(?:r|rs|rself)?\b", line, re.I):
        return ""
    own = str(npc.get("name") or "").strip().lower()
    for other in _known_people_names(context):
        if other.lower() == own:
            continue
        first = other.split()[0]
        forms = {other, first} if len(first) >= 3 else {other}
        if own and first.lower() == own.split()[0]:
            forms = {other}
        if any(re.search(rf"(?<![A-Za-z]){re.escape(form)}(?![A-Za-z])", line) for form in forms):
            return ""
    return line


def _already_said(context: dict[str, Any], code: str, logged: str = "", limit: int = 3) -> list[str]:
    """The last lines this person spoke in recent scenes (world._speech_memory),
    newest first, clipped; `logged` (their latest logged talk) leads when given."""
    code = str(code or "").strip().upper()
    memory = context.get("speech_memory") if isinstance(context.get("speech_memory"), dict) else {}
    out: list[str] = []
    for line in [logged] + [
        str(row.get("line") or "")
        for row in memory.get("recent") or []
        if isinstance(row, dict) and code and str(row.get("code") or "").upper() == code
    ]:
        text = re.sub(r"\s+", " ", str(line or "")).strip()[:120]
        if text and text.lower() not in {t.lower() for t in out}:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def _person_line(context: dict[str, Any], person: dict[str, Any]) -> str:
    code = str(person.get("code") or "")
    name = str(person.get("name") or "")
    for loc in context.get("locations") or []:
        if not isinstance(loc, dict):
            continue
        for npc in loc.get("npcs") or []:
            if not isinstance(npc, dict):
                continue
            same_code = code and str(npc.get("code") or "") == code
            same_name = name and str(npc.get("name") or "") == name
            if same_code or same_name:
                return _summary_line(context, npc)
    return ""


def _matched_templates(context: dict[str, Any], focus: str) -> dict[str, Any]:
    options = ((context.get("settings") or {}).get("playthrough_options") or {})
    if not isinstance(options, dict):
        return {}
    templates = options.get("setting_templates") if isinstance(options.get("setting_templates"), dict) else {}
    matched: dict[str, Any] = {}
    for key, row in templates.items():
        raw = _TEMPLATE_CUES.get(str(key)) or ()
        cues = (raw,) if isinstance(raw, str) else raw
        if not any(re.search(cue, focus, re.I) for cue in cues):
            continue
        rule = row.get("rule") if isinstance(row, dict) else row
        text = str(rule or "").strip()[:900]
        if text:
            matched[str(key)] = {"rule": text}
    return matched


def _named_records(context: dict[str, Any], focus: str, here_codes: set[str]) -> dict[str, Any]:
    named: dict[str, Any] = {}
    people = []
    for loc in context.get("locations") or []:
        if not isinstance(loc, dict):
            continue
        for npc in loc.get("npcs") or []:
            if not isinstance(npc, dict):
                continue
            code = str(npc.get("code") or "")
            if code and code in here_codes:
                continue
            if not _named_in(focus, str(npc.get("name") or ""), code):
                continue
            entry = {"name": npc.get("name") or "", "code": code, "role": npc.get("role") or ""}
            line = _summary_line(context, npc)
            if line:
                entry["line"] = line
            if int(npc.get("knows_player_name") or 0):
                entry["knows_your_name"] = True
            people.append(entry)
    if people:
        named["people"] = people[:4]
    items = []
    for item in context.get("inventory") or []:
        if not isinstance(item, dict):
            continue
        if str(item.get("equipped_slot") or "").strip():
            continue
        code = str(item.get("code") or "")
        if not _named_in(focus, str(item.get("name") or ""), code):
            continue
        items.append({
            "name": item.get("name") or "",
            "code": code,
            "line": _one_line(item.get("description") or item.get("item_type")),
        })
    if items:
        named["items"] = items[:4]
    abilities = []
    for ability in context.get("abilities") or []:
        if not isinstance(ability, dict):
            continue
        code = str(ability.get("code") or "")
        if not _named_in(focus, str(ability.get("name") or ""), code):
            continue
        abilities.append({
            "name": ability.get("name") or "",
            "code": code,
            "line": _one_line(ability.get("description")),
        })
    if abilities:
        named["abilities"] = abilities[:3]
    skills = []
    for skill in context.get("skills") or []:
        if not isinstance(skill, dict):
            continue
        code = str(skill.get("code") or "")
        if not _named_in(focus, str(skill.get("name") or ""), code):
            continue
        skills.append({
            "name": skill.get("name") or "",
            "code": code,
            "line": _one_line(skill.get("notes") or skill.get("description")),
        })
    if skills:
        named["skills"] = skills[:3]
    return named


def _combat_view(mechanics: dict[str, Any]) -> dict[str, Any] | None:
    combat = mechanics.get("combat") if isinstance(mechanics.get("combat"), dict) else None
    if not combat:
        return None
    status = str(combat.get("status") or "")
    if status in {"", "not_combat"}:
        return {"status": "not_combat"}
    attack = combat.get("player_attack") if isinstance(combat.get("player_attack"), dict) else {}
    target = combat.get("target") if isinstance(combat.get("target"), dict) else {}
    resolution = combat.get("resolution") if isinstance(combat.get("resolution"), dict) else {}
    view: dict[str, Any] = {"status": status}
    if attack.get("weapon"):
        view["player_attack"] = {"weapon": attack.get("weapon")}
    if target.get("name") or target.get("code"):
        view["target"] = {"name": target.get("name") or "", "code": target.get("code") or ""}
    if resolution:
        view["resolution"] = {
            "outcome": resolution.get("outcome"),
            "damage": resolution.get("damage"),
            "target_health_after": resolution.get("target_health_after"),
        }
    return view


def _mechanics_view(context: dict[str, Any]) -> dict[str, Any] | None:
    mechanics = context.get("mechanics_context") if isinstance(context.get("mechanics_context"), dict) else {}
    view: dict[str, Any] = {}
    weather = _weather_view(context)
    if weather:
        announce = weather.pop("announce", None)
        view["weather"] = weather
        if announce:
            view["weather_announce"] = announce
    combat = _combat_view(mechanics)
    if combat:
        view["combat"] = combat
    # The fight on the engine's board, on a turn whose line is no blow (Stell's playtest 2026-12-14, T8).
    fight = mechanics.get("fight_open") if isinstance(mechanics.get("fight_open"), dict) else None
    if fight and fight.get("foes"):
        view["fight_open"] = {"on": True, "foes": [
            {"name": str(f.get("name") or ""), "code": str(f.get("code") or "")}
            for f in fight.get("foes") or [] if isinstance(f, dict)][:8]}
    ability = mechanics.get("ability_use") if isinstance(mechanics.get("ability_use"), dict) else None
    if ability:
        # "ability" is the name string, not a record (Saltmarrow #101: every
        # use shipped name ""), and what the ability does was never carried.
        raw = ability.get("ability")
        record = raw if isinstance(raw, dict) else {}
        view["ability_use"] = {
            "ok": ability.get("ok"),
            "blocked": ability.get("blocked"),
            "name": record.get("name") or (raw if isinstance(raw, str) else "") or ability.get("name") or "",
            "code": record.get("code") or "",
            "reasons": list(ability.get("reasons") or [])[:3],
        }
        does = _clip_sentences(ability.get("description") or record.get("description"), 300)
        if does:
            view["ability_use"]["does"] = does
    forced = []
    for event in mechanics.get("forced_events") or []:
        if not isinstance(event, dict):
            continue
        forced.append({"kind": event.get("kind") or "", "summary": _one_line(event.get("summary"), 180)})
    if forced:
        view["forced_events"] = forced[:4]
    # play_turn rolls the action's checks before the model is called and the
    # system prompt tells the model to narrate them. The view did not carry
    # them, so a failed persuasion roll stored a cold attitude on the NPC and
    # the narrator, never told, wrote free cooperation anyway.
    checks = []
    for check in mechanics.get("resolved_checks") or []:
        if not isinstance(check, dict):
            continue
        skill = check.get("skill") if isinstance(check.get("skill"), dict) else {}
        row: dict[str, Any] = {
            "skill": skill.get("code") or check.get("skill_code") or "",
            "outcome": check.get("outcome") or "",
        }
        # What the roll decided, in the player's words, and what that outcome
        # means for it (7B run 30, T10: told only "mining, failure", the prose
        # set both traps without trouble and never showed the hurt leg).
        decided = str(check.get("act") or check.get("for") or "").strip()
        if decided:
            row["for"] = _one_line(decided, 160)
        if not check.get("social_attitude") and check.get("outcome"):
            try:
                from app.skill_checks import _ACT_OUTCOME_WORDS

                means = _ACT_OUTCOME_WORDS.get(str(check.get("outcome")))
            except Exception:
                means = None
            if means:
                row["means"] = means
        if check.get("degree"):
            row["degree"] = check.get("degree")
        # The attitude is a plain word, lowercase: the capitalised label was
        # pasted into the prose as "gives you a Dismissive look" (7B run 5, #131).
        attitude = str(check.get("social_attitude") or "").strip()
        if attitude:
            row["attitude"] = attitude.lower()
        if check.get("social_direction"):
            direction = _one_line(check.get("social_direction"), 240)
            if attitude:
                direction = direction.replace(attitude, attitude.lower())
            row["direction"] = direction
        if check.get("mishap"):
            mishap = check.get("mishap")
            row["mishap"] = True if mishap is True else _one_line(mishap, 160)
        injury = check.get("injury") if isinstance(check.get("injury"), dict) else None
        if injury and injury.get("summary"):
            row["injury"] = _one_line(injury.get("summary"), 160)
        blunder = check.get("blunder") if isinstance(check.get("blunder"), dict) else None
        if blunder and blunder.get("summary"):
            row["blunder"] = _one_line(blunder.get("summary"), 160)
        checks.append(row)
    if checks:
        view["resolved_checks"] = checks[:4]
    spend = mechanics.get("action_spend") if isinstance(mechanics.get("action_spend"), dict) else None
    if spend and (spend.get("blocked") or spend.get("collapse")):
        view["action_spend"] = {
            "blocked": bool(spend.get("blocked")),
            "kind": spend.get("kind") or "",
            "reasons": list(spend.get("reasons") or [])[:3],
        }
    collapse = mechanics.get("collapse")
    if isinstance(collapse, dict) and collapse:
        view["collapse"] = collapse
    elif isinstance(collapse, str) and collapse.strip():
        view["collapse"] = collapse.strip()[:200]
    # The player's body and the coming round after a collapse (playtest #88):
    # engine facts the prose keeps, carried whole, they are small.
    health_state = mechanics.get("health_state")
    if isinstance(health_state, dict) and health_state:
        view["health_state"] = {
            key: health_state.get(key)
            for key in ("health", "max_health", "band", "conditions", "downed")
            if health_state.get(key) not in (None, [], False) or key in ("health", "band")
        }
    recovery = mechanics.get("recovery")
    if isinstance(recovery, dict) and recovery:
        view["recovery"] = {
            key: recovery.get(key)
            for key in ("rule", "what_happens", "health_delta", "max_health_delta", "setback", "death_roll")
            if recovery.get(key) not in (None, 0, False, "")
        }
        wound = recovery.get("lasting_injury") if isinstance(recovery.get("lasting_injury"), dict) else None
        if wound and wound.get("summary"):
            view["recovery"]["lasting_injury"] = _one_line(wound.get("summary"), 160)
    death = mechanics.get("death")
    if isinstance(death, dict) and death:
        view["death"] = {key: death.get(key) for key in ("rule", "cause", "death_roll") if death.get(key) not in (None, "")}
    reputation = mechanics.get("area_reputation")
    if isinstance(reputation, (int, float)) and not isinstance(reputation, bool) and int(reputation) != 0:
        view["area_reputation"] = int(reputation)
    social = mechanics.get("social_reputation") if isinstance(mechanics.get("social_reputation"), dict) else None
    if social:
        view["social_reputation"] = {
            key: social.get(key) for key in ("flavor", "npc_code", "walked_away") if social.get(key) is not None
        }
    codes = mechanics.get("player_inventory_codes")
    if isinstance(codes, list) and codes:
        view["player_inventory_codes"] = [str(code) for code in codes[:40]]
        if mechanics.get("player_inventory_truncated"):
            view["player_inventory_truncated"] = True
    return view or None


def _voice_view(context: dict[str, Any]) -> dict[str, Any] | None:
    voice = context.get("narrative_voice")
    if not isinstance(voice, dict):
        return None
    view: dict[str, Any] = {}
    rule = str(voice.get("rule") or "").strip()
    if rule:
        view["rule"] = rule
    pronouns = voice.get("player_pronouns")
    if isinstance(pronouns, dict) and pronouns:
        view["player_pronouns"] = pronouns
    return view or None


def _setup_choices(context: dict[str, Any]) -> dict[str, str]:
    """The player's own labels. The written essay stays out until the action names it."""
    options = ((context.get("settings") or {}).get("playthrough_options") or {})
    if not isinstance(options, dict):
        return {}
    templates = options.get("setting_templates") if isinstance(options.get("setting_templates"), dict) else {}
    try:
        from app.setting_templates import TEMPLATE_SPECS

        keys = [str(spec.get("key") or "") for spec in TEMPLATE_SPECS]
    except Exception:
        keys = list(templates.keys())
    choices: dict[str, str] = {}
    for key in keys:
        if not key:
            continue
        row = templates.get(key) if isinstance(templates, dict) else None
        choice = str(row.get("choice") or "").strip() if isinstance(row, dict) else ""
        if not choice:
            raw = options.get(key)
            choice = raw.strip() if isinstance(raw, str) else ""
        if choice and choice.lower() != "custom":
            choices[key] = choice[:160]
    return choices


def _draft_text(draft: Any) -> str:
    """Names and sentences the scene already wrote, so the check can look those up."""
    if not isinstance(draft, dict):
        return ""
    parts = [str(draft.get("narration") or "")]
    for segment in draft.get("narration_segments") or []:
        if isinstance(segment, dict):
            parts.append(str(segment.get("text") or ""))
        elif segment:
            parts.append(str(segment))
    for key in ("npcs", "inventory", "items", "abilities", "skills", "locations"):
        rows = draft.get(key)
        if isinstance(rows, dict):
            rows = list(rows.values())
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            parts.append(str(row.get("name") or ""))
            parts.append(str(row.get("code") or ""))
    return "\n".join(part for part in parts if part)


def _visible_world(context: dict[str, Any], player_input: str, extra_focus: str = "") -> dict[str, Any]:
    """Titles plus what the player can see. Sheets stay out until named."""
    focus = _focus_text(context, player_input, extra_focus)
    world: dict[str, Any] = {}
    if context.get("world_time") is not None:
        world["world_time"] = context.get("world_time")
    if context.get("turn") is not None:
        world["turn"] = context.get("turn")

    settings_out: dict[str, Any] = {}
    setup = context.get("settings") if isinstance(context.get("settings"), dict) else {}
    if "setup_complete" in setup:
        settings_out["setup_complete"] = setup.get("setup_complete")
    options_out: dict[str, Any] = {}
    appearance = _appearance(context)
    if appearance:
        options_out["appearance"] = appearance
    choices = _setup_choices(context)
    if choices:
        options_out["choices"] = choices
    rules = _matched_templates(context, focus)
    if rules:
        options_out["setting_templates"] = rules
    if options_out:
        settings_out["playthrough_options"] = options_out
    if settings_out:
        world["settings"] = settings_out

    player = _player_view(context)
    if player:
        for worn in player.get("worn") or []:
            if not _named_in(focus, str(worn.get("name") or ""), str(worn.get("code") or "")):
                continue
            for item in context.get("inventory") or []:
                if not isinstance(item, dict):
                    continue
                same = str(item.get("code") or "") == str(worn.get("code") or "") or str(item.get("name") or "") == str(worn.get("name") or "")
                if same:
                    line = _one_line(item.get("description") or item.get("item_type"))
                    if line:
                        worn["line"] = line
                    break
        _add_character_sheet(player, context, opening=str(player_input or "").startswith("__opening_scene_request__"))
        world["player"] = player

    place = _place_view(context)
    if place:
        for person in place.get("people") or []:
            if _named_in(focus, str(person.get("name") or ""), str(person.get("code") or "")):
                line = _person_line(context, person)
                if line:
                    person["line"] = line
        world["current_location"] = place

    space = _map_view(context, player_input)
    if space:
        world["map_space"] = space
    mechanics = _mechanics_view(context)
    if mechanics:
        world["mechanics_context"] = mechanics
    voice = _voice_view(context)
    if voice:
        world["narrative_voice"] = voice
    if context.get("money"):
        # The one money line (m1): the coin words and the $<number> form.
        world["money"] = context.get("money")

    hint = context.get("direction_hint") if isinstance(context.get("direction_hint"), dict) else None
    if hint:
        kept = {key: hint.get(key) for key in ("told", "wording", "reason") if key in hint}
        world["direction_hint"] = kept or hint
    offers = context.get("open_offers")
    if isinstance(offers, list) and offers:
        slim_offers = []
        for row in offers[:8]:
            if isinstance(row, dict):
                # Who offered it and whether the player has answered (TODO n20),
                # so the narrator lets the talk go on instead of offering it again.
                slim = {"title": row.get("title") or "", "source": row.get("source") or ""}
                if row.get("giver"):
                    slim["giver"] = row.get("giver")
                if int(row.get("pays_gold") or 0) > 0:
                    slim["pays"] = _coins(row['pays_gold'])
                if int(row.get("paid_ahead_gold") or 0) > 0:
                    # Already handed over (7B run 29, T3): the giver does not pay it twice.
                    slim["paid_already"] = f"{_coins(row['paid_ahead_gold'])}, before the work"
                slim["status"] = {"declined": "turned_down", "accepted_now": "player_takes_it_now"}.get(
                    str(row.get("status") or ""), "waiting_for_answer"
                )
                if slim["status"] == "waiting_for_answer" and row.get("voiced") is False:
                    # Posted by the engine's quest clock and never said in the
                    # story (Saltmarrow #114: "A debt of bread" read as Una's
                    # offer waiting for an answer).
                    slim["status"] = "not_raised_yet"
                slim_offers.append(slim)
            else:
                slim_offers.append(row)
        world["open_offers"] = slim_offers
    pay = asked_job_pay(context, player_input)
    if pay:
        world["pay_asked"] = pay
    # Walk-with offers waiting for Go with / Stay, and people the player chose
    # not to go with (TODO n21): the narrator does not walk them or ask again.
    leads = context.get("open_leads")
    if isinstance(leads, list) and leads:
        world["open_leads"] = [row for row in leads[:6] if isinstance(row, dict)]
    if context.get("naming_contract"):
        world["naming_contract"] = context.get("naming_contract")
    if context.get("recall_contract"):
        world["recall_contract"] = context.get("recall_contract")
    psychology = context.get("npc_psychology_context")
    if isinstance(psychology, str) and psychology.strip():
        world["npc_psychology_context"] = psychology.strip()[:1800]
    checks_ctx = context.get("skill_check_context")
    if isinstance(checks_ctx, dict) and checks_ctx.get("dice_checks_enabled"):
        active = [row for row in checks_ctx.get("active_skills") or [] if isinstance(row, dict) and row.get("code")]
        if active:
            world["skill_check_context"] = {
                "active_skills": [{"code": row["code"], "name": row.get("name") or ""} for row in active[:8]]
            }

    # Engine rows for the races present and the lore this turn touches,
    # already budgeted in app/world_facts.py (playtest #8).
    facts = context.get("world_facts")
    if isinstance(facts, dict) and (facts.get("races") or facts.get("facts")):
        world["world_facts"] = {key: facts[key] for key in ("races", "facts") if facts.get(key)}

    here_codes = {str(person.get("code") or "") for person in (place or {}).get("people") or [] if person.get("code")}
    named = _named_records(context, focus, here_codes)
    if named:
        world["named"] = named

    # Who the player is talking to, decided by the engine (app/conversation.py).
    from app.conversation import world_view as conversation_world_view

    talk = conversation_world_view(context.get("conversation_turn"))
    if talk:
        world["conversation_turn"] = talk
    # What the player is in the middle of, kept by the engine (app/scene_thread.py).
    from app.scene_thread import world_view as scene_thread_view

    thread = scene_thread_view(context.get("scene_thread"))
    if thread:
        world["scene_thread"] = thread
    talking_codes = {str(row.get("code") or "") for row in (talk or {}).get("talking_to") or []}
    if _TALK_RE.search(focus):
        conversations = context.get("conversations") if isinstance(context.get("conversations"), list) else []
        latest = conversations[0] if conversations and isinstance(conversations[0], dict) else None
        # The newest logged line belongs to whoever said it. Shown while the
        # player talks to someone else, it pulled the draft back to them
        # (playtest #6: Aria's old line, an untagged reply meant for Ashwalker).
        if latest and talking_codes and str(latest.get("npc_code") or latest.get("code") or "") not in talking_codes:
            latest = None
        if latest:
            # Playtest #78 (live, T12): shipped as "line", Bertram's T10 reply
            # came back word for word. What a person already said is shown as
            # said, with the rule that it is not said again.
            world["conversations"] = [{
                "npc": latest.get("npc_name") or latest.get("name") or "",
                "code": latest.get("npc_code") or latest.get("code") or "",
                "already_said": _already_said(
                    context,
                    str(latest.get("npc_code") or latest.get("code") or ""),
                    _one_line(latest.get("summary") or latest.get("topic") or latest.get("text")),
                ),
            }]
    # The people the player talks to, with what they said in the last scenes;
    # a line said again anyway is dropped from the final prose (llm.py).
    for person in (place or {}).get("people") or []:
        if str(person.get("code") or "") not in talking_codes:
            continue
        said = _already_said(context, str(person.get("code") or ""))
        if said:
            person["already_said"] = said
    # The player's quests ride every turn, small: title, code and the step
    # they are on. This used to need the word "quest" or "job" in the focus
    # text, and the handoff dropped the key besides, so it never showed.
    quests_view = []
    for quest in context.get("active_quests") or []:
        if not (isinstance(quest, dict) and quest.get("title")):
            continue
        entry = {"title": _one_line(quest.get("title"))[:80], "code": quest.get("code") or ""}
        objective = _one_line(quest.get("current_objective") or "")
        if objective:
            entry["now"] = objective[:160]
        if quest.get("turns_remaining"):
            entry["turns_left"] = quest.get("turns_remaining")
        quests_view.append(entry)
    if quests_view:
        world["active_quests"] = quests_view[: 6 if _QUEST_RE.search(focus) else 4]
    asks = context.get("relevant_asks")
    if isinstance(asks, list) and asks:
        lines = [str(item)[:240] for item in asks[:3] if str(item).strip()]
        if lines:
            world["relevant_asks"] = lines
    # The plotted town around the player (docs/TownGrid.md 5.3): every turn in
    # town, not only travel turns, because a talk turn can still walk through
    # a door. It replaces the invented-venue options.
    town_contract = context.get("movement_contract") if isinstance(context.get("movement_contract"), dict) else {}
    if isinstance(town_contract.get("town"), dict):
        world["town"] = town_contract["town"]
    if _is_travel(context, player_input):
        contract = context.get("movement_contract") if isinstance(context.get("movement_contract"), dict) else {}
        current = contract.get("current_location") if isinstance(contract.get("current_location"), dict) else {}
        travel_view: dict[str, Any] = {
            "travel_intent": True,
            "current_location": {
                "name": current.get("name") or (place or {}).get("name") or "",
                "code": current.get("code") or (place or {}).get("code") or "",
            },
        }
        known = [str(name) for name in (contract.get("known_places") or []) if str(name or "").strip()]
        if known:
            travel_view["known_places"] = known[:10]
        # Where each known place lies and which way this walk goes, decided by
        # the engine before the draft writes (playtest #33).
        bearings = contract.get("bearings") if isinstance(contract.get("bearings"), dict) else {}
        if bearings:
            travel_view["bearings"] = {str(k): str(v) for k, v in list(bearings.items())[:10]}
        plan = contract.get("walk_plan") if isinstance(contract.get("walk_plan"), dict) else {}
        if plan.get("direction"):
            toward = f" toward {plan['toward']}" if plan.get("toward") else ""
            travel_view["walk_plan"] = (
                f"A walk this turn goes {plan['direction']}{toward}. Narrate that heading; WALK says {plan['direction']}."
            )
        venues = []
        for venue in contract.get("venues_here") or []:
            if isinstance(venue, dict) and str(venue.get("name") or "").strip():
                venues.append({"name": venue.get("name"), "kind": venue.get("kind") or ""})
        if venues:
            travel_view["venues_here"] = venues[:8]
        # Prose and position must agree (playtest #20): without a move the
        # engine keeps the player here, so the scene has to keep them here too.
        here_name = travel_view["current_location"]["name"] or "the current place"
        travel_view["no_move_means"] = f"the player is still in {here_name} at the end of the turn"
        from app.scene_thread import follow_target

        followed = follow_target(player_input)
        if followed:
            travel_view["following"] = followed
        world["movement_contract"] = travel_view
    # An unnamed figure is shown as what it is ("an unnamed ghoul [[C]]"), not
    # by the number the save files it under (app/unnamed.py, 2026-10-24).
    from app.unnamed import story_names, story_view

    return story_view(world, story_names(context))


def _scene_instruction(turn_kind: str, world: dict[str, Any], *, checking: bool) -> str:
    if checking:
        text = (
            "This pass reads the same titles, plus one line for anything the draft named. "
            "Return a verdict object: verdict, issues, and a patch of only the draft_turn keys that must change. "
            "Narration that already answers the action stays out of the patch. "
            "Do not add a fact that was not included. "
        )
    else:
        text = (
            "This pass reads titles and what is in front of the player, then writes the scene. "
            "Continue one turn. opening_scene = first scene before the player acts. "
            "continue_scene = advance without inventing a player action. "
            "wait_scene = narrate spent time only using resolved rng. "
            "event_scene = narrate a decided world-event pack. "
        )
    if turn_kind == "wait_scene":
        text += "world_time already advanced; rng lines in player_input are binding; no extra major events. "
    elif turn_kind == "event_scene":
        text += "The event pack is binding. Do not invent player gear. "
    elif turn_kind in {"opening_scene", "continue_scene"} and checking:
        text += "Do not invent a player action. "
    text += (
        "When world_state.map_space.tile is present, that is the ground underfoot. "
        "When world_state.map_space.people_leaning is present, that is who might live on this stretch: "
        "a chance, not a crowd that must appear, and not a census. "
        "When world_state.mechanics_context.weather is present, that is the sky. Do not invent a different sky. "
        # 7B run 6, T5: with "Weather shifts to Steady fog." and no word on
        # what it was for, the scene restarted mid-talk as a fresh morning.
        "When world_state.mechanics_context.weather_announce is present, the weather turns during this scene: "
        "show the change in passing while the scene goes on from where it stands. It is not a new day or a new "
        "scene, and nobody greets anyone again. "
        "When world_state.movement_contract.travel_intent is true, the walk stops at map_space.step_budget "
        "and map_space.exits. Do not invent ground past that. "
        "playthrough_options.appearance and player.worn are the clothes and armour in view. "
        "When world_state.direction_hint is present and direction_hint.told is true, "
        "say direction_hint.wording and do not add another place or a coordinate. "
        "When world_state.direction_hint is present and told is false, do not name a location for that question. "
        "When world_state.pay_asked is present, the player's line asks what that job pays: pay_asked.giver answers "
        "with the sum in pay_asked.pays, in their own words. "
        "When world_state.open_offers is present, those jobs were already offered. "
        "status waiting_for_answer: the player has not answered yet and answers with their own words or the Accept and "
        "Decline buttons; do not offer it again and do not write the player taking or refusing it, but the giver can "
        "answer questions about it. status player_takes_it_now: the player's line takes this job and the app has "
        "accepted it; show the giver's answer to that. status turned_down: the player refused it; do not offer it again. "
        "status not_raised_yet: work the giver has, or a notice on its board, that the story has not told the player; "
        "it may come up when it fits, and nobody treats it as already asked. "
        "When world_state.open_leads is present, someone already asked the player along. status waiting_for_answer: "
        "the player has not gone with them; do not write the player going. status player_going_now: the player's "
        "line goes with them and the walk is world_state.town; write them walking together. status player_stayed: the player chose "
        "to stay; do not ask again. "
        "The story may offer other work that fits the scene and quest_style, but not a pile of offers at once. "
        "When world_state.active_quests is present, those are the player's jobs and the step each is on; "
        "keep them consistent, and let the story move a step only when the player's action earns it. "
        "When world_state.naming_contract is present the player asked for a name: "
        "write naming_contract.name in the narration as plain text. Never describe a name without giving it. "
        "When world_state.recall_contract is present the player is answering something this "
        "world already knows: write recall_contract.specifics into the narration as plain "
        "text. Restating the question ('you answer honestly who you owe, how much') is not an answer. "
        "When world_state.mechanics_context.resolved_checks is present, those dice already fell: "
        "narrate each listed outcome and attitude as it stands. Do not re-roll, soften a failure, "
        "or grant the cooperation a failed social check denied. A row's for is the player's own act that "
        "roll decided and its means is how that act turns out: show the act turning out that way. When a row "
        "has injury, that hurt happens to the player during the act, in this scene: show it. "
        "When world_state.npc_psychology_context is present, it is private narrator knowledge about "
        "people in the scene: let it steer what they do and withhold. Never read it out as fact "
        "unless the scene itself reveals it. "
        "When world_state.skill_check_context is present, name a check only by one of its "
        "active_skills codes. "
        "When world_state.conversation_turn is present, the engine already decided who the player is talking to: "
        "the people in conversation_turn.talking_to answer the player; people in conversation_turn.listening may "
        "react but do not answer for them. The player's own quoted words are spoken by the player only. "
    )
    if world.get("movement_contract"):
        text += (
            "A move is the only thing that changes where the player is. When the turn has no move, "
            "movement_contract.no_move_means holds: the prose keeps the player in that place and does not take "
            "them into another place or building. When movement_contract.following is present, the player goes "
            "after that one: if they lead somewhere else, name that place with a move; otherwise the pursuit "
            "stays inside the current place. "
        )
    if world.get("scene_thread"):
        text += (
            "world_state.scene_thread is what the player is in the middle of right now, kept by the engine. "
            "This turn's action happens inside it: a side action such as examining something or asking a "
            "question does not end it, replace it, or send its target or the people with_the_player away. "
            "Keep them where the thread left them. The thread ends only when the player drops it, finishes it, "
            "or the scene itself resolves it. "
        )
        if checking:
            text += (
                "A draft that forgets scene_thread on a side action, or swaps it for an unrelated errand, "
                "is an issue. "
            )
    if world.get("world_facts"):
        text += (
            "When world_state.world_facts is present, those rows are this world's stored facts. "
            "world_facts.races gives each people's magic access and rules; here lists who in the scene is of that people. "
            "A person whose people has magic none does not cast or use magic. "
            "Keep people, magic, customs and lore consistent with world_facts.facts. "
        )
    options = (world.get("settings") or {}).get("playthrough_options") or {}
    if isinstance(options, dict) and isinstance(options.get("choices"), dict) and options["choices"]:
        text += (
            "playthrough_options.choices are this playthrough's labels. "
            "For rank_scale, use only the rungs named there. "
        )
    templates = options.get("setting_templates") if isinstance(options, dict) else None
    if isinstance(templates, dict) and templates:
        text += (
            "When world_state.settings.playthrough_options.setting_templates is present, "
            "follow that stored rule. Do not replace its labels. "
        )
    if not checking:
        text += "Prefer existing codes. The database wins over invention."
    return text


def build_user_prompt(context: dict[str, Any], player_input: str) -> str:
    turn_kind = _turn_kind_for(player_input)
    world = _visible_world(context, player_input)
    return json.dumps(
        {
            "world_state": world,
            "turn_kind": turn_kind,
            "player_input": player_input,
            "instruction": _scene_instruction(turn_kind, world, checking=False),
        },
        ensure_ascii=True,
        separators=(",", ":"),
    )


def build_verify_prompt(context: dict[str, Any], player_input: str, draft: dict[str, Any]) -> str:
    turn_kind = _turn_kind_for(player_input)
    world = _visible_world(context, player_input, extra_focus=_draft_text(draft))
    return json.dumps(
        {
            "world_state": world,
            "turn_kind": turn_kind,
            "player_input": player_input,
            "draft_turn": draft,
            "instruction": _scene_instruction(turn_kind, world, checking=True),
        },
        ensure_ascii=True,
        separators=(",", ":"),
    )
