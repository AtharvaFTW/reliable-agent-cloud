# CI specification

## TL;DR

CI (continuous integration) examines each change on a clean machine. Ten checks operate at the same time, and each one finds a different type of problem. One more check operates only at night. You can start the same checks locally with `make`.

The pipeline is in [ci.yml](ci.yml). The commands are in the [Makefile](../../Makefile). The release bot is in [release.yml](release.yml).

## The flow

```text
  change on your machine
        |
        |  make push (looks for secrets first)
        v
  push or merge request
        |
        v
  +-----------------------------------------------------------+
  | code only:      lint | types | unit | semgrep | workflows  |
  |                 secrets | audit | mutation                 |
  | with Postgres:  test-integration | coverage                |
  +-----------------------------------------------------------+
        |
        v
  all passed: red if any check above is not green
        |
        v
  the change is ready for review and merge
```

The checks do not wait for each other. If one check fails, the others continue, so that one execution shows all the problems.

The last job, `all passed`, waits for all of them and gives one result. GitHub needs to require only this job before a merge, thus the merge rule does not change when we add a check. The job always operates, also after a failure. If it did not, GitHub would skip it, and GitHub counts a skipped job as passed.

## When it operates

| Trigger | Why |
|---|---|
| Merge request (GitHub calls it a "pull request") | To find problems before they are in `main` |
| Push to `main` | To make sure that `main` itself is healthy |
| Each night at 02:17 UTC | New security holes appear in libraries without a change from us. The slow flaky check also operates then. |

## The checks

| Check | Command | It finds |
|---|---|---|
| Lint | `make lint` | Incorrect layout, probable bugs, forbidden imports |
| Types | `make types` | Incorrect types, and SQL that is built from variables |
| Unit | `make unit` | Incorrect behavior in our own logic |
| Semgrep | `make semgrep` | Dangerous code patterns |
| Workflows | `make workflows` | Broken or unsafe settings in the pipeline files |
| Secrets | `make secrets` | Passwords and keys in files or in the git history |
| Audit | `make audit` | Libraries with known security holes |
| Mutation | `make mutation` | Tests that pass when the code is incorrect |
| Integration | `make up`, then `make test-integration` | Differences between our code and a real Postgres |
| Coverage | `make up`, then `make coverage` | Code that no test runs |
| Flaky (night only) | `make flaky` | Tests that pass or fail by chance |

`make check` starts all the checks that need no database. `make push` looks for secrets and then pushes the branch. It refuses to push from `main`. Only this check is necessary before a push: CI can find all other problems later, but in a public repository a secret is visible immediately.

### Lint

**Tools:** Ruff and import-linter.

Ruff examines layout and probable bugs. It also refuses direct calls to the clock, to random values, and to ID functions outside `adapters/`. These values come from ports, so that tests can control them.

