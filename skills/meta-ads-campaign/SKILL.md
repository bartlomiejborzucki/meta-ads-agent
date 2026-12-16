---
name: meta-ads-campaign
description: >-
  Build Meta (Facebook/Instagram) campaigns end to end: turn a brief into a
  validated campaign plan, then create the campaign, ad set, assets, creative,
  and ads - all PAUSED - verify the result, and persist every id so an
  interrupted build can resume. Use for "build a campaign", "create ads from
  this brief", "set up a campaign but don't launch it", "launch this offer", or
  resuming a campaign build that failed partway.
---

# Campaign builder

Everything you create is PAUSED. Activation is a separate, approved step -
read `meta-ads-core` first if it is installed; this skill repeats the parts
it cannot work without.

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

## One post, promoted: the short path

"Boost this Reel" does not need a plan file. When the whole request is one
existing Instagram post, one audience and one budget:

1. `ads_get_ig_media` for the account, with a `limit` and a date or
   `product_type` filter - it returns full media URLs, and an unfiltered read
   is enormous. Show the user the candidates and let them pick; never choose
   the post for them.
2. `ads_boost_ig_post` with `confirmed=false`. It creates nothing and returns
   the plan Meta would build. Its defaults are not the user's - US targeting,
   about 5 USD a day for 6 days, `OUTCOME_TRAFFIC` - so set the country,
   budget, duration and objective from what the user said, and show them the
   plan it returns, in their currency.
3. Only after they approve that plan: `confirmed=true`. The approval hook asks
   here too. Everything is created PAUSED.
4. Preview, report, and ask before activating - steps 6 to 8 below, unchanged.

Use the full pipeline instead when there is more than one ad or ad set, when
the copy or media is new, when EU transparency fields or a special ad category
need a decision, or when the user wants the build recorded and resumable: the
short path writes no plan and no state.

## The pipeline

```
intent → account context → brand/offer context → PLAN → VALIDATE
       → [approval if consequential] → campaign PAUSED/draft → ad sets
       → assets → creatives → ads → preview → QA
       → report → check drafts → awaiting approval → publish → verify
```

Never skip validation. Never activate - or publish a draft - because creation
succeeded.

## 1. Gather

Ask only for what you cannot discover. Everything below is discoverable from
Meta or the workspace, so reading first makes the conversation shorter.

**From Meta** (`ads_get_ad_accounts`, `ads_get_user_pages`,
`ads_get_ig_accounts`, `ads_get_datasets`): account id, currency, timezone,
eligibility, Page, Instagram identity, datasets and their event volume. Save
the account as Meta returned it and cache it, so the plan is checked against
the account it is for - its currency, its minor-unit offset, its timezone:

```bash
meta-ads-agent cache-account account.json --pages <ids> --instagram-accounts <ids> --datasets <ids>
```

**Media already on the account** (`ads_get_ad_images`, `ads_get_ad_videos`):
look before asking for files. An image that is there has an `image_hash`, a
video a `video_id`, and either goes straight into the plan with no upload. Ask
for a file only for what is not there.

**From the workspace** (`.meta-ads/brand.yaml`, `offers/<slug>.yaml`,
`voice.md`): naming conventions, UTM templates, DSA beneficiary and payor,
default countries and CTA, banned phrases, claims policy, thresholds.

**From the user**, if still missing: the offer and its landing page, the budget
and whether it is daily or lifetime, the market, the creative assets, and what
counts as a result.

**For a sales campaign, the numbers that judge it** - the offer's
`economics` (so the margin, which is the break-even cost per order),
`ceilings` (a revenue limit, a print run, a shipping date) and
`decision_rules` (when to extend, change or end). `meta-ads-core` says why;
`new-plan` prints the margin when the offer has them, and says so when it does
not. And the measurement checks in `meta-ads-tracking` - who sends which
event, the cookie banner, the path on a phone - before the first write.

If the offer is vague, write the plan with your assumptions stated in `notes`
rather than interrogating the user. They can correct a plan faster than they
can answer eight questions.

## 2. Choose the structure

Discover current valid values rather than recalling them:

```
ads_get_field_context   → objectives, optimisation goals, CTA types for this
                          account and API version
```

Decisions to make explicitly, and record why in the plan's `notes`:

- **Objective** - follows from what counts as a result. Use current ODAX names
  (`OUTCOME_*`), never a retired objective from an old example.
- **Optimisation goal** - must be valid for the objective. If it optimises for
  conversions, a dataset and an event with recent volume are required.
  Meta's `ads_insights_advertiser_context` is described as an overview of the
  advertiser's business and funnel "to determine the most relevant
  optimization goal" (read 2026-11-11, not yet called here): read it before
  proposing a goal, and treat what it returns as one input, not the answer.
- **Budget level** - campaign (CBO) or ad set (ABO), never both. Meta rejects
  both, and so does the validator.
- **Audience** - broad or defined. Both are defensible; this is a media-buying
  judgement, not a platform rule, so present it as a choice. Under Advantage+
  audience, a narrower age goes in `age_suggestion`: Meta rejects a hard
  `age_max` below 65 or `age_min` above 25 there. Interests have no search
  tool in the MCP - see `meta-ads-audiences`.
- **Placements** - automatic unless specific creative demands otherwise. When
  the campaign belongs on one platform (a Reel optimised for ThruPlay or
  reach on Instagram, say), take **every** position on it -
  `mode: manual` with `platforms: [instagram]` and no `positions` - and let
  delivery find the cheap ones. *Heuristic, default on:* a hand-picked subset of positions
  narrows the auction and lowers Meta's campaign score; use one only for a
  reason you write into `deviations`.
- **Placements are written down, never implied.** An ad set *named*
  "feeds and stories" is on automatic placements unless the plan says
  `mode: manual` with those positions - that happened, for four days, on
  2026-11-30. The read-back after publishing (step 8) catches it; the plan is
  where it is prevented.
- **How many ads per ad set** - *heuristic, default: up to about 100 PLN
  (25 USD) a day, at most two.* At 40 PLN a day Meta delivered practically one
  ad at a time; five ads produced no comparison, and three ads added to a
  running ad set got 102 impressions in 19 hours between them. A new graphic
  is tested by running it alone for a few days, not by adding it to a set
  where an established ad takes the delivery. More ads per set need the budget
  for each to reach the user's volume floors.
- **Spend cap** - optional. Meta rejected a PLN campaign cap below 500 PLN on
  2026-11-03.
- **Advantage settings** - state them. Meta may alter a creative
  automatically, and the user should not discover that from a preview.
  Graph API v27.0 (released 2026-11-04; from the SDK 27.0.1 release notes,
  not yet seen in a build here) turns two on for new objects unless sent:
  product showcase, when a catalog product set closely matches the creative
  (off: `product_extensions.enroll_status`), and device expansion, for a Sales
  ad set targeting specific devices or operating systems (off:
  `targeting.targeting_automation.individual_setting.device: 0`). Ask, and
  record the answer.
- **Deviations** - anything chosen against Meta's recommendation (manual
  placements, Advantage+ audience off, ...) goes in the plan's `deviations`
  with its reason. Ads Manager's per-campaign score drops for each, and the
  user should not mistake a decision for an error.

Background, with the uncertainty marked:
[references/objectives-and-optimization.md](references/objectives-and-optimization.md).

## 3. Write the plan

`.meta-ads/campaigns/<slug>/plan.yaml`. Schema and every field, annotated:
[assets/campaign-plan.yaml](assets/campaign-plan.yaml).

**Start from a draft, not a blank file.** With the CLI:

```bash
meta-ads-agent new-plan --slug <slug> --offer <offer> --budget 70 \
  --assets creatives/a.jpg creatives/b.jpg --write
```

It fills the plan from the offer brief, `brand.yaml` (its `account:` block,
EU transparency fields, special ad categories, Advantage preferences, naming
and UTMs) and the cached account, and prints where each value came from. Copy
comes from `--copy`, or from `campaigns/<slug>/copy.yaml` where
`meta-ads-creative` saves the variants the user chose; media already on the
account goes in with `--image-hash` or `--video-id`. It invents nothing: what
it cannot find it lists, with the flag or the `brand.yaml` field that supplies
it - ask the user for exactly those, and offer to save the lasting ones in
`brand.yaml` so the next campaign does not ask again.

