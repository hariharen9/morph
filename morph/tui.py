"""
tui.py — morph's keyboard-first Textual interface, powered by morph.engine.

Features:
  • Convert tab with filesystem autocomplete, fuzzy format search, route/backend
    switcher (e.g. OCR vs QR, WeasyPrint vs Pandoc), live option validation,
    transparency drawer (commands/caveats/warnings), real per-hop progress,
    and Ctrl+C / Cancel support.
  • History & Undo tab showing persistent logs across CLI, TUI, GUI, and Batch.
  • Deps & Doctor tab showing binary versions/paths and safe argv-based installs
    (never uses shell=True).
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widgets import (
    Button, Header, Input, Label, ListItem, ListView, Log,
    ProgressBar, Select, Static, Switch, TabbedContent, TabPane,
)

from . import converters  # noqa: F401
from . import deps
from . import engine
from . import history as hist_mod
from . import ui_helpers as uih
from .registry import ConverterSpec, OptionSpec, detect_format, registry


class SuggestionList(ListView):
    class Escaped(Message):
        pass

    class UpAtTop(Message):
        pass

    def on_key(self, event) -> None:
        if event.key == "escape":
            self.post_message(self.Escaped())
            event.stop()
        elif event.key == "up" and (self.index is None or self.index == 0):
            self.post_message(self.UpAtTop())
            event.stop()


class SuggestionItem(ListItem):
    def __init__(self, path: Path) -> None:
        is_dir = path.is_dir()
        icon = "📁" if is_dir else "📄"
        name = path.name + ("/" if is_dir else "")
        markup = f"{icon} [bold]{name}[/bold]" if is_dir else f"{icon} {name}"
        super().__init__(Label(markup))
        self.suggestion_path = path


class PathInput(Vertical):
    class FileConfirmed(Message):
        def __init__(self, path_text: str) -> None:
            super().__init__()
            self.path_text = path_text

    def compose(self) -> ComposeResult:
        yield Input(placeholder="path/to/file or https://url  (↓ for autocomplete)", id="path_field")
        yield SuggestionList(id="suggestions", classes="dropdown")

    def on_mount(self) -> None:
        self._dropdown_open = False
        self.query_one("#suggestions", SuggestionList).display = False

    @on(Input.Changed, "#path_field")
    def _on_text_changed(self, event: Input.Changed) -> None:
        text = event.value.strip()
        if text.lower().startswith(("http://", "https://")):
            self._close()
            return
        self._populate(event.value)

    def _populate(self, text: str) -> None:
        lv = self.query_one("#suggestions", SuggestionList)
        lv.clear()
        if not text.strip():
            self._close()
            return
        try:
            p = Path(text).expanduser()
            parent, stem = (p, "") if text[-1] in "/\\" else (p.parent, p.name.lower())
            if not parent.is_dir():
                self._close()
                return
            hits = sorted(
                [c for c in parent.iterdir() if c.name.lower().startswith(stem)],
                key=lambda c: (c.is_file(), c.name.lower()),
            )[:10]
            if not hits:
                self._close()
                return
            for h in hits:
                lv.append(SuggestionItem(h))
            self._open()
        except Exception:
            self._close()

    def _open(self) -> None:
        self.query_one("#suggestions", SuggestionList).display = True
        self._dropdown_open = True

    def _close(self) -> None:
        self.query_one("#suggestions", SuggestionList).display = False
        self._dropdown_open = False

    def on_key(self, event) -> None:
        inp = self.query_one("#path_field", Input)
        if not inp.has_focus:
            return
        if event.key == "down":
            self._populate(inp.value)
            if self._dropdown_open:
                lv = self.query_one("#suggestions", SuggestionList)
                lv.index = 0
                lv.focus()
                event.stop()
        elif event.key == "enter":
            self._close()
            self.post_message(self.FileConfirmed(inp.value.strip()))
            event.stop()

    def on_suggestion_list_escaped(self, _: SuggestionList.Escaped) -> None:
        self._close()
        self.query_one("#path_field", Input).focus()

    def on_suggestion_list_up_at_top(self, _: SuggestionList.UpAtTop) -> None:
        self._close()
        self.query_one("#path_field", Input).focus()

    @on(ListView.Selected, "#suggestions")
    def _on_selected(self, event: ListView.Selected) -> None:
        item = event.item
        if not isinstance(item, SuggestionItem):
            return
        p = item.suggestion_path
        inp = self.query_one("#path_field", Input)
        if p.is_dir():
            inp.value = str(p) + "/"
            inp.cursor_position = len(inp.value)
            self._close()
            inp.focus()
            self._populate(inp.value)
        else:
            inp.value = str(p)
            inp.cursor_position = len(inp.value)
            self._close()
            inp.focus()
            self.post_message(self.FileConfirmed(str(p)))

    def focus_input(self) -> None:
        self.query_one("#path_field", Input).focus()


class FormatItem(ListItem):
    def __init__(self, fmt: str, path: list[ConverterSpec]) -> None:
        hops = len(path)
        loss = uih.lossiness_label(engine._worst_lossiness(path))
        loss_color = "green" if loss == "lossless" else "yellow"
        hop_tag = f"{hops}h" if hops > 1 else "1h"
        missing = [b for b in registry.required_binaries(path) if not deps.is_installed(b)]
        dep_tag = f" [red]missing:{','.join(missing)}[/red]" if missing else ""
        label = f"[bold]{fmt:<8}[/bold] [dim]{hop_tag} {path[-1].backend}[/dim] [{loss_color}]{loss}[/{loss_color}]{dep_tag}"
        super().__init__(Label(label))
        self.fmt = fmt
        self.path = path


class OptionRow(Horizontal):
    def __init__(self, opt: OptionSpec, initial: object = None) -> None:
        super().__init__(classes="option-row")
        self.opt = opt
        self.initial = opt.default if initial is None else initial

    def compose(self) -> ComposeResult:
        flag = self.opt.flags[-1]
        yield Label(flag, classes="option-label")
        if self.opt.action in ("store_true", "store_false"):
            val = bool(self.initial) if self.opt.action == "store_true" else (not bool(self.initial))
            yield Switch(value=val, id=f"opt_{self.opt.name}")
        else:
            placeholder = str(self.initial) if self.initial is not None else ""
            yield Input(placeholder=placeholder, id=f"opt_{self.opt.name}", classes="opt-input")
        yield Label(f"[dim]{self.opt.help}[/dim]", classes="option-help")

    def parsed_value(self) -> tuple[object, Optional[str]]:
        if self.opt.action in ("store_true", "store_false"):
            return uih.parse_option_value(self.opt, self.query_one(Switch).value)
        return uih.parse_option_value(self.opt, self.query_one(Input).value)


class InstallConfirmModal(ModalScreen[bool]):
    DEFAULT_CSS = """
    InstallConfirmModal { align: center middle; }
    #modal_box {
        width: 74; height: auto; max-height: 26;
        border: heavy #d29922; padding: 1 2; background: #161b22;
    }
    #modal_log { height: 9; margin-top: 1; border: round #30363d; background: #0d1117; }
    #modal_btns { height: auto; margin-top: 1; align: right middle; }
    #btn_install { margin-left: 1; }
    """
    BINDINGS = [
        Binding("escape", "do_cancel", "Cancel"),
        Binding("enter", "do_install", "Install"),
    ]

    def __init__(self, binary: str, status: deps.DependencyStatus) -> None:
        super().__init__()
        self.binary = binary
        self.status = status

    def compose(self) -> ComposeResult:
        with Vertical(id="modal_box"):
            yield Static(
                f"[bold yellow]{self.binary}[/bold yellow] is required but not installed.\n\n"
                f"morph will run:\n  [cyan]{self.status.install_cmd}[/cyan]\n\n"
                f"[dim]  Enter → install    Esc → cancel[/dim]"
            )
            yield Log(id="modal_log", classes="hidden")
            with Horizontal(id="modal_btns"):
                yield Button("Cancel  (Esc)", id="btn_cancel", variant="default")
                yield Button("Install  (Enter)", id="btn_install", variant="warning")

    def action_do_cancel(self) -> None:
        self.dismiss(False)

    def action_do_install(self) -> None:
        self._run_install()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn_cancel":
            self.dismiss(False)
        elif event.button.id == "btn_install":
            self._run_install()

    @work(thread=True)
    def _run_install(self) -> None:
        log = self.query_one("#modal_log", Log)
        self.call_from_thread(log.remove_class, "hidden")
        btn = self.query_one("#btn_install", Button)
        self.call_from_thread(btn.__setattr__, "disabled", True)
        if not self.status.install_argv:
            self.call_from_thread(log.write_line, "✗ No installer command available.")
            self.call_from_thread(self.dismiss, False)
            return
        ok = uih.run_install_argv(
            self.status.install_argv,
            self.binary,
            lambda line: self.call_from_thread(log.write_line, line),
        )
        self.call_from_thread(self.dismiss, ok)


_HINTS: dict[str, str] = {
    "path_field":     "  ↓ autocomplete   Enter confirm   Tab next panel   q quit",
    "fmt_filter":     "  type to filter formats   ↓ list   q quit",
    "target_list":    "  ↑↓ navigate   Enter options   c convert   / filter   q quit",
    "route_select":   "  switch backend / intent   c convert   q quit",
    "options_scroll": "  Tab next   c convert   q quit",
    "convert_btn":    "  Enter / c convert   u undo   q quit",
    "_default":       "  f file   / filter   c convert   r refresh   u undo   q quit",
}


class MorphApp(App):
    CSS = """
    Screen { background: #0d1117; layout: vertical; }
    Header { background: #161b22; color: #58a6ff; text-style: bold; }
    #file_section { height: auto; padding: 1 2 0 2; }
    #file_label { color: #8b949e; text-style: bold; padding: 0 1; }
    PathInput { height: auto; }
    #path_field, #fmt_filter { background: #161b22; border: tall #30363d; color: #c9d1d9; }
    #path_field:focus, #fmt_filter:focus { border: tall #58a6ff; }
    .dropdown { background: #0d1117; border: round #21262d; height: auto; max-height: 9; }
    .dropdown > ListItem { padding: 0 1; color: #c9d1d9; }
    .dropdown > ListItem.--highlight { background: #1f3d6e; color: #79c0ff; }
    #body { height: 1fr; padding: 1 2; }
    #formats_panel { width: 40%; border: round #30363d; background: #161b22; margin-right: 1; }
    #formats_panel:focus-within { border: heavy #58a6ff; }
    .panel_title { background: #21262d; color: #58a6ff; text-style: bold; padding: 0 1; width: 100%; }
    #target_list { background: #161b22; height: 1fr; }
    #target_list > ListItem { padding: 0 1; color: #c9d1d9; }
    #target_list > ListItem.--highlight { background: #1f3d6e; color: #79c0ff; }
    #right_panel { width: 60%; layout: vertical; }
    #route_block { height: auto; border: round #30363d; background: #161b22; margin-bottom: 1; padding: 0 1; }
    #route_summary { padding: 0 1; color: #c9d1d9; }
    #options_block { height: auto; border: round #30363d; background: #161b22; margin-bottom: 1; }
    #options_block:focus-within { border: heavy #58a6ff; }
    #options_scroll { height: auto; max-height: 11; padding: 0 1; }
    #no_opts_msg { color: #6e7681; padding: 1; }
    .option-row { height: 3; align: left middle; }
    .option-label { width: 20; color: #8b949e; text-style: bold; }
    .opt-input { width: 18; background: #0d1117; border: tall #30363d; color: #c9d1d9; }
    .opt-input:focus { border: tall #58a6ff; }
    Switch { margin: 0 1; }
    .option-help { color: #6e7681; margin-left: 1; width: 1fr; }
    #action_row { height: 3; padding: 0 1; align: right middle; }
    #cancel_btn { margin-right: 1; }
    #convert_btn { background: #238636; color: #ffffff; text-style: bold; min-width: 18; border: tall #2ea043; }
    #log_panel { border: round #30363d; background: #161b22; height: 1fr; }
    #progress_bar { margin: 0 1; }
    #log_view, #history_log, #deps_log { padding: 0 1; height: 1fr; }
    #hist_toolbar, #deps_toolbar { height: 3; padding: 0 1; }
    #status_bar { height: 1; background: #21262d; color: #8b949e; padding: 0 1; dock: bottom; }
    .hidden { display: none; }
    """

    BINDINGS = [
        Binding("q", "quit", "Quit", show=False),
        Binding("f", "focus_file", "File", show=False),
        Binding("slash", "focus_filter", "Filter", show=False),
        Binding("c", "convert", "Convert", show=False),
        Binding("u", "undo", "Undo", show=False),
        Binding("r", "refresh_tabs", "Refresh", show=False),
    ]

    input_ref: reactive[str] = reactive("")
    src_format: reactive[str] = reactive("")
    selected_dst: reactive[str] = reactive("")

    def __init__(self) -> None:
        super().__init__()
        self._all_reachable: dict[str, list[ConverterSpec]] = {}
        self._route_choices: list[list[ConverterSpec]] = []
        self._current_plan: Optional[engine.ConversionPlan] = None
        self._cancel_event: Optional[threading.Event] = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with TabbedContent(initial="tab_convert"):
            with TabPane("Convert", id="tab_convert"):
                with Vertical(id="file_section"):
                    yield Label("SOURCE FILE OR URL", id="file_label")
                    yield PathInput(id="path_input_widget")
                with Horizontal(id="body"):
                    with Vertical(id="formats_panel"):
                        yield Label(" TARGET FORMAT", classes="panel_title")
                        yield Input(placeholder="filter formats (/ to focus)", id="fmt_filter")
                        yield ListView(id="target_list")
                    with Vertical(id="right_panel"):
                        with Vertical(id="route_block"):
                            yield Label(" ROUTE & BACKEND", classes="panel_title")
                            yield Static("[dim]Choose a source file and target format.[/dim]", id="route_summary")
                            yield Select([], prompt="Alternate backend / intent", id="route_select", classes="hidden")
                        with Vertical(id="options_block"):
                            yield Label(" OPTIONS", classes="panel_title")
                            with VerticalScroll(id="options_scroll"):
                                yield Static("[dim]Select a target format to see its options.[/dim]", id="no_opts_msg")
                            with Horizontal(id="action_row"):
                                yield Button("Cancel", id="cancel_btn", variant="error", disabled=True)
                                yield Button("Convert (c)", id="convert_btn", variant="success", disabled=True)
                        with Vertical(id="log_panel"):
                            yield Label(" LOG & TRANSPARENCY", classes="panel_title")
                            yield ProgressBar(id="progress_bar", classes="hidden")
                            yield Log(id="log_view")
            with TabPane("History & Undo", id="tab_history"):
                with Horizontal(id="hist_toolbar"):
                    yield Button("Refresh (r)", id="btn_hist_refresh")
                    yield Button("Undo Last (u)", id="btn_hist_undo", variant="warning")
                yield Log(id="history_log")
            with TabPane("Deps & Doctor", id="tab_deps"):
                with Horizontal(id="deps_toolbar"):
                    yield Button("Refresh (r)", id="btn_deps_refresh")
                yield Log(id="deps_log")
        yield Static("", id="status_bar")

    def on_mount(self) -> None:
        log = self.query_one("#log_view", Log)
        log.write_line("morph — transparent, keyboard-first universal file converter")
        log.write_line("Enter a file path or URL above (↓ for autocomplete, Enter to confirm).")
        self.query_one(PathInput).focus_input()
        self._set_hint("path_field")
        self._refresh_history()
        self._refresh_deps()

    def _set_hint(self, widget_id: str) -> None:
        self.query_one("#status_bar", Static).update(_HINTS.get(widget_id, _HINTS["_default"]))

    def watch_focused(self, focused) -> None:
        if focused is not None:
            self._set_hint(focused.id or "_default")

    @on(PathInput.FileConfirmed)
    def _on_file_confirmed(self, event: PathInput.FileConfirmed) -> None:
        raw = event.path_text
        log = self.query_one("#log_view", Log)
        self._clear_options()
        self._current_plan = None
        self.query_one("#convert_btn", Button).disabled = True
        self.query_one("#route_select", Select).add_class("hidden")

        if not raw:
            return
        is_url = raw.lower().startswith(("http://", "https://"))
        if not is_url:
            p = Path(raw).expanduser()
            if not p.exists():
                log.write_line(f"  ✗ Not found: {p}")
                return
            if p.is_dir():
                log.write_line(f"  ✗ That's a directory: {p}")
                return
            raw = str(p)
            src = detect_format(p)
        else:
            src = engine.format_of(raw)

        self.input_ref = raw
        self.src_format = src
        self._all_reachable = registry.reachable_targets(src)
        self._populate_targets("")
        log.write_line(f"  ✓ {Path(raw).name if not is_url else raw}  [{src}]  → {len(self._all_reachable)} reachable format(s)")
        self.query_one("#target_list", ListView).focus()

    @on(Input.Changed, "#fmt_filter")
    def _on_filter_changed(self, event: Input.Changed) -> None:
        self._populate_targets(event.value)

    def _populate_targets(self, query: str) -> None:
        lv = self.query_one("#target_list", ListView)
        lv.clear()
        q = query.strip().lower().lstrip(".")
        for fmt in sorted(self._all_reachable):
            if q and q not in fmt and q not in self._all_reachable[fmt][-1].backend.lower():
                continue
            lv.append(FormatItem(fmt, self._all_reachable[fmt]))

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        if event.list_view.id == "target_list" and isinstance(event.item, FormatItem):
            self._load_format(event.item.fmt, jump_focus=False)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.list_view.id == "target_list" and isinstance(event.item, FormatItem):
            self._load_format(event.item.fmt, jump_focus=True)

    def _load_format(self, dst_fmt: str, *, jump_focus: bool = False) -> None:
        if not self.input_ref:
            return
        is_url = self.input_ref.lower().startswith(("http://", "https://"))
        out_path = Path(f"output.{dst_fmt}") if is_url else Path(self.input_ref).with_suffix(f".{dst_fmt}")
        plan = engine.plan_conversion(self.input_ref, out_path, src_fmt=self.src_format, dst_fmt=dst_fmt)
        if plan is None:
            return

        self.selected_dst = dst_fmt
        self._route_choices = [plan.path] + plan.alternatives
        sel = self.query_one("#route_select", Select)
        if len(self._route_choices) > 1:
            sel.set_options([(uih.route_label(self.src_format, ch), i) for i, ch in enumerate(self._route_choices)])
            sel.value = 0
            sel.remove_class("hidden")
        else:
            sel.add_class("hidden")

        self._apply_plan(plan)
        if jump_focus:
            self.query_one("#options_scroll", VerticalScroll).focus()

    @on(Select.Changed, "#route_select")
    def _on_route_changed(self, event: Select.Changed) -> None:
        if not self._current_plan or not isinstance(event.value, int):
            return
        if 0 <= event.value < len(self._route_choices):
            chosen = self._route_choices[event.value]
            updated = engine.plan_conversion(
                self.input_ref,
                self._current_plan.output_path,
                src_fmt=self.src_format,
                dst_fmt=self.selected_dst,
                backend=chosen[0].backend if len(chosen) == 1 else None,
                intent=chosen[0].intent if len(chosen) == 1 else None,
            )
            if updated:
                self._apply_plan(updated)

    def _apply_plan(self, plan: engine.ConversionPlan) -> None:
        self._current_plan = plan
        loss = uih.lossiness_label(plan.lossiness)
        summary = f"[bold]{plan.hop_str}[/bold]  ·  [{ 'green' if loss == 'lossless' else 'yellow' }]{loss}[/]"
        if plan.caveats:
            summary += "\n[yellow]⚠ " + " | ".join(plan.caveats) + "[/yellow]"
        if plan.required_binaries:
            missing = [b for b in plan.required_binaries if not deps.is_installed(b)]
            if missing:
                summary += f"\n[red]Missing tool(s): {', '.join(missing)}[/red]"
        self.query_one("#route_summary", Static).update(summary)

        self._clear_options()
        scroll = self.query_one("#options_scroll", VerticalScroll)
        no_msg = self.query_one("#no_opts_msg", Static)
        if plan.combined_options:
            no_msg.display = False
            for opt in plan.combined_options:
                scroll.mount(OptionRow(opt, initial=plan.default_options.get(opt.name, opt.default)))
        else:
            no_msg.display = True
            no_msg.update("[dim]No extra options for this conversion.[/dim]")
        self.query_one("#convert_btn", Button).disabled = False

    def _clear_options(self) -> None:
        for row in list(self.query(OptionRow)):
            row.remove()

    def action_focus_file(self) -> None:
        self.query_one(PathInput).focus_input()

    def action_focus_filter(self) -> None:
        if isinstance(self.focused, Input):
            return
        self.query_one("#fmt_filter", Input).focus()

    def action_convert(self) -> None:
        if isinstance(self.focused, Input):
            return
        self._start_convert()

    def action_undo(self) -> None:
        if isinstance(self.focused, Input):
            return
        deleted, kept, total = uih.delete_undo_targets()
        msg = f"Undid {total} entry/entries ({deleted} deleted, {kept} modified kept)." if total else "Nothing to undo."
        self.query_one("#log_view", Log).write_line(f"  ↩ {msg}")
        self._refresh_history()

    def action_refresh_tabs(self) -> None:
        self._refresh_history()
        self._refresh_deps()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "convert_btn":
            self._start_convert()
        elif bid == "cancel_btn" and self._cancel_event:
            self._cancel_event.set()
            self.query_one("#log_view", Log).write_line("  ⏹ Cancelling…")
        elif bid == "btn_hist_refresh":
            self._refresh_history()
        elif bid == "btn_hist_undo":
            self.action_undo()
        elif bid == "btn_deps_refresh":
            self._refresh_deps()

    def _start_convert(self) -> None:
        if not self._current_plan:
            return
        log = self.query_one("#log_view", Log)
        opts: dict = {}
        errors: list[str] = []
        for row in self.query(OptionRow):
            val, err = row.parsed_value()
            if err:
                errors.append(err)
            else:
                opts[row.opt.name] = val
        if errors:
            for e in errors:
                log.write_line(f"  ✗ {e}")
            return
        self._convert_worker(self._current_plan, opts)

    @work(thread=True)
    def _convert_worker(self, plan: engine.ConversionPlan, opts: dict) -> None:
        log = self.query_one("#log_view", Log)
        bar = self.query_one("#progress_bar", ProgressBar)
        cancel_btn = self.query_one("#cancel_btn", Button)
        conv_btn = self.query_one("#convert_btn", Button)
        self._cancel_event = threading.Event()

        for binary in plan.required_binaries:
            status = deps.check(binary)
            if status.installed:
                continue
            if not status.install_argv:
                self.call_from_thread(log.write_line, f"  ✗ {binary} missing — install manually.")
                return
            if not self.call_from_thread(self.push_screen_wait, InstallConfirmModal(binary, status)):
                self.call_from_thread(log.write_line, f"  Skipped — {binary} is required.")
                return

        self.call_from_thread(conv_btn.__setattr__, "disabled", True)
        self.call_from_thread(cancel_btn.__setattr__, "disabled", False)
        self.call_from_thread(bar.remove_class, "hidden")
        self.call_from_thread(bar.update, total=None, progress=0)
        self.call_from_thread(log.write_line, f"\n  ▶ {plan.hop_str}  →  {plan.output_path.name}")

        def on_ev(ev: engine.EngineEvent) -> None:
            if ev.kind == "hop_command":
                self.call_from_thread(log.write_line, f"    $ {ev.message}")
            elif ev.kind == "hop_warning":
                self.call_from_thread(log.write_line, f"    ⚠ {ev.message}")
            elif ev.kind == "hop_progress" and ev.progress is not None:
                self.call_from_thread(bar.update, total=100, progress=ev.progress * 100)

        report = engine.execute_plan(
            plan, opts,
            on_event=on_ev,
            cancel_event=self._cancel_event,
            record_history=True,
            mode="tui",
        )

        self.call_from_thread(bar.add_class, "hidden")
        self.call_from_thread(conv_btn.__setattr__, "disabled", False)
        self.call_from_thread(cancel_btn.__setattr__, "disabled", True)
        if report.success:
            outs = ", ".join(p.name for p in report.outputs)
            self.call_from_thread(log.write_line, f"  ✓ Done → {outs} ({uih.fmt_size(report.output_size)}, {uih.fmt_elapsed(report.elapsed_s)})")
        else:
            self.call_from_thread(log.write_line, f"  ✗ Failed: {report.error}")
        self.call_from_thread(self._refresh_history)

    def _refresh_history(self) -> None:
        hlog = self.query_one("#history_log", Log)
        hlog.clear()
        entries = hist_mod.read_entries(limit=60)
        if not entries:
            hlog.write_line("No conversion history yet.")
            return
        for e in reversed(entries):
            mark = "✓" if e.success else "✗"
            warn = " ⚠" if e.warnings else ""
            name = Path(e.src_path).name if not e.src_path.startswith(("http://", "https://")) else e.src_path
            hlog.write_line(f"{mark} [{uih.fmt_ago(e.ts):>8}] {e.src_fmt} → {e.dst_fmt}  {name}  ({e.mode}, {e.elapsed_s:.1f}s){warn}")

    def _refresh_deps(self) -> None:
        dlog = self.query_one("#deps_log", Log)
        dlog.clear()
        doc = deps.doctor_report()
        dlog.write_line(f"Graph: {doc['total_formats']} formats · {doc['total_primary_routes']} primary routes · {doc['total_specs']} total edges")
        dlog.write_line(f"Registry issues: {len(doc['registry_issues'])}")
        dlog.write_line("\nExternal Tools:")
        for b in doc["binaries"]:
            st = "✓" if b["installed"] else "✗"
            extra = b["version"] or b["health_note"] or b["install_cmd"] or ""
            dlog.write_line(f"  {st} {b['binary']:<15} {extra}")


def run_tui() -> None:
    MorphApp().run()


if __name__ == "__main__":
    run_tui()
