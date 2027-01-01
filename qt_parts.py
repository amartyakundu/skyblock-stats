# Widgets and layout helpers shared by the window and its pages
import math
import random
from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt, QRect, QPoint, QPropertyAnimation, QEasingCurve, QThread, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont, QFontMetrics, QLinearGradient
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QGridLayout, QProgressBar, QSizePolicy,
    QLayout
)
import time
import startscreen
import qt_pages as ui
from minions import ROMAN
from qt_widgets import Reveal, pix, fade_out
from PySide6.QtCore import QTimer, QRectF, QSize, QPointF
from formatting import format_money
from textures import TextureLoader, CACHE_FOLDER, get_head_file, render_head, LARGE_HEAD_SIZE
from sizes import FONT_BODY, FONT_MEDIUM, FONT_TITLE

SIZES = (90, 100, 110, 125, 150)
AUTO_SIZE = "auto"
BACKDROP_FADE = 1100            # px of sky under the banner before it's all theme colour
STAR_BLOCK = 400                # stars are made per block of page height
STAR_SPACING = 11000            # px² of page per star
STAR_SIZES = (2, 2, 3, 4)
STAR_ALPHA = (50, 150)
SPLASH_BACKGROUND = "#16161c"   # loading screen, before any theme
RESIZE_SETTLE_MS = 100          # banner and skin pictures redrawn once a resize stops


# colour code for each powder name on the tree views
POWDER_COLOURS = {"Mithril Powder": "2", "Gemstone Powder": "d", "Glacite Powder": "b",
                  "Forest Whispers": "2", "Desert Whispers": "6"}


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
            if art_image is None:
                art_image = self.host.get_compare_icon(item)
            if "type" in item:
                art_image = self.host.item_icons["pets"].get((item["type"], item["rarity"], item.get("skin")))
            picture = None
            if art_image:
                picture = self.host.get_pixmap(art_image)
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
        tiers = ", ".join(ROMAN[tier] for tier in sorted(item["crafted"])) or "None"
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
        # roman tier numbers: font shrunk until the widest one fits a pip
        pip_font = QFont(painter.font())
        while pip_font.pointSizeF() > 6 and QFontMetrics(pip_font).horizontalAdvance("VIII") > step - 5:
            pip_font.setPointSizeF(pip_font.pointSizeF() - 0.5)
        for index, item in enumerate(self.entries):
            col, row = divmod(index, self.rows)
            x, y = col * width, row * 40
            if not event.rect().intersects(QRect(x, y, width, 40)):
                continue
            image = self.host.icons.get(id(item))
            if image:
                painter.drawPixmap(QRect(x, y + 4, 32, 32), self.host.get_pixmap(image))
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
                    painter.save()
                    painter.setFont(pip_font)
                    painter.setPen(QColor(ui.ACCENT_TEXT if filled else ui.MUTED))
                    painter.drawText(rect, Qt.AlignCenter, ROMAN[tier])
                    painter.restore()


def animation(widget, prop):
    anim = QPropertyAnimation(widget, prop, widget)
    anim.setDuration(210)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    return anim


class Backdrop(QFrame):
    # page background: the banner's sky fading down into the theme colour, with still pixel stars.
    # Scrolls with the page, so Qt can still scroll by copying pixels
    def __init__(self, owner=None):
        super().__init__(owner)
        self.setAttribute(Qt.WA_OpaquePaintEvent)

    def paintEvent(self, event):
        painter = QPainter(self)
        area = event.rect()
        painter.fillRect(area, QColor(ui.BACKGROUND))
        if area.top() < BACKDROP_FADE:
            fade = QLinearGradient(0, 0, 0, BACKDROP_FADE)
            fade.setColorAt(0, QColor(ui.BACKDROP_TOP))
            fade.setColorAt(1, QColor(ui.BACKGROUND))
            painter.fillRect(area.intersected(QRect(0, 0, self.width(), BACKDROP_FADE)), fade)
        if not ui.BACKDROP_STAR:
            return
        star = QColor(ui.BACKDROP_STAR)
        count = max(1, self.width() * STAR_BLOCK // STAR_SPACING)
        for block in range(area.top() // STAR_BLOCK, area.bottom() // STAR_BLOCK + 1):
            stars = random.Random(block)          # same stars every paint
            for _ in range(count):
                x = int(stars.random() * self.width())
                y = block * STAR_BLOCK + int(stars.random() * STAR_BLOCK)
                size = stars.choice(STAR_SIZES)
                star.setAlpha(stars.randint(STAR_ALPHA[0], STAR_ALPHA[1]))
                painter.fillRect(x, y, size, size, star)


def box(parent, horizontal=False, name="", margin=0, owner=None):
    widget = Backdrop(owner) if name == "page" else QFrame(owner)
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


class Task(QThread):
    ready = Signal(object, object)

    def run(self):
        try:
            self.ready.emit(self.work(), None)
        except Exception as error:
            self.ready.emit(None, str(error))


class Skin(QLabel):
    model = None

    def __init__(self):
        super().__init__()
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.render_skin)

    def resizeEvent(self, event):
        # drawn once the size stops changing, the old picture stays up meanwhile
        if self.pixmap().isNull():
            self.render_skin()
        else:
            self.settle.start(RESIZE_SETTLE_MS)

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
    def __init__(self):
        super().__init__()
        self.scene = None
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.refresh)

    def resizeEvent(self, event):
        # one new picture once the size stops changing, the old one stretched to fit meanwhile
        if self.scene is None:
            self.refresh()
        else:
            self.settle.start(RESIZE_SETTLE_MS)

    def refresh(self):
        self.settle.stop()
        self.scene = pix(self.window().make_background(self.width(), self.height()))
        self.update()

    def paintEvent(self, event):
        if self.scene is not None:
            QPainter(self).drawPixmap(self.rect(), self.scene)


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
    # only as wide as its text, so the hover highlight never stretches across the row
    button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    button.setFocusPolicy(Qt.NoFocus)
    layout.addWidget(button)
    return button


