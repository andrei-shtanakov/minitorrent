"""Tests for CLI module."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from minitorrent.cli import main
from minitorrent.client import FileInfo, TorrentStatus
from minitorrent.config import Config


@pytest.fixture
def cli_runner() -> CliRunner:
    """Create Click test runner."""
    return CliRunner()


@pytest.fixture
def mock_client():
    """Mock Client class for CLI testing."""
    with patch("minitorrent.cli.Client") as mock_cls:
        mock_instance = MagicMock()
        mock_cls.return_value = mock_instance
        yield mock_instance


@pytest.fixture
def mock_ensure_config(temp_dir: Path):
    """Mock ensure_config to return test config."""
    with patch("minitorrent.cli.ensure_config") as mock:
        config = Config(download_dir=str(temp_dir))
        mock.return_value = config
        yield mock


@pytest.fixture
def mock_daemon_not_running():
    """Mock daemon as not running."""
    with patch("minitorrent.cli.DaemonClient") as mock_cls:
        mock_instance = MagicMock()
        mock_instance.is_running.return_value = False
        mock_cls.return_value = mock_instance
        yield mock_instance


@pytest.fixture
def mock_daemon_running():
    """Mock daemon as running."""
    with patch("minitorrent.cli.DaemonClient") as mock_cls:
        mock_instance = MagicMock()
        mock_instance.is_running.return_value = True
        mock_cls.return_value = mock_instance
        yield mock_instance


class TestDaemonCommands:
    """Tests for daemon management commands."""

    def test_daemon_status_not_running(
        self,
        cli_runner: CliRunner,
        mock_ensure_config: MagicMock,
    ) -> None:
        """Daemon status shows not running."""
        with patch("minitorrent.cli.get_daemon_pid", return_value=None):
            result = cli_runner.invoke(main, ["daemon", "status"])

        assert result.exit_code == 0
        assert "not running" in result.output

    def test_daemon_status_running(
        self,
        cli_runner: CliRunner,
        mock_ensure_config: MagicMock,
        mock_daemon_running: MagicMock,
    ) -> None:
        """Daemon status shows running with PID."""
        with patch("minitorrent.cli.get_daemon_pid", return_value=12345):
            result = cli_runner.invoke(main, ["daemon", "status"])

        assert result.exit_code == 0
        assert "running" in result.output.lower()
        assert "12345" in result.output

    def test_daemon_stop_not_running(
        self,
        cli_runner: CliRunner,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Daemon stop when not running shows message."""
        result = cli_runner.invoke(main, ["daemon", "stop"])

        assert result.exit_code == 0
        assert "not running" in result.output.lower()


