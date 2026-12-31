# Every call the app makes to the internet lives here: Mojang, Hypixel, my server, SkyHelper, SkyCofl, NEU.
# Other files only read what comes back (prices.py, items.py, mayor.py, textures.py...).
#
# One cache for the whole app (resource_cache) and one table for how long each thing stays fresh (FRESH_FOR).

import base64
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from auctions import find_in_page, get_needle
from forge import get_forge_item_ids, load_recipes
from items import slim_item
from mayor import read_election
from neu_data import VERSION_FILE, get_changed_files, mark_checked, needs_check, save_data_files
from prices import get_bazaar_prices
from rarity import PET_RARITIES
from units import HOUR, MINUTE


# my Cloudflare Worker: holds the Hypixel key, so the app doesn't need one
SERVER_URL = "https://skyblock-stats.skyglass-sb.workers.dev"

# no key needed for any of these
MOJANG_LOOKUP_URL = "https://api.minecraftservices.com/minecraft/profile/lookup/name/"
MOJANG_PROFILE_URL = "https://sessionserver.mojang.com/session/minecraft/profile/"
VERSION_MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
SKILLS_URL = "https://api.hypixel.net/v2/resources/skyblock/skills"
COLLECTIONS_URL = "https://api.hypixel.net/v2/resources/skyblock/collections"
ITEMS_URL = "https://api.hypixel.net/v2/resources/skyblock/items"
ELECTION_URL = "https://api.hypixel.net/v2/resources/skyblock/election"
BAZAAR_URL = "https://api.hypixel.net/v2/skyblock/bazaar"
HYPIXEL_PACKS_URL = "https://api.hypixel.net/v2/resources/packs"
SKYHELPER_URL = "https://raw.githubusercontent.com/SkyHelperBot/Prices/main/pricesV2.json"
AUCTIONS_URL = "https://api.hypixel.net/v2/skyblock/auctions"    # whole AH, keyless, rebuilt once a minute
COFLNET = "https://sky.coflnet.com/api/"           # auction house data, credited on the money pages
NEU_REPO = "https://raw.githubusercontent.com/NotEnoughUpdates/NotEnoughUpdates-REPO/master/"
NEU_REPO_ZIP = "https://codeload.github.com/NotEnoughUpdates/NotEnoughUpdates-REPO/zip/refs/heads/master"
# recipe files GitHub Actions rebuilds every day (data.yml): plain file links, not the GitHub API
DATA_URL = "https://raw.githubusercontent.com/amartyakundu/skyblock-stats/main/"

# seconds each cached thing stays fresh before it's asked for again
FRESH_FOR = {
    "skyhelper_prices": 5 * MINUTE,
    "bazaar": 5 * MINUTE,           # bazaar prices change by the minute
    "ah_prices": 5 * MINUTE,
    "ah_sales": HOUR,        # sales numbers barely move: one SkyCofl ask per item per hour
    "items": HOUR,
    "skills": HOUR,
    "collections": HOUR,
    "pets": HOUR,
    "accessories": HOUR,
    "election": 10 * MINUTE,        # votes move all the time while an election is on
    "museum": 5 * MINUTE,           # switching profiles back and forth asks once
    "auctions": MINUTE,             # Hypixel rebuilds the AH list once a minute
    "garden": 5 * MINUTE,           # same as the server's cache, asking sooner gets the same answer
}
# seconds to wait on a server before giving up, by how much comes back
QUICK_TIMEOUT = 10      # one small file: a skin, one NEU item
TIMEOUT = 15            # Mojang and Hypixel lists: versions, packs, election
SLOW_TIMEOUT = 30       # player profiles and price lists, a few MB each
ZIP_TIMEOUT = 120       # zips: NEU repo (~25 MB), Hypixel's texture pack
MINECRAFT_TIMEOUT = 180  # the whole Minecraft game file, first run only
# downloads at once: 8 was fastest (16 made Mojang's server drop connections: 60 skins 7.5 s vs 2.3 s)
DOWNLOAD_WORKERS = 8
# SkyCofl sales asks at once; caps asks in flight, not the 100 a minute limit
SKYCOFL_WORKERS = 4
# AH pages read at once: each is ~2 MB, so a few at a time keeps RAM low
AUCTION_WORKERS = 4
# profile load: 7 downloads + coop names + the name lookups it hands back to the same pool
PROFILE_WORKERS = 16
resource_cache = {}     # name -> (time fetched, data)
uuid_cache = {}         # lowercase username -> uuid, names hardly ever change
name_cache = {}         # uuid -> username, for coop members
museum_cache = {}       # profile id -> (time fetched, museum)
museum_lock = threading.Lock()      # main + compare loads can save a museum at once
# museums kept at once: low RAM, so only the profile on screen + the one before
MUSEUMS_KEPT = 2
garden_cache = {}       # profile id -> (time fetched, garden or None)
garden_lock = threading.Lock()
GARDENS_KEPT = 2
auction_cache = {}      # item id -> (time searched, listings)
auction_lock = threading.Lock()
AUCTION_SEARCHES_KEPT = 2

