"""Tests for hard filters, weighted scoring, and ranking."""

from __future__ import annotations

import copy
import json

from bmw_scout.score import ScoreResult, rank_rows, score_row


def test_fixture_row_passes(row, config) -> None:
    result = score_row(row, config.scoring)

    assert result.passed is True
    assert result.score > 15
    assert result.reasons == ()


def test_breakdown_contains_component_keys(row, config) -> None:
    result = score_row(row, config.scoring)

    breakdown = json.loads(result.breakdown)
    assert isinstance(breakdown, dict)
    for key in (
        "mileage_km",
        "registration_year",
        "price_eur",
        "battery_warranty",
        "has_camera_360",
        "has_rear_camera",
        "has_wireless_or_hud_camera_360",
        "has_head_up_display",
        "has_damage",
    ):
        assert key in breakdown


def test_excluded_colour_fails(row, config) -> None:
    mutated = copy.deepcopy(row)
    mutated["exterior_color"] = "BLACK"

    result = score_row(mutated, config.scoring)

    assert result.passed is False
    assert any(reason.startswith("excluded_color") for reason in result.reasons)


def test_xdrive_model_fails(row, config) -> None:
    mutated = copy.deepcopy(row)
    mutated["model"] = "330e xDrive Touring"

    result = score_row(mutated, config.scoring)

    assert result.passed is False
    assert any(reason.startswith("excluded_model") for reason in result.reasons)


def test_320e_model_fails(row, config) -> None:
    mutated = copy.deepcopy(row)
    mutated["model"] = "320e Touring"

    result = score_row(mutated, config.scoring)

    assert result.passed is False
    assert any(reason.startswith("missing_model") for reason in result.reasons)


def test_missing_head_up_display_lowers_score_but_passes(row, config) -> None:
    mutated = copy.deepcopy(row)
    mutated["has_head_up_display"] = False

    baseline = score_row(row, config.scoring)
    result = score_row(mutated, config.scoring)

    assert result.passed is True
    assert result.score < baseline.score


def test_hud_and_camera_360_replace_wireless_bonus(row, config) -> None:
    with_wireless = copy.deepcopy(row)
    with_wireless["has_wireless_carplay_androidauto"] = True
    with_wireless["has_head_up_display"] = True
    with_wireless["has_camera_360"] = True
    without_wireless = copy.deepcopy(row)
    without_wireless["has_wireless_carplay_androidauto"] = False
    without_wireless["has_head_up_display"] = True
    without_wireless["has_camera_360"] = True

    assert score_row(without_wireless, config.scoring).score == score_row(
        with_wireless, config.scoring
    ).score


def test_hud_without_camera_360_does_not_replace_wireless_bonus(
    row, config
) -> None:
    hud_camera = copy.deepcopy(row)
    hud_camera["has_wireless_carplay_androidauto"] = False
    hud_camera["has_head_up_display"] = True
    hud_camera["has_camera_360"] = True
    hud_only = copy.deepcopy(row)
    hud_only["has_wireless_carplay_androidauto"] = False
    hud_only["has_head_up_display"] = True
    hud_only["has_camera_360"] = False

    assert score_row(hud_only, config.scoring).score < score_row(
        hud_camera, config.scoring
    ).score


def test_rear_camera_scores_less_than_360_and_does_not_replace_wireless(
    row, config
) -> None:
    rear_only = copy.deepcopy(row)
    rear_only["has_camera_360"] = False
    rear_only["has_rear_camera"] = True
    rear_only["has_wireless_carplay_androidauto"] = False
    rear_only["has_head_up_display"] = True
    camera_360 = copy.deepcopy(row)
    camera_360["has_camera_360"] = True
    camera_360["has_rear_camera"] = False
    camera_360["has_wireless_carplay_androidauto"] = False
    camera_360["has_head_up_display"] = True

    rear_result = score_row(rear_only, config.scoring)
    camera_result = score_row(camera_360, config.scoring)

    assert rear_result.score < camera_result.score
    assert json.loads(rear_result.breakdown)[
        "has_wireless_or_hud_camera_360"
    ] == 0
    assert json.loads(camera_result.breakdown)[
        "has_wireless_or_hud_camera_360"
    ] == 12


def test_rank_rows_keeps_passing_rows(row, config) -> None:
    result = score_row(row, config.scoring)

    ranked = rank_rows([(row, result)])

    assert len(ranked) == 1
    assert ranked[0][0]["vss_id"] == "vss-1"


def test_price_above_configured_cap_fails(row, config) -> None:
    hard_filters = config.scoring.hard_filters.model_copy(
        update={"max_price_eur": 30000}
    )
    scoring = config.scoring.model_copy(update={"hard_filters": hard_filters})
    mutated = copy.deepcopy(row)
    mutated["price_eur"] = 33000.0

    result = score_row(mutated, scoring)

    assert result.passed is False
    assert any(reason.startswith("exceeded_price") for reason in result.reasons)


def test_private_seller_fails_dealer_only_filter(row, config) -> None:
    hard_filters = config.scoring.hard_filters.model_copy(
        update={"require_seller_type": "Dealer"}
    )
    scoring = config.scoring.model_copy(update={"hard_filters": hard_filters})
    dealer_row = copy.deepcopy(row)
    dealer_row["seller_type"] = "Dealer"
    private_row = copy.deepcopy(row)
    private_row["seller_type"] = "PrivateSeller"

    assert score_row(dealer_row, scoring).passed is True
    private_result = score_row(private_row, scoring)

    assert private_result.passed is False
    assert any(
        reason.startswith("excluded_seller") for reason in private_result.reasons
    )


def test_rank_rows_drops_failing_rows(row, config) -> None:
    result = score_row(row, config.scoring)

    failing_row = copy.deepcopy(row)
    failing_row["vss_id"] = "vss-failing"
    failing_row["exterior_color"] = "WHITE"
    failing_result = score_row(failing_row, config.scoring)
    assert failing_result.passed is False

    ranked = rank_rows([(row, result), (failing_row, failing_result)])

    assert len(ranked) == 1
    assert ranked[0][0]["vss_id"] == "vss-1"


def test_rank_rows_breaks_ties_by_lowest_price(row, config) -> None:
    result = ScoreResult(
        score=10.0,
        passed=True,
        reasons=(),
        breakdown="{}",
    )
    pricier = copy.deepcopy(row)
    pricier["price_eur"] = 31000.0
    cheaper = copy.deepcopy(row)
    cheaper["price_eur"] = 28000.0

    ranked = rank_rows([(pricier, result), (cheaper, result)])

    assert ranked[0][0]["price_eur"] == 28000.0
