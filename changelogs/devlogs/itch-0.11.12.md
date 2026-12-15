<!-- Markdown copy of the itch.io devlog "0.11.12: a town full of real people, now the stable release". The HTML original (Itch.io/Devlog-0.11.12.html, not in the repo) is for https://stelliro.itch.io/morkyn -->

# 0.11.12

Every house in the world gets people before you arrive, strangers stay strangers until they tell you their name, and 0.11.12 is the new stable release.

## Since The Last Post

The last devlog was 0.11.4. Since then: **0.11.5** (the Clerk, your own coin, a new world map), **0.11.6** (the Linux window), **0.11.7** (your own model, more easily), **0.11.8** (AMD and Intel graphics cards), **0.11.9** to **0.11.11** (a world of pre-made people, and its first playtest) and **0.11.12**, which lands with this post.

**0.11.12 is the stable release.** The builds between were work in progress. This one carries all of them, and their two big systems are now on for every new game.

> Same question as ever, every turn: does the save still agree with the story?

## Everyone Is There Before You Arrive

The biggest change is a toggle on the new-game screen, on by default. The game fills every house and shop in the world when the world is made, and the narrator never creates a person again.

- **A whole world of people.** The playtest world had 205,641 of them, made in 23 seconds. Each has a home, a trade, a family name and a plan for their day.
- **The game names them, not the model.** Names come from lists by era and culture. If the story invents a name for someone who already has one, the game swaps the real name back in. One sentence is repaired, never the whole turn.
- **Nobody can be recast.** The story cannot give the baker a new job, a new name or the other sex, because the story does not own her.
- **The world goes on out of sight.** Each stretch of map rolls its own births and deaths every day, whether you are there or not.
- **You are told what you can know.** The narrator is handed who is in view and which names you have learned, not the whole town.
- **How to get it:** start a new game. "Pre-made people" is on the Rules tab, On by default, and adds about half a minute to starting. An old save has no people in it and plays as it did.

## The First Playtest Of It (0.11.9)

I played the new build myself for eight turns, walked straight out of town, and broke it. Fourteen faults, twelve fixed in this build, one partly, and one that turned out to be working as designed. The log is public, rows 170 to 184.

- **A punch that did nothing.** "I punch the bandit" rolled no dice, and the story knocked him out anyway. An ambush now puts its bandits where you stand and opens the fight before the story is written.
- **The story walked me to a tower it made up.** A turn you did not write (an event, a wait, Continue) can no longer move you.
- **One traveller, three names.** Freydis, then Embla, then Oddny. People met on the road now get one real name from the game and keep it.
- **Seven job offers overnight.** The game was posting every notice board on the map into the job list each day. A board now posts only while you are in its town.
- **Eight strangers named in the first paragraph.** On a street the narrator is handed the people you are dealing with and two others; the rest are a head count you can still call out to.
- **The game's own wording in the story.** "An agent of the Honor state ops" was an instruction label the narrator read as a fact. The label is gone.
- **The story speaking for me, under the wrong name.** A sentence with your character's name as its subject is now read as the story putting words in your mouth, and treated that way.
- **The same moment told twice.** Paragraphs now come out in the order they were planned, and your one act is told once.
- **The game asks before it moves you.** When the story tries to take you somewhere you did not say, a prompt on screen asks "Walk there? Yes / No".

## Strangers Stay Strangers (0.11.10 to 0.11.12)

- **You see what can be seen.** "A woman", "an old man", "a bandit", until you learn the name. Their trade stays hidden too.
- **The narrator does not know the name either.** It is handed what can be seen, so a shopkeeper is not named as you walk in. Ask for a name, or give yours, and they may tell you.
- **Talking may show their job.** Talking with a stranger, or waving at them, rolls an easy perception check. A passed "I study her" does the same.
- **Typing the name of someone you have not met plays no turn.** The game says so and no time passes.
- **Pick people on the map.** People in view are markers on the Settlement map. Hover one to see who it is; click it and their tag goes into your text box.
- **A bribe is a bribe only when the coin is paid,** and it gets its own roll.

