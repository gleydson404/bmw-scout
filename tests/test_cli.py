"""Tests for the CLI output profiles."""

from __future__ import annotations

import argparse
import copy
import csv
from pathlib import Path

from bmw_scout.bmw_client import RawVehicle, Snapshot
from bmw_scout.cli import _write_csv
from bmw_scout.config import AppConfig


def test_write_csv_writes_every_configured_profile(
    raw_vehicle: RawVehicle,
    config: AppConfig,
    project_root: Path,
    tmp_path: Path,
) -> None:
    black_listing = copy.deepcopy(raw_vehicle.listing)
    black_listing["vehicleSpecification"]["modelAndOption"]["color"][
        "clusterRough"
    ] = "BLACK"
    black_vehicle = RawVehicle(
        vss_id="vss-2",
        vin17="WBA41FY000FN71649",
        listing=black_listing,
        detail=black_listing,
        detail_status="ok",
    )
    snapshot = Snapshot(
        fetched_at="2026-11-30T00:00:00Z",
        total_count=2,
        vehicles=(raw_vehicle, black_vehicle),
    )
    args = argparse.Namespace(
        config_dir=str(project_root / "config"),
        out_dir=str(tmp_path),
    )

    _write_csv(
        snapshot,
        config,
        args,
        "snapshot.json",
        record_price_history=True,
    )

    preferred = _read_csv(tmp_path / "ranked.csv")
    all_colours = _read_csv(tmp_path / "ranked_all_colours.csv")
    history = _read_csv(tmp_path / "history" / "price_history.csv")

    assert len(preferred) == 1
    assert {row["exterior_color"] for row in preferred} == {"GREY"}
    assert len(all_colours) == 2
    assert {row["exterior_color"] for row in all_colours} == {"GREY", "BLACK"}
    assert len(history) == 2
    assert {row["source"] for row in history} == {"bmw"}


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))
