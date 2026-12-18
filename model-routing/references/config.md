# Config reference

`~/.agents/model-routing.yml`. YAML, one file. The skill reads it directly; no generator is required. Validate it with `scripts/validate.rb`.

## Top level

| Key | Required | Meaning |
|---|---|---|
| `version` | yes | `1`. The validator rejects anything else. |
| `updated` | no | Free-form date for humans. |
| `defaults` | yes | Fallback behavior, cooldown, default role. |
| `accounts` | yes | Billing relationships and their agents. |
| `models` | yes | Model ids, vendor, effort ladder, per-agent slugs. |
| `agents` | yes | How to reach each agent and pass a model/effort. |
| `targets` | yes | Named agent + model + effort assignments. |
| `policies` | yes | What to do when a limit is hit. |
| `roles` | yes | Ordered task classification and assignment. |
| `assist` | no | Decision assistance, confidence threshold and delegation conditions. |
| `allocation` | no | Effort floor, ceiling, and adjustment rules. |

## `defaults`

```yaml
defaults:
  role: implementation
  max_hops: 2
  cooldown: 5h
  rate_cooldown: 15m
  fallback_forms: [subscription]
  confirm_cross_form: false
```

| Field | Type | Meaning |
|---|---|---|
| `role` | role id | Used when no role's `when` matches. Must exist. |
| `max_hops` | integer ≥ 0 | Default fallback attempt cap when a policy omits `max_hops`. |
| `cooldown` | duration string | Used when a quota error has no parseable reset time. `5h`, `90m`, `2d`. |
| `rate_cooldown` | duration string | Used after a second rate limit with no `retry-after`. Defaults to `15m`. |
| `fallback_forms` | list of forms | Forms allowed on fallback hops. Defaults to all three when omitted. |
| `confirm_cross_form` | boolean | `true` stops before a fallback that changes `accounts.<id>.form`. |

## `accounts`

An account is the billing relationship, not the vendor's model family. Two accounts may share a provider.

```yaml
accounts:
  openai-sub:
    provider: openai
    form: subscription
    plan: chatgpt-pro
    billing: flat
    agents: [codex, pi]
    limit_windows: [5h, weekly]
    signals: ["usage limit", "rate limit", "429", "try again at"]
```

| Field | Required | Meaning |
|---|---|---|
| `provider` | yes | Who bills: `openai`, `anthropic`, `opencode`, `ollama`, or your own label. |
| `form` | yes | `subscription`, `api`, or `local`. Drives the fallback-form filter and the cross-form check. |
| `plan` | no | Human label: `chatgpt-plus`, `chatgpt-pro`, `claude-max-20x`, `pay-as-you-go`. Never guess it. |
| `billing` | no | `flat`, `metered`, or `free`. Informational. |
| `agents` | no | Agents allowed to use this account. A target whose agent is absent is invalid. |
| `limit_windows` | no | Informational: `[5h, weekly]`, `[monthly]`. |
| `signals` | no | Extra error substrings to classify as a limit for this account. |

The account id is the state key. Keep it stable: renaming it loses the recorded cap.

## `models`

```yaml
models:
  claude-opus-5-5:
    account: anthropic-sub
    vendor: anthropic
    efforts: [low, medium, high, xhigh, max]
    slugs:
      claude-code: claude-opus-5-5
      pi: anthropic/claude-opus-5-5
```

| Field | Required | Meaning |
|---|---|---|
| `account` | yes | Must exist in `accounts`. |
| `vendor` | no | Model family for independence checks: `openai`, `anthropic`, `deepseek`, `google`, `local`. Defaults to `accounts.<id>.provider`. Set it when a reseller hosts another vendor (OpenCode Go hosting DeepSeek). |
| `efforts` | yes | Non-empty subset of `minimal`, `low`, `medium`, `high`, `xhigh`, `max`, `ultra`, in ascending order. |
| `slugs` | yes | Agent id → the exact id that agent accepts. A target whose agent has no slug is invalid. |

The same model can be reached through two accounts (for example Claude Opus on a subscription and on an API key). Define two models with different `account` values, or two targets whose models point at different accounts. Do not hide a second account inside one model.

Antigravity takes a base model id and an `--effort` flag. Define `gemini-4-neon` and `gemini-4-hydrogen` once, and let each target choose the effort.

## `agents`

```yaml
agents:
  codex:
    kind: cli
    command: 'codex exec -m {slug} -c model_reasoning_effort={effort} - < {prompt_file}'
```

| Field | Required | Meaning |
|---|---|---|
| `kind` | yes | `native`, `cli`, `subagent_oar`, or `manual`. |
| `command` | `cli` only | Shell template. Substitutions: `{slug}`, `{effort}`, `{model}`, `{prompt_file}`. |
| `effort_param` | no | Informational: the tool option name (`reasoningEffort`, `effort`, `thinking`). |
| `from_dsh` | no | Adapter used when the caller is DSH and this agent is reached through `subagent_oar`. |
| `native_tool` | no | Informational: the native subagent tool name in that harness. |
| `notes` | no | Free text for the operator. |