Import-linter protects the order of the modules. For example, `core` cannot import `adapters`. See [architecture.md](../../docs/architecture.md#dependency-rules).

### Types

**Tool:** Pyright in strict mode.

Each function has types, and each type must be correct. The database driver accepts only fixed SQL text. Thus, a query that is built from user input fails this check.

### Unit

**Tool:** pytest.

These tests use only our Python code. They use no network and no database, thus they complete in less than one second.

### Semgrep

**Tool:** Semgrep, with the public rules for Python, security, GitHub Actions, and Docker Compose.

It compares the code with known dangerous patterns, for example `eval()` or a shell command that contains user input. The rules come from the internet at each execution. Thus, a new rule can make this check red without a change to our code.

### Workflows

**Tools:** actionlint and zizmor.

The pipeline files are code, and some jobs can write to the repository. Actionlint finds files that do not work, for example a job that waits for a job that does not exist. Zizmor finds files that are not safe, for example a job that has more access than it needs, or a checkout that keeps the access token.

Zizmor operates at its strictest level. Thus, it also reports an unsafe setting that a person wrote on purpose. It ignores findings of low severity, because these are mostly about style.

The two tools operate offline. They examine only our files, and not the code of the actions that we use.

### Secrets

**Tool:** Betterleaks.

It examines the full git history and also the files that are not committed. If you delete a secret in a later commit, the secret is still in the history, and this check still fails.

The default rules find only text that seems random. Thus, `.betterleaks.toml` adds a rule for a simple password in SQL. The rule has its own tests, and `make secrets` starts them first.

The scanner has no network access, thus it cannot send a secret to a different system.

### Audit

**Tool:** `uv audit`.

It compares each version in `uv.lock` with a public list of known security holes.

### Integration

**Tools:** pytest and Docker Compose.

It starts the same Postgres version that developers use, waits until it is ready, and then does the tests. If a test fails, the log of the database is in the output.

The migrations build a database one time, and each test gets its own copy. One test also runs all migrations up and then down.

### Mutation

**Tool:** mutmut.

It changes our code on purpose, for example `>=` to `>`, and then starts the unit tests. If all tests still pass, they do not protect that line. The tool itself always reports success. Thus, [check_mutants.py](../../scripts/check_mutants.py) reads the result and makes the check red.

It examines only `core` and `runtime`, because these modules contain the rules and need no database.

### Coverage

**Tool:** coverage.py.

It starts the unit tests and the integration tests, and records each line and each branch that they use. The minimum is 90% for the full project. Coverage shows that a line was used. It does not show that a test examined the result. Mutation tests do that.

### Flaky

**Tools:** pytest-randomly and pytest-repeat.

A flaky test sometimes passes and sometimes fails with the same code. All test executions use a random order, which finds tests that depend on a different test. At night, each unit test also operates 100 times, which finds tests that fail only occasionally.

## When a check is red

| Check | What to do |
|---|---|
| Lint | Start `make fmt`. It corrects the layout and simple problems. For a forbidden import, move the code or add a port. |
| Types | Correct the type. Do not hide the error with an ignore comment. |
| Unit, integration | Find the cause. Do not change an expected result to agree with incorrect output. |
| Mutation | See the change with `uv run mutmut results` and `uv run mutmut show <name>`. Add a test that finds it. |
| Coverage | Add a test for the lines in the report. Do not decrease the minimum. |
| Flaky | Use the seed from the output again: `uv run pytest --randomly-seed=<seed>`. Repair the cause. |
| Semgrep | Change the code. If the result is incorrect, add an ignore comment with the reason. |
| Workflows | Correct the setting. If the result is incorrect, add an ignore comment with the reason. |
| Secrets | **Replace the secret first.** After a push to a public repository, other persons can have it. Then remove it from the code. |
| Audit | Update the library. If no repaired version is available, record the risk and the decision. |

## The merge rule

The ruleset `protect-main` on GitHub protects `main`. It applies to all persons, also to the owner of the repository.

| Rule | It prevents |
|---|---|
| Each change needs a merge request | A direct push to `main` |
| `all passed` must be green | A merge while a check is red |
| No force push | A change to the history of `main` |
| No deletion | The loss of `main` |

GitHub finds the job by its name. If you change the name `all passed` in `ci.yml`, change it in the ruleset also. If you do not, GitHub waits for the old name and refuses each merge.

If `main` is red after a merge, GitHub does not undo the merge. Revert the change with a new merge request first, and then find the cause.

## Releases

**Tool:** release-please.

```text
  merge of a feat or fix change
        |
        v
  the bot opens a merge request: new version and changelog
        |
        |  a person selects "Approve workflows to run", and the checks start
        v
  merge of that merge request
        |
        v
  the bot makes the tag and the GitHub release
```

The start of the merge title sets the next version. While the version is less than 1.0.0:

| Title starts with | Example: 0.4.0 becomes |
|---|---|
| `fix:`, `perf:`, `docs:`, `deps:` | 0.4.1 |
| `feat:` | 0.5.0 |
| `feat!:` (a change that breaks existing use) | 0.5.0 |
| `build:`, `ci:`, `test:`, `refactor:`, `chore:` | No release |

The bot writes the version in `pyproject.toml`, `uv.lock`, and `.release-please-manifest.json`. Do not change these versions manually.

The bot uses the token that GitHub makes for each execution. Thus, we do not store a key that can write to the repository. For this reason, a person must start the checks on its merge requests.

## Library updates

**Tool:** Dependabot, with the settings in [dependabot.yml](../dependabot.yml).

Each week it looks for newer versions and opens merge requests. All checks operate on them, and a person decides on the merge.

| It updates | Merge requests | Title starts with | Release |
|---|---|---|---|
| Libraries that the product uses | One for each library | `deps:` | Yes |
| Development tools in `pyproject.toml` | One for all | `build:` | No |
| GitHub actions | One for all | `ci:` | No |

It waits 7 days before it uses a new version. If an attacker changed a release, other persons probably find the problem in that time. Security updates do not wait.

A person must update these versions:

- Semgrep, zizmor, actionlint, and Betterleaks in the `Makefile`
- uv in `ci.yml`
- Postgres in `compose.yaml`. A new major version cannot read the old data, thus it needs a plan.
- dbmate in `compose.yaml`. Dependabot cannot see the age of its releases, thus it cannot wait 7 days.

## Safety of the pipeline

The pipeline itself is a target for attackers. These rules protect it:

- **Read-only access.** The check jobs can read the code and cannot change it. Only the release job can write, and it does not start our code.
- **Fixed versions.** Each GitHub action is pinned to a commit, because a tag can move to different code. The tools also have fixed versions.
- **No stored login.** The checkout step does not keep the access token.
- **Locked libraries.** The build fails if `uv.lock` does not agree with `pyproject.toml`.
- **Time limits.** Each check stops after 10 minutes or less. The night job stops after 30 minutes.
- **No old executions.** A new push stops the execution of the previous push.

## How to add a check

1. Add a command to the `Makefile`, and add it to `make check` if it is quick.
2. Show that it can fail. Add a problem on purpose, see the check become red, and remove the problem.
3. Add its name to the list in `ci.yml`. If you add a new job and not only a name, also add the job to `needs` and to the condition in `all-passed`.
4. Add it to this document.

A quick check operates on each merge request. A slow check operates at night, so that nobody waits for it.

## Not in place yet

| Item | Purpose |
|---|---|
| Signed builds | Shows that a build came from this repository |

When deployment is available, this document will also describe CD (continuous deployment).
