# Work out networth for a SkyBlock profile member.
#
# Prices come from SkyHelper's price list (the same one SkyCrypt uses).
# Networth logic ported from SkyHelper-Networth (MIT, (c) Altpapier):
# https://github.com/Altpapier/SkyHelper-Networth
# The ported parts stay under MIT, see THIRD_PARTY_NOTICES.md.
#
# Gives three numbers like SkyCrypt:
# - networth: everything
# - non-cosmetic networth: skips skins, dyes, runes and cosmetic items
# - unsoulbound networth: only stuff you could actually sell

import gzip
import io
import json
import time

import nbtlib

from forge import get_forge_item_ids
from inventory import decode_inventory_data, get_inventory_items


PRICES_URL = "https://raw.githubusercontent.com/SkyHelperBot/Prices/main/pricesV2.json"
ITEMS_URL = "https://api.hypixel.net/v2/resources/skyblock/items"
PRICES_CACHE_SECONDS = 5 * 60
ITEMS_CACHE_SECONDS = 60 * 60

# Upgrades stuck on an item are worth less than buying them new,
# you can't take them back off and sell them. Numbers from SkyHelper.
APPLICATION_WORTH = {
    "hot_potato_book": 1,
    "fuming_potato_book": 0.6,
    "recombobulator": 0.8,
    "enchantments": 0.85,
    "enchantment_upgrades": 0.8,
    "silex": 0.75,
    "dye": 0.9,
    "master_star": 1,
    "essence": 0.75,
    "gemstone": 1,
    "gemstone_slots": 0.6,
    "gemstone_chambers": 0.9,
    "gemstone_power_scroll": 0.5,
    "reforge": 1,
    "runes": 0.6,
    "soulbound_skins": 0.8,
    "soulbound_pet_skins": 0.8,
    "art_of_war": 0.6,
    "art_of_peace": 0.8,
    "enrichment": 0.5,
    "farming_for_dummies": 0.5,
    "wood_singularity": 0.5,
    "jalapeno_book": 0.8,
    "tuned_transmission": 0.7,
    "mana_disintegrator": 0.8,
    "thunder_in_a_bottle": 0.8,
    "polarvoid_book": 1,
    "divan_powder_coating": 0.8,
    "pocket_sack_in_a_sack": 0.7,
    "ability_scroll": 1,
    "drill_part": 1,
    "rod_part": 1,
    "etherwarp": 1,
    "booster": 0.8,
    "overclocker_3000": 0.9,
    "pet_item": 1,
    "pet_candy": 0.65,
}

# Some enchants are worth even less once applied
ENCHANTMENTS_WORTH = {
    "COUNTER_STRIKE": 0.2,
    "BIG_BRAIN": 0.35,
    "ULTIMATE_INFERNO": 0.35,
    "OVERLOAD": 0.35,
    "ULTIMATE_SOUL_EATER": 0.35,
    "ULTIMATE_FATAL_TEMPO": 0.65,
}

# Enchants that come free with the item
BLOCKED_ENCHANTMENTS = {
    "BONE_BOOMERANG": ["OVERLOAD", "POWER", "ULTIMATE_SOUL_EATER"],
    "DEATH_BOW": ["OVERLOAD", "POWER", "ULTIMATE_SOUL_EATER"],
    "GARDENING_AXE": ["REPLENISH"],
    "GARDENING_HOE": ["REPLENISH"],
    "ADVANCED_GARDENING_AXE": ["REPLENISH"],
    "ADVANCED_GARDENING_HOE": ["REPLENISH"],
}
IGNORED_ENCHANTMENTS = {"SCAVENGER": 5}
# These level up by using the item, so only the level 1 book counts
STACKING_ENCHANTMENTS = ["EXPERTISE", "COMPACT", "ABSORB", "CULTIVATING", "CHAMPION", "HECATOMB", "TOXOPHILITE"]
IGNORE_SILEX = ["PROMISING_SPADE", "PROMISING_AXE"]

TURBO_CROP_UPGRADES = [("TURBO_GOURD", 6, True), ("ENCHANTED_TURBO_GOURD", 7, True)]
# enchant -> [(item that upgrades it, from this level, only once per item?)]
ENCHANTMENT_UPGRADES = {
    "SCAVENGER": [("GOLDEN_BOUNTY", 6, False)],
    "PESTERMINATOR": [("PESTHUNTING_GUIDE", 6, False)],
    "LUCK_OF_THE_SEA": [("GOLD_BOTTLE_CAP", 7, False)],
    "PISCARY": [("TROUBLED_BUBBLE", 7, False)],
    "FRAIL": [("SEVERED_PINCER", 7, False)],
    "SPIKED_HOOK": [("OCTOPUS_TENDRIL", 7, False)],
    "CHARM": [("CHAIN_END_TIMES", 6, False)],
    "SMITE": [("SEVERED_HAND", 7, False)],
    "ENDER_SLAYER": [("ENDSTONE_IDOL", 7, False)],
    "BANE_OF_ARTHROPODS": [("ENSNARED_SNAIL", 7, False)],
    "VENOMOUS": [("FATEFUL_STINGER", 7, False)],
    "THORNS": [("PRICKLY_CREEPER", 4, False)],
    "SCUBA": [("VIBRANT_CORAL", 6, False)],
    "FOREST_PLEDGE": [("WATER_HYACINTH", 6, False)],
    "KARMA": [("FORESTS_FAVOR", 6, False)],
    "STEALTH": [("DISTANT_ECHO", 6, False)],
    "BUTCHER": [("NATURE_SPIRIT", 7, False)],
    "CRITICAL": [("POINTY_EYE", 7, False)],
}
for crop in ("WHEAT", "CARROT", "POTATO", "PUMPKIN", "MELON", "MUSHROOMS", "COCOA",
             "CACTI", "CANE", "WARTS", "SUNFLOWER", "MOONFLOWER", "ROSE"):
    ENCHANTMENT_UPGRADES[f"TURBO_{crop}"] = TURBO_CROP_UPGRADES

MASTER_STARS = ["FIRST_MASTER_STAR", "SECOND_MASTER_STAR", "THIRD_MASTER_STAR",
                "FOURTH_MASTER_STAR", "FIFTH_MASTER_STAR"]

