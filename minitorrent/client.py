"""
Core torrent client using libtorrent.

Thin wrapper that exposes only essential operations:
- add torrent (magnet or .torrent file)
- list active torrents
- pause/resume/remove
- get status
"""

import libtorrent as lt  # pyrefly: ignore
from dataclasses import dataclass
from typing import Optional
import time
import pickle

from .config import Config, CONFIG_DIR


STATE_FILE = CONFIG_DIR / "session.state"


@dataclass
class FileInfo:
    """Info about a single file in a torrent."""

    index: int  # file index in torrent
    path: str  # relative path
    size: int  # size in bytes
    priority: int  # 0=skip, 1=low, 4=normal, 7=high


@dataclass
class TorrentStatus:
    """Human-readable torrent status."""

    id: int
    name: str
    progress: float  # 0.0 - 100.0
    download_rate: float  # KB/s
    upload_rate: float  # KB/s
    peers: int
    seeds: int
    state: str  # downloading, seeding, paused, checking, etc.
    size: int  # bytes
    downloaded: int  # bytes

    @property
    def progress_bar(self) -> str:
        """Simple ASCII progress bar."""
        filled = int(self.progress / 5)
        return f"[{'█' * filled}{'░' * (20 - filled)}] {self.progress:.1f}%"


class Client:
    """Minimal torrent client."""

    # Map libtorrent states to human-readable names
    STATE_NAMES = {
        lt.torrent_status.checking_files: "checking",
        lt.torrent_status.downloading_metadata: "metadata",
        lt.torrent_status.downloading: "downloading",
        lt.torrent_status.finished: "finished",
        lt.torrent_status.seeding: "seeding",
        lt.torrent_status.checking_resume_data: "checking",
    }

    def __init__(self, config: Config, auto_save: bool = True):
        self.config = config
        self.auto_save = auto_save
        self._setup_session()
        self._handles: dict[int, lt.torrent_handle] = {}
        self._next_id = 1
        self._load_state()

    def _setup_session(self) -> None:
        """Initialize libtorrent session with minimal settings."""
        settings = {
            # Listen port
            "listen_interfaces": f"0.0.0.0:{self.config.port}",
            # Speed limits (0 = unlimited)
            "download_rate_limit": self.config.max_download_rate * 1024,
            "upload_rate_limit": self.config.max_upload_rate * 1024,
            # DHT for magnet links
            "enable_dht": True,
            # Reasonable defaults
            "alert_mask": (
                lt.alert.category_t.error_notification
                | lt.alert.category_t.status_notification
                | lt.alert.category_t.storage_notification
            ),
        }

        self.session = lt.session(settings)

        # Bootstrap DHT
        self.session.add_dht_router("router.bittorrent.com", 6881)
        self.session.add_dht_router("router.utorrent.com", 6881)
        self.session.add_dht_router("dht.transmissionbt.com", 6881)

    def add(self, source: str) -> int:
        """
        Add torrent from magnet link or .torrent file.
        Returns torrent ID.
        """
        params = lt.parse_magnet_uri(source) if source.startswith("magnet:") else None

        if params is None:
            # It's a .torrent file
            info = lt.torrent_info(source)
            params = lt.add_torrent_params()
            params.ti = info

        params.save_path = self.config.download_dir

        handle = self.session.add_torrent(params)

        torrent_id = self._next_id
        self._handles[torrent_id] = handle
        self._next_id += 1

        if self.auto_save:
            self._save_state()
        return torrent_id

    def remove(self, torrent_id: int, delete_files: bool = False) -> bool:
        """Remove torrent. Optionally delete downloaded files."""
        if torrent_id not in self._handles:
            return False

        handle = self._handles[torrent_id]
        self.session.remove_torrent(handle, lt.session.delete_files if delete_files else 0)
        del self._handles[torrent_id]

        if self.auto_save:
            self._save_state()
        return True

    def pause(self, torrent_id: int) -> bool:
        """Pause torrent."""
        if torrent_id not in self._handles:
            return False
        self._handles[torrent_id].pause()
        return True

    def resume(self, torrent_id: int) -> bool:
        """Resume torrent."""
        if torrent_id not in self._handles:
            return False
        self._handles[torrent_id].resume()
        return True

    def status(self, torrent_id: int) -> Optional[TorrentStatus]:
        """Get status of single torrent."""
        if torrent_id not in self._handles:
            return None

        handle = self._handles[torrent_id]
        s = handle.status()

        state = "paused" if s.paused else self.STATE_NAMES.get(s.state, "unknown")

        return TorrentStatus(
            id=torrent_id,
            name=s.name or "Loading metadata...",
            progress=s.progress * 100,
            download_rate=s.download_rate / 1024,
            upload_rate=s.upload_rate / 1024,
            peers=s.num_peers,
            seeds=s.num_seeds,
            state=state,
            size=s.total_wanted,
            downloaded=s.total_wanted_done,
        )

    def list_all(self) -> list[TorrentStatus]:
        """Get status of all torrents."""
        statuses = [self.status(tid) for tid in self._handles]
        return [s for s in statuses if s is not None]

    def list_files(self, torrent_id: int) -> list[FileInfo] | None:
        """List files in a torrent. Returns None if not found or no metadata."""
        if torrent_id not in self._handles:
            return None

        handle = self._handles[torrent_id]
        ti = handle.torrent_file()
        if ti is None:
            return None

        file_storage = ti.files()
        priorities = handle.file_priorities()
        files: list[FileInfo] = []

        for i in range(file_storage.num_files()):
            files.append(
                FileInfo(
                    index=i,
                    path=file_storage.file_path(i),
                    size=file_storage.file_size(i),
                    priority=priorities[i],
                )
            )

        return files

    def set_file_priorities(self, torrent_id: int, priorities: dict[int, int]) -> bool:
        """Set priorities for specific files. Returns False if not found."""
        if torrent_id not in self._handles:
            return False

        handle = self._handles[torrent_id]
        current = list(handle.file_priorities())

        for idx, prio in priorities.items():
            if 0 <= idx < len(current):
                current[idx] = prio

        handle.prioritize_files(current)
        return True

    def update_config(self, config: Config) -> None:
        """Apply new config settings."""
        self.config = config
        settings = {
            "download_rate_limit": config.max_download_rate * 1024,
            "upload_rate_limit": config.max_upload_rate * 1024,
        }
        self.session.apply_settings(settings)

    def _save_state(self) -> None:
        """Save session state for persistence."""
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)

        state: dict[str, object] = {
            "next_id": self._next_id,
            "torrents": {},
        }

        # Request resume data for all valid handles
        outstanding = 0
        for tid, handle in self._handles.items():
            if handle.is_valid():
                handle.save_resume_data()
                outstanding += 1

        # Wait for save_resume_data_alert for each handle
        timeout = 10.0
        start = time.time()
        torrents_data: dict[int, bytes] = {}

        while outstanding > 0 and (time.time() - start) < timeout:
            alerts = self.session.pop_alerts()
            for alert in alerts:
                if isinstance(alert, lt.save_resume_data_alert):
                    # Find the torrent ID for this handle
                    for tid, handle in self._handles.items():
                        if handle == alert.handle:
                            torrents_data[tid] = lt.write_resume_data_buf(alert.params)
                            outstanding -= 1
                            break
                elif isinstance(alert, lt.save_resume_data_failed_alert):
                    outstanding -= 1
            if outstanding > 0:
                time.sleep(0.1)

        state["torrents"] = torrents_data

        with open(STATE_FILE, "wb") as f:
            pickle.dump(state, f)

    def _load_state(self) -> None:
        """Load saved torrents from previous session."""
        if not STATE_FILE.exists():
            return

        try:
            with open(STATE_FILE, "rb") as f:
                state = pickle.load(f)

            self._next_id = state.get("next_id", 1)
            torrents_data = state.get("torrents", {})

            for tid, resume_data in torrents_data.items():
                params = lt.read_resume_data(resume_data)
                params.save_path = self.config.download_dir
                handle = self.session.add_torrent(params)
                self._handles[int(tid)] = handle

        except (pickle.PickleError, KeyError, OSError):
            # If state file is corrupted, start fresh
            pass

    def wait_for_alerts(self, timeout_ms: int = 100) -> list:
        """Process pending alerts. Call periodically."""
        alerts = self.session.pop_alerts()
        # Could log or handle specific alerts here
        return alerts
