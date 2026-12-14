# SkyBlock Stats

A desktop app for looking up **Hypixel SkyBlock** player stats, a bit like SkyCrypt but running on your own PC. Built in Python with CustomTkinter, using the Mojang and Hypixel APIs.

**Project Status:** Work in Progress. The backend and most of the GUI are working; more pages are on the way.

**How it's made:** I write the backend (fetching and processing the data) myself as I learn Python. The desktop GUI is built with AI assistance (Claude), so I can focus on the backend.

> "Skyglass" is the app's working name and may change.

## Project Overview

SkyBlock Stats is a personal project I'm developing to improve my Python skills and get practical experience with APIs, data processing and building a real desktop application.

It started as a command-line tool for checking the backend logic. It now has a GUI (built with AI assistance, see above) with pages for gear, accessories, pets, inventory, storage, dungeons and slayer. The command-line version (`Main.py`) still works and is useful for testing the backend.

## Features

### General
- **Player lookup** by Minecraft username (Mojang API), with every SkyBlock profile the player is in.
- **Profile switcher:** the in-game selected profile is marked with ★ and listed first. Switching profiles reuses the downloaded data, so it only takes about a second.
- **Remembers your last search** and shows it straight away on launch, then refreshes it in the background. Your last chosen profile is remembered for each player.
- **Refresh button** to reload everything without losing your current profile.
- **Overview card** on every page: SkyBlock level, skill bars, networth (hover for a breakdown), purse, bank and fairy souls.
- **3D player skin** in the sidebar. Drag it to rotate, double-click to reset.
- **In-game style tooltips:** hover over any item to see its lore. Left-click pins the tooltip so you can select and copy the text.
- **Right-click to copy** names, stats and tooltip text from anywhere in the app.

### Pages
- **Gear:** armour, equipment and active pet, each outlined in its rarity colour.
- **Accessories:** magical power, recombobulated and enriched counts, active and inactive accessories (including ones sitting in your ender chest, backpacks or vault), missing accessories and upgrades, and a cheapest-magical-power list.
- **Pets:** active pet, every pet with its level, duplicates, missing pets and pet score.
- **Inventory:** the 9x4 inventory grid with a Normal / Rift toggle.
- **Storage:** ender chest pages, backpacks, personal vault, bags (accessory bag, potion bag, quiver, sacks) and the wardrobe.
- **Dungeons:** Catacombs level, classes, secrets, and every normal and Master Mode floor with its boss head and run stats (best score, fastest S/S+ runs, most damage and more).
- **Slayer:** each slayer boss with its level and kills per tier.
- **Networth:** item prices and networth calculation (a Python port of SkyHelper-Networth).

### Coming soon
- Collections and Minions pages.
- Comparing your stats and gear with another player.
- A Settings page (API key, Minecraft folder).

## Technologies Used

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| CustomTkinter / Tkinter | Desktop GUI |
| Pillow | Item pictures, the start screen ring and image processing |
| NumPy | Rendering the 3D player skin |
| HTTPX | HTTP requests to the APIs |
| NBTLib | Decoding Minecraft inventory data |
| Mojang API | Usernames to UUIDs, player skins |
| Hypixel API | SkyBlock profiles, items, museum and the SkyBlock texture pack |
| Git & GitHub | Version control |

## Installation and Usage

### 1. Clone the repository

```bash
git clone https://github.com/amartyakundu/skyblock-stats.git
cd skyblock-stats
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. No API key needed

The app doesn't need your own Hypixel API key. Player lookups go through a small backend I run on Cloudflare Workers (the `server/` folder), which holds the key, caches results for a few minutes and limits how many lookups each user can make. Everything else (item data, prices, pictures) is downloaded directly.

### 4. Item pictures (optional)

- Hypixel's SkyBlock texture pack is downloaded automatically the first time the app runs.
- Vanilla item pictures are read from your own Minecraft 26.2 game file; they're never included in this repository. The path is set by `MINECRAFT_JAR` in `textures.py` and currently points to a Prism Launcher install, so change it to match your setup. Without it, some items will show a placeholder instead of a picture.

### 5. Run the app

```bash
python gui.py
```

Run it from inside the project folder. For the command-line version:

```bash
python Main.py
```

**Note:** the app is still in development, so some profiles or missing API data may cause errors.

## Project Structure

```text
skyblock-stats/
├── gui.py             # the desktop app (everything on screen)
├── startscreen.py     # loading screen, runs as its own process
├── skin_render.py     # 3D player skin renderer
├── textures.py        # item pictures, pet heads and player heads
├── storage.py         # saves the last search and chosen profiles
├── Main.py            # gathers all profile data; command-line version
├── api.py             # every internet request (Mojang, my server, prices, NEU)
├── networth.py        # networth calculation (SkyHelper-Networth port)
├── gear.py            # item names, rarity, stars and lore
├── inventory.py       # NBT decoding, inventory and storage
├── accessories.py     # accessories and magical power
├── pets.py            # pets page data
├── skills.py          # skill levels
├── dungeons.py        # Catacombs, classes and floors
├── slayer.py          # slayer bosses
├── formatting.py      # number formatting, colour codes, rarities
├── legacy_items.json  # old Minecraft item numbers to modern names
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

- [x] Choose a GUI framework (CustomTkinter).
- [x] Player search, profile switcher and overview card.
- [x] Gear, Accessories, Pets, Inventory, Storage, Dungeons and Slayer pages.
- [x] Item pictures and in-game tooltips.
- [x] Start screen and remembering the last search.
- [x] 3D player skin.
- [x] Performance work (fewer widgets, faster page building and resizing).
- [ ] Collections and Minions pages.
- [ ] Compare with another player.
- [ ] Settings page.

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
- Mojang for player skins.

## Licence

This project is **source-available**, not open source. It's under the [PolyForm Strict License 1.0.0](LICENSE):

- You can read the code, and download and use the app for free for any non-commercial purpose.
- You can't modify it, build your own project from it, or redistribute it.
- Feature suggestions and bug reports are very welcome. Please open an issue!

Some parts come from other projects and stay under their own MIT licences. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Disclaimer

SkyBlock Stats is an independent personal project and is not affiliated with or endorsed by Hypixel, Mojang or Microsoft.

All player statistics come from their respective APIs, and data availability depends on those services.