"""Command line for md-visit-docket (spec section 4)."""
import argparse
import datetime
import os
import socket
import sys
from dataclasses import replace
from pathlib import Path

from md_visit_docket import __version__
from md_visit_docket.classify import (
    needs_model,
    process_with_model,
    process_without_model,
)
from md_visit_docket.compare import different_patients, mark_same_results, same_file
from md_visit_docket.collect import InputError, collect_inputs
from md_visit_docket.docket import (
    STATUS_TRANSCRIBED,
    Footer,
    Results,
    render,
    write_docket,
)
from md_visit_docket.endpoint import (
    EndpointNotLocal,
    EndpointUnreachable,
    ModelClient,
    ModelNotServed,
    check_local,
)
from md_visit_docket.pdftext import read_all

EXIT_SCANS = 4  # the docket was written, and some files are scans
EXIT_UNFINISHED = 5  # the docket was written, and some files were not read
DEFAULT_ENDPOINT = "http://192.168.10.5:7999/v1"


class UsageError(Exception):
    """A problem with how the command was called. Exit code 2."""


class NoModelName(UsageError):
    """A document needs the model and none was named."""


# Why the documents that need the model were not read, for the docket.
NO_MODEL = {NoModelName: "no model name was given",
            ModelNotServed: "the one named is not served",
            EndpointUnreachable: "it could not be reached"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md-visit-docket",
        description=(
            "Read downloaded PDFs of results and write one Markdown docket. "
            "Values are copied word for word and never interpreted."
        ),
    )
    parser.add_argument("inputs", nargs="+", metavar="INPUT",
                        help="PDF files and/or folders of PDF files")
    parser.add_argument("-o", "--output", required=True, metavar="OUTPUT.md",
                        help="path of the docket to write (must end in .md)")
    parser.add_argument("--visit-date", metavar="YYYY-MM-DD",
                        help="date shown in the docket title")
    parser.add_argument("--endpoint", metavar="URL",
                        help="model endpoint base URL (default: $PEPA_DOCKET_ENDPOINT, "
                             f"else {DEFAULT_ENDPOINT})")
    parser.add_argument("--model", metavar="NAME",
                        help="model name as llama-swap knows it (default: "
                             "$PEPA_DOCKET_MODEL); needed only for documents "
                             "no template recognizes")
    parser.add_argument("--findings", action="store_true",
                        help="also reprint the findings of imaging readings "
                             "(default: only the impression)")
    parser.add_argument("--force", action="store_true",
                        help="allow overwriting an existing docket")
    parser.add_argument("--version", action="version",
                        version=f"md-visit-docket {__version__}")
    return parser


def _check_usage(args) -> Path:
    output = Path(args.output)
    if output.suffix.lower() != ".md":
        raise UsageError(f"{output}: the docket must be a .md file")
    if args.visit_date is not None:
        try:
            datetime.date.fromisoformat(args.visit_date)
        except ValueError:
            raise UsageError(
                f"--visit-date {args.visit_date}: use the form YYYY-MM-DD"
            ) from None
    if not output.parent.is_dir():
        raise UsageError(f"{output.parent}: there is no such folder to write the docket in")
    if output.exists() and not args.force:
        raise UsageError(f"{output}: already exists; add --force to replace it")
    return output


def _model_client(args, http, resolve, environ) -> ModelClient:
    """Called only when a document needs the model."""
    endpoint = (args.endpoint or environ.get("PEPA_DOCKET_ENDPOINT")
                or DEFAULT_ENDPOINT)
    model = args.model or environ.get("PEPA_DOCKET_MODEL")
    if not model:
        raise NoModelName("no model name, and no template recognizes every "
                         "document: use --model or set PEPA_DOCKET_MODEL")
    check_local(endpoint, resolve)  # before any connection
    client = ModelClient(endpoint, model, http)
    client.check_model()
    return client


def _read_with_model(processed, docs, start_client):
    """Fill in the documents that need the model. When it is not available,
    they are marked and the rest of the docket is kept; but if that leaves
    nothing transcribed, the run stops with the reason."""
    client = problem = None
    for i, doc in enumerate(docs):
        if processed[i] is not None:
            continue
        try:
            if problem is None:
                client = client or start_client()
                processed[i] = process_with_model(doc, client)
                continue
        except tuple(NO_MODEL) as e:
            problem = e
        processed[i] = needs_model(doc, NO_MODEL[type(problem)])
    if problem and not any(p.row.status.startswith(STATUS_TRANSCRIBED) for p in processed):
        raise problem
    return client, problem


def run(args, now, http, resolve, environ) -> int:
    output = _check_usage(args)
    paths = collect_inputs(args.inputs)
    if any(p.resolve() == output.resolve() for p in paths):
        raise UsageError(f"{output}: the docket cannot be one of the inputs")
    docs = read_all(paths)
    repeated = same_file(docs)
    processed = [repeated.get(i) or process_without_model(doc)
                 for i, doc in enumerate(docs)]
    client, no_model = _read_with_model(
        processed, docs, lambda: _model_client(args, http, resolve, environ))
    mark_same_results(processed)
    patients = different_patients(processed)
    rejected = [replace(item, document=n)
                for n, p in enumerate(processed, 1) for item in p.rejected]
    called = client is not None and bool(client.prompt_ids)
    footer = Footer(
        tool_version=__version__,
        model=(client.server_model or client.model) if called else "(not called)",
        prompts=", ".join(client.prompt_ids) if called else "(none)",
        generated_at=now.strftime("%Y-%m-%d %H:%M"),
        templates=", ".join(dict.fromkeys(p.template for p in processed if p.template)),
    )
    results = [Results(p.row.name, p.results, p.template, p.notice, p.reading,
                       p.notes, p.repeats, n)
               for n, p in enumerate(processed, 1) if p.row.status.startswith(STATUS_TRANSCRIBED)]
    text = render([p.row for p in processed], footer, args.visit_date,
                  rejected, results, args.findings, patients,
                  [n for n, p in enumerate(processed, 1) if p.unfinished])
    write_docket(output, text)
    print(f"Docket written: {output} ({len(docs)} documents, "
          f"{len(rejected)} rejected)")
    if no_model:
        print(f"md-visit-docket: {no_model}", file=sys.stderr)
    if patients:
        print("Check: more than one patient name in these documents")
    scans = [doc for doc in docs if doc.is_scan]
    for doc in scans:  # one per line, for a later step that decodes scans
        print(f"Scan: {doc.path.absolute()}")
    unfinished = [(p.unfinished, doc) for p, doc in zip(processed, docs) if p.unfinished]
    for why, doc in unfinished:
        print(f"{why}: {doc.path.absolute()}")
    if unfinished:
        return EXIT_UNFINISHED
    return EXIT_SCANS if scans else 0


def main(argv=None, now=None, http=None, resolve=None, environ=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args, now or datetime.datetime.now(), http,
                   resolve or socket.getaddrinfo,
                   os.environ if environ is None else environ)
    except InputError as e:
        print(f"md-visit-docket: {e}", file=sys.stderr)
        return 1
    except (UsageError, EndpointNotLocal, ModelNotServed) as e:
        print(f"md-visit-docket: {e}", file=sys.stderr)
        return 2
    except EndpointUnreachable as e:
        print(f"md-visit-docket: cannot reach the model: {e}; "
              "no docket was written", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