THEME_ICON = 16    # px, sun and moon on the theme button


def head_holder(layout):
    # small picture next to a top bar label (mayor faces), hidden until it loads
    holder = QLabel()
    holder.head_name = None
    holder.hide()
    layout.addWidget(holder)
    return holder


class ThemeButton(QPushButton):
    # light / dark switch: a painted gold sun, a slash and a blue moon (font glyphs turn into emoji)
    def __init__(self):
        super().__init__("")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self):
        return QSize(THEME_ICON * 2 + 46, max(super().sizeHint().height(), THEME_ICON + 14))

    def paintEvent(self, event):
        super().paintEvent(event)         # background + hover from the stylesheet
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        size = THEME_ICON
        middle = self.height() / 2
        sun = QPointF(12 + size / 2, middle)
        # sun: a disc with 8 short rays
        p.setPen(QPen(QColor(ui.GOLD), 1.6, Qt.SolidLine, Qt.RoundCap))
        for ray in range(8):
            angle = math.radians(ray * 45)
            inner, outer = size * 0.36, size * 0.5
            p.drawLine(QPointF(sun.x() + math.cos(angle) * inner, sun.y() + math.sin(angle) * inner),
                       QPointF(sun.x() + math.cos(angle) * outer, sun.y() + math.sin(angle) * outer))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ui.GOLD))
        p.drawEllipse(sun, size * 0.24, size * 0.24)
        # slash between them
        p.setPen(QPen(QColor(ui.MUTED), 1.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(self.width() / 2 + 3, middle - size * 0.4), QPointF(self.width() / 2 - 3, middle + size * 0.4))
        # moon: a disc with a smaller one cut out of its top right
        moon = QPointF(self.width() - 12 - size / 2, middle)
        disc = QPainterPath()
        disc.addEllipse(moon, size * 0.42, size * 0.42)
        bite = QPainterPath()
        bite.addEllipse(QPointF(moon.x() + size * 0.22, moon.y() - size * 0.16), size * 0.34, size * 0.34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ui.BLUE))
        p.drawPath(disc.subtracted(bite))


class Arrow(QWidget):
    # small painted triangle: right when closed, down when open, always centred on the text line
    def __init__(self, parent=None):
        super().__init__(parent)
        self.open = False
        self.setFixedSize(12, 13)

    def set_open(self, opened):
        self.open = opened
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ui.MUTED))
        # drawn in the top 12 px: text caps sit above the label's middle
        w, h = self.width(), 12
        if self.open:
            points = [QPoint(1, 3), QPoint(w - 1, 3), QPoint(w // 2, h - 2)]
        else:
            points = [QPoint(3, 1), QPoint(w - 2, h // 2), QPoint(3, h - 1)]
        p.drawPolygon(points)


class PageStack(QWidget):
    # paged list holder: only the page on show takes up room (QStackedWidget sizes to the tallest page)
    def __init__(self):
        super().__init__()
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.pages = []
        self.current = 0

    def addWidget(self, page):
        self.column.addWidget(page)
        page.setVisible(not self.pages)
        self.pages.append(page)

    def count(self):
        return len(self.pages)

    def currentIndex(self):
        return self.current

    def setCurrentIndex(self, index):
        if not 0 <= index < len(self.pages):
            return
        self.pages[self.current].hide()
        self.current = index
        self.pages[index].show()


def fit_pages(pages):
    # the drawer holding a paged list follows the height of the page on show
    drawer = pages.parentWidget()
    while drawer and not isinstance(drawer, Reveal):
        drawer = drawer.parentWidget()
    if drawer and drawer.open and drawer.content:
        drawer.fit()
        drawer.set_height(drawer.content.height())


def get_recomb_text(note):
    # row text for a recombobulated accessory: straight swap vs recombing the new one
    if not note:
        return ""
    text = f"   ·   yours is recombobulated: {note['now']:+d} MP swapping it as is"
    if note["recombed"] is not None:
        text += f", {note['recombed']:+d} MP once you recomb the new one"
    return text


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
