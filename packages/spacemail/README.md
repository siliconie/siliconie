# siliconie-spacemail

Email for Siliconie notifications, and for the kernel's own messages (sign-in codes, account warnings), from a
[Spacemail](https://www.spaceship.com/) mailbox: Spaceship's email hosting. It signs in to Spacemail's mail
server (`mail.spacemail.com`, port 465 over SSL) with the mailbox's address and password. Install it next to
`siliconie-notifications`; notifications finds it and sends the `email` channel through it.

## Setting it up

1. Make the mailbox in Spacemail, such as `hello@sonicpesa.com`.
2. Set `spacemail.mailbox` to its address, and `spacemail.from_name` to the name people should see.
3. Store the mailbox's password as the platform secret `spacemail/password`.

A place can send from its own mailbox: set its own `spacemail.mailbox` and store its own `spacemail/password`
secret (or point `spacemail.password` at another secret). Without both, email through Spacemail is recorded
as not set up and the next email provider is tried.

Port 587 with STARTTLS works too: set `spacemail.port` to 587 and `spacemail.security` to `starttls`. A wrong
password is treated as not set up (no retries); a server that cannot be reached is retried.

Every email gets its own Message-ID on the mailbox's domain, which notifications keeps with the message.
