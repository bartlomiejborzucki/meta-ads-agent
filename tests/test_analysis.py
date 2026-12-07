"""Insights arithmetic: comparisons, fatigue signals, pacing.

Synthetic daily rows, built so each expected number can be worked out by
hand from the row generator below. Nothing here reaches Meta.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from meta_ads_agent.analysis import (
    assess_fatigue,
    compare_periods,
    load_rows,
    pace_daily,
    pace_lifetime,
)
from meta_ads_agent.analysis.insights import InsightRow, Totals
from meta_ads_agent.cli.main import main
from meta_ads_agent.errors import ValidationError

START = dt.date(2026, 9, 1)
LEAD = "offsite_conversion.fb_pixel_lead"


def day(n: int) -> dt.date:
    return START + dt.timedelta(days=n)


def row(
    n: int,
    *,
    spend: str = "100",
    impressions: int = 10000,
    clicks: int = 100,
    leads: int | None = 5,
    ad: str | None = "ad-a",
    adset: str | None = "set-1",
) -> dict[str, object]:
    out: dict[str, object] = {
        "date_start": str(day(n)),
        "date_stop": str(day(n)),
        "spend": spend,
        "impressions": str(impressions),
        "inline_link_clicks": str(clicks),
        "ad_id": ad,
        "adset_id": adset,
    }
    if leads is not None:
        out["actions"] = [{"action_type": LEAD, "value": str(leads)}]
    return out


def rows(raw: list[dict[str, object]]) -> list[InsightRow]:
    return load_rows(raw)


class TestInput:
    def test_graph_shape_and_string_numbers_are_read(self) -> None:
        (parsed,) = load_rows({"data": [row(0)]})
        assert parsed.spend == Decimal("100")
        assert parsed.impressions == 10000
        assert parsed.link_clicks == 100
        assert parsed.result_count(LEAD) == Decimal(5)

    def test_an_event_absent_from_actions_is_zero_not_unknown(self) -> None:
        (parsed,) = load_rows([row(0)])
        assert parsed.result_count("purchase") == 0

    def test_no_actions_at_all_is_unknown_not_zero(self) -> None:
        (parsed,) = load_rows([row(0, leads=None)])
        assert parsed.result_count(LEAD) is None

    def test_a_bad_row_names_its_index(self) -> None:
        with pytest.raises(ValidationError, match="row 1"):
            load_rows([row(0), {"date_start": "not a date", "date_stop": "2026-09-01"}])

    def test_rates_come_from_sums_not_from_averaging_rates(self) -> None:
        # 1% CTR on 100 impressions and 3% on 10,000: the mean says 2%, the
        # truth is (1 + 300) / 10,100.
        small = InsightRow.model_validate(row(0, impressions=100, clicks=1))
        large = InsightRow.model_validate(row(0, impressions=10000, clicks=300))
        ctr = Totals.of([small, large], event=None).ctr
        assert ctr is not None
        assert round(ctr, 4) == round(Decimal(301) / Decimal(10100) * 100, 4)
        assert round(ctr, 2) != Decimal("2.00")


class TestCompare:
    def test_windows_are_equal_length_and_adjacent(self) -> None:
        result = compare_periods(rows([row(n) for n in range(14)]), days=7, result_event=LEAD)
        assert (result.previous_window.start, result.previous_window.end) == (day(0), day(6))
        assert (result.current_window.start, result.current_window.end) == (day(7), day(13))

    def test_a_boundary_aligns_the_windows_to_a_change(self) -> None:
        result = compare_periods(rows([row(n) for n in range(20)]), days=5, boundary=day(10))
        assert result.previous_window.start == day(5)
        assert result.current_window.start == day(10)

    def test_a_small_move_is_noise(self) -> None:
        raw = [row(n) for n in range(7)] + [row(n, clicks=105) for n in range(7, 14)]
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        assert result.changes["ctr"].classification == "noise"

    def test_a_large_move_on_enough_volume_is_signal(self) -> None:
        # 1,400 then 840 link clicks: both windows clear the 500-click floor.
        raw = [row(n, clicks=200) for n in range(7)] + [row(n, clicks=120) for n in range(7, 14)]
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        change = result.changes["ctr"]
        assert change.classification == "signal"
        assert change.pct == Decimal(-40)
        assert change.direction == "down"

    def test_the_same_move_below_the_volume_floor_is_insufficient(self) -> None:
        raw = [row(n, clicks=10) for n in range(7)] + [row(n, clicks=6) for n in range(7, 14)]
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        assert result.changes["ctr"].classification == "insufficient"
        # 35 leads per window clears the 30-result floor; CPA is measurable.
        assert result.changes["cpa"].classification != "insufficient"

    def test_without_a_result_event_results_are_unavailable_not_zero(self) -> None:
        result = compare_periods(rows([row(n) for n in range(14)]), days=7)
        assert result.changes["cpa"].classification == "unavailable"
        assert any(n.startswith("NO RESULT EVENT") for n in result.notes)

    def test_counts_are_observed_never_signal(self) -> None:
        raw = [row(n) for n in range(7)] + [row(n, spend="300") for n in range(7, 14)]
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        assert result.changes["spend"].classification == "observed"
        assert result.changes["spend"].pct == Decimal(200)

    def test_the_chain_names_the_creative_when_ctr_falls_and_cpm_holds(self) -> None:
        raw = [row(n, clicks=200) for n in range(7)] + [row(n, clicks=120) for n in range(7, 14)]
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        assert result.chain and "creative is losing attention" in result.chain

    def test_the_chain_names_the_auction_when_cpm_rises_and_ctr_holds(self) -> None:
        raw = [row(n) for n in range(7)] + [row(n, spend="150") for n in range(7, 14)]
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        assert result.chain and "auction got more expensive" in result.chain

    def test_a_window_with_missing_days_is_flagged_incomplete(self) -> None:
        raw = [row(n) for n in range(14) if n != 3]
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        assert not result.comparable
        assert any("INCOMPLETE previous window" in n for n in result.notes)

    def test_an_entity_live_in_only_part_of_the_period_is_flagged(self) -> None:
        raw = [row(n) for n in range(14)] + [row(n, ad="ad-b") for n in range(10, 14)]
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        assert any("UNEVEN entity ad-b" in n for n in result.notes)

    def test_a_current_window_inside_attribution_is_flagged_recent(self) -> None:
        result = compare_periods(
            rows([row(n) for n in range(14)]),
            days=7,
            result_event=LEAD,
            attribution_days=7,
            as_of=day(15),
        )
        assert any(n.startswith("RECENT") for n in result.notes)

    def test_no_daily_rows_is_an_error_that_says_what_to_request(self) -> None:
        weekly = {**row(0), "date_stop": str(day(6))}
        with pytest.raises(ValidationError, match="time_increment=1"):
            compare_periods(rows([weekly]), days=7)


def fatigue_rows() -> list[dict[str, object]]:
    """ad-a holds 2% CTR for 14 days then drops to 1.2%; ad-b holds 2% throughout."""
    out = []
    for n in range(28):
        declining = n >= 21
        out.append(row(n, clicks=120 if declining else 200, ad="ad-a"))
        out.append(row(n, clicks=200, ad="ad-b"))
    return out


class TestFatigue:
    def test_ctr_is_judged_against_the_ads_own_best_window(self) -> None:
        report = assess_fatigue(rows(fatigue_rows()), days=7, min_clicks=500)
        ad = report.ad("ad-a")
        assert ad.status == "assessed"
        assert ad.baseline is not None and ad.baseline.ctr == Decimal(2)
        assert ad.current.ctr == Decimal("1.2")
        assert ad.ctr_change_pct == Decimal(-40)
        assert ad.declined

    def test_spend_since_the_decline_is_counted_from_when_it_began(self) -> None:
        ad = assess_fatigue(rows(fatigue_rows()), days=7, min_clicks=500).ad("ad-a")
        # The first fallen rolling window is day 21..27; 7 days at 100.
        assert ad.decline_started == day(21)
        assert ad.spend_since_decline == Decimal(700)

    def test_a_healthy_sibling_is_named(self) -> None:
        report = assess_fatigue(rows(fatigue_rows()), days=7, min_clicks=500)
        assert report.siblings["set-1"] == {
            "declined": ["ad-a"],
            "held_up": ["ad-b"],
            "insufficient": [],
        }
        assert not any(n.startswith("ALL DECLINED") for n in report.notes)

    def test_everything_declining_together_is_called_out(self) -> None:
        raw = [
            row(n, clicks=120 if n >= 21 else 200, ad=ad) for n in range(28) for ad in ("a", "b")
        ]
        report = assess_fatigue(rows(raw), days=7, min_clicks=500)
        assert any(n.startswith("ALL DECLINED in ad set set-1") for n in report.notes)

    def test_frequency_is_unknown_without_a_window_row_and_a_ceiling(self) -> None:
        ad = assess_fatigue(rows(fatigue_rows()), days=7, min_clicks=500).ad("ad-a")
        (frequency,) = [c for c in ad.conditions if c.name == "frequency"]
        assert frequency.status == "unknown"
        assert not ad.both_conditions_met

    def test_frequency_comes_from_a_row_covering_the_window(self) -> None:
        window_row = {
            "date_start": str(day(21)),
            "date_stop": str(day(27)),
            "impressions": "70000",
            "reach": "14000",
            "ad_id": "ad-a",
            "adset_id": "set-1",
        }
        report = assess_fatigue(
            rows([*fatigue_rows(), window_row]), days=7, min_clicks=500, frequency_ceiling=4
        )
        ad = report.ad("ad-a")
        (frequency,) = [c for c in ad.conditions if c.name == "frequency"]
        assert frequency.value == Decimal(5)
        assert frequency.status == "met"
        assert ad.both_conditions_met

    def test_below_the_floor_there_is_no_diagnosis(self) -> None:
        ad = assess_fatigue(rows(fatigue_rows()), days=7, min_clicks=5000).ad("ad-a")
        assert ad.status == "insufficient"
        assert ad.conditions == []
        assert "floor" in (ad.reason or "")


class TestPacing:
    def test_daily_utilisation_and_outlier_days(self) -> None:
        raw = [row(n, spend="70") for n in range(5)] + [row(5, spend="20"), row(6, spend="140")]
        p = pace_daily(rows(raw), daily_budget=Decimal(70), currency="PLN")
        assert p.spend == Decimal(510)
        assert p.allowed == Decimal(490)
        assert [d.date for d in p.days_below(Decimal(50))] == [day(5)]
        assert [d.date for d in p.days_above(Decimal(150))] == [day(6)]

    def test_a_day_with_no_row_is_noted(self) -> None:
        p = pace_daily(rows([row(0), row(2)]), daily_budget=Decimal(100))
        assert any("no spend row" in n for n in p.notes)

    def test_lifetime_pace_and_projection(self) -> None:
        # 3,000 over 30 days; 10 days in, 800 spent.
        raw = [row(n, spend="80") for n in range(10)]
        p = pace_lifetime(rows(raw), budget=Decimal(3000), start=day(0), end=day(29), as_of=day(9))
        assert p.expected_to_date == Decimal(1000)
        assert p.pace_pct == Decimal(80)
        assert p.projected_total == Decimal(2400)
        assert p.daily_rate_to_finish == Decimal(110)


class TestReportCommand:
    @pytest.fixture
    def insights(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv("META_ADS_WORKSPACE", raising=False)
        path = tmp_path / "insights.json"
        path.write_text(json.dumps({"data": fatigue_rows()}))
        return path

    def test_compare_json(self, insights: Path, capsys: pytest.CaptureFixture[str]) -> None:
        argv = ["report", "compare", str(insights), "--days", "7", "--result-event", LEAD]
        assert main([*argv, "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["current_window"] == {"start": str(day(21)), "end": str(day(27))}
        assert payload["changes"]["ctr"]["classification"] == "signal"
        assert payload["rules"]["min_link_clicks"] == 500

    def test_fatigue_human_output_shows_the_rules(
        self, insights: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["report", "fatigue", str(insights), "--currency", "PLN"]) == 0
        out = capsys.readouterr().out
        assert "own best" in out
        assert "700.00 PLN" in out

    def test_pacing_needs_exactly_one_budget(
        self, insights: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as missing:
            main(["report", "pacing", str(insights)])
        assert missing.value.code == 2
        assert "--daily-budget" in capsys.readouterr().err
        with pytest.raises(SystemExit) as zero:
            main(["report", "pacing", str(insights), "--daily-budget", "0"])
        assert zero.value.code == 2
        assert "must be positive" in capsys.readouterr().err

    def test_lifetime_pacing_needs_its_schedule(
        self, insights: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["report", "pacing", str(insights), "--lifetime-budget", "5000"]) == 2
        assert "--start and --end" in capsys.readouterr().err

    def test_unreadable_input_exits_2(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        bad = tmp_path / "bad.json"
        bad.write_text("{not json")
        assert main(["report", "compare", str(bad), "--days", "7"]) == 2
        assert "not valid JSON" in capsys.readouterr().err

    # The human output is what a person reads when the agent shows its work.
    # The --json tests above hold the numbers; these hold that each command
    # still prints them, with the rule beside them, instead of a traceback.

    def test_compare_human_output_names_the_windows_and_the_rule(
        self, insights: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        argv = ["report", "compare", str(insights), "--days", "7", "--result-event", LEAD]
        assert main([*argv, "--currency", "PLN"]) == 0
        out = capsys.readouterr().out
        assert f"current   {day(21)}" in out
        assert "noise band 10.0%" in out
        assert "signal" in out
        assert "in PLN" in out

    def test_daily_pacing_human_output(
        self, insights: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        argv = ["report", "pacing", str(insights), "--daily-budget", "100", "--currency", "PLN"]
        assert main(argv) == 0
        out = capsys.readouterr().out
        assert "Daily budget pacing" in out
        assert "100.00 PLN per day" in out
        assert "utilisation" in out

    def test_lifetime_pacing_human_output(
        self, insights: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        argv = [
            "report", "pacing", str(insights), "--lifetime-budget", "5000",
            "--start", str(day(0)), "--end", str(day(59)), "--currency", "PLN",
        ]  # fmt: skip
        assert main(argv) == 0
        out = capsys.readouterr().out
        assert "Lifetime budget pacing" in out
        assert "5000.00 PLN" in out
        assert "% of expected" in out

    def test_power_human_output_says_when_a_test_cannot_answer(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        argv = ["report", "power", "--baseline-rate", "0.02", "--units-per-day", "10"]
        assert main([*argv, "--days", "7"]) == 0
        assert "cannot detect even a doubling" in capsys.readouterr().out

    def test_power_human_output_gives_days_for_a_lift(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        argv = ["report", "power", "--baseline-rate", "0.05", "--units-per-day", "1000"]
        assert main([*argv, "--lift", "0.2", "--cells", "3"]) == 0
        out = capsys.readouterr().out
        assert "per comparison" in out
        assert "units per cell" in out


class TestPower:
    def test_a_textbook_sample_size(self) -> None:
        from meta_ads_agent.analysis.power import PowerInputs, sample_size_per_cell

        # 5% baseline, +20% relative, alpha 0.05 two-sided, power 0.8: the
        # standard two-proportion formula gives 8,155 per group.
        assert sample_size_per_cell(PowerInputs(0.05, 1000), 0.20) == 8155

    def test_more_cells_divide_alpha_and_need_more_volume(self) -> None:
        from meta_ads_agent.analysis.power import PowerInputs, sample_size_per_cell

        two = sample_size_per_cell(PowerInputs(0.05, 1000, cells=2), 0.2)
        three = sample_size_per_cell(PowerInputs(0.05, 1000, cells=3), 0.2)
        assert PowerInputs(0.05, 1000, cells=3).adjusted_alpha == 0.025
        assert three > two

    def test_the_detectable_lift_is_the_one_the_volume_supports(self) -> None:
        from meta_ads_agent.analysis.power import (
            PowerInputs,
            minimum_detectable_lift,
            sample_size_per_cell,
        )

        inputs = PowerInputs(0.05, 1000)
        lift = minimum_detectable_lift(inputs, 14)
        assert lift is not None
        assert sample_size_per_cell(inputs, lift) <= 14000
        assert sample_size_per_cell(inputs, lift * 0.95) > 14000

    def test_too_little_volume_cannot_detect_anything_worth_acting_on(self) -> None:
        from meta_ads_agent.analysis.power import PowerInputs, minimum_detectable_lift

        assert minimum_detectable_lift(PowerInputs(0.02, 10), 7) is None

    @pytest.mark.parametrize(
        ("rate", "units", "cells"), [(0, 100, 2), (1.2, 100, 2), (0.05, 0, 2), (0.05, 100, 1)]
    )
    def test_impossible_inputs_are_refused(self, rate: float, units: float, cells: int) -> None:
        from meta_ads_agent.analysis.power import PowerInputs

        with pytest.raises(ValidationError):
            PowerInputs(rate, units, cells)

    def test_the_command_says_when_a_test_cannot_answer(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        argv = ["report", "power", "--baseline-rate", "0.02", "--units-per-day", "10"]
        assert main([*argv, "--days", "7", "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["answerable"] is False
        assert payload["minimum_detectable_lift"] is None

    def test_the_command_gives_days_for_a_lift(self, capsys: pytest.CaptureFixture[str]) -> None:
        argv = ["report", "power", "--baseline-rate", "0.05", "--units-per-day", "1000"]
        assert main([*argv, "--lift", "0.2", "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["units_per_cell"] == 8155
        assert payload["days_needed"] == pytest.approx(8.155)


class TestRealExports:
    """1.0.1: what Meta's exports actually look like, as opposed to tidy fixtures."""

    def test_rows_at_two_levels_are_refused_rather_than_double_counted(self) -> None:
        campaign = [row(n, ad=None, adset=None) | {"campaign_id": "c1"} for n in range(14)]
        adsets = [row(n, ad=None, adset="s1") | {"campaign_id": "c1"} for n in range(14)]
        with pytest.raises(ValidationError, match="mixes adset, campaign rows"):
            compare_periods(rows(campaign + adsets), days=7)

    def test_a_level_can_be_chosen_from_a_mixed_export(self) -> None:
        campaign = [row(n, ad=None, adset=None) | {"campaign_id": "c1"} for n in range(14)]
        adsets = [row(n, ad=None, adset="s1") | {"campaign_id": "c1"} for n in range(14)]
        result = compare_periods(rows(campaign + adsets), days=7, level="campaign")
        assert result.current.spend == Decimal(700)  # not 1,400

    def test_pacing_refuses_a_mixed_export_too(self) -> None:
        mixed = [row(0, ad=None, adset=None) | {"campaign_id": "c1"}, row(0, ad="a")]
        with pytest.raises(ValidationError, match="mixes"):
            pace_daily(rows(mixed), daily_budget=Decimal(100))

    def test_a_day_without_actions_counts_as_zero_results(self) -> None:
        # Meta leaves `actions` out of a row with no actions that day.
        raw = [row(n) for n in range(14)]
        raw[3] = row(3, leads=None)
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        assert result.previous.results == Decimal(30)  # 6 days x 5
        assert result.changes["cpa"].classification != "unavailable"

    def test_an_export_with_no_actions_anywhere_still_reads_as_unknown(self) -> None:
        raw = [row(n, leads=None) for n in range(14)]
        result = compare_periods(rows(raw), days=7, result_event=LEAD)
        assert result.previous.results is None

    @pytest.mark.parametrize("field", ["spend", "impressions", "inline_link_clicks"])
    def test_a_null_metric_is_zero_not_a_rejected_file(self, field: str) -> None:
        (parsed,) = load_rows([row(0) | {field: None}])
        assert parsed.spend == (0 if field == "spend" else 100)
        assert parsed.impressions == (0 if field == "impressions" else 10000)

    def test_a_decline_exactly_at_the_threshold_has_a_start_date(self) -> None:
        # 2.0% -> 1.4% is exactly -30%.
        raw = [row(n, clicks=140 if n >= 21 else 200) for n in range(28)]
        ad = assess_fatigue(rows(raw), days=7, min_clicks=500, ctr_decline_pct=30).ad("ad-a")
        assert ad.declined
        assert ad.decline_started == day(21)
        assert ad.spend_since_decline == Decimal(700)

    def test_frequency_uses_the_window_rows_own_impressions(self) -> None:
        raw = [row(n) for n in range(28) if n != 25]  # a day missing from the dailies
        window = {
            "date_start": str(day(21)),
            "date_stop": str(day(27)),
            "impressions": "70000",
            "reach": "14000",
            "ad_id": "ad-a",
            "adset_id": "set-1",
        }
        ad = assess_fatigue(rows([*raw, window]), days=7, min_clicks=500).ad("ad-a")
        (frequency,) = [c for c in ad.conditions if c.name == "frequency"]
        assert frequency.value == Decimal(5)

    def test_pacing_refuses_an_end_before_its_start(self) -> None:
        with pytest.raises(ValidationError, match="before start"):
            pace_daily(
                rows([row(n) for n in range(7)]),
                daily_budget=Decimal(100),
                start=day(5),
                end=day(1),
            )

    def test_the_level_flag_reaches_the_command(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        campaign = [row(n, ad=None, adset=None) | {"campaign_id": "c1"} for n in range(14)]
        adsets = [row(n, ad=None, adset="s1") | {"campaign_id": "c1"} for n in range(14)]
        path = tmp_path / "mixed.json"
        path.write_text(json.dumps(campaign + adsets))
        assert main(["report", "compare", str(path), "--days", "7"]) == 2
        assert "--level" in capsys.readouterr().err
        argv = ["report", "compare", str(path), "--days", "7", "--level", "adset", "--json"]
        assert main(argv) == 0
        assert json.loads(capsys.readouterr().out)["current"]["spend"] == "700.00"


class TestNonFiniteInput:
    @pytest.mark.parametrize("value", ["NaN", "Infinity", "-inf"])
    def test_a_non_finite_action_value_is_refused(self, value: str) -> None:
        raw = row(1)
        raw["actions"] = [{"action_type": LEAD, "value": value}]
        with pytest.raises(ValidationError, match="finite"):
            Totals.of(rows([raw]), event=LEAD)

    def test_negative_spend_is_refused(self) -> None:
        with pytest.raises((ValidationError, ValueError)):
            rows([row(1, spend="-5")])

    @pytest.mark.parametrize(
        "argv",
        [
            ["--units-per-day", "nan", "--days", "10"],
            ["--units-per-day", "1000", "--days", "nan"],
            ["--units-per-day", "1000", "--lift", "nan"],
            ["--units-per-day", "inf", "--days", "10"],
        ],
    )
    def test_power_refuses_nan_and_inf(
        self, argv: list[str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = main(["report", "power", "--baseline-rate", "0.03", *argv])
        assert code != 0
        assert "nan" not in capsys.readouterr().out.lower()


def placement_rows(days: int = 14) -> list[dict[str, object]]:
    """Per day: feed 60 for 3 leads, stories 90 for 3, Messenger 5 for 1,
    Audience Network 10 for none. Over 14 days CPA is 20, 30 and 5, against
    2310 / 98 = 23.57 for the whole."""
    out: list[dict[str, object]] = []
    for n in range(days):
        for platform, position, spend, leads in (
            ("facebook", "feed", "60", 3),
            ("instagram", "story", "90", 3),
            ("messenger", "messenger_inbox", "5", 1),
            ("audience_network", "classic", "10", 0),
        ):
            r = row(n, spend=spend, clicks=100, leads=leads, ad=None)
            r.update(publisher_platform=platform, platform_position=position)
            if not leads:
                del r["actions"]
            out.append(r)
    return out


class TestPlacementBreakdown:
    def test_each_placement_is_indexed_against_the_whole(self) -> None:
        from meta_ads_agent.analysis import breakdown_by_placement

        result = breakdown_by_placement(rows(placement_rows()), result_event=LEAD)
        assert result.cost_metric == "cpa"
        assert result.total.spend == Decimal(2310)
        assert result.total.results == Decimal(98)
        by = {line.label: line for line in result.placements}
        assert by["facebook / feed"].cost == Decimal(20)
        assert by["facebook / feed"].reading == "cheaper"
        assert by["instagram / story"].reading == "costlier"
        assert by["instagram / story"].index == Decimal(30) / (Decimal(2310) / 98) * 100
        # 14 leads is under the 30-result floor: an index, not a finding.
        assert by["messenger / messenger_inbox"].reading == "insufficient"
        assert by["audience_network / classic"].reading == "unavailable"
        assert result.placements[0].label == "instagram / story"
        assert sum(line.spend_share_pct or 0 for line in result.placements) == 100

    def test_without_a_result_event_it_indexes_cpc_and_says_so(self) -> None:
        from meta_ads_agent.analysis import breakdown_by_placement

        result = breakdown_by_placement(rows(placement_rows()), min_clicks=100)
        assert result.cost_metric == "cpc"
        assert any("NO RESULT EVENT" in n for n in result.notes)
        assert any("change to test" in n for n in result.notes)

    def test_a_window_keeps_only_its_days(self) -> None:
        from meta_ads_agent.analysis import breakdown_by_placement

        result = breakdown_by_placement(rows(placement_rows()), days=7, result_event=LEAD)
        assert result.window.start == day(7)
        assert result.total.spend == Decimal(165 * 7)

    def test_rows_without_a_placement_are_refused(self) -> None:
        from meta_ads_agent.analysis import breakdown_by_placement

        mixed = [*placement_rows(1), row(0, ad=None)]
        with pytest.raises(ValidationError, match="no publisher_platform"):
            breakdown_by_placement(rows(mixed))

    def test_the_command_prints_the_rule_and_the_table(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = tmp_path / "placements.json"
        path.write_text(json.dumps({"data": placement_rows()}))
        argv = ["report", "breakdown", str(path), "--result-event", LEAD, "--currency", "PLN"]
        assert main(argv) == 0
        out = capsys.readouterr().out
        assert "CPA indexed to the whole at 100" in out
        assert "instagram / story" in out and "costlier" in out
        assert "in PLN" in out

        assert main([*argv, "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["cost_metric"] == "cpa"
        assert payload["placements"][0]["publisher_platform"] == "instagram"
        assert payload["placements"][0]["reading"] == "costlier"

    def test_the_command_refuses_an_export_without_placements(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = tmp_path / "plain.json"
        path.write_text(json.dumps({"data": [row(0)]}))
        assert main(["report", "breakdown", str(path)]) == 2
        assert "breakdowns=publisher_platform" in capsys.readouterr().err


PURCHASE = "offsite_conversion.fb_pixel_purchase"


def shop_row(
    n: int,
    *,
    spend: str = "50",
    clicks: int = 100,
    purchases: int = 2,
    value: str | None = "110.00",
    lpv: int | None = 80,
    video_3s: int | None = None,
    thruplays: int | None = None,
) -> dict[str, object]:
    """A shop's day: purchases with their value, landing page views, maybe video."""
    actions = [{"action_type": PURCHASE, "value": str(purchases)}]
    if lpv is not None:
        actions.append({"action_type": "landing_page_view", "value": str(lpv)})
    if video_3s is not None:
        actions.append({"action_type": "video_view", "value": str(video_3s)})
    out: dict[str, object] = {
        "date_start": str(day(n)),
        "date_stop": str(day(n)),
        "spend": spend,
        "impressions": "5000",
        "inline_link_clicks": str(clicks),
        "ad_id": "ad-a",
        "actions": actions,
    }
    if value is not None:
        out["action_values"] = [{"action_type": PURCHASE, "value": value}]
    if thruplays is not None:
        out["video_thruplay_watched_actions"] = [
            {"action_type": "video_view", "value": str(thruplays)}
        ]
    return out


class TestValueAndFunnelMetrics:
    """ROAS, landing page views and video rates, computed from sums (ADR-008)."""

    def test_roas_is_conversion_value_over_spend(self) -> None:
        totals = Totals.of(rows([shop_row(0), shop_row(1, value="40.00")]), event=PURCHASE)
        assert totals.revenue == Decimal("150.00")
        assert totals.roas == Decimal("1.5")

    def test_roas_is_unknown_without_action_values_not_zero(self) -> None:
        totals = Totals.of(rows([shop_row(0, value=None)]), event=PURCHASE)
        assert totals.revenue is None
        assert totals.roas is None

    def test_roas_needs_a_result_event(self) -> None:
        assert Totals.of(rows([shop_row(0)]), event=None).roas is None

    def test_a_day_without_action_values_counts_as_zero_value(self) -> None:
        totals = Totals.of(rows([shop_row(0), shop_row(1, value=None)]), event=PURCHASE)
        assert totals.revenue == Decimal("110.00")
        assert totals.roas == Decimal("1.1")

    def test_value_of_another_event_is_not_counted(self) -> None:
        raw = shop_row(0)
        raw["action_values"] = [{"action_type": "add_to_cart", "value": "999"}]
        assert Totals.of(rows([raw]), event=PURCHASE).revenue == 0

    def test_lpv_rate_is_landing_page_views_per_link_click(self) -> None:
        totals = Totals.of(rows([shop_row(0, lpv=80), shop_row(1, lpv=40)]), event=PURCHASE)
        assert totals.landing_page_views == 120
        assert totals.lpv_rate == Decimal(60)

    def test_lpv_is_unknown_when_the_export_never_carries_it(self) -> None:
        totals = Totals.of(rows([shop_row(0, lpv=None)]), event=PURCHASE)
        assert totals.landing_page_views is None
        assert totals.lpv_rate is None

    def test_hook_and_hold_rates(self) -> None:
        totals = Totals.of(rows([shop_row(0, video_3s=1500, thruplays=300)]), event=PURCHASE)
        assert totals.hook_rate == Decimal(30)  # 1500 / 5000 impressions
        assert totals.hold_rate == Decimal(20)  # 300 / 1500

    def test_an_image_ad_has_no_video_rates(self) -> None:
        totals = Totals.of(rows([shop_row(0)]), event=PURCHASE)
        assert totals.hook_rate is None
        assert totals.hold_rate is None

    def test_a_non_finite_conversion_value_is_refused(self) -> None:
        with pytest.raises(ValidationError, match="finite"):
            Totals.of(rows([shop_row(0, value="NaN")]), event=PURCHASE)

    def test_a_window_missing_the_signal_still_counts_zero_when_the_export_has_it(
        self,
    ) -> None:
        # LPV appears only in the previous window: the current one had none.
        raw = [shop_row(n, lpv=80 if n < 7 else None) for n in range(14)]
        result = compare_periods(rows(raw), days=7, result_event=PURCHASE)
        assert result.previous.landing_page_views == 560
        assert result.current.landing_page_views == 0
        assert result.changes["lpv_rate"].current == 0

    def test_compare_classifies_the_new_rates_with_the_right_floor(self) -> None:
        raw = [shop_row(n, lpv=80 if n < 7 else 50) for n in range(14)]
        result = compare_periods(rows(raw), days=7, result_event=PURCHASE)
        # 700 link clicks per window clears the 500 floor; 14 purchases do not clear 30.
        assert result.changes["lpv_rate"].classification == "signal"
        assert result.changes["roas"].classification == "insufficient"
        assert result.changes["revenue"].classification == "observed"
        assert result.changes["landing_page_views"].classification == "observed"
        assert result.changes["hook_rate"].classification == "unavailable"

    def test_the_old_metrics_are_unchanged(self) -> None:
        before = compare_periods(rows([row(n) for n in range(14)]), days=7, result_event=LEAD)
        assert before.current.cpa == Decimal(20)
        assert before.changes["roas"].classification == "unavailable"
        assert before.current.landing_page_views is None


class TestThresholds:
    """The user's own max CPA and min ROAS from brand.yaml (ADR-007's third category)."""

    def window(self, **kwargs: object) -> list[InsightRow]:
        return rows([shop_row(n, **kwargs) for n in range(14)])  # type: ignore[arg-type]

    def test_unset_thresholds_say_so(self) -> None:
        result = compare_periods(self.window(), days=7, result_event=PURCHASE)
        assert result.thresholds["max_cpa"].status == "not_set"
        assert result.thresholds["min_roas"].status == "not_set"
        assert result.thresholds["max_cpa"].current == Decimal(25)

    def test_cpa_within_and_breached(self) -> None:
        within = compare_periods(self.window(), days=7, result_event=PURCHASE, max_cpa=30)
        assert within.thresholds["max_cpa"].status == "within"
        breached = compare_periods(self.window(), days=7, result_event=PURCHASE, max_cpa=20)
        assert breached.thresholds["max_cpa"].status == "breached"
        assert breached.thresholds["max_cpa"].current == Decimal(25)

    def test_cpa_exactly_at_the_ceiling_is_within(self) -> None:
        result = compare_periods(self.window(), days=7, result_event=PURCHASE, max_cpa=25)
        assert result.thresholds["max_cpa"].status == "within"

    def test_roas_within_and_breached(self) -> None:
        # 110 value on 50 spend a day: 2.2x.
        ok = compare_periods(self.window(), days=7, result_event=PURCHASE, min_roas=2)
        assert ok.thresholds["min_roas"].status == "within"
        low = compare_periods(self.window(), days=7, result_event=PURCHASE, min_roas=2.5)
        assert low.thresholds["min_roas"].status == "breached"
        assert low.thresholds["min_roas"].current == Decimal("2.2")

    def test_roas_without_values_is_unavailable_not_breached(self) -> None:
        result = compare_periods(self.window(value=None), days=7, result_event=PURCHASE, min_roas=2)
        assert result.thresholds["min_roas"].status == "unavailable"

    def test_below_the_volume_floor_the_check_says_so(self) -> None:
        result = compare_periods(
            self.window(), days=7, result_event=PURCHASE, max_cpa=20, min_results=30
        )
        check = result.thresholds["max_cpa"]
        assert check.status == "breached"
        assert check.enough_volume is False
        assert check.settled is False
        enough = compare_periods(
            self.window(), days=7, result_event=PURCHASE, max_cpa=20, min_results=10
        )
        assert enough.thresholds["max_cpa"].enough_volume is True

    def test_spend_over_the_ceiling_with_no_results_is_settled(self) -> None:
        # 350 spent, zero purchases, ceiling 40: the first purchase would cost 350+.
        result = compare_periods(
            self.window(purchases=0, value=None), days=7, result_event=PURCHASE, max_cpa=40
        )
        check = result.thresholds["max_cpa"]
        assert (check.status, check.settled, check.current) == ("breached", True, None)

    def test_no_results_under_the_ceiling_is_unavailable(self) -> None:
        result = compare_periods(
            self.window(purchases=0, value=None), days=7, result_event=PURCHASE, max_cpa=400
        )
        assert result.thresholds["max_cpa"].status == "unavailable"

    def test_no_result_event_is_unavailable_never_settled(self) -> None:
        # Results unknown is not results zero: nothing can be settled.
        result = compare_periods(self.window(), days=7, max_cpa=1)
        assert result.thresholds["max_cpa"].status == "unavailable"
        assert result.thresholds["max_cpa"].settled is False


class TestThresholdsInTheCommand:
    @pytest.fixture
    def files(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv("META_ADS_WORKSPACE", raising=False)
        (tmp_path / "shop.json").write_text(json.dumps({"data": [shop_row(n) for n in range(14)]}))
        (tmp_path / "zero.json").write_text(
            json.dumps({"data": [shop_row(n, purchases=0, value=None) for n in range(14)]})
        )
        brand = yaml.safe_load(
            (Path(__file__).parents[1] / "skills/meta-ads-core/assets/brand.yaml").read_text()
        )
        brand["thresholds"]["max_cpa_display"] = 20.0
        brand["thresholds"]["min_roas"] = 2.5
        (tmp_path / "brand.yaml").write_text(yaml.safe_dump(brand))
        return tmp_path

    def argv(self, files: Path, name: str) -> list[str]:
        return [
            "report", "compare", str(files / name), "--days", "7",
            "--result-event", PURCHASE, "--brand-file", str(files / "brand.yaml"),
        ]  # fmt: skip

    def test_json_carries_the_checks_and_the_new_totals(
        self, files: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main([*self.argv(files, "shop.json"), "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["thresholds"]["max_cpa"] == {
            "limit": "20.0000",
            "current": "25.0000",
            "status": "breached",
            "enough_volume": False,
            "settled": False,
        }
        assert payload["thresholds"]["min_roas"]["status"] == "breached"
        assert payload["current"]["roas"] == "2.2000"
        assert payload["current"]["lpv_rate_pct"] == "80.0000"
        assert payload["current"]["hook_rate_pct"] is None
        assert payload["changes"]["roas"]["classification"] == "insufficient"

    def test_human_output_states_the_rule_and_the_volume(
        self, files: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main([*self.argv(files, "shop.json"), "--currency", "PLN"]) == 0
        out = capsys.readouterr().out
        assert "max CPA   20.00 PLN: BREACHED at 25.00 PLN" in out
        assert "min ROAS  2.50x: BREACHED at 2.20x" in out
        assert "not yet evidence" in out
        assert "roas" in out
        assert "hook_rate" not in out  # not in this export, so not printed

    def test_human_output_for_spend_with_no_results(
        self, files: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main([*self.argv(files, "zero.json"), "--currency", "PLN"]) == 0
        out = capsys.readouterr().out
        assert "350.00 PLN spent with no results" in out
        assert "no conversion value in the export" in out

    def test_no_thresholds_print_nothing_extra(
        self, files: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        argv = ["report", "compare", str(files / "shop.json"), "--days", "7"]
        assert main([*argv, "--result-event", PURCHASE]) == 0
        out = capsys.readouterr().out
        assert "max CPA" not in out
        assert "min ROAS" not in out