# other files catch these without importing httpx
HTTPError = httpx.HTTPError
RequestError = httpx.RequestError


class InvalidUsernameError(Exception):
    pass


# ---------- the cache ----------

def get_cached(name, fetch, client):
    # resource from this session if it's fresh, else fetch it again
    saved = resource_cache.get(name)
    if saved and time.time() - saved[0] < FRESH_FOR[name]:
        return saved[1]
    data = fetch(client)
    resource_cache[name] = (time.time(), data)
    return data


def is_stale(prices):
    # money page prices older than the bazaar cache: time to load them again
    return not prices or time.time() - prices["fetched"] > FRESH_FOR["bazaar"]


def try_fetch(fetch, client):
    # bonus data: a failure just means None
    try:
        return fetch(client)
    except (RuntimeError, httpx.RequestError, ValueError):
        return None


# ---------- plain requests ----------

def make_client(timeout=SLOW_TIMEOUT):
    return httpx.Client(timeout=timeout)


def get_json(client, url, what):
    response = client.get(url)
    if response.status_code != 200:
        raise RuntimeError(f"{what} Error: {response.status_code}")
    return response.json()


def download(url, timeout):
    # one file's bytes; raises if it fails
    response = httpx.get(url, timeout=timeout)
    response.raise_for_status()
    return response.content


def download_all(urls, save, workers=DOWNLOAD_WORKERS):
    # many files at once, save(url, content) for each one that arrives; failed ones are skipped
    # waiting on the internet doesn't block Python, so threads help here
    with httpx.Client(timeout=QUICK_TIMEOUT) as client, ThreadPoolExecutor(max_workers=min(workers, len(urls))) as pool:
        def fetch_one(url):
            try:
                response = client.get(url)
                response.raise_for_status()
            except httpx.HTTPError:
                return                     # tried again later; worst case no picture
            save(url, response.content)

        list(pool.map(fetch_one, urls))


# ---------- players ----------

def get_from_server(client, path, what, missing=None):
    # one request to my server; its error message is used when it says no
    # missing: answer for a 404 (no garden yet) instead of an error
    response = client.get(SERVER_URL + path)
    if response.status_code == 200:
        return response.json()
    if response.status_code == 404 and missing is not None:
        try:
            cause = response.json().get("cause")
        except ValueError:
            cause = None
        if cause == "Unknown route":
            # my server is older than this app: the route isn't on it yet
            raise RuntimeError(f"{what}: the lookup server hasn't been updated for this yet")
        return missing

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

    mojang_response = client.get(MOJANG_LOOKUP_URL + username)

    if mojang_response.status_code == 200:
        mojang_data = mojang_response.json()
        uuid_cache[username.lower()] = mojang_data["id"]
        return mojang_data["id"]

    elif mojang_response.status_code in (400, 404):
        raise InvalidUsernameError("Invalid username or player not found.")

    raise RuntimeError(f"Mojang API Error: {mojang_response.status_code}")


