<!-- Markdown copy of the itch.io devlog "0.11.4: coins, a new setup page, and the first stable 0.11". The HTML original (Itch.io/Devlog-0.11.4.html, not in the repo) is posted at https://stelliro.itch.io/morkyn -->

# 0.11.4

Coins the game counts itself, a new-game page you can find your way around, and the first 0.11 build marked stable.

## Since The Last Post

The last devlog was 0.11.1, the first packaged download. Since then: **0.11.2** (money, jobs, creatures and the cheat holes), **0.11.3** (a Windows NVIDIA fix) and **0.11.4**, which lands with this post.

**0.11.4 is the new stable release.** The game's update check now offers it, and the GitHub releases page lists it as Latest. 0.11.2 and 0.11.3 stay up as pre-releases.

> Same question as ever, every turn: does the save still agree with the story?

## A New New-Game Page

The setup page had grown into one long scroll. It is now split up, and everything stays in reach.

- **Tabs.** Primary, Identity, Powers, World, People, Rules, Checks & Dice and Character art, across the top, with Back and Next to step through them.
- **A search bar.** Type "cyberpunk" and it finds every setting whose name, filled-in text or dropdown option says so (never the examples or tips). Results show after three letters, or when you press Enter, and you can edit them right there. A "Localized tab search" toggle keeps it to the open tab.
- **Presets beside the settings.** A bookmark on the settings window's left edge opens the presets in their own window next to it, so you can roll a preset and watch the settings change. Every setting you have locked is listed under the preset, and you can edit it there.
- **Fill every tab, or only this one.** Confirm preset fills every tab. Tick "Only this tab" to fill just the open one, using what the other tabs say as context.
- **Lock all in tab.** Wrote the whole Primary tab yourself? One button locks it, then unlock the few you want rolled.
- **Text boxes use the room.** A description box grows to fill a tab's empty space instead of leaving a gap under it.
- **Powers roll a real count.** Randomize used to get stuck on its first roll, often the minimum. Each roll now picks a new number between Min and Max. Locked powers stay, and Lock Count keeps the number you have.

## Finding Your Way

- **Two short tours.** The setup tour follows the new tabs. A new in-game tour just shows where things are, and you can replay it from Settings.
- **Bookmarks on phones.** Phones cannot pop windows out, so a small handle sits on the screen's edge. Slide it out (a tap does nothing, so you can't open it by accident) and the Character window takes the screen; slide it back to return. A phone in desktop mode keeps both the bookmarks and the pop-outs. The tours only show the steps your device has.
- **On a narrow window,** the presets open from » on the left edge, and « on the right brings you back to the same spot.
- **A "JavaScript is required" screen.** With scripts off, the start page explains that Mørkyn runs on your own computer and lists every script and what it does. It also says the game makes no "phone home" calls; the only call out is the update check. (A cloud model you choose yourself still receives the story you send it.)

## Coins, Jobs And Creatures (0.11.2)

- **Money is coins, held as one number.** Copper, silver and gold by default (100 copper to a silver, 100 silver to a gold), or a world's own: credits, bottle caps, anything. You pick the set at setup. The game keeps your purse as one number and does the math itself; the model never splits a price into coins. Money moves only when the scene states a sum, never because a die rolled well, and a sale moves the coin and the item together.
- **Jobs are filed when work or pay is offered,** not from chatter or praise, and a job's steps are short tasks, not sentences copied from the story.
- **Creatures the story shows get a record.** A dire wolf that lunges becomes Direwolf 1, so your attack lands on it and never on the bystander next to you.
- **The cheat holes are closed.** We spent a 100-turn run trying to talk the game into things, the way you would in a free-form story game. Claiming you were already somewhere, a trade where only the other side paid, a kill you simply declared, a power you do not have, a code typed as an item: the narrator may play along in words, but the save now refuses each one.
- **The attack line is the game's.** The dice roll first, and the game writes the hit or miss from the roll and the weapon; the narrator writes the scene around it.
- **Setup keeps what you type.** Spaces, commas and words like "brown" no longer vanish from the boxes, hair keeps every piece, and a character image too big for the browser's storage no longer stops setup.

## Windows NVIDIA Fix (0.11.3)

A player's Windows PC could not load the NVIDIA engine pack ("llama.dll" failed). The pack had only worked on PCs with NVIDIA's CUDA Toolkit installed. It now carries the CUDA parts it needs and loads them first, so the graphics driver is enough. **If you hit this, reinstall the pack** from Settings → Updates → Local engine.

## Still Rough

- **The last round of fixes has not been played live yet.** The 0.11.2 money, job and creature fixes were built and tested against recorded turns, but not yet in a fresh 100-turn run on the 8B. That run is next.
- **A model fill of every tab takes longer.** With a local model, Confirm preset now asks about every setting, not just the open tab, so expect a wait. "Only this tab" is the quick way.
- **No speech pack yet.** The local voice engine we had is GPL, and nothing GPL goes in a pack. Read-aloud works through a speech API for now.
- **Speed.** On a 12 GB card, a turn takes 10 to 40 seconds on an 8B model. Faults come first, speed after.

## Next

A long live run on Hermes 3 to see the 0.11.2 fixes hold. Then the game asks before it moves you somewhere you did not say, and a **Combat** tab replaces the map during a fight: who you are fighting, their health, and a target you pick. After that: bartering, theft and locked doors, and a stable **1.0**.

## Versions

**0.11.4** is the stable release, with downloads for Windows, macOS and Linux (.deb, .rpm, AppImage, tar.gz). **0.11.2** and **0.11.3** are pre-releases. Your saves and engine packs carry over to the new version, and the version picker can still take you back.

Downloads: [github.com/Stelliro/Morkyn/releases](https://github.com/Stelliro/Morkyn/releases/tag/v0.11.4)  
Changelog: [CHANGELOG.md](https://github.com/Stelliro/Morkyn/blob/main/CHANGELOG.md)  
Issue log: [docs/PLAYTEST_ISSUES.md](https://github.com/Stelliro/Morkyn/blob/main/docs/PLAYTEST_ISSUES.md)

