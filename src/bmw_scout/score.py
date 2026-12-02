"""Hard filtering and weighted scoring for flattened vehicle rows."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .config import DerivedFeatureRule, ScoringConfig
from .extract import CarRow
from .util import as_float

REQUIRED_FEATURE_COLUMNS: dict[str, str] = {
    "camera_360": "has_camera_360",
    "wireless_carplay_androidauto": "has_wireless_carplay_androidauto",
    "head_up_display": "has_head_up_display",
    "bmw_premium_selection": "is_bps",
}


@dataclass(frozen=True)
class ScoreResult:
    score: float
    passed: bool
    reasons: tuple[str, ...]
    breakdown: str


def _with_derived_features(
    row: CarRow,
    rules: Mapping[str, DerivedFeatureRule],
) -> CarRow:
    """Add config-defined boolean features without mutating the input row."""
    values = dict(row)
    for name, rule in rules.items():
        values[name] = any(
            all(_truthy(values.get(column)) for column in alternative.columns)
            for alternative in rule.any_of
        )
    return values


def score_row(row: CarRow, scoring: ScoringConfig) -> ScoreResult:
    """Apply hard filters and compute the weighted score for one row."""
    reasons: list[str] = []

    color = str(row.get("exterior_color", "")).upper()
    excluded_colors = {
        value.upper()
        for value in scoring.hard_filters.exclude_exterior_color_clusters
    }
    if color and color in excluded_colors:
        reasons.append(f"excluded_color:{color}")

    max_price = scoring.hard_filters.max_price_eur
    price = as_float(row.get("price_eur"))
    if max_price is not None and price > max_price:
        reasons.append(f"exceeded_price:{price:g}")

    seller_type = scoring.hard_filters.require_seller_type
    row_seller_type = str(row.get("seller_type", ""))
    if seller_type and row_seller_type.casefold() != seller_type.casefold():
        reasons.append(f"excluded_seller:{row_seller_type}")

    model = str(row.get("model", "")).casefold()
    for token in scoring.hard_filters.require_model_contains:
        if token.casefold() not in model:
            reasons.append(f"missing_model:{token}")
    for token in scoring.hard_filters.exclude_model_contains:
        if token.casefold() in model:
            reasons.append(f"excluded_model:{token}")

    for feature_key in scoring.hard_filters.require_features:
        column = REQUIRED_FEATURE_COLUMNS.get(feature_key)
        if column is None:
            continue
        if not _truthy(row.get(column)):
            reasons.append(f"missing_feature:{feature_key}")

    scoring_values = _with_derived_features(row, scoring.derived_features)
    components: dict[str, float] = {}
    for name, spec in scoring.weights.items():
        if not isinstance(spec, Mapping):
            continue
        component: float | None = None
        if "direction" in spec:
            value = as_float(scoring_values.get(name))
            baseline = as_float(spec.get("baseline"))
            points_per = as_float(spec.get("points_per"), 1.0) or 1.0
            points = as_float(spec.get("points"))
            component = points * ((value - baseline) / points_per)
        elif "present_points" in spec or "absent_points" in spec:
            key = (
                "present_points"
                if _truthy(scoring_values.get(name))
                else "absent_points"
            )
            component = as_float(spec.get(key))
        elif "true_points" in spec or "false_points" in spec:
            key = (
                "true_points"
                if _truthy(scoring_values.get(name))
                else "false_points"
            )
            component = as_float(spec.get(key))
        if component is not None:
            components[name] = round(component, 3)

    score = round(sum(components.values()), 3)
    breakdown = json.dumps(components, ensure_ascii=False, sort_keys=True)
    return ScoreResult(
        score=score,
        passed=not reasons,
        reasons=tuple(reasons),
        breakdown=breakdown,
    )


def rank_rows(
    scored: Sequence[tuple[CarRow, ScoreResult]],
) -> list[tuple[CarRow, ScoreResult]]:
    """Keep passing rows and sort by score, price, mileage and vehicle id."""
    kept = [(row, result) for row, result in scored if result.passed]
    kept.sort(
        key=lambda item: (
            -item[1].score,
            as_float(item[0].get("price_eur")),
            as_float(item[0].get("mileage_km")),
            str(item[0].get("vss_id", "")),
        )
    )
    return kept


def _truthy(value: Any) -> bool:
    if value is True:
        return True
    if isinstance(value, str):
        return value.lower() in {"true", "yes", "1"}
    return False
