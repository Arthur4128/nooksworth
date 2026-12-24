"""The window with the other drawers. The work itself lives in tools.py."""
from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from . import tools
from .core import Journal

WOOD, WOOD_DARK, CREAM, INK, CORAL = "#2f8f83", "#1f655d", "#fff4dc", "#20302e", "#ef6f5e"

TEXT = {
    "pt": {
        "title": "Nooksworth · mais gavetas", "ready": "Escolha uma ação acima.",
        "wait": "Só um instante…", "problem": "Não deu certo: {e}", "count": "{n} resultados.",
        "space": "Espaço", "space_info": "O que está ocupando mais espaço. Dois cliques mostram o arquivo.",
        "copies": "Cópias", "copies_info": "Arquivos idênticos com mais de 1 MB, em qualquer subpasta.",
        "locked": "Arquivo preso", "locked_info": "“O arquivo está em uso.” Por quem? Descubra aqui.",
        "ports": "Portas", "ports_info": "Qual programa está ocupando a porta 3000, 5432, 8080…",
        "startup": "Início", "startup_info": "O que abre junto com o Windows e o que entrou sem avisar.",
        "awake": "Acordado", "awake_info": "Impede o PC de dormir durante um download ou uma compilação.",
        "rename": "Renomear", "rename_info": "Renomeia muitos arquivos de uma vez, com prévia e desfazer.",
        "past": "Túnel do tempo", "past_info": "Guarda versões de uma pasta e recupera numa pasta nova.",
        "pick_folder": "Escolher pasta", "pick_file": "Escolher arquivo", "refresh": "Atualizar",
        "size": "Tamanho", "file": "Arquivo", "where": "Pasta", "program": "Programa",
        "number": "Processo", "port": "Porta", "address": "Endereço", "name": "Nome",
        "command": "O que abre", "new": "Novo?", "yes": "NOVO", "before": "Antes", "after": "Depois",
        "when": "Quando", "files": "Arquivos", "free": "Ninguém está usando este arquivo.",
        "first": "Anotei a lista. Da próxima vez eu mostro o que mudou.",
        "nothing_new": "Nada novo desde a última vez.", "some_new": "{n} novos ou alterados!",
        "awake_on": "O PC vai ficar acordado enquanto eu estiver aberta.", "awake_off": "O PC pode dormir normalmente.",
        "turn_on": "Manter acordado", "turn_off": "Deixar dormir",
        "find": "Trocar", "by": "por", "numbers": "Numerar", "preview": "Prévia", "do_rename": "Renomear",
        "undo": "Desfazer", "left_out": " {n} ficaram de fora (nome repetido ou inválido).",
        "renamed": "{n} renomeados.", "restored_names": "{n} voltaram ao nome antigo.", "not_moved": " {n} não deram certo.",
        "save_now": "Guardar versão de uma pasta", "bring_back": "Recuperar a versão escolhida",
        "saved": "Guardei {n} arquivos.", "too_big": " {n} ficaram de fora (mais de 100 MB ou em uso).",
        "brought": "Recuperei {n} arquivos em:\n{folder}", "choose_one": "Escolha uma versão na lista.",
    },
    "en": {
        "title": "Nooksworth · more drawers", "ready": "Choose an action above.",
        "wait": "Just a moment…", "problem": "That did not work: {e}", "count": "{n} results.",
        "space": "Space", "space_info": "What takes the most space. Double-click to show the file.",
        "copies": "Copies", "copies_info": "Identical files over 1 MB, in any subfolder.",
        "locked": "Locked file", "locked_info": "\"The file is in use.\" By whom? Find out here.",
        "ports": "Ports", "ports_info": "Which program holds port 3000, 5432, 8080…",
        "startup": "Startup", "startup_info": "What opens with Windows, and what slipped in unannounced.",
        "awake": "Awake", "awake_info": "Keeps the PC from sleeping during a download or a build.",
        "rename": "Rename", "rename_info": "Renames many files at once, with preview and undo.",
        "past": "Time tunnel", "past_info": "Keeps versions of a folder and restores them to a new one.",
        "pick_folder": "Choose folder", "pick_file": "Choose file", "refresh": "Refresh",
        "size": "Size", "file": "File", "where": "Folder", "program": "Program",
        "number": "Process", "port": "Port", "address": "Address", "name": "Name",
        "command": "What it opens", "new": "New?", "yes": "NEW", "before": "Before", "after": "After",
        "when": "When", "files": "Files", "free": "Nobody is using this file.",
        "first": "I wrote the list down. Next time I will show what changed.",
        "nothing_new": "Nothing new since last time.", "some_new": "{n} new or changed!",
        "awake_on": "The PC stays awake while I am open.", "awake_off": "The PC may sleep as usual.",
        "turn_on": "Keep awake", "turn_off": "Let it sleep",
        "find": "Replace", "by": "with", "numbers": "Number them", "preview": "Preview", "do_rename": "Rename",
        "undo": "Undo", "left_out": " {n} left out (repeated or invalid name).",
        "renamed": "{n} renamed.", "restored_names": "{n} got the old name back.", "not_moved": " {n} did not work.",
        "save_now": "Save a version of a folder", "bring_back": "Restore the chosen version",
        "saved": "I kept {n} files.", "too_big": " {n} left out (over 100 MB or in use).",
        "brought": "I restored {n} files to:\n{folder}", "choose_one": "Choose a version in the list.",
    },
}
DRAWERS = ("space", "copies", "locked", "ports", "startup", "awake", "rename", "past")