## Tested Before It Shipped (0.11.12)

Before this build went out, a script played the same ten lines on the local 8B model on three different maps, and the result was read from the game's own records, not from how the story sounded.

- **It found three faults the 7,000 unit tests had passed.** A repair that wrote a hidden name into the story, a raw label on screen ("A woman (D)"), and made-up names left in introductions.
- **They were fixed and the runs repeated** until every check passed, the last time with the game started exactly as you would start it.

## The Clerk (0.11.5)

Every coin and item move now asks the game first. Since 0.11.12 this is on for every game.

- **Your line is read before the narrator writes.** One check (do you hold it, is the other person here, can you pay, is there a price on record) says done or refused, and the narrator is handed that as a fact.
- **The scene only proposes.** A price quoted or a thing held out is filed as an offer; your next line takes it through the same check.
- **Trading, haggling and debts** run through it, and so does the other side's purse.
- **A coin of your own.** Setup takes a custom coin with a name, and job pay is kept in the world's coins, so a 200-cap job pays 200 caps.

## Your Own Model, Your Own Card (0.11.7, 0.11.8)

- **AMD and Intel graphics cards run the model.** A Vulkan engine pack exists for Windows and Linux, and Automatic picks it. It has been checked on Linux on a dedicated card and on integrated graphics. The Windows pack has not run on a real card yet.
- **A model bigger than your card still loads.** The card's memory is read, and the model is split between the card and the processor instead of failing.
- **One-click model download that survives a cut connection.** It waits, picks up again, can be cancelled, and never leaves a broken file.
- **Models live in a folder you can find:** `LLM` beside the game (`~/Morkyn/LLM` for a Linux install).
- **Run your own server.** KoboldCpp, LM Studio or a gateway on your PC or home network connects with no key.

## Linux (0.11.6, 0.11.7, 0.11.9)

- **The window stopped eating memory.** On some Wayland desktops it grew about 230 MB a second until the system closed it, and other apps with it. It now holds at about 600 MB.
- **The window no longer opens black.**
- **The packaged build sees AMD and Intel cards.** It carried an old system library that stopped the graphics drivers loading; it now uses the system's own.

## Also

- **The world map is a thread chart:** dark terrain, dashed roads, towns as shards, in the theme's colours.
- **A typed place code goes straight into the shop,** in one turn.
- **A save is copied beside itself** before an update changes it.

## Still Rough

- **The fixes are checked by script, not by a long play.** Ten scripted turns on three maps is not a hundred turns of someone trying things. My own playtest is next.
- **The 8B model still writes clumsy lines.** It sometimes answers as the wrong person or reads out a list of traits. The save stays right; the wording is the next thing to work on.
- **Prices are off.** A bread roll costs a twenty-fourth of your starting purse. The price scale is being rebuilt around a few reference goods.
- **You cannot walk to the next town yet.** The nearest one can be hundreds of kilometres away with nothing between. Roads, villages and travel by days are planned.
- **A job's ending is still too easy to miss.** A delivery can be made and not paid.
- **Speed.** A turn took 20 to 29 seconds in the playtest, on a 12 GB card with the 8B model.

## Next

People and towns referred to by an id the game fills in, so the narrator can never mix two up. Roads between towns, with travellers on them. Prices that follow the place. Job endings the game argues over and then rolls. Then a stable **1.0**.

## Versions

**0.11.12** is the stable release, with downloads for Windows, macOS and Linux (.deb, .rpm, AppImage, tar.gz). Your saves and engine packs carry over, and the version picker can take you back to any earlier build.

Downloads: [github.com/Stelliro/Morkyn/releases](https://github.com/Stelliro/Morkyn/releases)  
Changelog: [CHANGELOG.md](https://github.com/Stelliro/Morkyn/blob/main/CHANGELOG.md)  
Issue log: [docs/PLAYTEST_ISSUES.md](https://github.com/Stelliro/Morkyn/blob/main/docs/PLAYTEST_ISSUES.md)  
