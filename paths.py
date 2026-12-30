# Where the app keeps its files: one folder for everything it saves or downloads.
# Windows: %LOCALAPPDATA%\Skyglass\data, inside the folder the app is installed to (Velopack)
# Linux: ~/.local/share/Skyglass, the AppImage's unpacked copy sits in there too (app/)
# From source (python skyglass.py): the same folder, so the code folder stays clean.
# Only the json files shipped with the app stay next to the code (CODE_FOLDER).
import os
import shutil
import sys

FROZEN = getattr(sys, "frozen", False)
CODE_FOLDER = os.path.dirname(os.path.abspath(__file__))     # bundled json files sit here too
HOME = os.path.expanduser("~")

if os.name == "nt":
    DATA_FOLDER = os.path.join(os.getenv("LOCALAPPDATA") or HOME, "Skyglass", "data")
else:
    DATA_FOLDER = os.path.join(os.getenv("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share"), "Skyglass")

SAVE_FOLDER = os.path.join(DATA_FOLDER, "save")    # settings, last search, chosen profiles

# saves up to v1.1.4: %APPDATA%\SkyblockStats (Linux: ~/.local/share/SkyblockStats)
OLD_SAVE_FOLDER = os.path.join(os.getenv("APPDATA") or os.getenv("XDG_DATA_HOME")
                               or os.path.join(HOME, ".local", "share"), "SkyblockStats")
OLD_SAVE_FILES = ["settings.json", "last_search.json", "chosen_profiles.json"]


def get_path(*parts):
    # a file or folder inside the data folder
    return os.path.join(DATA_FOLDER, *parts)


def get_save_path(name):
    # a file inside the save folder
    return os.path.join(SAVE_FOLDER, name)


def get_code_path(*parts):
    # a file shipped with the app
    return os.path.join(CODE_FOLDER, *parts)


def move_old_saves():
    # once: saves in the old folder move to the new one, then the old folder goes if it's empty
    if not os.path.isdir(OLD_SAVE_FOLDER):
        return
    try:
        os.makedirs(SAVE_FOLDER, exist_ok=True)
        for name in OLD_SAVE_FILES:
            old_file = os.path.join(OLD_SAVE_FOLDER, name)
            if os.path.exists(old_file) and not os.path.exists(get_save_path(name)):
                shutil.move(old_file, get_save_path(name))
        os.rmdir(OLD_SAVE_FOLDER)      # fails on purpose when anything else is still in there
    except OSError:
        pass


move_old_saves()
