"""
Command-line interface.

Commands:
    mt daemon start       - Start background daemon
    mt daemon stop        - Stop daemon
    mt daemon status      - Check daemon status
    mt add <magnet|file>  - Add torrent
    mt list               - Show all torrents
    mt status <id>        - Detailed status
    mt pause <id>         - Pause torrent
    mt resume <id>        - Resume torrent
    mt remove <id>        - Remove torrent
    mt config             - Show/edit config
    mt watch              - Watch in foreground (no daemon)
"""

import os
import subprocess
import sys
import time
from typing import Protocol

import click
from rich.console import Console
from rich.live import Live
from rich.table import Table

from .client import Client, TorrentStatus
from .config import CONFIG_FILE, ensure_config, save_config
from .daemon import DaemonClient, get_daemon_pid, run_daemon

console = Console()


class TorrentClientProtocol(Protocol):
    """Protocol for torrent client (daemon or direct)."""

    def add(self, source: str) -> int: ...
    def remove(self, torrent_id: int, delete_files: bool = False) -> bool: ...
    def pause(self, torrent_id: int) -> bool: ...
    def resume(self, torrent_id: int) -> bool: ...
    def status(self, torrent_id: int) -> TorrentStatus | None: ...
    def list_all(self) -> list[TorrentStatus]: ...


def get_client(ctx: click.Context) -> TorrentClientProtocol:
    """Get client - daemon if running, otherwise direct."""
    daemon = DaemonClient()
    if daemon.is_running():
        return daemon
    # Fallback to direct client (won't persist after command exits)
    return Client(ctx.obj["config"])


def require_daemon() -> DaemonClient:
    """Get daemon client, fail if not running."""
    daemon = DaemonClient()
    if not daemon.is_running():
        console.print("[red]Daemon not running. Start with:[/red] mt daemon start")
        raise SystemExit(1)
    return daemon


@click.group()
@click.pass_context
def main(ctx: click.Context) -> None:
    """Minimalist torrent client."""
    ctx.ensure_object(dict)
    ctx.obj["config"] = ensure_config()


# ============ Daemon commands ============


@main.group()
def daemon() -> None:
    """Manage background daemon."""
    pass


