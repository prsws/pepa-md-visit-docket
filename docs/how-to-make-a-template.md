# How to make a template

## Summary

A template is one Python file that knows how one lab or clinic prints its reports. It copies what is printed with fixed rules, with no model and no guessing. The docket tries every template on every PDF that has text, so nothing has to be chosen.

Each person's labs and clinics are different, so each person needs their own templates. This project has two, and they share almost no rules. What they share is a way of working:

1. **Recognize** the lab or clinic by its own full name, or leave the document for another template.
2. **Refuse** the whole document when its layout is not the one the rules were written for.
3. **Copy** only what can be read safely, exactly as printed.
4. **Flag** a line that is not safe, with its page and the reason, and keep the rest.
5. **Lose nothing in silence.** Every line of a lab report ends in one of three places: read, flagged, or known not to be a test.

Writing the rules is the short part. Most of the work is looking at real reports first, and comparing the readings with the pages afterward. The docket cannot do that comparison: it catches some mistakes of a template, but not the worst ones (step 7).

**What it takes:** some Python, several real PDFs downloaded from the same provider, if possible from two different dates, and a person to compare every reading with its page.

**What cannot be done yet:** a lab that prints flags such as H or L on its rows, a scan, and a document that is neither a lab report nor an imaging reading. See "What does not fit yet" before starting.

## Why templates work this way

- **Fixed rules, because a model retypes.** On the 11 real reports used to check the Plaza Caparra template, the patient's name was right on all 11. A model asked for the same name was wrong on 10.
- **One template for each provider, not for each doctor,** because the lab or clinic is who prints the page.
- **Flag one line, refuse a whole layout.** One odd line should not hide twenty good ones before an appointment. But if the columns are not the expected ones, no line can be trusted.
- **Too strict is the right place to start.** On its first five real reports, the Plaza Caparra template read 55 of 67 tests and flagged the other 12. None was wrong. Three missing rules explained all 12, and they were easy to find because each line said why it was not read. A loose rule would have shown wrong values, and nothing would have pointed to them.
- **A known provider's report that cannot be read does not go to the model.** It is listed with the reason, so a guess never takes the place of a reading.

## Before starting

**Is there text to read?** From the project's folder:

```
.venv/bin/python -m md_visit_docket.templates REPORT.pdf
```

- `no template recognizes this report`: it has text, and a template can be made.
- `the file is a scan`: it cannot.

**Keep the real reports out of the project.** They stay in a folder outside it, and so do the dockets made from them. Tests use invented pages only. This matters most in a public copy of the project, where even the name of a template tells where someone is a patient.

**With an AI assistant.** An online assistant that opens a report sends a health record outside the home. It can be given invented pages and a description of the layout instead. The command in step 1 hides the digits but not the names or the results in words, so those have to be changed by hand first.

## The steps

The examples are from an invented lab, "Laboratorio Ejemplo". Its complete template is [`example/lab_ejemplo.py`](example/lab_ejemplo.py).

### 1. Look at how the page is printed

This shows the lines as a template sees them, with the gaps between columns kept and every digit changed to `#`:

```
.venv/bin/python - REPORT.pdf <<'EOF'
import re, sys
from md_visit_docket.templates.common import text_lines

for page, text in text_lines(sys.argv[1]):
    print(page, re.sub(r"\d", "#", text))
EOF
```

For the invented lab:

```
1 Laboratorio Ejemplo
1 Paciente: PERSONA INVENTADA
1 Fecha de toma: ##/##/####
1 Prueba                      Resultado     Unidad      Referencia
1 Glucosa                      ##           mg/dL       ## - ##
1 Fin del informe
```

Do this with several reports, and note:

- What separates a name from its result: wide gaps, a line of dots, a box.
- Which columns can be empty, and how results in words are printed.
- Lines that look like tests and are not: an address with a number, a guide to ranges, a page footer.
- Where the patient's name is, and where the doctor's is.
- Every date, with the words beside it.

Put one or two reports aside, if possible from another date, and do not look at their layout. They are for step 7.

### 2. Decide what it copies

