"""Run history and append-only price history helpers."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .csv_writer import sanitize_csv_value, write_ranked_csv
from .extract import CarRow
from .score import ScoreResult

HISTORY_CSV_COLUMNS: tuple[str, ...] = (
    "observed_date",
    "observed_at",
    "source",
    "vss_id",
    "detail_url",
    "model",
    "body_type",
    "price_eur",
    "mileage_km",
    "registration_year",
    "exterior_color",
    "seller_type",
    "dealer_town",
    "dealer_zip",
    "has_camera_360",
    "has_wireless_carplay_androidauto",
    "has_head_up_display",
    "battery_warranty",
    "has_damage",
    "score",
    "rank",
    "score_breakdown",
)


@dataclass(frozen=True)
class HistoryLayout:
    """Paths for current outputs, this run's archive, and price history."""

    latest_dir: Path
    run_dir: Path
    price_history_path: Path


def parse_observation_time(timestamp: str) -> datetime:
    """Parse an ISO snapshot timestamp, falling back to the current UTC time."""
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return datetime.now(UTC).replace(microsecond=0)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def history_layout(out_dir: Path, observed_at: str) -> HistoryLayout:
    """Return latest, run-archive and price-history paths."""
    observed = parse_observation_time(observed_at)
    day = observed.strftime("%Y-%m-%d")
    stamp = observed.strftime("%Y-%m-%dT%H-%M-%SZ")
    return HistoryLayout(
        latest_dir=out_dir,
        run_dir=out_dir / "history" / day / stamp,
        price_history_path=out_dir / "history" / "price_history.csv",
    )


def write_ranked_with_history(
    ranked: Sequence[tuple[CarRow, ScoreResult]],
    out_dir: Path,
    observed_at: str,
    output_filename: str,
) -> None:
    """Write ranked output to the latest path and this run's archive."""
    layout = history_layout(out_dir, observed_at)
    write_ranked_csv(layout.latest_dir / output_filename, ranked)
    write_ranked_csv(layout.run_dir / output_filename, ranked)


def _iter_history_rows(
    ranked: Iterable[tuple[CarRow, ScoreResult]],
    observed_at: str,
) -> Iterable[dict[str, str]]:
    observed = parse_observation_time(observed_at)
    seen: set[tuple[str, str, str]] = set()
    for rank, (row, result) in enumerate(ranked, start=1):
        key = (
            str(row.get("source") or ""),
            str(row.get("vss_id") or ""),
            str(row.get("detail_url") or ""),
        )
        if key in seen:
            continue
        seen.add(key)
        yield {
            "observed_date": observed.strftime("%Y-%m-%d"),
            "observed_at": observed.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": sanitize_csv_value(row.get("source")),
            "vss_id": sanitize_csv_value(row.get("vss_id")),
            "detail_url": sanitize_csv_value(row.get("detail_url")),
            "model": sanitize_csv_value(row.get("model")),
            "body_type": sanitize_csv_value(row.get("body_type")),
            "price_eur": sanitize_csv_value(row.get("price_eur")),
            "mileage_km": sanitize_csv_value(row.get("mileage_km")),
            "registration_year": sanitize_csv_value(row.get("registration_year")),
            "exterior_color": sanitize_csv_value(row.get("exterior_color")),
            "seller_type": sanitize_csv_value(row.get("seller_type")),
            "dealer_town": sanitize_csv_value(row.get("dealer_town")),
            "dealer_zip": sanitize_csv_value(row.get("dealer_zip")),
            "has_camera_360": sanitize_csv_value(row.get("has_camera_360")),
            "has_wireless_carplay_androidauto": sanitize_csv_value(
                row.get("has_wireless_carplay_androidauto")
            ),
            "has_head_up_display": sanitize_csv_value(
                row.get("has_head_up_display")
            ),
            "battery_warranty": sanitize_csv_value(row.get("battery_warranty")),
            "has_damage": sanitize_csv_value(row.get("has_damage")),
            "score": sanitize_csv_value(result.score),
            "rank": str(rank),
            "score_breakdown": sanitize_csv_value(result.breakdown),
        }


def append_price_history(
    ranked: Sequence[tuple[CarRow, ScoreResult]],
    out_dir: Path,
    observed_at: str,
) -> None:
    """Append ranked rows into the growing price-history CSV."""
    layout = history_layout(out_dir, observed_at)
    layout.price_history_path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not layout.price_history_path.exists()
    encoding = "utf-8-sig" if new_file else "utf-8"
    with layout.price_history_path.open(
        "a", encoding=encoding, newline=""
    ) as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_MINIMAL)
        if new_file:
            writer.writerow(HISTORY_CSV_COLUMNS)
        for values in _iter_history_rows(ranked, observed_at):
            writer.writerow([values[column] for column in HISTORY_CSV_COLUMNS])
