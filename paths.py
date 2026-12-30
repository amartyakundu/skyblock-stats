# Where the app keeps its files.
# From source (python skyglass.py): everything next to the code, same as always.
# As the installed app: the code folder is swapped out on every update, so downloads
# (Hypixel pack, Minecraft pictures, skins, heads) live in %LOCALAPPDATA%\Skyglass\data instead
# (Linux: ~/.local/share/Skyglass)
import os
import sys

FROZEN = getattr(sys, "frozen", False)
CODE_FOLDER = os.path.dirname(os.path.abspath(__file__))     # bundled json files sit here too

if FROZEN and os.name == "nt":
    DATA_FOLDER = os.path.join(os.getenv("LOCALAPPDATA") or os.path.expanduser("~"), "Skyglass", "data")
elif FROZEN:
    DATA_FOLDER = os.path.join(os.getenv("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share"),
                               "Skyglass")
else:
    DATA_FOLDER = CODE_FOLDER
