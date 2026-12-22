# siliconie-nextsms

Text messages for Siliconie notifications, and for the kernel's own messages (sign-in codes), through
[NEXT SMS](https://messaging-service.co.tz) in Tanzania. Install it next to `siliconie-notifications`;
notifications finds it and sends the `sms` channel through it.

## Setting it up

1. Have a sender name (Sender ID) approved by NEXT SMS, such as `SonicPesa`, and set `nextsms.sender_id` to it.
2. Make an API token in NEXT SMS (Customer Profile, Customization, API Keys) and store it as the platform
   secret `nextsms/api_token`.
   An older account without a token can store `username:password` as the secret `nextsms/login` instead; it
   is then sent the old way (API v1), as the old SonicPesa server did.
3. For delivery reports, set the report address in NEXT SMS to `https://<your server>/api/v1/hooks/notifications.nextsms`,
   choose a Verify Token there, and store the same token as the platform secret `nextsms/verify_token`. Set it
   before sending: NEXT SMS reports only messages sent after the address was saved.

A place can send with its own account and sender name: set its own `nextsms.sender_id` and store its own
secrets. With `nextsms.test_mode` on, messages go to NEXT SMS's test address: nothing is sent or charged.

## What happens to a message

- Numbers are sent as `255712345678`; a local `0712…` number is read as Tanzanian.
- A number NEXT SMS says can never work is reported back, and notifications stops using it.
- A wrong token, or a sender name that is not approved, is treated as not set up: the next SMS provider is
  tried, and the message is not retried.
- Anything else (no credit left, the service down) is retried later.
- NEXT SMS refuses a request whose first message is the same as one sent in the past 24 hours.
