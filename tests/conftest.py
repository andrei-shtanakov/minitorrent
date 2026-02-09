"""Shared pytest fixtures."""

import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch
import tempfile


@pytest.fixture
def temp_dir():
    """Temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def mock_config_dir(temp_dir: Path, monkeypatch: pytest.MonkeyPatch):
    """Mock CONFIG_DIR to use a temporary directory."""
    config_dir = temp_dir / "config"
    config_dir.mkdir()
    monkeypatch.setattr("minitorrent.config.CONFIG_DIR", config_dir)
    monkeypatch.setattr("minitorrent.config.CONFIG_FILE", config_dir / "config.toml")
    monkeypatch.setattr("minitorrent.client.CONFIG_DIR", config_dir)
    monkeypatch.setattr("minitorrent.client.STATE_FILE", config_dir / "session.state")
    return config_dir


@pytest.fixture
def mock_libtorrent():
    """Mock libtorrent module for testing without actual torrent operations."""
    with patch("minitorrent.client.lt") as mock_lt:
        # Mock session
        mock_session = MagicMock()
        mock_lt.session.return_value = mock_session
        mock_session.pop_alerts.return_value = []

        # Mock torrent handle
        mock_handle = MagicMock()
        mock_handle.is_valid.return_value = True
        mock_session.add_torrent.return_value = mock_handle

        # Mock status
        mock_status = MagicMock()
        mock_status.paused = False
        mock_status.state = mock_lt.torrent_status.downloading
        mock_status.name = "Test Torrent"
        mock_status.progress = 0.5
        mock_status.download_rate = 1024.0
        mock_status.upload_rate = 512.0
        mock_status.num_peers = 10
        mock_status.num_seeds = 5
        mock_status.total_wanted = 1024 * 1024
        mock_status.total_wanted_done = 512 * 1024
        mock_handle.status.return_value = mock_status

        # Mock torrent_file / file storage for file operations
        mock_file_storage = MagicMock()
        mock_file_storage.num_files.return_value = 3
        mock_file_storage.file_path.side_effect = lambda i: [
            "video/movie.mkv",
            "video/sample.mkv",
            "readme.txt",
        ][i]
        mock_file_storage.file_size.side_effect = lambda i: [
            1024 * 1024 * 700,
            1024 * 1024 * 50,
            1024,
        ][i]

        mock_torrent_info = MagicMock()
        mock_torrent_info.files.return_value = mock_file_storage
        mock_handle.torrent_file.return_value = mock_torrent_info
        mock_handle.file_priorities.return_value = [4, 4, 4]

        # Mock parse_magnet_uri
        mock_params = MagicMock()
        mock_lt.parse_magnet_uri.return_value = mock_params

        # Mock add_torrent_params
        mock_lt.add_torrent_params.return_value = MagicMock()

        # Mock alert types
        mock_lt.alert.category_t.error_notification = 1
        mock_lt.alert.category_t.status_notification = 2
        mock_lt.alert.category_t.storage_notification = 4
        mock_lt.save_resume_data_alert = type("save_resume_data_alert", (), {})
        mock_lt.save_resume_data_failed_alert = type("save_resume_data_failed_alert", (), {})

        # Mock torrent states
        mock_lt.torrent_status.checking_files = 0
        mock_lt.torrent_status.downloading_metadata = 1
        mock_lt.torrent_status.downloading = 2
        mock_lt.torrent_status.finished = 3
        mock_lt.torrent_status.seeding = 4
        mock_lt.torrent_status.checking_resume_data = 5

        yield mock_lt
