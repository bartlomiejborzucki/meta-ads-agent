# Changelog

All notable changes to this project are documented here.

Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.8.1] - 2026-12-17

**`verify` on the reads the connector really returns.** `MIGRATION: none required`.

### Fixed

- **`verify` against the reads the connector really returned.** Run on the
  reads kept from the 2026-12 presale, 1.8.0 could not open the saved answer
  and reported the campaign's two approved edits as errors. Now:
  - the answer as saved, `{"ad_entities": "<JSON>"}`, is read;
  - lists written as `{"0": ..., "1": ...}` - every list in a live
    `targeting`, where the draft read of the same ad set gave real lists -
    compare as lists, and `--record` no longer keeps placements as `0:all`;
  - a budget read as `{"value": "40", "unit": "PLN"}` compares with the
    plan's minor units, by the account's `currency_offset` when it is cached;
  - `effective_*`, `page_types`, `targeting_optimization`,
    `dt_consolidation_state` and `expanded_implicit_custom_audiences` are
    Meta's own: a placement edit rewrote them, and `--before` listed seven
    errors for the four keys that were meant to change;
  - a campaign's `stop_time` may move with `--intended end_time`;
  - `location_types` sent as `home, recent` reads back with `frequently_in`;
  - a campaign read without `objective` and an ad read without `adset_id`
    are no longer dropped;
  - a money object in a currency the table does not know stays as read
    instead of stopping `verify` with a traceback.

### Changed

- Locked dependencies upgraded (`uv lock --upgrade`): pydantic 2.14.4,
  pydantic-core 2.50.5, PyYAML 6.0.5; dev tools pytest 9.2.0, ruff 0.17.7,
  mypy 2.5.0, coverage 7.18.0. Declared ranges are unchanged.
- CI actions, still pinned by commit: `actions/checkout` 7.0.1,
  `astral-sh/setup-uv` 10.4.2, `actions/upload-artifact` 7.0.2,
  `actions/download-artifact` 8.0.2, `actions/setup-node` 7.2.0. Supersedes
  Dependabot's #7-#11.

### Verified

- An ad set on automatic placements read back with no `publisher_platforms`
  and no `*_positions`, only the `effective_*` lists naming every placement
  (2026-12). A planned placement missing from the read is therefore an error;
  `effective_*` keys are not placement restrictions and are not reported.

## [1.8.0] - 2026-12-16

**What a running sales campaign taught.** `MIGRATION: none required`. From a
book presale run 2026-11-30 to 2026-12-16 through Meta's MCP on a PLN account,
with draft mode on: 599.64 PLN spent, 19 shop orders. The Meta behaviour below
was seen there ("2026-12"); nothing else has been run against a live account.

### Added

- **`verify`** compares objects read back from Meta with what was meant.
  `--plan`: every value the plan sets (the arguments `plan-calls` would send)
  must be on the account, and a planned field Meta does not hold is an error.
  The case: an ad set planned for Feed and Stories was built with no
  `publisher_platforms`, and delivered on automatic placements - profile
  feeds, Reels, Explore, Threads - for four days. `--before` with
  `--intended`: after an edit, only the named fields may differ, because
  `targeting` replaces the whole spec. Values compare as values (`"4000"` is
  `4000`, list order is ignored); keys Meta adds on its own are not
  differences. `--record SLUG` keeps the read - ad statuses, placements, end
  dates, learning status - in state.
- **The run log**, in `state.json`: `record change` (what, on which object,
  before and after, when, whether learning restarted), `record test` (the
  decision rule, set before the result; a changed rule is refused) and
  `record limit` (a ceiling, the point to pause short of it, check dates).
  They read the state alone, not the plan, since a campaign changed after
  launch no longer matches its plan. `state` shows them and the **periods**
  between changes (`--json` key `periods`). A state file that uses them is not
  readable by 1.7.0 or earlier.
- **Offer brief:** `economics` (price, per-order costs, fee: the margin, which
  is the break-even cost per order), `ceilings` and `decision_rules`.
  `new-plan` prints the margin, or says the brief has no economics.