With several copy variants **and** several assets it stops and asks how they
combine, because the two answers are different tests. Put that to the user in
these terms: `--split matrix` is one ad per pairing, each with its own numbers,
all sharing the ad set's budget; `--split multi-variant` is one ad Meta mixes,
with one result and no per-pairing numbers.

The draft has one ad set, the countries, and nothing it would have had to
guess. Add what step 2 decided - the optimisation goal, the audience beyond
countries and ages, placements, `deviations` - by editing the file.

Budgets are **display amounts** with a currency - `70` and `PLN`, never `7000`.
Statuses are PAUSED; there is no field for anything else.

Names and UTMs in a drafted plan are already rendered. In a plan you write or
edit by hand, copy the `naming` templates from `brand.yaml` into the names as
written - `{brand} | {objective} | {date}`, `{audience}`, `{variant}` - and let
the CLI expand them, with the brand's UTM parameters:

```bash
meta-ads-agent render-plan .meta-ads/campaigns/<slug>/plan.yaml          # show
meta-ads-agent render-plan .meta-ads/campaigns/<slug>/plan.yaml --write  # save
```

It never overwrites a UTM parameter already in a URL, and `{date}` is the
plan's own creation date in the account's timezone, so two builds agree on it.
Meta's own macros - `{{ad.name}}`, `{{placement}}` - pass through untouched.
The validator refuses a name that still contains a token. With no CLI, write
the names and URLs out in full instead, and say that you did.

Show the plan to the user before creating anything. A plan is cheap to change
and a campaign is not.

## 4. Validate

```bash
meta-ads-agent validate-plan .meta-ads/campaigns/<slug>/plan.yaml
```

`0` valid, `1` blocked, `2` unparseable. **Fix every error before the first
write.** Warnings are for the user to see, not for you to suppress.

It checks the account exists and is active and payable, the currency matches,
budgets convert cleanly and sit on one level only, the Page and Instagram
identity exist on this account, the dataset and event exist, the destination is
a public https URL with nothing left unfilled (its shape only - it does not
load the page, so open it yourself), EU transparency fields are present when the
plan targets the EU/EEA, special ad categories are consistent with brand
config, and local assets exist and are the type the plan uses them as.

It also holds the copy to the brand's own list: a phrase in `banned_phrases` is
an error wherever it appears. Reword the copy; do not edit the list to get
through. And it warns when an asset's shape does not fit the only placements
it can serve in - a landscape image in an ad set that runs Stories and Reels
alone. That one is a prompt to look at the preview, not a verdict.

It also reports which layer will perform each step. Since 2026-11-04 every
creative mode is the MCP's; a `routing.fallback` finding means a token will be
needed, and the user should hear that before the build.

Pass `--account-file` if you have cached account facts;
[references/campaign-plan-guide.md](references/campaign-plan-guide.md) explains
how to write them.

<!-- shared:no-cli-writes start - generated from packaging/shared/no-cli-writes.md by scripts/sync_skill_blocks.py - edit there -->
## Building with no CLI: stop at the plan

Plan validation is the gate between a draft and spent money. It catches what a
careful reader misses: minor-unit currency arithmetic, a budget on exactly one
level, whether the Page, Instagram identity and dataset exist on this account,
EU transparency fields, special-category consistency, and whether each local
asset is the type it claims.

So when the probe says the CLI is absent: write the plan, show it, and **stop
before the first write.** Do not create objects and validate afterwards - a
wrong campaign that already exists, even paused, is much harder to argue with.

Then offer the routes forward, and say which you recommend:

1. **Validate without installing anything**, if `uv` is on their PATH:
   ```bash
   uvx --from "git+https://github.com/bartlomiejborzucki/meta-ads-agent.git" \
     meta-ads-agent validate-plan <plan>
   ```
2. **Install it**, if they will build campaigns again:
   ```bash
   uv tool install "git+https://github.com/bartlomiejborzucki/meta-ads-agent.git"
   meta-ads-agent doctor
   ```
3. **Build it by hand** in Ads Manager from the plan - it is a complete
   specification.
4. **Keep the plan as the deliverable** and continue with the read-only work.

Offering no route forward is not an answer, and neither is quietly proceeding.
<!-- shared:no-cli-writes end -->

## 5. Create, PAUSED or as drafts, recording as you go

Ask the CLI for the calls, rather than translating the plan yourself:

```bash
meta-ads-agent plan-calls .meta-ads/campaigns/<slug>/plan.yaml --json
```

