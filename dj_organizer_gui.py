#!/usr/bin/env python3
"""
DJ Music Organizer — GUI
========================
A tkinter-based GUI for dj_organizer.py.
No extra dependencies beyond those already used by dj_organizer.py.

Usage:
  python3 dj_organizer_gui.py
"""

import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, font, messagebox, scrolledtext, ttk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import logging

try:
    import dj_organizer as dj
except ImportError:
    import tkinter.messagebox as mb
    mb.showerror("Missing file", "dj_organizer.py must be in the same folder as this file.")
    sys.exit(1)

# Suppress dj_organizer's internal logging when used as a library.
# The GUI surfaces status via the queue/log widget instead.
logging.getLogger().addHandler(logging.NullHandler())
logging.getLogger().setLevel(logging.WARNING)


# ─────────────────────────────────────────────────────────────────────────────
#  Theme / palette
# ─────────────────────────────────────────────────────────────────────────────

BG          = "#1a1a2e"   # dark navy — main background
BG2         = "#16213e"   # slightly darker — panels
BG3         = "#0f3460"   # deep blue — header / accents
ACCENT      = "#e94560"   # red-pink — primary accent
ACCENT2     = "#00b4d8"   # cyan — secondary accent
TEXT        = "#eaeaea"   # near-white — primary text
TEXT_DIM    = "#8899aa"   # muted — secondary text
OK          = "#4caf50"   # green
WARN        = "#ff9800"   # orange
ERR         = "#f44336"   # red
BAR_FG      = "#00b4d8"   # progress bar fill
CARD        = "#1e2a45"   # card / widget background
BORDER      = "#2a3f6f"   # subtle border


def apply_theme(root: tk.Tk) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".",
        background=BG, foreground=TEXT,
        fieldbackground=CARD, bordercolor=BORDER,
        troughcolor=BG2, selectbackground=ACCENT,
        selectforeground=TEXT, font=("Helvetica", 11))

    style.configure("TFrame",        background=BG)
    style.configure("Card.TFrame",   background=CARD,  relief="flat")
    style.configure("Header.TFrame", background=BG3)

    style.configure("TLabel",        background=BG,   foreground=TEXT)
    style.configure("Dim.TLabel",    background=BG,   foreground=TEXT_DIM)
    style.configure("Card.TLabel",   background=CARD, foreground=TEXT)
    style.configure("Accent.TLabel", background=BG,   foreground=ACCENT2,
                    font=("Helvetica", 11, "bold"))
    style.configure("Header.TLabel", background=BG3,  foreground=TEXT,
                    font=("Helvetica", 13, "bold"))
    style.configure("Title.TLabel",  background=BG3,  foreground=TEXT,
                    font=("Helvetica", 18, "bold"))
    style.configure("OK.TLabel",     background=CARD, foreground=OK,
                    font=("Helvetica", 11, "bold"))
    style.configure("Warn.TLabel",   background=CARD, foreground=WARN,
                    font=("Helvetica", 11, "bold"))
    style.configure("Err.TLabel",    background=CARD, foreground=ERR,
                    font=("Helvetica", 11, "bold"))

    style.configure("TEntry",
        fieldbackground=CARD, foreground=TEXT,
        insertcolor=TEXT, bordercolor=BORDER,
        lightcolor=BORDER, darkcolor=BORDER)
    style.map("TEntry", bordercolor=[("focus", ACCENT2)])

    style.configure("TCheckbutton",
        background=BG, foreground=TEXT,
        indicatorcolor=CARD, indicatorbackground=CARD)
    style.map("TCheckbutton",
        indicatorcolor=[("selected", ACCENT2)],
        foreground=[("active", ACCENT2)])

    style.configure("Run.TButton",
        background=ACCENT, foreground=TEXT,
        font=("Helvetica", 12, "bold"),
        borderwidth=0, padding=(20, 10))
    style.map("Run.TButton",
        background=[("active", "#c73652"), ("pressed", "#a02a42")])

    style.configure("Sec.TButton",
        background=CARD, foreground=TEXT_DIM,
        font=("Helvetica", 11),
        borderwidth=1, padding=(14, 8))
    style.map("Sec.TButton",
        background=[("active", BG3)],
        foreground=[("active", TEXT)])

    style.configure("TProgressbar",
        troughcolor=BG2, background=BAR_FG,
        bordercolor=BG2, lightcolor=BAR_FG, darkcolor=BAR_FG,
        thickness=18)

    style.configure("Treeview",
        background=CARD, fieldbackground=CARD,
        foreground=TEXT, bordercolor=BORDER,
        rowheight=26, font=("Helvetica", 11))
    style.configure("Treeview.Heading",
        background=BG3, foreground=TEXT,
        font=("Helvetica", 11, "bold"), relief="flat")
    style.map("Treeview",
        background=[("selected", BG3)],
        foreground=[("selected", TEXT)])

    style.configure("TSeparator", background=BORDER)
    style.configure("TNotebook",       background=BG, bordercolor=BORDER)
    style.configure("TNotebook.Tab",
        background=BG2, foreground=TEXT_DIM,
        padding=(14, 6), font=("Helvetica", 11))
    style.map("TNotebook.Tab",
        background=[("selected", CARD)],
        foreground=[("selected", TEXT)])


