# siliconie-search

One search across everything a place keeps, showing each person only what they may see.

- **Packages put things in** as they change, with `api.put(...)` and `api.remove(...)`: a title, a short snippet,
  the words to match, a link, a few facts to show in the result, and the permission needed to see it.
- **Or they plug in** a `search.source` for a type, which lists all of a place's things; `search.reindex` rebuilds
  the index for a place from every source (or one).
- **Searching** matches every word typed, title first, and leaves out what the person may not see. A thing marked
  `public` is found by anyone who may search the place.

This is search for the people who run a place. What members and buyers find (a shop's items, listings) is
`surfacing`'s search.

Matching is plain word matching; a database full-text index can replace it behind the same operations later.
