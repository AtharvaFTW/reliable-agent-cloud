# Invariants

An invariant is a rule that must always be true, also during a crash. Each change to this file needs a review.

**In short:** there are 13 rules. For each rule, this file shows the ways in which it can break, with one test for each way.

## The rules

| ID | Rule |
|---|---|
| I1 | The event log only gets new events. No event changes or disappears. |
| I2 | Only the worker with the current lease epoch can do the work of a run. The API can only add a request, such as an approval or a cancel. |
| I3 | The system records an intent before it causes an external effect. |
| I4 | One intent causes a maximum of one effect, if the service accepts an idempotency key and still remembers it. If not, the system does not call again after an unknown result. It reads the external state, or it stops the run and asks a human. |
| I5 | Each step has a maximum of one result. A step with a recorded result does not operate again. A temporary failure is an attempt, not a result. |
| I6 | A model call starts only if the remaining budget is sufficient for its reservation. The reservation covers the input and a maximum output. The model gets that maximum as a hard limit. |
| I7 | A client that connects again sends the number of its last event. The system sends all later events, in sequence and with no gap. The client ignores a number that it already has. |
| I8 | A tenant cannot read or change the data of a different tenant. |
| I9 | Each attempt of a model call or a tool call has its own "started" record before it starts. The system records the result before it uses the result. |
| I10 | A secret that the system holds is never in a record, a log, a trace, or the model input. These contain only its name. A filter removes known secret formats from all other text before the system saves it or sends it to the model. |
| I11 | An approval that the system accepted always gets to the run, also if it comes before the run waits for it. It permits one intent only, with the exact input that the person saw. |
| I12 | Each accepted run gets to one final state: completed, failed, cancelled, or dead-letter. A run cannot stay in any other state without a limit. A final state does not change. |
| I13 | A run stays on one harness version until it ends. The version includes the code, the prompts, and the tool definitions. The system keeps each version until all its runs end. |

## Words in the rules

| Word | Meaning |
|---|---|
| Lease | The right of one worker to operate a run for a limited time |
| Epoch | A number that increases each time a worker claims a run. The database refuses a write with an old number. |
| Effect | A change outside the system, for example a sent email |
| Intent | A saved record of the effect that comes next, with its input and its key |
| Idempotency key | An ID that lets a service find a repeated call. The service then returns the first result and does not act again. |
| Attempt | One execution of a step. A step can have many attempts, but only one result. |
| Reservation | Tokens that the system holds for a call before it starts. After the call, the true number replaces them. |
| Harness | The program around the model: the code, the prompts, and the tool definitions |
| Dead-letter | The state of a run that fails again and again. The system stops it, and a person examines it. |

## How each rule can break

Each test name starts with the ID of its rule. If a test is not in `tests/` yet, it is planned.

### I1: the log only gets new events

| How it can break | Test |
|---|---|
| The application changes an event. | `test_i1_app_cannot_update_an_event` |
| The application deletes an event. | `test_i1_app_cannot_delete_an_event` |
| The application empties the table with `TRUNCATE`, which has a separate permission. | `test_i1_app_cannot_truncate_events` |
| Two workers write an event with the same number. | `test_i1_two_writers_cannot_share_a_number` |
| When the application deletes a run, the database also deletes its events. | `test_i1_deleting_a_run_cannot_remove_its_events` |
| The database stops immediately after it reports that an event is saved. | `test_i1_saved_event_survives_a_database_crash` |
| The application changes or deletes a text, thus an old event says something different. | `test_i1_app_cannot_change_a_text` |
| The application writes its own time in an event. | `test_i1_app_cannot_choose_the_time_of_an_event` |

### I2: one worker does the work of a run

