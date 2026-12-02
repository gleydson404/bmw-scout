"""BMW vehicle-selection search and detail client."""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from .config import ApiConfig, FiltersConfig, SearchConfig
from .util import as_int, get_path


@dataclass(frozen=True)
class RawVehicle:
    """A listing plus its optional detail document from the BMW service."""

    vss_id: str
    vin17: str | None
    listing: dict[str, Any]
    detail: dict[str, Any] | None
    detail_status: str


@dataclass(frozen=True)
class Snapshot:
    """A complete search result captured at a single point in time."""

    fetched_at: str
    total_count: int
    vehicles: tuple[RawVehicle, ...]


def build_search_params(api: ApiConfig, start_index: int) -> dict[str, str]:
    """Build the query string parameters for one search page request."""
    return {
        "country": api.country,
        "category": api.category,
        "clientid": api.client_id,
        "language": api.language,
        "hash": api.hash,
        "maxResults": str(api.max_results),
        "startIndex": str(start_index),
    }


def build_search_body(filters: FiltersConfig) -> dict[str, Any]:
    """Build the JSON body describing the configured search filters."""
    return {
        "searchContext": [
            {
                "model": {
                    "marketingModelRange": {
                        "value": list(filters.marketing_model_range)
                    }
                },
                "degreeOfElectrificationBasedFuelType": {
                    "value": list(filters.engine_type)
                },
                "price": [
                    {
                        "maxValue": {
                            "amount": filters.price_max_eur,
                            "currency": "EUR",
                        }
                    }
                ],
                "transmission": {"value": list(filters.transmission)},
                "usedCarData": {
                    "mileageRanges": [
                        {
                            "minValue": filters.mileage_min_km,
                            "maxValue": filters.mileage_max_km,
                        }
                    ],
                    "usedCarProgram": {
                        "value": list(filters.used_cars_program)
                    },
                },
                "usageStateOnline": {
                    "value": list(filters.usage_state_online)
                },
            }
        ]
    }


def build_detail_body(
    filters: FiltersConfig,
    vin17: str,
) -> dict[str, Any]:
    """Build a fresh search body narrowed to a single VIN.

    The vehicle-search endpoint accepts a ``vin17s`` value filter inside
    ``searchContext``, which lets us fetch one car's full document by VIN.
    """
    body = build_search_body(filters)
    body["searchContext"][0]["vin17s"] = {"value": [vin17]}
    return body


def parse_search_hits(
    payload: Mapping[str, Any],
) -> tuple[int, list[dict[str, Any]]]:
    """Extract the total count and the vehicle documents from a search page."""
    total_count = as_int(get_path(payload, "metadata.totalCount", 0), 0)
    hits = payload.get("hits")
    if not isinstance(hits, (list, tuple)):
        return total_count, []

    vehicles: list[dict[str, Any]] = []
    for hit in hits:
        if not isinstance(hit, Mapping):
            continue
        vehicle = hit.get("vehicle")
        if isinstance(vehicle, dict):
            vehicles.append(vehicle)
    return total_count, vehicles


def select_detail_vehicle(payload: Mapping[str, Any]) -> dict[str, Any] | None:
    """Pick the vehicle document out of a per-car search or detail response."""
    vehicle = payload.get("vehicle")
    if isinstance(vehicle, dict):
        return vehicle
    data = payload.get("data")
    if isinstance(data, dict):
        return data
    hits = payload.get("hits")
    if isinstance(hits, (list, tuple)):
        for hit in hits:
            if not isinstance(hit, Mapping):
                continue
            hit_vehicle = hit.get("vehicle")
            if isinstance(hit_vehicle, dict):
                return hit_vehicle
    if "vssId" in payload:
        return dict(payload)
    return None


def snapshot_to_dict(snapshot: Snapshot) -> dict[str, Any]:
    """Serialize a snapshot into a JSON-friendly mapping."""
    return {
        "fetched_at": snapshot.fetched_at,
        "total_count": snapshot.total_count,
        "vehicles": [
            {
                "vss_id": vehicle.vss_id,
                "vin17": vehicle.vin17,
                "listing": vehicle.listing,
                "detail": vehicle.detail,
                "detail_status": vehicle.detail_status,
            }
            for vehicle in snapshot.vehicles
        ],
    }


def snapshot_from_dict(payload: Mapping[str, Any]) -> Snapshot:
    """Rebuild a snapshot from a previously serialized mapping."""
    raw_vehicles = payload.get("vehicles")
    vehicles: list[RawVehicle] = []
    if isinstance(raw_vehicles, (list, tuple)):
        for item in raw_vehicles:
            if not isinstance(item, Mapping):
                continue
            listing = item.get("listing")
            detail = item.get("detail")
            vin17 = item.get("vin17")
            vehicles.append(
                RawVehicle(
                    vss_id=_as_text(item.get("vss_id")),
                    vin17=vin17 if isinstance(vin17, str) and vin17 else None,
                    listing=dict(listing) if isinstance(listing, Mapping) else {},
                    detail=dict(detail) if isinstance(detail, Mapping) else None,
                    detail_status=_as_text(item.get("detail_status")),
                )
            )
    return Snapshot(
        fetched_at=_as_text(payload.get("fetched_at")),
        total_count=as_int(payload.get("total_count"), 0),
        vehicles=tuple(vehicles),
    )


