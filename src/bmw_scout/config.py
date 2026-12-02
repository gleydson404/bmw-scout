"""Configuration loading and validated configuration models."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field


class ApiConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    data_service_base_url: str
    vehicle_selection_base_url: str
    detail_page_base_url: str
    api_key_env: str
    search_path: str
    detail_path_template: str
    locale: str
    language: str
    country: str
    category: str
    client_id: str
    hash: str
    instance_name: str
    consumer: str
    max_results: int
    request_timeout_seconds: int
    throttle_seconds: float
    max_retries: int


class FiltersConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    marketing_model_range: tuple[str, ...]
    engine_type: tuple[str, ...]
    price_max_eur: int
    is_installment: bool
    transmission: tuple[str, ...]
    mileage_min_km: int
    mileage_max_km: int
    used_cars_program: tuple[str, ...]
    usage_state_online: tuple[str, ...]


class OutputConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    scoring_file: str
    csv_file: str


class ComparisonConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    as24_config_file: str
    as24_scoring_file: str
    bmw_scoring_file: str
    as24_csv_file: str
    combined_csv_file: str


class SearchConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_url: str
    api: ApiConfig
    filters: FiltersConfig
    comparison: ComparisonConfig = ComparisonConfig(
        as24_config_file="autoscout24.yaml",
        as24_scoring_file="scoring_autoscout24.yaml",
        bmw_scoring_file="scoring_all_colours.yaml",
        as24_csv_file="ranked_autoscout24.csv",
        combined_csv_file="ranked_combined.csv",
    )
    outputs: tuple[OutputConfig, ...] = (
        OutputConfig(
            name="default",
            scoring_file="scoring.yaml",
            csv_file="ranked.csv",
        ),
    )


class FieldMatcher(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str
    equals: str


class FeatureMatcher(BaseModel):
    model_config = ConfigDict(frozen=True)

    codes: tuple[str, ...] = ()
    name_contains: str | None = None
    field: FieldMatcher | None = None


class FeatureRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    any_of: tuple[FeatureMatcher, ...]


class HardFilters(BaseModel):
    model_config = ConfigDict(frozen=True)

    exclude_exterior_color_clusters: tuple[str, ...]
    require_features: tuple[str, ...]
    require_model_contains: tuple[str, ...] = ()
    exclude_model_contains: tuple[str, ...] = ()
    max_price_eur: int | None = None
    require_seller_type: str | None = None


class DerivedFeatureAlternative(BaseModel):
    """One set of columns that must all be present for a derived feature."""

    model_config = ConfigDict(frozen=True)

    columns: tuple[str, ...]


class DerivedFeatureRule(BaseModel):
    """A derived feature that is present when any alternative matches."""

    model_config = ConfigDict(frozen=True)

    any_of: tuple[DerivedFeatureAlternative, ...]


class ScoringConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    hard_filters: HardFilters
    feature_rules: dict[str, FeatureRule]
    deletion_codes: tuple[str, ...]
    exclude_deleted_names: bool
    weights: dict[str, dict[str, Any]]
    derived_features: dict[str, DerivedFeatureRule] = Field(default_factory=dict)


class AppConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    search: SearchConfig
    scoring: ScoringConfig


class AutoScout24Config(BaseModel):
    model_config = ConfigDict(frozen=True)

    source: str
    base_url: str
    search_url: str
    search_params: dict[str, str]
    max_price_eur: int
    page_param: str
    first_page: int
    max_pages: int
    detail_base_url: str
    request_timeout_seconds: int
    throttle_seconds: float
    max_retries: int
    user_agent: str
    accept_language: str
    required_seller_type: str
    feature_labels: dict[str, tuple[str, ...]]


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML file and require a mapping at the top level."""
    with path.open("r", encoding="utf-8") as handle:
        data: Any = yaml.safe_load(handle)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected a mapping at the top level of {path}")
    return data


def load_config(search_path: Path, scoring_path: Path) -> AppConfig:
    """Load and validate search and scoring configuration files."""
    search = SearchConfig.model_validate(load_yaml(search_path))
    scoring = ScoringConfig.model_validate(load_yaml(scoring_path))
    return AppConfig(search=search, scoring=scoring)


def load_as24_config(path: Path) -> AutoScout24Config:
    """Load and validate the AutoScout24 source configuration."""
    return AutoScout24Config.model_validate(load_yaml(path))
