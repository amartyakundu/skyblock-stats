"""Get slayer data for a SkyBlock profile member."""


def get_slayer_data(slayer):
    slayer_bosses = slayer.get("slayer_bosses") or {}
    bosses = []

    for boss_name in slayer_bosses:
        boss_data = slayer_bosses[boss_name]
        boss_xp = boss_data.get("xp", 0)

        tier_kills = []
        for tier in range(5):
            kills = boss_data.get(f"boss_kills_tier_{tier}", 0)
            tier_kills.append(kills)

        bosses.append({
            "name": boss_name,
            "xp": boss_xp,
            "tier_kills": tier_kills,
            "total_kills": sum(tier_kills),
        })

    return bosses
