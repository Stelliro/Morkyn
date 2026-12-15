# The Clerk: every item and coin move asks the engine first

Stell (2026-11-03): "we need to think on the side of how a game engine works then give the llm the
ability to make the call to ask the game engine 'does this meet the requirements?' same with trading,
all else needs the same really." Designed from two code maps (2026-11-03, Fable agents) before any
build, as CLAUDE.md asks for #157's cross-reference.

## Why (what the maps found)

- **Nothing reads the player's line for a trade before the draft.** Only the attack ask runs
  pre-draft (`world.py:29737 _attack_check_for_line`). The narrator writes blind; 17 post-draft steps
  in `apply_turn` (world.py:26861-28158) then argue over what it wrote. The 2026-10-25 decision
  "transactions are settled before the draft" was agreed, not built.
- **Three readers that can disagree.** Coin: `_settle_stated_gold` (regex, 25490) and the
  interpreter's yes/no asks (`_read_gold_evidence` 24398, shadow only). Goods: `_remove_shown_gives`
  (18267): `give_taken_from_line` removes an item on the line alone, while coin needs prose evidence;
  `_settle_trade` (25951) reconciles only when the line has a sale verb and a price. So "I give X"
  with no price: the item leaves, nothing is paid; a knife *bought* is taken from the inventory
  (qwen30 T52-55).
- **The narrator is never told a transaction's result.** It sees the purse text, the inventory and
  open offers, writes a result of its own, and the gates cut it after (`inv_rejected`). That is the
  invented "360 bottle cap coins" (T67) and the three prices for one sale (T42-45).
- **`app/trade.py` is finished and unwired** (offers, counter, haggle, `fulfilment_proposal`,
  price ledger; header lines 17-46 list the hooks). `fulfilment_proposal` never checks the purse or
  the held item. No NPC has a purse; `_recipient_not_here` (26002) is the only check on the other side.

## The mechanism

One **form**, one **checker**, one **answer**, for everything that moves. The LLM never moves a
thing; it asks, and the engine says yes or no.

```
player line ──► engine finds candidates by keyword (give/hand/sell/buy/pay/take/use/drop,
                item names the player holds, @codes, $amounts and coin words)
                one yes/no ask per candidate (interpreter.SYSTEM_PROMPT style):
                  "Does the player hand the circuit board to Rosa in this line?"
                      │
                      ▼  request form
                CLERK.check(conn, request) -> verdict        (no model)
                  held?  present?  can_pay?  price or offer on record?  quantity?
                  ok      -> CLERK.apply: purse, inventory, offer -> settled, journal
                  refused -> the reason (a ledger decision string)
                      │
                      ▼
                narrator packet:  done:    "the circuit board to Rosa [[J]], +10 caps"
                                  refused: "Juno has no rope"
                one rule line beside ACT_OUTCOME_RULE: it already happened; show it, do not undo it
                      │
                      ▼
scene written ──► must-show check (attack_line.read's states: shown / contradicted / unshown)
                unshown or contradicted -> attack_line.insert_after with the engine's own line
                scene reader: finds, gifts, prices quoted -> proposals filed as records
                (trade.open_offer; a find as an item offered at the place), applied only when the
                player's next line acts on them, through the same form
```

### The form

```
request = {
  "who":    "player" | "<npc code>",
  "act":    "give" | "take" | "sell" | "buy" | "pay" | "use" | "drop",
  "item":   {"name": str, "code": "I5" | None, "qty": int},      # None for a pure payment
  "other":  "<npc code>" | "<place code>" | None,                  # to / from
  "amount": int | None,            # base units (app.currency), from $N or coin words; never the model's die
  "source": "line" | "scene",      # the player's commit, or something the scene introduced
  "evidence": str,                 # the sentence it came from
}
```

### The checks (pure engine, each a decision string)

| Check | Record it reads | Refusal |
|---|---|---|
| held | `inventory` rows (player); NPC / place holdings (new, below) | `clerk_not_held` |
| present | the other's row is at the player's place, alive | `clerk_not_here` |
| can_pay | `player.purse_units`; the NPC's purse (new) | `clerk_cannot_pay` |
| on_record | `trade_offers` open / countered for this item and other; `price_ledger` | `clerk_no_offer` (a sale with no agreed price is filed as an offer, not applied) |
| quantity | held qty >= asked; a plural with no count is rolled by the engine | `clerk_short` |

