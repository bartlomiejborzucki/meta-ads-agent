---
name: meta-ads-report
description: >-
  Read-only performance reporting for Meta (Facebook/Instagram) ads: equal-length
  period comparisons (last 7 days vs previous 7, last 30 vs previous 30, custom
  ranges), spend, CPM, CTR, CPC, results, cost per result, ROAS, frequency, and
  attribution-aware analysis. Use for "how did last week go", "compare the last
  seven days with the previous seven", "weekly report", "what happened to
  spend", or any performance question that is not a diagnosis.
---

# Performance reporting

Read-only. A user asking how last week went has not asked you to change
anything. Read `meta-ads-core` first.

<!-- shared:preflight start - generated from packaging/shared/preflight.md by scripts/sync_skill_blocks.py - edit there -->
## Preflight: two checks, kept separate

Independent questions; never let one answer stand in for the other.

**1. Meta's official Ads MCP - the execution layer.** Look for tools named
`ads_*` in this session. With none, nothing here can reach an account: say so
and help the user connect it - `connect-meta-mcp.md` under `references/` in the
`meta-ads-core` skill, or
<https://github.com/bartlomiejborzucki/meta-ads-agent/blob/master/skills/meta-ads-core/references/connect-meta-mcp.md>.
The local CLI does not replace it.

**2. The local `meta-ads-agent` CLI - optional, usually absent.** Assume it is
missing until this succeeds:

```bash
meta-ads-agent --version
```

"command not found" is the normal answer, not a fault. **Show no
`meta-ads-agent ...` command before that probe has succeeded** - a command that
fails at the user's prompt costs more than the step it saves. Say "that step
needs the optional CLI, which is not installed here" and carry on.

The MCP alone covers audits, reporting, Ad Library research, previews,
tracking, creative, optimisation and the changes that follow - and, as of
2026-11-04, media upload and every creative format; `.meta-ads/` files can be
written directly from the templates in `meta-ads-core`'s `assets/`. Only
these need the CLI: plan validation (so campaign builds), the `report`
arithmetic (which has a by-hand route), and uploading a local file in a host
without Meta's upload app (a public URL works without it).
<!-- shared:preflight end -->

For *why* something changed and what to do, use `meta-ads-optimize`. This skill
establishes what happened.

## A good report answers six questions

1. What happened?
2. What changed?
3. Why might it have changed?
4. What evidence supports that?
5. What should we look at next?
6. What action, if any, is justified?

Answer them in that order, and stop. A report that answers all six in a page is
more useful than one that dumps two hundred rows.

## Pull the data

```
ads_get_ad_entities                → metrics with filters, breakdowns, sorting,
                                     date ranges. The workhorse.
ads_insights_performance_trend     → how metrics moved over time
ads_insights_anomaly_signal        → Meta's own view of what deviated
ads_account_get_activity_logs      → whether a human changed something
```

Prefer one aggregated query with breakdowns over a loop of per-entity queries.
Meta rate-limits, and a loop over a large account will hit it.

Always check the activity log for the period. "Spend doubled" and "someone
raised the budget on Tuesday" are the same finding - and without the log you
would look for it in the creative.

## Sales: the shop's orders, not Meta's purchases

For a campaign that sells, the measure is **orders in the shop that came from
the ads**. Meta's purchase count is a model of them: in the first days of one
campaign Meta showed 5 purchases against 3 shop orders from the ads. Report
both, side by side, and compute the cost per order from the shop's count:

| | Meta | Shop |
| --- | --- | --- |
| Purchases / orders from ads | 5 | 3 |
| Cost per purchase / per order | 34.00 PLN | **56.67 PLN** |

The shop's count is the user's to give - from the order list, or a report
filtered on `utm_medium=paid_social`. That only works when the ads' links
carry UTMs that no organic link shares: the parameters in `meta-ads-core`'s
`brand.yaml` template (`utm_source={{site_source_name}}`,
`utm_term={{placement}}`, `utm_id={{campaign.id}}`, and `utm_medium=paid_social`
for ads alone). A Story or a bio link with the same `utm_medium` counts its
orders as the ads'. No shop count means no cost per order: say which number
the cost is computed from.

