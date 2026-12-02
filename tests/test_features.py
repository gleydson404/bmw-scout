"""Tests for equipment feature detection."""

from __future__ import annotations

import copy
from typing import Any

from bmw_scout.features import active_equipment_codes, evaluate_features


def test_all_features_present_for_fixture(vehicle: dict[str, Any], config) -> None:
    result = evaluate_features(vehicle, config.scoring)

    assert result.camera_360 is True
    assert result.rear_camera is True
    assert result.wireless_carplay_androidauto is True
    assert result.head_up_display is True
    assert result.bmw_premium_selection is True
    assert result.battery_warranty is True


def test_active_equipment_codes_excludes_deleted_codes(
    vehicle: dict[str, Any], config
) -> None:
    codes = active_equipment_codes(
        vehicle,
        config.scoring.deletion_codes,
        True,
    )

    assert "S032X" not in codes
    assert "S05DN" in codes


def test_parking_assistant_is_rear_camera_not_360(
    vehicle: dict[str, Any], config
) -> None:
    parking_assistant = copy.deepcopy(vehicle)
    parking_assistant_equipments = parking_assistant["vehicleSpecification"][
        "modelAndOption"
    ]["equipments"]
    del parking_assistant_equipments["S05DN"]

    result = evaluate_features(parking_assistant, config.scoring)

    assert result.rear_camera is True
    assert result.camera_360 is False

    plus = copy.deepcopy(vehicle)
    plus_equipments = plus["vehicleSpecification"]["modelAndOption"][
        "equipments"
    ]
    del plus_equipments["S05DM"]

    result = evaluate_features(plus, config.scoring)

    assert result.camera_360 is True
    assert result.rear_camera is False


def test_wireless_accepts_either_code(
    vehicle: dict[str, Any], config
) -> None:
    equipments_path = ("vehicleSpecification", "modelAndOption", "equipments")
    without_smartphone = copy.deepcopy(vehicle)
    equipments = without_smartphone
    for part in equipments_path:
        equipments = equipments[part]
    del equipments["S06NS"]

    result = evaluate_features(without_smartphone, config.scoring)
    assert result.wireless_carplay_androidauto is True

    without_either = copy.deepcopy(vehicle)
    equipments = without_either
    for part in equipments_path:
        equipments = equipments[part]
    del equipments["S06NW"]
    del equipments["S06NS"]

    result = evaluate_features(without_either, config.scoring)
    assert result.wireless_carplay_androidauto is False


def test_bps_can_match_programme_field(
    vehicle: dict[str, Any], config
) -> None:
    mutated = copy.deepcopy(vehicle)
    del mutated["vehicleSpecification"]["modelAndOption"]["equipments"]["S8995"]
    mutated["vehicleLifeCycle"]["usedCarProgram"] = "Something Else"

    without_code = evaluate_features(mutated, config.scoring)
    assert without_code.bmw_premium_selection is False

    mutated["vehicleLifeCycle"]["usedCarProgram"] = "BMW Premium Selection"
    with_field = evaluate_features(mutated, config.scoring)
    assert with_field.bmw_premium_selection is True


def test_battery_warranty_requires_name_match(
    vehicle: dict[str, Any], config
) -> None:
    mutated = copy.deepcopy(vehicle)
    equipments = mutated["vehicleSpecification"]["modelAndOption"]["equipments"]
    equipments["SSON2"]["name"]["de_DE"] = "LED Scheinwerfer"

    result = evaluate_features(mutated, config.scoring)

    assert result.battery_warranty is False