# ─────────────────────────────────────────────────────────────────────────────
#  Reusable widgets
# ─────────────────────────────────────────────────────────────────────────────

def card_frame(parent, **kwargs) -> ttk.Frame:
    f = ttk.Frame(parent, style="Card.TFrame", padding=16, **kwargs)
    return f


def section_label(parent, text: str) -> ttk.Label:
    return ttk.Label(parent, text=text, style="Accent.TLabel")


def path_row(parent, label: str, var: tk.StringVar,
             pick_dir: bool = True, row: int = 0) -> None:
    """A label + entry + Browse button row."""
    ttk.Label(parent, text=label, style="Card.TLabel").grid(
        row=row, column=0, sticky="w", pady=4)
    entry = ttk.Entry(parent, textvariable=var, width=42)
    entry.grid(row=row, column=1, sticky="ew", padx=(8, 6), pady=4)

    def browse():
        if pick_dir:
            path = filedialog.askdirectory(title=f"Select {label}")
        else:
            path = filedialog.askopenfilename(title=f"Select {label}")
        if path:
            var.set(path)

    ttk.Button(parent, text="Browse…", style="Sec.TButton",
               command=browse).grid(row=row, column=2, pady=4)
    parent.columnconfigure(1, weight=1)


# ─────────────────────────────────────────────────────────────────────────────
#  Main application window
# ─────────────────────────────────────────────────────────────────────────────

