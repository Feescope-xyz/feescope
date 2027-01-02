# Changelog

All notable changes to Feescope are listed here. Versions follow
[semantic versioning](https://semver.org/).

## Unreleased

### Fixed

- `feescope decode` no longer doubles the data when it's run again over the
  same or overlapping raw folders. Each date partition now holds every
  transaction once, in a single part file.
- `feescope ingest` now prints a clear error when the RPC URL answers with an
  HTTP error or something other than JSON-RPC, instead of a Python traceback.

## 0.1.0 (2026-12-27)

First release.

### Added

- `feescope ingest`: pull transactions for a ledger range from Stellar RPC
  into Parquet, with retries, backoff and resume without duplicates.
- `feescope decode`: one row per Soroban transaction with the contract and
  function called, declared resources, fee charged and the non-refundable,
  refundable and rent split, from meta v3 and v4. Fee bumps use the outer fee.
- `feescope.load()` and `feescope.connect()`: open the decoded data in polars
  or DuckDB, filtered by network, date, contract and function.
- `feescope.checks`: five fee rules checked on every row, plus derived
  inclusion fee, resource fee charged and refund columns.
- `feescope summarize`: per contract function calls, median and 90th
  percentile fees and resources, rent and refunded share.
- `feescope report`: a static HTML page of the busiest functions.
- Docs site: introduction, how Soroban fees work, getting started and the
  generated dataset schema.