| Question | Plaza Caparra (lab) | AIIC (imaging) |
|---|---|---|
| How is the provider recognized? | By its full name, printed on the page | By the shapes of the letters in its logo, because the name is not in the text |
| What shows that the layout is the known one? | The column headings and a single order date | The lines at the top, the last line, and the heading IMPRESSION |
| Which date? | The one under "Ordered On", shown with those words, because no collection date was found | The one beside "Date", without saying what it is the date of |
| What is copied? | Name, value, unit and range | Impression, reason and comparison, word for word; the findings only if asked for |
| What is known and left out? | Section headings, analyzers, general guides | Technique, diagnosis code, the usual note |
| What is never copied? | The date of birth | The PIN that opens the images, the record number, the date of birth |
| Is there a second check on the page? | Yes: the lab's asterisk must agree with the value and the range | No |

Two of these deserve care:

- **The name.** Other labs can print reports in almost the same frame, and a lab can appear on another's report as the client. So the whole name is compared, never the look of the page or a part of the name.
- **The date.** It is called what the page calls it. An order date is not presented as the date of the sample.

A second check on the page, such as an asterisk or an arrow, is worth looking for. When it disagrees with the values, the line is flagged.

### 3. Count the tests by hand

Before there is any template, write down how many tests each page has. A wrong value can be seen beside its page, but a missing test is easy to overlook, and the count is what shows it.

The count must come from the page itself. A list made by a program and then corrected carries over the mistakes that nobody noticed.

### 4. Invent pages

Write a small function that draws a page in the same layout, with invented names, dates and results. [`caparra_pages.py`](../tests/caparra_pages.py) and [`aiic_pages.py`](../tests/aiic_pages.py) are two examples. Only the provider's name is real.

Besides ordinary rows, invent the odd ones seen in step 1, and the ones that should never be read.

### 5. Write the template

Create `src/md_visit_docket/templates/lab_NAME.py`, or `img_NAME.py` for imaging, with an id and a function `read(path)`.

**What `read` does**

| When | It does this | What the docket does |
|---|---|---|
| The document is from someone else | `raise NotThisLab(...)` | Tries the next template, and then the model |
| It is from this provider, but cannot be read | `raise NotReadable(reason(...))` | Lists it as not transcribed, with the reason |
| It can be read | Returns a `Report` (lab) or a `Reading` (imaging) | Shows it |

**What goes in a `Report`**

| Field | What it holds |
|---|---|
| `template`, `lab` | The id, and the lab's name |
| `date`, `date_printed`, `date_label` | The date as YYYY-MM-DD, as printed, and the words beside it |
| `patient` | The name as printed, or empty if it was not found |
| `rows` | For each test: `test_name`, `value`, `unit`, `low`, `high`, `page`, `printed_line` |
| `flagged` | What was not read: `page`, `reason`, `printed_line` (empty for a whole page) |
| `notes` | What else the lab printed, such as a comment: `page`, `where`, `text` |
| `other` | Every line that is not a test, as `(page, text)` |

`low` and `high` are for ranges printed in two columns; the docket joins them with a dash. A range printed in one piece goes whole in `low`.

**The docket does not show `other`.** A line that is only there disappears for the reader. So a line goes only to `other` when the template knows it and knows that it does not matter. Any other line that is not a test goes to `notes` too.

[`templates/common.py`](../src/md_visit_docket/templates/common.py) has the classes above and some help: `text_lines` for the lines, `plain` to compare words without accents or capitals, `same_person` to compare names, and the rules for lines with dots. `plain` is only for recognizing, never for what is copied.

**Rules that avoid wrong values**

- Match the whole value, unit and range, with `fullmatch`. A rule that looks for something *inside* the text can take part of a number.
- If a column is empty, do not move the next one into its place. Flag the line.
- List the units and the result words that the lab uses. An unknown one is flagged, and added once a person has seen it.
- Refuse a file with two patients or two dates.
- Announce a page with no text, in another layout, or printed twice.
- Never put anything from the page in an error message.

**For an imaging reading,** [`img_aiic.py`](../src/md_visit_docket/templates/img_aiic.py) is the example. It copies sections instead of rows, and every heading is either copied, named as left out, or flagged.

### 6. Connect it

