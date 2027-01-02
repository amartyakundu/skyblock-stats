import json
import os

from formatting import format_money, format_level
from paths import get_path
from api import InvalidUsernameError, RequestError, load_skyblock_data
from gear import get_armor_and_equipment
from dungeons import format_dungeons, get_dungeons_data
from skills import get_player_skills
from slayer import get_slayer_data
from networth import get_networth
from pets import get_pets_data
from inventory import get_inventory_data, get_storage_data, start_decode_cache, stop_decode_cache
from accessories import get_accessories_data
from forge import get_collection_tiers, get_hotm_tier


def get_selected_profile(profiles):
    #active profile finder
    for profile in profiles or []:
        if profile.get("selected"):
            return profile

    return None


GAME_MODES = {None: "Normal", "island": "Stranded", "ironman": "Ironman", "bingo": "Bingo"}


def get_player_profiles(profiles, uuid):
    # every profile the player is still a member of, for the profile switcher
    player_profiles = []
    for profile in profiles or []:
        member = (profile.get("members") or {}).get(uuid) or {}
        if not member or (member.get("profile") or {}).get("deletion_notice"):
            continue                      # not in it, or left / got kicked
        player_profiles.append({
            "profile_id": profile.get("profile_id"),
            "name": profile.get("cute_name") or "Unknown",
            "type": GAME_MODES.get(profile.get("game_mode"), (profile.get("game_mode") or "normal").title()),
            "selected": bool(profile.get("selected")),
        })
    return player_profiles


def find_profile(profiles, profile_id):
    # the profile with this id, or the selected one if it's gone
    for profile in profiles or []:
        if profile.get("profile_id") == profile_id:
            return profile
    return get_selected_profile(profiles)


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


def get_museum_member(museum, profile, uuid):
    #museum data only counts if it's for this profile
    if not museum or museum.get("profile_id") != profile.get("profile_id"):
        return None
    return (museum.get("members") or {}).get(uuid) or {}


def get_unlocks(profile, player, collections_resource):
    # what the player has for recipe requirements (crafting accessories up)
    slayer_levels = {}
    for boss in get_slayer_data(player.get("slayer") or {}):
        slayer_levels[boss["name"]] = boss["level"]
    return {
        "hotm": get_hotm_tier(player),
        "slayers": slayer_levels,
        "collections": get_collection_tiers(profile, collections_resource),
    }


def get_profile_data(profile, uuid, skills_resource, prices=None, items_info=None, museum=None,
                     pet_numbers=None, accessory_constants=None, collections_resource=None):
    #profile data
    members = profile.get("members") or {}
    player = members.get(uuid) or {}
    unlocks = get_unlocks(profile, player, collections_resource)

    # each bag decoded once for this load; per thread, so a compare load at the same time is apart
    start_decode_cache()
    try:
        return {
            "accessories": get_accessories_data(player, items_info, accessory_constants, prices, unlocks),
            "overview": get_profile_overview(profile, player),
            "skills": get_player_skills(player, skills_resource, unlocks["collections"], members),
            "dungeons": get_dungeons_data(player.get("dungeons")),
            "slayer": get_slayer_data(player.get("slayer") or {}),
            "armor_and_equipment": get_armor_and_equipment(player),
            "active_pet": get_active_pet(player),
            "pets": get_pets_data(player, pet_numbers, items_info),
            "inventory": get_inventory_data(player),
            "storage": get_storage_data(player),
            "networth": get_networth(player, profile, prices, items_info, get_museum_member(museum, profile, uuid)),
        }
    finally:
        stop_decode_cache()       # nothing kept between players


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
    boss_xp = []
    for slayer_boss in slayer_bosses:
        boss_xp.append(slayer_boss["xp"])
    total_xp = sum(boss_xp)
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

        tiers = []
        for tier, kills in enumerate(boss["tier_kills"], start=1):
            tiers.append(f"Tier {tier}: {kills:,}")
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


def get_container_value(pair):
    return pair[1]


def print_networth(networth):
    #networth output
    print()
    if networth is None:
        print("Networth: Unavailable (prices didn't load)")
        return

    print(f"Networth: {format_money(networth['total'])}")
    print(f"    Non-Cosmetic: {format_money(networth['non_cosmetic_total'])} | "
          f"Unsoulbound: {format_money(networth['unsoulbound_total'])}")
    print(f"    Purse: {format_money(networth['purse'])} | Bank: {format_money(networth['bank'])}")
    for name, value in sorted(networth["containers"].items(), key=get_container_value, reverse=True):
        if value:
            print(f"    {name.replace('_', ' ').title()}: {format_money(value)}")


def print_pets(pets):
    #pets output
    print()
    total = pets["total_unique_pets"] or "?"
    print(f"Pets: {pets['unique_pets']} / {total} unique | Pet Score: {pets['pet_score']} "
          f"(+{pets['pet_score_magic_find']} MF) | Candies: {pets['total_candies']} | "
          f"Total XP: {format_money(pets['total_exp'])}")
    for pet in pets["pets"]:
        print(f"    [Lvl {pet['level']}] {pet['rarity_name']} {pet['name']}")
    if pets["missing_pets"]:
        missing_names = []
        for current_pet in pets["missing_pets"]:
            missing_names.append(current_pet["name"])
        print("    Missing: " + ", ".join(missing_names))


def print_accessories(accessories):
    #accessories output
    print()
    if accessories is None:
        print("Accessories: Unavailable")
        return
    print(f"Accessories: {accessories['unique']} / {accessories['total_unique']} unique | "
          f"Magical Power: {accessories['magical_power']} | Power: {accessories['selected_power']} | "
          f"Recombobulated: {accessories['recombobulated']} / {accessories['recomb_total']}")
    print("    Cheapest magical power:")
    for entry in accessories["cheapest"][:10]:
        if entry["kind"] == "storage":
            print(f"    {entry['name']} - Free: move it from your {entry['stored_in']} to your bag")
            continue
        sold = f" after selling {entry['sold']}" if entry["kind"] == "upgrade" else ""
        if entry.get("crafted_from"):
            sold = f" crafting up from your {entry['crafted_from']}"
        print(f"    {entry['name']} - {format_money(entry['per_power'])} per MP{sold} "
              f"({format_money(entry['cost'])})")


def print_profile_data(profile_data):
    #CLI output
    print_profile_overview(profile_data["overview"])
    print_skills(profile_data["skills"])
    print_dungeons_info(profile_data["dungeons"])
    print_slayer(profile_data["slayer"])
    print_armor_and_equipment(profile_data["armor_and_equipment"])
    print_active_pet(profile_data["active_pet"])
    print_networth(profile_data["networth"])
    print_pets(profile_data["pets"])
    print_accessories(profile_data["accessories"])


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
        except (RuntimeError, RequestError, json.JSONDecodeError) as error:
            print(error)
            return

    os.makedirs(get_path(), exist_ok=True)
    with open(get_path("hypixel_data.json"), "w") as file:
        json.dump(skyblock_data["hypixel_data"], file, indent=4)

    profile_data = get_profile_data(
        selected_profile,
        skyblock_data["uuid"],
        skyblock_data["skills_resource"],
        skyblock_data["prices"],
        skyblock_data["items_info"],
        skyblock_data["museum"],
        skyblock_data["pet_numbers"],
        skyblock_data.get("accessory_constants"),  # .get: old saves lack it
        skyblock_data.get("collections_resource"),
    )
    print_profile_data(profile_data)


if __name__ == "__main__":
    main()
