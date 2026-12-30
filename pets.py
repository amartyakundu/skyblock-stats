# Get pets for a SkyBlock profile member.
#
# Pet stats and the full pet list come from the NEU repo (MIT):
# https://github.com/NotEnoughUpdates/NotEnoughUpdates-REPO

from networth import MAX_PET_LEVEL, PET_LEVELS, RARITY_OFFSET, SPECIAL_LEVELS, get_boosted_tier
from rarity import get_rarity_number


CUSTOM_PET_NAMES = {
    "TYRANNOSAURUS": "T-Rex",
    "FRACTURED_MONTEZUMA_SOUL": "Montezuma",
}

# The 4 wisps are one pet you upgrade, so they count as one unique pet (like SkyCrypt)
WISP_TYPES = ["DROPLET_WISP", "FROST_WISP", "GLACIAL_WISP", "SUBZERO_WISP"]

# Bingo profiles only: left out of missing pets and the unique total, unless you have one
BINGO_ONLY_PETS = ["BINGO"]

# +1 magic find each time pet score passes one of these
PET_SCORE_MAGIC_FIND = [10, 25, 50, 75, 100, 130, 175, 225, 275, 325]


def get_pet_name(pet_type):
    return CUSTOM_PET_NAMES.get(pet_type) or pet_type.replace("_", " ").title()


def get_pet_family(pet_type):
    # which "unique pet" this counts as
    return "WISP" if pet_type in WISP_TYPES else pet_type


def get_rarity_rank(rarity):
    return get_rarity_number(rarity)


def get_pet_level_progress(pet_type, rarity, exp):
    #level + XP into the next level
    max_level = SPECIAL_LEVELS.get(pet_type, MAX_PET_LEVEL)
    # unknown rarity: counted as legendary
    offset = RARITY_OFFSET.get("COMMON" if pet_type == "BINGO" else rarity, RARITY_OFFSET["LEGENDARY"])
    levels = PET_LEVELS[offset:offset + max_level - 1]

    level = 1
    xp_left = exp
    for xp_needed in levels:
        if xp_left < xp_needed:
            return {"level": level, "max_level": max_level,
                    "current_xp": xp_left, "xp_needed": xp_needed}
        xp_left -= xp_needed
        level += 1

    return {"level": max_level, "max_level": max_level, "current_xp": xp_left, "xp_needed": None}


def get_pet_stats(pet_numbers, pet_type, rarity, level):
    #stats at this level: NEU gives level 1 and 100, everything between is a straight line
    rarities = (pet_numbers or {}).get(pet_type) or {}
    if not rarities:
        return {}

    table = rarities.get(rarity)
    if table is None:
        # tier boosted past the highest rarity NEU has: use the best one below it
        lower = []
        for lower_rarity in rarities:
            if get_rarity_rank(lower_rarity) <= get_rarity_rank(rarity):
                lower.append(lower_rarity)
        table = rarities[max(lower, key=get_rarity_rank)] if lower else next(iter(rarities.values()))

    level_1 = (table.get("1") or {}).get("statNums") or {}
    level_100 = (table.get("100") or {}).get("statNums") or {}
    # 0 at level 1, 1 at level 100
    progress = (min(level, MAX_PET_LEVEL) - 1) / (MAX_PET_LEVEL - 1)

    stats = {}
    for stat, value_100 in level_100.items():
        value_1 = level_1.get(stat, 0)
        stats[stat] = value_1 + (value_100 - value_1) * progress

    return stats


