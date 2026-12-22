# Routing policy

The exact order of decisions, and the cases that are easy to get wrong.

## Independence from the author

A role with `vendor: different_from_author` or `select: cross_vendor` runs independently of the author: the model or models that produced the work it reviews or judges. A model's vendor is `models.<id>.vendor`, falling back to the model account's `provider`.

- Identify the authors from the `route:` and `fallback:` lines of the runs that produced the work. Count every model whose output is in that work, including the parent when it edited the work itself. For a judge, the authors are the models behind all candidates. A model the user names as an author counts too.
- Never use a target whose model is an author model. The same model at another effort is still the author's model.
- Split the remaining candidates into other-vendor candidates, whose vendor differs from every author's vendor, and author-vendor candidates. Try every other-vendor candidate in `use`, and in the chain when `on_limit` is `fallback`, before any author-vendor candidate. With `require_different_vendor: true` on the role's policy, drop the author-vendor candidates.
- With `on_limit: fallback`, select the primary from the other-vendor candidates in `use`. When none is usable, start fallback; its candidate list ends with the author-vendor candidates of `use` and the chain.
- Report the authors and `independence=vendor` or `independence=model` for the target that runs.
- When the authors are unknown, keep the candidates and report `independence check did not run`. Do not infer an author from the harness name; one harness can host several vendors.
- If no candidate remains in `use` or, when `on_limit` is `fallback`, in the chain, stop.

## Select a primary

Apply the independence rule before checking availability. Under author independence, the candidates below are only those the rule allows as the primary.

- `first` (default) and `cross_vendor` select one target. `cross_vendor` applies the independence rule even when the role's `vendor` is `any`. Prefer a user-named eligible candidate, otherwise use file order. If no candidate is usable and at least one reachable candidate is capped or blocked, start fallback from the preferred reachable candidate. If none are reachable, report the missing adapters and stop.
- `all` runs one seat per eligible target. Drop unavailable seats without replacement, including seats that fail after retries. Require at least two seats before dispatch and for a panel result. Each seat uses the same preflight checks.

## Preflight

For every target, read its account from the state:

```
entry = state.accounts[account]

blocked  if entry.status == "blocked"
capped   if entry.status == "capped" and (entry.retry_after is missing or in the future)
usable   otherwise
```

An expired cap is usable. Clear it after a successful run, not before; the run itself is the proof.

A cap that names the account is account-wide. If `openai-sub` is capped, these are all out:

- `astra-high` (codex, gpt-6.3-astra, high)
- `astra-med` (codex, gpt-6.3-astra, medium)
- `astra-low` (codex, gpt-6.3-astra, low)

Do not probe a capped account to see if it recovered early. Use the recorded `retry_after`.

Check the adapter and any model-specific limits as well as the account. Use `state.py check <account>` (exit 0 for usable, 3 for unavailable). Stop on a state read error.

## Failure handling

- `quota` and `auth` proceed directly to the state rules below. For `rate`, wait 30–60 seconds or the indicated delay and retry once. For `transient`, retry once. For `model-missing`, report the rejected slug and skip it for this run.
- For `task`, retry once with evidence and missing context. Raise effort by at most one supported step within the configured ceiling. After a second task failure, make at most one last run, then report the evidence and stop. Task failures leave account state unchanged.
  - When a role's `when` fits the deliverable and names earlier failed attempts (`hard-problem` in the example, for code), and that role has not run the task, it takes the last run ahead of file order. This also applies when the failed role's policy has `on_limit: stop`, which covers limits only. When the user named the role, target or model, keep that choice and use the next item. Dispatch the run as a new route with both failures in the brief. This rule fixes the role and effort, so skip `assist.py route` and report `decided_by=agent`. The new route has its own hop count and follows its own policy for limits. When its primary has already run the task, start with its chain. It stays the last run on every target a limit moves it to, so its first `task` failure ends the task.
  - Otherwise, the last run is one chain attempt on the same account under the filters below. When the user named the target or model, only candidates that match it qualify. When no candidate qualifies, report both failures and stop.
- Classify each new failure. Apply state changes before considering another target. A panel uses its seat rule above. For a single target, use the following chain when the primary is unavailable due to a limit or block, or after handling a failure.

## Fallback

Use the policy's `max_hops` and `fallback_forms`, then the corresponding defaults. With neither hop limit set, walk the chain once. Keep one cursor and hop count per route. Targets already tried on the task stay excluded from its later routes. A retry on the same target consumes no hop. `max_hops: 0` allows zero switches.

`last_run` records how the route took the last run in **Failure handling**: `none` before that point, `role` on the new route of the role that takes it, and `chain` for the attempt on the same account.

