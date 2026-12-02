"""Command line interface for scraping, rescoring and refreshing snapshots."""

from __future__ import annotations

import argparse
import json
import logging
import os
from collections.abc import Callable, Sequence
from pathlib import Path

from .bmw_client import (
    BmwClient,
    Snapshot,
    snapshot_from_dict,
    snapshot_to_dict,
)
from .compare import latest_snapshot, refresh_as24_snapshot, write_cross_site_outputs
from .config import AppConfig, ScoringConfig, load_config, load_yaml
from .extract import CarRow, flatten_vehicle
from .history import append_price_history, write_ranked_with_history
from .logging_conf import configure_logging
from .score import ScoreResult, rank_rows, score_row


def cmd_scrape(args: argparse.Namespace) -> int:
    """Fetch a snapshot, persist it and write the ranked CSV."""
    logger, cfg = _bootstrap(args)
    api_key = os.environ.get(cfg.search.api.api_key_env)
    if not api_key:
        logger.error(
            "Missing API key in environment variable %s",
            cfg.search.api.api_key_env,
        )
        return 2

    snapshot = BmwClient(cfg.search, api_key).fetch_snapshot()
    snapshot_path = _save_snapshot(snapshot, Path(args.data_dir))
    logger.info("Saved snapshot to %s", snapshot_path)
    _write_csv(
        snapshot,
        cfg,
        args,
        snapshot_path.name,
        record_price_history=True,
    )
    return 0


def cmd_rescore(args: argparse.Namespace) -> int:
    """Rescore an existing snapshot without contacting the BMW service."""
    logger, cfg = _bootstrap(args)

    if args.snapshot:
        snapshot_path = Path(args.snapshot)
    else:
        snapshot_path = _newest_snapshot(Path(args.data_dir))
        if snapshot_path is None:
            logger.error("No raw snapshot files found in %s", args.data_dir)
            return 2

    payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
    snapshot = snapshot_from_dict(payload)
    logger.info("Rescoring snapshot %s", snapshot_path)
    _write_csv(snapshot, cfg, args, snapshot_path.name)
    return 0


def cmd_refresh(args: argparse.Namespace) -> int:
    """Fetch a fresh snapshot without writing a ranked CSV."""
    logger, cfg = _bootstrap(args)
    api_key = os.environ.get(cfg.search.api.api_key_env)
    if not api_key:
        logger.error(
            "Missing API key in environment variable %s",
            cfg.search.api.api_key_env,
        )
        return 2

    snapshot = BmwClient(cfg.search, api_key).fetch_snapshot()
    snapshot_path = _save_snapshot(snapshot, Path(args.data_dir))
    logger.info("Saved snapshot to %s", snapshot_path)
    return 0


def cmd_scrape_as24(args: argparse.Namespace) -> int:
    """Fetch AutoScout24, then write its CSV and the combined comparison CSV."""
    logger, _ = _bootstrap(args)
    config_dir = Path(args.config_dir)
    data_dir = Path(args.data_dir)
    snapshot_path = refresh_as24_snapshot(config_dir, data_dir)
    logger.info("Saved AutoScout24 snapshot to %s", snapshot_path)
    write_cross_site_outputs(
        config_dir,
        data_dir,
        Path(args.out_dir),
        snapshot_path,
        record_price_history=True,
    )
    return 0


