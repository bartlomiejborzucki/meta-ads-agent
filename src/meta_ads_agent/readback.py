"""What Meta holds, compared with what was meant to be there.

A campaign was built on 2026-11-30 with an ad set named for Feed and Stories.
The targeting sent carried neither ``publisher_platforms`` nor any
``*_positions``, so Meta delivered it on automatic placements - profile feeds,
Reels, Explore, Threads - for four days before anyone looked. Every call had
succeeded. Only reading the ad set back, field by field, would have shown it.

Two comparisons, both offline. The agent reads the objects through the MCP
(``ads_get_ad_entities`` with ``targeting``, budgets, ``end_time``) and saves
the JSON; this module never calls Meta.

``against_plan``    after a build: every value the plan sets must be on the
                    account. A planned field Meta does not hold is an error,
                    not a warning - the user approved the plan, not what
                    survived the trip.
``against_before``  after an edit: ``targeting`` replaces the whole spec, so
                    an edit that meant to change one key can drop the rest.
                    Only the keys the edit was meant to change may differ.

The comparison is of values, not of Meta's formatting: ``"4000"`` equals
``4000``, list order does not matter, and Meta may add keys of its own to a
targeting spec without that being a difference - except placements, where
an added restriction is one.
"""

from __future__ import annotations

import datetime as _dt
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from meta_ads_agent.errors import CurrencyError
from meta_ads_agent.mcp_calls import compile_calls
from meta_ads_agent.models.plan import CampaignPlanDocument
from meta_ads_agent.models.state import CampaignState, Readback
from meta_ads_agent.money import offset_for
from meta_ads_agent.validation.account import AccountContext

# Ad set fields compared besides targeting, as the read returns them.
_AD_SET_FIELDS = (
    "daily_budget",
    "lifetime_budget",
    "start_time",
    "end_time",
    "optimization_goal",
    "billing_event",
    "bid_strategy",
    "bid_amount",
    "promoted_object",
)
_CAMPAIGN_FIELDS = ("objective", "daily_budget", "lifetime_budget", "spend_cap", "stop_time")
# Fields that change without anyone editing them: review, delivery, learning.
_VOLATILE = frozenset(
    {
        "effective_status",
        "configured_status",
        "updated_time",
        "created_time",
        "learning_stage_info",
        "issues_info",
        "recommendations",
        "budget_remaining",
        "review_feedback",
        "insights",
        "name",
        "id",
        "campaign_id",
        "adset_id",
        "account_id",
    }
)
# plan-calls argument -> the field a read returns.
_CAMPAIGN_ARGS = {
    "objective": "objective",
    "campaign_daily_budget": "daily_budget",
    "campaign_lifetime_budget": "lifetime_budget",
    "campaign_spend_cap": "spend_cap",
    "campaign_stop_time": "stop_time",
}


# Targeting keys Meta computes from the rest of the spec. A placement edit
# rewrites every ``effective_*`` list and ``page_types`` (seen 2026-12), and an
# edit under Advantage+ Audience came back with ``targeting_optimization``
# that was never sent. They follow the edit; they are not part of it.
_DERIVED_TARGETING = frozenset(
    {
        "page_types",
        "targeting_optimization",
        "dt_consolidation_state",
        "expanded_implicit_custom_audiences",
    }
)
# A campaign's ``stop_time`` moved with its ad set's ``end_time`` (2026-12).
_FOLLOWS = {"end_time": frozenset({"stop_time"})}


def _is_derived(key: str) -> bool:
    return key.startswith("effective_") or key in _DERIVED_TARGETING


def _is_placement_key(key: str) -> bool:
    if key.startswith("effective_"):
        return False
    return key == "publisher_platforms" or key.endswith("_positions")