`check` never writes. `apply` writes purse and inventory through the existing writers
(`_apply_inventory`, `_apply_player`'s money path), settles the offer (`trade.mark_settled`), and
notes `clerk_applied` with the form. Every refusal is `turn_ledger.note("clerk", <reason>, request=)`.

### New records the checks need

- **NPC purse**: `npcs.purse_units` (nullable). The first time an NPC is asked to pay, the engine
  rolls one from the role's band (seeded, stored), so "the other side has the coin" is a fact.
- **Holdings**: one table `holdings(owner_kind, owner_id, item_name, qty, turn)` for what an NPC
  carries or a shop stocks and what a place has to find; the scene reader files into it (a knife
  on the counter, a valve in the tunnel), the clerk reads from it. Finds are then a `take` from a
  place that holds the thing, not a grant from prose.

### Reading the line: engine first, one yes/no per candidate

The ask is the simplest shape the 8B gets right (interpreter.py's "Read this. ... Answer yes or
no."), one question per candidate; the engine built the candidate from keywords and its own records,
so the model only confirms. Amounts come from `$N` or coin words via `app.currency`; the model never
sizes a sum. Helper: `llm._interpreter_ask` (Ask callable `(phase, prompt, max_tokens) -> str`),
timeout `AI_RPG_CLERK_ASK_TIMEOUT`, asks capped and timed in `report["asks"]`.

### The narrator's side

The packet gets `done` and `refused` beside `act_outcome` (`turn_dsl.py:2406`), each a plain line,
and one rule line in the same place as `ACT_OUTCOME_RULE`. No other prompt text. The `trade_offer`
packet entry (2414) is replaced by this.

### After the draft

- Must-show: for each `done`, `attack_line.read`-style matching; unshown or contradicted ->
  `insert_after` with the engine's line (seeded pool, like `attack_line.line_for`). No rewrite.
- Scene reader: the same keyword candidates over the narration, yes/no asks, producing proposals
  only (`source: scene`): a price quoted -> `trade.open_offer`; a thing offered or lying there ->
  `holdings`; a gift held out -> an offer. Nothing is applied from the scene. The player's next line
  acting on a proposal goes through `check` like any other request.

### Retire, in shadow first

Stage 2 runs the clerk beside today's readers and logs `clerk_shadow` (agree / disagree, both
answers) on the recorded turns of the hermes-waste100 and qwen30-waste100 runs. When it wins, the old
path goes behind it: `_settle_stated_gold`, `_grant_shown_takes`, `_remove_shown_gives`
(`give_taken_from_line` first), `_void_unbought_spend`, `_settle_purse`, `_settle_trade`, the
interpreter's gold shadow. The band roller keeps nothing of money or item counts.

## Later, on the same form

Locks and keys (`use` key on door: held? present?), crafting (held parts -> made thing), equipment
(`use` weapon: held, so `unowned_weapon_dropped` becomes a clerk refusal), quest pay (the parser asks
"did the player report it done in *their* line" before paying: the T11 hypothetical pay), bartering
(goods for goods: two forms settled together, CLAUDE.md m2).

## Built (what differs from the design above)

1. **Stage 1** (app/clerk.py, tests/test_clerk.py): as designed. The NPC purse is rolled from a role band
   (seeded) rather than set by the world; a `take` reads the place's or person's holdings, never the prose.
2. **Stage 2** (app/clerk_read.py): as designed, with `AI_RPG_CLERK=off|shadow|on` (default shadow) in
   place of a playthrough option; a candidate built from a name is dropped when no ask answers, one built
   from a code is kept.
3. **Stage 3** (app/clerk_line.py, app/clerk_scene.py): the must-show line is read by grammar, no ask;
   the scene reader files proposals in shadow and on modes alike (records only); a gift held out is a
   `buy` offer at 0 noted `gift`; a searched find the clerk filed is not also granted from the prose.
4. **Stage 4** (app/clerk.py `answer_offer` / `owe` / `debts_to` / `pay_debt`, app/clerk_read.py
   `offer_answer`, world `_clerk_requests_for_line`, tests/test_clerk_trade.py): trading goes through the
   clerk end to end. Differences: (a) the form has `offer_id`, and a stated sum that meets an open offer for
   the same item and person counts as the price on record whatever the offer's kind (the T40 "five caps for
   the board" and the T42 "five caps is fine, here is the board" are one agreement); (b) a decline or a haggle
   is a record change in shadow mode too (never purse or inventory), and a haggle's counter / refusal /
   withdrawal reaches the narrator as a `done` fact, not a must-show line; (c) debts have a `creditor_name`
   column beside the designed ones: the backstory's debt ("owes them two hundred caps") is filed at setup to
   the name it finds ("Ledger") and bound to a person by the first payment "toward my debt" to someone here
   (`debt_for_payment`); (d) the `trade_offer` packet line is shadow mode's only; (e) `get_state` gets
   `open_trade_offers` and a `clerk` block (debts, holdings here), and the db export lists `purse_units`,
   holdings, debts and offers. Not done: the haggle's relationship event, the `/api/trade` routes, any UI.
5. **Stage 5** (the first live run's F-G, F-F, F-H, docs/showcase/clerk-stage1-findings-2026-11-03.md;
   app/clerk_read.py `shown_line` / `_stray_name` / `_referent`, app/clerk.py `propose_price`, world
   `_clerk_requests_for_line`, tests/test_clerk_stage1_offers.py). (a) The line an ask shows carries the
   roster names in place of codes (`@B` -> `Tomas Lambert`, `!I6` -> `knife`), and a candidate built from a
   code is not asked at all (`report["unasked"]`); a name in the object place that is nobody here builds
   nothing (`clerk_name_unknown`), and a retraction ("no wait") cancels the clause before it. (b) The
   design's step 3 for the player's side: a buy or sell at a stated sum with no price on record files the
   player's offer (`trade.open_offer`, kind = the act, `asking_price` = the ledger's or the reference price,
   `price_basis` player) and the engine answers for the other side with the haggle check
   (`trade.resolve_haggle` on `resolve_check`'s roll; a sale is the mirror, folded about the asking price):
   a sum that meets the asking is taken at the stated sum with no roll; accept applies the form now (on
   mode; shadow checks it, the record goes to accepted); counter and refuse reach the narrator as `done`
   facts ("Keeper 1 [[A]] wants 25 bottle caps for the knife, not 20 bottle caps."), with no form and no
   must-show line, and "Deal." next turn settles the counter through stage 4's `offer_answer`. A low sum
   against a reference price (nobody quoted one) is countered at it, never an insult; a sale above the
   buyer's purse is countered at what they hold, an empty purse is `clerk_cannot_pay`; a buy of a thing the
   other side holds nothing of on record is `clerk_not_held` ("Keeper 1 has no knife to sell"), and
   `clerk_no_offer` is left to a sale or purchase with no sum at all. Noted `clerk_offer_answered`
   (stated, asking, basis, answer, price, the check's outcome and roll). (c) "offer <sum> for it / that"
   is a buy of the thing the line priced earlier, else of a holding of that person (or their only one),
   else an open offer with them; with nothing to bind there is no request, and "offer" never builds a bare
   pay (`pay` needs pay / give / hand over).
6. **Stage 6** (the first live run's F-B and F-C; app/clerk_scene.py `is_junk` / `list_ask_text` / `list_finds`
   / `shown_before` / `shown_ask_text`, world `_clerk_reconcile_take` / `_clerk_last_narration`,
   tests/test_clerk_stage1_finds.py). (a) Finds after a search: the regex cues stay the first pass, then a
   search turn (the line matches `_SEARCHED_RE`) gets one **list ask** over the whole scene in the plain shape
   ("What things lie here that the player could pick up? One per line, short names. Write none if nothing."); the
   engine keeps the answers that name a thing (determiners stripped, at most four words and six names, not
   scenery, not a person, not held, not already found by the cues) and files them as the place's holdings
   `by "find_list"` with no yes/no each; the list counts toward the ask cap and is skipped when the cues spent
   it. Every find candidate, regex or list, passes a **junk guard**: a noun whose last word is a verb, auxiliary
   or adverb ("items are", "tools scattered") or whose first word is a bare pronoun or determiner is never a
   thing. Noted `clerk_scene_list` (asked, reply, answers, kept, dropped with why). (b) A take the previous scene
   showed: pre-draft, a `take` with no other side and no holding on record at the place looks for the thing in
   the previous narration (`last_narration`, else the newest history narration); named there, one yes/no over
   the sentence(s) that name it ("Is there an old radio here the player could pick up? Answer yes or no."); yes
   files `clerk.hold(place, here, name, qty)` (a record, shadow mode too) and the take goes through `clerk.apply`
   / `check` as normal, noted `clerk_take_reconciled` (item, qty, sentence); no is noted `clerk_take_not_shown`
   and never mentioned is silent, and in both the refusal stands as before. The line's own "from the blanket" is
   a source, not the thing: the previous scene decides.
7. **Stage 7** (the second live run's F-J to F-R, docs/showcase/clerk-stage2-findings-2026-11-03.md;
   tests/test_clerk_stage2.py). (a) F-J: every draft gain of a find the clerk filed this turn, by the cues or the
   list, is dropped (`_skip_finds_the_clerk_filed`, `clerk_find_filed`), whatever wrote it; the holding stays for
   the next line's take. (b) F-O / F-K, the mirrors of stage 6's reconcile, pre-draft and before any price is
   answered: the other side of a pay / give / sell / buy on record at another place whom the previous scene
   mentions gets one yes/no over its last sentences naming them ("Is Maya here with the player?",
   `clerk_scene.person_shown_before` / `present_ask_text`); yes files them at the player's place
   (`_clerk_reconcile_presence`, `clerk_present_reconciled`); a buy of a thing the seller has no holding for that
   the previous scene names gets one ("Does Maya have rusted pipes to sell here?", `stock_ask_text`); yes files
   `clerk.hold(npc, ...)` and the request goes on into stage 5's price answer (`_clerk_reconcile_stock`,
   `clerk_stock_reconciled`); no or never mentioned leaves the refusal as it was. (c) F-M: a sum under the price
   on the table is a haggle bid with or without refusal words; a decline is refusal words (now including a leading
   "No," and "not interested") with no new sum (`trade.answer_from_line`). (d) F-L: a refused buy's line names the
   seller (`not_held_buy`: "Maya [[A]] has no pieces of junk metal to sell."). (e) F-N: an unshown line lands at the
   end of the deal's passage in the paragraph of its first mention (the sentences after it that still name the
   item, the other side, a sum or an answer), `where: passage`. (f) F-Q: a refused form with no item is shown
   only by a lack naming the other side or a coin; "empty" is a lack only of hands, pockets, purse or pouch.
   (g) F-P: the list ask runs only on a search-class line (`clerk_scene.is_search_line`: search, rummage, look
   around / through, go through, check / open the drawer...), the regex cues keep their gate; "take out / pull
   out / draw <held>" is a `use`. (h) F-G2: a person bound by a kind word to a row the line never named is asked
   about in the line's own words ("buy a cigarette from the man in the doorway", `clerk_read.described_person`),
   the shown line unchanged. (i) F-R: "seven more caps" / "ten extra caps" read as the plain sum (app.currency's
   filler word). Not touched: the unasked drift move of T07 (the narrator's MOVE applied because the prose showed
   it; `_unasked_unshown_move` drops a move only when it is both unasked and unshown).
