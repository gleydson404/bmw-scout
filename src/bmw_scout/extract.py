"""Flatten BMW listing and detail documents into flat CSV rows."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from .bmw_client import RawVehicle
from .config import ScoringConfig
from .features import active_equipment_codes, evaluate_features
from .util import as_float, as_int, first_non_none, get_path

CarRow = dict[str, Any]

CSV_COLUMNS: tuple[str, ...] = (
    "rank",
    "score",
    "score_breakdown",
    "price_eur",
    "list_price_eur",
    "vss_id",
    "detail_url",
    "model",
    "model_code",
    "model_range",
    "body_type",
    "mileage_km",
    "first_registration",
    "registration_year",
    "production_date",
    "previous_owners",
    "dealer_zip",
    "dealer_town",
    "dealer_name",
    "dealer_street",
    "dealer_state",
    "exterior_color",
    "exterior_color_hex",
    "paint_type",
    "upholstery",
    "transmission",
    "drive_type",
    "fuel_type",
    "power_kw",
    "power_ps",
    "combined_power_kw",
    "combined_power_ps",
    "battery_capacity_ah",
    "battery_warranty",
    "electric_range_wltp_km",
    "electric_range_nedc_km",
    "electric_consumption_kwh_100km",
    "wltp_co2_g_km",
    "co2_class",
    "efficiency_class",
    "vin17",
    "stock_number",
    "usage_state",
    "sales_process",
    "warranty_duration_months",
    "warranty_type",
    "involved_in_accident",
    "has_damage",
    "damage_description",
    "damage_costs_eur",
    "has_camera_360",
    "has_rear_camera",
    "has_wireless_carplay_androidauto",
    "has_head_up_display",
    "is_bps",
    "used_car_program",
    "equipment_codes",
    "equipment_names",
    "equipment_json",
    "image_url",
    "first_tire_size",
    "rear_tire_size",
    "entry_channel",
    "vehicle_status",
    "source",
    "seller_type",
    "detail_status",
    "raw_snapshot_ref",
    "scraped_at",
)

_MODEL = "vehicleSpecification.modelAndOption.model"
_OPTION = "vehicleSpecification.modelAndOption"
_TECHNICAL = "technicalData"
_TECHNICAL_NESTED = "vehicleSpecification.technicalAndEmission.technicalData"
_EMISSION = "emissionData"
_EMISSION_NESTED = "vehicleSpecification.technicalAndEmission.emissionData"


def build_detail_url(base_url: str, vss_id: str, bu_no: str | None) -> str:
    """Build a public detail-page URL for a vehicle."""
    url = base_url.rstrip("/") + "/" + vss_id
    if bu_no:
        url += "/" + bu_no
    return url


def flatten_vehicle(
    raw: RawVehicle,
    scoring: ScoringConfig,
    snapshot_ref: str,
    scraped_at: str,
    detail_page_base_url: str = "",
) -> CarRow:
    """Flatten one raw vehicle into a fully populated CSV row."""
    vehicle: Mapping[str, Any] = raw.detail or raw.listing
    row: CarRow = {column: "" for column in CSV_COLUMNS}

    bu_no = _bu_no(vehicle)
    features = evaluate_features(vehicle, scoring)
    equipment = active_equipment_codes(
        vehicle,
        scoring.deletion_codes,
        scoring.exclude_deleted_names,
    )

    row["source"] = "bmw"
    row["price_eur"] = as_float(_price_eur(vehicle))
    row["list_price_eur"] = _amount(
        first_non_none(
            get_path(vehicle, "price.grossListPrice"),
            get_path(vehicle, "price.vehicleGrossListPrice"),
        )
    )
    row["vss_id"] = raw.vss_id
    row["detail_url"] = build_detail_url(
        detail_page_base_url, raw.vss_id, bu_no
    )

    row["model"] = _first_text(
        get_path(vehicle, f"{_MODEL}.modelDescription.de_DE"),
        get_path(vehicle, f"{_MODEL}.modelDescription.default_DE"),
        get_path(vehicle, f"{_MODEL}.modelName"),
        get_path(vehicle, "modelDescription.de_DE"),
        get_path(vehicle, "modelName"),
    )
    row["model_code"] = _first_text(
        get_path(vehicle, f"{_MODEL}.agModelCode"),
        get_path(vehicle, f"{_MODEL}.vgModelCode"),
    )
    row["model_range"] = _first_text(
        get_path(vehicle, "marketingModelRange"),
        get_path(vehicle, f"{_OPTION}.marketingModelRange"),
    )
    row["body_type"] = _first_text(
        get_path(vehicle, "bodyTypeDescription.de_DE"),
        get_path(vehicle, "bodyType"),
        get_path(vehicle, f"{_OPTION}.bodyTypeDescription.de_DE"),
        get_path(vehicle, f"{_OPTION}.bodyType"),
        get_path(vehicle, f"{_OPTION}.agBodyStyle"),
        get_path(vehicle, f"{_MODEL}.agBodyStyle"),
    )

    row["mileage_km"] = as_int(
        get_path(vehicle, "vehicleLifeCycle.mileage.km")
    )
    first_registration = _text(
        get_path(vehicle, "ordering.retailData.initialRegistrationDate")
    )
    row["first_registration"] = first_registration
    if len(first_registration) >= 4 and first_registration[:4].isdigit():
        row["registration_year"] = int(first_registration[:4])
    row["production_date"] = _text(
        get_path(vehicle, "ordering.productionData.productionDate")
    )
    row["previous_owners"] = as_int(
        get_path(vehicle, "vehicleLifeCycle.numberOfPreviousOwners")
    )

    address = "ordering.retailData.locationOutletAddress"
    row["dealer_zip"] = _first_text(
        get_path(vehicle, f"{address}.zip"),
        get_path(vehicle, f"{address}.zipCode"),
        get_path(vehicle, f"{address}.postalCode"),
    )
    row["dealer_town"] = _first_text(
        get_path(vehicle, f"{address}.town"),
        get_path(vehicle, f"{address}.city"),
    )
    row["dealer_name"] = _text(
        get_path(vehicle, "ordering.retailData.locationOutletName")
    )
    row["dealer_street"] = _first_text(
        get_path(vehicle, f"{address}.street"),
        get_path(vehicle, f"{address}.streetName"),
    )
    row["dealer_state"] = _first_text(
        get_path(vehicle, f"{address}.state"),
        get_path(vehicle, f"{address}.federalState"),
    )

    row["exterior_color"] = _first_text(
        get_path(vehicle, "color.clusterRough"),
        get_path(vehicle, f"{_OPTION}.color.clusterRough"),
    )
    row["exterior_color_hex"] = _first_text(
        get_path(vehicle, "color.hexColorCode"),
        get_path(vehicle, f"{_OPTION}.color.hexColorCode"),
    )
    row["paint_type"] = _first_text(
        get_path(vehicle, f"{_OPTION}.paintType"),
        get_path(vehicle, f"{_OPTION}.color.paintType"),
        get_path(vehicle, "paintType"),
    )
    row["upholstery"] = _first_text(
        get_path(vehicle, "upholsteryColor.upholsteryColorCluster"),
        get_path(
            vehicle, f"{_OPTION}.upholsteryColor.upholsteryColorCluster"
        ),
    )
    row["transmission"] = _first_text(
        get_path(vehicle, "transmission"),
        get_path(vehicle, f"{_OPTION}.transmission"),
        get_path(vehicle, f"{_TECHNICAL}.transmission"),
        get_path(vehicle, f"{_TECHNICAL_NESTED}.transmission"),
    )
    row["drive_type"] = _first_text(
        get_path(vehicle, "driveType"),
        get_path(vehicle, f"{_OPTION}.driveType"),
        get_path(vehicle, f"{_TECHNICAL}.driveType"),
        get_path(vehicle, f"{_TECHNICAL_NESTED}.driveType"),
    )
    row["fuel_type"] = _first_text(
        get_path(
            vehicle,
            f"{_TECHNICAL}.degreeOfElectrificationBasedFuelType",
        ),
        get_path(
            vehicle,
            f"{_TECHNICAL_NESTED}.degreeOfElectrificationBasedFuelType",
        ),
        get_path(vehicle, "degreeOfElectrificationBasedFuelType"),
        get_path(
            vehicle,
            f"{_OPTION}.degreeOfElectrificationBasedFuelType",
        ),
        get_path(vehicle, "baseFuelType"),
        get_path(vehicle, f"{_OPTION}.baseFuelType"),
    )

    row["power_kw"] = as_int(
        _first_path(
            vehicle,
            f"{_TECHNICAL_NESTED}.power.kw",
            f"{_TECHNICAL_NESTED}.power.kW",
            f"{_TECHNICAL}.power.kw",
            f"{_TECHNICAL}.power.kW",
        )
    )
    row["power_ps"] = as_int(
        _first_path(
            vehicle,
            f"{_TECHNICAL_NESTED}.power.ps",
            f"{_TECHNICAL_NESTED}.power.PS",
            f"{_TECHNICAL}.power.ps",
            f"{_TECHNICAL}.power.PS",
        )
    )
    row["combined_power_kw"] = as_int(
        _first_path(
            vehicle,
            f"{_TECHNICAL_NESTED}.powerCombined.kw",
            f"{_TECHNICAL_NESTED}.powerCombined.kW",
            f"{_TECHNICAL}.powerCombined.kw",
            f"{_TECHNICAL}.powerCombined.kW",
        )
    )
    row["combined_power_ps"] = as_int(
        _first_path(
            vehicle,
            f"{_TECHNICAL_NESTED}.powerCombined.ps",
            f"{_TECHNICAL_NESTED}.powerCombined.PS",
            f"{_TECHNICAL}.powerCombined.ps",
            f"{_TECHNICAL}.powerCombined.PS",
        )
    )
    row["battery_capacity_ah"] = as_float(
        _first_path(
            vehicle,
            f"{_TECHNICAL_NESTED}.electricBatteryCapacity.Ah",
            f"{_TECHNICAL}.electricBatteryCapacity.Ah",
        )
    )
    row["battery_warranty"] = features.battery_warranty

    row["electric_range_wltp_km"] = as_float(
        _first_path(
            vehicle,
            f"{_EMISSION_NESTED}.wltpAllElectricRange.km.combined",
            f"{_EMISSION}.wltpAllElectricRange.km.combined",
        )
    )
    row["electric_range_nedc_km"] = as_float(
        _first_path(
            vehicle,
            f"{_EMISSION_NESTED}.nedcElectricRangeCombined.km",
            f"{_EMISSION}.nedcElectricRangeCombined.km",
        )
    )
    row["electric_consumption_kwh_100km"] = as_float(
        _first_path(
            vehicle,
            f"{_EMISSION_NESTED}.wltpElectricConsumption.kWh/100km.combined",
            f"{_EMISSION}.wltpElectricConsumption.kWh/100km.combined",
        )
    )
    row["wltp_co2_g_km"] = as_float(
        _first_path(
            vehicle,
            f"{_EMISSION_NESTED}.wltpCo2.g/km.combined",
            f"{_EMISSION}.wltpCo2.g/km.combined",
        )
    )
    row["co2_class"] = _first_text(
        get_path(vehicle, f"{_EMISSION_NESTED}.efficiencyClassEnVkv.combined"),
        get_path(vehicle, f"{_EMISSION}.efficiencyClassEnVkv.combined"),
    )
    row["efficiency_class"] = _first_text(
        get_path(vehicle, f"{_EMISSION_NESTED}.efficiencyClass"),
        get_path(vehicle, f"{_EMISSION}.efficiencyClass"),
    )

    row["vin17"] = _first_text(
        get_path(vehicle, "ordering.productionData.vin17"),
        raw.vin17,
    )
    row["stock_number"] = _first_text(
        get_path(vehicle, "vehicleLifeCycle.stockNumber"),
        get_path(vehicle, "ordering.orderData.stockNumber"),
        get_path(vehicle, "ordering.retailData.stockNumber"),
        get_path(vehicle, "ordering.productionData.stockNumber"),
        get_path(vehicle, "stockNumber"),
    )
    row["usage_state"] = _first_text(
        get_path(vehicle, "ordering.orderData.usageStateOnline"),
        get_path(vehicle, "ordering.orderData.usageState"),
    )
    row["sales_process"] = _first_text(
        get_path(vehicle, "salesProcess.type"),
        get_path(vehicle, "ordering.salesProcess.type"),
    )
    row["warranty_duration_months"] = as_int(
        _first_path(
            vehicle,
            "vehicleLifeCycle.warrantyInfo.durationMonths",
            "vehicleLifeCycle.warrantyInfo.durationInMonths",
            "vehicleLifeCycle.warrantyInfo.duration",
        )
    )
    row["warranty_type"] = _text(
        get_path(vehicle, "vehicleLifeCycle.warrantyInfo.type")
    )

    damage_node = "vehicleLifeCycle.vehicleDamage"
    damage_description = _first_text(
        get_path(vehicle, f"{damage_node}.damageDescription"),
        get_path(vehicle, "vehicleDamage.damageDescription"),
    )
    damage_costs = _amount(
        first_non_none(
            get_path(vehicle, f"{damage_node}.totalCosts"),
            get_path(vehicle, "vehicleDamage.totalCosts"),
        )
    )
    row["involved_in_accident"] = first_non_none(
        get_path(vehicle, "vehicleLifeCycle.involvedInAccident"),
        get_path(vehicle, f"{damage_node}.involvedInAccident"),
        get_path(vehicle, "vehicleDamage.involvedInAccident"),
        "",
    )
    row["has_damage"] = bool(damage_description) or damage_costs > 0
    row["damage_description"] = damage_description
    row["damage_costs_eur"] = damage_costs

    row["has_camera_360"] = features.camera_360
    row["has_rear_camera"] = features.rear_camera
    row["has_wireless_carplay_androidauto"] = (
        features.wireless_carplay_androidauto
    )
    row["has_head_up_display"] = features.head_up_display
    row["is_bps"] = features.bmw_premium_selection
    row["used_car_program"] = _text(
        get_path(vehicle, "vehicleLifeCycle.usedCarProgram")
    )

    row["equipment_codes"] = ",".join(sorted(equipment))
    row["equipment_names"] = ";".join(
        f"{code}: {name}" for code, name in sorted(equipment.items())
    )
    row["equipment_json"] = json.dumps(
        equipment, ensure_ascii=False, sort_keys=True
    )

    row["image_url"] = _image_url(vehicle)
    row["first_tire_size"] = _first_text(
        get_path(vehicle, f"{_TECHNICAL_NESTED}.wheels.frontTireSize"),
        get_path(vehicle, f"{_TECHNICAL}.wheels.frontTireSize"),
        get_path(vehicle, f"{_TECHNICAL_NESTED}.wheels.front.tireSize"),
        get_path(vehicle, f"{_TECHNICAL}.wheels.front.tireSize"),
        get_path(vehicle, f"{_TECHNICAL_NESTED}.wheels.firstTireSize"),
        get_path(vehicle, f"{_TECHNICAL}.wheels.firstTireSize"),
    )
    row["rear_tire_size"] = _first_text(
        get_path(vehicle, f"{_TECHNICAL_NESTED}.wheels.rearTireSize"),
        get_path(vehicle, f"{_TECHNICAL}.wheels.rearTireSize"),
        get_path(vehicle, f"{_TECHNICAL_NESTED}.wheels.rear.tireSize"),
        get_path(vehicle, f"{_TECHNICAL}.wheels.rear.tireSize"),
    )
    row["entry_channel"] = _first_text(
        get_path(vehicle, "vehicleLifeCycle.entryChannel"),
        get_path(vehicle, "salesProcess.entryChannel"),
        get_path(vehicle, "entryChannel"),
        get_path(vehicle, "ordering.orderData.entryChannel"),
    )
    row["vehicle_status"] = _first_text(
        get_path(vehicle, "ordering.orderData.stockType"),
        get_path(vehicle, "salesProcess.type"),
    )

    row["detail_status"] = raw.detail_status
    row["raw_snapshot_ref"] = snapshot_ref
    row["scraped_at"] = scraped_at

    return row


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        for key in ("value", "name", "de_DE", "default_DE", "en_GB"):
            inner = value.get(key)
            if isinstance(inner, str) and inner:
                return inner
        return ""
    return str(value)


def _first_text(*values: Any) -> str:
    for value in values:
        text = _text(value)
        if text:
            return text
    return ""


def _first_path(vehicle: Mapping[str, Any], *paths: str) -> Any:
    return first_non_none(*(get_path(vehicle, path) for path in paths))


def _amount(value: Any) -> float:
    if isinstance(value, Mapping):
        return as_float(first_non_none(value.get("amount"), value.get("value")))
    return as_float(value)


def _price_eur(vehicle: Mapping[str, Any]) -> Any:
    offer_price = _first_offer_price(vehicle)
    if offer_price is not None:
        return offer_price
    return _amount(
        first_non_none(
            get_path(vehicle, "price.vehicleGrossPrice"),
            get_path(vehicle, "price.grossSalesPrice"),
            get_path(vehicle, "price.vehicleGrossListPrice"),
        )
    )


def _first_offer_price(vehicle: Mapping[str, Any]) -> Any:
    offers = get_path(vehicle, "offering.offerPrices")
    if isinstance(offers, Mapping):
        entries: list[Any] = list(offers.values())
    elif isinstance(offers, (list, tuple)):
        entries = list(offers)
    else:
        return None

    prices: list[float] = []
    for entry in entries:
        if isinstance(entry, Mapping):
            value = entry.get("offerGrossPrice")
        else:
            value = entry
        if value is not None:
            prices.append(_amount(value))
    if not prices:
        return None
    return sorted(prices)[0]


def _bu_no(vehicle: Mapping[str, Any]) -> str:
    sf_offers = get_path(vehicle, "offering.sfOffers")
    first_sf_bu_no: Any = None
    if (
        isinstance(sf_offers, (list, tuple))
        and sf_offers
        and isinstance(sf_offers[0], Mapping)
    ):
        first_sf_bu_no = sf_offers[0].get("buNo")

    value = first_non_none(
        get_path(vehicle, "ordering.retailData.buNo"),
        get_path(vehicle, "ordering.availability.defaultOutlet.buNo"),
        first_sf_bu_no,
    )
    return _text(value)


def _image_url(vehicle: Mapping[str, Any]) -> str:
    images = get_path(vehicle, "media.cosyImages")
    if isinstance(images, Mapping):
        for key in sorted(images):
            value = images[key]
            if value is None:
                continue
            text = _text(value)
            if text:
                return text
    elif isinstance(images, (list, tuple)) and images:
        return _text(images[0])
    return ""