def get_skin_info(uuid):
    # uuid -> (skin url, slim arms?) from Mojang. Raises on network errors.
    response = httpx.get(MOJANG_PROFILE_URL + uuid.replace("-", ""), timeout=QUICK_TIMEOUT)
    response.raise_for_status()
    for prop in response.json().get("properties") or []:
        if prop.get("name") == "textures":
            textures = json.loads(base64.b64decode(prop["value"]))["textures"]
            skin = textures.get("SKIN") or {}
            slim = (skin.get("metadata") or {}).get("model") == "slim"
            return skin.get("url"), slim
    return None, False


def get_player_name(client, uuid):
    # uuid -> username from Mojang (coop members only come as uuids)
    if uuid in name_cache:
        return name_cache[uuid]
    response = client.get(MOJANG_PROFILE_URL + uuid.replace("-", ""), timeout=QUICK_TIMEOUT)
    response.raise_for_status()
    name = response.json().get("name")
    name_cache[uuid] = name
    return name


def get_coop_names(client, pool, profiles):
    # uuid -> username for everyone in a coop with more than one member; failed ones are left out
    jobs = {}
    for profile in profiles:
        members = profile.get("members") or {}
        if len(members) < 2:
            continue
        for uuid in members:
            if uuid not in jobs:
                jobs[uuid] = pool.submit(get_player_name, client, uuid)
    names = {}
    for uuid, job in jobs.items():
        try:
            name = job.result()
        except (httpx.HTTPError, ValueError):
            continue
        if name:
            names[uuid] = name
    return names


def get_hypixel_data(client, uuid):
    # hypixel profiles, through my server
    return get_from_server(client, f"/profiles?uuid={uuid}", "Hypixel API")


def get_museum_data(client, profile_id):
    # museum, through my server (one call per profile)
    museum_data = get_from_server(client, f"/museum?profile={profile_id}", "Museum API")
    return museum_data.get("members") or {}


def get_museum(client, profile_id, use_saved=True):
    # one profile's museum, kept so switching back doesn't ask again
    saved = museum_cache.get(profile_id)
    if use_saved and saved and time.time() - saved[0] < FRESH_FOR["museum"]:
        return saved[1]
    museum = {"profile_id": profile_id, "members": get_museum_data(client, profile_id)}
    with museum_lock:
        museum_cache[profile_id] = (time.time(), museum)

        # too many kept: drop the oldest
        while len(museum_cache) > MUSEUMS_KEPT:
            oldest = None
            for key, value in museum_cache.items():
                if oldest is None or value[0] < museum_cache[oldest][0]:
                    oldest = key
            del museum_cache[oldest]
    return museum


def get_garden(client, profile_id, use_saved=True):
    # one profile's garden, None when it has none yet; kept like the museum
    saved = garden_cache.get(profile_id)
    if use_saved and saved and time.time() - saved[0] < FRESH_FOR["garden"]:
        return saved[1]
    answer = get_from_server(client, f"/garden?profile={profile_id}", "Garden API", missing={})
    garden = answer.get("garden")
    with garden_lock:
        garden_cache[profile_id] = (time.time(), garden)
        while len(garden_cache) > GARDENS_KEPT:
            oldest = None
            for key, value in garden_cache.items():
                if oldest is None or value[0] < garden_cache[oldest][0]:
                    oldest = key
            del garden_cache[oldest]
    return garden


