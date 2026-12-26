"""
gui.py — CustomTkinter desktop interface for morph, powered by morph.engine.

Features:
  • Convert panel: file or URL, route/backend switcher (e.g. OCR vs QR,
    WeasyPrint vs Pandoc), lossiness badge, caveats, live command/details
    transparency toggle, inline option validation, SHA-256 verify, Cancel.
  • Batch panel: powered by morph.batch (collision detection, dep checks,
    atomic writes, history logging, error summary, Cancel).
  • Pack panel: bundle files/folders into zip / 7z / tar.* with strip-top-level.
  • History panel: shows all CLI/TUI/GUI/Batch runs with safe Undo.
  • Formats panel: searchable family & route explorer.
  • Deps & Doctor panel: version/path/health probes + safe argv installer (NO shell=True).
"""

from __future__ import annotations

import queue
import tarfile
import threading
import zipfile
from pathlib import Path
from typing import Optional

import customtkinter as ctk
from tkinter import filedialog

from . import batch as batch_mod
from . import converters  # noqa: F401
from . import deps as dep_mod
from . import engine
from . import history as hist_mod
from . import ui_helpers as uih
from .registry import ConverterSpec, detect_format, registry

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _HAS_DND = True
except Exception:
    DND_FILES = None
    TkinterDnD = None
    _HAS_DND = False


def _parse_drop_paths(app, raw_data: str) -> list[str]:
    """Safely parse TkDnD dropped file paths (handles spaces/braces on Windows & Unix)."""
    try:
        return [p for p in app.tk.splitlist(raw_data) if p]
    except Exception:
        return [raw_data.strip("{} ")] if raw_data.strip() else []


_BaseApp = (type("CTkDnD", (ctk.CTk, TkinterDnD.DnDWrapper), {}) if _HAS_DND else ctk.CTk)

# ── Palette ───────────────────────────────────────────────────────────────────
BG      = "#0A0A0A"
SURFACE = "#111111"
CARD    = "#161616"
BORDER  = "#252525"
ACCENT  = "#00FF94"
ACCENT2 = "#7C3AED"
RED     = "#FF3B3B"
YELLOW  = "#FFD60A"
TEXT    = "#F0F0F0"
MUTED   = "#666666"
MUTED2  = "#999999"
SANS, MONO = uih.ui_fonts()

FAMILY_ICONS = {
    "document": "📄", "audio": "🎵", "video": "🎬",
    "image": "🖼", "data": "📊", "archive": "📦",
    "font": "🔤", "ebook": "📖", "web": "🌐",
    "ocr": "🔍", "subtitle": "💬", "3d_model": "🧊",
}
FAMILY_COLORS = {
    "document": "#4FC3F7", "audio": "#81C784", "video": "#CE93D8",
    "image": "#FFD54F", "data": "#64B5F6", "archive": "#FF8A65",
    "font": "#4DB6AC", "ebook": "#A5D6A7", "web": "#80DEEA",
    "ocr": "#F48FB1", "subtitle": "#FFE082", "3d_model": "#90CAF9",
}


def divider(parent) -> ctk.CTkFrame:
    return ctk.CTkFrame(parent, height=1, fg_color=BORDER, corner_radius=0)


def badge(parent, text: str, color: str = ACCENT) -> ctk.CTkFrame:
    f = ctk.CTkFrame(parent, fg_color=color, corner_radius=3, height=18)
    ctk.CTkLabel(f, text=text.upper(), font=(SANS, 9, "bold"), text_color=BG).pack(padx=7, pady=1)
    return f


def sec_title(parent, text: str) -> ctk.CTkLabel:
    return ctk.CTkLabel(parent, text=text.upper(), font=(SANS, 11, "bold"), text_color=MUTED2, anchor="w")


def accent_btn(parent, label: str, command, icon: str = "") -> ctk.CTkButton:
    return ctk.CTkButton(
        parent, text=f"{icon} {label}".strip(), command=command,
        font=(SANS, 13, "bold"), fg_color=ACCENT, text_color=BG,
        hover_color="#00D27A", corner_radius=4, height=38,
    )


def ghost_btn(parent, label: str, command, icon: str = "") -> ctk.CTkButton:
    return ctk.CTkButton(
        parent, text=f"{icon} {label}".strip(), command=command,
        font=(SANS, 12), fg_color="transparent", text_color=MUTED2,
        border_width=1, border_color=BORDER, hover_color=SURFACE, corner_radius=4, height=34,
    )


def icon_btn(parent, text: str, command, color: str = MUTED2) -> ctk.CTkButton:
    return ctk.CTkButton(
        parent, text=text, command=command,
        font=(SANS, 14), fg_color="transparent", text_color=color,
        hover_color=SURFACE, width=32, height=32, corner_radius=4,
    )


def _append_log(textbox: ctk.CTkTextbox, line: str) -> None:
    textbox.configure(state="normal")
    textbox.insert("end", line + "\n")
    textbox.see("end")
    textbox.configure(state="disabled")


# ══════════════════════════════════════════════════════════════════════════════
# CONVERT PANEL
# ══════════════════════════════════════════════════════════════════════════════

