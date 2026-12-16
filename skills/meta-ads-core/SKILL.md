---
name: meta-ads-core
description: >-
  Foundation for all Meta (Facebook/Instagram) Ads work: how to route between
  Meta's official Ads MCP and the local API fallback, the write-safety and
  approval model, account context discovery, the brand workspace, campaign
  state and resumability, and error recovery. Use whenever a task touches a
  Meta ad account - audits, campaign builds, creative, previews, reporting,
  optimisation, budgets, pausing, activation - and before using any other
  meta-ads-* skill.
---

# Meta Ads: core operating model

Skills reason. Meta's MCP and the Marketing API execute. The user controls
spending.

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

## Before anything else

1. **Read the account.** `ads_get_ad_accounts`. You need `currency` and
   `timezone` before you can interpret any number, and you should check
   `is_ads_mcp_enabled`, `is_queryable`, and `has_payment_method` before any
   write. An account with no payment method will create objects happily and
   never deliver.
2. **Read the brand workspace** if one exists: `.meta-ads/brand.yaml` for
   defaults and thresholds, `.meta-ads/voice.md` for tone. If the user wants
   one and there is none, create it: `meta-ads-agent init` where the CLI is
   installed, otherwise write the files yourself from the templates in this
   skill's [assets/](assets/) directory - they are the same files.

## Before a paid campaign: the numbers that judge it

A cost per order means nothing without the margin it is spent from. Before
the first sales campaign for an offer, the offer brief
(`offers/<slug>.yaml`, template in [assets/offer.yaml](assets/offer.yaml))
needs three things, and asking for them is part of planning:

1. **`economics`** - price, every per-order cost (printing, shipping,
   packaging) and the payment fee. Price less all of them is the margin: the
   break-even cost per order. Mark an estimate as one and replace it once the
   real figures exist; one campaign ran to its end with shipping and fees
   still guessed. Offer to set `brand.yaml`'s `max_cpa_display` from it.
2. **`ceilings`** - what caps the campaign other than money, with numbers: a
   revenue limit for the business form (a Polish *działalność
   nierejestrowana*, for one), a print run, a shipping deadline. For a revenue
   limit: the headroom left, the forecast with the ads running, a hard point
   to pause at below the limit (orders keep arriving from earlier clicks), and
   the dates to check it. In one campaign the limit, not the ads, stopped the
   scaling. Once the campaign exists, `meta-ads-agent record limit` keeps
   them in its state.
3. **`decision_rules`** - when to extend, change or end, in numbers, agreed
   before launch. Results are then read against a rule, not against a mood.

Measurement is the other pre-launch check: which system sends which event,
what the cookie banner does to the counts, and the buyer's path on a phone.
The `meta-ads-tracking` skill has the checklist.

## Routing: MCP first

```
Does Meta's official MCP have a tool for this?
  yes -> use it
  no  -> say it is not supported; do not improvise
```

As of 2026-11-04 the MCP covers everything the token-based fallback was built
for: media upload, video, existing-post, multi-variant, placement-specific and
carousel creatives, and deletion. The fallback's commands still work for one
more release, as a deprecated path, and the one real use left is a local file
in a host without Meta's upload app (give the MCP a public URL instead, if
there is one). The map is in
[references/execution-routing.md](references/execution-routing.md) so you do
not have to run anything to read it. Never reach for the fallback because it
feels easier. Where the CLI is installed, `meta-ads-agent capabilities <name>`
gives the same answer with the reasoning attached.

When you do use the fallback, say so plainly and say why: *"This host cannot
open Meta's upload app, so the video went up through the deprecated Business
SDK fallback."*

Details: [references/execution-routing.md](references/execution-routing.md).

## Safety: the user controls spending

**Never infer permission to spend money from a vague request.**

| Operation | What you need first |
| --- | --- |
| Read anything | nothing |
| Create campaigns / ad sets / ads **PAUSED**, or as **drafts** | the user asked you to build something |
| Edit a paused entity, or a draft nobody has published | the user asked for the edit |
| Edit a live entity in a way that changes delivery | explicit approval |
| Change a budget, up or down | explicit approval, with old and new shown in account currency |
| Activate anything, or **publish a draft** | explicit approval, after preview and QA - **publishing is agreeing to spend** |
| Publish a staged edit to a live entity | the approval that edit needed: `update_active`, or the budget rule |
| Discard drafts | explicit approval, after showing what would be removed |
| Delete | explicit approval, plus why pausing is not enough |
| Anything touching many entities | show the list, then get approval |
| Upload a customer list | explicit instruction and a lawful basis |

Everything you create is PAUSED, or a draft where Meta has turned on draft
mode for the account (`status=DRAFT`; it is rolling out). Meta's create tools
already do this; never override it. A draft goes live when
`ads_activate_entity` publishes it, and Meta's own descriptions disagree on
whether a published campaign starts ACTIVE - so treat **publishing as
activating**. Even when the user says "launch it", the order is
**build → preview → QA → check the account's drafts → ask → publish**. Publish
only the objects you built, by `object_ids`. Approval given while planning is
not approval to spend. Approval names the entity and the change.

Prefer pausing to deleting: a deleted object loses its optimisation history
permanently, a paused one keeps it.

