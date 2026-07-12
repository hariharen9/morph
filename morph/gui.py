"""
gui.py — CustomTkinter GUI for morph: Universal File Converter
Brutalist minimalist. Deep black. Electric green. Zero compromise.

Launch:
    python -m morph.gui
"""
from __future__ import annotations

import threading
import queue
from pathlib import Path
from typing import Optional

import customtkinter as ctk
from tkinter import filedialog, messagebox

from . import converters  # noqa: F401  — registers all converters at import time

# ── Palette ───────────────────────────────────────────────────────────────────
BG      = "#0A0A0A"
SURFACE = "#111111"
CARD    = "#161616"
BORDER  = "#252525"
ACCENT  = "#00FF94"    # electric green
ACCENT2 = "#7C3AED"   # violet
RED     = "#FF3B3B"
YELLOW  = "#FFD60A"
TEXT    = "#F0F0F0"
MUTED   = "#444444"
MUTED2  = "#777777"
MONO    = "Courier New"
SANS    = "Segoe UI"

FAMILY_ICONS = {
    "document": "📄", "audio": "🎵", "video": "🎬",
    "image": "🖼",   "data": "📊",   "archive": "📦",
    "font": "🔤",    "ebook": "📖",  "web": "🌐",  "other": "⚙",
}
FAMILY_COLORS = {
    "document": "#4FC3F7", "audio": "#81C784",  "video": "#CE93D8",
    "image":    "#FFD54F", "data":  "#64B5F6",  "archive": "#FF8A65",
    "font":     "#4DB6AC", "ebook": "#A5D6A7",  "web": "#80DEEA", "other": "#90A4AE",
}


# ── Utility ───────────────────────────────────────────────────────────────────

def fmt_size(n: int) -> str:
    if not n:
        return "—"
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {u}" if u != "B" else f"{n} B"
        n /= 1024
    return f"{n:.1f} TB"

def fmt_elapsed(s: float) -> str:
    return f"{s * 1000:.0f} ms" if s < 1 else f"{s:.1f}s"

def fmt_ago(ts: str) -> str:
    from datetime import datetime
    try:
        dt = datetime.fromisoformat(ts)
        d = (datetime.now() - dt).total_seconds()
        if d < 60:    return f"{int(d)}s ago"
        if d < 3600:  return f"{int(d // 60)}m ago"
        if d < 86400: return f"{int(d // 3600)}h ago"
        return dt.strftime("%b %d")
    except Exception:
        return ts[:10]


# ── Widget factory helpers ────────────────────────────────────────────────────

def divider(parent) -> ctk.CTkFrame:
    return ctk.CTkFrame(parent, height=1, fg_color=BORDER, corner_radius=0)

def badge(parent, text: str, color: str = ACCENT) -> ctk.CTkFrame:
    f = ctk.CTkFrame(parent, fg_color=color, corner_radius=2, height=18)
    ctk.CTkLabel(f, text=text.upper(), font=(SANS, 10, "bold"), text_color=BG).pack(padx=7, pady=1)
    return f

def sec_title(parent, text: str) -> ctk.CTkFrame:
    f = ctk.CTkFrame(parent, fg_color="transparent")
    ctk.CTkLabel(f, text=text.upper(), font=(SANS, 11, "bold"), text_color=MUTED).pack(side="left")
    return f

def accent_btn(parent, label: str, command, icon: str = "", disabled: bool = False) -> ctk.CTkButton:
    text = f"{icon} {label}".strip()
    btn = ctk.CTkButton(
        parent, text=text, command=command,
        font=(SANS, 13, "bold"), fg_color=ACCENT, text_color=BG,
        hover_color="#00D27A", corner_radius=3, height=40
    )
    if disabled:
        btn.configure(state="disabled")
    return btn

def ghost_btn(parent, label: str, command, icon: str = "") -> ctk.CTkButton:
    text = f"{icon} {label}".strip()
    return ctk.CTkButton(
        parent, text=text, command=command,
        font=(SANS, 12), fg_color="transparent", text_color=MUTED2,
        border_width=1, border_color=BORDER, hover_color=SURFACE, corner_radius=3, height=36
    )

def icon_btn(parent, text: str, command, color: str = MUTED2) -> ctk.CTkButton:
    return ctk.CTkButton(
        parent, text=text, command=command,
        font=(SANS, 14), fg_color="transparent", text_color=color,
        hover_color=SURFACE, width=30, height=30, corner_radius=4
    )


# ══════════════════════════════════════════════════════════════════════════════
# CONVERT PANEL
# ══════════════════════════════════════════════════════════════════════════════

