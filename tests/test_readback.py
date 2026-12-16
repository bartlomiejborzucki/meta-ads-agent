"""``verify``, the run log (``record change | test | limit``) and offer economics.

The case behind ``verify``: an ad set planned for Feed and Stories was built
with no ``publisher_platforms`` in its targeting, and delivered on automatic
placements for four days. Every call had succeeded; only a field-by-field
read-back would have shown it.
"""

from __future__ import annotations

import datetime as _dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from conftest import plan_dict
from meta_ads_agent.cli.main import main
from meta_ads_agent.mcp_calls import compile_calls
from meta_ads_agent.models.brand import Offer, UnitEconomics
from meta_ads_agent.models.plan import CampaignPlanDocument
from meta_ads_agent.models.state import CampaignState, Change, Limit
from meta_ads_agent.readback import against_before, against_plan, parse_entities, same
from meta_ads_agent.state.store import StateStore
from meta_ads_agent.workspace import Workspace

SLUG = "acme-webinar"
FEED_AND_STORIES = ["facebook_feed", "facebook_stories", "instagram_stories"]


def manual_plan() -> dict[str, Any]:
    raw = plan_dict()
    raw["campaign"]["ad_sets"][0]["placements"] = {
        "mode": "manual",
        "positions": list(FEED_AND_STORIES),
    }
    return raw


def planned_targeting(raw: dict[str, Any]) -> dict[str, Any]:
    doc = CampaignPlanDocument.model_validate(raw)
    call = next(c for c in compile_calls(doc).calls if c.tool == "ads_create_ad_set")
    return dict(json.loads(call.args["targeting"]))


def ad_set_read(targeting: dict[str, Any], **extra: Any) -> dict[str, Any]:
    """An ad set as ads_get_ad_entities returns it: strings for numbers, targeting as JSON."""
    return {
        "id": "201",
        "name": "PL broad 25-55",
        "targeting": json.dumps(targeting),
        "daily_budget": "7000",
        "optimization_goal": "OFFSITE_CONVERSIONS",
        "billing_event": "IMPRESSIONS",
        "promoted_object": {"pixel_id": "1234567890", "custom_event_type": "LEAD"},
        "effective_status": "ACTIVE",
        **extra,
    }


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Workspace:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("META_ADS_WORKSPACE", raising=False)
    workspace = Workspace.at(tmp_path / ".meta-ads")
    workspace.create()
    plan = workspace.plan_file(SLUG)
    plan.parent.mkdir(parents=True)
    plan.write_text(yaml.safe_dump(manual_plan()), encoding="utf-8")
    return workspace


def save(path: Path, payload: Any) -> str:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


