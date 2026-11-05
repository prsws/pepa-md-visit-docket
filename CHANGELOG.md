# Changelog

Newest entry at the top. Append-only: add entries, never rewrite or remove one.

## M1 — documents without the model

- Input list: files in the order given, folders expanded in place in natural filename order (`2-x` before `10-x`); hidden files, subfolders and non-PDFs skipped; a file listed twice or an empty list is an error.
- Each PDF is opened read-only, checked (not found, not a PDF, password-protected, no pages), fingerprinted (SHA-256) and read page by page with pdfplumber, layout kept. Every bad file is reported at once.
- Fewer than 40 non-whitespace characters in a document means no text layer (scanned).
- The docket: title, banner, Documents table, Rejected "None.", footer with tool version and every file's SHA-256. Written to a temporary file, then renamed into place.
- Exit codes 0, 1 and 2 as in spec section 11; `--force` to replace an existing docket.
- No model is called yet: every document with text says "Not transcribed: model not called (M1)".
- 40 tests (M0's `test_m0_does_nothing_yet` is replaced by the M1 command tests).

## M0 — scaffold

- Package `md_visit_docket` under `src/`, command `md-visit-docket`.
- `--help` and `--version` work; any other run says "not built yet" and exits 2.
- Pinned dependencies in `pyproject.toml`; MIT license; `.gitignore` keeps PDFs and dockets out.
- Empty modules for the later milestones, as laid out in spec section 12.
- 5 tests.
