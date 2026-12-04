# Security guarantees

Each guarantee is backed by tests in the conformance suite. Breaking one is a security bug.

| # | Guarantee | Tested by |
| --- | --- | --- |
| 1 | No operation runs without an authenticated actor, unless it is declared anonymous | `AttackTests.test_no_actor_is_refused`, `test_unknown_token_is_refused` |
| 2 | No operation runs without a resolved, active container | `AttackTests.test_missing_container_is_refused`, `Pipeline.test_container_is_required_and_must_exist` |
| 3 | No operation runs without an authorization decision; any refusal wins | `AttackTests.test_actor_without_permission_is_refused`, `Pipeline.test_any_refusal_wins` |
| 4 | A permission in one container does not carry over to another | `AttackTests.test_permission_in_another_container_does_not_carry_over` |
| 5 | No row from another container is read or written | `Pipeline.test_data_stays_in_its_container`, `test_a_record_cannot_be_reached_from_another_container` |
| 6 | Every successful command and every refusal is audited, in a hash chain | `Audit.*`, `Pipeline.test_no_actor_is_refused_and_audited` |
| 7 | Audit entries cannot be changed or deleted | `Audit.test_the_database_refuses_changes`, `test_tampering_is_detected` |
| 8 | Unknown input fields are refused | `AttackTests.test_unknown_fields_are_refused` |
| 9 | A hidden record looks the same as a missing one | to be tested with the authority package |
| 10 | Secrets never appear in responses, logs, events or audit entries | to be tested with the secret store |
