# siliconie-smtp-mail

Email for Siliconie notifications, and for the kernel's own messages (sign-in codes, account warnings), through the
mail settings Django already has: `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` and `DEFAULT_FROM_EMAIL`. Install it next to `siliconie-notifications`;
notifications finds it and sends the `email` channel through it.

A place may send from its own address with the setting `smtp_mail.from_address`, such as
`Amina Bakery <hello@bakery.co.tz>`; the server's `DEFAULT_FROM_EMAIL` is used otherwise. The mail server must be
allowed to send from that address.

In development, Django's console backend prints each email instead of sending it.