8. **Stage 8a** (the third live run's line-side classes F-Z, F-AB, F-AI, F-AE, F-X, F-AC, F-AD, F-P2;
   tests/test_clerk_stage3_line.py). (a) F-Z: a held row (and a holding, a ledger row) is matched by its own words,
   not the longest name sharing a head noun: `clerk.name_match_rank` scores a row against the text (every word of
   the row present, how many, the bare name as a phrase) and `clerk.best_named` takes the one top row; the head noun
   alone matches only when a single row has it, a tie is nothing (`clerk_read.held_item_in`, `clerk._pick_match`,
   the head-noun tiebreak kept last). T08 "sell my rusty multimeter" sells the rusty one, not the father's. (b) F-AB:
   "offer <sum> to buy (back) X" is the inner verb's one buy of X (`_TO_BUY_RE`; a leading "back" is stripped before
   the noun), and one clause never yields a sell and a buy of the same thing (the first stands, `dropped` says so).
   (c) F-AI: a stated sum is the deal's price; the ledger's price is only the asking `propose_price` weighs it
   against (its gate now stops only on an offer on record), and `clerk.check` takes the stated sum over a ledger
   basis (`facts["asking"]` keeps the ledger's). T15's hundred caps pay a hundred. (d) F-AE: a sum handed over for a
   thing with no verb of its own ("Deal. Here are twenty caps for X", "take these ten caps for it", or "<sum> for X"
   right after deal / done / fine) is a buy of X at that sum (`clerk_read._handed_sum`) from the one the line names,
   else the one on record as holding it (`_holder_of`), else the one spoken to; with an offer or counter on record it
   is stage 4's accept. (e) F-X: the noun phrase stops before you / we / I ("the wiring you mentioned" is the wiring).
   (f) F-AC: a draft op whose name is only a number ("20") is a sum, never a thing (`world._not_a_thing_name`,
   `inventory_name_is_a_sum`). (g) F-AD: the prose coin reader's guard keys on the clerk having moved coin at all
   (`_clerk_applied_summary` `coin_acts`), not on the net sum. (h) F-P2: switch on / turn on / power up / fire up /
   activate are use verbs. 8b (the scene, stock and pricing side) is the other half of the same run.
   **Stage 8b** (the same run's scene, stock and pricing classes F-S, F-T, F-V, F-W, F-Y, F-AF, F-AG, F-AH, F-U, F-AA;
   tests/test_clerk_stage3_scene.py). (a) F-S: a find that is the coin ("empty bottle caps") is the place's coin
   holding (`clerk_scene.coin_find`: the count the scene states, else a pile rolled on the engine's seeded dice, `2d6`,
   noted `clerk_coin_find_rolled`), never dropped and never an item; the draft's op for it is dropped (F-J) and the
   next line's take goes to the purse. (b) F-T: a find is "held" only when every one of its own words is in a held
   row's name, plurals folded (`clerk_scene._held`): "rusted multimeter" is not "father's pre-war multimeter". (c) F-V:
   a look around *for a person* (someone, a role word, a code) is no search line (`_LOOK_FOR_PERSON_RE`); a bare
   category or mass word (`is_category`: salvage, tech, goods, wares, stuff, junk, odds and ends, scrap...) is never a
   thing; a thing the scene shows as someone's wares ("She sells spare parts", "has ... for sale"; `wares_of`) is
   filed to that person when they resolve to someone here, else dropped ("someone's wares"). (d) F-W: the stock and
   take asks name the thing by the scene's own words with the scene's article (`scene_phrase`, `shown_before["phrase"]`:
   "Does Sofia Osei have wiring to sell here?"). (e) F-Y: the engine's own inserted lines (the clerk's pools and the
   attack pools, `clerk_line.is_engine_line`) are never the previous-scene evidence (`shown_before`,
   `person_shown_before`). (f) F-AF: "it'll cost you <sum>", "that'll be <sum>", "<sum> and it's yours", "I want <sum>
   for it", "make it <sum>" are price cues; a bare number beside one ("cost you twenty") is a sum in the world's
   smallest coin (`quoted_sums`); a quote with the thing as "it" or none is for the player's offer's thing, else the
   line's, else an open offer's (`_line_items`); a pronoun carries its speaker back across paragraphs (`_speaker`),
   and the player's own sentence is never a quote by the other side. (g) F-AG: a buy with a stated sum from a seller whose stock is on **no record at all** is
   `clerk_stock_unknown` (`propose_price` decision "stock_unknown"): no refusal, no must-show line (`line_for` is ""),
   the narrator is told the proposal as a fact ("Juno offers Pavel Garcia [[B]] 15 bottle caps for a bottle of whiskey;
   the answer is Pavel Garcia's."), the scene reader files the player's offer and the draft's own grant is dropped
   for the next line to settle; `clerk_not_held` stays when the seller's stock is on record and lacks the thing, or
   the previous scene was asked and said no (`_clerk_reconcile_stock` returns `answer: False`, `stock_denied`); the
   stock reconcile never reads the player's own words ('"Fifteen for a whiskey if you've got one."') as the scene
   showing the seller's stock (`shown_before(skip_player=True)`).
   (h) F-AH: a player's sale is weighed against the buyer's price, `trade.buying_price` = `BUYING_FRACTION` (0.5) of
   the reference or ledger price: a sum at or under it is taken as stated, above it the haggle rolls (and the mirror,
   the purse cap and the lowball softening stay). (i) F-U: finds the scene reader filed at the place the draft then
   left are moved to where the player is after the move is applied (`world._clerk_rehome_finds`,
   `clerk_finds_rehomed`). (j) F-AA: a possessive or one-word proper name takes no article in the pools and the asks
   (`clerk_line.article_free` / `the` / `a`, `_fill`). Changed tests: stage1 offers T005 (a sale of a knife at 30
   against a reference of 50 now rolls, the buying price being 25), the no-stock buy there and in stage 2 T04 and the
   trade suite's T40 / packet test (a seller with no holdings at all is now the proposal case).

## Build order (tests from recorded turns; no 8B runs until Stell says)

1. `app/clerk.py`: form, `check`, `apply`, holdings and NPC purse schema. Tests from qwen30 T52-55
   (knife bought, taken from inventory), T42-45 and P4's board sale, hermes-waste100 T87 (pistol
   removed, nothing given), T54 (bought flask never filed).
2. Pre-draft read of the player's line + `done` / `refused` in the packet, shadow mode
   (`AI_RPG_CLERK=shadow|on|off`, default shadow until it wins; since 0.11.12, 2026-12-15, the default is on).
3. Must-show insert and the scene reader (proposals only).
4. Wire `trade.py` through the clerk (offers, counter, haggle, settle); NPC purse roll.
5. Retire the old readers as the shadow log says the clerk wins; update docs/ai-content.md's map.