@dataclass(frozen=True, slots=True)
class Difference:
    """One field that is not what it should be.

    ``kind``: ``missing`` (planned, not on the account), ``different``,
    ``unplanned`` (on the account, not in the plan), ``dropped`` and
    ``added`` (an edit removed or introduced a key it was not meant to), and
    ``unchanged`` (an edit meant to change it, and it did not).
    """

    entity: str
    field: str
    kind: str
    expected: Any = None
    actual: Any = None
    severity: str = "error"

    def __str__(self) -> str:
        what = {
            "missing": "planned but not on the account",
            "different": "differs",
            "unplanned": "on the account but not in the plan",
            "dropped": "was there before the edit and is gone",
            "added": "appeared with the edit, which was not meant to add it",
            "unchanged": "was meant to change and did not",
        }.get(self.kind, self.kind)
        line = f"{self.entity}: {self.field} {what}"
        if self.kind in ("different", "missing", "dropped"):
            line += f" - expected {_show(self.expected)}"
        if self.kind == "different":
            line += f", found {_show(self.actual)}"
        elif self.kind in ("unplanned", "added"):
            line += f" - found {_show(self.actual)}"
        return line

    def as_dict(self) -> dict[str, Any]:
        return {
            "entity": self.entity,
            "field": self.field,
            "kind": self.kind,
            "severity": self.severity,
            "expected": self.expected,
            "actual": self.actual,
        }


def _show(value: Any) -> str:
    if value is None:
        return "nothing"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return repr(value)


# -- reading ----------------------------------------------------------------
@dataclass(slots=True)
class Entities:
    campaigns: list[dict[str, Any]]
    ad_sets: list[dict[str, Any]]
    ads: list[dict[str, Any]]

    def by_id(self) -> dict[str, dict[str, Any]]:
        return {str(e["id"]): e for e in (*self.campaigns, *self.ad_sets, *self.ads) if e.get("id")}


_WRAPPERS = ("ad_entities", "data", "campaigns", "ad_sets", "adsets", "ads")
# What only one level of the hierarchy carries, for a read that names no level.
_AD_SET_MARKS = ("targeting", "end_time", "optimization_goal", "billing_event")
_CAMPAIGN_MARKS = ("objective", "stop_time", "buying_type", "special_ad_categories")
_AD_MARKS = ("adset_id", "creative", "creative_id")


def _as_lists(value: Any) -> Any:
    """Lists the connector returned as ``{"0": ..., "1": ...}``, as lists again.

    The live read of 2026-12 gave ``"publisher_platforms": {"0": "facebook",
    "1": "instagram"}`` and the same for every list in ``targeting``; the
    draft read of the same ad set gave real lists.
    """
    if isinstance(value, list):
        return [_as_lists(item) for item in value]
    if isinstance(value, dict):
        if value and all(isinstance(k, str) and k.isdigit() for k in value):
            order = sorted(value, key=int)
            if [int(k) for k in order] == list(range(len(order))):
                return [_as_lists(value[k]) for k in order]
        return {k: _as_lists(v) for k, v in value.items()}
    return value


def _minor_units(value: Any, currency_offset: int | None) -> Any:
    """A money object (``{"value": "40", "unit": "PLN"}``) as minor units.

    A read gives budgets in display units with the currency; ``plan-calls``
    sends minor units. The account's own offset, when known, outranks the table.
    """
    if not isinstance(value, dict) or not {"value", "unit"} <= set(value):
        return value
    if set(value) - {"value", "unit", "formatted"}:
        return value
    amount = _number(value["value"])
    if amount is None or not isinstance(value["unit"], str):
        return value
    try:
        offset = currency_offset or offset_for(value["unit"])
    except CurrencyError:
        # An unknown currency stays as read: a guessed scale is a 100x error.
        return value
    minor = amount * offset
    return str(int(minor)) if minor == minor.to_integral_value() else str(minor)


