# siliconie-form

Forms and surveys for Siliconie: build a form, publish it, collect answers, and see what they say. The first
business (domain-tier) package: it shows how a package uses the kernel, containers, roles and ownership.

## What it offers

- **Forms with sections and twelve kinds of question**: short and long text, email, phone, number, date, single and
  multiple choice, rating, yes-or-no, file and pay. A question can be shown only when an earlier choice or yes-or-no
  question got certain answers.
- **File answers**, kept by `siliconie-storage`. A file question takes up to ten files, of the types and size its
  maker allows. People upload with `form.fill.upload` while answering and give the files' ids as the answer; only
  their own finished uploads count. Those who read the answers get short-lived links with `form.response.file`.
  Files an answer no longer holds, or whose answer is deleted, are deleted too.
- **A draft and published versions.** Makers edit a draft; saving names the revision it started from, so two
  editors cannot overwrite each other. Publishing makes a new version only when the questions changed. Answers keep
  the version they answered.
- **Who may answer**: anyone with the link (`public`), anyone signed in (`signed_in`), or the members of the form's
  container and the containers above it (`members`). One answer each, changing an answer, a closing time and an
  answer limit are settings.
- **Insights**: totals and a trend over time, when people answer, each question's figures, a crosstab of two
  choice questions, a number broken down by a choice, and every answer as a table for a spreadsheet (cells that
  would run as formulas are defused).
- **Ownership**: whoever makes a form owns it, through `siliconie-authority`. Members see and change their own
  forms; managers read every form and its answers; owners do everything.
- **Personal data**: a person's answers are exported and erased with the kernel's personal-data operations.
- **Pay questions**: a `pay` question asks for a fixed amount, or one the payer chooses between a minimum and a
  maximum, by mobile money or card, or by asking others to pay through a Pay For Me request (`pay_for_me`, for
  people signed in; the answer keeps the request's address). A form has at most one. The payment is asked for
  when the answer is sent, for the place that owns the form; the answer keeps only the amount, the currency, the
  method and how it went (`waiting`, `paid` or `failed`). A changed answer is never charged twice, and an answer
  whose payment failed may be given again. Payers follow their payment with `form.fill.payment`; insights count
  what was paid. A package that moves money plugs into the `form.collector` contract (`siliconie-paylink` does);
  without one, a form with a pay question cannot be published, nor one offering a way of paying the place cannot
  take now, such as Pay For Me while it is turned off.
- **Forms for other packages**: `form.interface.api.for_payers` and `response` let another package ask people to
  answer a form first and keep their answer, as a payment link does for payer details.
- **Application forms**: a container template that needs approval can require `form.application` with options
  `{"form": "<form id>"}`. Whoever builds it answers that form first; staff reviewing the build see the answers,
  and an applicant whose build was sent back changes their answer before resubmitting. Use a signed-in form with
  one answer each that may be changed.

## Operations

| Operation | Who |
| --- | --- |
| `form.form.create`, `form.form.list` | members |
| `form.form.show`, `form.form.versions`, `form.form.duplicate` | the form's owner and collaborators, managers |
| `form.form.update`, `form.form.save`, `form.form.publish`, `form.form.close`, `form.form.archive` | the form's owner and collaborators, owners here |
| `form.response.list`, `form.insights`, `form.crosstab`, `form.breakdown`, `form.export` | the form's owner and collaborators, managers |
| `form.response.delete` | the form's owner, owners here |
| `form.fill.open`, `form.fill.submit`, `form.fill.payment` | anyone the form's audience lets in |

Every operation's name starts with `form.`, so the entitlement key `form` licenses all of it in a container.

## Install

```
pip install siliconie-form
```

Add `"siliconie.form"` to `INSTALLED_APPS` after the kernel, identity, container and authority, and migrate.
