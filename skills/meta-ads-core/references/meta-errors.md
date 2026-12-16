# Meta error reference

Built from Meta's documented error codes and from failures encountered in
development. **Nothing here is invented** - if a code is not listed, say so
rather than guessing at its meaning.

When a call fails: show the code, the subcode, and Meta's message. Say which
stage failed and what already exists. Then decide whether a retry is safe.

## Retry rules

| Kind | Rule |
| --- | --- |
| Read | Retry with backoff, a few times at most. |
| Write | **Never retry blindly.** Query Meta for the object first. |

A timeout does not tell you whether Meta applied the write. Retrying a create
after a timeout is how duplicate campaigns appear. `meta-ads-agent state <slug>`
marks a recorded failure `retry_safe: false` for exactly this reason.

## Codes

### Transient - a read may be retried

| Code | Meaning | Do |
| --- | --- | --- |
| 1 | Unknown / transient API error | Back off, retry the read once or twice |
| 2 | Service temporarily unavailable | Back off |
| 4 | Application-level rate limit | Stop, wait, reduce request volume |
| 17 | User-level rate limit | Same, and batch more aggressively |
| 17 / subcode 2446079 | Too many calls from this ad account - reported after about 60 calls in a few minutes | Same; spread the calls out |
| 341 | Application limit reached | Wait; do not loop |
| 613 | Custom-level throttling | Slow down; reduce concurrency |
| 80000 | Business Use Case rate limit: Ads Insights, per ad account | Wait; the `X-Business-Use-Case-Usage` header says how long |
| 80003 | Business Use Case rate limit: Custom Audience | Same |
| 80004 | Business Use Case rate limit: Ads Management | Same |

Rate limiting means your query pattern is wrong. One aggregated query with
breakdowns beats a loop over entities.

### Blocked - do not retry

| Code | Meaning | Do |
| --- | --- | --- |
| 368 | Temporarily blocked for policy violations | Stop. Do not retry, not even a read. Investigate, and tell the user. |

"Temporarily" is about the block, not an invitation: retrying is how a
temporary block becomes a longer one.

### Authentication

| Code | Meaning | Do |
| --- | --- | --- |
| 102 | Session invalid | Re-authenticate. For MCP, reconnect the server. For the fallback, mint a new token. |
| 190 | Access token expired or invalid | Same. Never print the token while diagnosing this. |
| 200 | Permission denied | The token or session lacks a scope, or the user lacks a role on the account. Check `ads_management`. |
| 294 | Missing ads management permission | The user needs an admin role on the ad account. |

### Request and validation

