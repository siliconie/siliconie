# Security guarantees

Each guarantee is backed by tests in the conformance suite. Breaking one is a security bug.

| # | Guarantee | Tested by |
| --- | --- | --- |
| 1 | No operation runs without an authenticated actor, unless it is declared anonymous | `AttackTests.test_no_actor_is_refused`, `test_unknown_token_is_refused` |
| 2 | No operation runs without a resolved, active container | `AttackTests.test_missing_container_is_refused`, `Pipeline.test_container_is_required_and_must_exist` |
| 3 | No operation runs without an authorization decision; any refusal wins | `AttackTests.test_actor_without_permission_is_refused`, `Pipeline.test_any_refusal_wins` |
| 4 | A permission in one container does not carry over to another | `AttackTests.test_permission_in_another_container_does_not_carry_over` |
| 5 | No row from another container is read or written, even by SQL that forgets the scope | `Pipeline.test_data_stays_in_its_container`, `RowLevelSecurity.*` |
| 6 | Every successful command and every refusal is audited, in a hash chain | `Audit.*`, `Pipeline.test_no_actor_is_refused_and_audited` |
| 7 | Audit entries cannot be changed or deleted | `Audit.test_the_database_refuses_changes`, `test_tampering_is_detected` |
| 8 | Unknown input fields are refused | `AttackTests.test_unknown_fields_are_refused` |
| 9 | A hidden record looks the same as a missing one | to be tested with the authority package |
| 10 | Secrets never appear in responses, events, audit entries or idempotency records | `Secrets.test_the_value_is_never_returned`, `test_the_value_is_encrypted_at_rest_and_never_recorded` |
| 11 | Internal operations run only as the system actor | `Delivery.test_dispatch_is_for_the_system_only` |
| 12 | A one-time code sent by delivery is never stored | `Delivery.test_a_sensitive_message_is_never_stored` |
| 13 | A paging cursor cannot be altered or used in another container or operation | `ClientContract.test_a_cursor_cannot_be_altered_or_moved` |
| 14 | Clients are offered only operations that will work: never internal ones, nor those of a turned-off package | `ClientContract.test_capabilities_leave_out_internal_operations_and_disabled_packages` |
| 15 | Erasing a person's data removes it for good, soft-deleted records included, and the erasure is audited | `PersonalDataRequests.test_erase_removes_for_good_and_is_recorded` |

## Plug-in conformance

Every replacement for a kernel plug-in MUST pass the suite for its contract in `siliconie.kernel.conformance`
(for example `CacheConformance` or `SigningKeysConformance`). The kernel runs the same suites against its own
plug-ins in `tests/test_conformance.py`.

## Audiences

| # | Guarantee | Tested by |
| --- | --- | --- |
| 16 | A request through one audience's interface reaches only that audience's operations, and the ones naming no audience | `Interfaces.test_an_interface_offers_only_its_audiences_operations` |
| 17 | An audience never grants anything: the authorizers decide every call | `Interfaces.test_the_context_knows_the_interface` (refused until granted) |

## Package layers

Every package keeps its code in four layers: `domain`, `application`, `infrastructure` and `interface`. Wiring
(`manifest.py`, `apps.py`, `models.py`, `migrations/`, `management/`) stays at the package root. Dependencies
point inward:

| Layer | May import |
| --- | --- |
| `domain` | The standard library and its own `domain` |
| `application` | Its own `domain` and `application`, and the kernel |
| `infrastructure` | Its own `domain`, `application` and `infrastructure`, the kernel, Django and third-party libraries |
| `interface` | Its own `domain`, `application` and `interface`, and the kernel |

No layer imports the root wiring. Another Siliconie package is reached only through its `interface`, and never
from the domain. A package MUST include a subclass of `siliconie.kernel.testing.LayerTests` naming itself, which
fails on any missing layer or any import that breaks these rules.
