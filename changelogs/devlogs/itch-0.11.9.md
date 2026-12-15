<!-- Markdown copy of the itch.io devlog "0.11.9: a town full of real people, and your own graphics card". The HTML original (Itch.io/Devlog-0.11.9.html, not in the repo) is posted at https://stelliro.itch.io/morkyn -->

# 0.11.9

Every house in the world gets people before you arrive, AMD and Intel cards run the model, and the first playtest of all of it found fourteen faults.

## Since The Last Post

The last devlog was 0.11.4. Since then: **0.11.5** (the Clerk, your own coin, a new world map), **0.11.6** (the Linux window), **0.11.7** (your own model, more easily), **0.11.8** (AMD and Intel graphics cards) and **0.11.9**, which lands with this post.

**All five are work-in-progress builds.** 0.11.4 is still the one marked stable. The new ones are on the releases page as pre-releases, and the in-game version picker can take you to any of them and back.

> Same question as ever, every turn: does the save still agree with the story?

## Everyone Is There Before You Arrive

The biggest change is still behind a switch, off by default. With it on, the game fills every house and shop in the world when the world is made, and the narrator never creates a person again.

- **A whole world of people.** The playtest world had 205,641 of them, made in 23 seconds. Each has a home, a trade, a family name and a plan for their day.
- **The game names them, not the model.** Names come from lists by era and culture. If the story invents a name for someone who already has one, the game swaps the real name back in. One sentence is repaired, never the whole turn.
- **Nobody can be recast.** The story cannot give the baker a new job, a new name or the other sex, because the story does not own her.
- **The world goes on out of sight.** Each stretch of map rolls its own births and deaths every day, whether you are there or not.
- **You are told what you can know.** The narrator is handed who is in view and which names you have learned, not the whole town.
- **How to try it:** start the game with `AI_RPG_CENSUS=on` set, then make a new game (an old save has no people in it). A switch in Settings is planned.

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
- **Strangers are shown as what you can see.** "A woman", "an old man", "a bandit", until you learn the name.

## The Clerk (0.11.5)

Every coin and item move now asks the game first.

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

- **The playtest fixes have not been played live yet.** They are tested against the exact turns that broke, but not in a fresh game on the 8B model. That is my next session.
- **The people switch is off by default** and turned on from a terminal for now.
- **Prices are off.** A bread roll costs a twenty-fourth of your starting purse. The price scale is being rebuilt around a few reference goods.
- **You cannot walk to the next town yet.** The nearest one can be hundreds of kilometres away with nothing between. Roads, villages and travel by days are planned.
- **A job's ending is still too easy to miss.** A delivery can be made and not paid.
- **Speed.** A turn took 20 to 29 seconds in the playtest, on a 12 GB card with the 8B model.

## Next

A switch for the people in Settings. People and towns referred to by an id the game fills in, so the narrator can never mix two up. Roads between towns, with travellers on them. Prices that follow the place. Job endings the game argues over and then rolls. Then a stable **1.0**.

## Versions

**0.11.9** is a work-in-progress build, with downloads for Windows, macOS and Linux (.deb, .rpm, AppImage, tar.gz). **0.11.4** is still the stable release. Your saves and engine packs carry over, and the version picker can take you back.

**0.11.10** and **0.11.11** followed the same day with answers to what that playtest raised: a stranger's trade stays hidden until you learn their name, talking with them rolls a perception check that may show their job, and typing the name of someone you have not met plays no turn. The link below always lists the newest build.

Downloads: [github.com/Stelliro/Morkyn/releases](https://github.com/Stelliro/Morkyn/releases)  
Changelog: [CHANGELOG.md](https://github.com/Stelliro/Morkyn/blob/main/CHANGELOG.md)  
Issue log: [docs/PLAYTEST_ISSUES.md](https://github.com/Stelliro/Morkyn/blob/main/docs/PLAYTEST_ISSUES.md)  
