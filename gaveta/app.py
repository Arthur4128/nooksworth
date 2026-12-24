"""The floating "A" button and Dona Gaveta herself. Standard library only."""
from __future__ import annotations

import argparse
import ctypes
import json
import locale
import os
import queue
import sys
import threading
import tkinter as tk
from collections import Counter
from pathlib import Path

from .core import FOLDER_NAMES, Journal, make_plan
from .drawers import DrawerWindow

HOME = Path.home() / ".dona-gaveta"
SEE_THROUGH = "#010203"
WOOD, WOOD_DARK, CREAM, BRASS, INK, CORAL = (
    "#2f8f83", "#1f655d", "#fff4dc", "#f2b134", "#20302e", "#ef6f5e")
AUTO_EVERY_MS = 60_000

TEXT = {
    "pt": {
        "hello": "Oi! Eu sou a Dona Gaveta.\nEstou olhando seus Downloads…",
        "plan": "Achei {n} arquivos soltos:\n{detail}\nPosso guardar?",
        "clean": "Está tudo arrumadinho!\nNão tem nada solto.",
        "working": "Guardando nas gavetas…",
        "done": "Prontinho! Guardei {n}.\nSe não gostar, é só desfazer.",
        "undoing": "Colocando de volta…",
        "undone": "Coloquei {n} de volta no lugar.",
        "nothing": "Não tem nada para desfazer.",
        "failed": "\n{n} não deu para mover (pode estar aberto).",
        "error": "Não consegui abrir a pasta:\n{folder}",
        "tidy": "Arrumar", "undo": "Desfazer", "auto_on": "Automático: ligado",
        "auto_off": "Automático: desligado", "quit": "Sair",
        "auto_hint": "Combinado! Vou guardando\no que chegar, sozinha.",
        "auto_bye": "Certo, só arrumo\nquando você pedir.",
        "more": "e mais {n}", "drawers": "Abrir mais gavetas",
    },
    "en": {
        "hello": "Hi! I'm Dona Gaveta.\nLooking at your Downloads…",
        "plan": "I found {n} loose files:\n{detail}\nShall I put them away?",
        "clean": "Everything is tidy!\nNothing is lying around.",
        "working": "Filling the drawers…",
        "done": "All done! I put away {n}.\nDon't like it? Just undo.",
        "undoing": "Putting things back…",
        "undone": "I put {n} back in place.",
        "nothing": "There is nothing to undo.",
        "failed": "\n{n} could not be moved (maybe open).",
        "error": "I could not open this folder:\n{folder}",
        "tidy": "Tidy up", "undo": "Undo", "auto_on": "Automatic: on",
        "auto_off": "Automatic: off", "quit": "Quit",
        "auto_hint": "Deal! I'll put away\nnew files by myself.",
        "auto_bye": "Okay, I'll only tidy\nwhen you ask.",
        "more": "and {n} more", "drawers": "Open more drawers",
    },
}


def system_language() -> str:
    if sys.platform == "win32":
        code = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "pt" if code & 0x3FF == 0x16 else "en"
    return "pt" if (locale.getlocale()[0] or "").lower().startswith("pt") else "en"


def downloads_folder() -> Path:
    """The real Downloads folder, even if the person moved it to another drive."""
    if sys.platform == "win32":
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                value, _ = winreg.QueryValueEx(handle, "{374DE290-123F-4565-9164-39C4925E467B}")
            return Path(os.path.expandvars(value))
        except OSError:
            pass
    return Path.home() / "Downloads"


class Settings:
    def __init__(self, path: Path):
        self.path = path
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.data = loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            self.data = {}

    def set(self, key, value):
        self.data[key] = value
        try:
            self.path.write_text(json.dumps(self.data), encoding="utf-8")
        except OSError:
            pass  # losing a preference must never stop the program