def cmd_rescore_as24(args: argparse.Namespace) -> int:
    """Rescore the cached AutoScout24 snapshot and rewrite the comparisons."""
    logger, _ = _bootstrap(args)
    data_dir = Path(args.data_dir)
    snapshot_path = latest_snapshot(data_dir, "as24_snapshot")
    if snapshot_path is None:
        logger.error("No AutoScout24 snapshot files found in %s", data_dir)
        return 2
    logger.info("Rescoring AutoScout24 snapshot %s", snapshot_path)
    write_cross_site_outputs(
        Path(args.config_dir), data_dir, Path(args.out_dir), snapshot_path
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the argparse command line parser."""
    parser = argparse.ArgumentParser(
        prog="bmw-scout",
        description="Scrape and rank BMW used-car listings.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    handlers: tuple[tuple[str, Callable[[argparse.Namespace], int], str], ...] = (
        ("scrape", cmd_scrape, "Fetch, save and rank BMW listings."),
        ("rescore", cmd_rescore, "Re-rank a previously saved BMW snapshot."),
        ("refresh", cmd_refresh, "Fetch and save BMW listings only."),
        (
            "scrape-as24",
            cmd_scrape_as24,
            "Fetch AutoScout24 and write comparison CSVs.",
        ),
        (
            "rescore-as24",
            cmd_rescore_as24,
            "Rescore cached AutoScout24 data and write comparison CSVs.",
        ),
    )

    for name, handler, help_text in handlers:
        subparser = subparsers.add_parser(name, help=help_text)
        subparser.add_argument(
            "--config-dir",
            default="config",
            help="Directory containing search.yaml and scoring.yaml.",
        )
        subparser.add_argument(
            "--data-dir",
            default="data",
            help="Directory for snapshots and logs.",
        )
        subparser.add_argument(
            "--out-dir",
            default="out",
            help="Directory for ranked CSV output.",
        )
        if name == "rescore":
            subparser.add_argument(
                "--snapshot",
                default=None,
                help="Explicit snapshot JSON file to rescore.",
            )
        subparser.set_defaults(func=handler)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and dispatch to the selected command."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception:
        logging.getLogger("bmw_scout").exception("bmw-scout failed")
        return 1


def _bootstrap(args: argparse.Namespace) -> tuple[logging.Logger, AppConfig]:
    logger = configure_logging(Path(args.data_dir) / "logs")
    config_dir = Path(args.config_dir)
    cfg = load_config(
        config_dir / "search.yaml",
        config_dir / "scoring.yaml",
    )
    return logger, cfg


def _save_snapshot(snapshot: Snapshot, data_dir: Path) -> Path:
    stamp = snapshot.fetched_at.replace(":", "-").replace(".", "-")
    path = data_dir / f"raw_snapshot_{stamp}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(snapshot_to_dict(snapshot), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def _newest_snapshot(data_dir: Path) -> Path | None:
    candidates = list(data_dir.glob("raw_snapshot_*.json"))
    if not candidates:
        return None
    return max(candidates, key=lambda path: path.stat().st_mtime)


def _write_csv(
    snapshot: Snapshot,
    cfg: AppConfig,
    args: argparse.Namespace,
    snapshot_ref: str,
    record_price_history: bool = False,
) -> None:
    """Write one ranked CSV per configured output profile."""
    logger = logging.getLogger("bmw_scout")
    config_dir = Path(args.config_dir)
    out_dir = Path(args.out_dir)
    ranked_outputs: list[tuple[str, list[tuple[CarRow, ScoreResult]]]] = []

    for output in cfg.search.outputs:
        scoring = ScoringConfig.model_validate(
            load_yaml(config_dir / output.scoring_file)
        )
        rows = [
            flatten_vehicle(
                raw,
                scoring,
                snapshot_ref,
                snapshot.fetched_at,
                cfg.search.api.detail_page_base_url,
            )
            for raw in snapshot.vehicles
        ]
        scored = [(row, score_row(row, scoring)) for row in rows]
        ranked = rank_rows(scored)

        logger.info(
            "Output %s: evaluated %d vehicles, kept %d, dropped %d",
            output.name,
            len(scored),
            len(ranked),
            len(scored) - len(ranked),
        )
        write_ranked_with_history(
            ranked, out_dir, snapshot.fetched_at, output.csv_file
        )
        ranked_outputs.append((output.csv_file, ranked))

    if record_price_history and ranked_outputs:
        _, broadest = max(ranked_outputs, key=lambda item: len(item[1]))
        append_price_history(broadest, out_dir, snapshot.fetched_at)
        logger.info(
            "Appended %d price observations to %s",
            len(broadest),
            Path(args.out_dir) / "history" / "price_history.csv",
        )
