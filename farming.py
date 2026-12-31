# Farming page: Jacob's contests + chips from the profile, the Garden from its own call
import json

from formatting import remove_minecraft_color_codes
from neu_data import get_data_path

GARDEN_FILE = "garden.json"
# contest medals, worst to best (Jacob's brackets)
MEDALS = ["bronze", "silver", "gold", "platinum", "diamond"]
# share of a contest's players that gets each medal, for the hover text
MEDAL_SHARE = {"bronze": 60, "silver": 30, "gold": 10, "platinum": 5, "diamond": 2}
# medals that are spent at Anita's shop
SPENDABLE_MEDALS = ["bronze", "silver", "gold"]
# Anita's perks: most levels you can buy
MAX_FORTUNE_PERK = 15
MAX_LEVEL_CAP = 10
# Farming's normal top level, the level cap perk adds to it
BASE_FARMING_CAP = 50
# api id, name shown, id in NEU's milestone table
CROPS = [
    ("WHEAT", "Wheat", "WHEAT"),
    ("CARROT_ITEM", "Carrot", "CARROT"),
    ("POTATO_ITEM", "Potato", "POTATO"),
    ("PUMPKIN", "Pumpkin", "PUMPKIN"),
    ("MELON", "Melon", "MELON"),
    ("MUSHROOM_COLLECTION", "Mushroom", "MUSHROOM"),
    ("INK_SACK:3", "Cocoa Beans", "COCOA_BEANS"),
    ("CACTUS", "Cactus", "CACTUS"),
    ("SUGAR_CANE", "Sugar Cane", "SUGAR_CANE"),
    ("NETHER_STALK", "Nether Wart", "NETHER_WART"),
    ("DOUBLE_PLANT", "Sunflower", "SUNFLOWER"),
    ("MOONFLOWER", "Moonflower", "MOONFLOWER"),
    ("WILD_ROSE", "Wild Rose", "WILD_ROSE"),
]
# garden upgrades bought at the SkyMart, api key -> name
GARDEN_UPGRADES = [("GROWTH_SPEED", "Growth Speed"), ("YIELD", "Yield")]
# composter upgrades, api key -> name
COMPOSTER_UPGRADES = [("speed", "Speed"), ("multi_drop", "Multi Drop"), ("fuel_cap", "Fuel Cap"),
                      ("organic_matter_cap", "Organic Matter Cap"), ("cost_reduction", "Cost Reduction")]
# plots sit on a 5 x 5 grid, the barn takes the middle
PLOT_GRID = 5
BARN_SPOT = 2

garden_info = None


def load_garden_info():
    # NEU's garden tables (levels, milestones, visitors, plots), read once
    global garden_info
    if garden_info is None:
        try:
            with open(get_data_path(GARDEN_FILE), encoding="utf-8") as file:
                garden_info = json.load(file)
        except (OSError, ValueError):
            garden_info = {}
    return garden_info


def get_level(name, experience, table):
    # table = xp for each level after the first; same keys as a skill so the level bars can draw it
    level = 1
    left = experience
    for needed in table[1:]:
        if left < needed:
            return {"name": name, "level": level, "max_level": len(table), "current_xp": left,
                    "xp_needed": needed, "overflow_xp": 0}
        left -= needed
        level += 1
    return {"name": name, "level": level, "max_level": len(table), "current_xp": 0, "xp_needed": 0,
            "overflow_xp": left}


def get_milestone(name, collected, table):
    # milestones start at tier 0, each number is what the next tier takes
    tier = 0
    left = collected
    for needed in table:
        if left < needed:
            return {"name": name, "level": tier, "max_level": len(table), "current_xp": left,
                    "xp_needed": needed, "overflow_xp": 0}
        left -= needed
        tier += 1
    return {"name": name, "level": tier, "max_level": len(table), "current_xp": 0, "xp_needed": 0,
            "overflow_xp": left}


def get_contest_crop(key):
    # "270:5_7:WHEAT" = year, day, crop (cocoa is "INK_SACK:3", so only the first two colons split)
    parts = key.split(":", 2)
    if len(parts) < 3:
        return None
    return parts[2]


def get_contests(member):
    jacob = member.get("jacobs_contest") or {}
    medals = {}
    for medal in MEDALS:
        medals[medal] = 0
    crops = {}
    for crop_id, name, milestone_id in CROPS:
        crops[crop_id] = {"contests": 0, "best": None, "personal_best": 0}

    count = 0
    for key, contest in (jacob.get("contests") or {}).items():
        count += 1
        crop = get_contest_crop(key)
        if crop in crops:
            crops[crop]["contests"] += 1
        medal = contest.get("claimed_medal")
        if medal in medals:
            medals[medal] += 1

    # unique_brackets: every crop that has reached each medal at least once
    unique = {}
    brackets = jacob.get("unique_brackets") or {}
    for medal in MEDALS:
        unique[medal] = 0
        for crop in brackets.get(medal) or []:
            unique[medal] += 1
            if crop in crops:
                crops[crop]["best"] = medal      # MEDALS goes worst to best, so the last one stays

    for crop, amount in (jacob.get("personal_bests") or {}).items():
        if crop in crops:
            crops[crop]["personal_best"] = amount

    perks = jacob.get("perks") or {}
    inventory = jacob.get("medals_inv") or {}
    to_spend = {}
    for medal in SPENDABLE_MEDALS:
        to_spend[medal] = inventory.get(medal, 0)
    return {"count": count, "medals": medals, "unique": unique, "crops": crops, "to_spend": to_spend,
            "fortune_perk": perks.get("double_drops", 0), "level_cap": perks.get("farming_level_cap", 0)}


