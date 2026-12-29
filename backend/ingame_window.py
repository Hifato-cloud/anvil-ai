"""The small window over the game: press the key on an item, see if it is better for you and what it costs.

It has no keyboard or mouse hook, so it cannot slow the game down. The key is only claimed while Path of
Exile 2 is in front. One press copies one item (the game's own Ctrl+C) and nothing else is ever pressed.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import queue
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
from ctypes import wintypes

user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
user32.GetClipboardData.restype = ctypes.c_void_p
user32.OpenClipboard.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [ctypes.c_void_p], ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
user32.GetParent.argtypes, user32.GetParent.restype = [ctypes.c_void_p], ctypes.c_void_p
user32.GetWindowLongPtrW.argtypes, user32.GetWindowLongPtrW.restype = [ctypes.c_void_p, ctypes.c_int], ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
user32.MonitorFromPoint.argtypes, user32.MonitorFromPoint.restype = [wintypes.POINT, wintypes.DWORD], ctypes.c_void_p
user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

GAME = "Path of Exile 2"
KEYS = {"Ctrl+D": (2, 0x44), "Ctrl+Z": (2, 0x5A), "F4": (0, 0x73), "F7": (0, 0x76)}
PRICE = "#ffd75e"  # brighter than the rest, so the price is the first thing seen
BG, PANE, LINE, GOLD, TEXT, DIM, GOOD, BAD, HOT = "#0d0b09", "#1a1510", "#5a4526", "#d3a55c", "#e6dccb", "#a39782", "#8fc67a", "#e08468", "#f07a2c"
NAMES = {"unique": "#e08a4a", "rare": "#ecdf7c", "magic": "#9da0ff", "currency": "#d8c9a0", "gem": "#4fc0b4"}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def press(*keys: tuple[int, bool]) -> None:
    rows = (INPUT * len(keys))()
    for row, (vk, up) in zip(rows, keys):
        row.type = 1
        row.u.ki = KEYBDINPUT(vk, user32.MapVirtualKeyW(vk, 0), 2 if up else 0, 0, 0)
    user32.SendInput(len(keys), rows, ctypes.sizeof(INPUT))


def held(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def front() -> str:
    text = ctypes.create_unicode_buffer(200)
    user32.GetWindowTextW(user32.GetForegroundWindow(), text, 200)
    return text.value


def clipboard() -> str:
    for _ in range(5):
        if user32.OpenClipboard(None):
            try:
                handle = user32.GetClipboardData(13)
                place = kernel32.GlobalLock(handle) if handle else None
                if not place:
                    return ""
                try:
                    return ctypes.wstring_at(place)
                finally:
                    kernel32.GlobalUnlock(handle)
            finally:
                user32.CloseClipboard()
        time.sleep(0.004)
    return ""


def copy_item(vk: int) -> str:
    """Press the game's own Ctrl+C once and wait up to half a second for the item."""
    before, had_ctrl = user32.GetClipboardSequenceNumber(), held(0x11)
    keys = [(vk, True)] + ([] if had_ctrl else [(0x11, False)]) + [(0x43, False), (0x43, True)] + ([] if had_ctrl else [(0x11, True)])
    press(*keys)
    end = time.perf_counter() + 0.5
    while time.perf_counter() < end:
        if user32.GetClipboardSequenceNumber() != before:
            text = clipboard()
            if text:
                return text
        time.sleep(0.005)
    return ""


