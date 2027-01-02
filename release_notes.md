Desktop app for checking Hypixel SkyBlock stats: profiles, networth, loadouts, HotM / HotF, inventory, accessories, pets, dungeons, slayer, collections, minions, farming and the Garden, forge profits, craft vs buy, the bits shop, an auction house viewer and comparing two players.

## How to install
1. **Windows:** download **`Skyglass-win-Setup.exe`** from the files below. That's the only file you need. The rest are for updates.
2. Run it. Windows may say **"Windows protected your PC"** because the app isn't code-signed (that costs money). Click **More info**, then **Run anyway**.
3. Type a Minecraft name and go.

**Linux:** download the **`.AppImage`** file instead, make it runnable (right-click → Properties → Permissions → Allow executing as program, or `chmod +x Skyglass*.AppImage`) and double-click it.

**Updates:** the app updates itself. When a new version is out, a bar shows up at the top, click it.

## Is it safe?
- All the code is public in this repo. Every download here is built from that code by GitHub Actions, not on someone's PC.
- No Minecraft login, no session ID, no API key needed. It only reads public Hypixel data, the same as SkyCrypt.

## What's new in v1.2.0
- **Mining page** (SKILLS > Mining): your Heart of the Mountain tier, tokens, Peak of the Mountain, pickaxe ability, all three powders and the full HotM tree, every preset, your best mining armour / equipment / drills, Crystal Hollows (pass, Nucleus runs, all 12 crystals, Goblin King quests, statues, precursor parts), Glacite Tunnels (mineshafts, fossils, corpses), the forge with a progress bar and finish time for every slot, and today's Sky Mall buff. Hover anything to see what it means.
- **Skill level caps fixed:** Farming, Taming and Foraging no longer show levels you haven't unlocked yet. Farming past 50 needs Anita's cap upgrades, Taming needs pets given to George. If you have the XP but not the cap, the hover tells you how to raise it.
- **Social fixed:** Social XP is shared by the whole coop, so it's added up for everyone now (it showed too low for coop players).
- **Dungeons look better:** a Catacombs level ring with secrets per run, total runs, best floors and your class average, and a coloured tile for each class with your selected one lit up.
- The Blaze pet picture was a white cube, it's a proper blaze head now.
- The update bar's "what's new" box wraps its text instead of running across the whole screen.

## v1.1.9
- **Daily reset timer** in the top bar next to the mayor: counts down to Hypixel's daily reset (midnight US Eastern time, when things like Fetchur's item change). Hover it to see when that is in your own time. It follows US summer time by itself and works offline.

## v1.1.8
- **Inventory tidy-up:** every part of the Inventory section (Backpack, Ender Chest, Accessory Bag, Sacks, Wardrobe...) now uses the same slot size as your inventory. Anything bigger than one inventory shows one page at a time with **Previous / Page x of y / Next** (Backpack keeps its numbered bag buttons). The side list's pictures are all one size and Sacks Bag has a picture.
- **Fishing Bag removed:** Hypixel's API never sends it, so the button could never work.
- **Sidebar icons** next to every page. Overview shows the player you searched's own head.
- **Mayor faces** next to the mayor and the election leader in the top bar, and the light / dark button has a proper gold sun and blue moon.
- **Smoother drop-downs:** rows no longer jump or squash while a drop-down opens or closes, the Compare arrow sits right next to "N differences", and drop-down box arrows flip up while the list is open.
- Switches are easier to see, their hover box fits the label, and Previous / Next buttons no longer stretch across the whole row.
- Minion tiers show in Roman numerals (I to XII), like in-game.
- The "Enter a username" note next to Refresh is gone (the search box already says it).

## v1.1.7
- **Farming page** (new SKILLS group in the menu): Jacob's contests with every medal you've won, Anita's perks and medals left to spend, a crop table (milestone tier, crop upgrade, personal best, contests, best medal), your Garden (level, visitors served, composter, upgrades, greenhouse, the 5 x 5 plot grid) and Garden chips. Hover anything to see what it means. The Garden only loads when you open the page.
- **Auction House viewer** (MONEY > Auction House): search an item and see every BIN and auction for it, cheapest first, ending soon or priciest. Hover a listing for the real item lore, click it to copy the `/viewauction` command for in-game chat. Reads Hypixel's own AH list, no key used.
- **Sidebar in scroll order:** the sections of the main page come first in the order you scroll through them, then the pages that open on their own (Skills, Money, Compare), so the highlight no longer jumps around.
- **Update bar:** hovering it now shows only what's new since your version, not the whole release page.
- Forge and Bits cards share one design under the hood (no visible change).

