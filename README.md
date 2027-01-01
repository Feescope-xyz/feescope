<p align="center">
  <img src="docs/assets/logo.svg" alt="Feescope logo" width="96">
</p>

<h1 align="center">Feescope</h1>

<p align="center">Open data and a small Python library for what Soroban contract calls really cost.</p>

<p align="center"><a href="https://feescope-xyz.github.io/feescope/">Documentation</a></p>

<p align="center">
  <a href="https://github.com/Feescope-xyz/feescope/actions/workflows/ci.yml"><img src="https://github.com/Feescope-xyz/feescope/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/Feescope-xyz/feescope/actions/workflows/docs.yml"><img src="https://github.com/Feescope-xyz/feescope/actions/workflows/docs.yml/badge.svg" alt="Docs"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License: Apache-2.0"></a>
  <img src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue" alt="Python 3.11 to 3.13">
  <img src="https://img.shields.io/badge/Stellar-Soroban-7c5cff" alt="Stellar Soroban">
</p>

> Status: early development. Ingest, decoding, the dataset helpers, fee checks,
> per-function summaries and a first report page work today. Fee estimates and
> published data are next; see the issues.

## Why

Every Soroban transaction pays an inclusion fee plus a resource fee. The resource
fee is built from CPU instructions, ledger reads and writes, transaction size,
events and return value, and rent. Builders usually learn what a call costs by
simulating it one call at a time. Nobody publishes what calls to a given contract
function have actually cost on mainnet, how much of the fee came back as a
refund, or which contracts pay the most rent.

Feescope answers those questions with open data:

- A Parquet dataset with one row per Soroban transaction: the contract, the
  function called, the resources declared, and the fee charged, split into
  inclusion, non-refundable, refundable and rent parts.
- A Python library to load, filter and summarize that data with polars or DuckDB.
- Fee estimates for each contract function (median and 90th percentile), with a
  published error rate.
- A weekly static report site.

## How Feescope relates to Hubble

SDF's Hubble dataset already publishes fee tables, including an hourly Soroban
fee summary per contract. Feescope goes one level deeper, to the contract
function, ships plain Parquet files that need no BigQuery account, and adds fee
estimates and a Python library. We check our totals against Hubble's.

## Scope

In scope:

- Soroban transactions on mainnet and testnet, including fee-bumped ones.
- Per function fee and resource statistics, rent reports and simple estimators.
- Plain Parquet files with a documented schema.

Out of scope for now:

- Classic (non-contract) transaction fees.
- Real time fee bidding or surge prediction.
- A hosted API. The report site is static.

## Architecture

```
Stellar RPC (getTransactions)
        |
   ingest/   raw pages of transactions saved as Parquet, resumable
        |
   decode/   XDR to a flat table: contract, function, declared resources,
             fee charged and its parts, refund, fee bump flag
        |
   dataset   partitioned Parquet (network / date), schema checked
        |
   model/    per function fee statistics and estimators, with backtests
        |
   report/   static site built from DuckDB queries
```

## Getting started

```
pip install -e ".[dev]"
pytest

# pull raw transactions for a ledger range
feescope ingest --network testnet --rpc-url <your RPC URL> \
  --from-ledger <n> --to-ledger <m> --out data/raw

# turn them into one row per Soroban transaction
feescope decode data/raw --out data/tx

# what calls to each contract function cost
feescope summarize data/tx

# a static report page
feescope report data/tx --out site/report
```

Stellar RPC servers keep only recent history, so start from a ledger the server
still holds. `feescope ingest` reports the oldest ledger available if you ask
for one that is too old.

## Repo layout

```
src/feescope/
  ingest/      RPC client, pagination, checkpointing, Parquet writer
  decode/      XDR to fee and resource columns, partitioned output
  dataset.py   load() for polars, connect() for DuckDB
  checks.py    fee rules and derived fee columns
  summary.py   per contract function statistics
  report.py    the static report page
  schema.py    column names, types and docs in one place
  cli.py       feescope ingest | decode | summarize | report
tests/         tests with generated XDR fixtures and a fake RPC server
docs/          the docs site (MkDocs), including the generated schema page
scripts/       schema docs generator and the starter issues script
```

The [docs site](https://feescope-xyz.github.io/feescope/) covers how Soroban
fees work, getting started and the dataset schema. Build it locally with `pip install -e ".[docs]" && mkdocs serve`.

## Maintainers

| Maintainer | GitHub |
|---|---|
| Fayokunmi | [@Fayyo](https://github.com/Fayyo) |

Questions about an issue? Ask on the issue and mention @Fayyo.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and our [code of conduct](CODE_OF_CONDUCT.md).
Feescope takes part in the Stellar Wave on Drips. To report a security problem,
see [SECURITY.md](SECURITY.md).

## Contributors

<a href="https://github.com/Feescope-xyz/feescope/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=Feescope-xyz/feescope" alt="Contributors">
</a>

## License

Code: Apache-2.0 (see [LICENSE](LICENSE)). Published datasets: CC BY 4.0.
