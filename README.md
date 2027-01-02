# pepa-md-visit-docket

Reads the PDFs downloaded for a doctor visit and writes one
Markdown file, the docket: a list of the documents and a word-for-word
transcription of their blood and urine test results, each value cited to its
file and page. It also copies the impression from the readings of one imaging
center, word for word.

The PDFs stay the originals. The docket is their index and transcript. The lab or
clinic that each one came from is its "Origin"; dockets made before 1 Jan 2027 may
call it "Source".

## What it will and will not do

- It copies what is printed. It never says whether a value is normal, never
  compares results, never explains, translates or converts units. A flag
  (H, L, Alto, Bajo) appears only if the lab printed it on that row.
- Every value the model returns is checked against the page's own text. The
  test name, value, unit, range and flag must account for everything on one
  printed line, in order, so a range limit cannot pass for the result. Anything
  that fails is listed under **Rejected**, never corrected or kept quietly.
- The patient's name from the model is shown only when it is printed beside a word
  such as "Patient" or "Paciente". Otherwise the docket says "(not read)" and the
  name is listed under **Rejected**, because it may be the doctor's.
- A report from a lab or clinic that has a template is read with fixed rules and
  no model. Every other document goes to the model. See **Templates**.
- The model runs on the user's own network. The tool refuses any endpoint whose
  address is not private or loopback, ignores any proxy set on the computer, and
  makes no other network call. The web GUI also answers browsers on that network.
- The PDFs are opened read-only and never changed.
- The model transcribes blood and urine lab results only. Other documents (visit
  notes, referrals, and imaging with no template) are listed with "Not
  transcribed in v1".
  Scanned PDFs are not read, only listed: see **Scans**.

## Install

Python 3.11 or newer.

