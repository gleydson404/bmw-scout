"""Tests for the pure helpers in :mod:`bmw_scout.bmw_client`."""

from __future__ import annotations

import copy
from typing import Any

from bmw_scout.bmw_client import (
    RawVehicle,
    Snapshot,
    build_detail_body,
    build_search_body,
    build_search_params,
    parse_search_hits,
    select_detail_vehicle,
    snapshot_from_dict,
    snapshot_to_dict,
)


def test_build_search_body_uses_filters(config) -> None:
    body = build_search_body(config.search.filters)

    context = body["searchContext"][0]
    assert context["model"]["marketingModelRange"]["value"] == ["3_G21"]
    assert context["usedCarData"]["usedCarProgram"]["value"] == ["BPS"]
    assert not any("installment" in key.lower() for key in body)


def test_build_detail_body_adds_vin_filter(config) -> None:
    body = build_detail_body(config.search.filters, "WBA41FY000FN71648")
    context = body["searchContext"][0]

    assert context["vin17s"] == {"value": ["WBA41FY000FN71648"]}
    assert context["model"]["marketingModelRange"]["value"] == ["3_G21"]
    assert context["usedCarData"]["usedCarProgram"]["value"] == ["BPS"]

    plain_context = build_search_body(config.search.filters)["searchContext"][0]
    assert "vin17s" not in plain_context


def test_build_search_params(config) -> None:
    params = build_search_params(config.search.api, 24)

    assert params["clientid"] == "66_STOCK_DLO"
    assert params["startIndex"] == "24"
    assert all(isinstance(value, str) for value in params.values())


def test_parse_search_hits_skips_non_vehicles() -> None:
    payload: dict[str, Any] = {
        "metadata": {"totalCount": 2},
        "hits": [
            {"vehicle": {"vssId": "a"}},
            {"other": 1},
        ],
    }

    total, vehicles = parse_search_hits(payload)

    assert total == 2
    assert vehicles == [{"vssId": "a"}]


def test_select_detail_vehicle_shapes() -> None:
    assert select_detail_vehicle({"vehicle": {"vssId": "x"}}) == {"vssId": "x"}
    assert select_detail_vehicle({"data": {"vssId": "x"}}) == {"vssId": "x"}
    assert select_detail_vehicle({"vssId": "x"}) == {"vssId": "x"}
    assert select_detail_vehicle({"hits": [{"vehicle": {"vssId": "x"}}]}) == {
        "vssId": "x"
    }
    assert select_detail_vehicle({}) is None


def test_snapshot_round_trip(raw_vehicle: RawVehicle) -> None:
    listing_without_detail = copy.deepcopy(raw_vehicle.listing)
    listing_without_detail["vssId"] = "vss-2"
    second = RawVehicle(
        vss_id="vss-2",
        vin17=None,
        listing=listing_without_detail,
        detail=None,
        detail_status="failed",
    )
    snapshot = Snapshot(
        fetched_at="2026-11-30T00:00:00Z",
        total_count=2,
        vehicles=(raw_vehicle, second),
    )

    payload = snapshot_to_dict(snapshot)
    restored = snapshot_from_dict(payload)

    assert restored.fetched_at == snapshot.fetched_at
    assert restored.total_count == snapshot.total_count
    assert isinstance(restored.vehicles, tuple)
    assert len(restored.vehicles) == 2

    first, second_restored = restored.vehicles
    assert first.vss_id == raw_vehicle.vss_id
    assert first.vin17 == raw_vehicle.vin17
    assert first.listing == raw_vehicle.listing
    assert first.detail == raw_vehicle.detail
    assert first.detail_status == raw_vehicle.detail_status

    assert second_restored.vss_id == second.vss_id
    assert second_restored.vin17 is None
    assert second_restored.listing == second.listing
    assert second_restored.detail is None
    assert second_restored.detail_status == second.detail_status
