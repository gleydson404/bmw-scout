"""Flatten AutoScout24 listing/detail documents into the shared CSV row schema."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from .bmw_client import RawVehicle
from .config import AutoScout24Config
from .extract import CSV_COLUMNS, CarRow
from .util import as_int, get_path


def equipment_labels(detail: Mapping[str, Any]) -> tuple[str, ...]:
    """Collect all equipment labels from an AutoScout24 detail document."""
    equipment = get_path(detail, "vehicle.equipment")
    labels: set[str] = set()
    if isinstance(equipment, Mapping):
        for items in equipment.values():
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, Mapping) and isinstance(item.get("id"), str):
                    labels.add(item["id"])
    return tuple(sorted(labels))


def _matches(labels: tuple[str, ...], wanted: tuple[str, ...]) -> bool:
    return any(label in labels for label in wanted)


def _model_name(listing: Mapping[str, Any], detail: Mapping[str, Any]) -> str:
    vehicle = detail.get("vehicle")
    vehicle = vehicle if isinstance(vehicle, Mapping) else {}
    parts = [
        get_path(vehicle, "make"),
        get_path(vehicle, "model"),
        get_path(vehicle, "motorTypeName"),
        get_path(vehicle, "variant"),
    ]
    title = " ".join(
        str(value or "")
        for value in (
            listing.get("title"),
            get_path(listing, "vehicle.subtitle"),
            get_path(listing, "url"),
        )
    ).casefold()
    model = " ".join(str(part) for part in parts if part)
    if "xdrive" in title:
        model += " XDRIVE"
    return model


def _registration_year(value: Any) -> int | None:
    text = str(value or "")
    match = re.match(r"(\d{4})", text)
    return int(match.group(1)) if match else None


def _damage_text(detail: Mapping[str, Any]) -> str:
    conditions = get_path(detail, "vehicle.damageConditions")
    if isinstance(conditions, list):
        texts = [
            str(item.get("formatted") or item.get("id") or "")
            for item in conditions
            if isinstance(item, Mapping)
        ]
        joined = " ".join(text for text in texts if text)
        if joined:
            return joined
    description = str(detail.get("description") or "")
    if re.search(r"unfall|vorschaden", description, re.IGNORECASE):
        return description
    return ""


def flatten_as24_vehicle(
    raw: RawVehicle,
    config: AutoScout24Config,
    snapshot_ref: str,
    scraped_at: str,
) -> CarRow:
    """Flatten one AutoScout24 vehicle into the shared CSV schema."""
    listing = raw.listing
    detail = raw.detail or {}
    row: CarRow = {column: None for column in CSV_COLUMNS}
    row.update(
        source=config.source,
        vss_id=raw.vss_id,
        detail_status=raw.detail_status,
        raw_snapshot_ref=snapshot_ref,
        scraped_at=scraped_at,
    )

    price = get_path(detail, "price.priceRaw")
    if price is None:
        price = get_path(listing, "price.priceRaw")
    row["price_eur"] = price

    path = str(listing.get("url") or "")
    if path.startswith("http://") or path.startswith("https://"):
        row["detail_url"] = path
    elif path:
        row["detail_url"] = config.detail_base_url.rstrip("/") + "/" + path.lstrip("/")

    row["model"] = _model_name(listing, detail)
    row["body_type"] = get_path(detail, "vehicle.variant")
    row["mileage_km"] = as_int(
        get_path(detail, "vehicle.mileageInKmRaw"),
        as_int(get_path(listing, "vehicle.mileageInKm"), 0),
    )
    row["first_registration"] = get_path(detail, "vehicle.firstRegistrationDate")
    row["registration_year"] = _registration_year(
        get_path(detail, "vehicle.firstRegistrationDateRaw")
    )
    row["previous_owners"] = get_path(detail, "vehicle.noOfPreviousOwners")
    row["dealer_zip"] = get_path(detail, "location.zip")
    row["dealer_town"] = get_path(detail, "location.city")
    row["seller_type"] = get_path(detail, "seller.type") or get_path(
        listing, "seller.type"
    )
    row["dealer_name"] = get_path(detail, "seller.companyName") or get_path(
        listing, "seller.companyName"
    )
    row["dealer_street"] = get_path(detail, "location.street")
    row["exterior_color"] = str(get_path(detail, "vehicle.bodyColorRaw") or "").upper()
    row["paint_type"] = get_path(detail, "vehicle.paintType")
    row["upholstery"] = get_path(detail, "vehicle.upholsteryColor")
    row["transmission"] = get_path(listing, "vehicle.transmission")
    row["fuel_type"] = get_path(listing, "vehicle.fuel")
    row["power_kw"] = get_path(detail, "vehicle.rawPowerInKw")
    row["power_ps"] = get_path(detail, "vehicle.rawPowerInHp")

    warranty = str(detail.get("warranty") or "")
    warranty_months = re.search(r"\d+", warranty)
    row["warranty_duration_months"] = (
        int(warranty_months.group(0)) if warranty_months else None
    )
    row["warranty_type"] = warranty or None

    damage = _damage_text(detail)
    row["has_damage"] = bool(damage)
    row["damage_description"] = damage or None

    labels = equipment_labels(detail)
    row["equipment_codes"] = ",".join(labels) or None
    row["equipment_names"] = " | ".join(labels) or None
    row["equipment_json"] = json.dumps(labels, ensure_ascii=False)

    for column, wanted in config.feature_labels.items():
        row[column] = _matches(labels, wanted)
    battery_labels = config.feature_labels.get("battery_warranty", ())
    row["battery_warranty"] = _matches(labels, battery_labels) or (
        "hochvoltspeicher" in warranty.casefold()
    )
    row["is_bps"] = False

    images = listing.get("images")
    row["image_url"] = images[0] if isinstance(images, list) and images else None
    return row
