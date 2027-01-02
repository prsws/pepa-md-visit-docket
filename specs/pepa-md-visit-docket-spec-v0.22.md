# pepa-md-visit-docket — Build Spec v0.22

**Date:** 1 Jan 2027 (v0.2: brought in line with the code as built, section 16; v0.3: changes after the first run on real lab pages, section 17; v0.4: what was done and what was not; v0.5: lab templates, used automatically, sections 18 to 20; v0.6: scans are flagged for a separate step, section 21; v0.7: readings from one imaging center, sections 8, 10 and 19; v0.8: nothing missing, repeated or mixed up in silence, section 22; v0.9: one bad or unknown file no longer stops the docket, section 23; v0.10: the check on the model's rows asks what each item is, section 24; v0.11: first trials with a real model, and the patient's name needs a label, section 25; v0.12: small faults fixed before the web GUI, section 26; v0.13: one function that the command and the GUI share, section 27; v0.14: a code for each status and each reason, section 28; v0.15: the shell of the web GUI, section 29; v0.16: the web GUI takes files and reads them, section 30; v0.17: the web GUI shows and saves the results, section 31; v0.18: the web GUI puts each value beside its source, section 32; v0.19: the docket says when form boxes, or notes written on top of a page, were not read, section 33; v0.20: the web GUI tried in two browser engines and on a tablet, and what that changed, section 34; v0.21: the web GUI tried on a Windows computer, section 34; v0.22: a guide to making a template, section 35)
**Repo:** `prsws/pepa-md-visit-docket` on GitHub, public. Changes reach `main` by pull request, which the project owner merges.
**Status:** M0 to M22 are built and 739 tests pass. The web GUI takes files, reads them, shows and saves the results, and puts each value beside its source (sections 29 to 32). It was tried on a tablet and on a Windows computer; section 34 has what was not tried. What is in the boxes of a PDF form, and notes written on top of a page, are not read, and the docket says so (section 33). Reports from Laboratorio Clínico Plaza Caparra and readings from Advanced Imaging & Interventional Center (AIIC) are read by templates, without a model; section 19 has the evidence, and `docs/how-to-make-a-template.md` explains how to make one for another provider (section 35). Other labs go to the model. In its first trials on real reports since the stricter checks it read the results well and the patient's name badly (section 25), so its dockets still need to be compared with the original.
**Runs on:** the user's Mac (built and tested on a MacBook Pro)
**Model:** needed only for documents no template recognizes. Local only, on the Mac Studio, through llama-swap (OpenAI-compatible endpoint)
**Built by:** OpenCode for M0, M1 and M2a, Claude reviewing each; Claude for M2b and M3 to M22 (see section 16)
**Scope:** v1 transcribes plain blood and urine lab results, and the readings of an imaging center that has a template. Everything else is a stub.

---

## 1. Purpose

Read the PDFs the user downloaded from patient portals for a doctor visit and write one Markdown file, the **docket**: a list of the documents plus a word-for-word transcription of their lab results, each value cited to its file and page, and of the impression in imaging readings.

The PDFs stay the originals. The docket is their index and transcript. Printing the PDFs is not this tool's job.

## 2. Ground rules

1. **Not interpreted.** The docket copies what is printed. It never judges a value, compares results, explains, summarizes in its own words, translates, or converts units. A flag (H, L, Alto, Bajo) appears only if the lab printed it on that line. A bracket graphic such as `[ * ]` is not a flag (section 17).
2. **Originals are never touched.** Inputs are opened read-only.
3. **No model where a template fits; a local model otherwise.** The command's only network traffic is to the configured model endpoint, and that endpoint must resolve to a private or loopback address (section 6). The web GUI also answers browsers, only from this Mac and the local network (section 29). No telemetry, no update checks.
4. **Every value is checked against the page.** A value that does not appear on the page's own text, whether a model or a template gave it, is dropped and listed under "Rejected", never corrected or kept silently (section 7).
5. **Nothing is left out in silence.** What was not read, was repeated, or may belong to another person is announced where the results are, not only at the end (section 22). A file that could not be read does not take the others with it (section 23).
6. **"Nothing" is a valid answer.** The model may return no rows; the tool never forces it to fill a field. A template leaves out a line it cannot read safely and says so; it never guesses.
7. **No real documents in the repo.** These are protected health information (PHI). Tests generate synthetic PDFs at test time. `.gitignore` excludes every PDF and everything under any `out/` or `dockets/` folder. The repo is public, so this covers real values quoted in tests, specs and the changelog too: examples are always invented, and no test may pair a test name with the result it has on a real report. Check before every push.
8. **Headings in English, content as printed.** Spanish test names, units and dates stay exactly as the lab printed them.
9. **No links to Claude sessions or chats** anywhere in the repo (commits, README, code comments).
10. **English** for code, comments, messages and docs.

## 3. Technology

- Python 3.11 or newer. MIT license.
- Runtime dependencies, each pinned to an exact version in `pyproject.toml`:
  - `pdfplumber` (MIT) — page text with layout preserved, so each table row stays on one line.
  - `pypdf` (BSD) — opening, encryption check, page count.
  - `pypdfium2` (BSD-3-Clause, Apache-2.0) — finding hidden text behind a page-sized picture. `pdfplumber` already needs it.
  - `pydantic` (MIT) — validating the model's output against a fixed structure.
  - `httpx` (BSD) — calling the model endpoint.
- Optional, for the web GUI only, in the group `gui`: `Flask` (BSD-3-Clause) and `waitress` (ZPL-2.1), pinned in the same way. htmx 4.0.2 (0BSD) and Pico CSS 2.1.1 (MIT) are copied into the package, minified, with their licenses; a test checks their SHA-256.
- Dev dependencies: `pytest`, `reportlab` (BSD) for generating synthetic test PDFs, and the group `gui`.
- Command names: `md-visit-docket`, and `md-visit-docket-gui` for the web GUI; Python package `md_visit_docket`.

## 4. Command-line interface

```
md-visit-docket INPUT [INPUT ...] -o OUTPUT.md [--visit-date YYYY-MM-DD]
                [--endpoint URL] [--model NAME] [--findings] [--force]
```

| Argument | Meaning |
|---|---|
| `INPUT` | One or more PDF files and/or folders. Required. |
| `-o`, `--output` | Path of the docket to write. Required. Must end in `.md`, in a folder that exists. |
| `--visit-date` | Date shown in the docket title. Optional; without it the title is "Visit docket". |
| `--endpoint` | Model endpoint base URL. Default from env `PEPA_DOCKET_ENDPOINT`, else `http://192.168.10.5:7999/v1`. |
| `--model` | Model name as llama-swap knows it. Default from env `PEPA_DOCKET_MODEL`; required only when a document needs the model. |
| `--findings` | Also reprint the findings of imaging readings. Without it, the docket says they are in the original. |
| `--force` | Allow overwriting an existing docket. |
| `--version`, `-h` | Version and help. |

Input list rules (carried over from the packet spec):
- Files are used in the order given; a folder expands in place to the `.pdf` files directly inside it (any case), not recursive, hidden files skipped, `~$` files skipped unless they are real PDFs (section 23), sorted by filename in natural order, case-insensitive (`2-x` before `10-x`).
- A file that is not there, a file listed twice, an empty list, or an output path equal to an input is an error.

## 5. Pipeline

For each input PDF, in order:

1. **Open and check.** Must open with `pypdf`. If encrypted, try an empty password (owner-password-only portal PDFs open this way); if it still won't open, it is password-protected. A file that cannot be opened or read, has no pages, or in which the three PDF readers count a different number of pages, gets the status `not transcribed: could not be opened` with the reason, goes through no further step, and the others go on. If no file at all can be read → input error, exit code 1.
2. **Fingerprint.** SHA-256 of the file's bytes. A file with the same bytes as an earlier one is listed with the status `not repeated: the same file as` and the other's number and name. Its results are not copied again, and it goes through no further step; if it is a scan, it is still listed on the screen. Files that could not be opened are not compared.
3. **Text per page** with `pdfplumber` (`extract_text(layout=True)`), kept page by page.
   The text sent to the model is compacted: trailing spaces cut from each line and runs of blank lines shortened. Words, column spacing and line order are untouched, and every check uses the page text itself.
4. **Text-layer check.** If the whole document has fewer than 40 non-whitespace characters of text → status `not transcribed: no text layer (scanned)`. No model call. Nobody looked for the patient, date and origin of a scan, so they are `(not read)`.
   **Hidden-text check.** If pictures cover at least 80% of a page and any of its text cannot be seen, because it is invisible or a solid picture was drawn over it, the whole file is a scan: status `not transcribed: scanned; the text behind the picture cannot be trusted`. One such page is enough. Nothing in the file is read by a template or sent to the model, because that text is a scanner's guess. Text on top of a background picture, or under a see-through watermark, is not hidden.
   **Form boxes and added notes.** The boxes of a form that have something in them, and the notes with words on top of a page, are counted on each page. They are not part of its text, so they are not read, and each such page is listed under Rejected at the end (section 33).
4a. **Templates** (section 19). Every document with text is offered to the templates, in the order they are listed. No model and no network. The number is 4a so that steps 5 to 7, which the code cites, keep theirs.
   - One can read it → its rows, or its reading, are kept, what it could not read goes to Rejected, and steps 5 to 7 are skipped.
   - One recognizes the lab or clinic but none can read the document → status `not transcribed: ` and the reason. It is not passed to the model, so nothing is guessed.
   - A template stops with an error of its own → status `not transcribed: a template stopped with an error` and the kind of error, without its text, which could quote the page. The others go on.
   - None recognizes it → step 5.
