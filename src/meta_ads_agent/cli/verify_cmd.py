"""``meta-ads-agent verify`` - is what Meta holds what was meant?

Two comparisons of a saved read (``ads_get_ad_entities``, with ``targeting``
for ad sets) - see :mod:`meta_ads_agent.readback`:

  verify READ.json --plan plan.yaml           after a build or a publish
  verify AFTER.json --before BEFORE.json \\
         --intended publisher_platforms       after an edit

``--record SLUG`` also keeps what was read - ad statuses, placements, end
dates, learning status - in the campaign's state, for the next read to be
compared with. Nothing is sent to Meta.

Exit codes:
  0  everything planned (or nothing unintended) - warnings may still be shown
  1  a planned value is missing or different, or the edit changed something
     it was not meant to
  2  an input could not be read
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from meta_ads_agent.cli.output import echo, emit_json, fail, heading, warn
from meta_ads_agent.cli.validate_cmd import load_account, read_plan
from meta_ads_agent.errors import MetaAdsAgentError
from meta_ads_agent.models.state import CampaignState
from meta_ads_agent.readback import (
    Difference,
    Entities,
    against_before,
    against_plan,
    parse_entities,
    snapshot,
)
from meta_ads_agent.state.store import StateStore
from meta_ads_agent.workspace import Workspace


def _read(path: str, currency_offset: int | None = None) -> Entities | None:
    try:
        raw = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        return parse_entities(raw, currency_offset=currency_offset)
    except (OSError, ValueError) as exc:
        fail(f"cannot read {path}: {exc}")
        return None


def run_verify(
    read_path: str,
    *,
    plan_path: str | None = None,
    before_path: str | None = None,
    intended: str | None = None,
    account_path: str | None = None,
    record: str | None = None,
    as_json: bool = False,
) -> int:
    if bool(plan_path) == bool(before_path):
        fail("give exactly one of --plan (after a build) or --before (after an edit)")
        return 2
    if intended and not before_path:
        fail("--intended goes with --before: it names what the edit was meant to change")
        return 2
    after = _read(read_path)
    if after is None:
        return 2

    workspace = Workspace.locate(required=False)
    store = StateStore(workspace)
    state: CampaignState | None = None
    slug = record
    differences: list[Difference]

    if plan_path:
        doc = read_plan(Path(plan_path).expanduser())
        if doc is None:
            return 2
        if workspace.exists and store.state_exists(doc.slug):
            try:
                state = store.load_state(doc.slug)
            except MetaAdsAgentError as exc:
                fail(str(exc))
                return 2
        try:
            account = load_account(account_path, workspace, doc.ad_account_id)
        except MetaAdsAgentError as exc:
            fail(str(exc))
            return 2
        if account is not None and account.currency_offset:
            # Budgets come back in display units; the account's own offset
            # outranks the built-in table.
            reread = _read(read_path, account.currency_offset)
            if reread is None:
                return 2
            after = reread
        differences = against_plan(doc, after, state=state, account=account)
        mode = "plan"
    else:
        assert before_path is not None
        before = _read(before_path)
        if before is None:
            return 2
        wanted = {k.strip() for k in (intended or "").split(",") if k.strip()}
        if not wanted:
            warn("no --intended: every difference counts as unintended")
        differences = against_before(before, after, intended=wanted)
        mode = "before"

    recorded = False
    if slug:
        try:
            target = store.load_state(slug)
            target.readback = snapshot(after)
            store.flush(target)
            recorded = True
        except MetaAdsAgentError as exc:
            fail(f"not recorded: {exc}")
            return 2

    errors = [d for d in differences if d.severity == "error"]
    if as_json:
        payload: dict[str, Any] = {
            "mode": mode,
            "ok": not errors,
            "errors": len(errors),
            "warnings": len(differences) - len(errors),
            "differences": [d.as_dict() for d in differences],
            "recorded": recorded,
        }
        emit_json(payload)
        return 1 if errors else 0

    heading("Read-back against the plan" if mode == "plan" else "Read-back against before")
    counted = f"{len(after.campaigns)} campaign(s), {len(after.ad_sets)} ad set(s), "
    echo(f"  read       {counted}{len(after.ads)} ad(s)")
    if not differences:
        clean = "every planned value is on the account" if mode == "plan" else "nothing unintended"
        echo(f"  {clean}", "green")
    for difference in differences:
        colour = "red" if difference.severity == "error" else "yellow"
        echo(f"  {difference.severity.upper():<8} {difference}", colour)
    if recorded:
        echo(f"  recorded   the read in {slug}'s state")
    if errors:
        echo("")
        echo("  The account is not what was approved. Show these to the user before")
        echo("  anything else; fix them with an edit the user approves, then read back again.")
    return 1 if errors else 0
