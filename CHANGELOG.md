# Changelog

Newest entry at the top. Append-only: add entries, never rewrite or remove one.

## A guide to making a template

- `docs/how-to-make-a-template.md` explains how to make a template for another lab or clinic, in eight steps, with the template of an invented lab as the example.
- Nothing in the program changed, and the docket does not use the example.
- Found while writing it, and not fixed yet: the docket does not notice when a lab template cuts a value short, changes the value and the range, loses a test or gives a wrong date. The guide says so, and asks for every reading to be compared with its page.
- Also found: a lab that prints flags such as H or L cannot have a template yet, because there is no place for them.
- 739 tests, all on invented files.
- Spec v0.22 describes this, in section 35.

## The web GUI, tried on a Windows computer

- The whole path, from the files to "Finish", worked on a Windows 11 computer with Edge, on the home network, with invented files. Edge gave no warning when the docket was saved.
- Nothing in the program changed. Not tried yet: the Safari application, Firefox, VoiceOver, two devices at once or a real document.
- Spec v0.21 describes this, in section 34.

## The web GUI, tried in browsers and on a tablet

- In Safari's engine, each click in Compare moved the page up. It now stays where it was.
- Review was wider than the screen of a tablet. It no longer is.
- The borders of the fields are easier to see, and the checkbox is bigger.
- The GUI prints each address that the Mac has at home, by cable and by Wi-Fi, because a tablet may reach only one of them.
- A test that failed now and then by chance was corrected.
- 716 tests, all on invented files. Tried by hand on a tablet with Chrome. Not tried yet: a second computer, the Safari application, Firefox, VoiceOver or a real document.
- Spec v0.20 describes this, in section 34.

## The docket says when form boxes or added notes were not read

- A PDF can have boxes to type in, choose from or tick, and notes that a person wrote on top with a viewer. Neither is read. The docket now says so, in the command and in the web GUI: in the Status column, above the results, and under Rejected with the page and how many.
- Their words are not shown, and are not sent to the model.
- Dockets of PDFs without them do not change.
- 708 tests, all on invented files.
- Spec v0.19 describes this, in section 33.

## The web GUI puts each value beside its source

- "Compare" shows an item and the whole page it was copied from, side by side, in three sizes. "Previous" and "Next" go through the document.
- Each item can be marked "Matches the source" or "Does not match". The marks never enter the docket, and are deleted with the run.
- Before saving, the GUI says how many were checked and names the ones that do not match.
- "Run again" and "Change the sources" ask first when marks would be lost.
- Found, and not fixed yet: text typed in the form fields of a PDF is not read, in the command or in the GUI, and nothing says so.
- 659 tests, all on invented files. Not tried yet: another device, Safari, Firefox, a tablet or a real document.
- Spec v0.18 describes this, in section 32.

## The web GUI shows and saves the results

It can now do the whole job, from the files to the docket. Comparing each value with its source, side by side, is still to come.

- "Review" shows what needs attention first, then the documents, the results and readings, and what was rejected.
- "Save docket" downloads the same docket as the command writes, byte for byte.
- "Finish" asks first when the docket was not saved.
- "Change the sources" goes back to the files without sending them again.
- 622 tests, all on invented files. Not tried yet: another device, Safari, Firefox, a tablet or a real model.
- Spec v0.17 describes this, in section 31.

## The web GUI takes files and reads them

It cannot show or save the results yet: the command is still the way to get a docket.

- Files are dropped or picked, put in order, and removed. A file that is too big, one too many or in another format is refused, with its name and the limit.
- Up to 50 MB for each file, and 50 files, 300 MB and 500 pages for each run.
- The page shows how far each document is. It can be closed, and the same browser can come back to it.
- "Cancel" stops the reading and keeps the files. One run is read at a time, and another one waits.
- In the command too: a folder with a file name such as "²3.pdf" no longer ends in an error.
- 566 tests, all on invented files. Not tried yet: another device, Safari, Firefox, a tablet or a real model.
- Spec v0.16 describes this, in section 30.

## The web GUI's shell

A new command, `md-visit-docket-gui`. It cannot read documents yet: it starts, answers on this Mac and the local network, and shows one almost empty page. Nothing changes in `md-visit-docket`.

- It refuses requests from outside the local network, under a name that is not its own, or sent by another website.
- Each run has a private folder and a random key that only the browser that started it holds.
- Everything is deleted on "Finish", after two hours without use, and when the GUI stops or starts. Only one runs at a time.
- All the words of the interface are in one file, `gui/words/en.json`.
- Flask and waitress are an optional part of the install, `gui`. The command gains no dependencies. htmx and Pico are copied into the package, and nothing is loaded from the internet.
- 501 tests, all on invented files. Not tried yet: another device, Safari, Firefox or a tablet.
- Spec v0.15 describes this, in section 29.

