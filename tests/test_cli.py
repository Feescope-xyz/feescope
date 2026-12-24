import polars as pl
from typer.testing import CliRunner

import feescope.cli as cli
from feescope.ingest import RpcClient
from tests.fake_rpc import FakeChain

runner = CliRunner()


def patch_client(monkeypatch, chain: FakeChain) -> None:
    def fake_client(url: str, **kwargs) -> RpcClient:
        return RpcClient(url, transport=chain.transport(), sleep=lambda s: None)

    monkeypatch.setattr(cli, "RpcClient", fake_client)


def test_version():
    result = runner.invoke(cli.app, ["version"])
    assert result.exit_code == 0
    assert result.output.strip() == cli.__version__


def test_ingest_defaults_to_latest_ledger(monkeypatch, tmp_path):
    chain = FakeChain(oldest=10, latest=20, txs_per_ledger=2)
    patch_client(monkeypatch, chain)

    result = runner.invoke(
        cli.app,
        [
            "ingest",
            "--rpc-url",
            "https://rpc.invalid",
            "--from-ledger",
            "15",
            "--out",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0, result.output
    assert "12 transactions" in result.output
    df = pl.read_parquet(tmp_path / "network=testnet" / "*.parquet")
    assert df["ledger"].max() == 20


def test_ingest_out_of_range_suggests_oldest_ledger(monkeypatch, tmp_path):
    patch_client(monkeypatch, FakeChain(oldest=500, latest=600))

    result = runner.invoke(
        cli.app,
        [
            "ingest",
            "--rpc-url",
            "https://rpc.invalid",
            "--from-ledger",
            "1",
            "--to-ledger",
            "550",
            "--out",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 2
    assert "--from-ledger 500" in result.output
