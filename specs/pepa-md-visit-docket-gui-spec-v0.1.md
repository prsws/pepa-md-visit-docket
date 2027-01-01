# pepa-md-visit-docket — Web GUI Spec v0.1

**Date:** 1 Jan 2027
**Status:** Read by the project owner. No GUI code exists.
**Builds on:** `pepa-md-visit-docket-spec-v0.11.md`, called "the docket spec" here. It says how documents are read, checked and written. This file does not repeat it; where the two disagree, section 15 says which one changes.
**Runs on:** the user's Mac, where the command runs today. The model stays on the Mac Studio.

---

## 1. Purpose

Let the user do in a browser what the command does, plus the one thing the command cannot: compare each copied value with its source, side by side. Every docket asks for that check.

A **source** is a file the user gives to the GUI. Its **origin** is the provider it came from, such as a lab or an imaging center. The first version accepts PDFs only, because the reading code does. Other formats, such as FHIR R4, may come later, so the screens say "source" and this spec says "PDF" only where it means a PDF.

The GUI:
1. takes sources from any computer or tablet at home;
2. shows what is being read, document by document;
3. shows what needs attention before it shows results;
4. puts each value beside its source and lets the user mark it;
5. saves the same Markdown docket as the command.

## 2. Ground rules

The ten ground rules of the docket spec apply to the GUI. On a screen they mean:

1. **Nothing judges a value.** No color, arrow, icon, order or wording says that a result is good, bad, high or low. Color may show the state of the *reading* (done, not read, marked as not matching), and always with words beside it.
2. **Nothing is left out in silence.** What was not read is shown before the results, with a count.
3. **Values cannot be edited.**
4. **Health data stays in the house.** The GUI answers only on the local network, loads nothing from the internet, and sends nothing to it.
5. **The originals are never touched.** The GUI works on uploaded copies and deletes them.
6. **What is copied is shown as printed.** It is never translated. `(not printed)`, `(none printed)` and `(not read)` mean different things and appear as they are.

## 3. Decisions by the project owner (1 Jan 2027)

| # | Decision |
|---|---|
| 1 | The GUI can be used from other devices at home, with no login and no encryption |
| 2 | One person uses it. Each run is visible only in the browser that started it |
| 3 | It starts empty each time. There is no history of dockets |
| 4 | Sources and results are deleted on "Finish", after two hours without use, or when the GUI stops or starts |
| 5 | Each value can be marked "Matches the source" or "Does not match". The marks stay on the screen and never enter the docket |
| 6 | Compare shows the whole page of the source on any device, private details included |
| 7 | English first, with all the interface's words in one place, for Spanish and other languages later |
| 8 | This spec is its own file |
| 9 | A simple stack: Python and JavaScript, htmx 4, Pico CSS and SQLite |
| 10 | The GUI does not check which network the Mac is on. Using it on a public one is the user's own responsibility |
| 11 | No proxy. The tool talks to the model directly and ignores any proxy set on the Mac |
| 12 | One file can have up to 50 MB, and one run up to 50 files, 300 MB and 500 pages |
| 13 | Compare does not highlight the line on the page in the first version. To be looked at again after real use |
| 14 | The screens say "source", not "PDF", because other formats may be accepted later |
| 15 | "Source" is only the file. The lab, imaging center or other provider it came from is its "Origin", on the screen and in the docket, where the column "Source (as printed)" becomes "Origin (as printed)" |

**What decision 1 means.** Anyone on the home network, guests included, can open the GUI while it is running and start a run of their own. They cannot open the user's run (section 9). Sources, results and the key that opens a run cross the home network unencrypted, so a person able to intercept its traffic could read them.

## 4. Technology

| Part | Choice | Why |
|---|---|---|
| Language | Python 3.11 or later, in this same package | It calls the reading code directly |
| Web server | Flask 3.1 with waitress 3.0 | Small, and not asynchronous, like the reading code. waitress writes no log of addresses visited |
| Pages | Jinja2 templates, which come with Flask | Escapes printed text by default |
| Interaction | htmx 4.0.2 | The server sends pieces of HTML; no separate front-end program |
| Own JavaScript | One small file | Only what htmx does not do: dropping files, and the notices of sections 6 and 10 |
| Look | Pico CSS 2.1.1 | Readable defaults, light and dark, for keyboard and touch |
| Working data | SQLite, from Python's standard library | One small file per run, deleted with it (section 10) |