class TestAddCommand:
    """Tests for 'mt add' command."""

    def test_add_magnet(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Adding magnet link shows success message."""
        mock_client.add.return_value = 1
        mock_client.status.return_value = MagicMock(name="Test Torrent", state="downloading")

        result = cli_runner.invoke(main, ["add", "magnet:?xt=urn:btih:abc"])

        assert result.exit_code == 0
        assert "Added torrent #1" in result.output
        mock_client.add.assert_called_once_with("magnet:?xt=urn:btih:abc")

    def test_add_error(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Adding invalid source shows error."""
        mock_client.add.side_effect = Exception("Invalid source")

        result = cli_runner.invoke(main, ["add", "invalid"])

        assert result.exit_code == 1
        assert "Error" in result.output


class TestListCommand:
    """Tests for 'mt list' command."""

    def test_list_empty(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Empty list shows appropriate message."""
        mock_client.list_all.return_value = []

        result = cli_runner.invoke(main, ["list"])

        assert result.exit_code == 0
        assert "No active torrents" in result.output

    def test_list_with_torrents(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """List shows torrent table."""
        mock_client.list_all.return_value = [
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
            )
        ]

        result = cli_runner.invoke(main, ["list"])

        assert result.exit_code == 0
        assert "Test Torrent" in result.output


class TestStatusCommand:
    """Tests for 'mt status' command."""

    def test_status_found(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Status shows torrent details."""
        mock_client.status.return_value = TorrentStatus(
            id=1,
            name="Test Torrent",
            progress=75.0,
            download_rate=100.0,
            upload_rate=50.0,
            peers=10,
            seeds=5,
            state="downloading",
            size=1024 * 1024,
            downloaded=768 * 1024,
        )

        result = cli_runner.invoke(main, ["status", "1"])

        assert result.exit_code == 0
        assert "Test Torrent" in result.output
        assert "downloading" in result.output

    def test_status_not_found(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Status shows error for missing torrent."""
        mock_client.status.return_value = None

        result = cli_runner.invoke(main, ["status", "999"])

        assert result.exit_code == 1
        assert "not found" in result.output


class TestPauseResumeCommands:
    """Tests for 'mt pause' and 'mt resume' commands."""

    def test_pause_success(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Pause shows success message."""
        mock_client.pause.return_value = True

        result = cli_runner.invoke(main, ["pause", "1"])

        assert result.exit_code == 0
        assert "Paused" in result.output

    def test_pause_not_found(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Pause shows error for missing torrent."""
        mock_client.pause.return_value = False

        result = cli_runner.invoke(main, ["pause", "999"])

        assert result.exit_code == 0
        assert "not found" in result.output

    def test_resume_success(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Resume shows success message."""
        mock_client.resume.return_value = True

        result = cli_runner.invoke(main, ["resume", "1"])

        assert result.exit_code == 0
        assert "Resumed" in result.output


class TestRemoveCommand:
    """Tests for 'mt remove' command."""

    def test_remove_success(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Remove shows success message."""
        mock_client.remove.return_value = True

        result = cli_runner.invoke(main, ["remove", "1"])

        assert result.exit_code == 0
        assert "Removed" in result.output

    def test_remove_with_files(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Remove with --delete-files flag."""
        mock_client.remove.return_value = True

        result = cli_runner.invoke(main, ["remove", "1", "--delete-files"])

        assert result.exit_code == 0
        mock_client.remove.assert_called_once_with(1, True)


class TestConfigCommand:
    """Tests for 'mt config' command."""

    def test_config_show(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
        temp_dir: Path,
    ) -> None:
        """Config shows current settings."""
        result = cli_runner.invoke(main, ["config"])

        assert result.exit_code == 0
        assert "Configuration" in result.output
        assert "download_dir" in result.output
        assert "port" in result.output

    def test_config_update(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
        temp_dir: Path,
    ) -> None:
        """Config updates settings."""
        with patch("minitorrent.cli.save_config"):
            result = cli_runner.invoke(main, ["config", "--port", "6889"])

        assert result.exit_code == 0
        assert "Config updated" in result.output


class TestFilesCommand:
    """Tests for 'mt files' command."""

    def test_files_found(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Files command shows table with files."""
        mock_client.list_files.return_value = [
            FileInfo(index=0, path="video/movie.mkv", size=700 * 1024 * 1024, priority=4),
            FileInfo(index=1, path="readme.txt", size=1024, priority=0),
        ]

        result = cli_runner.invoke(main, ["files", "1"])

        assert result.exit_code == 0
        assert "movie.mkv" in result.output
        assert "readme.txt" in result.output

    def test_files_not_found(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Files command shows error for missing torrent."""
        mock_client.list_files.return_value = None

        result = cli_runner.invoke(main, ["files", "999"])

        assert result.exit_code == 1
        assert "not found" in result.output


class TestSelectCommand:
    """Tests for 'mt select' command."""

    def test_select_command(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Select command calls run_file_selector."""
        mock_client.status.return_value = MagicMock(name="Test", state="downloading")

        with patch("minitorrent.tui.run_file_selector") as mock_selector:
            result = cli_runner.invoke(main, ["select", "1"])

        # Should not fail — selector is called
        assert result.exit_code == 0
        mock_selector.assert_called_once()


class TestAddWithSelect:
    """Tests for 'mt add --select' flag."""

    def test_add_with_select(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Add with --select calls run_file_selector."""
        mock_client.add.return_value = 1
        mock_client.status.return_value = MagicMock(name="Test", state="downloading")

        with patch("minitorrent.tui.run_file_selector") as mock_selector:
            result = cli_runner.invoke(main, ["add", "--select", "magnet:?xt=urn:btih:abc"])

        assert result.exit_code == 0
        mock_selector.assert_called_once()


class TestTuiCommand:
    """Tests for 'mt tui' command."""

    def test_tui_command(
        self,
        cli_runner: CliRunner,
        mock_client: MagicMock,
        mock_ensure_config: MagicMock,
        mock_daemon_not_running: MagicMock,
    ) -> None:
        """Tui command calls run_dashboard."""
        with patch("minitorrent.tui.run_dashboard") as mock_dashboard:
            result = cli_runner.invoke(main, ["tui"])

        assert result.exit_code == 0
        mock_dashboard.assert_called_once()
