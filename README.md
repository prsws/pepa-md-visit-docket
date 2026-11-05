# pepa-md-visit-docket

Reads the lab-result PDFs you downloaded for a doctor visit and writes one
Markdown file, the docket: a list of the documents and a word-for-word
transcription of their blood and urine test results, each value cited to its
file and page.

Nothing is interpreted. A local model on your own network does the reading,
and every value it returns is checked against the page before it is kept.

Status: under construction (M0 scaffold). See
`pepa-md-visit-docket-spec-v0.1.md`.
