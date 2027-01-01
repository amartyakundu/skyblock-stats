# Dark and light mode in one place.
# Every colour has a name (CARD, TEXT, BUTTON...). Widgets ask for the name, never the hex,
# so a theme switch just builds the styles again from the new dict.
# A new theme later = one more dict here with the same names.

import os

THEMES = {
    "dark": {
        "BACKGROUND": "#0c1019",      # window
        "SIDEBAR": "#0f1520",
        "CARD": "#151c29",
        "CARD_OUTLINE": "#253043",
        "ACCENT": "#5de5bd",          # mint: maxed bars, Search button, chosen tab text
        "ACCENT_TEXT": "#0c1019",     # text on an ACCENT button
        "SELECTED": "#17312f",        # chosen menu item / segment background
        "BUTTON": "#1a2232",
        "BUTTON_HOVER": "#243047",
        "TEXT": "#f0f4ff",
        "MUTED": "#a1afc4",
        "FAINT": "#5d6a80",
        "GOLD": "#ffd375",
        "GREEN": "#5de5bd",
        "BLUE": "#76b6ff",            # bars still levelling
        "PINK": "#ff8ec6",
        "LILAC": "#c099ff",
        "RED": "#ff6b6b",
        "ROW_HOVER": "#1f2a3c",
        "EMPTY_SLOT": "#1a2231",
        "EMPTY_OUTLINE": "#36445c",   # outline of an empty grid slot
        "BACKDROP_TOP": "#2c1a40",    # dusk sky at the top of the page, fades into BACKGROUND
        "BACKDROP_STAR": "#b4b4d2",   # still pixel stars (None = no stars)
        "SLOT_TINT": 0.68,          # how much of the slot background goes into a rarity tint
        "GRID_FILL": (24, 50),      # rarity fill strength out of 255 in item grids: normal, hovered
        "BAR_BACKGROUND": "#263145",
        "SCROLL_HANDLE": "#374761",
        "DONUT_COLORS": ["#5de5bd", "#76b6ff", "#c099ff", "#ffd375", "#fa899a", "#667995"],
        "FLOOR_OUTLINES": {"normal_floors": "#3fbf5f", "master_floors": "#e04848"},
        "MEDAL_COLORS": {"bronze": "#d08a4e", "silver": "#c3ccd9", "gold": "#ffd375", "platinum": "#7fe3d4",
                         "diamond": "#76d6ff"},
        # player banner (dusk scene): text sits on a dark fade
        "LEVEL_COLOR": "#5ee6b8", "BANNER_FADE": (20, 20, 28), "BANNER_NAME": "#ffffff",
        "BANNER_SUBTEXT": "#c8c8d4", "BANNER_CHIP": (40, 40, 56, 230), "BANNER_TILE": (24, 24, 34, 215),
        "BANNER_BAR": "#2b2b3a", "BANNER_MENU": ("#16161e", "#282838", "#33334a", "#44445e"),
        "RARITY_COLORS": {
            "Common": "#f0f4ff", "Uncommon": "#55ff55", "Rare": "#6b8cff", "Epic": "#c34fd6",
            "Legendary": "#ffaa00", "Mythic": "#ff55ff", "Divine": "#55ffff",
            "Special": "#ff5555", "Very Special": "#ff5555",
        },
        # "§x" codes drawn straight on a card: Minecraft's own colours read fine on dark
        "CARD_CODES": {},
    },
    "light": {
        "BACKGROUND": "#eef2f8",
        "SIDEBAR": "#ffffff",
        "CARD": "#ffffff",
        "CARD_OUTLINE": "#d8e0eb",
        "ACCENT": "#12a37f",
        "ACCENT_TEXT": "#ffffff",
        "SELECTED": "#dcf4ec",
        "BUTTON": "#e6ecf4",
        "BUTTON_HOVER": "#d8e0eb",
        "TEXT": "#18202e",
        "MUTED": "#5c6a80",
        "FAINT": "#9aa6b8",
        "GOLD": "#c98a00",
        "GREEN": "#12a37f",
        "BLUE": "#2f7de1",
        "PINK": "#d63f8c",
        "LILAC": "#7c4ddb",
        "RED": "#d64545",
        "ROW_HOVER": "#e8eef6",
        "EMPTY_SLOT": "#e4eaf2",
        "EMPTY_OUTLINE": "#8391a7",
        "BACKDROP_TOP": "#d6e5fb",    # day sky
        "BACKDROP_STAR": None,
        "SLOT_TINT": 0.45,          # less background: pale rarity tints vanish on white
        "GRID_FILL": (70, 110),     # white shows through more, so stronger
        "BAR_BACKGROUND": "#e0e6ef",
        "SCROLL_HANDLE": "#c3ccd9",
        "DONUT_COLORS": ["#12a37f", "#2f7de1", "#8b5cf6", "#e0a000", "#e0607a", "#8391a7"],
        "FLOOR_OUTLINES": {"normal_floors": "#2e9e4a", "master_floors": "#cf3c3c"},
        "MEDAL_COLORS": {"bronze": "#a5612b", "silver": "#6f7b8c", "gold": "#c98a00", "platinum": "#14998a",
                         "diamond": "#1f8fd1"},
        # player banner (day scene): text sits on a pale fade
        "LEVEL_COLOR": "#0f9a77", "BANNER_FADE": (244, 248, 255), "BANNER_NAME": "#18202e",
        "BANNER_SUBTEXT": "#4a5568", "BANNER_CHIP": (255, 255, 255, 215), "BANNER_TILE": (255, 255, 255, 190),
        "BANNER_BAR": "#d3deec", "BANNER_MENU": ("#f4f8ff", "#ffffff", "#e6ecf4", "#d8e0eb"),
        # Minecraft's colours are made for a dark screen: deeper ones read on white
        "RARITY_COLORS": {
            "Common": "#4a5568", "Uncommon": "#1f9d45", "Rare": "#2f5fe0", "Epic": "#9431b8",
            "Legendary": "#d98200", "Mythic": "#cc33c0", "Divine": "#139bb5",
            "Special": "#d64545", "Very Special": "#d64545",
        },
        # the bright codes are hard to read on white cards, so light theme darkens them
        "CARD_CODES": {
            "a": "#1f9d45", "b": "#0f8ea6", "c": "#d23b3b", "d": "#b832b0", "e": "#a68a00",
            "6": "#c97800", "7": "#5c6a80", "9": "#2f5fe0", "f": "#18202e",
        },
    },
}


