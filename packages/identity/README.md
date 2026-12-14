# siliconie-identity

The identity package of the Siliconie Framework: who is calling, and how sure we are.

- people and their identifiers (email, phone), with no user types: being an administrator or a member
  is a relation the authority package holds;
- sign-in methods as plug-ins (`identity.authenticator`): password (Argon2id), email and SMS codes, authenticator
  apps, recovery codes; which ones a container offers is a setting;
- sign-in, sign-up and recovery that answer the same way for unknown identifiers;
- opaque sessions and personal tokens, stored only as keyed hashes, given to the kernel through its
  `kernel.authentication` contract;
- sign-in rules per audience: platform staff need two factors by default, containers can ask more of their own
  administrators, and a session steps up without signing in again;
- signing in with OpenID Connect providers (authorization code with PKCE, ID tokens checked against the
  provider's keys), linked by issuer and subject;
- personal access tokens limited by scopes (service accounts and their API keys are the `service` package);
- handles, avatars, and represented actors that stand for things such as containers, with `interface.api` for
  other packages;
- staff tools for people across the platform, and security notices when an account changes;
- personal-data export and erasure, and a command to invite the first administrator without any password.

The code keeps four layers, `domain`, `application`, `infrastructure` and `interface`, checked by the kernel's
`LayerTests`.

```python
INSTALLED_APPS = [..., "siliconie.kernel", "siliconie.identity"]
```

```
python manage.py siliconie_identity_invite --email admin@example.com
```

Licensed under the Apache License 2.0.
