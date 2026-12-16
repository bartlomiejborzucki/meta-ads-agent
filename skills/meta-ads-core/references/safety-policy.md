# Write safety and approval policy

Meta's MCP write tools execute immediately, with no undo and no confirmation
screen. The approval model lives here, in the workflow, because that is the
only place it can live - the reasoning is recorded in
[ADR-004](https://github.com/bartlomiejborzucki/meta-ads-agent/blob/master/docs/architecture/adr/ADR-004-write-safety.md)
and, for draft mode,
[ADR-012](https://github.com/bartlomiejborzucki/meta-ads-agent/blob/master/docs/architecture/adr/ADR-012-mcp-coverage-and-draft-mode.md).

The failure is asymmetric. A paused campaign the user did not want costs a
minute of cleanup. An activated one costs their budget.

## Draft mode

*As of 2026-11-04, from the tool descriptions and a build on 2026-11-03.*

Meta is turning on a draft mode account by account. Where it is on:

- `ads_create_campaign`, `ads_create_ad_set` and `ads_create_ad` do not create
  live objects. They stage them in the account's Ads Manager draft and return
  `status=DRAFT` with the id. Validation problems come back in `active_errors`.
- `ads_activate_entity` **publishes**. With `object_ids` it publishes exactly
  those objects; without them, a draft campaign publishes its whole staged
  subtree. `publish_as_active` asks for the target to be turned on.
- An edit to a published object is staged too (`is_draft: true`) and does
  nothing until that edit is published. The exception is a pause-only update
  (`{"status": "PAUSED"}`), which applies live at once.
- Discarding a draft is `ads_update_entity` with `discard_draft_changes`: the
  first call previews what would go, the second, with its
  `confirmation_token`, removes it. It cannot be undone.

Seen on a running campaign in December 2026 (PLN account, draft mode on):

- **A new ad staged into a live ad set carries `status: ACTIVE`.** Published
  as staged, it starts delivering. To add an ad that should wait: stage it,
  set `{"status": "PAUSED"}` on the draft with `ads_update_entity`, read it
  with `ads_get_ad_entities` (`object_state=draft`) to see the pause staged,
  then publish it with `publish_as_active: false`.
- **Resuming a paused live ad** is `ads_activate_entity` with `entity_id` and
  `entity_type` and **no** `object_ids` - those are for drafts. Read the ad
  with `object_state=draft` first: without `object_ids`, a live object with
  staged edits publishes them too.

Meta's descriptions disagree on what publishing a new campaign does:
`ads_create_campaign` says published objects "go live ACTIVE", and
`ads_activate_entity` says publication "preserves staged status unless
publish_as_active". Do not bet the user's budget on either: **publishing is
the `activate` class.**

Without draft mode, the create tools make PAUSED objects and everything below
applies as written.

## Risk classes

### `read` - no approval

Insights, entity listings, previews, dataset stats, activity logs, Ad Library,
help articles. Read freely. Reading is how you avoid guessing.

### `create_paused` - no approval beyond the original request

Creating campaigns, ad sets, ads, and creatives **as PAUSED**, or as drafts,
when the user asked you to build something. "Build me a campaign for this offer" is
sufficient authority to create the structure, because nothing spends.

Do not interpret it as authority to activate.

### `update_inactive` - no approval beyond the request

Editing an entity that is already paused, when the user asked for the edit. It
cannot move money today.

### `update_active` - explicit approval

Changing targeting, schedule, placements, bid, or optimisation on a **live**
entity. Delivery shifts, and on a live campaign that has costs.

Pausing a live entity is also this class. It stops spending rather than
starting it, so it is the safe direction - but confirm the entity list first,
because pausing the wrong ad is a real loss.

### `budget_increase` - explicit approval

Any budget change, **in either direction**, on any entity. The name says
"increase" because raising is where the money goes; a cut is here too,
because on a live entity it changes delivery and on a paused one it changes
what activation will spend. It is not `update_inactive`. Report:

- the current value, read from Meta, in the account currency
- the proposed value in the same currency
- the delta, and the percentage
- which level the budget sits on (campaign or ad set)

Never present a number without its currency, and never convert between
minor units and display amounts in your head: when the preflight found the
CLI, `validate-plan` does the arithmetic; when it did not, show the working -
the account's `currency_offset`, the minor-unit value, the display value - so
the user can check it.

### `activate` - explicit approval, after preview and QA

`ads_activate_entity` starts spending, and it is also the tool that publishes
drafts. Requirements before you ask:

1. The structure exists and has been verified against the plan.
2. Previews have been rendered for the placements the campaign targets.
3. QA passed - identity, copy, destination, crops, truncation.
4. The user can see what they are approving.
5. **In draft mode, the account's drafts have been checked.** Read
   `ads_get_ad_entities` with `object_state=draft` and your campaign in
   `object_ids`: every staged object under it should be one you built, and
   `active_errors` should be empty. Then list the other drafts on the account
   with a small `limit` and show them to the user - an account can carry
   months-old drafts (one had a campaign, 43 ad sets and 10 ads from August),
   and a careless publish can take them along.

Then publish by `object_ids`, naming the campaign, its ad sets and ads -
nothing else. `allow_partial_publish` and `ignore_validation_errors` each
need the user to have seen what they skip. `publish_as_active` only when the
user asked to turn the campaign on.

Publishing a staged edit to an object that is already live is not this
class: it is the class of the edit (`update_active`, or the budget rule).
Publish just that object (`object_ids` = its id, `publish_as_active` false).

After a pause, never call `ads_activate_entity` - it is not a "commit" step,
and it can undo the pause or publish unrelated edits. Verify with
`ads_get_ad_entities`.

**After any write, read it back.** A call that succeeded says what was sent,
not what Meta holds. After a build or publish, read the ad sets with
`targeting` and compare with the plan field by field; after an edit, compare
with the read from before it - `targeting` replaces the whole spec, so an edit
meant for one key can drop every other. Where the CLI is installed,
`meta-ads-agent verify` does the comparison. A planned value missing from the
account is a blocking finding, reported before anything else - an ad set
planned for Feed and Stories once read back with no placements at all and had
been on automatic placements for four days.

Without draft mode, activate top-down: campaign, then ad set, then ads. An
active ad under a paused ad set does not deliver, which is a confusing state
to debug.

### `delete` - explicit approval, and a reason

**Deleted objects lose their optimisation history permanently. Paused objects
keep it.** Pausing is almost always the better answer, so before proposing a
deletion, say why pausing is insufficient.

Through the MCP, deleting a campaign, ad set or ad is `ads_update_entity` with
`{"status": "DELETED"}`; `ads_creative_delete` deletes a creative no ad uses.
Discarding drafts is the same class. The deprecated CLI path refuses an
ACTIVE object outright and `--dry-run` shows what would go. It also requires
`--approved` and `--reason` - but those are flags you pass yourself, and the
approval hook does not see a shell command. They record that the user approved;
they do not check it. Pass `--approved` only after the user approved this
deletion, in this conversation.

### `bulk` - show the list, then get approval

Anything touching many entities. Enumerate them first - name, id, current
status, current spend. "Pause the underperformers" is not a list; turn it into
one and have the user confirm it.

### `pii_upload` - explicit instruction and a lawful basis

Uploading the members of a customer list - hashed personal data - is the
highest-risk operation there is. **Meta's MCP does not do it** as of
2026-11-11: the tool for it is gone, a customer-list audience is created
empty, and the user adds people in Ads Manager > Audiences. The class stays,
for any tool that uploads customer data, now or later:

- Only on explicit instruction. Never as a step you inferred.
- Confirm the user has a lawful basis and consent.
- Email and phone must be SHA-256 hashed before transmission.
- Never log the data, never write it to state, never commit the source file.
- Honour opt-outs and suppression lists.
- If you are unsure whether the data may be used this way, stop and ask.

Lookalike, website, and engagement audiences contain no PII and are ordinary
`update_active` work.

## What approval means

Approval is **specific**. It names the entity and the change.

Sufficient:

- "Yes, activate campaign 120210000000001."
- "Publish the webinar campaign - the one you just built - and turn it on."
- "Raise the PL ad set to 70 PLN/day."
- "Pause ads A and B."

Not sufficient:

- "Sounds good" (said while reviewing a plan)
- "Go ahead" (said before seeing what was built)
- "Do whatever you think is best"
- "Make it work"
- Silence

If the user's instruction was explicit and unambiguous to begin with - *"pause
ad 12345"* - that **is** the approval. Do not ask twice for something they
already stated precisely. The gate exists to catch inference, not to add
ceremony.

## When the host asks or refuses

Some hosts run a check of their own on each Meta MCP call before it runs:
this project ships one as a plugin hook where the host supports it. It may
show the user a confirmation prompt, or refuse the call with a reason that
starts `meta-ads-agent:`.

- **A prompt is the host's, not yours.** If the user already approved this
  specific change, do not ask a third time; tell them the host will confirm it.
- **A refusal is the safety model working.** Report it with its reason. Do not
  retry with a different tool, the CLI, or the fallback to get the same effect.
- **A user who declines the prompt has declined the change.** Say what did not
  happen, and stop there.

## Never

- Activate or publish anything the user has not seen.
- Publish a draft without `object_ids`, or sweep someone else's drafts into a
  publish.
- Call a build or an edit done before reading it back.
- Change a budget without showing both values and the currency.
- Assume a budget number is dollars.
- Create anything ACTIVE.
- Delete when pausing would do.
- Retry an ambiguous write without querying Meta first.
- Use the CLI to route around any of the above.
- Route around a confirmation the user declined, or a call the host refused.

## Profiles

`.meta-ads/brand.yaml` can set `profile: conservative | standard |
experimental`. It affects how many variants you propose and how verbose reports
are. **It never relaxes an approval gate.** There is no autonomous mode.