ALLOWED_RECOMBOBULATED_CATEGORIES = ["ACCESSORY", "NECKLACE", "GLOVES", "BRACELET", "BELT", "CLOAK", "VACUUM"]
ALLOWED_RECOMBOBULATED_IDS = [
    "DIVAN_HELMET", "DIVAN_CHESTPLATE", "DIVAN_LEGGINGS", "DIVAN_BOOTS",
    "FERMENTO_HELMET", "FERMENTO_CHESTPLATE", "FERMENTO_LEGGINGS", "FERMENTO_BOOTS",
    "SHADOW_ASSASSIN_CLOAK", "STARRED_SHADOW_ASSASSIN_CLOAK",
]

# Slots whose gem type is saved separately as "<slot>_gem"
GEMSTONE_SLOTS = ["COMBAT", "OFFENSIVE", "DEFENSIVE", "MINING", "UNIVERSAL", "CHISEL"]

# Always counted as cosmetic
COSMETIC_ITEMS = {"ANCIENT_ELEVATOR", "BEDROCK", "CREATIVE_MIND", "DCTR_SPACE_HELM",
                  "DEAD_BUSH_OF_LOVE", "DUECES_BUILDER_CLAY", "GAME_BREAKER", "POTATO_BASKET"}

SOULBOUND_LORE = ["§8§l* §8Co-op Soulbound §8§l*", "§8§l* §8Soulbound §8§l*"]

# reforge name -> the reforge stone it needs
REFORGES = {
    "stiff": "HARDENED_WOOD", "trashy": "OVERFLOWING_TRASH_CAN", "salty": "SALT_CUBE",
    "aote_stone": "AOTE_STONE", "blazing": "BLAZEN_SPHERE", "waxed": "BLAZE_WAX",
    "rooted": "BURROWING_SPORES", "calcified": "CALCIFIED_HEART", "candied": "CANDY_CORN",
    "perfect": "DIAMOND_ATOM", "fleet": "DIAMONITE", "fabled": "DRAGON_CLAW",
    "spiked": "DRAGON_SCALE", "royal": "DWARVEN_TREASURE", "warped": "ENDSTONE_GEODE",
    "coldfusion": "ENTROPY_SUPPRESSOR", "blooming": "FLOWERING_BOUQUET",
    "fanged": "FULL_JAW_FANGING_KIT", "jaded": "JADERALD", "jerry_stone": "JERRY_STONE",
    "magnetic": "LAPIS_CRYSTAL", "earthy": "LARGE_WALNUT", "groovy": "MANGROVE_GEM",
    "fortified": "METEOR_SHARD", "gilded": "MIDAS_JEWEL", "cubic": "MOLTEN_CUBE",
    "moonglade": "MOONGLADE_JEWEL", "lunar": "MOONSTONE", "necrotic": "NECROMANCER_BROOCH",
    "fruitful": "ONYX", "precise": "OPTICAL_LENS", "mossy": "OVERGROWN_GRASS",
    "pitchin": "PITCHIN_KOI", "undead": "PREMIUM_FLESH",
    "blood_soaked": "PRESUMED_GALLON_OF_RED_PAINT", "mithraic": "PURE_MITHRIL",
    "reinforced": "RARE_DIAMOND", "ridiculous": "RED_NOSE", "loving": "RED_SCARF",
    "auspicious": "ROCK_GEMSTONE", "treacherous": "RUSTY_ANCHOR", "headstrong": "SALMON_OPAL",
    "strengthened": "SEARING_STONE", "glistening": "SHINY_PRISM", "bustling": "SKYMART_BROCHURE",
    "spiritual": "SPIRIT_DECOY", "squeaky": "SQUEAKY_TOY", "sunny": "SUNSTONE",
    "suspicious": "SUSPICIOUS_VIAL", "snowy": "TERRY_SNOWGLOBE", "dimensional": "TITANIUM_TESSERACT",
    "ambered": "AMBER_MATERIAL", "beady": "BEADY_EYES", "blessed": "BLESSED_FRUIT",
    "bulky": "BULKY_STONE", "buzzing": "CLIPPED_WINGS", "erudite": "DAEDALUS_NOTES",
    "submerged": "DEEP_SEA_ORB", "renowned": "DRAGON_HORN", "festive": "FROZEN_BAUBLE",
    "giant": "GIANT_TOOTH", "lustrous": "GLEAMING_CRYSTAL", "bountiful": "GOLDEN_BALL",
    "chomp": "KUUDRA_MANDIBLE", "lucky": "LUCKY_DICE", "mantid": "MANTID_CLAW",
    "stellar": "PETRIFIED_STARFALL", "scraped": "POCKET_ICEBERG", "ancient": "PRECURSOR_GEAR",
    "refined": "REFINED_AMBER", "empowered": "SADAN_BROOCH", "withered": "WITHER_BLOOD",
    "glacial": "FRIGID_HUSK", "heated": "HOT_STUFF", "blood_shot": "SHRIVELED_CORNEA",
    "overpriced": "OVERPRICED_DRINK", "deep_fried": "HASHBROWN", "geometric": "GEOMETRIC_ODDITY",
    "thorny": "BLOOMING_THORNS", "sticky": "EXTREMELY_MILD_ADHESIVE", "majestic": "MORNING_DEW",
    "marshy": "MARSHROOM", "oxidizing": "OXIDIZING_SUBSTANCE", "lively": "LIVING_ALLOY",
    "slimy": "SLIMERALD", "polished": "CROSSGUARD_POLISH",
    "dirty": "DIRT_BOTTLE", "moil": "MOIL_LOG", "toil": "TOIL_LOG", "greater_spook": "BOO_STONE",
    "knowledgeable": "WATERMENS_ENCYCLOPEDIA", "tangled": "GORDIAN_KNOT", "slippery": "BLADE_OIL",
}

# ---------- pets ----------
TIERS = ["COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY", "MYTHIC", "DIVINE", "SPECIAL", "VERY_SPECIAL", "ULTIMATE"]
SPECIAL_LEVELS = {"GOLDEN_DRAGON": 200, "JADE_DRAGON": 200, "ROSE_DRAGON": 200}
SOULBOUND_PETS = ["GRANDMA_WOLF", "KUUDRA", "BINGO"]
BLOCKED_CANDY_REDUCE_PETS = ["ENDER_DRAGON", "GOLDEN_DRAGON", "SCATHA", "JADE_DRAGON", "ROSE_DRAGON"]
RARITY_OFFSET = {"COMMON": 0, "UNCOMMON": 6, "RARE": 11, "EPIC": 16, "LEGENDARY": 20,
                 "MYTHIC": 20, "SPECIAL": 20, "VERY_SPECIAL": 20}
