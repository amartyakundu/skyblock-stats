# Recipe files build_recipes.py makes from the NEU repo (minions, forge, craft, bits, skins, trees, museum, garden).
# GitHub Actions rebuilds them every day (.github/workflows/data.yml) and puts them on main.
# The app looks once a day in the background (api.update_data_files) and keeps the new copies in
# DATA_FOLDER/neu_data. The copy shipped with the app is used until a newer one is downloaded.
import json
import os
import time

from paths import CODE_FOLDER, get_path
from units import DAY

DATA_FILES = ["minions.json", "forge_recipes.json", "craft_recipes.json", "item_sources.json", "bits_shop.json",
              "item_skins.json", "skill_trees.json", "museum_sets.json", "garden.json"]
# file hashes + when they last changed, made by build_recipes.py next to the data files
VERSION_FILE = "data_version.json"
UPDATE_FOLDER = get_path("neu_data")
CHECKED_FILE = os.path.join(UPDATE_FOLDER, "checked.json")
# NEU changes a few times a week: one look a day is plenty
CHECK_EVERY = DAY


def read_json(path):
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def get_version(folder):
    return read_json(os.path.join(folder, VERSION_FILE)) or {"updated": 0, "files": {}}


def use_downloaded():
    # downloaded copy only when it's newer than the one shipped (an app update can bring newer data)
    downloaded = get_version(UPDATE_FOLDER)
    return downloaded["updated"] > get_version(CODE_FOLDER)["updated"]


def get_data_path(name):
    downloaded = os.path.join(UPDATE_FOLDER, name)
    if use_downloaded() and os.path.exists(downloaded):
        return downloaded
    return os.path.join(CODE_FOLDER, name)


def needs_check():
    checked = read_json(CHECKED_FILE) or {}
    return time.time() - checked.get("time", 0) > CHECK_EVERY


def mark_checked():
    try:
        os.makedirs(UPDATE_FOLDER, exist_ok=True)
        with open(CHECKED_FILE, "w", encoding="utf-8") as file:
            json.dump({"time": time.time()}, file)
    except OSError:
        pass


def get_changed_files(remote_version):
    # files whose hash differs from the copy in use
    if use_downloaded():
        current = get_version(UPDATE_FOLDER)
    else:
        current = get_version(CODE_FOLDER)
    if remote_version.get("updated", 0) <= current["updated"]:
        return []
    changed = []
    for name in DATA_FILES:
        remote_hash = remote_version.get("files", {}).get(name)
        if remote_hash and remote_hash != current["files"].get(name):
            changed.append(name)
    return changed


def save_data_files(remote_version, contents):
    # contents: name -> text. Files the server didn't change are copied from the shipped ones,
    # so the folder always holds one matching set. Version file last: half a save is never used.
    os.makedirs(UPDATE_FOLDER, exist_ok=True)
    for name in DATA_FILES:
        text = contents.get(name)
        if text is None:
            if use_downloaded() and os.path.exists(os.path.join(UPDATE_FOLDER, name)):
                continue
            try:
                with open(os.path.join(CODE_FOLDER, name), encoding="utf-8") as file:
                    text = file.read()
            except OSError:
                continue
        temp_path = os.path.join(UPDATE_FOLDER, name + ".part")
        with open(temp_path, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(temp_path, os.path.join(UPDATE_FOLDER, name))
    temp_path = os.path.join(UPDATE_FOLDER, VERSION_FILE + ".part")
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(remote_version, file, indent=1)
    os.replace(temp_path, os.path.join(UPDATE_FOLDER, VERSION_FILE))