class App:
    BUTTON = 60
    WIDTH, HEIGHT = 330, 474

    def __init__(self, folder: Path, language: str, home: Path = HOME):
        home.mkdir(parents=True, exist_ok=True)
        self.folder, self.language, self.text = folder, language, TEXT[language]
        self.journal = Journal(home / "journal")
        self.settings = Settings(home / "settings.json")
        self.auto = self.settings.data.get("auto") is True
        self.results: queue.Queue = queue.Queue()
        self.busy = False
        self.home, self.drawers = home, None
        self.plan = []
        self.frame = 0
        self.message = ""

        self.root = tk.Tk()
        self.root.title("Dona Gaveta")
        # Windows display zoom: fonts already follow it, so the drawing must too.
        self.zoom = max(1.0, self.root.winfo_fpixels("1i") / 96)
        self.BUTTON, self.WIDTH, self.HEIGHT = (
            round(n * self.zoom) for n in (App.BUTTON, App.WIDTH, App.HEIGHT))
        self._make_floating(self.root)
        self._build_button()
        self._build_panel()
        self.root.after(100, self._collect_results)
        self.root.after(AUTO_EVERY_MS, self._auto_tick)

    # ---------- windows ----------
    def _make_floating(self, window):
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.configure(bg=SEE_THROUGH)
        if sys.platform == "win32":
            window.attributes("-transparentcolor", SEE_THROUGH)

    def _build_button(self):
        size, edge = self.BUTTON, round(3 * self.zoom)
        width, height = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x, y = self.settings.data.get("x"), self.settings.data.get("y")
        if not isinstance(x, int) or not isinstance(y, int):
            x, y = width - size - 24, height - size - 80
        x, y = max(0, min(x, width - size)), max(0, min(y, height - size))
        self.root.geometry(f"{size}x{size}+{x}+{y}")
        canvas = tk.Canvas(self.root, width=size, height=size, bg=SEE_THROUGH,
                           highlightthickness=0, cursor="hand2")
        canvas.pack()
        self.ring = canvas.create_oval(edge, edge, size - edge, size - edge, fill=WOOD,
                                       width=round(4 * self.zoom))
        canvas.create_text(size / 2, size / 2, text="A", fill=CREAM,
                           font=("Segoe UI", 24, "bold"))
        self.button = canvas
        self._paint_ring()
        canvas.bind("<ButtonPress-1>", self._press)
        canvas.bind("<B1-Motion>", self._drag)
        canvas.bind("<ButtonRelease-1>", self._release)

    def _paint_ring(self):
        self.button.itemconfigure(self.ring, outline=BRASS if self.auto else WOOD_DARK)

    def _press(self, event):
        self.grab = (event.x, event.y)
        self.dragged = False

    def _drag(self, event):
        if abs(event.x - self.grab[0]) + abs(event.y - self.grab[1]) > 5:
            self.dragged = True
        if self.dragged:
            self.root.geometry(
                f"+{event.x_root - self.grab[0]}+{event.y_root - self.grab[1]}")
            self._place_panel()

    def _release(self, _event):
        if self.dragged:
            self.settings.set("x", self.root.winfo_x())
            self.settings.set("y", self.root.winfo_y())
        else:
            self.toggle_panel()

    def _build_panel(self):
        self.panel = tk.Toplevel(self.root)
        self.panel.withdraw()
        self._make_floating(self.panel)
        self.canvas = tk.Canvas(self.panel, width=self.WIDTH, height=self.HEIGHT,
                                bg=SEE_THROUGH, highlightthickness=0)
        self.canvas.pack()
        self.panel.bind("<Escape>", lambda _e: self.panel.withdraw())

    def _place_panel(self):
        x = self.root.winfo_x() + self.BUTTON - self.WIDTH
        y = self.root.winfo_y() - self.HEIGHT - 6
        if y < 0:
            y = self.root.winfo_y() + self.BUTTON + 6
        x = max(0, min(x, self.root.winfo_screenwidth() - self.WIDTH))
        y = max(0, min(y, self.root.winfo_screenheight() - self.HEIGHT))
        self.panel.geometry(f"+{x}+{y}")

    def toggle_panel(self):
        if self.panel.winfo_viewable():
            self.panel.withdraw()
            return
        self._place_panel()
        self.panel.deiconify()
        self.panel.focus_force()
        if not self.busy:
            self.look()
        self._animate()

    # ---------- drawing ----------
    def _rounded(self, x1, y1, x2, y2, r, **options):
        points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
                  x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.canvas.create_polygon(points, smooth=True, **options)

    def _animate(self):
        if not self.panel.winfo_viewable():
            return
        self.frame += 1
        self.draw()
        self.panel.after(120, self._animate)

    def draw(self):
        c, t = self.canvas, self.frame
        c.delete("all")
        # speech bubble
        c.create_polygon(150, 146, 180, 146, 165, 170, fill=CREAM)
        self._rounded(8, 8, 322, 150, 22, fill=CREAM, outline="")
        c.create_text(165, 79, text=self.message, fill=INK, width=290,
                      justify="center", font=("Segoe UI", 11))
        # body: a little chest of drawers
        bob = (0, 1, 2, 1)[t // 3 % 4]
        top = 178 + bob
        for x in (118, 200):
            c.create_oval(x - 9, 322, x + 21, 336, fill=WOOD_DARK, outline="")
        self._rounded(98, top, 232, 328, 22, fill=WOOD, outline=WOOD_DARK, width=3)
        # leaf sprig on top, eyes and smile
        c.create_line(165, top + 2, 165, top - 10, fill=WOOD_DARK, width=3)
        c.create_oval(165, top - 18, 183, top - 7, fill=CORAL, outline="")
        c.create_oval(147, top - 16, 165, top - 5, fill=BRASS, outline="")
        blink = t % 32 < 2
        for x in (143, 187):
            if blink:
                c.create_line(x - 7, top + 28, x + 7, top + 28, fill=CREAM, width=3)
            else:
                c.create_oval(x - 8, top + 18, x + 8, top + 38, fill=CREAM, outline="")
                look = 2 if self.busy and t % 8 < 4 else -1 if self.busy else 0
                c.create_oval(x - 4 + look, top + 25, x + 4 + look, top + 35,
                              fill=INK, outline="")
        c.create_arc(153, top + 28, 177, top + 48, start=200, extent=140,
                     style="arc", outline=CREAM, width=3)
        # drawers slide out while she works
        for index in range(2):
            out = 8 if self.busy and (t // 3 + index) % 2 else 0
            y = top + 62 + index * 40
            self._rounded(110 - out / 2, y + out / 2, 220 + out / 2, y + 32 + out / 2, 8,
                          fill=CREAM if out else "#3aa294", outline=WOOD_DARK, width=2)
            c.create_oval(159, y + 11 + out / 2, 171, y + 23 + out / 2,
                          fill=BRASS, outline="")
        # controls
        ready = bool(self.plan) and not self.busy
        undoable = not self.busy and self.journal_has_undo
        self._control(8, 344, 160, self.text["tidy"], self.tidy, ready, CORAL)
        self._control(170, 344, 322, self.text["undo"], self.undo, undoable, WOOD_DARK)
        self._control(8, 388, 232, self.text["auto_on" if self.auto else "auto_off"],
                      self.toggle_auto, True, "#a86f00" if self.auto else "#56706c")
        self._control(242, 388, 322, self.text["quit"], self.root.destroy,
                      not self.busy, "#56706c")
        self._control(8, 432, 322, self.text["drawers"], self.open_drawers, True, WOOD)
        self._apply_zoom()

    def _apply_zoom(self):
        if self.zoom == 1:
            return
        c = self.canvas
        c.scale("all", 0, 0, self.zoom, self.zoom)
        for item in c.find_all():
            width = float(c.itemcget(item, "width") or 0)
            if width:
                c.itemconfigure(item, width=round(width * self.zoom))

    def _control(self, x1, y, x2, label, command, enabled, colour):
        box = self._rounded(x1, y, x2, y + 36, 14, fill=colour if enabled else "#b9c4c1",
                            outline="")
        words = self.canvas.create_text((x1 + x2) / 2, y + 18, text=label, fill="white",
                                        font=("Segoe UI", 10, "bold"))
        if enabled:
            for item in (box, words):
                self.canvas.tag_bind(item, "<ButtonPress-1>", lambda _e: command())

    def open_drawers(self):
        if self.drawers is None:
            self.drawers = DrawerWindow(self.root, self.language, self.home, self.zoom)
        self.panel.withdraw()
        self.drawers.show()

    # ---------- work (always off the interface thread) ----------
    journal_has_undo = False

    def _run(self, kind, work):
        if self.busy:
            return
        self.busy = True

        def job():
            try:
                self.results.put((kind, work()))
            except Exception as problem:  # report it instead of hanging on "busy"
                self.results.put(("error", problem))

        # Not a daemon: closing the window must not cut a move in half.
        threading.Thread(target=job).start()

    def _collect_results(self):
        try:
            kind, value = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            self.journal_has_undo = self.journal.can_undo()
            getattr(self, "_after_" + kind)(value)
        self.root.after(100, self._collect_results)

    def look(self):
        self.message = self.text["hello"]
        self.plan = []
        self._run("look", lambda: make_plan(self.folder, self.language))

    def _after_look(self, plan):
        self.plan = plan
        if not plan:
            self.message = self.text["clean"]
            return
        counts = Counter(move.category for move in plan).most_common()
        parts = [f"{FOLDER_NAMES[self.language][name]}: {n}" for name, n in counts[:4]]
        rest = sum(n for _, n in counts[4:])
        if rest:
            parts.append(self.text["more"].format(n=rest))
        self.message = self.text["plan"].format(n=len(plan), detail="\n".join(
            "  ·  ".join(parts[i:i + 2]) for i in range(0, len(parts), 2)))

    def tidy(self):
        plan, self.plan = self.plan, []
        self.message = self.text["working"]
        self._run("tidy", lambda: self.journal.apply(plan))

    def _after_tidy(self, result):
        moved, failed = result
        self.message = self.text["done"].format(n=moved) + self._failures(failed)

    def undo(self):
        self.plan = []
        if self.auto:  # otherwise the next round would tidy the same files again
            self._set_auto(False)
        self.message = self.text["undoing"]
        self._run("undo", self.journal.undo_last)

    def _after_undo(self, result):
        restored, failed = result
        self.message = (self.text["undone"].format(n=restored) if restored or failed
                        else self.text["nothing"]) + self._failures(failed)

    def _failures(self, failed):
        return self.text["failed"].format(n=len(failed)) if failed else ""

    def _after_error(self, _problem):
        self.message = self.text["error"].format(folder=self.folder)

    def _set_auto(self, value):
        self.auto = value
        self.settings.set("auto", value)
        self._paint_ring()

    def toggle_auto(self):
        self._set_auto(not self.auto)
        if not self.busy:
            self.message = self.text["auto_hint" if self.auto else "auto_bye"]
        if self.auto:
            self._auto_round()

    def _auto_round(self):
        self.plan = [] if not self.busy else self.plan
        self._run("auto", lambda: self.journal.apply(make_plan(self.folder, self.language)))

    def _after_auto(self, result):
        moved, _ = result
        if moved:
            self.message = self.text["done"].format(n=moved)

    def _auto_tick(self):
        if self.auto:
            self._auto_round()
        self.root.after(AUTO_EVERY_MS, self._auto_tick)


def only_one_running():
    """A named Windows mutex: two copies would fight over the same files."""
    if sys.platform != "win32":
        return True
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    only_one_running.handle = kernel.CreateMutexW(None, False, "Local\\DonaGaveta")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def main():
    parser = argparse.ArgumentParser(prog="gaveta", description="Tidies loose files.")
    parser.add_argument("--folder", type=Path, help="folder to tidy (default: Downloads)")
    parser.add_argument("--language", choices=sorted(TEXT), help="default: Windows language")
    options = parser.parse_args()
    if not only_one_running():
        return
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except OSError:
            pass
    App(options.folder or downloads_folder(), options.language or system_language()).root.mainloop()


if __name__ == "__main__":
    main()