`kind: native` means the agent is only reachable from inside itself. From another harness the target is unreachable and the skill must say so.

`kind: manual` means the user runs that app. The skill reports the target and waits; it never dispatches and never uses a manual target as a fallback. Antigravity is not manual: it uses `kind: cli` with `agy -p`.

`kind: subagent_oar`, or `from_dsh.kind: subagent_oar`, is DSH-only. `from_dsh.runtime_by_effort` maps an effort to a configured runtime alias; `target.runtime` overrides it; `default_runtime` is the last resort.

The command runs through a shell. Quote paths and never interpolate untrusted text into it. The brief is written to `{prompt_file}` first.

## `targets`

```yaml
targets:
  astra-high:
    agent: codex
    model: gpt-6.3-astra
    effort: high
```

| Field | Required | Meaning |
|---|---|---|
| `agent` | yes | Must exist in `agents` and have a slug for the model. |
| `model` | yes | Must exist in `models`. |
| `effort` | yes | Must be in the model's `efforts`. |
| `runtime` | no | DSH `subagent_oar` runtime alias; overrides `runtime_by_effort`. |

A target is the assignment unit. If two roles want the same agent and model at different efforts, define two targets. Do not make the skill invent an effort variant.

## `policies`

```yaml
policies:
  independent:
    on_limit: fallback
    chain: [astra-high, opus-high, sonnet-high, flash-max]
    max_hops: 2
```

| Field | Required | Meaning |
|---|---|---|
| `on_limit` | yes | `fallback` or `stop`. |
| `chain` | yes | Ordered target ids tried after the role's own target. Use `chain: []` when `on_limit` is `stop`. |
| `max_hops` | no | Overrides `defaults.max_hops`. Counts dispatched fallbacks, not skipped targets. |
| `require_different_vendor` | no | `true` removes every candidate whose vendor matches an author's vendor in a role with author independence. When omitted or `false`, such a candidate runs only after every other-vendor candidate. See `references/policy.md`. |
| `fallback_forms` | no | Overrides `defaults.fallback_forms` for this policy. |

`on_limit: stop` with a non-empty chain is a warning: the chain is ignored. `on_limit: fallback` with an empty chain is an error.

See `references/policy.md` for task retries and escalation eligibility.

## Form filtering

`fallback_forms` is a whitelist for chain hops, not for a role's primary target. A target whose account form is not listed is skipped before dispatch, like a capped account. The default is all forms; set `[subscription]` to keep metered API and local accounts defined as types but unreachable as fallbacks. A policy may override the default with its own `fallback_forms`. A target whose agent is `manual` is skipped regardless of form, because no agent can dispatch it.

## `roles`

```yaml
roles:
  - id: review
    when: "The task is to review a diff or an artifact for defects before integration."
    use: [astra-med, opus-high, flash-max]
    policy: independent
    vendor: different_from_author
    read_only: true
```

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Unique. Referenced by `defaults.role`. |
| `when` | yes | One or two sentences describing the dominant work. First match wins; file order is priority. |
| `use` | yes | A target id or a list of target ids. |
| `policy` | yes | Must exist in `policies`. |
| `select` | no | `first` (default), `all`, `cross_vendor`. With `first`, the first eligible target wins. `cross_vendor` selects one target like `first` and always applies author independence. |
| `vendor` | no | `any` (default) or `different_from_author`. `different_from_author` never uses the model that produced the work and prefers another vendor; `references/policy.md` gives the rule. |
| `read_only` | no | `true` means the subagent gets no write tools. The role's dispatch must honor it. |

Put the most specific rule first; the first match wins. The example follows that order.

For `select: all`, one subagent runs per target. It is a panel, not a race. For `select: cross_vendor`, only one target runs.

## `allocation`

```yaml
allocation:
  effort_floor: low
  effort_ceiling: xhigh
  effort_adjust:
    - when: "The work is the hardest or subtlest part of the task, or two attempts already failed."
      delta: 1
    - when: "The task is a review or judge of concurrency, security, auth, data migration, or a public API."
      delta: 1
    - when: "The task changes several modules or the spec is ambiguous."
      delta: 1
    - when: "The work is mechanical with a fixed spec."
      delta: -2
    - when: "The work is routine and judgment-light."
      delta: -1
```

| Field | Required | Meaning |
|---|---|---|
| `effort_floor` | no | Defaults to `low`. Caps a negative adjustment. |
| `effort_ceiling` | no | Defaults to `xhigh`. Caps a positive adjustment, not an explicit target. |
| `effort_adjust` | no | Ordered rules; first match wins; at most one applies. `delta` is an integer. |

The common ladder is `minimal < low < medium < high < xhigh < max < ultra`. A model that lacks a level uses the highest listed level at or below the target.

## `assist`

```yaml
assist:
  enabled: false
  threshold: 0.90
  delegate_when:
    - "The task benefits from an independent review."
    - "Independent subtasks can run in parallel."
```

