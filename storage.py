# Remember the last searched player, so the app shows them straight away next time.

import json
import os
import time

# AppData on Windows, ~/.local/share on Linux; not the code folder (the .exe can't always write next to itself)
SAVE_FOLDER = os.path.join(os.getenv("APPDATA") or os.getenv("XDG_DATA_HOME")
                           or os.path.join(os.path.expanduser("~"), ".local", "share"), "SkyblockStats")
SAVE_FILE = os.path.join(SAVE_FOLDER, "last_search.json")


def save_last_search(username, skyblock_data):
    os.makedirs(SAVE_FOLDER, exist_ok=True)
    # "hypixel_data" holds the same profiles as "profiles": don't save them twice
    data = {}
    for key, value in skyblock_data.items():
        if key != "hypixel_data":
            data[key] = value
    saved = {"username": username, "saved_at": time.time(), "data": data}

    # temp file first, then swap: a crash mid-save can't break the old save
    temp_file = SAVE_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(saved, file)
    os.replace(temp_file, SAVE_FILE)


def load_last_search():
    try:
        with open(SAVE_FILE, encoding="utf-8") as file:
            saved = json.load(file)
    except (OSError, ValueError):
        return None   # no save yet, or a broken file

    if not isinstance(saved, dict) or "username" not in saved or "data" not in saved:
        return None
    return saved


def get_saved_age_text(saved_at):
    # 42 -> "just now", 300 -> "5m ago", 7200 -> "2h ago", 172800 -> "2d ago"
    seconds = max(0, time.time() - (saved_at or 0))
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h ago"
    return f"{int(seconds // 86400)}d ago"


# ---- last chosen profile, per player ----
# its own tiny file: switching profiles shouldn't rewrite the big save
PROFILE_FILE = os.path.join(SAVE_FOLDER, "chosen_profiles.json")


def load_profile_choices():
    try:
        with open(PROFILE_FILE, encoding="utf-8") as file:
            choices = json.load(file)
    except (OSError, ValueError):
        return {}
    return choices if isinstance(choices, dict) else {}


def get_profile_choice(username):
    # profile id picked last time for this player, or None (= their in-game one)
    return load_profile_choices().get(username.lower())


def save_profile_choice(username, profile_id):
    os.makedirs(SAVE_FOLDER, exist_ok=True)
    choices = load_profile_choices()
    choices[username.lower()] = profile_id
    temp_file = PROFILE_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(choices, file)
    os.replace(temp_file, PROFILE_FILE)
