# Current SkyBlock mayor + minister, and when the term ends.

import re
import time

import httpx

ELECTION_URL = "https://api.hypixel.net/v2/resources/skyblock/election"     # no key needed

# SkyBlock calendar: year 1 began at this real time, a year is 124 h, a day is 20 min
YEAR_ONE = 1560275700
YEAR_SECONDS = 124 * 60 * 60
DAY_SECONDS = 20 * 60
TERM_START_DAY = 2 * 31 + 26          # Late Spring 27th, counted in days from the year's start


def clean(text):
    # drop § colour codes and the stat symbols only Minecraft's font has
    text = re.sub("§.", "", text)
    letters = []
    for letter in text:
        if not "\ue000" <= letter <= "\uf8ff":
            letters.append(letter)
    text = "".join(letters)
    return re.sub(" +", " ", text).strip()


def term_end(now=None):
    # next Late Spring 27th: the day a new mayor takes over
    now = now or time.time()
    year = int((now - YEAR_ONE) // YEAR_SECONDS)
    end = YEAR_ONE + year * YEAR_SECONDS + TERM_START_DAY * DAY_SECONDS
    if end <= now:
        end += YEAR_SECONDS
    return end


def load_mayor():
    with httpx.Client(timeout=15) as client:
        response = client.get(ELECTION_URL)
    if response.status_code != 200:
        raise RuntimeError(f"Election API Error: {response.status_code}")
    mayor = response.json()["mayor"]

    minister = None
    if mayor.get("minister"):
        perk = mayor["minister"]["perk"]
        minister = {"name": mayor["minister"]["name"],
                    "perk": (perk["name"], clean(perk["description"]))}

    perks = []
    for mayor_perk in mayor["perks"]:
        perks.append((mayor_perk["name"], clean(mayor_perk["description"])))
    return {"name": mayor["name"],
            "perks": perks,
            "minister": minister,
            "ends": term_end()}


def time_left(seconds):
    # 4d 14h / 3h 20m / 12m
    seconds = max(0, int(seconds))
    days, hours, minutes = seconds // 86400, seconds % 86400 // 3600, seconds % 3600 // 60
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
