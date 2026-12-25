[日本語](README.ja.md)

# skills

Agent skills shared across multiple repositories. Each skill is a top-level directory (`<name>/SKILL.md`) with supporting files in `references/`, `assets/`, and `scripts/`. Every skill directory includes `LICENSE.txt` so the license text travels with the directory when copied standalone.

English is the base language for every document and template in this repository, and agents read only the English files. Every Markdown file outside `tests/` and dot-directories, plus every file under `*/assets/`, has a Japanese `<stem>.ja<ext>` sibling (`SKILL.ja.md` omits YAML frontmatter so harnesses do not load it as a skill) that is updated in the same commit.

## Skills

| Skill | Role |
| --- | --- |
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

The fDDD skills reference each other's documents and scripts using relative paths to sibling directories (for example, `../fddd-type-model/references/...`). Keep all skills in the same parent directory when placing them elsewhere.

## Installation

```bash
git clone https://github.com/keymsk1124/skills.git
cd skills
./install.sh
```

This links each top-level skill into your user-level skill directories:

- `~/.agents/skills/<name>` → `<name>` in this repository (read by Codex, Pi, and other harnesses)
- `~/.claude/skills/<name>` → `../../.agents/skills/<name>` (read by Claude Code)

If a file, directory, or symlink with the same name already exists and does not point to this repository, `./install.sh` leaves it untouched, reports it, and exits with code 1. `./install.sh --uninstall` removes only the links that point to this repository.

## Running Check Scripts from Project CI

Run `fddd-discover/scripts/check_claims.sh`, `fddd-review/scripts/check_drift.sh`, and similar scripts with the project repository root as the working directory. Projects receive the skill location via the `FDDD_SKILLS_DIR` environment variable (the fallback lookup when unset is defined by the project's workflow rules) and invoke them as `"$FDDD_SKILLS_DIR/fddd-review/scripts/check_drift.sh" specs/<ctx>/coverage.yml`. In CI, pass the checked-out directory of this repository as `FDDD_SKILLS_DIR`.

## Tests

```bash
python3 -m unittest discover -s tests
```

`tests/test_scripts.py` verifies each skill's `scripts/` against fixture data in temporary directories, and `tests/test_layout.py` checks that each skill's `name` matches its directory name and is 1–64 characters of lowercase letters, digits, and single hyphens between words with neither `anthropic` nor `claude` anywhere in it, `LICENSE.txt` matches the root `LICENSE`, frontmatter contains `license: MIT`, every Markdown file outside `tests/` and dot-directories, plus every file under `*/assets/`, has a `<stem>.ja<ext>` sibling (and vice versa), and no `SKILL.ja.md` starts with `---`. Run the suite after any change.

## License

MIT ([LICENSE](LICENSE)). Place an identical copy of `LICENSE` as `LICENSE.txt` in each skill directory, and include `license: MIT` in `SKILL.md` frontmatter.
