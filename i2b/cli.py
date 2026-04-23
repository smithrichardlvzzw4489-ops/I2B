from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from i2b.config import default_settings
from i2b.pipeline import run_once

app = typer.Typer(add_completion=False, no_args_is_help=True)
console = Console()


@app.command()
def run() -> None:
    """Run the full automated pipeline once (collect → cluster → score → export)."""
    settings = default_settings()
    run_id = run_once(settings)
    console.print(f"[green]OK[/green] run_id={run_id}")
    console.print(f"Artifacts: {settings.data_dir / 'runs' / run_id}")
    summary_path = settings.data_dir / "runs" / run_id / "run_summary.jsonl"
    if summary_path.exists():
        last = summary_path.read_text(encoding="utf-8").strip().splitlines()[-1]
        console.print(f"Summary: {last}")


@app.command("trends")
def trends(n: int = typer.Option(15, "--n", help="How many TrendCards to show")) -> None:
    """Print top TrendCards from SQLite by total_score."""
    import json
    import sqlite3

    settings = default_settings()
    db = settings.data_dir / "i2b.sqlite3"
    if not db.exists():
        console.print("[yellow]No database yet; run `i2b run` first.[/yellow]")
        raise typer.Exit(code=1)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT id, total_score, payload_json FROM trend_cards ORDER BY total_score DESC LIMIT ?",
        (n,),
    ).fetchall()
    con.close()
    if not rows:
        console.print("[yellow]No trend cards yet.[/yellow]")
        raise typer.Exit(code=0)

    table = Table(title=f"Top {n} TrendCards")
    table.add_column("id")
    table.add_column("score")
    table.add_column("title")
    for r in rows:
        payload = json.loads(r["payload_json"])
        table.add_row(r["id"], f"{r['total_score']:.1f}", str(payload.get("title", ""))[:90])
    console.print(table)


@app.command("print-latest")
def print_latest(n: int = typer.Option(10, "--n", help="How many opportunities to show")) -> None:
    """Print top opportunities from SQLite by score (latest ingested rows)."""
    import sqlite3

    settings = default_settings()
    db = settings.data_dir / "i2b.sqlite3"
    if not db.exists():
        console.print("[yellow]No database yet; run `i2b run` first.[/yellow]")
        raise typer.Exit(code=1)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT id, trend_card_id, total_score, payload_json FROM opportunities ORDER BY total_score DESC LIMIT ?",
        (n,),
    ).fetchall()
    con.close()
    if not rows:
        console.print("[yellow]No opportunities rows yet (threshold may be too high).[/yellow]")
        raise typer.Exit(code=0)

    table = Table(title=f"Top {n} opportunities")
    table.add_column("id")
    table.add_column("score")
    table.add_column("name")
    for r in rows:
        import json

        payload = json.loads(r["payload_json"])
        table.add_row(r["id"], f"{r['total_score']:.1f}", str(payload.get("name", ""))[:80])
    console.print(table)


@app.command()
def serve(
    host: str = typer.Option(
        "0.0.0.0",
        help="监听地址：0.0.0.0 表示本机与其它设备都可访问（需防火墙放行端口）",
    ),
    port: int = typer.Option(8765, help="端口"),
) -> None:
    """Start the local web UI (requires `pip install -e ".[web]"`)."""
    try:
        import uvicorn
    except ImportError as e:
        console.print("[yellow]Missing web dependencies. Install with:[/yellow] pip install -e \".[web]\"")
        raise typer.Exit(code=1) from e

    from i2b.web.app import create_app

    console.print(f"[green]网站已启动[/green]：本机可用 http://127.0.0.1:{port}")
    if host in ("0.0.0.0", "::"):
        console.print(f"同一局域网内其它设备可用：http://<这台电脑的局域网IP>:{port}")
    else:
        console.print(f"监听地址：http://{host}:{port}")
    uvicorn.run(create_app(), host=host, port=port, log_level="info")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
