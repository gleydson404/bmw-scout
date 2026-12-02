"""CSV serialization for ranked vehicle rows."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .extract import CSV_COLUMNS, CarRow
from .score import ScoreResult


def sanitize_csv_value(value: Any) -> str:
    """Convert a value to a spreadsheet-safe CSV string."""
    if value is None:
        return ""
    if isinstance(value, str):
        if value.lstrip()[:1] in ("=", "+", "-", "@", "\t", "\r"):
            return "'" + value
        return value
    return str(value)


def write_ranked_csv(
    path: Path,
    ranked: Sequence[tuple[CarRow, ScoreResult]],
) -> None:
    """Write ranked rows to a UTF-8 CSV file with a header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(CSV_COLUMNS)
        for rank, (row, result) in enumerate(ranked, start=1):
            values = {
                column: sanitize_csv_value(row.get(column, ""))
                for column in CSV_COLUMNS
            }
            values["rank"] = str(rank)
            values["score"] = sanitize_csv_value(result.score)
            values["score_breakdown"] = sanitize_csv_value(result.breakdown)
            writer.writerow([values[column] for column in CSV_COLUMNS])
