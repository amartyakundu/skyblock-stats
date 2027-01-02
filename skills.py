# Get and calculate skill data for a SkyBlock profile member.

from formatting import get_skill_progress

BASE_SKILL_CAP = 50         # Farming, Taming and Foraging stop here until the cap is raised
# Foraging cap: community best guess (the API has no clean field), Fig / Mangrove / Helix Log IX give +1 each
FORAGING_CAP_LOGS = ("Fig Log", "Mangrove Log", "Helix Log")
FORAGING_LOG_TIER = 9
CAP_HINTS = {
    "FARMING": "Anita sells +1 cap per crop you've placed Gold in",
    "TAMING": "George gives +1 cap per pet type you hand him",
    "FORAGING": "Agatha and Miria sell cap upgrades, Fig / Mangrove / Helix Log IX give +1 each",
}


def get_skill_cap(skill_name, player, top_level, collection_tiers):
    # highest level this player can reach right now
    if skill_name == "FARMING":
        perks = (player.get("jacobs_contest") or {}).get("perks") or {}
        cap = BASE_SKILL_CAP + (perks.get("farming_level_cap") or 0)
    elif skill_name == "TAMING":
        pet_care = (player.get("pets_data") or {}).get("pet_care") or {}
        cap = BASE_SKILL_CAP + len(pet_care.get("pet_types_sacrificed") or [])
    elif skill_name == "FORAGING":
        experience = (player.get("player_data") or {}).get("experience") or {}
        cap = BASE_SKILL_CAP + int(experience.get("SKILL_FORAGING_extra_level_cap") or 0)
        for log in FORAGING_CAP_LOGS:
            tier = (collection_tiers or {}).get(log, (0, 0))[0]
            if tier >= FORAGING_LOG_TIER:
                cap += 1
    else:
        return top_level
    return min(cap, top_level)


def get_social_xp(members):
    # Social XP is shared: the whole coop's added up, like in-game
    total = 0
    for member in (members or {}).values():
        experience = (member.get("player_data") or {}).get("experience") or {}
        total += experience.get("SKILL_SOCIAL", 0)
    return total


def get_player_skills(player, skills_resource, collection_tiers=None, members=None):
    #skills info
    skill_names = [
        ("FARMING", "SKILL_FARMING"),
        ("MINING", "SKILL_MINING"),
        ("COMBAT", "SKILL_COMBAT"),
        ("FORAGING", "SKILL_FORAGING"),
        ("FISHING", "SKILL_FISHING"),
        ("ENCHANTING", "SKILL_ENCHANTING"),
        ("ALCHEMY", "SKILL_ALCHEMY"),
        ("CARPENTRY", "SKILL_CARPENTRY"),
        ("RUNECRAFTING", "SKILL_RUNECRAFTING"),
        ("SOCIAL", "SKILL_SOCIAL"),
        ("TAMING", "SKILL_TAMING"),
        ("HUNTING", "SKILL_HUNTING")
    ]

    player_data = player.get("player_data") or {}
    player_skill_xp = player_data.get("experience") or {}
    skills = []

    for skill_name, xp_key in skill_names:
        skill_xp = player_skill_xp.get(xp_key, 0)
        if skill_name == "SOCIAL" and members:
            skill_xp = get_social_xp(members)
        skill_info = skills_resource.get(skill_name)
        if not skill_info or not skill_info.get("levels"):
            continue

        top_level = skill_info["maxLevel"]
        cap = get_skill_cap(skill_name, player, top_level, collection_tiers)
        levels = skill_info["levels"][:cap]
        skill_level, current_xp, xp_needed, overflow_xp = get_skill_progress(skill_xp, levels)
        capped = cap < top_level and skill_level >= cap
        if capped:
            # stuck at the cap: the next level's bar fills with the XP past it
            xp_needed = skill_info["levels"][cap]["totalExpRequired"] - levels[-1]["totalExpRequired"]
            current_xp = min(overflow_xp, xp_needed)

        skills.append({
            "name": skill_info["name"],
            "level": skill_level,
            "current_xp": current_xp,
            "xp_needed": xp_needed,
            "overflow_xp": overflow_xp,
            "max_level": top_level,
            "cap": cap,
            "capped": capped,
            "cap_hint": CAP_HINTS.get(skill_name, ""),
        })

    return skills
