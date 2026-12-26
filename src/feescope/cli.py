"""The feescope command line."""

from __future__ import annotations

from pathlib import Path

import polars as pl
import typer

from feescope import __version__
from feescope.dataset import load
from feescope.decode import DecodeError, decode_directory
from feescope.ingest import LedgerOutOfRange, RpcClient, RpcError, run_ingest
from feescope.report import build_report
from feescope.summary import summarize_functions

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


@app.command()
def summarize(
    data: Path = typer.Argument(Path("data/tx"), help="Folder written by feescope decode."),
    network: str = typer.Option(None, help="Only this network."),
    start: str = typer.Option(None, help="First day to include, YYYY-MM-DD."),
    end: str = typer.Option(None, help="Last day to include, YYYY-MM-DD."),
    min_calls: int = typer.Option(1, min=1, help="Leave out functions with fewer calls."),
    top: int = typer.Option(20, min=1, help="How many rows to print."),
    out: Path = typer.Option(None, help="Also write the full summary here (.parquet or .csv)."),
) -> None:
    """Print call counts and fee percentiles for each contract function."""
    try:
        frame = load(data, network=network, start=start, end=end)
    except FileNotFoundError as exc:
        typer.secho(str(exc), fg="red", err=True)
        raise typer.Exit(1) from exc

    table = summarize_functions(frame, min_calls=min_calls)
    if out is not None:
        if out.suffix == ".csv":
            table.write_csv(out)
        else:
            table.write_parquet(out)

    if table.is_empty():
        typer.echo("No successful contract calls in this selection.")
        return
    shown = table.head(top).select(
        "network", "contract_id", "function", "calls", "fee_charged_p50", "fee_charged_p90"
    )
    with pl.Config(tbl_rows=top, tbl_cols=-1, fmt_str_lengths=56, tbl_hide_dataframe_shape=True):
        typer.echo(shown)
    typer.echo(f"{table.height} functions, fees in stroops")


@app.command()
def report(
    data: Path = typer.Argument(Path("data/tx"), help="Folder written by feescope decode."),
    out: Path = typer.Option(Path("site/report"), help="Folder to write the report site to."),
    top: int = typer.Option(50, min=1, help="How many functions to list."),
) -> None:
    """Build the static report site from decoded data."""
    try:
        index = build_report(data, out, top=top)
    except FileNotFoundError as exc:
        typer.secho(str(exc), fg="red", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"wrote {index}")


if __name__ == "__main__":
    app()
