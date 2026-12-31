# Skyglass

A desktop app for looking up **Hypixel SkyBlock** player stats, a bit like SkyCrypt but running on your own PC. Built in Python with PySide6 (Qt), using the Mojang and Hypixel APIs.

**Project Status:** Version 1.0.0 is out! **[Download Skyglass for Windows](https://github.com/amartyakundu/skyblock-stats/releases/latest)** (`Skyglass-win-Setup.exe`). It updates itself, and more features are on the way.

**How it's made:** I write the backend (fetching and processing the data) myself as I learn Python. The desktop GUI is built with AI assistance (Claude), so I can focus on the backend.

> The project started out as **SkyBlock Stats** (still the repository's name). "Skyglass" is the app's name for now and may change.

## Project Overview

Skyglass is a personal project I'm developing to improve my Python skills and get practical experience with APIs, data processing and building a real desktop application.

It started as a command-line tool for checking the backend logic. It now has a GUI (built with AI assistance, see above), built with PySide6 (`skyglass.py`). It started out in CustomTkinter and moved to PySide6 for smoother scrolling and animations. The command-line version (`Main.py`) still works and is useful for testing the backend.

## Features

### General
- **Player lookup** by Minecraft username, with every SkyBlock profile the player is in.
- **Profile switcher:** the in-game selected profile is marked with ★ and listed first.
- **Remembers your last search** and shows the saved stats straight away on launch (press **Refresh** for the latest). Your last chosen profile is remembered for each player.
- **Refresh button** to reload everything.
- **One long, smooth-scrolling profile page.** Click a section in the sidebar to glide to it.
- **Banner** with the player's head, profile, SkyBlock level and a little SkyBlock island scene.
- **3D player skin** in the sidebar. Drag it to rotate, double-click to reset.
- **In-game style tooltips:** hover over any item to see its lore. Left-click pins the tooltip.
- **Right-click to copy** names, stats and tooltip text.
- **Dark, light or follow-Windows theme.**
- **Current mayor** in the top bar, with their perks, the minister and when the term ends (hover it).
- **Settings:** theme, smooth animations, what opens on start-up, UI size (Auto picks one for your screen, or 90-150%) and how much space the pictures take.
- **Updates itself:** when a new version is out, a bar at the top offers to update and restart. You can also check in Settings → About.
- **Mouse back / forward buttons** move between pages.

### Profile sections
- **Overview:** networth (with a breakdown), purse, bank, magical power, every skill, active pet, fairy souls, Catacombs and slayer XP, plus armour and equipment with the set name and total stat bonuses.
- **Loadouts:** every loadout with its armour, equipment, pet, power stone, HotM / HotF preset and tuning points. Click the arrow on the HotM / HotF box to open that preset's tree, with powder earned, used and left.
- **Inventory:** inventory and hotbar, backpacks (3 side by side, with paging), ender chest, personal vault, accessory / potion / fishing bags, quiver, sacks, wardrobe and the Rift inventory and ender chest.
- **Accessories:** magical power, active and inactive accessories, missing accessories and upgrades, and the cheapest magical power you can buy (like SkyHelper's MP calculator). It says when crafting the next tier up from yours is cheaper than buying it, and checks the recipe's requirements. Recombobulated accessories get a note on what a straight swap gives and what you get once you recomb the new one too.
- **Pets:** every pet with its level, more pets, missing pets and pet score.
- **Dungeons:** Catacombs level, classes, secrets and every normal and Master Mode floor.
- **Slayer:** each slayer boss with its level and kills per tier.
- **Collections:** every collection and its tier, plus boss collections.
- **Minions:** the minion tiers you've crafted, your minion slots and how many more crafts until the next slot.

### Skills
- **Farming:** Jacob's contests (medals won, Anita's perks, medals left to spend), every crop's milestone, crop upgrade, personal best, contests and best medal, your Garden (level, visitors, composter, upgrades, greenhouse, plots) and Garden chips.

### Money pages
- **Forge:** profit for every forge item, with your budget, number of forges, bazaar / auction options and sorting (profit, profit per hour, time...).
- **Craft vs Buy:** look up any item and see if it's cheaper to make it or buy it: crafting, forge, NPC shops, trades, Kat upgrades and Kuudra armour prestiges (with stars). Already own a lower Kuudra piece? Tell it and it works out the upgrade cost.
- **Bits shop:** coins per bit for everything in the bits shop, with filters.
- **Auction House:** search an item and see every BIN and auction for it, sorted by price or time left. Hover for the item's lore, click to copy the `/viewauction` command.

### Compare
- **Compare:** put any player next to the one you searched. Pick a loadout (or what's worn now) on each side and see every difference: reforges, stars, enchants, gems, recombs, potato books, drill parts, scrolls, runes and more. Also stats from gear and pet, HotM / HotF trees side by side with powder, skills with the XP gap, and museum donations only one side has. Weapons, tools and pets have a search box on each side: pick something on the left and it finds the same thing on the right.

## Technologies Used

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| PySide6 (Qt) | Desktop GUI |
| Pillow | Item pictures, the start screen ring and image processing |
| NumPy | Rendering the 3D player skin |
| HTTPX | HTTP requests to the APIs |
| NBTLib | Decoding Minecraft inventory data |
| Mojang API | Usernames to UUIDs, player skins |
| Hypixel API | SkyBlock profiles, items, museum and the SkyBlock texture pack |
| Git & GitHub | Version control |
| PyInstaller | Turning the Python app into `Skyglass.exe` |
| Velopack | The installer and automatic updates |
| GitHub Actions | Building each release on GitHub's servers |

## Installation and Usage

### The easy way: download the app (Windows)

1. Go to the **[latest release](https://github.com/amartyakundu/skyblock-stats/releases/latest)** and download **`Skyglass-win-Setup.exe`**.
2. Run it. Windows will probably show a blue **"Windows protected your PC"** box, because the app isn't signed (signing costs money and this is a free hobby project). Click **More info** → **Run anyway**.
3. It installs by itself (no admin needed) and opens. Next time, find **Skyglass** in the Start menu.

You don't need Python or anything else, just an internet connection (for player lookups, pictures, prices and updates). When a new version comes out, the app tells you and updates itself in a few seconds.

Don't want to install anything? Download **`Skyglass-win-Portable.zip`** instead, unzip it and run `Skyglass.exe`. The portable version doesn't update itself.

To uninstall: Windows **Settings → Apps**, find Skyglass, **Uninstall**.

### The easy way on Linux: the AppImage

1. From the **[latest release](https://github.com/amartyakundu/skyblock-stats/releases/latest)**, download the **`.AppImage`** file.
2. Make it runnable: right-click it → **Properties** → **Permissions** → tick **Allow executing as program**, or in a terminal: `chmod +x Skyglass*.AppImage`.
3. Double-click it. Like on Windows, it updates itself.

Some Linux versions need FUSE to open AppImages. If nothing happens, install it (Ubuntu: `sudo apt install libfuse2`).

### Running it from the source code

Only needed if you want to look at the code or try the newest changes before a release.

#### What you need

- **Windows** or **Linux** (macOS is untested).
- **Python 3.14** from [python.org](https://www.python.org/downloads/) (tick **"Add python.exe to PATH"**), or in a terminal: `winget install -e --id Python.Python.3.14`.
- **Git** (optional). You can also click the green **Code** button on GitHub, pick **Download ZIP** and unzip it.

#### 1. Download it

```bash
git clone https://github.com/amartyakundu/skyblock-stats.git
cd skyblock-stats
```

#### 2. Install what it needs

```bash
py -m pip install -r requirements.txt
```

#### 3. Run it

```bash
py skyglass.py
```

Run it from inside the project folder (if you downloaded the ZIP, that's the inner `skyblock-stats-main` folder). Use `py` rather than `python`: on some PCs plain `python` opens the Microsoft Store instead. Type a Minecraft username in the box at the top and press **Enter**.

There's also a command-line version: `py Main.py`.

### Good to know

- **No API key needed.** Player lookups go through a small backend I run on Cloudflare Workers (the `server/` folder), which holds the Hypixel key, caches results for a few minutes and limits how many lookups each user can make.
- **The first launch is slower.** The app downloads Hypixel's SkyBlock texture pack and the vanilla Minecraft pictures, and builds its item pictures and heads the first time. After that it starts quickly.
- **Vanilla item pictures:** on the first launch the app downloads Minecraft 26.2 from Mojang's official servers once, keeps only the item and block pictures (about 3 MB) and throws the rest away. You don't need Minecraft installed. The game itself is never stored or shared, and none of it is in this repository.
- **Some stats show 0 or "Unavailable"?** That player has turned off their API settings in SkyBlock (Settings → API Settings), so Hypixel doesn't share that data.
- **Prices** on the money pages and networth come from the Hypixel bazaar and auction data, so they need an internet connection.
- **Where things are saved:** everything the app saves or downloads (settings, last search, pictures, game data) is in one folder: `%LOCALAPPDATA%\Skyglass\data\` on Windows, `~/.local/share/Skyglass/` on Linux. Running from source uses the same folder, so the code folder stays clean. Updates never delete it, and Settings → Pictures shows how much space the pictures take.
- The app is still in development, so you might hit the odd bug. Please open an issue if you do!

## Project Structure

```text
skyblock-stats/
├── skyglass.py        # the desktop app (PySide6): window, banner, search, page switching
├── qt_pages.py        # PySide6 app: profile sections and money pages
├── qt_widgets.py      # PySide6 app: switches, animations, drawn panels
├── qt_parts.py        # PySide6 app: item tiles, cards, banner, skin and other shared widgets
├── page_items.py      # PySide6 app: stats, accessories, pets, loadouts and inventory pages
├── page_progress.py   # PySide6 app: collections and minions pages
├── page_compare.py    # PySide6 app: Compare page
├── page_farming.py    # PySide6 app: Farming page (contests, crops, Garden)
├── page_auctions.py   # PySide6 app: Auction House page
├── page_money.py      # PySide6 app: forge, craft and bits price loading
├── page_settings.py   # PySide6 app: Settings page
├── window_updates.py  # PySide6 app: update bar, data file updates and mayor bar
├── startscreen.py     # loading screen
├── skin_render.py     # 3D player skin renderer
├── banner.py          # the banner's SkyBlock scene
├── textures.py        # item pictures, pet heads and player heads
├── build_heads.py     # builds the head pictures in the background
├── storage.py         # saves the last search and chosen profiles
├── paths.py           # where files live (code folder vs downloads folder)
├── updater.py         # checks GitHub Releases for a new version and installs it
├── version.py         # the app's version number
├── Main.py            # gathers all profile data; command-line version
├── api.py             # every internet request (Mojang, my server, prices, NEU)
├── networth.py        # networth calculation (SkyHelper-Networth port)
├── gear.py            # item names, rarity, stars, lore, set bonuses
├── inventory.py       # NBT decoding, inventory and storage
├── loadouts.py        # loadouts
├── accessories.py     # accessories and magical power
├── pets.py            # pets page data
├── skills.py          # skill levels
├── dungeons.py        # Catacombs, classes and floors
├── slayer.py          # slayer bosses
├── collection_tiers.py # collections and boss collections
├── minions.py         # crafted minions and minion slots
├── mayor.py           # current mayor, minister and term end
├── forge.py           # forge profits
├── crafting.py        # craft vs buy
├── bits.py            # bits shop
├── farming.py         # Jacob's contests, crops and the Garden
├── auctions.py        # auction house search, filters and sorting
├── compare.py         # compare two players: gear, loadouts, trees, skills, museum
├── skill_trees.py     # HotM / HotF trees and powder
├── rarity.py          # every rarity list and lookup, in one place
├── themes.py          # dark / light colours and the window stylesheet
├── settings.py        # saved settings
├── formatting.py      # number formatting, colour codes
├── build_recipes.py   # builds the recipe files below from NEU
├── *_recipes.json, item_sources.json, bits_shop.json, minions.json, item_skins.json, legacy_items.json, skill_trees.json, museum_sets.json, garden.json   # data files
├── server/            # Cloudflare Worker backend: holds the Hypixel key, caching, rate limits
├── skyglass.spec      # PyInstaller recipe for Skyglass.exe
├── assets/            # app icon
├── .github/workflows/ # builds and publishes each release
├── requirements.txt
├── LICENSE, THIRD_PARTY_NOTICES.md
└── README.md
```

## Development Roadmap

### Phase 1: Backend (Done)

- [x] Player lookup and profile retrieval.
- [x] General stats, skills, dungeons and slayer.
- [x] Armour, equipment, inventory and storage decoding.
- [x] Pets, accessories and magical power.
- [x] Networth calculation.
- [x] Split the backend into modules.
- [x] Profile switching.

### Phase 2: GUI, built with AI assistance (Mostly done)

- [x] Player search, profile switcher, banner and overview.
- [x] Loadouts, Inventory, Accessories, Pets, Dungeons and Slayer sections.
- [x] Item pictures and in-game tooltips.
- [x] Start screen and remembering the last search.
- [x] 3D player skin.
- [x] Forge, Craft vs Buy and Bits shop pages.
- [x] Dark and light themes.
- [x] Moved from CustomTkinter to PySide6 for smooth scrolling and animations.
- [x] Collections and Minions pages.
- [x] Settings page and the current mayor.
- [x] Craft vs Buy for any item (forge, NPC shops, trades, Kat, Kuudra prestiges).
- [x] HotM / HotF trees on loadouts.
- [x] Compare with another player.
- [x] Fits any screen size and Windows scaling, with an Auto UI size.
- [x] Split the GUI into smaller files (one per group of pages).
- [x] Farming page with Jacob's contests and the Garden.
- [x] Auction House viewer.

### Phase 3: Testing and Release (In Progress)

- [x] Package the app as an `.exe` with an installer.
- [x] Automatic updates from GitHub Releases.
- [ ] Test across lots of different players and profiles.
- [ ] Clearer error messages.

## What I'm Learning

Through the backend of this project, I'm getting practical experience with:

- Writing and organising Python code across many modules.
- Making HTTP requests and working with REST APIs.
- Processing large, nested JSON responses.
- Decoding compressed and encoded data (NBT).
- Keeping the backend (data) separate from the GUI (display), so it returns data instead of printing it.
- Debugging errors and handling unexpected data.
- Using Git and GitHub to manage a project.

## Credits

- [Hypixel API](https://api.hypixel.net/) and Hypixel's SkyBlock texture pack. The pack's art belongs to Hypixel; it's used under their terms for free apps.
- [SkyHelper-Networth](https://github.com/Altpapier/SkyHelper-Networth) (MIT) for the networth logic and SkyHelper's item prices.
- [NotEnoughUpdates-REPO](https://github.com/NotEnoughUpdates/NotEnoughUpdates-REPO) (MIT) for pet numbers, accessory data, and pet, dungeon and slayer boss heads.
- [SkyCrypt](https://github.com/SkyCryptWebsite) for the inspiration and some constants (slayer heads, boss collections).
- [SkyCofl](https://sky.coflnet.com/) for auction house prices on the money pages.
- The [Hypixel SkyBlock Wiki](https://hypixelskyblock.minecraft.wiki/) for the Kuudra armour prestige costs.
- [Velopack](https://velopack.io/) (MIT) for the installer and updates.
- [PrismarineJS minecraft-data](https://github.com/PrismarineJS/minecraft-data) (MIT) for the legacy item names.
- Mojang for player skins and the vanilla item pictures (downloaded from Mojang's servers on your PC).

## Licence

This project is **source-available**, not open source. It's under the [PolyForm Strict License 1.0.0](LICENSE):

- You can read the code, and download and use the app for free for any non-commercial purpose.
- You can't modify it, build your own project from it, or redistribute it.
- Feature suggestions and bug reports are very welcome. Please open an issue!

Some parts come from other projects and stay under their own MIT licences. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Disclaimer

Skyglass is an independent personal project and is not affiliated with or endorsed by Hypixel, Mojang or Microsoft.

All player statistics come from their respective APIs, and data availability depends on those services.