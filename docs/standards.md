# Engineering standards

Google publishes its code and reliability practices. Anthropic publishes how it builds agent systems, but not a full code standard. We use the published parts of the two, and each rule has a check.

## Code

| Rule | Check |
|---|---|
| Obey the [Google Python style guide](https://google.github.io/styleguide/pyguide.html) where ruff can examine it | `ruff` |
| All functions have types | `pyright` in strict mode |
| Modules obey the dependency rules | `import-linter` |
| Names say what a thing is for. Comments say why, not what. | Review |
| No code for a future need | Review |

## Changes

- One change has one topic. Google calls this a [small change list](https://google.github.io/eng-practices/review/developer/small-cls.html).
- Use a merge request for each change. The build must be green before the merge.
- Read the full difference before the merge. Core code needs an independent review.
- For a decision that is difficult to reverse, write a decision record of one page.

## Tests

| Type | What it uses | When |
|---|---|---|
| Unit | No network, disk, or real time | Each save. All tests complete in seconds. |
| Integration | Real Postgres in a container | Each merge request |
| Chaos | Many processes, kills, network faults | Each night, and before each release |
| Simulation | One process that controls time, network, and disk, from one seed | Each merge request with a small number of seeds. Each night with many. |

- Write the test first and see it fail.
- Test the behavior, not the internal calls.
- Use Hypothesis for rules that must be true for all inputs.
- Tests use the scripted fake model. Only a small set of tests uses qwen3.5:4b, and these tests do not stop a merge.
- A flaky test is a bug. Find the cause. Do not only start it again.

## Reliability

- Each external call has a timeout.
- Retry only errors that can go away. Use backoff with jitter, and a maximum number of attempts.
- Each queue has a limit. When it is full, refuse new work with a clear error.
- Each request that changes data accepts an idempotency key. See [Google AIP-155](https://google.aip.dev/155).
- Set a target for the most important values, for example "99% of runs start in 2 seconds". See the [Google SRE book](https://sre.google/sre-book/service-level-objectives/).

## Database

- Write migrations in SQL. Each migration has a way back.
- Change a schema in steps: add the new part, use the two parts, move the data, then remove the old part.
- Set `lock_timeout` in each migration.
- Before you add an index, look at the result of `EXPLAIN (ANALYZE, BUFFERS)`.

## Agents

These rules come from the Anthropic posts about [managed agents](https://www.anthropic.com/engineering/managed-agents) and [containment](https://www.anthropic.com/engineering/how-we-contain-claude):

- The log of the run is outside the agent loop.
- The loop has no state. A new worker can continue with only the run ID.
- Each tool is behind one interface.
- The sandbox and the model never see a credential.
- Limits on network and files give the protection. A prompt does not.

## Security

- No secret in git. `.env.example` shows the names only.
- Each process gets only the permissions that it needs.
- Text from the model, from web pages, and from users is untrusted input.
- The build examines dependencies for known problems.

## A task is complete when

1. Its test passes, and the test failed before the change.
2. `make check` is green.
3. The trace command or the command center shows the new behavior.
4. The merge request explains the design and the failure that it prevents.