| How it can break | Test |
|---|---|
| An old worker writes after a different worker claimed the run. | `test_i2_old_epoch_cannot_append` |
| A worker examines its epoch, freezes, and then writes. | `test_i2_freeze_after_the_check_cannot_slip_in` |
| Two workers claim one run at the same time. | `test_i2_two_claims_give_one_owner` |
| The application changes the clock of the database, thus a lease ends at an incorrect time. | `test_i2_app_cannot_change_the_clock` |
| The clock of a worker is incorrect, thus it takes a run that has an owner. | `test_i2_wrong_worker_clock_changes_nothing` |
| A worker loses a run and claims it again. Then its old task writes. | `test_i2_same_worker_with_old_epoch_is_refused` |
| The epoch goes back to a lower number, thus an old worker becomes valid again. | `test_i2_epoch_never_goes_down` |
| The system examines the epoch for a new event, but not when a worker renews its lease or ends the run. | `test_i2_every_write_checks_the_epoch` |
| The API does the work of a run. | `test_i2_api_can_only_add_requests` |

### I3: the intent comes first

| How it can break | Test |
|---|---|
| The call starts before the database commits the intent. | `test_i3_intent_is_committed_before_the_call` |
| The system cannot save the intent, but the call starts. | `test_i3_no_intent_means_no_call` |
| A tool calls an external service directly, without the tool proxy. | `test_i3_tool_cannot_skip_the_proxy` |
| One intent covers two effects, and the worker stops between them. | `test_i3_one_intent_covers_one_effect` |
| The call sends data that is different from the intent. | `test_i3_call_sends_what_was_recorded` |

### I4: one intent, one effect

| How it can break | Test |
|---|---|
| A retry makes a new key. | `test_i4_same_key_causes_one_effect` |
| The key comes from the text of the model, which can change after a restart. | `test_i4_key_ignores_the_model_text` |
| The application chooses the key, thus a retry can have a different key. | `test_i4_app_cannot_choose_the_key` |
| A worker saves a second intent for one step, thus one step can cause two effects. | `test_i4_step_has_one_intent` |
| An intent does not name its step, thus the database does not see a second intent. | `test_i4_intent_without_a_step_is_refused` |
| The system records a lost reply as a failure, but the result is unknown. | `test_i4_lost_reply_is_unknown_not_failed` |
| The system calls again after the service forgot the key. | `test_i4_expired_key_is_not_retried` |
| A person starts a dead-letter run again, and the new run makes a new key for an old call. | `test_i4_new_run_keeps_the_old_key` |
| The service does not accept keys, but the system calls again. | `test_i4_no_key_and_unknown_asks_a_human` |
| The first call is still active, and the system reads "key in use" as a failure. | `test_i4_key_in_use_means_wait` |

### I5: one step, one result

| How it can break | Test |
|---|---|
| A new worker starts again from the first step. | `test_i5_restart_repeats_no_finished_step` |
| The database saves a result, but its reply is lost. Then the worker saves the result again. | `test_i5_lost_save_reply_keeps_one_result` |
| The type of a result has a spelling error, thus the database does not see a second result. | `test_i5_misspelled_result_is_refused` |
| A result does not name its step, thus the database does not see a second result. | `test_i5_result_without_a_step_is_refused` |
| A person starts a completed run again, and the run calls the model. | `test_i5_completed_run_makes_no_calls` |
| The system saves a temporary failure as the result, thus the step gets no retry. | `test_i5_temporary_failure_is_not_a_result` |
| The system does not save a final failure, thus the step repeats without end. | `test_i5_final_failure_is_a_result` |
| The system saves a result, but not its text in `blobs`. | `test_i5_result_and_its_text_save_together` |
| A text has a character that the database cannot store, thus its result is lost. | `test_i5_strange_text_is_saved` |

### I6: the budget comes before the call

