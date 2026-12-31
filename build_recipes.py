# Make the recipe files from the NEU repo (MIT licence):
#   forge_recipes.json - every forge recipe (forge page)
#   craft_recipes.json - every crafting table recipe (craft vs buy page)
#   item_sources.json  - other ways to get items on the craft page
#   bits_shop.json     - Elizabeth's bits shop (bits page)
#   item_skins.json    - every head skin (Hypixel's item list in the app skips most of them)
#   skill_trees.json   - where each HotM / HotF perk sits on the grid (loadouts page)
#   museum_sets.json   - the pieces in each museum armour set (compare page)
#   garden.json        - garden levels, crop milestones, visitors, plots, barn skins (farming page)
#
# Run it when Hypixel adds items: python build_recipes.py
# Or use a local copy: python build_recipes.py path/to/neu_repo.zip
# Downloads the repo once as a zip (~25 MB), keeps only what the app needs.

import base64
import hashlib
import io
import json
import re
import sys
import time
import zipfile

from api import download_neu_repo
from neu_data import DATA_FILES, VERSION_FILE
from paths import get_code_path

FORGE_FILE = get_code_path("forge_recipes.json")
CRAFT_FILE = get_code_path("craft_recipes.json")
SOURCES_FILE = get_code_path("item_sources.json")
BITS_FILE = get_code_path("bits_shop.json")
SKINS_FILE = get_code_path("item_skins.json")
TREES_FILE = get_code_path("skill_trees.json")
MUSEUM_FILE = get_code_path("museum_sets.json")
GARDEN_FILE = get_code_path("garden.json")
# parts of NEU's garden.json the farming page reads (costs and tooltips left out)
GARDEN_KEYS = ["garden_exp", "crop_milestones", "visitors", "plots", "barn", "crop_upgrades", "composter_upgrades"]
# NEU layout file and the key inside it, per tree name the API uses
TREE_LAYOUTS = {"mining": ("hotmlayout", "hotm"), "foraging": ("hotflayout", "hotf")}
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


def read_craft(item, crafts, sources):
    # older items keep their grid in "recipe", newer ones in "recipes" with type "crafting"
    grids = []
    if isinstance(item.get("recipe"), dict):
        grids.append((item["internalname"], item["recipe"]))
    for recipe in item.get("recipes", []):
        if recipe.get("type") == "crafting":
            grids.append((recipe.get("overrideOutputId") or item["internalname"], recipe))
    for output_id, grid in grids:
        inputs = read_grid(grid)
        if not inputs:
            continue
        recipe = {"count": int(grid.get("count") or 1), "inputs": inputs}
        if item.get("crafttext"):
            recipe["requires"] = item["crafttext"]      # "Requires: Spider Slayer 7"
        if output_id not in crafts:
            crafts[output_id] = recipe
        elif recipe != crafts[output_id]:
            add_source(sources, output_id, "craft", inputs, recipe["count"])


def add_source(sources, item_id, how, inputs, count=1, stars=None):
    recipe = {"how": how, "inputs": inputs}
    if count != 1:
        recipe["count"] = count
    if stars:
        recipe["stars"] = stars
    choices = sources.setdefault(item_id, [])
    if recipe not in choices:
        choices.append(recipe)


def split_stack(entry):
    # Shops and trades can leave off the :1
    item_id, _, count = entry.partition(":")
    if not count:
        return item_id, 1
    amount = float(count)
    if amount.is_integer():
        amount = int(amount)
    return item_id, amount


def read_sources(item, sources, drops):
    for recipe in item.get("recipes", []):
        kind = recipe["type"]
        if kind == "drops":
            for drop in recipe["drops"]:
                drops.add(split_stack(drop["id"])[0])
            continue
        if kind == "katgrade":
            inputs = {recipe["input"]: 1}
            if recipe["coins"]:
                inputs["SKYBLOCK_COIN"] = recipe["coins"]
            costs = recipe["items"]
            output, count = recipe["output"], 1
            kind = "kat"
        elif kind == "npc_shop":
            inputs = {}
            costs = recipe["cost"]
            output, count = split_stack(recipe["result"])
        elif kind == "trade":
            # Use the best available rate for trades with a range
            inputs = {}
            costs = [recipe["cost"]]
            output, count = split_stack(recipe["result"])
        else:
            continue
        for cost in costs:
            item_id, amount = split_stack(cost)
            if kind == "trade":
                amount = recipe.get("min", amount)
            inputs[item_id] = inputs.get(item_id, 0) + amount
        add_source(sources, output, kind, inputs, count)