# XP needed for each pet level (all rarities share it, starting at their offset)
PET_LEVELS = [
    100, 110, 120, 130, 145, 160, 175, 190, 210, 230, 250, 275, 300, 330, 360, 400, 440, 490, 540, 600, 660, 730, 800,
    880, 960, 1050, 1150, 1260, 1380, 1510, 1650, 1800, 1960, 2130, 2310, 2500, 2700, 2920, 3160, 3420, 3700, 4000,
    4350, 4750, 5200, 5700, 6300, 7000, 7800, 8700, 9700, 10800, 12000, 13300, 14700, 16200, 17800, 19500, 21300,
    23200, 25200, 27400, 29800, 32400, 35200, 38200, 41400, 44800, 48400, 52200, 56200, 60400, 64800, 69400, 74200,
    79200, 84700, 90700, 97200, 104200, 111700, 119700, 128200, 137200, 146700, 156700, 167700, 179700, 192700,
    206700, 221700, 237700, 254700, 272700, 291700, 311700, 333700, 357700, 383700, 411700, 441700, 476700, 516700,
    561700, 611700, 666700, 726700, 791700, 861700, 936700, 1016700, 1101700, 1191700, 1286700, 1386700, 1496700,
    1616700, 1746700, 1886700,
] + [1886700] * 100
XP_TO_LEVEL_100 = {}
for rarity, offset in RARITY_OFFSET.items():
    XP_TO_LEVEL_100[rarity] = sum(PET_LEVELS[offset:offset + 99])


# kept between searches so GitHub/Hypixel aren't asked every time
cached_prices = None
cached_prices_time = 0
cached_items = None
cached_items_time = 0


def get_prices(client):
    #prices api (no key needed)
    global cached_prices, cached_prices_time

    if cached_prices is not None and time.time() - cached_prices_time < PRICES_CACHE_SECONDS:
        return cached_prices

    prices_response = client.get(PRICES_URL)

    if prices_response.status_code != 200:
        raise RuntimeError(f"Prices API Error: {prices_response.status_code}")

    cached_prices = prices_response.json()
    cached_prices_time = time.time()
    return cached_prices


# the only parts of Hypixel's item list the app reads (the rest is ~60% of it)
FORGE_ITEM_IDS = get_forge_item_ids()

ITEM_FIELDS = ("id", "name", "tier", "category", "material", "durability", "item_model",
               "origin", "rift_transferrable", "upgrade_costs", "gemstone_slots")


def slim_item(item):
    slim = {}
    for field in ITEM_FIELDS:
        if field in item:
            slim[field] = item[field]
    if "skin" in item and (item.get("category") == "ACCESSORY" or item["id"] in FORGE_ITEM_IDS):
        slim["skin"] = item["skin"]      # head picture: missing accessories and forge items need it
    return slim


def get_items_info(client):
    #hypixel item list: star costs, gem slots, categories (no key needed)
    global cached_items, cached_items_time

    if cached_items is not None and time.time() - cached_items_time < ITEMS_CACHE_SECONDS:
        return cached_items

    items_response = client.get(ITEMS_URL)

    if items_response.status_code != 200:
        raise RuntimeError(f"Items API Error: {items_response.status_code}")

    new_items = {}
    for current_item in items_response.json().get("items") or []:
        new_items[current_item["id"]] = slim_item(current_item)
    cached_items = new_items
    cached_items_time = time.time()
    return cached_items


def get_extra_attributes(item):
    #all the skyblock info lives inside tag -> ExtraAttributes
    tag = item.get("tag") or {}
    return tag.get("ExtraAttributes") or {}


def to_int(value):
    # some numbers come as text like "5" or "§d5"
    digit_chars = []
    for character in str(value):
        if character.isdigit():
            digit_chars.append(character)
    digits = "".join(digit_chars)
    return int(digits) if digits else 0


def remove_color_codes(text):
    pieces = str(text).split("§")
    suffixes = []
    for gear_piece in pieces[1:]:
        suffixes.append(gear_piece[1:])
    return pieces[0] + "".join(suffixes)


# ================= upgrade handlers =================
# Each handler looks at one kind of upgrade.
# Takes (extra, prices, item), returns how many coins that upgrade adds (0 if none).
# item has: id, base_id, info (from Hypixel's item list), lore, count,
# base_price, soulbound_portion, non_cosmetic


def get_potato_books_value(extra, prices, item):
    # Hot Potato Books: first 10 are normal, the rest (up to 5) are fuming
    potato_count = int(extra.get("hot_potato_count", 0))

    hot_count = min(potato_count, 10)
    fuming_count = potato_count - hot_count

    hot_value = (
        prices.get("HOT_POTATO_BOOK", 0)
        * hot_count
        * APPLICATION_WORTH["hot_potato_book"]
    )
    fuming_value = (
        prices.get("FUMING_POTATO_BOOK", 0)
        * fuming_count
        * APPLICATION_WORTH["fuming_potato_book"]
    )

    return hot_value + fuming_value


def get_recomb_value(extra, prices, item):
    # Recombobulator: rarity_upgrades is 1 if the item was recombed
    if int(extra.get("rarity_upgrades", 0)) == 0:
        return 0

    # item_tier means the rarity came from somewhere else (e.g. dungeon drops)
    if extra.get("item_tier") is not None:
        return 0

    # only count it where SkyHelper does: enchanted items, accessories, equipment and a few others
    category = item["info"].get("category")
    last_lore_line = item["lore"][-1] if item["lore"] else ""
    can_be_recombed = (
        len(extra.get("enchantments") or {}) > 0
        or category in ALLOWED_RECOMBOBULATED_CATEGORIES
        or item["id"] in ALLOWED_RECOMBOBULATED_IDS
        or "ACCESSORY" in last_lore_line
        or "HATCESSORY" in last_lore_line
    )
    if not can_be_recombed:
        return 0

    worth = APPLICATION_WORTH["recombobulator"]
    if item["id"] == "BONE_BOOMERANG":
        worth *= 0.5

    return prices.get("RECOMBOBULATOR_3000", 0) * worth