- Flask and waitress are an optional part of the install, named `gui`. The command gains no dependencies.
- htmx and Pico are copied into the package, minified, with their licenses and with their SHA-256 recorded and tested. Nothing is fetched from a CDN. There is no Node and no build step.
- Versions are pinned exactly, as in the rest of the project.

### Feasibility

The stack is feasible. It was tried on 1 Jan 2027 with a throwaway program outside the repo, invented PDFs, one browser (Chromium) and this Mac's own address only:

| Tried | Result |
|---|---|
| htmx 4.0.2 and Pico under the content policy of section 9 | Work, with no violations and with `eval` blocked |
| Dropping two files, progress that refreshes by itself and then stops, a mark | Work |
| A PDF page drawn as a picture from an uploaded copy | Works |
| A file name with HTML in it | Shown as plain text |
| A request from another website, or under another host name | Refused |
| A page picture without the run's key | Refused |
| One SQLite file per run, written by the reader and read by the page | Works |

Not tried: another device, Safari, Firefox, a tablet, or a real model.

Three points to know:
- **htmx 4 is new.** Version 4.0.0 came out on 28 Aug 2026, and npm still labels 2.0.11 as "latest" and 4.0.2 as "next". Pinning and a copy in the package limit that risk. It also suits this GUI better than version 2 in one way: when a page changes the web address, version 2 keeps a copy of the page in the browser's storage by default. Version 4 does so only with an extension, which is not used.
- **SQLite is not a history.** With decision 3, it only holds the run in progress. It is deleted with the run.
- **htmx features that need `eval` are not used:** `hx-on`, filters in square brackets and `js:` values. The content policy blocks them.

## 5. Shape

```
browser on a home device
   |  http, local network only
   v
md-visit-docket-gui (Flask + waitress)
   |-- pages ------ read and write the run's SQLite file
   |-- one worker - takes runs from a queue, one at a time
   v
the joint function (section 14, step 2)  <--- also used by md-visit-docket
   v
the reading code, unchanged --> templates, or the model on the Mac Studio
```

- **One run is read at a time.** `pypdfium2` is not safe in several threads at once, and the model has been tried with one question at a time. A second run waits and its screen says so, without saying anything about the first.
- **A lock around the PDF library.** The worker holds it while it opens or reads a PDF, and Compare holds it while it draws a page. It is not held while the model answers, so Compare never waits for the model.
- **The page is built from the structured result**, never from the docket's Markdown.
- **Progress** is a piece of the page that asks for itself again every 2 seconds and stops when the run ends.

### Starting it

```
md-visit-docket-gui [--port N] [--endpoint URL] [--model NAME]
```

- It listens on this Mac and on the local network the Mac is connected to, whichever that is. The README says in one line that on a public network anyone there can open it.
- `--port`: 8765 unless given.
- `--endpoint` and `--model` work as in the command, with the same environment variables. They can be set only here, never from a page.
- An endpoint outside the local network: the GUI does not start. The check is repeated before each run.
- On starting, it prints the address to open, and deletes what an earlier run left (section 10).
- Ctrl+C stops it and deletes everything it holds.

## 6. Screens

One address, four steps shown at the top: Choose, Working, Review and Save. Compare opens inside Review. "Finish" is always in reach once there is a file.

### Choose

- Drop sources, or pick them with a button. A line says which formats are accepted: for now, PDF. Each is sent by itself, so one that fails does not take the others with it. htmx gives up on a request after 60 seconds unless told otherwise; uploads need longer.
- The list shows number, name and size, sorted by name as the command sorts a folder. Buttons move a file up or down, or remove it. Once the user has moved one, files added later go at the end. The order is the order of the docket.
- Visit date, optional. "Include the findings of imaging readings", off.
- The model's state: ready, with its name; no name was given; not served; or not reachable. Each says what it means: documents with a template can still be read. It is asked for after the page is shown, so that it does not hold it up. "Ready" means that the server lists the model, not that it has answered.
- "Read the documents" starts the run.

