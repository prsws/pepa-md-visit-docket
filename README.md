# pepa-md-visit-docket

Reads the lab-result PDFs you downloaded for a doctor visit and writes one
Markdown file, the docket: a list of the documents and a word-for-word
transcription of their blood and urine test results, each value cited to its
file and page.

The PDFs stay the originals. The docket is their index and transcript.

## What it will and will not do

- It copies what is printed. It never says whether a value is normal, never
  compares results, never explains, translates or converts units. A flag
  (H, L, Alto, Bajo) appears only if the lab printed it on that row.
- Every value the model returns is checked against the page's own text. The
  test name and the value must be on the same printed line, and so must any
  unit, range or flag. Anything that fails is listed under **Rejected**,
  never corrected or kept quietly.
- The model runs on your own network. The tool refuses any endpoint whose
  address is not private or loopback, and makes no other network call.
- Your PDFs are opened read-only and never changed.
- Version 1 transcribes blood and urine lab results only. Other documents
  (imaging, visit notes, referrals) are listed with "Not transcribed in v1".
  Scanned PDFs with no text layer are listed as "no text layer (scanned)".

## Install

Python 3.11 or newer.

```
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

## Use

Tell it which model to use, once per shell (a name the endpoint lists on
`/v1/models`):

```
export PEPA_DOCKET_MODEL=qwen3.8-27b-4bit
```

The endpoint defaults to the Mac Studio's llama-swap at
`http://192.168.10.5:7999/v1`; set `PEPA_DOCKET_ENDPOINT` or pass
`--endpoint` to use another.

Then point it at the PDFs, or at a folder of them:

```
.venv/bin/md-visit-docket ~/Downloads/visit-2026-11-12 \
    -o ~/Desktop/docket-2026-11-12.md --visit-date 2026-11-12
```

Files are read in the order given. A folder is read in natural filename
order (`2-labs.pdf` before `10-xray.pdf`), skipping hidden files and
subfolders. An existing docket is never replaced unless you add `--force`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Docket written (some documents may be "Not transcribed", some rows "Rejected") |
| 1 | Input problem: missing, unreadable, not a PDF, password-protected, no pages, listed twice, none found. No docket written. |
| 2 | Usage problem: bad arguments, output not `.md`, output exists without `--force`, endpoint not on the local network, no model name, model not served. No docket written. |
| 3 | Model endpoint unreachable. No docket written. |

## Tests

```
.venv/bin/python -m pytest -q
```

The tests make their own synthetic PDFs and use a fake model inside the test
process; they reach no network. One live test runs against the real
endpoint, only when asked for:

```
PEPA_DOCKET_MODEL=qwen3.8-27b-4bit .venv/bin/python -m pytest -m live -s
```

Never put real health documents in this repository. `.gitignore` excludes
PDFs and the `out/` and `dockets/` folders.

## License

MIT. See `LICENSE`.
