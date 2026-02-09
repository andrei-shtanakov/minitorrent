"""Tests for client module."""

from pathlib import Path
from unittest.mock import MagicMock
import pickle

from minitorrent.config import Config


class TestClient:
    """Tests for Client class with mocked libtorrent."""

    def test_client_init(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Client initializes session with correct settings."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)

        mock_libtorrent.session.assert_called_once()
        assert client._next_id == 1
        assert len(client._handles) == 0

    def test_add_magnet(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Adding magnet link returns torrent ID."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)

        magnet = "magnet:?xt=urn:btih:abc123"
        torrent_id = client.add(magnet)

        assert torrent_id == 1
        mock_libtorrent.parse_magnet_uri.assert_called_with(magnet)
        assert 1 in client._handles

    def test_add_increments_id(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Each added torrent gets incremented ID."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)

        id1 = client.add("magnet:?xt=urn:btih:abc")
        id2 = client.add("magnet:?xt=urn:btih:def")
        id3 = client.add("magnet:?xt=urn:btih:ghi")

        assert id1 == 1
        assert id2 == 2
        assert id3 == 3

    def test_remove_existing(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Removing existing torrent returns True."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)
        torrent_id = client.add("magnet:?xt=urn:btih:abc")

        result = client.remove(torrent_id)

        assert result is True
        assert torrent_id not in client._handles

    def test_remove_nonexistent(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Removing nonexistent torrent returns False."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)

        result = client.remove(999)

        assert result is False

    def test_pause_resume(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Pause and resume work correctly."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)
        torrent_id = client.add("magnet:?xt=urn:btih:abc")

        handle = client._handles[torrent_id]

        assert client.pause(torrent_id) is True
        handle.pause.assert_called_once()

        assert client.resume(torrent_id) is True
        handle.resume.assert_called_once()

    def test_status(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Status returns TorrentStatus with correct fields."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)
        torrent_id = client.add("magnet:?xt=urn:btih:abc")

        status = client.status(torrent_id)

        assert status is not None
        assert status.id == torrent_id
        assert status.name == "Test Torrent"
        assert status.progress == 50.0
        assert status.download_rate == 1.0  # 1024 / 1024
        assert status.upload_rate == 0.5  # 512 / 1024

    def test_status_nonexistent(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """Status returns None for nonexistent torrent."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)

        status = client.status(999)

        assert status is None

    def test_list_all(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """list_all returns all torrent statuses."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)
        client.add("magnet:?xt=urn:btih:abc")
        client.add("magnet:?xt=urn:btih:def")

        statuses = client.list_all()

        assert len(statuses) == 2


class TestFileOperations:
    """Tests for file listing and priority operations."""

    def test_list_files_returns_file_info(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """list_files returns correct FileInfo list."""
        from minitorrent.client import Client, FileInfo

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)
        client.add("magnet:?xt=urn:btih:abc")

        files = client.list_files(1)

        assert files is not None
        assert len(files) == 3
        assert isinstance(files[0], FileInfo)
        assert files[0].path == "video/movie.mkv"
        assert files[0].size == 1024 * 1024 * 700
        assert files[0].priority == 4
        assert files[2].path == "readme.txt"

    def test_list_files_nonexistent(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """list_files returns None for nonexistent torrent."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)

        assert client.list_files(999) is None

    def test_list_files_no_metadata(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """list_files returns None when metadata not loaded."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)
        client.add("magnet:?xt=urn:btih:abc")

        # Simulate no metadata
        client._handles[1].torrent_file.return_value = None

        assert client.list_files(1) is None

    def test_set_file_priorities(self, mock_config_dir: Path, mock_libtorrent: MagicMock) -> None:
        """set_file_priorities calls prioritize_files correctly."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)
        client.add("magnet:?xt=urn:btih:abc")

        result = client.set_file_priorities(1, {0: 7, 2: 0})

        assert result is True
        client._handles[1].prioritize_files.assert_called_once_with([7, 4, 0])

    def test_set_file_priorities_nonexistent(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """set_file_priorities returns False for nonexistent torrent."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)

        assert client.set_file_priorities(999, {0: 7}) is False

    def test_set_file_priorities_partial(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """set_file_priorities only changes specified indices."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)
        client.add("magnet:?xt=urn:btih:abc")

        client.set_file_priorities(1, {1: 0})

        client._handles[1].prioritize_files.assert_called_once_with([4, 0, 4])


class TestTorrentStatus:
    """Tests for TorrentStatus dataclass."""

    def test_progress_bar(self) -> None:
        """Progress bar renders correctly."""
        from minitorrent.client import TorrentStatus

        status = TorrentStatus(
            id=1,
            name="Test",
            progress=50.0,
            download_rate=0.0,
            upload_rate=0.0,
            peers=0,
            seeds=0,
            state="downloading",
            size=1000,
            downloaded=500,
        )

        bar = status.progress_bar
        assert "[" in bar
        assert "]" in bar
        assert "50.0%" in bar


class TestStatePersistence:
    """Tests for state save/load functionality."""

    def test_save_state_creates_file(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """_save_state creates state file."""
        from minitorrent.client import Client

        # Setup mock alert for save_resume_data
        mock_alert = MagicMock()
        mock_alert.params = MagicMock()
        mock_libtorrent.write_resume_data_buf.return_value = b"resume_data"
        mock_libtorrent.session.return_value.pop_alerts.return_value = []

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)
        client.add("magnet:?xt=urn:btih:abc")

        # Call save_state directly
        client._save_state()

        state_file = mock_config_dir / "session.state"
        assert state_file.exists()

    def test_load_state_restores_next_id(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """_load_state restores next_id from state file."""
        from minitorrent.client import Client

        # Create a state file with saved next_id
        state_file = mock_config_dir / "session.state"
        state = {"next_id": 10, "torrents": {}}
        with open(state_file, "wb") as f:
            pickle.dump(state, f)

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)

        assert client._next_id == 10

    def test_load_state_missing_file(
        self, mock_config_dir: Path, mock_libtorrent: MagicMock
    ) -> None:
        """_load_state handles missing state file gracefully."""
        from minitorrent.client import Client

        config = Config(download_dir=str(mock_config_dir / "downloads"))
        client = Client(config)

        # Should start with default next_id
        assert client._next_id == 1