def parse_entities(raw: Any, *, currency_offset: int | None = None) -> Entities:
    """Campaigns, ad sets and ads from a saved read, in whatever wrapping it came.

    Accepts one object, a list, ``{"data": [...]}``, an object whose lists sit
    under ``campaigns`` / ``ad_sets`` / ``adsets`` / ``ads``, and the connector's
    own answer, ``{"ad_entities": "<JSON>"}``. ``targeting`` and
    ``promoted_object`` may be JSON strings, as Meta's tools pass them. Lists
    written as index-keyed objects and budgets written as money objects are
    read as the lists and minor units they stand for.
    """
    rows: list[Any] = []

    def collect(value: Any) -> None:
        if isinstance(value, str) and value.lstrip()[:1] in ("[", "{"):
            try:
                value = json.loads(value)
            except ValueError as exc:
                raise ValueError(f"a wrapped read is not JSON: {exc}") from exc
        if isinstance(value, list):
            for item in value:
                collect(item)
        elif isinstance(value, dict):
            nested = [k for k in _WRAPPERS if k in value]
            if nested and "id" not in value:
                for key in nested:
                    collect(value[key])
            else:
                rows.append(value)

    collect(raw)
    out = Entities([], [], [])
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        entity = dict(row)
        for key in ("targeting", "promoted_object"):
            if isinstance(entity.get(key), str):
                try:
                    entity[key] = json.loads(entity[key])
                except ValueError as exc:
                    raise ValueError(f"{key} of {entity['id']} is not JSON: {exc}") from exc
        entity = {k: _minor_units(_as_lists(v), currency_offset) for k, v in entity.items()}
        kind = str(entity.get("entity_type") or entity.get("level") or "").lower()
        if kind in ("ad_set", "adset") or (not kind and any(m in entity for m in _AD_SET_MARKS)):
            out.ad_sets.append(entity)
        elif kind == "campaign" or (
            not kind
            and any(m in entity for m in _CAMPAIGN_MARKS)
            and not any(m in entity for m in _AD_MARKS)
        ):
            out.campaigns.append(entity)
        elif kind == "ad" or any(m in entity for m in _AD_MARKS):
            out.ads.append(entity)
    if not (out.campaigns or out.ad_sets or out.ads):
        raise ValueError(
            "no campaign, ad set or ad with an id in the input. Save what "
            "ads_get_ad_entities returned, with targeting requested for ad sets"
        )
    return out


# -- comparing ----------------------------------------------------------------
def _number(value: Any) -> Decimal | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    if isinstance(value, str):
        try:
            return Decimal(value.strip())
        except InvalidOperation:
            return None
    return None


def _instant(value: Any) -> _dt.datetime | None:
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        parsed = _dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def same(expected: Any, actual: Any, *, exact: bool = False) -> bool:
    """Whether *actual* holds *expected*.

    Objects: every key of *expected* with a matching value; with *exact*,
    no other keys either. Lists: the same length, each item matched by a
    different item, in any order. Numbers and numeric strings compare as
    numbers, timestamps as instants.
    """
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        if exact and set(actual) != set(expected):
            return False
        return all(k in actual and same(v, actual[k], exact=exact) for k, v in expected.items())
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return False
        remaining = list(actual)
        for item in expected:
            for index, candidate in enumerate(remaining):
                if same(item, candidate, exact=exact):
                    del remaining[index]
                    break
            else:
                return False
        return True
    left, right = _number(expected), _number(actual)
    if left is not None and right is not None:
        return left == right
    when, then = _instant(expected), _instant(actual)
    if when is not None and then is not None:
        return when == then
    return bool(expected == actual)


def _label(kind: str, entity: dict[str, Any] | None, fallback: str) -> str:
    if entity is None:
        return f"{kind} {fallback}"
    name = entity.get("name")
    return f"{kind} {entity['id']}" + (f" ({name})" if name else "")


def _match(
    plan_ref: str,
    name: str,
    pool: list[dict[str, Any]],
    state: CampaignState | None,
) -> dict[str, Any] | None:
    """The read entity for a plan element: by the id state recorded, else by name."""
    recorded = state.by_plan_ref(plan_ref) if state else None
    if recorded is not None:
        return next((e for e in pool if str(e["id"]) == recorded.id), None)
    named = [e for e in pool if e.get("name") == name]
    return named[0] if len(named) == 1 else None