```
if policy.on_limit == "stop": report and stop
previous = primary, or the first use target when the independence rule removed them all
candidates = chain
if author independence:
    drop author models from candidates
    append the author-vendor targets of use
    move author-vendor targets after the other-vendor targets
    under require_different_vendor, drop author-vendor targets
hops = 0
for target in candidates:
    if hops >= max_hops: break
    skip primary and targets already tried
    skip manual targets, missing adapters and rejected slugs
    skip unavailable accounts and models capped for this run
    skip forms outside fallback_forms
    if last_run == chain:
        skip targets on a different account from previous
        skip targets that do not match the target or model the user named
    if confirm_cross_form and form(target) != form(previous): pause for approval
    announce the switch and dispatch
    hops += 1
    previous = target
    if success: return
    classify failure and update state
    if last_run == chain: break
    if last_run == role and the failure is task: break
    apply failure handling before continuing
    if another role took the last run: return that route's result
report attempts and skipped candidates
```

## State

Use `python3 ~/.agents/skills/model-routing/scripts/state.py` with `cap <account> --kind quota|rate|auth`. When the reset time is known, pass `--until` with an ISO timestamp that includes its UTC offset, such as `2026-12-11T15:00:00+09:00`; `state.py` reads a timestamp without an offset as UTC. Otherwise convert `defaults.cooldown` (quota) or `defaults.rate_cooldown` (rate) to minutes and pass it as `--minutes`. `state.py` does not read the config: with neither option it uses 300 minutes for quota and 15 for rate. Keep one entry per account and the latest 20 events. Store only non-sensitive diagnostic details.

- `quota` → `status: capped`, `retry_after` = parsed reset or `now` + `--minutes` (300 minutes by default).
- `rate` (second hit) → `status: capped`, `kind: rate`, `retry_after` = `now` + `--minutes` (15 minutes by default) or the `retry-after` value.
- `auth` → `status: blocked`, no automatic expiry.
- success on that account → remove a **cap**. A **block** stays until a human clears it.
- expired entries are ignored; `gc` removes them.

Never write a cap for a `model-missing` or `task` failure. A bad model id is a config bug, not a used-up account.

A model-specific cap is not an account cap. If the error names one model (a weekly Opus limit, for example), skip every target of that model for this run, including panel seats, and follow the policy to another model. Another model on the same account is eligible. Do not write an account entry. Write the account cap only when the error names the account or the plan, or a window shared across the account.

Serialize state updates. Use `clear <account>` after success for an expired cap. Reserve clearing an auth block for a human.

## Worked cases

### 1. OpenCode Go rate limit in the middle of a task

`implementation` runs on `flash-high` (DSH, OpenCode Go subscription). The plan returns `429 rate_limit_exceeded`. Wait once, retry; the retry also fails. Record a `rate` cap for `opencode-go` with `--minutes 15` from `defaults.rate_cooldown`, then walk `standard`:

- `astra-med` (OpenAI subscription) — usable. Run it.
- Report: `fallback: flash-high -> astra-med (opencode-go rate; policy=standard)`.

The task restarts from scratch on the new target with the same brief. Do not hand a half-finished artifact to the fallback as if it were verified.

### 2. A subscription cap with no fallback

DeepSeek wrote the change, so `review` runs on `astra-med`. In a UTC+9 session, Codex returns `You've hit your usage limit. Try again at 3:00 PM.` Record `openai-sub` capped until 15:00 (UTC+9). `independent` has a chain, so skip the capped `astra-high` and continue to `opus-high`. If the policy were `no-fallback`, stop and report:

```
stopped: astra-med (openai-sub quota, retry_after=2026-12-11T06:00:00Z)
policy=no-fallback has no chain. No work was run on another account.
```

Do not silently run the review on the author's model.

### 3. Claude 5-hour limit

`final-review` runs on `opus-high`. Claude Code returns `Claude usage limit reached. Resets at 14:00.` Record `anthropic-sub` capped. The role keeps the reviewer off the author's model. If DeepSeek wrote the change, `astra-high` (OpenAI) runs next. If Astra wrote it, skip `astra-high` (the author's model) and `sonnet-high` (on the capped `anthropic-sub`), and run `flash-max`. Report the independence level.

### 4. Rejected model id

A target's slug is wrong for the installed CLI (`model not found`). Do not mark the account and do not retry the same slug. Report the bad slug and apply the fallback policy. Fix the config before the next run.

### 5. Panel seat capped

`panel` uses `[flash-high, astra-high, opus-high]` with `select: all`. `openai-sub` is capped. Drop the `astra-high` seat, run the other two, and report:

```
panel: 2/3 seats (astra-high dropped: openai-sub quota until 15:00)
```

Below two seats, stop and report that the panel cannot run. A one-model panel is not a panel.

### 6. Judge with unknown authors

`judge` uses `select: cross_vendor`. The candidates came from outside the routed runs, and no route line names their models. Take the first target, run it, and say `independence check did not run`. Do not infer an author from the harness name; one harness can host several vendors.

### 7. A single model is capped