```
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

For the web GUI without the tests, use `'.[gui]'` instead. The command alone needs
neither: `.venv/bin/pip install -e .`

## Use

Tell it which model to use, once per shell (a name the endpoint lists on
`/v1/models`). This is not needed when every report comes from a lab
or clinic that has a template:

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
order (`2-labs.pdf` before `10-xray.pdf`), skipping hidden files,
subfolders and the `~$` files that some programs leave beside an open document. An existing docket is never replaced without `--force`.

## Web GUI (being built)

A version for the browser is being built in parts. Today it takes PDFs, reads them, shows
what needs attention and the results, and saves the same docket as the command. "Compare"
shows each value beside the page it was copied from, and the user can mark whether it
matches. The marks stay on the screen and never enter the docket. It was tried on a Mac, on
a tablet with Chrome and on a Windows 11 computer with Edge. It still has to be tried in
Firefox, with a screen reader and with two devices at once.

```
.venv/bin/md-visit-docket-gui
```

It prints the address to open on this Mac, and the one for other devices at home. With a
cable and Wi-Fi there are two: if the first does not open on the other device, use the second.
Ctrl+C stops it and deletes everything it holds. `--port` changes the port, which is
8765 otherwise. `--endpoint`, `--model` and the two variables above work as in the
command.

Each file can have up to 50 MB, and each run up to 50 files, 300 MB and 500 pages. One
run is read at a time. The window can be closed while it is read.

In Safari, Tab goes past the buttons unless Option is held, or "Press Tab to highlight each
item on a webpage" is on in its Settings, under Advanced.

- There is no login and no encryption. Anyone on the same network can open it while it
  runs, so on a public network anyone there can. One browser cannot open what
  another one started.
- Compare shows the whole page of a source, with any private details printed on it, such
  as a PIN or a date of birth, on whatever device is being used.
- The router must not forward a port to it.
- It keeps its files in a private temporary folder, and deletes them on "Finish", after
  two hours without use, and when it stops or starts. Deleting does not overwrite the
  disk, so FileVault is recommended.

## Templates

A template holds the rules for reading the printed layout of one lab or clinic.
Templates are in `src/md_visit_docket/templates/`, one file each. The docket tries them on
every PDF that has text, so there is nothing to choose:

- **A template recognizes the report:** it copies the text, and no model is used.
  Anything it cannot read safely is left out, announced beside the results,
  and listed under **Rejected** with its page and the reason.
- **It is from a known lab or clinic, but the layout is different:** the report is
  listed as "Not transcribed", with the reason. It is not passed to the model.
- **No template recognizes it:** the model reads it, as before.

There are two so far:

| Template | For | What it copies |
|---|---|---|
| `lab_plaza_caparra.py` | Laboratorio Clínico Plaza Caparra | Test results, with the patient and the date. The date is shown with the words printed beside it, for example "(Ordered On)". What else the lab printed among the results, such as a comment about the sample, is shown above them word for word. |
| `img_aiic.py` | Advanced Imaging & Interventional Center (AIIC) | The impression, reason for the exam and comparison, word for word, and the findings with `--findings`; the exam, date, patient, physician and who signed. |

By default the docket does not reprint the findings of an imaging reading: it says
that they are in the original report. Add `--findings` to include them, word for
word.

The AIIC page prints a PIN that opens the images, a record number and the date of
birth. The template never copies them. If one appears where it is not expected, the
reading is not transcribed. The template has only been checked on one-page
readings, and stops on a longer one.

Labs and clinics differ, so each person needs templates for their own.
[How to make a template](docs/how-to-make-a-template.md) explains it step by step, with
an example. It takes some Python, and a person to compare every reading with its page.
A lab that prints flags such as H or L cannot have a template yet.

Section headings, the analyzer or method, and the lab's general guides to diabetes
ranges and kidney stages are not shown. Above the results, where the address is printed, only words such as
"PRELIMINARY" or "CORRECTED" are looked for.

To try the templates on one document without writing a docket (the screen shows
only counts, pages and reasons, never results):

```
.venv/bin/python -m md_visit_docket.templates REPORT.pdf
```

## What to look at first

The docket says so when something may be missing, repeated or mixed up:

- **This docket is not finished:** shown at the top when a file could not be opened
  (damaged, password-protected), or needs the model and there is none to read it.
  Each one is listed with the reason, and the other files are read as usual. Once it
  is fixed, run it again with `--force`.
- **Not complete:** pages or lines that were not read, for example an X-ray reading
  in the same PDF as a lab report, a row from the model that failed the check, or a
  line that looks like a test and that the model did not copy. Each is listed under
  **Rejected**. A test the model leaves out is not always noticed when its result is a
  word, such as "Negative".
- **Form boxes and added notes:** some PDFs have boxes to type in, choose from or tick,
  or notes that someone wrote on top with a viewer such as Preview. Neither is read.
  Each page that has any is listed under **Rejected**, with how many. Compare in the web
  GUI does not show all of them, so the original has to be opened.
- **Also printed by the lab:** comments and the like, and how many in the Status
  column.
- **Not repeated:** the same file given twice is copied once. The same results in two
  different files are kept in both, and the second says so. A page that is in a lab
  report twice is read once.
- **(document 2) after a file's name:** another file has the same name. The number is
  the one in the Documents table.
- **(not read) and (not printed):** the first means that nobody looked, or that it could
  not be read safely, so it may be printed. The second means that it was looked for and
  not found.
- **More than one patient name:** shown at the top, with the documents of each name.
  Names are compared, not birth dates, so two people with the same name are not
  noticed, and one person written in very different ways can be announced. A lab
  report with two patients inside is not transcribed.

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
as a scan. The pages that could not be read are announced instead.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Docket written, no scans (some documents may be "Not transcribed", some rows "Rejected") |
| 1 | Input problem: a file that is not there or is listed twice, no PDF found, or none that can be read. No docket written. |
| 2 | Usage problem: bad arguments, output not `.md`, output in a folder that does not exist, output exists without `--force`, or, when a document needs the model, an endpoint not on the local network. Also when nothing could be transcribed because there is no model name or the model is not served. No docket written. |
| 3 | Nothing could be transcribed, because the model is needed and its endpoint is unreachable. No docket written. |
| 4 | Docket written, and at least one file is a scan. This is not a failure: scripts that treat every code except 0 as one must allow for it. |
| 5 | Docket written but not finished: at least one file could not be opened, or needs the model and it is not available. Each is listed on the screen, as `Not read: ` or `Needs the model: ` and its full path. Scans, if any, are listed too. |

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