def format_pet(pet, pet_numbers, items_info):
    #one pet, ready for the GUI
    pet_type = pet.get("type") or "UNKNOWN"
    rarity = get_boosted_tier(pet)
    exp = pet.get("exp") or 0
    progress = get_pet_level_progress(pet_type, rarity, exp)

    held_item = pet.get("heldItem")
    held_item_name = None
    if held_item:
        held_item_name = ((items_info or {}).get(held_item) or {}).get("name") \
            or held_item.replace("PET_ITEM_", "").replace("_", " ").title()

    skin = pet.get("skin")

    return {
        "type": pet_type,
        "name": get_pet_name(pet_type),
        "tier": pet.get("tier"),                   # rarity saved in the API
        "rarity": rarity,                          # after Tier Boost
        "rarity_name": rarity.replace("_", " ").title(),
        "level": progress["level"],
        "max_level": progress["max_level"],
        "current_xp": progress["current_xp"],
        "xp_needed": progress["xp_needed"],
        "exp": exp,
        "active": bool(pet.get("active")),
        "held_item": held_item,
        "held_item_name": held_item_name,
        "candy_used": pet.get("candyUsed") or 0,
        "skin": skin,
        "skin_name": skin.replace("_", " ").title() if skin else None,
        "stats": get_pet_stats(pet_numbers, pet_type, rarity, progress["level"]),
    }


def get_best_rarity(pet_numbers, pet_type):
    rarities = (pet_numbers or {}).get(pet_type) or {"COMMON": {}}
    return max(rarities, key=get_rarity_rank)


def get_pet_rank(pet):
    return (get_rarity_rank(pet["rarity"]), pet["level"], pet["exp"])


def get_pets_data(player, pet_numbers=None, items_info=None):
    #all pets + summary, like SkyCrypt's pets tab
    raw_pets = (player.get("pets_data") or {}).get("pets") or []
    pets = []
    for current_pet in raw_pets:
        pets.append(format_pet(current_pet, pet_numbers, items_info))

    # best first: higher rarity, then higher level, then more XP
    pets.sort(key=get_pet_rank, reverse=True)

    active_pet = None
    for current_pet in pets:
        if current_pet["active"]:
            active_pet = current_pet
            break

    # one pet per type in the main list, the copies go in "more pets"
    best_pets = []
    more_pets = []
    seen_types = set()
    for pet in pets:
        if pet is active_pet:
            seen_types.add(pet["type"])
            continue
        if pet["type"] in seen_types:
            more_pets.append(pet)
        else:
            seen_types.add(pet["type"])
            best_pets.append(pet)

    owned_families = set()
    for current_pet in pets:
        owned_families.add(get_pet_family(current_pet["type"]))
    all_families = set()
    for family_type in pet_numbers or {}:
        if family_type in BINGO_ONLY_PETS and family_type not in owned_families:
            continue
        all_families.add(get_pet_family(family_type))

    missing_pets = []
    listed_families = set()
    for pet_type in sorted(pet_numbers or {}):
        family = get_pet_family(pet_type)
        if family in owned_families or family in listed_families or pet_type in BINGO_ONLY_PETS:
            continue
        listed_families.add(family)
        rarity = get_best_rarity(pet_numbers, pet_type)
        missing_pets.append({
            "type": pet_type,
            "name": get_pet_name(pet_type),
            "rarity": rarity,
            "rarity_name": rarity.replace("_", " ").title(),
        })

    pet_score = (player.get("leveling") or {}).get("highest_pet_score") or 0

    skins = set()
    for current_pet in pets:
        if current_pet["skin"]:
            skins.add(current_pet["skin"])
    score_rewards = []
    for needed in PET_SCORE_MAGIC_FIND:
        if pet_score >= needed:
            score_rewards.append(1)
    candy_counts = []
    for current_pet in pets:
        candy_counts.append(current_pet["candy_used"])
    pet_xp = []
    for current_pet in pets:
        pet_xp.append(current_pet["exp"])
    return {
        "active": active_pet,
        "pets": best_pets,
        "more_pets": more_pets,
        "missing_pets": missing_pets,
        "unique_pets": len(owned_families),
        "total_unique_pets": len(all_families) or None,
        "unique_skins": len(skins),
        "pet_score": pet_score,
        "pet_score_magic_find": sum(score_rewards),
        "total_candies": sum(candy_counts),
        "total_exp": sum(pet_xp),
    }
