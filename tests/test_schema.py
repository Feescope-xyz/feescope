import polars as pl

from feescope.schema import RAW_TRANSACTIONS, TABLES, empty_frame, validate


def test_empty_frames_validate_cleanly():
    for columns in TABLES.values():
        assert validate(empty_frame(columns), columns) == []


def test_column_names_are_unique():
    for name, columns in TABLES.items():
        names = [c.name for c in columns]
        assert len(names) == len(set(names)), f"duplicate column in {name}"


def test_validate_reports_missing_extra_and_wrong_types():
    df = (
        empty_frame(RAW_TRANSACTIONS)
        .drop("tx_hash")
        .with_columns(
            pl.lit(None, dtype=pl.Utf8).alias("surprise"),
            pl.col("ledger").cast(pl.Int64),
        )
    )
    problems = validate(df, RAW_TRANSACTIONS)
    assert "missing column: tx_hash" in problems
    assert "unexpected column: surprise" in problems
    assert any(p.startswith("wrong type for ledger") for p in problems)


def test_validate_reports_nulls_in_required_columns():
    row = {c.name: None for c in RAW_TRANSACTIONS}
    df = pl.DataFrame([row], schema={c.name: c.dtype for c in RAW_TRANSACTIONS})
    problems = validate(df, RAW_TRANSACTIONS)
    assert "nulls in non-nullable column: tx_hash" in problems
    assert "nulls in non-nullable column: result_meta_xdr" not in problems


def test_schema_docs_are_up_to_date():
    from pathlib import Path

    from feescope.schema import render_markdown

    docs = Path(__file__).resolve().parents[1] / "docs" / "schema.md"
    assert docs.read_text() == render_markdown(), (
        "docs/schema.md is out of date; run `python scripts/gen_schema_docs.py`"
    )