Also report, every time, **reach and frequency since launch**, not only for
the window: a frequency creeping towards 2 on a small reach is Meta returning
to the same people (9,520 people at 1.95 after 15 days, in one campaign).

## Periods between changes

A number that spans a change describes neither side of it. Where the
campaign's `state.json` records changes (the optional CLI lists the periods
between them), report each period on its own, with its boundaries; where it does
not, the activity log has the times. Align `report compare --boundary` to a
change, not to a calendar day.

## Compare equal-length periods

Last 7 days against the previous 7. Last 30 against the previous 30. Never 7
days against 9, and never a partial current period against a complete one -
today is incomplete and will always look worse.

State both ranges explicitly, in the account's timezone:

```
Current   2026-09-09 to 2026-09-15  (7 days)
Previous  2026-09-02 to 2026-09-08  (7 days)
Timezone  Europe/Warsaw
```

Watch for what makes a comparison unfair: a campaign that only ran for part of
one period, a budget changed mid-period, a paused ad set, a public holiday, a
period that spans a weekend differently. Say so rather than presenting the
delta as clean.

### The arithmetic

Equal windows, rates recomputed from sums, the noise band and the volume floors
are rules, not judgement, and easy to get quietly wrong by hand. When the
preflight found the local CLI, it computes all of them from saved insights
rows: [references/metrics-and-comparisons.md](references/metrics-and-comparisons.md)
has the command and what its labels mean. Report its labels as they are; the
*why* is still yours, from the activity log and breakdowns. With no CLI, follow
the same reference by hand and show the sums you computed rates from - this
skill needs nothing but the MCP.

## Attribution

Report which attribution window the numbers represent, where Meta exposes it.

**Never compare periods measured under different attribution settings.** If the
window changed, the comparison is not valid and the honest output is to say
that rather than to publish a delta.

Two more caveats worth stating when they apply:

- **Conversion lag.** Recent conversions are still arriving. The last few days
  of any window understate results, so a fresh period always looks worse than
  it will.
- **Modelled conversions.** Some reported conversions are statistical
  estimates, not observed events. Treat small differences in modelled numbers
  with more caution than the same difference in spend.

## Metrics, and what they depend on

| Metric | Read it for | Note |
| --- | --- | --- |
| Spend | always show it | context for every other number |
| Impressions, reach | delivery volume | reach is people, impressions are views |
| Frequency | impressions ÷ reach | saturation signal, not a fatigue verdict on its own |
| CPM | auction cost | rises with competition and with narrow audiences |
| Clicks, CTR | creative resonance | link clicks and all clicks are different metrics; say which |
| CPC | click efficiency | CPM ÷ CTR - so it moves when either does |
| Landing page views | whether clicks arrive | a gap against link clicks points at the page or at tracking |
| Results | the optimised event | name which event |
| Cost per result | efficiency | the number that usually matters |
| Conversion value, ROAS | revenue efficiency | only where value is passed |

**Do not derive a metric whose inputs are missing without saying so.** No
conversion value means no ROAS - report "not available", not a zero. A zero
reads as a result.

### Cost per follower

A follower goal is common and awkward to read back. As of 2026-11-04,
`ads_get_ad_entities` lists an `instagram_profile_follow_v2` field, but on
2026-11-03 `ads_get_field_context` returned nothing for follows or profile
visits on the account in question. So:

1. **Check the field first.** `ads_get_field_context` for
   `instagram_profile_follow_v2`. If it is there for this account and level,
   report it as FACT with its date range - and say it counts follows Meta
   attributes to the ads, which is not the same number as the profile's
   growth.
2. **Otherwise, estimate from the counter.** INTERPRETATION, never FACT:

   ```
   cost per follower ≈ spend ÷ (follower growth during the campaign
                                − organic growth expected over the same days)
   ```

   It needs the follower count on launch day and the organic growth before
   it, from `.meta-ads/campaigns/<slug>/baseline.yaml` (the
   `meta-ads-campaign` skill writes it at publish), and today's count from
   the user. *Heuristic, default 14 days:* take the organic rate from the 14
   days before launch, scaled to the campaign's length. Organic growth moves
   on its own - a viral post, a mention - so give a range, not a precise
   figure.

