"""
TUI applications for MiniTorrent.

- FileSelectorApp: interactive file selection for a torrent
- DashboardApp: live monitoring dashboard with torrent management
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import (
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    SelectionList,
)

if TYPE_CHECKING:
    from .client import FileInfo


PRIORITY_NAMES = {0: "skip", 1: "low", 4: "normal", 7: "high"}


def _format_size(size_bytes: int) -> str:
    """Format bytes to human readable."""
    size: float = float(size_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if abs(size) < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"


# ============ File Selector ============


class FileSelectorApp(App[None]):
    """Interactive file selector for a torrent."""

    BINDINGS = [
        Binding("enter", "confirm", "Confirm"),
        Binding("escape", "cancel", "Cancel"),
        Binding("a", "select_all", "Select All"),
        Binding("n", "deselect_all", "Deselect All"),
    ]

    def __init__(
        self,
        client: Any,
        torrent_id: int,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.client = client
        self.torrent_id = torrent_id
        self._files: list[FileInfo] = []

    def compose(self) -> ComposeResult:
        yield Header()
        yield Label("Select files to download (Enter=confirm, Escape=cancel)")
        self._files = self.client.list_files(self.torrent_id) or []
        if not self._files:
            yield Label("[bold red]No files or metadata not loaded yet.[/bold red]")
        else:
            selections = [
                (
                    f"{f.path} ({_format_size(f.size)})",
                    f.index,
                    f.priority != 0,
                )
                for f in self._files
            ]
            yield SelectionList[int](*selections)
        yield Footer()

    def action_confirm(self) -> None:
        """Apply selection and exit."""
        try:
            sel_list = self.query_one(SelectionList)
        except Exception:
            self.exit()
            return

        selected = set(sel_list.selected)
        priorities: dict[int, int] = {}
        for f in self._files:
            if f.index in selected and f.priority == 0:
                priorities[f.index] = 4  # normal
            elif f.index not in selected and f.priority != 0:
                priorities[f.index] = 0  # skip

        if priorities:
            self.client.set_file_priorities(self.torrent_id, priorities)
        self.exit()

    def action_cancel(self) -> None:
        """Exit without changes."""
        self.exit()

    def action_select_all(self) -> None:
        """Select all files."""
        try:
            self.query_one(SelectionList).select_all()
        except Exception:
            pass

    def action_deselect_all(self) -> None:
        """Deselect all files."""
        try:
            self.query_one(SelectionList).deselect_all()
        except Exception:
            pass


# ============ Dashboard ============


class FileSelectScreen(Screen[None]):
    """Screen for selecting files within a torrent from the dashboard."""

    BINDINGS = [
        Binding("enter", "confirm", "Confirm"),
        Binding("escape", "cancel", "Back"),
        Binding("a", "select_all", "Select All"),
        Binding("n", "deselect_all", "Deselect All"),
    ]

    def __init__(
        self,
        client: Any,
        torrent_id: int,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.client = client
        self.torrent_id = torrent_id
        self._files: list[FileInfo] = []

    def compose(self) -> ComposeResult:
        yield Header()
        yield Label("Select files (Enter=apply, Escape=back)")
        self._files = self.client.list_files(self.torrent_id) or []
        if not self._files:
            yield Label("[bold red]No files or metadata not loaded yet.[/bold red]")
        else:
            selections = [
                (
                    f"{f.path} ({_format_size(f.size)})",
                    f.index,
                    f.priority != 0,
                )
                for f in self._files
            ]
            yield SelectionList[int](*selections)
        yield Footer()

    def action_confirm(self) -> None:
        """Apply selection and go back."""
        try:
            sel_list = self.query_one(SelectionList)
        except Exception:
            self.app.pop_screen()
            return

        selected = set(sel_list.selected)
        priorities: dict[int, int] = {}
        for f in self._files:
            if f.index in selected and f.priority == 0:
                priorities[f.index] = 4
            elif f.index not in selected and f.priority != 0:
                priorities[f.index] = 0

        if priorities:
            self.client.set_file_priorities(self.torrent_id, priorities)
        self.app.pop_screen()

    def action_cancel(self) -> None:
        """Go back without changes."""
        self.app.pop_screen()

    def action_select_all(self) -> None:
        try:
            self.query_one(SelectionList).select_all()
        except Exception:
            pass

    def action_deselect_all(self) -> None:
        try:
            self.query_one(SelectionList).deselect_all()
        except Exception:
            pass


class AddTorrentScreen(Screen[None]):
    """Screen for adding a torrent from the dashboard."""

    BINDINGS = [
        Binding("escape", "cancel", "Back"),
    ]

    def __init__(self, client: Any, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.client = client

    def compose(self) -> ComposeResult:
        yield Header()
        yield Label("Enter magnet link or .torrent path:")
        yield Input(placeholder="magnet:?xt=urn:btih:...")
        yield Label("", id="add-result")
        yield Footer()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Handle torrent addition."""
        source = event.value.strip()
        result_label = self.query_one("#add-result", Label)

        if not source:
            result_label.update("[yellow]Please enter a magnet link or path[/yellow]")
            return

        try:
            torrent_id = self.client.add(source)
            result_label.update(f"[green]Added torrent #{torrent_id}[/green]")
            self.set_timer(1.0, lambda: self.app.pop_screen())
        except Exception as e:
            result_label.update(f"[red]Error: {e}[/red]")

    def action_cancel(self) -> None:
        self.app.pop_screen()