class ConvertPanel(ctk.CTkScrollableFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color="transparent")
        self.notify = notify_cb
        self.input_path: Optional[str] = None
        self.output_path: Optional[str] = None
        self.converting = False
        self._selected_fmt: Optional[str] = None
        self._queue = queue.Queue()

        self._build_ui()
        self._poll_queue()

    def _build_ui(self):
        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(hdr, text="⚡ CONVERT", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        badge(hdr, "SINGLE FILE", ACCENT2).pack(side="right")

        divider(self).pack(fill="x", pady=(0, 20))

        # Input
        sec_title(self, "INPUT FILE").pack(fill="x", pady=(0, 5))
        in_card = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=6)
        in_card.pack(fill="x", pady=(0, 20))
        self._input_lbl = ctk.CTkLabel(in_card, text="No file selected", font=(MONO, 13), text_color=MUTED2)
        self._input_lbl.pack(side="left", padx=12, pady=12, fill="x", expand=True)
        icon_btn(in_card, "📂", self._pick_src, ACCENT).pack(side="right", padx=12)

        # Target Format
        sec_title(self, "TARGET FORMAT").pack(fill="x", pady=(0, 5))
        self._fmt_scroll = ctk.CTkScrollableFrame(self, fg_color=SURFACE, border_width=1, border_color=BORDER, corner_radius=6, height=180)
        self._fmt_scroll.pack(fill="x", pady=(0, 5))
        self._route_lbl = ctk.CTkLabel(self, text="", font=(MONO, 12), text_color=MUTED)
        self._route_lbl.pack(fill="x", pady=(0, 20))

        # Output
        sec_title(self, "OUTPUT FILE").pack(fill="x", pady=(0, 5))
        out_card = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=6)
        out_card.pack(fill="x", pady=(0, 20))
        self._output_lbl = ctk.CTkLabel(out_card, text="Same directory, auto name", font=(MONO, 13), text_color=MUTED2)
        self._output_lbl.pack(side="left", padx=12, pady=12, fill="x", expand=True)
        icon_btn(out_card, "✏", self._pick_dst, MUTED2).pack(side="right", padx=12)

        # Options
        sec_title(self, "OPTIONS").pack(fill="x", pady=(0, 5))
        self._dyn_opts_f = ctk.CTkScrollableFrame(self, fg_color="transparent", height=120)
        self._dyn_opts_f.pack(fill="x", pady=(0, 10))
        self._dyn_opt_widgets = {}

        opt_row = ctk.CTkFrame(self, fg_color="transparent")
        opt_row.pack(fill="x", pady=(0, 15))
        self._verify_sw = ctk.CTkSwitch(opt_row, text="Verify SHA-256", font=(SANS, 12), progress_color=ACCENT, text_color=MUTED2)
        self._verify_sw.pack(side="left", padx=(0, 20))
        self._dry_sw = ctk.CTkSwitch(opt_row, text="Dry-run", font=(SANS, 12), progress_color=ACCENT2, text_color=MUTED2)
        self._dry_sw.pack(side="left")

        # Status & Progress
        self._sha_lbl = ctk.CTkLabel(self, text="", font=(MONO, 11), text_color=ACCENT)
        self._sha_lbl.pack(fill="x", anchor="w")
        
        self._prog = ctk.CTkProgressBar(self, progress_color=ACCENT, fg_color=BORDER, height=4)
        self._prog.set(0)
        
        self._status = ctk.CTkLabel(self, text="", font=(MONO, 12), text_color=MUTED2)
        self._status.pack(fill="x", anchor="w", pady=(5, 10))

        # Convert Btn
        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x")
        self._convert_btn = accent_btn(btn_row, "CONVERT", self._do_convert, "⚡")
        self._convert_btn.pack(side="right")

        self._fmt_btns = []

    def _pick_src(self):
        path = filedialog.askopenfilename(title="Select input file")
        if path:
            self.input_path = path
            self._input_lbl.configure(text=Path(path).name, text_color=TEXT)
            self._refresh_formats()

    def _pick_dst(self):
        if not self.input_path or not self._selected_fmt:
            self.notify("Select a file and format first", error=True)
            return
        stem = Path(self.input_path).stem
        path = filedialog.asksaveasfilename(
            title="Save output as", 
            initialfile=f"{stem}.{self._selected_fmt}",
            defaultextension=f".{self._selected_fmt}"
        )
        if path:
            self.output_path = path
            self._output_lbl.configure(text=Path(path).name, text_color=TEXT)

    def _refresh_formats(self):
        for w in self._fmt_scroll.winfo_children():
            w.destroy()
        self._route_lbl.configure(text="")
        self._selected_fmt = None
        self._fmt_btns.clear()

        if not self.input_path:
            return

        try:
            from morph.registry import detect_format, registry
            src = detect_format(Path(self.input_path))
            targets = registry.reachable_targets(src)
        except Exception:
            return

        by_family: dict = {}
        for fmt, path in targets.items():
            fam = path[-1].family if path else "other"
            by_family.setdefault(fam, []).append(fmt)

        for fam in sorted(by_family):
            col = FAMILY_COLORS.get(fam, MUTED2)
            icon = FAMILY_ICONS.get(fam, "⚙")
            
            ctk.CTkLabel(self._fmt_scroll, text=f"{icon}  {fam.upper()}", font=(SANS, 11, "bold"), text_color=col).pack(anchor="w", pady=(10 if self._fmt_scroll.winfo_children() else 0, 5))
            
            wrap_f = ctk.CTkFrame(self._fmt_scroll, fg_color="transparent")
            wrap_f.pack(fill="x")
            
            # Simple grid wrapping logic
            col_idx = 0
            row_idx = 0
            for fmt in sorted(by_family[fam]):
                btn = ctk.CTkButton(
                    wrap_f, text=f".{fmt}", font=(MONO, 12), width=60,
                    fg_color=SURFACE, text_color=TEXT, border_width=1, border_color=BORDER,
                    hover_color="#0D2B1E", command=lambda f=fmt: self._pick_fmt(f)
                )
                btn.grid(row=row_idx, column=col_idx, padx=3, pady=3)
                btn._fmt = fmt  # attach data
                self._fmt_btns.append(btn)
                
                col_idx += 1
                if col_idx > 8:
                    col_idx = 0
                    row_idx += 1

    def _pick_fmt(self, fmt: str):
        self._selected_fmt = fmt
        for btn in self._fmt_btns:
            if btn._fmt == fmt:
                btn.configure(border_color=ACCENT, fg_color="#0D2B1E")
            else:
                btn.configure(border_color=BORDER, fg_color=SURFACE)
        self._show_route(fmt)

    def _show_route(self, dst_fmt: str):
        if not self.input_path:
            return
        try:
            from morph.registry import detect_format, registry
            src = detect_format(Path(self.input_path))
            path = registry.find_path(src, dst_fmt)
        except Exception:
            return

        if path is not None:
            hops = [src] + [s.dst for s in path]
            self._route_lbl.configure(text="route: " + " → ".join(f".{h}" for h in hops))
        else:
            self._route_lbl.configure(text="")

        for w in self._dyn_opts_f.winfo_children():
            w.destroy()
        self._dyn_opt_widgets.clear()

        if path is not None:
            combined = registry.combined_options(path)
            if combined:
                for opt in combined:
                    row = ctk.CTkFrame(self._dyn_opts_f, fg_color="transparent")
                    row.pack(fill="x", pady=(0, 5))
                    flag = opt.flags[-1]
                    ctk.CTkLabel(row, text=flag, font=(MONO, 12), text_color=MUTED2, width=120, anchor="w").pack(side="left")
                    if opt.action in ("store_true", "store_false"):
                        default_on = bool(opt.default) if opt.action == "store_true" else False
                        sw = ctk.CTkSwitch(row, text="", progress_color=ACCENT, width=40)
                        if default_on:
                            sw.select()
                        sw.pack(side="left")
                        self._dyn_opt_widgets[opt.name] = (sw, "switch", opt)
                    else:
                        ph = str(opt.default) if opt.default is not None else ""
                        en = ctk.CTkEntry(row, placeholder_text=ph, font=(MONO, 12), fg_color=SURFACE, border_color=BORDER, height=28)
                        en.pack(side="left", fill="x", expand=True)
                        self._dyn_opt_widgets[opt.name] = (en, "entry", opt)
                    ctk.CTkLabel(row, text=opt.help, font=(SANS, 11), text_color=MUTED).pack(side="left", padx=(10, 0))

    def _poll_queue(self):
        try:
            while True:
                msg = self._queue.get_nowait()
                msg_type = msg.get("type")
                if msg_type == "status":
                    self._status.configure(text=msg["text"], text_color=msg.get("color", MUTED2))
                elif msg_type == "sha":
                    self._sha_lbl.configure(text=f"SHA-256: {msg['text']}")
                elif msg_type == "done":
                    self.converting = False
                    self._convert_btn.configure(state="normal")
                    self._prog.pack_forget()
                    self._status.configure(text=msg["text"], text_color=msg["color"])
                    if msg.get("ok"):
                        self.notify(f"Converted → {msg.get('file')}")
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _do_convert(self):
        if not self.input_path:
            self.notify("Select an input file first", error=True)
            return
        if not self._selected_fmt:
            self.notify("Select a target format first", error=True)
            return
        if self.converting:
            return
            
        self.converting = True
        self._convert_btn.configure(state="disabled")
        self._prog.pack(fill="x", pady=(5,0), before=self._status)
        self._prog.start()
        self._status.configure(text="Starting…", text_color=MUTED2)
        self._sha_lbl.configure(text="")

        dyn_opts = {}
        for name, (w, wtype, opt) in self._dyn_opt_widgets.items():
            if wtype == "switch":
                val = w.get() == 1
                if opt.action == "store_false":
                    val = not val if val else opt.default
                dyn_opts[name] = val
            else:
                raw = w.get().strip()
                if not raw:
                    dyn_opts[name] = opt.default
                else:
                    try:
                        if opt.type is int:
                            dyn_opts[name] = int(raw)
                        elif opt.type is float:
                            dyn_opts[name] = float(raw)
                        else:
                            dyn_opts[name] = raw
                    except ValueError:
                        dyn_opts[name] = opt.default

        verify_opt = self._verify_sw.get()
        dry_opt = self._dry_sw.get()

        def run():
            import tempfile
            import hashlib
            try:
                from morph.registry import detect_format, registry
                src_path = Path(self.input_path)
                src_fmt = detect_format(src_path)
                dst_fmt = self._selected_fmt
                path = registry.find_path(src_fmt, dst_fmt)

                if path is None:
                    self._queue.put({"type": "done", "ok": False, "text": f"No path: .{src_fmt} → .{dst_fmt}", "color": RED})
                    return

                out_path = (Path(self.output_path) if self.output_path
                            else src_path.parent / f"{src_path.stem}.{dst_fmt}")

                if dry_opt:
                    hops = " → ".join([src_fmt] + [s.dst for s in path])
                    self._queue.put({"type": "done", "ok": True, "text": f"[DRY RUN]  {hops}", "color": ACCENT, "file": out_path.name})
                    return

                current = src_path
                with tempfile.TemporaryDirectory() as tmp:
                    for i, spec in enumerate(path):
                        is_last = i == len(path) - 1
                        hop_out = (out_path if is_last else Path(tmp) / f"hop{i}.{spec.dst}")
                        hop_opts = {o.name: dyn_opts.get(o.name, o.default) for o in spec.options}
                        
                        self._queue.put({
                            "type": "status", 
                            "text": f"Step {i+1}/{len(path)}: {spec.src} → {spec.dst}  [{spec.backend}]"
                        })
                        
                        result = spec.func(current, hop_out, **hop_opts)
                        current = result.output

                if verify_opt and out_path.exists():
                    h = hashlib.sha256()
                    with open(out_path, "rb") as f:
                        for chunk in iter(lambda: f.read(65536), b""):
                            h.update(chunk)
                    self._queue.put({"type": "sha", "text": h.hexdigest()})

                sz = out_path.stat().st_size if out_path.exists() else 0
                self._queue.put({"type": "done", "ok": True, "text": f"✓  {out_path.name}   ({fmt_size(sz)})", "color": ACCENT, "file": out_path.name})
            except Exception as exc:
                self._queue.put({"type": "done", "ok": False, "text": str(exc), "color": RED})

        threading.Thread(target=run, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
# BATCH PANEL
# ══════════════════════════════════════════════════════════════════════════════

class BatchPanel(ctk.CTkScrollableFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color="transparent")
        self.notify = notify_cb
        self._files: list = []
        self._running = False
        self._queue = queue.Queue()

        self._build_ui()
        self._poll_queue()

    def _build_ui(self):
        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(hdr, text="📦 BATCH", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        badge(hdr, "PARALLEL", ACCENT).pack(side="right")

        divider(self).pack(fill="x", pady=(0, 20))

        # Files
        files_hdr = ctk.CTkFrame(self, fg_color="transparent")
        files_hdr.pack(fill="x", pady=(0, 5))
        sec_title(files_hdr, "FILES").pack(side="left")
        icon_btn(files_hdr, "➕", self._pick_files, ACCENT).pack(side="right")
        
        self._file_scroll = ctk.CTkScrollableFrame(self, fg_color=SURFACE, border_width=1, border_color=BORDER, corner_radius=6, height=180)
        self._file_scroll.pack(fill="x", pady=(0, 20))

        # Target Format
        sec_title(self, "TARGET FORMAT").pack(fill="x", pady=(0, 5))
        self._fmt_tf = ctk.CTkEntry(self, placeholder_text="e.g. mp3, pdf, webp", font=(MONO, 13), fg_color=SURFACE, border_color=BORDER)
        self._fmt_tf.pack(fill="x", pady=(0, 20))
        self._fmt_tf.bind("<KeyRelease>", self._on_fmt_changed)
        
        self._dyn_opts_f = ctk.CTkScrollableFrame(self, fg_color="transparent", height=100)
        self._dyn_opts_f.pack(fill="x", pady=(0, 10))
        self._dyn_opt_widgets = {}

        # Workers
        sec_title(self, "WORKERS").pack(fill="x", pady=(0, 5))
        w_f = ctk.CTkFrame(self, fg_color="transparent")
        w_f.pack(fill="x", pady=(0, 20))
        self._workers_sl = ctk.CTkSlider(w_f, from_=1, to=16, number_of_steps=15, progress_color=ACCENT, button_color=ACCENT)
        self._workers_sl.set(4)
        self._workers_sl.pack(side="left", expand=True, fill="x", padx=(0, 10))
        self._workers_lbl = ctk.CTkLabel(w_f, text="4", font=(MONO, 12), text_color=TEXT)
        self._workers_lbl.pack(side="right")
        self._workers_sl.configure(command=lambda v: self._workers_lbl.configure(text=str(int(v))))

        # Options
        opt_row = ctk.CTkFrame(self, fg_color="transparent")
        opt_row.pack(fill="x", pady=(0, 15))
        self._skip_sw = ctk.CTkSwitch(opt_row, text="Skip existing", font=(SANS, 12), progress_color=ACCENT, text_color=MUTED2)
        self._skip_sw.select()
        self._skip_sw.pack(side="left", padx=(0, 20))
        self._dry_sw = ctk.CTkSwitch(opt_row, text="Dry-run", font=(SANS, 12), progress_color=ACCENT2, text_color=MUTED2)
        self._dry_sw.pack(side="left")

        # Progress
        self._prog = ctk.CTkProgressBar(self, progress_color=ACCENT, fg_color=BORDER, height=4)
        self._prog.set(0)

        # Log
        sec_title(self, "LOG").pack(fill="x", pady=(5, 5))
        self._log_tf = ctk.CTkTextbox(self, font=(MONO, 11), fg_color=SURFACE, border_width=1, border_color=BORDER, height=140, state="disabled")
        self._log_tf.pack(fill="x", pady=(0, 15))

        # Actions
        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x")
        self._clear_btn = ghost_btn(btn_row, "Clear", self._do_clear, "🗑")
        self._clear_btn.pack(side="left")
        self._start_btn = accent_btn(btn_row, "START BATCH", self._do_start, "▶")
        self._start_btn.pack(side="right")

    def _on_fmt_changed(self, event=None):
        target = self._fmt_tf.get().strip().lower().lstrip(".")
        if not target or not self._files:
            for w in self._dyn_opts_f.winfo_children(): w.destroy()
            self._dyn_opt_widgets.clear()
            return
            
        from morph.registry import detect_format, registry
        path = None
        for p in self._files:
            try:
                src_fmt = detect_format(p)
                if src_fmt == target: continue
                path = registry.find_path(src_fmt, target)
                if path: break
            except Exception:
                pass
                
        for w in self._dyn_opts_f.winfo_children(): w.destroy()
        self._dyn_opt_widgets.clear()
        
        if path:
            combined = registry.combined_options(path)
            if combined:
                for opt in combined:
                    row = ctk.CTkFrame(self._dyn_opts_f, fg_color="transparent")
                    row.pack(fill="x", pady=(0, 5))
                    flag = opt.flags[-1]
                    ctk.CTkLabel(row, text=flag, font=(MONO, 12), text_color=MUTED2, width=120, anchor="w").pack(side="left")
                    if opt.action in ("store_true", "store_false"):
                        default_on = bool(opt.default) if opt.action == "store_true" else False
                        sw = ctk.CTkSwitch(row, text="", progress_color=ACCENT, width=40)
                        if default_on: sw.select()
                        sw.pack(side="left")
                        self._dyn_opt_widgets[opt.name] = (sw, "switch", opt)
                    else:
                        ph = str(opt.default) if opt.default is not None else ""
                        en = ctk.CTkEntry(row, placeholder_text=ph, font=(MONO, 12), fg_color=SURFACE, border_color=BORDER, height=28)
                        en.pack(side="left", fill="x", expand=True)
                        self._dyn_opt_widgets[opt.name] = (en, "entry", opt)
                    ctk.CTkLabel(row, text=opt.help, font=(SANS, 11), text_color=MUTED).pack(side="left", padx=(10, 0))

    def _pick_files(self):
        files = filedialog.askopenfilenames(title="Select files for batch")
        for f in files:
            p = Path(f)
            if p not in self._files:
                self._files.append(p)
        self._refresh_list()

    def _refresh_list(self):
        for w in self._file_scroll.winfo_children():
            w.destroy()
        
        for p in self._files:
            f = ctk.CTkFrame(self._file_scroll, fg_color=CARD, corner_radius=3)
            f.pack(fill="x", pady=2)
            ext = (p.suffix.lstrip(".").upper() or "?")
            ctk.CTkLabel(f, text=ext, font=(MONO, 10), text_color=MUTED, width=35).pack(side="left", padx=5)
            ctk.CTkLabel(f, text=p.name, font=(MONO, 12), text_color=TEXT).pack(side="left", padx=5, expand=True, anchor="w")
            ctk.CTkLabel(f, text=fmt_size(p.stat().st_size) if p.exists() else "", font=(MONO, 10), text_color=MUTED).pack(side="right", padx=5)
            
        self._on_fmt_changed()

    def _do_clear(self):
        self._files.clear()
        self._refresh_list()
        self._log_tf.configure(state="normal")
        self._log_tf.delete("1.0", "end")
        self._log_tf.configure(state="disabled")
        self._on_fmt_changed()

    def _poll_queue(self):
        try:
            while True:
                msg = self._queue.get_nowait()
                msg_type = msg.get("type")
                if msg_type == "log":
                    self._log_tf.configure(state="normal")
                    self._log_tf.insert("1.0", msg["text"] + "\n")
                    self._log_tf.configure(state="disabled")
                elif msg_type == "prog":
                    self._prog.set(msg["val"])
                elif msg_type == "done":
                    self._running = False
                    self._start_btn.configure(state="normal")
                    self._prog.pack_forget()
                    self.notify(msg["text"], error=not msg["ok"])
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _do_start(self):
        if not self._files:
            self.notify("Add files first", error=True)
            return
        target = self._fmt_tf.get().strip().lower().lstrip(".")
        if not target:
            self.notify("Enter a target format", error=True)
            return
        if self._running:
            return

        self._running = True
        self._start_btn.configure(state="disabled")
        self._prog.pack(fill="x", pady=(0, 10), before=self._log_tf)
        self._prog.set(0)
        
        self._log_tf.configure(state="normal")
        self._log_tf.delete("1.0", "end")
        self._log_tf.configure(state="disabled")

        dyn_opts = {}
        for name, (w, wtype, opt) in self._dyn_opt_widgets.items():
            if wtype == "switch":
                val = w.get() == 1
                if opt.action == "store_false":
                    val = not val if val else opt.default
                dyn_opts[name] = val
            else:
                raw = w.get().strip()
                if not raw:
                    dyn_opts[name] = opt.default
                else:
                    try:
                        if opt.type is int:
                            dyn_opts[name] = int(raw)
                        elif opt.type is float:
                            dyn_opts[name] = float(raw)
                        else:
                            dyn_opts[name] = raw
                    except ValueError:
                        dyn_opts[name] = opt.default

        def run():
            from morph.registry import detect_format, registry
            from morph.batch import _convert_one, Job
            from concurrent.futures import ThreadPoolExecutor, as_completed
            import threading as thr

            workers = int(self._workers_sl.get())
            skip = self._skip_sw.get()
            dry = self._dry_sw.get()
            lock = thr.Lock()
            jobs: list = []

            for p in self._files:
                try:
                    src_fmt = detect_format(p)
                    if src_fmt == target:
                        continue
                    path = registry.find_path(src_fmt, target)
                    if not path:
                        self._queue.put({"type": "log", "text": f"✗  {p.name}  — no route from .{src_fmt}"})
                        continue
                    out = p.parent / f"{p.stem}.{target}"
                    if skip and out.exists():
                        self._queue.put({"type": "log", "text": f"⊘  {p.name}  — skipped"})
                        continue
                    jobs.append(Job(
                        input_path=p, output_path=out,
                        src_fmt=src_fmt, dst_fmt=target, conv_path=path,
                        input_size=p.stat().st_size if p.exists() else 0,
                    ))
                except Exception as ex:
                    self._queue.put({"type": "log", "text": f"✗  {p.name}: {ex}"})

            if not jobs:
                self._queue.put({"type": "done", "ok": False, "text": "Nothing to convert"})
                return

            total = len(jobs)
            done = [0]

            if dry:
                for j in jobs:
                    self._queue.put({"type": "log", "text": f"◎  {j.input_path.name} → {j.output_path.name}"})
                self._queue.put({"type": "done", "ok": True, "text": "Dry run complete"})
                return

            with ThreadPoolExecutor(max_workers=workers) as ex:
                futs = {ex.submit(_convert_one, j, dyn_opts, lock): j for j in jobs}
                for fut in as_completed(futs):
                    j = futs[fut]
                    done[0] += 1
                    self._queue.put({"type": "prog", "val": done[0] / total})
                    if j.state.value == "done":
                        self._queue.put({"type": "log", "text": f"✓  {j.input_path.name} → {j.output_path.name}  {fmt_size(j.output_size)}"})
                    else:
                        self._queue.put({"type": "log", "text": f"✗  {j.input_path.name}  {j.error}"})

            ok = sum(1 for j in jobs if j.state.value == "done")
            self._queue.put({"type": "done", "ok": ok == total, "text": f"Batch done: {ok}/{total} converted"})

        threading.Thread(target=run, daemon=True).start()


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
        hdr.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(hdr, text="📋 HISTORY", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        icon_btn(hdr, "🗑", self._clear_all, RED).pack(side="right", padx=5)
        icon_btn(hdr, "↩", self._undo, YELLOW).pack(side="right", padx=5)
        icon_btn(hdr, "🔄", self._load, ACCENT).pack(side="right", padx=5)

        divider(self).pack(fill="x", pady=(0, 15))

        flt_row = ctk.CTkFrame(self, fg_color="transparent")
        flt_row.pack(fill="x", pady=(0, 15))
        self._fmt_tf = ctk.CTkEntry(flt_row, placeholder_text="Filter by format…", font=(MONO, 12), fg_color=SURFACE, border_color=BORDER)
        self._fmt_tf.pack(side="left", expand=True, fill="x", padx=(0, 15))
        self._failed_cb = ctk.CTkCheckBox(flt_row, text="Failures only", font=(SANS, 12), text_color=MUTED2, fg_color=RED, hover_color="#CC2B2B", command=self._load)
        self._failed_cb.pack(side="left", padx=(0, 15))
        ghost_btn(flt_row, "Search", self._load, "🔍").pack(side="left")

        self._list_scroll = ctk.CTkScrollableFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=6)
        self._list_scroll.pack(fill="both", expand=True)

    def did_mount(self):
        self._load()

    def _load(self):
        from morph.history import read_entries
        fmt = self._fmt_tf.get().strip() or None
        entries = read_entries(limit=120, failed_only=self._failed_cb.get() == 1, fmt_filter=fmt)

        for w in self._list_scroll.winfo_children():
            w.destroy()

        if not entries:
            ctk.CTkLabel(self._list_scroll, text="No history entries.", font=(SANS, 13), text_color=MUTED).pack(pady=40)
        else:
            for e in reversed(entries):
                ok = e.success
                col = ACCENT if ok else RED
                sym = "✓" if ok else "✗"
                name = Path(e.src_path).name if e.src_path else "?"
                if len(name) > 35:
                    name = name[:32] + "…"
                
                f = ctk.CTkFrame(self._list_scroll, fg_color=SURFACE, border_width=1, border_color=BORDER, corner_radius=4)
                f.pack(fill="x", pady=2)
                
                ctk.CTkLabel(f, text=sym, font=(MONO, 14), text_color=col, width=30).pack(side="left")
                
                info_f = ctk.CTkFrame(f, fg_color="transparent")
                info_f.pack(side="left", fill="x", expand=True, padx=5, pady=5)
                
                top_r = ctk.CTkFrame(info_f, fg_color="transparent")
                top_r.pack(fill="x", anchor="w")
                ctk.CTkLabel(top_r, text=f".{e.src_fmt}", font=(MONO, 12), text_color=TEXT).pack(side="left")
                ctk.CTkLabel(top_r, text=" → ", font=(SANS, 12), text_color=MUTED).pack(side="left")
                ctk.CTkLabel(top_r, text=f".{e.dst_fmt}", font=(MONO, 12), text_color=col).pack(side="left")
                ctk.CTkLabel(top_r, text=f"  {name}", font=(MONO, 11), text_color=MUTED2).pack(side="left")
                
                bot_r = ctk.CTkFrame(info_f, fg_color="transparent")
                bot_r.pack(fill="x", anchor="w")
                ctk.CTkLabel(bot_r, text=f"{fmt_ago(e.ts)}  ·  {e.backend}  ·  {fmt_elapsed(e.elapsed_s)}", font=(SANS, 10), text_color=MUTED).pack(side="left")
                
                badge(f, e.mode, ACCENT2 if e.mode == "batch" else MUTED).pack(side="right", padx=10)

    def _undo(self):
        from morph.history import pop_last_operation
        popped = pop_last_operation()
        if not popped:
            self.notify("Nothing to undo", error=True)
            return
        deleted = 0
        for e in popped:
            if e.success and e.dst_path:
                p = Path(e.dst_path)
                if p.exists():
                    try:
                        p.unlink()
                        deleted += 1
                    except Exception:
                        pass
        self.notify(f"Undone — {deleted} file(s) deleted, {len(popped)} history entries removed")
        self._load()

    def _clear_all(self):
        from morph.history import clear
        clear()
        self.notify("History cleared")
        self._load()


# ══════════════════════════════════════════════════════════════════════════════
# FORMATS PANEL
# ══════════════════════════════════════════════════════════════════════════════

class FormatsPanel(ctk.CTkFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color=BG)
        self.notify = notify_cb
        self._all_cards = []
        self._build_ui()

    def did_mount(self):
        if not self._all_cards:
            self._build_cards()

    def _build_ui(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(hdr, text="🗂 FORMATS", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")

        divider(self).pack(fill="x", pady=(0, 15))

        self._search = ctk.CTkEntry(self, placeholder_text="Search families…", font=(MONO, 13), fg_color=SURFACE, border_color=BORDER)
        self._search.pack(fill="x", pady=(0, 15))
        self._search.bind("<KeyRelease>", self._on_search)

        self._body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self._body.pack(fill="both", expand=True)

    def _build_cards(self):
        from morph.registry import registry
        by_family = registry.formats_by_family()
        by_edges = registry.edges_by_family()
        self._all_cards.clear()

        order = ["document", "audio", "video", "image", "data", "archive", "font", "ebook"]
        families = ([f for f in order if f in by_family] + [f for f in sorted(by_family) if f not in order])

        for fam in families:
            fmts = sorted(by_family[fam])
            edges = by_edges.get(fam, [])
            col = FAMILY_COLORS.get(fam, MUTED2)
            icon = FAMILY_ICONS.get(fam, "⚙")

            src_targets: dict = {}
            for spec in edges:
                src_targets.setdefault(spec.src, []).append(spec.dst)

            c = ctk.CTkFrame(self._body, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=6)
            c.pack(fill="x", pady=(0, 10))
            
            hdr_f = ctk.CTkFrame(c, fg_color="transparent")
            hdr_f.pack(fill="x", padx=14, pady=(14, 5))
            
            ctk.CTkLabel(hdr_f, text=icon, font=(SANS, 16)).pack(side="left", padx=(0, 5))
            ctk.CTkLabel(hdr_f, text=fam.upper(), font=(SANS, 13, "bold"), text_color=col).pack(side="left")
            ctk.CTkLabel(hdr_f, text=f"{len(fmts)} formats  •  {len(edges)} routes", font=(SANS, 10), text_color=MUTED).pack(side="right")
            
            wrap_f = ctk.CTkFrame(c, fg_color="transparent")
            wrap_f.pack(fill="x", padx=14, pady=(0, 14))
            
            col_idx = 0
            row_idx = 0
            for fmt in fmts:
                tgts = sorted(src_targets.get(fmt, []))
                f_border = col if tgts else BORDER
                
                lbl_f = ctk.CTkFrame(wrap_f, fg_color=SURFACE, border_width=1, border_color=f_border, corner_radius=4)
                lbl_f.grid(row=row_idx, column=col_idx, padx=3, pady=3)
                lbl = ctk.CTkLabel(lbl_f, text=f".{fmt}", font=(MONO, 12), text_color=TEXT, fg_color="transparent")
                lbl.pack(padx=10, pady=5)
                
                col_idx += 1
                if col_idx > 8:
                    col_idx = 0
                    row_idx += 1

            self._all_cards.append((fam, c))

    def _on_search(self, e):
        q = self._search.get().lower().strip()
        for fam, ctrl in self._all_cards:
            if not q or q in fam:
                ctrl.pack(fill="x", pady=(0, 10))
            else:
                ctrl.pack_forget()


# ══════════════════════════════════════════════════════════════════════════════
# DEPS PANEL
# ══════════════════════════════════════════════════════════════════════════════

class DepsPanel(ctk.CTkFrame):
    def __init__(self, parent, notify_cb):
        super().__init__(parent, fg_color=BG)
        self.notify = notify_cb
        self._build_ui()

    def _build_ui(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(hdr, text="🔧 DEPENDENCIES", font=(SANS, 22, "bold"), text_color=TEXT).pack(side="left")
        icon_btn(hdr, "🔄", self._load, ACCENT).pack(side="right")

        divider(self).pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(self, text="External binaries morph relies on.", font=(SANS, 12), text_color=MUTED2).pack(anchor="w", pady=(0, 16))

        self._list_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self._list_scroll.pack(fill="both", expand=True)

    def did_mount(self):
        if not self._list_scroll.winfo_children():
            self._load()

    def _load(self):
        from morph.registry import registry
        from morph import deps as dep_mod
        
        for w in self._list_scroll.winfo_children():
            w.destroy()

        for b in sorted(registry.known_binaries()):
            status = dep_mod.check(b)
            ok = status.installed
            cmd = status.install_cmd or "—"
            why = getattr(dep_mod, "_WHY", {}).get(b, "")

            col = ACCENT if ok else RED
            
            f = ctk.CTkFrame(self._list_scroll, fg_color=SURFACE, border_width=1, border_color=col if ok else BORDER, corner_radius=6)
            f.pack(fill="x", pady=(0, 10))
            
            left_f = ctk.CTkFrame(f, fg_color="transparent")
            left_f.pack(side="left", padx=14, pady=14, fill="y")
            dot = ctk.CTkFrame(left_f, width=10, height=10, fg_color=col, corner_radius=5)
            dot.pack(pady=4)
            
            right_f = ctk.CTkFrame(f, fg_color="transparent")
            right_f.pack(side="left", padx=(0, 14), pady=14, fill="both", expand=True)
            
            top_r = ctk.CTkFrame(right_f, fg_color="transparent")
            top_r.pack(fill="x")
            ctk.CTkLabel(top_r, text=b, font=(MONO, 13, "bold"), text_color=TEXT).pack(side="left")
            ctk.CTkLabel(top_r, text="✓ installed" if ok else "✗ missing", font=(SANS, 11), text_color=col).pack(side="left", padx=10)
            
            if why:
                ctk.CTkLabel(right_f, text=why, font=(SANS, 11), text_color=MUTED2).pack(anchor="w", pady=(2, 0))
            if not ok:
                cmd_f = ctk.CTkFrame(right_f, fg_color="transparent")
                cmd_f.pack(fill="x", pady=(4, 0))
                en = ctk.CTkEntry(cmd_f, font=(MONO, 10), fg_color=SURFACE, text_color=YELLOW, border_width=0)
                en.pack(side="left", fill="x", expand=True)
                en.insert(0, cmd)
                en.configure(state="readonly")
                if status.install_cmd:
                    btn = ctk.CTkButton(cmd_f, text="INSTALL", font=(SANS, 10, "bold"), fg_color=ACCENT, text_color=BG, width=60, hover_color="#3fb950")
                    btn.pack(side="right", padx=(10, 0))
                    btn.configure(command=lambda c=status.install_cmd, bt=btn: self._install_dep(c, bt))

    def _install_dep(self, cmd, btn):
        btn.configure(state="disabled", text="RUNNING...")
        
        tl = ctk.CTkToplevel(self)
        tl.title("Installing Dependency")
        tl.geometry("600x400")
        tl.attributes('-topmost', True)
        
        log_tf = ctk.CTkTextbox(tl, font=(MONO, 11), fg_color=BG, text_color=TEXT)
        log_tf.pack(fill="both", expand=True, padx=10, pady=10)
        
        def run():
            import subprocess
            proc = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            if proc.stdout is not None:
                for line in proc.stdout:
                    self.after(0, lambda l=line: (log_tf.insert("end", l), log_tf.see("end")))
            proc.wait()
            
            def finish():
                self.notify("Install finished")
                self._load()
            self.after(0, finish)
            
        import threading
        threading.Thread(target=run, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
# MAIN APP
# ══════════════════════════════════════════════════════════════════════════════

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("morph — Universal File Converter")
        self.geometry("1120x780")
        self.minsize(860, 600)
        ctk.set_appearance_mode("dark")
        self.configure(fg_color=BG)

        # Notify banner (toast)
        self._toast_f = ctk.CTkFrame(self, fg_color=ACCENT, corner_radius=4)
        self._toast_lbl = ctk.CTkLabel(self._toast_f, text="", font=(SANS, 13), text_color=BG)
        self._toast_lbl.pack(padx=20, pady=10)
        self._toast_timer = None

        self._build_sidebar()
        self._build_content()
        self._switch("convert")

    def notify(self, msg: str, error: bool = False):
        self._toast_lbl.configure(text=msg, text_color=TEXT if error else BG)
        self._toast_f.configure(fg_color=RED if error else ACCENT)
        self._toast_f.place(relx=0.5, rely=0.9, anchor="center")
        
        if self._toast_timer is not None:
            self.after_cancel(self._toast_timer)
        self._toast_timer = self.after(2500, self._toast_f.place_forget)

    def _build_sidebar(self):
        sidebar = ctk.CTkFrame(self, width=178, fg_color=SURFACE, corner_radius=0)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        logo_f = ctk.CTkFrame(sidebar, fg_color="transparent")
        logo_f.pack(fill="x", pady=22)
        ctk.CTkLabel(logo_f, text="🦋", font=("Segoe UI Emoji", 30)).pack()
        ctk.CTkLabel(logo_f, text="MORPH", font=(SANS, 18, "bold"), text_color=ACCENT).pack()
        ctk.CTkLabel(logo_f, text="universal converter", font=(SANS, 10), text_color=MUTED).pack()

        divider(sidebar).pack(fill="x", pady=(0, 14))

        self._nav_btns = {}
        nav_defs = [
            ("convert", "⚡", "Convert"),
            ("batch",   "📦", "Batch"),
            ("history", "📋", "History"),
            ("formats", "🗂", "Formats"),
            ("deps",    "🔧", "Deps"),
        ]

        for key, icon, lbl in nav_defs:
            btn = ctk.CTkButton(
                sidebar, text=f"{icon}   {lbl}", font=(SANS, 13), 
                fg_color="transparent", text_color=MUTED2, anchor="w",
                hover_color="#0D2B1E", corner_radius=4, height=40,
                command=lambda k=key: self._switch(k)
            )
            btn.pack(fill="x", padx=12, pady=2)
            self._nav_btns[key] = btn

        divider(sidebar).pack(side="bottom", fill="x", pady=(0, 60))
        
        ft_f = ctk.CTkFrame(sidebar, fg_color="transparent")
        ft_f.pack(side="bottom", fill="x", pady=(0, 12))
        ctk.CTkLabel(ft_f, text="v1.0.4", font=(MONO, 9), text_color=MUTED).pack()
        ctk.CTkLabel(ft_f, text="by Hariharen", font=(SANS, 9), text_color=MUTED).pack()

    def _build_content(self):
        self.content_wrap = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.content_wrap.pack(side="left", fill="both", expand=True, padx=28, pady=24)

        self.panels = {
            "convert": ConvertPanel(self.content_wrap, self.notify),
            "batch":   BatchPanel(self.content_wrap, self.notify),
            "history": HistoryPanel(self.content_wrap, self.notify),
            "formats": FormatsPanel(self.content_wrap, self.notify),
            "deps":    DepsPanel(self.content_wrap, self.notify),
        }

    def _switch(self, key: str):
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
    """Entry-point: launch the morph GUI."""
    app = App()
    app.mainloop()

if __name__ == "__main__":
    run_gui()