- **Plan:** `expires` on a copy variant, the day a dated sentence ("ships by
  15 December") stops being true; `validate-plan` warns from that day
  (`copy.expired`). A plan that uses it is not readable by 1.7.0 or earlier.
- **`brand.yaml`:** `utm.id`, for `utm_id={{campaign.id}}`. The template
  shows the parameters that let a shop tell ad orders from organic ones.

### Changed

- **Skills**, the lessons with their numbers:
  - read back after every build and edit, field by field; a missing planned
    field blocks; placements are written in the plan, never implied by a name
    (`meta-ads-core`, `meta-ads-campaign`, safety policy);
  - for a sale, the shop's orders from the ads are the measure, beside Meta's
    purchases (5 against 3 in the first days); reach and frequency since
    launch; results read in periods between changes (`meta-ads-report`);
  - the brief's numbers before launch: margin, ceilings such as a revenue
    limit for the business form, decision rules (`meta-ads-core`);
  - *heuristic:* up to about 100 PLN a day, at most two ads in an ad set; a
    new graphic tested alone; a second working graphic before more budget
    (`meta-ads-campaign`, `meta-ads-creative`, scale readiness);
  - proof, product and price first (13 orders at ~31 PLN against 2 at
    ~65 PLN); dated sentences carry an expiry (`meta-ads-creative`);
  - a gap without orders judged by arithmetic; one change per reading, none
    undone within 72 hours; "learning limited" described as information
    (`meta-ads-optimize`);
  - a pre-launch measurement check: who sends which event, one purchase per
    order, the cookie banner as a period boundary, in-app browsers past the
    bot filter, the path on a phone (`meta-ads-tracking`);
  - D+3 split by age, gender and placement; scheduled check-ins read their
    rules from the workspace when they run; the question about extending at
    least 48 hours before the end (`meta-ads-campaign`, `meta-ads-report`);
  - the Stories offer ends by about 76% of the height, starts below about
    14%; `&amp;` in a preview URL; preview the creative after a swap
    (`meta-ads-preview`).
- **`meta-errors.md` and the safety policy** record MCP behaviour that looks
  like an error: a new ad staged into a live ad set reads `ACTIVE`; a pause
  applies live with nothing to publish; resuming a paused live ad is
  `ads_activate_entity` without `object_ids`; any ad set edit sends its ads
  to review; an end-date change kept learning and a placement change reset
  it; `learning_stage_info.status = FAIL` is "learning limited"; texts of a
  per-placement creative are in `asset_feed_spec`; a day's spend above the
  daily budget is weekly pacing; the peer and auction-ranking benchmarks
  returned nothing.

### Not verified

- Whether Meta lists publisher platforms in the targeting of an ad set on
  automatic placements. `verify` shows placement keys on such an ad set as a
  warning, not an error, until that is known.
- `verify`'s input shapes beyond what the tests build: it accepts one object,
  a list, `{"data": [...]}`, or lists under `campaigns` / `ad_sets` / `ads`.

## [1.7.0] - 2026-12-09

### Security

- **The approval hook could ask a host that cannot ask.** It told Codex from
  Claude Code by a missing `permission_mode`, which Codex's PreToolUse input
  carries, and Codex runs a call that a hook answers `ask` to: activation,
  budget changes, live edits and deletes could go ahead unapproved. Codex
  now runs `hooks/codex-hooks.json`, declared in `.codex-plugin/plugin.json`,
  which passes `--strict`. From `hooks/hooks.json` the hook asks only when
  Claude Code started it (`CLAUDECODE=1` and `CLAUDE_PROJECT_DIR` set, no
  `turn_id` in the input) and refuses anywhere else. A refusal says to make
  the change in Ads Manager or run the session with
  `META_ADS_AGENT_HOOKS=0`. In Codex, trust the changed hook again in
  `/hooks`; Codex skips it until then.

### Added

- `report compare` computes revenue and ROAS from `action_values`, landing
  page views and the LPV rate (landing page views per link click), and the
  video hook rate (3-second views over impressions) and hold rate (ThruPlays
  over 3-second views). Each is unknown, never zero, when the export does not
  carry what it is computed from; the human output leaves those rows out.
  `--json` adds the matching keys to every totals object, so `report
  breakdown` and `report fatigue` carry them too.
- `report compare` checks the current window against `max_cpa_display` and
  `min_roas` from `brand.yaml`, which until now only the skills read. Each
  check is `within`, `breached`, `unavailable` or `not_set`, says whether the
  window met `min_conversions_for_decision`, and marks spend above the CPA
  ceiling with no results as a settled breach. It states where the numbers
  stand; deciding what to do stays with the user (ADR-007).

### Changed

- The approval hook's question for `ads_activate_entity` now describes the
  call: with `object_ids`, the objects it publishes; without them, that in
  draft mode a staged campaign publishes its whole subtree. It also names
  `publish_as_active`, `allow_partial_publish` and `ignore_validation_errors`
  when they are set. The decision is unchanged: it still asks.

## [1.6.0] - 2026-11-30

**Graph API v27.0.** `MIGRATION: reinstall the api extra` - only the
deprecated API fallback uses the SDK; Meta's MCP versions itself.

### Changed

- The fallback's default Graph version is `v27.0` (was `v26.0`), and the
  `api` extra pins `facebook-business>=27.0,<28` (was `<27`).
  `META_GRAPH_API_VERSION=v26.0` still selects the old version until Meta
  retires it. The SDK contract tests pass against 27.0.1; the fallback has
  **not** been exercised against a live account on v27.
- v27's breaking changes were checked against what the fallback calls
  (creatives, media, deletion): it uses neither the catalog `/batch`
  endpoint nor a lookalike spec. The audiences skill already sends a
  lookalike without a country, as v27 requires.
- `meta-ads-campaign` names the two settings v27 turns on for new objects
  unless they are sent - product showcase and device expansion - with the
  field that turns each off, so the user decides rather than finding out.

## [1.5.1] - 2026-11-30

**Security fixes and an upstream review.** `MIGRATION: none required`.

### Security

- `scripts/check_upstreams.py` sent `GH_TOKEN` to any URL that merely
  contained `api.github.com`; it now sends it only to that https host
  (CodeQL `py/incomplete-url-substring-sanitization`).
- `uv.lock`: aiohttp 3.14.3 -> 3.14.5, certifi 2026.7.22 -> 2026.11.20
  (drops the compromised emSign roots), multidict 6.9.0 -> 7.2.1. All three
  are transitive; this closes every open Dependabot alert.

### Changed

- `meta-errors.md` records two creative codes reported by a third-party
  server's measured notes (2026-11-19): `100/3858800`, deleting a creative an
  ad still uses, and `3858293`, image background generation without a
  catalog.
- Upstream review 2026-11-30: `byadsco/meta-ads-mcp` (still Graph v26.0; no
  change to the tools we name), `anthropics/claude-plugins-official` and
  `openai/plugins` (no marketplace or manifest schema change). facebook-business
  27.x is Graph v27 - an API migration, not taken here; it stays at 26.0.4.
- `AGENTS.md` points agents at the contributor rules.

## [1.5.0] - 2026-11-11

**A review, and the build done in code.** `MIGRATION: none required`. A review
on 2026-11-11 compared the capability map with a connected session again
(tool names, and the descriptions of the tools named below - read, not
called) and read the code end to end. Nothing here has been run against a
live account.

### Added

- **`new-plan`** drafts a plan from the offer brief, `brand.yaml` and the
  cached account, and prints where each value came from. `brand.yaml`'s
  `account:` block, `default_destination_url` and `advantage_defaults` were
  documented as pre-filling a plan and read by nothing; now they do. It
  invents nothing - what it cannot find it lists, with the flag or field that
  supplies it. `--split` turns copy variants and assets into ads: one per
  asset, one per variant, one per pairing (`matrix`), or one ad Meta mixes
  (`multi-variant`); with several of both it asks rather than choosing.
- **`plan-calls`** prints the Meta MCP calls that build a validated plan, in
  order: budgets in minor units with the account's own offset, `targeting`
  and `creative` as JSON strings, one parameter set per creative format, ids
  that do not exist yet as `<id:PLAN_REF>`. It lists what it will not guess
  (`needs`), marks what state already holds as done, and skips the upload of
  a file the asset manifest knows. Its argument names follow the tool schemas
  as read on 2026-11-11 (`tests/fixtures/mcp-schemas-2026-11-11.json`); it has
  **not** been run against Meta, and says so in its output.
- **`record`** (`object`, `asset`, `stage`, `failure`, `activation`) and
  **`cache-account`**. The state store - a lock, a merge of two sessions'
  ids, a plan fingerprint - and the asset manifest were called only by tests
  and by the deprecated fallback; on the MCP path the agent wrote
  `state.json` and `account.yaml` by hand, so none of those safeguards
  applied. These commands are their callers. The stage follows from what is
  recorded.
- **Validator:**
  - `copy.banned_phrase` (error): a phrase from `brand.yaml`'s
    `banned_phrases` in any primary text, headline, description or carousel
    card. Until now only the creative skill's prose read that list.
  - `creative.multi_variant_limits` (error) above 10 assets or five of a
    text; `creative.text_variants_objective` (warning) for text variants on
    one asset under an objective Meta documents as not taking them.
  - `asset.aspect_placement` (warning) when the plan itself says where an
    asset serves - pinned, or manual placements that are all Stories and
    Reels or all Feed - and its shape does not fit. Silent with automatic
    placements.
  - `special_category.retired` (warning) for `CREDIT`, with its replacement.
  - `brand.unreadable` (error), `currency.scale_from_account` (info).
- **Plan:** `creative.thumbnail`, for `single_video` - Meta wants a cover
  image with every video and the plan had nowhere to say which. Optional; a
  plan that uses it is not readable by 1.4.0 or earlier.
- **Skills:** the short path for promoting one existing Instagram post
  (`ads_get_ig_media`, then `ads_boost_ig_post` plan-first); images already on
  the account before asking for files (`ads_get_ad_images`,
  `ads_get_ad_videos`); Meta's generative image tools
  (`ads_creative_create_image_variations`, `ads_creative_update_image_elements`,
  `ads_get_async_result`) with the rules for using them, and the
  `self_ai_disclosure` question that is the advertiser's to answer;
  `ads_insights_advertiser_context` when choosing an optimisation goal;
  `ads_get_creative_ads` before reusing a creative; Ad Library findings kept
  in `.meta-ads/research/`; the chosen copy saved as
  `campaigns/<slug>/copy.yaml`; the fields every Meta call now carries
  (`client_conversation_id`, `advertiser_job`, `advertiser_request`) and the
  `next_actions` queue.

### Changed

- **Customer-list uploads are no longer something the MCP does.**
  `ads_update_custom_audience_users` was gone from the server on 2026-11-11;
  `ads_update_custom_audience` says membership changes belong in Ads Manager,
  and `ads_create_custom_audience` creates a customer list empty. The
  capability is now unsupported, with that route in its note; the hook keeps
  the `pii_upload` question for the tool by name, should it return.
- **A lookalike takes no country.** The tool's description says geography is
  handled automatically and not to ask for one; the audiences skill no longer
  proposes a country, and says where the lookalike delivers is the ad set's
  targeting.
- **The hook refuses input it cannot read**, where it used to ask. With no
  readable input the host is unknown, and Codex runs a call when a hook
  answers `ask`. It also asks for an unknown tool whose name has a read word
  and one of twenty more write verbs (`apply`, `launch`, `enable`, ...), and
  its class table now honours a capability's `requires_confirmation`.
- **`single_image` and `single_video` take one asset** (`creative.one_asset`,
  an error from `validate-plan`). Several used to validate, with nothing to
  say which one the ad would show. A plan written that way still loads; it
  cannot be built until it is one. A video's cover goes in `thumbnail`.
- **A file is checked against how the plan uses it, in every mode** - a
  `.jpg` that is an MP4 used to pass unless the mode was `single_video`. HEIC
  and AVIF stills are no longer taken for video.
- **`duplicate-plan`**: whole platforms become `placements.platforms` (they
  were written into `positions`, which targeted nothing); mapped placements
  leave `targeting.raw`; a mix of the two stays in `raw` with a note; the
  campaign's `spend_cap` and a video's thumbnail are copied.
- **`render-plan`**: `{date}` is the account's calendar day when the account
  is cached; a UTM template is rendered only for a parameter the URL lacks;
  Meta's own macros (`{{ad.name}}`, `{{placement}}`, ...) pass through a
  template and are accepted in a destination URL, where they used to be
  refused as unfilled.
- A workspace `brand.yaml` that cannot be read fails `validate-plan`. It was
  "ignored", the special-category and EU checks were skipped, and the plan
  came back valid.
- A special ad category the brand declares and the plan omits is an error
  even when the plan declares another.
- `report fatigue --level` is deprecated: it was accepted and ignored, and
  now says so. `report` with no analysis exits 2, not 0. A missing `--brand-file` exits 2 for
  `render-plan` and `report`, as it did for `validate-plan`.
- `tzdata` is a dependency on Windows, which has no timezone database for
  `{date}` in the account's timezone to be read from.
- Capability entries whose tool names were confirmed against the session are
  dated 2026-11-11. That is a check of names, not a re-reading of each tool.
- `--approved` on `api delete` is described as what it is: a flag the agent
  passes, recorded, not checked.

### Fixed

- **A plan edited before anything was built blocked the resume after the
  first object.** The old fingerprint stayed in state; `state` also reported
  the edit as drift with nothing created.
- A currency missing from the built-in table was refused even when Meta had
  supplied its offset; the offset comparison ran across two different
  currencies.
- `init --brand "Acme: Shoes"` wrote invalid YAML, and `--brand "#1 Shop"` an
  empty name.
- Tracebacks instead of an error line: a plan, insights file or `brand.yaml`
  that is UTF-16, a directory or unreadable; `duplicate-plan` on a budget
  written `7000.0`, audiences given as bare ids, or an ad set that is not an
  object; `doctor` when a host binary prints nothing for `--version`, and a
  malformed `META_GRAPH_API_VERSION` ending the diagnosis; `report power
  --lift 1e-20`; `api create-creative --video --variants-file`.
- One byte that is not UTF-8 made the whole action log unreadable.
- A rendered name containing `{brand}` (from `{{brand}}`) was expanded by the
  next render; it is now refused.
- Stale statements: the plugin manifests and CLI help still described the
  fallback as filling gaps in the MCP; the README said nothing had been built
  on a real account and that the capability map was never introspected; the
  catalog tool count was 34 for 33; `examples/state.json` recorded a video
  for an ad the example plan gives an image; the release workflow did not
  lint `hooks/`.

### Not verified

- Every call `plan-calls` proposes. The names are from the schemas; no call
  has been sent.
- `ads_insights_advertiser_context`, the image tools and the short boost
  path: written from the tool descriptions.
- `offer_report`, the one tool without the `ads_` prefix, is described in the
  tool map and not matched by the hook. Its description says it creates
  nothing.

## [1.4.0] - 2026-11-04

**Meta's MCP as it is on 2026-11-04.** `MIGRATION: none required`. Found by a
campaign built on 2026-11-03 against the official MCP on a PLN account; the
tool facts below are from that build ("live") or from the tool descriptions a
connected session exposed on 2026-11-04 (read, not called).

### Changed

- **Every former fallback gap routes to the MCP**
  ([ADR-012](docs/architecture/adr/ADR-012-mcp-coverage-and-draft-mode.md)):
  media upload (`ads_creative_upload_media`; live), video, carousel,
  multi-media and placement-customised creatives (`ads_create_creative`),
  existing posts (`object_story_id`, `source_instagram_media_id`; live for
  Instagram), and deletion (`ads_update_entity` with `status: DELETED`).
  `meta-ads-agent capabilities --gaps` now shows no gaps and seven deprecated
  fallbacks.
- **Meta's draft mode is part of the safety model.** Where it is on, the
  create tools stage drafts and `ads_activate_entity` publishes them;
  publishing is the `activate` class. The skills check the account's other
  drafts before a publish, publish only by `object_ids`, and never publish
  after a pause.
- **An Instagram post goes inline in the ad.** A `creative_id` made from the
  post failed with `ObjectStorySpecRedundant` (1443051); the inline post
  worked. `ads_boost_ig_post` documents that it creates PAUSED, so it is now
  a plan-first alternative rather than "not the build path".
- **The hook** classes the 2026-11-04 tool list: `ads_creative_delete` and
  the upload app's delete ask, a `confirmed=true` boost asks (it fills unset
  fields with Meta's defaults, US targeting among them), and an
  `ads_update_entity` that deletes or discards drafts says so.
- **Tool inventory** refreshed from a live session: 104 tools, catalog reads
  renamed to `ads_catalog_list_*`, the three community-reported names absent.
- **`targeting.audience_unknown` is a warning**, not an error: the cached
  account can predate an audience created minutes ago. The message says how
  to refresh the cache.
- **Placements:** a campaign on one platform takes every position on it by
  default (a heuristic), and a hand-picked subset is recorded as a deviation.

### Added

- **Plan fields**, all optional: `campaign.spend_cap`,
  `targeting.age_suggestion` (sent as `targeting.age_range` under Advantage+
  audience), `placements.platforms` (every position on a platform), and
  `campaign.deviations` (a setting chosen against Meta's recommendation, with
  its reason). A plan that uses them is not readable by 1.3.1 or earlier.
- **Validator:** a warning for a PLN spend cap below 500 (Meta's 2446307, seen
  2026-11-03), for hard age bounds under Advantage+ audience, and for an age
  suggestion without it; each deviation is shown in the report.
- **Skills:** the button an Instagram-post ad needs for "Visit Instagram
  profile"; screenshotting previews and checking the Reels safe zone; why
  Ads Manager's Page field can be empty on an API-built post ad; no interest
  search in the MCP, and the routes instead; the audience that excludes
  current Instagram followers; refreshing the cached account after creating
  an audience; a step after publishing (`effective_status`, errors, a launch
  baseline, D+1 and D+3 check-ins); cost per follower from that baseline;
  Ads Manager's campaign score versus `ads_get_opportunity_score`; keeping
  large reads small.
- **[Claude Cowork and claude.ai](docs/getting-started/install-claude-cowork.md)**:
  Meta's MCP as an account connector, the CLI per session, and the workspace
  in the connected folder.
- Known errors 1443051 and 2446307 in `meta-errors.md`.

### Deprecated

- `meta-ads-agent api upload-image`, `upload-video`, `create-creative
  --video | --post | --variants | --carousel`, and `api delete`. They still
  work and print a warning naming the MCP tool to use; they will be removed
  in a later release. The one use left is a local file in a host that cannot
  show Meta's upload app.

### Fixed

- `doctor` reported the Meta MCP as `MISSING` when it was connected as a
  claude.ai account connector. The status is unchanged for the JSON
  contract; the message now says it may be an account connector.

### Not verified

- Whether `page_id` beside `source_instagram_media_id` in an ad's creative
  fills Ads Manager's Page field.
- What status a published draft campaign takes: the tool descriptions
  disagree.
- Whether `instagram_profile_follow_v2`, listed by `ads_get_ad_entities`, is
  offered for a given account.
- A gender suggestion under Advantage+ audience: no field is documented.
- Video, carousel, multi-media and placement-customised creatives, and
  deletion by status, through the MCP: per the tool descriptions, not yet
  run live by this project.

## [1.3.1] - 2026-10-14

**The plugin, installed in Codex.** `MIGRATION: none required`.

### Checked

- **Codex 0.160 on Linux installs the plugin** from GitHub
  (`codex plugin marketplace add bartlomiejborzucki/meta-ads-agent`, then
  `codex plugin add meta-ads-agent@meta-ads-agent`) and lists all twelve
  skills to the model, prefixed `meta-ads-agent:`. Checked with
  `codex debug prompt-input`, without a model call or a Meta session.
  Windows is still untested.

### Fixed

- **Under Codex the approval hook refused nothing.** Codex loads a plugin's
  hooks once the user trusts them in `/hooks`, but treats `ask` as a failed
  hook and runs the call. The hook now turns `ask` into `deny` when its input
  is Codex's, or with `META_ADS_AGENT_HOOKS=strict` on any host.

### Changed

- README, SECURITY.md, ADR-011 and the Codex guide say what the hook does in
  each host, and how to install from the command line.

## [1.3.0] - 2026-10-14

**Operator workflows.** `MIGRATION: none required`.

### Added

- **`meta-ads-agent duplicate-plan`**: a campaign read from Meta, saved as
  JSON in the Marketing API's field names, becomes a new plan. Budgets and
  bids are converted from minor units (a currency is required), every
  status is PAUSED, schedules are left out, unmodelled targeting is kept in
  `targeting.raw`, and single-image, video, carousel and existing-post
  creatives are mapped. A multi-variant creative is refused by name. The
  campaign skill has the workflow, and its references the input shape.
- **`meta-ads-agent report breakdown`**: rows exported with placement
  breakdowns, each placement's cost per result (or per click) indexed
  against the whole at 100, labelled with `compare`'s noise band and volume
  floors. An export mixing placement rows with plain rows is refused.
- **`meta-ads-optimize`**: a scale-readiness checklist to run and show
  before proposing more budget.
- **`meta-ads-audiences`**: reviewing exclusions across a campaign's live
  ad sets.
- **[Scheduled reporting](docs/reference/scheduled-reporting.md)**: a weekly
  report from cron, locked to reads by a read-only Meta session and a tool
  allowlist.

### Fixed

- `meta-ads-optimize` said budget step size was configurable in
  `brand.yaml`, which has no such field.

## [1.2.0] - 2026-10-14

**In Claude Code, the approval classes are enforced.** `MIGRATION: none
required`. Update the plugin to get the hook; nothing else changes.

### Added

- **A `PreToolUse` hook in the Claude Code plugin**
  ([ADR-011](docs/architecture/adr/ADR-011-hooks-enforce-approvals.md)). Before
  each `ads_*` MCP call it:
  - asks the user for activation, budget changes, live edits, deletes,
    customer-list uploads, experiments and catalog or pixel-rule changes,
    with the class and, for an entity update, the status and budget it sets;
  - refuses a campaign, ad set or ad created with a status other than PAUSED;
  - asks for an `ads_*` tool it does not know whose name is not a read;
  - stays silent otherwise. It never approves a call.

  `META_ADS_AGENT_HOOKS=0` turns it off. It needs `python3` 3.8 or later;
  without one the call proceeds with a hook error, as before.
- `hooks/tool-classes.json`, generated from `capabilities.yaml` by
  `scripts/build_hook_tool_classes.py` and checked by the tests.
- The safety policy tells the agent that a host prompt or refusal is not to
  be routed around.

### Changed

- README and SECURITY.md: the approval model is enforced in Claude Code with
  the plugin, and advisory in Codex and other agents.
- CI lints `hooks/` and runs the hook tests on Python 3.8.

## [1.1.0] - 2026-10-14

**Every MCP tool named, and the tests that keep it so.** `MIGRATION: none
required`.

### Changed - skills

- **`meta-ads-catalog` names its tools.** The write tools were a wildcard
  (`ads_catalog_*_create / _update / _delete`); the approval table now
  lists each one with its class.
- **Pixel-rule tools are written out in full** in `meta-ads-tracking` and the
  core tool map, which used `_update`, `_delete` shorthand.
- **`meta-ads-tracking` classed pixel-rule deletes as `update_active`.**
  `capabilities.yaml` has classed them `delete` since 1.0.1; the skill now
  agrees.
- The core tool map lists all 34 catalog tools by area and class, and the
  experiment tools by name.
- Partnership and branded-content ads are in `capabilities.yaml` as not
  supported. They were only in prose.

### Added - tests

- Every tool in `config/mcp-tools.yaml` must be named in a skill, and an
  approval class written in a skill table beside a tool must match
  `capabilities.yaml`.
- The plain (non-`--json`) output of `install`, `upgrade`, `--rollback`,
  `migrate`, `mcp-config`, `state` and `report compare` / `pacing` / `power`.

### CI

- A coverage floor of 90% (91% at this release).
- The Windows job blocks. It has been green on every master run since 1.0.1.

## [1.0.2] - 2026-10-14

**Fixes from a security and code-quality review.** `MIGRATION: none required`.

### Security - the fallback

- **`api delete` checks the object is the type it was told.** The read
  before deleting asks for a field only that type has (`objective`,
  `optimization_goal`, `adset_id`), so `--type ad` on a campaign id fails
  instead of deleting the campaign and everything under it.
- **Graph ids are checked before they become a request path.** Ad accounts
  must be `act_<digits>`, deleted objects and video ids digits only, so
  `1/../me` or `123?x=y` cannot redirect an approved call.
- **Requests time out** (10 s connect, 300 s read). The SDK default was
  none, so a stalled connection could hang an upload or delete forever.
- **Redaction covers more shapes:** prefixed keys (`page_access_token=`,
  `fb_exchange_token=`), values with `/ + = %`, URL-encoded app tokens
  (`%7C`), escaped JSON and short passwords. Meta's own
  `access token: Session has expired` stays readable.
- An expired token while picking a video thumbnail is reported instead of
  silently building the creative without one.
- `.env`: `KEY="value" # note` no longer keeps the quotes.

### Security - install

- **Manifest paths are checked:** absolute paths, `..`, backslashes and
  anything outside a `meta-ads-*` directory are refused, since the installer
  replaces `<target>/<first part>` of every entry.
- **A symlinked skill directory** (a development checkout) is replaced by the
  release without following the link; upgrade and rollback used to stop
  half-way on it.
- **`--rollback` after an interrupted `--no-backup` update refuses** rather
  than restoring an older, unrelated backup.
- Script migrations run with `python -I`.
- A campaign state that cannot be read is saved beside it under a unique
  name, so a second failing session cannot overwrite the first one's ids.

### Fixed - validation and reports

- **`validate-plan` with a `--brand-file` or `--account-file` that is
  missing or invalid exits 2**, instead of passing without the
  special-category checks that file feeds.
- `NaN`/`Infinity` action values and negative spend, impressions or link
  clicks are refused; `report power` refuses `nan`/`inf`.
- An account `currency_offset` of 0 is used, not replaced by the built-in
  table.
- `python -m meta_ads_agent.cli.main report ...` no longer fails with
  `NameError`.

### CI

- The gitleaks archive is checked against a pinned SHA-256.
- Claude Code is installed at a pinned version where an API key is present.
- `check_upstreams.py` compares release versions exactly (`1.2` no longer
  matches `1.20`).

## [1.0.1] - 2026-09-25

**Fixes from a review of 1.0.** `MIGRATION: none required`.

### Fixed - `report`

- **An export mixing levels was counted twice.** Campaign and ad-set rows for
  the same spend were summed together - 140 spent where 70 was, pacing at
  200%. A mixed export is now refused with the levels it contains, and
  `--level` picks one.
- **One day without `actions` made the whole window's results unknown.**
  Meta leaves `actions` out of a day with none; once an export carries
  actions at all, such a day counts as zero.
- `null` in `spend`, `impressions` or `inline_link_clicks` rejected the whole
  file; it is zero. A CTR decline exactly at the fatigue threshold now has a
  start date. Frequency uses the window row's own impressions. `pacing`
  refuses an end before its start.

### Fixed - plans and the fallback

- **The `.env` file the README describes is now read** (`META_*` keys only;
  the environment wins, even when empty).
- **An Instagram post creative sends the Page as `object_id`**, as Meta's
  recipe does; the Page is required for one.
- **A carousel video card gets a thumbnail** - its own, or one Meta
  generated - as Meta requires for video cards.
- A multi-variant creative mixing images and videos is refused: Meta
  documents one format per `asset_feed_spec`.
- Placement pins that validated and then failed at the write: every asset
  pinned, one asset pinned two ways, or a pin to a placement the ad set does
  not use (`asset.placement_not_targeted`).
- Carousel card links get UTM parameters, and the validator checks them.
- A malformed name template (`{date} {`, `{date:%Y}`) is a validation error,
  not a traceback.
- A video thumbnail with no uri was sent as the string `"None"`.
- A new id is no longer lost when the state file on disk cannot be read: it
  is saved to `state.json.recovered` and the file is left alone.
- An account cache keyed by `account_id` is used; a dry-run lock name is
  valid on Windows; bad variant input is logged and exits 2;
  `capabilities --compare` given a directory is an input error.

### Changed

- Deleting a pixel rule is classed `delete`, like other deletes.
- CI and releases: a `.gitattributes` keeps LF endings, so Windows checkouts
  match the release manifest; POSIX-only tests skip on Windows with their
  reason; `atomic_write` retries a replace Windows refuses while a file is
  open; the release job installs the SDK, checks the tool inventory and the
  release manifest's version, creates the GitHub release only on a tag push,
  and refuses empty notes.
- The README is rewritten as one document, and the rest of the
  documentation is brought up to date with 1.0.

## [1.0.0] - 2026-09-24

**Stable formats, and one caveat stated up front.** `MIGRATION: none
required`.

1.0 is a promise about what this project controls. From here, within 1.x,
the workspace files keep being read and resumed, `--json` keys are only
added, exit codes and command names stay, and skill and risk-class names do
not change - [docs/reference/compatibility.md](docs/reference/compatibility.md),
enforced by the compatibility and JSON-contract tests.

It is **not** a claim that Meta accepts the requests. Nothing has yet run
against a real ad account: the fallback's requests are checked offline
against the SDK's own object descriptions, and the live tests that would
confirm them are written and waiting for a test account. The owner chose to
release 1.0 before that run; the README's Status section and the roadmap say
so, and list what remains with who can do each part.

### Changed

- The name `meta-ads-agent` is final. ADR-009's first condition for PyPI is
  met; publishing stays a manual, gated step.
- The package classifier is Beta rather than Alpha - and deliberately not
  Production/Stable, for the reason above.
- SECURITY.md supports 1.x.

## [0.9.0] - 2026-09-24

**Schemas worth promising.** `MIGRATION: none required` - and now tested
against the files 0.1.0 and 0.2.0 shipped.

### Added

- [docs/reference/compatibility.md](docs/reference/compatibility.md): what
  an upgrade may change in the workspace, the CLI, its `--json` output, its
  exit codes and the skills, and how each promise is tested.
- Compatibility tests over `tests/fixtures/written-by/`, the examples and
  templates of every earlier release: each is read, each plan validated, and
  each saved campaign state resumed against its plan.
- A `--json` contract: every command's keys recorded, and a test that fails
  when one is removed or renamed.

### Changed

- A `schema_version` above what this release understands is refused, with
  an error that says to upgrade, in plans, state, brand config, offers and
  the asset manifest. Before, a newer file was silently read by older rules.
- [The roadmap](docs/roadmap.md) ends with the 1.0 checklist: what remains,
  and who can do each part.

## [0.8.0] - 2026-09-24

**Catalogs and more than one account.** `MIGRATION: none required`; an
existing `account.yaml` is read as before.

### Added

- **`meta-ads-catalog`**: catalog, feed and event-source health in the order
  that finds the blocking problem first; product sets read by content;
  changes approved with the live ad sets they affect named.
- **Several ad accounts per workspace**: cached facts at
  `accounts/<act_id>.yaml`, and `validate-plan` reads the file for the
  plan's own account. `state` shows and filters campaigns by account
  (`--account`).
- A trigger-eval case for the new skill.

### Changed

- The capability map splits catalogs into `read_catalogs`, `change_catalog`
  (`update_active`) and `delete_catalog_objects`, and records
  `create_dynamic_ad_creative` as not supported.
- An `account.yaml` for a different account than the plan's is no longer
  used for validation; a hint says where the right file belongs.

## [0.7.0] - 2026-09-24

**Audiences and experiments.** `MIGRATION: none required`. Two new skills;
an installed copy gains them on `meta-ads-agent upgrade`.

### Added

- **`meta-ads-audiences`**: custom and lookalike audiences - reuse before
  building, lookalike source by value and recency, Meta's numbers read from
  its help rather than recalled, creating and attaching as separate
  approvals, and every `pii_upload` rule for customer lists.
- **`meta-ads-experiments`**: A/B tests and lift studies - one question,
  one variable, a metric named in advance, eligibility first, sized before
  creation, read without choosing the metric afterwards.
- **`meta-ads-agent report power`**: the smallest lift a test can detect in a
  given time, or the time it needs for a given lift; alpha divided among
  cells.
- Trigger-eval cases for both skills.

### Changed

- The capability map's `experiments` entry is split into `read_experiments`
  (read), `create_experiment` and `update_experiment` (both
  `update_active`).
- Eleven skills, wherever the docs give a count.

## [0.6.0] - 2026-09-24

**Creative formats.** `MIGRATION: none required`; 0.2 fingerprints still
resume, because the new `cards` field is left out of their recomputation.

### Added

- **Carousel creatives.** `mode: carousel` with 2 to 10 cards; `api
  create-creative --carousel --cards FILE`. Card order is kept. A new
  fallback capability, argued in
  [ADR-010](docs/architecture/adr/ADR-010-carousel-and-instagram-posts.md).
- **Instagram existing posts.** `mode: existing_post` with
  `instagram_media_id` and `instagram_account_id`; `api create-creative
  --post --instagram-media-id`. Built as an inert creative, not a boost:
  Meta does not document whether `ads_boost_ig_post` can create a paused
  boost.
- **Placement-specific assets.** `placement` on an asset in `mode:
  multi_variant` becomes an asset customisation rule; `api create-creative
  --variants --placement ASSET=PLACEMENT`. At least one asset stays
  unpinned as the default.
- `api create-creative --variants --variants-file FILE`: more than one copy
  variant from the CLI.
- Contract tests and live tests for each new request shape.

### Changed

- `placement` outside `mode: multi_variant` is refused by the plan model;
  the validator's `asset.placement_unsupported` is gone because placements
  are now built.
- The fallback covers seven capabilities; the skills, README, routing
  reference and capability-refresh guide say so.

## [0.5.0] - 2026-09-23

**Verification without a test account.** `MIGRATION: none required`.

### Fixed

- **Code 368 is no longer retry-safe.** A policy block was in the transient
  set, so a read that hit it was marked safe to retry, while the error
  reference said "Stop. Do not retry" in the same row. The reference now
  gives 368 its own section.
- **A shell injection in the trigger-evals workflow.** Its cost input was
  spliced into the script; it now arrives through the environment and must
  be a number.

### Added

- **Contract tests against the real SDK.** Every creative the fallback
  builds, and every field constant and field list it uses, is checked
  against the `facebook-business` SDK's own object descriptions: fields,
  types, enum values. The main CI job installs the `api` extra to run them.
- **Recorded Graph errors**: one response per code in the error reference,
  replayed through the SDK's `FacebookRequestError`, checked for code,
  subcode, message, redaction and the retry decision.
- **Live tests** for the five things only Meta can confirm, following the
  rules in `tests/live/README.md`. They skip without a designated test
  account and have not run.
- **`meta-ads-agent capabilities --compare TOOL_LIST`**: a live session's
  tool list against the capability map - missing, new, community-reported,
  and possible fallback-gap closers. Exits 1 on any difference.
- `config/mcp-tools.yaml`, the reference's 91 tool names, generated from the
  research document by `scripts/build_mcp_tool_inventory.py` and checked in
  CI.
- The 0.5.0 security review in [SECURITY.md](SECURITY.md#050-review).

## [0.4.0] - 2026-09-23

**Arithmetic in code.** `MIGRATION: none required`. `brand.yaml` gains one
optional threshold with a default.

### Added

- **`meta-ads-agent report compare`** - two equal, adjacent windows (or two
  meeting at `--boundary`, the day of a known change), every rate recomputed
  from sums, each metric labelled `signal`, `noise`, `insufficient`,
  `observed` or `unavailable` against the user's noise band and volume
  floors, and the metric chain's documented rules read off those labels.
  Incomplete windows, entities live in one window only, and a current window
  still inside attribution are flagged.
- **`meta-ads-agent report fatigue`** - per ad, CTR against its own best
  earlier window, the frequency condition (from a window-long row, since
  daily reach does not add up; otherwise `unknown`), spend since the decline
  began, days with delivery, and which siblings held up. Below the click
  floor: insufficient evidence.
- **`meta-ads-agent report pacing`** - daily utilisation and outlier days, or
  a lifetime budget against a straight-line schedule with a projection.
- `thresholds.noise_band_pct` in `brand.yaml` (default 10).
- [docs/reference/report-input.md](docs/reference/report-input.md): the
  accepted insights shape. It is the Marketing API's documented row; the
  official MCP's response schema is unpublished, so mapping onto it is the
  agent's job and is unverified against a live session.
- **Trigger evals** in `evals/`: one `claude plugin eval` case per skill and
  two negatives, graded on which skill loaded. Run on demand by the
  `Trigger evals` workflow; not yet run.

### Changed

- The report and optimise skills use the `report` commands when the CLI is
  present and keep the by-hand route when it is not. The report skill still
  names no CLI command in its `SKILL.md`; the command lives in its metrics
  reference.
- The shared preflight block went from 285 words to 199 and the no-CLI build
  block from 244 to 194, with every rule kept. Each skill still carries its own copy,
  so a skill installed alone still works.

## [0.3.0] - 2026-09-23

**Local state and the validator.** `MIGRATION: none required` - state written
by 0.2 is read as it is, including its plan fingerprints.

### Fixed - money

- **Meta's currency offsets win over ISO 4217 where they differ.** Meta counts
  COP, CRC, HUF, IDR and TWD in whole units (ISO says hundredths) and BHD and
  JOD in hundredths (ISO says thousandths). For an account in one of them
  whose `currency_offset` had not been read, a budget went to Meta 100x (or
  10x) too large. From Meta's currency reference, read 2026-09-23.
- `Money.from_display("Infinity")` crashed with `OverflowError`;
  `from_minor(70.9)` silently became 70; `offset=0` silently became the
  table default. All three are errors now.

### Fixed - concurrency

- **Two sessions on one workspace no longer lose each other's writes.** The
  asset manifest, campaign state, the action log and the installer are
  updated under an advisory lock (`flock` / `msvcrt`, no dependency). Two
  uploads of the same file wait for each other instead of uploading it twice.
- **Campaign state is merged, not overwritten.** Before saving, objects
  another session recorded are folded in. Two different ids for one plan
  element are both kept on disk, then reported: one is a duplicate on Meta.
- Action-log appends are fsynced.

### Fixed - resume

- **A new release no longer blocks every in-flight resume.** The plan
  fingerprint hashed defaulted fields too, so adding any field to the plan
  model changed every existing fingerprint. Defaults are excluded now, and
  the fingerprint names its algorithm (`v2:sha256:`); 0.2 fingerprints are
  still compared the way they were computed.

### Added - validation

- A campaign-level lifetime budget needs an end on the campaign or on every
  ad set (`schedule.lifetime_needs_end`); only ad-set budgets were checked.
- Bids: a capped strategy without `bid_amount`, the uncapped one with it, and
  an amount the currency cannot represent (`bid.*`).
- The account's own minimum daily budget, when `account.yaml` carries Meta's
  `min_daily_budget` (`budget.below_minimum`).
- A local video in a `single_image` ad is refused by the model, as a
  `video_id` already was.
- Unexpanded `{token}`s in a name or URL (`naming.unrendered`), and
  `tracking.utm` parameters missing from the URL (`tracking.utm_not_applied`).
- `AssetRef.placement` is refused (`asset.placement_unsupported`) instead of
  validating and then serving the asset in every placement.
- Findings print errors, then warnings, then notes. `objective.invalid` is
  reported once, not once per ad set.

### Added - `render-plan`

- **`meta-ads-agent render-plan`** applies the `naming` and `utm` templates
  in `brand.yaml`, and a plan's `tracking.utm`, which were documented as
  substituted and substituted by nothing. Strict about unknown or empty
  tokens, never overwrites a UTM already in a URL, and idempotent. Prints
  every change; writes with `--write`.

### Added - audit

- Failed and dry-run `api` commands are recorded in `actions.jsonl`; a
  deletion record names the ad account. `read(limit=0)` returns nothing
  rather than everything.

### Changed

- The validator is a package of modules by concern (`report`,
  `checks_account`, `checks_budget`, `checks_adset`, `checks_creative`).
  Imports from `meta_ads_agent.validation` are unchanged.
- The safety policy says what its class name did not: any budget change, a
  cut included, needs explicit approval. Summaries that said "raise a
  budget" now say so too.
- CI runs the suite on macOS and on Windows (non-blocking until its first
  green run), checks versions on every change, lints `scripts/`, and pins
  every action to a commit SHA. The upstream check fails when a lookup
  fails, creates its own label, and opens an issue when the capability map
  is 75 days old.

## [0.2.1] - 2026-09-23

**Security and correctness fixes from a review of 0.2.0.** `MIGRATION: none
required`. Recorded in [SECURITY.md](SECURITY.md#021-review); what comes next
is in [docs/roadmap.md](docs/roadmap.md).

### Security

- `redact_mapping` masked no camelCase key: `metaAccessToken` and
  `pageAccessToken` were printed in full. Keys are split on case, and any key
  ending in `_token`, `_secret`, `_password` or `_api_key` is masked.
- `redact_url` kept `fb_exchange_token`, `code`, `input_token` and any other
  parameter it had not been told about. A query now survives only if every
  parameter is known to be harmless, and `user:pass@` is always removed.
- `Authorization: OAuth <token>` is masked, as `Bearer` already was.
- `open-url` no longer falls back to `cmd.exe /c start`, which treated the
  `&` in an OAuth URL as a command separator. The fallback is
  `rundll32.exe url.dll,FileProtocolHandler`, which parses nothing.

### Fixed

- With no `--account` and no `META_AD_ACCOUNT_ID`, a real `api` call went to
  `act_<no account configured>`. It is now refused before anything is sent;
  the placeholder remains only in dry-run output.
- `123` and `act_123` were two asset-manifest keys, so the same file could be
  uploaded twice. Account ids are normalised once.
- A schedule with a UTC offset on one end and not the other crashed
  `validate-plan` with a traceback. It is a validation error.
- A lowercase `--cta` and a malformed `META_GRAPH_API_VERSION` escaped as
  tracebacks. They are a usage error (exit 2) and a configuration error.
- CI: the PyPI job could run from a manual dispatch on any branch, skipping
  the tag and changelog checks. It now requires a `v*` tag. The step that was
  meant to assert the upgraded installation is complete only printed a status,
  for the wrong directory; it now asserts it for the right one.

### Documentation

- `docs/reference/cli.md` documents `install`, `upgrade`, `migrate`,
  `mcp-config` and `open-url`, and a test fails if a command has no section.
  Its `api` section no longer claims every dry run works without credentials:
  a `delete` dry run reads the object from Meta.
- Stale "0.1.0" statements and hard-coded test counts removed from the
  README, publishing guide, SECURITY.md, the capability map and three skill
  references.
- [docs/roadmap.md](docs/roadmap.md): the plan for 0.3 to 1.0.

## [0.2.0] - 2026-09-21

**Packaging and updates.** Two failures with one root: the project assumed the
repository would be there at run time, and assumed something would re-run an
installer for us. Neither is true. `MIGRATION: none required` - the one
workspace migration in this release is applied automatically by
`meta-ads-agent upgrade` and is a no-op on a workspace created by `init`.

### Added - installing and updating

- **`meta-ads-agent install`, `upgrade` and `migrate`.** Codex caches a plugin
  under `~/.codex/plugins/cache/<marketplace>/<plugin>/<version>/`, documents
  only a `SessionStart` hook, and skips even that until the user has reviewed
  and trusted it. There is no post-install or post-update event, so the update
  path is a command somebody runs. Pretending otherwise is how an installation
  ends up reporting a version it is not running.
- **`release-manifest.json`**, generated by
  `scripts/build_release_manifest.py` and checked in CI. It enumerates every
  shipped file with its SHA-256, so an update is a diff between two lists
  rather than a walk over the files that happen to be present. A new file, a
  new directory, a new script and a deleted file are the same operation.
- **Interruption-resistant updates.** The order is backup, stage, verify the
  stage, swap, verify the installation, and only then record the version. An
  update killed at any point leaves an installation that describes itself as
  mid-update and names the stage it stopped at, rather than one that claims to
  be current.
- **`--rollback`**, restoring the backup taken before the failed attempt. A
  resumed update reuses that backup rather than archiving the half-installed
  tree over it.
- **Versioned workspace migrations**, separate from the payload update because
  replacing our files and editing the user's are different risks. Each has an
  id, is recorded in `.meta-ads/.migrations.json` the moment it succeeds, and
  independently detects whether its effect is already present - so a deleted
  ledger cannot cause a second run. The workspace is copied aside before the
  first migration that changes anything, and a failure stops the run.
- **Script-backed migrations.** A release that adds a script has done nothing
  until something runs it. Naming the script in the manifest makes it a step
  the updater knows about; pinning its SHA-256 there is what makes executing it
  defensible. It still does not run without `--allow-migration-scripts`.
- **Installation diagnostics in `doctor`**, distinguishing `complete`,
  `update-available`, `migration-required`, `interrupted`, `broken` and
  `not-installed`, plus version skew between the CLI, the payload and the
  installed skills, and the specific files that are missing, modified, or left
  over from an earlier version.
- **The skills ship inside the wheel.** `uv tool install git+...` now yields a
  CLI that already has the payload it is about to copy, so the two can never be
  different versions of the project.

### Added - Windows-native Codex with a WSL toolchain

- **`--target windows-codex`.** Codex running as a Windows application cannot
  see `/home/you/.agents/skills`, so a skills directory that is obviously
  correct from the WSL terminal is invisible to the process reading it. The
  installer converts paths with `wslpath`, asks Windows for `%USERPROFILE%`
  rather than guessing at `/mnt/c/Users/<login>`, and copies the files in.
- **Copies, not symlinks.** A Windows symlink into the WSL filesystem needs
  Developer Mode to create, breaks when the distribution is not running, and
  resolves through a 9P server the Codex process may not reach.
- **Case-insensitive target resolution**, so `.Agents\Skills` is recognised as
  the installation already there instead of becoming a second one beside it.
- **`meta-ads-agent mcp-config`**, which writes only the
  `[mcp_servers.meta-ads]` block into a Codex `config.toml`. The block is
  fenced and spliced in by text; every other line, including other servers and
  the user's comments, is preserved byte for byte.
- **`meta-ads-agent open-url`**, handing OAuth to the Windows browser through
  `explorer.exe`. There is deliberately no Linux browser fallback: a browser
  inside WSL has a different profile, so the round trip would not complete.
- Nothing is installed on the Windows side. Python, Node, uv, pip, npm and the
  repository all stay in WSL, and a test asserts the installer never invokes a
  package manager across the boundary.
- [install-windows-wsl.md](docs/getting-started/install-windows-wsl.md), with
  one install command and one update command, both safe to re-run.

### Fixed

- **Skills referenced files that do not exist once installed.** Eighteen
  references across six skills pointed at `docs/`, `templates/`, `config/`, or
  another skill by a path that only resolves in a repository checkout. They
  broke in every install shape, including the full plugin - the repository was
  simply always there during development. Every path-shaped reference inside a
  skill now resolves inside that same skill; cross-skill and repository
  pointers are named in prose plus an absolute URL.
- `meta-ads-campaign` pointed at `templates/campaign/campaign-plan.yaml` for
  the plan schema, which a standalone skill install does not have.
- `meta-ads-core` sent a user with no MCP connection to
  `docs/getting-started/connect-meta-mcp.md`, likewise absent.
- `meta-ads-tracking` referenced `skills/meta-ads-core/references/safety-policy.md`
  as a repository-root path. It resolved under no install method, including a
  checkout, because nothing tells an agent where the root is.
- The campaign workflow required `meta-ads-agent validate-plan` while the CLI
  was documented as optional and does not ship with the skills, so the
  documented happy path ended at a command most users cannot run.

### Added

- **Preflight checks in every skill**, generated from `packaging/shared/`. The
  official Ads MCP and the local CLI are now checked separately, at the start
  of the work: the MCP by listing tools for names beginning `ads_`, the CLI by
  `meta-ads-agent --version`. "command not found" is treated as the normal
  answer, and no skill may print a `meta-ads-agent` command before the probe.
- **A stated policy for building with no CLI.** Audits, reporting, Ad Library
  research, previews, tracking diagnosis, creative, and optimisation diagnosis
  work through the MCP alone. Campaign writes stop at the plan, because plan
  validation is the gate that catches minor-unit currency arithmetic, a budget
  on two levels, an identity or dataset that is not on the account, and missing
  EU transparency fields - and the user is given four concrete routes forward
  rather than a dead end. No safety rule was relaxed to make this work.
- `skills/meta-ads-core/references/connect-meta-mcp.md` - the host-neutral
  connection guide, inside the skill, so a disconnected session has something
  to act on.
- `scripts/check_skill_packaging.py` - installs the skills the way a host
  would (whole tree, and each directory on its own) into a temporary
  directory, then resolves every reference from there, checks every
  `meta-ads-agent` command named in a skill against the real argument parser,
  and checks the required shared blocks are present. No network, no Meta
  account.
- `scripts/sync_skill_blocks.py` - renders `packaging/shared/*.md` into the
  skills that declare the markers. `--check` runs in CI, so a hand-edited copy
  fails the build.
- `tests/test_packaging.py` - 64 tests over the install shapes, the CLI-present
  and CLI-absent paths, `doctor`'s MCP detection with a controlled `HOME`, and
  the template mapping. Includes negative tests, so the guards are known to
  fail when they should.
- `docs/reference/packaging.md` - the supported install shapes, the rules the
  checks enforce, and what works without the CLI.
- CI now verifies the documented no-install validation route
  (`uvx --from . meta-ads-agent validate-plan …`) against the checkout.

### Changed

- **Templates moved into the skills that document them**, so there is still
  exactly one copy of each: `brand.yaml`, `voice.md`, `account.yaml` and
  `offer.yaml` to `skills/meta-ads-core/assets/`, `campaign-plan.yaml` to
  `skills/meta-ads-campaign/assets/`. The root `templates/` directory is gone;
  the wheel gets its copy through a build-time `force-include`, so
  `meta-ads-agent init` is unchanged. A test fails if `templates/` reappears.
- Install documentation now states the three supported install shapes and what
  each of them gives you, rather than implying the CLI is optional for
  everything.

## [0.1.0] - 2026-09-18

Initial development release. **Not production-ready.** The gap list is in the
README under [What's missing](README.md#whats-missing) - it is long, grouped by
what each gap needs, and worth reading before you point this at an account.

### Architecture

- Meta's official Ads MCP (`https://mcp.facebook.com/ads`) is the primary
  execution layer. The agent calls it directly; nothing in this project sits
  between them.
- A narrow Marketing API fallback, through Meta's official `facebook-business`
  SDK, covers six capabilities the official MCP does not expose. It is an
  **optional** extra, so a default install needs no credentials at all.
- Nine ADRs record the reasoning, including the parts that were rejected.

### Skills

One canonical `skills/` directory, packaged for both Codex and Claude Code
without duplicated content.

- `meta-ads-core` — routing, risk classes, account discovery, plan-then-apply,
  state and resumability, error recovery
- `meta-ads-audit` — read-only account audit, separating fact from
  interpretation from recommendation
- `meta-ads-campaign` — brief to validated plan to paused build to verified
  result
- `meta-ads-creative` — angles that differ by reason rather than wording
- `meta-ads-preview` — placement previews and QA as the activation gate
- `meta-ads-optimize` — diagnose before proposing, propose before applying
- `meta-ads-report` — equal-length period comparisons, attribution-aware
- `meta-ads-tracking` — dataset health, with configuration and evidence
  reported separately
- `meta-ads-research` — Ad Library themes, not clones

### Write safety

- Everything created is PAUSED. The plan model has no field for anything else.
- Nine risk classes, each with a stated approval requirement: `read`,
  `create_paused`, `update_inactive`, `update_active`, `budget_increase`,
  `activate`, `bulk`, `delete`, `pii_upload`.
- Budget changes are reported with old value, new value, and currency read from
  Meta.
- Deletion requires an explicit approval flag **and** a stated reason, and
  refuses an ACTIVE object. Pausing is preferred: deleted objects lose their
  optimisation history permanently.
- No generic "run any Graph call" command, by design.

### Deterministic layer

- `money.py` — one `Money` type carrying minor units, currency, and scale. ISO
  4217 minor-unit digits for zero-, two-, three-, and four-decimal currencies;
  an unknown code raises rather than assuming 100. Meta's own
  `currency_offset` overrides the table.
- Campaign plan, brand config, offer brief, campaign state, and asset manifest
  as Pydantic models that reject unknown fields.
- Platform-constraint validation before any write: account state and payability,
  currency match, budget level, Page and Instagram identity, dataset and event
  presence, destination reachability, EU DSA fields, special-category
  consistency, and local asset type and dimensions.
- State flushed after every create, so an interrupted build resumes instead of
  duplicating. Idempotent by plan reference; a plan edited after objects exist
  blocks the resume.
- Assets deduplicated by SHA-256 per ad account: the same bytes upload once,
  ever.
- Append-only action log. Secrets scrubbed on the way to disk.

### API fallback

Six capabilities, expected to shrink:

| Capability | Why |
| --- | --- |
| `local_image_upload` | no MCP tool ingests a local file |
| `local_video_upload` | same, plus asynchronous transcoding |
| `create_video_creative` | `ads_create_creative` is single-image only |
| `create_existing_post_creative` | `ads_boost_ig_post` covers Instagram only |
| `create_multi_variant_creative` | `asset_feed_spec` is not exposed |
| `delete_entity` | no MCP delete tool |

Graph API version in exactly one place, defaulting to `v26.0`. Video ids are
recorded **before** the processing wait, so a timeout never causes a re-upload.
Writes are never marked retry-safe: a timeout does not tell you whether Meta
applied it.

### CLI

`doctor`, `init`, `capabilities`, `validate-plan`, `state`, and `api`. Dry runs
work before any credentials exist. `doctor` reports MCP readiness and fallback
readiness separately, and never prints a token.

### Research

- `docs/research/current-meta-capabilities.md` — tool-by-tool inventory of
  Meta's official Ads MCP (~90 tools), read from Meta's own documentation, with
  an explicit list of what it does **not** assert
- `docs/research/ecosystem-audit.md` — eleven projects at pinned SHAs, with what
  each does well, does badly, and what nobody was doing
- `docs/research/provenance.md` — per-source license review. **0.1.0 contains no
  adapted third-party material**; every influence is reimplemented or
  reference-only.

### Hosts

- Claude Code and Codex load the same `skills/` directory. `.claude-plugin/` and
  `.codex-plugin/` are thin manifests over it; no skill names a host, and CI
  fails the build if a second `SKILL.md` tree or a host-specific phrase appears.
- Per-host MCP templates in each host's real format:
  `integrations/claude/mcp.json` (`mcpServers` JSON) and
  `integrations/codex/config.toml` (`[mcp_servers.meta-ads]` TOML with a nested
  `oauth.client_id`). Connection commands for both hosts, including
  `codex mcp login`, in `docs/getting-started/`.
- Meta's ads MCP server is generally available; connecting needs an App ID as
  the OAuth client id, not an access token. Acting on another business's
  accounts needs Advanced Access to `ads_mcp_management`.

### Project

- MIT licensed. Independent; not affiliated with Meta, OpenAI, or Anthropic.
- 523 offline tests, 90% line coverage. The SDK boundary is faked; nothing
  reaches Meta.
- CI: format, lint, types, tests on Python 3.11-3.13, a wheel install check,
  manifest validation, single-skills-tree enforcement, template validation,
  pinned Gitleaks over tree and history, and `.gitignore` assertions. Runs on
  every push to `master` and every pull request, and is green on GitHub's
  runners.
- The capability map was spot-checked against Meta's live documentation on
  2026-09-18: the six fallback gaps all still hold.
- Scheduled upstream monitor that opens or updates an issue and never
  auto-merges.

### Roadmap

Not commitments; a statement of direction. Kept short here because the reasoning
lives in the README's [What's missing](README.md#whats-missing).

**Second milestone.** Carousel creatives. Placement-specific assets. Existing
Instagram post campaigns through `ads_boost_ig_post`. Fatigue signal arithmetic
moved into Python. Longer-term reporting and stored period comparisons. Budget
pacing analysis in code. Lookalike audience workflows. Live integration tests.

**Third milestone.** Catalog ads. Lead forms, if Meta exposes them. A/B tests
through `ads_experiment_*`. Multi-account workflows. Scheduled reporting.

**Ongoing.** Shrinking the fallback. Every capability Meta adds to its official
MCP is one we delete.

[Unreleased]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.8.1...HEAD
[1.8.1]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.8.0...v1.8.1
[1.8.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.5.1...v1.6.0
[1.5.1]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.0.2...v1.1.0
[1.0.2]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.9.0...v1.0.0
[0.9.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/bartlomiejborzucki/meta-ads-agent/releases/tag/v0.1.0