It returns every call in order - `ads_create_campaign`, each
`ads_create_ad_set`, the uploads, each `ads_create_creative`, each
`ads_create_ad` - with the arguments ready: budgets in minor units, `targeting`
and `creative` as JSON strings, the account id as Meta wants it. Three things
about it:

- **`needs`** lists what a call cannot be made without - an optimisation goal
  the plan left out, a video's thumbnail, the reason Advantage+ audience is
  off. Settle each with the user or the plan; do not fill one in to get past it.
- **`<id:PLAN_REF>`** stands for an id that does not exist yet. Replace it with
  the id Meta returned for that element.
- **Its argument names carry a date** (`schema_read`). Meta changes its tools.
  If a call is rejected, the error is right and the proposal is stale: read
  the error, follow the schema in front of you, and tell the user the map has
  moved.

Add the fields every Meta call carries about the conversation yourself
(`meta-ads-core`).

Record each id **before starting the next call**. This is what makes a failure
resumable instead of duplicating. Each call comes with its `record` command:

```bash
meta-ads-agent record object <slug> --type campaign --plan-ref campaign --id <id> --status PAUSED
meta-ads-agent record object <slug> --type ad_set --plan-ref 'ad_sets[0]' --id <id>
```

The stage follows from what is recorded; there is nothing else to set. The
record goes through a lock and is tied to the plan it was built from, so a
second session, or a resume, reads the same truth. Do not write `state.json` by
hand when the CLI is there.

```
1. ads_create_campaign   → record
2. ads_create_ad_set     → record each
3. uploads               → record asset, see below
4. ads_create_creative   → record each
5. ads_create_ad         → record each
```

If a call fails, stop, and record that too - without `--retry-safe` unless Meta
refused the call outright:

```bash
meta-ads-agent record failure <slug> --stage creatives_created --message "<Meta's message>" \
  --code <code> --subcode <subcode> --plan-ref 'ad_sets[0].ads[0].creative'
```

Do not continue past a failure, and do not retry a write without querying Meta
first - a timeout does not tell you whether the object was created.

Where Meta has turned on draft mode for the account, each create returns
`status=DRAFT` and any problems in `active_errors`. Fix those with
`ads_update_entity` as you go - a publish refuses while any staged object has
a blocking error.

### Assets

Upload through the MCP with `ads_creative_upload_media`:

- **A public URL** (a direct link to the file, not a share page that needs a
  sign-in): `upload_source: URL`, `media_type: IMAGE` or `VIDEO`. Works in any
  host.
- **A local file**: `upload_source: LOCAL_FILE` opens Meta's upload app, where
  the user picks the file. Only in hosts that can show interactive MCP Apps
  (claude.ai, Cowork and the desktop app could on 2026-11-03).

A video is usable in a creative once `ads_get_ad_videos` reports it `ready`;
Meta transcodes asynchronously, and a creative built against an unprocessed
video is rejected.

In a terminal host with a local file and no URL, say so and offer the routes:
put the file somewhere public and upload by URL; upload it in Ads Manager and
pass the resulting `image_hash` or `video_id`; or, where the preflight found
the CLI, the deprecated fallback (`meta-ads-agent api upload-image` /
`upload-video`, which needs the `[api]` extra and a token). Do not describe
the upload as done.

If the user already has an `image_hash` or `video_id` - or step 1 found the
media on the account - use it and skip the upload entirely.

When an upload returns, remember it against the file, not only in state:

```bash
meta-ads-agent record asset <slug> --file creatives/a.jpg --image-hash <hash> \
  --plan-ref 'ad_sets[0].ads[0].creative.assets[0]'
```

The file is fingerprinted, so the next plan that uses it - renamed or not - gets
the hash from `plan-calls` and no upload.

### Creative

All MCP since 2026-11-04 ("live": used in a build on 2026-11-03; the rest per
the tool descriptions):

