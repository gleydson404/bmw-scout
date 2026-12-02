"""Tests for AutoScout24 parsing, flattening and scoring integration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bmw_scout.as24_client import (
    AutoScout24Client,
    build_search_params,
    dedupe_listings,
    listing_is_eligible,
    parse_detail_page,
    parse_search_page,
)
from bmw_scout.as24_extract import equipment_labels, flatten_as24_vehicle
from bmw_scout.bmw_client import RawVehicle
from bmw_scout.config import load_as24_config, load_config
from bmw_scout.score import score_row


def _html(page_props: dict[str, Any]) -> str:
    payload = json.dumps({"props": {"pageProps": page_props}}, ensure_ascii=False)
    return (
        '<html><script id="__NEXT_DATA__" type="application/json">'
        + payload
        + "</script></html>"
    )


def _detail() -> dict[str, Any]:
    return {
        "price": {"priceRaw": 31000},
        "vehicle": {
            "make": "BMW",
            "model": "3er",
            "motorTypeName": "330e",
            "variant": "Touring",
            "mileageInKmRaw": 40000,
            "firstRegistrationDate": "06/2022",
            "firstRegistrationDateRaw": "2022-06-01",
            "bodyColorRaw": "Blue",
            "rawPowerInKw": 135,
            "rawPowerInHp": 184,
            "noOfPreviousOwners": 2,
            "damageConditions": [],
            "equipment": {
                "comfortAndConvenience": [
                    {"id": "360° Kamera"},
                    {"id": "Head-up display"},
                ],
                "entertainmentAndMedia": [
                    {"id": "Induktionsladen für Smartphones"},
                    {"id": "Apple CarPlay"},
                ],
            },
        },
        "seller": {"companyName": "Test GmbH", "type": "Dealer"},
        "location": {"city": "Hamburg", "zip": "20095"},
        "warranty": "24 Monate",
        "description": "",
    }


def _raw() -> RawVehicle:
    return RawVehicle(
        vss_id="as24-1",
        vin17=None,
        listing={
            "id": "as24-1",
            "url": "/angebote/test",
            "title": "BMW 330e Touring",
            "price": {"priceRaw": 31000},
            "seller": {"type": "Dealer", "companyName": "Test GmbH"},
            "images": ["https://example.com/car.jpg"],
            "vehicle": {
                "transmission": "Automatik",
                "fuel": "Elektro/Benzin",
                "mileageInKm": "40.000 km",
            },
        },
        detail=_detail(),
        detail_status="ok",
    )


def test_parse_search_page_extracts_listings() -> None:
    html = _html({"listings": [{"id": "x"}, {"id": "y"}], "numberOfResults": 42})

    listings, total = parse_search_page(html)

    assert [item["id"] for item in listings] == ["x", "y"]
    assert total == 42


def test_parse_detail_page_extracts_listing_details() -> None:
    detail = _detail()

    parsed = parse_detail_page(_html({"listingDetails": detail}))

    assert parsed["price"]["priceRaw"] == 31000


def test_build_search_params_includes_page(project_root: Path) -> None:
    config = load_as24_config(project_root / "config" / "autoscout24.yaml")

    params = build_search_params(config, 3)

    assert params["atype"] == "C"
    assert params["page"] == "3"


def test_dedupe_listings_keeps_first_seen_listing() -> None:
    listings = [
        {"id": "a", "price": {"priceRaw": 1}},
        {"id": "b", "price": {"priceRaw": 2}},
        {"id": "a", "price": {"priceRaw": 3}},
    ]

    deduped = dedupe_listings(listings)

    assert [item["id"] for item in deduped] == ["a", "b"]
    assert deduped[0]["price"]["priceRaw"] == 1


def test_listing_is_eligible_filters_private_sellers_and_high_prices(
    project_root: Path,
) -> None:
    config = load_as24_config(project_root / "config" / "autoscout24.yaml")
    dealer = {"seller": {"type": "Dealer"}, "price": {"priceRaw": 33000}}
    private = {"seller": {"type": "PrivateSeller"}, "price": {"priceRaw": 20000}}
    too_expensive = {"seller": {"type": "Dealer"}, "price": {"priceRaw": 33001}}

    assert listing_is_eligible(config, dealer) is True
    assert listing_is_eligible(config, private) is False
    assert listing_is_eligible(config, too_expensive) is False


def test_client_does_not_need_api_key(project_root: Path) -> None:
    config = load_as24_config(project_root / "config" / "autoscout24.yaml")

    with AutoScout24Client(config) as client:
        assert client.config.source == "autoscout24"


def test_flatten_as24_sets_common_fields(project_root: Path) -> None:
    config = load_as24_config(project_root / "config" / "autoscout24.yaml")

    row = flatten_as24_vehicle(
        _raw(), config, "as24.json", "2026-11-30T00:00:00Z"
    )

    assert row["source"] == "autoscout24"
    assert row["vss_id"] == "as24-1"
    assert row["price_eur"] == 31000
    assert row["mileage_km"] == 40000
    assert row["registration_year"] == 2022
    assert row["seller_type"] == "Dealer"
    assert row["dealer_name"] == "Test GmbH"
    assert row["detail_url"].endswith("/angebote/test")
    assert "330e" in row["model"].casefold()


def test_flatten_as24_detects_all_three_features(project_root: Path) -> None:
    config = load_as24_config(project_root / "config" / "autoscout24.yaml")

    row = flatten_as24_vehicle(
        _raw(), config, "as24.json", "2026-11-30T00:00:00Z"
    )

    assert "360° Kamera" in equipment_labels(_raw().detail or {})
    assert row["has_camera_360"] is True
    assert row["has_wireless_carplay_androidauto"] is True
    assert row["has_head_up_display"] is True


def test_rear_camera_label_is_not_counted_as_360(project_root: Path) -> None:
    config = load_as24_config(project_root / "config" / "autoscout24.yaml")
    raw = _raw()
    raw.detail["vehicle"]["equipment"] = {
        "comfortAndConvenience": [{"id": "Einparkhilfe Rückfahrkamera"}]
    }

    row = flatten_as24_vehicle(raw, config, "as24.json", "2026-11-30T00:00:00Z")

    assert row["has_rear_camera"] is True
    assert row["has_camera_360"] is False


def test_plain_carplay_does_not_count_as_wireless_charging(
    project_root: Path,
) -> None:
    config = load_as24_config(project_root / "config" / "autoscout24.yaml")
    raw = _raw()
    raw.detail["vehicle"]["equipment"] = {
        "entertainmentAndMedia": [
            {"id": "Apple CarPlay"},
            {"id": "Android Auto"},
        ]
    }

    row = flatten_as24_vehicle(
        raw, config, "as24.json", "2026-11-30T00:00:00Z"
    )

    assert row["has_wireless_carplay_androidauto"] is False


def test_as24_row_passes_shared_scoring(project_root: Path) -> None:
    config = load_config(
        project_root / "config" / "search.yaml",
        project_root / "config" / "scoring_autoscout24.yaml",
    )
    as24_config = load_as24_config(project_root / "config" / "autoscout24.yaml")
    row = flatten_as24_vehicle(
        _raw(), as24_config, "as24.json", "2026-11-30T00:00:00Z"
    )

    result = score_row(row, config.scoring)

    assert result.passed is True
    assert result.score > 0


def test_xdrive_title_is_excluded(project_root: Path) -> None:
    config = load_config(
        project_root / "config" / "search.yaml",
        project_root / "config" / "scoring_autoscout24.yaml",
    )
    as24_config = load_as24_config(project_root / "config" / "autoscout24.yaml")
    raw = _raw()
    raw.listing["title"] = "BMW 330e xDrive Touring"
    row = flatten_as24_vehicle(
        raw, as24_config, "as24.json", "2026-11-30T00:00:00Z"
    )

    result = score_row(row, config.scoring)

    assert result.passed is False
    assert any(reason.startswith("excluded_model") for reason in result.reasons)


def test_320_model_is_excluded(project_root: Path) -> None:
    config = load_config(
        project_root / "config" / "search.yaml",
        project_root / "config" / "scoring_autoscout24.yaml",
    )
    as24_config = load_as24_config(project_root / "config" / "autoscout24.yaml")
    raw = _raw()
    raw.detail["vehicle"]["model"] = "320"
    row = flatten_as24_vehicle(
        raw, as24_config, "as24.json", "2026-11-30T00:00:00Z"
    )

    result = score_row(row, config.scoring)

    assert result.passed is False
    assert any(reason.startswith("excluded_model") for reason in result.reasons)


def test_equipment_labels_ignores_non_mapping_entries() -> None:
    detail = {"vehicle": {"equipment": {"extras": ["bad", {"id": "Panorama"}]}}}

    assert equipment_labels(detail) == ("Panorama",)