def get_pickonimbus_value(extra, prices, item):
    # used pickonimbus is worth less: 2000 durability = full price
    if item["id"] != "PICKONIMBUS" or "pickonimbus_durability" not in extra:
        return 0

    durability = int(extra["pickonimbus_durability"])
    if durability >= 2000:
        return 0

    return item["base_price"] * (durability / 2000 - 1)


def get_midas_value(extra, prices, item):
    # max-bid midas weapons have their own price
    midas = {
        "MIDAS_SWORD": (50_000_000, "MIDAS_SWORD_50M"),
        "STARRED_MIDAS_SWORD": (250_000_000, "STARRED_MIDAS_SWORD_250M"),
        "MIDAS_STAFF": (100_000_000, "MIDAS_STAFF_100M"),
        "STARRED_MIDAS_STAFF": (500_000_000, "STARRED_MIDAS_STAFF_500M"),
    }
    if item["id"] not in midas:
        return 0

    max_bid, price_id = midas[item["id"]]
    paid = int(extra.get("winning_bid", 0)) + int(extra.get("additional_coins", 0))
    if paid >= max_bid and prices.get(price_id):
        item["base_price"] = prices[price_id]

    return 0


def get_avarice_value(extra, prices, item):
    # crown of avarice is worth more the more coins it collected (up to 1B)
    collected = int(extra.get("collected_coins", 0))
    if collected <= 0:
        return 0

    zero_price = prices.get("CROWN_OF_AVARICE", 0)
    billion_price = prices.get("CROWN_OF_AVARICE_1B", 0)
    collected = min(collected, 1_000_000_000)
    item["base_price"] = zero_price + (billion_price - zero_price) * (collected / 1_000_000_000)

    return 0


def get_enchanted_book_value(extra, prices, item):
    # an enchanted book is worth its enchants (full price if it only has one)
    enchantments = extra.get("enchantments") or {}
    if item["id"] != "ENCHANTED_BOOK" or not enchantments:
        return 0

    worth = 1 if len(enchantments) == 1 else APPLICATION_WORTH["enchantments"]
    book_price = 0
    for name, level in enchantments.items():
        book_price += prices.get(f"ENCHANTMENT_{str(name).upper()}_{int(level)}", 0) * worth

    if book_price:
        item["base_price"] = book_price

    return 0


def get_enchantments_value(extra, prices, item):
    #enchantments on an item (books are handled above)
    enchantments = extra.get("enchantments") or {}
    if item["id"] == "ENCHANTED_BOOK" or not enchantments:
        return 0

    total = 0
    used_once_upgrades = set()
    for name, level in enchantments.items():
        name = str(name).upper()
        level = int(level)

        if name in BLOCKED_ENCHANTMENTS.get(item["id"], []):
            continue
        if IGNORED_ENCHANTMENTS.get(name) == level:
            continue
        if name in STACKING_ENCHANTMENTS:
            level = 1

        # efficiency above 5 needs Sil Ex
        if name == "EFFICIENCY" and level >= 6 and item["id"] not in IGNORE_SILEX:
            silex_count = level - (6 if item["id"] == "STONK_PICKAXE" else 5)
            if silex_count > 0:
                total += prices.get("SIL_EX", 0) * silex_count * APPLICATION_WORTH["silex"]

        for upgrade_item, from_level, once_per_item in ENCHANTMENT_UPGRADES.get(name, []):
            if level >= from_level and not (once_per_item and upgrade_item in used_once_upgrades):
                total += prices.get(upgrade_item, 0) * APPLICATION_WORTH["enchantment_upgrades"]
                if once_per_item:
                    used_once_upgrades.add(upgrade_item)

        worth = ENCHANTMENTS_WORTH.get(name, APPLICATION_WORTH["enchantments"])
        total += prices.get(f"ENCHANTMENT_{name}_{level}", 0) * worth

    return total


def get_counted_upgrade_value(extra, prices, key, price_id, worth_name):
    # shared by all the "applied N times" upgrades below
    count = to_int(extra.get(key, 0))
    if count <= 0:
        return 0
    return prices.get(price_id, 0) * count * APPLICATION_WORTH[worth_name]


def get_simple_upgrades_value(extra, prices, item):
    #books and items you apply a few times
    total = 0
    total += get_counted_upgrade_value(extra, prices, "art_of_war_count", "THE_ART_OF_WAR", "art_of_war")
    total += get_counted_upgrade_value(extra, prices, "artOfPeaceApplied", "THE_ART_OF_PEACE", "art_of_peace")
    total += get_counted_upgrade_value(extra, prices, "farming_for_dummies_count", "FARMING_FOR_DUMMIES", "farming_for_dummies")
    total += get_counted_upgrade_value(extra, prices, "wood_singularity_count", "WOOD_SINGULARITY", "wood_singularity")
    total += get_counted_upgrade_value(extra, prices, "jalapeno_count", "JALAPENO_BOOK", "jalapeno_book")
    total += get_counted_upgrade_value(extra, prices, "tuned_transmission", "TRANSMISSION_TUNER", "tuned_transmission")
    total += get_counted_upgrade_value(extra, prices, "mana_disintegrator_count", "MANA_DISINTEGRATOR", "mana_disintegrator")
    total += get_counted_upgrade_value(extra, prices, "polarvoid", "POLARVOID_BOOK", "polarvoid_book")
    total += get_counted_upgrade_value(extra, prices, "sack_pss", "POCKET_SACK_IN_A_SACK", "pocket_sack_in_a_sack")
    total += get_counted_upgrade_value(extra, prices, "levelable_overclocks", "OVERCLOCKER_3000", "overclocker_3000")

    # these are on/off, not counted
    if to_int(extra.get("divan_powder_coating", 0)) > 0:
        total += prices.get("DIVAN_POWDER_COATING", 0) * APPLICATION_WORTH["divan_powder_coating"]
    if extra.get("talisman_enrichment"):
        total += prices.get("ACCESSORY_ENRICHMENT", 0) * APPLICATION_WORTH["enrichment"]
    if extra.get("ethermerge"):
        total += prices.get("ETHERWARP_CONDUIT", 0) * APPLICATION_WORTH["etherwarp"]
    if extra.get("power_ability_scroll"):
        total += prices.get(str(extra["power_ability_scroll"]), 0) * APPLICATION_WORTH["gemstone_power_scroll"]

    # pulse ring: every 50k thunder charge is one Thunder in a Bottle
    if item["id"] == "PULSE_RING" and to_int(extra.get("thunder_charge", 0)) > 0:
        bottles = min(to_int(extra["thunder_charge"]), 5_000_000) // 50_000
        total += prices.get("THUNDER_IN_A_BOTTLE", 0) * bottles * APPLICATION_WORTH["thunder_in_a_bottle"]

    return total


