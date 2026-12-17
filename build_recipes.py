# Make the recipe files from the NEU repo (MIT licence):
#   forge_recipes.json - every forge recipe (forge page)
#   craft_recipes.json - every crafting table recipe (craft vs buy page)
#   bits_shop.json     - Elizabeth's bits shop (bits page)
#   item_skins.json    - every head skin (Hypixel's item list in the app skips most of them)
#
# Run it when Hypixel adds items: python build_recipes.py
# Downloads the repo once as a zip (~25 MB), keeps only what the app needs.

import base64
import io
import json
import os
import re
import sys
import zipfile

import httpx

REPO_ZIP = "https://codeload.github.com/NotEnoughUpdates/NotEnoughUpdates-REPO/zip/refs/heads/master"
HERE = os.path.dirname(os.path.abspath(__file__))
FORGE_FILE = os.path.join(HERE, "forge_recipes.json")
CRAFT_FILE = os.path.join(HERE, "craft_recipes.json")
BITS_FILE = os.path.join(HERE, "bits_shop.json")
SKINS_FILE = os.path.join(HERE, "item_skins.json")
GRID_SLOTS = ["A1", "A2", "A3", "B1", "B2", "B3", "C1", "C2", "C3"]
BITS_SHOP = "ELIZABETH_NPC"


def clean_name(name):
    # "§5Refined Mithril" -> "Refined Mithril"
    return re.sub("§.", "", name).strip()


def parse_requirements(craft_text):
    # "Requires: Mithril X & HotM 5" -> hotm 5, [("Mithril", 10)]
    hotm, collections = 0, []
    text = craft_text.replace("Requires:", "").strip()
    for part in text.split("&"):
        part = part.strip()
        match = re.fullmatch(r"HotM (\d+)", part)
        if match:
            hotm = int(match.group(1))
            continue
        match = re.fullmatch(r"(.+) ([IVXL]+)", part)
        if match:
            collections.append([match.group(1), roman_to_int(match.group(2))])
    return hotm, collections


def roman_to_int(text):
    values = {"I": 1, "V": 5, "X": 10, "L": 50}
    total = 0
    for index, letter in enumerate(text):
        value = values[letter]
        if index + 1 < len(text) and values[text[index + 1]] > value:
            total -= value
        else:
            total += value
    return total


def add_entry(inputs, entry):
    # "NULL_BLADE:3" added to the inputs dict
    if not entry:
        return
    item_id, _, count = entry.rpartition(":")
    if item_id == "":
        return
    inputs[item_id] = inputs.get(item_id, 0) + float(count)


def read_grid(grid):
    # 3x3 crafting grid -> {item id: how many}
    inputs = {}
    for slot in GRID_SLOTS:
        add_entry(inputs, grid.get(slot, ""))
    return inputs


def read_forge(item):
    recipes = []
    for recipe in item.get("recipes", []):
        if recipe.get("type") != "forge":
            continue
        inputs = {}
        for entry in recipe.get("inputs", []):
            add_entry(inputs, entry)
        hotm, collections = parse_requirements(item.get("crafttext", ""))
        recipes.append({
            "id": recipe.get("overrideOutputId") or item["internalname"],
            "name": clean_name(item.get("displayname", item["internalname"])),
            "count": recipe.get("count", 1),
            "inputs": inputs,
            "duration": recipe.get("duration", 0),     # seconds, before Quick Forge
            "hotm": hotm,
            "collections": collections,
            "requires": item.get("crafttext", ""),
        })
    return recipes


def read_craft(item, crafts):
    # older items keep their grid in "recipe", newer ones in "recipes" with type "crafting"
    grids = []
    if isinstance(item.get("recipe"), dict):
        grids.append((item["internalname"], item["recipe"]))
    for recipe in item.get("recipes", []):
        if recipe.get("type") == "crafting":
            grids.append((recipe.get("overrideOutputId") or item["internalname"], recipe))
    for output_id, grid in grids:
        inputs = read_grid(grid)
        if output_id in crafts or not inputs:
            continue                       # first recipe wins
        crafts[output_id] = {"count": int(grid.get("count") or 1), "inputs": inputs}


def read_bits_shop(item, enrichments):
    shop = []
    for recipe in item.get("recipes", []):
        if recipe.get("type") != "npc_shop":
            continue
        bits = 0
        extra = {}
        for entry in recipe.get("cost", []):
            if entry.startswith("SKYBLOCK_BIT:"):
                bits = int(entry.split(":")[1])
            else:
                add_entry(extra, entry if ":" in entry else entry + ":1")
        if bits == 0:
            continue
        # NEU lists one "Accessory Enrichment"; in game each kind is its own item
        if recipe["result"] == "ACCESSORY_ENRICHMENT":
            for enrichment in enrichments:
                shop.append({"id": enrichment, "bits": bits, "extra": extra})
        else:
            shop.append({"id": recipe["result"], "bits": bits, "extra": extra})
    return shop