def resolve_theme(name):
    # "dark" / "light" / "windows" (follow the system setting) -> the theme to draw
    if name != "windows":
        return "light" if name == "light" else "dark"
    if os.name == "nt":
        import winreg
        path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                if winreg.QueryValueEx(key, "AppsUseLightTheme")[0]:
                    return "light"
        except OSError:
            pass
    else:
        # Linux / macOS: Qt reads the desktop's light / dark setting (needs the app made first)
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        app = QGuiApplication.instance()
        if app and app.styleHints().colorScheme() == Qt.ColorScheme.Light:
            return "light"
    return "dark"


def app_style(colours, arrow="", arrow_up=""):
    # stylesheet for the whole window, from one theme's colours; arrow / arrow_up = drop-down arrow pictures (closed / open)
    return f"""
QWidget {{color:{colours["TEXT"]}; font:14px 'Segoe UI';}}
#window, QScrollArea, #page {{background:{colours["BACKGROUND"]}; border:none;}}
#side {{background:{colours["SIDEBAR"]};}}
#card {{background:{colours["CARD"]}; border:1px solid {colours["CARD_OUTLINE"]}; border-radius:14px;}}
QPushButton {{text-align:left; padding:8px 12px; border:none; border-radius:8px; color:{colours["MUTED"]};}}
QPushButton:hover {{background:{colours["BUTTON_HOVER"]};}}
QPushButton:checked {{background:{colours["SELECTED"]}; color:{colours["ACCENT"]}; font-weight:bold;}}
QPushButton:disabled {{color:{colours["FAINT"]};}}
QProgressBar {{background:{colours["BAR_BACKGROUND"]}; border:none; border-radius:4px;}}
QProgressBar::chunk {{background:{colours["BLUE"]}; border-radius:4px;}}
QProgressBar[maxed="true"]::chunk {{background:{colours["ACCENT"]};}}
QScrollBar:vertical {{background:{colours["BACKGROUND"]}; width:12px;}}
QScrollBar::handle:vertical {{background:{colours["SCROLL_HANDLE"]}; border-radius:6px; min-height:40px;}}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}}
QToolTip {{background:#120723; color:white; border:2px solid #5420a0; padding:7px;}}
QLineEdit,QComboBox,QMenu,QAbstractItemView {{background:{colours["BUTTON"]};color:{colours["TEXT"]};
    border:1px solid {colours["CARD_OUTLINE"]};border-radius:7px;padding:5px}}
QMenu::item:selected {{background:{colours["SELECTED"]}}}
QComboBox::drop-down {{border:none; background:transparent; width:24px}}
QComboBox::down-arrow {{image:url("{arrow}"); width:10px; height:6px}}
QComboBox::down-arrow:on {{image:url("{arrow_up or arrow}")}}
#side QPushButton {{padding:5px 10px}}
#solid {{background:{colours["BUTTON"]}; color:{colours["TEXT"]}; padding:7px 14px}}
#solid:hover {{background:{colours["BUTTON_HOVER"]}}}
"""