def get_parts_value(extra, prices, item):
    #ability scrolls, drill parts, rod parts, boosters
    total = 0

    for scroll in extra.get("ability_scroll") or []:
        total += prices.get(str(scroll).upper(), 0) * APPLICATION_WORTH["ability_scroll"]

    for part_type in ("drill_part_upgrade_module", "drill_part_fuel_tank", "drill_part_engine"):
        if extra.get(part_type):
            total += prices.get(str(extra[part_type]).upper(), 0) * APPLICATION_WORTH["drill_part"]

    for part_type in ("line", "hook", "sinker"):
        part = extra.get(part_type)
        if isinstance(part, dict) and part.get("part"):
            part_value = prices.get(str(part["part"]).upper(), 0) * APPLICATION_WORTH["rod_part"]
            total += part_value
            if part.get("donated_museum"):
                item["soulbound_portion"] += part_value

    booster_tiers = extra.get("booster_tiers") or {}
    if booster_tiers:
        for booster, tier in booster_tiers.items():
            booster = str(booster).upper()
            booster_ids = [f"{booster}_BOOSTER"]
            lower_ids = []
            for step in range(1, int(tier)):
                lower_ids.append(f"{booster}_BOOSTER_{TIERS[step]}")
            booster_ids += lower_ids
            for booster_id in booster_ids:
                booster_price = prices.get(booster_id, 0)
                if not booster_price and booster_id.endswith("_BOOSTER"):
                    booster_price = prices.get(f"{booster_id}_COMMON", 0)
                total += booster_price * APPLICATION_WORTH["booster"]
    else:
        for booster in extra.get("boosters") or []:
            total += prices.get(f"{str(booster).upper()}_BOOSTER", 0) * APPLICATION_WORTH["booster"]

    return total


def get_new_year_cake_bag_value(extra, prices, item):
    #cake bag: add up every cake inside
    cake_bag_data = extra.get("new_year_cake_bag_data")
    if cake_bag_data is None:
        return 0

    try:
        raw = cake_bag_data.tobytes() if hasattr(cake_bag_data, "tobytes") else bytes(cake_bag_data)
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as nbt_file:
            nbt_data = nbtlib.File.parse(nbt_file)
    except (ValueError, OSError, EOFError):
        return 0

    root = nbt_data.get("", nbt_data)
    total = 0
    for cake in root.get("i") or []:
        year = get_extra_attributes(cake).get("new_years_cake")
        if year is not None:
            total += prices.get(f"NEW_YEAR_CAKE_{int(year)}", 0)

    return total


def get_upgrade_level(extra):
    # stars: older items use dungeon_item_level, newer ones upgrade_level
    return max(to_int(extra.get("dungeon_item_level", 0)), to_int(extra.get("upgrade_level", 0)))


def get_essence_stars_value(extra, prices, item):
    #stars 1-5 cost essence (and sometimes items), list comes from Hypixel's item list
    upgrade_costs = item["info"].get("upgrade_costs") or []
    level = get_upgrade_level(extra)
    if not upgrade_costs or level <= 0:
        return 0

    total = 0
    for star_costs in upgrade_costs[:level]:
        for cost in star_costs:
            if cost.get("essence_type"):
                price = prices.get(f"ESSENCE_{cost['essence_type']}", 0)
                total += cost.get("amount", 0) * price * APPLICATION_WORTH["essence"]
            else:
                total += cost.get("amount", 0) * prices.get(cost.get("item_id"), 0)

    return total


def get_master_stars_value(extra, prices, item):
    #stars 6-10 are master stars
    upgrade_costs = item["info"].get("upgrade_costs")
    level = get_upgrade_level(extra)
    if not upgrade_costs or level <= 5 or len(upgrade_costs) > 5:
        return 0

    master_star_count = min(level - 5, 5)
    total = 0
    for star_id in MASTER_STARS[:master_star_count]:
        total += prices.get(star_id, 0) * APPLICATION_WORTH["master_star"]

    return total


def get_gemstones_value(extra, prices, item):
    #gemstones in the item's slots (+ unlocked slots on divan/kuudra armour)
    gems_data = extra.get("gems") or {}
    slots = item["info"].get("gemstone_slots") or []
    if not gems_data or not slots:
        return 0

    gems_left = {}
    for candidate_key, gem_value in gems_data.items():
        gems_left[str(candidate_key)] = gem_value
    has_unlocked_list = "unlocked_slots" in gems_left
    unlocked_list = []
    for candidate_slot in gems_left.pop("unlocked_slots", None) or []:
        unlocked_list.append(str(candidate_slot))

    unlocked_slots = []
    gems = []
    for slot in slots:
        slot_type = slot["slot_type"]

        if slot.get("costs") and unlocked_list:
            for index, unlocked in enumerate(unlocked_list):
                if unlocked.startswith(slot_type):
                    unlocked_slots.append(slot_type)
                    unlocked_list.pop(index)
                    break
        if not slot.get("costs"):
            unlocked_slots.append(slot_type)

        key = None
        for candidate_key in gems_left:
            if candidate_key.startswith(slot_type) and not candidate_key.endswith("_gem"):
                key = candidate_key
                break
        if key is None:
            continue

        value = gems_left[key]
        quality = value.get("quality") if isinstance(value, dict) else value
        gem_type = gems_left.get(f"{key}_gem") if slot_type in GEMSTONE_SLOTS else slot_type
        gems.append((str(quality), str(gem_type)))
        del gems_left[key]
        if slot.get("costs") and not has_unlocked_list:
            unlocked_slots.append(slot_type)

    total = 0

    # divan + kuudra armour: unlocking the slots costs money too
    base_id = item["base_id"]
    divan_ids = []
    for gear_piece in ("HELMET", "CHESTPLATE", "LEGGINGS", "BOOTS", "PENDANT"):
        divan_ids.append(f"DIVAN_{gear_piece}")
    is_divans = base_id in divan_ids
    is_kuudra_armor = False
    for armor in ("AURORA", "CRIMSON", "TERROR", "HOLLOW", "FERVOR"):
        for gear_piece in ("HELMET", "CHESTPLATE", "LEGGINGS", "BOOTS"):
            if (base_id.endswith(f"{armor}_{gear_piece}")
                    and base_id.split("_")[0] in ("HOT", "FIERY", "BURNING", "INFERNAL", armor)):
                is_kuudra_armor = True
                break
        if is_kuudra_armor:
            break
    if is_divans or is_kuudra_armor:
        worth = APPLICATION_WORTH["gemstone_chambers"] if is_divans else APPLICATION_WORTH["gemstone_slots"]
        slots_left = list(slots)
        for unlocked in unlocked_slots:
            slot = None
            for candidate_slot in slots_left:
                if candidate_slot["slot_type"] == unlocked:
                    slot = candidate_slot
                    break
            if slot is None:
                continue
            slot_cost = 0
            for cost in slot.get("costs") or []:
                if cost.get("type") == "COINS":
                    slot_cost += cost.get("coins", 0)
                elif cost.get("type") == "ITEM":
                    slot_cost += prices.get(cost["item_id"].upper(), 0) * cost.get("amount", 0)
            total += slot_cost * worth
            slots_left.remove(slot)

    for quality, gem_type in gems:
        total += prices.get(f"{quality}_{gem_type}_GEM".upper(), 0) * APPLICATION_WORTH["gemstone"]

    return total


