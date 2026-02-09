"""
Background daemon for persistent torrent downloading.

Runs libtorrent session continuously and accepts commands via Unix socket.
"""

import json
import os
import signal
import socket
import threading
import time
from typing import Any

from .client import Client, FileInfo, TorrentStatus
from .config import Config, CONFIG_DIR, load_config

SOCKET_PATH = CONFIG_DIR / "daemon.sock"
PID_FILE = CONFIG_DIR / "daemon.pid"


SAVE_INTERVAL = 30  # Save state every 30 seconds


class DaemonServer:
    """Background torrent daemon with socket-based IPC."""

    def __init__(self, config: Config):
        self.config = config
        self.client = Client(config, auto_save=False)  # Daemon handles saving
        self.running = False
        self.socket: socket.socket | None = None
        self._last_save = time.time()
        self._state_dirty = False

    def start(self) -> None:
        """Start the daemon server."""
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)

        # Clean up stale socket
        if SOCKET_PATH.exists():
            SOCKET_PATH.unlink()

        # Write PID file
        with open(PID_FILE, "w") as f:
            f.write(str(os.getpid()))

        # Setup signal handlers
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)

        # Create Unix socket
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(str(SOCKET_PATH))
        self.socket.listen(5)
        self.socket.settimeout(1.0)  # Allow periodic checks

        self.running = True

        # Start alert processing thread
        alert_thread = threading.Thread(target=self._process_alerts, daemon=True)
        alert_thread.start()

        # Main loop - accept connections
        while self.running:
            try:
                conn, _ = self.socket.accept()
                threading.Thread(target=self._handle_connection, args=(conn,), daemon=True).start()
            except socket.timeout:
                continue
            except OSError:
                if self.running:
                    raise
                break

        self._cleanup()

    def _handle_signal(self, signum: int, frame: Any) -> None:
        """Handle shutdown signals."""
        self.running = False

    def _process_alerts(self) -> None:
        """Periodically process libtorrent alerts and save state."""
        while self.running:
            self.client.wait_for_alerts()

            # Periodic state save
            now = time.time()
            if self._state_dirty and (now - self._last_save) >= SAVE_INTERVAL:
                self.client._save_state()
                self._last_save = now
                self._state_dirty = False

            time.sleep(0.5)

    def _handle_connection(self, conn: socket.socket) -> None:
        """Handle a client connection."""
        try:
            conn.settimeout(30.0)
            data = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
                if b"\n" in data:
                    break

            if data:
                request = json.loads(data.decode().strip())
                response = self._handle_command(request)
                conn.sendall((json.dumps(response) + "\n").encode())
        except Exception as e:
            try:
                conn.sendall((json.dumps({"error": str(e)}) + "\n").encode())
            except Exception:
                pass
        finally:
            conn.close()

    def _handle_command(self, request: dict[str, Any]) -> dict[str, Any]:
        """Process a command and return response."""
        cmd = request.get("cmd")

        if cmd == "add":
            torrent_id = self.client.add(request["source"])
            self._state_dirty = True
            return {"ok": True, "id": torrent_id}

        elif cmd == "remove":
            ok = self.client.remove(request["id"], request.get("delete_files", False))
            if ok:
                self._state_dirty = True
            return {"ok": ok}

        elif cmd == "pause":
            ok = self.client.pause(request["id"])
            return {"ok": ok}

        elif cmd == "resume":
            ok = self.client.resume(request["id"])
            return {"ok": ok}

        elif cmd == "status":
            status = self.client.status(request["id"])
            if status:
                return {"ok": True, "status": self._status_to_dict(status)}
            return {"ok": False, "error": "not found"}

        elif cmd == "list":
            statuses = self.client.list_all()
            return {"ok": True, "torrents": [self._status_to_dict(s) for s in statuses]}

        elif cmd == "files":
            files = self.client.list_files(request["id"])
            if files is not None:
                return {
                    "ok": True,
                    "files": [self._file_to_dict(f) for f in files],
                }
            return {"ok": False, "error": "not found or no metadata"}

        elif cmd == "set_priorities":
            priorities = {int(k): v for k, v in request["priorities"].items()}
            ok = self.client.set_file_priorities(request["id"], priorities)
            return {"ok": ok}

        elif cmd == "ping":
            return {"ok": True, "pong": True}

        elif cmd == "shutdown":
            self.running = False
            return {"ok": True}

        else:
            return {"ok": False, "error": f"unknown command: {cmd}"}

    def _file_to_dict(self, f: FileInfo) -> dict[str, Any]:
        """Convert FileInfo to dict for JSON serialization."""
        return {
            "index": f.index,
            "path": f.path,
            "size": f.size,
            "priority": f.priority,
        }

    def _status_to_dict(self, status: TorrentStatus) -> dict[str, Any]:
        """Convert TorrentStatus to dict for JSON serialization."""
        return {
            "id": status.id,
            "name": status.name,
            "progress": status.progress,
            "download_rate": status.download_rate,
            "upload_rate": status.upload_rate,
            "peers": status.peers,
            "seeds": status.seeds,
            "state": status.state,
            "size": status.size,
            "downloaded": status.downloaded,
        }

    def _cleanup(self) -> None:
        """Clean up resources on shutdown."""
        if self.socket:
            self.socket.close()
        if SOCKET_PATH.exists():
            SOCKET_PATH.unlink()
        if PID_FILE.exists():
            PID_FILE.unlink()
        # Save state before exit
        self.client._save_state()