### Working

- One line per document: waiting, reading, asking the model (page 2 of 5), or done with its status.
- "This window can be closed. The run goes on, and this browser can come back to it."
- **Cancel** stops before the next document or the next question to the model. An answer already asked for cannot be interrupted, so the screen says "Stopping" until it ends, which can take up to 10 minutes. Then the user is back at Choose with the files still there. Nothing read in a cancelled run is shown.

### Review

In this order:

1. The docket's two lines: machine-transcribed and not interpreted; check every value against the original.
2. **Needs attention**, each with a count and a link to its place. Shown only when there is something:
   - documents not finished, with the reason and "Run again";
   - more than one patient name, each with its documents;
   - documents with items not read;
   - documents from a known lab or clinic that its template refused, and any with another fault;
   - scans: "use the original";
   - repeated files and repeated results.
3. **Documents**, with the columns of the docket.
4. **Results and readings**, one section per document:
   - Each section starts with the document's *number* and name, so that two files with the same name are told apart.
   - It says "Read by the template …" or "Read by the model …: check each value against the original".
   - What is incomplete, and the lab's own notes, come above the rows, as in the docket.
   - Each item has a "Compare" button and its mark (section 7).
5. **Rejected**, open, with its count in the heading, or "None."

For Plaza Caparra, a line beside the table says that the lab's bracket graphic is not copied, so "(none printed)" under the flag does not mean that the lab marked nothing.

"Run again" reads the same files from the start. It asks first if there are marks, because they are lost.

### Compare

- Opens from an item. On a wide window the page is beside the item; on a narrow one, above it.
- Shows what was copied, field by field, and the **whole page** as a picture, with its number and the document's number and name.
- "Previous" and "Next" move through the items of the document. The page stays in place when the next item is on the same one.
- Three sizes: fit, 150% and 200%.
- "Other pages of this document" lets the user look for what was not copied.
- The line is not highlighted on the page in this version: the reading code does not keep where it was.

### Save

- Says how many items were checked, for example "12 of 30 checked".
- If any item is marked "Does not match", it names each one and says that **the docket will still contain it**.
- "Save docket" downloads the file to the device in use, as `visit-docket-YYYY-MM-DD.md` with the visit date, or `visit-docket.md`. What happens when a file with that name exists is up to the browser.
- Saving deletes nothing.

### Finish

Deletes the run and goes back to an empty Choose. It asks first when "Save docket" has not been pressed in this run. The GUI can know that the button was pressed, not that the file is safe, and the wording says no more than that.

## 7. Marks

- An item is anything copied that the docket shows: a result row, a note by the lab, a section of an imaging reading, and the heading details of a document (patient, date, origin and, in a reading, exam, physician and signature) as one item.
- Each has one of three states: not checked, **Matches the source** or **Does not match**. A mark can be changed or removed.
- "Checked" in a count means either mark. Items that do not match are also counted apart: "12 of 30 checked, 1 does not match".
- The marks are about the copy, never about the result. Next to them: "Is this copied as printed?"
- A mark changes nothing else: not the value, not the docket, not the order.
- Marks are deleted with the run.

## 8. States

### One code for each status

The reading code returns a fixed code beside the docket's text. The GUI decides by the code and never searches the text.

| Code | The docket's text begins with | Group in Review |
|---|---|---|
| `transcribed` | `Transcribed` | Results; "items not read" and "repeated results" when they apply |
| `scan_no_text` | `Not transcribed: no text layer (scanned)` | Scans |
| `scan_hidden_text` | `Not transcribed: scanned; the text behind …` | Scans |
| `not_opened` | `Not transcribed: could not be opened (…)` | Not finished |
| `needs_model` | `Not transcribed: needs the model, and …` | Not finished |
| `template_error` | `Not transcribed: a template stopped with an error (…)` | Not finished |
| `model_output_invalid` | `Not transcribed: model output invalid` | Other fault |
| `copy_mismatch` | `Not transcribed: the text copied does not match the page` | Other fault |
| `template_refused` | `Not transcribed: ` and the template's reason | Refused |
| `not_in_v1` | `Not transcribed in v1: …` | Documents only |
| `same_file` | `Not repeated: the same file as document N (…)` | Repeated |