class ConvertPanel(ctk.CTkScrollableFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color="transparent")
        self.notify = notify_cb
        self.input_ref: Optional[str] = None
        self.output_path: Optional[str] = None
        self.converting = False
        self._selected_fmt: Optional[str] = None
        self._route_choices: list[list[ConverterSpec]] = []
        self._current_plan: Optional[engine.ConversionPlan] = None
        self._cancel_event: Optional[threading.Event] = None
        self._queue: queue.Queue = queue.Queue()
        self._fmt_btns: list = []
        self._dyn_opt_widgets: dict = {}

        self._build_ui()
        self._poll_queue()

    def _build_ui(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(hdr, text="⚡ CONVERT", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        badge(hdr, "ENGINE v2", ACCENT2).pack(side="right")
        divider(self).pack(fill="x", pady=(0, 16))

        sec_title(self, "SOURCE FILE OR URL").pack(fill="x", pady=(0, 5))
        in_row = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=6)
        in_row.pack(fill="x", pady=(0, 16))
        self._in_entry = ctk.CTkEntry(in_row, placeholder_text="Pick a file or paste https://…", font=(MONO, 12), fg_color="transparent", border_width=0)
        self._in_entry.pack(side="left", padx=10, pady=8, fill="x", expand=True)
        self._in_entry.bind("<Return>", lambda _e: self._commit_input_text())
        ghost_btn(in_row, "Load", self._commit_input_text).pack(side="right", padx=(0, 6))
        icon_btn(in_row, "📂", self._pick_src, ACCENT).pack(side="right", padx=(0, 4))

        sec_title(self, "TARGET FORMAT").pack(fill="x", pady=(0, 5))
        self._fmt_scroll = ctk.CTkScrollableFrame(self, fg_color=SURFACE, border_width=1, border_color=BORDER, corner_radius=6, height=160)
        self._fmt_scroll.pack(fill="x", pady=(0, 8))

        route_card = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=6)
        route_card.pack(fill="x", pady=(0, 14))
        self._route_lbl = ctk.CTkLabel(route_card, text="Select a source and target format.", font=(MONO, 11), text_color=MUTED2, anchor="w")
        self._route_lbl.pack(fill="x", padx=12, pady=(8, 4))
        self._caveat_lbl = ctk.CTkLabel(route_card, text="", font=(SANS, 11), text_color=YELLOW, anchor="w")
        self._caveat_lbl.pack(fill="x", padx=12, pady=(0, 4))
        self._route_menu = ctk.CTkOptionMenu(route_card, values=["default"], command=self._on_route_selected, fg_color=SURFACE, button_color=BORDER)

        sec_title(self, "OUTPUT FILE").pack(fill="x", pady=(0, 5))
        out_card = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=6)
        out_card.pack(fill="x", pady=(0, 14))
        self._output_lbl = ctk.CTkLabel(out_card, text="Same directory, auto name", font=(MONO, 12), text_color=MUTED2)
        self._output_lbl.pack(side="left", padx=12, pady=10, fill="x", expand=True)
        icon_btn(out_card, "✏", self._pick_dst, MUTED2).pack(side="right", padx=8)

        sec_title(self, "OPTIONS").pack(fill="x", pady=(0, 5))
        self._dyn_opts_f = ctk.CTkScrollableFrame(self, fg_color="transparent", height=110)
        self._dyn_opts_f.pack(fill="x", pady=(0, 8))

        sw_row = ctk.CTkFrame(self, fg_color="transparent")
        sw_row.pack(fill="x", pady=(0, 10))
        self._verify_sw = ctk.CTkSwitch(sw_row, text="Verify SHA-256", font=(SANS, 12), progress_color=ACCENT, text_color=MUTED2)
        self._verify_sw.pack(side="left", padx=(0, 18))
        self._dry_sw = ctk.CTkSwitch(sw_row, text="Dry-run", font=(SANS, 12), progress_color=ACCENT2, text_color=MUTED2)
        self._dry_sw.pack(side="left", padx=(0, 18))
        self._cmd_sw = ctk.CTkSwitch(sw_row, text="Show commands", font=(SANS, 12), progress_color=ACCENT, text_color=MUTED2)
        self._cmd_sw.select()
        self._cmd_sw.pack(side="left")

        self._prog = ctk.CTkProgressBar(self, progress_color=ACCENT, fg_color=BORDER, height=5)
        self._prog.set(0)
        self._status = ctk.CTkLabel(self, text="", font=(MONO, 12), text_color=MUTED2, anchor="w")
        self._status.pack(fill="x", pady=(4, 4))
        self._log_box = ctk.CTkTextbox(self, font=(MONO, 11), fg_color=SURFACE, border_width=1, border_color=BORDER, height=110, state="disabled")
        self._log_box.pack(fill="x", pady=(0, 10))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x")
        self._cancel_btn = ghost_btn(btn_row, "Cancel", self._do_cancel, "⏹")
        self._cancel_btn.configure(state="disabled")
        self._cancel_btn.pack(side="left")
        self._convert_btn = accent_btn(btn_row, "CONVERT", self._do_convert, "⚡")
        self._convert_btn.pack(side="right")

    def _pick_src(self):
        path = filedialog.askopenfilename(title="Select input file")
        if path:
            self._in_entry.delete(0, "end")
            self._in_entry.insert(0, path)
            self._commit_input_text()

    def _commit_input_text(self):
        txt = self._in_entry.get().strip()
        if not txt:
            return
        self.input_ref = txt
        self.output_path = None
        self._output_lbl.configure(text="Same directory, auto name", text_color=MUTED2)
        self._refresh_formats()

    def _pick_dst(self):
        if not self.input_ref or not self._selected_fmt:
            self.notify("Select source and format first", error=True)
            return
        is_url = self.input_ref.lower().startswith(("http://", "https://"))
        stem = "output" if is_url else Path(self.input_ref).stem
        path = filedialog.asksaveasfilename(title="Save output as", initialfile=f"{stem}.{self._selected_fmt}", defaultextension=f".{self._selected_fmt}")
        if path:
            self.output_path = path
            self._output_lbl.configure(text=Path(path).name, text_color=TEXT)

    def _refresh_formats(self):
        for w in self._fmt_scroll.winfo_children():
            w.destroy()
        self._fmt_btns.clear()
        self._selected_fmt = None
        self._current_plan = None
        self._route_menu.pack_forget()
        if not self.input_ref:
            return
        src = engine.format_of(self.input_ref)
        targets = registry.reachable_targets(src)
        by_family: dict[str, list[str]] = {}
        for fmt, path in targets.items():
            by_family.setdefault(path[-1].family, []).append(fmt)

        for fam in sorted(by_family):
            col = FAMILY_COLORS.get(fam, MUTED2)
            icon = FAMILY_ICONS.get(fam, "⚙")
            ctk.CTkLabel(self._fmt_scroll, text=f"{icon}  {fam.upper()}", font=(SANS, 10, "bold"), text_color=col).pack(anchor="w", pady=(6, 3))
            wrap = ctk.CTkFrame(self._fmt_scroll, fg_color="transparent")
            wrap.pack(fill="x")
            for idx, fmt in enumerate(sorted(by_family[fam])):
                btn = ctk.CTkButton(
                    wrap, text=f".{fmt}", font=(MONO, 11), width=62, height=28,
                    fg_color=SURFACE, text_color=TEXT, border_width=1, border_color=BORDER,
                    hover_color="#0D2B1E", command=lambda f=fmt: self._pick_fmt(f),
                )
                btn.grid(row=idx // 9, column=idx % 9, padx=2, pady=2)
                btn._fmt = fmt
                self._fmt_btns.append(btn)

    def _pick_fmt(self, fmt: str):
        self._selected_fmt = fmt
        for btn in self._fmt_btns:
            btn.configure(border_color=ACCENT if btn._fmt == fmt else BORDER, fg_color="#0D2B1E" if btn._fmt == fmt else SURFACE)
        self._load_plan(fmt)

    def _load_plan(self, dst_fmt: str, *, backend: Optional[str] = None, intent: Optional[str] = None):
        if not self.input_ref:
            return
        is_url = self.input_ref.lower().startswith(("http://", "https://"))
        out = Path(self.output_path) if self.output_path else (
            Path(f"output.{dst_fmt}") if is_url else Path(self.input_ref).with_suffix(f".{dst_fmt}")
        )
        plan = engine.plan_conversion(self.input_ref, out, dst_fmt=dst_fmt, backend=backend, intent=intent)
        if plan is None:
            self._route_lbl.configure(text=f"No route to .{dst_fmt}")
            return
        self._current_plan = plan
        loss = uih.lossiness_label(plan.lossiness)
        self._route_lbl.configure(text=f"{plan.hop_str}   [{', '.join(plan.backends)}]   ({loss})", text_color=TEXT)
        caveats = list(plan.caveats)
        missing = [b for b in plan.required_binaries if not dep_mod.is_installed(b)]
        if missing:
            caveats.append(f"Missing tool(s): {', '.join(missing)} (open Deps tab to install)")
        self._caveat_lbl.configure(text=("⚠ " + " · ".join(caveats)) if caveats else "")

        if backend is None and intent is None:
            self._route_choices = [plan.path] + plan.alternatives
            if len(self._route_choices) > 1:
                labels = [uih.route_label(plan.src_fmt, ch) for ch in self._route_choices]
                self._route_menu.configure(values=labels)
                self._route_menu.set(labels[0])
                self._route_menu.pack(fill="x", padx=12, pady=(0, 8))
            else:
                self._route_menu.pack_forget()

        for w in self._dyn_opts_f.winfo_children():
            w.destroy()
        self._dyn_opt_widgets.clear()
        for opt in plan.combined_options:
            row = ctk.CTkFrame(self._dyn_opts_f, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=opt.flags[-1], font=(MONO, 11), text_color=MUTED2, width=130, anchor="w").pack(side="left")
            init = plan.default_options.get(opt.name, opt.default)
            if opt.action in ("store_true", "store_false"):
                sw = ctk.CTkSwitch(row, text="", progress_color=ACCENT, width=40)
                if (bool(init) if opt.action == "store_true" else not bool(init)):
                    sw.select()
                sw.pack(side="left")
                self._dyn_opt_widgets[opt.name] = (sw, "switch", opt)
            else:
                en = ctk.CTkEntry(row, placeholder_text=str(init) if init is not None else "", font=(MONO, 11), fg_color=SURFACE, border_color=BORDER, height=26)
                en.pack(side="left", fill="x", expand=True)
                self._dyn_opt_widgets[opt.name] = (en, "entry", opt)
            ctk.CTkLabel(row, text=opt.help, font=(SANS, 10), text_color=MUTED).pack(side="left", padx=(8, 0))

    def _on_route_selected(self, label: str):
        if not self._selected_fmt:
            return
        for ch in self._route_choices:
            if uih.route_label(self._current_plan.src_fmt, ch) == label:
                self._load_plan(
                    self._selected_fmt,
                    backend=ch[0].backend if len(ch) == 1 else None,
                    intent=ch[0].intent if len(ch) == 1 else None,
                )
                break

    def _do_cancel(self):
        if self._cancel_event:
            self._cancel_event.set()
            _append_log(self._log_box, "⏹ Cancelling…")

    def _poll_queue(self):
        try:
            while True:
                msg = self._queue.get_nowait()
                mt = msg["type"]
                if mt == "log":
                    _append_log(self._log_box, msg["text"])
                elif mt == "status":
                    self._status.configure(text=msg["text"], text_color=msg.get("color", MUTED2))
                elif mt == "prog":
                    self._prog.set(msg["val"])
                elif mt == "done":
                    self.converting = False
                    self._convert_btn.configure(state="normal")
                    self._cancel_btn.configure(state="disabled")
                    self._prog.pack_forget()
                    self._status.configure(text=msg["text"], text_color=msg["color"])
                    self.notify(msg["text"], error=not msg["ok"])
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _do_convert(self):
        if not self._current_plan or self.converting:
            self.notify("Select source and format first", error=True)
            return

        dyn_opts: dict = {}
        for name, (w, wtype, opt) in self._dyn_opt_widgets.items():
            raw = (w.get() == 1) if wtype == "switch" else w.get()
            val, err = uih.parse_option_value(opt, raw)
            if err:
                self.notify(err, error=True)
                return
            dyn_opts[name] = val

        missing = [b for b in self._current_plan.required_binaries if not dep_mod.is_installed(b)]
        if missing and not self._dry_sw.get():
            self.notify(f"Missing required tool(s): {', '.join(missing)}. Open Deps tab.", error=True)
            return

        self.converting = True
        self._convert_btn.configure(state="disabled")
        self._cancel_btn.configure(state="normal")
        self._prog.pack(fill="x", pady=(4, 2), before=self._status)
        self._prog.set(0)
        self._log_box.configure(state="normal")
        self._log_box.delete("1.0", "end")
        self._log_box.configure(state="disabled")

        self._cancel_event = threading.Event()
        plan = self._current_plan
        show_cmds = bool(self._cmd_sw.get())
        verify = bool(self._verify_sw.get())
        dry = bool(self._dry_sw.get())

        def worker():
            def on_ev(ev: engine.EngineEvent):
                if ev.kind == "hop_started":
                    self._queue.put({"type": "status", "text": ev.message})
                    self._queue.put({"type": "log", "text": f"▶ {ev.message}"})
                elif ev.kind == "hop_command" and show_cmds:
                    self._queue.put({"type": "log", "text": f"  $ {ev.message}"})
                elif ev.kind == "hop_warning":
                    self._queue.put({"type": "log", "text": f"  ⚠ {ev.message}"})
                elif ev.kind == "hop_progress" and ev.progress is not None:
                    self._queue.put({"type": "prog", "val": ev.progress})

            report = engine.execute_plan(
                plan, dyn_opts,
                on_event=on_ev,
                cancel_event=self._cancel_event,
                verify=verify,
                dry_run=dry,
                record_history=not dry,
                mode="gui",
            )
            if report.dry_run:
                self._queue.put({"type": "done", "ok": True, "text": f"[DRY RUN] {plan.hop_str}", "color": ACCENT})
            elif report.success:
                names = ", ".join(p.name for p in report.outputs)
                sha_note = f"  sha256:{report.sha256[:10]}" if report.sha256 else ""
                self._queue.put({"type": "done", "ok": True, "text": f"✓ {names} ({uih.fmt_size(report.output_size)}){sha_note}", "color": ACCENT})
            else:
                self._queue.put({"type": "log", "text": f"✗ {report.error}"})
                self._queue.put({"type": "done", "ok": False, "text": (report.error or "Failed").splitlines()[0][:80], "color": RED})

        threading.Thread(target=worker, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
# BATCH PANEL (powered by morph.batch)
# ══════════════════════════════════════════════════════════════════════════════

class BatchPanel(ctk.CTkScrollableFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color="transparent")
        self.notify = notify_cb
        self._files: list[Path] = []
        self._running = False
        self._cancel_event: Optional[threading.Event] = None
        self._queue: queue.Queue = queue.Queue()
        self._build_ui()
        self._poll_queue()

    def _build_ui(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(hdr, text="📦 BATCH", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        badge(hdr, "PARALLEL", ACCENT).pack(side="right")
        divider(self).pack(fill="x", pady=(0, 16))

        fh = ctk.CTkFrame(self, fg_color="transparent")
        fh.pack(fill="x", pady=(0, 5))
        sec_title(fh, "FILES").pack(side="left")
        icon_btn(fh, "➕", self._pick_files, ACCENT).pack(side="right")
        self._file_scroll = ctk.CTkScrollableFrame(self, fg_color=SURFACE, border_width=1, border_color=BORDER, corner_radius=6, height=160)
        self._file_scroll.pack(fill="x", pady=(0, 14))

        sec_title(self, "TARGET FORMAT").pack(fill="x", pady=(0, 5))
        self._fmt_tf = ctk.CTkEntry(self, placeholder_text="e.g. mp3, pdf, webp", font=(MONO, 12), fg_color=SURFACE, border_color=BORDER)
        self._fmt_tf.pack(fill="x", pady=(0, 12))

        sec_title(self, "WORKERS").pack(fill="x", pady=(0, 5))
        wf = ctk.CTkFrame(self, fg_color="transparent")
        wf.pack(fill="x", pady=(0, 12))
        self._workers_sl = ctk.CTkSlider(wf, from_=1, to=16, number_of_steps=15, progress_color=ACCENT, button_color=ACCENT)
        self._workers_sl.set(4)
        self._workers_sl.pack(side="left", expand=True, fill="x", padx=(0, 10))
        self._workers_lbl = ctk.CTkLabel(wf, text="4", font=(MONO, 12), text_color=TEXT)
        self._workers_lbl.pack(side="right")
        self._workers_sl.configure(command=lambda v: self._workers_lbl.configure(text=str(int(v))))

        opt_row = ctk.CTkFrame(self, fg_color="transparent")
        opt_row.pack(fill="x", pady=(0, 10))
        self._skip_sw = ctk.CTkSwitch(opt_row, text="Skip existing", font=(SANS, 12), progress_color=ACCENT, text_color=MUTED2)
        self._skip_sw.select()
        self._skip_sw.pack(side="left", padx=(0, 18))
        self._verify_sw = ctk.CTkSwitch(opt_row, text="Verify SHA-256", font=(SANS, 12), progress_color=ACCENT2, text_color=MUTED2)
        self._verify_sw.pack(side="left")

        self._prog = ctk.CTkProgressBar(self, progress_color=ACCENT, fg_color=BORDER, height=5)
        self._prog.set(0)
        self._log_tf = ctk.CTkTextbox(self, font=(MONO, 11), fg_color=SURFACE, border_width=1, border_color=BORDER, height=150, state="disabled")
        self._log_tf.pack(fill="x", pady=(6, 12))

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.pack(fill="x")
        ghost_btn(actions, "Clear", self._do_clear, "🗑").pack(side="left")
        self._cancel_btn = ghost_btn(actions, "Cancel", self._do_cancel, "⏹")
        self._cancel_btn.configure(state="disabled")
        self._cancel_btn.pack(side="left", padx=8)
        self._start_btn = accent_btn(actions, "START BATCH", self._do_start, "▶")
        self._start_btn.pack(side="right")

    def _pick_files(self):
        for f in filedialog.askopenfilenames(title="Select files for batch"):
            p = Path(f)
            if p not in self._files:
                self._files.append(p)
        self._refresh_list()

    def _refresh_list(self):
        for w in self._file_scroll.winfo_children():
            w.destroy()
        for p in self._files:
            row = ctk.CTkFrame(self._file_scroll, fg_color=CARD, corner_radius=3)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=detect_format(p).upper(), font=(MONO, 10), text_color=MUTED2, width=48).pack(side="left", padx=6)
            ctk.CTkLabel(row, text=p.name, font=(MONO, 11), text_color=TEXT).pack(side="left", padx=4, expand=True, anchor="w")
            ctk.CTkLabel(row, text=uih.fmt_size(p.stat().st_size) if p.exists() else "", font=(MONO, 10), text_color=MUTED).pack(side="right", padx=6)

    def _do_clear(self):
        self._files.clear()
        self._refresh_list()
        self._log_tf.configure(state="normal")
        self._log_tf.delete("1.0", "end")
        self._log_tf.configure(state="disabled")

    def _do_cancel(self):
        if self._cancel_event:
            self._cancel_event.set()
            _append_log(self._log_tf, "⏹ Cancelling remaining jobs…")

    def _poll_queue(self):
        try:
            while True:
                msg = self._queue.get_nowait()
                if msg["type"] == "log":
                    _append_log(self._log_tf, msg["text"])
                elif msg["type"] == "prog":
                    self._prog.set(msg["val"])
                elif msg["type"] == "done":
                    self._running = False
                    self._start_btn.configure(state="normal")
                    self._cancel_btn.configure(state="disabled")
                    self._prog.pack_forget()
                    self.notify(msg["text"], error=not msg["ok"])
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _do_start(self):
        if not self._files or self._running:
            self.notify("Add files first", error=True)
            return
        target = self._fmt_tf.get().strip().lower().lstrip(".")
        if not target or target not in registry.all_formats():
            self.notify(f"Unknown target format: {target!r}", error=True)
            return

        self._running = True
        self._start_btn.configure(state="disabled")
        self._cancel_btn.configure(state="normal")
        self._prog.pack(fill="x", pady=(0, 6), before=self._log_tf)
        self._prog.set(0)
        self._cancel_event = threading.Event()
        skip = bool(self._skip_sw.get())
        verify = bool(self._verify_sw.get())
        workers = int(self._workers_sl.get())
        files = list(self._files)

        def worker():
            from concurrent.futures import ThreadPoolExecutor, as_completed
            jobs = batch_mod.collect_inputs([str(p) for p in files], target, skip_existing=skip)
            collisions = batch_mod.detect_collisions(jobs)
            if collisions:
                self._queue.put({"type": "log", "text": f"⚠ {len(collisions)} output filename collision(s) detected."})
            waiting = [j for j in jobs if j.state == batch_mod.JobState.WAITING]
            if not waiting:
                self._queue.put({"type": "done", "ok": False, "text": "Nothing to convert"})
                return
            lock = threading.Lock()
            batch_id = hist_mod.generate_batch_id()
            done = 0
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futs = {
                    ex.submit(
                        batch_mod._convert_one, j, {}, lock,
                        batch_id=batch_id, verify=verify, mode="gui",
                        cancel_event=self._cancel_event,
                    ): j for j in waiting
                }
                for fut in as_completed(futs):
                    j = fut.result()
                    done += 1
                    self._queue.put({"type": "prog", "val": done / len(waiting)})
                    if j.state == batch_mod.JobState.DONE:
                        self._queue.put({"type": "log", "text": f"✓ {j.input_path.name} → {', '.join(p.name for p in j.outputs)}"})
                    else:
                        self._queue.put({"type": "log", "text": f"✗ {j.input_path.name}: {j.error}"})
            ok = sum(1 for j in waiting if j.state == batch_mod.JobState.DONE)
            self._queue.put({"type": "done", "ok": ok == len(waiting), "text": f"Batch done: {ok}/{len(waiting)} converted"})

        threading.Thread(target=worker, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
# PACK PANEL
# ══════════════════════════════════════════════════════════════════════════════

class PackPanel(ctk.CTkFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color=BG)
        self.notify = notify_cb
        self._files: list[Path] = []
        self._build_ui()

    def _build_ui(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(hdr, text="🗜 PACK", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        badge(hdr, "ARCHIVES", ACCENT2).pack(side="right")
        divider(self).pack(fill="x", pady=(0, 14))

        fh = ctk.CTkFrame(self, fg_color="transparent")
        fh.pack(fill="x", pady=(0, 5))
        sec_title(fh, "FILES TO PACK").pack(side="left")
        icon_btn(fh, "➕", self._add_files, ACCENT).pack(side="right")
        self._list = ctk.CTkScrollableFrame(self, fg_color=SURFACE, border_width=1, border_color=BORDER, height=200)
        self._list.pack(fill="x", pady=(0, 14))

        self._fmt_menu = ctk.CTkOptionMenu(self, values=["zip", "tar.gz", "tar.bz2", "tar.xz", "tar", "7z"], fg_color=SURFACE, button_color=BORDER)
        self._fmt_menu.pack(anchor="w", pady=(0, 14))

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x")
        ghost_btn(row, "Clear", self._clear).pack(side="left")
        accent_btn(row, "CREATE ARCHIVE", self._do_pack, "🗜").pack(side="right")

    def _add_files(self):
        for f in filedialog.askopenfilenames(title="Select files to pack"):
            p = Path(f)
            if p not in self._files:
                self._files.append(p)
        self._refresh()

    def _clear(self):
        self._files.clear()
        self._refresh()

    def _refresh(self):
        for w in self._list.winfo_children():
            w.destroy()
        for p in self._files:
            ctk.CTkLabel(self._list, text=f"{p.name}  ({uih.fmt_size(p.stat().st_size) if p.exists() else '—'})", font=(MONO, 11), text_color=TEXT, anchor="w").pack(fill="x", padx=8, pady=2)

    def _do_pack(self):
        if not self._files:
            self.notify("Add files first", error=True)
            return
        fmt = self._fmt_menu.get()
        out = filedialog.asksaveasfilename(title="Save archive as", initialfile=f"archive.{fmt}", defaultextension=f".{fmt}")
        if not out:
            return
        out_path = Path(out)
        try:
            if fmt == "zip":
                with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for f in self._files:
                        zf.write(f, f.name)
            elif fmt in ("tar", "tar.gz", "tar.bz2", "tar.xz"):
                modes = {"tar": "w:", "tar.gz": "w:gz", "tar.bz2": "w:bz2", "tar.xz": "w:xz"}
                with tarfile.open(out_path, modes[fmt]) as tf:
                    for f in self._files:
                        tf.add(f, arcname=f.name)
            elif fmt == "7z":
                import py7zr
                with py7zr.SevenZipFile(out_path, mode="w") as sz:
                    for f in self._files:
                        sz.write(f, f.name)
            hist_mod.append_entry(hist_mod.make_entry(f"{len(self._files)} files", "files", out_path, fmt, f"pack → {fmt}", "native", True, 0.0, mode="pack", outputs=[out_path]))
            self.notify(f"Created {out_path.name}")
        except Exception as exc:
            self.notify(str(exc), error=True)


# ══════════════════════════════════════════════════════════════════════════════
# HISTORY PANEL
# ══════════════════════════════════════════════════════════════════════════════

class HistoryPanel(ctk.CTkFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color=BG)
        self.notify = notify_cb
        self._build_ui()

    def _build_ui(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(hdr, text="📋 HISTORY", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        icon_btn(hdr, "🗑", self._clear_all, RED).pack(side="right", padx=4)
        icon_btn(hdr, "↩", self._undo, YELLOW).pack(side="right", padx=4)
        icon_btn(hdr, "🔄", self._load, ACCENT).pack(side="right", padx=4)
        divider(self).pack(fill="x", pady=(0, 12))

        flt = ctk.CTkFrame(self, fg_color="transparent")
        flt.pack(fill="x", pady=(0, 12))
        self._fmt_tf = ctk.CTkEntry(flt, placeholder_text="Filter by format…", font=(MONO, 12), fg_color=SURFACE, border_color=BORDER)
        self._fmt_tf.pack(side="left", expand=True, fill="x", padx=(0, 12))
        self._failed_cb = ctk.CTkCheckBox(flt, text="Failures only", font=(SANS, 12), text_color=MUTED2, fg_color=RED, command=self._load)
        self._failed_cb.pack(side="left", padx=(0, 12))
        ghost_btn(flt, "Search", self._load, "🔍").pack(side="left")

        self._list_scroll = ctk.CTkScrollableFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=6)
        self._list_scroll.pack(fill="both", expand=True)

    def did_mount(self):
        self._load()

    def _load(self):
        entries = hist_mod.read_entries(limit=120, failed_only=self._failed_cb.get() == 1, fmt_filter=self._fmt_tf.get().strip() or None)
        for w in self._list_scroll.winfo_children():
            w.destroy()
        if not entries:
            ctk.CTkLabel(self._list_scroll, text="No history entries.", font=(SANS, 13), text_color=MUTED).pack(pady=40)
            return
        for e in reversed(entries):
            col = ACCENT if e.success else RED
            name = Path(e.src_path).name if not e.src_path.startswith(("http://", "https://")) else e.src_path
            f = ctk.CTkFrame(self._list_scroll, fg_color=SURFACE, border_width=1, border_color=BORDER, corner_radius=4)
            f.pack(fill="x", pady=2)
            ctk.CTkLabel(f, text="✓" if e.success else "✗", font=(MONO, 14), text_color=col, width=30).pack(side="left")
            info = ctk.CTkFrame(f, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=5, pady=4)
            ctk.CTkLabel(info, text=f".{e.src_fmt} → .{e.dst_fmt}   {name[:42]}", font=(MONO, 11), text_color=TEXT, anchor="w").pack(fill="x")
            warn = f"  ·  ⚠ {len(e.warnings)}" if e.warnings else ""
            ctk.CTkLabel(info, text=f"{uih.fmt_ago(e.ts)}  ·  {e.backend}  ·  {uih.fmt_elapsed(e.elapsed_s)}{warn}", font=(SANS, 10), text_color=MUTED2, anchor="w").pack(fill="x")
            badge(f, e.mode, ACCENT2 if e.mode in ("batch", "pack") else MUTED).pack(side="right", padx=10)

    def _undo(self):
        deleted, kept, total = uih.delete_undo_targets()
        if not total:
            self.notify("Nothing to undo", error=True)
            return
        self.notify(f"Undone: {deleted} deleted, {kept} modified kept ({total} entry/entries removed)")
        self._load()

    def _clear_all(self):
        hist_mod.clear()
        self.notify("History cleared")
        self._load()


# ══════════════════════════════════════════════════════════════════════════════
# FORMATS PANEL
# ══════════════════════════════════════════════════════════════════════════════

class FormatsPanel(ctk.CTkFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color=BG)
        self.notify = notify_cb
        self._all_cards: list = []
        self._build_ui()

    def did_mount(self):
        if not self._all_cards:
            self._build_cards()

    def _build_ui(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(hdr, text="🗂 FORMATS", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        divider(self).pack(fill="x", pady=(0, 12))
        self._search = ctk.CTkEntry(self, placeholder_text="Search families or formats…", font=(MONO, 12), fg_color=SURFACE, border_color=BORDER)
        self._search.pack(fill="x", pady=(0, 12))
        self._search.bind("<KeyRelease>", self._on_search)
        self._body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self._body.pack(fill="both", expand=True)

    def _build_cards(self):
        by_family = registry.formats_by_family()
        by_edges = registry.edges_by_family(include_alternates=True)
        for fam in sorted(by_family):
            fmts = sorted(by_family[fam])
            edges = by_edges.get(fam, [])
            col = FAMILY_COLORS.get(fam, MUTED2)
            c = ctk.CTkFrame(self._body, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=6)
            c.pack(fill="x", pady=(0, 8))
            hf = ctk.CTkFrame(c, fg_color="transparent")
            hf.pack(fill="x", padx=12, pady=(10, 4))
            ctk.CTkLabel(hf, text=f"{FAMILY_ICONS.get(fam, '⚙')}  {fam.upper()}", font=(SANS, 12, "bold"), text_color=col).pack(side="left")
            ctk.CTkLabel(hf, text=f"{len(fmts)} formats · {len(edges)} edges", font=(SANS, 10), text_color=MUTED).pack(side="right")
            wrap = ctk.CTkFrame(c, fg_color="transparent")
            wrap.pack(fill="x", padx=12, pady=(0, 10))
            for idx, fmt in enumerate(fmts):
                lbl = ctk.CTkLabel(wrap, text=f".{fmt}", font=(MONO, 11), text_color=TEXT, fg_color=SURFACE, corner_radius=4, width=64)
                lbl.grid(row=idx // 9, column=idx % 9, padx=2, pady=2)
            self._all_cards.append((fam, fmts, c))

    def _on_search(self, _e):
        q = self._search.get().lower().strip().lstrip(".")
        for fam, fmts, ctrl in self._all_cards:
            if not q or q in fam or any(q in f for f in fmts):
                ctrl.pack(fill="x", pady=(0, 8))
            else:
                ctrl.pack_forget()


# ══════════════════════════════════════════════════════════════════════════════
# DEPS & DOCTOR PANEL (safe argv install — NO shell=True)
# ══════════════════════════════════════════════════════════════════════════════

class DepsPanel(ctk.CTkFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color=BG)
        self.notify = notify_cb
        self._build_ui()

    def _build_ui(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(hdr, text="🔧 DEPS & DOCTOR", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        icon_btn(hdr, "🔄", self._load, ACCENT).pack(side="right")
        divider(self).pack(fill="x", pady=(0, 10))
        self._summary = ctk.CTkLabel(self, text="", font=(MONO, 11), text_color=MUTED2, anchor="w")
        self._summary.pack(fill="x", pady=(0, 10))
        self._list_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self._list_scroll.pack(fill="both", expand=True)

    def did_mount(self):
        if not self._list_scroll.winfo_children():
            self._load()

    def _load(self):
        for w in self._list_scroll.winfo_children():
            w.destroy()
        doc = dep_mod.doctor_report()
        self._summary.configure(text=f"Python {doc['python']} · {doc['total_formats']} formats · {doc['total_primary_routes']} primary routes · {doc['total_specs']} total edges · {len(doc['registry_issues'])} issues")
        for b in sorted(registry.known_binaries()):
            status = dep_mod.check(b, probe_version=True)
            col = ACCENT if status.installed else RED
            card = ctk.CTkFrame(self._list_scroll, fg_color=SURFACE, border_width=1, border_color=col if status.installed else BORDER, corner_radius=6)
            card.pack(fill="x", pady=(0, 8))
            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=12, pady=(10, 2))
            ctk.CTkLabel(top, text=f"{b}  {'✓ installed' if status.installed else '✗ missing'}", font=(MONO, 12, "bold"), text_color=col if status.installed else TEXT).pack(side="left")
            if status.version:
                ctk.CTkLabel(top, text=status.version[:50], font=(MONO, 10), text_color=MUTED2).pack(side="right")
            if status.why:
                ctk.CTkLabel(card, text=status.why, font=(SANS, 11), text_color=MUTED2, anchor="w").pack(fill="x", padx=12, pady=(0, 4))
            if not status.installed and status.install_argv:
                cf = ctk.CTkFrame(card, fg_color="transparent")
                cf.pack(fill="x", padx=12, pady=(0, 10))
                ctk.CTkLabel(cf, text=status.install_cmd or "", font=(MONO, 10), text_color=YELLOW, anchor="w").pack(side="left", fill="x", expand=True)
                btn = ctk.CTkButton(cf, text="INSTALL", font=(SANS, 10, "bold"), fg_color=ACCENT, text_color=BG, width=72)
                btn.pack(side="right")
                btn.configure(command=lambda st=status, bt=btn: self._install_dep(st, bt))

    def _install_dep(self, status: dep_mod.DependencyStatus, btn: ctk.CTkButton):
        if not status.install_argv:
            return
        btn.configure(state="disabled", text="RUNNING…")
        tl = ctk.CTkToplevel(self)
        tl.title(f"Installing {status.binary}")
        tl.geometry("620x400")
        log_tf = ctk.CTkTextbox(tl, font=(MONO, 11), fg_color=BG, text_color=TEXT, state="disabled")
        log_tf.pack(fill="both", expand=True, padx=10, pady=10)

        def worker():
            ok = uih.run_install_argv(
                status.install_argv,
                status.binary,
                lambda line: self.after(0, lambda l=line: _append_log(log_tf, l)),
            )
            self.after(0, lambda: (self.notify(f"{status.binary} installed" if ok else f"{status.binary} install failed", error=not ok), self._load()))

        threading.Thread(target=worker, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
# MAIN APP
# ══════════════════════════════════════════════════════════════════════════════

class App(_BaseApp):
    def __init__(self):
        super().__init__()
        if _HAS_DND:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
            except Exception:
                pass
        self.title("morph — Universal File Converter")
        self.geometry("1160x800")
        self.minsize(880, 620)
        ctk.set_appearance_mode("dark")
        self.configure(fg_color=BG)

        self._toast_f = ctk.CTkFrame(self, fg_color=ACCENT, corner_radius=4)
        self._toast_lbl = ctk.CTkLabel(self._toast_f, text="", font=(SANS, 12, "bold"), text_color=BG)
        self._toast_lbl.pack(padx=18, pady=8)
        self._toast_timer = None
        self._active_panel = "convert"

        self._build_sidebar()
        self._build_content()
        self._switch("convert")
        if _HAS_DND:
            try:
                self.drop_target_register(DND_FILES)
                self.dnd_bind("<<Drop>>", self._on_file_drop)
            except Exception:
                pass

    def _on_file_drop(self, event):
        paths = _parse_drop_paths(self, event.data)
        if not paths:
            return
        if self._active_panel == "batch":
            panel = self.panels["batch"]
            for raw in paths:
                p = Path(raw)
                if p.is_file() and p not in panel._files:
                    panel._files.append(p)
            panel._refresh_list()
            self.notify(f"Added {len(paths)} file(s) to Batch")
        elif self._active_panel == "pack":
            panel = self.panels["pack"]
            for raw in paths:
                p = Path(raw)
                if p.is_file() and p not in panel._files:
                    panel._files.append(p)
            panel._refresh()
            self.notify(f"Added {len(paths)} file(s) to Pack")
        else:
            self._switch("convert")
            conv = self.panels["convert"]
            conv._in_entry.delete(0, "end")
            conv._in_entry.insert(0, paths[0])
            conv._commit_input_text()
            self.notify(f"Loaded {Path(paths[0]).name}")

    def notify(self, msg: str, error: bool = False):
        self._toast_lbl.configure(text=msg, text_color=TEXT if error else BG)
        self._toast_f.configure(fg_color=RED if error else ACCENT)
        self._toast_f.place(relx=0.5, rely=0.92, anchor="center")
        if self._toast_timer is not None:
            self.after_cancel(self._toast_timer)
        self._toast_timer = self.after(2800, self._toast_f.place_forget)

    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=184, fg_color=SURFACE, corner_radius=0)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)
        lf = ctk.CTkFrame(sb, fg_color="transparent")
        lf.pack(fill="x", pady=20)
        ctk.CTkLabel(lf, text="🦋", font=(SANS, 28)).pack()
        ctk.CTkLabel(lf, text="MORPH", font=(SANS, 18, "bold"), text_color=ACCENT).pack()
        ctk.CTkLabel(lf, text="universal converter", font=(SANS, 10), text_color=MUTED2).pack()
        divider(sb).pack(fill="x", pady=(0, 12))

        self._nav_btns = {}
        for key, icon, lbl in (
            ("convert", "⚡", "Convert"),
            ("batch", "📦", "Batch"),
            ("pack", "🗜", "Pack"),
            ("history", "📋", "History"),
            ("formats", "🗂", "Formats"),
            ("deps", "🔧", "Deps"),
        ):
            btn = ctk.CTkButton(
                sb, text=f"{icon}   {lbl}", font=(SANS, 13),
                fg_color="transparent", text_color=MUTED2, anchor="w",
                hover_color="#0D2B1E", corner_radius=4, height=38,
                command=lambda k=key: self._switch(k),
            )
            btn.pack(fill="x", padx=12, pady=2)
            self._nav_btns[key] = btn

    def _build_content(self):
        wrap = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        wrap.pack(side="left", fill="both", expand=True, padx=24, pady=20)
        self.panels = {
            "convert": ConvertPanel(wrap, self.notify),
            "batch": BatchPanel(wrap, self.notify),
            "pack": PackPanel(wrap, self.notify),
            "history": HistoryPanel(wrap, self.notify),
            "formats": FormatsPanel(wrap, self.notify),
            "deps": DepsPanel(wrap, self.notify),
        }

    def _switch(self, key: str):
        self._active_panel = key
        for k, btn in self._nav_btns.items():
            if k == key:
                btn.configure(fg_color="#0D2B1E", text_color=ACCENT, border_width=1, border_color=ACCENT)
            else:
                btn.configure(fg_color="transparent", text_color=MUTED2, border_width=0)
        for p in self.panels.values():
            p.pack_forget()
        panel = self.panels[key]
        panel.pack(fill="both", expand=True)
        if hasattr(panel, "did_mount"):
            panel.did_mount()


def run_gui():
    App().mainloop()


if __name__ == "__main__":
    run_gui()
