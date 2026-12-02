"""Tests for ranked CSV output and spreadsheet-safety sanitisation."""

from __future__ import annotations

import copy
import csv
from pathlib import Path

from bmw_scout.csv_writer import write_ranked_csv
from bmw_scout.score import rank_rows, score_row


def test_write_ranked_csv(row, config, tmp_path: Path) -> None:
    umlaut_row = copy.deepcopy(row)
    umlaut_row["model"] = '330e "Touring", ü'

    formula_row = copy.deepcopy(row)
    formula_row["vss_id"] = "vss-2"
    formula_row["model"] = "330e Normal"
    formula_row["damage_description"] = "=1+1"

    ranked = rank_rows(
        [
            (umlaut_row, score_row(umlaut_row, config.scoring)),
            (formula_row, score_row(formula_row, config.scoring)),
        ]
    )
    path = tmp_path / "ranked.csv"

    write_ranked_csv(path, ranked)

    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))

    header = rows[0]
    data = rows[1:]

    assert header[:3] == ["rank", "score", "score_breakdown"]
    assert "price_eur" in header
    assert len(rows) == 3

    price_index = header.index("price_eur")
    assert "29990" in data[0][price_index]

    model_index = header.index("model")
    assert any(values[model_index] == '330e "Touring", ü' for values in data)

    damage_index = header.index("damage_description")
    normal_row = next(
        values for values in data if values[model_index] == "330e Normal"
    )
    assert normal_row[damage_index] == "'=1+1"
