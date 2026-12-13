import json
import httpx

from formatting import format_money, format_level
from api import InvalidUsernameError, load_skyblock_data
from gear import get_armor_and_equipment
from dungeons import format_dungeons, get_dungeons_data
from skills import get_player_skills
from slayer import get_slayer_data
from networth import get_networth


def get_selected_profile(profiles):
    #active profile finder
    for profile in profiles or []:
        if profile.get("selected"):
            return profile

    return None


def get_profile_overview(selected_profile, player):
    #profile info
    leveling = player.get("leveling") or {}
    currencies = player.get("currencies") or {}
    profile_data = player.get("profile") or {}
    fairy_souls = player.get("fairy_soul") or {}

    return {
        "profile_name": selected_profile.get("cute_name") or "Unknown",
        "profile_type": selected_profile.get("game_mode") or "Normal",
        "level_experience": leveling.get("experience"),
        "purse": currencies.get("coin_purse"),
        "bank": profile_data.get("bank_account"),
        "fairy_souls": fairy_souls.get("total_collected"),
    }


def get_active_pet(player):
    #active pet
    pets_data = player.get("pets_data") or {}
    for pet in pets_data.get("pets") or []:
        if pet.get("active"):
            return {
                "name": (pet.get("type") or "Unknown").replace("_", " ").title(),
                "rarity": (pet.get("tier") or "Unknown").title(),
            }

    return None


def get_profile_data(profile, uuid, skills_resource, prices=None):
    #profile data
    members = profile.get("members") or {}
    player = members.get(uuid) or {}

    return {
        "overview": get_profile_overview(profile, player),
        "skills": get_player_skills(player, skills_resource),
        "dungeons": get_dungeons_data(player.get("dungeons")),
        "slayer": get_slayer_data(player.get("slayer") or {}),
        "armor_and_equipment": get_armor_and_equipment(player),
        "active_pet": get_active_pet(player),
        "networth": get_networth(player, profile, prices),
    }


def print_profile_overview(overview):
    #profile output
    print(f"Selected Profile: {overview['profile_name']}")
    print(f"Profile Type: {overview['profile_type']}")

    level = overview["level_experience"]
    purse = overview["purse"]
    bank = overview["bank"]
    fairy_souls = overview["fairy_souls"]

    print(f"SkyBlock Level: {format_level(level) if level is not None else 'Unavailable'}")
    print(f"Purse: {format_money(purse) if purse is not None else 'Unavailable'}")
    print(f"Bank: {format_money(bank) if bank is not None else 'Unavailable'}")
    print(f"Total Fairy Souls Collected: {fairy_souls if fairy_souls is not None else 'Unavailable'}")


def print_skills(skills):
    #skills output
    print()
    print("Skills:")

    for skill in skills:
        if skill["level"] == skill["max_level"]:
            print(
                f"{skill['name']} {skill['level']} | "
                f"Overflow: {skill['overflow_xp']:,.0f} XP"
            )
        else:
            print(
                f"{skill['name']} {skill['level']} | "
                f"{skill['current_xp']:,.0f}/{skill['xp_needed']:,.0f} XP"
            )


def print_dungeons_info(dungeons):
    #dungeons info
    print()
    print(format_dungeons(dungeons))


def print_slayer(slayer_bosses):
    #slayer output
    print()
    total_xp = sum(boss["xp"] for boss in slayer_bosses)
    print(f"Slayer (Total XP: {total_xp:,}):")

    for boss in slayer_bosses:
        if boss["xp"] == 0:
            continue  # never fought this boss, SkyCrypt hides these too

        level_name = f"{boss['name'].title()} Level {boss['level']}"
        if boss["next_level_total_xp"] is None:
            xp_text = f"{format_money(boss['xp'])} XP (MAX)"
        else:
            xp_text = (
                f"{format_money(boss['xp'])} / "
                f"{format_money(boss['next_level_total_xp'])} XP"
            )
        print(f"{boss['display_name']} - {level_name} | {xp_text}")

        tiers = [
            f"Tier {tier}: {kills:,}"
            for tier, kills in enumerate(boss["tier_kills"], start=1)
        ]
        print("    " + " | ".join(tiers) + f" | Total: {boss['total_kills']:,}")


def get_item_line(item):
    # "Helmet: Ancient Reaper Mask [5 stars +5 master] (Mythic)"
    line = f"{item['slot']}: {item['name']}"
    if item["stars"]:
        line += f" [{item['stars']} stars"
        if item["master_stars"]:
            line += f" +{item['master_stars']} master"
        line += "]"
    if item["rarity"]:
        line += f" ({item['rarity']})"
    return line


def print_armor_and_equipment(armor_and_equipment):
    #armour and equipment
    print()
    print("Armour:")
    for item in armor_and_equipment["armor"]:
        print(get_item_line(item))

    #equipments
    print()
    print("Equipment:")
    for item in armor_and_equipment["equipment"]:
        print(get_item_line(item))


def print_active_pet(active_pet):
    #active pet output
    print()
    if active_pet:
        print(f"Active Pet: {active_pet['rarity']} {active_pet['name']}")
    else:
        print("Active Pet: None")


def print_networth(networth):
    #networth output
    print()
    if networth is None:
        print("Networth: Unavailable (prices didn't load)")
        return

    print(f"Networth: {format_money(networth['total'])}")
    print(f"    Purse: {format_money(networth['purse'])} | Bank: {format_money(networth['bank'])}")
    for name, value in sorted(networth["containers"].items(), key=lambda pair: pair[1], reverse=True):
        if value:
            print(f"    {name.replace('_', ' ').title()}: {format_money(value)}")


def print_profile_data(profile_data):
    #CLI output
    print_profile_overview(profile_data["overview"])
    print_skills(profile_data["skills"])
    print_dungeons_info(profile_data["dungeons"])
    print_slayer(profile_data["slayer"])
    print_armor_and_equipment(profile_data["armor_and_equipment"])
    print_active_pet(profile_data["active_pet"])
    print_networth(profile_data["networth"])


def main():
    print("MMMMMMMMMMMMMMMMMMMMMMMMMMMMMM")
    print("        Skyblock Stats        ")
    print("MMMMMMMMMMMMMMMMMMMMMMMMMMMMMM")
    print()

    while True:
        username = input("Enter Minecraft Username: ")
        print(f"Searching for {username}...")

        try:
            skyblock_data = load_skyblock_data(username)
            selected_profile = get_selected_profile(skyblock_data["profiles"])
            if selected_profile is None:
                print("No selected SkyBlock profile found.")
                print("Please try another username.")
                continue
            break
        except InvalidUsernameError as error:
            print(error)
            print("Please try again.")
        except (RuntimeError, httpx.RequestError, json.JSONDecodeError) as error:
            print(error)
            return

    with open("hypixel_data.json", "w") as file:
        json.dump(skyblock_data["hypixel_data"], file, indent=4)

    profile_data = get_profile_data(
        selected_profile,
        skyblock_data["uuid"],
        skyblock_data["skills_resource"],
        skyblock_data["prices"],
    )
    print_profile_data(profile_data)


if __name__ == "__main__":
    main()
