"""Regenerate docs/schema.md from src/feescope/schema.py."""

from pathlib import Path

from feescope.schema import render_markdown

target = Path(__file__).resolve().parents[1] / "docs" / "schema.md"
target.write_text(render_markdown())
print(f"wrote {target}")