def _decoded(value: Any) -> Any:
    if isinstance(value, str) and value[:1] in "[{":
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def against_plan(
    doc: CampaignPlanDocument,
    entities: Entities,
    *,
    state: CampaignState | None = None,
    account: AccountContext | None = None,
) -> list[Difference]:
    """Every value the plan sets, checked against what Meta holds.

    The expected values are the arguments ``plan-calls`` would send, so a
    plan and its read-back are compared in one vocabulary.
    """
    calls = compile_calls(doc, account=account, state=state)
    differences: list[Difference] = []

    campaign_call = next(c for c in calls.calls if c.tool == "ads_create_campaign")
    if entities.campaigns:
        campaign = _match("campaign", doc.campaign.name, entities.campaigns, state)
        if campaign is None and len(entities.campaigns) == 1:
            campaign = entities.campaigns[0]
        label = _label("campaign", campaign, repr(doc.campaign.name))
        if campaign is None:
            differences.append(Difference(label, "campaign", "missing", doc.campaign.name))
        else:
            for arg, field in _CAMPAIGN_ARGS.items():
                if arg in campaign_call.args:
                    differences += _field(label, field, campaign_call.args[arg], campaign)

    set_calls = [c for c in calls.calls if c.tool == "ads_create_ad_set"]
    for index, (plan_set, call) in enumerate(zip(doc.campaign.ad_sets, set_calls, strict=True)):
        ref = f"ad_sets[{index}]"
        found = _match(ref, plan_set.name, entities.ad_sets, state)
        label = _label("ad set", found, repr(plan_set.name))
        if found is None:
            differences.append(
                Difference(
                    label,
                    "ad set",
                    "missing",
                    plan_set.name,
                    severity="error" if entities.ad_sets else "warning",
                )
            )
            continue
        expected = json.loads(call.args["targeting"])
        actual = found.get("targeting")
        if not isinstance(actual, dict):
            differences.append(Difference(label, "targeting", "missing", expected))
        else:
            for key, value in expected.items():
                if key not in actual:
                    differences.append(Difference(label, f"targeting.{key}", "missing", value))
                elif not same(value, _without_meta_additions(key, value, actual[key])):
                    differences.append(
                        Difference(label, f"targeting.{key}", "different", value, actual[key])
                    )
            if plan_set.placements.mode == "automatic":
                # Whether Meta lists every platform for automatic placements
                # is not settled here, so this is shown, not blocking.
                for key in sorted(k for k in actual if _is_placement_key(k)):
                    differences.append(
                        Difference(
                            label,
                            f"targeting.{key}",
                            "unplanned",
                            None,
                            actual[key],
                            severity="warning",
                        )
                    )
        for field in _AD_SET_FIELDS:
            if field in call.args and field != "targeting":
                differences += _field(label, field, _decoded(call.args[field]), found)

        for ad_index, plan_ad in enumerate(plan_set.ads):
            ad_ref = f"{ref}.ads[{ad_index}]"
            ad = _match(ad_ref, plan_ad.name, entities.ads, state)
            if ad is None and entities.ads:
                differences.append(
                    Difference(
                        _label("ad", None, repr(plan_ad.name)), "ad", "missing", plan_ad.name
                    )
                )
    return differences


def _without_meta_additions(key: str, expected: Any, actual: Any) -> Any:
    """*actual* less what Meta adds to a list that was sent shorter.

    ``location_types`` sent as ``["home", "recent"]`` read back as
    ``["frequently_in", "home", "recent"]`` (2026-12). Every value sent is
    still required; the one Meta added is not a difference.
    """
    if key != "geo_locations" or not isinstance(expected, dict) or not isinstance(actual, dict):
        return actual
    sent, held = expected.get("location_types"), actual.get("location_types")
    if not isinstance(sent, list) or not isinstance(held, list):
        return actual
    if not all(item in held for item in sent):
        return actual
    return {**actual, "location_types": [item for item in held if item in sent]}


