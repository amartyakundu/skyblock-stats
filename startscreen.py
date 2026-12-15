# Start screen shown while the app loads.
#
# It runs as its OWN PROCESS (a second little Python program). The app is busy
# building pages while it loads, and Python lets only one thread run Python code
# at a time (the GIL), so anything animated inside the app stutters or slows the
# loading down. A separate process has its own GIL: the ring spins at a steady
# 60 fps and the app loads at full speed. Works on Windows and Linux.
#
# The app talks to it through a pipe, one line per message:
#     status <text>     -> shown under the ring
#     move x y w h      -> app window moved / resized, follow it
#     close             -> slide away and exit

import ctypes
import importlib.util
import math
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk


APP_NAME = "Skyglass"                          # placeholder name, swap any time
APP_TAGLINE = "SkyBlock stats on your desktop"

BACKGROUND = "#16161c"
TITLE_COLOR = "#ffffff"
TAGLINE_COLOR = "#9a9a9a"
STATUS_COLOR = "#5c5c66"
RING_COLOR = (124, 77, 255)                    # same purple as the menu highlight

MIN_SECONDS = 1.5       # always shown this long: never flashes, and buys time to build the other pages
FRAME_MS = 33           # ~30 fps; 60 fps (16) made the app load ~2x slower (Windows repaint cost)
SUPERSAMPLE = 4         # ring drawn 4x bigger then shrunk: smooth edges
START_FLAG = "--start-screen"   # how the .exe (later) knows to be the start screen
WINDOWS = sys.platform == "win32"


