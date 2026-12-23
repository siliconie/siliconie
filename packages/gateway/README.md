# siliconie-gateway

A payment gateway for Siliconie. Outside systems, such as a company's shop or billing system, take, send and give
back money through a place. They call with API keys, and hear back by signed callbacks.

## Setting up a client system

1. In the place, create a service account and issue it an API key (`service.account.create`,
   `service.key.issue`). The key is shown once.
2. Make it a client of the gateway: `gateway.client.put {"service_account": "<id>"}`. Give `permissions` to
   narrow what it may do: `gateway.collect`, `gateway.pay_out`, `gateway.refund`. It may always read its own
   transactions.
3. Set where callbacks go: the setting `gateway.callback_url`, an https address of the outside system.
4. Make the secret they are signed with: `gateway.secret.make` answers it once. Share it with the
   outside system.

A payment provider such as azampay must be set up for the place, as for any payment.

## Calling the gateway

Clients call the `gateway` audience's operations with `Authorization: Key <key>` and the place's container header.

| Operation | |
|---|---|
| `gateway.payment.collect` | ask someone to pay: `reference`, `amount`, `phone`, `network`, `description` |
| `gateway.payment.pay_out` | send money: `reference`, `amount`, `phone`, `name`, `network` |
| `gateway.payment.refund` | give back part or all of a collection: `reference`, `payment` (its reference), `amount` |
| `gateway.payment.show`, `.check`, `.list` | a transaction by reference, ask the provider again, the client's list |

Every request carries the client's own `reference`. Asking again with one already used answers the first
transaction instead of moving money twice, so clients can retry safely.

## Callbacks

When a transaction's payment succeeds or fails, the gateway POSTs JSON to the callback address:

```json
{"id": "...", "event": "payment.succeeded", "created_at": "...",
 "transaction": {"reference": "order-1", "kind": "collect", "status": "succeeded", "amount": "5000.00", ...}}
```

- **Signing.** The header `X-Siliconie-Signature: t=<unix seconds>,v1=<hex>` is an HMAC-SHA256, with the
  signing secret, of `<t>.<body>`. Clients should recompute it and refuse old timestamps.
- **Event header.** `X-Siliconie-Event` names the event.
- **Retries.** An answer other than 2xx is retried after 1, 2, 4… minutes (at most six hours apart), up to 8
  attempts. Redirects are not followed.
- **Administrators** see callbacks with `gateway.delivery.list` and send one again with `gateway.delivery.resend`.

Without a callback address, callbacks are skipped; send them again once one is set. Plain `http` addresses are
refused unless the platform setting `gateway.allow_http` is on, which is only for development.

## Test clients

A client added with `gateway.client.put {"test": true}` is a test client: every payment it makes is a test payment
(see payments), which moves no money and goes to a sandbox provider such as testpay. Its transactions say
`"test": true`, callbacks about them go to `gateway.test_callback_url` (or, when that is empty, the usual address)
with `"test": true` in the body, and `gateway.transaction.list {"test": true}` lists them. Give a test client a
test key (`service.key.issue {"test": true}`, which starts `sk_test_`) so the two are told apart.

## Roles

- Owners manage clients, the callback settings, the signing secret (`gateway.secret.make`, shown once), and
  resending.
- Managers see clients, transactions and callbacks.
