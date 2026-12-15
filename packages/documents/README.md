# siliconie-documents

Numbered documents a place issues about its work: a proof of delivery, a delivery note, or a kind a package
declares under `documents.document`. Each is about something (`subject_type`, `subject_id`), says what it says in
`data`, may hold files uploaded through storage, and is numbered per place, prefix and year (`POD-2026-000017`).
Documents are never changed, only voided with a reason.

Packages issue with `siliconie.documents.interface.api`; staff use `documents.document.list/show/void`.
