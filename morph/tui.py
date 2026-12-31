"""
tui.py — the full-screen terminal app.

Three steps, left to right: choose a file, choose what it should become, press
Convert. Everything works from the keyboard; the footer shows the keys. All
conversion logic lives in session.py.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Iterable, Optional

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import (
    Button, Checkbox, Collapsible, DataTable, DirectoryTree, Footer, Input, Label, OptionList, ProgressBar, Select, Static, TabbedContent, TabPane,
)
from textual.widgets.option_list import Option

from . import deps, session
from . import history as hist_mod
from . import ui_helpers as uih
from .cli_convert import open_path
from .registry import ConverterSpec, OptionSpec, registry

_THEME = Theme(
    name="morph", dark=True,
    primary="#e3a857", secondary="#8fb3a5", accent="#e3a857", foreground="#e8e4dc", background="#191816", surface="#211f1c", panel="#2b2925",
    success="#93c47d", warning="#e3a857", error="#e06c5f",
    variables={"footer-key-foreground": "#e3a857", "input-cursor-background": "#e3a857", "block-cursor-foreground": "#191816"},
)
_EXISTS = [("Replace it (undo restores it)", "overwrite"), ("Keep both", "rename"), ("Skip", "skip")]


class _Tree(DirectoryTree):
    def filter_paths(self, paths: Iterable[Path]) -> Iterable[Path]:
        return [p for p in paths if not p.name.startswith((".", "$"))]


class Browser(ModalScreen[Optional[str]]):
    """Pick a file, or a folder to convert everything in it."""

    BINDINGS = [Binding("escape", "dismiss(None)", "Cancel"), Binding("backspace", "up", "Parent folder"), Binding("s", "folder", "Use this folder")]
    CSS = """
    Browser { align: center middle; background: $background 70%; }
    Browser > Vertical { width: 84; height: 80%; background: $surface; border: round $panel-lighten-2; padding: 1 2; }
    Browser #where { color: $text-muted; margin-bottom: 1; }
    Browser _Tree { height: 1fr; background: $surface; }
    Browser Horizontal { height: auto; margin-top: 1; }
    Browser Button { margin-right: 1; }
    """

    def __init__(self, start: Path) -> None:
        super().__init__()
        self.root = start

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(str(self.root), id="where")
            yield _Tree(self.root)
            with Horizontal():
                yield Button("Parent folder", id="up")
                yield Button("Use this folder", id="folder")
                yield Button("Cancel", id="cancel")

    def on_mount(self) -> None:
        self.query_one(_Tree).focus()

    def action_up(self) -> None:
        self.root = self.root.parent
        self.query_one(_Tree).path = self.root
        self.query_one("#where", Static).update(str(self.root))

    def action_folder(self) -> None:
        node = self.query_one(_Tree).cursor_node
        path = node.data.path if node and node.data else self.root
        self.dismiss(str(path if path.is_dir() else path.parent))

    @on(DirectoryTree.FileSelected)
    def _file(self, event: DirectoryTree.FileSelected) -> None:
        self.dismiss(str(event.path))

    @on(Button.Pressed)
    def _button(self, event: Button.Pressed) -> None:
        if event.button.id == "up":
            self.action_up()
        elif event.button.id == "folder":
            self.action_folder()
        else:
            self.dismiss(None)


class OptionField(Vertical):
    """One converter option, shown with its explanation."""

    def __init__(self, opt: OptionSpec) -> None:
        super().__init__(classes="option")
        self.opt = opt

    def compose(self) -> ComposeResult:
        name = max(self.opt.flags, key=len).lstrip("-").replace("-", " ").capitalize()
        if self.opt.action:
            yield Checkbox(name, id="field")
        else:
            yield Label(name, classes="option-name")
            if self.opt.choices:
                yield Select([(c, c) for c in self.opt.choices], prompt=str(self.opt.default or "Default"), id="field")
            else:
                yield Input(placeholder="" if self.opt.default is None else str(self.opt.default), id="field")
        yield Label(self.opt.help, classes="option-help")

    def value(self) -> tuple[Any, Optional[str]]:
        """(value or None when left alone, problem)."""
        raw = self.query_one("#field").value  # type: ignore[attr-defined]
        if raw in ("", None, False) or raw is Select.BLANK or not isinstance(raw, (str, bool)):
            return None, None
        return uih.parse_option_value(self.opt, raw)


class MorphApp(App):
    TITLE = "morph"
    ENABLE_COMMAND_PALETTE = True
    BINDINGS = [
        Binding("ctrl+o", "browse", "Browse"),
        Binding("ctrl+f", "find", "Find format"),
        Binding("ctrl+r", "convert", "Convert", priority=True),
        Binding("ctrl+z", "undo", "Undo", priority=True),
        Binding("escape", "cancel", "Stop", show=False),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]
    CSS = """
    Screen { background: $background; }
    TabbedContent { height: 1fr; }
    TabPane { padding: 1 2 0 2; }
    #source-row { height: 3; }
    #path_field { width: 1fr; }
    #browse { width: 12; margin-left: 1; }
    #source-info { height: 2; padding: 0 1; color: $text-muted; }
    #work { height: 1fr; }
    #left { width: 34; margin-right: 3; }
    #filter { margin-bottom: 1; }
    #targets { height: 1fr; background: $background; border: none; padding: 0; scrollbar-size-vertical: 1; scrollbar-background: $background; }
    #targets > .option-list--option-disabled { color: $text-muted; }
    #right { width: 1fr; }
    #plan { height: 1fr; scrollbar-size-vertical: 1; scrollbar-background: $background; padding-right: 1; }
    #route_summary { margin-bottom: 1; }
    .field-name, .option-name { color: $text-muted; padding: 0 1; }
    #plan Select, #plan Input { margin-bottom: 1; }
    #options { background: $background; border: none; padding: 0; margin-bottom: 1; }
    .option { height: auto; margin-bottom: 1; }
    .option Input, .option Select { margin-bottom: 0; }
    .option Checkbox { background: $background; border: none; padding: 0 1; }
    .option-help { color: $text-muted; padding: 0 1; }
    #action { height: auto; padding-top: 1; }
    #convert { width: 24; }
    #status { height: auto; padding: 1 1 0 1; }
    #bar { margin: 1 1 0 1; }
    #after { height: 3; margin-top: 1; }
    #after Button { margin-right: 1; }
    DataTable { height: 1fr; background: $background; }
    .note { color: $text-muted; padding: 0 1 1 1; }
    """

    def __init__(self, path: str = "") -> None:
        super().__init__()
        self.start_path = path
        self.selection: Optional[session.Selection] = None
        self.fmt: Optional[str] = None
        self.routes: list[tuple[str, list[ConverterSpec]]] = []
        self.outcome: Optional[session.Outcome] = None
        self.cancel_event: Optional[threading.Event] = None
        self._output_edited = False

    # ── layout ──

    def compose(self) -> ComposeResult:
        with TabbedContent(id="tabs"):
            with TabPane("Convert", id="tab-convert"):
                with Horizontal(id="source-row"):
                    yield Input(self.start_path, placeholder="Path, folder, *.png or web address. You can also drag files here.", id="path_field")
                    yield Button("Browse", id="browse")
                yield Static("", id="source-info")
                with Horizontal(id="work"):
                    with Vertical(id="left"):
                        yield Input(placeholder="Find a format", id="filter")
                        yield OptionList(id="targets")
                    with Vertical(id="right"):
                        with VerticalScroll(id="plan", can_focus=False):
                            yield Static("", id="route_summary")
                            yield Checkbox("Combine all files into one", id="combine")
                            yield Label("Method", classes="field-name", id="route-label")
                            yield Select([], id="route", allow_blank=True)
                            yield Label("Save as", classes="field-name", id="output-label")
                            yield Input(id="output")
                            yield Label("If it already exists", classes="field-name")
                            yield Select(_EXISTS, value="overwrite", allow_blank=False, id="exists")
                            yield Collapsible(title="Options", id="options")
                        with Vertical(id="action"):
                            yield Button("Convert", id="convert", variant="primary")
                            yield ProgressBar(id="bar", show_eta=False)
                            yield Static("", id="status")
                            with Horizontal(id="after"):
                                yield Button("Open", id="open")
                                yield Button("Show in folder", id="folder")
                                yield Button("Undo", id="undo")
            with TabPane("History", id="tab-history"):
                yield Label("Everything morph converted, newest first. Enter opens a result; Ctrl+Z undoes the last operation.", classes="note")
                yield DataTable(id="history", cursor_type="row", zebra_stripes=False)
            with TabPane("Tools", id="tab-tools"):
                yield Label("Programs that let morph do more. Press Enter on one that is not installed to install it.", classes="note")
                yield DataTable(id="tools", cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        self.register_theme(_THEME)
        self.theme = "morph"
        self.query_one("#work").display = False
        for name in ("#bar", "#after"):
            self.query_one(name).display = False
        self.query_one("#history", DataTable).add_columns("When", "File", "Became", "Result", "Time")
        self.query_one("#tools", DataTable).add_columns("Tool", "Status", "What it adds")
        self.query_one("#path_field").focus()
        self._welcome()
        if self.start_path:
            self._load(self.start_path)

    def _welcome(self) -> None:
        recent = [e for e in reversed(hist_mod.read_entries(limit=30)) if e.success and Path(e.src_path).exists()]
        names = list(dict.fromkeys(e.src_path for e in recent))[:3]
        lines = Text("Choose a file to see everything it can become.")
        if names:
            lines.append("  Recent: " + ", ".join(Path(n).name for n in names))
        self.query_one("#source-info", Static).update(lines)

    # ── step 1: the source ──

    @on(Input.Changed, "#path_field")
    def _path_changed(self, event: Input.Changed) -> None:
        self._load(event.value)

    @on(Input.Submitted, "#path_field")
    def _path_submitted(self) -> None:
        if self.selection:
            self.query_one("#targets").focus()

    @on(Button.Pressed, "#browse")
    def action_browse(self) -> None:
        current = Path(self.query_one("#path_field", Input).value.strip().strip('"') or ".").expanduser()
        start = current if current.is_dir() else current.parent if current.parent.is_dir() else Path.cwd()

        def chosen(path: Optional[str]) -> None:
            if path:
                self.query_one("#path_field", Input).value = path
        self.push_screen(Browser(start.absolute()), chosen)

    @work(thread=True, exclusive=True, group="load")
    def _load(self, text: str) -> None:
        """Look at the source on a thread: folders can be large and tools slow to detect."""
        import time

        from textual.worker import get_current_worker

        worker = get_current_worker()
        time.sleep(0.2)  # wait for a pause in typing
        if worker.is_cancelled:
            return
        sel = session.Selection(session.split_paths(text))
        groups = sel.targets() if sel else []
        if not worker.is_cancelled:
            self.call_from_thread(self._show_source, text, sel, groups)
        details = sel.details() if sel else ""
        if details and not worker.is_cancelled:
            self.call_from_thread(self._show_details, sel, details)

    def _show_source(self, text: str, sel: session.Selection, groups: list) -> None:
        info = self.query_one("#source-info", Static)
        self.selection = sel if sel and groups else None
        self.groups = groups
        self.query_one("#work").display = bool(self.selection)
        if self.selection:
            info.update(Text.assemble((sel.title, "bold"), f"  {sel.subtitle}"))
            self.query_one("#filter", Input).value = ""
            self._fill_targets("")
        elif sel:
            info.update(f"morph does not know what to do with .{sel.src} files.")
        elif text.strip():
            info.update("No file there yet." if len(text.strip()) > 2 else "")
        else:
            self._welcome()

    def _show_details(self, sel: session.Selection, details: str) -> None:
        if sel is self.selection:
            self.query_one("#source-info", Static).update(Text.assemble((sel.title, "bold"), f"  {sel.subtitle} · {details}"))

    # ── step 2: the target ──

    def action_find(self) -> None:
        if self.selection:
            self.query_one("#tabs", TabbedContent).active = "tab-convert"
            self.query_one("#filter").focus()

    @on(Input.Changed, "#filter")
    def _filter_changed(self, event: Input.Changed) -> None:
        self._fill_targets(event.value)

    @on(Input.Submitted, "#filter")
    def _filter_submitted(self) -> None:
        self.query_one("#output").focus()

    def _fill_targets(self, query: str) -> None:
        assert self.selection
        query = query.strip().lower().lstrip(".")
        box = self.query_one("#targets", OptionList)
        box.clear_options()
        seen: set[str] = set()
        first: Optional[int] = None
        for title, targets in self.groups:
            hits = [t for t in targets if not query or t.fmt.startswith(query) or query in t.title.lower()]
            if query:
                hits = [t for t in hits if t.fmt not in seen]
            if not hits:
                continue
            if box.option_count:
                box.add_option(None)
            box.add_option(Option(Text(title, "bold"), disabled=True))
            for t in hits:
                seen.add(t.fmt)
                label = Text.assemble((f"{t.fmt:<10}", "" if not t.missing else "dim"), (t.title, "dim"))
                if t.missing:
                    label.append("  needs a tool", "dim italic")
                elif t.files < len(self.selection.files):
                    label.append(f"  {t.files} files", "dim italic")
                if first is None or t.fmt == query:
                    first = box.option_count
                box.add_option(Option(label, id=f"{title}:{t.fmt}"))
        if first is not None:
            box.highlighted = first
        elif query:
            box.add_option(Option(f"No format matches {query}", disabled=True))

    @on(OptionList.OptionHighlighted, "#targets")
    def _target_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_id:
            self._choose(event.option_id.split(":", 1)[1])

    @on(OptionList.OptionSelected, "#targets")
    def _target_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_id:
            self._choose(event.option_id.split(":", 1)[1])
            self.query_one("#convert").focus()

    def _choose(self, fmt: str) -> None:
        if not self.selection or fmt == self.fmt and self._shown_for is self.selection:
            return
        self.fmt, self._shown_for = fmt, self.selection
        self.routes = self.selection.routes(fmt)
        select = self.query_one("#route", Select)
        with self.prevent(Select.Changed):
            select.set_options([(label, i) for i, (label, _) in enumerate(self.routes)])
            if self.routes:
                select.value = 0
        select.display = self.query_one("#route-label").display = len(self.routes) > 1
        combine = self.query_one("#combine", Checkbox)
        combine.display = self.selection.can_combine(fmt)
        with self.prevent(Checkbox.Changed):
            combine.value = combine.display and fmt in ("pdf", "xlsx", "zip")
        self._output_edited = False
        self._refresh_plan()
        self._reset_result()

    _shown_for: Optional[session.Selection] = None

    def _route(self) -> Optional[list[ConverterSpec]]:
        """The picked method, or None for automatic (which may fall back to others)."""
        value = self.query_one("#route", Select).value
        return self.routes[value][1] if isinstance(value, int) and 0 < value < len(self.routes) else None

    @property
    def _combining(self) -> bool:
        box = self.query_one("#combine", Checkbox)
        return bool(box.display and box.value)

    @on(Select.Changed, "#route")
    @on(Checkbox.Changed, "#combine")
    def _refresh_plan(self) -> None:
        if not (self.selection and self.fmt):
            return
        sel, fmt, route = self.selection, self.fmt, self._route()
        if route is None and self.routes:
            quality, notes = sel.about(fmt, self.routes[0][1])
        else:
            quality, notes = sel.about(fmt, route)
        head = Text.assemble((f"{sel.title} → {fmt}", "bold"), "\n", (quality.capitalize() + ".", "dim"))
        for note in notes:
            head.append(f"\n{note[:1].upper()}{note[1:]}.", "dim")
        self.query_one("#route_summary", Static).update(head)
        if not self._output_edited:
            with self.prevent(Input.Changed):
                self.query_one("#output", Input).value = str(sel.default_output(fmt, combine=self._combining))
        self.query_one("#output-label", Label).update("Save as" if sel.single or self._combining else "Save in folder")
        self._fill_options(sel.options(fmt, route or (self.routes[0][1] if self.routes else None)))

    @work(exclusive=True, group="options")
    async def _fill_options(self, specs: list[OptionSpec]) -> None:
        box = self.query_one("#options", Collapsible)
        content = box.query_one("Contents")
        with self.batch_update():
            await content.remove_children()
            await content.mount_all([OptionField(o) for o in specs])
        box.display = bool(specs)
        box.title = f"Options ({len(specs)})"
        box.collapsed = True

    @on(Input.Changed, "#output")
    def _output_changed(self) -> None:
        self._output_edited = True

    # ── step 3: convert ──

    def _reset_result(self) -> None:
        if self.cancel_event is None:
            self.query_one("#status", Static).update("")
            self.query_one("#after").display = False
            self.query_one("#bar").display = False

    def _say(self, message: Text | str) -> None:
        self.query_one("#status", Static).update(message)

    @on(Button.Pressed, "#convert")
    def action_convert(self) -> None:
        if self.cancel_event is not None:
            self.action_cancel()
            return
        if not (self.selection and self.fmt):
            self.query_one("#path_field").focus()
            return
        options: dict[str, Any] = {}
        for item in self.query(OptionField):
            value, problem = item.value()
            if problem:
                self.query_one("#options", Collapsible).collapsed = False
                self._say(Text(problem, "red"))
                item.query_one("#field").focus()
                return
            if value is not None:
                options[item.opt.name] = value
        output = Path(self.query_one("#output", Input).value.strip().strip('"')).expanduser()
        self.cancel_event = threading.Event()
        button = self.query_one("#convert", Button)
        button.label, button.variant = "Stop", "default"
        self.query_one("#after").display = False
        bar = self.query_one("#bar", ProgressBar)
        bar.display = True
        bar.update(total=None, progress=0)
        self._say("Starting")
        self._convert(self.selection, self.fmt, output, self._route(), options, self._combining, str(self.query_one("#exists", Select).value))

    @work(thread=True, exclusive=True, group="convert")
    def _convert(self, sel: session.Selection, fmt: str, output: Path, route: Any, options: dict, combine: bool, exists: str) -> None:
        def update(u: session.Update) -> None:
            self.call_from_thread(self._progress, u)

        outcome = session.run(sel, fmt, output, route=route, options=options, combine=combine, if_exists=exists, on_update=update,
                              cancel=self.cancel_event)
        self.call_from_thread(self._finished, outcome)

    def _progress(self, u: session.Update) -> None:
        self.query_one("#bar", ProgressBar).update(total=None if u.fraction is None else 100, progress=(u.fraction or 0) * 100)
        self._say(u.text)

    def _finished(self, outcome: session.Outcome) -> None:
        self.cancel_event, self.outcome = None, outcome
        button = self.query_one("#convert", Button)
        button.label, button.variant = "Convert", "primary"
        self.query_one("#bar").display = False
        message = Text()
        if outcome.cancelled:
            message.append("Stopped. Nothing was left half-written.")
        elif outcome.outputs:
            name = outcome.outputs[0].name + (f" and {len(outcome.outputs) - 1} more" if len(outcome.outputs) > 1 else "")
            message.append("✓ ", "green")
            message.append(name, "bold")
            message.append(f"  {outcome.summary} · {uih.fmt_elapsed(outcome.elapsed)}", "dim")
        elif not outcome.errors:
            message.append(outcome.summary or "Nothing needed converting.")
        for name, error in outcome.errors[:4]:
            message.append("\n" * bool(message) + f"✗ {name}: ", "red")
            message.append(" ".join(error.split())[:300])
        for warning in outcome.warnings[:3]:
            message.append(f"\n! {warning}", "dim")
        self._say(message)
        self.query_one("#after").display = bool(outcome.outputs)
        if outcome.outputs:
            self.query_one("#open").focus()

    def action_cancel(self) -> None:
        if self.cancel_event is not None:
            self.cancel_event.set()
            self._say("Stopping")

    @on(Button.Pressed, "#open")
    def _open_result(self) -> None:
        if self.outcome and self.outcome.outputs:
            open_path(self.outcome.outputs[0])

    @on(Button.Pressed, "#folder")
    def _open_folder(self) -> None:
        if self.outcome and self.outcome.outputs:
            open_path(self.outcome.outputs[0].parent)

    @on(Button.Pressed, "#undo")
    def action_undo(self) -> None:
        if self.cancel_event is not None:
            return
        changed, kept, entries = uih.delete_undo_targets()
        if not entries:
            self.notify("There is nothing to undo.")
            return
        extra = f" Kept {kept} you changed since." if kept else ""
        self.notify(f"Undid the last operation ({changed} file{'s' * (changed != 1)}).{extra}")
        self._reset_result()
        self._fill_history()

    # ── history and tools ──

    @on(TabbedContent.TabActivated)
    def _tab(self, event: TabbedContent.TabActivated) -> None:
        if event.pane.id == "tab-history":
            self._fill_history()
        elif event.pane.id == "tab-tools":
            self._fill_tools()

    def _fill_history(self) -> None:
        table = self.query_one("#history", DataTable)
        table.clear()
        for e in reversed(hist_mod.read_entries(limit=200)):
            result = Text(Path(e.dst_path).name) if e.success else Text(" ".join((e.error or "failed").split())[:60], "red")
            table.add_row(uih.fmt_ago(e.ts), Text(Path(e.src_path).name[:40]), e.dst_fmt, result, uih.fmt_elapsed(e.elapsed_s),
                          key=f"{table.row_count}|{e.dst_path}")

    @on(DataTable.RowSelected, "#history")
    def _open_history(self, event: DataTable.RowSelected) -> None:
        path = Path(str(event.row_key.value).split("|", 1)[1])
        if path.exists():
            open_path(path)
        else:
            self.notify("That file is no longer there.", severity="warning")

    @work(thread=True, exclusive=True, group="tools")
    def _fill_tools(self) -> None:
        rows = [(name, deps.check(name), adds) for name, adds in deps.UNLOCKS.items() if name in registry.known_binaries()]
        rows.sort(key=lambda r: r[1].installed)

        def show() -> None:
            table = self.query_one("#tools", DataTable)
            table.clear()
            for name, status, adds in rows:
                table.add_row(uih.tool_name(name), Text("installed", "green") if status.installed else Text("not installed", "yellow"),
                              adds[:1].upper() + adds[1:], key=name)
        self.call_from_thread(show)

    @on(DataTable.RowSelected, "#tools")
    def _install(self, event: DataTable.RowSelected) -> None:
        name = str(event.row_key.value)
        if deps.check(name).installed:
            self.notify(f"{uih.tool_name(name)} is already installed.")
            return
        # The installer may ask questions, so give it the real terminal.
        with self.suspend():
            deps.ensure(name)
            input("\nPress Enter to return to morph ")
        deps.refresh()
        self._fill_tools()
        self._load(self.query_one("#path_field", Input).value)


def run_tui(path: str = "") -> None:
    MorphApp(path).run()


if __name__ == "__main__":
    run_tui()