def get_chip_name(key):
    words = []
    for word in key.split("_"):
        words.append(word.capitalize())
    return " ".join(words)


def get_chips(member):
    chips = []
    for key, level in ((member.get("player_data") or {}).get("garden_chips") or {}).items():
        chips.append({"name": get_chip_name(key) + " Chip", "level": level})
    return chips


def get_visitors(commissions, visitors_info):
    # served = requests done, unique = how many different visitors have been served
    by_rarity = {}
    for visitor, rarity in visitors_info.items():
        if rarity not in by_rarity:
            by_rarity[rarity] = {"served": 0, "total": 0}
        by_rarity[rarity]["total"] += 1
    for visitor, done in (commissions.get("completed") or {}).items():
        rarity = visitors_info.get(visitor)
        if rarity and done > 0:
            by_rarity[rarity]["served"] += 1
    visits = 0
    for amount in (commissions.get("visits") or {}).values():
        visits += amount
    return {"served": commissions.get("total_completed", 0), "unique": commissions.get("unique_npcs_served", 0),
            "total": len(visitors_info), "visits": visits, "by_rarity": by_rarity}


def get_plots(unlocked_ids, plots_info):
    unlocked = set()
    for plot_id in unlocked_ids:
        unlocked.add(plot_id)
    plots = []
    for plot_id, plot in plots_info.items():
        plots.append({"id": plot_id, "name": remove_minecraft_color_codes(plot.get("name", plot_id)),
                      "x": plot.get("x"), "y": plot.get("y"), "unlocked": plot_id in unlocked})
    return plots


def get_garden(garden, info):
    # the /garden call's answer, turned into what the page shows
    level = get_level("Garden Level", garden.get("garden_experience", 0), info.get("garden_exp") or [0])
    plots = get_plots(garden.get("unlocked_plots_ids") or [], info.get("plots") or {})
    unlocked = 0
    for plot in plots:
        if plot["unlocked"]:
            unlocked += 1

    composter_levels = (garden.get("composter_data") or {}).get("upgrades") or {}
    composter_tables = info.get("composter_upgrades") or {}
    composter = []
    for key, name in COMPOSTER_UPGRADES:
        composter.append({"name": name, "level": composter_levels.get(key, 0),
                          "max": len(composter_tables.get(key) or {})})

    upgrades = []
    upgrade_levels = garden.get("garden_upgrades") or {}
    for key, name in GARDEN_UPGRADES:
        upgrades.append({"name": name, "level": upgrade_levels.get(key, 0)})

    barn_id = garden.get("selected_barn_skin")
    barn = (info.get("barn") or {}).get(barn_id) or {}
    barn_name = remove_minecraft_color_codes(barn.get("name", "")) or (barn_id or "Default").replace("_", " ").title()

    milestones = info.get("crop_milestones") or {}
    collected = garden.get("resources_collected") or {}
    crop_levels = garden.get("crop_upgrade_levels") or {}
    upgrade_max = len(info.get("crop_upgrades") or [])
    crops = {}
    for crop_id, name, milestone_id in CROPS:
        amount = collected.get(crop_id, 0)
        crops[crop_id] = {"collected": amount, "upgrade": crop_levels.get(crop_id, 0), "upgrade_max": upgrade_max,
                          "milestone": get_milestone(name, amount, milestones.get(milestone_id) or [])}

    return {"level": level, "plots": plots, "unlocked_plots": unlocked, "total_plots": len(plots),
            "barn": barn_name, "composter": composter, "upgrades": upgrades, "crops": crops,
            "visitors": get_visitors(garden.get("commission_data") or {}, info.get("visitors") or {})}


def get_farming(member, garden, info):
    # garden = None while the /garden call is on its way or failed: the rest still shows
    greenhouse = member.get("garden_player_data") or {}
    farming = {"contests": get_contests(member), "chips": get_chips(member),
               "copper": greenhouse.get("copper", 0),
               "discovered": len(greenhouse.get("discovered_greenhouse_crops") or []),
               "analysed": len(greenhouse.get("analyzed_greenhouse_crops") or []),
               "garden": None}
    if garden:
        farming["garden"] = get_garden(garden, info)
    return farming