Omitting this section keeps live routing local. When present, supply all three fields. Set the boolean `enabled` to `true` to use the sibling [decision-check](../../decision-check/SKILL.md) client for live routing. `threshold` is an inclusive confidence cutoff from 0 to 1. Calibrate the provisional 0.90 on real requests before enabling assistance. Copy the applicable delegation conditions from the project's workflow rules into `delegate_when` as a non-empty list of non-empty strings.

`scripts/assist.py` reads validated settings through `ruby scripts/validate.rb --assist-json`. A single request sends the task description, a `choice` built from role IDs and their `when` descriptions, and one `noul` per effort and delegation condition. The instructions spell out role priority because the API sorts option IDs. Whenever the config includes `assist`, even with `enabled: false`, reserve `other` for an unmatched task and use up to 254 roles and 999 effort and delegation conditions combined.

The script returns the selected role and its confidence `p` when it meets the cutoff. An uncertain role, `other` or an unavailable response returns `decided_by=agent`. For each condition, a confident yes has `noul > 0.5`, a confident no has `noul < 0.5`, and a tie or low confidence leaves it unresolved.

- `effort_delta` takes the first yes in file order. An unresolved condition before that match yields `null`. All no answers yield zero. Apply the ladder and bounds in `references/policy.md`.
- `delegate` is true for any confident yes, false for all confident no answers and `null` otherwise.
- Failure classification uses the same cutoff. Check account `signals` as case-insensitive substrings, then the table in `references/dispatch.md`. Only unmatched errors go to Decision.
- Role selection and failure classification set a three-second wait budget. A lower `DECISION_CHECK_MAX_WAIT` takes precedence. The HTTP timeout applies to individual socket operations, so a call can take longer. On `busy`, the agent decides locally.

### Evaluate role selection

Run from the skill directory. Extract examples into a new owner-only JSONL file outside all Git worktrees.

```sh
dir=$(mktemp -d)
python3 scripts/route_eval.py extract "$dir/routes.jsonl" --since 2026-12-14
```

`extract` scans all dates in `~/.claude/projects/**/*.jsonl`. Use `--projects` to choose the history directory and `--since` to set the first local date. Each configured role on an assistant `route:` line supplies a reference label. The extractor accepts `decided_by=agent` and lines without that field and skips `decided_by=decision`.

The input comes from the assistant's text around the route line. For delegated work, the extractor prefers the title and opening of the brief from `delegate_task`, `t3_thread_launch` or `Agent`. It pairs calls and delegated routes in order when their counts match within a turn, including across tool results. It uses the assistant text when the pairing is unclear or the brief is too short. It removes route lines and notification headers and takes up to three sentences (600 characters). It keeps descriptions of at least 40 characters. User messages, tool results and thinking blocks stay out of the input.

Review the file locally. Check repeated descriptions against their roles, remove private details and keep only approved examples. Both commands below send data to the service even with `assist.enabled: false` and use the client's standard wait budget.

```sh
python3 scripts/route_eval.py evaluate "$dir/routes.jsonl" --limit 300
python3 scripts/route_eval.py evaluate "$dir/routes.jsonl" --limit 300 --no-other
```

`evaluate` uses the same sample for the same file and limit. By default it asks the live routing questions. With `--no-other` it restricts the choice to the configured roles (at least two). Both modes reserve `other` and reject it as a configured role or reference label.

The report gives overall agreement with historical roles, a confusion matrix (rows are historical, columns predicted) and accepted counts and agreement at each cutoff. `other` counts as a mismatch overall and abstains at every cutoff. The candidate is the lowest tested cutoff from 0.50 to 1.00 in steps of 0.05 with at least 20 accepted examples and 90% agreement. A missing candidate means the sample provides insufficient support. Validate a candidate on fresh examples before adopting it.

## Validation rules

The validator checks these. Fix errors; review warnings.

- Required top-level keys exist; `version` is `1`.
- Every account has `provider` and a valid `form`; listed agents exist.
- Every model has an existing account, at least one valid effort, and at least one slug whose agent exists.
- Every target's agent has a slug, its effort is in the model's ladder, and its agent is allowed by the account.
- Every policy chain target exists; `fallback` has a non-empty chain.
- Every role id is unique, `when` is not empty, and `use` targets exist. `select` is `first`, `all`, or `cross_vendor`; `vendor` is `any` or `different_from_author`; `read_only` is a boolean.
- Every policy's `max_hops` is a non-negative integer and `require_different_vendor` is a boolean.
- `defaults.role` exists; `defaults.max_hops` is a non-negative integer.
- `defaults.cooldown`, `defaults.rate_cooldown`, `defaults.fallback_forms`, and `defaults.confirm_cross_form` have the right types when present. Every listed fallback form is `subscription`, `api`, or `local`; a policy's `fallback_forms` follows the same rule.
- Allocation floor ≤ ceiling; deltas are integers.

## Secrets

Never put an API key, OAuth token, or cookie in this file. The agents read their own credentials. If a provider needs an environment variable, document its **name** in a comment next to the account, never its value.
