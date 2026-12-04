# Contributing

Thank you for helping build the Siliconie Framework.

## Developer Certificate of Origin

Every commit must be signed off. By signing off you certify the
[Developer Certificate of Origin 1.1](https://developercertificate.org/): that you wrote the change, or have
the right to submit it under the project's licence.

Add the line with `git commit -s`:

```
Signed-off-by: Your Name <you@example.com>
```

## Before you open a pull request

- Read the design documents for the part you are changing. A change that breaks a kernel design rule needs
  a written reason.
- Add or update tests. Tests run on PostgreSQL only.
- Keep the kernel free of business words: no customer, invoice, course or order in kernel code.
- Never log, store or return secrets, passwords, card data, PINs or one-time codes.

## Security problems

Do not open a public issue. Follow [SECURITY.md](SECURITY.md).
