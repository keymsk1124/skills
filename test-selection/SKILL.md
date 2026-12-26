---
name: test-selection
description: Select the tests a change can affect by asking Gemini Decision 2 one question per test, and run only those. Use when a pull-request check runs part of a slow suite (UI, end-to-end) and the project can list its tests and summarize its diff.
license: MIT
---

# Test selection

Choose the tests to run for a change one test at a time instead of one class or suite at a time. Decision gives each test a probability that the change affects it, and fixed rules keep the tests that must always run. The scheduled full run still covers every test; this selection shortens the check that runs before integration.

Sending to Decision is optional and limited to use approved by the user and the project. Send only material approved for the [decision-check](../decision-check/SKILL.md) service: file names, hunk headings, declared names and short test descriptions. Remove secrets and private context before sending. Keep this skill and `decision-check` in the same parent directory; the script imports the client from its sibling. When external sending is not approved, run the required tests directly.

## Build the request

The project supplies the lists. Write one JSON object:

```json
{
  "diff": {
    "files": [
      {"path": "app/Theme.swift", "headings": ["struct Theme {"], "names": ["Theme", "shade"]}
    ]
  },
  "tests": [
    {"id": "UITests/CartTests/testAddItem", "name": "testAddItem", "group": "CartTests", "file": "UITests/CartTests.swift",
     "description": "Adds an item to the cart. | launch(...); tap(...)"}
  ],
  "mapped": ["CartTests", "SearchTests"],
  "arg_template": "-only-testing:{id}"
}
```

- `diff.files` lists every changed file with its `path`, unit-test files included: the names of changed tests state what the change does. Add `headings` (hunk headings), `names` (changed types and functions) and `status` (`added`, `deleted`, `renamed`) when available. Run `python3 ~/.agents/skills/test-selection/scripts/select_tests.py --summarize-diff change.patch` on `git diff -U0` output to build this object; it reads declarations in any language that spells them `func`, `def`, `class`, `struct` and the like, and reads the quoted paths git writes for names with non-ASCII or special characters. The summary also records `lines`, the line ranges the change adds or rewrites in the new file (a hunk that only deletes lines adds none), for the project's own tooling; the selection reads `path`, `headings`, `names` and `status`.
- `tests` lists every test the project can run. `id` is unique. `name`, `group` (the class or suite), `file` and a short `description` (the comment above the test and its first lines) give Decision the context to judge; each is a string when present.
- `mapped` (optional) names the groups the project's own mapping table selects for this change, or `*` for every test. The result falls back to it, and a change mapped to every group or to `*` counts as wide. It is a mapping input and fallback list, not a mandatory list: mapped tests follow the threshold in a Decision result. Pass it explicitly when the project has a mapping table; omitting it makes the fallback select every test.
- `required_ids` (optional) lists test IDs that always run, such as the project's required tests from its workflow rules. Each value must match an existing test `id` exactly; a malformed or unknown value makes the request invalid. Required tests are fixed before Decision is asked (`why: required`). The default is an empty list.
- `arg_template` (optional, default `{id}`) formats each selected test into a runner argument. It uses the plain fields `{id}`, `{name}`, `{group}` and `{file}` (no format specs or conversions), for example `-only-testing:{id}` or `{file}::{name}`.
- `threshold`, `wide_floor`, `max_wait` and `purpose` (optional) override the defaults described below.

## Use with required tests

The project's workflow rules decide the test floor. With [agent-workspace](../agent-workspace/SKILL.md), the required tests, the mapping table's tests, and changed test files form the minimum, and test selection proposes additions above it.

```json
{
  "diff": {"files": [{"path": "app/Theme.swift"}]},
  "tests": [
    {"id": "UITests/CartTests/testAddItem", "group": "CartTests"},
    {"id": "UITests/SearchTests/testSearch", "group": "SearchTests"}
  ],
  "mapped": ["CartTests"],
  "required_ids": ["UITests/CartTests/testAddItem"],
  "arg_template": "-only-testing:{id}"
}
```

- Pass the project's mapping in `mapped`. Omitting `mapped` keeps the fallback default of selecting all tests.
- Expand the fixed floor into `required_ids` when it is known, or run that floor in its own step. `mapped` alone does not make mapped tests mandatory.
- To run the required tests separately and use Decision only for additions, keep the required command separate and pass only the other `args`:

