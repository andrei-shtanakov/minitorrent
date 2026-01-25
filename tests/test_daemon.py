"""Tests for daemon module."""

from pathlib import Path
from unittest.mock import MagicMock

from minitorrent.client import TorrentStatus


class TestDaemonClient:
    """Tests for DaemonClient class."""

    def test_is_running_no_socket(self, temp_dir: Path, monkeypatch) -> None:
        """is_running returns False when socket doesn't exist."""
        from minitorrent.daemon import DaemonClient

        monkeypatch.setattr("minitorrent.daemon.SOCKET_PATH", temp_dir / "nonexistent.sock")

        client = DaemonClient()
        assert client.is_running() is False

    def test_dict_to_status(self) -> None:
        """_dict_to_status correctly converts dict to TorrentStatus."""
        from minitorrent.daemon import DaemonClient

        client = DaemonClient()
        data = {
            "id": 1,
            "name": "Test",
            "progress": 50.0,
            "download_rate": 100.0,
            "upload_rate": 50.0,
            "peers": 10,
            "seeds": 5,
            "state": "downloading",
            "size": 1000,
            "downloaded": 500,
        }

        status = client._dict_to_status(data)

        assert isinstance(status, TorrentStatus)
        assert status.id == 1
        assert status.name == "Test"
        assert status.progress == 50.0


class TestDaemonServer:
    """Tests for DaemonServer class."""

    def test_status_to_dict(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """_status_to_dict correctly converts TorrentStatus to dict."""
        from minitorrent.daemon import DaemonServer
        from minitorrent.config import Config

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        server = DaemonServer(config)

        status = TorrentStatus(
            id=1,
            name="Test",
            progress=75.0,
            download_rate=100.0,
            upload_rate=50.0,
            peers=10,
            seeds=5,
            state="downloading",
            size=1000,
            downloaded=750,
        )

        result = server._status_to_dict(status)

        assert result["id"] == 1
        assert result["name"] == "Test"
        assert result["progress"] == 75.0
        assert result["state"] == "downloading"

    def test_handle_command_ping(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Ping command returns pong."""
        from minitorrent.daemon import DaemonServer
        from minitorrent.config import Config

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        server = DaemonServer(config)

        response = server._handle_command({"cmd": "ping"})

        assert response["ok"] is True
        assert response["pong"] is True

    def test_handle_command_unknown(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """Unknown command returns error."""
        from minitorrent.daemon import DaemonServer
        from minitorrent.config import Config

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        server = DaemonServer(config)

        response = server._handle_command({"cmd": "invalid"})

        assert response["ok"] is False
        assert "unknown command" in response["error"]

    def test_handle_command_list(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """List command returns torrents."""
        from minitorrent.daemon import DaemonServer
        from minitorrent.config import Config

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        server = DaemonServer(config)

        response = server._handle_command({"cmd": "list"})

        assert response["ok"] is True
        assert "torrents" in response
        assert isinstance(response["torrents"], list)


class TestGetDaemonPid:
    """Tests for get_daemon_pid function."""

    def test_no_pid_file(self, temp_dir: Path, monkeypatch) -> None:
        """Returns None when PID file doesn't exist."""
        from minitorrent.daemon import get_daemon_pid

        monkeypatch.setattr("minitorrent.daemon.PID_FILE", temp_dir / "nonexistent.pid")

        assert get_daemon_pid() is None

    def test_invalid_pid_file(self, temp_dir: Path, monkeypatch) -> None:
        """Returns None when PID file contains invalid data."""
        from minitorrent.daemon import get_daemon_pid

        pid_file = temp_dir / "daemon.pid"
        pid_file.write_text("not a number")
        monkeypatch.setattr("minitorrent.daemon.PID_FILE", pid_file)

        assert get_daemon_pid() is None