@daemon.command("start")
@click.option("--foreground", "-f", is_flag=True, help="Run in foreground")
def daemon_start(foreground: bool) -> None:
    """Start the background daemon."""
    if get_daemon_pid():
        console.print("[yellow]Daemon already running[/yellow]")
        return

    if foreground:
        console.print("[dim]Running daemon in foreground (Ctrl+C to stop)...[/dim]")
        run_daemon()
    else:
        # Start daemon in background
        script = f"""
import sys
sys.path.insert(0, '{os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}')
from minitorrent.daemon import run_daemon
run_daemon()
"""
        subprocess.Popen(
            [sys.executable, "-c", script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        # Wait for daemon to start
        time.sleep(0.5)
        if get_daemon_pid():
            console.print("[green]Daemon started[/green]")
        else:
            console.print("[red]Failed to start daemon[/red]")


@daemon.command("stop")
def daemon_stop() -> None:
    """Stop the background daemon."""
    daemon_client = DaemonClient()
    if not daemon_client.is_running():
        console.print("[dim]Daemon not running[/dim]")
        return

    if daemon_client.shutdown():
        time.sleep(0.3)
        console.print("[yellow]Daemon stopped[/yellow]")
    else:
        console.print("[red]Failed to stop daemon[/red]")


@daemon.command("status")
def daemon_status() -> None:
    """Check if daemon is running."""
    pid = get_daemon_pid()
    if pid:
        daemon_client = DaemonClient()
        if daemon_client.is_running():
            console.print(f"[green]Daemon running[/green] (PID: {pid})")
        else:
            console.print("[yellow]PID file exists but daemon not responding[/yellow]")
    else:
        console.print("[dim]Daemon not running[/dim]")


# ============ Torrent commands ============


@main.command()
@click.argument("source")
@click.pass_context
def add(ctx: click.Context, source: str) -> None:
    """Add torrent from magnet link or .torrent file."""
    client = get_client(ctx)

    try:
        torrent_id = client.add(source)
        console.print(f"[green]Added torrent #{torrent_id}[/green]")

        # Show initial status
        time.sleep(0.5)
        status = client.status(torrent_id)
        if status:
            console.print(f"  Name: {status.name}")
            console.print(f"  State: {status.state}")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise SystemExit(1)


@main.command("list")
@click.pass_context
def list_torrents(ctx: click.Context) -> None:
    """List all torrents."""
    client = get_client(ctx)
    torrents = client.list_all()

    _show_daemon_hint(ctx)

    if not torrents:
        console.print("[dim]No active torrents[/dim]")
        return

    _print_torrent_table(torrents)


@main.command()
@click.argument("torrent_id", type=int)
@click.pass_context
def status(ctx: click.Context, torrent_id: int) -> None:
    """Show detailed status of a torrent."""
    client = get_client(ctx)
    t = client.status(torrent_id)

    if not t:
        console.print(f"[red]Torrent #{torrent_id} not found[/red]")
        raise SystemExit(1)

    console.print(f"[bold]{t.name}[/bold]")
    console.print(f"  State:    {t.state}")
    console.print(f"  Progress: {t.progress_bar}")
    console.print(f"  Size:     {_format_size(t.size)} ({_format_size(t.downloaded)} downloaded)")
    console.print(f"  Speed:    ↓ {t.download_rate:.1f} KB/s  ↑ {t.upload_rate:.1f} KB/s")
    console.print(f"  Peers:    {t.peers} ({t.seeds} seeds)")


@main.command()
@click.argument("torrent_id", type=int)
@click.pass_context
def pause(ctx: click.Context, torrent_id: int) -> None:
    """Pause a torrent."""
    client = get_client(ctx)
    if client.pause(torrent_id):
        console.print(f"[yellow]Paused torrent #{torrent_id}[/yellow]")
    else:
        console.print(f"[red]Torrent #{torrent_id} not found[/red]")


@main.command()
@click.argument("torrent_id", type=int)
@click.pass_context
def resume(ctx: click.Context, torrent_id: int) -> None:
    """Resume a paused torrent."""
    client = get_client(ctx)
    if client.resume(torrent_id):
        console.print(f"[green]Resumed torrent #{torrent_id}[/green]")
    else:
        console.print(f"[red]Torrent #{torrent_id} not found[/red]")


@main.command()
@click.argument("torrent_id", type=int)
@click.option("--delete-files", is_flag=True, help="Also delete downloaded files")
@click.pass_context
def remove(ctx: click.Context, torrent_id: int, delete_files: bool) -> None:
    """Remove a torrent."""
    client = get_client(ctx)
    if client.remove(torrent_id, delete_files):
        msg = "Removed" + (" with files" if delete_files else "")
        console.print(f"[yellow]{msg} torrent #{torrent_id}[/yellow]")
    else:
        console.print(f"[red]Torrent #{torrent_id} not found[/red]")


@main.command()
@click.option("--download-dir", "-d", help="Set download directory")
@click.option("--port", "-p", type=int, help="Set listen port")
@click.option("--max-download", type=int, help="Max download speed KB/s (0=unlimited)")
@click.option("--max-upload", type=int, help="Max upload speed KB/s (0=unlimited)")
@click.pass_context
def config(
    ctx: click.Context,
    download_dir: str | None,
    port: int | None,
    max_download: int | None,
    max_upload: int | None,
) -> None:
    """Show or modify configuration."""
    cfg = ctx.obj["config"]
    changed = False

    if download_dir:
        cfg.download_dir = download_dir
        changed = True
    if port:
        cfg.port = port
        changed = True
    if max_download is not None:
        cfg.max_download_rate = max_download
        changed = True
    if max_upload is not None:
        cfg.max_upload_rate = max_upload
        changed = True

    if changed:
        save_config(cfg)
        console.print("[green]Config updated[/green]")
        console.print("[dim]Restart daemon for changes to take effect[/dim]")

    # Show current config
    console.print(f"\n[bold]Configuration[/bold] ({CONFIG_FILE})")
    console.print(f"  download_dir:      {cfg.download_dir}")
    console.print(f"  port:              {cfg.port}")
    console.print(
        f"  max_download_rate: {cfg.max_download_rate} KB/s "
        f"{'[dim](unlimited)[/dim]' if cfg.max_download_rate == 0 else ''}"
    )
    console.print(
        f"  max_upload_rate:   {cfg.max_upload_rate} KB/s "
        f"{'[dim](unlimited)[/dim]' if cfg.max_upload_rate == 0 else ''}"
    )


@main.command()
@click.option("--interval", "-i", default=1.0, help="Update interval in seconds")
@click.pass_context
def watch(ctx: click.Context, interval: float) -> None:
    """Watch torrents in real-time (Ctrl+C to stop).

    Uses daemon if running, otherwise runs direct session.
    """
    daemon_client = DaemonClient()
    use_daemon = daemon_client.is_running()

    if use_daemon:
        client: TorrentClientProtocol = daemon_client
        console.print("[dim]Watching via daemon...[/dim]")
    else:
        client = Client(ctx.obj["config"])
        console.print("[dim]Watching via direct session (no daemon)...[/dim]")

    try:
        with Live(console=console, refresh_per_second=1 / interval) as live:
            while True:
                torrents = client.list_all()

                if not use_daemon and isinstance(client, Client):
                    client.wait_for_alerts()

                if not torrents:
                    live.update("[dim]No active torrents. Press Ctrl+C to exit.[/dim]")
                else:
                    table = Table(show_header=True, header_style="bold")
                    table.add_column("ID", style="cyan", width=4)
                    table.add_column("Name", width=35)
                    table.add_column("Progress", width=25)
                    table.add_column("↓", justify="right", width=8)
                    table.add_column("↑", justify="right", width=8)
                    table.add_column("Peers", justify="right", width=6)

                    for t in torrents:
                        table.add_row(
                            str(t.id),
                            t.name[:33] + ".." if len(t.name) > 35 else t.name,
                            t.progress_bar,
                            f"{t.download_rate:.1f}",
                            f"{t.upload_rate:.1f}",
                            str(t.peers),
                        )
                    live.update(table)

                time.sleep(interval)
    except KeyboardInterrupt:
        console.print("\n[dim]Stopped watching[/dim]")


# ============ Helpers ============


def _show_daemon_hint(ctx: click.Context) -> None:
    """Show hint if daemon is not running."""
    daemon_client = DaemonClient()
    if not daemon_client.is_running():
        console.print("[dim]Hint: Start daemon for background downloading: mt daemon start[/dim]\n")


def _print_torrent_table(torrents: list[TorrentStatus]) -> None:
    """Print torrent list table."""
    table = Table(show_header=True, header_style="bold")
    table.add_column("ID", style="cyan", width=4)
    table.add_column("Name", width=40)
    table.add_column("Progress", width=25)
    table.add_column("↓ KB/s", justify="right", width=8)
    table.add_column("↑ KB/s", justify="right", width=8)
    table.add_column("State", width=12)

    for t in torrents:
        table.add_row(
            str(t.id),
            t.name[:38] + ".." if len(t.name) > 40 else t.name,
            t.progress_bar,
            f"{t.download_rate:.1f}",
            f"{t.upload_rate:.1f}",
            t.state,
        )

    console.print(table)


def _format_size(size_bytes: int) -> str:
    """Format bytes to human readable."""
    size: float = float(size_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if abs(size) < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"


if __name__ == "__main__":
    main()