```python
import json

request = json.load(open("request.json"))
result = json.load(open("selection.json"))
required = set(request.get("required_ids", []))
extra_args = [arg for entry, arg in zip(result["selected"], result["args"])
              if entry["id"] not in required]
```

When required tests run inside the same command, pass all of `args`; when they run separately, pass only `extra_args`. In both cases, run the required tests and check their actual results. A usable selection or exit code 0 does not show that they ran or passed.

## Run it

Run `python3 ~/.agents/skills/test-selection/scripts/select_tests.py request.json`, or pass the request on stdin. The script needs Python 3.9+ and the standard library.

It asks Decision one yes/no question per test: could the change alter behavior this test verifies? When `required_ids` is non-empty, tests in `required_ids` and changed test files are fixed before sending and are selected without a question; only the remaining tests are asked, and when none remain the script sends no request. The tests share one input, the rendered diff. A request holds at most 1,000 questions and 40,000 estimated tokens, so the script splits larger sets across several requests and repeats the diff in each. The script shortens the diff (names, then headings, then trailing files) until it fits half a request. Each request waits at most `max_wait` seconds (default 30) for the shared quota.

The result is one JSON object:

| Field | Meaning |
| --- | --- |
| `source` | `decision`, `mapped` (fallback), `all` (fallback without `mapped`) or `none` (nothing changed, no tests, or no tests left to ask) |
| `fallback_reason` | The decision-check reason code, or `missing_client`, when `source` is a fallback |
| `selected`, `skipped` | Tests in input order without duplicates. `p` and `confidence` appear only for tests Decision answered; tests fixed before Decision carry no `p` or `confidence`. `selected` entries carry `why` (`required`, `changed_test_file`, `wide_floor`, `probability`, `mapped`, or `all`) |
| `args`, `command` | The `arg_template` result for every selected test, and the same list quoted for a shell |
| `counts` | `tests`, `selected` and `requests` (Decision requests sent) |
| `wide`, `threshold` | Whether the change counted as wide, and the threshold used |

Pass `args` to the test runner. Exit code 0 means a usable selection, including a fallback; exit code 2 means an invalid request, such as a wrong field type, an unknown `required_ids` value, or an out-of-range option (`{"status":"invalid_request","reason":"..."}`).

## What the selection keeps

- **Required tests.** Every test whose `id` appears in `required_ids` is always selected (`why: required`) in input order without duplicates, including with an empty diff or unavailable Decision.
- **Changed test files.** A test whose `file` is a changed path is always selected (`why: changed_test_file`), whatever Decision says. Every test in a changed file runs, because an edit to a helper, shared setup or an import can alter any of them.
- **Wide changes.** When `mapped` contains every group in `tests`, or `*`, the project's mapping sends the change to all tests. Without `required_ids`, the script keeps the `wide_floor` (default 2) most probable tests of each group (`why: wide_floor`). With `required_ids`, tests fixed before Decision count toward each group's `wide_floor` minimum without duplicating slots, and the remaining slots go to the most probable candidates. The probability threshold still selects candidates in both cases (`why: probability`). Under `*`, tests without a `group` count as one group; under a list of groups they receive no floor.
- **Probability.** A test is selected when `p >= threshold` (default 0.25; `why: probability`). For a `noul` answer `confidence` is the larger of `p` and `1 - p`, so `p` alone decides.

## When Decision is unavailable

A missing key, a quota wait, a service error or an oversized input returns the project's own mapping: the tests fixed by `required_ids` and changed files, then the mapped groups, or every test when `mapped` is omitted. A mapping of `[]` leaves the fixed tests. If one of several requests fails, the whole selection falls back. The run always continues with a usable list.

## Tune the threshold

Decision's probabilities are compressed (most fall below 0.3) and their level varies with the change, so the threshold belongs to the project.

1. Record each failure the full run finds: the failing test and the change that caused it.
2. Rebuild the request for that change and read `p` for the failing test.
3. Choose the highest threshold that still selects every recorded failure, and measure `selected` against the size of the project's mapping.
4. Repeat after the suite or the change patterns shift.
