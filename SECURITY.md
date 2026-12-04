# Security policy

Security is part of the framework's design, not an option. The kernel's security guarantees are listed in
`spec/kernel/guarantees.md`, and each one is backed by a test. Breaking one is a security bug.

## Reporting a vulnerability

Do not open a public issue for a security problem.

Report it privately through GitHub: open the repository's **Security** tab and choose
**Report a vulnerability**. Include what you found, how to reproduce it, and which versions are affected.

We will acknowledge the report, agree on a fix and a disclosure date with you, and credit you in the
release notes unless you ask us not to.

## Supported versions

The framework is in early development and has no supported release yet. Once 1.0 is out, this section
will list which versions receive security fixes.

## Scope

In scope: the specification, the kernel, the core packages and the official supporting packages in this
repository. Packages published by others are the responsibility of their authors.