class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("DJ Music Organizer")
        self.geometry("860x700")
        self.minsize(720, 580)
        self.configure(bg=BG)
        apply_theme(self)

        self._q: queue.Queue = queue.Queue()
        self._running = False
        self._stop_flag = False

        # State
        self.source_var      = tk.StringVar()
        self.dest_var        = tk.StringVar()
        self.dry_run_var     = tk.BooleanVar(value=False)
        self.offline_var     = tk.BooleanVar(value=False)
        self.brainz_var      = tk.BooleanVar(value=False)
        self.clear_cache_var = tk.BooleanVar(value=False)

        self._build_ui()
        self.after(100, self._poll_queue)

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        # ── Header ──
        header = ttk.Frame(self, style="Header.TFrame", padding=(20, 14))
        header.pack(fill="x")
        ttk.Label(header, text="🎵  DJ Music Organizer",
                  style="Title.TLabel").pack(side="left")
        ttk.Label(header,
                  text="Sort your library by genre automatically",
                  style="Header.TLabel",
                  foreground=TEXT_DIM).pack(side="left", padx=20)

        # ── Notebook (tabs) ──
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=16, pady=(12, 0))

        self._tab_setup    = ttk.Frame(nb, style="TFrame", padding=12)
        self._tab_progress = ttk.Frame(nb, style="TFrame", padding=12)
        self._tab_results  = ttk.Frame(nb, style="TFrame", padding=12)

        nb.add(self._tab_setup,    text="  ⚙  Setup  ")
        nb.add(self._tab_progress, text="  ▶  Progress  ")
        nb.add(self._tab_results,  text="  ✓  Results  ")
        self._nb = nb

        self._build_setup_tab()
        self._build_progress_tab()
        self._build_results_tab()

    # ── Setup tab ─────────────────────────────────────────────────────────────

    def _build_setup_tab(self) -> None:
        p = self._tab_setup

        # Folders card
        folders = card_frame(p)
        folders.pack(fill="x", pady=(0, 12))
        section_label(folders, "Folders").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        path_row(folders, "Source folder", self.source_var, row=1)
        path_row(folders, "Destination folder", self.dest_var, row=2)

        # Options card
        opts = card_frame(p)
        opts.pack(fill="x", pady=(0, 12))
        section_label(opts, "Options").pack(anchor="w", pady=(0, 10))

        checks = ttk.Frame(opts, style="Card.TFrame")
        checks.pack(fill="x")

        def cb(parent, text, var, desc):
            row = ttk.Frame(parent, style="Card.TFrame")
            row.pack(fill="x", pady=3)
            ttk.Checkbutton(row, text=text, variable=var,
                            style="TCheckbutton").pack(side="left")
            ttk.Label(row, text=desc, style="Dim.TLabel",
                      foreground=TEXT_DIM).pack(side="left", padx=(10, 0))

        cb(checks, "Dry run",
           self.dry_run_var,
           "Preview what would happen — no files are copied")
        cb(checks, "Enable MusicBrainz fallback",
           self.brainz_var,
           "Extra lookup after iTunes for hard-to-identify tracks")
        cb(checks, "Offline mode",
           self.offline_var,
           "Use embedded tags only — no internet required")
        cb(checks, "Clear API cache",
           self.clear_cache_var,
           "Re-query all tracks, ignoring previous results")

        # Pipeline preview
        pipe_card = card_frame(p)
        pipe_card.pack(fill="x", pady=(0, 12))
        section_label(pipe_card, "Detection pipeline").pack(anchor="w", pady=(0, 6))
        self._pipeline_lbl = ttk.Label(pipe_card,
            text=self._pipeline_text(),
            style="Card.TLabel",
            foreground=ACCENT2,
            font=("Helvetica", 11))
        self._pipeline_lbl.pack(anchor="w")

        for v in (self.offline_var, self.brainz_var):
            v.trace_add("write", lambda *_: self._pipeline_lbl.config(
                text=self._pipeline_text()))

        # Run button
        btn_row = ttk.Frame(p, style="TFrame")
        btn_row.pack(fill="x", pady=(4, 0))
        self._run_btn = ttk.Button(btn_row, text="▶  Run Organizer",
                                   style="Run.TButton",
                                   command=self._start_run)
        self._run_btn.pack(side="left")
        ttk.Label(btn_row,
                  text="  Always do a dry run first to preview results.",
                  style="Dim.TLabel").pack(side="left", padx=12)

    def _pipeline_text(self) -> str:
        parts = ["Tags (parallel)", "Cache", "iTunes"]
        if self.brainz_var.get():
            parts.append("MusicBrainz")
        if self.offline_var.get():
            parts = ["Tags only (offline)"]
        return "  →  ".join(parts)

    # ── Progress tab ──────────────────────────────────────────────────────────

    def _build_progress_tab(self) -> None:
        p = self._tab_progress

        # Stats row
        stats_row = ttk.Frame(p, style="TFrame")
        stats_row.pack(fill="x", pady=(0, 10))

        self._stat_vars = {}
        for label, key, color in [
            ("Processed",  "done",       TEXT),
            ("Sorted",     "sorted",     OK),
            ("Unsorted",   "unsorted",   WARN),
            ("Duplicates", "dupes",      TEXT_DIM),
            ("Renamed",    "renamed",    TEXT_DIM),
            ("Skipped",    "skipped",    TEXT_DIM),
            ("Errors",     "errors",     ERR),
        ]:
            card = card_frame(stats_row)
            card.pack(side="left", expand=True, fill="both", padx=4)
            v = tk.StringVar(value="0")
            self._stat_vars[key] = v
            ttk.Label(card, textvariable=v,
                      background=CARD, foreground=color,
                      font=("Helvetica", 22, "bold")).pack()
            ttk.Label(card, text=label,
                      background=CARD, foreground=TEXT_DIM,
                      font=("Helvetica", 9)).pack()

        # Progress bar + label
        prog_card = card_frame(p)
        prog_card.pack(fill="x", pady=(0, 10))

        self._prog_label = ttk.Label(prog_card,
            text="Waiting to start…",
            style="Card.TLabel", foreground=TEXT_DIM)
        self._prog_label.pack(anchor="w", pady=(0, 6))

        self._progressbar = ttk.Progressbar(prog_card,
            style="TProgressbar", mode="determinate")
        self._progressbar.pack(fill="x")

        self._current_lbl = ttk.Label(prog_card,
            text="", style="Card.TLabel",
            foreground=TEXT_DIM, font=("Helvetica", 10))
        self._current_lbl.pack(anchor="w", pady=(4, 0))

        # Live genre table + log side by side
        bottom = ttk.Frame(p, style="TFrame")
        bottom.pack(fill="both", expand=True)
        bottom.columnconfigure(0, weight=2)
        bottom.columnconfigure(1, weight=3)

        # Genre table
        genre_card = card_frame(bottom)
        genre_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        section_label(genre_card, "Genre breakdown").pack(anchor="w", pady=(0, 6))

        tree_frame = ttk.Frame(genre_card, style="Card.TFrame")
        tree_frame.pack(fill="both", expand=True)
        self._genre_tree = ttk.Treeview(tree_frame,
            columns=("genre", "count"),
            show="headings", selectmode="none")
        self._genre_tree.heading("genre", text="Genre")
        self._genre_tree.heading("count", text="#")
        self._genre_tree.column("genre", width=160, anchor="w")
        self._genre_tree.column("count", width=50,  anchor="center")
        sb = ttk.Scrollbar(tree_frame, orient="vertical",
                           command=self._genre_tree.yview)
        self._genre_tree.configure(yscrollcommand=sb.set)
        self._genre_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # Live log
        log_card = card_frame(bottom)
        log_card.grid(row=0, column=1, sticky="nsew")
        section_label(log_card, "Activity log").pack(anchor="w", pady=(0, 6))

        self._log = scrolledtext.ScrolledText(
            log_card,
            bg=BG2, fg=TEXT, insertbackground=TEXT,
            font=("Courier", 10),
            relief="flat", bd=0,
            state="disabled", wrap="none")
        self._log.pack(fill="both", expand=True)
        self._log.tag_config("ok",   foreground=OK)
        self._log.tag_config("warn", foreground=WARN)
        self._log.tag_config("err",  foreground=ERR)
        self._log.tag_config("dim",  foreground=TEXT_DIM)
        self._log.tag_config("info", foreground=ACCENT2)

        # Stop button
        self._stop_btn = ttk.Button(p, text="■  Stop",
                                    style="Sec.TButton",
                                    command=self._stop_run,
                                    state="disabled")
        self._stop_btn.pack(anchor="e", pady=(8, 0))

    # ── Results tab ───────────────────────────────────────────────────────────

    def _build_results_tab(self) -> None:
        p = self._tab_results

        self._results_text = scrolledtext.ScrolledText(
            p,
            bg=BG2, fg=TEXT,
            font=("Courier", 11),
            relief="flat", bd=0,
            state="disabled", wrap="none")
        self._results_text.pack(fill="both", expand=True)
        self._results_text.tag_config("header", foreground=ACCENT2,
                                      font=("Courier", 12, "bold"))
        self._results_text.tag_config("ok",     foreground=OK)
        self._results_text.tag_config("warn",   foreground=WARN)
        self._results_text.tag_config("err",    foreground=ERR)
        self._results_text.tag_config("dim",    foreground=TEXT_DIM)

        btn_row = ttk.Frame(p, style="TFrame")
        btn_row.pack(fill="x", pady=(8, 0))
        ttk.Button(btn_row, text="Export log…",
                   style="Sec.TButton",
                   command=self._export_log).pack(side="left")
        ttk.Button(btn_row, text="New run",
                   style="Sec.TButton",
                   command=self._new_run).pack(side="left", padx=8)

    # ── Run logic ─────────────────────────────────────────────────────────────

    def _start_run(self) -> None:
        src = self.source_var.get().strip()
        dst = self.dest_var.get().strip()

        if not src:
            messagebox.showerror("Missing source",
                                 "Please select a source folder.")
            return
        if not Path(src).is_dir():
            messagebox.showerror("Source not found",
                                 f"Folder not found:\n{src}")
            return
        if not dst:
            messagebox.showerror("Missing destination",
                                 "Please select a destination folder.")
            return

        self._running = True
        self._stop_flag = False

        # Reset stats
        for v in self._stat_vars.values():
            v.set("0")
        self._progressbar["value"] = 0
        self._progressbar["maximum"] = 100
        self._prog_label.config(text="Starting…")
        self._current_lbl.config(text="")
        self._genre_tree.delete(*self._genre_tree.get_children())
        self._log_clear()

        self._run_btn.config(state="disabled")
        self._stop_btn.config(state="normal")
        self._nb.select(1)  # switch to progress tab

        config = {
            "source":      src,
            "dest":        dst,
            "dry_run":     self.dry_run_var.get(),
            "offline":     self.offline_var.get(),
            "brainz":      self.brainz_var.get(),
            "clear_cache": self.clear_cache_var.get(),
        }

        self._worker_thread = threading.Thread(
            target=self._worker, args=(config,), daemon=True)
        self._worker_thread.start()

    def _stop_run(self) -> None:
        self._stop_flag = True
        self._log_append("⚠ Stop requested — finishing current track…\n", "warn")
        self._stop_btn.config(state="disabled")

    def _worker(self, cfg: dict) -> None:
        q = self._q

        def post(kind, data=None):
            q.put((kind, data))

        try:
            source = Path(cfg["source"]).resolve()
            dest   = Path(cfg["dest"]).resolve()
            dest.mkdir(parents=True, exist_ok=True)

            dj.cache_init(dest, clear=cfg["clear_cache"])
            post("log_info", f"Cache loaded: {len(dj._cache)} entries\n")
            if not dj.HAS_MUTAGEN:
                post("log_warn", "mutagen not installed — tag detection disabled. Run: pip install mutagen\n")

            audio_files = dj.find_audio_files(source)
            if not audio_files:
                post("log_warn", "No audio files found in source folder.\n")
                post("done", {})
                return

            post("total", len(audio_files))
            post("log_info", f"Found {len(audio_files)} audio files. Reading tags…\n")

            # Read tags sequentially here — nested ThreadPoolExecutor inside
            # a daemon thread deadlocks on macOS. Tag reading is fast (pure I/O)
            # and is not the bottleneck; API rate limiting is.
            tag_results = {}
            for tf in audio_files:
                _, mapped, raw, meta = dj.read_tag(tf)
                tag_results[tf] = (mapped, raw, meta)
            post("log_info", "Tag scan complete. Classifying…\n")

            stats         = {}
            method_counts = {}
            errors        = []
            dupes = renames = skipped = 0

            for i, track in enumerate(audio_files, 1):
                if self._stop_flag:
                    post("log_warn", "Stopped by user.\n")
                    break

                try:
                    tag_data = tag_results[track]
                    genre, method = dj.classify_track(
                        track,
                        offline=cfg["offline"],
                        tag_data=tag_data,
                        use_brainz=cfg["brainz"],
                    )
                    dest_dir = dest / genre

                    if not cfg["dry_run"] and dj.already_copied(track, dest_dir):
                        skipped += 1
                        stats[genre] = stats.get(genre, 0) + 1
                        method_counts[method] = method_counts.get(method, 0) + 1
                        post("progress", {
                            "i": i, "total": len(audio_files),
                            "genre": genre, "method": method,
                            "dupes": dupes, "renames": renames,
                            "skipped": skipped, "errors": len(errors),
                            "current": track.name,
                            "skipped_file": True,
                        })
                        continue

                    copied_to, is_dup, renamed = dj.safe_copy(
                        track, dest_dir, dry_run=cfg["dry_run"])

                    stats[genre] = stats.get(genre, 0) + 1
                    method_counts[method] = method_counts.get(method, 0) + 1
                    if is_dup:
                        dupes += 1
                    if renamed:
                        renames += 1

                    note = ""
                    if renamed:
                        note += f" [renamed → {renamed}]"
                    if is_dup:
                        note += " [dup overwritten]"

                    post("progress", {
                        "i": i, "total": len(audio_files),
                        "genre": genre, "method": method,
                        "dupes": dupes, "renames": renames,
                        "skipped": skipped, "errors": len(errors),
                        "current": track.name,
                        "log_line": f"{track.name}  →  {genre}/{copied_to.name}  ({method}){note}\n",
                        "skipped_file": False,
                    })

                except Exception as e:
                    errors.append(f"{track.name}: {e}")
                    post("log_err", f"ERROR: {track.name}: {e}\n")
                    post("progress", {
                        "i": i, "total": len(audio_files),
                        "genre": "Unsorted", "method": "error",
                        "dupes": dupes, "renames": renames,
                        "skipped": skipped, "errors": len(errors),
                        "current": track.name,
                        "skipped_file": False,
                    })

            dj.cache_save()
            post("done", {
                "stats":         stats,
                "method_counts": method_counts,
                "errors":        errors,
                "total":         len(audio_files),
                "dupes":         dupes,
                "renames":       renames,
                "skipped":       skipped,
                "dry_run":       cfg["dry_run"],
                "source":        str(source),
                "dest":          str(dest),
            })

        except Exception as e:
            post("log_err", f"Fatal error: {e}\n")
            post("done", {})

    # ── Queue polling ─────────────────────────────────────────────────────────

    def _poll_queue(self) -> None:
        while True:
            try:
                kind, data = self._q.get_nowait()
            except queue.Empty:
                break
            try:
                self._handle(kind, data)
            except Exception as exc:
                try:
                    self._log_append(f"[UI error] {exc}\n", "err")
                except Exception:
                    pass
        self.after(80, self._poll_queue)

    def _handle(self, kind: str, data) -> None:
        if kind == "total":
            self._progressbar["maximum"] = data
            self._prog_label.config(
                text=f"Processing 0 of {data} tracks…")

        elif kind == "progress":
            i      = data["i"]
            total  = data["total"]
            genre  = data["genre"]
            method = data["method"]

            self._progressbar["value"] = i
            self._prog_label.config(
                text=f"Processing {i} of {total} tracks…")
            self._current_lbl.config(text=f"  {data['current']}")

            # Update stat counters (all counts come directly from the worker)
            self._stat_vars["done"].set(str(i))
            self._stat_vars["dupes"].set(str(data["dupes"]))
            self._stat_vars["renamed"].set(str(data["renames"]))
            self._stat_vars["skipped"].set(str(data["skipped"]))
            self._stat_vars["errors"].set(str(data["errors"]))

            # Update genre tree
            self._genre_tree_update(genre)

            # Derive unsorted/sorted from the live tree totals
            unsorted = self._genre_tree_count("Unsorted")
            self._stat_vars["unsorted"].set(str(unsorted))
            self._stat_vars["sorted"].set(str(i - unsorted - data["errors"]))

            if not data.get("skipped_file") and data.get("log_line"):
                tag = "warn" if genre == "Unsorted" else "ok"
                self._log_append(data["log_line"], tag)

        elif kind == "log_info":
            self._log_append(data, "info")
        elif kind == "log_warn":
            self._log_append(data, "warn")
        elif kind == "log_err":
            self._log_append(data, "err")

        elif kind == "done":
            self._running = False
            self._run_btn.config(state="normal")
            self._stop_btn.config(state="disabled")
            if data:
                self._prog_label.config(
                    text="✓ Complete!" if not data.get("dry_run")
                    else "✓ Dry run complete — no files were copied.")
                self._current_lbl.config(text="")
                self._build_results(data)
                self._nb.select(2)
            else:
                self._prog_label.config(text="Stopped.")

    # ── Genre tree helpers ────────────────────────────────────────────────────

    def _genre_tree_data(self) -> dict:
        data = {}
        for iid in self._genre_tree.get_children():
            vals = self._genre_tree.item(iid, "values")
            data[vals[0]] = int(vals[1])
        return data

    def _genre_tree_count(self, genre: str) -> int:
        for iid in self._genre_tree.get_children():
            vals = self._genre_tree.item(iid, "values")
            if vals[0] == genre:
                return int(vals[1])
        return 0

    def _genre_tree_update(self, genre: str) -> None:
        for iid in self._genre_tree.get_children():
            vals = self._genre_tree.item(iid, "values")
            if vals[0] == genre:
                new_count = int(vals[1]) + 1
                tag = "warn" if genre == "Unsorted" else "ok"
                self._genre_tree.item(iid, values=(genre, new_count), tags=(tag,))
                return
        tag = "warn" if genre == "Unsorted" else "ok"
        self._genre_tree.insert("", "end",
                                values=(genre, 1), tags=(tag,))
        self._genre_tree.tag_configure("ok",   foreground=OK)
        self._genre_tree.tag_configure("warn", foreground=WARN)

    # ── Log helpers ───────────────────────────────────────────────────────────

    def _log_append(self, text: str, tag: str = "") -> None:
        self._log.config(state="normal")
        self._log.insert("end", text, tag)
        self._log.see("end")
        self._log.config(state="disabled")

    def _log_clear(self) -> None:
        self._log.config(state="normal")
        self._log.delete("1.0", "end")
        self._log.config(state="disabled")

    # ── Results ───────────────────────────────────────────────────────────────

    def _build_results(self, data: dict) -> None:
        rt = self._results_text
        rt.config(state="normal")
        rt.delete("1.0", "end")

        def line(text, tag=""):
            rt.insert("end", text + "\n", tag)

        total    = data["total"]
        unsorted = data["stats"].get("Unsorted", 0)
        sorted_n = total - unsorted - len(data["errors"])
        dry      = data.get("dry_run", False)

        line("═" * 58, "header")
        line("  DJ Music Organizer — Results" +
             ("  [DRY RUN]" if dry else ""), "header")
        line("═" * 58, "header")
        line("")
        line(f"  Source      : {data['source']}", "dim")
        line(f"  Destination : {data['dest']}", "dim")
        line("")
        line(f"  Total tracks    : {total}")
        line(f"  Sorted          : {sorted_n}", "ok")
        line(f"  Unsorted        : {unsorted}",
             "warn" if unsorted else "ok")
        line(f"  Renamed         : {data['renames']}")
        line(f"  Dupes removed   : {data['dupes']}", "dim")
        line(f"  Skipped         : {data['skipped']}", "dim")
        line(f"  Errors          : {len(data['errors'])}",
             "err" if data["errors"] else "ok")
        line("")
        line("  Genre breakdown:", "header")

        for genre, count in sorted(data["stats"].items(),
                                   key=lambda x: -x[1]):
            bar = "█" * min(count, 30)
            if genre.startswith("House/"):
                label = "    +" + genre.replace("House/", "")
                tag   = "dim"
            elif genre == "Unsorted":
                label, tag = f"  {genre}", "warn"
            else:
                label, tag = f"  {genre}", "ok"
            line(f"{label:<32} {count:>4}  {bar}", tag)

        line("")
        line("  Detection methods:", "header")
        for method, count in sorted(data["method_counts"].items(),
                                    key=lambda x: -x[1]):
            line(f"  {method:<26} {count:>4} tracks", "dim")

        if data["errors"]:
            line("")
            line("  Errors:", "err")
            for e in data["errors"]:
                line(f"    {e}", "err")

        if dry:
            line("")
            line("  DRY RUN — no files were copied.", "warn")
        elif unsorted:
            line("")
            line(f"  Tip: {unsorted} track(s) in Unsorted/.", "warn")
            line("  Add their genre strings to DJ_GENRES in", "dim")
            line("  dj_organizer.py to catch them next time.", "dim")

        rt.config(state="disabled")

    # ── Utility ───────────────────────────────────────────────────────────────

    def _export_log(self) -> None:
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            title="Export results log")
        if path:
            content = self._results_text.get("1.0", "end")
            Path(path).write_text(content, encoding="utf-8")
            messagebox.showinfo("Exported", f"Log saved to:\n{path}")

    def _new_run(self) -> None:
        self._nb.select(0)

# ─────────────────────────────────────────────────────────────────────────────

def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
