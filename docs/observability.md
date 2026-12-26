# Observability and the command center

## The goal

For each run, you can answer these questions in one minute:

- What did the model get, and what did it return?
- Which tools did it use, with which input and result?
- What changed outside the system, and who approved it?
- Why did a step fail, and what did the system do then?
- How much time, how many tokens, and what cost?

## Two different records

| | Event log | Telemetry |
|---|---|---|
| Purpose | The truth about each run | The condition of the system |
| Location | Postgres | Grafana: logs, traces, metrics |
| Can lose data | Never | Yes, a small quantity is acceptable |
| Contains full prompts | Yes, in `blobs`, with access control | No, only sizes, times, and IDs |
| You use it to | Examine, continue, and copy a run | Find slow parts and failures |

The command center reads the **event log**. The same log recovers a run after a crash. Thus, the screen cannot show a different story from what the system used.

## What the system records

**Each model call**

- Before: model, parameters, prompt version, the full messages, the available tools, and the reserved tokens.
- After: the full response, the selected tool calls, the thinking text if the model returns it, the tokens, the time to the first token, the total time, and the stop reason.
- Problems: each retry, timeout, and change to the fallback model.

**Each tool call**

- Before: tool, input, idempotency key, and if approval is necessary.
- After: result or error, exit code, time, and size.

**Each system event**

- Run created, claimed, continued by a different worker, waiting, approved, cancelled, or complete.
- Budget empty.

A worker that lost its lease cannot write to the event log. Thus, "lease lost" and "late write refused" go to the telemetry.

If a worker dies during a model call, the log has a "started" event with no result. The command center shows this as **lost call**. The provider can charge for it, thus its reserved tokens stay in the budget.

**One limit:** you see all that went into the model and all that came out. You do not see its internal reason. The thinking text is useful, but it is not proof of why the model did something.

## IDs

Each log line, trace, and event has these fields when they are known:

`tenant_id`, `run_id`, `seq`, `attempt`, `worker_id`, `lease_epoch`, `harness_version`, `trace_id`

With these, you can go from a slow trace in Grafana to the run in the command center, and back.

A run can continue for days, but a trace must be short. Thus, each claim of a run is one trace, and links connect the traces of one run.

For model calls, use the names from the OpenTelemetry conventions for generative AI. These names can change, thus keep them in one file.

## Command center screens

| Screen | It shows |
|---|---|
| Trace command in the terminal | The full timeline of one run |
| Grafana dashboards | Error rate, delay, queue length, tokens each minute |
| Runs | All runs, with status, tenant, time, tokens, and cost. Filters. |
| Run timeline | Each step, live |
| Model call | The exact input and output, and the difference from the call before it |
| Cost | Tokens and cost for each tenant, run, and model |
| Workers and queue | Live workers, leases, queue length, dead letters |
| Search | Text search in all transcripts of a tenant |
| Versions | Runs and errors for each harness version |
| Effects | Each external effect with its intent, key, and result |
| Approvals | Requests that wait, and who decided what |
| Copy a run | Start a new run from a selected step |

The run timeline:

```text
 Run 7f3a   research-agent v12   RUNNING   00:04:12   18,240 tokens
 ------------------------------------------------------------------
  1  created       by API key "demo"
  2  claimed       worker-a, epoch 1
  3  model call    qwen3.5:4b    2.1 s    1,204 in   88 out   [open]
  4  tool call     http_fetch    0.4 s    200 OK              [open]
  5  model call    qwen3.5:4b    LOST CALL: worker-a stopped
  6  claimed       worker-b, epoch 2
  7  model call    qwen3.5:4b    2.3 s    2,911 in  140 out   [open]
  8  tool call     send_message  key 7f3a-8   waits for approval
 ------------------------------------------------------------------
```

## Storage

Each model call sends the full conversation again. If you store it each time, the log becomes very large. Thus, store each message one time in `blobs`, with a keyed hash as the key. The event contains the list of hashes.

Keys in `blobs` include the tenant. If two tenants could share a blob, one tenant could find out what the other tenant stored.

## Security

- The command center uses the same login and roles as the API. A viewer cannot approve.
- Remove secrets before the system saves a text. If a secret still gets through, replace it first, and then erase the text in `blobs`. The event stays.
- Web pages and model output are untrusted. The command center shows them as text and never as HTML.
- Record each time when a person approves, cancels, or copies a run.

## Alerts

Add an alert when one of these occurs:

- A double effect. The limit is zero.
- A run without progress for longer than its limit.
- Dead-letter runs increase.
- The start delay of runs is above its target.
- A tenant uses its budget much faster than normal.
