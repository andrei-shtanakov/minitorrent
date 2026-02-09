# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

MiniTorrent is a minimalist CLI torrent client built on libtorrent. The philosophy is simplicity: minimal configuration, reasonable defaults, easy extensibility.

## Commands

```bash
# Install (requires system libtorrent)
uv pip install -e .

# Run CLI
uv run mt <command>

# Format and lint
uv run ruff format .
uv run ruff check .
uv run ruff check . --fix

# Type check
pyrefly check
```

## Architecture

The codebase is intentionally minimal with five core modules:

- **config.py**: Configuration dataclass with 4 settings (download_dir, port, max_download_rate, max_upload_rate). Uses TOML for storage at `~/.config/minitorrent/config.toml`.

- **client.py**: Thin wrapper around libtorrent session. `Client` class manages torrent handles with integer IDs. `TorrentStatus` and `FileInfo` dataclasses provide human-readable status info. Supports file-level operations: `list_files()` and `set_file_priorities()`.

- **daemon.py**: Background daemon for persistent torrent downloading. `DaemonServer` runs libtorrent continuously with Unix socket IPC at `~/.config/minitorrent/daemon.sock`. `DaemonClient` provides the client-side interface for communicating with the daemon. IPC commands include: add, remove, pause, resume, status, list, files, set_priorities, ping, shutdown.

- **cli.py**: Click-based CLI with commands: add (--select), list, status, pause, resume, remove, files, select, tui, config, watch, daemon (start/stop/status). Uses Rich for terminal output. Automatically uses daemon if running, otherwise creates direct client.

- **tui.py**: Textual-based TUI applications. `FileSelectorApp` for interactive file selection within a torrent. `DashboardApp` for live monitoring with DataTable (auto-refresh). Screens: `FileSelectScreen` (from dashboard), `AddTorrentScreen`. Entry points: `run_file_selector()`, `run_dashboard()`.

## Key Patterns

- Config uses dataclass with `field(default_factory=...)` for mutable defaults
- CLI commands get config via Click context (`ctx.obj["config"]`)
- `TorrentClientProtocol` abstracts daemon and direct client modes
- `get_client(ctx)` returns daemon client if running, else direct client
- libtorrent states are mapped to human-readable names in `Client.STATE_NAMES`
- Daemon auto-saves session state every 30 seconds
- TUI uses lazy imports in cli.py (`from .tui import ...`) to avoid loading Textual unnecessarily
- `textual` is a runtime dependency for TUI features

## System Dependency

libtorrent must be installed at the system level before the Python package works:
- Ubuntu/Debian: `sudo apt install python3-libtorrent`
- Arch: `sudo pacman -S libtorrent-rasterbar`
- Fedora: `sudo dnf install rb_libtorrent-python3`

## Adding Features

- New config setting: Add field to `Config` dataclass in config.py
- New CLI command: Add `@main.command()` decorated function in cli.py
- New client operation: Add method to `Client` class in client.py
- New daemon command: Add handler in `DaemonServer._handle_command()` and corresponding method in `DaemonClient`
- New TUI screen: Add `Screen` subclass in tui.py and push from `DashboardApp`
