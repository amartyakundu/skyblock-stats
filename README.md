# SkyBlock Stats

A desktop app for looking up **Hypixel SkyBlock** player stats, a bit like SkyCrypt but running on your own PC. Built in Python with PySide6 (Qt), using the Mojang and Hypixel APIs.

**Project Status:** Work in Progress. The backend and GUI are working and it's ready to try out; more pages are on the way.

**How it's made:** I write the backend (fetching and processing the data) myself as I learn Python. The desktop GUI is built with AI assistance (Claude), so I can focus on the backend.

> "Skyglass" is the app's working name and may change.

## Project Overview

SkyBlock Stats is a personal project I'm developing to improve my Python skills and get practical experience with APIs, data processing and building a real desktop application.

It started as a command-line tool for checking the backend logic. It now has a GUI (built with AI assistance, see above), built with PySide6 (`qt_gui.py`). It started out in CustomTkinter and moved to PySide6 for smoother scrolling and animations. The command-line version (`Main.py`) still works and is useful for testing the backend.

## Features

### General
- **Player lookup** by Minecraft username, with every SkyBlock profile the player is in.
- **Profile switcher:** the in-game selected profile is marked with ★ and listed first.
- **Remembers your last search** and shows it straight away on launch. Your last chosen profile is remembered for each player.
- **Refresh button** to reload everything.
- **One long, smooth-scrolling profile page.** Click a section in the sidebar to glide to it.
- **Banner** with the player's head, profile, SkyBlock level and a little SkyBlock island scene.
- **3D player skin** in the sidebar. Drag it to rotate, double-click to reset.
- **In-game style tooltips:** hover over any item to see its lore. Left-click pins the tooltip.
- **Right-click to copy** names, stats and tooltip text.
- **Dark and light themes.**
- **Mouse back / forward buttons** move between pages.

### Profile sections
- **Overview:** networth (with a breakdown), purse, bank, magical power, every skill, active pet, fairy souls, Catacombs and slayer XP, plus armour and equipment with the set name and total stat bonuses.
- **Loadouts:** every loadout with its armour, equipment, pet, power stone, HotM / HotF preset and tuning points.
- **Inventory:** inventory and hotbar, backpacks (3 side by side, with paging), ender chest, personal vault, accessory / potion / fishing bags, quiver, sacks, wardrobe and the Rift inventory and ender chest.
- **Accessories:** magical power, active and inactive accessories, missing accessories and upgrades, and the cheapest magical power you can buy.
- **Pets:** every pet with its level, more pets, missing pets and pet score.
- **Dungeons:** Catacombs level, classes, secrets and every normal and Master Mode floor.
- **Slayer:** each slayer boss with its level and kills per tier.

### Money pages
- **Forge:** profit for every forge item, with your budget, number of forges, bazaar / auction options and sorting (profit, profit per hour, time...).
- **Craft vs Buy:** look up an item and see if it's cheaper to craft it or buy it.
- **Bits shop:** coins per bit for everything in the bits shop, with filters.

### Coming soon
- Collections and Minions pages.
- Comparing your stats and gear with another player.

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

## Installation and Usage

### What you need

