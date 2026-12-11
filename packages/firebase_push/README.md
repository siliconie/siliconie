# siliconie-firebase-push

Phone push for Siliconie notifications, through Firebase Cloud Messaging (HTTP v1), to Android, iOS and web apps.
Install it next to `siliconie-notifications`; notifications finds it and sends the `push` channel through it.

## Setting it up

1. Make a Firebase project and download a service account key (a JSON file) from its settings.
2. Store the whole file as the platform secret `firebase_push/service_account`.

A place can use its own Firebase project: store its key as that place's own secret, or point the setting
`firebase_push.service_account` at another secret there. Without a key, pushes are recorded as not set up.

Installs Firebase has forgotten are reported back, and notifications stops sending to them.
