"""
Configuration management.

Only essential settings, each with clear purpose:
- download_dir: where files go
- port: incoming connections
- max_download_rate: 0 = unlimited
- max_upload_rate: 0 = unlimited
"""

import sys
from pathlib import Path
from dataclasses import dataclass, field, asdict

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib
import tomli_w


CONFIG_DIR = Path.home() / ".config" / "minitorrent"
CONFIG_FILE = CONFIG_DIR / "config.toml"
STATE_FILE = CONFIG_DIR / "state.toml"


@dataclass
class Config:
    """Minimal config - every field has clear purpose."""

    # Where downloaded files go
    download_dir: str = field(default_factory=lambda: str(Path.home() / "Downloads"))

    # Port for incoming peer connections (6881-6889 is traditional range)
    port: int = 6881

    # Speed limits in KB/s (0 = unlimited)
    max_download_rate: int = 0
    max_upload_rate: int = 0

    # --- Future extensions go here ---
    # Each new setting should have:
    # 1. Clear name
    # 2. Sensible default
    # 3. Comment explaining what it does


def load_config() -> Config:
    """Load config from file or create default."""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "rb") as f:
            data = tomllib.load(f)
        return Config(**data)
    return Config()


def save_config(config: Config) -> None:
    """Save config to file."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "wb") as f:
        tomli_w.dump(asdict(config), f)


def ensure_config() -> Config:
    """Load config, create default if missing."""
    config = load_config()
    if not CONFIG_FILE.exists():
        save_config(config)
    return config
