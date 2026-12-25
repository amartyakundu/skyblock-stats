# Fill heads/ with every SkyBlock head, so pages never wait on Mojang for one.
#
# heads/ is not in git: the app runs this by itself the first time it starts
# (start_in_background), hidden and at low priority. By hand: python build_heads.py
# Sources: Hypixel's item list (every item that is a head, pet skins too),
# NEU's pet files (MIT licence) and the slayer/dungeon heads the GUI shows.
# Anything new that a player has later is still drawn and saved by the app itself.

import base64
import json
import atexit
import os
import subprocess
import sys
import time

from api import get_items_list, get_pet_numbers, make_client
from textures import TextureLoader, PET_TIER_NUMBERS, HEADS_FOLDER, get_head_file

PET_TIERS = ("COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY", "MYTHIC")
DONE_FILE = os.path.join(HEADS_FOLDER, "built.txt")   # only there once a whole build finished
BUILD_FLAG = "--build-heads"   # how the .exe (later) knows to be the head builder
# first run, the full item list on what may be a slow connection: twice the app's usual wait
ITEMS_TIMEOUT = 60
# how much the builder gives way to other programs (higher = lower priority, 19 at most)
BACKGROUND_NICENESS = 10


def skin_url_from_value(value):
    # head texture value (base64 json) -> skin url
    try:
        return json.loads(base64.b64decode(value))["textures"]["SKIN"]["url"]
    except (ValueError, KeyError, TypeError):
        return None


def main():
    started = time.time()
    loader = TextureLoader()
    os.makedirs(HEADS_FOLDER, exist_ok=True)

    # every head item, pet skins included
    with make_client(ITEMS_TIMEOUT) as client:
        items = get_items_list(client)
    urls = set()
    pet_heads = loader.load_pet_heads()
    for item in items:
        url = skin_url_from_value((item.get("skin") or {}).get("value"))
        if url:
            urls.add(url)
            if item["id"].startswith("PET_SKIN_"):
                pet_heads[item["id"]] = url        # same name the app looks pets up by
    print(f"{len(urls)} head items")

    # every pet at every rarity (NEU), missing rarities fall back to the nearest one
    with make_client() as client:
        pet_types = get_pet_numbers(client).keys()
    requested_heads = set()
    for pet_type in pet_types:
        for tier in PET_TIERS:
            requested_heads.add((pet_type, tier, None))
    loader.prepare_pet_heads(requested_heads)
    pet_urls = []
    for head_url in loader.load_pet_heads().values():
        if head_url:
            pet_urls.append(head_url)
    urls.update(pet_urls)
    print(f"{len(urls)} with pets")

    # slayer and dungeon boss heads from the GUI (qt_pages) (mob textures stay out: they're Mojang's)
    from qt_pages import SLAYER_HEADS, DUNGEON_BOSS_HEADS
    texture_url = "http://textures.minecraft.net/texture/"
    slayer_urls = []
    for texture_path in SLAYER_HEADS.values():
        slayer_urls.append(texture_url + texture_path)
    urls.update(slayer_urls)
    boss_urls = []
    for kind, skin_id in DUNGEON_BOSS_HEADS:
        if kind == "skin":
            boss_urls.append(texture_url + skin_id)
    urls.update(boss_urls)

    missing = []
    for head_url in urls:
        if not os.path.exists(get_head_file(head_url)):
            missing.append(head_url)
    print(f"{len(urls)} heads, {len(missing)} to draw")
    skins = []
    for head_url in missing:
        skins.append({"skin_url": head_url})
    loader.prefetch_skins(skins)
    failed = 0
    for url in missing:
        try:
            loader.make_head_icon(url)
        except Exception:
            failed += 1                 # skin gone from Mojang's server
    loader.save_pet_heads()

    files = []
    for file_name in os.listdir(HEADS_FOLDER):
        if file_name.endswith(".png"):
            files.append(file_name)
    sizes = []
    for file_name in files:
        sizes.append(os.path.getsize(os.path.join(HEADS_FOLDER, file_name)))
    size = sum(sizes)
    summary = f"{len(files)} heads, {size / 1024 / 1024:.1f} MB, {failed} failed, {time.time() - started:.0f} s"
    with open(DONE_FILE, "w", encoding="utf-8") as file:
        file.write(time.strftime("%Y-%m-%d %H:%M") + " " + summary + "\n")
    print("done: " + summary)


def lower_priority():
    return os.nice(BACKGROUND_NICENESS)


def start_in_background():
    # First run only: build every head in a hidden, low-priority process so the app stays smooth.
    # Killed when the app closes; the next launch carries on (finished heads are skipped).
    # Heads a page needs right now still come from the app's own late heads.
    if os.path.exists(DONE_FILE):
        return None
    if getattr(sys, "frozen", False):
        command = [sys.executable, BUILD_FLAG]            # the .exe runs itself
    else:
        command = [sys.executable, os.path.abspath(__file__)]
    if sys.platform == "win32":
        low_priority = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS}
    else:
        low_priority = {"preexec_fn": lower_priority}     # Linux/macOS: no windows to hide
    try:
        process = subprocess.Popen(
            command, cwd=os.path.dirname(os.path.abspath(__file__)),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **low_priority)
    except OSError:
        return None                     # no heads ahead of time: late heads still work

    def stop_process():
        return process.poll() is None and process.kill()

    atexit.register(stop_process)
    return process


if __name__ == "__main__":
    main()