## A code for each status and each reason

Nothing changes for whoever uses the command: the docket's text is the same.

- Each of the eleven statuses and the 68 reasons has a fixed code. All of them are in the tables of the new `codes.py`, with their words.
- What varies comes apart from the text: counts, pages, the number of another document, and words quoted from a page.
- The program decides by the code. Before, it searched the text.
- A new template must give its reasons from that table. The tests fail if a status or a reason has no code.
- 414 tests, all on invented files. Everything that the earlier tests make was recorded before and after the change, and the text was the same.
- Spec v0.14 describes this, in section 28.

## One function for the command and the web GUI

Nothing changes for whoever uses the command: its docket, messages and exit codes are the same.

- The steps of a run are joined in `make_docket()`, in the new `run.py`. It prints nothing and writes nothing. The command keeps the arguments, the messages, the exit codes and the writing of the file.
- It reports progress by document and by page, can be asked to stop, and holds a lock only while a PDF is open.
- It returns every document as it was read, with the docket's text or the reason why there is none.
- The name to show can be different from the file's own.
- 395 tests, all on invented files. Also, the command before and after the change gave the same exit code, screen, docket and requests in 1,320 combinations of invented files, model answers and options.
- Spec v0.13 describes this, in section 27.

## Small faults fixed before the web GUI

- The model is reached directly. A proxy set on the computer is ignored; before, page text could go through it. Other network settings taken from the environment, such as `SSL_CERT_FILE`, are ignored too.
- An output folder that does not exist is noticed before any file is read, with exit code 2. Before, the command failed after all the reading.
- When two files have the same name, the document's number follows it in the headings, under Rejected and in the list of fingerprints, for example "labs.pdf (document 2)". Dockets without equal names have no numbers added.
- A scan says "(not read)" for patient, date and origin, and so does a document for which the model's first answer was unusable twice. Before, they said "(not printed)", and nobody had looked.
- The column "Source (as printed)" is now "Origin (as printed)", and so is its label under Rejected. Dockets already saved keep the old name.
- 368 tests, all on invented files.
- Spec v0.12 describes this, in section 26.

## The model's patient name needs a label

Only for documents no template recognizes. How the templates read has not changed.

- The patient's name is shown only when it is printed right after a word such as "Patient" or "Paciente", or right under one used as a column title. Otherwise the docket says "(not read)", and the name is listed under Rejected with the reason.
- A name that is not shown is not used for the warning about more than one patient.
- Why: the stricter checks were tried with a real model (`qwen3.8-27b-4bit`) on real reports outside this repo. On 11 lab reports, with their template set aside, 126 of 133 answers were shown and right, none was known to be wrong, and the other 7 were announced. One more row, on a line the template flags, was shown and not checked. But on 10 of the 11 the model gave another name from the page as the patient, and the check let it through because it was printed there. On one report from a lab with no template, the whole docket matched the PDF, checked by hand.
- A name that is right but has no such word beside it, or is followed by other words, is not shown either.
- With this rule the model was asked again for the patient on the same 12 reports: it gave a wrong name on 10 again, and none is shown. Of the 2 right ones, the one on the report with no template is shown, after the rule was adjusted to that layout, and the other is not, because that lab prints no label beside the name. On the first pages of the 12, no other text would be accepted as the patient.
- 357 tests, all on invented files.
- Spec v0.11 describes this, in section 25.

## The check on the model's rows asks what each item is

Only for documents no template recognizes. How the templates read has not changed.

- A row is kept only if its name, value, unit, range and flag account for everything printed on the line, each in its own place, with the name first and the value before the range. Before, it was enough for the words to be somewhere on the line, so a range limit could pass for the result.
- The same line is copied once. A row given twice is rejected.
- A line that looks like a test and that the model did not copy is listed under Rejected. So is any line with columns between two copied ones.
- Rows that were rejected and lines left out are announced in Status and above the results, like those of a template. When none could be kept, the section says "No test results could be read." and not "No test results found."
- The check is stricter than before: a line with anything else printed on it, such as a code or a second test, is rejected and announced.
- On invented pages, 1,022 wrong answers of 14 kinds: 726 passed the old check and none passes the new one. Of 77 correct answers, the same 71 pass; the other 6 have names printed in a way that runs into the unit. Of 77 tests left out one at a time, 75 were noticed; the other 2 have results in words and were at the edge of the table.
- 325 tests, all on invented files. Also tried with stand-in answers on the pages of 11 real lab reports outside this repo: of 1,743 wrong answers, 1,370 passed the old check and 2 pass the new one, both a result in words swapped with its unit. Of 133 correct answers 128 pass, 2 fewer than before, because their names are printed with a gap inside. Of those 128 left out one at a time, 124 were noticed. With every answer given, 19 lines that are not tests, such as headings, were announced too. Not tried with the real model.
- Spec v0.10 describes this, in section 24.