What varies comes apart from the code: counts, pages, the other document's number, the reason's own code. Each reason under Rejected also has a code, with the printed words it quotes kept separate.

### What the user sees

| State | The screen |
|---|---|
| No files | "Read the documents" is off, and a line says to add a source |
| Only scans | Says that none could be read and to use the originals. The docket can be saved, as in the command |
| Only files that cannot be opened | Each with its reason. There is no docket to save, as in the command |
| Some not finished | At the top of Review. The docket can be saved and carries its own warning |
| No model name, not served, or unreachable, and something was read | The same, with the reason |
| The same, and nothing was read | The reason and "Run again". There is no docket to save, as in the command |
| The model is lost halfway | What was read is kept, and the rest is "needs the model" |
| Several patients | A warning at the top, with each name and its documents |
| The same file twice, or the same results in two files | Says which document it repeats |
| Two files with the same name | Told apart by number everywhere |
| A document with no results | "No test results found." |
| Every row rejected | "No test results could be read.", with the count and a link to Rejected |
| A very long report | All rows are on the page. Headings stay in view, and a list of documents jumps to each one |
| Window closed during a run | The run goes on. The same browser comes back to it |
| Another run is being read | "Waiting for another run to end" |
| The run was deleted, or the browser lost its key | An empty Choose, with a line that says that there is no run to show |
| A file in a format that is not accepted | Refused before the run, naming the file and the formats accepted. It goes by the end of the file's name; a damaged file called `.pdf` is accepted and listed as not opened |
| A file is too big, or there are too many | Refused before the run, naming the file and the limit |
| An upload is cut off | That file says "Not received" and can be sent again |
| The disk is full | The run stops, says so, and is deleted on "Finish" |
| The GUI stopped, or the Mac is asleep | The page says that the GUI is not answering and keeps trying |
| The browser refuses cookies | Says that the GUI cannot work without one, and why |

## 9. Security and privacy

**Who can reach it**
- It listens on IPv4 only, and refuses any request that does not come from this Mac or from a private address, as the docket spec defines them (section 6 there).
- It refuses any request whose `Host` is not one of its own addresses, `localhost` or the Mac's `.local` name, with the right port. This stops another website from reaching it under a name of its own.
- It refuses any request that changes something and whose `Origin` is missing or is not its own.
- The router must not forward a port to it. The README says so.

**Whose run it is**
- The first file sent creates a random key of 256 bits, kept in a cookie marked `HttpOnly` and `SameSite=Strict`. On the Mac only its SHA-256 is kept. It cannot be marked `Secure`, because there is no encryption.
- Without the key, a run answers "not found", the same as one that does not exist.
- The cookie lasts 24 hours so that a closed window can come back after a long run. The two hours are counted on the Mac (section 10).
- If the browser loses the key, the run cannot be opened again, and is deleted after the two hours.
- This keeps one person from opening another's run by accident or by guessing. It is not a login.

**What the page may do**
- Content policy: `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`. `data:` is there for Pico's own icons. No inline script or style.
- All text from a source and every file name is untrusted. It is escaped, and never placed in a script, a style, an address or a file path.
- `Cache-Control: no-store` on everything about a run, plus `Referrer-Policy: no-referrer` and `X-Content-Type-Options: nosniff`.
- **The page asks the browser not to translate it.** Automatic translation would change what was copied, and some browsers send the text to an outside service.

**What is kept out of sight**
- No names, results or file names in web addresses, in the browser's storage, in the page's title or on the Mac's terminal. Documents are called by number.
- Errors are recorded by kind only, as the docket spec does for templates, because their text could quote a page.

**Sources in Compare**
- The pages of a PDF are drawn on the Mac and sent as pictures, so the PDF itself never opens in the browser. A format without pages will need its own way to be shown, with the same rule: the file itself never opens in the browser.
- A page shows everything printed on it. On AIIC readings that includes a PIN, a record number and a date of birth, which the docket never copies. The project owner accepted this (decision 6).
- A page is sent only when it is opened, only with the run's key, and is not kept by the browser or on the Mac's disk.