def search_auctions(item_id, name, progress=None):
    # every page of Hypixel's AH (keyless), only the listings of this one item kept
    # progress(done, total) after each page, for the page's "x / y pages" line
    saved = auction_cache.get(item_id)
    if saved and time.time() - saved[0] < FRESH_FOR["auctions"]:
        return saved[1]
    needle = get_needle(item_id, name)
    with make_client() as client:
        first = get_json(client, AUCTIONS_URL + "?page=0", "Auction House")
        total = first.get("totalPages", 1)
        found = find_in_page(first, needle)
        done = [1]
        if progress:
            progress(1, total)

        def fetch_page(page):
            response = client.get(f"{AUCTIONS_URL}?page={page}")
            if response.status_code != 200:
                return []           # list got shorter while reading it: that page is gone
            return find_in_page(response.json(), needle)

        with ThreadPoolExecutor(max_workers=AUCTION_WORKERS) as pool:
            for matches in pool.map(fetch_page, range(1, total)):
                for listing in matches:
                    found.append(listing)
                done[0] += 1
                if progress:
                    progress(done[0], total)

    result = {"item_id": item_id, "name": name, "auctions": found, "fetched": time.time(),
              "updated": first.get("lastUpdated", 0) / 1000, "total": first.get("totalAuctions", 0)}
    with auction_lock:
        auction_cache[item_id] = (time.time(), result)
        while len(auction_cache) > AUCTION_SEARCHES_KEPT:
            oldest = None
            for key, value in auction_cache.items():
                if oldest is None or value[0] < auction_cache[oldest][0]:
                    oldest = key
            del auction_cache[oldest]
    return result


def forget_auctions(item_id):
    # Refresh: next search reads the AH again
    with auction_lock:
        auction_cache.pop(item_id, None)


def load_garden(skyblock_data, profile_id):
    # garden for the Farming page, only asked for when that page opens
    found = False
    for profile in skyblock_data.get("profiles") or []:
        if profile.get("profile_id") == profile_id:
            found = True
    if not found:
        return None
    with make_client() as client:
        return get_garden(client, profile_id)


def load_museum(skyblock_data, profile_id):
    # museum for a profile picked in the menu; None if it's not one of this player's
    found = False
    for profile in skyblock_data.get("profiles") or []:
        if profile.get("profile_id") == profile_id:
            found = True
    if not found:
        return None
    with make_client() as client:
        return get_museum(client, profile_id)


# ---------- game data (same for every player) ----------

def get_skills_resource(client):
    #skills api
    skills_response = client.get(SKILLS_URL)

    if skills_response.status_code != 200:
        raise RuntimeError(f"Skills API Error: {skills_response.status_code}")

    return skills_response.json().get("skills") or {}


def get_collections_resource(client):
    return get_json(client, COLLECTIONS_URL, "Collections API")


def get_items_list(client):
    # hypixel item list, every field of every item
    return get_json(client, ITEMS_URL, "Items API").get("items") or []


def get_items_info(client):
    # hypixel item list: star costs, gem slots, categories; forge items keep their head picture too
    skin_ids = get_forge_item_ids()
    items = {}
    for current_item in get_items_list(client):
        items[current_item["id"]] = slim_item(current_item, skin_ids)
    return items


def get_pet_numbers(client):
    # NEU pet list + stats per level (no key needed)
    pets_response = client.get(NEU_REPO + "constants/petnums.json")

    if pets_response.status_code != 200:
        raise RuntimeError(f"Pet data Error: {pets_response.status_code}")

    return pets_response.json()


def get_accessory_constants(client):
    # NEU: which accessory upgrades into which (Talisman -> Ring -> Artifact), no key needed
    misc_response = client.get(NEU_REPO + "constants/misc.json")

    if misc_response.status_code != 200:
        raise RuntimeError(f"Accessory data Error: {misc_response.status_code}")

    misc = misc_response.json()
    # only the two parts we use (the whole file is much bigger)
    return {
        "talisman_upgrades": misc.get("talisman_upgrades") or {},
        "ignored_talisman": misc.get("ignored_talisman") or [],
    }


def get_neu_item(file_name):
    # one NEU item file, None if it doesn't exist; raises RequestError when offline
    response = httpx.get(NEU_REPO + "items/" + file_name.replace(";", "%3B") + ".json", timeout=QUICK_TIMEOUT)
    if response.status_code != 200:
        return None
    return response.json()


def download_neu_repo():
    # the whole NEU repo as a zip (~25 MB), for build_recipes.py
    return httpx.get(NEU_REPO_ZIP, timeout=ZIP_TIMEOUT, follow_redirects=True).content