# Hypixel SkyBlock Wiki, Kuudra armour prestige costs (17 Dec 2026)
# Crimson Essence, Kuudra Teeth and coins, after starring the previous piece
PRESTIGE = {
    "HOT": (150, 10, 2000000),
    "BURNING": (800, 20, 5000000),
    "FIERY": (4500, 50, 10000000),
    "INFERNAL": (25500, 80, 20000000),
}


def add_prestige(repo, sources, drops):
    folder = repo.namelist()[0] + "constants/"
    parents = json.loads(repo.read(folder + "parents.json"))
    costs = json.loads(repo.read(folder + "essencecosts.json"))
    for armour in ("CRIMSON", "AURORA", "TERROR", "HOLLOW", "FERVOR"):
        for piece in ("HELMET", "CHESTPLATE", "LEGGINGS", "BOOTS"):
            base = armour + "_" + piece
            drops.add(base)
            previous = base
            for tier, (essence, teeth, coins) in PRESTIGE.items():
                output = tier + "_" + base
                if output not in parents[base]:
                    raise ValueError("Missing prestige tier " + output)
                cost = costs[previous]
                essence_id = "ESSENCE_" + cost["type"].upper()
                # one cost per star, so the app can start from stars you already have
                stars = []
                for level in range(1, 11):
                    star = {essence_id: cost[str(level)]}
                    for extra in cost["items"].get(str(level), []):
                        add_entry(star, extra)
                    stars.append(star)
                inputs = {previous: 1, essence_id: essence, "KUUDRA_TEETH": teeth, "SKYBLOCK_COIN": coins}
                add_source(sources, output, "prestige", inputs, stars=stars)
                previous = output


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


def add_minion_upgrades(minions, crafts, sources):
    # what each tier costs on top of the tier below (the minion you already have isn't counted)
    for key, entry in minions.items():
        upgrades = {}
        for tier in range(1, entry["max_tier"] + 1):
            item_id = f"{key}_GENERATOR_{tier}"
            inputs = None
            if item_id in crafts:
                inputs = crafts[item_id]["inputs"]
            elif sources.get(item_id):
                inputs = sources[item_id][0]["inputs"]      # tier 12s come from an NPC shop
            if inputs is None:
                continue
            needed = {}
            for input_id, count in inputs.items():
                if input_id == f"{key}_GENERATOR_{tier - 1}":
                    continue
                if count == int(count):
                    count = int(count)
                needed[input_id] = count
            upgrades[str(tier)] = needed
        entry["upgrades"] = upgrades


def read_trees(repo):
    # only name, grid spot, max level and powder: NEU's lore needs their own maths language
    trees = {}
    for tree, (file_name, key) in TREE_LAYOUTS.items():
        path = f"NotEnoughUpdates-REPO-master/constants/{file_name}.json"
        try:
            perks = json.loads(repo.read(path))[key]["perks"]
        except (KeyError, ValueError):
            continue
        layout = {}
        for perk_id, perk in perks.items():
            layout[perk_id] = {"name": perk["name"], "x": perk["x"], "y": perk["y"],
                               "max": perk["maxLevel"], "powder": perk.get("powder")}
        trees[tree] = layout
    return trees


def read_museum_sets(repo):
    # the museum saves armour by set ("PUMPKIN"), NEU knows its pieces
    path = "NotEnoughUpdates-REPO-master/constants/museum.json"
    try:
        return json.loads(repo.read(path))["sets_to_items"]
    except (KeyError, ValueError):
        return {}


def read_garden(repo):
    path = "NotEnoughUpdates-REPO-master/constants/garden.json"
    try:
        garden = json.loads(repo.read(path))
    except (KeyError, ValueError):
        return {}
    kept = {}
    for key in GARDEN_KEYS:
        if key in garden:
            kept[key] = garden[key]
    return kept


