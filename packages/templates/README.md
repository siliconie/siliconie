# siliconie-templates

Templates a place shares so others can make their own from them: a website, a form, a project, anything a package
plugs in. Templates keeps the gallery, the versions and a note of what was made; the package that keeps such things
decides what a template holds and how to make one.

- **Kinds.** A package subclasses `siliconie.templates.interface.kinds.Kind` and registers it as a plugin: a `key`
  (such as `pages.site`), a label, the permission someone needs to make one in a place, and three methods:
  `check(payload)` cleans what a template holds (plain data, up to 500 KB), `capture(ctx, thing_id)` makes a payload
  from something the place has, and `make(ctx, payload, name)` makes the thing. `pages` plugs in websites.
- **Drafting** (`templates.manage`): a template has a name, summary, description, up to 10 tags, a draft payload
  (given, or captured from something the place has) and who it is for: the place only, or everyone. Its draft can
  change freely.
- **Publishing** keeps the draft as the next numbered version with notes. Publishing the same content twice is
  refused. Withdrawing stops offering it; what was made from it stays. A template never published can be removed.
- **The gallery** (`templates.browse`, everyone signed in) lists published templates shared with everyone, and the
  place's own, by kind, tag or words in the name or summary. Others never see a template's draft.
- **Hiding** (`templates.moderate`, the platform's moderators): takes a template shared with everyone off offer,
  whichever place shares it, with a reason that place sees. New versions stay hidden until a moderator shows it
  again. What was made from it stays.
- **Making** (`templates.use`, plus what the kind asks for in the place) makes a thing from the latest or a chosen
  version, notes what was made and from which version, and counts uses. A place can also copy a template into a
  draft of its own, to change and share again.

## Errors

`unknown_template`, `kind_cannot_capture`, `template_empty`, `nothing_new`, `template_not_published`,
`template_was_published`, `template_not_hidden`, `may_not_make_this_kind`; fields: `unknown_template_kind`, `invalid_template_visibility`,
`invalid_template_status`, `payload_not_an_object`, `payload_too_large`, `too_many_tags`, `no_such_version`.