def _field(label: str, field: str, expected: Any, entity: dict[str, Any]) -> list[Difference]:
    if field not in entity or entity[field] in (None, ""):
        return [Difference(label, field, "missing", expected)]
    if not same(expected, entity[field]):
        return [Difference(label, field, "different", expected, entity[field])]
    return []


def against_before(
    before: Entities,
    after: Entities,
    *,
    intended: set[str],
) -> list[Difference]:
    """What an edit changed, against what it was meant to change.

    *intended* names the fields the edit was for: a top-level field
    (``end_time``) or a targeting key (``publisher_platforms``, also written
    ``targeting.publisher_platforms``). Any other difference is an error;
    an intended field that did not change is a warning - the edit may be
    staged in a draft and not yet published.
    """
    wanted = {i.removeprefix("targeting.") for i in intended}
    follows = {key for field in wanted for key in _FOLLOWS.get(field, ())}
    differences: list[Difference] = []
    later = after.by_id()
    seen_intended: set[str] = set()
    for entity_id, old in before.by_id().items():
        new = later.get(entity_id)
        kind = "ad set" if "targeting" in old else "ad" if "adset_id" in old else "campaign"
        label = _label(kind, old, entity_id)
        if new is None:
            differences.append(Difference(label, kind, "dropped", entity_id, severity="warning"))
            continue
        pairs: list[tuple[str, str, Any, Any]] = []
        keys = (set(old) | set(new)) - _VOLATILE - {"targeting"}
        pairs += [(k, k, old.get(k), new.get(k)) for k in sorted(keys)]
        if "targeting" in old or "targeting" in new:
            t_old = old.get("targeting") or {}
            t_new = new.get("targeting") or {}
            pairs += [
                (k, f"targeting.{k}", t_old.get(k), t_new.get(k))
                for k in sorted(set(t_old) | set(t_new))
                if not _is_derived(k)
            ]
        for key, shown, was, now in pairs:
            if key in follows and key not in wanted:
                continue
            changed = not (was is None and now is None) and (
                was is None or now is None or not same(was, now, exact=True)
            )
            if key in wanted:
                if changed:
                    seen_intended.add(key)
                continue
            if not changed:
                continue
            if now is None:
                differences.append(Difference(label, shown, "dropped", was))
            elif was is None:
                differences.append(Difference(label, shown, "added", None, now))
            else:
                differences.append(Difference(label, shown, "different", was, now))
    for key in sorted(wanted - seen_intended):
        differences.append(Difference("the edit", key, "unchanged", severity="warning"))
    return differences


# -- the snapshot kept in state -------------------------------------------------
def placements_of(targeting: dict[str, Any]) -> list[str]:
    """``['automatic']``, or each platform with its positions (``facebook:feed``)."""
    platforms = targeting.get("publisher_platforms")
    if not platforms:
        return ["automatic"]
    out: list[str] = []
    for platform in platforms:
        positions = targeting.get(f"{platform}_positions")
        if positions:
            out += [f"{platform}:{p}" for p in positions]
        else:
            out.append(f"{platform}:all")
    return out


def snapshot(entities: Entities) -> Readback:
    """The facts a later read is compared with: statuses, placements, end dates, learning."""
    readback = Readback()
    for ad in entities.ads:
        status = ad.get("effective_status") or ad.get("status")
        if status:
            readback.ads_status[str(ad["id"])] = str(status)
    for ad_set in entities.ad_sets:
        key = str(ad_set["id"])
        targeting = ad_set.get("targeting")
        if isinstance(targeting, dict):
            readback.placements[key] = placements_of(targeting)
        if ad_set.get("end_time"):
            readback.end_time[key] = str(ad_set["end_time"])
        learning = ad_set.get("learning_stage_info")
        if isinstance(learning, dict) and learning.get("status"):
            readback.learning[key] = str(learning["status"])
    return readback
