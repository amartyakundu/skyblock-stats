# Get slayer data for a SkyBlock profile member.

from formatting import get_skill_progress


# boss tiers I-V, Hypixel counts them from 0 (boss_kills_tier_0 = tier I)
SLAYER_TIERS = 5


# Hypixel's boss keys -> the names shown in game
SLAYER_NAMES = {
    "zombie": "Revenant Horror",
    "spider": "Tarantula Broodfather",
    "wolf": "Sven Packmaster",
    "enderman": "Voidgloom Seraph",
    "blaze": "Inferno Demonlord",
    "vampire": "Riftstalker Bloodfiend",
}


# Total XP needed to reach each slayer level (already totals, so no accumulate)
# Source: https://wiki.hypixel.net/Slayer
SLAYER_LEVEL_XP = {
    "zombie": [5, 15, 200, 1000, 5000, 20000, 100000, 400000, 1000000],
    "spider": [5, 25, 200, 1000, 5000, 20000, 100000, 400000, 1000000],
    "wolf": [10, 30, 250, 1500, 5000, 20000, 100000, 400000, 1000000],
    "enderman": [10, 30, 250, 1500, 5000, 20000, 100000, 400000, 1000000],
    "blaze": [10, 30, 250, 1500, 5000, 20000, 100000, 400000, 1000000],
    "vampire": [20, 75, 240, 840, 2400],
}


def get_slayer_data(slayer):
    slayer_bosses = slayer.get("slayer_bosses") or {}
    bosses = []

    for boss_name in slayer_bosses:
        boss_data = slayer_bosses[boss_name]
        boss_xp = boss_data.get("xp", 0)

        tier_kills = []
        for tier in range(SLAYER_TIERS):
            kills = boss_data.get(f"boss_kills_tier_{tier}", 0)
            tier_kills.append(kills)

        # same shape skills.py gets from the API: [{"level": 1, "totalExpRequired": 10}, ...]
        levels = []
        for level, total in enumerate(SLAYER_LEVEL_XP.get(boss_name, []), start=1):
            levels.append({"level": level, "totalExpRequired": total})

        if levels:
            slayer_level, current_xp, xp_needed, overflow_xp = get_skill_progress(
                boss_xp,
                levels
            )
        else:
            # new boss we don't have a level table for yet
            slayer_level, current_xp, xp_needed, overflow_xp = 0, 0, 0, 0

        # total XP for the next level, like SkyCrypt's "138.41K / 400K"
        # list positions start at 0, so levels[7] is the entry for level 8
        if slayer_level < len(levels):
            next_level_total_xp = levels[slayer_level]["totalExpRequired"]
        else:
            next_level_total_xp = None  # maxed

        bosses.append({
            "name": boss_name,
            "display_name": SLAYER_NAMES.get(boss_name, boss_name),
            "xp": boss_xp,
            "tier_kills": tier_kills,
            "total_kills": sum(tier_kills),
            "level": slayer_level,
            "current_xp": current_xp,
            "xp_needed": xp_needed,
            "overflow_xp": overflow_xp,
            "max_level": len(levels),
            "next_level_total_xp": next_level_total_xp,
        })

    return bosses