class DaemonClient:
    """Client for communicating with the daemon."""

    def __init__(self) -> None:
        self.socket_path = SOCKET_PATH

    def is_running(self) -> bool:
        """Check if daemon is running."""
        if not self.socket_path.exists():
            return False
        try:
            response = self._send({"cmd": "ping"})
            return response.get("pong", False)
        except Exception:
            return False

    def add(self, source: str) -> int:
        """Add torrent via daemon."""
        response = self._send({"cmd": "add", "source": source})
        if not response.get("ok"):
            raise RuntimeError(response.get("error", "failed to add torrent"))
        return response["id"]

    def remove(self, torrent_id: int, delete_files: bool = False) -> bool:
        """Remove torrent via daemon."""
        response = self._send({"cmd": "remove", "id": torrent_id, "delete_files": delete_files})
        return response.get("ok", False)

    def pause(self, torrent_id: int) -> bool:
        """Pause torrent via daemon."""
        response = self._send({"cmd": "pause", "id": torrent_id})
        return response.get("ok", False)

    def resume(self, torrent_id: int) -> bool:
        """Resume torrent via daemon."""
        response = self._send({"cmd": "resume", "id": torrent_id})
        return response.get("ok", False)

    def status(self, torrent_id: int) -> TorrentStatus | None:
        """Get torrent status via daemon."""
        response = self._send({"cmd": "status", "id": torrent_id})
        if response.get("ok") and "status" in response:
            return self._dict_to_status(response["status"])
        return None

    def list_all(self) -> list[TorrentStatus]:
        """List all torrents via daemon."""
        response = self._send({"cmd": "list"})
        if response.get("ok"):
            return [self._dict_to_status(t) for t in response.get("torrents", [])]
        return []

    def list_files(self, torrent_id: int) -> list[FileInfo] | None:
        """List files in a torrent via daemon."""
        response = self._send({"cmd": "files", "id": torrent_id})
        if response.get("ok") and "files" in response:
            return [self._dict_to_file(f) for f in response["files"]]
        return None

    def set_file_priorities(self, torrent_id: int, priorities: dict[int, int]) -> bool:
        """Set file priorities via daemon."""
        response = self._send(
            {
                "cmd": "set_priorities",
                "id": torrent_id,
                "priorities": {str(k): v for k, v in priorities.items()},
            }
        )
        return response.get("ok", False)

    def shutdown(self) -> bool:
        """Shutdown the daemon."""
        try:
            response = self._send({"cmd": "shutdown"})
            return response.get("ok", False)
        except Exception:
            return False

    def _send(self, request: dict[str, Any]) -> dict[str, Any]:
        """Send request to daemon and get response."""
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(5.0)
        try:
            sock.connect(str(self.socket_path))
            sock.sendall((json.dumps(request) + "\n").encode())

            # Signal end of write, ignore errors if socket already closed
            try:
                sock.shutdown(socket.SHUT_WR)
            except OSError:
                pass

            data = b""
            while True:
                try:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                except socket.timeout:
                    break

            if not data:
                raise ConnectionError("No response from daemon")

            return json.loads(data.decode().strip())
        finally:
            sock.close()

    def _dict_to_file(self, d: dict[str, Any]) -> FileInfo:
        """Convert dict to FileInfo."""
        return FileInfo(
            index=d["index"],
            path=d["path"],
            size=d["size"],
            priority=d["priority"],
        )

    def _dict_to_status(self, d: dict[str, Any]) -> TorrentStatus:
        """Convert dict to TorrentStatus."""
        return TorrentStatus(
            id=d["id"],
            name=d["name"],
            progress=d["progress"],
            download_rate=d["download_rate"],
            upload_rate=d["upload_rate"],
            peers=d["peers"],
            seeds=d["seeds"],
            state=d["state"],
            size=d["size"],
            downloaded=d["downloaded"],
        )


def run_daemon() -> None:
    """Entry point for running the daemon."""
    config = load_config()
    server = DaemonServer(config)
    server.start()


def get_daemon_pid() -> int | None:
    """Get PID of running daemon, or None if not running."""
    if not PID_FILE.exists():
        return None
    try:
        pid = int(PID_FILE.read_text().strip())
        # Check if process exists
        os.kill(pid, 0)
        return pid
    except (ValueError, ProcessLookupError, PermissionError):
        return None