| How it can break | Test |
|---|---|
| Two calls use the same remaining tokens. | `test_i6_parallel_calls_cannot_overspend` |
| A call has no output limit. | `test_i6_every_call_has_an_output_limit` |
| A retry starts without its own reservation. | `test_i6_each_retry_reserves_again` |
| A worker stops during a call, and the system releases its tokens. The provider can still charge for them. | `test_i6_lost_call_keeps_its_reservation` |
| The system stops after the reservation, but before the "started" record. | `test_i6_reservation_and_started_save_together` |
| The correction after a call occurs two times. | `test_i6_correction_happens_once` |
| A worker saves a failed attempt two times, thus its tokens go back two times. | `test_i6_failed_attempt_gives_back_once` |
| A call uses more tokens than it held, and the database refuses its result. | `test_i6_result_above_the_limit_is_saved` |
| A call gives back more tokens than the run took, thus the total goes below zero. | `test_i6_total_cannot_go_below_zero` |
| A run has no limit. | `test_i6_run_without_a_limit_is_refused` |
| The application raises the limit of a run. | `test_i6_app_cannot_raise_the_limit` |
| An agent repeats its steps without end. | `test_i6_endless_loop_stops_at_the_budget` |

### I7: a client misses no event

| How it can break | Test |
|---|---|
| A slow writer commits late, and the client never gets its event. | `test_i7_slow_writer_causes_no_gap` |
| The system saves an event while the client connects. | `test_i7_event_during_connect_is_not_missed` |
| A notification from the database is lost. | `test_i7_lost_notification_only_delays_the_event` |
| One event comes from the saved events and also from the live stream. | `test_i7_history_and_live_do_not_repeat` |
| The connection stops at random times. | `test_i7_random_disconnects_give_every_event` |
| The client connects again to a different API server. | `test_i7_client_can_continue_on_another_server` |

### I8: tenants are separate

| How it can break | Test |
|---|---|
| The application uses a login that ignores row-level security. | `test_i8_app_login_obeys_row_security` |
| A new table has no row-level security. | `test_i8_every_tenant_table_has_row_security` |
| A table gets a second policy. Postgres then shows each row that one of the two permits. | `test_i8_no_second_policy_opens_a_table` |
| A view or a function uses the rights of its owner, thus it ignores row-level security. | `test_i8_no_view_or_function_skips_row_security` |
| A connection keeps the tenant of the request before it. | `test_i8_reused_connection_forgets_the_tenant` |
| A tenant adds a record to the run of a different tenant. | `test_i8_cannot_link_to_another_tenants_run` |
| A tenant writes a row with the ID of a different tenant. | `test_i8_cannot_write_as_another_tenant` |
| Two tenants save the same text, and equal hashes show this. | `test_i8_same_text_has_a_different_hash_for_each_tenant` |
| The application gives a run to a different tenant. | `test_i8_app_cannot_give_a_run_to_another_tenant` |
| A query does not say which tenant it is for. | `test_i8_no_tenant_is_an_error` |
| The API shows that the run of a different tenant exists. | `test_i8_other_tenants_run_looks_missing` |

### I9: each call is on record

| How it can break | Test |
|---|---|
| A call starts before the database commits its "started" record. | `test_i9_started_is_committed_before_the_call` |
| The system cannot save the "started" record, but the call starts. | `test_i9_no_started_record_means_no_call` |
| Three attempts have only one record. | `test_i9_each_attempt_has_its_own_record` |
| The database saves a "started" record, but its reply is lost. Then the worker saves the record again. | `test_i9_lost_save_reply_keeps_one_started_record` |
| A "started" record has no attempt number, thus the database does not see a second one. | `test_i9_start_without_an_attempt_is_refused` |
| Some code calls the model directly, thus the call has no record. | `test_i9_no_call_skips_the_log` |
| The system uses a result before it saves the result. | `test_i9_result_is_saved_before_it_is_used` |
| The database refuses a result because the epoch is old, but the worker uses the result. | `test_i9_refused_result_is_not_used` |
| The call of a dead worker looks active. | `test_i9_call_of_a_dead_worker_shows_as_lost` |

### I10: no secret in a record

