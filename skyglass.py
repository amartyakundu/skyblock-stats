import os
# numpy's maths library starts a helper thread per CPU core, each holding memory;
# the skin's maths is tiny, so one thread is just as fast (must be set before numpy loads)
for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(name, "1")
import stat
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt, QRect, QPoint, QEvent, QPropertyAnimation, QEasingCurve, QThread, Signal, Slot
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QFontDatabase, QFontMetrics, QPixmap
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QLabel, QPushButton, QToolTip, QScrollArea,
    QVBoxLayout, QHBoxLayout, QGridLayout, QProgressBar, QSizePolicy,
    QLayout, QSpacerItem
)
import time
import startscreen
import qt_pages as ui
import themes
from qt_widgets import Panel, Switch, Reveal, pix, lore, fade_out, play
from PySide6.QtCore import QTimer, QRectF, QProcess, QVariantAnimation, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QButtonGroup, QStackedWidget, QComboBox, QLineEdit, QMenu, QCompleter
from build_heads import start_in_background
from formatting import format_money
from html import escape
import textwrap
from api import FRESH_FOR, load_mayor, update_data_files
from mayor import time_left
from textures import TextureLoader, CACHE_FOLDER, get_head_file, render_head, LARGE_HEAD_SIZE
from paths import DATA_FOLDER, FROZEN, get_path
from settings import load_settings, get_setting, get_page_settings, save_setting
import build_heads
import updater
import compare
from Main import get_museum_member
import version
from units import HOUR_MS, MINUTE_MS
from sizes import FONT_BIG, FONT_BODY, FONT_HEADING, FONT_LARGE, FONT_MEDIUM, FONT_SMALL, FONT_STAT, FONT_TINY, FONT_TITLE

SIZES = (90, 100, 110, 125, 150)
AUTO_SIZE = "auto"
DESIGN_HEIGHT = 1080             # screen height (after Windows scaling) the layout was drawn for
SPLASH_BACKGROUND = "#16161c"   # loading screen, before any theme
MAX_PAGE_WIDTH = 1600           # wider windows centre the page instead of stretching it
SHORT_WINDOW = 700              # below this height the banner shrinks
BANNER_HEIGHT = 132
BANNER_HEIGHT_SHORT = 112
BANNER_MARGIN = 11
BANNER_MARGIN_SHORT = 4
HEAD_SIZE = 94
HEAD_SIZE_SHORT = 68
NAV_GAP = 10                    # space above each menu group
NAV_GAP_COMPACT = 3
NAV_PADDING_COMPACT = "padding:2px 10px"
SKIN_MIN_HEIGHT = 70            # less spare room than this and the skin hides


def screen_height():
    # main screen height after Windows display scaling, 0 when unknown
    if os.name != "nt":
        return 0
    try:
        import ctypes
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(1) * 96 // user32.GetDpiForSystem()
    except (AttributeError, OSError, ZeroDivisionError):
        return 0


def pick_auto_size():
    # biggest size that keeps the layout in proportion: 1080 tall -> 100%, 1440 -> 125%, 2160 -> 150%
    height = screen_height()
    if not height:
        return 100
    target = height * 100 / DESIGN_HEIGHT
    chosen = SIZES[0]
    for size in SIZES:
        if size <= target:
            chosen = size
    return chosen


def configure_size(settings):
    size = get_setting(settings, "ui_size")
    if size == AUTO_SIZE:
        scale = pick_auto_size()
    elif size in SIZES:
        scale = size
    else:
        size = scale = 100
    # Qt reads this once, before it creates any screens.
    os.environ["QT_SCALE_FACTOR"] = str(scale / 100)
    return size


# Use cached textures for offscreen checks.
class LocalTextures(TextureLoader):
    def get_hypixel_pack_file(self, on_status):
        packs = Path(CACHE_FOLDER).glob("hypixel_skyblock_*.zip")
        return max(packs, key=lambda path: path.stat().st_mtime, default=None)

    def make_head_icon(self, skin_url, wait=False, size=LARGE_HEAD_SIZE):
        path = Path(get_head_file(skin_url))
        if path.exists():
            with Image.open(path) as image:
                return image.convert("RGBA").resize((size, size), Image.LANCZOS)
        skin = Path(CACHE_FOLDER) / (skin_url.split("/")[-1] + ".png")
        if skin.exists():
            with Image.open(skin) as image:
                return render_head(image.convert("RGBA"), size)



    def prepare_pet_heads(self, keys):
        pass


def tint(item):
    return ui.RARITY_COLORS.get(item.get("rarity_name") or item.get("rarity"), ui.MUTED)


