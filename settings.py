# The app's settings: one settings.json in the save folder, plus what every option starts as.

import json
import os
import threading
from paths import SAVE_FOLDER, get_save_path
from bits import DEFAULT_SETTINGS as BITS_DEFAULTS
from crafting import DEFAULT_SETTINGS as CRAFT_DEFAULTS
from forge import DEFAULT_SETTINGS as FORGE_DEFAULTS

SETTINGS_FILE = get_save_path("settings.json")

# Settings page + top bar options, used until the player changes them
DEFAULTS = {
    "theme": "dark",           # "dark", "light" or "windows" (follow the Windows setting)
    "smooth": True,            # smooth animations
    "open_last": True,         # open the last searched player on start
    "ui_size": "auto",         # percent, or "auto" to fit the screen
}

# money pages save a dict each; their defaults stay next to the code that reads them
PAGE_DEFAULTS = {"forge": FORGE_DEFAULTS, "bits": BITS_DEFAULTS, "craft": CRAFT_DEFAULTS}


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as file:
            settings = json.load(file)
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def save_settings(settings):
    os.makedirs(SAVE_FOLDER, exist_ok=True)
    # temp file first, then swap: a crash mid-save can't wipe the old settings
    temp_file = f"{SETTINGS_FILE}.{threading.get_ident()}.tmp"
    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(settings, file)
    os.replace(temp_file, SETTINGS_FILE)


def get_setting(settings, key):
    return settings.get(key, DEFAULTS[key])


def get_page_settings(settings, page):
    # defaults first, then whatever was saved on top
    page_settings = dict(PAGE_DEFAULTS[page])
    saved = settings.get(page)
    if isinstance(saved, dict):
        page_settings.update(saved)
    return page_settings


def save_setting(key, value):
    settings = load_settings()
    settings[key] = value
    try:
        save_settings(settings)
    except OSError:
        return False               # can't save: still changes, just not remembered
    return True
