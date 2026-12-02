"""Tests for flattening raw BMW vehicles into CSV rows."""

from __future__ import annotations

import json

from bmw_scout.extract import CSV_COLUMNS, flatten_vehicle


def test_row_columns_match_schema(row) -> None:
    assert set(row.keys()) == set(CSV_COLUMNS)


def test_price_and_list_price(row) -> None:
    assert row["price_eur"] == 29990.0
    assert row["list_price_eur"] == 56719.99


def test_offer_price_takes_precedence_over_list_price(
    raw_vehicle, config
) -> None:
    raw_vehicle.listing["offering"] = {
        "offerPrices": {
            "11111": {"offerGrossPrice": 28990},
            "22222": {"offerGrossPrice": 27990},
        }
    }
    priced = flatten_vehicle(
        raw_vehicle,
        config.scoring,
        "snapshot.json",
        "2026-11-30T00:00:00Z",
        config.search.api.detail_page_base_url,
    )

    assert priced["price_eur"] == 27990.0
    assert priced["list_price_eur"] == 56719.99


def test_core_numbers(row) -> None:
    assert row["mileage_km"] == 42000
    assert row["registration_year"] == 2022
    assert row["previous_owners"] == 1


def test_descriptive_fields(row) -> None:
    assert row["model"] == "330e Touring"
    assert row["dealer_town"] == "Dortmund"
    assert row["exterior_color"] == "GREY"


def test_detail_url(row, config) -> None:
    assert row["detail_url"] == (
        f"{config.search.api.detail_page_base_url}/vss-1/02832"
    )


def test_feature_columns(row) -> None:
    assert row["has_camera_360"] is True
    assert row["is_bps"] is True
    assert row["battery_warranty"] is True


def test_equipment_serialisation(row) -> None:
    codes = set(row["equipment_codes"].split(","))
    assert {
        "S05DN",
        "S06NW",
        "S06NS",
        "S0610",
        "S8995",
        "SSON2",
    } <= codes

    equipment = json.loads(row["equipment_json"])
    assert equipment["S05DN"] == "Parking Assistant Plus"