class Grid(QFrame):
    def __init__(self, parent, cell, limit=0):
        super().__init__()
        self.cell = cell
        self.limit = limit
        self.columns = 0
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        self.grid.setSizeConstraint(QLayout.SetNoConstraint)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        parent.addWidget(self)

    def resizeEvent(self, event):
        count = self.grid.count()
        columns = max(1, min(self.limit or count, (self.width() + 8) // (self.cell + 8)))
        if columns != self.columns:
            widgets = [self.grid.takeAt(0).widget() for _ in range(count)]
            for i, widget in enumerate(widgets):
                self.grid.addWidget(widget, i // columns, i % columns)
            self.columns = columns
        height = self.grid.totalHeightForWidth(self.width())
        self.setFixedHeight(max(height, self.grid.sizeHint().height()))


def boss_lore(item):
    amount = item["amount"]
    tier = item["tier"]
    note = "Basic to Infernal x1-x5" if item["name"] == "Kuudra" else "Master x2"
    lines = [f"Tier §e{tier} / {item['max_tier']}", f"Completions §a{amount:,} §7({note})"]
    if item["maxed"]:
        lines.append("§6Maxed")
    else:
        reward, target = item["rewards"][tier]
        lines.append(f"Next §e{reward} §7({target - amount:,} more)")
    lines.append("Rewards")
    for reward, required in item["rewards"]:
        color = "§a" if amount >= required else "§7"
        lines.append(f"{color}{required:,}  {reward}")
    return lines


class LoadoutPills(QWidget):
    def __init__(self, entries, select):
        super().__init__()
        self.buttons = []
        themed(self, lambda: f"""
            QPushButton {{background:{ui.BUTTON}; color:{ui.TEXT}; border-radius:17px;
                          font-weight:bold; text-align:center; padding:0 16px;}}
            QPushButton:hover {{background:{ui.BUTTON_HOVER};}}
            QPushButton:checked {{background:{ui.ACCENT}; color:{ui.ACCENT_TEXT};}}
        """)
        for entry in entries:
            button = QPushButton(entry["name"].replace("&", "&&"), self)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.clicked.connect(lambda checked, item=entry: select(item))
            button.setFixedHeight(34)
            self.buttons.append(button)
        self.buttons[0].setChecked(True)
        self.setFixedHeight(34)

    def resizeEvent(self, event):
        x = y = 0
        for button in self.buttons:
            # measured here, not when made: the font size is only final once styled
            button.ensurePolished()
            font = QFont(button.font())
            font.setBold(True)
            button.setFixedWidth(QFontMetrics(font).horizontalAdvance(button.text().replace("&&", "&")) + 40)
            if x and x + button.width() > self.width():
                x = 0
                y += 42
            button.move(x, y)
            x += button.width() + 8
        self.setFixedHeight(y + 34)


class Tiles(QWidget):
    def __init__(self, window, items, columns=0, pets=False, collections=False):
        super().__init__()
        self.items = items
        self.icons = window.icons
        self.fixed = columns
        self.collections = collections
        self.step = 78 if pets or collections else 62
        self.pets = pets or collections
        self.show_recomb = False
        self.hover = -1
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.host = window
        self.measure_tiles(600)

    def measure_tiles(self, width):
        self.cols = self.fixed or max(1, width // self.step)
        self.pitch = min(self.step, width // self.cols)
        if self.collections:
            self.cols = min(self.cols, len(self.items))
            self.pitch = width // self.cols
        self.height_step = min(self.step, self.pitch) + (16 if self.pets else 0)
        rows = (len(self.items) + self.cols - 1) // self.cols
        self.setFixedHeight(rows * self.height_step)

    def resizeEvent(self, event):
        self.measure_tiles(event.size().width())

    def mouseMoveEvent(self, event):
        x, y = event.position().toPoint().toTuple()
        col = x // max(1, self.pitch)
        index = y // max(1, self.height_step) * self.cols + col
        if col >= self.cols or index >= len(self.items):
            index = -1
        if index != self.hover:
            self.hover = index
            self.update()
        item = self.items[index] if index >= 0 else None
        if item and item["name"] != "Empty":
            if "type" in item:
                item = self.host.get_pet_tooltip(item, "level" not in item)
            elif "magical_power" in item:
                item = self.host.get_owned_tooltip(item) if item.get("lore") else self.host.get_accessory_tooltip(item)
            self.host.tip(item, event)
        else:
            self.host.tip(None)

    def leaveEvent(self, event):
        self.hover = -1
        self.host.tip(None)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
        size = min(self.step, self.pitch) - 6
        first = event.rect().top() // max(1, self.height_step) * self.cols
        last = (event.rect().bottom() // max(1, self.height_step) + 1) * self.cols
        for i in range(first, min(last, len(self.items))):
            item = self.items[i]
            y, x = divmod(i, self.cols)
            rect = QRect(x * self.pitch + 2, y * self.height_step + 2, size, size)
            if self.collections:
                rect.setWidth(self.pitch - 6)
            if self.pets:
                rect.setHeight(size + 16)
            if not rect.intersects(event.rect()):
                continue
            empty = not item or item["name"] == "Empty"
            color = QColor(ui.EMPTY_OUTLINE if empty else tint(item))
            color.setAlpha(48 if empty else 155)
            painter.setPen(QPen(QColor(ui.TEXT) if i == self.hover else color, 1.5))
            color.setAlpha(ui.GRID_FILL[1] if i == self.hover else ui.GRID_FILL[0])
            painter.setBrush(color)
            painter.drawRoundedRect(rect, 9, 9)
            if empty:
                continue
            if self.show_recomb and any("§k" in line for line in item["lore"][-2:]):
                corner = rect.topRight()
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(ui.GOLD))
                painter.drawPolygon([corner + QPoint(-size // 4, 2), corner + QPoint(-3, 2),
                                     corner + QPoint(-3, size // 4)])
            art = QRect(rect.x(), rect.y(), rect.width(), size)
            art_image = self.icons.get(id(item))
            if "type" in item:
                art_image = self.host.item_icons["pets"].get((item["type"], item["rarity"], item.get("skin")))
            picture = None
            if art_image:
                key = id(art_image)
                if key not in self.host.pixmaps:
                    self.host.pixmaps[key] = pix(art_image)
                picture = self.host.pixmaps[key]
            painter.setPen(QColor(tint(item)))
            if picture:
                edge = size - 10 if size < 70 else int(size * 0.8)     # icon grows with the tile
                scaled = picture.scaled(edge, edge, Qt.KeepAspectRatio, Qt.FastTransformation)
                painter.drawPixmap(art.center() - scaled.rect().center(), scaled)
            else:
                painter.drawText(art, Qt.AlignCenter, item["name"][:2].upper())
            if self.pets:
                if "maxed" in item:
                    caption = f"Tier {item['tier']}"
                    painter.setPen(QColor(ui.GOLD if item["maxed"] else ui.TEXT))
                elif "level" in item:
                    caption = f"LVL {item['level']}"
                    painter.setPen(QColor(ui.ACCENT if item["level"] >= item["max_level"] else ui.TEXT))
                else:
                    painter.setPen(QColor(ui.MUTED))
                    caption = painter.fontMetrics().elidedText(item["name"], Qt.ElideRight, size-3)
                painter.drawText(rect.adjusted(0, 0, 0, -5), Qt.AlignBottom | Qt.AlignHCenter, caption)
            elif item.get("count", 1) > 1:
                painter.setPen(QColor(ui.TEXT))
                painter.drawText(rect.adjusted(0, 0, -4, -2), Qt.AlignBottom | Qt.AlignRight,
                                 format_money(item["count"]))


            if item.get("missing_too") or item.get("stored_in"):
                painter.setBrush(QColor(ui.GOLD))
                painter.drawEllipse(rect.topRight() + QPoint(-5, 5), 4, 4)


class MinionGrid(QWidget):
    def __init__(self, window, entries, name_width):
        super().__init__()
        self.host = window
        self.entries = entries
        self.name_width = name_width
        self.setMouseTracking(True)
        self.measure(600)

    def measure(self, width):
        self.columns = min(3, max(1, width // (self.name_width + 332)))
        self.rows = (len(self.entries) + self.columns - 1) // self.columns
        self.setFixedHeight(40 * self.rows)

    def resizeEvent(self, event):
        self.measure(self.width())

    def mouseMoveEvent(self, event):
        x, y = event.position().toPoint().toTuple()
        index = x // max(1, self.width() // self.columns) * self.rows + y // 40
        if index >= len(self.entries):
            self.host.tip(None)
            return
        item = self.entries[index]
        tiers = ", ".join(map(str, sorted(item["crafted"]))) or "None"
        self.host.tip({"name": item["name"], "lore": ["Crafted tiers  §a" + tiers]}, event)

    def leaveEvent(self, event):
        self.host.tip(None)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        width = self.width() // self.columns
        name_width = min(self.name_width, max(0, width - 200))
        offset = 52 + name_width
        step = min(26, max(6, (width - offset - 16) // 12))

        # Snap the origin and pitch separately so every pip has the same edges.
        device = painter.deviceTransform()
        logical, _ = device.inverted()
        scale = device.m11()
        pitch = round(step * scale)
        pip_width = pitch - round(3 * scale)
        pip_height = round(20 * scale)
        for index, item in enumerate(self.entries):
            col, row = divmod(index, self.rows)
            x, y = col * width, row * 40
            if not event.rect().intersects(QRect(x, y, width, 40)):
                continue
            image = self.host.icons.get(id(item))
            if image:
                if id(image) not in self.host.pixmaps:
                    self.host.pixmaps[id(image)] = pix(image)
                painter.drawPixmap(QRect(x, y + 4, 32, 32), self.host.pixmaps[id(image)])
            else:
                painter.setPen(QColor(ui.MUTED))
                painter.drawText(QRect(x, y, 32, 40), Qt.AlignCenter, item["name"][:2].upper())
            left, top = device.map(float(x + offset), float(y + 10))
            painter.setPen(QColor(ui.TEXT if item["crafted"] else ui.MUTED))
            name = item["name"].removesuffix(" Minion")
            name = painter.fontMetrics().elidedText(name, Qt.ElideRight, name_width)
            painter.drawText(x + 40, y + 25, name)
            for tier in range(1, item["max_tier"] + 1):
                px = round(left) + (tier - 1) * pitch
                rect = logical.mapRect(QRectF(px, round(top), pip_width, pip_height))
                filled = tier in item["crafted"]
                color = QColor(ui.ACCENT if filled else ui.MUTED)
                color.setAlpha(255 if filled else 38)
                painter.setPen(Qt.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(rect, 4, 4)
                if step >= 22:
                    painter.setPen(QColor(ui.ACCENT_TEXT if filled else ui.MUTED))
                    painter.drawText(rect, Qt.AlignCenter, str(tier))


def animation(widget, prop):
    anim = QPropertyAnimation(widget, prop, widget)
    anim.setDuration(210)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    return anim


def box(parent, horizontal=False, name="", margin=0, owner=None):
    widget = QFrame(owner)
    widget.setObjectName(name)
    layout = QHBoxLayout(widget) if horizontal else QVBoxLayout(widget)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(10)
    if parent is not None:
        parent.addWidget(widget)
    layout.frame = layout.parentWidget()
    return layout


def colour(value):
    # a theme colour name ("MUTED"), a function giving a colour, or a fixed hex
    if callable(value):
        return value()
    if isinstance(value, str) and value in ui.THEMES[ui.THEME]:
        return ui.THEMES[ui.THEME][value]
    return value or ui.TEXT


def themed(widget, style):
    # style() builds the stylesheet from the current theme; run again on every theme switch
    widget.theme_style = style
    widget.setStyleSheet(style())


def label(parent, text, size=FONT_MEDIUM, color=None, bold=False, wrap=False):
    # color: a theme name like "MUTED", so it follows theme switches
    widget = QLabel(str(text))
    widget.setTextFormat(Qt.PlainText)
    widget.setWordWrap(wrap)
    themed(widget, lambda: f"color:{colour(color)};font-size:{size}px;font-weight:{700 if bold else 400}")
    parent.addWidget(widget)
    return widget


# colour code for each powder name on the tree views
POWDER_COLOURS = {"Mithril Powder": "2", "Gemstone Powder": "d", "Glacite Powder": "b",
                  "Forest Whispers": "2", "Desert Whispers": "6"}


class ClickRow(QFrame):
    # a frame you can click (compare rows open their details)
    def __init__(self):
        super().__init__()
        self.clicked = None
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.clicked:
            self.clicked()
        super().mousePressEvent(event)


def clear_layout(layout):
    # remove every widget in a layout (the compare page builds its cards again)
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def card(parent, title="", owner=None):
    layout = box(parent, name="card", margin=17, owner=owner)
    if title:
        label(layout, title, FONT_TITLE, "TEXT", True)
    layout.frame = layout.parentWidget()
    return layout


def progress(parent, name, value, fraction):
    row = box(parent, True)
    label(row, name, FONT_MEDIUM, "TEXT", True)
    row.addStretch()
    label(row, value, FONT_BODY, "ACCENT" if fraction >= 1 else "MUTED")
    bar = QProgressBar()
    bar.setTextVisible(False)
    bar.setFixedHeight(8)
    bar.setProperty("maxed", fraction >= 1)
    bar.setValue(min(100, round(fraction * 100)))
    parent.addWidget(bar)



def picture_usage(clear=False):
    project = Path(DATA_FOLDER).resolve()
    sizes = {"Hypixel pack": 0, "Minecraft pictures": 0, "Skins": 0, "Heads": 0}

    def scan(folder, root):
        with os.scandir(folder) as entries:
            for entry in entries:
                path = Path(entry.path)
                info = entry.stat(follow_symlinks=False)
                # Never follow links or Windows junctions outside the cache.
                if entry.is_symlink() or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise OSError("Unexpected link in picture folder")
                if clear and not path.resolve(strict=True).is_relative_to(root):
                    raise OSError("Unexpected picture path")
                if entry.is_dir(follow_symlinks=False):
                    scan(path, root)
                    if clear:
                        path.rmdir()
                elif clear:
                    path.unlink()
                else:
                    if root.name == "heads":
                        group = "Heads"
                    elif entry.name.startswith("hypixel_skyblock_"):
                        group = "Hypixel pack"
                    elif entry.name.startswith("minecraft_"):
                        group = "Minecraft pictures"
                    else:
                        group = "Skins"
                    sizes[group] += info.st_size

    for name in ("texture_cache", "heads"):
        root = project / name
        if root.is_symlink() or root.resolve() != root:
            raise OSError("Unexpected picture folder")
        if root.exists():
            scan(root, root)
    return sizes


class Task(QThread):
    ready = Signal(object, object)

    def run(self):
        try:
            self.ready.emit(self.work(), None)
        except Exception as error:
            self.ready.emit(None, str(error))


class Skin(QLabel):
    model = None

    def resizeEvent(self, event):
        self.render_skin()

    def reset(self, event=None):
        self.yaw, self.pitch = ui.DEFAULT_YAW, ui.DEFAULT_PITCH
        self.render_skin()

    mouseDoubleClickEvent = reset

    def render_skin(self, quick=False):
        if self.model:
            self.setPixmap(pix(self.model.render(self.yaw, self.pitch, max(1, min(154, self.height())), supersample=1 if quick else 2)))
        else:
            self.clear()

    def mousePressEvent(self, event):
        self.origin = event.position(), self.yaw, self.pitch

    def mouseMoveEvent(self, event):
        point, yaw, pitch = self.origin
        delta = event.position() - point
        self.yaw = (yaw + delta.x() * .8) % 360
        self.pitch = max(-89, min(89, pitch + delta.y() * .6))
        self.render_skin(True)

    def mouseReleaseEvent(self, event):
        self.render_skin()


class Banner(QWidget):
    def resizeEvent(self, event):
        self.refresh()

    def refresh(self):
        self.scene = pix(self.window().make_background(self.width(), self.height()))
        self.update()

    def paintEvent(self, event):
        QPainter(self).drawPixmap(0, 0, self.scene)


class ChipButton(QPushButton):
    # a checked chip turns bold: size it for the bold text, so it never gets cut off
    def sizeHint(self):
        hint = super().sizeHint()
        font = QFont(self.font())
        font.setBold(True)
        extra = QFontMetrics(font).horizontalAdvance(self.text()) - self.fontMetrics().horizontalAdvance(self.text())
        return QSize(hint.width() + max(0, extra) + 4, hint.height())

    def minimumSizeHint(self):
        return self.sizeHint()


def action(layout, title, callback):
    button = QPushButton(title)
    button.clicked.connect(lambda: callback())
    layout.addWidget(button)
    return button


class Window(QWidget, ui.Pages):
    start_size = 100
    status = Signal(str)

    def __init__(self, saved=None, offline=False):
        super().__init__()
        if QApplication.platformName() == "offscreen" and not QFontDatabase.families():
            for name in ("segoeui.ttf", "segoeuib.ttf", "seguisym.ttf"):
                QFontDatabase.addApplicationFont(str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name))
            QApplication.setFont(QFont("Segoe UI", 10))
        self.setWindowTitle(startscreen.APP_NAME)
        self.setObjectName("window")

        self.offline = offline
        self.textures = LocalTextures() if offline else TextureLoader()
        self.jobs = []
        self.history = ["Overview"]
        self.future = []
        self.current = "Overview"
        self.sections = []
        self.buttons = []
        self.icons = {}
        self.pixmaps = {}
        self.username = ""
        self.profile_id = self.skyblock_data = None
        self.forge_prices = self.market_prices = None
        self.forge_loading = self.market_loading = False
        self.forge_error = self.market_error = self.craft_message = None
        self.forge_icons, self.market_icons = {}, {}
        self.forge_page_index = self.bits_page_index = 0
        self.craft_matches = []
        settings = load_settings()
        ui.smooth = get_setting(settings, "smooth")
        self.theme_mode = get_setting(settings, "theme")
        ui.apply_theme(ui.resolve_theme(self.theme_mode))
        self.forge_settings = get_page_settings(settings, "forge")
        self.bits_settings = get_page_settings(settings, "bits")
        self.craft_settings = get_page_settings(settings, "craft")
        self.setMinimumSize(760, 480)
        self.centred = []               # (scroll area, layout, side margin, bottom margin)
        self.anchor = None
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.finish_resize)
        self.popup = QLabel(self)
        self.popup.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.popup.setTextFormat(Qt.RichText)
        self.popup.setStyleSheet(f"background:{ui.TOOLTIP_BACKGROUND};color:white;border:2px solid {ui.TOOLTIP_BORDER};padding:9px")
        self.popup.hide()
        self.pinned = False
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        # sidebar: the menu scrolls on small screens, Settings stays pinned at the bottom
        column = box(root, name="side")
        column.setSpacing(0)
        self.sidebar = column.frame
        menu_area = QScrollArea()
        self.menu_area = menu_area
        menu_area.setWidgetResizable(True)
        menu_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        column.addWidget(menu_area, 1)
        side = box(None, name="side", margin=8)
        self.menu = side.frame
        self.menu_height = None
        self.compact = False
        self.nav_gaps = []
        menu_area.setWidget(side.frame)
        side.setSpacing(3)
        self.sidebar.setFixedWidth(195)
        title = label(side, "✦  Skyglass", FONT_HEADING, "ACCENT", True)
        title.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        side.addSpacing(8)
        self.nav = {}
        for group, entries in ui.MENU:
            gap = QSpacerItem(0, NAV_GAP, QSizePolicy.Minimum, QSizePolicy.Fixed)
            side.addItem(gap)
            self.nav_gaps.append(gap)
            heading = label(side, group, FONT_TINY, "MUTED", True)
            heading.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)     # don't soak up spare height
            for name, enabled in entries:
                button = action(side, name, lambda n=name: self.show_page(n))
                button.setCheckable(True)
                button.setEnabled(enabled)
                self.nav[name] = button
                if name in ui.SCROLL_PAGES:
                    self.buttons.append(button)
        self.skin = Skin()
        self.skin.reset()
        self.skin.setScaledContents(False)
        self.skin.setAlignment(Qt.AlignCenter)
        self.skin.setMinimumSize(0, 0)
        self.skin.setMaximumHeight(160)
        self.skin.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        side.addStretch(1)                  # spare height goes here, not between groups
        side.addWidget(self.skin, 1)
        footer = box(column, name="side", margin=8)
        self.nav["Settings"] = action(footer, "⚙  Settings", lambda: self.show_page("Settings"))
        self.nav["Settings"].setCheckable(True)
        body = box(root)
        self.body = body
        top = box(body, True)
        self.toolbar = top
        self.input = QLineEdit()
        self.input.setMinimumWidth(200)
        self.input.setPlaceholderText("Minecraft username")
        self.input.returnPressed.connect(self.search)
        top.addWidget(self.input)
        action(top, "Search", self.search)
        action(top, "Refresh", lambda: self.search(self.username))
        self.note = label(top, "Enter a username", FONT_BODY, "MUTED")
        self.note.setWordWrap(True)
        self.note.setMaximumHeight(42)
        self.note.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        top.addWidget(self.note, 1)
        # current mayor, top right: perks on hover
        self.mayor = None
        self.mayor_label = label(top, "", FONT_BODY, "MUTED")
        self.mayor_label.hide()
        # open election next to it: who's winning on hover
        self.election_label = label(top, "", FONT_BODY, "MUTED")
        self.election_label.hide()
        self.mayor_loaded = 0
        self.mayor_loading = False
        self.mayor_timer = QTimer(self)
        self.mayor_timer.timeout.connect(self.show_mayor)
        action(top, "☀ / ☾", self.toggle_theme)
        self.status.connect(self.note.setText)
        self.update_bar = QWidget()
        self.update_bar.setObjectName("card")       # same look as the cards, and themes swap it for free
        update_row = QHBoxLayout(self.update_bar)
        update_row.setContentsMargins(12, 5, 12, 5)
        self.update_text = label(update_row, "", FONT_BODY, "TEXT", True)
        self.update_text.setCursor(Qt.PointingHandCursor)
        self.update_text.hover_item = {"html": ""}
        update_row.addStretch()
        self.update_now = action(update_row, "Update now", self.download_update)
        self.update_now.setObjectName("solid")
        self.update_later = action(update_row, "Later", self.hide_update_bar)
        self.update_progress = QProgressBar()
        self.update_progress.setFixedWidth(150)
        self.update_progress.setFixedHeight(8)
        self.update_progress.setTextVisible(False)
        update_row.addWidget(self.update_progress)
        self.update_progress.hide()
        self.update_close = action(update_row, "Close", self.hide_update_bar)
        self.update_close.hide()
        body.addWidget(self.update_bar)
        self.update_bar.hide()
        self.pending_update = None
        self.download_value = 0
        self.download_poll = QTimer(self)
        self.download_poll.timeout.connect(self.poll_update_progress)
        self.banner = Banner()
        body.addWidget(self.banner)
        self.banner.setFixedHeight(BANNER_HEIGHT)
        self.banner.hide()
        row = QHBoxLayout(self.banner)
        self.banner_row = row
        self.head = QLabel()
        self.head.setFixedSize(HEAD_SIZE, HEAD_SIZE)
        self.head.setScaledContents(True)
        row.addWidget(self.head)
        self.rank = box(row)
        self.name = label(self.rank, "", FONT_HEADING, "TEXT", True)
        self.profiles = QComboBox()
        self.profiles.activated.connect(self.choose)
        self.rank.addWidget(self.profiles)
        self.rank.frame.setMaximumWidth(345)
        row.setStretch(1, 1)
        row.addStretch()
        self.deck = QStackedWidget()
        body.addWidget(self.deck, 1)
        self.area = QScrollArea()
        self.deck.addWidget(self.area)
        self.area.setWidgetResizable(True)
        prompt = QLabel("Search for a player at the top to see their stats.")
        prompt.setAlignment(Qt.AlignCenter)
        prompt.setObjectName("page")
        self.area.setWidget(prompt)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.bar = self.area.verticalScrollBar()
        self.scroll = animation(self.bar, b"value")
        self.target = 0
        self.bar.valueChanged.connect(self.highlight)
        self.bar.sliderPressed.connect(self.scroll.stop)
        self.bar.sliderPressed.connect(self.cancel_anchor)
        self.scroll.finished.connect(self.track_section)
        self.bar.sliderReleased.connect(self.track_section)
        self.viewport = self.area.viewport()

        for name, draw in (("Forge", self.draw_forge), ("Craft", self.draw_craft), ("Bits", self.draw_bits)):
            area = QScrollArea()
            area.setWidgetResizable(True)
            layout = box(None, name="page", margin=12)
            panel = Panel(layout, draw)
            setattr(self, name.lower()+"_panel", panel)
            self.centre(area, layout, 12, 12)
            layout.addStretch()
            area.setWidget(layout.parentWidget())
            self.deck.addWidget(area)
        self.build_compare_page()
        self.build_settings(settings)
        self.apply_style()
        QApplication.instance().installEventFilter(self)
        QApplication.instance().aboutToQuit.connect(self.stop)
        if saved:
            self.search(saved["username"], saved)

    def build_settings(self, settings):
        area = QScrollArea()
        area.setWidgetResizable(True)
        page = box(None, name="page", margin=20)
        area.setWidget(page.frame)
        self.deck.addWidget(area)
        self.centre(area, page, 20, 20)
        header = box(page, True)
        label(header, "Settings", FONT_HEADING, "TEXT", True)
        header.addStretch()
        action(header, "✕", self.go_back)

        def choices(title, options, selected, change):
            panel = card(page, title)
            row = box(panel, True)
            group = QButtonGroup(panel.frame)
            buttons = {}
            for value, text in options:
                button = ChipButton(text)
                button.clicked.connect(lambda checked=False, value=value: change(value))
                row.addWidget(button)
                button.setCheckable(True)
                group.addButton(button)
                button.setChecked(value == selected)
                buttons[value] = button
            row.addStretch()
            return buttons

        self.themes = choices("Theme", [("dark", "Dark"), ("light", "Light"),
                                         ("windows", "Follow Windows" if os.name == "nt" else "Follow system")], self.theme_mode, self.set_theme)
        self.theme_timer = QTimer(self)
        self.theme_timer.timeout.connect(self.check_theme)
        self.theme_timer.start(4000)

        smooth = Switch("Smooth animations")
        smooth.setChecked(ui.smooth)
        smooth.slide.setCurrentTime(smooth.slide.duration())
        smooth.clicked.connect(self.set_smooth)
        card(page, "Animations").addWidget(smooth)

        choices("Start-up", [(True, "Open the last player"), (False, "Start with an empty search")],
                get_setting(settings, "open_last"), lambda value: self.preference("open_last", value))
        choices("UI size", [(AUTO_SIZE, "Auto")] + [(size, f"{size}%") for size in SIZES], self.start_size, self.set_size)
        restart = box(page, True)
        self.restart_row = restart.frame
        label(restart, "Restart to apply", FONT_MEDIUM, "MUTED")
        restart.addStretch()
        action(restart, "Restart", self.restart)
        self.restart_row.hide()
        self.head_builder = None
        self.pictures_busy = False
        self.pictures_cleared = False
        panel = card(page, "Pictures")
        self.picture_total = label(panel, "Measuring...", wrap=True)
        self.picture_details = label(panel, "", FONT_BODY, "MUTED", wrap=True)
        row = box(panel, True)
        self.picture_button = action(row, "Clear and re-download", self.clear_pictures)
        self.picture_restart = action(row, "Restart now", self.restart)
        for button in (self.picture_button, self.picture_restart):
            button.setObjectName("solid")       # looks like a button, not plain text
        self.picture_restart.hide()
        row.addStretch()
        about = card(page, "About")
        about_row = box(about, True)
        label(about_row, f"Skyglass {version.VERSION}", FONT_MEDIUM, "TEXT", True)
        about_row.addStretch()
        self.check_updates_button = action(about_row, "Check for updates", self.check_for_update)
        self.update_status = label(about, "", FONT_BODY, "MUTED")
        if not updater.can_update():
            self.check_updates_button.setEnabled(False)
            self.update_status.setText("Updates work in the installed app")
        self.confirm_clear = QTimer(self)
        self.confirm_clear.setSingleShot(True)
        self.confirm_clear.timeout.connect(self.reset_clear)
        page.addStretch()

    def start_heads(self):
        if not self.pictures_cleared:
            self.head_builder = start_in_background()

    def reset_clear(self):
        self.confirm_clear.stop()
        self.picture_button.setText("Clear and re-download")

    def measure_pictures(self):
        if self.pictures_busy or self.pictures_cleared:
            return
        self.pictures_busy = True
        self.picture_button.setEnabled(False)
        self.picture_total.setText("Measuring...")
        self.picture_details.hide()

        def measured(sizes, error):
            self.pictures_busy = False
            self.picture_button.setEnabled(True)
            if error:
                self.picture_total.setText("Could not measure pictures.")
                return
            self.picture_total.setText(f"Pictures on disk: {sum(sizes.values()) / 1048576:.1f} MB")
            self.picture_details.setText("  /  ".join(
                f"{name} {size / 1048576:.1f} MB" for name, size in sizes.items()))
            self.picture_details.show()

        self.background(picture_usage, measured)

    def clear_pictures(self):
        if not self.confirm_clear.isActive():
            self.picture_button.setText("Click again to confirm")
            self.confirm_clear.start(5000)
            return
        self.reset_clear()
        if self.jobs:
            self.picture_total.setText("Pictures are still loading. Try again shortly.")
            return
        self.pictures_cleared = True
        self.picture_total.setText("Clearing pictures...")
        self.picture_details.hide()
        self.setEnabled(False)

        def clear():
            if self.head_builder and self.head_builder.poll() is None:
                self.head_builder.kill()
                self.head_builder.wait(timeout=5)
            loader = self.textures
            for archive in (loader.minecraft, loader.hypixel_pack):
                if archive:
                    archive.close()
            loader.minecraft = loader.hypixel_pack = None
            loader.tried_hypixel_pack = True
            loader.icons.clear()
            loader.player_keys.clear()
            loader.late_heads.clear()
            loader.pet_heads = None
            picture_usage(clear=True)

        def cleared(result, error):
            self.setEnabled(True)
            self.pictures_cleared = not error
            for cache in (self.icons, self.pixmaps, self.forge_icons, self.market_icons,
                          ui.TILE_PICTURES, ui.DONUT_PICTURES):
                cache.clear()
            # Keep sack descriptions and the keys used by the active profile.
            for key, pictures in getattr(self, "item_icons", {}).items():
                if key != "sack_items":
                    pictures.clear()
            if error:
                self.picture_total.setText("Could not clear all pictures. Check folder access and try again.")
                return
            self.picture_total.setText("Pictures cleared. They'll download again on the next launch")
            self.picture_button.hide()
            self.picture_restart.show()

        self.background(clear, cleared)

    def preference(self, key, value):
        if save_setting(key, value):
            return True
        self.note.setText("Could not save settings")
        return False

    def set_size(self, size):
        if self.preference("ui_size", size):
            self.restart_row.setVisible(size != self.start_size)

    def restart(self):
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        ok, pid = QProcess.startDetached(sys.executable, args, os.getcwd())
        if ok:
            QApplication.quit()
        else:
            self.note.setText("Could not restart Skyglass")

    def set_smooth(self, enabled):
        ui.smooth = enabled
        if not enabled:
            for anim in self.findChildren(QVariantAnimation):
                if anim.state() == QVariantAnimation.Running:
                    anim.setCurrentTime(anim.duration())
        self.preference("smooth", enabled)

    def resizeEvent(self, event):
        if self.sections and not self.deck.currentIndex():
            if self.anchor is None:
                self.scroll.stop()
                self.anchor = self.reading
            self.settle.start(150)
        narrow = self.width() < 900
        if narrow != (self.body.indexOf(self.note) >= 0):
            if narrow:
                self.body.insertWidget(1, self.note)
            else:
                self.toolbar.insertWidget(3, self.note, 1)
            self.note.show()
        self.sidebar.setFixedWidth(162 if self.width() < 1000 else 195)
        self.skin.setMaximumHeight(90 if self.width() < 1000 else 160)
        short = self.height() < SHORT_WINDOW
        self.banner.setFixedHeight(BANNER_HEIGHT_SHORT if short else BANNER_HEIGHT)
        size = HEAD_SIZE_SHORT if short else HEAD_SIZE
        self.head.setFixedSize(size, size)
        self.banner_gap = BANNER_MARGIN_SHORT if short else BANNER_MARGIN
        self.fit_banner()
        QTimer.singleShot(0, self.fit_sidebar)

    def fit_sidebar(self):
        # short window: tighter menu and no skin, so every page button still fits
        if self.menu_height is None:
            self.menu_height = self.menu.sizeHint().height()
        spare = self.menu_area.viewport().height() - self.menu_height
        compact = spare < 0
        if compact != self.compact:
            self.compact = compact
            for gap in self.nav_gaps:
                gap.changeSize(0, NAV_GAP_COMPACT if compact else NAV_GAP, QSizePolicy.Minimum, QSizePolicy.Fixed)
            for button in self.nav.values():
                if button is not self.nav["Settings"]:
                    button.setStyleSheet(NAV_PADDING_COMPACT if compact else "")
            self.menu.layout().invalidate()
        self.skin.setVisible(spare >= SKIN_MIN_HEIGHT)

    def fit_banner(self):
        # banner text lines up with the centred page
        side = max(BANNER_MARGIN, (self.area.viewport().width() - MAX_PAGE_WIDTH) // 2)
        gap = getattr(self, "banner_gap", BANNER_MARGIN)
        self.banner_row.setContentsMargins(side, gap, BANNER_MARGIN, gap)

    def centre(self, area, layout, margin, bottom):
        # page stays MAX_PAGE_WIDTH wide at most, centred in the spare room
        self.centred.append((area, layout, margin, bottom))
        area.viewport().installEventFilter(self)
        self.fit_centred(area, layout, margin, bottom)

    def fit_centred(self, area, layout, margin, bottom):
        side = max(margin, (area.viewport().width() - MAX_PAGE_WIDTH) // 2)
        top = layout.contentsMargins().top()
        layout.setContentsMargins(side, top, side, bottom)
        if area is self.area:
            self.fit_banner()

    def finish_resize(self):
        if not self.sections:
            return
        self.reflow_inventory()
        for section in self.sections:
            section.layout().invalidate()
            section.layout().activate()
        self.stack.invalidate()
        self.stack.activate()
        QTimer.singleShot(20, self.restore_section)

    def restore_section(self):
        if self.anchor and not self.settle.isActive():
            index, offset = self.anchor
            self.anchor = None
            self.stack.activate()
            section = self.sections[index]
            self.bar.setValue(section.y() + min(offset, section.height() - 1))
            self.highlight()

    def stop(self):
        for task in self.jobs:
            task.wait()

    def background(self, work, callback):
        task = Task(self)
        task.work = work
        task.callback = callback
        task.ready.connect(self.deliver, Qt.QueuedConnection)
        task.finished.connect(lambda: self.jobs.remove(task))
        task.finished.connect(task.deleteLater)
        self.jobs.append(task)
        task.start()

    def check_for_update(self):
        if not updater.can_update():
            self.update_status.setText("Updates work in the installed app")
            return
        self.update_status.setText("Checking...")
        def checked(result, error):
            if error or not result:
                self.update_status.setText("You're up to date" if not error else "Couldn't check for updates")
            else:
                self.update_status.setText(f"{result['version']} is out")
                self.show_update(result)
        self.background(updater.check_for_update, checked)

    def show_update(self, update):
        self.pending_update = update
        self.update_text.setText(f"Skyglass {update['version']} is out")
        notes = escape(update.get("notes") or "No notes for this one").replace("\n", "<br>")
        self.update_text.hover_item = {"html": f"<b>What's new in {escape(update['version'])}</b><br>{notes}"}
        self.update_now.show()
        self.update_later.show()
        self.update_close.hide()
        self.update_progress.hide()
        self.update_bar.show()

    def hide_update_bar(self):
        self.update_bar.hide()

    def poll_update_progress(self):
        self.update_progress.setValue(self.download_value)
        self.update_text.setText(f"Downloading update... {self.download_value}%")

    def download_update(self):
        update = self.pending_update
        if not update:
            return
        self.update_now.hide()
        self.update_later.hide()
        self.update_text.setText("Downloading update... 0%")
        self.update_progress.setValue(0)
        self.update_progress.show()
        self.download_poll.start(100)
        def work():
            return updater.download_update(update, lambda value: setattr(self, "download_value", value))
        def finished(result, error):
            self.download_poll.stop()
            if error:
                self.update_text.setText("Update failed. Try again later.")
                self.update_progress.hide()
                self.update_close.show()
                return
            self.update_progress.setValue(100)
            self.update_text.setText("Restarting...")
            # head builder runs from the install folder: stop it so the swap isn't blocked
            if self.head_builder and self.head_builder.poll() is None:
                self.head_builder.kill()
            QTimer.singleShot(300, lambda: updater.install_and_restart(update))   # let "Restarting..." paint first
        self.background(work, finished)

    def update_data(self):
        # newer recipe files, once a day in the background; used from the next start
        def done(result, error):
            pass
        self.background(update_data_files, done)

    def load_mayor(self):
        if self.mayor_loading:
            return
        self.mayor_loading = True

        def loaded(result, error):
            self.mayor_loading = False
            if result:
                self.mayor = result
                self.mayor_loaded = time.time()
                self.show_mayor()
                self.mayor_timer.start(MINUTE_MS)
            else:
                QTimer.singleShot(10 * MINUTE_MS, self.load_mayor)     # try again later
        self.background(load_mayor, loaded)

    def show_mayor(self):
        # "Mayor Cole · 4d 14h" with the perks in a hover box
        def perk(name, text):
            # "Name: text" over a few lines so the box stays narrow, name in bold
            parts = [escape(part) for part in textwrap.wrap(f"{name}: {text}", 60)]
            parts[0] = parts[0].replace(escape(name) + ":", f"<b>{escape(name)}</b>:", 1)
            return "<br>&nbsp;&nbsp;".join(parts)

        left = self.mayor["ends"] - time.time()
        if left <= 0:
            self.mayor_timer.stop()
            self.mayor_label.setText("New mayor...")
            self.election_label.hide()
            QTimer.singleShot(MINUTE_MS, self.load_mayor)
            return
        self.mayor_label.setText(f"Mayor {self.mayor['name']}  ·  {time_left(left)}")
        lines = [f"<b>Mayor {escape(self.mayor['name'])}</b>"]
        lines += [perk(name, text) for name, text in self.mayor["perks"]]
        minister = self.mayor["minister"]
        if minister:
            name, text = minister["perk"]
            lines += ["", f"<b>Minister {escape(minister['name'])}</b>", perk(name, text)]
        lines += ["", "Leaves " + time.strftime("%a %d %b, %H:%M", time.localtime(self.mayor["ends"]))]
        self.mayor_label.hover_item = {"html": "<br>".join(lines)}
        self.mayor_label.show()
        self.show_election()

    def show_election(self):
        # "Election: Aatrox 62%" with every candidate's votes and perks in a hover box
        election = self.mayor.get("election")
        if not election or not election["candidates"]:
            self.election_label.hide()
            return
        if time.time() - self.mayor_loaded > FRESH_FOR["election"]:
            self.load_mayor()                # fresh vote counts
        leader = election["candidates"][0]
        self.election_label.setText(f"Election: {leader['name']} {leader['share']:.0%}")
        lines = [f"<b>Election, year {election['year']}</b>"]
        for place, candidate in enumerate(election["candidates"], 1):
            lines.append(f"{place}. <b>{escape(candidate['name'])}</b>  {candidate['votes']:,} votes  ({candidate['share']:.1%})")
            for name, minister in candidate["perks"]:
                lines.append("&nbsp;&nbsp;&nbsp;" + escape(name) + ("  (if minister)" if minister else ""))
        lines += ["", "Winner takes over " + time.strftime("%a %d %b, %H:%M", time.localtime(self.mayor["ends"])),
                  "Second place becomes minister with their \"if minister\" perk"]
        self.election_label.hover_item = {"html": "<br>".join(lines)}
        self.election_label.show()

    @Slot(object, object)
    def deliver(self, result, error):
        self.sender().callback(result, error)

    def show_status_later(self, message):
        self.status.emit(message)

    def search(self, username=None, saved=None, choice=None):
        name = (username or self.input.text()).strip()
        if not name:
            self.note.setText("Enter a Minecraft username")
            return
        if getattr(self, "busy", False):
            self.pending = name
            return
        self.busy = True
        self.pending = None
        previous = self.profile_id if name.lower() == self.username.lower() else None
        self.note.setText("Loading " + name + "…")
        self.profiles.setEnabled(False)
        self.note.setToolTip("")

        def fetch():
            selected = choice or previous or ui.get_profile_choice(name)
            data = saved["data"] if saved else ui.load_skyblock_data(name, selected)
            # save straight away: a slow first picture download shouldn't lose the search
            try:
                if not saved:
                    ui.save_last_search(name, data)
            except OSError:
                pass
            # profile switched in the menu: its museum wasn't loaded yet
            museum = data.get("museum") or {}
            if choice and museum.get("profile_id") != choice and not self.offline:
                try:
                    data = dict(data, museum=ui.load_museum(data, choice) or data.get("museum"))
                except (RuntimeError, ui.RequestError, ValueError):
                    pass        # no internet: museum counts as 0, same as before
            self.textures.begin_player()
            status = None
            try:
                status, result = self.build_result(data, selected)
            finally:
                self.textures.finish_player(name, status == "ok")
            if status != "ok":
                raise ValueError(result)
            try:
                if choice:
                    ui.save_profile_choice(name, choice)
            except OSError:
                pass
            return result

        def loaded(result, error):
            self.busy = False
            self.profiles.setEnabled(True)
            if error:
                if self.skyblock_data and name == self.username:
                    error = "Showing previous data. " + error
                    self.profiles.setCurrentIndex(self.profiles.findData(self.profile_id))
                self.note.setText(error)
                self.note.setToolTip(error)
            else:
                if name.casefold() != self.username.casefold():
                    ui.DONUT_PICTURES.clear()
                self.username = name
                if not self.pending:
                    self.input.setText(name)
                self.setUpdatesEnabled(False)
                try:
                    self.show_result(result)
                finally:
                    self.setUpdatesEnabled(True)
                message = time.strftime("Updated %H:%M")
                if saved and not choice:
                    message = "Saved data (" + ui.get_saved_age_text(saved.get("saved_at")) + ")"
                elif choice:
                    message = self.profiles.currentText()
                self.note.setText(message)
            if self.pending:
                self.search(self.pending)
            elif saved and not choice and not self.offline:
                self.search(name)

        self.background(fetch, loaded)

    def choose(self, index):
        choice = self.profiles.itemData(index)
        if choice != self.profile_id:
            self.search(self.username, {"data": self.skyblock_data}, choice)

    def show_result(self, result):
        self.pinned = False
        self.tip(None)
        same = self.profile_id == result[3] and self.skyblock_data and self.skyblock_data["uuid"] == result[2]["uuid"]
        expanded = set()
        inventory = "Inventory"
        if same:
            expanded = {switch.text() for switch in self.page.findChildren(Switch) if switch.isChecked()}
            inventory = next((name for name, button in self.choices.items() if button.isChecked()), inventory)
        self.p, self.item_icons, self.skyblock_data, self.profile_id = result
        self.profile_data = self.p
        self.icons.clear()
        self.pixmaps.clear()
        icons = self.item_icons
        for key in ("storage", "accessories", "progress"):
            self.icons.update(icons[key])
        for mode, grid in self.p["inventory"].items():
            if grid:
                for key in ("main", "hotbar"):
                    self.icons.update(zip(map(id, grid[key]), icons["inventory"][mode][key]))
        self.profiles.clear()
        uuid = self.skyblock_data["uuid"]
        profiles = ui.get_player_profiles(self.skyblock_data["profiles"], uuid)
        for profile in sorted(profiles, key=lambda p: not p["selected"]):
            title = ("★ " if profile["selected"] else "") + profile["name"] + " · " + profile["type"]
            self.profiles.addItem(title, profile["profile_id"])
        self.profiles.setCurrentIndex(self.profiles.findData(self.profile_id))
        self.name.setText(self.username)
        while self.rank.count() > 2:
            old = self.rank.takeAt(2).widget()
            old.hide()
            old.deleteLater()
        number, xp = divmod(self.p["overview"]["level_experience"] or 0, 100)
        progress(self.rank, f"SkyBlock Level {number}", f"{xp} / 100 XP", xp / 100)
        self.banner.show()
        position = self.bar.value() if same else 0
        self.scroll.stop()
        old = self.area.takeWidget()
        if old:
            old.hide()
            old.deleteLater()
        self.anchor = None
        self.reading = (0, 0)
        self.sections.clear()
        self.page = QWidget()
        self.page.setObjectName("page")
        self.stack = QVBoxLayout(self.page)
        self.stack.setContentsMargins(22, 0, 22, 20)
        kept = []
        for entry in self.centred:
            if entry[0] is not self.area:
                kept.append(entry)
        self.centred = kept
        self.centre(self.area, self.stack, 22, 20)
        self.stack.setSpacing(14)
        self.stack.setSizeConstraint(QLayout.SetMinAndMaxSize)

        builders = (self.show_overview_page, self.loadouts, self.inventory, self.accessories, self.pets,
                    self.show_dungeons_page, self.show_slayer_page, self.collections, self.minions)
        for name, build in zip(ui.SCROLL_PAGES, builders):
            self.page_frame = box(self.stack)
            self.page_frame.setContentsMargins(0, 12, 0, 0)
            self.sections.append(self.page_frame.parentWidget())
            self.section_heading = label(self.page_frame, name, FONT_HEADING, "TEXT", True)
            build()
        self.page_frame.addStretch()
        self.sections[-1].setMinimumHeight(self.area.viewport().height())
        self.area.setWidget(self.page)
        self.page.setAttribute(Qt.WA_StyledBackground)
        for switch in self.page.findChildren(Switch):
            if switch.text() in expanded:
                switch.setChecked(True)
                switch.slide.setCurrentTime(switch.slide.duration())
        for panel in self.page.findChildren(Reveal):
            if panel.open:
                panel.motion.setCurrentTime(panel.motion.duration())
        if inventory != "Inventory" and inventory in self.choices and self.choices[inventory].isEnabled():
            self.select(inventory, False)
        self.stack.activate()
        self.bar.setValue(position)
        self.highlight()
        self.track_section()
        self.redraw_forge()
        self.redraw_market()
        if not self.offline:
            self.late_heads()
            if uuid != getattr(self, "skin_uuid", None):
                self.skin_uuid = uuid
                self.head.clear()
                self.skin.model = None
                self.skin.reset()
                self.load_skin(uuid)

    def load_skin(self, uuid):
        def fetch():
            url, slim = ui.get_skin_info(uuid)
            skin = self.textures.load_skin(url) if url else None
            if skin:
                return ui.SkinModel(skin, slim), render_head(skin, 128)

        def loaded(result, error):
            if result and self.skin_uuid == uuid:
                self.skin.model, head = result
                self.skin.reset()
                self.head.setPixmap(pix(head))

        self.background(fetch, loaded)

    def late_heads(self):
        def loaded(done, error):
            for blank, head in done or []:
                self.pixmaps.pop(id(blank), None)
                blank.paste(head)
                blank.info.pop("late", None)
            if done:
                for button in self.findChildren(QPushButton):
                    image = getattr(button, "icon_image", None)
                    if image:
                        button.setIcon(QIcon(pix(image)))
                for grid in self.findChildren(Tiles) + self.findChildren(MinionGrid):
                    grid.update()
                for panel in self.findChildren(Panel):
                    if panel.isVisible():
                        panel.redraw()

        self.background(self.textures.load_late_heads, loaded)

    def add_panel(self, parent, draw):
        Panel(parent, draw)

    def add_card(self, title, outline=True):
        layout = card(self.page_frame, title)
        if outline is not True and outline:
            # a theme name or a function giving the colour
            themed(layout.parentWidget(), lambda: "#card {border-color:" + colour(outline) + "}")
        return layout

    def show_message(self, message):
        label(self.page_frame, message)

    def cover(self, widget):
        if not ui.smooth:
            return
        cover = QLabel(widget)
        cover.setPixmap(widget.grab())
        cover.setGeometry(widget.rect())
        cover.setAttribute(Qt.WA_TransparentForMouseEvents)
        cover.show()
        fade_out(cover)

    def apply_style(self):
        self.setAttribute(Qt.WA_StyledBackground)
        colours = ui.THEMES[ui.THEME]
        self.setStyleSheet(themes.app_style(colours, self.make_arrow(colours["MUTED"])))

    def make_arrow(self, colour):
        # drop-down arrow in the theme colour, saved once per colour
        path = get_path("arrows", f"arrow_{colour.strip('#')}.png")
        if not os.path.exists(path):
            picture = QPixmap(20, 12)
            picture.fill(Qt.transparent)
            painter = QPainter(picture)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor(colour), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolyline([QPoint(3, 3), QPoint(10, 9), QPoint(17, 3)])
            painter.end()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            picture.save(path)
        return path.replace("\\", "/")

    def toggle_theme(self):
        self.set_theme("light" if ui.THEME == "dark" else "dark")

    def set_theme(self, mode):
        self.theme_mode = mode
        self.themes[mode].setChecked(True)
        self.preference("theme", mode)
        self.check_theme()

    def check_theme(self):
        theme = ui.resolve_theme(self.theme_mode)
        if theme == ui.THEME:
            return
        self.cover(self)
        ui.apply_theme(theme)
        # every widget styled with themed() builds its style again from the new colours
        for widget in self.findChildren(QWidget):
            style = getattr(widget, "theme_style", None)
            if style:
                widget.setStyleSheet(style())
        self.apply_style()
        self.banner.refresh()
        for panel in self.findChildren(Panel):
            if panel.isVisible():
                panel.redraw()
        self.update()

    def show_page(self, name, history=True):
        self.reset_clear()
        if name == "Settings":
            self.measure_pictures()
        if name != "Settings" and not self.skyblock_data:
            self.nav[name].setChecked(False)
            return
        if history and self.current != name:
            self.history.append(name)
            self.future.clear()
        self.pinned = False
        self.tip(None)
        self.current = name
        index = 0 if name in ui.SCROLL_PAGES else ["", "Forge", "Craft", "Bits", "Compare", "Settings"].index(name)
        if index != self.deck.currentIndex():
            self.cover(self.deck)
            self.scroll.stop()
            self.deck.setCurrentIndex(index)
        for key, button in self.nav.items():
            button.setChecked(key == name)
        if index in (1, 2, 3):
            self.deck.currentWidget().verticalScrollBar().setValue(0)
        if not index:
            self.jump(ui.SCROLL_PAGES.index(name))
        if index == 1:
            if ui.is_stale(self.forge_prices):
                self.load_forge_prices()
            else:
                self.redraw_forge()
        elif index in (2, 3):
            if self.market_prices_old():
                self.load_market_prices()
            else:
                self.redraw_market()
        elif name == "Compare":
            self.show_compare()

    def go_back(self):
        if len(self.history) > 1:
            self.future.append(self.history.pop())
            self.show_page(self.history[-1], False)
            if not self.skyblock_data:
                self.deck.setCurrentIndex(0)
                self.nav["Settings"].setChecked(False)
                self.current = "Overview"
        elif self.current == "Settings":
            self.deck.setCurrentIndex(0)

    def go_forward(self):
        if self.future:
            self.history.append(self.future.pop())
            self.show_page(self.history[-1], False)
            if not self.skyblock_data:
                self.deck.setCurrentIndex(0)
                self.nav["Settings"].setChecked(False)
                self.current = "Overview"

    def load_forge_prices(self):
        self.prices("forge", ui.load_forge_prices, self.make_forge_icons)

    def load_market_prices(self):
        self.prices("market", ui.load_market_prices,
                    lambda: self.make_market_icons([e["id"] for e in ui.load_bits_shop()]))

    def prices(self, key, fetch, pictures):
        redraw = self.redraw_forge if key == "forge" else self.redraw_market
        if getattr(self, key+"_loading"):
            redraw()
            return
        setattr(self, key+"_error", None)
        setattr(self, key+"_loading", True)
        redraw()

        def loaded(result, error):
            setattr(self, key+"_loading", False)
            setattr(self, key+"_error", error)
            if result:
                prices, icons = result
                setattr(self, key+"_prices", prices)
                getattr(self, key+"_icons").update(icons)
                if not self.offline:
                    self.late_heads()
            if error:
                self.note.setText(error)
            # say how it went for 4 s, then back to the plain link
            setattr(self, key+"_result", "failed" if error else "done")
            QTimer.singleShot(4000, lambda: (setattr(self, key+"_result", None), redraw()))
            redraw()

        self.background(lambda: (fetch(), pictures()), loaded)

    def redraw_forge(self):
        if self.forge_panel.isVisible():
            self.forge_panel.redraw()

    def redraw_market(self):
        for panel in (self.craft_panel, self.bits_panel):
            if panel.isVisible():
                panel.redraw()

    def tip(self, item, event=None):
        if self.pinned:
            return
        if not item:
            self.popup.hide()
            return
        text = lore(item)
        if text != self.popup.text():
            self.popup.setText(text)
            self.popup.adjustSize()
        point = self.mapFromGlobal(event.globalPosition().toPoint())
        x = point.x()+16
        if x+self.popup.width() > self.width():
            x = point.x()-self.popup.width()-16
        self.popup.move(max(0, x), max(0, min(point.y(), self.height()-self.popup.height())))
        self.popup.raise_()
        self.popup.show()

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Resize:
            for entry in self.centred:
                if obj is entry[0].viewport():
                    self.fit_centred(*entry)
        if kind == QEvent.Enter and hasattr(obj, "hover_item"):
            self.tip(obj.hover_item, event)
        if kind == QEvent.Leave and hasattr(obj, "hover_item"):
            self.tip(None)
        if kind == QEvent.MouseButtonPress and isinstance(obj, QWidget):
            if event.button() in (Qt.BackButton, Qt.ForwardButton):
                if event.button() == Qt.BackButton:
                    self.go_back()
                else:
                    self.go_forward()
                return True
            if event.button() == Qt.LeftButton and self.popup.isVisible() and obj is not self.popup:
                if self.pinned:
                    self.pinned = False
                    self.tip(None)
                elif isinstance(obj, (QPushButton, QComboBox)):
                    self.tip(None)
                elif not isinstance(obj, Panel) or not obj.hit(obj.links, event):
                    self.pinned = True
                    self.popup.setText(self.popup.text() + "<hr><small>Pinned · Select or right-click to copy · Esc to close</small>")
                    self.popup.adjustSize()
                    self.popup.move(self.popup.x(), max(0, min(self.popup.y(), self.height()-self.popup.height())))
                    return True
        if kind == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.pinned = False
            self.tip(None)
            if self.current == "Settings":
                self.go_back()
                return True
        if kind == QEvent.ContextMenu and isinstance(obj, (QLabel, Panel, QPushButton)):
            if isinstance(obj, Panel):
                values = [word for rect, word in obj.words if rect.contains(event.pos())]
                full = "\n".join(word for rect, word in obj.words)
            else:
                full = obj.text()
                if obj is self.popup:
                    from PySide6.QtGui import QTextDocumentFragment
                    full = QTextDocumentFragment.fromHtml(full).toPlainText()
                values = [obj.selectedText() if isinstance(obj, QLabel) and obj.hasSelectedText() else full]
            menu = QMenu(self)
            if values:
                menu.addAction("Copy", lambda: QApplication.clipboard().setText(values[0]))
            menu.addAction("Copy all", lambda: QApplication.clipboard().setText(full))
            menu.exec(event.globalPos())
            menu.deleteLater()
            return True
        if kind == QEvent.Resize and obj is getattr(self, "viewer", None):
            if event.size().width() != event.oldSize().width():
                self.settle.start(150)
        if obj is not self.viewport or not self.sections:
            return False
        if event.type() == QEvent.Wheel:
            delta = event.pixelDelta().y() or event.angleDelta().y() * 1.45
            base = self.bar.value()
            if self.scroll.state() == QPropertyAnimation.Running and (self.target - base) * delta < 0:
                base = self.target
            self.move_to(round(base - delta))
            event.accept()
            return True
        if event.type() == QEvent.Resize:
            self.sections[-1].setMinimumHeight(event.size().height())
        return super().eventFilter(obj, event)

    def cancel_anchor(self):
        self.anchor = None

    def move_to(self, value):
        self.tip(None)
        QToolTip.hideText()
        self.anchor = None
        self.target = max(0, min(value, self.bar.maximum()))
        if ui.smooth:
            play(self.scroll, self.bar.value(), self.target)
        else:
            self.scroll.stop()
            self.bar.setValue(self.target)
            self.track_section()

    def jump(self, index):
        self.highlight()
        self.move_to(self.sections[index].y())

    def track_section(self):
        if not self.deck.currentIndex() and self.sections:
            for button in self.buttons:
                if button.isChecked():
                    self.current = button.text()
                    self.history[-1] = self.current
                    break

    def highlight(self):
        if self.deck.currentIndex():
            return
        current = max([0] + [i for i, section in enumerate(self.sections)
                             if section.y() <= self.bar.value() + 2])
        if self.sections and self.anchor is None:
            self.reading = current, self.bar.value() - self.sections[current].y()
        for i, button in enumerate(self.buttons):
            button.setChecked(i == current)

    def active(self, parent):
        pet = self.p["pets"]["active"]
        row = box(parent, True)
        if pet:
            picture = Tiles(self, [pet], 1)
            picture.setFixedWidth(62)
            row.addWidget(picture)
            detail = box(row)
            row.parentWidget().hover_item = self.get_pet_tooltip(pet)
            label(detail, "ACTIVE PET", FONT_SMALL, "MUTED", True)
            label(detail, f"{pet['rarity_name']} {pet['name']}  ·  LVL {pet['level']}", FONT_TITLE, lambda pet=pet: tint(pet), True)
            label(detail, pet.get("held_item_name") or "No held item", FONT_BODY, "MUTED")
        else:
            label(row, "No active pet")


    def cheapest(self, content, entries):
        controls = box(content, True)
        pages = QStackedWidget()
        content.addWidget(pages)
        previous = action(controls, "‹ Previous", lambda: turn(-1))
        number = label(controls, "")
        following = action(controls, "Next ›", lambda: turn(1))

        def turn(step):
            pages.setCurrentIndex(pages.currentIndex()+step)
            number.setText(f"Page {pages.currentIndex()+1} / {pages.count()}")
            previous.setEnabled(pages.currentIndex() > 0)
            following.setEnabled(pages.currentIndex()+1 < pages.count())

        for first in range(0, len(entries), 15):
            page = box(None)
            for i, item in enumerate(entries[first:first+15], first+1):
                name = item["name"]
                if item["kind"] == "recomb":
                    name = f"Recombobulate {item['count']} {item['rarity']} accessories"
                # gold: what you compare by, white: the details
                if item["kind"] == "storage":
                    cost = "Free"
                    details = f"+{item['magical_power']} MP   ·   move it from {item['stored_in']}"
                else:
                    cost = f"{format_money(item['per_power'])} / MP"
                    details = f"+{item['magical_power']} MP   ·   {format_money(item['cost'])} coins"
                if item.get("sold"):
                    details += " after selling " + item["sold"]
                if item.get("crafted_from"):
                    details += f" crafting up from your {item['crafted_from']}"
                    if item.get("buy_cost") is not None:
                        details += f" (buying: {format_money(item['buy_cost'])})"
                    if item["craft"]["unknown"]:
                        details += " · check " + ", ".join(item["craft"]["unknown"])
                hint = item.get("craft_hint")
                if hint:
                    details += f"   ·   {format_money(hint['cost'])} by crafting, needs " + ", ".join(hint["needs"])
                line = box(page, True)
                display = item.get("display")
                if display:
                    tile = Tiles(self, [display], 1)
                    tile.step = 30
                    tile.measure_tiles(30)
                    tile.setFixedWidth(30)
                    line.addWidget(tile)
                else:
                    line.addSpacing(30)             # recombs have no picture: keep the names lined up
                label(line, f"{i}.  {name}", FONT_BODY, lambda item=item: tint(item), True).setFixedWidth(320)
                label(line, cost, FONT_BODY, "GOLD", True).setFixedWidth(120)
                label(line, details, FONT_BODY, "TEXT", wrap=True)
            page.addStretch()
            pages.addWidget(page.parentWidget())
        turn(0)

    def minion_upgrades(self, content, entries):
        # paged list like Cheapest MP: minion, cost, what to buy (hover for the breakdown)
        controls = box(content, True)
        pages = QStackedWidget()
        content.addWidget(pages)
        previous = action(controls, "‹ Previous", lambda: turn(-1))
        number = label(controls, "")
        following = action(controls, "Next ›", lambda: turn(1))

        def turn(step):
            pages.setCurrentIndex(pages.currentIndex()+step)
            number.setText(f"Page {pages.currentIndex()+1} / {pages.count()}")
            previous.setEnabled(pages.currentIndex() > 0)
            following.setEnabled(pages.currentIndex()+1 < pages.count())

        total = 0
        for first in range(0, len(entries), 15):
            page = box(None)
            for i, upgrade in enumerate(entries[first:first+15], first+1):
                total += upgrade["cost"]
                needs = [f"{part['count']:,} {part['name']}" for part in upgrade["parts"]]
                lines = [f"§f{part['count']:,}x {part['name']}  §6{format_money(part['total'])}"
                         for part in upgrade["parts"]]
                for part in upgrade["unpriced"]:
                    needs.append(f"+ {part['count']:,} {part['name']}")
                    lines.append(f"§f{part['count']:,}x {part['name']}  §cno coin price")
                lines.append(f"§7Total  §6{format_money(upgrade['cost'])} coins")
                display = {"name": upgrade["name"], "lore": lines}
                upgrade["display"] = display          # keeps the hover item alive
                self.icons[id(display)] = self.icons.get(id(upgrade["minion"]))
                line = box(page, True)
                tile = Tiles(self, [display], 1)
                tile.step = 30
                tile.measure_tiles(30)
                tile.setFixedWidth(30)
                line.addWidget(tile)
                label(line, f"{i}.  {upgrade['name']}", FONT_BODY, "TEXT", True).setFixedWidth(250)
                cost = f"{format_money(upgrade['cost'])} coins" if upgrade["parts"] else "No coin price"
                label(line, cost, FONT_BODY, "GOLD", True).setFixedWidth(120)
                label(line, ", ".join(needs), FONT_BODY, "TEXT", wrap=True)
            page.addStretch()
            pages.addWidget(page.parentWidget())
        if entries:
            label(content, f"All of these together: {format_money(total)} coins", FONT_BODY, "MUTED")
        turn(0)

    def options(self, parent, data, choices, pets=False):
        switches = Grid(parent, 215).grid
        for key, title in choices:
            switch = Switch("Show " + title)
            switches.addWidget(switch)
            panel = Reveal(parent)
            content = card(None, owner=panel)
            content.parentWidget().hide()
            entries = data[key]
            label(content, f"{title}  ·  {len(entries)}", FONT_LARGE, "ACCENT", True)
            notes = {"inactive": "Accessories you own that give no MP right now: lower tiers, copies, or ones sitting "
                                 "in storage. Gold means nothing from that family is in your bag yet.",
                     "missing": "Accessories you don't have yet, shown at the tier with the best coins per MP. "
                                "Gold means you already own one in storage: move it to your bag for free MP.",
                     "missing_upgrades": "The next tier up for accessories in your bag, cheapest per MP first. "
                                         "Prices take off selling the one you have, or craft it from yours when that's cheaper (hover for both).",
                     "cheapest": "Every way to get more MP in one list, cheapest per MP first: each family straight to "
                                 "its top tier (after selling yours, or crafted up from yours when that's cheaper and you meet "
                                 "the recipe's requirements), recombobulators and free ones from storage. "
                                 "The best list for spending coins on MP.",
                     "upgrades": "Each minion's next tier and any tier you skipped, cheapest first. "
                                 "The minion you already have isn't counted. "
                                  "Prices: bazaar and lowest BIN.",
                     "slot_plan": "The cheapest crafts that get you the next minion slot, in order. "
                                   "The same minion can show up more than once (tier V, then VI...)."}
            if key in notes:
                label(content, notes[key], FONT_BODY, "MUTED", wrap=True)
            if not entries:
                label(content, "No prices loaded" if key == "cheapest" else "Nothing here")
            elif key == "cheapest":
                self.cheapest(content, entries)
            elif key in ("upgrades", "slot_plan"):
                self.minion_upgrades(content, entries)
            else:
                content.addWidget(Tiles(self, entries, pets=pets))
            switch.toggled.connect(lambda on, r=panel, c=content: r.change(c.parentWidget(), on))


    def stats(self, entries):
        row = Grid(self.page_frame, 160).grid
        for name, value in entries:
            panel = card(row)
            label(panel, name, FONT_BODY, "MUTED", wrap=True)
            label(panel, value, FONT_TITLE, "ACCENT", True, True)

    def accessories(self):
        parent = self.page_frame
        a = self.p["accessories"]
        if not a:
            label(parent, "Accessory data unavailable")
            return

        self.stats([("Magical Power", f"{a['magical_power']}  (best {a['highest_magical_power'] or a['magical_power']})"),
                    ("Power", a["selected_power"]), ("Unique", f"{a['unique']} / {a['total_unique']}"),
                    ("Recombobulated", f"{a['recombobulated']} / {a['recomb_total']}"),
                    ("Enrichments", f"{a['enrichments']} / {a['enrichments']+a['missing_enrichments']}")])
        card(parent, "Active accessories").addWidget(Tiles(self, a["active"]))
        self.options(parent, a, [("inactive", "Inactive"), ("missing", "Missing"),
                                 ("missing_upgrades", "Missing Upgrades"), ("cheapest", "Cheapest MP")])


    def pets(self):
        parent = self.page_frame
        pets = self.p["pets"]
        self.stats([("Unique Pets", f"{pets['unique_pets']} / {pets['total_unique_pets'] or '?'}"),
                    ("Pet Score", f"{pets['pet_score']} (+{pets['pet_score_magic_find']} MF)"),
                    ("Pet Skins", pets["unique_skins"]), ("Candies Used", pets["total_candies"]),
                    ("Total Pet XP", format_money(pets["total_exp"]))])
        active = card(parent)
        self.active(active)
        if pets["active"] and pets["active"]["stats"]:
            label(active, "Bonus   " + "   //   ".join(f"+{ui.format_stat(v)} {k.replace('_',' ').title()}"
                  for k, v in pets["active"]["stats"].items()), FONT_MEDIUM, "ACCENT", True, True)
        card(parent, "Collection").addWidget(Tiles(self, pets["pets"], pets=True))
        self.options(parent, pets, [("more_pets", "More Pets"), ("missing_pets", "Missing Pets")], True)


    def collections(self):
        data = self.p["collections"]
        groups = data["categories"]
        if not groups:
            label(self.page_frame, "Collections unavailable", FONT_MEDIUM, "MUTED")
            return
        stats = [("Collections maxed", f"{data['maxed']} / {data['total']}")]
        for group in groups:
            stats.append((group["name"], f"{group['maxed']} / {group['total']}"))
        self.stats(stats)
        profile = ui.find_profile(self.skyblock_data["profiles"], self.profile_id) or {}
        coop = len(profile.get("members") or {}) > 1
        names = self.skyblock_data.get("names") or {}      # .get: old saves lack it
        me = self.skyblock_data["uuid"]
        hidden = ((profile.get("members") or {}).get(me) or {}).get("collection") is None

        def select(group, fade=True):
            panel = card(None, group["name"])
            for item in group["items"]:
                item["rarity"] = "Legendary" if item["maxed"] else "Rare"
                if "rewards" in item:
                    item["lore"] = boss_lore(item)
                    continue
                target = item["next_amount"]
                lines = [f"Tier §e{item['tier']} / {item['max_tier']}"]
                if coop:
                    # who collected how much, most first
                    lines.append(f"Co-op  §a{item['amount']:,}")
                    for share in item.get("members") or []:
                        who = names.get(share["uuid"]) or share["uuid"][:8]
                        if share["uuid"] == me:
                            lines.append(f"§7· You  §b{share['amount']:,}")
                        else:
                            lines.append(f"§7· {who}{' (left)' if share['left'] else ''}  §a{share['amount']:,}")
                    if hidden:
                        lines.append("§8· You: collection API off")
                else:
                    lines.append(f"You  §b{item['amount']:,}")
                if target:
                    lines.append(f"Next tier at §e{target:,}")
                elif item["maxed"]:
                    lines.append("§6Maxed")
                filled = 16 if item["maxed"] else int(16 * item["amount"] / target) if target else 0
                lines.append("§a" + "▰" * filled + "§8" + "▰" * (16 - filled))
                item["lore"] = lines
            panel.addWidget(Tiles(self, group["items"], collections=True))
            viewer.change(panel.frame, fade=fade)

        self.page_frame.addWidget(LoadoutPills(groups, select))
        viewer = Reveal(self.page_frame)
        viewer.drawer = False
        select(groups[0], False)

    def minions(self):
        data = self.p["minions"]
        if not data["categories"]:
            label(self.page_frame, "Minions unavailable", FONT_MEDIUM, "MUTED")
            return
        plan = data.get("slot_plan")
        stats = [("Unique crafted", f"{data['unique']} / {data['possible']}"),
                 ("Minion slots", f"{data['slots']}  (includes +{data['bonus']})"),
                 ("Crafts to next slot", data["needed"] or "Maxed")]
        if plan:
            stats.append(("Cheapest next slot", f"{format_money(plan['cost'])} coins"))
        self.stats(stats)
        metrics = self.fontMetrics()
        name_width = max(metrics.horizontalAdvance(item["name"].removesuffix(" Minion"))
                         for entries in data["categories"].values() for item in entries)
        for name, entries in sorted(data["categories"].items()):
            card(self.page_frame, name).addWidget(MinionGrid(self, entries, name_width))
        lists = {"upgrades": data.get("upgrades") or [], "slot_plan": plan["crafts"] if plan else []}
        self.options(self.page_frame, lists, [("upgrades", "Cheapest Next Tiers"), ("slot_plan", "Next Slot Plan")])

    def loadouts(self):
        entries = self.p["loadouts"]
        if not entries:
            label(self.page_frame, "No loadouts", FONT_MEDIUM, "MUTED")
            return

        def select(entry, opened=None, fade=True):
            # opened: "hotm" / "hotf" tree shown under the card, the same arrow again closes it
            def toggle(key):
                select(entry, None if key == opened else key)
            panel.change(self.loadout_card(entry, opened, toggle), fade=fade)

        self.page_frame.addWidget(LoadoutPills(entries, select))
        panel = Reveal(self.page_frame)
        panel.drawer = False
        select(entries[0], fade=False)

    def loadout_card(self, entry, opened=None, toggle=None):
        def divider(layout):
            line = QFrame()
            themed(line, lambda: f"background:{ui.CARD_OUTLINE}")
            line.setFixedHeight(1)
            layout.addWidget(line)

        outer = box(None, True)
        outer.addStretch(1)                 # equal space both sides keeps the card centred
        body = card(outer)
        body.frame.setMaximumWidth(1030)
        outer.addStretch(1)
        outer.setStretch(1, 100)            # the card grows first, up to its max width
        body.setSpacing(16)
        gear = box(body, True)
        gear.setSpacing(16)
        for title, items in (("Armor", entry["armor"]), ("Equip.", entry["equipment"]),
                             ("Pet", [entry["pet"]])):

            group = box(gear)
            gear.setStretch(gear.count() - 1, len(items))
            label(group, title, FONT_LARGE, "TEXT", True)
            tiles = Tiles(self, items, len(items))
            tiles.show_recomb = title != "Pet"
            tiles.step = 104
            group.addWidget(tiles)

        divider(body)
        presets = box(body, True)
        trees = entry.get("trees") or {}
        for title in ("Power", "HotM", "HotF"):
            field = box(presets, True, "preset", 12)
            themed(field.frame, lambda: f"#preset {{background:{ui.BUTTON}; border-radius:9px;}}")
            label(field, title, FONT_MEDIUM, "MUTED", True)
            field.addStretch()
            label(field, entry[title.lower()], FONT_MEDIUM, "TEXT", True)
            if toggle and trees.get(title.lower()):
                arrow = QPushButton("▾" if opened == title.lower() else "▸")
                arrow.setCursor(Qt.PointingHandCursor)
                arrow.setFocusPolicy(Qt.NoFocus)
                arrow.setFixedSize(24, 24)
                themed(arrow, lambda: f"QPushButton {{background:transparent; border:none; padding:0; color:{ui.ACCENT};"
                                      f"font-size:{FONT_STAT}px; font-weight:700}} QPushButton:hover {{color:{ui.TEXT}}}")
                arrow.clicked.connect(lambda checked=False, key=title.lower(): toggle(key))
                field.addWidget(arrow)
        divider(body)
        label(body, "Tuning Points", FONT_LARGE, "TEXT", True)
        if not entry["tuning"]:
            label(body, "None", FONT_MEDIUM, "MUTED")
        else:
            rows = box(body)
            for i, stat in enumerate(entry["tuning"]):
                if i % 2 == 0:
                    row = box(rows, True)
                    row.setSpacing(48)
                pair = box(row, True)
                row.setStretch(row.count() - 1, 1)
                label(pair, stat["name"], FONT_MEDIUM, lambda stat=stat: ui.card_color(stat["colour"]), True)
                pair.addStretch()
                label(pair, stat["value"], FONT_MEDIUM, "TEXT", True)
            if len(entry["tuning"]) % 2:
                row.addWidget(QWidget(), 1)
        tree = trees.get(opened)
        if tree:
            divider(body)
            label(body, f"{'HotM' if opened == 'hotm' else 'HotF'}  ·  {tree['name']}", FONT_LARGE, "TEXT", True)
            label(body, "Green maxed, gold still levelling, grey not unlocked. Hover a perk for its level.", FONT_BODY, "MUTED", wrap=True)
            Panel(body, lambda panel, width: self.draw_skill_tree(panel, width, tree))
            self.tree_powders(body, tree)
        outer.frame.groups = (gear, presets)
        return outer.frame

    # ---------- compare ----------

    def build_compare_page(self):
        self.compare = None             # the other player: profile data, member, museum, profiles
        self.compare_pick = [0, 0]      # chosen setup each side (0 = wearing now)
        self.compare_lookup = {}        # "weapons" / "pets" -> [left item, right item]
        self.compare_area = QScrollArea()
        self.compare_area.setWidgetResizable(True)
        self.compare_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page = box(None, name="page", margin=20)
        page.setSpacing(14)
        self.compare_area.setWidget(page.frame)
        self.centre(self.compare_area, page, 20, 20)
        self.deck.addWidget(self.compare_area)
        header = card(page)
        top = box(header, True)
        label(top, "Compare", FONT_HEADING, "TEXT", True)
        top.addStretch()
        self.compare_input = QLineEdit()
        self.compare_input.setPlaceholderText("Their Minecraft name")
        self.compare_input.setFixedWidth(240)
        self.compare_input.returnPressed.connect(self.start_compare)
        top.addWidget(self.compare_input)
        go = action(top, "Compare", self.start_compare)
        go.setObjectName("solid")
        self.compare_profiles = QComboBox()
        self.compare_profiles.activated.connect(self.choose_compare_profile)
        self.compare_profiles.hide()
        top.addWidget(self.compare_profiles)
        self.compare_status = label(header, "", FONT_BODY, "MUTED", wrap=True)
        self.compare_head = box(header)
        self.compare_body = box(page)
        self.compare_body.setSpacing(14)
        page.addStretch()

    def start_compare(self):
        name = self.compare_input.text().strip()
        if not name or not self.skyblock_data:
            return
        self.compare_status.setText(f"Loading {name}...")
        self.background(lambda: self.load_compare(name), self.compare_loaded)

    def choose_compare_profile(self, index):
        choice = self.compare_profiles.itemData(index)
        if self.compare and choice != self.compare["profile_id"]:
            name = self.compare["name"]
            self.compare_status.setText(f"Loading {name}'s {self.compare_profiles.itemText(index)}...")
            self.background(lambda: self.load_compare(name, choice), self.compare_loaded)

    def load_compare(self, name, profile_id=None):
        # background: their data, cut down to what Compare needs (2 players in RAM at most)
        data = ui.load_skyblock_data(name, profile_id)
        profiles = data.get("profiles") or []
        profile = ui.find_profile(profiles, profile_id) if profile_id else ui.get_selected_profile(profiles)
        if profile is None:
            raise RuntimeError(f"{name} has no SkyBlock profile")
        uuid = data["uuid"]
        member = profile["members"][uuid]
        profile_data = ui.get_profile_data(profile, uuid, data["skills_resource"], data["prices"],
                                           data["items_info"], data["museum"], data["pet_numbers"],
                                           data.get("accessory_constants"), data.get("collections_resource"))
        profile_data["loadouts"] = ui.get_loadouts(member, data["pet_numbers"], data["items_info"],
                                                   ui.load_trees(), profile_data["armor_and_equipment"])
        names = ui.get_player_profiles(profiles, uuid)
        profile_name = next((p["name"] for p in names if p["profile_id"] == profile.get("profile_id")), "")
        return {"name": name, "uuid": uuid, "profile_id": profile.get("profile_id"), "profile_name": profile_name,
                "profiles": names, "data": profile_data, "member": member,
                "museum": get_museum_member(data["museum"], profile, uuid)}

    def compare_loaded(self, result, error):
        if error:
            self.compare_status.setText(f"Couldn't load that player: {error}")
            return
        if self.compare is None or self.compare["uuid"] != result["uuid"]:
            self.compare_pick[1] = 0
        self.compare_lookup = {}
        self.compare = result
        self.compare_status.setText("")
        self.compare_profiles.clear()
        for profile in sorted(result["profiles"], key=lambda p: not p["selected"]):
            title = ("★ " if profile["selected"] else "") + profile["name"] + " · " + profile["type"]
            self.compare_profiles.addItem(title, profile["profile_id"])
        self.compare_profiles.setCurrentIndex(self.compare_profiles.findData(result["profile_id"]))
        self.compare_profiles.show()
        self.show_compare()
        self.compare_area.verticalScrollBar().setValue(0)

    def pick_compare(self, side, index):
        scroll = self.compare_area.verticalScrollBar().value()
        self.compare_pick[side] = index
        self.show_compare()
        QTimer.singleShot(0, lambda: self.compare_area.verticalScrollBar().setValue(scroll))

    def show_compare(self):
        clear_layout(self.compare_head)
        clear_layout(self.compare_body)
        if not self.skyblock_data:
            label(self.compare_head, "Search for a player at the top first, then compare them with someone here.", FONT_MEDIUM, "MUTED")
            return
        if not self.compare:
            label(self.compare_head, f"Comparing {self.username}. Type a name above: a friend, a guild member, anyone.",
                  14, "MUTED", wrap=True)
            return
        uuid = self.skyblock_data["uuid"]
        profile = ui.find_profile(self.skyblock_data["profiles"], self.profile_id) or {}
        member = (profile.get("members") or {}).get(uuid) or {}
        museum = get_museum_member(self.skyblock_data.get("museum"), profile, uuid)
        theirs = self.compare
        name = theirs["name"]
        info = self.skyblock_data.get("items_info") or {}
        prices = self.skyblock_data.get("prices") or {}
        trees = ui.load_trees()
        mine_choices = compare.get_choices(self.p, member, trees)
        their_choices = compare.get_choices(theirs["data"], theirs["member"], trees)
        self.compare_pick = [min(self.compare_pick[0], len(mine_choices) - 1),
                             min(self.compare_pick[1], len(their_choices) - 1)]
        setup = compare.compare_setups(mine_choices[self.compare_pick[0]], their_choices[self.compare_pick[1]], info, prices)
        self.compare_lists = {
            "weapons": (compare.get_lookup_items(self.p, info, prices),
                        compare.get_lookup_items(theirs["data"], info, prices)),
            "pets": (compare.get_lookup_pets(self.p), compare.get_lookup_pets(theirs["data"])),
        }
        skills = compare.compare_skills(member, theirs["member"], self.p, theirs["data"],
                                        self.skyblock_data.get("skills_resource"))
        museum = compare.compare_museum(museum, theirs["museum"], info, compare.load_museum_sets())
        mine_profile = (ui.find_profile(self.skyblock_data["profiles"], self.profile_id) or {}).get("cute_name", "")

        self.compare_names = (self.username, name)
        self.compare_versus(name, mine_profile, theirs.get("profile_name", ""),
                            compare.compare_profile(self.p, theirs["data"]))
        body = self.compare_body
        sections = {}
        sections["Setup"] = self.compare_setup_card(body, mine_choices, their_choices, setup, name)
        sections["Stats"] = self.compare_stats_card(body, setup["stats"], name)
        for key, title in (("hotm", "HotM"), ("hotf", "HotF")):
            frame = self.compare_tree_card(body, title, setup["trees"][key], name)
            if frame:
                sections[title] = frame
        sections["Weapons"] = self.compare_lookup_card(body, "weapons", "Weapons and tools",
                                                       "Pick or type an item each side. Picking on the left finds "
                                                       "the same item on the right, its most upgraded copy.")
        sections["Pets"] = self.compare_lookup_card(body, "pets", "Pets",
                                                    "Pick or type a pet each side. Picking on the left finds "
                                                    "the same pet on the right.")
        sections["Skills"] = self.compare_skills_card(body, skills, name)
        sections["Museum"] = self.compare_museum_card(body, museum, name)
        self.compare_jumps(sections)
        self.load_compare_icons()

    # ---------- compare: building blocks ----------

    def compare_card(self, parent, title, note=""):
        # a card with its title and a short note
        panel = card(parent)
        label(panel, title, FONT_TITLE, "TEXT", True)
        if note:
            label(panel, note, FONT_BODY, "MUTED", wrap=True)
        return panel

    def compare_pill(self, parent, text, tone):
        widget = QLabel(text)
        widget.setTextFormat(Qt.PlainText)
        themed(widget, lambda: f"background:{ui.blend(ui.CARD, colour(tone), 0.16)}; color:{colour(tone)};"
                               f"border-radius:10px; padding:3px 10px; font-size:{FONT_BODY}px; font-weight:700")
        parent.addWidget(widget, 0, Qt.AlignVCenter)
        return widget

    def compare_line(self, parent, index):
        # one table row, every other one shaded
        row = box(parent, True, "cmpline", 7)
        if index % 2:
            themed(row.frame, lambda: f"#cmpline {{background:{ui.BUTTON}; border-radius:8px;}}")
        return row

    def compare_cell(self, row, text, tone="TEXT", bold=False, stretch=1, right=False):
        widget = label(row, text, FONT_MEDIUM, tone, bold)
        widget.setAlignment((Qt.AlignRight if right else Qt.AlignLeft) | Qt.AlignVCenter)
        row.setStretch(row.count() - 1, stretch)
        return widget

    def compare_versus(self, name, mine_profile, their_profile, rows):
        head = self.compare_head
        names = box(head, True)
        for who, profile, align in ((self.username, mine_profile, Qt.AlignLeft), (name, their_profile, Qt.AlignRight)):
            side = box(names)
            side.setSpacing(2)
            label(side, who, FONT_BIG, "TEXT", True).setAlignment(align)
            label(side, profile, FONT_BODY, "MUTED").setAlignment(align)
            if align == Qt.AlignLeft:
                names.addStretch()
                label(names, "VS", FONT_STAT, "FAINT", True)
                names.addStretch()
        tiles = box(head, True)
        tiles.setSpacing(10)
        for row in rows:
            tile = box(tiles, name="cmptile", margin=10)
            tile.setSpacing(2)
            themed(tile.frame, lambda: f"#cmptile {{background:{ui.BUTTON}; border-radius:10px;}}")
            label(tile, row["name"], FONT_SMALL, "MUTED", True)
            pair = box(tile, True)
            mine, theirs = row["mine"], row["theirs"]
            for index, value in enumerate((mine, theirs)):
                text = format_money(value) if value >= 100_000 else ui.format_stat(value) if isinstance(value, float) else f"{value:,}"
                ahead = value == max(mine, theirs) and mine != theirs
                label(pair, text, FONT_MEDIUM, "GREEN" if ahead else "TEXT", True)
                if index == 0:
                    label(pair, "vs", FONT_SMALL, "FAINT")
            pair.addStretch()

    def compare_jumps(self, sections):
        line = box(self.compare_head, True)
        line.setSpacing(6)
        label(line, "Jump to", FONT_BODY, "MUTED", True)
        for title, frame in sections.items():
            button = action(line, title, lambda frame=frame: self.compare_jump(frame))
            button.setObjectName("solid")
        line.addStretch()

    def compare_jump(self, frame):
        page = self.compare_area.widget()
        self.compare_area.verticalScrollBar().setValue(frame.mapTo(page, QPoint(0, 0)).y() - 10)

    def compare_row(self, parent, title, row, pets=False, opened=False):
        # one item against another: a short line, click it for what's different
        holder = box(parent)
        holder.setSpacing(0)
        line = ClickRow()
        line.setObjectName("cmprow")
        themed(line, lambda: f"#cmprow {{background:{ui.BUTTON}; border-radius:10px;}}"
                             f"#cmprow:hover {{background:{ui.BUTTON_HOVER};}}")
        holder.addWidget(line)
        layout = QHBoxLayout(line)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(12)
        label(layout, title, FONT_BODY, "MUTED", True).setFixedWidth(88)
        self.compare_piece(layout, row["mine"], pets, False)
        middle = box(layout, True)
        layout.setStretch(layout.count() - 1, 1)
        middle.addStretch()
        if row["same"]:
            label(middle, "Same", FONT_BODY, "FAINT", True)
        else:
            count = len(row["differences"])
            label(middle, f"{count} difference{'s' if count != 1 else ''}", FONT_BODY, "TEXT", True)
        middle.addStretch()
        self.compare_piece(layout, row["theirs"], pets, True)
        arrow = label(layout, "" if row["same"] else "▸", FONT_MEDIUM, "MUTED", True)
        arrow.setFixedWidth(14)
        if row["same"] or opened:
            line.setCursor(Qt.ArrowCursor)
            arrow.setText("")
        if row["same"]:
            return
        if opened:
            inner = box(holder, name="cmpdrawer", margin=12)
            themed(inner.frame, lambda: f"#cmpdrawer {{border:1px solid {ui.CARD_OUTLINE}; border-top:none;"
                                        f"border-bottom-left-radius:10px; border-bottom-right-radius:10px;}}")
            inner.setSpacing(0)
            self.compare_diff_table(inner, row["differences"])
            return
        drawer = Reveal(holder)
        inner = box(None, name="cmpdrawer", margin=12, owner=drawer)
        themed(inner.frame, lambda: f"#cmpdrawer {{border:1px solid {ui.CARD_OUTLINE}; border-top:none;"
                                    f"border-bottom-left-radius:10px; border-bottom-right-radius:10px;}}")
        inner.frame.hide()
        inner.setSpacing(0)
        self.compare_diff_table(inner, row["differences"])

        def toggle():
            opening = not drawer.open
            drawer.change(inner.frame, opening)
            arrow.setText("▾" if opening else "▸")
        line.clicked = toggle

    def compare_diff_table(self, parent, differences):
        # what | left player | right player, one line each
        header = box(parent, True, margin=7)
        for text, stretch in (("", 2), (self.compare_names[0], 3), (self.compare_names[1], 3)):
            self.compare_cell(header, text, "MUTED", True, stretch)
        for index, (what, mine, theirs) in enumerate(differences):
            row = self.compare_line(parent, index)
            self.compare_cell(row, what, "MUTED", True, 2)
            for value in (mine, theirs):
                text = ui.remove_hidden_icons(str(value)).replace("✦", "").strip()
                self.compare_cell(row, text, "FAINT" if text in ("-", "none", "nothing", "empty") else "TEXT",
                                  False, 3).setWordWrap(True)

    def compare_lookup_card(self, parent, kind, title, note):
        # two searchable pickers and the result under them
        panel = self.compare_card(parent, title, note)
        lists = self.compare_lists[kind]
        if kind not in self.compare_lookup:
            first = lists[0][0] if lists[0] else None
            if kind == "weapons":
                prices = self.skyblock_data.get("prices") or {}
                first = max(lists[0], key=lambda item: compare.get_item_rank(item, prices)) if lists[0] else None
            self.compare_lookup[kind] = [first, self.compare_match(kind, first)]
        menus = []
        if kind == "weapons":
            groups = box(panel, True)
            groups.setSpacing(6)
            label(groups, "Best of", FONT_BODY, "MUTED", True)
            for group in sorted({item["group"] for item in lists[0] + lists[1]}):
                button = action(groups, group, lambda group=group: self.compare_group(kind, group, menus, result))
                button.setObjectName("solid")
            groups.addStretch()
        pick = box(panel, True)
        for side in (0, 1):
            if side == 1:
                pick.addStretch()
            label(pick, self.compare_names[side], FONT_BODY, "MUTED", True)
            menu = QComboBox()
            menu.setEditable(True)
            menu.setInsertPolicy(QComboBox.NoInsert)
            menu.setMinimumWidth(360)
            menu.setMaxVisibleItems(16)
            menu.addItem("Nothing")
            for entry in lists[side]:
                menu.addItem(self.compare_entry_text(kind, entry))
            menu.completer().setFilterMode(Qt.MatchContains)
            menu.completer().setCompletionMode(QCompleter.PopupCompletion)
            pick.addWidget(menu)
            menus.append(menu)
        result = box(panel)
        self.compare_set_menus(kind, menus)
        for side, menu in enumerate(menus):
            menu.currentIndexChanged.connect(
                lambda index, side=side: self.compare_lookup_pick(kind, side, index, menus, result))
        self.compare_lookup_result(kind, result)
        return panel.frame

    def compare_entry_text(self, kind, entry):
        if kind == "pets":
            return f"{entry['name']}  ·  {entry['rarity_name']}  ·  Lvl {entry['level']}"
        text = ui.remove_hidden_icons(entry["name"]).replace("✦", "").strip()
        stars = compare.get_star_level(entry)
        return f"{text}{f'  ·  {stars} stars' if stars else ''}  ·  {entry['group']}"

    def compare_match(self, kind, entry):
        theirs = self.compare_lists[kind][1]
        if kind == "pets":
            return compare.get_pet_match(entry, theirs)
        return compare.get_match(entry, theirs, self.skyblock_data.get("prices") or {})

    def compare_set_menus(self, kind, menus):
        # show the picked entries without firing the pick again
        for side, menu in enumerate(menus):
            entries = self.compare_lists[kind][side]
            picked = self.compare_lookup[kind][side]
            index = next((spot + 1 for spot, entry in enumerate(entries) if entry is picked), 0)
            menu.blockSignals(True)
            menu.setCurrentIndex(index)
            menu.blockSignals(False)

    def compare_lookup_pick(self, kind, side, index, menus, result):
        entries = self.compare_lists[kind][side]
        picked = entries[index - 1] if 0 < index <= len(entries) else None
        self.compare_lookup[kind][side] = picked
        if side == 0:
            self.compare_lookup[kind][1] = self.compare_match(kind, picked)
        self.compare_set_menus(kind, menus)
        self.compare_lookup_result(kind, result)

    def compare_group(self, kind, group, menus, result):
        prices = self.skyblock_data.get("prices") or {}
        lists = self.compare_lists[kind]
        self.compare_lookup[kind] = [compare.get_best_in_group(lists[0], group, prices),
                                     compare.get_best_in_group(lists[1], group, prices)]
        mine = self.compare_lookup[kind][0]
        if mine:
            self.compare_lookup[kind][1] = self.compare_match(kind, mine)
        self.compare_set_menus(kind, menus)
        self.compare_lookup_result(kind, result)

    def compare_lookup_result(self, kind, result):
        clear_layout(result)
        mine, theirs = self.compare_lookup[kind]
        if not mine and not theirs:
            label(result, "Pick something above", FONT_BODY, "FAINT")
            return
        info = self.skyblock_data.get("items_info") or {}
        prices = self.skyblock_data.get("prices") or {}
        if kind == "pets":
            row = compare.compare_pets(mine, theirs, prices)
            self.compare_row(result, "Pet", row, pets=True, opened=True)
        else:
            group = (mine or theirs)["group"]
            row = compare.compare_items(group, mine, theirs, info, prices)
            self.compare_row(result, group, row, opened=True)
        self.load_compare_icons()

    def compare_piece(self, line, item, pets, mirrored):
        holder = box(line, True)
        holder.setSpacing(8)
        holder.frame.setFixedWidth(300)
        if not item or item.get("name") == "Empty":
            if mirrored:
                holder.addStretch()
            label(holder, "Nothing", FONT_BODY, "FAINT")
            if not mirrored:
                holder.addStretch()
            return
        tiles = Tiles(self, [item], 1, pets=pets)
        tiles.show_recomb = not pets
        tiles.setFixedWidth(tiles.step)
        rarity = item.get("rarity_name") if pets else item.get("rarity")
        text = ui.remove_hidden_icons(item["name"]).replace("✦", "").strip()
        if pets:
            sub = f"Lvl {item['level']}" + (f"  ·  {item['held_item_name']}" if item.get("held_item_name") else "")
        else:
            sub = ("✪" * item.get("stars", 0)) + (f" +{item['master_stars']}" if item.get("master_stars") else "")
        words = box(None)
        words.setSpacing(0)
        name_label = label(words, text, FONT_BODY, lambda: ui.RARITY_COLORS.get(rarity, ui.TEXT), True, True)
        sub_label = label(words, sub, FONT_SMALL, "MUTED") if sub else None
        if mirrored:
            holder.addStretch()
            name_label.setAlignment(Qt.AlignRight)
            if sub_label:
                sub_label.setAlignment(Qt.AlignRight)
            holder.addWidget(words.frame, 1)
            holder.addWidget(tiles)
        else:
            holder.addWidget(tiles)
            holder.addWidget(words.frame, 1)
            holder.addStretch()

    def compare_setup_card(self, parent, mine_choices, their_choices, setup, name):
        panel = self.compare_card(parent, "Setup",
                                  "Pick a loadout each side, or what's worn right now. Click a row for details.")
        pick = box(panel, True)
        for side, choices in ((0, mine_choices), (1, their_choices)):
            if side == 1:
                pick.addStretch()
            label(pick, self.compare_names[side], FONT_BODY, "MUTED", True)
            menu = QComboBox()
            menu.setMinimumWidth(180)
            for choice in choices:
                menu.addItem(choice["name"])
            menu.setCurrentIndex(self.compare_pick[side])
            menu.activated.connect(lambda index, side=side: self.pick_compare(side, index))
            pick.addWidget(menu)
        rows = box(panel)
        rows.setSpacing(6)
        for slot in setup["slots"]:
            self.compare_row(rows, slot["slot"], slot)
        self.compare_row(rows, "Pet", setup["pet"], pets=True)
        if setup["extras"]:
            extras = box(panel, True)
            for what, mine, theirs in setup["extras"]:
                self.compare_pill(extras, f"{what}: {mine} vs {theirs}", "MUTED")
            extras.addStretch()
        return panel.frame

    def compare_stats_card(self, parent, stats, name):
        panel = self.compare_card(parent, "Stats from gear and pet",
                                  "Stat lines on the setups above, added up. Buffs, mayor perks and the like "
                                  "aren't in Hypixel's API, so in-game totals are higher.")
        header = box(panel, True, margin=7)
        for text, stretch, right in (("Stat", 2, False), (self.username, 1, True), (name, 1, True), ("Gap", 1, True)):
            self.compare_cell(header, text, "MUTED", True, stretch, right)
        ordered = sorted(stats, key=lambda row: row["gap"] == 0)
        for index, entry in enumerate(ordered):
            row = self.compare_line(panel, index)
            self.compare_cell(row, entry["name"], lambda code=entry["colour"]: ui.card_color(code), True, 2)
            for value in (entry["mine"], entry["theirs"]):
                ahead = value == max(entry["mine"], entry["theirs"]) and entry["gap"]
                self.compare_cell(row, ui.format_stat(value), "GREEN" if ahead else "TEXT", bool(ahead), 1, True)
            gap = entry["gap"]
            holder = box(row, True)
            row.setStretch(row.count() - 1, 1)
            holder.addStretch()
            if gap:
                self.compare_pill(holder, ("+" if gap > 0 else "") + ui.format_stat(gap), "GREEN" if gap > 0 else "RED")
            else:
                label(holder, "same", FONT_BODY, "FAINT")
        return panel.frame

    def compare_tree_card(self, parent, title, pair, name):
        if not pair["mine"] and not pair["theirs"]:
            return None
        names = [(tree or {}).get("name") or "none" for tree in (pair["mine"], pair["theirs"])]
        panel = self.compare_card(parent, f"{title}",
                                  f"{names[0]}  vs  {names[1]}.  Pink outline = a perk that's different.")
        sides = box(panel, True)
        for who, tree in ((self.username, pair["mine"]), (name, pair["theirs"])):
            column = box(sides)
            sides.setStretch(sides.count() - 1, 1)
            label(column, who, FONT_MEDIUM, "MUTED", True).setAlignment(Qt.AlignHCenter)
            if tree:
                Panel(column, lambda panel, width, tree=tree, changed=pair["changed"]:
                      self.draw_skill_tree(panel, width, tree, changed))
                self.tree_powders(column, tree)
            else:
                label(column, "No preset on this setup", FONT_BODY, "FAINT").setAlignment(Qt.AlignHCenter)
            column.addStretch()
        differences = []
        for what, mine, theirs in pair["differences"]:
            differences.append(f"{what}: {mine} vs {theirs}")
        if not pair["mine"] or not pair["theirs"]:
            pass
        elif not differences:
            label(panel, "Same perks", FONT_BODY, "FAINT")
        elif len(differences) <= 2:
            for text in differences:
                label(panel, text, FONT_BODY, "TEXT", wrap=True)
        else:
            switch = Switch(f"Show the {len(differences)} differences")
            panel.addWidget(switch)
            drawer = Reveal(panel)
            inner = box(None, margin=4, owner=drawer)
            inner.frame.hide()
            grid_holder = QWidget()
            grid = QGridLayout(grid_holder)
            grid.setContentsMargins(0, 0, 0, 0)
            for index, text in enumerate(differences):
                cell = QLabel(text)
                themed(cell, lambda: f"color:{ui.TEXT}; font-size:{FONT_BODY}px")
                grid.addWidget(cell, index // 2, index % 2)
            inner.addWidget(grid_holder)
            switch.toggled.connect(lambda on: drawer.change(inner.frame, on))
        return panel.frame

    def compare_skills_card(self, parent, skills, name):
        panel = self.compare_card(parent, "Skills")
        header = box(panel, True, margin=7)
        for text, stretch, right in (("Skill", 2, False), (self.username, 1, True), (name, 1, True), ("XP gap", 1, True)):
            self.compare_cell(header, text, "MUTED", True, stretch, right)
        for index, skill in enumerate(skills):
            row = self.compare_line(panel, index)
            self.compare_cell(row, skill["name"], "TEXT", True, 2)
            for value in (skill["mine"], skill["theirs"]):
                ahead = value == max(skill["mine"], skill["theirs"]) and skill["mine"] != skill["theirs"]
                self.compare_cell(row, value, "GREEN" if ahead else "TEXT", bool(ahead), 1, True)
            gap = skill["xp_gap"]
            holder = box(row, True)
            row.setStretch(row.count() - 1, 1)
            holder.addStretch()
            if gap:
                self.compare_pill(holder, ("+" if gap > 0 else "-") + format_money(abs(gap)), "GREEN" if gap > 0 else "RED")
            else:
                label(holder, "same", FONT_BODY, "FAINT")
        return panel.frame

    def compare_museum_card(self, parent, museum, name):
        panel = self.compare_card(parent, "Museum")
        chips = box(panel, True)
        for who, count in ((self.username, museum["mine"]), (name, museum["theirs"])):
            self.compare_pill(chips, f"{who}: {count} donated", "TEXT")
        chips.addStretch()
        if not museum["mine_loaded"] or not museum["theirs_loaded"]:
            label(panel, "One museum didn't load (museum API off, or nothing donated yet), so this may be off.",
                  13, "MUTED", wrap=True)
        for who, names in ((self.username, museum["only_mine"]), (name, museum["only_theirs"])):
            if not names:
                label(panel, f"Nothing only {who} has", FONT_BODY, "FAINT")
                continue
            switch = Switch(f"Only {who} has: {len(names)}")
            panel.addWidget(switch)
            drawer = Reveal(panel)
            inner = box(None, owner=drawer)
            inner.setSpacing(0)
            inner.frame.hide()
            for index in range(0, len(names), 3):
                row = self.compare_line(inner, index // 3)
                for text in names[index:index + 3]:
                    self.compare_cell(row, ui.remove_hidden_icons(text), "TEXT", False, 1)
                for _ in range(3 - len(names[index:index + 3])):
                    self.compare_cell(row, "", "TEXT", False, 1)
            switch.toggled.connect(lambda on, drawer=drawer, inner=inner: drawer.change(inner.frame, on))
        return panel.frame

    def load_compare_icons(self):
        # pictures for the compare tiles, made in the background like the main pages
        items = []
        pet_keys = []
        pet_icons = self.item_icons.setdefault("pets", {})
        for tiles in self.compare_body.frame.findChildren(Tiles):
            for item in tiles.items:
                if "type" in item:
                    key = (item["type"], item["rarity"], item.get("skin"))
                    if key not in pet_icons and key not in pet_keys:
                        pet_keys.append(key)
                elif id(item) not in self.icons:
                    items.append(item)
        if not items and not pet_keys:
            return

        def work():
            icons = {}
            for item in items:
                icons[id(item)] = self.textures.get_item_icon(item, size=ui.HEAD_ICON_SIZE)
            heads = {}
            if pet_keys:
                self.textures.prepare_pet_heads(set(pet_keys))
                for key in pet_keys:
                    heads[key] = self.textures.get_pet_icon(*key)
            return icons, heads

        def done(result, error):
            if error or not result:
                return
            self.icons.update(result[0])
            pet_icons.update(result[1])
            for tiles in self.compare_body.frame.findChildren(Tiles):
                tiles.update()

        self.background(work, done)

    def tree_powders(self, parent, tree):
        # earned, used and left for each powder on this preset
        for powder in tree.get("powders") or []:
            row = box(parent, True)
            row.setSpacing(14)
            row.frame.setFixedWidth(520)
            parent.setAlignment(row.frame, Qt.AlignHCenter)
            code = POWDER_COLOURS.get(powder["name"], "f")
            label(row, powder["name"], FONT_MEDIUM, lambda code=code: ui.card_color(code), True)
            row.addStretch()
            for word, key, tone in (("earned", "earned", "TEXT"), ("used", "spent", "MUTED"), ("left", "left", "GREEN")):
                label(row, f"{format_money(powder[key])} {word}", FONT_BODY, tone, True)

    def inventory(self):
        parent = self.page_frame
        storage = self.p["storage"]
        self.pages = {}
        for mode, name in (("normal", "Inventory"), ("rift", "Rift Inventory")):
            grid = self.p["inventory"][mode]
            self.pages[name] = [("", grid["main"]), ("Hotbar", grid["hotbar"])] if grid else []
        self.pages["Backpack"] = [(f"{b['number']} · {b['name']} ({b['used']} / {len(b['slots'])})", b["slots"]) for b in storage["backpacks"]]
        for key in ("ender_chest", "rift_ender_chest"):
            self.pages[key.replace("_", " ").title()] = [
                (f"Page {i}   ({sum(slot['name'] != 'Empty' for slot in slots)} / {len(slots)})", slots) for i, slots in enumerate(storage[key], 1)]
        self.pages["Personal Vault"] = [("", storage["personal_vault"] or [])]
        self.pages["Wardrobe"] = [(str(i), pieces) for i, pieces in enumerate(storage["wardrobe"], 1)]
        for bag in storage["bags"]:
            self.pages[bag["name"]] = [("", bag["slots"])]
        sacks = []
        for item in storage["sacks"]:

            key = item["id"]
            display = self.item_icons["sack_items"].get(key)
            entry = dict(display or {}, count=item["count"], name=self.get_sack_name(key, display))
            self.icons[id(entry)] = self.item_icons["sacks"].get(key)
            sacks.append(entry)
        self.pages["Sacks"] = []
        if "Sacks Bag" in self.pages:
            self.pages["Sacks"].append(("Sacks Bag   " + self.get_section_note("Sacks Bag"), self.pages["Sacks Bag"][0][1]))
        self.pages["Sacks"].append(("In your sacks", sacks))
        row = box(parent, True)
        self.inventory_row = row
        menu = Grid(row, 166, 1)
        row.setAlignment(menu, Qt.AlignTop)
        menu.setFixedWidth(175)
        self.menu = menu
        right = box(row)
        self.viewer = Reveal(right)
        self.viewer.drawer = False
        right.addStretch()
        self.choices = {}
        names = ["Inventory", "Backpack", "Ender Chest", "Personal Vault", "Accessory Bag",
                 "Potion Bag", "Fishing Bag", "Quiver", "Sacks Bag", "Sacks", "Wardrobe",
                 "Rift Inventory", "Rift Ender Chest"]
        for name in dict.fromkeys(names + list(self.pages)):
            button = QPushButton(name)
            button.setCheckable(True)

            icon = self.item_icons["inventory_menu"].get(dict(ui.INVENTORY_SECTIONS).get(name))
            if icon:
                button.icon_image = icon
                button.setIcon(QIcon(pix(icon)))
            button.setEnabled(any(slots for title, slots in self.pages.get(name, [])))
            button.clicked.connect(lambda checked, n=name: self.select(n))
            self.choices[name] = button
            menu.grid.addWidget(button)
        self.viewer.least = menu      # card at least as tall as this list
        self.select("Inventory", False)


    def reflow_inventory(self):
        narrow = self.inventory_row.frame.width() < 770
        if narrow != (self.menu.limit == 0):
            self.menu.limit = 0 if narrow else 1
            self.menu.setMinimumWidth(0 if narrow else 175)
            self.menu.setMaximumWidth(16777215 if narrow else 175)
            self.inventory_row.setDirection(QHBoxLayout.TopToBottom if narrow else QHBoxLayout.LeftToRight)
            self.viewer.least = None if narrow else self.menu
            self.inventory_row.activate()
        if self.viewer.width() != self.inventory_width:
            self.select(self.inventory_name, False, self.bag_index)

    def bag_controls(self, content, pages, count, width):
        total = len(pages)
        start = self.bag_index // count * count
        end = min(start + count, total)
        row = box(content, True)
        row.addStretch()
        previous = action(row, "Previous", lambda: self.select("Backpack", True, start - count))
        previous.setEnabled(start > 0)
        label(row, f"{start + 1}-{end} of {total}")
        forward = action(row, "Next", lambda: self.select("Backpack", True, end))
        forward.setEnabled(end < total)
        row.addStretch()
        bags = self.p["storage"]["backpacks"]
        numbers = box(content, True)
        numbers.addStretch()
        for i, bag in enumerate(bags):
            button = action(numbers, str(bag["number"]), lambda n=i: self.select("Backpack", True, n))
            button.setCheckable(True)
            button.setChecked(start <= i < end)
            icon = self.icons.get(id(bag["icon"]))
            if icon:
                button.icon_image = icon
                button.setIcon(QIcon(pix(icon)))
            if bag["icon"]["name"] != "Empty":
                button.hover_item = bag["icon"]
            else:
                button.setToolTip(bag["name"])
        numbers.addStretch()
        numbers.frame.setVisible(numbers.minimumSize().width() <= width)
        return pages[start:end]

    def select(self, name, fade=True, chosen=0):
        self.pinned = False
        self.tip(None)
        self.inventory_name = name
        self.inventory_width = self.viewer.width()
        self.bag_index = chosen
        width = max(90, self.inventory_width - 38)
        for key, button in self.choices.items():
            button.setChecked(key == name)
        content = card(None, name, owner=self.viewer)
        note = self.get_section_note(name)
        if note:
            label(content, note, FONT_BODY, "MUTED", wrap=True)
        pages = self.pages.get(name, [])
        count = 1
        columns = 9
        if name == "Wardrobe":
            equipped = self.p["storage"]["equipped"]
            if equipped:
                label(content, f"Equipped set: {equipped}", FONT_BODY, "ACCENT")
            count = max(1, (width + 10) // 72)
            columns = 1
        elif name == "Backpack" or name.endswith("Ender Chest"):
            count = max(1, (width + 10) // 568)
            if name == "Backpack" and pages:
                pages = self.bag_controls(content, pages, count, width)
        elif name in ("Accessory Bag", "Sacks", "Sacks Bag"):
            columns = max(1, width // 62)
        if not any(slots for title, slots in pages):
            label(content, "No items available", FONT_MEDIUM, "MUTED")
        step = 62
        if count == 1 and columns == 9 and name not in ("Backpack", "Accessory Bag", "Sacks", "Sacks Bag") \
                and not name.endswith("Ender Chest"):
            # small sections: grow the tiles to fill the card next to the list
            rows = sum((len(slots) + 8) // 9 for title, slots in pages if slots)
            headings = sum(1 for title, slots in pages if title) + (1 if note else 0)
            tall = self.viewer.least.sizeHint().height() if self.viewer.least else 0
            room = tall - 70 - headings * 28 - len(pages) * 12
            if rows:
                step = max(62, min(100, room // rows, width // 9))
        for start in range(0, len(pages), count):
            group = pages[start:start + count]
            row = box(content, True)
            row.addStretch()
            for title, slots in group:
                block = box(row)
                size = min(columns * step, (width + 10) // len(group) - 10)
                if name in ("Accessory Bag", "Sacks", "Sacks Bag") and slots:
                    size = min(size, len(slots) * 62)
                block.frame.setFixedWidth(size)
                color = "MUTED"
                if name == "Wardrobe" and title == str(self.p["storage"]["equipped"]):
                    title += " *"
                    color = "ACCENT"
                if title:
                    heading = label(block, title, FONT_BODY, color, True, True)
                    heading.setAlignment(Qt.AlignCenter)
                if slots:
                    tiles = Tiles(self, slots, columns)
                    tiles.step = step
                    tiles.measure_tiles(size)
                    block.addWidget(tiles)
                block.addStretch()
            row.addStretch()
        self.viewer.change(content.frame, fade=fade)


class Splash(QFrame):
    def __init__(self, window):
        super().__init__(window)
        self.setStyleSheet(f"background:{SPLASH_BACKGROUND}")
        layout = QVBoxLayout(self)
        layout.addStretch()
        for text, size, color in ((startscreen.APP_NAME, 38, startscreen.TITLE_COLOR),
                                  (startscreen.APP_TAGLINE, 16, startscreen.TAGLINE_COLOR)):
            label(layout, text, size, color, True).setAlignment(Qt.AlignCenter)
        self.ring = QLabel()
        self.ring.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.ring)
        self.status = label(layout, "", FONT_MEDIUM, startscreen.TAGLINE_COLOR)
        self.status.setAlignment(Qt.AlignCenter)
        layout.addStretch()
        self.start = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(startscreen.FRAME_MS)
        self.tick()
        self.show()

    def tick(self):
        window = self.parentWidget()
        self.setGeometry(window.rect())
        elapsed = time.monotonic() - self.start
        self.status.setText(window.note.text())
        self.ring.setPixmap(pix(startscreen.draw_ring(50, elapsed*270, 240, 1)))
        if elapsed > 15 or (elapsed > startscreen.MIN_SECONDS and (window.sections or not window.jobs)):
            self.timer.stop()
            fade_out(self)


if __name__ == "__main__":
    if FROZEN:
        # Velopack's install / update / uninstall steps run here and exit by themselves
        import velopack
        velopack.App().run()
    if build_heads.BUILD_FLAG in sys.argv:
        build_heads.main()      # the .exe started itself as the hidden head builder
        sys.exit()
    settings = load_settings()
    Window.start_size = configure_size(settings)
    app = QApplication(sys.argv)
    # Windows' slide-down on drop-down lists shuffles the rows while it plays
    app.setEffectEnabled(Qt.UI_AnimateCombo, False)
    offline = app.platformName() == "offscreen"
    window = Window(ui.load_last_search() if get_setting(settings, "open_last") else None, offline)
    window.showMaximized()
    splash = Splash(window)
    if not offline:
        QTimer.singleShot(5000, window.start_heads)
        QTimer.singleShot(1500, window.load_mayor)
        QTimer.singleShot(5000, window.update_data)
    if updater.can_update():
        QTimer.singleShot(8000, window.check_for_update)
        window.update_check_timer = QTimer(window)
        window.update_check_timer.timeout.connect(window.check_for_update)
        window.update_check_timer.start(6 * HOUR_MS)
    sys.exit(app.exec())