No baseline recorded means no estimate: say "not available - the launch-day
follower count was not recorded", and record it for the next campaign.

## Judging a campaign against its rules

Read results against what was decided before launch: the offer's
`decision_rules` and the tests in the campaign's state, each with its rule.
Quote the rule, then the number. Where no rule was written, say so rather than
inventing one in the report.

A run without an order is judged by arithmetic, not by its length - the
`meta-ads-optimize` skill has the calculation. And one proposed change per
report: two changes at once cannot be told apart afterwards.

## Volume before conclusions

`brand.yaml.thresholds.min_conversions_for_decision` and
`min_clicks_for_decision` are the user's own floors. Below them, a percentage
change is noise wearing a decimal point.

```
Ad set "PL retargeting": 3 results, previous period 5.
  -40% cost per result.
  INSUFFICIENT EVIDENCE - 3 results is below the 30-result floor. This
  difference is consistent with random variation.
```

Two conditions for calling a change real: it moved more than a noise band
(10-15% is a reasonable default for a rate metric), **and** it rests on enough
volume. Both. Either alone produces false alarms.

Always show spend next to a percentage. A 60% CPA increase on 40 PLN of spend
is not the same event as a 60% increase on 40,000 PLN, and the percentage looks
identical.

## Format

```markdown
# Last 7 days — Acme
2026-09-09 to 2026-09-15 vs 2026-09-02 to 2026-09-08 (Europe/Warsaw)
Attribution: 7-day click, 1-day view

## Headline
Spend 8,420.00 PLN (+12%). Leads 96 (-8%). Cost per lead 87.71 PLN (+22%).

## What changed
| | Current | Previous | Δ |
|---|---|---|---|
| Spend | 8,420.00 PLN | 7,520.00 PLN | +12% |
| Leads | 96 | 104 | -8% |
| Cost per lead | 87.71 PLN | 72.31 PLN | +22% |
| CPM | 41.20 PLN | 33.90 PLN | +22% |
| CTR | 1.42% | 1.44% | -1% |
| Frequency | 2.1 | 1.8 | +17% |

## Where it came from
Campaign "Acme | OUTCOME_LEADS" accounts for the whole increase.
CTR is flat while CPM rose 22% — the creative is holding, the auction cost is
not. (FACT: ads_get_ad_entities, campaign breakdown.)

## Changes made in the period
2026-09-10 — daily budget raised 5,000 → 7,000 PLN by <user>
(ads_account_get_activity_logs)

## Next
Whether the CPM rise is the budget increase pushing into a more expensive
audience, or a market-wide shift. `ads_insights_auction_ranking_benchmarks`
and `ads_insights_industry_benchmark` would separate those.

## Action
None yet. Diagnose before changing anything — use meta-ads-optimize.
```

## Things that are normal

- **A day's spend above the daily budget.** Meta paces a daily budget over the
  week (63 PLN on a 40 PLN budget on 2026-12-06). Report the week's total
  against seven days of budget, not the day.
- **No peer comparison.** `ads_insights_performance_vs_peers` and the auction
  ranking benchmarks returned no data for a small account in December 2026.
  Call them if they help; do not promise their result.

## Scheduled check-ins

A report that runs on a schedule (D+1, D+3, a weekly one) reads its rules when
it runs, not from the text of the task: the thresholds, the list of ads and the
limits change with every decision, and a task written on launch day is out of
date by the first one. The task says what to read and where to write the
result; the rules come from the workspace - the offer brief, `brand.yaml`, and
the campaign's state (tests, limits, changes). Each scheduled report is
read-only, puts its conclusion first, and ends with at most one question for
a decision.

## Discipline

- Read-only. No mutations, no exceptions.
- Label FACT / INTERPRETATION / RECOMMENDATION.
- Name the tool and the date range behind every number.
- Say "insufficient evidence" when it is.
- Do not invent benchmarks. `ads_insights_industry_benchmark` provides real
  ones; a number you recall is a number you made up.
- Do not bury the answer. Headline first.

Metric definitions and comparison mechanics:
[references/metrics-and-comparisons.md](references/metrics-and-comparisons.md).
