"""Tests for configuration loading and validation."""

from __future__ import annotations

import textwrap
from pathlib import Path

from bmw_scout.config import load_as24_config, load_config


def test_api_key_env(config) -> None:
    assert config.search.api.api_key_env == "BMW_API_KEY"


def test_marketing_model_range(config) -> None:
    assert config.search.filters.marketing_model_range == ("3_G21",)


def test_wireless_codes_are_separate_any_of_groups(config) -> None:
    rule = config.scoring.feature_rules["wireless_carplay_androidauto"]
    assert tuple(matcher.codes for matcher in rule.any_of) == (
        ("S06NW",),
        ("S06NS",),
    )


def test_excluded_exterior_colors(config) -> None:
    assert config.scoring.hard_filters.exclude_exterior_color_clusters == (
        "BLACK",
        "WHITE",
    )


def test_model_filters(config) -> None:
    hard_filters = config.scoring.hard_filters
    assert hard_filters.require_model_contains == ("330E",)
    assert hard_filters.exclude_model_contains == ("XDRIVE", "320E", "320I")


def test_required_features_only_bps(config) -> None:
    assert config.scoring.hard_filters.require_features == (
        "bmw_premium_selection",
    )
    assert config.scoring.weights["price_eur"]["points"] == -1.0


def test_output_profiles(config, project_root: Path) -> None:
    outputs = config.search.outputs
    assert tuple(output.name for output in outputs) == (
        "preferred_colours",
        "all_colours",
    )
    assert tuple(output.csv_file for output in outputs) == (
        "ranked.csv",
        "ranked_all_colours.csv",
    )
    assert (project_root / "config" / outputs[1].scoring_file).is_file()


def test_as24_config_enforces_budget_and_dealer_locally(project_root: Path) -> None:
    config = load_as24_config(project_root / "config" / "autoscout24.yaml")

    assert config.max_price_eur == 33000
    assert config.required_seller_type == "Dealer"
    assert config.search_params["atype"] == "C"


def test_load_config_validates_local_yaml(tmp_path: Path) -> None:
    search_path = tmp_path / "search.yaml"
    scoring_path = tmp_path / "scoring.yaml"

    search_path.write_text(
        textwrap.dedent(
            """\
            source_url: "https://example.invalid/search"
            api:
              data_service_base_url: "https://example.invalid"
              vehicle_selection_base_url: "https://example.invalid"
              detail_page_base_url: "https://example.invalid/details"
              api_key_env: "BMW_API_KEY"
              search_path: "/vehiclesearch/search/de-de/gebrauchtwagen"
              detail_path_template: "/exact/v1/exactVehicles/{country}/vin17/{vin17}"
              locale: "de-de"
              language: "de_DE"
              country: "DE"
              category: "BM"
              client_id: "66_STOCK_DLO"
              hash: "deadbeef"
              instance_name: "gebrauchtwagen"
              consumer: "stockLocator_DE"
              max_results: 1
              request_timeout_seconds: 1
              throttle_seconds: 0
              max_retries: 1
            filters:
              marketing_model_range: ["3_G21"]
              engine_type: ["PHEV"]
              price_max_eur: 33000
              is_installment: false
              transmission: ["AUTOMATIC"]
              mileage_min_km: 0
              mileage_max_km: 100000
              used_cars_program: ["BPS"]
              usage_state_online: ["USED"]
            """
        ),
        encoding="utf-8",
    )

    scoring_path.write_text(
        textwrap.dedent(
            """\
            hard_filters:
              exclude_exterior_color_clusters: ["BLACK"]
              require_features:
                - camera_360
            deletion_codes: ["S032X"]
            exclude_deleted_names: true
            feature_rules:
              camera_360:
                any_of:
                  - codes: ["S05DN"]
            weights:
              mileage_km:
                direction: "lower"
                baseline: 50000
                points_per: 1000
                points: -1.0
              battery_warranty: {present_points: 10, absent_points: 0}
            """
        ),
        encoding="utf-8",
    )

    loaded = load_config(search_path, scoring_path)

    assert loaded.search.api.api_key_env == "BMW_API_KEY"
    assert loaded.search.api.max_results == 1
    assert loaded.search.filters.marketing_model_range == ("3_G21",)
    assert loaded.scoring.deletion_codes == ("S032X",)
    assert loaded.scoring.exclude_deleted_names is True