| Mode | How |
| --- | --- |
| single image | `ads_create_creative` - `image_hash` or `image_url` |
| single video | `ads_create_creative` - `video_id` plus a thumbnail (`image_hash` or `image_url`) |
| existing Instagram post | inline in `ads_create_ad` - see below (live) |
| existing Facebook Page post | `ads_create_creative` or inline in `ads_create_ad` - `object_story_id` (`<page>_<post>`) |
| several copy or asset variants | `ads_create_creative` - `multi_media` (2-10 assets, up to five texts each), then its `creative_id` in `ads_create_ad` |
| an asset for one placement only | `ads_create_creative` - `placement_customizations` (2-10, exactly one fallback), then its `creative_id` |
| carousel, 2 to 10 cards | `ads_create_creative` - `cards` |

The CLI's `api create-creative` modes still work, as a deprecated fallback.

A creative's content cannot be changed once it exists - `ads_creative_update`
renames and labels only. To change what an ad shows, build a new creative and
point the ad at it; before reusing or retiring one, `ads_get_creative_ads`
lists the ads that use it.

**An Instagram post goes inline in the ad.** Give `ads_create_ad` a `creative`
of `source_instagram_media_id` (the `id` from `ads_get_ig_media`),
`instagram_user_id` and `call_to_action`. Building a creative from the post
first with `ads_create_creative` and passing its `creative_id` failed with
`ObjectStorySpecRedundant` (1443051) on 2026-11-03; inline worked. For a
"Visit Instagram profile" button the call to action is
`{"type": "VIEW_INSTAGRAM_PROFILE", "value": {"link": "https://www.instagram.com/<login>/"}}`
- without the link the preview fails, and without a call to action Meta shows
a "Learn more" button that goes nowhere (`meta-ads-creative` has the copy
side).

**`ads_boost_ig_post` is the one-call alternative.** It builds campaign, ad
set and ad from the post, and documents that all of them are created PAUSED.
Call it with `confirmed=false` first and show the user its plan: its defaults
are US targeting, about 5 USD a day for 6 days and `OUTCOME_TRAFFIC`, so set
every one of them from the plan before `confirmed=true`. Use the step-by-step
build when the plan has more than one ad set or ad.

Say which one you used and why. Copy and angles come from `meta-ads-creative`.

## 6. Preview and QA

Hand off to `meta-ads-preview`. Render the placements the campaign actually
targets, not just Feed, and check identity, copy, destination, crops, safe
zones, and truncation before anyone is asked to approve spending. Then
`meta-ads-agent record stage <slug> previewed`, and `qa_passed` once QA is
clean.

## 7. Report, then ask

Tell the user what exists: every object with its id and status (PAUSED or
DRAFT), which layer created it, the budget in account currency, where the
previews are, and what QA found.

**In draft mode, check the account's drafts first.** Read
`ads_get_ad_entities` with `object_state=draft` and your campaign in
`object_ids` - every staged object should be one you built, with no
`active_errors`. Then list the other drafts on the account with a small
`limit` (never without `object_ids` or a limit - one account returned 600,000
characters) and show the user any you did not create. An account carried a
campaign, 43 ad sets and 10 ads of drafts from August into the 2026-11-03
build.

Then ask whether to go live. Explicitly. Once. Say what it means: **in draft
mode, publishing is agreeing to spend** - Meta's own tool descriptions
disagree on whether a published campaign starts ACTIVE, so assume it does.

- **Draft mode:** `ads_activate_entity` on the campaign with `object_ids` =
  the campaign, its ad sets and its ads, and nothing else;
  `publish_as_active: true` only if the user asked to turn it on.
- **No draft mode:** activation is top-down - campaign, then ad set, then
  ads - and an active ad under a paused ad set does not deliver.

If they say no, or say nothing, the campaign stays paused or in draft. That
is a complete, successful outcome.

## 8. After publishing

Publishing returns `PUBLISHING` or `ACTIVE`, which proves nothing about
delivery. Before calling it live:

1. **Read it back, field by field.** `ads_get_ad_entities` with the ids in
   `object_ids`, asking for `effective_status`, and for ad sets `targeting`,
   the budgets and `end_time`. `PENDING_REVIEW` or `IN_PROCESS` means Meta is
   still reviewing; `ACTIVE` once it passes. A draft that vanished is not
   proof it was published - the live read-back is. Then compare it with the
   plan. With the CLI, save the read as JSON and:

   ```bash
   meta-ads-agent verify read.json --plan .meta-ads/campaigns/<slug>/plan.yaml --record <slug>
   ```

   Without it, compare every targeting key, budget and date the plan sets by
   hand, and show the comparison. **A planned field the account does not hold
   is a blocking error**, not a warning: an ad set planned for Feed and
   Stories that reads back with no `publisher_platforms` is on automatic
   placements. Report it before anything else and fix it with an edit the
   user approves.
