# Siliconie Framework

A framework for building business applications out of installable packages. Its core contracts
(identity, containers, access) come with ready implementations that developers can extend or replace,
so no team rebuilds sign-in, membership or permissions for each new client.

The framework is owned by Siliconie and built in the open by the Siliconie community.
This repository holds the specification and the Python reference implementation, built on Django.

> Status: early development. Nothing here is stable yet, and nothing is published on PyPI yet.

## Layout

| Path | What it holds |
| --- | --- |
| `spec/` | The language-neutral specification: wire shapes as JSON Schema, rules in Markdown |
| `packages/kernel/` | `siliconie-kernel`: contracts, the command pipeline, settings, audit and events |
| `packages/identity/` | `siliconie-identity`: people, sign-in, sessions and API keys |
| `packages/container/` | `siliconie-container`: the container tree, memberships, invitations and templates |
| `packages/authority/` | `siliconie-authority`: roles, assignments, ownership as a relationship, and entitlements |
| `packages/form/` | `siliconie-form`: the first business package: forms with sections, conditional questions, versions, answers, insights and CSV export |
| `packages/http/` | `siliconie-http`: every operation over one JSON endpoint, browser sessions, and a generated TypeScript SDK |
| `tools/` | The test project and helper scripts |

The first client, Siliconie Alpha (the system-wide administration app), is built on `siliconie-http`.

## Requirements

- Python 3.12 or newer
- Django 5.2 LTS
- PostgreSQL 16 or newer (tests run on Postgres only)

## Running the tests

```
python -m venv .venv
.venv/Scripts/python -m pip install -e packages/kernel -e packages/identity -e packages/container -e packages/authority -e packages/form -e packages/http
.venv/Scripts/python tools/run_tests.py
```

The tests read the database connection from the standard `PGHOST`, `PGPORT`, `PGUSER` and
`PGPASSWORD` environment variables.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Every commit needs a `Signed-off-by` line
(Developer Certificate of Origin). Report security problems as described in [SECURITY.md](SECURITY.md).

## Licence

Apache License 2.0. See [LICENSE](LICENSE).