**The model**
- The same local-address check as the command, and never through a proxy.

**Limits** (the first two rows are decision 12)

| What | Limit |
|---|---|
| One file | 50 MB |
| One run | 50 files, 300 MB, 500 pages |
| Runs held at once | 5 |
| A page's picture | 3,000 pixels on its longer side at 200%, and less at the other sizes |

Pages are counted when the run starts, before any text is read.

## 10. What is stored, and when it is deleted

Each run is one folder inside a private one in the system's temporary folder, readable only by the Mac's user:

```
<temporary folder>/md-visit-docket-gui/
  <SHA-256 of the key>/
    001, 002 ...           the uploaded copies; real names and formats are only in the database
    run.sqlite             everything else about the run
```

| Table | Holds |
|---|---|
| `run` | stage, options, times, whether "Save docket" was pressed, the docket's text |
| `document` | number, name, format, code and details of its status, patient, date, origin, pages, fingerprint, template, progress |
| `item` | document, page, kind, the copied fields, mark |
| `rejected` | document, page, what, reason |

- One database per run, so deleting a run is deleting its folder. No deleted rows stay behind in a shared file.
- The docket's text is made once, when the run ends. "Save docket" sends that text.
- Uploads also pass through temporary files of the web server, which have no name and disappear when they are closed.

**A run is deleted at whichever comes first:**
1. "Finish". During a run it works as Cancel first, so it can take as long as the current answer.
2. **Two hours without use.** Use is something the user does: a press, a page opened, a file sent. The page refreshing by itself is not. The time a run waits or is being read does not count; the two hours start when it ends.
3. The GUI stops, or starts again. Cleaning at the start covers a crash or a power cut.

Ten minutes before the two hours are over, an open page says so and offers "Keep it". When a run is deleted, an open page goes back to an empty Choose, so no results stay on a screen that was left open.

Deleting removes the files. It does not overwrite the disk, which a modern disk does not allow to be done reliably. The README recommends FileVault.

Only one GUI runs at a time on a Mac. A second one says so and stops, so that it does not delete the first one's runs.

## 11. Words and languages

- Every word of the interface is in `gui/words/en.json`, by key. A page template has no words of its own. Another language is another file, and a setting to choose it comes with the first one.
- A status and a reason get their words from their code (section 8), so they can be translated. The saved docket keeps its English text.
- What is copied from a source is never translated and is marked as such in the page.
- Words that the docket also uses, such as "Rejected" and "(not read)", are the same in English.
- Numbers of things are written with a singular and a plural form for each language, not by adding an "s".

## 12. Ease of use

- Everything works with the keyboard alone, with the focus always visible. Dropping files has a button that does the same.
- Changes that arrive by themselves, such as progress, are announced to screen readers and do not move the focus.
- Text is at least 16 pixels, and the page works at 200% zoom.
- Every color has words beside it, and contrast meets WCAG 2.2 AA.
- Tables have real headings. On a tablet, a wide table scrolls inside its own frame.
- A page's picture is described by its document and page number. A person who cannot see the picture cannot do the comparison here; the original may serve better.
- Current versions of Safari, Chrome and Firefox, on a computer or a tablet.

## 13. Acceptance tests

All on invented PDFs, with the makers and the fake model that the tests already have.

**The two that matter most**
1. The docket saved by the GUI is identical to the command's for the same files, order and options, the time aside. Tried with templates, the model, scans, damaged files, repeats and two patients.
2. A source and a file name with HTML and script in them: shown as plain text on every screen, and nothing runs.

**Reaching it**

3. A request from this Mac or from a private address: answered. From any other address: refused.
4. An unknown `Host`, or a missing or foreign `Origin` on a change: refused.
5. Another browser, a wrong key or no key: every address of the run answers "not found", page pictures included.
6. Every answer has the headers of section 9. No page asks for anything from another host.
7. An endpoint that is not local: does not start. With a proxy set on the Mac: no request goes through it.

