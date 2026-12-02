"""Shared pytest fixtures for the bmw-scout test suite.

Only local fixtures are used: no test in this suite performs network I/O.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from bmw_scout.bmw_client import RawVehicle
from bmw_scout.config import AppConfig, load_config
from bmw_scout.extract import flatten_vehicle


@pytest.fixture
def project_root() -> Path:
    """Absolute path to the ``bmw-scout`` project root."""
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def config(project_root: Path) -> AppConfig:
    """Load the real project configuration from ``config/*.yaml``."""
    return load_config(
        project_root / "config" / "search.yaml",
        project_root / "config" / "scoring.yaml",
    )


@pytest.fixture
def vehicle() -> dict[str, Any]:
    """A realistic BMW vehicle-selection payload used across the suite."""
    return {
        "vssId": "vss-1",
        "documentId": "doc-1",
        "vehicleSpecification": {
            "modelAndOption": {
                "model": {
                    "agModelCode": "41FY",
                    "vgModelCode": "41FY",
                    "modelDescription": {"de_DE": "330e Touring"},
                    "modelName": "330e Touring",
                },
                "marketingModelRange": "3_G21",
                "bodyTypeDescription": {"de_DE": "Touring"},
                "bodyType": "TOURING",
                "color": {"clusterRough": "GREY", "hexColorCode": "#808080"},
                "paintType": "METALLIC",
                "upholsteryColor": {"upholsteryColorCluster": "BLACK"},
                "upholsteryType": "LEATHER",
                "transmission": "AUTOMATIC",
                "driveType": "REAR",
                "baseFuelType": "GASOLINE",
                "equipments": {
                    "S05DN": {"name": {"de_DE": "Parking Assistant Plus"}},
                    "S05DM": {"name": {"de_DE": "Parking Assistant"}},
                    "S06NW": {
                        "name": {"de_DE": "Telefonie mit Wireless Charging"}
                    },
                    "S06NS": {
                        "name": {
                            "de_DE": (
                                "Komforttelefonie mit erweiterter "
                                "Smartphone-Anbindung"
                            )
                        }
                    },
                    "S0610": {"name": {"de_DE": "BMW Head-Up Display"}},
                    "S8995": {
                        "name": {
                            "de_DE": (
                                "inkl. unentgeltliche 24 Monate "
                                "BMW Premium Selection Garantie"
                            )
                        }
                    },
                    "SSON2": {
                        "name": {
                            "de_DE": (
                                "Gewährleistung Hochvoltspeicher - "
                                "ab EZ 6 Jahre / 100.000 km"
                            )
                        }
                    },
                    "S032X": {"name": {"de_DE": "Entfall Head-Up Display"}},
                },
            },
            "technicalAndEmission": {
                "technicalData": {
                    "power": {"kW": 120, "PS": 163},
                    "powerCombined": {"kW": 150, "PS": 204},
                    "electricBatteryCapacity": {"Ah": 34},
                    "degreeOfElectrificationBasedFuelType": "PHEV",
                    "wheels": {
                        "frontTireSize": "225/50 R17 98 Y XL",
                        "rearTireSize": "225/50 R17 98 Y XL",
                    },
                },
                "emissionData": {
                    "wltpAllElectricRange": {"km": {"combined": 60}},
                    "nedcElectricRangeCombined": {"km": 67},
                    "wltpElectricConsumption": {
                        "kWh/100km": {"combined": 20.9}
                    },
                    "wltpCo2": {"g/km": {"combined": 33}},
                    "efficiencyClassEnVkv": {"combined": "B"},
                    "efficiencyClass": "A+++",
                },
            },
        },
        "price": {"vehicleGrossPrice": 29990, "grossListPrice": 56719.99},
        "vehicleLifeCycle": {
            "mileage": {"km": 42000},
            "numberOfPreviousOwners": 1,
            "usedCarProgram": "BMW Premium Selection",
            "involvedInAccident": False,
            "vehicleDamage": {
                "damageDescription": "",
                "totalCosts": 0,
                "involvedInAccident": False,
            },
            "stockNumber": "STOCK1",
            "entryChannel": "21",
            "warrantyInfo": {
                "duration": "24",
                "type": "BMW Premium Selection",
            },
        },
        "ordering": {
            "retailData": {
                "initialRegistrationDate": "2022-10-18",
                "buNo": "02832",
                "locationOutletAddress": {
                    "postalCode": "44263",
                    "town": "Dortmund",
                    "street": "Nortkirchenstr. 111",
                    "state": "North Rhine-Westphalia",
                },
                "locationOutletName": "DXF",
            },
            "productionData": {
                "productionDate": "2022-09-23",
                "vin17": "WBA41FY000FN71648",
            },
            "orderData": {
                "usageStateOnline": "USED",
                "stockType": "OTHER",
            },
            "availability": {"defaultOutlet": {"buNo": "02832"}},
        },
        "salesProcess": {"type": "AVAILABLE"},
        "media": {
            "cosyImages": {
                "FRONTSIDE_VIEW": "https://example.com/image.jpg",
            },
        },
    }


@pytest.fixture
def raw_vehicle(vehicle: dict[str, Any]) -> RawVehicle:
    """Wrap the fixture vehicle in the ``RawVehicle`` structure."""
    return RawVehicle(
        vss_id="vss-1",
        vin17="WBA41FY000FN71648",
        listing=vehicle,
        detail=vehicle,
        detail_status="ok",
    )


@pytest.fixture
def row(raw_vehicle: RawVehicle, config: AppConfig) -> dict[str, Any]:
    """Flatten the fixture vehicle into a CSV row."""
    return flatten_vehicle(
        raw_vehicle,
        config.scoring,
        "snapshot.json",
        "2026-11-30T00:00:00Z",
        config.search.api.detail_page_base_url,
    )
