# Architecture

## The main idea

The model is not reliable, and machines stop. Thus, the truth is not in the agent process. The truth is in an **append-only event log** in Postgres.

A worker reads the log, does the next step, and writes the result to the log. If the worker dies, a different worker reads the same log and continues.

```text
  Command center (React)          CLI, API clients
        |  live stream                  |  REST
        v                               v
  +---------------------------------------------------+
  | API: login, roles, limits, event stream           |
  +---------------------------------------------------+
        |                               |
        v                               v
  +---------------------------------------------------+
  | Postgres                                          |
  | runs | events | blobs | queue | effects | budgets |
  +---------------------------------------------------+
        ^  claim, heartbeat             ^  append events
        |                               |
  +---------------------------------------------------+
  | Workers: stateless agent loop                     |
  +---------------------------------------------------+
        |                    |                  |
        v                    v                  v
  Model gateway         Tool proxy          Sandbox
  fake, qwen3.5:4b      keys, effects       no network, no secrets
```

## Start as one program

The code is a **modular monolith**: one program with strict modules. It is divided into services later, when load tests show that this is necessary. Clean module boundaries make that division safe.

```text
src/agentcloud/
  core/            types and rules. No input or output.
  ports/           interfaces: EventLog, Queue, Model, Tool, Sandbox, Clock, Ids
  runtime/         agent loop, worker, timers. Uses core and ports only.
  adapters/        real and fake versions of the ports
    postgres/  ollama/  fake_model/  docker_sandbox/  system/
  api/             HTTP, event stream, login
  observability/   logs, traces, IDs
  apps/            start points: api, worker, cli. Connects adapters to ports.
  incident/  research/  memory/        planned
web/               command center and demo page
migrations/        SQL files
tests/             unit/  integration/  chaos/  sim/
docs/
```

### Dependency rules

| Module | Can import |
|---|---|
| core | Nothing from this project |
| ports | core |
| observability | core |
| runtime | core, ports, observability |
| adapters | core, ports, observability |
| api | core, ports, observability |
| apps | All |

`import-linter` examines these rules in each build. Do not make modules with names such as `utils` or `common`.

**Why:** the runtime does not know that Postgres exists. Thus, a test can use a fake log, and a different log can replace Postgres without a change to the runtime.

## Data

| Table | Contents |
|---|---|
| tenants, api_keys, members | Customers, hashed keys, and roles |
| runs | Status, harness version, `next_seq`, `lease_epoch`, and parent run for copies |
| events | `(run_id, seq)`, type, and data. Append-only. |
| blobs | Large text, for example prompts. The key is the hash of the content. |
| queue | Run, ready time, lease end, worker, and epoch |
| effects | Intent, idempotency key, status, and result |
| budgets | Limit, reserved, and used tokens |

Steps are not a separate table. They are pairs of events: one "started" event and one result event.

### Sequence numbers

Each writer locks the row of the run, takes `next_seq`, and appends the event in one transaction. This includes the API when it adds an approval.

**Why:** with one global counter, transaction 6 can become visible before transaction 5. A client that reads "all after 6" then loses event 5.

### Time

The database clock decides when a lease or a timer ends. Worker clocks can be incorrect. SQL code uses the function `app_now()`. In tests, `app_now()` returns a time that the test sets.

## How a worker does a step

1. Claim a run. The epoch increases by one.
2. Read the events of the run, and calculate the next step.
3. Append the "started" event.
4. Do the model call or the tool call.
5. Append the result event. The database refuses it if the epoch is old.
6. Continue at step 2.

A separate asyncio task sends the heartbeat. Code that blocks the event loop also stops the heartbeat. Thus, put blocking work in a different thread or process.

## How the system prevents double effects

1. Record the **intent**, with one idempotency key.
2. Call the external service with that key.
3. Record the result.

| The worker stops | What the next worker does |
|---|---|
| Before 1 | Starts the step again |
| Between 1 and 2 | Calls with the same key |
| Between 2 and 3 | Calls with the same key. The service returns the first result. |
| After 3 | Uses the recorded result |

The key comes from the run and the step, not from the text of the model. After a restart, a model can write different text.

Some services do not accept a key. Then a lost result is **unknown**. The system reads the external state. If it cannot, it stops the run and asks a human. No software can make this case fully safe.

Commands in the sandbox are different. The sandbox has no network and is disposable, thus the system can do them again in a new sandbox.

## Recovery model

We use **checkpoints**: the worker reads recorded results and continues. We do not do a strict replay of all code, as Temporal does.

The risk is that new code can read old history incorrectly, with no error. Version pinning and replay tests prevent this.

## Technology

| Part | Selection |
|---|---|
| Language and packages | Python 3.14, uv |
| API | FastAPI, Pydantic |
| Database | Postgres, asyncpg, SQL by hand, dbmate for migrations |
| Checks | ruff, pyright (strict), pytest, Hypothesis, import-linter |
| Models | Scripted fake model for tests, qwen3.5:4b on Ollama for real runs |
| Login | Keycloak in a container |
| Logs, traces, metrics | structlog, OpenTelemetry, Grafana in one container |
| Web | TypeScript, React, Next.js |

Docker Compose profiles start each group of local services separately, so that development does not need the full stack.
