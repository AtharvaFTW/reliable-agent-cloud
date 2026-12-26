# Invariants

An invariant is a rule that must always be true, also during a crash. Each change to this file needs a review.

| ID | Rule |
|---|---|
| I1 | The event log only gets new events. No event changes or disappears. |
| I2 | Only the worker with the current lease epoch can write to a run. |
| I3 | The system records an intent before it causes an external effect. |
| I4 | One intent causes a maximum of one effect, if the service accepts an idempotency key. If it does not, an unknown result stops the run and asks a human. |
| I5 | A step with a recorded result does not operate again. |
| I6 | A model call starts only if the remaining budget is sufficient for its reservation. |
| I7 | A client that connects again gets each event one time and in sequence. |
| I8 | A tenant cannot read or change the data of a different tenant. |
| I9 | Each model call and each tool call has a "started" record before it starts. It has a result record before the system uses the result. |
| I10 | No secret is in the event log, the logs, the traces, or the model input. |
| I11 | An approval that the system accepted is not lost, also if it comes before the run waits for it. |
| I12 | Each accepted run gets to a final state: completed, failed, cancelled, or dead-letter. |
| I13 | A run stays on one harness version until it ends. |

## How to use the rules

- Each rule has a minimum of one test. Put the ID in the name of the test, for example `test_i4_same_key_causes_one_effect`.
- Show that each test can fail. For example, remove the idempotency key and make sure that the kill test finds double effects.
- The kill test, the load test, and the fault test examine all rules after each execution.
- If a rule fails, stop. Repair the cause before you add a function.
