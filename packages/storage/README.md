# siliconie-storage

Files for Siliconie: people upload them, places keep them, and other packages keep them for their own records (an
answer's attachment, a product's photo). Storage keeps each file's record; the bytes live with a **provider**.

Storage keeps no bytes itself. Providers are separate packages, such as `siliconie-local-disk` and
`siliconie-s3-store`, or a cloud's own package; storage finds every one installed, sends each new file to the first
one ready, and remembers which provider holds each file.

## What it offers

- **Uploads in two steps.** `storage.file.upload` records the file and answers where to send its bytes. A provider
  that hands out its own links (an S3 bucket) takes them straight from the client, who then calls
  `storage.file.finish`; otherwise the client sends them to a signed link on the platform,
  `/api/v1/files/storage/<token>`, which streams them on. Sizes are checked both ways; an upload nobody finishes is
  forgotten after a day.
- **Short-lived links.** Files are fetched by links that work for fifteen minutes. Pictures, PDFs, plain text,
  sound and video open in the browser; anything that could run script is always downloaded.
- **Routing.** The setting `storage.providers` says which providers keep new files, in the order they are tried,
  such as `["s3_store", "local_disk"]`; a place may set its own, and use its own bucket. Empty: every provider
  installed, in the order they are installed. A file stays with the provider that took it.
- **Limits.** `storage.max_size` (megabytes, 25 unless changed) and `storage.types` (such as
  `["image/*", "application/pdf"]`). Changing them, or the providers, needs the permission `storage.limits`.
- **For other packages.** `siliconie.storage.interface.api` starts uploads kept for a purpose the package owns,
  hands out links and deletes files; the package checks its own permissions first.
- **Personal data.** A person's export lists the files they uploaded; closing their account deletes their own
  uploads and keeps the files a place keeps for its records, no longer saying who uploaded them.

## Writing a provider

A provider is a package with a plug-in of `storage.provider`; see `siliconie.storage.interface.providers`:

```python
from siliconie.kernel import plugin
from siliconie.storage.interface.providers import Missing, NotSetUp, Provider, Stored, TooLarge

@plugin("my_store")
class MyStore(Provider):
    label = "My store"
    regions = ("EU",)
    direct = False           # True when it hands out its own upload and download links

    def ready(self, ctx): ...                                  # credentials here? ctx is in the file's place
    def put(self, ctx, key, stream, content_type, max_bytes): ...  # all or nothing; TooLarge past max_bytes
    def open(self, ctx, key): ...                              # Missing when there is nothing
    def size(self, ctx, key): ...                              # None when there is nothing
    def delete(self, ctx, key): ...
```

Platform staff see every provider, whether it is set up, and test one with `storage.provider.list` and
`storage.provider.test`.

## Operations

| Operation | Who |
|---|---|
| `storage.file.upload`, `.finish`, `.show`, `.link`, `.list`, `.delete` | everyone signed in, for their own uploads |
| `storage.place.list`, `.link`, `.delete` | a place's owners and managers, for every file kept there |
| `storage.provider.list`, `.test` | platform staff |

The HTTP package serves the bytes at `/files/<name>/<token>`; mount it as usual.