class DrawerWindow:
    def __init__(self, root: tk.Tk, language: str, home: Path, zoom: float = 1.0):
        self.t, self.home, self.zoom = TEXT[language], home, zoom
        self.rename_journal = Journal(home / "rename-journal")
        self.snapshots = tools.Snapshots(home / "versions")
        self.results: queue.Queue = queue.Queue()
        self.busy, self.awake = False, False
        self.current, self.paths, self.plan, self.folder = "", {}, [], None
        w = self.window = tk.Toplevel(root)
        w.title(self.t["title"])
        w.configure(bg=CREAM)
        w.geometry(f"{round(860 * zoom)}x{round(520 * zoom)}")
        w.minsize(round(700 * zoom), round(400 * zoom))
        w.protocol("WM_DELETE_WINDOW", w.withdraw)
        style = ttk.Style(w)
        style.configure("Nooksworth.Treeview", rowheight=round(24 * zoom), font=("Segoe UI", 10))
        style.configure("Nooksworth.Treeview.Heading", font=("Segoe UI", 10, "bold"))
        side = tk.Frame(w, bg=WOOD_DARK)
        side.pack(side="left", fill="y")
        self.tabs = {}
        for name in DRAWERS:
            tab = tk.Button(side, text=self.t[name], anchor="w", bd=0, padx=18, pady=9, fg="white",
                            bg=WOOD_DARK, activebackground=WOOD, activeforeground="white",
                            font=("Segoe UI", 11), cursor="hand2",
                            command=lambda n=name: self.open(n))
            tab.pack(fill="x")
            self.tabs[name] = tab
        main = tk.Frame(w, bg=CREAM, padx=16, pady=12)
        main.pack(side="left", fill="both", expand=True)
        self.heading = tk.Label(main, bg=CREAM, fg=WOOD_DARK, anchor="w", font=("Segoe UI", 16, "bold"))
        self.heading.pack(fill="x")
        self.info = tk.Label(main, bg=CREAM, fg=INK, anchor="w", font=("Segoe UI", 10))
        self.info.pack(fill="x")
        self.bar = tk.Frame(main, bg=CREAM, pady=8)
        self.bar.pack(fill="x")
        self.status = tk.Label(main, bg=CREAM, fg=INK, anchor="w", justify="left",
                               font=("Segoe UI", 10, "bold"), wraplength=round(620 * zoom))
        self.status.pack(side="bottom", fill="x", pady=(8, 0))
        box = tk.Frame(main)
        box.pack(fill="both", expand=True)
        self.table = ttk.Treeview(box, show="headings", style="Nooksworth.Treeview")
        scroll = ttk.Scrollbar(box, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.tag_configure("new", background="#ffd9d2")
        self.table.bind("<Double-1>", self._show_in_explorer)
        w.after(100, self._collect)
        self.open("space")

    # ---------- plumbing ----------
    def show(self):
        self.window.deiconify()
        self.window.lift()

    def open(self, name):
        if self.busy:
            return
        self.current, self.plan = name, []
        for key, tab in self.tabs.items():
            tab.configure(bg=WOOD if key == name else WOOD_DARK)
        self.heading.configure(text=self.t[name])
        self.info.configure(text=self.t[name + "_info"])
        self.say(self.t["ready"])
        for child in self.bar.winfo_children():
            child.destroy()
        self.fill((), [])
        getattr(self, "_open_" + name)()

    def button(self, label, command, main=False):
        made = tk.Button(self.bar, text=label, command=command, bd=0, padx=14, pady=6, fg="white",
                         bg=CORAL if main else WOOD, activebackground=WOOD_DARK,
                         activeforeground="white", font=("Segoe UI", 10, "bold"), cursor="hand2")
        made.pack(side="left", padx=(0, 8))
        return made

    def say(self, text):
        self.status.configure(text=text)

    def fill(self, columns, rows):
        """columns: (text key, width). rows: (values, path or None, highlighted)."""
        self.table.delete(*self.table.get_children())
        self.paths = {}
        self.table.configure(columns=[c for c, _ in columns])
        for key, width in columns:
            self.table.heading(key, text=self.t[key], anchor="w")
            self.table.column(key, width=round(width * self.zoom), anchor="w")
        for values, path, highlighted in rows:
            item = self.table.insert("", "end", values=values, tags=("new",) if highlighted else ())
            if path:
                self.paths[item] = path

    def run(self, work, then):
        if self.busy:
            return
        self.busy = True
        self.say(self.t["wait"])

        def job():
            try:
                self.results.put((then, work()))
            except Exception as problem:
                self.results.put((None, problem))

        threading.Thread(target=job).start()

    def _collect(self):
        try:
            then, value = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            if then:
                then(value)
            else:
                self.say(self.t["problem"].format(e=value))
        self.window.after(100, self._collect)

    def _show_in_explorer(self, _event):
        path = self.paths.get(self.table.focus())
        if path and path.exists() and os.name == "nt":
            subprocess.Popen(f'explorer /select,"{path}"')

    def ask_folder(self):
        chosen = filedialog.askdirectory(parent=self.window)
        return Path(chosen) if chosen else None

    # ---------- space and copies ----------
    def _open_space(self):
        self.button(self.t["pick_folder"], lambda: self.look_space(self.ask_folder()), True)

    def look_space(self, folder):
        if folder:
            self.run(lambda: tools.biggest_files(folder), self._show_space)

    def _show_space(self, found):
        self.fill((("size", 90), ("file", 240), ("where", 330)),
                  [((tools.human_size(s), p.name, str(p.parent)), p, False) for s, p in found])
        self.say(self.t["count"].format(n=len(found)))

    def _open_copies(self):
        self.button(self.t["pick_folder"], lambda: self.look_copies(self.ask_folder()), True)

    def look_copies(self, folder):
        if folder:
            self.run(lambda: tools.duplicate_groups(folder), self._show_copies)

    def _show_copies(self, groups):
        rows = [((tools.human_size(size), p.name, str(p.parent)), p, index % 2)
                for index, (size, paths) in enumerate(groups) for p in paths]
        self.fill((("size", 90), ("file", 240), ("where", 330)), rows)
        self.say(self.t["count"].format(n=len(rows)))

    # ---------- programs ----------
    def _open_locked(self):
        def choose():
            chosen = filedialog.askopenfilename(parent=self.window)
            if chosen:
                self.look_locked(Path(chosen))
        self.button(self.t["pick_file"], choose, True)

    def look_locked(self, path):
        self.run(lambda: tools.who_uses(path), self._show_locked)

    def _show_locked(self, users):
        self.fill((("program", 420), ("number", 120)), [((n, pid), None, False) for pid, n in users])
        self.say(self.t["count"].format(n=len(users)) if users else self.t["free"])

    def _open_ports(self):
        self.button(self.t["refresh"], self._open_ports_now, True)
        self._open_ports_now()

    def _open_ports_now(self):
        self.run(tools.listening_ports, self._show_ports)

    def _show_ports(self, rows):
        self.fill((("port", 80), ("program", 280), ("number", 100), ("address", 200)),
                  [((port, name, pid, address), None, False) for port, address, pid, name in rows])
        self.say(self.t["count"].format(n=len(rows)))

    def _open_startup(self):
        def look():
            entries = tools.startup_entries()
            return entries, *tools.startup_changes(entries, self.home / "startup.json")
        self.run(look, self._show_startup)

    def _show_startup(self, result):
        entries, new, first = result
        self.fill((("new", 70), ("name", 220), ("command", 380)),
                  [((self.t["yes"] if n in new else "", n, entries[n]), None, n in new)
                   for n in sorted(entries, key=lambda n: (n not in new, n.lower()))])
        self.say(self.t["first"] if first else
                 self.t["some_new"].format(n=len(new)) if new else self.t["nothing_new"])

    def _open_awake(self):
        self.switch = self.button("", self.toggle_awake, True)
        self._show_awake()

    def toggle_awake(self):
        # Runs on the interface thread on purpose: Windows ties this to the calling thread.
        if tools.keep_awake(not self.awake):
            self.awake = not self.awake
        self._show_awake()

    def _show_awake(self):
        self.switch.configure(text=self.t["turn_off" if self.awake else "turn_on"])
        self.say(self.t["awake_on" if self.awake else "awake_off"])

    # ---------- rename ----------
    def _open_rename(self):
        self.find, self.by, self.numbers = tk.StringVar(), tk.StringVar(), tk.BooleanVar()
        self.button(self.t["pick_folder"], lambda: self.choose_rename(self.ask_folder()))
        for key, variable in (("find", self.find), ("by", self.by)):
            tk.Label(self.bar, text=self.t[key], bg=CREAM, fg=INK, font=("Segoe UI", 10)).pack(side="left")
            tk.Entry(self.bar, textvariable=variable, width=10, font=("Segoe UI", 10)).pack(side="left", padx=5)
        tk.Checkbutton(self.bar, text=self.t["numbers"], variable=self.numbers, bg=CREAM, fg=INK,
                       activebackground=CREAM, font=("Segoe UI", 10)).pack(side="left", padx=(0, 6))
        self.button(self.t["preview"], self.preview_rename)
        self.button(self.t["do_rename"], self.do_rename, True)
        self.button(self.t["undo"], self.undo_rename)
        self.folder = None

    def choose_rename(self, folder):
        if folder:
            self.folder = folder
            self.preview_rename()

    def preview_rename(self):
        if self.folder:
            folder, find, by, numbers = self.folder, self.find.get(), self.by.get(), self.numbers.get()
            self.run(lambda: tools.rename_plan(folder, find, by, numbers), self._show_rename)

    def _show_rename(self, result):
        self.plan, skipped = result
        self.fill((("before", 330), ("after", 330)),
                  [((m.source.name, m.target.name), m.source, False) for m in self.plan])
        self.say(self.t["count"].format(n=len(self.plan)) +
                 (self.t["left_out"].format(n=len(skipped)) if skipped else ""))

    def do_rename(self):  # only ever does what the preview is showing
        plan, self.plan = self.plan, []
        if plan:
            self.run(lambda: self.rename_journal.apply(plan), lambda r: self._after_names("renamed", r))

    def undo_rename(self):
        self.plan = []
        self.run(self.rename_journal.undo_last, lambda r: self._after_names("restored_names", r))

    def _after_names(self, key, result):
        done, failed = result
        self.fill((), [])
        self.say(self.t[key].format(n=done) +
                 (self.t["not_moved"].format(n=len(failed)) if failed else ""))

    # ---------- time tunnel ----------
    def _open_past(self):
        self.button(self.t["save_now"], lambda: self.save_version(self.ask_folder()), True)
        self.button(self.t["bring_back"], self.bring_back)
        self._list_versions()

    def _list_versions(self):
        self.fill((("when", 150), ("files", 80), ("where", 430)), [
            ((time.strftime("%Y-%m-%d %H:%M", time.localtime(r["time"])), len(r["files"]), r["folder"]),
             path, False) for path, r in self.snapshots.all()])

    def save_version(self, folder):
        if folder:
            self.run(lambda: self.snapshots.take(folder), self._saved)

    def _saved(self, result):
        count, skipped = result
        self._list_versions()
        self.say(self.t["saved"].format(n=count) +
                 (self.t["too_big"].format(n=len(skipped)) if skipped else ""))

    def bring_back(self):
        chosen = self.paths.get(self.table.focus())
        if not chosen:
            self.say(self.t["choose_one"])
            return
        self.run(lambda: self.snapshots.restore(chosen),
                 lambda r: self.say(self.t["brought"].format(n=r[1], folder=r[0])))
