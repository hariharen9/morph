"""
gui.py — the desktop window.

One screen does everything: drop in one file, many files or a folder, choose a
format, press Convert. Several files are converted side by side or combined into
one. Conversion logic lives in session.py; work runs on threads that report back
through a queue, because Tk may only be touched from the main thread.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any, Callable, Optional

import customtkinter as ctk

from . import deps, session
from . import history as hist_mod
from . import ui_helpers as uih
from .cli_convert import open_path
from .registry import ConverterSpec, OptionSpec, registry

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    class _Window(ctk.CTk, TkinterDnD.DnDWrapper):  # type: ignore[misc]
        pass
except Exception:  # drag and drop is a convenience; the window works without it
    DND_FILES = TkinterDnD = None
    _Window = ctk.CTk  # type: ignore[misc, assignment]

# (light, dark)
BG = ("#f6f3ee", "#191816")
CARD = ("#ffffff", "#211f1c")
LINE = ("#ddd6ca", "#38342f")
TEXT = ("#24211d", "#e8e4dc")
MUTED = ("#746c61", "#9b9388")
ACCENT = ("#b86f14", "#e3a857")
ON_ACCENT = ("#ffffff", "#191816")
HOVER = ("#9c5d0f", "#c99247")
GOOD = ("#3f7d2c", "#93c47d")
BAD = ("#b3382c", "#e06c5f")

_EXISTS = {"Replace it (undo restores it)": "overwrite", "Keep both": "rename", "Skip": "skip"}
SANS, _MONO = uih.ui_fonts()


def _dark() -> bool:
    return ctk.get_appearance_mode() == "Dark"


class _Field(ctk.CTkFrame):
    """One converter option."""

    def __init__(self, parent: Any, opt: OptionSpec) -> None:
        super().__init__(parent, fg_color="transparent")
        self.opt = opt
        name = max(opt.flags, key=len).lstrip("-").replace("-", " ").capitalize()
        self.columnconfigure(1, weight=1)
        if opt.action:
            self.input: Any = ctk.CTkCheckBox(self, text=name, font=(SANS, 13), text_color=TEXT, fg_color=ACCENT, hover_color=HOVER,
                                              checkmark_color=ON_ACCENT, checkbox_width=18, checkbox_height=18, border_width=1)
            self.input.grid(row=0, column=0, columnspan=2, sticky="w")
        else:
            ctk.CTkLabel(self, text=name, font=(SANS, 13), text_color=TEXT, width=130, anchor="w").grid(row=0, column=0, sticky="w")
            if opt.choices:
                self.input = _menu(self, ["Default", *opt.choices])
            else:
                hint = "" if opt.default is None else str(opt.default)
                self.input = _entry(self, placeholder_text=hint)
            self.input.grid(row=0, column=1, sticky="ew")
        ctk.CTkLabel(self, text=opt.help, font=(SANS, 11), text_color=MUTED, anchor="w", justify="left", wraplength=440).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 0))

    def value(self) -> tuple[Any, Optional[str]]:
        raw = self.input.get()
        if raw in ("", 0, "Default"):
            return None, None
        return uih.parse_option_value(self.opt, raw)


def _entry(parent: Any, **kw: Any) -> ctk.CTkEntry:
    return ctk.CTkEntry(parent, font=(SANS, 13), height=34, corner_radius=6, border_width=1, border_color=LINE, fg_color=CARD, text_color=TEXT,
                        placeholder_text_color=MUTED, **kw)


def _menu(parent: Any, values: list[str], command: Optional[Callable] = None) -> ctk.CTkOptionMenu:
    return ctk.CTkOptionMenu(parent, values=values, command=command, font=(SANS, 13), dropdown_font=(SANS, 13), height=34, corner_radius=6, anchor="w",
                             fg_color=LINE, button_color=LINE, button_hover_color=LINE, text_color=TEXT, dynamic_resizing=False)


def _button(parent: Any, text: str, command: Callable, *, main: bool = False, width: int = 0) -> ctk.CTkButton:
    colours = {"fg_color": ACCENT, "hover_color": HOVER, "text_color": ON_ACCENT} if main else {
        "fg_color": LINE, "hover_color": ("#cfc6b7", "#4a453e"), "text_color": TEXT}
    return ctk.CTkButton(parent, text=text, command=command, font=(SANS, 13, "bold" if main else "normal"), height=34, width=width or 90,
                         corner_radius=6, **colours)


class App(_Window):  # type: ignore[misc, valid-type]
    def __init__(self, paths: Optional[list[str]] = None) -> None:
        super().__init__()
        self.title("morph")
        self.geometry("1040x720")
        self.minsize(860, 560)
        self.configure(fg_color=BG)
        self.inbox: queue.Queue[Callable[[], None]] = queue.Queue()
        self.selection: Optional[session.Selection] = None
        self.groups: list = []
        self.fmt: Optional[str] = None
        self.routes: list[tuple[str, list[ConverterSpec]]] = []
        self.fields: list[_Field] = []
        self.outcome: Optional[session.Outcome] = None
        self.cancel_event: Optional[threading.Event] = None
        self._ticket = 0             # drops results of outdated background work
        self._typing: Optional[str] = None
        self._output_auto = ""

        self._style_tables()
        self.tabs = ctk.CTkTabview(self, fg_color=BG, corner_radius=0, segmented_button_fg_color=BG, segmented_button_selected_color=LINE,
                                   segmented_button_selected_hover_color=LINE, segmented_button_unselected_color=BG,
                                   segmented_button_unselected_hover_color=LINE, text_color=TEXT, anchor="w", command=self._tab_changed)
        self.tabs.pack(fill="both", expand=True, padx=20, pady=(8, 16))
        self._build_convert(self.tabs.add("Convert"))
        self._build_history(self.tabs.add("History"))
        self._build_tools(self.tabs.add("Tools"))

        if DND_FILES is not None:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
                self.drop_target_register(DND_FILES)
                self.dnd_bind("<<Drop>>", lambda e: self.set_paths(list(self.tk.splitlist(e.data))))
            except Exception:
                pass
        for keys, action in (("<Control-o>", self.browse), ("<Control-Return>", self.convert), ("<Control-f>", self._focus_search),
                             ("<Escape>", self.stop)):
            self.bind(keys, lambda _e, a=action: a())
        self.after(50, self._drain)
        if paths:
            self.after(100, lambda: self.set_paths(paths))

    # ── plumbing ──

    def _drain(self) -> None:
        try:
            while True:
                self.inbox.get_nowait()()
        except queue.Empty:
            pass
        self.after(50, self._drain)

    def _style_tables(self) -> None:
        shade = 1 if _dark() else 0
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Morph.Treeview", background=CARD[shade], fieldbackground=CARD[shade], foreground=TEXT[shade], borderwidth=0, rowheight=28,
                        font=(SANS, 11))
        style.configure("Morph.Treeview.Heading", background=BG[shade], foreground=MUTED[shade], borderwidth=0, font=(SANS, 10), relief="flat")
        style.map("Morph.Treeview", background=[("selected", ACCENT[shade])], foreground=[("selected", ON_ACCENT[shade])])
        style.map("Morph.Treeview.Heading", background=[("active", BG[shade])])
        style.layout("Morph.Treeview", [("Morph.Treeview.treearea", {"sticky": "nswe"})])

    def _table(self, parent: Any, columns: dict[str, int], *, tree: bool = False) -> ttk.Treeview:
        frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=8, border_width=1, border_color=LINE)
        table = ttk.Treeview(frame, columns=list(columns), show="tree" if tree else "headings", style="Morph.Treeview", selectmode="browse")
        for name, width in columns.items():
            table.heading(name, text=name, anchor="w")
            table.column(name, width=width, anchor="w", stretch=name == list(columns)[-1])
        bar = ctk.CTkScrollbar(frame, command=table.yview, fg_color="transparent", button_color=LINE, width=12)
        table.configure(yscrollcommand=bar.set)
        table.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        bar.pack(side="right", fill="y", padx=4, pady=8)
        shade = 1 if _dark() else 0
        table.tag_configure("group", foreground=MUTED[shade], font=(SANS, 10, "bold"))
        table.tag_configure("dim", foreground=MUTED[shade])
        table.tag_configure("bad", foreground=BAD[shade])
        table.tag_configure("good", foreground=GOOD[shade])
        table.frame = frame  # type: ignore[attr-defined]
        return table

    # ── convert tab ──

    def _build_convert(self, tab: Any) -> None:
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(2, weight=1)
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        top.columnconfigure(0, weight=1)
        self.path_var = tk.StringVar()
        _entry(top, textvariable=self.path_var).grid(row=0, column=0, sticky="ew")
        self.path_var.trace_add("write", lambda *_: self._path_typed())
        _button(top, "Choose files", self.browse, width=110).grid(row=0, column=1, padx=(8, 0))
        _button(top, "Choose folder", self.browse_folder, width=110).grid(row=0, column=2, padx=(8, 0))
        self.info = ctk.CTkLabel(tab, text="", font=(SANS, 13), text_color=MUTED, anchor="w", justify="left")
        self.info.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 10))

        self.empty = ctk.CTkFrame(tab, fg_color=CARD, corner_radius=10, border_width=1, border_color=LINE)
        self.empty.grid(row=2, column=0, columnspan=2, sticky="nsew")
        middle = ctk.CTkFrame(self.empty, fg_color="transparent")
        middle.place(relx=0.5, rely=0.46, anchor="center")
        ctk.CTkLabel(middle, text="Drop files here", font=(SANS, 24, "bold"), text_color=TEXT).pack()
        ctk.CTkLabel(middle, text="Documents, spreadsheets, pictures, audio, video, ebooks, 3D models, fonts and archives.\n"
                                  "Drop several to convert them together or combine them into one.",
                     font=(SANS, 13), text_color=MUTED).pack(pady=(8, 18))
        _button(middle, "Choose files", self.browse, main=True, width=140).pack()

        self.left = ctk.CTkFrame(tab, fg_color="transparent", width=320)
        self.left.rowconfigure(1, weight=1)
        self.left.columnconfigure(0, weight=1)
        self.left.grid_propagate(False)
        self.search = _entry(self.left, placeholder_text="Find a format")
        self.search.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.search.bind("<KeyRelease>", lambda _e: self._fill_targets())
        self.search.bind("<Return>", lambda _e: self.convert())
        self.targets = self._table(self.left, {"what": 190}, tree=True)
        self.targets.column("#0", width=90, stretch=False)
        self.targets.frame.grid(row=1, column=0, sticky="nsew")  # type: ignore[attr-defined]
        self.targets.bind("<<TreeviewSelect>>", lambda _e: self._target_selected())
        self.targets.bind("<Double-1>", lambda _e: self.convert())
        self.targets.bind("<Return>", lambda _e: self.convert())

        self.right = ctk.CTkFrame(tab, fg_color="transparent")
        self.right.columnconfigure(0, weight=1)
        self.right.rowconfigure(1, weight=1)
        self.heading = ctk.CTkLabel(self.right, text="", font=(SANS, 18, "bold"), text_color=TEXT, anchor="w")
        self.heading.grid(row=0, column=0, sticky="w")
        self.form = ctk.CTkScrollableFrame(self.right, fg_color="transparent", scrollbar_button_color=LINE)
        self.form.grid(row=1, column=0, sticky="nsew", pady=(4, 8))
        self.form.columnconfigure(0, weight=1)
        self.note = ctk.CTkLabel(self.form, text="", font=(SANS, 13), text_color=MUTED, anchor="w", justify="left", wraplength=560)
        self.note.grid(row=0, column=0, sticky="w", pady=(0, 10))
        self.combine_var = tk.BooleanVar()
        self.combine_box = ctk.CTkCheckBox(self.form, text="Combine all files into one", variable=self.combine_var, command=self._refresh_plan,
                                           font=(SANS, 13), text_color=TEXT, fg_color=ACCENT, hover_color=HOVER, checkmark_color=ON_ACCENT,
                                           checkbox_width=18, checkbox_height=18, border_width=1)
        self.combine_box.grid(row=1, column=0, sticky="w", pady=(0, 10))
        self.route_label = ctk.CTkLabel(self.form, text="Method", font=(SANS, 12), text_color=MUTED)
        self.route_label.grid(row=2, column=0, sticky="w")
        self.route = _menu(self.form, [""], lambda _v: self._refresh_plan())
        self.route.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        self.output_label = ctk.CTkLabel(self.form, text="Save as", font=(SANS, 12), text_color=MUTED)
        self.output_label.grid(row=4, column=0, sticky="w")
        save = ctk.CTkFrame(self.form, fg_color="transparent")
        save.grid(row=5, column=0, sticky="ew", pady=(0, 10))
        save.columnconfigure(0, weight=1)
        self.output_var = tk.StringVar()
        _entry(save, textvariable=self.output_var).grid(row=0, column=0, sticky="ew")
        _button(save, "Change", self._choose_output, width=80).grid(row=0, column=1, padx=(8, 0))
        ctk.CTkLabel(self.form, text="If it already exists", font=(SANS, 12), text_color=MUTED).grid(row=6, column=0, sticky="w")
        self.exists = _menu(self.form, list(_EXISTS))
        self.exists.grid(row=7, column=0, sticky="ew", pady=(0, 14))
        self.options_label = ctk.CTkLabel(self.form, text="Options", font=(SANS, 13, "bold"), text_color=TEXT)
        self.options_label.grid(row=8, column=0, sticky="w", pady=(0, 6))
        self.options_box = ctk.CTkFrame(self.form, fg_color="transparent", height=0)
        self.options_box.grid(row=9, column=0, sticky="ew")
        self.options_box.columnconfigure(0, weight=1)

        foot = ctk.CTkFrame(self.right, fg_color="transparent")
        foot.grid(row=2, column=0, sticky="ew")
        foot.columnconfigure(1, weight=1)
        self.go = _button(foot, "Convert", self.convert, main=True, width=150)
        self.go.configure(height=40)
        self.go.grid(row=0, column=0, sticky="w")
        self.bar = ctk.CTkProgressBar(foot, height=6, fg_color=LINE, progress_color=ACCENT)
        self.after_row = ctk.CTkFrame(foot, fg_color="transparent")
        for i, (text, action) in enumerate((("Open", self._open), ("Show in folder", self._show), ("Undo", self.undo))):
            _button(self.after_row, text, action, width=100).grid(row=0, column=i, padx=(8 if i else 0, 0))
        self.status = ctk.CTkLabel(foot, text="", font=(SANS, 13), text_color=MUTED, anchor="w", justify="left", wraplength=600)
        self.status.grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))

    def _show_work(self, show: bool) -> None:
        if show:
            self.empty.grid_remove()
            self.left.grid(row=2, column=0, sticky="nsew", padx=(0, 24))
            self.right.grid(row=2, column=1, sticky="nsew")
        else:
            self.left.grid_remove()
            self.right.grid_remove()
            self.empty.grid()

    def browse(self) -> None:
        names = filedialog.askopenfilenames(parent=self, title="Choose files to convert")
        if names:
            self.set_paths(list(names))

    def browse_folder(self) -> None:
        name = filedialog.askdirectory(parent=self, title="Convert everything in a folder")
        if name:
            self.set_paths([name])

    def set_paths(self, paths: list[str]) -> None:
        self.tabs.set("Convert")
        self.path_var.set("; ".join(f'"{p}"' for p in paths) if len(paths) > 1 else paths[0] if paths else "")

    def _path_typed(self) -> None:
        if self._typing:
            self.after_cancel(self._typing)
        self._typing = self.after(250, self._load)

    def _load(self) -> None:
        text = self.path_var.get()
        self._ticket += 1
        ticket = self._ticket
        self.info.configure(text="Looking at it" if text.strip() else "")

        def look() -> None:
            sel = session.Selection(session.split_paths(text))
            groups = sel.targets() if sel else []
            self.inbox.put(lambda: self._show_source(ticket, text, sel, groups))
            details = sel.details() if sel and groups else ""
            if details:
                self.inbox.put(lambda: ticket == self._ticket and self.info.configure(text=f"{sel.title}   {sel.subtitle} · {details}"))
        threading.Thread(target=look, daemon=True).start()

    def _show_source(self, ticket: int, text: str, sel: session.Selection, groups: list) -> None:
        if ticket != self._ticket:
            return
        self.selection, self.groups = (sel, groups) if groups else (None, [])
        self._show_work(bool(groups))
        if groups:
            self.info.configure(text=f"{sel.title}   {sel.subtitle}")
            if self.search.get():  # clearing an empty field would remove its hint
                self.search.delete(0, "end")
            self._fill_targets()
        elif sel:
            self.info.configure(text=f"morph does not know what to do with .{sel.src} files.")
        else:
            self.info.configure(text="There is no file with that name." if text.strip() else "")

    def _focus_search(self) -> None:
        if self.selection:
            self.search.focus_set()

    def _fill_targets(self) -> None:
        if not self.selection:
            return
        query = self.search.get().strip().lower().lstrip(".")
        table = self.targets
        table.delete(*table.get_children())
        first, seen = "", set()
        for title, targets in self.groups:
            hits = [t for t in targets if not query or ((t.fmt.startswith(query) or query in t.title.lower()) and t.fmt not in seen)]
            if not hits:
                continue
            table.insert("", "end", text="", values=(title,), tags=("group",))
            for t in hits:
                seen.add(t.fmt)
                extra = "  (needs a tool)" if t.missing else f"  ({t.files} files)" if t.files < len(self.selection.files) else ""
                item = table.insert("", "end", iid=f"{title}|{t.fmt}", text=t.fmt, values=(t.title + extra,), tags=("dim",) if t.missing else ())
                if not first or t.fmt == query:
                    first = item
        if first:
            table.selection_set(first)
            table.focus(first)
            table.see(first)

    def _target_selected(self) -> None:
        chosen = self.targets.selection()
        if not chosen or "|" not in chosen[0] or not self.selection:
            return
        self.fmt = chosen[0].split("|", 1)[1]
        self.routes = self.selection.routes(self.fmt)
        if len(self.routes) > 1:
            self.route.configure(values=[label for label, _ in self.routes])
            self.route.set(self.routes[0][0])
            self.route_label.grid()
            self.route.grid()
        else:
            self.route_label.grid_remove()
            self.route.grid_remove()
        if self.selection.can_combine(self.fmt):
            self.combine_var.set(self.fmt in ("pdf", "xlsx", "zip"))
            self.combine_box.grid()
        else:
            self.combine_var.set(False)
            self.combine_box.grid_remove()
        self._output_auto = self.output_var.get()  # a new format gets a new suggested name
        self._refresh_plan()
        if self.cancel_event is None:
            self._set_status("")
            self.after_row.grid_remove()

    def _picked_route(self) -> Optional[list[ConverterSpec]]:
        """The picked method, or None for automatic (which may fall back to others)."""
        labels = [label for label, _ in self.routes]
        i = labels.index(self.route.get()) if len(labels) > 1 and self.route.get() in labels else 0
        return self.routes[i][1] if i else None

    def _refresh_plan(self) -> None:
        sel, fmt = self.selection, self.fmt
        if not (sel and fmt):
            return
        shown = self._picked_route() or (self.routes[0][1] if self.routes else None)
        quality, notes = sel.about(fmt, shown)
        self.heading.configure(text=f"{sel.title if len(sel.title) < 44 else sel.title[:41] + '…'} → {fmt}")
        self.note.configure(text=" ".join(f"{n[:1].upper()}{n[1:]}." for n in [quality, *notes]))
        combine = self.combine_var.get()
        self.output_label.configure(text="Save as" if sel.single or combine else "Save in folder")
        if self.output_var.get() == self._output_auto:
            self._output_auto = str(sel.default_output(fmt, combine=combine))
            self.output_var.set(self._output_auto)
        for child in self.options_box.winfo_children():
            child.destroy()
        self.fields = [_Field(self.options_box, o) for o in sel.options(fmt, shown)]
        for i, f in enumerate(self.fields):
            f.grid(row=i, column=0, sticky="ew", pady=(0, 12))
        self.options_label.grid() if self.fields else self.options_label.grid_remove()

    def _choose_output(self) -> None:
        if not (self.selection and self.fmt):
            return
        current = Path(self.output_var.get() or ".")
        if self.selection.single or self.combine_var.get():
            name = filedialog.asksaveasfilename(parent=self, initialdir=current.parent, initialfile=current.name, defaultextension=current.suffix,
                                                confirmoverwrite=False)
        else:
            name = filedialog.askdirectory(parent=self, initialdir=current)
        if name:
            self.output_var.set(str(Path(name)))

    def _set_status(self, text: str, colour: Any = MUTED) -> None:
        self.status.configure(text=text, text_color=colour)

    def convert(self) -> None:
        if self.cancel_event is not None:
            self.stop()
            return
        if not (self.selection and self.fmt):
            return
        options: dict[str, Any] = {}
        for f in self.fields:
            value, problem = f.value()
            if problem:
                self._set_status(problem, BAD)
                return
            if value is not None:
                options[f.opt.name] = value
        cancel = self.cancel_event = threading.Event()
        self.go.configure(text="Stop")
        self.after_row.grid_remove()
        self.bar.grid(row=0, column=1, sticky="ew", padx=(16, 0))
        self.bar.configure(mode="indeterminate")
        self.bar.start()
        self._set_status("Starting")
        sel, fmt, output = self.selection, self.fmt, Path(self.output_var.get().strip().strip('"')).expanduser()
        kw = {"route": self._picked_route(), "options": options, "combine": self.combine_var.get(), "if_exists": _EXISTS[self.exists.get()],
              "cancel": cancel, "on_update": lambda u: self.inbox.put(lambda: self._progress(u))}

        def work() -> None:
            outcome = session.run(sel, fmt, output, **kw)
            self.inbox.put(lambda: self._finished(outcome))
        threading.Thread(target=work, daemon=True).start()

    def stop(self) -> None:
        if self.cancel_event is not None:
            self.cancel_event.set()
            self._set_status("Stopping")

    def _progress(self, u: session.Update) -> None:
        if self.cancel_event is None or self.cancel_event.is_set():
            return
        if u.fraction is None:
            if self.bar.cget("mode") != "indeterminate":
                self.bar.configure(mode="indeterminate")
                self.bar.start()
        else:
            if self.bar.cget("mode") != "determinate":
                self.bar.stop()
                self.bar.configure(mode="determinate")
            self.bar.set(u.fraction)
        self._set_status(u.text)

    def _finished(self, outcome: session.Outcome) -> None:
        self.cancel_event, self.outcome = None, outcome
        self.go.configure(text="Convert")
        self.bar.stop()
        self.bar.grid_remove()
        lines = []
        if outcome.cancelled:
            lines.append("Stopped. Nothing was left half-written.")
        elif outcome.outputs:
            more = f" and {len(outcome.outputs) - 1} more" if len(outcome.outputs) > 1 else ""
            lines.append(f"Saved {outcome.outputs[0].name}{more}   {outcome.summary} · {uih.fmt_elapsed(outcome.elapsed)}")
        elif not outcome.errors:
            lines.append(outcome.summary or "Nothing needed converting.")
        lines += [f"{name}: {' '.join(error.split())[:260]}" for name, error in outcome.errors[:4]]
        lines += outcome.warnings[:3]
        self._set_status("\n".join(lines), BAD if outcome.errors else GOOD if outcome.outputs else MUTED)
        if outcome.outputs:
            self.after_row.grid(row=0, column=1, sticky="w", padx=(16, 0))

    def _open(self) -> None:
        if self.outcome and self.outcome.outputs and self.outcome.outputs[0].exists():
            open_path(self.outcome.outputs[0])

    def _show(self) -> None:
        if self.outcome and self.outcome.outputs:
            open_path(self.outcome.outputs[0].parent)

    def undo(self) -> None:
        if self.cancel_event is not None:
            return
        changed, kept, entries = uih.delete_undo_targets()
        self.after_row.grid_remove()
        self._set_status("There is nothing to undo." if not entries else
                         f"Undid the last operation ({changed} file{'s' * (changed != 1)})." + (f" Kept {kept} you changed since." if kept else ""))
        self._fill_history()

    # ── history and tools ──

    def _tab_changed(self) -> None:
        if self.tabs.get() == "History":
            self._fill_history()
        elif self.tabs.get() == "Tools":
            self._fill_tools()

    def _build_history(self, tab: Any) -> None:
        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(fill="x", pady=(8, 10))
        ctk.CTkLabel(row, text="Double-click a row to open the result.", font=(SANS, 13), text_color=MUTED).pack(side="left")
        _button(row, "Undo last", self.undo).pack(side="right")
        self.history = self._table(tab, {"When": 90, "File": 260, "Became": 80, "Time": 80, "Result": 320})
        self.history.frame.pack(fill="both", expand=True)  # type: ignore[attr-defined]
        self.history.bind("<Double-1>", lambda _e: self._open_history())
        self._history_paths: dict[str, Path] = {}

    def _fill_history(self) -> None:
        self.history.delete(*self.history.get_children())
        self._history_paths.clear()
        for e in reversed(hist_mod.read_entries(limit=300)):
            result = Path(e.dst_path).name if e.success else " ".join((e.error or "failed").split())[:120]
            item = self.history.insert("", "end", values=(uih.fmt_ago(e.ts), Path(e.src_path).name, e.dst_fmt, uih.fmt_elapsed(e.elapsed_s), result),
                                       tags=() if e.success else ("bad",))
            self._history_paths[item] = Path(e.dst_path)

    def _open_history(self) -> None:
        for item in self.history.selection():
            if self._history_paths[item].exists():
                open_path(self._history_paths[item])

    def _build_tools(self, tab: Any) -> None:
        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(fill="x", pady=(8, 10))
        self.tools_note = ctk.CTkLabel(row, text="Programs that let morph do more.", font=(SANS, 13), text_color=MUTED)
        self.tools_note.pack(side="left")
        self.install_button = _button(row, "Install selected", self._install, width=130)
        self.install_button.pack(side="right")
        self.tools = self._table(tab, {"Tool": 200, "Status": 120, "What it adds": 480})
        self.tools.frame.pack(fill="both", expand=True)  # type: ignore[attr-defined]

    def _fill_tools(self) -> None:
        def look() -> None:
            rows = [(n, deps.check(n).installed, adds) for n, adds in deps.UNLOCKS.items() if n in registry.known_binaries()]
            self.inbox.put(lambda: show(sorted(rows, key=lambda r: r[1])))

        def show(rows: list) -> None:
            self.tools.delete(*self.tools.get_children())
            for name, ready, adds in rows:
                self.tools.insert("", "end", iid=name, values=(uih.tool_name(name), "installed" if ready else "not installed", adds[:1].upper() + adds[1:]),
                                  tags=("good",) if ready else ())
        threading.Thread(target=look, daemon=True).start()

    def _install(self) -> None:
        chosen = self.tools.selection()
        if not chosen:
            self.tools_note.configure(text="Select a tool first.")
            return
        name = chosen[0]
        status = deps.check(name)
        if status.installed:
            self.tools_note.configure(text=f"{uih.tool_name(name)} is already installed.")
            return
        if not status.install_argv:
            self.tools_note.configure(text=f"No package manager was found. Install {uih.tool_name(name)} from its website.")
            return
        from tkinter import messagebox

        if not messagebox.askokcancel("Install", f"morph will run:\n\n{status.install_cmd}", parent=self):
            return
        self.install_button.configure(state="disabled")

        def work() -> None:
            ok = uih.run_install_argv(status.install_argv or [], name, lambda line: self.inbox.put(
                lambda: line.strip() and self.tools_note.configure(text=line.strip()[:110])))
            deps.refresh()
            self.inbox.put(lambda: done(ok))

        def done(ok: bool) -> None:
            self.install_button.configure(state="normal")
            self.tools_note.configure(text=f"{uih.tool_name(name)} is ready." if ok else f"{uih.tool_name(name)} could not be installed. Try: {status.install_cmd}")
            self._fill_tools()
            self._load()
        threading.Thread(target=work, daemon=True).start()


def run_gui(paths: Optional[list[str]] = None) -> None:
    ctk.set_appearance_mode("system")
    App(paths).mainloop()


if __name__ == "__main__":
    run_gui()
