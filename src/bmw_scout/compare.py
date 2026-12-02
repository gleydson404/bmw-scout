"""Cross-site scoring and combined CSV generation."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .as24_client import AutoScout24Client
from .as24_extract import flatten_as24_vehicle
from .bmw_client import Snapshot, snapshot_from_dict, snapshot_to_dict
from .config import (
    AppConfig,
    AutoScout24Config,
    ScoringConfig,
    load_as24_config,
    load_config,
    load_yaml,
)
from .extract import CarRow, flatten_vehicle
from .history import append_price_history, write_ranked_with_history
from .score import ScoreResult, rank_rows, score_row

Flatten = Callable[[Any], CarRow]


def load_scoring(config_dir: Path, filename: str) -> ScoringConfig:
    """Load one scoring profile from the config directory."""
    return ScoringConfig.model_validate(load_yaml(config_dir / filename))


def latest_snapshot(data_dir: Path, prefix: str) -> Path | None:
    """Return the most recently modified snapshot with the given prefix."""
    candidates = list(data_dir.glob(f"{prefix}_*.json"))
    if not candidates:
        return None
    return max(candidates, key=lambda path: path.stat().st_mtime)


def save_snapshot(snapshot: Snapshot, data_dir: Path, prefix: str) -> Path:
    """Persist a snapshot under a source-specific prefix."""
    stamp = snapshot.fetched_at.replace(":", "-").replace(".", "-")
    path = data_dir / f"{prefix}_{stamp}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(snapshot_to_dict(snapshot), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def score_snapshot(
    snapshot: Snapshot,
    scoring: ScoringConfig,
    flatten: Flatten,
) -> list[tuple[CarRow, ScoreResult]]:
    """Flatten and score every vehicle in a snapshot."""
    rows = [flatten(raw) for raw in snapshot.vehicles]
    return [(row, score_row(row, scoring)) for row in rows]


def read_snapshot(path: Path) -> Snapshot:
    """Read a snapshot from disk."""
    return snapshot_from_dict(json.loads(path.read_text(encoding="utf-8")))


def write_cross_site_outputs(
    config_dir: Path,
    data_dir: Path,
    out_dir: Path,
    as24_snapshot_path: Path,
    record_price_history: bool = False,
) -> tuple[int, int, int]:
    """Write the AutoScout24 CSV and the combined cross-site CSV."""
    logger = logging.getLogger("bmw_scout")
    cfg: AppConfig = load_config(
        config_dir / "search.yaml", config_dir / "scoring.yaml"
    )
    comparison = cfg.search.comparison
    as24_cfg: AutoScout24Config = load_as24_config(
        config_dir / comparison.as24_config_file
    )
    as24_scoring = load_scoring(config_dir, comparison.as24_scoring_file)
    bmw_scoring = load_scoring(config_dir, comparison.bmw_scoring_file)

    as24_snapshot = read_snapshot(as24_snapshot_path)
    as24_ranked = rank_rows(
        score_snapshot(
            as24_snapshot,
            as24_scoring,
            lambda raw: flatten_as24_vehicle(
                raw, as24_cfg, as24_snapshot_path.name, as24_snapshot.fetched_at
            ),
        )
    )

    bmw_path = latest_snapshot(data_dir, "raw_snapshot")
    if bmw_path is None:
        raise FileNotFoundError("No BMW snapshot available for comparison")
    bmw_snapshot = read_snapshot(bmw_path)
    bmw_ranked = rank_rows(
        score_snapshot(
            bmw_snapshot,
            bmw_scoring,
            lambda raw: flatten_vehicle(
                raw,
                bmw_scoring,
                bmw_path.name,
                bmw_snapshot.fetched_at,
                cfg.search.api.detail_page_base_url,
            ),
        )
    )

    write_ranked_with_history(
        as24_ranked,
        out_dir,
        as24_snapshot.fetched_at,
        comparison.as24_csv_file,
    )
    combined = rank_rows([*as24_ranked, *bmw_ranked])
    write_ranked_with_history(
        combined,
        out_dir,
        as24_snapshot.fetched_at,
        comparison.combined_csv_file,
    )
    if record_price_history:
        append_price_history(as24_ranked, out_dir, as24_snapshot.fetched_at)

    logger.info(
        "Cross-site results: AutoScout24 kept %d, BMW kept %d, combined kept %d",
        len(as24_ranked),
        len(bmw_ranked),
        len(combined),
    )
    return len(as24_ranked), len(bmw_ranked), len(combined)


def refresh_as24_snapshot(config_dir: Path, data_dir: Path) -> Path:
    """Fetch a fresh AutoScout24 snapshot and return its path."""
    cfg = load_as24_config(config_dir / "autoscout24.yaml")
    with AutoScout24Client(cfg) as client:
        snapshot = client.fetch_snapshot()
    return save_snapshot(snapshot, data_dir, "as24_snapshot")