def json_out(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    return dict(json.loads(capsys.readouterr().out))


class TestAgainstPlan:
    def test_placements_left_out_of_the_spec_block(self) -> None:
        raw = manual_plan()
        targeting = planned_targeting(raw)
        # What happened: the spec went out without any placement key.
        sent = {k: v for k, v in targeting.items() if k != "publisher_platforms"}
        sent = {k: v for k, v in sent.items() if not k.endswith("_positions")}
        found = against_plan(
            CampaignPlanDocument.model_validate(raw), parse_entities([ad_set_read(sent)])
        )
        missing = {d.field for d in found if d.kind == "missing" and d.severity == "error"}
        assert "targeting.publisher_platforms" in missing
        assert "targeting.facebook_positions" in missing
        assert "targeting.instagram_positions" in missing

    def test_the_read_as_meta_writes_it_matches(self) -> None:
        raw = manual_plan()
        targeting = planned_targeting(raw)
        # Meta's own additions, and positions in another order, are not differences.
        targeting["facebook_positions"] = list(reversed(targeting["facebook_positions"]))
        targeting["targeting_automation"] = {"advantage_audience": 0}
        targeting["brand_safety_content_filter_levels"] = ["FACEBOOK_STANDARD"]
        found = against_plan(
            CampaignPlanDocument.model_validate(raw),
            parse_entities({"data": [ad_set_read(targeting)]}),
        )
        assert found == []

    def test_a_different_budget_is_an_error(self) -> None:
        raw = manual_plan()
        read = ad_set_read(planned_targeting(raw), daily_budget="9000")
        found = against_plan(CampaignPlanDocument.model_validate(raw), parse_entities(read))
        assert [(d.field, d.kind) for d in found] == [("daily_budget", "different")]
        assert "7000" in str(found[0]) and "9000" in str(found[0])

    def test_an_extra_platform_is_a_difference(self) -> None:
        raw = manual_plan()
        targeting = planned_targeting(raw)
        targeting["publisher_platforms"] = [*targeting["publisher_platforms"], "threads"]
        found = against_plan(
            CampaignPlanDocument.model_validate(raw), parse_entities(ad_set_read(targeting))
        )
        assert [(d.field, d.kind) for d in found] == [
            ("targeting.publisher_platforms", "different")
        ]

    def test_placements_on_an_automatic_plan_are_shown_not_blocking(self) -> None:
        raw = plan_dict()
        targeting = planned_targeting(raw)
        targeting["publisher_platforms"] = ["facebook"]
        found = against_plan(
            CampaignPlanDocument.model_validate(raw), parse_entities(ad_set_read(targeting))
        )
        assert [(d.kind, d.severity) for d in found] == [("unplanned", "warning")]

    def test_an_ad_set_not_in_the_read_is_missing(self) -> None:
        raw = manual_plan()
        other = ad_set_read(planned_targeting(raw), name="someone else's", id="999")
        found = against_plan(CampaignPlanDocument.model_validate(raw), parse_entities(other))
        assert [(d.field, d.kind, d.severity) for d in found] == [("ad set", "missing", "error")]


class TestAgainstBefore:
    def before(self) -> dict[str, Any]:
        return ad_set_read(planned_targeting(manual_plan()), end_time="2026-12-16T00:00:00+0100")

    def test_only_the_intended_field_changed(self) -> None:
        after = {**self.before(), "end_time": "2026-12-23T00:00:00+0100"}
        after["effective_status"] = "PENDING_REVIEW"  # review after an edit is not a change
        found = against_before(
            parse_entities(self.before()), parse_entities(after), intended={"end_time"}
        )
        assert found == []

    def test_a_targeting_edit_that_dropped_the_rest(self) -> None:
        before = self.before()
        # Meant to change the ages; sent only the ages, so the placements went.
        after = {
            **before,
            "targeting": json.dumps({"geo_locations": {"countries": ["PL"]}, "age_min": 30}),
        }
        found = against_before(
            parse_entities(before), parse_entities(after), intended={"targeting.age_min"}
        )
        dropped = {d.field for d in found if d.kind == "dropped" and d.severity == "error"}
        assert {"targeting.publisher_platforms", "targeting.age_max"} <= dropped

    def test_an_intended_change_that_did_not_happen_is_a_warning(self) -> None:
        found = against_before(
            parse_entities(self.before()), parse_entities(self.before()), intended={"end_time"}
        )
        assert [(d.kind, d.severity) for d in found] == [("unchanged", "warning")]


class TestSame:
    @pytest.mark.parametrize(
        ("expected", "actual"),
        [
            (7000, "7000"),
            ("2026-12-16T00:00:00+01:00", "2026-12-16T00:00:00+0100"),
            (["feed", "story"], ["story", "feed"]),
            ({"id": "1"}, {"id": "1", "name": "buyers"}),
        ],
    )
    def test_same_values_in_meta_formatting(self, expected: Any, actual: Any) -> None:
        assert same(expected, actual)

    def test_a_shorter_list_is_not_the_same(self) -> None:
        assert not same(["feed", "story"], ["feed"])


def indexed(value: Any) -> Any:
    """Every list as ``{"0": ..., "1": ...}``, the way the live read wrote them."""
    if isinstance(value, list):
        return {str(i): indexed(item) for i, item in enumerate(value)}
    if isinstance(value, dict):
        return {k: indexed(v) for k, v in value.items()}
    return value


def connector_answer(*rows: dict[str, Any]) -> dict[str, Any]:
    """``ads_get_ad_entities`` as the connector answered in 2026-12: rows as a JSON string."""
    return {"ad_entities": json.dumps(list(rows)), "client_conversation_id": "x"}


AUTOMATIC_EXTRAS = {
    "page_types": ["desktopfeed", "instagramstream", "instagramprofilefeed", "threadsstream"],
    "effective_publisher_platforms": ["facebook", "instagram", "audience_network", "threads"],
    "effective_facebook_positions": ["feed", "story", "facebook_reels", "profile_feed"],
    "effective_instagram_positions": ["stream", "story", "reels", "profile_feed"],
    "effective_threads_positions": ["threads_stream"],
    "effective_device_platforms": ["mobile", "desktop"],
    "dt_consolidation_state": ["v2"],
}
MANUAL_EXTRAS = {
    "page_types": ["desktopfeed", "instagramstory", "mobilefeed", "mobile-fb-story"],
    "effective_publisher_platforms": ["facebook", "instagram"],
    "effective_facebook_positions": ["feed", "story"],
    "effective_instagram_positions": ["story"],
    "effective_device_platforms": ["mobile", "desktop"],
    "dt_consolidation_state": ["v2"],
    "targeting_optimization": "expansion_all",
}


class TestTheConnectorsShapes:
    """What the live read of 2026-12 looked like; ids and names here are made up."""

    def live_ad_set(self, targeting: dict[str, Any], **extra: Any) -> dict[str, Any]:
        return {
            "id": "201",
            "name": "PL broad 25-55",
            "status": "ACTIVE",
            "effective_status": "ACTIVE",
            "targeting": indexed(targeting),
            "daily_budget": {"value": "70", "unit": "PLN", "formatted": "PLN70.00"},
            "optimization_goal": "OFFSITE_CONVERSIONS",
            "billing_event": "IMPRESSIONS",
            "promoted_object": {"pixel_id": "1234567890", "custom_event_type": "LEAD"},
            **extra,
        }

    def test_the_answer_as_saved_matches_the_plan(self) -> None:
        raw = manual_plan()
        targeting = {**planned_targeting(raw), **MANUAL_EXTRAS}
        # The read carries location types the plan did not send.
        targeting["geo_locations"] = {
            "countries": ["PL"],
            "location_types": ["frequently_in", "home", "recent"],
        }
        found = against_plan(
            CampaignPlanDocument.model_validate(raw),
            parse_entities(connector_answer(self.live_ad_set(targeting))),
        )
        assert found == []

    def test_a_location_type_meta_added_is_not_a_difference(self) -> None:
        from meta_ads_agent.readback import _without_meta_additions

        sent = {"countries": ["PL"], "location_types": ["home", "recent"]}
        held = {"countries": ["PL"], "location_types": ["frequently_in", "home", "recent"]}
        assert same(sent, _without_meta_additions("geo_locations", sent, held))
        # One that was sent and is gone still is.
        gone = {"countries": ["PL"], "location_types": ["frequently_in", "home"]}
        assert not same(sent, _without_meta_additions("geo_locations", sent, gone))

    def test_automatic_placements_read_back_without_placement_keys(self) -> None:
        raw = manual_plan()
        targeting = planned_targeting(raw)
        sent = {k: v for k, v in targeting.items() if k != "publisher_platforms"}
        sent = {k: v for k, v in sent.items() if not k.endswith("_positions")}
        # effective_* lists every placement, yet nothing was restricted.
        read = parse_entities(connector_answer(self.live_ad_set({**sent, **AUTOMATIC_EXTRAS})))
        found = against_plan(CampaignPlanDocument.model_validate(raw), read)
        assert {d.field for d in found if d.kind == "missing"} == {
            "targeting.publisher_platforms",
            "targeting.facebook_positions",
            "targeting.instagram_positions",
        }
        from meta_ads_agent.readback import placements_of

        assert placements_of(read.ad_sets[0]["targeting"]) == ["automatic"]

    def test_effective_keys_on_an_automatic_plan_are_not_reported(self) -> None:
        raw = plan_dict()
        targeting = {**planned_targeting(raw), **AUTOMATIC_EXTRAS}
        found = against_plan(
            CampaignPlanDocument.model_validate(raw),
            parse_entities(connector_answer(self.live_ad_set(targeting))),
        )
        assert found == []

    def test_a_placement_edit_changes_only_what_follows_from_it(self) -> None:
        base = {"geo_locations": {"countries": ["PL"]}, "age_min": 25, "age_max": 55}
        base["custom_audiences"] = [{"id": 301, "name": "visitors"}, {"id": 302, "name": "viewers"}]
        placed = {
            "publisher_platforms": ["facebook", "instagram"],
            "facebook_positions": ["feed", "story"],
            "instagram_positions": ["story"],
            "device_platforms": ["mobile", "desktop"],
        }
        before = connector_answer(self.live_ad_set({**base, **AUTOMATIC_EXTRAS}))
        after = connector_answer(self.live_ad_set({**base, **placed, **MANUAL_EXTRAS}))
        found = against_before(parse_entities(before), parse_entities(after), intended=set(placed))
        assert found == []
        # The same edit, having also dropped the audiences, is still caught.
        lost = {k: v for k, v in base.items() if k != "custom_audiences"}
        after = connector_answer(self.live_ad_set({**lost, **placed, **MANUAL_EXTRAS}))
        found = against_before(parse_entities(before), parse_entities(after), intended=set(placed))
        assert [(d.field, d.kind) for d in found] == [("targeting.custom_audiences", "dropped")]

    def test_the_campaign_stop_time_follows_the_ad_set_end_time(self) -> None:
        def read(day: str) -> dict[str, Any]:
            return connector_answer(
                {
                    "id": "101",
                    "name": "Acme",
                    "effective_status": "ACTIVE",
                    "daily_budget": {"value": "40", "unit": "PLN", "formatted": "PLN40.00"},
                    "stop_time": f"2026-12-{day}T23:59:00+0100",
                },
                self.live_ad_set({"age_min": 25}, end_time=f"2026-12-{day}T23:59:00+0100"),
            )

        before, after = parse_entities(read("10")), parse_entities(read("20"))
        assert (len(after.campaigns), len(after.ad_sets)) == (1, 1)
        assert after.campaigns[0]["daily_budget"] == "4000"
        assert against_before(before, after, intended={"end_time"}) == []
        # Without an end-date edit, a moved stop_time is a difference.
        found = against_before(before, after, intended={"daily_budget"})
        assert ("stop_time", "different") in {(d.field, d.kind) for d in found}

    def test_a_budget_in_display_units_uses_the_accounts_offset(self) -> None:
        row = self.live_ad_set({}, daily_budget={"value": "5000", "unit": "JPY"})
        assert parse_entities(row).ad_sets[0]["daily_budget"] == "5000"
        assert parse_entities(row, currency_offset=100).ad_sets[0]["daily_budget"] == "500000"

    def test_a_budget_in_an_unknown_currency_stays_as_read(self) -> None:
        money = {"value": "40", "unit": "XX1"}
        row = self.live_ad_set({}, daily_budget=money)
        assert parse_entities(row).ad_sets[0]["daily_budget"] == money

    def test_a_wrapped_read_that_is_not_json_is_refused(self) -> None:
        with pytest.raises(ValueError, match="wrapped read is not JSON"):
            parse_entities({"ad_entities": "[{broken"})

    def test_an_ad_read_with_only_its_status_and_creative(self) -> None:
        read = parse_entities(
            connector_answer(
                {"id": "401", "name": "angle-a", "effective_status": "PAUSED", "creative_id": "9"}
            )
        )
        assert [ad["id"] for ad in read.ads] == ["401"]


class TestVerifyCommand:
    def test_exit_one_with_the_difference_named(
        self, project: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        read = save(tmp_path / "read.json", [ad_set_read({"geo_locations": {"countries": ["PL"]}})])
        code = main(["verify", read, "--plan", str(project.plan_file(SLUG)), "--json"])
        payload = json_out(capsys)
        assert code == 1
        assert payload["ok"] is False
        assert "targeting.publisher_platforms" in {d["field"] for d in payload["differences"]}

    def test_record_keeps_the_read_in_state(
        self, project: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        StateStore(project).save_state(CampaignState(slug=SLUG, ad_account_id="act_1234567890"))
        targeting = planned_targeting(manual_plan())
        rows = [
            ad_set_read(targeting, learning_stage_info={"status": "FAIL"}),
            {"id": "401", "adset_id": "201", "name": "angle-a", "effective_status": "PAUSED"},
        ]
        read = save(tmp_path / "read.json", {"data": rows})
        code = main(["verify", read, "--plan", str(project.plan_file(SLUG)), "--record", SLUG])
        assert code == 0, capsys.readouterr().out
        readback = StateStore(project).load_state(SLUG).readback
        assert readback is not None
        assert sorted(readback.placements["201"]) == [
            "facebook:feed",
            "facebook:story",
            "instagram:story",
        ]
        assert readback.learning == {"201": "FAIL"}
        assert readback.ads_status == {"401": "PAUSED"}

    def test_a_money_budget_is_scaled_by_the_accounts_offset(
        self, project: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        targeting = planned_targeting(manual_plan())
        money = {"value": "70", "unit": "PLN", "formatted": "PLN70.00"}
        row = ad_set_read(targeting, daily_budget=money)
        read = save(tmp_path / "read.json", connector_answer(row))
        plan = str(project.plan_file(SLUG))
        # By the built-in table, 70 PLN is the plan's 7000 minor units.
        assert main(["verify", read, "--plan", plan]) == 0
        capsys.readouterr()
        # An account offset that differs from the table scales the plan and the read alike.
        account = tmp_path / "account.yaml"
        account.write_text(
            "id: act_1234567890\ncurrency: PLN\ncurrency_offset: 1000\n", encoding="utf-8"
        )
        code = main(["verify", read, "--plan", plan, "--account-file", str(account)])
        assert code == 0, capsys.readouterr().out

    def test_one_mode_at_a_time(self, project: Workspace, tmp_path: Path) -> None:
        read = save(tmp_path / "read.json", [ad_set_read({})])
        assert main(["verify", read]) == 2
        assert main(["verify", read, "--plan", "p.yaml", "--before", read]) == 2

    def test_unreadable_input(self, project: Workspace, tmp_path: Path) -> None:
        bad = tmp_path / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        assert main(["verify", str(bad), "--plan", str(project.plan_file(SLUG))]) == 2
        assert (
            main(["verify", save(tmp_path / "e.json", [{"name": "no id"}]), "--before", str(bad)])
            == 2
        )


class TestRunLog:
    @pytest.fixture
    def launched(self, project: Workspace) -> Workspace:
        StateStore(project).save_state(
            CampaignState(
                slug=SLUG,
                ad_account_id="act_1234567890",
                activated=True,
                activated_at=_dt.datetime(2026, 11, 30, 9, 0, tzinfo=_dt.UTC),
            )
        )
        return project

    def test_changes_split_delivery_into_periods(
        self, launched: Workspace, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert (
            main(
                [
                    "record",
                    "change",
                    SLUG,
                    "--what",
                    "placements",
                    "--entity",
                    "201",
                    "--before",
                    "automatic",
                    "--after",
                    "feeds and stories",
                    "--at",
                    "2026-12-04T21:27:00+01:00",
                    "--resets-learning",
                ]
            )
            == 0
        )
        assert (
            main(
                [
                    "record",
                    "change",
                    SLUG,
                    "--what",
                    "ad 02 paused",
                    "--at",
                    "2026-12-04T00:57:00+01:00",
                ]
            )
            == 0
        )
        capsys.readouterr()
        assert main(["state", SLUG, "--json"]) == 0
        payload = json_out(capsys)
        periods = payload["periods"]
        assert [p["opened_by"] for p in periods] == ["launch", "ad 02 paused", "placements on 201"]
        assert periods[0]["end"] == periods[1]["start"]
        assert periods[-1]["end"] is None
        assert payload["changes"][1]["resets_learning"] is True

    def test_a_change_needs_an_offset(self, launched: Workspace) -> None:
        assert main(["record", "change", SLUG, "--what", "budget", "--at", "2026-12-04T21:27"]) == 2

    def test_a_test_keeps_its_rule(self, launched: Workspace) -> None:
        rule = "3 or more orders by 2026-12-20: starts with 07"
        assert (
            main(
                [
                    "record",
                    "test",
                    SLUG,
                    "--name",
                    "graphic 08",
                    "--rule",
                    rule,
                    "--entity",
                    "408",
                    "--decide-on",
                    "2026-12-20",
                ]
            )
            == 0
        )
        assert main(["record", "test", SLUG, "--name", "graphic 08", "--rule", "2 orders"]) == 1
        assert main(["record", "test", SLUG, "--name", "graphic 08", "--outcome", "4 orders"]) == 0
        (test,) = StateStore(launched).load_state(SLUG).tests
        assert (test.rule, test.outcome, test.decide_on) == (
            rule,
            "4 orders",
            _dt.date(2026, 12, 20),
        )

    def test_a_new_test_needs_a_rule(self, launched: Workspace) -> None:
        assert main(["record", "test", SLUG, "--name", "nothing decided"]) == 2

    def test_limits_are_set_and_updated_by_name(self, launched: Workspace) -> None:
        args = ["record", "limit", SLUG, "--name", "Q1 revenue", "--unit", "PLN"]
        assert main([*args, "--ceiling", "10000", "--stop-at", "9000"]) == 0
        assert main([*args, "--check-on", "2027-01-08", "2027-01-11"]) == 0
        (limit,) = StateStore(launched).load_state(SLUG).limits
        assert (limit.ceiling, limit.stop_at, len(limit.check_on)) == (10000, 9000, 2)
        assert main([*args, "--stop-at", "12000"]) == 2

    def test_the_run_log_does_not_need_a_matching_plan(self, launched: Workspace) -> None:
        # Changed after launch, the plan no longer matches - which is what is being recorded.
        launched.plan_file(SLUG).write_text(yaml.safe_dump(plan_dict()), encoding="utf-8")
        assert main(["record", "change", SLUG, "--what", "end_time"]) == 0

    def test_two_sessions_keep_both_changes(self, launched: Workspace) -> None:
        store = StateStore(launched)
        first, second = store.load_state(SLUG), store.load_state(SLUG)
        first.changes.append(Change(what="budget", at=_dt.datetime(2026, 12, 6, tzinfo=_dt.UTC)))
        store.flush(first)
        second.changes.append(
            Change(what="end_time", at=_dt.datetime(2026, 12, 10, tzinfo=_dt.UTC))
        )
        second.limits.append(Limit(name="print run", ceiling=300, unit="copies"))
        store.flush(second)
        merged = store.load_state(SLUG)
        assert [c.what for c in merged.changes] == ["budget", "end_time"]
        assert [x.name for x in merged.limits] == ["print run"]

    def test_state_without_a_launch_has_no_launch_period(self) -> None:
        state = CampaignState(slug=SLUG, ad_account_id="act_1234567890")
        assert state.periods() == []
        state.changes.append(Change(what="budget", at=_dt.datetime(2026, 12, 6, tzinfo=_dt.UTC)))
        assert [p.opened_by for p in state.periods()] == ["budget"]


class TestOfferEconomics:
    def test_margin_is_price_less_costs_and_fee(self) -> None:
        economics = UnitEconomics(
            currency="PLN",
            price=Decimal("55"),
            costs={"printing": Decimal("14.20"), "shipping (estimate)": Decimal("9.99")},
            fee_pct=Decimal("1.9"),
        )
        assert economics.fee == Decimal("1.05")
        assert economics.margin == Decimal("29.76")

    def test_negative_cost_refused(self) -> None:
        with pytest.raises(ValueError, match="cannot be negative"):
            UnitEconomics(currency="PLN", price=Decimal("55"), costs={"refund": Decimal("-1")})

    def test_new_plan_states_the_break_even(
        self, project: Workspace, capsys: pytest.CaptureFixture[str]
    ) -> None:
        offer = {
            "name": "Granice",
            "landing_page": "https://acme.example.com/book",
            "audience": "readers",
            "problem": "p",
            "outcome": "o",
            "economics": {"currency": "PLN", "price": "55", "costs": {"printing": "15"}},
            "ceilings": ["revenue limit 10,000 PLN a quarter"],
            "decision_rules": ["cost per order above 33 PLN for 3 days: change the graphic"],
        }
        Offer.model_validate(offer)
        (project.root / "offers").mkdir(exist_ok=True)
        (project.root / "offers" / "granice.yaml").write_text(yaml.safe_dump(offer), "utf-8")
        code = main(
            [
                "new-plan",
                "--slug",
                "granice",
                "--offer",
                "granice",
                "--objective",
                "OUTCOME_SALES",
                "--budget",
                "40",
                "--currency",
                "PLN",
                "--countries",
                "PL",
                "--account",
                "act_1234567890",
                "--page-id",
                "1111111111",
                "--image-hash",
                "abc123def456",
                "--copy",
                str(self._copy(project)),
                "--json",
            ]
        )
        assert code == 0, capsys.readouterr()
        notes = " ".join(json_out(capsys)["notes"])
        assert "margin per order 40.00 PLN" in notes
        assert "no max_cpa_display" in notes

    @staticmethod
    def _copy(project: Workspace) -> Path:
        path = project.root / "copy.yaml"
        variants = [{"angle": "proof", "primary_text": "A reader wrote...", "headline": "Granice"}]
        path.write_text(yaml.safe_dump(variants), encoding="utf-8")
        return path


class TestUtmId:
    def test_utm_id_takes_a_meta_macro(self) -> None:
        from meta_ads_agent.models.brand import UtmConvention
        from meta_ads_agent.naming import utm_params

        convention = UtmConvention(source="{{site_source_name}}", id="{{campaign.id}}")
        tokens: dict[str, str | None] = {"offer": "granice", "date": "2026-11-30", "variant": "07"}
        params = utm_params(convention, {}, tokens, where="x")
        assert params["utm_source"] == "{{site_source_name}}"
        assert params["utm_id"] == "{{campaign.id}}"


class TestExpiringCopy:
    def test_a_dated_sentence_past_its_day_warns(self) -> None:
        from meta_ads_agent.validation import validate_plan

        raw = plan_dict()
        raw["campaign"]["ad_sets"][0]["ads"][0]["creative"]["variants"][0]["expires"] = "2026-01-01"
        report = validate_plan(CampaignPlanDocument.model_validate(raw), check_assets=False)
        assert "copy.expired" in {f.code for f in report.warnings}

    def test_a_future_date_is_silent(self) -> None:
        from meta_ads_agent.validation import validate_plan

        raw = plan_dict()
        raw["campaign"]["ad_sets"][0]["ads"][0]["creative"]["variants"][0]["expires"] = "2999-01-01"
        report = validate_plan(CampaignPlanDocument.model_validate(raw), check_assets=False)
        assert "copy.expired" not in {f.code for f in report.warnings}


class TestHumanOutput:
    def test_state_shows_the_run_log(
        self, project: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        StateStore(project).save_state(
            CampaignState(
                slug=SLUG,
                ad_account_id="act_1234567890",
                activated=True,
                activated_at=_dt.datetime(2026, 11, 30, 9, 0, tzinfo=_dt.UTC),
            )
        )
        main(["record", "change", SLUG, "--what", "end_time", "--before", "16.12",
              "--after", "23.12", "--keeps-learning"])  # fmt: skip
        main(["record", "test", SLUG, "--name", "08 alone", "--rule", "3+ orders: keep",
              "--decide-on", "2026-12-20", "--outcome", "4 orders"])  # fmt: skip
        main(["record", "limit", SLUG, "--name", "Q1 revenue", "--ceiling", "10000",
              "--stop-at", "9000", "--unit", "PLN", "--check-on", "2027-01-08"])  # fmt: skip
        read = save(tmp_path / "read.json", [ad_set_read(planned_targeting(manual_plan()))])
        assert main(["verify", read, "--plan", str(project.plan_file(SLUG)), "--record", SLUG]) == 0
        capsys.readouterr()
        main(["state", SLUG])
        out = capsys.readouterr().out
        for expected in ("Changes (1)", "learning kept", "Periods (2)", "after launch",
                         "08 alone", "outcome: 4 orders", "pause at 9000.0 PLN",
                         "Last read-back", "facebook:feed"):  # fmt: skip
            assert expected in out, expected

    def test_verify_names_what_is_wrong(
        self, project: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        before = ad_set_read(planned_targeting(manual_plan()), end_time="2026-12-16T00:00:00+0100")
        after = {**before, "daily_budget": "9000"}
        code = main(
            [
                "verify",
                save(tmp_path / "a.json", after),
                "--before",
                save(tmp_path / "b.json", before),
                "--intended",
                "end_time",
            ]
        )
        out = capsys.readouterr().out
        assert code == 1
        assert "daily_budget differs" in out
        assert "end_time was meant to change and did not" in out