**Running**

8. Each code of section 8 appears in its group, and each state of its second table shows what it says.
9. Progress names the document and, with the model, the page. It stops asking when the run ends.
10. Cancel during a document and during an answer: nothing read is shown, and the files are still there.
11. Two browsers: the second run waits, then is read. Neither sees the other's.
12. Compare draws a page while the model is answering another run.
13. A file too big, too many files, and too many pages: refused, naming the limit. A file in another format: refused, naming the formats accepted.
14. Two files with the same name: both are read, told apart by number, and neither replaces the other.

**Marks and saving**

15. Marking, changing and removing a mark: the counts follow, and the docket does not change.
16. Saving with an item that does not match: it is named before the download.
17. "Finish" without saving asks first.

**Deleting**

18. After "Finish", after two hours without use, on a normal stop and on the next start after a forced one: no file of the run is left.
19. A page left open does not count as use. A run longer than two hours is not cut off.
20. An open page goes back to Choose when its run is deleted.
21. Nothing in the terminal, in an address or in the browser's storage has a file name, a patient name or a result.
22. The sources given to the tests are unchanged.

**Words**

23. No page template has words outside the words file, and every code has its words.

**By hand, before it is relied on:** a tablet and a second computer on the home network; Safari, Chrome and Firefox; saving the file in each, because browsers may warn about downloads without encryption; the macOS question about incoming connections; the keyboard alone; VoiceOver.

## 14. Work, in order

Each step is a pull request of its own.

**Before the GUI**
1. **Faults found in the docket tool, and one new word.** The model client follows the Mac's proxy settings today, and must ignore them. An output folder that does not exist ends in an error after all the reading; two files with one name look alike in Results and Rejected; a scan's patient, date and source say "(not printed)" when nobody looked. The docket's column "Source (as printed)" becomes "Origin (as printed)"; dockets already saved keep the old name.
2. **The joint function.** The logic that joins the steps moves from `cli.py` to one function that the command and the GUI share. It:
   - takes each file's path and, apart, the name to show;
   - reports progress by document and by page;
   - can be asked to stop between documents and between questions to the model;
   - lets its caller hold a lock while a PDF is open;
   - returns a structured result: the documents, the patients, the docket's text, or why there is no docket.

   The command's docket, messages and exit codes do not change.
3. **Codes** for each status and each reason (section 8).

**The GUI**

4. **G1 — Shell.** The command, where it listens, the checks of section 9, the run's folder and key, deletion, the words file.
5. **G2 — Choose and Working.**
6. **G3 — Review, Save and Finish.** The GUI is useful from here on.
7. **G4 — Compare and marks.**
8. **G5 — By hand.** The checks at the end of section 13, the README, and the project owner's own trial.

## 15. Changes this needs in the docket spec

Older versions are never changed, so these go in its next version:
- Ground rule 3 says that the only network traffic is to the model. With the GUI there is also traffic with the browser, inside the local network.
- The three changes before the GUI, in section 14, including "Origin" for the provider.
- The repository layout: a `gui/` folder in the package, and the optional install.
- Out of scope: it still holds for the command. The GUI points here.

## 16. Out of scope for the first GUI

Phones, formats other than PDF, reading scans, making templates, earlier visits, editing values, marks inside the docket, highlighting the line on the page, sending the docket anywhere, more than one user, a login, encryption, use from outside the home, and any language other than English.

## 17. Built this way unless the project owner says otherwise

These were not asked about, and follow from the decisions or fill a gap in them.

1. What can be marked includes the heading details, the notes and the sections of a reading, not only result rows. The model's most common mistake so far was the patient's name.
2. The docket can be saved with items unchecked or marked "Does not match". The screen says so first.
3. A cancelled run shows nothing, like a command that was interrupted.
4. When the command would write no docket, the GUI offers none.
5. The warning ten minutes before deletion, and "Keep it".
6. Flask and waitress, which the project owner did not name.
7. Up to 5 runs held at once, and the size of a page's picture (section 9).

## 18. Open questions

1. Which language comes after English, and who checks its words? It can wait until one is wanted.
