# Feescope

Feescope publishes what Soroban contract calls actually cost on Stellar, one
row per transaction, and gives you a small Python library to work with it.

## The problem

A Soroban transaction pays two things: an inclusion fee to get into a ledger,
and a resource fee for what the call uses: CPU instructions, ledger reads and
writes, transaction size, events and rent. The resource fee is declared before
the call runs, and part of it is refunded afterwards.

Builders usually find out what a call costs by simulating it, one call at a
time. That answers "what will this call cost now", but not:

- What do calls to this contract function cost across everyone who uses it?
- How much of the declared fee comes back as a refund?
- Which contracts pay the most rent?
- How often does a function's cost land far above its usual level?

## How Feescope works

1. **Ingest:** `feescope ingest` reads transactions from a Stellar RPC server,
   page by page, and saves them as Parquet. It can stop and resume without
   saving a ledger twice.
2. **Decode:** `feescope decode` reads each transaction's envelope, result and
   meta, keeps the Soroban ones, and writes one row per transaction: the
   contract and function, the declared resources, and the fee charged split
   into non-refundable, refundable and rent parts.
3. **Query:** `feescope.load()` and `feescope.connect()` open the dataset in
   polars or DuckDB, filtered by network, date, contract or function.
4. **Check:** `feescope.checks` tests every row against the fee rules, so a
   decoding bug shows up before it reaches a report.

## How it relates to Hubble

SDF's Hubble dataset already publishes fee summaries per contract on BigQuery.
Feescope goes down to the contract function, ships plain Parquet files that
need no cloud account, and adds a library and fee estimates on top.

## Status

Feescope is early. Ingest, decoding, the dataset helpers and the fee checks
work and are tested. Fee estimates, reports and published datasets are next;
see the open issues on GitHub.
