"""Talk to the Mojang and Hypixel APIs."""

import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from networth import get_prices, get_items_info


# my Cloudflare Worker: holds the Hypixel key, so the app doesn't need one
SERVER_URL = "https://skyblock-stats.skyglass-sb.workers.dev"


# files that are the same for every player: fetched once, then kept a while
RESOURCE_CACHE_SECONDS = 60 * 60
resource_cache = {}     # name -&gt; (time fetched, data)
uuid_cache = {}         # lowercase username -&gt; uuid, names hardly ever change


class InvalidUsernameError(Exception):
    pass


def get_cached(name, fetch, client):
    # resource from this session if it's fresh, else fetch it again
    saved = resource_cache.get(name)
    if saved and time.time() - saved[0] < RESOURCE_CACHE_SECONDS:
        return saved[1]
    data = fetch(client)
    resource_cache[name] = (time.time(), data)
    return data


def try_fetch(fetch, client):
    # bonus data: a failure just means None
    try:
        return fetch(client)
    except (RuntimeError, httpx.RequestError, ValueError):
        return None


def get_from_server(client, path, what):
    # one request to my server; its error message is used when it says no
    response = client.get(SERVER_URL + path)
    if response.status_code == 200:
        return response.json()

    try:
        cause = response.json().get("cause")
    except ValueError:
        cause = None
    if response.status_code == 429:
        raise RuntimeError(cause or "Server is busy, try again soon")
    raise RuntimeError(f"{what} Error: {response.status_code}" + (f" ({cause})" if cause else ""))


def get_minecraft_uuid(client, username):
    #mojang api
    username = username.strip()
    if not username:
        raise InvalidUsernameError("Please enter a Minecraft username.")
    if username.lower() in uuid_cache:
        return uuid_cache[username.lower()]

    mojang_url = f"https://api.minecraftservices.com/minecraft/profile/lookup/name/{username}"
    mojang_response = client.get(mojang_url)

    if mojang_response.status_code == 200:
        mojang_data = mojang_response.json()
        uuid_cache[username.lower()] = mojang_data["id"]
        return mojang_data["id"]

    elif mojang_response.status_code in (400, 404):
        raise InvalidUsernameError("Invalid username or player not found.")

    raise RuntimeError(f"Mojang API Error: {mojang_response.status_code}")


def get_hypixel_data(client, uuid):
    # hypixel profiles, through my server
    return get_from_server(client, f"/profiles?uuid={uuid}", "Hypixel API")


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


def get_accessory_constants(client):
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
    # museum, through my server (one call per profile)
    museum_data = get_from_server(client, f"/museum?profile={profile_id}", "Museum API")
    return museum_data.get("members") or {}


def load_skyblock_data(username):
    #load profile data
    with httpx.Client(
        http2=False,
        timeout=30
    ) as client, ThreadPoolExecutor(max_workers=6) as pool:
        uuid = get_minecraft_uuid(client, username)

        # everything below only needs the uuid, so it all runs at once
        hypixel_job = pool.submit(get_hypixel_data, client, uuid)
        skills_job = pool.submit(get_cached, "skills", get_skills_resource, client)
        # prices + item list are a bonus: if GitHub is down, everything else still works
        prices_job = pool.submit(try_fetch, get_prices, client)
        items_job = pool.submit(try_fetch, get_items_info, client)
        # pet stats + full pet list (for missing pets)
        pets_job = pool.submit(try_fetch, lambda c: get_cached("pets", get_pet_numbers, c), client)
        # accessory upgrade chains (for missing accessories)
        misc_job = pool.submit(try_fetch, lambda c: get_cached("accessories", get_accessory_constants, c), client)

        hypixel_data = hypixel_job.result()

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

        skills_data = skills_job.result()
        prices = prices_job.result()
        items_info = items_job.result()
        pet_numbers = pets_job.result()
        accessory_constants = misc_job.result()

    return {
        "uuid": uuid,
        "hypixel_data": hypixel_data,
        "skills_resource": skills_data,
        "prices": prices,
        "items_info": items_info,
        "museum": museum,
        "pet_numbers": pet_numbers,
        "accessory_constants": accessory_constants,
        "profiles": hypixel_data.get("profiles") or [],
    }
