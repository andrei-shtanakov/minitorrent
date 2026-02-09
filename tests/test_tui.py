"""Tests for TUI module."""

from unittest.mock import MagicMock

import pytest

from textual.widgets import SelectionList

from minitorrent.client import FileInfo
from minitorrent.tui import DashboardApp, FileSelectorApp


@pytest.fixture
def mock_tui_client() -> MagicMock:
    """Mock client for TUI testing."""
    client = MagicMock()
    client.list_files.return_value = [
        FileInfo(index=0, path="video/movie.mkv", size=700 * 1024 * 1024, priority=4),
        FileInfo(index=1, path="video/sample.mkv", size=50 * 1024 * 1024, priority=4),
        FileInfo(index=2, path="readme.txt", size=1024, priority=0),
    ]
    client.list_all.return_value = []
    client.set_file_priorities.return_value = True
    return client


class TestFileSelectorApp:
    """Tests for FileSelectorApp."""

    @pytest.mark.anyio
    async def test_file_selector_loads_files(self, mock_tui_client: MagicMock) -> None:
        """File selector loads and displays files."""
        app = FileSelectorApp(mock_tui_client, torrent_id=1)
        async with app.run_test():
            sel_list = app.query_one(SelectionList)
            assert sel_list.option_count == 3

    @pytest.mark.anyio
    async def test_file_selector_confirm(self, mock_tui_client: MagicMock) -> None:
        """Pressing Enter applies file priorities."""
        app = FileSelectorApp(mock_tui_client, torrent_id=1)
        async with app.run_test() as pilot:
            # Default state: files 0,1 selected (priority!=0), file 2 not
            await pilot.press("enter")

        # No changes needed since state matches priorities
        mock_tui_client.set_file_priorities.assert_not_called()

    @pytest.mark.anyio
    async def test_file_selector_cancel(self, mock_tui_client: MagicMock) -> None:
        """Pressing Escape exits without changes."""
        app = FileSelectorApp(mock_tui_client, torrent_id=1)
        async with app.run_test() as pilot:
            await pilot.press("escape")

        mock_tui_client.set_file_priorities.assert_not_called()


class TestDashboardApp:
    """Tests for DashboardApp."""

    @pytest.mark.anyio
    async def test_dashboard_shows_table(self, mock_tui_client: MagicMock) -> None:
        """Dashboard creates table with correct columns."""
        from minitorrent.client import TorrentStatus

        mock_tui_client.list_all.return_value = [
            TorrentStatus(
                id=1,
                name="Test Torrent",
                progress=50.0,
                download_rate=100.0,
                upload_rate=50.0,
                peers=10,
                seeds=5,
                state="downloading",
                size=1024 * 1024,
                downloaded=512 * 1024,
            ),
        ]

        app = DashboardApp(mock_tui_client)
        async with app.run_test():
            from textual.widgets import DataTable

            table = app.query_one(DataTable)
            assert table.row_count == 1

    @pytest.mark.anyio
    async def test_dashboard_pause_resume(self, mock_tui_client: MagicMock) -> None:
        """Dashboard pause/resume keybindings work."""
        from minitorrent.client import TorrentStatus

        mock_tui_client.list_all.return_value = [
            TorrentStatus(
                id=1,
                name="Test Torrent",
                progress=50.0,
                download_rate=100.0,
                upload_rate=50.0,
                peers=10,
                seeds=5,
                state="downloading",
                size=1024 * 1024,
                downloaded=512 * 1024,
            ),
        ]

        app = DashboardApp(mock_tui_client)
        async with app.run_test() as pilot:
            await pilot.press("p")
            mock_tui_client.pause.assert_called_once_with(1)

            await pilot.press("r")
            mock_tui_client.resume.assert_called_once_with(1)
