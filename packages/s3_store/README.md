# siliconie-s3-store

Keeps Siliconie's stored files in an S3-compatible bucket: AWS S3, Cloudflare R2, MinIO, Wasabi, Backblaze B2 and
others. Install it next to `siliconie-storage`; storage finds it and keeps files with it. Clients upload and
download straight to and from the bucket by short-lived signed links, so the bytes never pass through the platform.
It signs its own requests (AWS Signature Version 4) and needs no SDK.

## Setting it up

Set these settings, for the platform or for one place that keeps its files in its own bucket:

| Setting | Such as |
|---|---|
| `s3_store.endpoint` | `https://s3.eu-west-1.amazonaws.com`, `https://<account>.r2.cloudflarestorage.com` |
| `s3_store.region` | `eu-west-1`; `auto` for R2 |
| `s3_store.bucket` | `bakery-files` |
| `s3_store.access_key` | the access key id |
| `s3_store.path_style` | true (the default) for most stores; false for virtual-hosted buckets |

and store the secret access key as the secret `s3_store/secret_key` (or point `s3_store.secret_key` at another).

Browsers send the bytes to the bucket themselves, so the bucket must allow your app's address (CORS): `PUT` and
`GET` from your web app's origin, with the `Content-Type` header.