def get_reforge_value(extra, prices, item):
    #reforge stone (accessory reforges are free so they don't count)
    reforge = extra.get("modifier")
    if not reforge or item["info"].get("category") == "ACCESSORY":
        return 0

    stone = REFORGES.get(str(reforge))
    if stone is None:
        return 0

    return prices.get(stone, 0) * APPLICATION_WORTH["reforge"]


def get_dye_value(extra, prices, item):
    #armour dye (cosmetic)
    dye = extra.get("dye_item")
    if not dye:
        return 0
    return prices.get(str(dye).upper(), 0) * APPLICATION_WORTH["dye"]


def get_rune_value(extra, prices, item):
    #rune applied to an item (cosmetic)
    runes = extra.get("runes") or {}
    if not runes or item["id"].startswith("RUNE"):
        return 0

    rune_type, rune_tier = next(iter(runes.items()))
    return prices.get(f"RUNE_{rune_type}_{int(rune_tier)}", 0) * APPLICATION_WORTH["runes"]


def get_soulbound_skin_value(extra, prices, item):
    #a soulbound skin can't be sold on its own, so it counts here (cosmetic)
    skin = extra.get("skin")
    if not skin or str(skin) in item["id"] or not is_soulbound(item):
        return 0
    return prices.get(str(skin), 0) * APPLICATION_WORTH["soulbound_skins"]


# Every handler goes in this list, get_item_value runs them all (same order as SkyHelper)
HANDLERS = [
    get_pickonimbus_value,
    get_midas_value,
    get_avarice_value,
    get_enchanted_book_value,
    get_enchantments_value,
    get_rune_value,
    get_potato_books_value,
    get_dye_value,
    get_simple_upgrades_value,
    get_recomb_value,
    get_gemstones_value,
    get_reforge_value,
    get_master_stars_value,
    get_essence_stars_value,
    get_parts_value,
    get_new_year_cake_bag_value,
    get_soulbound_skin_value,
]

# skipped for non-cosmetic networth
COSMETIC_HANDLERS = [get_dye_value, get_rune_value, get_soulbound_skin_value]


# ================= items =================

def get_price_id(extra, item, prices):
    # some items have a different price depending on skin, edition, colour...
    item_id = item["id"]

    skin = extra.get("skin")
    if skin and not item["non_cosmetic"]:
        skinned_id = f"{item_id}_SKINNED_{skin}"
        if prices.get(skinned_id, 0) > prices.get(item_id, 0):
            return skinned_id

    if item_id == "PARTY_HAT_SLOTH" and extra.get("party_hat_emoji"):
        emoji_id = f"{item_id}_{str(extra['party_hat_emoji']).upper()}"
        if prices.get(emoji_id):
            return emoji_id

    runes = extra.get("runes") or {}
    if item_id in ("RUNE", "UNIQUE_RUNE") and runes and not item["non_cosmetic"]:
        rune_type, rune_tier = next(iter(runes.items()))
        return f"RUNE_{rune_type}_{int(rune_tier)}".upper()

    if item_id == "NEW_YEAR_CAKE":
        return f"NEW_YEAR_CAKE_{to_int(extra.get('new_years_cake', 0))}"

    if item_id in ("PARTY_HAT_CRAB", "PARTY_HAT_CRAB_ANIMATED", "BALLOON_HAT_2024", "BALLOON_HAT_2025") \
            and extra.get("party_hat_color"):
        return f"{item_id}_{str(extra['party_hat_color']).upper()}"

    if item_id == "DCTR_SPACE_HELM" and extra.get("edition") is not None:
        return "DCTR_SPACE_HELM_EDITIONED"
    if item_id == "CREATIVE_MIND" and not extra.get("edition"):
        return "CREATIVE_MIND_UNEDITIONED"
    if item_id == "ANCIENT_ELEVATOR" and extra.get("edition") is not None:
        return "ANCIENT_ELEVATOR_EDITIONED"

    if extra.get("is_shiny") and prices.get(f"{item_id}_SHINY"):
        return f"{item_id}_SHINY"

    # fragged items: STARRED_ version may have no price of its own
    if item_id.startswith("STARRED_") and not prices.get(item_id) and prices.get(item_id[8:]):
        return item_id[8:]

    return item_id


def is_soulbound(item):
    if bool(item["extra"].get("donated_museum")):
        return True
    soulbound = False
    for lore_line in SOULBOUND_LORE:
        if lore_line in item["lore"]:
            soulbound = True
            break
    return soulbound


