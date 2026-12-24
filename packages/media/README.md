# siliconie-media

A place's media library: the pictures, video, recordings and documents it shows on its pages, products and events.
The bytes are kept by `storage`; media keeps what people need to find and use them.

- **Uploading** happens in two steps, as with storage: `media.asset.upload` answers where to send the bytes, and
  `media.asset.add` puts the finished file in the library. By default it takes pictures, video, sound, PDFs, text
  and office documents up to 50 MB; a place can change that for the purpose `media.asset` in storage's settings.
- **Describing:** a name, alt text (what a picture shows, for people who can't see it), a caption, a credit and up
  to 10 tags. The kind (`image`, `video`, `audio`, `document`, `other`) comes from the file.
- **Folders** sit up to five deep, with unique names side by side. Only an empty folder is removed.
- **Finding:** by folder, kind, tag, words in the name, alt text or caption, or only what nothing uses. Each asset
  comes with a short-lived link from storage.
- **Where it's used.** Other packages note through `siliconie.media.interface.api` that a thing of theirs (a page,
  a product) shows an asset, and release it when it no longer does. An asset in use isn't removed unless staff say
  so; removing an asset deletes its file.
- **Personal data.** The assets are the place's; an export lists what someone uploaded, and erasing them stops them
  being named as the uploader.

## Errors

`no_such_asset`, `no_such_folder`, `asset_exists`, `asset_in_use`, `folder_not_empty`; fields: `no_such_folder`,
`no_such_file`, `file_not_ready`, `folder_exists`, `folder_loop`, `too_many_folders`, `invalid_media_kind`,
`too_deep`, `too_many_tags`.
