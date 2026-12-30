Desktop app for checking Hypixel SkyBlock stats: profiles, networth, loadouts, HotM / HotF, inventory, accessories, pets, dungeons, slayer, collections, minions, forge profits, craft vs buy, the bits shop and comparing two players.

## How to install
1. **Windows:** download **`Skyglass-win-Setup.exe`** from the files below. That's the only file you need. The rest are for updates.
2. Run it. Windows may say **"Windows protected your PC"** because the app isn't code-signed (that costs money). Click **More info**, then **Run anyway**.
3. Type a Minecraft name and go.

**Linux:** download the **`.AppImage`** file instead, make it runnable (right-click → Properties → Permissions → Allow executing as program, or `chmod +x Skyglass*.AppImage`) and double-click it.

**Updates:** the app updates itself. When a new version is out, a bar shows up at the top, click it.

## Is it safe?
- All the code is public in this repo. Every download here is built from that code by GitHub Actions, not on someone's PC.
- No Minecraft login, no session ID, no API key needed. It only reads public Hypixel data, the same as SkyCrypt.

## What's new in v1.1.4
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
