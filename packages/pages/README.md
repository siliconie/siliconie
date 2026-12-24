# siliconie-pages

A place's website: a church's, a school's, a shop's. Its pages are written in `versions`, so every save is kept,
can be compared and restored, and two people editing at once never write over each other. Nothing shows until it is
published.

- **One site per place**, with a title and tagline. Staff (`pages.write`) start it and write its draft.
- **Pages** have a title, a Markdown body, an address part (`about`), a summary, a picture from the media library and
  whether the menu shows them. Pages sit under each other, so addresses follow (`about/team`); addresses side by side
  are unique. **Menu links** point elsewhere (`https://` or `/`). A site has at most 500 pages and links.
- **Saving** through `pages.page.*` takes `seen`, the revision the editor was looking at: if someone saved since,
  the save is refused. `pages.site.history` lists every save, `pages.site.compare` shows what publishing now would
  change, and `pages.site.restore` brings back an earlier draft without losing what came between.
- **Publishing** (`pages.publish`) names the draft's current revision as what the public sees. It needs a home page
  and an address on every page. Later edits stay in the draft until published again. A site can be taken offline
  and brought back as last published.
- **The public** reads a live site with `pages.public.site` (title, tagline, menu) and `pages.public.page` (by
  path; empty for home), signed in or not. They only ever see the published revision.
- **Pictures** come from `media`, where it is installed: the public page gets a short-lived link and its alt text,
  and publishing notes in the library which pictures the site uses.
- **Templates:** where `templates` is installed, a site's draft can be shared as a template (pages, links and the
  home page, not its pictures), and a place without a site can start one from it, as a draft to publish when ready.
- **Roles:** owners and managers write and publish; a `Website editor` writes drafts but doesn't publish.

## Errors

`no_site_yet`, `site_exists`, `no_such_page`, `no_such_site`, `page_is_home`, `no_pages`, `choose_a_home_page`,
`pages_need_slugs`, `site_not_live`, `site_not_offline`; fields: `no_such_page`, `invalid_item_type`,
`too_many_pages`, `slug_taken`, `invalid_slug`, `invalid_link_address`.
