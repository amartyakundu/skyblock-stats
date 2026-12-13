"""Talk to the Mojang and Hypixel APIs."""

import httpx

from config import API_KEY
from networth import get_prices, get_items_info


class InvalidUsernameError(Exception):
    pass


def get_minecraft_uuid(client, username):
    #mojang api
    username = username.strip()
    if not username:
        raise InvalidUsernameError("Please enter a Minecraft username.")

    mojang_url = f"https://api.minecraftservices.com/minecraft/profile/lookup/name/{username}"
    mojang_response = client.get(mojang_url)

    if mojang_response.status_code == 200:
        mojang_data = mojang_response.json()
        return mojang_data["id"]

    elif mojang_response.status_code in (400, 404):
        raise InvalidUsernameError("Invalid username or player not found.")

    raise RuntimeError(f"Mojang API Error: {mojang_response.status_code}")


def get_hypixel_data(client, uuid):
    # hypixel API
    hypixel_url = f"https://api.hypixel.net/v2/skyblock/profiles?uuid={uuid}"
    headers = {
        "API-Key": API_KEY
    }
    hypixel_response = client.get(hypixel_url, headers=headers)

    if hypixel_response.status_code != 200:
        raise RuntimeError(f"Hypixel API Error: {hypixel_response.status_code}")

    return hypixel_response.json()


def get_skills_resource(client):
    #skills api
    skills_url = "https://api.hypixel.net/v2/resources/skyblock/skills"
    skills_response = client.get(skills_url)

    if skills_response.status_code != 200:
        raise RuntimeError(f"Skills API Error: {skills_response.status_code}")

    return skills_response.json().get("skills") or {}


def get_pet_numbers(client):
    # NEU pet list + stats per level (no key needed)
    pets_url = "https://raw.githubusercontent.com/NotEnoughUpdates/NotEnoughUpdates-REPO/master/constants/petnums.json"
    pets_response = client.get(pets_url)

    if pets_response.status_code != 200:
        raise RuntimeError(f"Pet data Error: {pets_response.status_code}")

    return pets_response.json()


def get_accessory_constants(client):  # <<< NEW
    # NEU: which accessory upgrades into which (Talisman -> Ring -> Artifact), no key needed
    misc_url = "https://raw.githubusercontent.com/NotEnoughUpdates/NotEnoughUpdates-REPO/master/constants/misc.json"
    misc_response = client.get(misc_url)

    if misc_response.status_code != 200:
        raise RuntimeError(f"Accessory data Error: {misc_response.status_code}")

    misc = misc_response.json()
    # only the two parts we use (the whole file is much bigger)
    return {
        "talisman_upgrades": misc.get("talisman_upgrades") or {},
        "ignored_talisman": misc.get("ignored_talisman") or [],
    }


def get_museum_data(client, profile_id):
    # museum api (needs the key, one call per profile)
    museum_url = f"https://api.hypixel.net/v2/skyblock/museum?profile={profile_id}"
    headers = {
        "API-Key": API_KEY
    }
    museum_response = client.get(museum_url, headers=headers)

    if museum_response.status_code != 200:
        raise RuntimeError(f"Museum API Error: {museum_response.status_code}")

    return museum_response.json().get("members") or {}


def load_skyblock_data(username):
    #load profile data
    with httpx.Client(
        http2=False,
        timeout=30
    ) as client:
        uuid = get_minecraft_uuid(client, username)
        hypixel_data = get_hypixel_data(client, uuid)
        skills_data = get_skills_resource(client)

        # prices are a bonus: if GitHub is down, everything else still works
        try:
            prices = get_prices(client)
        except (RuntimeError, httpx.RequestError, ValueError):
            prices = None

        # item list (star costs, gem slots) is a bonus too
        try:
            items_info = get_items_info(client)
        except (RuntimeError, httpx.RequestError, ValueError):
            items_info = None

        # pet stats + full pet list (for missing pets)
        try:
            pet_numbers = get_pet_numbers(client)
        except (RuntimeError, httpx.RequestError, ValueError):
            pet_numbers = None

        # accessory upgrade chains (for missing accessories)  # <<< NEW
        try:
            accessory_constants = get_accessory_constants(client)
        except (RuntimeError, httpx.RequestError, ValueError):
            accessory_constants = None

        # museum only for the selected profile, that's the one we show
        museum = None
        for profile in hypixel_data.get("profiles") or []:
            if profile.get("selected"):
                try:
                    museum = {
                        "profile_id": profile.get("profile_id"),
                        "members": get_museum_data(client, profile.get("profile_id")),
                    }
                except (RuntimeError, httpx.RequestError, ValueError):
                    museum = None

    return {
        "uuid": uuid,
        "hypixel_data": hypixel_data,
        "skills_resource": skills_data,
        "prices": prices,
        "items_info": items_info,
        "museum": museum,
        "pet_numbers": pet_numbers,
        "accessory_constants": accessory_constants,  # <<< NEW
        "profiles": hypixel_data.get("profiles") or [],
    }
