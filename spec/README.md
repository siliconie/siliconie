# Siliconie Framework specification

The specification defines the framework in language-neutral terms. The Python packages in this repository are
the reference implementation; any other implementation is valid when it passes the same conformance suite.

| Part | What it holds |
| --- | --- |
| `kernel/pipeline.md` | The steps every operation runs through, and which cannot be skipped |
| `kernel/guarantees.md` | The kernel's security guarantees, each backed by a test |
| `kernel/*.schema.json` | Wire shapes as JSON Schema (draft 2020-12) |
| Operations | Each implementation describes its own operations as JSON Schema (`kernel.operations.describe`) |

Rules use MUST and MUST NOT as in RFC 2119.
