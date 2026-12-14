# siliconie-service

Service accounts for the Siliconie Framework: machine actors that belong to one place and act there through API
keys.

- the type `service`, below `actor`: a service account is an actor of kind `service` with the same id, so what it
  does is attributed like anything else;
- service accounts (`service_account`) and their API keys (`service_key`): a key is shown once, kept only as a
  keyed digest, and may be limited to scopes (permissions, `area.*` for an area, `*` for all);
- `Authorization: Key sk_...` proves a service account; a key acts only in its account's place and those below
  it, and only within its scopes;
- operations for a place's administrators (`manage`): `service.account.create`, `.list`, `.disable`, and
  `service.key.issue`, `.list`, `.revoke`;
- events `service.key.issued` and `service.key.revoked`; the setting `service.key.max_lifetime`;
- `interface.api.account(id)` for other packages, such as gateway, whose clients are service accounts.

Service accounts used to live in identity; migration 0001 moves them, keeping their ids and keys.

The code keeps four layers, `domain`, `application`, `infrastructure` and `interface`, checked by the kernel's
`LayerTests`.

```python
INSTALLED_APPS = [..., "siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.service"]
```