- **Windows** (Linux should work too; macOS is untested).
- **Python 3.14** from [python.org](https://www.python.org/downloads/). When installing, tick **"Add python.exe to PATH"**.
- **Git** (optional). You can also click the green **Code** button on GitHub, pick **Download ZIP** and unzip it.

### 1. Download it

```bash
git clone https://github.com/amartyakundu/skyblock-stats.git
cd skyblock-stats
```

### 2. Install what it needs

```bash
pip install -r requirements.txt
```

### 3. Run it

```bash
python qt_gui.py
```

Run it from inside the project folder. Type a Minecraft username in the box at the top and press **Enter**.

There's also a command-line version: `python Main.py`.

### Good to know

- **No API key needed.** Player lookups go through a small backend I run on Cloudflare Workers (the `server/` folder), which holds the Hypixel key, caches results for a few minutes and limits how many lookups each user can make.
- **The first launch is slower.** The app downloads Hypixel's SkyBlock texture pack and builds its item pictures and heads the first time. After that it starts quickly.
- **Vanilla item pictures:** if you have Minecraft 26.2 installed through Prism Launcher, the app uses that. If not, on the first launch it downloads Minecraft 26.2 from Mojang's official servers once, keeps only the item and block pictures (about 3 MB, in `texture_cache/`) and throws the rest away. The game itself is never stored or shared, and none of it is in this repository.
- **Some stats show 0 or "Unavailable"?** That player has turned off their API settings in SkyBlock (Settings → API Settings), so Hypixel doesn't share that data.
- **Prices** on the money pages and networth come from the Hypixel bazaar and auction data, so they need an internet connection.
- The app is still in development, so you might hit the odd bug. Please open an issue if you do!

## Project Structure

```text
skyblock-stats/
├── qt_gui.py          # the desktop app (PySide6): window, banner, search, pages
├── qt_pages.py        # PySide6 app: profile sections and money pages
├── qt_widgets.py      # PySide6 app: switches, animations, drawn panels
├── startscreen.py     # loading screen
├── skin_render.py     # 3D player skin renderer
├── banner.py          # the banner's SkyBlock scene
├── textures.py        # item pictures, pet heads and player heads
├── build_heads.py     # builds the head pictures in the background
├── storage.py         # saves the last search and chosen profiles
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
├── forge.py           # forge profits
├── crafting.py        # craft vs buy
├── bits.py            # bits shop
├── formatting.py      # number formatting, colour codes, rarities
├── build_recipes.py   # builds the recipe files below from NEU
├── *_recipes.json, bits_shop.json, item_skins.json, legacy_items.json   # data files
├── server/            # Cloudflare Worker backend: holds the Hypixel key, caching, rate limits
├── requirements.txt
└── README.md
```

Saved data (last search and chosen profiles) is stored in `%APPDATA%\SkyblockStats\`.

## Development Roadmap

### Phase 1: Backend (Done)

- [x] Player lookup and profile retrieval.
- [x] General stats, skills, dungeons and slayer.
- [x] Armour, equipment, inventory and storage decoding.
- [x] Pets, accessories and magical power.
- [x] Networth calculation.
- [x] Split the backend into modules.
- [x] Profile switching.

### Phase 2: GUI, built with AI assistance (In Progress)

- [x] Player search, profile switcher, banner and overview.
- [x] Loadouts, Inventory, Accessories, Pets, Dungeons and Slayer sections.
- [x] Item pictures and in-game tooltips.
- [x] Start screen and remembering the last search.
- [x] 3D player skin.
- [x] Forge, Craft vs Buy and Bits shop pages.
- [x] Dark and light themes.
- [x] Moved from CustomTkinter to PySide6 for smooth scrolling and animations.
- [ ] Collections and Minions pages.
- [ ] Compare with another player.

### Phase 3: Testing and Release (Planned)

- [ ] Test across lots of different players and profiles.
- [ ] Clearer error messages.
- [ ] Package the app as an `.exe` for easier installation.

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
- [SkyCrypt](https://github.com/SkyCryptWebsite) for the inspiration.
- [PrismarineJS minecraft-data](https://github.com/PrismarineJS/minecraft-data) (MIT) for the legacy item names.
- Mojang for player skins and the vanilla item pictures (downloaded from Mojang's servers on your PC).

## Licence

This project is **source-available**, not open source. It's under the [PolyForm Strict License 1.0.0](LICENSE):

- You can read the code, and download and use the app for free for any non-commercial purpose.
- You can't modify it, build your own project from it, or redistribute it.
- Feature suggestions and bug reports are very welcome. Please open an issue!

Some parts come from other projects and stay under their own MIT licences. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Disclaimer

SkyBlock Stats is an independent personal project and is not affiliated with or endorsed by Hypixel, Mojang or Microsoft.

All player statistics come from their respective APIs, and data availability depends on those services.