| Code | Meaning | Do |
| --- | --- | --- |
| 100 | Invalid parameter | Read the subcode and message. The message often lists the supported fields - **that list outranks any local documentation**. |
| 100 / subcode 1487079 | Invalid budget | Usually a minor-unit mistake or below the account minimum. Check the currency offset. |
| 100 / subcode 1885183 | Invalid creative spec | A required field for the creative type is missing. |
| 100 / subcode 1487036 | Invalid targeting spec | Often `targeting` sent as an object where a JSON string is expected. |
| 100 / subcode 3858800 | "Cannot delete content that is in use" - deleting a creative an ad still uses, even a PAUSED one (reported 2026-11-19 by a third-party server's measured notes) | Not retryable. Delete or archive the ad first only if the user asked for that; otherwise leave the creative. |
| subcode 3858293 | "Image background generation feature is only available if you select a catalog" - `image_background_gen: OPT_IN` on a creative with no catalog (reported 2026-11-19, same source) | Send `OPT_OUT` for that feature, or build from a catalog. |
| 400 | Malformed request | Usually a shape problem, not a value problem. |
| 1443051 `ObjectStorySpecRedundant` | "Only one of image_url and image_hash ... video_data" - seen 2026-11-03 when `ads_create_ad` used a `creative_id` that `ads_create_creative` had made from an Instagram post (`source_instagram_media_id`) | Pass the post **inline** in `ads_create_ad`'s `creative`: `source_instagram_media_id`, `instagram_user_id`, `call_to_action`. That worked on the same post. |
| 2446307 | Campaign spend cap below the minimum - seen 2026-11-03 for a PLN cap under 500 PLN; reported elsewhere for a USD cap under 100.00 | Raise `spend_cap` to at least 500 PLN (USD: 100.00, i.e. `10000` in minor units), or leave it out. Other currencies' minimums are not recorded here. |

### Account and delivery

| Code | Meaning | Do |
| --- | --- | --- |
| 1487742 | Account has a spending limit that has been reached | Tell the user. Do not raise it yourself - that is a `budget_increase`. |
| 1359188 | Special ad category restriction | The campaign must declare the correct category. Do not try to bypass it. |
| 2635 | Deprecated API version or field | Check the configured Graph version. Version policy: <https://github.com/bartlomiejborzucki/meta-ads-agent/blob/master/docs/reference/api-versioning.md>. |

### Rejections recorded without a code

- **Advantage+ audience and age.** Under Advantage+ audience Meta rejects a
  hard `age_max` below 65 or an `age_min` above 25 (tool description,
  2026-11-04). Send the target range as `targeting.age_range` - a suggestion -
  or turn Advantage+ audience off with the advertiser's reason.
- **"Required Field Is Missing" in a preview** of an Instagram-post ad with a
  `VIEW_INSTAGRAM_PROFILE` button (2026-11-03): the button needs
  `value.link` set to the profile URL, `https://www.instagram.com/<login>/`.

An account can also fail *without* an error: no payment method, a disabled
status, or a zero spend limit all let objects be created and never deliver.
Check `account_status` and `has_payment_method` before a build, not after.

### Behaviour that looks like an error and is not

Seen on one PLN account, 2026-11-30 to 2026-12-16, through Meta's MCP with
draft mode on. Dated, because Meta changes it.

| What you see | What it is | Do |
| --- | --- | --- |
| A new ad staged into a live ad set reads `status: ACTIVE` | how a staged ad is created there; publishing it as staged starts it | `{"status": "PAUSED"}` on the draft, confirm with `object_state=draft`, publish with `publish_as_active: false` |
| `ads_update_entity` with only `{"status": "PAUSED"}` returns `is_draft: false` | a pause applies live at once, with no publish | do not call `ads_activate_entity` after it |
| Every ad in an ad set goes `PENDING_REVIEW` after an ad set edit | any ad set change sends its ads back to review, for a few minutes | report it as review, not as a fault; read `effective_status` again later |
| `learning_stage_info.status = FAIL` | Meta's "learning limited": too few optimisation events a week for the budget - not a failure of the ad set | describe it as information. Leaving learning needs about 50 events a week: budget ≈ cost per result × 50 ÷ 7 a day (215 PLN at 30 PLN per order). When that cost is close to the margin, do not chase it |
| `last_sig_edit_ts` unchanged after an end-date edit | a new end date did not reset learning; a placement change did | read `learning_stage_info` after each change and record what it showed (`record change --resets-learning` / `--keeps-learning`) |
| `ads_get_creatives` returns no `body` or `title` for an ad with an image per placement | its texts live in `asset_feed_spec` | ask for `asset_feed_spec` (or `body`, `title`) in `fields` explicitly |
| An ad's preview still shows the old creative after its creative was replaced | the ad-level preview can lag | preview the creative itself (`ads_get_ad_preview` with the creative id) |
| A day's spend above the daily budget (63 PLN on a 40 PLN budget, 2026-12-06) | Meta paces a daily budget over the week and may spend up to 75% more on a day | report it as normal pacing; check the week, not the day |
| `ads_insights_performance_vs_peers` and the auction-ranking benchmarks return no data | not every account gets them | say there is no comparison available; do not promise one |

Editing an ad whose creative has an image per placement in Ads Manager's
editor can drop those images. Build the change as a new creative through the
MCP, or check every placement's preview after the edit.

## Diagnosing a failure mid-build

1. `meta-ads-agent state <slug>` - what exists, what stage failed.
2. Query Meta for the objects state claims exist. Confirm they do.
3. If the failed write may have partially applied, look for the object by name
   and parent before creating anything.
4. Fix the cause. Re-validate the plan.
5. Resume from the recorded stage. Do not restart.

## Reporting a failure to the user

Include: what you were doing, the exact Meta error, what already exists, what
is safe to retry, and what you need from them. Do not summarise an error into
"something went wrong" - the code is the most useful thing on the screen.

`ads_get_errors` returns delivery-blocking errors for an account or entity, and
`ads_get_help_article` searches Meta's own Help Center. Both beat speculation
about policy.

## Adding to this file

Only add a code you have actually seen, or that appears in Meta's
documentation. Record what it meant in context and what resolved it. An
invented error code is worse than no entry, because someone will act on it.
