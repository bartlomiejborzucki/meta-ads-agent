# Insights input for `meta-ads-agent report`

`report compare`, `report fatigue` and `report pacing` read one JSON file of
insights rows. They never contact Meta: the agent reads insights through the
official MCP, writes the rows to a file, and passes the path.

## Shape

Either a list of rows, or an object with the rows under `data` - the shape the
Marketing API's Insights edge returns:

```json
{
  "data": [
    {
      "date_start": "2026-09-01",
      "date_stop": "2026-09-01",
      "campaign_id": "120210000000001",
      "adset_id": "120210000000045",
      "ad_id": "120210000000123",
      "ad_name": "angle-a-time-saved",
      "spend": "100.00",
      "impressions": "10000",
      "reach": "8200",
      "inline_link_clicks": "180",
      "actions": [
        {"action_type": "offsite_conversion.fb_pixel_lead", "value": "6"}
      ]
    }
  ]
}
```

| Field | Needed for | Notes |
| --- | --- | --- |
| `date_start`, `date_stop` | everything | ISO dates. **One day per row** (`time_increment=1`); multi-day rows are ignored except as described for `reach` below |
| `spend` | everything | display amount in the account currency, as Meta returns it - not minor units |
| `impressions` | rates | |
| `inline_link_clicks` | CTR, CPC, CVR, fatigue | link clicks, **not** clicks (all). `link_clicks` is accepted as a synonym |
| `actions` | results, CVR, CPA | results are the `value` of the action whose `action_type` is `--result-event`. Meta leaves `actions` out of a day with none, so once any row in the export carries `actions`, a row without them counts as zero. Only an export with no `actions` anywhere makes results unknown |
| `results` | results, when there are no `actions` | a plain count, if the agent already has one |
| `action_values` | revenue, ROAS | the conversion value of the `--result-event` action type, in the account currency. Request it alongside `actions`. Without it anywhere in the export, revenue and ROAS are unknown, not zero |
| `actions` with `landing_page_view` | landing page views, LPV rate | LPV rate is landing page views per link click, in percent. Unknown unless some row of the export carries a `landing_page_view` action |
| `actions` with `video_view`, `video_thruplay_watched_actions` | hook rate, hold rate | hook rate is 3-second video views (`video_view`) over impressions; hold rate is ThruPlays over 3-second views, both in percent. An export with no video (an image ad) leaves them unknown |
| `ad_id`, `adset_id`, `campaign_id` | fatigue (ad and ad set), coverage notes | |
| `ad_name`, `adset_name`, `campaign_name` | display only | |
| `publisher_platform`, `platform_position` | breakdown | from `breakdowns=publisher_platform,platform_position`; `breakdown` needs `publisher_platform` on every row |
| `reach` | fatigue frequency | only from a row whose dates cover **exactly** the current window - see below |

Once any row of an export carries one of the optional signals above, a row
without it counts as zero for that day, the same rule as `actions`.

Numbers may be strings or JSON numbers, and `null` in `spend`,
`impressions` or `inline_link_clicks` is read as zero. Unknown fields are
ignored.

## One level at a time

A row's level is the most specific id it carries: `ad_id`, else `adset_id`,
else `campaign_id`, else the account. An export holding a campaign's rows
**and** its ad sets' rows describes the same spend twice, so `compare` and
`pacing` refuse a mixed export and name the levels in it; `--level` picks
one. `fatigue` always uses ad rows.

A placement breakdown splits each row into one per placement, so an export
holding both placement rows and plain rows counts the same spend twice.
`breakdown` refuses one; keep a placement query in its own file.

## Why reach needs its own row

Reach is unique people. The person reached on Monday and again on Tuesday is
one person, so daily reach cannot be summed into a window's reach, and a
frequency computed that way is too low by an unknowable amount. For the
fatigue frequency condition, add one more row per ad with `date_start` and
`date_stop` spanning the current window (the same query without
`time_increment`). Without it the condition is reported as `unknown`.

## From the official MCP

Meta does not publish the response schema of its MCP insights tools, so this
project cannot promise their field names match the Marketing API's. The
metrics are the same; when names differ, map them onto the fields above
rather than guessing. That mapping has not yet been checked against a live
session - see the README's "Never run against Meta".

## Thresholds

The rules come from `brand.yaml` under `thresholds` when a workspace or
`--brand-file` provides one, and from the defaults otherwise. Every result
prints the rules it used.

| Threshold | Default | Used by |
| --- | --- | --- |
| `noise_band_pct` | 10 | compare: a rate change smaller than this is `noise` |
| `min_clicks_for_decision` | 500 | compare (CTR, CPC), fatigue (each window) |
| `min_conversions_for_decision` | 30 | compare (results, CVR, CPA) |
| `ctr_decline_pct_for_fatigue` | 30 | fatigue: the CTR condition |
| `target_frequency_ceiling` | not set | fatigue: the frequency condition; `unknown` until set |
| `max_cpa_display` | not set | compare: the current window's CPA against it - `within`, `breached`, `unavailable` or `not_set`. Spend above it with no results is `breached` and `settled`: the first result would cost more than the ceiling |
| `min_roas` | not set | compare: the current window's ROAS against it, with the same statuses. Needs `action_values` |

Each threshold check also says whether the window met `min_conversions_for_decision`
(`enough_volume`). Below the floor a breach is arithmetic, not yet evidence; the
check reports where the number stands and leaves the decision to the user.
