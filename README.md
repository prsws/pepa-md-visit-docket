# pepa-md-visit-docket

Reads the lab-result PDFs downloaded for a doctor visit and writes one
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
- A report from a lab that has a template is read with fixed rules and no
  model. Every other document goes to the model. See **Lab templates**.
- The model runs on the user's own network. The tool refuses any endpoint whose
  address is not private or loopback, and makes no other network call.
- The PDFs are opened read-only and never changed.
- Version 1 transcribes blood and urine lab results only. Other documents
  (imaging, visit notes, referrals) are listed with "Not transcribed in v1".
  Scanned PDFs are not read, only listed: see **Scans**.

## Install

Python 3.11 or newer.

```
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

## Use

Tell it which model to use, once per shell (a name the endpoint lists on
`/v1/models`). This is not needed when every report comes from a lab
that has a template:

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
subfolders. An existing docket is never replaced without `--force`.

## Lab templates

A template holds the rules for reading one lab's printed layout. Templates are
in `src/md_visit_docket/templates/`, one file per lab. The docket tries them on
every PDF that has text, so there is nothing to choose:

- **A template recognizes the report:** it copies the rows, and no model is used.
  A line it cannot read safely is left out of the results, announced beside them,
  and listed under **Rejected** with its page and the reason.
- **It is from a lab with a template, but the layout is different:** the report is
  listed as "Not transcribed", with the reason. It is not passed to the model.
- **No template recognizes it:** the model reads it, as before.

Templates do not read the patient's name: that column says "(not read)". The date
is shown with the words the lab prints beside it, for example "(Ordered On)".

The only template so far is for Laboratorio Clínico Plaza Caparra
(`lab_plaza_caparra.py`). Labs differ, so each person needs templates for their
own. How to make one is not written yet.

To try the templates on one report without writing a docket (the screen shows
only counts, pages and reasons, never results):

```
.venv/bin/python -m md_visit_docket.templates REPORT.pdf
```

## Scans

A scan is a picture of a page, so there is no text to copy. This tool does not
decode scans. It marks them in the docket and lists them on the screen, one per
line, so that a separate step can pick them up:

```
Docket written: docket.md (3 documents, 0 rejected)
Scan: /full/path/to/report.pdf
```

Some scanners put their own hidden text behind the picture. That text is the
scanner's guess, so a file with even one such page is also treated as a scan and
none of it is read.

A file that has real text on some pages and only a picture on others is not listed
as a scan. A lab template announces the pages it could not read; the model route
does not.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Docket written, no scans (some documents may be "Not transcribed", some rows "Rejected") |
| 1 | Input problem: missing, unreadable, not a PDF, password-protected, no pages, listed twice, none found. No docket written. |
| 2 | Usage problem: bad arguments, output not `.md`, output exists without `--force`, or, when a document needs the model: endpoint not on the local network, no model name, model not served. No docket written. |
| 3 | A document needs the model and its endpoint is unreachable. No docket written. |
| 4 | Docket written, and at least one file is a scan. This is not a failure: scripts that treat every code except 0 as one must allow for it. |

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