def is_cosmetic(item):
    test_id = (item["id"] + item["name"]).upper()
    category = item["info"].get("category")
    last_lore_line = item["lore"][-1] if item["lore"] else ""
    is_rune = item["id"] in ("RUNE", "UNIQUE_RUNE") and bool(item["extra"].get("runes"))
    return (
        "DYE" in test_id or "SKIN" in test_id
        or category in ("COSMETIC", "MEMENTO") or "COSMETIC" in last_lore_line
        or item["base_id"] in COSMETIC_ITEMS
        or is_rune
    )


def get_item_value(item_data, prices, items_info, non_cosmetic=False):
    #one slot: {"price", "soulbound", "soulbound_portion"} or None if it doesn't count
    extra = get_extra_attributes(item_data)
    item_id = extra.get("id")
    if item_id is None:
        return None

    # pets sitting in an inventory keep their data as JSON text
    if extra.get("petInfo"):
        try:
            pet = json.loads(str(extra["petInfo"]))
        except ValueError:
            return None
        return get_pet_value(pet, prices, non_cosmetic)

    display = (item_data.get("tag") or {}).get("display") or {}
    item_id = str(item_id)
    lore_lines = []
    for lore_line in display.get("Lore") or []:
        lore_lines.append(str(lore_line))
    item = {
        "id": item_id,
        "base_id": item_id,
        "extra": extra,
        "info": items_info.get(item_id) or {},
        "lore": lore_lines,
        "name": remove_color_codes(display.get("Name", "")),
        "count": int(item_data.get("Count", 1)),
        "non_cosmetic": non_cosmetic,
        "soulbound_portion": 0,
    }

    item["id"] = get_price_id(extra, item, prices)
    item["base_price"] = prices.get(item["id"], 0) * item["count"]

    upgrades = 0
    for handler in HANDLERS:
        if non_cosmetic and handler in COSMETIC_HANDLERS:
            continue
        upgrades += handler(extra, prices, item)

    if non_cosmetic and is_cosmetic(item):
        return None

    return {
        "price": item["base_price"] + upgrades,
        "soulbound": is_soulbound(item),
        "soulbound_portion": item["soulbound_portion"],
    }


# ================= pets =================

def get_pet_level(pet):
    #level from XP: each rarity starts at a different point in PET_LEVELS
    pet_type = pet.get("type")
    max_level = SPECIAL_LEVELS.get(pet_type, 100)
    rarity = "COMMON" if pet_type == "BINGO" else get_boosted_tier(pet)
    offset = RARITY_OFFSET.get(rarity, 20)
    levels = PET_LEVELS[offset:offset + max_level - 1]

    level = 1
    total_xp = 0
    for index in range(max_level):
        if index < len(levels):
            total_xp += levels[index]
            if total_xp > pet.get("exp", 0):
                break
        level += 1

    return {
        "level": min(level, max_level),
        "xp_max": sum(levels),
        "xp_max_to_100": XP_TO_LEVEL_100.get(rarity),
        "xp": pet.get("exp", 0),
    }


def get_boosted_tier(pet):
    # Tier Boost pet item bumps the rarity up one (not on Phoenix)
    tier = pet.get("tier")
    tier_index = TIERS.index(tier) if tier in TIERS else 0
    if pet.get("heldItem") == "PET_ITEM_TIER_BOOST" and pet.get("type") != "PHOENIX":
        tier_index += 1
    return TIERS[min(tier_index, len(TIERS) - 1)]


def get_pet_value(pet, prices, non_cosmetic=False):
    #pet price: between its lvl 1 and lvl 100 price depending on XP, plus pet item
    if pet.get("type") is None or pet.get("tier") is None or pet.get("exp") is None:
        return None

    pet_type = pet["type"]
    skin = pet.get("skin")
    base_pet_id = f"{pet['tier']}_{pet_type}"
    level = get_pet_level(pet)

    lvl_1 = prices.get(f"LVL_1_{base_pet_id}", 0)
    lvl_100 = prices.get(f"LVL_100_{base_pet_id}", 0)
    lvl_200 = prices.get(f"LVL_200_{base_pet_id}", 0)
    if skin and not non_cosmetic:
        skinned_id = f"{base_pet_id}_SKINNED_{skin}"
        lvl_1 = max(prices.get(f"LVL_1_{skinned_id}", 0), lvl_1)
        lvl_100 = max(prices.get(f"LVL_100_{skinned_id}", 0), lvl_100)
        lvl_200 = max(prices.get(f"LVL_200_{skinned_id}", 0), lvl_200)

    base_price = lvl_100 if level["level"] <= 100 else (lvl_200 or lvl_100)

    if level["level"] < 100 and level["xp_max"] and level["xp_max_to_100"]:
        per_xp = (lvl_100 - lvl_1) / level["xp_max_to_100"]
        if per_xp:
            base_price = per_xp * level["xp"] + lvl_1

    if 100 < level["level"] < 200:
        per_level = (lvl_200 - lvl_100) / 100
        if per_level:
            base_price = per_level * int(str(level["level"])[1:]) + lvl_100

    extra_price = 0
    soulbound = pet_type in SOULBOUND_PETS

    if pet.get("heldItem"):
        extra_price += prices.get(pet["heldItem"], 0) * APPLICATION_WORTH["pet_item"]

    if skin and soulbound and not non_cosmetic:
        extra_price += prices.get(f"PET_SKIN_{skin}", 0) * APPLICATION_WORTH["soulbound_pet_skins"]

    if pet_type == "PRECURSOR_DRONE":
        for mod, applied in (pet.get("extra") or {}).items():
            if mod.endswith("_mod") and applied and prices.get(mod[:-4].upper()):
                extra_price += prices[mod[:-4].upper()] * APPLICATION_WORTH["pet_item"]

    # candied pets sell for less
    candy_used = pet.get("candyUsed") or 0
    xp_without_candy = pet["exp"] - candy_used * 1_000_000
    if candy_used > 0 and pet_type not in BLOCKED_CANDY_REDUCE_PETS and xp_without_candy < level["xp_max"]:
        max_reduction = 5_000_000 if level["level"] == 100 else 2_500_000
        extra_price -= min(base_price * (1 - APPLICATION_WORTH["pet_candy"]), max_reduction)

    return {"price": base_price + extra_price, "soulbound": soulbound, "soulbound_portion": 0}


# ================= containers =================

def get_data(container):
    # most containers look like {"type": 0, "data": "H4sI..."}
    return (container or {}).get("data")