1. In `templates/__init__.py`, import the file and add it to `TEMPLATES`.
2. Use the reasons that are already in `codes.py` when one fits. A new one is added in **two** places, or the tests fail:
   - `codes.py`, in `REASONS`: `"line_other_columns": "not the number of columns expected",`
   - `gui/words/en.json`: `"reason.line_other_columns": "not the number of columns expected",`

Then write its tests, in `tests/test_lab_NAME.py`. They should show that:

- every invented row is read exactly;
- each kind of bad line is flagged, and the good one beside it is kept;
- another lab, another layout, two patients and two dates are refused;
- every line of the page is in `rows`, `flagged` or `other`;
- the docket uses the template, with no model.

Run all the tests of the project with `.venv/bin/python -m pytest -q`. Then break a rule on purpose, for example by accepting any unit, and check that a test fails. If none does, a test is missing.

### 7. Check it against the real reports

Good results on invented pages only show that the template agrees with the person who invented them.

1. **Count first.** The command in "Before starting" now says how many tests were read and why each line was not. It shows no names or results. Compare it with the counts of step 3.
2. **Correct the rules** for what was flagged, when it is something the lab normally prints. Each new rule gets an invented line that must be read, and one like it that must still be flagged.
3. **Compare every reading with its page.** The web GUI puts them side by side: `.venv/bin/md-visit-docket-gui`, then Compare. Look at the name, value, unit and range, and then at the patient, the date and its label.
4. **Try the reports that were put aside, without changing anything.** This is the real test, because the rules were fitted to the others. Compare these readings with their pages too.

Step 3 cannot be skipped. This was tried with templates made wrong on purpose:

| Mistake in a lab template | What the docket did |
|---|---|
| A value that is not on its line | Rejected the row |
| A patient's name that is not on the page | Did not show it |
| A value cut short, such as 8 for 88 | **Showed it, as "Transcribed"** |
| The value and the range changed places | **Showed them, as "Transcribed"** |
| A test left only in `other` | **Said nothing** |
| A date that is not on the page | **Showed it** |

For an imaging reading, the docket shows nothing if any copied text is not on the page. It does not notice a part that was left out.

For reference, the Plaza Caparra rules were fitted to 5 reports and then tried, unchanged, on 6 from another date: 66 tests read, 2 lines flagged and none wrong. Those two lines are still flagged. It was safer than adding a rule for each.

### 8. Look after it

- **When a reading rule changes, the id changes,** from `-v1` to `-v2`. The docket shows the id, so an old one can be traced to its rules.
- **When the provider changes its layout,** the template should refuse or flag. That is the sign to go back to step 1.
- **After any change,** compare the real reports again, the old ones too.
- **Write down its limits:** how many reports, from how many dates, and what it has never seen.

## What does not fit yet

These need a change in the project, not only a template:

- **Flags printed by the lab (H, L, Alto, Bajo).** A `Report` has no place for them, and the docket would say "(none printed)", which would not be true. A template for such a lab should wait.
- **An imaging center whose name is in the text.** The docket adds "(from its logo)" to the name of every imaging center.
- **An imaging reading longer than one page.** Compare in the web GUI always shows page 1 for it.
- **Visit notes, referrals and other documents.** There is only a `Report` for labs and a `Reading` for imaging.
- **Scans.** They are flagged and not read.
- **A folder of one's own.** Templates are part of the project's code today, so a personal one has to be kept in a personal copy of the project.

## Checklist

- [ ] Another provider's document is left for the others.
- [ ] Another layout, two patients or two dates: refused.
- [ ] Every line is read, flagged, or known not to matter.
- [ ] No PIN, record number or date of birth is copied.
- [ ] The date has the words that the page prints beside it.
- [ ] The number of tests is the one counted by hand.
- [ ] A person compared every reading with its page.
- [ ] It was tried, unchanged, on reports it was not written from.
- [ ] No real name, date or result is in the code or the tests.

## The complete example

- [`example/lab_ejemplo.py`](example/lab_ejemplo.py): the template.
- [`test_lab_ejemplo.py`](../tests/test_lab_ejemplo.py): its invented pages and its tests.

It is for reports with text in four columns. A lab with another layout needs other rules: this is a shape to follow, not a form to fill in. It has read only invented pages. It is not one of the docket's templates: its tests connect it, as in step 6, only while they run. The tests of a template that is in `templates/` import it from there, and do not need that part.
