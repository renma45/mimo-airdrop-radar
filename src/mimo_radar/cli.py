"""CLI entry point — `mimo-radar scan` and `mimo-radar watch`."""
from __future__ import annotations

import asyncio
import logging
import re
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from . import __version__
from .config import load_config
from .runner import RunReport, run_once

console = Console()


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _parse_interval(s: str) -> float:
    """Parse '15m', '2h', '30s' to seconds."""
    m = re.fullmatch(r"\s*(\d+)\s*([smh])\s*", s)
    if not m:
        raise ValueError(f"bad interval: {s}")
    n = int(m.group(1))
    unit = m.group(2)
    return n * {"s": 1, "m": 60, "h": 3600}[unit]


@click.group()
@click.version_option(__version__, "-V", "--version")
def main() -> None:
    """mimo-airdrop-radar — AI radar for crypto airdrops & NFT mints."""


@main.command()
@click.option("-c", "--config", "config_path", default="config.yaml", show_default=True)
@click.option("-v", "--verbose", is_flag=True)
def scan(config_path: str, verbose: bool) -> None:
    """Run a single scan pass."""
    _setup_logging(verbose)
    if not Path(config_path).exists():
        console.print(f"[red]config not found:[/red] {config_path}")
        sys.exit(2)
    cfg = load_config(config_path)
    report = asyncio.run(run_once(cfg))
    _print_report(report)


@main.command()
@click.option("-c", "--config", "config_path", default="config.yaml", show_default=True)
@click.option("--interval", default="15m", show_default=True)
@click.option("-v", "--verbose", is_flag=True)
def watch(config_path: str, interval: str, verbose: bool) -> None:
    """Run continuously, repeating every interval."""
    _setup_logging(verbose)
    cfg = load_config(config_path)
    delay = _parse_interval(interval)
    console.print(f"[green]watching[/green] every {interval} ({delay:.0f}s)")
    while True:
        try:
            report = asyncio.run(run_once(cfg))
            _print_report(report)
        except KeyboardInterrupt:
            console.print("\n[yellow]bye[/yellow]")
            return
        except Exception as e:  # noqa: BLE001
            logging.exception("scan failed: %s", e)
        try:
            asyncio.run(asyncio.sleep(delay))
        except KeyboardInterrupt:
            console.print("\n[yellow]bye[/yellow]")
            return


def _print_report(r: RunReport) -> None:
    t = Table(title="mimo-radar scan", show_lines=False)
    t.add_column("metric", style="cyan")
    t.add_column("value", justify="right")
    t.add_row("sources", str(r.sources))
    t.add_row("items", str(r.items))
    t.add_row("hits", f"[green]{r.hits}[/green]")
    t.add_row("needs review", f"[yellow]{r.needs_review}[/yellow]")
    t.add_row("skips", str(r.skips))
    t.add_row("tokens used", f"{r.tokens_used:,}")
    t.add_row("notified", str(r.notified))
    t.add_row("elapsed", f"{r.elapsed_seconds:.2f}s")
    console.print(t)


if __name__ == "__main__":
    main()