## One bad or unknown file no longer stops the docket

- A file that is damaged, password-protected, empty or not readable is listed with the reason, and the others are read. Before, no docket was written.
- A damaged file that opens but lost a page is listed too, because the PDF readers count a different number of pages. Before, the page was lost and the status was just "Transcribed". A damaged page that loses only some lines can still go unnoticed.
- A document no template recognizes is listed as needing the model when there is no model name, the model is not served, or the endpoint cannot be reached, also halfway through. Before, no docket was written.
- New exit code 5: the docket was written and is not finished. The docket says so at the top, and the screen lists each file. It comes before code 4; scans are still listed.
- The run still stops, with no docket, when a file is not there or is listed twice, when no file can be read, when the endpoint is not on the local network, and when a missing model leaves nothing transcribed.
- A fault in a template costs only the file it was reading.
- `~$` files that some programs leave in a folder are skipped, unless they are real PDFs.
- Fixed a test that failed by chance, in about 1 run of 20: it looked for "104" in the whole docket, and a file's fingerprint can contain it. The docket was right.
- Spec v0.9 describes this, in section 23.
- 295 tests, all on invented files. Run on real files outside this repo: a folder that gave no docket before now gives one. With 11 lab reports, 2 imaging readings, a scan, a report from a lab with no template and a damaged copy together, all 133 readings of the lab reports are exact and the files that were not read are listed.

## Nothing missing, repeated or mixed up in silence

Found by running the real files mixed together, merged and damaged. No wrong value was shown, but some things were left out or repeated without a word.

- A page that is not in the lab's layout, such as an X-ray reading in the same PDF, is announced and listed under Rejected. Before, the status was just "Transcribed".
- A page with no text in a document read by the model is announced too. So is a page whose answer could not be used; before, it was only listed under Rejected.
- What a lab prints among or below its results and is not a test, such as a comment about the sample, is shown above them word for word. Section headings, analyzers, methods and the lab's general guides (diabetes ranges, kidney stages) are left out. From the top of the page only words such as "PRELIMINARY" and "CORRECTED" are shown.
- The lab template reads the patient's name, and refuses a file with two patients. Its id is now `lab-plaza-caparra-v2`; how tests are read has not changed.
- More than one patient name among the documents is announced at the top of the docket and on the screen, where no name is shown.
- The same file given twice is copied once, and not sent to the model again. The same results in two different files are kept, and the second says so. A page that is there twice is read once.
- Spec v0.8 records this (section 22), and what the same tests showed about the model route (section 18).
- 281 tests, all on invented pages. On the 11 real reports checked by hand, outside this repo: 133 readings exact, the same 2 lines flagged, the patient read on all 11, no false warning. Merged and repeated copies of them were announced.

## Imaging readings — the AIIC template

- New template `img_aiic.py` for the readings of Advanced Imaging & Interventional Center. It reads the impression, findings, reason for the exam and comparison word for word, and the exam, date, patient, physician and signature as printed. No model is used.
- The clinic's name is only drawn in the logo, not written in the text, so the template knows the clinic by the shapes of those letters.
- The docket has a new kind of section, "Reading", with the impression. The findings are reprinted only with the new `--findings` option; without it, the docket says they are in the original report. Each text copied must be in the page's own text, or nothing is shown.
- The PIN that opens the images, the record number and the date of birth are never copied. If one is printed where it is not expected, the reading is not transcribed.
- Announced, not copied: an unknown heading, text after the signature, and a note longer than the usual one. A missing signature is announced too. Technique, diagnosis code and the usual note are listed as printed but not copied.
- Not transcribed: a reading with no impression, with a heading printed twice, or longer than one page.
- Spec v0.7 records this (sections 8, 10 and 19).
- 243 tests, all on invented pages. Run on two real one-page readings, outside this repo: every copied section matched a second PDF reader word for word.

## Scans are flagged for a separate step

- New exit code 4: the docket was written, and at least one file is a scan. Before, this was 0.
- Each scan is listed on the screen as `Scan: ` and its full path, one per line. Decoding scans is left to a separate process, not built yet.
- A page-sized picture with hidden text behind it is treated as a scan, and the file is not read: that text is a scanner's guess. Text on top of a background picture, or under a see-through watermark, is still read.
- `pypdfium2`, already installed with `pdfplumber`, is now used directly and pinned.
- Spec v0.6 records this (section 21).
- 206 tests. On 11 real reports checked by hand, outside this repo: 133 readings exact, none called a scan. One real scan: flagged.

## Lab templates — Plaza Caparra, used automatically

