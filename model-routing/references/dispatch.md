# Dispatch reference

How to reach each agent and how to tell a limit from a task failure. The config carries the per-machine details; this file carries the shapes that are easy to get wrong.

## Effort ladders

The common ladder is `minimal < low < medium < high < xhigh < max < ultra`. Not every agent exposes every level.

| Agent | Parameter | Accepted levels |
|---|---|---|
| DSH | `reasoningEffort` on the native subagent, or the profile default | `low` … `max` |
| Codex | `-c model_reasoning_effort=<level>` or `model_reasoning_effort` in `config.toml` | `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`, `ultra` |
| Claude Code | `--effort <level>` at launch; the `Agent` tool may inherit it | `low`, `medium`, `high`, `xhigh`, `max` |
| Pi | `--thinking <level>`, or the `:<level>` suffix on `--model` | `off`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max` |

If a level is rejected, do not pass it again. Clamp to the highest accepted level at or below it and say so.

## Transport

Follow the harness's rules for native tools and delegation. For a different agent, resolve `agents.<id>` using `references/config.md`. For CLI commands substitute the agent's `{slug}`, `{model}`, `{effort}` and `{prompt_file}` from the selected target and brief. Report a missing adapter. A manual primary waits for the user's result.

## DSH

Read the active profile's `agent-default-model` and available runtimes. Use the native subagent for supported targets. For `subagent_oar` choose `target.runtime`, then `runtime_by_effort[effort]`, then `default_runtime`. Verify the alias resolves to the requested model and effort. Include the full brief in the one-shot call.

## Codex

```sh
codex exec -m gpt-6.3-astra -c model_reasoning_effort=high - < brief.md
```

- `-` reads the brief from stdin. `exec` is the non-interactive surface. Confirm the Astra id with `pi --list-models` or Codex's model list if the provider renames it.
- `~/.codex/config.toml` holds the default model (`model`) and effort (`model_reasoning_effort`). Do not rewrite it from this skill; override per invocation.
- The Codex status line can show `5h` and weekly windows. A quota error that names the plan or account is account-wide; one that names a model skips that model.
- Inside the Codex harness, `spawn_agent` is the native surface; its model and reasoning-effort parameters vary by version. Pass supported parameters and record `effort=inherited` when the tool controls effort.

## Claude Code

```sh
claude -p --model claude-opus-5-6 --effort high < brief.md
```

- `-p`/`--print` is non-interactive. `--model` takes the id; `--effort` takes `low` … `max`.
- Inside the Claude Code harness, the `Agent` tool accepts a model but may not accept an effort. The session's `--effort` is then the level that applies. If neither is set, record `effort=inherited`.
- Claude usage limits are reported in the result text (`usage limit reached`, `5-hour limit`, `weekly limit`, `resets at`). Treat the reset text as the source for `retry_after`.

## Pi

```sh
pi -p --model anthropic/claude-opus-5-6:high < brief.md
# equivalent:
pi -p --model anthropic/claude-opus-5-6 --thinking high < brief.md
```

- `--model` accepts `provider/id` and an optional `:<thinking>` suffix. `--thinking` overrides the suffix. Prefer `--thinking` when the model id itself contains a colon, as `ollama/gemma4:26b` does.
- `pi --list-models` enumerates what is available; `~/.pi/agent/settings.json` holds `defaultModel`, `defaultProvider`, and `enabledModels`.
- Pi's model ids include the provider prefix. A DSH model id may not; keep the two in separate slugs.
- The `subagent` extension may accept a model and a thinking level. Pass them when it does; otherwise use the CLI.

## Antigravity (Google AI Pro)

```sh
agy --model gemini-4-neon --effort high -p="$(cat brief.md)"
```

Pass the base model id with `--model`, the effort with `--effort`, and the prompt as `-p="<prompt>"`. `agy -p` takes the next argument as its prompt, so always join the prompt to `-p` with `=`. Follow the harness's approval process for tool permissions.

## T3 Code

Choose the tool according to the harness's delegation rules. When using `delegate_task`, supply `target.providerInstanceId` and `target.model`. Pass effort in `target.options` only when supported.

## Passing the brief

Write the brief to a file, then let the command read it from stdin. This avoids shell length limits and quoting bugs.

```sh
brief=$(mktemp -t model-routing-brief.XXXXXX)
cat > "$brief" <<'EOF'
Goal:
Scope:
Constraints:
Verification:
Return:
EOF
codex exec -m gpt-6.3-astra -c model_reasoning_effort=high - < "$brief"
rm -f "$brief"
```

Run from the target worktree. Give each parallel worker its own worktree or output path. Do not paste the parent conversation into the brief.

If a CLI does not read the brief from stdin in your version, pass it as the prompt argument instead (`claude -p "$(cat brief.md)"`, `pi -p "$(cat brief.md)"`). Verify once with `--help`; do not guess.

## Limit signals

| Class | Typical text |
|---|---|
| `quota` | `usage limit`, `quota exceeded`, `insufficient_quota`, `plan limit`, `weekly limit`, `credits exhausted` |
| `rate` | `429`, `too many requests`, `rate_limit_exceeded`, `retry-after`, `slow down` |
| `auth` | `401`, `403`, `invalid api key`, `not logged in`, `OAuth token expired` |
| `model-missing` | `model not found`, `unknown model`, `unsupported model`, `invalid model` |
| `transient` | `500`, `502`, `503`, `504`, `timeout`, `connection reset` |
| `task` | failing tests, wrong output, refusal, incomplete artifact |

A bare `429` is a rate limit, not proof of a quota. A quota word in the same message wins.
