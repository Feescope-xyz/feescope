"""The feescope command line."""

from __future__ import annotations

from pathlib import Path

import typer

from feescope import __version__
from feescope.decode import DecodeError, decode_directory
from feescope.ingest import LedgerOutOfRange, RpcClient, RpcError, run_ingest

app = typer.Typer(help="Open data for Soroban fees and resource use.", no_args_is_help=True)


@app.callback()
def main() -> None:
    """Feescope command line."""


@app.command()
def version() -> None:
    """Print the Feescope version."""
    typer.echo(__version__)


@app.command()
def ingest(
    rpc_url: str = typer.Option(..., help="Stellar RPC endpoint to read from."),
    from_ledger: int = typer.Option(..., help="First ledger to fetch."),
    to_ledger: int = typer.Option(
        None, help="Last ledger to fetch. Defaults to the server's latest ledger."
    ),
    network: str = typer.Option("testnet", help="Network name, used to label the output."),
    out: Path = typer.Option(Path("data/raw"), help="Output folder for Parquet files."),
    page_limit: int = typer.Option(200, min=1, max=200, help="Transactions per RPC page."),
    rows_per_file: int = typer.Option(50_000, min=1, help="Rows per Parquet file."),
) -> None:
    """Fetch raw transactions for a ledger range and save them as Parquet."""
    with RpcClient(rpc_url) as client:
        try:
            end = to_ledger if to_ledger is not None else client.latest_ledger()
            result = run_ingest(
                client,
                network=network,
                from_ledger=from_ledger,
                to_ledger=end,
                out=out,
                page_limit=page_limit,
                rows_per_file=rows_per_file,
            )
        except LedgerOutOfRange as exc:
            hint = f" Try --from-ledger {exc.oldest} or later." if exc.oldest else ""
            typer.secho(f"{exc}.{hint}", fg="red", err=True)
            raise typer.Exit(2) from exc
        except (RpcError, ValueError) as exc:
            typer.secho(str(exc), fg="red", err=True)
            raise typer.Exit(1) from exc

    state = result.state
    typer.echo(
        f"{state.rows_written} transactions in {len(state.files)} files, "
        f"up to ledger {state.last_ledger}: {result.reason}"
    )


@app.command()
def decode(
    raw: Path = typer.Argument(..., help="Folder of raw Parquet files from feescope ingest."),
    out: Path = typer.Option(Path("data/tx"), help="Output folder for decoded Parquet files."),
    strict: bool = typer.Option(False, help="Stop at the first transaction that fails to decode."),
) -> None:
    """Decode raw transactions into one row per Soroban transaction."""
    try:
        summary = decode_directory(raw, out, strict=strict)
    except (FileNotFoundError, DecodeError) as exc:
        typer.secho(str(exc), fg="red", err=True)
        raise typer.Exit(1) from exc

    typer.echo(
        f"{summary.soroban_rows} Soroban transactions from {summary.raw_rows} raw rows "
        f"({summary.skipped_classic} classic skipped) in {len(summary.files)} files"
    )
    if summary.errors:
        typer.secho(
            f"{len(summary.errors)} transactions failed to decode; see {out / '_errors.parquet'}",
            fg="yellow",
        )


if __name__ == "__main__":
    app()