`judgment` runs on `opus-high`. Claude Code returns a weekly Opus limit while Sonnet still answers. Skip every Opus target for the rest of the run, including `opus-max`. `standard` walks to `astra-med` (a different account) first, then `sonnet-high` (the same account, now eligible). Do not mark `anthropic-sub` capped; the account still works.

### 8. Subscription-only fallback

`standard` lists `astra-med`, `sonnet-high`, `opus-high`, and `flash-high`. `fallback_forms: [subscription]`. Add an API target to the chain, for example a metered `gpt-api` on `form: api`. The resolver skips it with the other ineligible hops and continues to the next subscription target. Do not mark the account and do not ask; the policy already excludes it. Report the skip as `form not allowed`.

### 9. Failing test

`implementation` on `flash-high` fails the same test twice. The example's `hard-problem` names earlier failed attempts, so it takes the last run: put both failures in the brief and dispatch `astra-high`. If that run fails the test, report all three failures and stop.

If `astra-high` returns a quota error instead, record the cap for `openai-sub` and walk `standard` with the new route's own hop count. Skip `astra-med` (the capped account) and run `sonnet-high` as hop 1. This is still the last run, so a test failure there ends the task.

### 10. Review after an Astra implementation

`hard-problem` ran on `astra-high`. `review` lists `astra-med`, `opus-high`, and `flash-max`. `astra-med` is the author's model at a lower effort, so skip it. `opus-high` (Anthropic) is from another vendor. Run it and report `independence=vendor`.

### 11. Only the author's vendor is left

Opus wrote the change. `openai-sub` and `opencode-go` are capped. In `review`, `astra-med` and `flash-max` are unavailable and `opus-high` is the author's model. In the `independent` chain, `astra-high` and `flash-max` are unavailable and `opus-high` is skipped. `sonnet-high` is a different model from the author's vendor and is the only candidate left. Run it and report `independence=model`. With `require_different_vendor: true`, stop instead.

## Effort adjustment

Apply the first matching `allocation.effort_adjust` rule. Record `effort=inherited` when the tool cannot set effort. A role's target already encodes the normal level; adjustment is for the exceptional case the role cannot know in advance. When the first matching rule repeats the condition that chose the role, apply no adjustment: a task that reached `hard-problem` through two failed attempts runs at that target's effort.

```
base = effective = target.effort
if delta > 0: effective = max(base, min(base + delta, ceiling))
if delta < 0: effective = min(base, max(base + delta, floor))
effective = highest level in model.efforts <= effective
```

Examples with `ceiling: xhigh`:

- `astra-med` + 1 (security or concurrency review) → `high`.
- `astra-high` + 1 (review of a data migration) → `xhigh`.
- `astra-low` − 2 (mechanical) → `low` (floor).
- `flash-high` + 1 → `xhigh`.
- `flash-high` + 2 → `xhigh` (ceiling), not `max`.
- `opus-high` + 1 → `xhigh`.
- `flash-max` + 1 → `max` (the positive delta never lowers the base, even though the ceiling is `xhigh`).

An explicit target at `max` stays at `max`; the ceiling does not demote a deliberate choice. A negative delta can still lower it for routine work.

## Reporting contract

Every dispatch ends with enough information that a reader can reproduce the choice:

```
route: role=implementation target=flash-high agent=dsh model=deepseek-v4.1-flash effort=high account=opencode-go form=subscription decided_by=decision p=0.91
```

For work the agent does itself, write `target=direct` and its own model. `scripts/route_eval.py` uses `target=direct` to tell direct work from dispatches. Add any fields the project's workflow rules require.

```
route: role=bug-fix target=direct model=claude-opus-5-6 decided_by=agent
```

For direct work and dispatches, append `decided_by=decision p=<role confidence>` when using the suggested role or `decided_by=agent` when choosing it yourself. In `shadow` mode the agent always chooses, so append `assist=shadow` after `decided_by=agent` whenever `assist.py route` printed `assist`:

```
route: role=implementation target=flash-high agent=dsh model=deepseek-v4.1-flash effort=high account=opencode-go form=subscription decided_by=agent assist=shadow
```

A role with author independence adds the authors and the level:

```
route: role=review target=opus-high agent=claude-code model=claude-opus-5-6 effort=high account=anthropic-sub form=subscription author=gpt-6.3-astra independence=vendor decided_by=agent
```

Separate several authors with commas (`author=gpt-6.3-astra,deepseek-v4.1-flash`). When the authors are unknown, write `author=unknown independence=unchecked`.

On a switch:

```
fallback: flash-high -> astra-med (opencode-go rate; policy=standard; hop 1/2)
```

On a stop:

```
stopped: role=final-review target=opus-high (anthropic-sub quota; retry_after=...; policy=independent)
```

The report also names dropped panel seats, inherited efforts, and skipped independence checks. Nothing else is required.
