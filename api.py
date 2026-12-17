# Talk to the Mojang and Hypixel APIs.

import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from networth import get_prices, get_items_info
from forge import get_bazaar_prices, load_recipes


# my Cloudflare Worker: holds the Hypixel key, so the app doesn't need one
SERVER_URL = "https://skyblock-stats.skyglass-sb.workers.dev"


# files that are the same for every player: fetched once, then kept a while
RESOURCE_CACHE_SECONDS = 60 * 60
FORGE_PRICE_SECONDS = 5 * 60      # bazaar moves fast: forge prices are fetched again after 5 min
BAZAAR_URL = "https://api.hypixel.net/v2/skyblock/bazaar"                          # no key needed
COLLECTIONS_URL = "https://api.hypixel.net/v2/resources/skyblock/collections"      # no key needed
COFLNET = "https://sky.coflnet.com/api/"           # auction house data, credited on the forge page
AH_SALES_SECONDS = 60 * 60                          # sales numbers barely move: one SkyCofl ask per item per hour
PET_RARITIES = ["COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY", "MYTHIC"]
resource_cache = {}     # name -&gt; (time fetched, data)
uuid_cache = {}         # lowercase username -&gt; uuid, names hardly ever change


class InvalidUsernameError(Exception):
    pass


def get_cached(name, fetch, client, seconds=RESOURCE_CACHE_SECONDS):
    # resource from this session if it's fresh, else fetch it again
    saved = resource_cache.get(name)
    if saved and time.time() - saved[0] < seconds:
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
    if response.status_code == 403:
        # Hypixel turned the server's key down (dev keys expire every few days)
        raise RuntimeError("The lookup server's Hypixel key has expired. Try again later.")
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


def get_json(client, url, what):
    response = client.get(url)
    if response.status_code != 200:
        raise RuntimeError(f"{what} Error: {response.status_code}")
    return response.json()


def get_bazaar(client):
    return get_bazaar_prices(get_json(client, BAZAAR_URL, "Bazaar API"))


def get_collections_resource(client):
    return get_json(client, COLLECTIONS_URL, "Collections API")


def get_ah_prices(client):
    # lowest BIN of every item (SkyCofl), one request
    return get_json(client, COFLNET + "prices/neu", "AH prices")


def get_week_sales(client, item_id):
    # auction sales of one item in the last 7 days (SkyCofl); pets are PET_<TYPE> + a rarity
    path = f"item/price/{item_id}/history/week"
    if ";" in item_id:
        pet_type, _, number = item_id.partition(";")
        path = f"item/price/PET_{pet_type}/history/week?Rarity={PET_RARITIES[int(number)]}"
    try:
        history = get_json(client, COFLNET + path, "AH sales")
    except (RuntimeError, httpx.RequestError, ValueError):
        return item_id, None           # no number: the page shows "?"
    total = 0
    for point in history:
        total += point.get("volume", 0)
    return item_id, total


def get_ah_sales(client, item_ids):
    # 4 at a time keeps well under SkyCofl's limit (100 a minute)
    with ThreadPoolExecutor(max_workers=4) as pool:
        def fetch_week_sales(item_id):
            return get_week_sales(client, item_id)

        results = pool.map(fetch_week_sales, sorted(item_ids))
    sales = {}
    for item_id, total in results:
        if total is not None:
            sales[item_id] = total
    return sales


def fetch_ah_prices(c):
    return get_cached("ah_prices", get_ah_prices, c, FORGE_PRICE_SECONDS)


def fetch_collections(c):
    return get_cached("collections", get_collections_resource, c)


def load_forge_prices():
    # Everything the forge page needs that isn't the player: bazaar, AH, sales, collections.
    with httpx.Client(timeout=30) as client, ThreadPoolExecutor(max_workers=3) as pool:
        bazaar_job = pool.submit(get_cached, "bazaar", get_bazaar, client, FORGE_PRICE_SECONDS)
        ah_job = pool.submit(try_fetch, fetch_ah_prices, client)
        collections_job = pool.submit(try_fetch, fetch_collections, client)
        bazaar = bazaar_job.result()
        ah_prices = ah_job.result() or {}
        collections = collections_job.result()

        # bazaar items have their own sales numbers; the rest come from the auction house
        on_ah = set()
        for recipe in load_recipes():
            if recipe["id"] not in bazaar:
                on_ah.add(recipe["id"])

        def fetch_sales(c):
            return get_ah_sales(c, on_ah)

        sales = get_cached("ah_sales", fetch_sales, client, AH_SALES_SECONDS)

    return {"bazaar": bazaar, "ah": ah_prices, "sales": sales, "collections": collections,
            "fetched": time.time()}


def load_market_prices():
    # bazaar + lowest BINs for the craft and bits pages; shares the forge page's cache
    with httpx.Client(timeout=30) as client, ThreadPoolExecutor(max_workers=2) as pool:
        bazaar_job = pool.submit(get_cached, "bazaar", get_bazaar, client, FORGE_PRICE_SECONDS)
        ah_job = pool.submit(get_cached, "ah_prices", get_ah_prices, client, FORGE_PRICE_SECONDS)
        return {"bazaar": bazaar_job.result(), "ah": ah_job.result(), "fetched": time.time()}


def fetch_pets(c):
    return get_cached("pets", get_pet_numbers, c)


def fetch_accessories(c):
    return get_cached("accessories", get_accessory_constants, c)


def load_skyblock_data(username):
    #load profile data
    with httpx.Client(
        http2=False,
        timeout=30
    ) as client, ThreadPoolExecutor(max_workers=6) as pool:
        uuid = get_minecraft_uuid(client, username)

        # everything below only needs the uuid, so it all runs at once
        hypixel_job = pool.submit(get_hypixel_data, client, uuid)
        collections_job = pool.submit(try_fetch, fetch_collections, client)
        skills_job = pool.submit(get_cached, "skills", get_skills_resource, client)
        # prices + item list are a bonus: if GitHub is down, everything else still works
        prices_job = pool.submit(try_fetch, get_prices, client)
        items_job = pool.submit(try_fetch, get_items_info, client)
        # pet stats + full pet list (for missing pets)
        pets_job = pool.submit(try_fetch, fetch_pets, client)
        # accessory upgrade chains (for missing accessories)
        misc_job = pool.submit(try_fetch, fetch_accessories, client)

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
        "collections_resource": collections_job.result(),
        "skills_resource": skills_data,
        "prices": prices,
        "items_info": items_info,
        "museum": museum,
        "pet_numbers": pet_numbers,
        "accessory_constants": accessory_constants,
        "profiles": hypixel_data.get("profiles") or [],
    }