def blend(color_a, color_b, amount):
    # mix two "#rrggbb" colours: amount 0 = a, 1 = b
    a = [int(color_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(color_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


def ease_out(t):
    # fast at first, gentle at the end (t goes 0 -> 1)
    t = min(max(t, 0), 1)
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = min(max(t, 0), 1)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def draw_ring(size, rotation, length, opacity):
    # One frame of the loading ring as a smooth (anti-aliased) picture.
    # rotation/length in degrees, opacity 0-1.
    big = size * SUPERSAMPLE
    thickness = max(2, round(size * 0.12)) * SUPERSAMPLE
    picture = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(picture)
    color = RING_COLOR + (round(255 * opacity),)

    inset = SUPERSAMPLE                    # small gap so the edge isn't cut off
    start, end = rotation, rotation + length
    draw.arc((inset, inset, big - inset, big - inset), start, end, fill=color, width=thickness)

    # round caps on both ends: Pillow draws the band INWARDS from the box edge,
    # so the caps go on the middle of the band, not on the edge
    radius = big / 2 - inset - thickness / 2
    middle = big / 2
    for angle in (start, end):
        x = middle + radius * math.cos(math.radians(angle))
        y = middle + radius * math.sin(math.radians(angle))
        r = thickness / 2
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color)

    return picture.resize((size, size), Image.LANCZOS)


# =============== the app's side: starts the process, sends messages ===============

class StartScreen:
    # Used by the app: is_ready(), set_status(text), move(window), close().

    def __init__(self, app_window, scale=1.0):
        self.ready = threading.Event()
        app_hwnd = ctypes.windll.user32.GetAncestor(app_window.winfo_id(), 2) if WINDOWS else 0
        x, y, width, height = self.get_area(app_window)

        if getattr(sys, "frozen", False):
            command = [sys.executable, START_FLAG]            # the .exe runs itself
        else:
            command = [sys.executable, os.path.abspath(__file__)]
        command += [str(app_hwnd), str(x), str(y), str(width), str(height), str(scale)]

        try:
            self.process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                encoding="utf-8", bufsize=1, creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
        except OSError:
            self.process = None
            self.ready.set()               # no start screen: the app just shows straight away
            return
        threading.Thread(target=self.wait_for_ready, daemon=True).start()

    def wait_for_ready(self):
        # the start screen prints "ready" once it's on screen
        for line in self.process.stdout:
            if line.strip() == "ready":
                break
        self.ready.set()                   # also set if it crashed (stdout closed)

    @staticmethod
    def get_area(app_window):
        # the inside of the app window, in screen pixels
        return (app_window.winfo_rootx(), app_window.winfo_rooty(),
                app_window.winfo_width(), app_window.winfo_height())

    def send(self, line):
        if self.process is None:
            return
        try:
            self.process.stdin.write(line.replace("\n", " ") + "\n")
            self.process.stdin.flush()
        except OSError:
            pass                           # start screen already gone: nothing to do

    def is_ready(self):
        return self.ready.is_set()

    def set_status(self, text):
        self.send(f"status {text}")

    def move(self, app_window):
        self.send("move " + " ".join(str(v) for v in self.get_area(app_window)))

    def close(self):
        self.send("close")
        if self.process is not None:
            try:
                self.process.stdin.close()   # it finishes its slide, then exits
            except OSError:
                pass


# =============== the start screen's side: its own little program ===============

def load_roboto():
    # CustomTkinter's font, so the text matches the app (loaded for this process only)
    if not WINDOWS:
        return          # Linux: CustomTkinter already put Roboto in ~/.fonts when the app started
    spec = importlib.util.find_spec("customtkinter")
    if spec is None or spec.origin is None:
        return
    folder = os.path.join(os.path.dirname(spec.origin), "assets", "fonts", "Roboto")
    for name in ("Roboto-Regular.ttf", "Roboto-Medium.ttf"):
        path = os.path.join(folder, name)
        if os.path.exists(path):
            ctypes.windll.gdi32.AddFontResourceExW(path, 0x10, 0)     # 0x10 = private


class StartScreenWindow:
    def __init__(self, app_hwnd, area, scale):
        self.app_hwnd = app_hwnd
        self.scale = scale
        self.messages = queue.Queue()
        threading.Thread(target=self.read_pipe, daemon=True).start()

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)   # no title bar, it's just a cover
        self.root.configure(bg=BACKGROUND)
        self.place_window(area)
        self.height = area[3]

        width, height = round(460 * scale), round(240 * scale)
        self.canvas = tk.Canvas(self.root, bg=BACKGROUND, highlightthickness=0, bd=0,
                                width=width, height=height)
        self.canvas.place(relx=0.5, rely=0.45, anchor="center")
        self.center = width / 2

        self.title_id = self.canvas.create_text(
            self.center, 70 * scale, text=APP_NAME, fill=BACKGROUND,
            font=("Roboto", -round(46 * scale), "bold"))
        self.tagline_id = self.canvas.create_text(
            self.center, 118 * scale, text=APP_TAGLINE, fill=BACKGROUND,
            font=("Roboto", -round(15 * scale)))
        self.ring_size = round(30 * scale)
        ring_top = 158 * scale
        self.ring_photo = None
        self.ring_id = self.canvas.create_image(self.center, ring_top + self.ring_size / 2)
        self.status_id = self.canvas.create_text(
            self.center, ring_top + self.ring_size + 20 * scale, text="Starting up...",
            fill=BACKGROUND, font=("Roboto", -round(12 * scale)))

        self.root.deiconify()
        # stay above the app window (but not above other programs)
        self.root.update_idletasks()
        if WINDOWS:
            hwnd = ctypes.windll.user32.GetAncestor(self.root.winfo_id(), 2)
            ctypes.windll.user32.SetWindowLongPtrW(hwnd, -8, app_hwnd)       # -8 = owner
        else:
            self.root.attributes("-topmost", True)     # no cross-program owners on Linux: just on top

        self.started = time.time()
        self.next_frame = self.started
        self.close_requested = False
        self.closing_since = None
        self.root.after(0, self.tick)
        self.root.after(0, lambda: print("ready", flush=True))   # app can fade in now

    def read_pipe(self):
        # runs on a helper thread: lines from the app -> queue
        for line in sys.stdin:
            self.messages.put(line.rstrip("\n"))
        self.messages.put("close")         # pipe closed: app done or gone

    def place_window(self, area):
        x, y, width, height = area
        self.root.geometry(f"{max(width, 1)}x{max(height, 1)}+{x}+{y}")

    def tick(self):
        # one animation frame
        try:
            # app closed while loading (Linux: the pipe closing says so instead)
            if WINDOWS and not ctypes.windll.user32.IsWindow(self.app_hwnd):
                self.root.destroy()            # app was closed while loading
                return
            self.read_messages()
            now = time.time()
            elapsed = now - self.started
            self.draw_intro(elapsed)

            if self.close_requested and self.closing_since is None and elapsed >= MIN_SECONDS:
                self.closing_since = now
                self.canvas.itemconfigure(self.status_id, text="Ready")
            if self.closing_since is not None and self.slide_away(now - self.closing_since):
                return

            # aim at a steady beat, minus the time this frame took to draw
            self.next_frame = max(self.next_frame + FRAME_MS / 1000, time.time())
            self.root.after(max(1, round((self.next_frame - time.time()) * 1000)), self.tick)
        except tk.TclError:
            pass                               # window already gone

    def read_messages(self):
        while True:
            try:
                line = self.messages.get_nowait()
            except queue.Empty:
                return
            kind, _, value = line.partition(" ")
            if self.closing_since is not None:
                continue
            if kind == "status":
                self.canvas.itemconfigure(self.status_id, text=value)
            elif kind == "move":
                area = [int(v) for v in value.split()]
                self.place_window(area)
                self.height = area[3]
            elif kind == "close":
                self.close_requested = True

    def draw_intro(self, elapsed):
        scale = self.scale
        # text fades in during the first second, then is left alone:
        # after that only the small ring repaints each frame (much cheaper for Windows)
        if elapsed < 1.0 + FRAME_MS / 1000:
            # name fades in and rises a little
            title = ease_out(elapsed / 0.6)
            self.canvas.itemconfigure(self.title_id, fill=blend(BACKGROUND, TITLE_COLOR, title))
            self.canvas.coords(self.title_id, self.center, (70 + 14 * (1 - title)) * scale)

            tagline = ease_out((elapsed - 0.25) / 0.6)
            self.canvas.itemconfigure(self.tagline_id, fill=blend(BACKGROUND, TAGLINE_COLOR, tagline))

        # ring: spins at a steady speed, its length gently grows and shrinks
        appear = ease_out((elapsed - 0.45) / 0.4)
        rotation = (elapsed * 300) % 360
        length = 170 + 90 * math.sin(elapsed * math.pi * 1.25)
        self.ring_photo = ImageTk.PhotoImage(
            draw_ring(self.ring_size, rotation, length, appear), master=self.root)
        self.canvas.itemconfigure(self.ring_id, image=self.ring_photo)
        if appear < 1:
            self.canvas.itemconfigure(self.status_id, fill=blend(BACKGROUND, STATUS_COLOR, appear))

    def slide_away(self, seconds):
        # the cover gets shorter from the bottom up, showing the app underneath
        progress = ease_in_out(seconds / 0.45)
        visible = round(self.height * (1 - progress))
        if visible <= 1:
            self.root.destroy()
            return True
        x, y = self.root.winfo_x(), self.root.winfo_y()
        self.root.geometry(f"{self.root.winfo_width()}x{visible}+{x}+{y}")
        # contents move up as far as the bottom edge did
        self.canvas.place_configure(rely=0, y=round(0.45 * self.height) - (self.height - visible))
        return False


def main(args):
    # args: app_hwnd x y width height scale
    app_hwnd = int(args[0])
    area = [int(v) for v in args[1:5]]
    scale = float(args[5])
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # same pixel sizes as the app
    except (OSError, AttributeError):
        pass
    load_roboto()
    # Windows' timer normally ticks every 15.6 ms (a 16 ms frame becomes 31 ms):
    # ask for 1 ms ticks while the start screen is up
    if WINDOWS:
        ctypes.windll.winmm.timeBeginPeriod(1)
    try:
        StartScreenWindow(app_hwnd, area, scale).root.mainloop()
    finally:
        if WINDOWS:
            ctypes.windll.winmm.timeEndPeriod(1)


if __name__ == "__main__":
    main(sys.argv[1:])
