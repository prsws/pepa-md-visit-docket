# Changelog

Newest entry at the top. Append-only: add entries, never rewrite or remove one.

## M2a — the model endpoint and the word-for-word check

- `endpoint.py`: the local-network guard (every address the endpoint's host resolves to must be loopback or private: 127/8, 10/8, 172.16/12, 192.168/16, ::1, fc00::/7; no override), and `ModelClient`: OpenAI-compatible, temperature 0, one retry when a reply does not fit, a `/models` check that the model is served. Unreachable endpoint or a 5xx answer raises `EndpointUnreachable` (exit code 3 from M2b on).
- A reply's JSON object is found after dropping any `<think>` block and anything outside the first `{` and last `}`; it is then validated with Pydantic.
- `schemas.py`: Classification, LabRow, LabPage (spec section 8). `prompts.py`: classify-v1.
- `verify.py`: the word-for-word check (spec section 7): NFC, whitespace collapsed, dash variants equal; nothing else normalized.
- Tests use a fake model server inside the test process (`httpx.MockTransport`) and a stand-in name resolver; no test reaches the network.
- Nothing in the command changes yet; that is M2b.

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