| How it can break | Test |
|---|---|
| A library writes an address that contains a key to the logs. | `test_i10_library_logs_hide_the_key` |
| The system saves an error message that contains a key. | `test_i10_error_text_hides_the_key` |
| An intent contains the key and not its name. | `test_i10_intent_has_only_the_name` |
| The reply of a service contains the key. | `test_i10_reply_with_our_key_is_cleaned` |
| A user puts a token in the text of a run. | `test_i10_pasted_token_is_removed_before_the_save` |
| A token is in two parts, and the filter examines each part alone. | `test_i10_split_token_is_found` |
| A key gets to a location that nobody thought of. | `test_i10_planted_key_is_found_nowhere` |
| The application saves a text in an event, thus nobody can erase it. | `test_i10_event_refuses_plain_text` |
| The system cannot erase a text without a change to the log. | `test_i10_leaked_text_can_be_erased` |
| A worker saves an erased text again. | `test_i10_retry_does_not_bring_back_an_erased_text` |
| A person can guess an erased text from its hash. | `test_i10_erased_text_cannot_be_guessed` |
| The secret key for the hashes is empty or too short. | `test_i10_weak_key_is_refused` |
| An error of the database contains the text, and gets to the logs. | `test_i10_database_error_hides_the_text` |
| The code gives a text where the database expects an ID. The error then shows the text. | `test_i10_misplaced_text_stays_out_of_the_logs` |

### I11: an approval gets to the run

| How it can break | Test |
|---|---|
| An approval comes immediately before the run starts to wait. | `test_i11_early_approval_wakes_the_run` |
| The API reports "approved", and then stops before it saves the approval. | `test_i11_accepted_means_saved` |
| The worker stops after the approval and before the action. | `test_i11_approval_survives_a_dead_worker` |
| The input changes after the approval. | `test_i11_changed_input_needs_a_new_approval` |
| The system uses one approval for two actions. | `test_i11_one_approval_permits_one_intent` |
| One person approves and a different person refuses at the same time. | `test_i11_two_replies_give_one_decision` |
| The run already ended, but the API reports "approved". | `test_i11_late_approval_is_refused` |

### I12: each run ends

| How it can break | Test |
|---|---|
| A service never answers, but the worker continues to send heartbeats. | `test_i12_silent_call_times_out` |
| The worker stops. | `test_i12_run_of_a_dead_worker_continues` |
| A worker freezes in the middle of a transaction, thus no other worker can take the run. | `test_i12_frozen_worker_cannot_block_its_run` |
| A run crashes each worker that claims it. | `test_i12_run_that_kills_workers_goes_to_dead_letter` |
| Nobody answers a question. | `test_i12_unanswered_question_ends` |
| The budget is empty. | `test_i12_empty_budget_ends_the_run` |
| The API reports "accepted", but the run is not in the queue. | `test_i12_accepted_run_is_in_the_queue` |
| A run waits, but it has no time to start again. | `test_i12_waiting_run_always_comes_back` |
| A completed run is still in the queue, thus a worker takes it again. | `test_i12_finished_run_leaves_the_queue` |
| The application puts a completed run in the queue again. | `test_i12_finished_run_stays_finished` |
| The log says that a run ended, but its status does not. | `test_i12_log_and_status_end_together` |
| A person cancels a run at the moment when it completes. | `test_i12_run_has_one_final_state` |

### I13: a run keeps its version

| How it can break | Test |
|---|---|
| A new worker claims an old run. | `test_i13_worker_takes_only_its_own_version` |
| A prompt changes, but the version stays the same. | `test_i13_changed_prompt_makes_a_new_version` |
| A person removes a version that has active runs. | `test_i13_version_with_active_runs_cannot_be_removed` |
| The new API saves an approval in a format that an old worker cannot read. | `test_i13_old_run_can_read_a_new_approval` |
| A change to the database breaks the old workers. | `test_i13_old_worker_survives_a_database_change` |
| After a rollback, the old version claims runs that started on the new version. | `test_i13_rollback_does_not_move_active_runs` |
| The application changes the version of a run. | `test_i13_app_cannot_change_the_version_of_a_run` |

## How to use the rules

- Each rule has one test for each way in which it can break. If you find a new way, add a row and a test.
- Put the ID of the rule in the name of the test, for example `test_i4_same_key_causes_one_effect`.
- Show that each test can fail. For example, remove the idempotency key and make sure that the kill test finds double effects.
- The kill test, the load test, and the fault test examine all rules after each execution.
- If a rule fails, stop. Repair the cause before you add a function.