def get_toolkit_items(toolkit):
    #farming/hunting toolkit: each tool is saved as bare ExtraAttributes
    if not isinstance(toolkit, dict) or not toolkit.get("IS_UNLOCKED"):
        return []

    in_use = toolkit.get("IN_USE") or {}
    items = []
    for category, category_items in toolkit.items():
        if category in ("IN_USE", "IS_UNLOCKED") or not isinstance(category_items, dict):
            continue
        in_use_slots = in_use.get(category) or {}
        for index, tool in category_items.items():
            if in_use_slots.get(index) is True or not isinstance(tool, dict) or not tool.get("data"):
                continue
            try:
                nbt_data = decode_inventory_data(tool["data"])
            except (ValueError, OSError, EOFError):
                continue
            extra = nbt_data.get("", nbt_data)
            if extra.get("id"):
                items.append({"Count": 1, "tag": {"ExtraAttributes": extra, "display": {}}})

    return items


def get_museum_items(museum):
    #museum: donated items (not borrowed back) + special items
    items = []
    for donation in (museum.get("items") or {}).values():
        if donation.get("borrowing"):
            continue
        items += get_inventory_items(get_data(donation.get("items")))

    for special in museum.get("special") or []:
        items += get_inventory_items(get_data(special.get("items")))

    return items


def get_all_items(player, museum):
    #every container the same way SkyHelper splits them
    inventory = player.get("inventory") or {}
    shared = player.get("shared_inventory") or {}
    bags = inventory.get("bag_contents") or {}
    loadout = player.get("loadout") or {}

    def decode(container):
        return get_inventory_items(get_data(container))

    items = {
        "armor": decode(inventory.get("inv_armor")),
        "equipment": decode(inventory.get("equipment_contents")),
        "inventory": decode(inventory.get("inv_contents")),
        "ender_chest": decode(inventory.get("ender_chest_contents")),
        "accessories": decode(bags.get("talisman_bag")),
        "personal_vault": decode(inventory.get("personal_vault_contents")),
        "fishing_bag": decode(bags.get("fishing_bag")),
        "potion_bag": decode(bags.get("potion_bag")),
        "sacks_bag": decode(bags.get("sacks_bag")),
        "candy_inventory": decode(shared.get("candy_inventory_contents")),
        "carnival_mask_inventory": decode(shared.get("carnival_mask_inventory_contents")),
        "quiver": decode(bags.get("quiver")),
        "storage": [],
        "wardrobe": [],
        "museum": get_museum_items(museum or {}),
        "farming_toolkit": get_toolkit_items((player.get("garden_player_data") or {}).get("farming_toolkit")),
        "hunting_toolkit": get_toolkit_items((player.get("foraging") or {}).get("hunting_toolkit")),
    }

    for backpack in (inventory.get("backpack_contents") or {}).values():
        items["storage"] += decode(backpack)
    for backpack in (inventory.get("backpack_icons") or {}).values():
        items["storage"] += decode(backpack)

    # wardrobe + equipment loadouts: loadout -> armor/equipment -> "1".."N" -> each piece
    for section, name in (("armor", "wardrobe"), ("equipment", "equipment")):
        for layout in (loadout.get(section) or {}).values():
            if not isinstance(layout, dict):
                continue
            for piece in layout.values():
                if isinstance(piece, dict):
                    items[name] += decode(piece)

    return items


def get_networth_totals(player, all_items, prices, items_info, non_cosmetic):
    #category totals for one mode (normal or non-cosmetic)
    inventory = player.get("inventory") or {}
    currencies = player.get("currencies") or {}
    categories = {}
    unsoulbound = 0

    for name, items in all_items.items():
        total = 0
        for item_data in items:
            result = get_item_value(item_data, prices, items_info, non_cosmetic)
            if result is None:
                continue
            total += result["price"]
            if not result["soulbound"]:
                unsoulbound += result["price"] - result["soulbound_portion"]
        categories[name] = total

    # pets menu
    pets_total = 0
    for pet in (player.get("pets_data") or {}).get("pets") or []:
        result = get_pet_value(pet, prices, non_cosmetic)
        if result is None:
            continue
        pets_total += result["price"]
        if not result["soulbound"]:
            unsoulbound += result["price"]
    categories["pets"] = pets_total

    # sacks are plain counts: {"ENCHANTED_DIAMOND": 12, ...}
    sacks_total = 0
    for item_id, count in (inventory.get("sacks_counts") or player.get("sacks_counts") or {}).items():
        if non_cosmetic and item_id.startswith("RUNE_"):
            continue
        sacks_total += prices.get(item_id, 0) * (count or 0)
    categories["sacks"] = sacks_total

    # essence: {"WITHER": {"current": 500}, ...}
    essence_total = 0
    for essence_type, essence in (currencies.get("essence") or {}).items():
        essence_total += prices.get(f"ESSENCE_{essence_type.upper()}", 0) * (essence.get("current") or 0)
    categories["essence"] = essence_total

    unsoulbound += sacks_total + essence_total
    return categories, unsoulbound


def get_networth(player, profile, prices, items_info=None, museum=None):
    #networth, non-cosmetic networth and unsoulbound networth
    if prices is None:
        return None

    items_info = items_info or {}
    currencies = player.get("currencies") or {}
    profile_data = player.get("profile") or {}
    banking = profile.get("banking") or {}

    purse = currencies.get("coin_purse") or 0
    bank = banking.get("balance") or 0                     # coop bank
    personal_bank = profile_data.get("bank_account") or 0  # personal bank
    coins = purse + bank + personal_bank

    all_items = get_all_items(player, museum)
    containers, unsoulbound = get_networth_totals(player, all_items, prices, items_info, False)
    non_cosmetic_containers, non_cosmetic_unsoulbound = get_networth_totals(
        player, all_items, prices, items_info, True)

    return {
        "total": coins + sum(containers.values()),
        "unsoulbound_total": coins + unsoulbound,
        "non_cosmetic_total": coins + sum(non_cosmetic_containers.values()),
        "non_cosmetic_unsoulbound_total": coins + non_cosmetic_unsoulbound,
        "purse": purse,
        "bank": bank + personal_bank,
        "containers": containers,
        "non_cosmetic_containers": non_cosmetic_containers,
        "items_info_loaded": bool(items_info),
        "museum_loaded": museum is not None,
    }