class DashboardApp(App[None]):
    """Live torrent monitoring dashboard."""

    BINDINGS = [
        Binding("a", "add_torrent", "Add"),
        Binding("d", "delete_torrent", "Delete"),
        Binding("p", "pause_torrent", "Pause"),
        Binding("r", "resume_torrent", "Resume"),
        Binding("f", "show_files", "Files"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, client: Any, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.client = client
        self._row_keys: dict[int, Any] = {}  # torrent_id -> row_key
        self._col_keys: list[Any] = []

    def compose(self) -> ComposeResult:
        yield Header()
        table = DataTable(cursor_type="row")
        table.id = "torrents"
        yield table
        yield Footer()

    def on_mount(self) -> None:
        """Initialize table and start refresh timer."""
        table = self.query_one("#torrents", DataTable)
        self._col_keys = [
            table.add_column("ID", key="id"),
            table.add_column("Name", key="name"),
            table.add_column("Progress", key="progress"),
            table.add_column("Down", key="down"),
            table.add_column("Up", key="up"),
            table.add_column("Peers", key="peers"),
            table.add_column("State", key="state"),
        ]
        self._refresh_table()
        self.set_interval(1.0, self._refresh_table)

    def _refresh_table(self) -> None:
        """Update table data."""
        table = self.query_one("#torrents", DataTable)
        torrents = self.client.list_all()
        current_ids = {t.id for t in torrents}

        # Remove rows for torrents that no longer exist
        for tid in list(self._row_keys):
            if tid not in current_ids:
                table.remove_row(self._row_keys[tid])
                del self._row_keys[tid]

        # Update existing / add new rows
        for t in torrents:
            if t.id in self._row_keys:
                rk = self._row_keys[t.id]
                table.update_cell(rk, "name", t.name[:35])
                table.update_cell(rk, "progress", f"{t.progress:.1f}%")
                table.update_cell(rk, "down", f"{t.download_rate:.1f}")
                table.update_cell(rk, "up", f"{t.upload_rate:.1f}")
                table.update_cell(rk, "peers", str(t.peers))
                table.update_cell(rk, "state", t.state)
            else:
                rk = table.add_row(
                    str(t.id),
                    t.name[:35],
                    f"{t.progress:.1f}%",
                    f"{t.download_rate:.1f}",
                    f"{t.upload_rate:.1f}",
                    str(t.peers),
                    t.state,
                    key=str(t.id),
                )
                self._row_keys[t.id] = rk

    def _get_selected_torrent_id(self) -> int | None:
        """Get torrent ID of the currently highlighted row."""
        table = self.query_one("#torrents", DataTable)
        if table.row_count == 0:
            return None
        try:
            row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
            return int(str(row_key.value))
        except Exception:
            return None

    def action_add_torrent(self) -> None:
        self.push_screen(AddTorrentScreen(self.client))

    def action_delete_torrent(self) -> None:
        tid = self._get_selected_torrent_id()
        if tid is not None:
            self.client.remove(tid)

    def action_pause_torrent(self) -> None:
        tid = self._get_selected_torrent_id()
        if tid is not None:
            self.client.pause(tid)

    def action_resume_torrent(self) -> None:
        tid = self._get_selected_torrent_id()
        if tid is not None:
            self.client.resume(tid)

    def action_show_files(self) -> None:
        tid = self._get_selected_torrent_id()
        if tid is not None:
            self.push_screen(FileSelectScreen(self.client, tid))


# ============ Entry points ============


def run_file_selector(client: Any, torrent_id: int) -> None:
    """Run file selector TUI for a torrent."""
    app = FileSelectorApp(client, torrent_id)
    app.run()


def run_dashboard(client: Any) -> None:
    """Run the dashboard TUI."""
    app = DashboardApp(client)
    app.run()
