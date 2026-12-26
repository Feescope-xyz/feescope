"""Build the static report site from the decoded dataset.

For now the site has one page: the busiest contract functions and what calls
to them cost. More pages (top rent payers, fee trends) are open issues. The
output is plain HTML with no JavaScript, so it can be hosted anywhere,
including GitHub Pages.
"""

from __future__ import annotations

import datetime as dt
import html
from pathlib import Path

import polars as pl

from feescope import __version__
from feescope.dataset import load
from feescope.summary import summarize_functions

STROOPS_PER_XLM = 10_000_000

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 72rem; margin: 2rem auto;
       padding: 0 1rem; color: #1f2328; }}
table {{ border-collapse: collapse; width: 100%; font-size: 0.9rem; }}
th, td {{ padding: 0.4rem 0.6rem; border-bottom: 1px solid #d0d7de; text-align: left; }}
td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
code {{ font-size: 0.85rem; }}
.meta {{ color: #59636e; }}
</style>
</head>
<body>
<h1>{title}</h1>
<p class="meta">{meta}</p>
{body}
<p class="meta">Built by Feescope {version}. Fees in XLM. p50 is the median call,
p90 the call that 90% of calls cost less than.</p>
</body>
</html>
"""


def _xlm(stroops: float | None) -> str:
    if stroops is None:
        return ""
    return f"{stroops / STROOPS_PER_XLM:.5f}"


def _functions_table(table: pl.DataFrame) -> str:
    head = (
        "<tr><th>Network</th><th>Contract</th><th>Function</th><th class='num'>Calls</th>"
        "<th class='num'>Fee p50</th><th class='num'>Fee p90</th>"
        "<th class='num'>Instructions p50</th><th class='num'>Refunded</th></tr>"
    )
    rows = []
    for r in table.iter_rows(named=True):
        refund = "" if r["refund_share"] is None else f"{r['refund_share']:.0%}"
        rows.append(
            "<tr>"
            f"<td>{html.escape(r['network'])}</td>"
            f"<td><code>{html.escape(r['contract_id'])}</code></td>"
            f"<td><code>{html.escape(r['function'])}</code></td>"
            f"<td class='num'>{r['calls']:,}</td>"
            f"<td class='num'>{_xlm(r['fee_charged_p50'])}</td>"
            f"<td class='num'>{_xlm(r['fee_charged_p90'])}</td>"
            f"<td class='num'>{int(r['instructions_p50']):,}</td>"
            f"<td class='num'>{refund}</td>"
            "</tr>"
        )
    return f"<table>\n{head}\n" + "\n".join(rows) + "\n</table>"


def build_report(
    data: str | Path, out: str | Path, *, top: int = 50, now: dt.datetime | None = None
) -> Path:
    """Write the report site to ``out`` and return the path of its index page."""
    frame = load(data)
    span = frame.select(
        pl.col("ledger").max().alias("last_ledger"),
        pl.col("date").min().alias("first_day"),
        pl.col("date").max().alias("last_day"),
        pl.len().alias("rows"),
    ).collect()
    info = span.row(0, named=True)
    table = summarize_functions(frame).head(top)

    now = now or dt.datetime.now(dt.UTC)
    meta = (
        f"{info['rows']:,} Soroban transactions from {info['first_day']} to {info['last_day']}, "
        f"up to ledger {info['last_ledger']:,}. Built {now:%Y-%m-%d %H:%M} UTC."
    )
    body = (
        "<h2>Busiest contract functions</h2>\n" + _functions_table(table)
        if not table.is_empty()
        else "<p>No successful contract calls in this data yet.</p>"
    )

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    index = out / "index.html"
    index.write_text(
        PAGE.format(
            title="What Soroban contract calls cost",
            meta=html.escape(meta),
            body=body,
            version=html.escape(__version__),
        )
    )
    return index
