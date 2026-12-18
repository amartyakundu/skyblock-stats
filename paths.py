# Where the app keeps its files.
# From source (python skyglass.py): everything next to the code, same as always.
# As the installed .exe: the code folder is swapped out on every update, so downloads
# (Hypixel pack, Minecraft pictures, skins, heads) live in %LOCALAPPDATA%\Skyglass\data instead
import os
import sys

FROZEN = getattr(sys, "frozen", False)
CODE_FOLDER = os.path.dirname(os.path.abspath(__file__))     # bundled json files sit here too

if FROZEN:
    DATA_FOLDER = os.path.join(os.getenv("LOCALAPPDATA") or os.path.expanduser("~"), "Skyglass", "data")
else:
    DATA_FOLDER = CODE_FOLDER