2. **`ads_get_errors`** for the campaign. Report anything there verbatim.
3. **Record it.** `meta-ads-agent record activation <slug>`, and write
   `baseline.yaml` in the campaign directory: today's date and anything Meta
   cannot give back later - for a follower goal, the Instagram follower count
   on launch day and the organic growth before it (`meta-ads-report` explains
   why). Record the limits and any test with its decision rule now, before
   results exist: `record limit`, `record test`.
4. **Set expectations.** First delivery usually shows within 24 hours of
   review; zero impressions after that is a question for `meta-ads-optimize`.
5. **Offer the check-ins.** A look at D+1 (review passed, delivering, no
   errors) and at D+3 (early signal, no changes during learning, and the
   split by age, gender and placement), scheduled if the host can run tasks
   later - see
   <https://github.com/bartlomiejborzucki/meta-ads-agent/blob/master/docs/reference/scheduled-reporting.md>.
   A scheduled check-in says only what to read and where to write it; the
   thresholds, the list of ads and the limits it judges by are read from the
   workspace when it runs, because every decision in between makes a copy in
   the task's text out of date.
6. **Put the end in the calendar.** A campaign with an end date stops by
   itself. Ask whether to extend - with an amount and a date - at least 48
   hours before it ends. An extension is a change to the end date alone, which
   did not restart learning on 2026-12-10; nothing else needs touching.

## Adding an ad to a running ad set

In draft mode a new ad staged into a live ad set carries `status: ACTIVE`, and
publishing it as staged starts it (seen 2026-12). If it should wait: stage it,
set `{"status": "PAUSED"}` on the draft, read it back with
`object_state=draft`, then publish it with `publish_as_active: false`. Any ad
set edit sends all of its ads back to review for a few minutes.

Before adding at all, check the ads-per-budget heuristic in step 2: an ad
added to a small running set rarely gets enough delivery to be judged.

## Resuming a failed build

```bash
meta-ads-agent state <slug>
```

Without the CLI, read `state.json` in the campaign directory yourself; it is
plain JSON and records the stage, every id, and the plan fingerprint.

It reports what exists, which stage failed, whether the failure was retry-safe,
and what comes next. Then re-read those objects from Meta, confirm they match,
and run `plan-calls` again: what is recorded comes back `done` with its id
filled into the calls that remain, so you continue from the first one pending.

If the plan changed after objects were created, the tool blocks the resume -
correctly. Restore the plan that produced them, or start a new slug.

## Duplicating a campaign

"Same as last quarter's, with a new offer" is a new plan, not a copy call:
the copy goes through the same review, validation and PAUSED build.

1. Read the source through the MCP: the campaign, its ad sets with
   `targeting`, `promoted_object`, budgets and bids, and each ad's creative
   with its full fields, not only its id. Save them as one JSON file in the Marketing
   API's field names - the shape is in [references/duplicate-input.md](references/duplicate-input.md).
2. With the CLI:

   ```bash
   meta-ads-agent duplicate-plan source.json --slug acme-webinar-q4 \
     --currency PLN --write
   ```

   Budgets and bids come back as display amounts in the account currency,
   every status is PAUSED, and schedules are left out. Read its notes out
   to the user. Without the CLI, write the plan by hand from the same
   fields, following the same rules.
3. Make the change the user asked for in the new plan, then continue at
   step 4 above. The source campaign is never touched.

A multi-variant creative is not duplicated: say so, and plan that ad by hand
(the MCP can build it again with `multi_media` or `placement_customizations`).

## Regional and regulatory

**EU/EEA delivery** requires DSA transparency fields - beneficiary and payor.
They identify who paid and who benefits, and **they must never be invented**.
Take them from `brand.yaml`, from the account's defaults, or from the user.

**Special ad categories** - credit, employment, housing, social issues,
elections, politics - must be declared. An empty list is a claim the user is
making, not a safe default, and misdeclaring risks account suspension. Never
try to work around a category restriction.

Detail:
[references/special-categories-and-dsa.md](references/special-categories-and-dsa.md).