def update_data_files():
    # once a day: newer recipe files from our repo, only the ones that changed. Names of the new ones
    if not needs_check():
        return []
    with httpx.Client(timeout=SLOW_TIMEOUT) as client:
        remote_version = get_json(client, DATA_URL + VERSION_FILE, "Data files")
        changed = get_changed_files(remote_version)
        contents = {}
        for name in changed:
            response = client.get(DATA_URL + name)
            response.raise_for_status()
            json.loads(response.text)          # broken file: raises, nothing saved
            contents[name] = response.text
    if changed:
        save_data_files(remote_version, contents)
    mark_checked()
    return changed


def load_mayor():
    # current mayor + minister (no key needed)
    with httpx.Client(timeout=TIMEOUT) as client:
        return read_election(get_json(client, ELECTION_URL, "Election API"))


# ---------- pictures ----------

def get_minecraft_client(version_id):
    # Mojang's download info for one version's game file, None if Mojang doesn't list it
    manifest = httpx.get(VERSION_MANIFEST_URL, timeout=TIMEOUT).json()
    for version_data in manifest["versions"]:
        if version_data["id"] == version_id:
            return httpx.get(version_data["url"], timeout=TIMEOUT).json()["downloads"]["client"]
    return None


def get_pack_list():
    # Hypixel's official resource packs
    response = httpx.get(HYPIXEL_PACKS_URL, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()["packs"]


# ---------- prices ----------

def get_skyhelper_prices(client):
    # SkyHelper price list: item id -> coins
    return get_json(client, SKYHELPER_URL, "Prices API")


def get_bazaar(client):
    return get_bazaar_prices(get_json(client, BAZAAR_URL, "Bazaar API"))


def get_ah_prices(client):
    # lowest BIN of every item (SkyCofl), one request
    return get_json(client, COFLNET + "prices/neu", "AH prices")


def get_week_sales(client, item_id):
    # auction sales of one item in the last 7 days (SkyCofl); pets are PET_<TYPE> + a rarity
    path = f"item/price/{item_id}/history/week"
    if ";" in item_id:
        pet_type, _, number = item_id.partition(";")
        if not number.isdigit() or int(number) >= len(PET_RARITIES):
            return item_id, None       # odd pet id: no number rather than a wrong rarity
        path = f"item/price/PET_{pet_type}/history/week?Rarity={PET_RARITIES[int(number)]}"
    try:
        history = get_json(client, COFLNET + path, "AH sales")
    except (RuntimeError, httpx.RequestError, ValueError):
        return item_id, None           # no number: the page shows "?"
    if not isinstance(history, list):
        return item_id, None
    total = 0
    for point in history:
        if isinstance(point, dict):
            total += point.get("volume", 0) or 0
    return item_id, total


def get_ah_sales(client, item_ids):
    with ThreadPoolExecutor(max_workers=SKYCOFL_WORKERS) as pool:
        def fetch_week_sales(item_id):
            return get_week_sales(client, item_id)

        results = pool.map(fetch_week_sales, sorted(item_ids))
    sales = {}
    for item_id, total in results:
        if total is not None:
            sales[item_id] = total
    return sales


def get_forge_sales(client, item_ids):
    # sales from this session if fresh; a gap (failed ask) is asked again next load, not kept for an hour
    saved = resource_cache.get("ah_sales")
    sales = {}
    fetched = time.time()
    if saved and time.time() - saved[0] < FRESH_FOR["ah_sales"]:
        sales = dict(saved[1])
        fetched = saved[0]
    wanted = set()
    for item_id in item_ids:
        if item_id not in sales:
            wanted.add(item_id)
    if not wanted:
        return sales
    sales.update(get_ah_sales(client, wanted))
    resource_cache["ah_sales"] = (fetched, sales)
    return sales


# ---------- everything a page needs, at once ----------

def fetch_ah_prices(c):
    return get_cached("ah_prices", get_ah_prices, c)


def fetch_collections(c):
    return get_cached("collections", get_collections_resource, c)


def fetch_skyhelper_prices(c):
    return get_cached("skyhelper_prices", get_skyhelper_prices, c)


def fetch_items(c):
    return get_cached("items", get_items_info, c)


def fetch_pets(c):
    return get_cached("pets", get_pet_numbers, c)


def fetch_accessories(c):
    return get_cached("accessories", get_accessory_constants, c)


def load_forge_prices():
    # Everything the forge page needs that isn't the player: bazaar, AH, sales, collections.
    # one thread per job: bazaar, AH, collections
    with httpx.Client(timeout=SLOW_TIMEOUT) as client, ThreadPoolExecutor(max_workers=3) as pool:
        bazaar_job = pool.submit(get_cached, "bazaar", get_bazaar, client)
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

        sales = get_forge_sales(client, on_ah)

    return {"bazaar": bazaar, "ah": ah_prices, "sales": sales, "collections": collections,
            "fetched": time.time()}


def load_market_prices():
    # bazaar + lowest BINs for the craft and bits pages; shares the forge page's cache
    # one thread per job: bazaar, AH
    with httpx.Client(timeout=SLOW_TIMEOUT) as client, ThreadPoolExecutor(max_workers=2) as pool:
        bazaar_job = pool.submit(get_cached, "bazaar", get_bazaar, client)
        ah_job = pool.submit(get_cached, "ah_prices", get_ah_prices, client)
        return {"bazaar": bazaar_job.result(), "ah": ah_job.result(), "fetched": time.time()}


def load_skyblock_data(username, profile_id=None):
    #load profile data
    with httpx.Client(
        http2=False,
        timeout=SLOW_TIMEOUT
    ) as client, ThreadPoolExecutor(max_workers=PROFILE_WORKERS) as pool:
        uuid = get_minecraft_uuid(client, username)

        # everything below only needs the uuid, so it all runs at once
        hypixel_job = pool.submit(get_hypixel_data, client, uuid)
        collections_job = pool.submit(try_fetch, fetch_collections, client)
        skills_job = pool.submit(get_cached, "skills", get_skills_resource, client)
        # prices + item list are a bonus: if GitHub is down, everything else still works
        prices_job = pool.submit(try_fetch, fetch_skyhelper_prices, client)
        items_job = pool.submit(try_fetch, fetch_items, client)
        # pet stats + full pet list (for missing pets)
        pets_job = pool.submit(try_fetch, fetch_pets, client)
        # accessory upgrade chains (for missing accessories)
        misc_job = pool.submit(try_fetch, fetch_accessories, client)

        hypixel_data = hypixel_job.result()

        # museum only for the profile we show: the one picked in the menu, else the selected one
        museum_id = None
        for profile in hypixel_data.get("profiles") or []:
            if profile.get("selected"):
                museum_id = profile.get("profile_id")
        for profile in hypixel_data.get("profiles") or []:
            if profile_id and profile.get("profile_id") == profile_id:
                museum_id = profile_id

        # coop names for the collection hover, asked at once while the museum loads
        names_job = pool.submit(get_coop_names, client, pool, hypixel_data.get("profiles") or [])

        museum = None
        if museum_id:
            try:
                museum = get_museum(client, museum_id, use_saved=False)    # a search always asks again
            except (RuntimeError, httpx.RequestError, ValueError):
                museum = None

        skills_data = skills_job.result()
        prices = prices_job.result()
        items_info = items_job.result()
        pet_numbers = pets_job.result()
        accessory_constants = misc_job.result()
        names = names_job.result()

    return {
        "uuid": uuid,
        "hypixel_data": hypixel_data,
        "collections_resource": collections_job.result(),
        "skills_resource": skills_data,
        "prices": prices,
        "items_info": items_info,
        "museum": museum,
        "names": names,
        "pet_numbers": pet_numbers,
        "accessory_constants": accessory_constants,
        "profiles": hypixel_data.get("profiles") or [],
    }
