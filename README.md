[日本語](README.ja.md)

# skills

Agent skills shared across multiple repositories. Each skill is a top-level directory (`<name>/SKILL.md`) with supporting files in `references/`, `assets/`, and `scripts/`. Every skill directory includes `LICENSE.txt` so the license text travels with the directory when copied standalone.

English is the base language for every document and template in this repository, and agents read only the English files. Every Markdown file outside `tests/` and dot-directories, plus every file under `*/assets/`, has a Japanese `<stem>.ja<ext>` sibling (`SKILL.ja.md` omits YAML frontmatter so harnesses do not load it as a skill) that is updated in the same commit.

## Skills

| Skill | Role |
| --- | --- |
| `product-delivery` | Carries a user problem, measurable outcome, and acceptance examples from planning through design, implementation, release, and post-release confirmation; starts at any stage and stops where the request ends |
| `agent-workspace` | Sets workspace rules for delegation briefs, handling findings, test scope baseline and mapping, parallel sessions, and cleanup |
| `fddd` | Entry router for the functional DDD × formal verification workflow; decides which phase to start from |
| `fddd-discover` | Runs event storming and organizes bounded contexts, ubiquitous language, and Claims, and creates `docs/domain/<ctx>/` |
| `fddd-type-model` | Designs ADTs, newtypes, state-transition type signatures, and boundary schemas before implementation |
| `fddd-formal-verify` | Models `formal-check` Claims in Quint or other tools and runs model checking, mutation verification, and counterexample analysis |
| `fddd-implement-verify` | Implements the pure core and thin I/O shell, verified with PBT, EBT, and conformance tests |
| `fddd-review` | Audits fDDD artifacts in a read-only isolated context |
| `fresh-doc-audit` | Audits evergreen documentation and instructions as a first-time reader in an isolated context with no conversation history |
| `decision-check` | Runs typed Gemini Decision 2 checks with shared rate limits and a local record of answers |
| `test-selection` | Selects the tests a change can affect, one Decision question per test, with guards against missed tests and a fallback to the project's own mapping |
| `model-routing` | Assigns work to an agent, model, effort, and account from a declarative table, with subscription-limit fallback rules |
| `review-policy` | Determines whether independent pre-integration review is needed, its depth, round cap, request brief, and how findings are evaluated |
| `ui-guidelines` | Gives rules and a checklist for designing, implementing, and reviewing product UI without generic AI-template defaults: layout, copy, states, motion, visuals, and accessibility |

## How the skills fit together

[product-delivery](product-delivery/SKILL.md) carries a user problem, its acceptance IDs, and evidence from planning through design, implementation, confirmation, release, and outcome measurement. Enter at the stage the request needs, keep one local structured JSON record (default `.agents/delivery/<id>.json`) for handoffs with an owner for each decision and only the stages the work needs, regenerate Markdown or HTML views from that record when a reader needs a snapshot, and stop where the request ends. A short reply with no handoff creates no record.

```mermaid
flowchart LR
    A[Plan] --> B[Design]
    B --> C[Implement]
    C --> D[Confirm]
    D --> E[Release]
    E --> F[Measure]
    B -. requirement change .-> A
    D -. failed check .-> B
    F -. anomaly stop and recover .-> E
    F -. defect .-> C
    F -. unmet outcome .-> A
```

A requirement change returns to planning or design. A failed check returns to the stage that can fix its cause. A post-release anomaly stops rollout and uses recovery first; a defect then returns to implementation and an unmet outcome returns to planning. [Worked examples](product-delivery/references/examples.md) show one acceptance ID across the stages, and [comparison trials](evals/product-delivery/cases.md) give reproducible inputs and judgment points for comparing behavior and cost.

[agent-workspace](agent-workspace/SKILL.md) sets the working rules for delegation briefs, structured handoff records, handling unexpected findings, the required tests and project test mapping as the verification floor, parallel sessions, and cleanup. It works standalone without `.agents/workspace.yml`, pull requests, nightly CI, simulators, or `product-delivery`; concurrent workers return structured deltas with the same record `id` and base version for the coordinator to reconcile. `test-selection` is an optional addition for narrowing a slow suite and never removes the floor.

[review-policy](review-policy/SKILL.md) is the source of truth for whether independent review is needed, its depth, approval, and round cap, including its limited exemption. `fresh-doc-audit` can serve as the documentation review when needed. `model-routing` chooses delegate targets only, not whether or what to delegate. Reuse `fddd` for domain modeling and formal verification and `ui-guidelines` for product UI when they apply.

Skills refer to sibling directories by relative paths (for example, `../fddd-type-model/references/...` or `../review-policy/SKILL.md`). Keep all skills in the same parent directory when placing them elsewhere.

## Try without installing

From this repository root, the optional offline check, view renderer, and trial summary run directly:

```bash
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage ready
python3 product-delivery/scripts/delivery.py check product-delivery/assets/handoff.minimal.json --stage handoff
python3 product-delivery/scripts/delivery.py check product-delivery/assets/handoff.example.json --stage observed
python3 product-delivery/scripts/delivery.py view product-delivery/assets/handoff.example.json --format markdown --lang ja > /tmp/handoff.example.ja.md
python3 product-delivery/scripts/delivery.py view product-delivery/assets/handoff.example.json --format html --lang en > /tmp/handoff.example.html
python3 product-delivery/scripts/delivery.py summarize product-delivery/assets/runs.example.jsonl
```

The tool reads local records only; it never publishes, deploys, approves, or runs tests. A local JSON record is the source of truth for handoffs; Markdown and HTML views are regenerated snapshots written to separate paths, never edited as sources. Use `handoff.minimal.json` (Japanese `.ja.json`) for a light single-stage handoff and `handoff.example.json` for the full saved-search walkthrough across six stages plus a pending fix handback event. `release.example.json` is a release-only record without `schema_version` or `handoffs` and remains valid for the existing release checks. Trial JSONL stays a separate metrics stream. Schema, stage rules, and further example commands are in `product-delivery/references/evidence.md`. `product-delivery/assets/AGENTS.example.md` (Japanese: `AGENTS.example.ja.md`) is a sample to adapt into a project's `AGENTS.md`; it is not applied automatically.

## Installation

```bash
git clone https://github.com/keymsk1124/skills.git
cd skills
./install.sh
```

This links each top-level skill into your user-level skill directories:

- `~/.agents/skills/<name>` → `<name>` in this repository (read by Codex, Pi, and other harnesses)
- `~/.claude/skills/<name>` → `../../.agents/skills/<name>` (read by Claude Code)

Existing entries with the same name are left untouched in both `~/.agents/skills/` and `~/.claude/skills/`, including an already installed `agent-workspace`; `./install.sh` reports the conflict, exits with code 1, and still links the other skills. `./install.sh --uninstall` removes only the links that point to this repository.

## Optional clean trial in a temporary HOME

Verify installation, try the commands through the installed link, and remove only the links without touching your real home:

```bash
tmp="$(mktemp -d)"
HOME="$tmp" ./install.sh
HOME="$tmp" python3 "$tmp/.agents/skills/product-delivery/scripts/delivery.py" check "$tmp/.agents/skills/product-delivery/assets/release.example.json" --stage ready
HOME="$tmp" python3 "$tmp/.agents/skills/product-delivery/scripts/delivery.py" check "$tmp/.agents/skills/product-delivery/assets/handoff.minimal.json" --stage handoff
HOME="$tmp" python3 "$tmp/.agents/skills/product-delivery/scripts/delivery.py" view "$tmp/.agents/skills/product-delivery/assets/handoff.minimal.json" --format markdown --lang ja > "$tmp/handoff.minimal.ja.md"
HOME="$tmp" python3 "$tmp/.agents/skills/product-delivery/scripts/delivery.py" summarize "$tmp/.agents/skills/product-delivery/assets/runs.example.jsonl"
HOME="$tmp" ./install.sh --uninstall
test ! -e "$tmp/.agents/skills/product-delivery"
rm -rf "$tmp"
```

To also check same-name protection, pre-create `agent-workspace` directories in both `$tmp/.agents/skills/` and `$tmp/.claude/skills/` before installing; the install keeps both untouched, reports the conflict with exit code 1, and the uninstall removes only this repository's links.

## Running Check Scripts from Project CI

Run `fddd-discover/scripts/check_claims.sh`, `fddd-review/scripts/check_drift.sh`, and similar scripts with the project repository root as the working directory. Projects receive the skill location via the `FDDD_SKILLS_DIR` environment variable (the fallback lookup when unset is defined by the project's workflow rules) and invoke them as `"$FDDD_SKILLS_DIR/fddd-review/scripts/check_drift.sh" specs/<ctx>/coverage.yml`. In CI, pass the checked-out directory of this repository as `FDDD_SKILLS_DIR`.

## Tests

```bash
python3 -m unittest discover -s tests
```

The suite verifies each skill's layout and scripts against temporary fixture data: `tests/test_layout.py` checks that each skill's `name` matches its directory name and is 1–64 characters of lowercase letters, digits, and single hyphens between words with neither `anthropic` nor `claude` anywhere in it, `LICENSE.txt` matches the root `LICENSE`, frontmatter contains `license: MIT`, every Markdown file outside `tests/` and dot-directories, plus every file under `*/assets/`, has a `<stem>.ja<ext>` sibling (and vice versa), and no `SKILL.ja.md` starts with `---`. Run the suite after any change.

## License

MIT ([LICENSE](LICENSE)). Place an identical copy of `LICENSE` as `LICENSE.txt` in each skill directory, and include `license: MIT` in `SKILL.md` frontmatter.
