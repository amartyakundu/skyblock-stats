from sizes import FONT_BODY
import html
from PIL import Image
from PySide6.QtCore import Qt, QCoreApplication, QEvent, QRectF, QPointF, QVariantAnimation, QEasingCurve, QPoint, QSize, QTimer
from PySide6.QtGui import QFont, QFontMetrics, QFontMetricsF, QPainter, QPicture, QPen, QColor, QPixmap, QImage
from PySide6.QtWidgets import QAbstractScrollArea, QWidget, QLabel, QPushButton, QSizePolicy, QGraphicsOpacityEffect
import qt_pages as ui
from gear import MASTER_STAR_SYMBOLS

PANEL_SETTLE_MS = 40            # panels redraw once a resize pauses this long

# master star count -> its symbol (1 -> ➊)
MASTER_SYMBOLS = {number: symbol for symbol, number in MASTER_STAR_SYMBOLS.items()}


def pix(image):
    rgba = image.convert("RGBA")
    return QPixmap.fromImage(QImage(rgba.tobytes(), *rgba.size, QImage.Format_RGBA8888))


def square_icon(image):
    # empty border cut off and the picture grown back to full size, so every menu icon looks the same size
    rgba = image.convert("RGBA")
    bounds = rgba.getchannel("A").getbbox()
    if not bounds:
        return rgba
    picture = rgba.crop(bounds)
    side = max(picture.size)
    canvas = Image.new("RGBA", (side, side))
    canvas.paste(picture, ((side - picture.width) // 2, (side - picture.height) // 2))
    return canvas.resize(rgba.size, Image.NEAREST)


def star_text(item):
    # stars back on the name like in-game: gold ✪ then a red master star number
    stars = item.get("stars") or 0
    if not stars:
        return ""
    text = " §6§l" + "✪" * stars
    master = item.get("master_stars") or 0
    if master:
        text += "§c§l" + MASTER_SYMBOLS[master]
    return text


def lore(item):
    if "html" in item:                 # ready-made hover text (the mayor box)
        return item["html"]
    if "containers" in item:
        parts = dict(item["containers"], purse=item["purse"], bank=item["bank"])
        total = item["total"]
        biggest = max(parts.values(), default=0) or 1
        rows = ["<b>Networth</b><br>Networth calculations by SkyHelper.<hr><table>"]
        for name, value in sorted(parts.items(), key=lambda pair: -pair[1]):
            if value > 0:
                bar = "▰" * max(1, round(value / biggest * 12))
                rows.append(f"<tr><td>{name.replace('_',' ').title()}</td><td style='color:{ui.TOOLTIP_BAR}'>{bar}</td>"
                            f"<td>{ui.format_money(value)}</td><td>{value/(total or 1):.1%}</td></tr>")
        rows.append(f"</table><hr>Unsoulbound  {ui.format_money(item['unsoulbound_total'])}"
                    f"<br>Non-Cosmetic  {ui.format_money(item['non_cosmetic_total'])}"
                    f"<br><b>Total  {total:,.0f} ({ui.format_money(total)})</b>")
        for key, name in (("items_info_loaded", "star/gem data"), ("museum_loaded", "museum")):
            if not item[key]:
                rows.append("<br>Missing " + name)
        return "".join(rows)
    code = ui.RARITY_CODES.get(item.get("rarity"), "§f")
    lines = [code + "§l" + item["name"] + star_text(item)] + list(item.get("lore") or [])
    if item.get("count", 1) > 1:
        lines.append(f"Quantity §e{item['count']:,}")
    rows = []
    for line in lines:
        row = ""
        for text, color, bold in ui.split_color_codes(ui.remove_hidden_icons(line)):
            row += f'<span style="color:{color};font-weight:{700 if bold else 400}">{html.escape(text)}</span>'
        rows.append(row)
    return "<br>".join(rows)


class Panel(QWidget):
    px = staticmethod(round)

    def __init__(self, parent, draw):
        super().__init__()
        self.draw = draw
        self.record = QPicture()
        self.links = []
        self.tips = []
        self.words = []
        self.drawn = False              # nothing drawn yet: the first size draws straight away
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.settle_redraw)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        parent.addWidget(self)

    def resizeEvent(self, event):
        if event.oldSize().width() != self.width():
            if self.drawn:
                self.settle.start(PANEL_SETTLE_MS)
            else:
                self.redraw()

    def showEvent(self, event):
        self.redraw()

    def settle_redraw(self):
        before = self.height()
        self.redraw()
        if self.height() == before:
            return
        # drawers size themselves by hand: fit any holding this panel to its new height
        parent = self.parentWidget()
        while parent:
            if isinstance(parent, Reveal) and parent.content and parent.motion.state() != QVariantAnimation.Running:
                parent.fit()
                parent.set_height(parent.content.height() if parent.open else 0)
            parent = parent.parentWidget()

    def redraw(self):
        self.settle.stop()
        if self.width() < 200:
            return
        self.drawn = True
        self.links.clear()
        self.tips.clear()
        self.words.clear()
        self.record = QPicture()
        self.p = QPainter(self.record)
        self.p.setRenderHint(QPainter.Antialiasing)
        try:
            height = self.draw(self, self.width())
        finally:
            self.p.end()
        self.setFixedHeight(round(height))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPicture(0, 0, self.record)

    def measure(self, text, size=FONT_BODY, bold=False):
        font = QFont("Segoe UI")
        font.setPixelSize(size)
        font.setBold(bold)
        self.p.setFont(font)
        return QFontMetricsF(font).horizontalAdvance(str(text))

    def text(self, x, y, text, color=None, size=FONT_BODY, bold=False, anchor="w"):
        width = self.measure(text, size, bold)
        x -= width * {"e": 1, "center": .5}.get(anchor, 0)
        rect = QRectF(x, y-15, width+2, 30)
        self.words.append((rect, str(text)))
        self.p.setPen(QColor(color or ui.TEXT))
        self.p.drawText(rect, Qt.AlignVCenter | Qt.TextDontClip, str(text))
        return width

    def outlined_box(self, left, top, right, bottom, fill, outline, radius=10, thickness=1.5):
        self.p.setBrush(QColor(fill) if fill else Qt.NoBrush)
        self.p.setPen(QPen(QColor(outline), thickness) if outline else Qt.NoPen)
        self.p.drawRoundedRect(QRectF(left, top, right-left, bottom-top), radius, radius)

    def box(self, left, top, right, bottom, color, radius=12):
        self.outlined_box(left, top, right, bottom, color, None, radius)

    def bar(self, x, y, width, height, fill, color):
        self.box(x, y, x+width, y+height, ui.BAR_BACKGROUND, height/2)
        if fill:
            self.box(x, y, x+width*min(fill, 1), y+height, color, height/2)

    def line(self, x, y, end, bottom, fill):
        self.p.setPen(QColor(fill))
        self.p.drawLine(QPointF(x, y), QPointF(end, bottom))

    def picture(self, x, y, image, size, anchor="nw"):
        if anchor == "center":
            x -= size/2
        if anchor in ("center", "w"):
            y -= size/2
        self.p.drawPixmap(round(x), round(y), size, size, pix(image))

    def image(self, x, y, anchor, image):
        self.picture(x, y, image, image.width, anchor)

    def place(self, x, y, anchor, window, width, height):
        window.setGeometry(round(x), round(y), width, height)
        window.show()

    def hover_box(self, x, y, right, bottom, item, build=None):
        self.tips.append((QRectF(x, y, right-x, bottom-y), item))

    def link(self, x, y, right, bottom, command):
        self.links.append((QRectF(x, y, right-x, bottom-y), command))

    def hit(self, entries, event):
        return next((value for rect, value in entries if rect.contains(event.position())), None)

    def mouseMoveEvent(self, event):
        self.setCursor(Qt.PointingHandCursor if self.hit(self.links, event) else Qt.ArrowCursor)
        self.window().tip(self.hit(self.tips, event), event)

    def leaveEvent(self, event):
        self.window().tip(None)

    def mousePressEvent(self, event):
        command = self.hit(self.links, event)
        if command and event.button() == Qt.LeftButton:
            command()
        else:
            super().mousePressEvent(event)


def motion(owner, setter):
    anim = QVariantAnimation(owner)
    anim.setDuration(220)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.valueChanged.connect(setter)
    return anim


def play(anim, start, end):
    anim.stop()
    anim.blockSignals(True)
    anim.setStartValue(start)
    anim.setEndValue(end)
    anim.setCurrentTime(0)
    anim.blockSignals(False)
    anim.start()


class Switch(QPushButton):
    def __init__(self, name):
        super().__init__(name)
        self.setCheckable(True)
        self.setObjectName("switch")
        self.setCursor(Qt.PointingHandCursor)
        self.position = 0.
        self.slide = motion(self, self.shift)
        self.toggled.connect(self.toggle_position)

    def toggle_position(self, on):
        if ui.smooth:
            play(self.slide, self.position, float(on))
        else:
            self.slide.stop()
            self.shift(float(on))

    def shift(self, value):
        self.position = value
        self.update()

    def bold_font(self):
        font = QFont(self.font())
        font.setBold(True)
        return font

    def sizeHint(self):
        # measured bold so the label never clips when it turns on
        width = QFontMetrics(self.bold_font()).horizontalAdvance(self.text())
        return QSize(54 + width + 10, 34)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if self.underMouse():
            # highlight sized to the switch + its label, not the whole grid cell
            width = min(self.width(), self.sizeHint().width())
            p.setBrush(QColor(ui.blend(ui.BACKGROUND, ui.FAINT, 0.35)))
            p.drawRoundedRect(QRectF(0, 0, width, self.height()), 8, 8)
        y = self.height() // 2
        p.setBrush(QColor(ui.blend(ui.MUTED, ui.ACCENT, self.position)))
        p.drawRoundedRect(9, y-9, 34, 18, 9, 9)
        p.setBrush(QColor(ui.CARD))
        p.drawEllipse(QPointF(18+16*self.position, y), 7, 7)
        p.setFont(self.bold_font() if self.position > 0.5 else self.font())
        p.setPen(QColor(ui.blend(ui.TEXT, ui.ACCENT, self.position)))
        p.drawText(self.rect().adjusted(54, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())

    def enterEvent(self, event):
        self.update()

    def leaveEvent(self, event):
        self.update()


def fade_out(widget):
    if not ui.smooth:
        widget.hide()
        widget.deleteLater()
        return
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    effect.setOpacity(1.)
    widget.fade = motion(widget, effect.setOpacity)
    widget.fade.finished.connect(widget.deleteLater)
    play(widget.fade, 1., 0.)


class Reveal(QWidget):
    def __init__(self, parent):
        super().__init__()
        parent.addWidget(self)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.motion = motion(self, self.set_height)
        self.setFixedHeight(0)
        self.content = None
        self.open = False
        self.least = None      # widget whose height the content should at least match
        self.drawer = True     # False: content stays pinned to the top

    def change(self, content, visible=True, fade=True):
        fade = fade and ui.smooth
        start = self.height()
        self.motion.stop()
        old = self.content
        self.open = visible
        self.content = content
        if old is not content:
            content.setParent(self)
            content.ensurePolished()
            content.resize(self.width(), 1)
            content.show()
            self.fit()
            if old and not fade:
                old.hide()
                old.deleteLater()
            elif old:
                old.raise_()
                old.setAttribute(Qt.WA_TransparentForMouseEvents)
                fade_out(old)
        end = content.height() if visible else 0
        if fade and start != end:
            play(self.motion, start, end)
        else:
            self.set_height(end)

    def set_height(self, height):
        # content hangs from the bottom edge, so it slides out from behind the card above
        self.setFixedHeight(int(height))
        # settle every layout up to the page now, so sections below move in the
        # same frame instead of being painted over for a frame; one round per level,
        # or a parent that hasn't resized yet squashes the rows or pushes them down
        depth = 1
        parent = self.parentWidget()
        while parent and not isinstance(parent, QAbstractScrollArea):
            depth += 1
            parent = parent.parentWidget()
        for _ in range(depth):
            QCoreApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        for child in self.children():
            if isinstance(child, QWidget):
                child.move(0, int(height) - child.height() if self.drawer else 0)
        # repaint the whole visible page so no stale copied pixels survive the move
        parent = self.parentWidget()
        while parent and not isinstance(parent, QAbstractScrollArea):
            parent = parent.parentWidget()
        if parent:
            parent.viewport().update()

    def fit(self):
        child = self.content
        for group in getattr(child, "groups", ()):
            group.setDirection(group.Direction.TopToBottom if self.width() < 860 else group.Direction.LeftToRight)
        child.resize(self.width(), child.height())
        widgets = child.findChildren(QWidget)
        for widget in [child] + widgets:
            if widget.layout():
                widget.layout().activate()
        for grid in widgets:
            if hasattr(grid, "measure_tiles"):
                grid.measure_tiles(grid.width())
        for widget in reversed([child] + widgets):
            if widget.layout():
                widget.layout().invalidate()
                widget.layout().activate()
        least = 0
        if self.least is not None:
            self.least.ensurePolished()
            least = self.least.layout().totalSizeHint().height() if self.least.layout() else self.least.sizeHint().height()
        # wrapped text: the height at this width, not at Qt's guessed width
        height = child.sizeHint().height()
        if child.layout() and child.layout().hasHeightForWidth():
            height = child.layout().totalHeightForWidth(self.width())
        child.resize(self.width(), max(least, height))

    def resizeEvent(self, event):
        if self.content and event.oldSize().width() != self.width():
            self.motion.stop()
            self.fit()
            self.set_height(self.content.height() if self.open else 0)