- New `templates/` folder: one file per lab, fixed rules, no model. The first is `lab_plaza_caparra.py`, built and tested outside this repo; its reading rules are unchanged. `common.py` has the shared helpers.
- The docket tries the templates on every PDF with text. Only a document that no template recognizes goes to the model, so the model name and the endpoint are checked only when one does.
- A report from a lab with a template that cannot be read is "Not transcribed", with the reason; it is not passed to the model.
- Lines a template cannot read are announced in the Status column and above the results, and listed under Rejected.
- In the docket, a template's report shows the patient as "(not read)", the date with its printed label, and a range of two columns joined with a dash. The footer names the templates used.
- Each field of a template's row must be on the printed line it came from, or the row goes to Rejected.
- Spec v0.5 records this: the pipeline, the docket format, the rules every template must follow (section 19) and the decisions made and still open (section 20).
- 191 tests, all on invented pages.
- Run through the docket on the 11 real reports the project owner had checked by hand, outside this repo: all 133 readings exact, the same 2 lines flagged, no model used.

## Docs — specs folder and spec v0.4

- The specs moved from the top folder into `specs/`; v0.1 to v0.3 are unchanged.
- Spec v0.4 compares v0.3 with what is built: section 18 has the status and three gaps, section 19 the lab template built outside this repo, section 20 the open decisions. It corrects v0.3's count of 69 printed rows to 67 tests.
- No code changes. 119 tests.

## M5 — first real lab pages (written by the reviewer)

- First run on real lab pages (5 Nov 2026): every row was rejected, with all four models tried. The lab joins test name, unit and value with dot leaders (`WHITE BLOOD COUNT......X10-3/C.MM..`), so a name or unit followed by dots was never a whole word. The models were not at fault.
- `verify.normalize`: a run of two or more full stops is treated as spacing, on both sides. A single full stop is never touched, so `5.8` still does not match `5,8` or `58`.
- `prompts.py`: `lab-page-v2` says a bar or bracket graphic such as `[ * ]` is not a flag, and to copy test names without the dots. `classify-v2` says the patient is the person tested, never the ordering physician and never an address (two models had put the physician's name in the Patient column; the word-for-word check cannot catch that, because the name is printed on the page).
- A row where the lab printed the name run straight into the unit, with no space or dot between them, still fails the check and goes to Rejected. That is intended.
- Spec v0.3 records these changes. 119 tests.

## M3 and M4 — lab extraction, README, live test (written by the reviewer)

- Written and committed by the reviewer at José's word ("I need the code so you finish it"), after two builder sessions that did not finish cleanly. Tested on the reviewer's copy before it was placed here.
- `extractors/lab.py`: one model call per page with that page's text only (prompt lab-page-v1); an empty page is not sent. Every row the model returns is checked against its own page; a page whose reply fails twice is listed under Rejected and the other pages are kept.
- `verify.check_row`: the test name and the value must appear as whole words on the same printed line, and so must any unit, reference range or flag the model gives ("1" is not found in "104"). Otherwise the row goes to Rejected with the reason.
- The docket gets a "Results — file" section for each transcribed document: test, value, unit, reference range, lab flag, page, as printed; "(not printed)" and "(none printed)" spelled out; "No test results found." when nothing passed.
- `prompts.compact`: the page text sent to the model has trailing spaces cut and long blank runs shortened; words and column spacing are untouched, and the check always uses the page text itself.
- README completed. `tests/test_live.py` runs against the real endpoint only with `-m live`.
- 113 tests (and 1 live test, skipped by default).

## M2b — how this commit was made

- The builder's first M2b commit (9dee18a) had damaged files: all ten M2b code files lost quote characters from their docstrings, and the tests could not load. The builder then lost its context, reset the branch to M2a and began the step again.
- This commit was made by the reviewer, at José's word, from the reviewer's tested copy: the ten files are byte for byte the prototype, 91 tests pass. The M2b entry below is the builder's, unchanged.

## M2b — classification in the command

- `classify.py`: each document with a text layer gets one classification call with the text of page 1 only. The copied fields (patient name, service date, source) are kept only if found word for word on page 1; otherwise they show "(not printed)" and are listed under Rejected. Two bad replies mark the document "Not transcribed: model output invalid".
- `extractors/`: the registry, with `StubExtractor` for "other" and "unknown" ("Not transcribed in v1: not a blood or urine lab result") and a placeholder `LabExtractor` that M3 replaces ("Not transcribed: lab extraction not built yet (M2)").
- The docket's Rejected section is a table when anything was rejected. The footer names the model the server reports and the prompts sent.
- The command: `--model` or `PEPA_DOCKET_MODEL` is required (exit 2); `--endpoint`, else `PEPA_DOCKET_ENDPOINT`, else the default. The endpoint guard runs before any connection (exit 2 when not local). The model is checked on `/models` before the first document (exit 2 when not served). Endpoint unreachable: exit 3 and no docket written. Only scanned documents: no model traffic at all.
- 91 tests.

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
