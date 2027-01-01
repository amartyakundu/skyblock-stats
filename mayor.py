# Current SkyBlock mayor + minister, when the term ends, and who's winning the open election.

import re
import time

from formatting import remove_font_symbols
from units import DAY, HOUR, MINUTE

# SkyBlock calendar: year 1 began at this real time, a year is 124 h, a day is 20 min
YEAR_ONE = 1560275700
YEAR_SECONDS = 124 * HOUR
DAY_SECONDS = 20 * MINUTE
TERM_START_DAY = 2 * 31 + 26          # Late Spring 27th, counted in days from the year's start


def clean(text):
    # drop § colour codes and the stat symbols only Minecraft's font has
    return remove_font_symbols(re.sub("§.", "", text))


def term_end(now=None):
    # next Late Spring 27th: the day a new mayor takes over
    now = now or time.time()
    year = int((now - YEAR_ONE) // YEAR_SECONDS)
    end = YEAR_ONE + year * YEAR_SECONDS + TERM_START_DAY * DAY_SECONDS
    if end <= now:
        end += YEAR_SECONDS
    return end


def get_votes(candidate):
    return candidate["votes"]


def read_candidates(current):
    # open election: candidates by votes, most first, with their share; None when no election is on
    if not current:
        return None
    total = 0
    for candidate in current.get("candidates") or []:
        total += candidate.get("votes") or 0
    candidates = []
    for candidate in current.get("candidates") or []:
        votes = candidate.get("votes") or 0
        perks = []
        for candidate_perk in candidate.get("perks") or []:
            # minister = the one perk they keep if they come second
            perks.append((candidate_perk["name"], bool(candidate_perk.get("minister"))))
        candidates.append({"name": candidate["name"], "votes": votes,
                           "share": votes / total if total else 0, "perks": perks})
    candidates.sort(key=get_votes, reverse=True)
    return {"year": current.get("year"), "candidates": candidates}


def read_election(election):
    # Hypixel's election answer (fetched in api.py) -> what the mayor label shows
    mayor = election["mayor"]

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
            "ends": term_end(),
            "election": read_candidates(election.get("current"))}


def get_head_ids(name):
    # NEU item ids with a mayor's head: normal mayors, then the special ones (Jerry, Scorpius, Derpy)
    key = name.upper().replace(" ", "_")
    return [key + "_MAYOR_MONSTER", key + "_SPECIAL_MAYOR_MONSTER"]


def time_left(seconds):
    # 4d 14h / 3h 20m / 12m
    seconds = max(0, int(seconds))
    days, hours, minutes = seconds // DAY, seconds % DAY // HOUR, seconds % HOUR // MINUTE
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