def get_skin_url(item):
    # player head items keep their skin in the NBT as base64 JSON; None for anything else
    match = re.search(r'Value:\\?"([A-Za-z0-9+/=]+)\\?"', item.get("nbttag", ""))
    if match is None:
        return None
    try:
        textures = json.loads(base64.b64decode(match.group(1)))
        return textures["textures"]["SKIN"]["url"]
    except (KeyError, ValueError, TypeError):
        return None


# NEU items have no category field.
MINION_GROUPS = {
    "Farming": "CACTUS CARROT CHICKEN COCOA COW FLOWER MELON MUSHROOM NETHER_WARTS PIG POTATO "
               "PUMPKIN RABBIT SHEEP SUGAR_CANE SUNFLOWER WHEAT",
    "Mining": "COAL COBBLESTONE COPPER DIAMOND EMERALD ENDER_STONE GLOWSTONE GOLD GRAVEL HARD_STONE "
              "ICE IRON LAPIS MITHRIL MYCELIUM OBSIDIAN QUARTZ REDSTONE RED_SAND SAND SNOW",
    "Combat": "BLAZE CAVESPIDER CREEPER ENDERMAN GHAST INFERNO MAGMA_CUBE REVENANT SKELETON SLIME "
              "SPIDER SVEN TARANTULA VAMPIRE VOIDLING ZOMBIE",
    "Foraging": "ACACIA BIRCH DARK_OAK JUNGLE OAK SPRUCE",
    "Fishing": "CLAY COD FISHING LILY_PAD PUFFERFISH SALMON SPONGE SQUID TROPICAL_FISH",
}


def get_recipe_id(recipe):
    return recipe["id"]


def main():
    if len(sys.argv) > 1:
        source = sys.argv[1]
    else:
        print("downloading NEU repo...")
        source = io.BytesIO(httpx.get(REPO_ZIP, timeout=120, follow_redirects=True).content)
    categories = {}
    for group, keys in MINION_GROUPS.items():
        for candidate_key in keys.split():
            categories[candidate_key] = group
    minions = {}
    forge, crafts, shop_item, enrichments, all_skins = [], {}, None, [], {}
    with zipfile.ZipFile(source) as repo:
        for path in repo.namelist():
            if "/items/" not in path or not path.endswith(".json"):
                continue
            item = json.loads(repo.read(path))
            item_id = item.get("internalname", "")
            forge += read_forge(item)
            read_craft(item, crafts)
            if item_id == BITS_SHOP:
                shop_item = item
            if item_id.startswith("TALISMAN_ENRICHMENT_") and item_id != "TALISMAN_ENRICHMENT_SWAPPER":
                enrichments.append(item_id)
            skin_url = get_skin_url(item)
            match = re.fullmatch(r"(.+)_GENERATOR_([0-9]+)", item_id)
            if match:
                key, tier = match.groups()
                entry = minions.setdefault(key, {"category": categories.get(key, "Other"), "max_tier": 0})
                entry["max_tier"] = max(entry["max_tier"], int(tier))
                if tier == "1":
                    entry["name"] = clean_name(item["displayname"]).removesuffix(" I")
                    entry["skin_url"] = skin_url
            if skin_url:
                all_skins[item_id] = skin_url
    enrichments.sort()
    shop = read_bits_shop(shop_item, enrichments) if shop_item else []

    # every head: craft, bits, sacks and the inventory list all use them
    skins = {}
    for item_id in sorted(all_skins):
        skins[item_id] = all_skins[item_id].replace("http://textures.minecraft.net/texture/", "")

    with open(os.path.join(HERE, "minions.json"), "w", encoding="utf-8") as file:
        json.dump(dict(sorted(minions.items())), file, indent=1)

    forge.sort(key=get_recipe_id)
    with open(FORGE_FILE, "w", encoding="utf-8") as file:
        json.dump(forge, file, indent=1)
    with open(CRAFT_FILE, "w", encoding="utf-8") as file:
        json.dump(dict(sorted(crafts.items())), file, separators=(",", ":"))
    with open(BITS_FILE, "w", encoding="utf-8") as file:
        json.dump(shop, file, indent=1)
    with open(SKINS_FILE, "w", encoding="utf-8") as file:
        json.dump(skins, file, separators=(",", ":"))
    print(f"{len(forge)} forge recipes, {len(crafts)} crafting recipes, {len(shop)} bits shop items, "
          f"{len(skins)} head skins")


if __name__ == "__main__":
    main()