Full policy: [references/safety-policy.md](references/safety-policy.md).

## Money

Read the account currency before you interpret a budget. A bare "70" is not
dollars - it is 70 of whatever the account bills in, and on some accounts Meta
expects minor units. Do not do this arithmetic in your head - the validator
reports every budget in both units:

```bash
meta-ads-agent validate-plan <plan>
```

When you report a budget change, always give the old value, the new value, and
the currency.

## Plan, then apply

For anything consequential:

```
intent → plan → validate → [approval] → apply → read back → persist
```

**Read back** means reading the objects from Meta after the write and
comparing them with what was meant, field by field - the plan after a build,
the earlier read after an edit (`meta-ads-agent verify` where the CLI is
installed). A successful call is not evidence of the result. A planned value
the account does not hold blocks everything else until the user has seen it.

Write the plan to `.meta-ads/campaigns/<slug>/plan.yaml`, validate it with
`meta-ads-agent validate-plan`, and fix every error before the first write.
Once it validates, **execute the plan, not the conversation** - re-deriving
intent from chat history is how an agent drifts from what the user approved.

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

## State and resumability

Record every created id in `.meta-ads/campaigns/<slug>/state.json` **the moment
it exists**, before starting the next write. If a build fails halfway, a rerun
must continue, not start over.

Resuming, where the CLI is installed:

```bash
meta-ads-agent state <slug>     # what exists, and what comes next
```

Without it, read `state.json` directly - it records the stage, the ids, and
the plan fingerprint, and it is plain JSON.

Then re-read those objects from Meta before touching them. **Local state is a
convenience; Meta is authoritative.** The user may have changed things in Ads
Manager, and their change wins until they say otherwise. If local and remote
disagree, report the mismatch and stop.

More: [references/workspace-and-state.md](references/workspace-and-state.md).

## When a call fails

- Show the Meta error - code, subcode, and message. Do not paraphrase it away.
- Say which stage failed and what already exists.
- **Reads** may be retried with backoff. **Writes** may not be retried blindly:
  a timeout does not tell you whether Meta created the object. Query for it
  first, then decide.
- Do not loop. Meta rate-limits, and a retry storm makes a bad situation worse.

Known errors and what they actually mean:
[references/meta-errors.md](references/meta-errors.md).

## Keep responses small

Some Meta reads return more than a conversation can hold. Pass `limit` and
`filters` to `ads_get_ig_media`; always name the campaign in `object_ids` when
reading drafts (`ads_get_ad_entities` with `object_state=draft` - without it,
one account returned about 600,000 characters); ask live reads for named
`fields` at one `level`. Details in
[references/mcp-tool-map.md](references/mcp-tool-map.md).

## What every Meta call carries

Meta's tools now take a few fields about the conversation itself:
`client_conversation_id` (their schemas call it required on every call - make
one up on the first call, then send back whatever the last result returned),
`advertiser_job`, `advertiser_request` in the user's own words, and
`client_model`. Fill them as the schema in front of you says, and keep
anything personal out of them. `ads_get_ad_entities` may also return a
`next_actions` queue: run its required, read-only steps before answering, and
never one that needs the user's confirmation. Details in
[references/mcp-tool-map.md](references/mcp-tool-map.md).

## Tool names change

Meta evolves this MCP. Treat
[references/mcp-tool-map.md](references/mcp-tool-map.md) as a dated map, not a
contract, and prefer these in order:

1. What the connected server actually exposes.
2. `ads_get_field_context` for current field metadata and enum values.
3. A platform VALIDATION error - if it lists supported fields, that list wins
   over anything written here.
4. This project's references.

Never hardcode an objective or optimisation-goal list from memory. They change
with every API version.

## Which skill to use

| The user wants | Skill |
| --- | --- |
| "Audit my account", "what's broken" | `meta-ads-audit` |
| "Build a campaign", "create ads from this brief" | `meta-ads-campaign` |
| "Write me three angles", copy, creative concepts | `meta-ads-creative` |
| "Show me previews", pre-launch QA | `meta-ads-preview` |
| "Why is this getting worse", "should I pause this" | `meta-ads-optimize` |
| "How did last week go", period comparisons | `meta-ads-report` |
| "Is my pixel working", conversion setup | `meta-ads-tracking` |
| "What are competitors running" | `meta-ads-research` |
| Lookalikes, custom audiences, exclusions | `meta-ads-audiences` |
| "A/B test this", "did the test win", lift studies | `meta-ads-experiments` |
| Catalog health, product sets, dynamic-ads readiness | `meta-ads-catalog` |

Do not mutate an account during an audit or a reporting request. Analysis,
planning, and mutation are separate activities, and a user asking "how did last
week go" has not asked you to change anything.

## Honesty

Label what you say:

- **FACT** - read from Meta. Cite the tool and the date range.
- **INTERPRETATION** - your reading of the facts. Say what would change it.
- **RECOMMENDATION** - what you would do, and what it assumes.

If the data is too thin to support a conclusion, say **insufficient evidence**
and say what you would need. Do not derive a metric whose inputs are missing
without saying so. Never invent results, statistics, testimonials, or product
capabilities - in analysis or in ad copy.
