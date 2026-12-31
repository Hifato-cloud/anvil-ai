<div align="center">

# Anvil AI

**Paste your Path of Exile 2 build. See what to change first.**

A free Windows app that tests your gear, gems, passive tree and every unique in the game on your own build.

### [Download Anvil AI (ZIP)](https://github.com/anvil-ai-app/anvil-ai/archive/refs/heads/main.zip)

Free. No account. Updates itself each time you open it.

![Your build checked, with the best changes under it](pictures/upgrades.png)

</div>

## What is it?
Anvil AI is a desktop app for Path of Exile 2. You paste a build code and it tries changes on your character, one at a time. Then it tells you what to put in, what to take out, how much DPS and EHP you gain, and the price when there is one.

[Path of Building](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) does all the maths. A free AI on your own PC explains the results and answers your questions.

This is version 0.2, a test version.

## Download and start
1. **[Download the ZIP](https://github.com/anvil-ai-app/anvil-ai/archive/refs/heads/main.zip)** and unzip it to a normal folder, such as `C:\AnvilAI`.
2. Double-click **Setup Anvil AI**. It shows what your PC still needs and asks once. Say yes and it installs it all: Path of Building for PoE 2, Python, the app's parts and the free AI. When the Path of Building installer opens, press Next until it is done.
3. Anvil AI opens by itself. Later, open it from your desktop.

All of it is free. Everything together is a download of about 9 to 11 GB, and most of that is the AI. You can say no to the AI: build checks, leveling and prices work without it. You can also skip it and use your own AI key instead.

Windows may warn you, because this is a small free tool without a paid signature. The code is all here to read. If you are not sure, don't run it.

## Updates
**Just open the app.** It looks for a new version on this page and puts it in by itself. Your builds, notes, settings and key stay. If a new version does not work, the old one is put back, and the app tells you why.

Keep the folder out of Program Files. Windows can lock files there, and then the app can't update itself. A place like `C:\AnvilAI` works.

## What it does

### Make your build stronger
- **Check everything:** tries upgrades for each slot and lists the best ones, sorted into Free, Budget, Big spends and Ceiling (the most your build can do).
- **Best full set:** builds whole sets inside your budget, brings resistances as close to 75% as it can, then tests your support gems and passive points again with that gear on.
- **Anoints and timeless jewels:** tries every anoint, and looks up every number of Heroic Tragedy and Undying Hate for the jewel sockets you have.
- **Learn from a top player:** paste the build of someone who plays your skill and see which of their choices help yours.

### See your whole character
Your DPS, EHP, resistances, crit chance and what you are immune to, with everything you wear.

![My gear](pictures/gear.png)

### Fix your passive tree
Your points light up in gold. Red glows where to take a point out, green where to put it in.

Try your own changes, like in Path of Building:

- Click a point to put it in, with the points on the way. Click it again to take it out.
- Hover over a point to see what it does and what it changes.
- DPS, EHP, life and resistances change as you click. Your own Path of Building works them out.
- Undo, start over, or copy the new tree as a Path of Building code.
- Paste your own tree: a Path of Building code, or the build code you copy on poe.ninja.
- No build yet? Pick a class and start from an empty tree.

![The passive tree with points to move](pictures/tree.png)

### Level a new character fast
Pick one of 10 classes. You get the ways to level it, best one first, up to level 80. Each step shows every skill to use (main attack, finisher, shout, herald, curse), the supports for each one, how to play it, and the gear to wear with prices and trade links.

![The leveling page](pictures/leveling.png)

### Loot filters
One button puts a filter for your class in the game. There are three:

| Filter | What you see |
|---|---|
| Leveling | Everything. Things you don't need are small. |
| Mid game | Hides plain gear and scraps. Keeps rares your class can use. |
| End game | Very strict: high-tier rares, good uniques and money. Cheap currency is hidden, even Exalted Orbs while their price is low. |

- **Filter sounds:** common currency such as a Chaos Orb always makes the same short coin sound. High-value drops, such as a Mirror, a Divine Orb or a Perfect Chaos Orb, say their name. The sounds are short, so many drops at once are easier to hear.

### Castles
A map of who holds what right now in the castle war in the Conquerors of Wraeclast league. Pick your faction and it marks the enemy castles next to your land. It also shows how many castles each faction holds, what is under attack and the latest captures.

![The Castles page, December 31, 2026](pictures/castles.png)

### While you play
- **In-game window:** point at an item and press Ctrl+D. It shows if the item is better for your build and, if you turn live prices on, what others ask for it.
- **Test an item:** paste an item from the game, or a screenshot, and see if it is better for you.
- **Prices:** currency, runes, anoints and uniques, from poe.ninja.

![The price check, shown with example items](pictures/price-check.png)

### Ask it anything
Type "I want more EHP, my budget is 5 divines" and it gives you one best pick with the steps. If you turn on web search, it also looks on Maxroll, Mobalytics, Reddit, YouTube and the wiki, and shows the links.

## Is it safe?
- No account, no login, no password. It never asks for your Path of Exile login.
- No tracking. Your builds and notes stay on your PC. So do your questions, unless you turn on web search or pick an AI that is not on your PC. "Delete my data" removes them, and your AI keys.
- It only answers your own PC, not other computers or websites.
- The loot filter button only adds its own filter and sound files to your Path of Exile 2 folder.
- It never plays for you or buys anything. The in-game window presses the game's own copy key once each time you press yours.
- It contacts pathofexile.com for the lists behind trade links and for live prices if you turn them on, web.poecdn.com (the game maker's own site) for the castle list when you open Castles, poe.ninja for prices, poe2wiki.net for item details and pictures, tavily.com if you turn on web search (it sees your question, class and main skill), api.anthropic.com if you pick Claude, the address you type if you pick another AI, and pobb.in, pob.codes, poe2db.tw, rentry.co or pastebin.com if you paste their links. Setup downloads the app's parts from the Python package site.

## How to use each part
Press a line to open it.

<details>
<summary><b>Load your build</b></summary>

1. Get a build code. On poe.ninja, open your character and copy its Path of Building code. In Path of Building, use Import/Export, Generate, Copy.
2. In Anvil AI, open My build and press Paste. Then press Check everything. Most builds take 10 to 25 seconds.
3. Open My gear to see what you wear, and the lists to see what to change.

Anvil AI can't load a character by name. That needs a login from Grinding Gear Games, and they are not taking new apps right now.

</details>

<details>
<summary><b>Ask a question</b></summary>

Open **Ask a question**, paste your build and say what you need, such as "I want more EHP, my budget is 5 divines". Then keep asking: "What gem do I take out?" It gives you one best pick, with DPS and EHP before and after, the price and the steps. If you name no budget, it asks for a number, then shows the best single buy and the best set for that money. Ask "What is my build's ceiling?" to see the most DPS and EHP gear can give it, and what that costs. If it does not know what you want, it asks. It tests the gem or unique you name on your build and tells you what comes out.

It also knows what every gem, unique and named passive does, and what currency and uniques cost now. No build is needed for that.

</details>

<details>
<summary><b>My gear</b></summary>

Your gear is laid out like in the game, with runes in their sockets and the jewels from your passive tree. Point at an item to see its stats, the best upgrade I tested, what to take out, and the price. Click an item to keep that open.

</details>

<details>
<summary><b>Changed your gear in the game?</b></summary>

A build code is a photo of your character on the day you copied it. Copy the new code from poe.ninja, then press **Update my build** at the top.

</details>

<details>
<summary><b>Refresh</b></summary>

**Refresh**, at the top right, gets new prices and tests your build again. Your build and your questions stay.

If the AI is slow while the game is open, the game is using your graphics card. The build tests still work.

</details>

<details>
<summary><b>Use your own AI key</b></summary>

The free AI on your PC is the default. If you have a key for a stronger AI, you can use that instead.

1. Open Ask a question and find **Which AI answers**.
2. Pick **Claude**, or **Any other AI** (OpenAI, Gemini, Groq, OpenRouter, LM Studio, or any service that works the same way as OpenAI's).
3. Paste your key and press **Test and use**. The key is saved only if the test works.

Good to know:

- Your AI service charges you, not Anvil AI. The app shows the tokens after each answer, and a cost estimate for Claude. It stops at 100 questions a day until you change that.
- The service gets your question, the recent chat, facts from your build and notes, and any screenshot you add.
- The key is locked with your Windows account and stays on your PC. Never put a key in a chat, a screenshot or a bug report.
- The AI can look things up, test changes on a copy of your build and check prices. It cannot open files or run programs.
- Claude needs one small add-on, which the app gets when you press the button.
- Not every service and model has been tested, so use other AIs at your own risk.
- To go back, pick **Free AI on this PC**.

</details>

<details>
<summary><b>Let the AI search the web</b></summary>

1. Open Ask a question and turn on Web search. It is off until you do.
2. Ask your question. The links it used show under the answer.
3. It works without a key, but only for a few searches, then it needs a break of up to 10 minutes. For more, make a free account at [app.tavily.com](https://app.tavily.com), copy your key, and paste it under "Add your free key". It is free for 1,000 searches a month, with no card.

Web pages can be old or wrong. The numbers from your own build check are the ones to trust.

**See what top players do:** open Compare builds and press the poe.ninja link. Pick a player, copy their Path of Building code, paste it back, and press Test it on my build. Every change says what to put in and what to take out. Show both trees colours the passive tree: green to add, red to take off, gold for points you both have. The app does not read player builds from poe.ninja by itself, because poe.ninja does not offer them to outside tools.

</details>

<details>
<summary><b>Put a loot filter in the game</b></summary>

1. Open Leveling and pick your class.
2. Pick Leveling, Mid game or End game, and press the "Put the ... filter in my game" button.
3. In Path of Exile 2, open Options and pick the new Anvil filter as your item filter. The app shows the steps.

It never changes a filter it did not make. The filter uses the prices of the day you made it, so press the button again now and then.

</details>

<details>
<summary><b>See the castle war</b></summary>

1. Open **Castles** and pick your league.
2. Press your faction. The app remembers it.
3. Enemy castles next to your land get a ring on the map. The weakest ones are listed beside it.
4. Click a castle to see who holds it, how strong it is and what is next to it. Scroll to zoom, drag to move.
5. Press **Refresh** for the newest list.

</details>

<details>
<summary><b>Check prices in the game</b></summary>

1. In Path of Exile 2, set the display to Windowed Fullscreen.
2. In Anvil AI, open In game and turn on the window. Turn on live prices too if you want prices for rare items. Read the warning below first.
3. In the game, point at an item and press Ctrl+D. You can pick Ctrl+Z, F4 or F7 instead.
4. For a closer price, click a stat to use it or leave it out, change its number, or press Add a stat. Then press Search again.
5. Press Escape or click outside to close it.

Prices are what sellers ask, not what items sold for.

**Before you turn on live prices:** they read the trade site through an address that is not in the game maker's public documents. Their [rules](https://www.pathofexile.com/developer/docs) say using such addresses is against their terms. Other price checkers work the same way, but it is your account and your choice. It is off until you turn it on.

</details>

<details>
<summary><b>What it saves</b></summary>

A small database file on your PC (`backend/data/anvil.db`) keeps your test results and each day's prices. A build you checked before opens much faster, prices show what they were a few days ago, and **My notes** shows what worked on more than one of your builds. It is never sent anywhere. **Delete my data** under **Is this safe?** removes it.

</details>

<details>
<summary><b>Turn updates off, or update by hand</b></summary>

You can turn this off under **Is this safe?** Then double-click `Update Anvil AI` when you want the newest version.

No `Update Anvil AI` in your folder? Then you have the first version. Double-click `Stop Anvil AI`, download the ZIP again, and extract it over the same folder. Choose to replace the files.

Made your copy with git, or got it that way through Claude? It has a `.git` folder and does not update itself. Pull the newest version from GitHub instead.

</details>

## Good to know
- Each change is tested alone, so don't add the numbers together.
- Uniques are tested with middle rolls. Read the item before you buy: some change how a build plays.
- Links from pobb.in, pob.codes, poe2db.tw, rentry.co and pastebin.com work. For poe.ninja, Maxroll and Mobalytics, copy the build code instead.
- The tree pictures are read from your own Path of Building. Game art shows up only in the pictures on this page; the app itself comes without any.
- The in-game window needs the game in Windowed Fullscreen.
- Leveling gear is tested on a plain character with no passive points, so the numbers rank items and are not your real damage. The skills come from the guides linked on the page and from the maker's own leveling builds. Nobody has timed every class, so "best first" is my pick, not a proven record.
- A loot filter can't see which unique dropped, only its base.
- The loot filters are new. They passed checks on a PC, but they have not been tried in the real game yet.
- Timeless jewels: the desecrated lines of Undying Hate are not counted.
- Castles: the list comes from the game maker and shows only how things stand now. It has no castle names, so each castle goes by its number.
- Not tested yet: rare flasks and rare charms.
- After a game patch, update Path of Building first.

## Credits
Built on [Path of Assistant](https://github.com/ariftahab/path-of-assistant) by Arif Taha Bülbül (MIT licence, see LICENSE). Heading font: Cinzel by The Cinzel Project Authors (Open Font License, see ui/fonts/OFL.txt). Maths and game data from Path of Building Community. The timeless jewel tables are theirs too (work by vaisest, Palycraft, N041M and FrZRyZe, MIT licence, see backend/data/timeless). The voices in the loot filters were made with [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0 licence). Prices from [poe.ninja](https://poe.ninja). The in-game price check was shaped by how [Exiled Exchange 2](https://github.com/Kvan7/Exiled-Exchange-2), [Awakened PoE Trade](https://github.com/SnosMe/awakened-poe-trade) and [Sidekick](https://github.com/Sidekick-Poe/Sidekick) work; none of their code is used. Game facts from the [PoE 2 Wiki](https://www.poe2wiki.net) (CC BY-NC-SA 3.0).

This is a fan-made tool. It is not affiliated with or endorsed by Grinding Gear Games.
