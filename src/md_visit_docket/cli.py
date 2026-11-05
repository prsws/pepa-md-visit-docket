"""Command line for md-visit-docket (spec section 4)."""
import argparse
import datetime
import os
import socket
import sys
from pathlib import Path

from md_visit_docket import __version__
from md_visit_docket.classify import process
from md_visit_docket.collect import InputError, collect_inputs
from md_visit_docket.docket import STATUS_TRANSCRIBED, Footer, render, write_docket
from md_visit_docket.endpoint import (
    EndpointNotLocal,
    EndpointUnreachable,
    ModelClient,
    ModelNotServed,
    check_local,
)
from md_visit_docket.pdftext import read_all

DEFAULT_ENDPOINT = "http://192.168.10.5:7999/v1"


class UsageError(Exception):
    """A problem with how the command was called. Exit code 2."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md-visit-docket",
        description=(
            "Read downloaded lab-result PDFs and write one Markdown docket. "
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
                        help="model name as llama-swap knows it "
                             "(default: $PEPA_DOCKET_MODEL)")
    parser.add_argument("--force", action="store_true",
                        help="allow overwriting an existing docket")
    parser.add_argument("--version", action="version",
                        version=f"md-visit-docket {__version__}")
    return parser


def _check_usage(args, environ) -> tuple[Path, str, str]:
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
    if output.exists() and not args.force:
        raise UsageError(f"{output}: already exists; add --force to replace it")
    endpoint = (args.endpoint or environ.get("PEPA_DOCKET_ENDPOINT")
                or DEFAULT_ENDPOINT)
    model = args.model or environ.get("PEPA_DOCKET_MODEL")
    if not model:
        raise UsageError("no model name: use --model or set PEPA_DOCKET_MODEL")
    return output, endpoint, model


def run(args, now, http, resolve, environ) -> int:
    output, endpoint, model = _check_usage(args, environ)
    check_local(endpoint, resolve)  # before any connection
    paths = collect_inputs(args.inputs)
    if any(p.resolve() == output.resolve() for p in paths):
        raise UsageError(f"{output}: the docket cannot be one of the inputs")
    docs = read_all(paths)
    client = ModelClient(endpoint, model, http)
    if any(doc.has_text_layer for doc in docs):
        client.check_model()
    processed = [process(doc, client) for doc in docs]
    rejected = [item for p in processed for item in p.rejected]
    called = bool(client.prompt_ids)
    footer = Footer(
        tool_version=__version__,
        model=(client.server_model or client.model) if called else "(not called)",
        prompts=", ".join(client.prompt_ids) if called else "(none)",
        generated_at=now.strftime("%Y-%m-%d %H:%M"),
    )
    results = [(p.row.name, p.results) for p in processed
               if p.row.status == STATUS_TRANSCRIBED]
    text = render([p.row for p in processed], footer, args.visit_date,
                  rejected, results)
    write_docket(output, text)
    print(f"Docket written: {output} ({len(docs)} documents, "
          f"{len(rejected)} rejected)")
    return 0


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