class BmwClient:
    """HTTP client for the BMW vehicle-selection search and detail endpoints."""

    def __init__(self, config: SearchConfig, api_key: str) -> None:
        self.config = config
        self.api_key = api_key
        self._client: httpx.Client | None = None

    def _headers(self) -> dict[str, str]:
        return {
            "X-Api-Key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _post_json(
        self,
        url: str,
        params: Mapping[str, str],
        body: Mapping[str, Any],
    ) -> dict[str, Any]:
        client = self._client
        if client is None:
            raise RuntimeError("HTTP client is not initialized")

        attempts = max(1, self.config.api.max_retries)
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                response = client.post(
                    url,
                    params=dict(params),
                    json=dict(body),
                    headers=self._headers(),
                )
                response.raise_for_status()
                payload = response.json()
                return payload if isinstance(payload, dict) else {}
            except Exception as exc:  # retried below; re-raised when exhausted
                last_error = exc
                if attempt < attempts - 1:
                    time.sleep(2 ** attempt)

        if last_error is not None:
            raise last_error
        raise RuntimeError(f"Request to {url} failed")

    def fetch_snapshot(self) -> Snapshot:
        """Fetch every search page plus a per-car document for each listing."""
        api = self.config.api
        base_url = api.vehicle_selection_base_url.rstrip("/")
        search_url = base_url + api.search_path
        max_results = api.max_results if api.max_results > 0 else 1
        body = build_search_body(self.config.filters)

        listings: list[dict[str, Any]] = []
        total_count = 0

        with httpx.Client(timeout=api.request_timeout_seconds) as client:
            self._client = client
            try:
                start_index = 0
                while True:
                    params = build_search_params(api, start_index)
                    params["maxResults"] = str(max_results)
                    payload = self._post_json(search_url, params, body)
                    total_count, page = parse_search_hits(payload)
                    listings.extend(page)

                    if len(page) < max_results:
                        break
                    start_index += max_results
                    if len(listings) >= total_count:
                        break

                raw_vehicles: list[RawVehicle] = []
                for listing in listings:
                    vss_id_value = listing.get("vssId")
                    if vss_id_value is None:
                        continue
                    vss_id = str(vss_id_value)
                    if not vss_id:
                        continue

                    vin17_value = get_path(
                        listing, "ordering.productionData.vin17"
                    )
                    vin17 = (
                        vin17_value
                        if isinstance(vin17_value, str) and vin17_value
                        else None
                    )
                    raw_vehicles.append(
                        RawVehicle(
                            vss_id=vss_id,
                            vin17=vin17,
                            listing=listing,
                            detail=None,
                            detail_status="pending",
                        )
                    )

                detail_indices = [
                    index
                    for index, vehicle in enumerate(raw_vehicles)
                    if vehicle.vin17
                ]
                last_detail_index = (
                    detail_indices[-1] if detail_indices else -1
                )

                vehicles: list[RawVehicle] = []
                for index, raw in enumerate(raw_vehicles):
                    detail: dict[str, Any] | None = None
                    status = "no_vin"

                    if raw.vin17:
                        detail_params = build_search_params(api, 0)
                        detail_body = build_detail_body(
                            self.config.filters, raw.vin17
                        )
                        try:
                            detail_payload = self._post_json(
                                search_url,
                                detail_params,
                                detail_body,
                            )
                            detail_vehicle = select_detail_vehicle(detail_payload)
                            if detail_vehicle is None:
                                detail = None
                                status = "detail_failed:empty_response"
                            else:
                                detail = detail_vehicle
                                status = "ok"
                        except Exception as exc:
                            detail = None
                            status = f"detail_failed:{_short_error(exc)}"

                    vehicles.append(
                        RawVehicle(
                            vss_id=raw.vss_id,
                            vin17=raw.vin17,
                            listing=raw.listing,
                            detail=detail,
                            detail_status=status,
                        )
                    )

                    if status == "ok" and index != last_detail_index:
                        time.sleep(api.throttle_seconds)
            finally:
                self._client = None

        fetched_at = (
            datetime.now(UTC)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )
        return Snapshot(
            fetched_at=fetched_at,
            total_count=total_count,
            vehicles=tuple(vehicles),
        )


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else str(value)


def _short_error(exc: BaseException) -> str:
    message = f"{type(exc).__name__}: {exc}".strip()
    return message[:120]