5. **Classify** (one model call, first page's text plus page count). The model answers one of `lab_result`, `other`, `unknown`, and copies, if printed: patient name, service/collection date, lab or facility name. Each copied field goes through the word-for-word check (section 7); a field that fails becomes `(not printed)` and is listed under Rejected. The patient's name must also be labeled as the patient's on the page (section 7); if it is not, the docket shows `(not read)` and lists the name under Rejected.
6. **Route by type** through an extractor registry:
   - `lab_result` → **LabExtractor** (v1, below).
   - `other`, `unknown` → **StubExtractor**: status `not transcribed in v1: not a blood or urine lab result`. No further model calls.
   Future extractors (visit notes, for example) register here without touching the rest.
7. **LabExtractor** (labs without a template): one model call **per page**, sending only that page's text. A page with no text is not sent; it is listed under Rejected. The model returns rows (section 8). Each row goes through the word-for-word check; passing rows are kept with their page number, failing rows go to Rejected. Then the page is searched for lines that may be tests the model did not copy, and each is listed under Rejected (section 7).

If a model call returns output that fails Pydantic validation, retry once. If it fails again: for classification, the document gets status `not transcribed: model output invalid`, with the patient, date and origin as `(not read)`; for a lab page, that page is listed under Rejected ("Page", "model output invalid") and the other pages are kept. A lab document whose every page failed gets status `not transcribed: model output invalid`. Every such case is listed under Rejected. In a lab document that was transcribed, pages that were not read, rows that were rejected and lines that were left out are also announced in the Status column and above the results.

All documents go through steps 1 to 4a first. If none needs the model, the model name and the endpoint are not looked at. Before the first document that needs it, the tool runs the endpoint guard (section 6) and asks the endpoint's `/models` list whether the model is served.

If there is no model name, the model is not served, or the endpoint cannot be reached (or answers with a server error), each document that needs the model and has not been read gets the status `not transcribed: needs the model` with the reason, and what was read is kept. This holds halfway through a run too: after the first failure the model is not asked again. But if nothing at all was transcribed, the tool stops with no docket: exit code 2 for the name or the model, 3 for the endpoint. A docket where everything says "not transcribed" because the Mac Studio was asleep would mislead.

Model call settings: temperature 0. No JSON-schema response format is requested: each prompt names the keys of the one JSON object it wants. From the reply, a `<think>...</think>` block is dropped, the text from the first `{` to the last `}` is parsed, and the result is validated with Pydantic. Extra keys are ignored.

## 6. Endpoint guard

Before any model call, resolve the endpoint's host. Every resolved address must be loopback or private (127/8, 10/8, 172.16/12, 192.168/16, `::1`, `fc00::/7`). Otherwise exit code 2: `endpoint is not on the local network`, and no docket, even if templates read other documents: a wrong address is not a model that happens to be off. A host name that does not resolve counts as an endpoint that cannot be reached (section 5). There is no option to override this in v1.

The model is reached directly. Any proxy set on the computer is ignored, because page text sent through one could leave the local network after the address had passed this check.

## 7. Word-for-word check

Compare against the text of the page the value is cited to, after normalizing both sides the same way:
- Unicode NFC.
- Runs of whitespace collapsed to one space.
- Dash variants (hyphen, en dash, em dash, minus sign) treated as the same character.
- Dot leaders (a run of two or more full stops, as in `GLUCOSE.......MG/DL`) treated as spacing. A single full stop is never touched.

Nothing else is normalized: case, decimal separators, `<` and `>`, and spelling must match.

Rules for a lab row from the model:
- `test_name` and `value` must be given, and every field given must appear, as whole words (nothing but whitespace or the line's ends on either side, so `1` is not found in `104`), **on the same line** of the page text. A field that is empty or only whitespace counts as not given.
- **The fields must account for everything printed on that line.** Each takes a place of its own, the name comes first and the value comes before the range. If anything else is left on the line, the row is rejected and the reason quotes it. Separators and the lab's bracket graphic (section 17) do not count.
- A dot leader, or three spaces or more, is a gap between columns. Only a range may run over one, because some labs print it in two columns.
- A value cannot be two numbers side by side or only a unit, a unit cannot be only a number, and a flag cannot have digits, `/` or `%`.
- A line is copied once. A second row for the same line is rejected.
- If any of these fails, the whole row goes to Rejected with the reason (for example, `also printed on the line of "Glucosa" and not copied: "104"`).

Lines the model left out: after the rows are checked, a line that no row was about is listed under Rejected, as `the model did not copy it: it may be a test`, in two cases:
- It looks like a test: it begins with a word and has a number with a unit or a range, or three numbers in columns. Lines with a date, a telephone number or a ZIP code do not count.
- It has columns and is between two lines that rows were about.

Rules for the patient's name from the model. Another name on the page, such as the doctor's, is printed there too, so being on the page is not enough. One of these must be true:
- The name comes right after a word such as "Patient", "Patient Name", "Paciente" or "Nombre del paciente", and that word begins its column.
- The name is right under such a word used as a column title. The next column must be a title too, or nothing; the text of a barcode may come between the two.

The name must also end where its column ends, so that one cut short is not shown. "Name" or "Nombre" alone is not enough, because it does not say whose. Text with digits or with the words of a title is not a name. A name that fails is listed under Rejected as `not printed beside a word such as "Patient"`, and is not used for the warning about more than one patient.

Rules for a row from a template: the name and the value must be given, and every field given must be part of the one printed line the template says it read. It is not a whole-word check, because this lab prints some long names straight into the unit and the template knows where the unit column starts. A row that fails goes to Rejected.

Rules for an imaging reading from a template: every text copied must be in the page's own text, with spaces ignored because a wrapped line is joined back. If one is not, nothing of the reading is shown and the status is `not transcribed: the text copied does not match the page`.

For rows from the model, the docket shows the model's strings, which by then are proven to be on one line of the page, with nothing else on it.

## 8. Structures

What the model must return:

```python
class Classification(BaseModel):
    doc_type: Literal["lab_result", "other", "unknown"]
    patient_name: str | None
    service_date: str | None      # as printed, not reformatted
    source_name: str | None       # lab or facility, as printed

class LabRow(BaseModel):
    test_name: str
    value: str                    # string, as printed ("5.8", "<0.5", "Negativo")
    unit: str | None
    reference_range: str | None
    flag: str | None              # only if printed on the row

class LabPage(BaseModel):
    rows: list[LabRow]            # may be empty
```

Page numbers are added by the tool, not asked of the model.

What a template returns (`templates/common.py`):

```python
@dataclass
class Report:
    template: str      # the id of the template that read it
    lab: str           # the lab's name, as printed
    date: str          # YYYY-MM-DD
    date_printed: str  # the same date, as printed
    date_label: str    # the words the report prints beside the date
    rows: list         # test_name, value, unit, low, high, page, printed_line
    flagged: list      # page, reason, printed_line
    other: list        # (page, text) of lines that are not tests
    patient: str       # as printed; empty when it was not found
    notes: list        # page, where, text: what else the lab printed

@dataclass
class Section:
    role: str          # Reason for exam, Comparison, Impression or Findings
    heading: str       # as printed, without the colon
    paragraphs: list

@dataclass
class Reading:         # an imaging study, in place of a Report
    template: str
    source: str        # the clinic's name
    patient: str       # this and the next five as printed
    date_printed: str
    exam: str
    physician: str
    signed_by: str     # empty when there is no signature line
    sections: list     # Section
    left_out: list     # headings known and not copied
    flagged: list      # page, what, reason
```

## 9. Prompts (v2, versioned)

Each prompt has an id (`classify-v2`, `lab-page-v2`) recorded in the docket footer. A prompt's text never changes under the same id. The exact text is in `prompts.py`; there, the last line of each prompt also spells out the JSON keys of section 8. Text, in English:

**classify-v2**
> You are copying information from a medical document. Do not interpret anything.
> Decide whether this document is a blood or urine laboratory result report. Answer `lab_result` only if it is a table of test results from a clinical lab. Answer `other` for anything else (imaging, visit notes, referrals, bills). Answer `unknown` if you cannot tell.
> Copy the patient name, the service or collection date, and the lab or facility name exactly as printed. If one is not printed, use null. Do not reformat dates.
> The patient is the person the tests were done on. Never use the name of the doctor or physician who ordered the tests (it is printed near words such as Physician, Doctor, Dr., Medico, Referido), and never use an address.
> Reply with one JSON object only.

**lab-page-v2**
> You are copying lab results from one page of a report. Do not interpret anything.
> For each test result on this page, copy exactly as printed: the test name, the result value, the unit, the reference range, and the flag. Use null for anything not printed on that row. Copy a flag only if the lab printed it on the row; never decide one yourself.
> A flag is a letter or word printed on the row, such as H, L, HI, LO, Alto or Bajo. A bar or bracket graphic such as [ * ] is not a flag: use null for it.
> Many labs join the test name to the unit with a line of dots. Copy the test name without those dots.
> Do not translate, convert units, reformat numbers, or add tests that are not on the page. If the page has no test results, return an empty list.
> Reply with one JSON object only.

## 10. Docket format

The output of the command on four invented documents, the first from a lab with a template:

```markdown
# Visit docket — 2026-11-12

> Machine-transcribed from the documents listed below. Not interpreted.
> Check every value against the original before relying on it.

## Documents
| # | File | Patient (as printed) | Service date (as printed) | Origin (as printed) | Pages | Status |
|---|------|----------------------|---------------------------|---------------------|-------|--------|
| 1 | 01-labs.pdf | PRUEBA, PERSONA DE | MAR 5,2031 (Ordered On) | Laboratorio Clinico Plaza Caparra, Inc | 1 | Transcribed; 1 item not read, see page 1; 1 note by the lab |
| 2 | 02-labs.pdf | PERSONA DE PRUEBA | (not printed) | LABORATORIO CLINICO DE PRUEBA | 1 | Transcribed; 1 item not read, see page 1 |
| 3 | 03-xray.pdf | (not printed) | (not printed) | (not printed) | 1 | Not transcribed in v1: not a blood or urine lab result |
| 4 | 04-referral.pdf | (not read) | (not read) | (not read) | 1 | Not transcribed: no text layer (scanned) |

## Results — 01-labs.pdf
Read by the lab template lab-plaza-caparra-v2, without a model.

**Not complete: 1 item not read, see page 1.** See Rejected, below.

**Also printed by the lab, word for word:**

- Page 1, after SODIUM: SPECIMEN HEMOLYZED

| Test (as printed) | Value | Unit | Reference range | Lab flag | Page |
|---|---|---|---|---|---|
| HEMOGLOBIN | 14.10 | G/DL | 12.00 - 18.00 | (none printed) | 1 |
| SODIUM | 141 | MMOL/L | 136 - 145 | (none printed) | 1 |

## Results — 02-labs.pdf
**Not complete: 1 item not read, see page 1.** See Rejected, below.

| Test (as printed) | Value | Unit | Reference range | Lab flag | Page |
|---|---|---|---|---|---|
| Glucosa | 104 | mg/dL | 70-99 | H | 1 |
| Creatinina | 0.9 | mg/dL | 0.7-1.3 | (none printed) | 1 |

## Rejected
| File | Page | What | Reason |
|---|---|---|---|
| 01-labs.pdf | 1 | Line "GLUCOSE.................MG/DL........ 104 [ * ] 70 99" | not read: asterisk disagrees with the range |
| 02-labs.pdf | 1 | Row "Hemoglobina A1c" | test name "Hemoglobina A1c" not found on the page |

---
Tool v0.1.0 · Model: (name reported by the server) · Prompts: classify-v2, lab-page-v2 · Templates: lab-plaza-caparra-v2 · Generated 2027-01-01 09:40 (local time)

| File | SHA-256 |
|---|---|
| 01-labs.pdf | (full hash) |
| 02-labs.pdf | (full hash) |
| 03-xray.pdf | (full hash) |
| 04-referral.pdf | (full hash) |
```

An imaging reading from a clinic with a template, also invented:

```markdown
## Reading — 05-knee.pdf
Read by the template img-aiic-v1, without a model.

- Exam: INVENTED KNEE SERIES
- Date: MARCH 5, 2031
- Physician: NOBODY, INVENTED
- Signed by: Nobody At All, M.D.

### Reason for exam (printed as CLINICAL INDICATION)

> Invented reason for a test page.

### Comparison

> None, this page is invented.

### Impression

> 1. Nothing here is real.
>
> 2. This is a test page.

The findings are in the original report and are not reprinted here.

Printed but not copied: DIAGNOSIS CODE, TECHNIQUE, NOTE.
```

Rules:
- Every cell is spelled out. Empty values print as `(not printed)` or `(none printed)`, never blank or a dash. What nobody looked for is `(not read)`.
- "Origin" is the lab, imaging center or other provider the document came from. Dockets made before v0.12 call it "Source".
- When two or more files have the same name, each one's number in the Documents table follows its name in the headings of Results and Reading, under Rejected and in the list of fingerprints: `labs.pdf (document 2)`. Names that only look the same, because an accent is stored in two ways, count as the same. A name that no other file has gets no number.
- A "Results" section appears only for documents whose status begins with Transcribed; if transcribed with zero rows, the section says "No test results found.", or "No test results could be read." when something was rejected or left out.
- For an imaging reading:
  - The section is called "Reading" and names the template. The exam, date, physician and signature come first, then the reason for the exam, the comparison and the impression, word for word and with the printed numbering. A heading printed in other words is shown beside the docket's own.
  - The findings are not reprinted, and one line says that they are in the original report. With `--findings` they follow the impression, word for word.
  - A part the page does not have is `(not printed)`; one that could not be read is `(not read)`. Headings known and not copied are named at the end.
  - Patient and date are as printed. The page says only "Date", so the docket does not call it the date of the exam. The origin is marked "(from its logo)".
  - Characters that Markdown would act on are escaped, so the text shows as printed.
- For any lab report, if anything was not read, the Status column and a line above the results say how many items and on which pages, and Rejected lists each one with its reason.
- For a lab report read by a template:
  - The Results section names the template. The footer lists the templates used, if any.
  - Patient is as printed, or `(not read)` when the template did not find the name.
  - What else the lab printed is listed above the results, word for word, with its page and the test it follows, and counted in the Status column (section 22).
  - The date is as printed, followed by the lab's own label in parentheses.
  - A range printed in two columns is joined with a dash. A range printed as one entry is copied whole.
  - Lab flag is `(none printed)`. The bracket graphic is not copied (section 17).
- When a file could not be opened, or needs a model that is not available, a warning at the very top says that the docket is not finished and lists each one with its number, name and reason. In the table, what was not read is `(not read)`.
- For a document read by the model, Patient is as printed, or `(not read)` when the page does not label the name as the patient's (section 7).
- When the names printed may not be one person's, a warning above the Documents table lists each name with its documents.
- Results that are the same as an earlier document's are kept, and both the Status column and a line in the section say which document.
- If nothing was rejected, the Rejected section says "None."
- Pipe characters inside printed text are escaped so tables don't break.
- The docket is written to a temporary file in the output folder, then renamed into place.

On the screen, after the docket is written: one line with the docket's path and the counts; if there is more than one patient name, `Check: more than one patient name in these documents`, without the names; then one line for each file that is a scan, `Scan: ` followed by its full path. This list is for the separate step that will decode scans (section 21). Last, one line for each file that was not read, `Not read: ` or `Needs the model: ` followed by its full path.

## 11. Exit codes

| Code | Meaning |
|---|---|
| 0 | Docket written, no file is a scan, and none is left for another run (even if some documents were not transcribed or rows were rejected) |
| 1 | Input problem: a file that is not there or is listed twice, an empty list, or no file that can be read. No docket written. |
| 2 | Usage problem: bad arguments, output not `.md`, output in a folder that does not exist, output exists without `--force`, output equals an input; and, when a document needs the model, endpoint not on the local network. Also no model name or model not served, when nothing was transcribed. No docket written. |
| 3 | A document needs the model, its endpoint is unreachable, and nothing was transcribed. No docket written. |
| 4 | Docket written, and at least one file is a scan. Not a failure; a script that treats every code except 0 as one must allow for it. |
| 5 | Docket written and not finished: at least one file could not be opened, or needs a model that is not available. It comes before code 4; scans are still listed. |

Errors go to standard error, name the file, and say what is wrong in plain words.

## 12. Repository layout

```
pepa-md-visit-docket/
  pyproject.toml
  README.md
  LICENSE                 (MIT)
  .gitignore
  CHANGELOG.md            (append-only)
  QUESTIONS.md            (append-only)
  specs/                  (this spec and its earlier versions)
  docs/
    how-to-make-a-template.md  (section 35)
    example/lab_ejemplo.py     (the template of an invented lab; not one the docket uses)
  src/md_visit_docket/
    __init__.py           (version)
    cli.py                (arguments, messages, exit codes, writes the docket)
    run.py                (one run, from the files to the docket's text; prints and writes nothing)
    classify.py           (one document through the pipeline)
    codes.py              (every status and reason: its code and its words)
    collect.py            (input list, natural sort)
    compare.py            (repeated documents, mixed patients)
    pdftext.py            (open, encryption, fingerprint, page text, text-layer check)
    endpoint.py           (endpoint guard, HTTP client, retry-once)
    prompts.py            (prompt texts and ids)
    schemas.py            (Pydantic structures)
    extractors/
      __init__.py         (registry)
      base.py             (ExtractResult)
      lab.py              (LabExtractor)
      stub.py             (StubExtractor)
    templates/
      __init__.py         (the list of templates; picks the one that can read a document)
      __main__.py         (try the templates on one document; shows only counts)
      common.py           (Report, Reading, the refusals, helpers for dotted lines)
      img_aiic.py
      lab_plaza_caparra.py
    verify.py             (word-for-word check, whose name it is, what each item on a line is, lines left out)
    docket.py             (Markdown writer)
    gui/                  (the web GUI, section 29)
      __init__.py
      server.py           (the command: options, addresses, starting and stopping)
      app.py              (the web application: checks on each request, headers, addresses)
      runs.py             (the private folder of each run, its key, its deletion, and what is stored in it)
      worker.py           (the queue of runs and the one worker that reads them)
      review.py           (what is kept of each document, and what needs attention)
      words.py            (reads the words of the interface)
      words/en.json       (all the words of the interface, in English)
      pages/              (the HTML pages; "templates" means lab templates here)
      static/             (htmx, Pico and their licenses; app.js, app.css)
  tests/
    conftest.py           (synthetic PDF builders, fake model client, the check on the codes of every docket)
    test_collect.py
    test_compare.py
    test_pdftext.py
    test_endpoint.py
    test_verify.py
    test_classify.py
    test_lab.py
    test_model_checks.py  (rows the model mixes up, tests it leaves out)
    test_patient_label.py (whose name the model gave)
    caparra_pages.py      (invented pages in the Plaza Caparra layout)
    test_lab_plaza_caparra.py  (the template, alone and in the docket)
    aiic_pages.py         (invented readings in the AIIC layout)
    test_img_aiic.py      (the template, alone and in the docket)
    test_lab_ejemplo.py   (the example of the guide, and what the guide says of the docket)
    test_docket.py
    test_cli.py
    test_unfinished.py    (files that cannot be opened, a model that is not there)
    test_small_faults.py  (the proxy, a missing output folder, equal names, "(not read)", "Origin")
    test_run.py           (the joint function: the same docket, progress, stopping, the lock)
    test_added_to_a_page.py (form boxes and added notes, which are not read, and what the docket says)
    test_codes.py         (a code for each status and reason, and what varies apart from the text)
    test_gui_shell.py     (the GUI's shell: who may ask, keys, headers, deletion, the command, the words)
    test_gui_reading.py   (adding files, their order, the limits, the worker, progress, Cancel)
    test_gui_review.py    (Review, Save, Finish, and changing the sources)
    test_gui_compare.py   (the pictures of pages, Compare, and the marks)
    test_live.py          (marked "live"; skipped unless run on purpose against the Mac Studio)
```

## 13. Milestones

The builder stops after each one and reports. Claude checks the claims in the code before the next is released. (As built: M2 was done in two halves, M2a and M2b; see section 16.)

- **M0 — Scaffold.** Layout, pinned dependencies, `md-visit-docket --help` and `--version`, `.gitignore`, LICENSE, README stub, `pytest` runs.
- **M1 — Documents without the model.** Input list, PDF checks, fingerprints, page text, text-layer check. Docket with the Documents table (every lab-looking document marked "Not transcribed: model not called (M1)"), footer, Rejected "None.", temp-file write, `--force`, exit codes 0–2.
- **M2 — Endpoint and classification.** Endpoint guard, HTTP client, retry-once, exit code 3, classification with copied fields checked word for word, extractor registry with StubExtractor. Tests use a fake model client.
- **M3 — Lab extraction.** LabExtractor per page, word-for-word check on rows, Results and Rejected sections, Markdown escaping. Tests use a fake model client that also returns invented values to prove they are rejected.
- **M4 — Finish.** README complete, all acceptance tests pass, live test against the Mac Studio with synthetic PDFs, then the project owner's run on real downloads (outside the repo).
- **M5 — First real lab pages.** Added after that run: dot leaders in the word-for-word check, prompts v2 (section 17).
- **M6 — Lab templates.** The `templates/` folder, the Plaza Caparra template, and the docket using it automatically (section 19).
- **M7 — Scans flagged.** Exit code 4, the list of scans, and the hidden-text check (section 21).
- **M8 — Imaging readings.** The AIIC template, the "Reading" section, and `--findings` (section 19).
- **M9 — Nothing in silence.** Unread pages, lab notes, repeats and mixed patients are announced (section 22).
- **M10 — One file does not stop the rest.** Files that cannot be read are listed, exit code 5, and `~$` files are skipped (section 23).
- **M11 — What each item is.** Rows from the model must account for the whole printed line, and tests left out are listed (section 24).
- **M12 — Whose name it is.** First trials with a real model; its patient name is shown only when the page labels it (section 25).
- **M13 — Small faults.** Five things fixed before the web GUI (section 26).
- **M14 — The joint function.** The steps of a run are joined in one function, for the command and the GUI (section 27).
- **M15 — Codes.** Each status and each reason has a fixed code (section 28).
- **M16 — The GUI's shell.** The command, the checks on each request, the folder and key of each run, deletion, and the words (section 29).
- **M17 — Choose and Working.** The web GUI takes files, orders them, reads them one run at a time, and shows how far it is (section 30).
- **M18 — Review, Save and Finish.** The web GUI shows what was read, what needs attention first, and saves the docket (section 31).
- **M19 — Compare and marks.** The web GUI shows each item beside the page it was copied from, and the user can say whether it matches (section 32).
- **M20 — Form boxes and added notes.** The docket says when a page has filled form boxes, or notes written on top of it, which are not read (section 33).
- **M21 — The web GUI, by hand.** Tried in two browser engines, on a tablet and on a Windows computer, and the faults found there fixed (section 34).
- **M22 — The guide to templates.** How to make one, with a tested example (section 35).

What is done and what is not: section 18.

## 14. Acceptance tests

All with synthetic PDFs generated at test time; the model is a fake client except in `test_live.py`.

1. Folder input: documents appear in natural filename order.
2. Inputs are byte-identical before and after a run.
3. A PDF with no text layer: status "no text layer (scanned)", and the fake model client records zero calls for it.
4. A document classified `other`: stub status, and no lab-extraction call is made for it.
5. A lab page whose rows all match: every row appears with the correct page number.
6. The fake model returns a value not on the page: the row is in Rejected, not in Results.
7. The fake model returns a real value but on a different line from the test name: the row is rejected.
8. The fake model returns a flag the page does not print on that row: the row is rejected.
9. Spanish test names and a value like `<0.5` pass through unchanged.
10. A range printed with an en dash, returned with a hyphen: accepted (dash normalization).
11. A value printed `5,8` returned as `5.8`: rejected (decimal separators are not normalized).
12. Invalid JSON twice from the fake model: that page is "model output invalid" and listed under Rejected; the run still exits 0.
13. Endpoint unreachable and nothing transcribed: exit 3, no docket file.
14. Endpoint `https://api.example.com/v1`: exit 2 before any connection attempt.
15. Output exists without `--force`: exit 2, file unchanged. With `--force`: replaced.
16. A printed value containing `|`: the table renders correctly.
17. A patient name copied by the model that is not on the page: shown as "(not printed)" and listed under Rejected.
18. The footer lists the tool version, model name, prompt ids and a full SHA-256 for every input.

Added with M6:

19. A report a template recognizes: transcribed with no model name set and no request sent; the PDF is unchanged.
20. A line the template cannot read: not in Results, announced in Status and above the results, listed under Rejected with its page and reason. The same for a page with no text.
21. A report where no line could be read: the section does not say "No test results found."
22. A known lab in another layout: "Not transcribed" with the reason, and no request sent, even with a model set.
23. A known lab and another lab together: only the other one's text reaches the model, and the order of the documents is kept.
24. A document no template recognizes and no model name: exit 2 and no docket when nothing was transcribed; otherwise test 50.
25. A template row that is not on its printed line: rejected.
26. The template alone: every invented row is read exactly, each unsafe form is flagged for the right reason, and no line of the page disappears.

Added with M7:

27. A scan among other files: exit 4, the docket is written, and each scan is listed on its own line with its full path, also when the path has a space. No scans: exit 0 and no list.
28. Hidden text behind a page-sized picture, in each form: invisible, drawn over, drawn over by a tilted picture, a page stored in strips, and nested in groups. The file is a scan, even if only one page is like that.
29. Not a scan: plain text, text on a background picture, text under a see-through watermark, and a small picture with invisible text.
30. Hidden text never reaches the docket, a template or the model.
31. A run that fails does not return 4 and lists nothing.

Added with M8:

32. An imaging reading: the impression, reason and comparison appear word for word, with wrapped lines joined and the printed numbering kept, and no request is sent.
33. Findings: left out by default, with a line that says where they are; reprinted word for word with `--findings`.
34. The PIN, the record number and the date of birth never reach the docket, with or without `--findings`, also when one is printed in an unexpected place or in a heading.
35. Announced and listed under Rejected: an unknown heading, text after the signature or below the last line, a longer note than usual, an empty section, a missing signature.
36. Not transcribed, and not sent to the model: no impression, a heading printed twice, no exam name, different lines at the top or bottom, more than one page.
37. The same page without the logo is not taken for this clinic.
38. Text that is not on the page: nothing of the reading is shown.

Added with M9:

39. A page of something else in a lab report's PDF, before or after it: announced in Status and above the results, and listed under Rejected.
40. A page with no text in a document the model reads: announced the same way.
41. A comment among or below the results: shown word for word with its place. Familiar lines are not shown; a comment that begins like one is.
42. A word such as "CORRECTED" at the top of a lab page: only that word is shown.
43. Two patients in one lab file: not transcribed, and the message names nobody. Two patients in different files: announced at the top, and on the screen without the names.
44. One person's name written in two ways: no warning.
45. The same file twice: copied once, and not sent to the model again. The same results in another file: both kept, the second says so. Different results: nothing is said.
46. A page that is in a lab report twice: read once, and the repeat is listed.

Added with M10:

47. A damaged, password-protected or empty file among others, or one that lost a page: exit 5, the others are read, and the file is listed at the top, in the table and on the screen with its reason.
48. Two damaged files: neither is called a repeat of the other. A damaged file and a scan: exit 5, and both are listed.
49. No file that can be read, or one that is not there: exit 1, no docket, and every bad file is named.
50. A document that needs the model, with no model name, a model that is not served or an endpoint that is down: exit 5, and what the templates read is kept.
51. An endpoint that stops answering halfway: what was read is kept, and the rest is listed without asking again.
52. An endpoint outside the local network: exit 2 and no docket, also when a template read another document.
53. A fault in a template: the other files are read, and the text of the error is not shown.
54. A `~$` file in a folder: skipped, unless it is a real PDF.

Added with M11:

55. A limit of the range, or the whole range, given as the result: rejected, with or without the rest of the range.
56. Half the range, a missing range, unit or flag, or only part of the name: rejected, and the reason quotes what was not copied.
57. The result swapped with its range or its unit, or hidden at the end of the name: rejected.
58. The same row twice: kept once. A wrong row before the right one for the same line: the right one is kept.
59. A test the model leaves out: listed under Rejected. Addresses, telephones, dates and column titles are not.
60. Every row rejected: the section says "No test results could be read.", and Status says how many items.

Added with M12:

61. A name right after "Patient", "Paciente" and the like, or right under one as a column title: shown, also when a barcode's text is in the next column.
62. Any other name, such as the physician's, one with no label, one under "Patient Number" or one after "Name" alone: `(not read)`, and listed under Rejected.
63. A name cut short, a column title or a code: not shown as the patient.
64. A name that is not shown causes no warning about more than one patient.

Added with M13:

65. With proxy variables set: the client the tool makes itself uses no proxy.
66. An output folder that does not exist, or that is a file: exit 2, a plain message, no PDF read and no request sent.
67. Two files with the same name in different folders, each with results or a reading and a rejected item: every heading and row says which one. Files with different names get no number.
68. A scan, and a document for which the model's first answer was unusable twice: patient, date and origin are `(not read)`. What the model looked for and did not find is still `(not printed)`.
69. The column and the label under Rejected say "Origin".

Added with M14:

70. The docket's text from the joint function is the same as the file the command writes, with templates, the model, a model that is missing, a scan, a damaged file, a repeat and two patients. The function prints nothing and writes nothing.
71. No docket: the reason is returned and, when no file can be opened or the model is missing, so is each document with its status.
72. A name to show that is not the one in the path: the docket has only the name to show.
73. Progress names the document and, with the model, the page. Every document ends as done.
74. Stopped at any point where it asks: nothing that was read is returned. Stopped during an answer: no other question is sent, nor the second try of that one.
75. The lock is held each time a PDF is open, and not while the model answers or the caller is called. It is released after an error.

Added with M15:

76. Each of the eleven statuses comes from a real run with its code, and with what varies apart from the text.
77. Words quoted from a page come apart from the reason's text. Words that the docket puts before a reason do not change its code.
78. Every docket made by any test: each status and each reason has a code of the tables.
79. A reason or a status written outside the tables, a code that is not in them, or one that nothing uses: a test fails.

Added with M16:

80. A request from this Mac or a private address is answered; from any other, refused. So is one with a `Host` that is not the GUI's, or a change whose `Origin` is missing or foreign.
81. With no key, a wrong one, or the key of another run, every address of a run answers "not found".
82. Every answer of the application has the headers of section 29. No page asks another host for anything, or has a script, a style or a form of its own.
83. After "Finish", after two hours without use, on a normal stop, and on the next start after a forced one: nothing of the run is left. An open page that asks by itself does not count as use, and a long reading is not cut off.
84. A second GUI stops without touching the first one's runs. A folder that is not private to the user is not used and nothing in it is deleted.
85. An endpoint outside the local network: the GUI does not start. Without the optional install, it says how to install it.
86. No page has words outside the words file, and every status and reason has its words there. An error is shown and recorded by its kind only.

Added with M17:

87. The docket that a run of the web GUI keeps is the one of the joint function for the same files, names, order and options, and the uploaded copies do not change.
88. A file of another format, too big, one too many, or that makes the run too big: refused, naming it and the limit. Too many pages: refused when the reading is asked for.
89. The list is in natural order until the user moves a file; after that, new ones go at the end. Two files with the same name are both read, and told apart by number.
90. A file's name with HTML in it, or with a path, is only text: it is never part of a path, an address or a script.
91. Progress says the document and, with the model, the page. The page stops asking when the reading ends.
92. "Cancel" in the queue, during a document, during an answer, and as the reading ends: nothing that was read is kept, and the files are still there. "Finish" during an answer deletes everything when the answer ends.
93. Two browsers: the second run waits, and neither sees the other's. The lock on the PDF library is free while the model answers.
94. A reading that fails, a full disk, or a run deleted meanwhile does not stop the worker. A run never stays forever because its failure could not be written.

Added with M18:

95. The docket saved by the web GUI is, byte for byte, the command's for the same files, order and options, the time being the same. Tried with templates, the model, a scan, a damaged file, a repeat, two patients, two files with one name, a model that answers badly, one that is not there, and none named.
96. Everything in the docket's tables, readings and notes is on the Review screen. The findings of a reading are not, and are not kept, unless they were asked for.
97. Each code of section 28 is in its group of "Needs attention", or only in the list of documents. Every link of the page has its place.
98. HTML in a file's name, a patient's name, a result or a paragraph is only text on every screen.
99. With no docket, there is none to save. The reason is shown, and the files can be read again or changed.
100. "Finish" and "Change the sources" ask first when the docket was not saved. A new reading has not been saved.
101. "Change the sources" keeps the files, their order and the options, and nothing that was read.
102. When a run is deleted, an open page of Review or Save goes back to an empty Choose.

Added with M19:

103. Each item that was copied has one "Compare", which shows it with its own page. "Previous" and "Next" go through the items of the document in order.
104. The picture is of the page asked for, in the three sizes, and never above 3,000 pixels. What was typed in a form is drawn. A page on its side is drawn whole.
105. A picture is given only with the run's key and while there are results, and is not written on the disk.
106. A page is drawn while the model answers another run, and never while another PDF is open.
107. Marking, changing and removing a mark: the counts follow, and nothing else changes, the docket included.
108. Save names each item that does not match, before the button, and says that the docket will still contain it.
109. "Run again" and "Change the sources" ask first when there are marks. A page left open from before cannot mark another item.

Added with M20:

110. A page with form boxes that were typed in, chosen or ticked is listed under Rejected, with how many. Empty, blank, unticked and hidden boxes do not count.
111. A page with notes that have words, written on top of it, is listed too, on a line of its own. A note without words, a hidden one and a link do not count.
112. The Status column and the line above the results count both with what else was not read, whoever read the document. Their words are not in the docket, on the screen of the command, or in what the model is sent.
113. Both are listed for a scan and for a document that was not transcribed too, and once when the same file is given twice.

Added with M21:

114. The GUI prints every address that the Mac has on a local network by cable or Wi-Fi, the main one first, and no other.

Added with M22:

115. The example of the guide, connected with the lines that the guide gives: every invented row is read exactly, each unsafe line is flagged, another lab, another layout, two patients and two dates are refused, and no line of the page disappears.
116. What the guide says the docket notices, and does not notice, of a wrong template is what the docket does.

## 15. Out of scope for v1

This list is about what the tool reads and writes, and holds for the command and the web GUI.

- Imaging from a clinic with no template, pathology, visit notes, referrals (stubs exist; extractors come later)
- OCR (reading scanned PDFs): a separate process, for later (section 21)
- Pulling documents from PaperlessMD
- Rendering the docket to PDF
- Comparing with earlier results, trends, or any judgement of values
- Translation or unit conversion
- Sending the docket anywhere

## 16. As built (5 Nov 2026)

The code was built in these commits, on the OpenCode machine (`~/pepa-md-visit-docket`):

| Commit | Step | Made by |
|---|---|---|
| `f2e3b01` | M0: scaffold | OpenCode, from the reviewer's tested text; reviewed |
| `96b2df4` | M1: documents without the model | OpenCode, from the reviewer's tested text; reviewed |
| `d42e884` | M2a: the model endpoint and the word-for-word check | OpenCode, from the reviewer's tested text; reviewed |
| `0786a19` | M2b: classification in the command | Claude. OpenCode's own M2b commit had damaged files and was reset away by OpenCode after it lost its context |
| `10f192d` | M3 and M4: lab extraction, README, live test, spec v0.2 | Claude, at the project owner's request |
| `ac4fa78` | M5: dot leaders, prompts v2, spec v0.3 | Claude |
| `b9bbc0f` | The `specs/` folder and spec v0.4 | Claude |
| `db61962` | M6: lab templates, spec v0.5 | Claude |
| `e4b27ac` | M7: scans flagged, spec v0.6 | Claude |
| `a3c3860` | M8: imaging readings, spec v0.7 | Claude |
| `cdcb1ca` | M9: nothing in silence, spec v0.8 | Claude |
| `213d41b` | M10: one file does not stop the rest, spec v0.9 | Claude |
| `5b2513f` | M11: what each item is, spec v0.10 | Claude |
| `91b257c` | M12: whose name it is, spec v0.11 | Claude |
| `df5909d` | M13: small faults, spec v0.12 | Claude |
| `afa4054` | M14: the joint function, spec v0.13 | Claude |
| `0539063` | M15: codes, spec v0.14 | Claude |
| `d780c7d` | M16: the GUI's shell, spec v0.15 | Claude |
| `94984e1` | M17: Choose and Working, spec v0.16 | Claude |
| `79fcff7` | M18: Review, Save and Finish, spec v0.17 | Claude |
| `9a20063` | M19: Compare and marks, spec v0.18 | Claude |
| `2101e0b` | M20: form boxes and added notes, spec v0.19 | Claude |
| `a4d8c1b` | M21: the web GUI, by hand, spec v0.20 | Claude |
| `7a79f75` | M21: the web GUI on a Windows computer, spec v0.21 | Claude |
| the commit that adds this spec | M22: the guide to templates, spec v0.22 | Claude |

What differed from v0.1 at v0.2, all now written into the sections above:

- Section 5: the `/models` check before the first document (exit 2 when the model is not served); page text compacted before it is sent; empty pages not sent; a failed lab page is listed and the other pages kept; no JSON-schema response format, a `<think>` block dropped before parsing.
- Section 6: 127/8 in full; a host name that does not resolve is exit 3.
- Section 7: whole-word matching on the line; a blank field counts as not given.
- Section 12: `classify.py` and `extractors/base.py` added; tests named `test_verify.py`, `test_endpoint.py`, `test_classify.py`, `test_lab.py`.
- Section 13: M2 split into M2a and M2b.

Result at v0.2: 113 tests pass with the fake model; the live test against `qwen3.8-27b-4bit` on the Mac Studio transcribed the synthetic lab page completely, with nothing rejected, in about 13 seconds.

## 17. First run on real lab pages (5 Nov 2026), v0.3

The project owner ran the tool on five real lab reports from one draw, with four models (`qwen3.8-27b-4bit`, `muse-glimmer-30b-4bit`, `gemma-4-12b-qat-4bit`, `gemma-4-e2b-4bit`). Every docket had "No test results found." and every row under Rejected.

Cause: the lab prints a dot leader between test name, unit and value (`WHITE BLOOD COUNT......X10-3/C.MM.. 7.20`). A name or unit with dots straight after it was never a whole word, so the check rejected rows the model had copied correctly.

Changes:
- Section 7: dot leaders treated as spacing.
- Section 9: `lab-page-v2` (a bar graphic such as `[ * ]` is not a flag; copy names without the dots) and `classify-v2` (the patient is not the ordering physician or an address). Two of the four models had put the physician's name in the Patient column. The word-for-word check cannot catch that, because the name is printed on the page, so the Patient column needs a human look.

Known and accepted:
- On the model route: a row where the lab printed the name run into the unit with no space or dot (for example a name ending `CHO` followed at once by `MG/DL`) cannot be copied word for word and goes to Rejected.
- The lab's results graphic (`[ * ]`, `*[ ]`, `[ ]*`) is not transcribed. Where the asterisk sits relative to the brackets is what the lab uses to mark a result outside its range. Copying it as printed, in its own column, is a candidate for a later version.

Result: 119 tests pass with the fake model. The new check was also tried offline on rows taken from the page text of the five real pages, with no model involved. Spec v0.3 said it accepted "all 69 printed result rows"; that number is wrong. A check by hand against the PDF pages found 67 tests. How the 69 were counted is not known, so do not rely on that result.

## 18. Status (1 Jan 2027)

Scans are on neither route: they are flagged and not read (section 21).

### Two routes

| Route | For | State |
|---|---|---|
| Template | Laboratorio Clínico Plaza Caparra | Built, tested, and checked on 11 real reports (section 19). Not yet used for a visit |
| Template | Advanced Imaging & Interventional Center | Built, tested, and checked on 2 real readings (section 19). Not yet used for a visit |
| Model | Every other lab. Imaging with no template is listed, not transcribed | Built and tested with invented pages and a fake model. Since M11, tried with one real model on 12 real reports (section 25). Not yet used for a visit |

**Why the model route needs a check by eye.** A language model retypes each row. The check catches a wrong row by dropping it, so a good reading can be lost. The first run on real reports rejected every row (section 17). M5 fixed that cause, but the route still did not serve the November 2026 visit it was built for. The live test with synthetic PDFs passed on 5 Nov 2026 with prompts v1; no later run is recorded.

**What its check lets through.** Until v0.9, most wrong answers that used words from the right line, such as a limit of the range given as the result. M11 closed that (section 24). One model has been tried since, on two labs (section 25). That is too little to rely on, so every row from the model still needs to be compared with the original.

### The three gaps listed in v0.4

| Gap | Template route | Model route |
|---|---|---|
| A page with no text, in a file that has text elsewhere, is skipped in silence | Closed: announced and listed | Closed in M9 |
| "No test results found." when every row was rejected | Closed: says none could be read | Closed in M11 |
| A model is always needed | Closed | Needed, by design |

## 19. Templates

A template reads the layout of one lab or clinic with fixed rules and no model: it copies from the PDF's own text. Labs and clinics differ, so each person who uses this tool needs templates for their own. `docs/how-to-make-a-template.md` explains how to make one (section 35).

### What every template must do

- Be one file in `templates/`, with a `read(path)` function, listed in `TEMPLATES`. Its reasons come from the table of section 28. A new one is added to `codes.py` and to `gui/words/en.json`.
- Return a `Report` or a `Reading` (section 8), or refuse: `NotThisLab` when the document is not from its lab or clinic, so another template may try; `NotReadable` when it is, but cannot be read. A refusal gives no results and never quotes the page.
- Copy as printed. Flag what cannot be read safely, and keep the rest. Never guess.
- Let nothing disappear in silence. A lab template keeps every line of the page in `rows`, `flagged` or `other`. An imaging template copies each section, names it as left out, or flags it; it may drop only page furniture and courtesy sentences that it knows word for word.
- Never copy a detail that opens other records, such as a PIN.
- Return the patient's name as printed when the page shows it, so that mixed documents are noticed, and refuse a file with more than one patient.
- Have an id with a version, shown in the docket. Changed reading rules get a new id.
- Be checked by a person against real reports, outside this repo, before its readings are relied on.

### Plaza Caparra (`lab-plaza-caparra-v2`)

- Recognizes the lab by its printed name, then needs the column headings and a single order date. Without them it refuses.
- Copies test name, value, unit and range, with the page, plus the lab's name. Leaves out the analyzer line.
- Takes the patient's name from the beginning of the line under "Ordered On". It has no label there.
- Shows what else the lab printed (section 22). Section headings, analyzers, methods and the lab's general guides to diabetes ranges and kidney stages are not shown.
- Version 2 added the patient, the notes and the repeated pages. How a test is read did not change.
- Takes the date printed under "Ordered On" and labels it that way. No date labeled as the collection date was found on these reports.
- Uses the lab's bracket graphic as a hidden check: where the asterisk sits must agree with the value and range, or the line is flagged. The graphic itself is not copied, and nothing is said about whether a value is normal.

**Evidence**

| Real reports | Tests read | Wrong | Flagged, not read |
|---|---|---|---|
| 5 reports the rules were adjusted to | 67 | 0 | 0 |
| 6 reports from another date, rules unchanged | 66 | 0 | 2 |

The project owner compared all 133 readings with the PDF pages, and chose to keep the two flagged lines flagged rather than add rules for them. On 1 Jan 2027 the same 11 reports went through the docket command: 133 of 133 exact, the same 2 lines flagged, no model used. With version 2 the result was the same, and the patient was read on all 11.

**Limits**
- One lab, two dates. A layout or wording it has not met is flagged or refused.
- This lab also prints a second heading layout, with "Order Date" and "Collection Date" in place of "Ordered On". The template refuses it.
- Other labs print reports in almost the same frame, and this lab may appear on them as the client. The template goes by the lab's own full name, never by the look of the page.
- Rows with no bracket graphic, or with no numeric range, have no second check.
- It cannot read scans.
- A full stop at the end of a test name cannot be told from the dots that follow it, so it is not copied.
- Any document that prints this lab's name but is not one of its reports, such as a bill, is listed as "Not transcribed" with the reason and does not reach the model.

### Advanced Imaging & Interventional Center (`img-aiic-v1`)

- Recognizes the clinic by its logo. The name is not in the page's text; it is drawn, so the template compares the number of strokes and the place of its 36 letters.
- Copies the impression, findings, reason for the exam ("Clinical indication" or "History") and comparison word for word, and the patient, date, exam, physician and signature as printed.
- Names as left out: technique, diagnosis code and the usual note about the images.
- Never copies the PIN, which opens the images, the record number or the date of birth. If one is printed where it is not expected, the reading is refused.
- Refuses a reading with no impression, with a heading printed twice, or longer than one page.

**Evidence (1 Jan 2027).** Two real readings, one page each, of different exams: every copied section matched the text from a second PDF reader word for word, nothing was flagged and no model was used. The project owner looked over the docket made from them.

**Limits**
- Two readings, and the rules were written while looking at both. A heading it has not met is flagged, not read.
- A reading longer than one page has not been seen, so it is refused.
- If the clinic changes its logo, the template no longer recognizes it, and the reading goes to the model route, which does not transcribe imaging.
- An impression can leave out details that the findings have. Without `--findings`, the docket only points to the original.
- If the page has no signature the docket says so, but it cannot tell whether a reading was later corrected.

## 20. Decisions

**Made by the project owner**
1. The template comes into this repo, in a `templates/` folder, and is used automatically.
2. Each person makes the templates for their own labs, and this project explains how.
3. An unsafe line is flagged and the rest of the report is kept.
4. The date shown is "Ordered On", labeled as such. The analyzer is left out.
5. The docket only flags scans. Decoding them is a separate process, put off until later.
6. An imaging reading shows the impression word for word, with the exam, date, reason, comparison and who signed.
7. The findings are optional and left out by default: with them, the docket is the same as handing over the original report.
8. What was missing, repeated or mixed up in silence is fixed before the checks on the model's answers.
9. The lab's guide to kidney stages is not shown, like its guide to diabetes ranges.
10. One bad or unknown file does not stop the docket. It is listed, and the others are read.
11. A file whose pages cannot all be read is listed as damaged, and none of it is transcribed.
12. The checks on the model's rows are made stricter, starting on invented pages.
13. The patient's name from the model is shown only when the page labels it as the patient's. Hiding a right name is safer than showing the wrong person's.
14. The model is reached without a proxy.
15. The provider is called "Origin". "Source" is only the file.
16. Two files with the same name are told apart by their number, and only when the name is shared.
17. Patient, date and origin are `(not read)` when nobody looked for them, also when the model's first answer was unusable.

**Built this way; the project owner can still change them**
1. A lab with no template goes to the model, as before. The alternative is to say "not read, see the PDF".
2. A known lab that cannot be read does not go to the model.
3. Unread lines are announced in Status and above the results, and quoted under Rejected.
4. Both templates show the patient, which is needed to notice a mix-up.
5. Without `--findings`, a line says that the findings are in the original report.
6. Technique and diagnosis code are named but not copied.
7. The warning about patients compares names only. Birth dates are not read for it.
8. Different files with the same results are both kept, because only a person can say which one counts.
9. The run still stops for a file that is not there, a file listed twice and an endpoint outside the local network, and when nothing could be read or transcribed (section 23).
10. An unfinished docket returns 5 even if it also has scans. The alternative is a code for each mix.
11. A row from the model is rejected if anything else is printed on its line. The alternative is to keep it with a note, which would let a wrong row look nearly right.
12. Lines that only may be tests are announced, so some headings are too. The alternative misses more tests.
13. "Name" or "Nombre" alone is not taken as a label for the patient. The alternative shows more names, and some could be the doctor's.

**Open**
1. The model route: more labs without a template, and other models (section 25). Two labs say little about the rest.
2. Where a person's own templates live. Today a new one has to be added to this package's code; a folder of one's own, outside the repo, may suit other people better.
3. How much of the Plaza Caparra rules can be shared by other labs. The AIIC template shares almost none of them.
4. Readings from AIIC longer than one page, and other kinds of exam, once there are real ones to look at.
5. Two imaging readings in one PDF, or a reading printed to a new PDF, are refused. That is safe, but the original download has to be used.
6. A stricter check on the rows of a lab template, and a place for the flags that a lab prints (section 35).

Comparing with earlier results stays out of scope (section 15) unless the project owner changes it.

## 21. Scans

**What the docket does.** It decides for each file whether it is a scan (section 5, step 4), marks it in the docket, lists it on the screen and returns exit code 4. It does not decode anything.

**Why decoding is separate.** A downloaded PDF holds the characters the lab's computer wrote. A scan is a picture, so something must first guess the characters, and a wrong guess can look as good as a right one. Keeping the guessing in its own process keeps it away from the route that copies.

**Evidence (1 Jan 2027).** The 11 real reports of section 19: none was called a scan, and the 133 readings are still exact. One real six-page scan: flagged, exit 4, nothing read. That scan had no hidden text, so the hidden-text check has been tried on invented pages only.

**Limits**
- A file with real text on some pages and only a picture on others is not listed as a scan. The pages that could not be read are announced instead.
- If a scanning app prints a visible line on every page, a long file can have enough text to pass for one with a text layer.

**For the process that will decode scans, not designed yet**
- The lab's bracket graphic cannot be its main check. On the rows of the 11 real reports that have it, it catches only 25% of the ways to get one digit of a result wrong.
- Its results must be marked as read from a scan, so that they are never taken for copied ones.
- The confidence a recognition tool reports cannot be the only check. In a first trial on the real scan, a tool that was sure of nearly everything still misread letters in a test name and in units.
- An argument to choose between downloads, scans and automatic was considered and left out until there is a decoder: without one it would change nothing.

## 22. Missing, repeated and mixed up

**Why.** On 1 Jan 2027 the real files were run mixed together, merged, damaged and renamed. The templates showed no wrong value, but some things were left out or repeated without a word while the status said "Transcribed". A docket that looks complete and is not can mislead as much as a wrong number.

| What | What the docket does |
|---|---|
| A page not in the lab's layout, such as an imaging reading in the same PDF | Announces it in Status and above the results, and lists it under Rejected |
| A page with no text | The same, on both routes |
| A line among or below a lab's results that is not a test and that the template does not know | Shows it above the results, word for word, with its place |
| The top of a lab page, which has the address and numbers | Looks only for words that give the state of the report, such as "PRELIMINARY" or "CORRECTED", and shows only that word |
| A page that is in a lab report twice | Reads it once and lists the repeat |
| The same file twice | Copies it once |
| The same results in two different files | Keeps both; the second says so |
| More than one patient in a lab file | Does not transcribe it |
| More than one patient among the documents | Warns at the top, with each name and its documents |

**When two names are one person.** Every word of the shorter name must be in the other, an initial can stand for a word, and at least two whole words must be alike. Order, accents, capitals, punctuation and a final (M) or (F) do not count. When that is not enough to be sure, the docket warns.

**Evidence (1 Jan 2027).** The 11 lab reports, 2 imaging readings and the scan together: 133 of 133 readings exact, no false warning about patients or repeats, although the lab and the imaging center write the name differently. Copies of them merged or repeated in six ways that used to lose or repeat something were all announced. Two different patients have been tried on invented pages only.

**Limits**
- Two people with the same name are not noticed.
- One person whose name is printed in very different ways is announced as two.
- On the model route, the patient is shown only when the page labels it (section 25), so a mix-up is not noticed when there is no label. Comments by the lab are not looked for there, nor are repeated pages.

## 23. Files that cannot be read

**Why.** Until v0.8 one file could stop everything: a damaged PDF, a leftover file in a folder, or a document no template recognizes when the model was off. The other reports were fine, and there was no docket.

| What | What the docket does |
|---|---|
| A file that is damaged, password-protected, without pages or not readable | Lists it with the reason and reads the others |
| A damaged file that opens but lost a page, noticed because the PDF readers count a different number of pages | The same. Nothing in it is transcribed |
| A document that needs the model, when there is no model name, the model is not served or the endpoint cannot be reached | The same, also when the model stops answering halfway |
| A template that stops with an error of its own | The same, for the file it was reading |
| A `~$name.pdf` in a folder, which some programs leave beside an open document | Skips it without a word, because it holds a user name and not a document. A real PDF with such a name is read |

Any of the first four makes the docket unfinished: it says so at the top, and the exit code is 5. Once the cause is fixed, the same command with `--force` writes it again.

A document that another run would not read either, such as a known lab in a layout the template refuses, is listed as not transcribed and does not make the docket unfinished.

**What still stops the run, with no docket**
- A file that is not there, which is probably a typing mistake, or a file listed twice.
- No file that can be read, or nothing transcribed because the model is not available.
- An endpoint outside the local network, when a document needs the model. This protects the records.

**Evidence (1 Jan 2027).** A real folder that gave no docket before now gives one: its 6 reports from section 19 were read, 66 of 66 exact, and one from a lab with no template was listed as needing the model. The same happened with no model name and with a stand-in for an endpoint that is down. With all the real files together and a copy cut short, 133 of 133 were exact and both files that could not be read were listed. The `~$` files in that folder were skipped. No real file was called damaged by the page count. No real model was used in these runs.

**Limits**
- A damaged file that still opens can lose tests without a warning, when a page loses some of its lines. In 600 damaged copies of an invented two-page report, 393 were listed as not opened and 60 lost tests and said so. Another 8 said only "Transcribed": 6 had lost tests and 2 showed a damaged test name. No wrong result was shown.
- The PDF libraries can print technical remarks about a damaged file on the screen.
- A script that waits for code 2 or 3 to learn that the model is not available will often get 5 instead.

## 24. What the model mixes up or leaves out

**Why.** Until v0.9 the check asked whether the words of a row were on one printed line, and not what each one was. A limit of the range could pass for the result, and a test the model left out was not noticed.

**What changed.** The rules are in section 7. They apply only to documents no template recognizes; how the templates read did not change.

**Evidence (1 Jan 2027).** A stand-in gave right and wrong answers; no real model was used.

| Pages | Wrong answers | Passed the old check | Pass the new one |
|---|---|---|---|
| Invented | 1,022 | 726 | 0 |
| The 11 real lab reports of section 19 | 1,743 | 1,370 | 2 |

On the real pages:

| Wrong answer | Tried | Old check | New check |
|---|---|---|---|
| A limit of the range as the result | 473 | 461 | 0 |
| Range and result swapped or merged | 372 | 255 | 0 |
| Half the range, or none | 355 | 346 | 0 |
| Unit left out or swapped with the result | 230 | 224 | 2 |
| Part of the name | 88 | 82 | 0 |
| The next test's result | 113 | 2 | 0 |
| A wrong last digit | 112 | 0 | 0 |

| | Invented pages | Real pages |
|---|---|---|
| Correct rows kept | 71 of 77, as before | 128 of 133, 2 fewer than before |
| Tests left out one at a time and noticed | 75 of 77 | 124 of 128 |
| Lines that are not tests, announced when every row was given | 0 | 19 |

Those reports are read by a template and do not need the model. They were used because their answers had been checked by hand.

**Limits**
- A result in words swapped with a unit that is also a word can pass: the 2 above.
- A name printed with a gap inside, or run into its unit, cannot be copied. The row is rejected and announced.
- A lab that prints anything else on every line, such as a code, an earlier result or a second test, would have all its rows rejected. The docket would say so.
- A test left out is not noticed when its result is in words and it is at the edge of the table.
- The check proves that a row is on the page, not that the line is a test result or belongs to the patient.
- The prompts did not change, so they do not tell the model that a row must be complete. In the first trial, 4 rows with the right result were rejected because something was left out (section 25).

## 25. First trials with a real model

On 1 Jan 2027 `qwen3.8-27b-4bit`, on the Mac Studio, read 12 real lab reports of one page each, outside this repo.

**One report from a lab with no template.** It has one test. The row passed the checks of section 24 and nothing was rejected. The project owner compared the whole docket with the PDF, and all of it matches.

**The 11 reports of section 19, with their template set aside.** Their 133 answers had been checked by hand.

| | Count |
|---|---|
| Answers shown, and right | 126 of 133 |
| Answers not shown, and announced | 7 |
| Answers lost without a warning | 0 |
| Rows shown and known to be wrong | 0 |
| Rows shown and not checked: a line the template flags | 1 |
| Rows rejected: the name was not found on the page | 4 |
| Rows rejected: the right result, with a sign or a word left out | 4 |
| Lines that are not tests, announced | 19 |
| Date as the template reads it | 11 of 11 |
| Patient as the template reads it | **1 of 11** |

The model made none of the mistakes with numbers that the stand-in of section 24 made, so this trial says nothing about how well the check stops them.

**The patient.** On 10 of the 11 the model gave another name, printed near the top of the page. The check let it through because it is printed there. The prompt already tells the model not to give the physician's name. These reports print no label beside the patient's name; the template knows where it is. M12 added the rule in section 7.

**With the rule.** The model was asked again for the patient on the 12 reports and was wrong on 10 again.

| The name the model gave | Reports | Shown |
|---|---|---|
| Wrong | 10 | 0 |
| Right, with a label on the page | 1 | 1 |
| Right, with no label on the page | 1 | 0 |

At first the rule hid the labeled name too, because the text of a barcode is in the next column. It was adjusted to that layout, and then tried on the page without asking the model again. With the final rule, every piece of text on the 12 first pages was tried as the patient: only the right name on the labeled report is accepted.

**Limits**
- One model, two labs and 12 pages. Other labs may label the patient in ways the rule does not know; the docket then says `(not read)`.
- The rule was adjusted to the one real page that has a label.
- A wrong name printed beside a word for the patient would be shown.
- The date and the lab's name are checked only for being on the page. They were right in these trials.

## 26. Small faults fixed before the web GUI

**Why.** They were found while a web GUI was being planned. None of them showed a wrong value.

| Before | Now |
|---|---|
| The model client followed any proxy set on the computer, so page text could go through it | It ignores them (section 6) |
| An output folder that does not exist ended in an error after all the reading | It is noticed before any file is read: exit code 2 |
| Two files with the same name from different folders looked the same in Results, Reading, Rejected and the list of fingerprints | The document's number follows a name that is shared (section 10) |
| A scan said "(not printed)" for patient, date and origin, and so did a document for which the model's first answer was unusable twice | They say "(not read)", because nobody looked |
| The column for the provider was called "Source", which could also mean the file | It is called "Origin" |

**Evidence (1 Jan 2027).** Invented files only, with the fake model. No real document was opened.

**Limits**
- To ignore the proxy, the client ignores every network setting it would take from the environment. That includes `SSL_CERT_FILE`, so an `https` endpoint whose certificate is accepted only through that variable is no longer reached. The default endpoint uses `http`.
- An output folder that exists and cannot be written to still ends in an error after the reading.
- When the model copies a date or an origin that is not on the page, it is listed under Rejected and the table says "(not printed)", as before (section 5), although another one may be printed.

## 27. One function for the command and the GUI

**Why.** Until v0.12 the command joined the steps of section 5, printed, wrote the file and chose the exit code in one go. A web GUI needs the same steps without the rest. Two copies of them could come to differ.

`make_docket()` in `run.py` takes the steps of section 5 in the same order. The command keeps its arguments, its messages, its exit codes and the writing of the file, and none of them changed.

**What it takes**

| What | Notes |
|---|---|
| The sources, in order | For each, its path and the name to show, which can be different |
| The time the run started, the visit date, and findings or not | As in the command |
| The endpoint and the model | The address check of section 6 is made on each run that needs the model |
| `progress` | Told which document is waiting, being read, being asked about or done. When asking: which page of how many, or 0 for the question about what kind of document it is |
| `stop` | Asked before each document, before each question to the model and its second try, and once more before the docket is made |
| `lock` | Held while a PDF is open: for its text, and again for the templates. Not held while the model answers or while `progress` and `stop` are called |

**What it returns**
- The docket's text, or the reason why there is none. Never both.
- Every document as it was read, the patients when they differ, the numbers of the scans and of the documents not finished, and why the model did not read all it had to.
- When no file can be opened, or nothing was transcribed because the model is missing, there is no docket, but each document still comes with its status.
- When it was stopped, or a file is not there, or the endpoint is not on the local network, only the reason.

An error raised by `progress`, `stop` or `lock`, such as a full disk, is passed on to the caller.

**Evidence (1 Jan 2027).** Invented files only, with the fake model. The command before and after this change was run in 1,320 combinations of files, answers of the model, addresses and options. The exit code, the screen, the docket and the requests to the model were the same in all of them.

**Limits**
- A question already sent to the model cannot be interrupted, so stopping can take as long as that answer.
- The text of a reason can have a path or an address in it. The command prints it, as before; the GUI must not.

## 28. Codes

**Why.** Until v0.13 a status and a reason were only text, and the program searched that text to decide what to do. A screen in another language, or one that groups documents by what happened to them, cannot depend on English words.

Every status and every reason is in a table in `codes.py`, with a fixed code and its words for the docket. A code never changes its meaning. The docket shows the words, which did not change, and not the codes.

**The statuses**

| Code | Text in the docket | What varies, apart from the text |
|---|---|---|
| `transcribed` | `Transcribed`, and what follows it | `items`, `pages`: what was not read; `notes`: how many by the lab; `document`, `name`: the one with the same results |
| `scan_no_text` | `Not transcribed: no text layer (scanned)` | Nothing |
| `scan_hidden_text` | `Not transcribed: scanned; the text behind the picture cannot be trusted` | Nothing |
| `not_opened` | `Not transcribed: could not be opened ({reason})` | `reason` |
| `needs_model` | `Not transcribed: needs the model, and {reason}` | `reason` |
| `template_error` | `Not transcribed: a template stopped with an error ({kind})` | `kind`: the kind of error, without its text |
| `model_output_invalid` | `Not transcribed: model output invalid` | Nothing |
| `copy_mismatch` | `Not transcribed: the text copied does not match the page` | Nothing |
| `template_refused` | `Not transcribed: {reason}` | `reason` |
| `not_in_v1` | `Not transcribed in v1: not a blood or urine lab result` | Nothing |
| `same_file` | `Not repeated: the same file as document {document} ({name})` | `document`, `name`: the earlier one |

**The reasons.** There are 70, and the table in `codes.py` is their list. They say why a file could not be opened, why there was no model, why a template refused a document, and why each item under Rejected was not read. Words quoted from a page, such as a test name, and numbers of pages are also given apart from the text. Where the docket puts "not read: " before a reason, the code is the reason's.

**Rules**
- The program decides by the code, never by the text.
- A template refuses a document or a line with a reason from the table. A new reason is added there first. What a template says when a document is not from its lab or clinic is never shown, so it has no code.
- The tests fail if a status or a reason has no code.

**Evidence (1 Jan 2027).** Invented files only. The 395 tests of v0.13 were run with the code before and after the change, and everything they made was recorded: 73 dockets, 190 lists of lines not read, 288 refusals and 234 checks of rows. The text was the same in all of them.

**Limits**
- The words under "What" in Rejected, such as `Row` and `Line`, the place of a note by the lab, and the docket's headings are still only text.
- The reasons why there is no docket at all are told apart by the kind of error that the joint function returns (section 27), not by a code of these tables.

## 29. The web GUI: its shell

**Why.** Every docket asks for each value to be compared with the original, and a text file cannot show both side by side. The web GUI will do what the command does, and that. It is built in parts. This section is about what the others stand on. What can be done with it is in section 30.

```
md-visit-docket-gui [--port N] [--endpoint URL] [--model NAME]
```

The port is 8765 unless given. `--endpoint` and `--model` are as in the command, and cannot be changed from a page. An endpoint outside the local network: the GUI does not start.

**Decided by the project owner (1 Jan 2027).** It can be used from other devices at home, with no login and no encryption. It does not check which network the Mac is on. There is no history. Sources and results are deleted on "Finish", after two hours without use, or when the GUI stops or starts.

**Who is answered**
- It listens on IPv4, on every address of the Mac. A request is refused unless it comes from this Mac or from a private address (section 6).
- Its `Host` must be `localhost`, the Mac's `.local` name, or an address that the Mac has at that moment, with the right port. This stops a website from reaching it under a name of its own.
- A request that changes something must say, in `Origin`, that it comes from the GUI's own page.

**Whose run it is**
- Each run has a random key of 256 bits, in a cookie that scripts cannot read and other sites cannot send. The first file sent creates it. The Mac keeps only its SHA-256. Without the key, a run answers the same as one that does not exist.
- This keeps one person from opening another's run by accident or by guessing. It is not a login: anyone on the network can open the GUI, and a person able to intercept the traffic could read it.
- Up to 5 runs are held at once.

**What every answer carries**
- A content policy that allows only the GUI's own files, with no script or style inside a page, `Referrer-Policy: no-referrer` and `X-Content-Type-Options: nosniff`. Nothing is kept by the browser, apart from the fixed files such as the style sheet. The page asks not to be translated.
- With `no-referrer`, browsers send an ordinary form without its origin, and the GUI would refuse it. So every change is asked for with htmx, and the pages have no forms.

**Where a run is, and its deletion**
- Each run is a folder inside `md-visit-docket-gui`, in the system's temporary folder, that only the Mac's user can open. Its data is in one SQLite file there, so deleting the folder deletes everything.
- The outer folder has a fixed name, so another user could have made it first. If it is a link, belongs to someone else, or others can open it, the GUI does not start and touches nothing in it.
- A lock on a file in that folder allows one GUI at a time. The port would not be enough, because two can use different ones.
- Two hours without use are counted from the last thing the user did, or from the end of a reading. What an open page asks by itself does not count. Ten minutes before, the page offers "Keep it".
- Ctrl+C, a request to stop and a closed terminal delete everything. If something cannot be deleted, the GUI says so, with the folder, and never that all was deleted.
- After a crash or a power cut, the next start deletes what was left. Until then it stays on the disk.

**The words.** All of them are in `gui/words/en.json`, by key. A status and a reason get theirs from their code (section 28).

**Evidence (1 Jan 2027).** 87 tests, without real documents. Also by hand, on the Mac itself and in one browser (Chromium): "Finish" and "Keep it" with the keyboard, a run deleted under an open page, the GUI stopped and started again under an open page, and the command answering on the Mac's network address and `.local` name.

**Limits**
- Not tried: another device, Safari, Firefox or a tablet.
- A request that is malformed or too big is refused by the web server before it reaches the application. That answer does not have the headers above; it has nothing about a run.
- Deleting removes the files. It does not overwrite the disk.

## 30. The web GUI: choosing and reading

The screens say "source" for a file, because other formats may be accepted later.

**Choose**
- Sources are dropped or picked, and sent one by one, so one that fails does not take the others with it. Before each one is sent, the GUI is asked whether it can be taken, so that a file of 200 MB is not sent to be refused.
- Accepted for now: names that end in `.pdf`. A damaged file with such a name is taken, and listed as not opened when it is read.
- The list is in the order in which the command sorts a folder. Once the user moves one, files added later go at the end.
- The visit date and the findings of imaging readings are options of the run, as in the command.
- The state of the model is asked for after the page is shown: ready, none named, not served, or not reachable. "Ready" means that the server lists it, not that it has answered.

| What | Limit |
|---|---|
| One file | 50 MB |
| One run | 50 files, 300 MB, 500 pages |

A megabyte is a million bytes, as the Mac shows it. Pages are counted when the reading is asked for, before any text is read. A file that cannot be opened counts as none.

**Working**
- One run is read at a time, by one worker, in the order in which they were asked for. Another one waits, and its screen says so and nothing else about the first.
- The address of the model is checked again before each run. If it is no longer on the local network, nothing is read, not even what has a template.
- The page asks for its state every 2 seconds, until the reading ends. The window can be closed, and the same browser can come back.
- "Cancel" goes back to Choose with the files still there, and nothing that was read is kept. An answer already asked of the model cannot be interrupted, so until it ends, which can take up to 10 minutes, the screen says "Stopping". "Finish" during a reading works the same, and then deletes the run.

**What is stored.** In the run's folder: the copies, called `001`, `002` and so on, and `run.sqlite`, with the options, the names, the order, the progress, the code of each status and the docket's text. A file's name is never used as part of a path. The reason why there is no docket is kept by its kind, because the error's own text can have a path in it.

**When something fails**

| What | The GUI |
|---|---|
| A file does not arrive | Says "Not received", with a button to send it again |
| The browser refuses cookies | Says that it needs one, and why. The page sets a small cookie of its own to know it, with nothing in it about the run |
| The disk is full | Says so. If that cannot be written in the run either, it is kept in memory, so that the run can still be finished, read again, or deleted after two hours |
| Anything unexpected | Says that something failed. Only the kind of error is printed, and the next run is read |

**Also fixed, in the command too:** a file whose name has a raised digit before another digit, such as "²3.pdf", stopped the sorting of a folder with an error.

**Evidence (1 Jan 2027).** 65 more tests, without real documents or a real model. By hand, in one browser (Chromium) and with a slow fake model: dropping and picking files, moving and removing them, reading, cancelling during an answer, leaving and coming back, a file cut off and sent again, a width of 768 pixels, and the dark look. On the real command, a file of 50 MB was taken and one of a few bytes more was refused.

**Limits**
- What is done after the reading is in section 31.
- Not tried: another device, Safari, Firefox, a tablet, or a real model.

## 31. The web GUI: Review, Save and Finish

The page is made from what the joint function returns, which is kept in the run's database, and never from the docket's text.

**Review**, in this order:
1. That it is machine-transcribed and not interpreted, and that every value must be checked against the original.
2. **Needs attention**, only when there is something. Each group has a count and links to its documents:

| Group | Codes of section 28 |
|---|---|
| Not read, and another run may read it, with "Run again" | `not_opened`, `needs_model`, `template_error` |
| More than one patient name, each with its documents | |
| Items that were not read | `transcribed`, with a count |
| From a known lab or clinic, and its template could not read it | `template_refused` |
| Could not be copied | `model_output_invalid`, `copy_mismatch` |
| Scans: use the original | `scan_no_text`, `scan_hidden_text` |
| The same file again | `same_file` |
| The same results as another document | `transcribed`, with the other's number |

3. **Documents**, with the columns of the docket. Its names lead to the results.
4. **Results and readings**, a section for each document that was transcribed, called by its number and name. It says which template or which model read it, what is not complete, and the lab's notes, before the rows. For Laboratorio Clínico Plaza Caparra it also says that the lab's graphic of brackets is not copied.
5. **Rejected**, always open, with its count or "None."

The words "(not printed)", "(none printed)" and "(not read)" look different from what was copied, so that they are not taken for it.

**Save.** "Save docket" downloads the docket as `visit-docket-YYYY-MM-DD.md`, with the visit date, or `visit-docket.md`. The GUI knows that the button was pressed and not that the file is safe, and says no more than that. Saving deletes nothing.

**Finish** asks first when "Save docket" has not been pressed in the run, whatever the run is doing. The button that deletes is not the one that is ready to be pressed. On a long page, "Finish", the warning about the time and the question stay at the bottom of the window.

**Change the sources**, added at the request of the project owner. It goes back to Choose with the files, their order and the options, so that one file that was forgotten does not mean sending them all again. What was read is dropped, and everything is read again. It asks first when there is a docket that was not saved.

**What is stored.** Two tables more in `run.sqlite`: each item that was copied and the docket shows (the heading details of a document, a note, a result row or a section of a reading), and each rejected one. They are deleted with the run, and when the files are read again or changed.

**Evidence (1 Jan 2027).** 56 more tests, without real documents or a real model. 20 protections were switched off one by one, and the tests noticed each one. By hand, in one browser (Chromium), with invented files and a fake model: reading, every part of Review, a table of 52 rows, saving, both questions, the keyboard, 820 pixels of width, the dark look, and 200% zoom.

**Limits**
- Comparing a value with its source is in section 32.
- Not tried: another device, Safari, Firefox, a tablet, a screen reader, or a real model.

## 32. The web GUI: Compare and the marks

**An item** is anything copied that the docket shows: a result row, a note by the lab, a section of a reading, and the details of a document (patient, date and origin and, in a reading, exam, physician and signature) as one item. A document that was not transcribed has that last one too, when something was copied from it.

**Compare** opens from an item in Review.
- It shows what was copied, field by field, and the whole page it came from, as a picture. They are side by side from 1,024 pixels of width, and the page is above the item under that.
- "Previous" and "Next" go through the items of the document. While the next one is on the same page, the page stays where the user left it.
- Three sizes: the width of its frame, 150% and 200%.
- The other pages of the document can be looked at, to find what was not copied. The screen says when a page is not the item's.
- "Back to Review" returns to the same item.
- The line is not highlighted on the page: the reading code does not keep where it was.

**The picture.** The page is drawn on the Mac when it is asked for, and sent as a PNG of 1,500, 2,250 or 3,000 pixels on its longer side. The PDF itself is never sent to the browser. The picture is not written on the disk, and the browser is told not to keep it. It has everything printed on the page: on readings from AIIC that includes a PIN, a record number and a date of birth, which the docket never copies. The project owner accepted this. It is drawn under the lock of the PDF library, which is free while the model answers.

**Marks.** "Is this copied as printed?" is answered in Compare with "Matches the source" or "Does not match", and can be changed or removed. The marks are about the copy, never about the result.
- Review, Compare and Save say how many are checked, for example "12 of 30 checked, 1 does not match". "Checked" is either answer.
- Save names each item that does not match, and says that the docket will still contain it. It can be saved all the same.
- A mark changes nothing else: not the value, not the docket, not the order. It is kept in the run's database and deleted with it.
- "Run again" and "Change the sources" ask first when there are marks, because they are lost. Each reading gives its items new numbers, so a page that was left open cannot mark another one.

**Found on the way: form fields.** A PDF can have fields to type in. The picture of a page shows what was typed in them, because the PDF library is told to draw it. **The reading does not see that text, in the command or in the GUI, and nothing said so.** Lab reports that are printed to a PDF have no such fields. Since v0.19 the docket says so (section 33).

**Evidence (1 Jan 2027).** 37 more tests, without real documents or a real model. 22 changes that break the code were made one by one. The tests noticed 21, and the other one is stopped by a second check. By hand, in one browser (Chromium), with invented files: a report with 52 rows on two pages, all three sizes, marks, both ends of a document, other pages, a page that cannot be drawn, the keyboard, 820 pixels of width, the dark look, and the space left at 200% zoom.

**Limits**
- A person who cannot see the picture cannot do the comparison here.
- Not tried: another device, Safari, Firefox, a tablet, a screen reader, or a real document.

## 33. Form boxes and added notes

**Why.** A PDF can have boxes to type in, to choose from or to tick, and a person can write notes on top of its pages with a viewer, such as Preview on a Mac. Both are kept apart from the page's text, so neither a template nor the model sees them. Until v0.18 a value written there was missing from the docket, and nothing said so.

**What the docket does now.** Each page that has any is listed under Rejected, with a line for each of the two:

| File | Page | What | Reason |
|---|---|---|---|
| 01-labs.pdf | 1 | Form boxes | 2 filled in and not read: use the original |
| 01-labs.pdf | 1 | Added notes | 1 written on top of the page and not read: use the original |

- Each line counts as one item not read. So the Status column and the "Not complete" line above the results say it too, and so do "Needs attention" and "Rejected" in the web GUI.
- It is the same whether a template or the model read the document. It is also listed for a scan, and for a document that was not transcribed. Of a file given twice, only the first one says it.
- **Their words are never shown or sent to the model.** They are not read because the checks compare every value with the text of the page, and they are not there.
- The exit code does not change: as with any other item not read, the docket is finished.

**What counts as a filled box.** Text that is not only spaces, a choice, or a tick. A signature does not count. A box counts also when the file has no form that it belongs to.

**What counts as a note.** Text put on the page, a sticky note, a stamp, a drawing or a mark such as a highlight, when it has words of its own. A highlight or a drawing without words does not count, and neither does a link.

What the PDF hides does not count, in either case.

**Evidence (1 Jan 2027).** 49 tests, all on invented files. 23 changes that break the code were made one at a time, and the tests noticed each one. The dockets of a set of files without boxes or notes were the same, letter by letter, before and after this change. An invented report was also given a text note, a sticky note, a highlight and a typed box by the PDF library of macOS, and tried by hand in the command and in the web GUI.

**Limits**
- A choice that the form brings already made, such as "Select one", counts as filled.
- Compare does not show everything that is announced. It does not show the words of a sticky note or of a remark on a highlight, or a box that belongs to no form. The original has to be opened in a PDF viewer.
- Something drawn by hand on top of a page, without words, is not announced.
- The trial of the templates on one document (section 19) does not say any of this.

## 34. The web GUI, by hand

**Why.** The tests ask the GUI for its pages, but do not open a browser. So the pages were used in real ones, with invented files only.

**What was tried (1 Jan 2027)**

| Where | What |
|---|---|
| Chrome 159 on the Mac, run by a script | The whole path, from the files to "Finish", at 1,280, 820 and 640 pixels of width (the last is what is left at 200% zoom), in the light or the dark look. Choose, Review, Compare and Save with the keyboard alone: the focus is always visible and never behind the bar at the bottom. |
| WebKit 27.3.1 on the Mac, the engine of Safari, run by a script | The same path and sizes. Real clicks of the mouse in Compare. |
| A tablet on the home network, with Chrome, by the project owner | The path of the checklist, from the files to "Finish", with three invented files. |
| A Windows 11 computer on the home network, with Edge, by the project owner | The same path and files, picked from a shared folder of the network. All worked, and Edge gave no warning when the docket was saved. |

On each screen the script also measured the contrast, the size of the text and of what is pressed, the names of the buttons, and whether the page is wider than the window.

**What was found, and fixed**
- **Compare jumped in Safari.** Safari does not put the focus on a button that is clicked. The GUI took that for a button that was gone, moved the focus to the heading, and the page scrolled up. Now the button keeps the focus and the page stays where it was.
- **Review was wider than a tablet.** The names that only a screen reader says, in the results, went out of the table's frame. They now stay in it.
- The borders of the fields in Choose were too faint (1.47 to 1, and 3 to 1 is needed), and the checkbox was under 24 pixels.
- **Only one address was printed.** A Mac can be on two networks, by cable and by Wi-Fi, and a tablet may reach only one of them. The GUI now prints each one, the main one first. What it answers to has not changed.

**Evidence.** 8 tests more, for the addresses. The other faults were fixed and measured again in both engines; no test of the suite would notice them if they came back.

**Limits**
- Not tried: the Safari application itself, Firefox, VoiceOver, two devices at once, the question of macOS about incoming connections (the firewall of this Mac is off), or a real document.
- In Safari, Tab goes past the buttons unless Option is held, or its setting for it is on.

## 35. The guide to templates

**Why.** Each person needs templates for their own labs and clinics, and the project owner decided that this project explains how to make them. Two very different ones showed what every template needs and what belongs to one provider.

`docs/how-to-make-a-template.md` begins with a summary and the reasons, and then has eight steps: look at the page, decide what is copied, count the tests by hand, invent pages, write the template, connect it, check it against the real reports, and look after it. It ends with what does not fit yet, a checklist and an example.

**The example** is the template of an invented lab with four columns, in `docs/example/`. The docket does not use it. Its tests connect it with the lines that the guide gives, so that the guide and the code cannot come to differ in that without a test failing.

**What the docket does not notice.** Section 7 checks that each field is part of the line the template gives. It does not check where on the line, or that nothing is left over, as it does for the model (section 24). Templates of the invented lab were made wrong on purpose:

| Mistake in a lab template | The docket |
|---|---|
| A value that is not on its line | Rejects the row |
| A patient's name that is not on the page | Does not show it: `(not read)` |
| A value cut short, such as 8 for 88 | Shows it, as `Transcribed` |
| The value and the range changed places | Shows them, as `Transcribed` |
| A test kept only in `other` | Says nothing |
| A date that is not on the page | Shows it |

So the comparison of each reading with its page, by a person, is part of making a template. It was done for the two templates of section 19, and this does not change their evidence.

**Evidence (1 Jan 2027).** 23 tests, on invented pages only. 18 changes that break the example were made one at a time, and the tests noticed each one. The guide was also followed in a separate copy of the project: the example was added as one of the docket's templates, with its reason in both files, and all the tests passed.

**Limits**
- Nobody else has followed the guide yet, and it was not tried with a real lab or clinic.
- It asks for some Python.
- **A lab that prints flags, such as H or L, cannot have a template yet.** A `Report` has no place for them, and the docket would say `(none printed)`.
- The docket adds "(from its logo)" to the name of every imaging center, and Compare in the web GUI always shows page 1 of a reading. Both are right only for AIIC.
- A personal template has to be kept in a personal copy of the project (section 20, open 2).