## v1.1.6
- **Recomb notes:** if your accessory is recombobulated, Cheapest MP and Missing Upgrades now tell you what you'd get swapping it as is and what you get once you recomb the new one too.
- **Missing Upgrades** no longer lists upgrades that give 0 or less magical power, and free upgrades (selling yours pays for the next tier) sort properly.
- **Cheapest MP** rows show the item pictures (they were 2-letter placeholders) and the card no longer has an empty block under the list.
- **Faster:** player heads load in the background and pop in a moment later instead of holding up the search, resizing the window is smoother, the "Show ..." lists are only built when you open them and inventories decode about 3x faster.
- **Dusk sky** behind the pages, with a few stars in dark mode.
- Compare no longer shows pictures or picks from the previous player.
- Closing the app no longer leaves it running in the background, a failed update shows an error instead of hanging on "Restarting...", and you can't start the same update twice.
- Settings are saved safely, so a crash while saving can't reset them.
- No more box symbols in some item names (like Campfire badges), and negative coin amounts show as -2.5M.
- The mayor no longer retries more and more often while you're offline.

## v1.1.5
- **Cheapest MP crafts too:** when crafting the top tier up from the one you have is cheaper than selling yours and buying it, the list says so, with both prices. It checks the recipe's requirements (slayer level, HotM, collections), and if you're missing one it tells you which.
- **Missing Upgrades** does the same for the next tier up (hover a tile for both prices).
- **Fits any screen:** on big monitors the page stays a sensible width in the middle instead of stretching; on small or short windows the menu and banner shrink so everything still fits.
- **Auto UI size** in Settings: picks the size for your screen (bigger on 1440p and 4K).
- **All app files in one folder:** `%LOCALAPPDATA%\Skyglass\data` on Windows, `~/.local/share/Skyglass` on Linux. Your settings and last search move there by themselves on the first start.
- Linux: the unpacked copy now lives in `~/.local/share/Skyglass/app` (the old one in `~/.cache/Skyglass` gets removed).
- Crown of Avarice: a skinned crown keeps its skin's value in networth.

## v1.1.4
- **Linux starts much faster:** the first start after installing or updating copies the app out of the AppImage (into `~/.cache/Skyglass`, about 280 MB), every start after that runs the copy. Still updates itself.
- **Fresh game data every day:** minions, recipes, the bits shop and HotM / HotF layouts update by themselves once a day, no new version needed.
- **Cheapest MP** works like SkyHelper's MP Calculator: each accessory straight to its top tier after selling yours, plus recombobulators and free ones in storage.
- New top tiers count properly (Wolf Artifact, Fish Affinity Heirloom), so they're no longer suggested when you already have them.
- Networth counts farming and hunting toolkits again.
- The old Fishing Minion (can't be made any more) and the Bingo pet (Bingo profiles only) are no longer suggested.
- Clearer descriptions on the accessory lists.

## v1.1.3
- Update checks use plain download links instead of GitHub's API, so they can't get blocked (GitHub only allows 60 API calls an hour per internet connection, shared by everyone on the same wifi).

## v1.1.2
- **Linux download:** an AppImage that updates itself, like the Windows app.
- "Follow Windows" theme is "Follow system" on Linux and reads the desktop's light / dark setting.

## v1.1.1
- HotM trees: powder spent upgrading the Core of the Mountain now counts as used.

## v1.1.0
- **Compare:** put any player next to another one. Shows every difference in gear, loadouts, HotM / HotF, stats, skills and museum. Weapons, tools and pets each have a search box.
- HotM / HotF trees on loadouts (click the arrow on the HotM / HotF box), with powder earned, used and left.
- The loadout you're wearing no longer shows empty armour. Cleaner drop-down boxes.

Found a bug? Open an issue on this repo or tell me in the guild.