class Window:
    def __init__(self, port: int, key: str) -> None:
        self.base, self.port, self.key = f"http://127.0.0.1:{port}/api/anvil/ingame/", port, key
        self.jobs: queue.Queue = queue.Queue()
        self.turn, self.shown_at, self.data, self.url, self.ticks = 0, 0.0, {}, "", []
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except OSError:
            pass
        self.root = tk.Tk()
        self.root.withdraw()
        self.scale = self.root.winfo_fpixels("1i") / 96
        self.win = tk.Toplevel(self.root, bg=GOLD)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.update_idletasks()
        handle = user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
        style = user32.GetWindowLongPtrW(handle, -20)
        user32.SetWindowLongPtrW(handle, -20, style | 0x08000000 | 0x80)  # never takes the keyboard from the game
        self.body = tk.Frame(self.win, bg=BG)
        self.body.pack(padx=2, pady=2, fill="both", expand=True)
        self.used, self.note = "", ""

    # ---- talking to the app
    def ask(self, path: str, data: dict | None = None, wait: float = 40) -> dict:
        req = urllib.request.Request(self.base + path, headers={"Content-Type": "application/json"},
                                     data=None if data is None else json.dumps(data).encode())
        try:
            with urllib.request.urlopen(req, timeout=wait) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as exc:
            try:
                return {"error": "refused", "message": json.load(exc)["detail"]}
            except (ValueError, KeyError):
                return {"error": "refused", "message": "Something went wrong. Try again."}
        except OSError:
            return {"error": "stopped", "message": "Anvil AI is closed. Open it again."}

    def later(self, work, then) -> None:
        turn = self.turn

        def go() -> None:
            result = work()
            self.jobs.put(lambda: then(result) if turn == self.turn else None)
        threading.Thread(target=go, daemon=True).start()

    # ---- the key: claimed only while the game is in front
    def listen(self) -> None:
        msg, owned = wintypes.MSG(), 0
        while True:
            game = front() == GAME
            if game and not owned:
                for name in [self.key, *(k for k in KEYS if k != self.key)]:
                    mods, vk = KEYS[name]
                    if user32.RegisterHotKey(None, 1, mods | 0x4000, vk):
                        owned, self.used = vk, name
                        self.note = "" if name == self.key else f"Another app already uses {self.key}, so press {name}."
                        break
            elif not game and owned:
                user32.UnregisterHotKey(None, 1)
                owned = 0
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == 0x0312:
                    text = copy_item(owned)
                    self.jobs.put(lambda t=text: self.open(t))
            time.sleep(0.015 if owned else 0.25)

    def report(self) -> None:
        silent = 0
        while True:
            said = self.ask("hello", {"key": self.used, "note": self.note}, 5)
            silent = silent + 1 if said.get("error") == "stopped" else 0
            if silent >= 3 or said.get("on") is False:
                self.jobs.put(self.root.destroy)
                return
            time.sleep(5)

    # ---- drawing
    def px(self, n: float) -> int:
        return round(n * self.scale)

    def label(self, parent, text, colour=TEXT, size=10, bold=False, family="Segoe UI", **more) -> tk.Label:
        return tk.Label(parent, text=text, fg=colour, bg=more.pop("bg", parent["bg"]), font=(family, size, "bold" if bold else "normal"), bd=0, **more)

    def button(self, parent, text, do, main=False) -> tk.Label:
        face, ink = (GOLD, "#1a1208") if main else ("#2b2013", TEXT)
        made = self.label(parent, text, ink, 10, main, bg=face, padx=self.px(10), pady=self.px(4), cursor="hand2")
        made.bind("<Button-1>", lambda _e: do())
        return made

    def open(self, text: str) -> None:
        self.turn += 1
        self.started = time.perf_counter()
        for child in self.body.winfo_children():
            child.destroy()
        self.data, self.url, self.ticks = {}, "", []
        self.shown_at = time.time()
        if not text:
            self.head("No item there", "", "")
            self.say(self.body, "Point at an item, then press the key.", DIM)
            self.place()
            return
        rows = [x.strip() for x in text.replace("\r", "").split("\n")]
        rarity = next((x.split(":", 1)[1].strip().lower() for x in rows if x.startswith("Rarity:")), "")
        at = next((i for i, x in enumerate(rows) if x.startswith("Rarity:")), 0)
        self.head(rows[at + 1] if len(rows) > at + 1 else "Item", rows[at + 2] if len(rows) > at + 2 and not rows[at + 2].startswith("---") else "", rarity)
        self.wait = self.say(self.body, "Testing it on your build...", DIM)
        self.place()
        self.later(lambda: self.ask("read", {"text": text}), self.fill)

    def head(self, name: str, base: str, rarity: str) -> None:
        bar = tk.Frame(self.body, bg=PANE)
        bar.pack(fill="x")
        close = self.label(bar, "\u2715", DIM, 12, padx=self.px(12), cursor="hand2")
        close.pack(side="right")
        close.bind("<Button-1>", lambda _e: self.hide())
        self.label(bar, name, NAMES.get(rarity, TEXT), 13, True, "Palatino Linotype", anchor="w").pack(anchor="w", padx=self.px(12), pady=(self.px(8), 0))
        self.label(bar, base or " ", DIM, 9, anchor="w").pack(anchor="w", padx=self.px(12), pady=(0, self.px(6)))
        tk.Frame(self.body, bg=LINE, height=1).pack(fill="x")

    def say(self, parent, text, colour=TEXT, size=10, bold=False) -> tk.Label:
        made = self.label(parent, text, colour, size, bold, justify="left", anchor="w", wraplength=self.px(370))
        made.pack(fill="x", padx=self.px(12), pady=(self.px(6), 0))
        return made

    def fill(self, d: dict) -> None:
        self.wait.destroy()
        if d.get("error"):
            self.say(self.body, d.get("message", "That could not be read."), BAD)
            self.place()
            return
        self.data = d
        # The price comes first, then the build, the stats to search by, and what is for sale.
        self.top_box = tk.Frame(self.body, bg=BG)
        self.top_box.pack(fill="x", pady=(0, self.px(4)))
        if d.get("tip"):
            self.say(self.body, d["tip"], DIM, 9)
        self.better(d)
        if d.get("rows") and d.get("rarity") != "unique":
            tk.Frame(self.body, bg=LINE, height=1).pack(fill="x", pady=(self.px(8), 0))
            self.stat_box = tk.Frame(self.body, bg=BG)
            self.stat_box.pack(fill="x", padx=self.px(12), pady=(self.px(6), 0))
            for row in d["rows"][:12]:
                self.tick(self.stat_box, row)
            if d.get("adds"):
                self.add_box = tk.Frame(self.body, bg=BG)
                self.add_box.pack(fill="x", padx=self.px(12), pady=(self.px(4), 0))
                self.adding(False)
        self.price_box = tk.Frame(self.body, bg=BG)
        self.price_box.pack(fill="x", pady=(0, self.px(10)))
        if d.get("spec") and d.get("prices_on"):
            self.search()
        else:
            self.headline(None)
        self.place()

    def better(self, d: dict) -> None:
        v = d.get("verdict")
        if not v:
            if d.get("rows") and d.get("rarity") in ("rare", "magic", "unique"):
                self.say(self.body, "Check your build in Anvil AI once. Then this says if the item is better for you.", DIM, 9)
            return
        word = v["word"]
        self.say(self.body, word + (" for your build" if word in ("Better", "Worse") else ""), GOOD if word == "Better" else BAD if word == "Worse" else TEXT, 11, True)
        if "dps" in v:
            line = tk.Frame(self.body, bg=BG)
            line.pack(fill="x", padx=self.px(12))
            for name, key in (("DPS", "dps"), ("EHP", "ehp")):
                self.label(line, f"{v[key]:+g}% {name}", GOOD if v[key] > 0 else BAD if v[key] < 0 else DIM, 10, True).pack(side="left", padx=(0, self.px(14)))
            self.label(line, f"instead of {v['replaces']}", DIM, 9).pack(side="left")
            if v.get("loses"):
                self.say(self.body, "You lose: " + ", ".join(v["loses"]), BAD, 9)

    def headline(self, d: dict | None, waiting: bool = False) -> None:
        """The price, big, at the top."""
        for child in self.top_box.winfo_children():
            child.destroy()
        usual, worth = (d or {}).get("usual"), self.data.get("worth")
        if usual:
            self.say(self.top_box, "Sells from" if usual["floor"] else "Sells for about", TEXT, 10)
            self.say(self.top_box, usual["words"], PRICE, 24, True)
            if usual["floor"] and self.ticks:
                text = "Too many like it to be sure, so this is the lowest price. Tick or add stats for a closer one."
            elif usual["few"]:
                text = f"Only {usual['count']} for sale, so this is a rough guess."
            elif usual["from"] == usual["to"]:
                text = "What most of the cheapest ones ask."
            else:
                text = f"Most of the cheapest ones ask {usual['from']} to {usual['to']}. That is what sellers ask, not what was paid."
            self.say(self.top_box, text, DIM, 9)
            if usual.get("bait"):
                self.say(self.top_box, "The cheapest one is far below the rest. It may be a fake price.", HOT, 9)
            if worth:
                self.say(self.top_box, f"poe.ninja says {worth['words']}", DIM, 9)
        elif worth:
            self.say(self.top_box, "Sells for about", TEXT, 10)
            self.say(self.top_box, worth["words"], PRICE, 24, True)
            self.say(self.top_box, "From poe.ninja. Rolls can change it." if self.data.get("rarity") == "unique" else "From poe.ninja, for one.", DIM, 9)
        elif waiting:
            self.say(self.top_box, "Finding the price...", GOLD, 14)
        elif not self.data.get("spec"):
            self.say(self.top_box, "Anvil AI can't look up a price for this kind of item yet.", HOT, 10)
        elif not self.data.get("prices_on"):
            self.say(self.top_box, "Live prices are off. Turn them on in Anvil AI, under In game.", HOT, 11, True)
        else:
            self.say(self.top_box, "No price found", GOLD, 14)

    def tick(self, box, row) -> None:
        line = tk.Frame(box, bg=BG)
        line.pack(fill="x", pady=self.px(1))
        state = {"on": row["on"], "min": row["min"], "row": row}
        mark = self.label(line, "", GOLD, 11, True, width=2, cursor="hand2")
        words = self.label(line, row["text"], TEXT, 9, justify="left", anchor="w", wraplength=self.px(205), cursor="hand2")
        number = tk.Frame(line, bg="#17120d")
        least = self.label(number, "", TEXT, 9, width=5)

        def show() -> None:
            mark.config(text="\u25a0" if state["on"] else "\u25a1", fg=HOT if state["on"] else DIM)
            words.config(fg=TEXT if state["on"] else DIM)
            least.config(text="" if state["min"] is None else f"{state['min']:g}+")

        def flip(_e=None) -> None:
            state["on"] = not state["on"]
            show()

        def turn(way: int) -> None:
            state["min"] = max(0, state["min"] + way * max(1, round(abs(state["min"]) * 0.05)))
            state["on"] = True
            show()
        mark.pack(side="left")
        words.pack(side="left", fill="x", expand=True)
        if state["min"] is not None:
            number.pack(side="right", padx=(self.px(6), 0))
            for text, way in (("\u2212", -1), (None, 0), ("+", 1)):
                if text is None:
                    least.pack(side="left")
                    continue
                step = self.label(number, text, GOLD, 11, True, width=2, cursor="hand2")
                step.pack(side="left")
                step.bind("<Button-1>", lambda _e, w=way: turn(w))
            for part in (number, *number.winfo_children()):
                part.bind("<MouseWheel>", lambda e: turn(1 if e.delta > 0 else -1))
        self.label(line, row.get("tier") or "", DIM, 8, width=3).pack(side="right")
        for part in (mark, words):
            part.bind("<Button-1>", flip)
        state["show"] = show
        show()
        self.ticks.append(state)

    def adding(self, is_open: bool) -> None:
        for child in self.add_box.winfo_children():
            child.destroy()
        used = {t["row"]["text"] for t in self.ticks}
        left = [r for r in self.data["adds"] if r["text"] not in used]
        if not left:
            self.add_box.pack_forget()
            return
        self.button(self.add_box, "Close" if is_open else "+ Add a stat", lambda: (self.adding(not is_open), self.place())).pack(anchor="w")
        if is_open:
            for row in left:
                made = self.label(self.add_box, "+  " + row["text"], TEXT, 10, anchor="w", padx=self.px(8), pady=self.px(3), cursor="hand2")
                made.pack(fill="x")
                made.bind("<Button-1>", lambda _e, r=row: self.add(r))

    def add(self, row: dict) -> None:
        for t in self.ticks if row.get("instead") else []:
            if row["instead"] in t["row"]["text"] and ("Chaos" in t["row"]["text"]) == ("Chaos" in row["instead"]):
                t["on"] = False
                t["show"]()
        self.tick(self.stat_box, {**row, "on": True})
        self.adding(False)
        self.place()

    def search(self) -> None:
        for child in self.price_box.winfo_children():
            child.destroy()
        self.headline(None, waiting=True)
        rows = [{"text": t["row"].get("search") or t["row"]["text"], "key": t["row"].get("key", ""), "min": t["min"]} for t in self.ticks if t["on"]]
        self.asked = getattr(self, "asked", 0) + 1
        mine = self.asked
        self.later(lambda: self.ask("price", {"spec": self.data["spec"], "rows": rows}), lambda d: self.prices(d) if mine == self.asked else None)

    def prices(self, d: dict) -> None:
        box = self.price_box
        for child in box.winfo_children():
            child.destroy()
        self.url = d.get("url") or ""
        pause = d.get("retry_after_seconds")
        soon = d.get("error") and isinstance(pause, (int, float)) and pause <= 20
        self.headline(d, waiting=bool(soon))
        tk.Frame(box, bg=LINE, height=1).pack(fill="x", pady=(self.px(8), 0))
        if soon:
            turn, mine = self.turn, self.asked
            self.say(box, f"The trade site needs a short pause. Trying again in {round(pause) + 1} seconds.", HOT, 10)
            self.root.after(int(pause * 1000) + 1000, lambda: self.search() if turn == self.turn and mine == self.asked and self.win.winfo_viewable() else None)
        elif d.get("error"):
            self.say(box, d.get("message", "No price could be read."), BAD, 9)
        elif not d.get("cheapest"):
            self.say(box, "Nothing like it is for sale. Untick a line or lower a number, then search again.", TEXT, 10)
        else:
            self.say(box, f"{'Lots' if d['total'] >= 10000 else format(d['total'], ',')} for sale{', instant buyout' if d.get('instant') else ''}. Cheapest first:", DIM, 9)
            table = tk.Frame(box, bg=BG)
            table.pack(fill="x", padx=self.px(12), pady=(self.px(2), 0))
            for i, share in enumerate((5, 2, 2)):
                table.columnconfigure(i, weight=share, uniform="c")
            for i, name in enumerate(("Price", "Item level", "Listed")):
                self.label(table, name, DIM, 9, anchor="w").grid(row=0, column=i, sticky="we")
            for i, row in enumerate(d["cheapest"], 1):
                shade = PANE if i % 2 else BG
                for k, text in enumerate((row["price"], str(row.get("ilvl") or ""), ago(row.get("listed")))):
                    self.label(table, text, PRICE if not k else DIM, 10, bg=shade, anchor="w", pady=self.px(1)).grid(row=i, column=k, sticky="we")
        buttons = tk.Frame(box, bg=BG)
        buttons.pack(fill="x", padx=self.px(12), pady=(self.px(10), 0))
        if self.ticks:
            self.button(buttons, "Search again", self.search, True).pack(side="left", padx=(0, self.px(8)))
        if self.url:
            self.button(buttons, "Open on trade", lambda: self.later(lambda: self.ask("open", {"url": self.url}), lambda _r: None)).pack(side="left")
        self.place()

    # ---- where it sits: beside the mouse, on the same screen
    def place(self) -> None:
        self.win.update_idletasks()
        wide, high = self.px(400), self.body.winfo_reqheight() + 4
        if not self.win.winfo_viewable():
            spot = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(spot))
            info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
            user32.GetMonitorInfoW(user32.MonitorFromPoint(spot, 2), ctypes.byref(info))
            self.screen, gap = info.rcMonitor, self.px(260)
            left = spot.x - gap - wide if spot.x > (self.screen.left + self.screen.right) / 2 else spot.x + gap
            self.at = [max(self.screen.left, min(self.screen.right - wide, left)), spot.y - self.px(120)]
        top = max(self.screen.top + 8, min(self.screen.bottom - high - 8, self.at[1]))
        self.win.geometry(f"{wide}x{high}+{self.at[0]}+{top}")
        if not self.win.winfo_viewable():
            self.win.deiconify()
            self.win.attributes("-topmost", True)

    def hide(self) -> None:
        self.turn += 1
        self.win.withdraw()

    def loop(self) -> None:
        try:
            while True:
                self.jobs.get_nowait()()
        except queue.Empty:
            pass
        if self.win.winfo_viewable():
            if held(0x1B) or front() not in (GAME, "") and not self.stay:
                self.hide()
            elif held(0x01) and time.time() - self.shown_at > 0.3:
                x, y = self.root.winfo_pointerxy()
                if not (self.win.winfo_x() <= x <= self.win.winfo_x() + self.win.winfo_width() and self.win.winfo_y() <= y <= self.win.winfo_y() + self.win.winfo_height()):
                    self.hide()
        self.root.after(20 if self.win.winfo_viewable() else 40, self.loop)

    stay = False

    def run(self) -> None:
        threading.Thread(target=self.listen, daemon=True).start()
        threading.Thread(target=self.report, daemon=True).start()
        self.loop()
        self.root.mainloop()


def ago(when: str | None) -> str:
    try:
        from datetime import datetime, timezone
        s = (datetime.now(timezone.utc) - datetime.fromisoformat((when or "").replace("Z", "+00:00"))).total_seconds()
    except ValueError:
        return ""
    return f"{int(s // 60)} min" if s < 3600 else f"{int(s // 3600)} h" if s < 172800 else f"{int(s // 86400)} days"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    first = Window(args.port, "Ctrl+D")
    state = first.ask("state", wait=10)
    if state.get("key") in KEYS:
        first.key = state["key"]
    first.run()