def write_data_version():
    # hash of each data file; "updated" only moves when one changes, so the daily run stays quiet
    version_path = get_code_path(VERSION_FILE)
    try:
        with open(version_path, encoding="utf-8") as file:
            old = json.load(file)
    except (OSError, ValueError):
        old = {"updated": 0, "files": {}}
    hashes = {}
    for name in DATA_FILES:
        with open(get_code_path(name), "rb") as file:
            text = file.read().replace(b"\r\n", b"\n")      # same hash on Windows and Linux
        hashes[name] = hashlib.sha256(text).hexdigest()
    if hashes == old.get("files"):
        return False
    with open(version_path, "w", encoding="utf-8") as file:
        json.dump({"updated": int(time.time()), "files": hashes}, file, indent=1)
    return True


def get_recipe_id(recipe):
    return recipe["id"]


def main():
    if len(sys.argv) > 1:
        source = sys.argv[1]
    else:
        source = io.BytesIO(download_neu_repo())
    categories = {}
    for group, keys in MINION_GROUPS.items():
        for candidate_key in keys.split():
            categories[candidate_key] = group
    minions = {}
    sources, drops, pets, names = {}, set(), set(), {}
    forge, crafts, shop_item, enrichments, all_skins = [], {}, None, [], {}
    with zipfile.ZipFile(source) as repo:
        for path in repo.namelist():
            if "/items/" not in path or not path.endswith(".json"):
                continue
            item = json.loads(repo.read(path))
            item_id = item.get("internalname", "")
            forge += read_forge(item)
            read_craft(item, crafts, sources)
            read_sources(item, sources, drops)
            if ";" in item_id and "[Lvl " in item.get("displayname", ""):
                pets.add(item_id.partition(";")[0])
            # Keep a fallback for names we can't get from the id, like Mossy Cobblestone Wall
            name = clean_name(item.get("displayname", ""))
            if name and ";" not in item_id and "_GENERATOR_" not in item_id and not item_id.startswith("STARRED_"):
                if name.lower() != item_id.replace("_", " ").lower():
                    names[item_id] = name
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
        add_prestige(repo, sources, drops)
        trees = read_trees(repo)
        museum_sets = read_museum_sets(repo)
        garden = read_garden(repo)
    for recipe in sources.pop("ACCESSORY_ENRICHMENT", []):
        for item_id in enrichments:
            sources.setdefault(item_id, []).append(recipe)
    enrichments.sort()
    shop = read_bits_shop(shop_item, enrichments) if shop_item else []

    # every head: craft, bits, sacks and the inventory list all use them
    skins = {}
    for item_id in sorted(all_skins):
        skins[item_id] = all_skins[item_id].replace("http://textures.minecraft.net/texture/", "")

    add_minion_upgrades(minions, crafts, sources)
    with open(get_code_path("minions.json"), "w", encoding="utf-8") as file:
        json.dump(dict(sorted(minions.items())), file, indent=1)

    forge.sort(key=get_recipe_id)
    with open(FORGE_FILE, "w", encoding="utf-8") as file:
        json.dump(forge, file, indent=1)
    with open(CRAFT_FILE, "w", encoding="utf-8") as file:
        json.dump(dict(sorted(crafts.items())), file, separators=(",", ":"))
    with open(SOURCES_FILE, "w", encoding="utf-8") as file:
        for item_id in list(names):
            if item_id not in sources and item_id not in drops and item_id not in crafts:
                del names[item_id]
        data = {"recipes": sources, "drops": sorted(drops), "pets": sorted(pets), "names": names}
        json.dump(data, file, separators=(",", ":"))
    with open(BITS_FILE, "w", encoding="utf-8") as file:
        json.dump(shop, file, indent=1)
    with open(SKINS_FILE, "w", encoding="utf-8") as file:
        json.dump(skins, file, separators=(",", ":"))
    with open(TREES_FILE, "w", encoding="utf-8") as file:
        json.dump(trees, file, indent=1)
    with open(MUSEUM_FILE, "w", encoding="utf-8") as file:
        json.dump(museum_sets, file, indent=1)
    with open(GARDEN_FILE, "w", encoding="utf-8") as file:
        json.dump(garden, file, indent=1)
    changed = write_data_version()
    print(f"{len(forge)} forge recipes, {len(crafts)} crafting recipes, {len(shop)} bits shop items, "
          f"{len(skins)} head skins, {len(sources)} items with extra recipes, {len(drops)} drops, "
          f"{'changed' if changed else 'no changes'}")


if __name__ == "__main__":
    main()
