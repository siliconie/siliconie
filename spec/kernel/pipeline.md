# The operation pipeline

Every command and query MUST run through these steps, in this order, whatever channel it arrives by.

1. **Receive.** The channel turns the request into an operation name, an input object, a container id, credentials
   and an optional idempotency key.
2. **Authenticate.** Active authenticators are tried in order; the first that recognises the credentials answers.
   No answer means the anonymous actor. An operation not declared anonymous MUST refuse the anonymous actor
   (`unauthenticated`).
3. **Resolve the container.** A request without a container MUST be refused (`invalid`). An unknown or inactive
   container MUST be refused as `not_found`.
4. **Validate.** Input MUST match the operation's declared shape. Unknown fields MUST be refused.
5. **Limit.** Declared rate limits apply (`limited`). Whoever runs the server may replace an operation's
   declared limits in `SILICONIE["rate_limits"]`; a container can only add a tighter one. A write that repeats an idempotency key with the same input
   MUST return the first response; with different input it MUST be refused (`conflict`).
6. **Authorize.** Every active authorizer is asked. Any refusal wins. When no authorizer allows, the answer MUST be
   no (`forbidden`). Entitlements are checked here (`not_entitled`).
7. **Handle.** The handler runs in one transaction, with the container's isolation set.
8. **Record.** A successful command writes its audit entry and its events in that transaction.
9. **Respond.** The result is returned as JSON-safe data.

A refusal at any step stops the operation and MUST be audited. Steps 2, 3, 6, 7 and 8 MUST NOT be skippable by
any plug-in or configuration.
