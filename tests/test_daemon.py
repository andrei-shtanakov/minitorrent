"""Tests for daemon module."""

from pathlib import Path
from unittest.mock import MagicMock

from minitorrent.client import FileInfo, TorrentStatus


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

    def test_dict_to_file(self) -> None:
        """_dict_to_file correctly converts dict to FileInfo."""
        from minitorrent.daemon import DaemonClient

        client = DaemonClient()
        data = {
            "index": 0,
            "path": "video/movie.mkv",
            "size": 1024,
            "priority": 4,
        }

        fi = client._dict_to_file(data)

        assert isinstance(fi, FileInfo)
        assert fi.index == 0
        assert fi.path == "video/movie.mkv"
        assert fi.size == 1024
        assert fi.priority == 4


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

    def test_handle_command_files(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Files command returns file list."""
        from minitorrent.daemon import DaemonServer
        from minitorrent.config import Config

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        server = DaemonServer(config)
        server.client.add("magnet:?xt=urn:btih:abc")

        response = server._handle_command({"cmd": "files", "id": 1})

        assert response["ok"] is True
        assert len(response["files"]) == 3
        assert response["files"][0]["path"] == "video/movie.mkv"

    def test_handle_command_files_not_found(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """Files command returns error for nonexistent torrent."""
        from minitorrent.daemon import DaemonServer
        from minitorrent.config import Config

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        server = DaemonServer(config)

        response = server._handle_command({"cmd": "files", "id": 999})

        assert response["ok"] is False
        assert "not found" in response["error"]

    def test_handle_command_set_priorities(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """Set priorities command updates file priorities."""
        from minitorrent.daemon import DaemonServer
        from minitorrent.config import Config

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        server = DaemonServer(config)
        server.client.add("magnet:?xt=urn:btih:abc")

        response = server._handle_command(
            {
                "cmd": "set_priorities",
                "id": 1,
                "priorities": {"0": 7, "2": 0},
            }
        )

        assert response["ok"] is True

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
