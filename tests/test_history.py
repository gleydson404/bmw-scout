"""Tests for run archives and append-only price history."""

from __future__ import annotations

import csv
from pathlib import Path

from bmw_scout.history import (
    HISTORY_CSV_COLUMNS,
    append_price_history,
    history_layout,
    write_ranked_with_history,
)
from bmw_scout.score import score_row


def test_history_layout_uses_utc_day_and_run_stamp(tmp_path: Path) -> None:
    layout = history_layout(tmp_path, "2026-12-01T10:20:30Z")

    assert layout.latest_dir == tmp_path
    assert layout.run_dir == (
        tmp_path / "history" / "2026-12-01" / "2026-12-01T10-20-30Z"
    )
    assert layout.price_history_path == tmp_path / "history" / "price_history.csv"


def test_write_ranked_with_history_writes_latest_and_archive(
    row, config, tmp_path: Path
) -> None:
    ranked = [(row, score_row(row, config.scoring))]

    write_ranked_with_history(
        ranked, tmp_path, "2026-12-01T10:20:30Z", "ranked.csv"
    )

    assert (tmp_path / "ranked.csv").is_file()
    assert (
        tmp_path
        / "history"
        / "2026-12-01"
        / "2026-12-01T10-20-30Z"
        / "ranked.csv"
    ).is_file()


def test_append_price_history_creates_header_once(
    row, config, tmp_path: Path
) -> None:
    ranked = [(row, score_row(row, config.scoring))]

    append_price_history(ranked, tmp_path, "2026-12-01T10:20:30Z")
    append_price_history(ranked, tmp_path, "2026-12-02T09:00:00Z")

    path = tmp_path / "history" / "price_history.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert tuple(rows[0].keys()) == HISTORY_CSV_COLUMNS
    assert len(rows) == 2
    assert [item["observed_date"] for item in rows] == [
        "2026-12-01",
        "2026-12-02",
    ]
    assert rows[0]["source"] == "bmw"
    assert rows[0]["vss_id"] == "vss-1"
    assert rows[0]["price_eur"] == "29990.0"


def test_append_price_history_skips_duplicate_ids(
    row, config, tmp_path: Path
) -> None:
    result = score_row(row, config.scoring)

    append_price_history(
        [(row, result), (row, result)], tmp_path, "2026-12-01T10:20:30Z"
    )

    path = tmp_path / "history" / "price_history.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert len(rows) == 1


def test_append_price_history_is_csv_safe(row, config, tmp_path: Path) -> None:
    formula_row = dict(row)
    formula_row["model"] = "=1+1"
    ranked = [(formula_row, score_row(formula_row, config.scoring))]

    append_price_history(ranked, tmp_path, "2026-12-01T10:20:30Z")

    path = tmp_path / "history" / "price_history.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert rows[0]["model"] == "'=1+1"
