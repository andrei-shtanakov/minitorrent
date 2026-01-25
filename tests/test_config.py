"""Tests for config module."""

import pytest
from pathlib import Path

from minitorrent.config import Config, load_config, save_config, ensure_config


class TestConfig:
    """Tests for Config dataclass."""

    def test_default_values(self) -> None:
        """Config has sensible defaults."""
        config = Config()
        assert config.port == 6881
        assert config.max_download_rate == 0
        assert config.max_upload_rate == 0
        assert "Downloads" in config.download_dir

    def test_custom_values(self) -> None:
        """Config accepts custom values."""
        config = Config(
            download_dir="/custom/path",
            port=6889,
            max_download_rate=1000,
            max_upload_rate=500,
        )
        assert config.download_dir == "/custom/path"
        assert config.port == 6889
        assert config.max_download_rate == 1000
        assert config.max_upload_rate == 500


class TestConfigPersistence:
    """Tests for config file operations."""

    def test_save_and_load(self, temp_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Config saves and loads correctly."""
        config_file = temp_dir / "config.toml"
        monkeypatch.setattr("minitorrent.config.CONFIG_DIR", temp_dir)
        monkeypatch.setattr("minitorrent.config.CONFIG_FILE", config_file)

        original = Config(
            download_dir="/test/path",
            port=6882,
            max_download_rate=500,
            max_upload_rate=250,
        )
        save_config(original)

        assert config_file.exists()

        loaded = load_config()
        assert loaded.download_dir == original.download_dir
        assert loaded.port == original.port
        assert loaded.max_download_rate == original.max_download_rate
        assert loaded.max_upload_rate == original.max_upload_rate

    def test_load_missing_file(self, temp_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Loading missing file returns default config."""
        config_file = temp_dir / "nonexistent.toml"
        monkeypatch.setattr("minitorrent.config.CONFIG_FILE", config_file)

        config = load_config()
        assert config.port == 6881

    def test_ensure_config_creates_file(
        self, temp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """ensure_config creates config file if missing."""
        config_file = temp_dir / "config.toml"
        monkeypatch.setattr("minitorrent.config.CONFIG_DIR", temp_dir)
        monkeypatch.setattr("minitorrent.config.CONFIG_FILE", config_file)

        assert not config_file.exists()
        config = ensure_config()
        assert config_file.exists()
        assert config.port == 6881
