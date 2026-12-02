"""Derive high-value equipment flags from a BMW vehicle document."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .config import FeatureMatcher, ScoringConfig
from .util import get_path


@dataclass(frozen=True)
class FeatureResult:
    camera_360: bool
    rear_camera: bool
    wireless_carplay_androidauto: bool
    head_up_display: bool
    bmw_premium_selection: bool
    battery_warranty: bool
    matched_codes: dict[str, tuple[str, ...]]


def active_equipment_codes(
    vehicle: Mapping[str, Any],
    deletion_codes: tuple[str, ...],
    exclude_deleted_names: bool,
) -> dict[str, str]:
    """Return the active equipment mapping of code to display name."""
    equipments = get_path(
        vehicle, "vehicleSpecification.modelAndOption.equipments"
    )
    if equipments is None:
        equipments = vehicle.get("equipments")
    entries: list[tuple[str, Any]] = []

    if isinstance(equipments, Mapping):
        entries = [(str(code), info) for code, info in equipments.items()]
    elif isinstance(equipments, (list, tuple)):
        for item in equipments:
            if not isinstance(item, Mapping):
                continue
            code = item.get("code", item.get("id"))
            if code is None:
                continue
            entries.append((str(code), item))

    active: dict[str, str] = {}
    for code, info in entries:
        if code in deletion_codes:
            continue
        name = _equipment_name(info)
        if exclude_deleted_names and "entfall" in name.casefold():
            continue
        active[code] = name
    return active


def matcher_matches(
    matcher: FeatureMatcher,
    active_names: Mapping[str, str],
    vehicle: Mapping[str, Any],
) -> bool:
    """Return whether every constraint on a feature matcher holds."""
    has_constraint = False

    if matcher.codes:
        has_constraint = True
        if not all(code in active_names for code in matcher.codes):
            return False

    if matcher.name_contains is not None:
        has_constraint = True
        needle = matcher.name_contains.casefold()
        if matcher.codes:
            names = [
                active_names[code]
                for code in matcher.codes
                if code in active_names
            ]
        else:
            names = list(active_names.values())
        if not any(needle in name.casefold() for name in names):
            return False

    if matcher.field is not None:
        has_constraint = True
        if get_path(vehicle, matcher.field.path) != matcher.field.equals:
            return False

    return has_constraint


def evaluate_features(
    vehicle: Mapping[str, Any],
    scoring: ScoringConfig,
) -> FeatureResult:
    """Evaluate all configured feature rules against one vehicle."""
    active = active_equipment_codes(
        vehicle,
        scoring.deletion_codes,
        scoring.exclude_deleted_names,
    )

    matched: dict[str, bool] = {}
    matched_codes: dict[str, tuple[str, ...]] = {}
    for rule_name, rule in scoring.feature_rules.items():
        winner: FeatureMatcher | None = None
        for matcher in rule.any_of:
            if matcher_matches(matcher, active, vehicle):
                winner = matcher
                break
        matched[rule_name] = winner is not None
        matched_codes[rule_name] = tuple(winner.codes) if winner else ()

    return FeatureResult(
        camera_360=matched.get("camera_360", False),
        rear_camera=matched.get("rear_camera", False),
        wireless_carplay_androidauto=matched.get(
            "wireless_carplay_androidauto", False
        ),
        head_up_display=matched.get("head_up_display", False),
        bmw_premium_selection=matched.get(
            "bmw_premium_selection", False
        ),
        battery_warranty=matched.get("battery_warranty", False),
        matched_codes=matched_codes,
    )


def _equipment_name(info: Any) -> str:
    if isinstance(info, Mapping):
        direct_name = info.get("name")
        return _first_non_empty(
            get_path(info, "name.de_DE"),
            get_path(info, "name.default_DE"),
            get_path(info, "name.en_GB"),
            direct_name if isinstance(direct_name, str) else None,
        )
    return ""


def _first_non_empty(*values: Any) -> str:
    for value in values:
        if value is None:
            continue
        text = value if isinstance(value, str) else str(value)
        if text:
            return text
    return ""
