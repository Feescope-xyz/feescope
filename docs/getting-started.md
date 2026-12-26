# Getting started

## Install

Feescope needs Python 3.11 or later.

```
git clone https://github.com/Feescope-xyz/feescope
cd feescope
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Pull transactions from Stellar RPC

You need a Stellar RPC endpoint. RPC servers keep only recent history, so pick
a start ledger the server still holds; if you ask for one that's too old,
`feescope ingest` tells you the oldest one available.

```
feescope ingest --network testnet --rpc-url <your RPC URL> \
  --from-ledger <first ledger> --to-ledger <last ledger> --out data/raw
```

Leave out `--to-ledger` to read up to the server's latest ledger. If the run
stops, run the same command again and it carries on from where it stopped.

## Decode

```
feescope decode data/raw --out data/tx
```

This writes `data/tx/network=<name>/date=<YYYY-MM-DD>/part-*.parquet`.
Transactions that fail to decode are listed in `data/tx/_errors.parquet`
instead of stopping the run; add `--strict` to stop at the first one.

## Summarize by contract function

```
feescope summarize data/tx --network testnet --min-calls 30 --out summary.csv
```

This prints the busiest contract functions with the median (p50) and 90th
percentile (p90) fee in stroops, and writes the full table, including
instructions, bytes, rent and the refunded share, to `summary.csv`.

## Build the report page

```
feescope report data/tx --out site/report
```

This writes a static `index.html` with no JavaScript, ready for any static
host.

## Query with polars

```python
import polars as pl
import feescope

calls = feescope.load("data/tx", network="testnet", function="transfer")
(
    calls.group_by("contract_id")
    .agg(pl.len().alias("calls"), pl.col("fee_charged").median().alias("median_fee"))
    .sort("calls", descending=True)
    .collect()
)
```

## Query with DuckDB

```python
import feescope

con = feescope.connect("data/tx")
con.sql("""
    select function, count(*) as calls, median(fee_charged) as median_fee
    from transactions
    where kind = 'invoke'
    group by function
    order by calls desc
""").show()
```

## Check the data

```python
from feescope.checks import check_fee_rules, with_derived

broken = check_fee_rules(feescope.load("data/tx"))  # empty when all rows pass
with_fees = with_derived(feescope.load("data/tx"))  # adds inclusion fee and refund
```
