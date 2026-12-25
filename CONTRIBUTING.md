# Contributing to Feescope

Thanks for helping. Feescope takes part in the Stellar Wave on Drips, and issues
labeled `Stellar Wave` carry points.

## Before you start

- Comment on the issue, or apply through Drips, and wait until you're assigned.
  Work on an unassigned issue may not be merged.
- If something in the issue is unclear, ask on the issue before you write code.

## Setting up

```
git clone <repo>
cd feescope
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Rules for pull requests

- One issue per pull request, and keep it small.
- Every change comes with tests. Tests use recorded or generated fixtures and
  never call a live RPC server.
- If you add or change a column, change `src/feescope/schema.py` and run
  `python scripts/gen_schema_docs.py`. A test fails if `docs/schema.md` is out
  of date.
- Run `ruff check .` and `pytest` before you push.
- Write the pull request description as: what was wrong or missing, what you
  changed, and how you tested it.

## Complexity and points

Each Wave issue carries a complexity level that sets its points:
Trivial (100), Medium (150) or High (200). If an issue turns out bigger than its
label, say so on the issue and we'll relabel it.
