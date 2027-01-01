"""Command line for md-visit-docket (spec section 4)."""
import argparse
import datetime
import os
import socket
import sys
from pathlib import Path

from md_visit_docket import __version__
from md_visit_docket.collect import InputError, collect_inputs
from md_visit_docket.docket import write_docket
from md_visit_docket.endpoint import (
    EndpointNotLocal,
    EndpointUnreachable,
    ModelNotServed,
)
from md_visit_docket.run import NoModelName, Source, make_docket

EXIT_SCANS = 4  # the docket was written, and some files are scans
EXIT_UNFINISHED = 5  # the docket was written, and some files were not read
DEFAULT_ENDPOINT = "http://192.168.10.5:7999/v1"


class UsageError(Exception):
    """A problem with how the command was called. Exit code 2."""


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


def run(args, now, http, resolve, environ) -> int:
    output = _check_usage(args)
    paths = collect_inputs(args.inputs)
    if any(p.resolve() == output.resolve() for p in paths):
        raise UsageError(f"{output}: the docket cannot be one of the inputs")
    result = make_docket(
        [Source(path, path.name) for path in paths],
        now=now, visit_date=args.visit_date, findings=args.findings,
        endpoint=args.endpoint or environ.get("PEPA_DOCKET_ENDPOINT") or DEFAULT_ENDPOINT,
        model=args.model or environ.get("PEPA_DOCKET_MODEL"),
        http=http, resolve=resolve)
    if result.problem:
        raise result.problem
    write_docket(output, result.text)
    print(f"Docket written: {output} ({len(result.documents)} documents, "
          f"{sum(len(p.rejected) for p in result.documents)} rejected)")
    if result.no_model:
        print(f"md-visit-docket: {result.no_model}", file=sys.stderr)
    if result.patients:
        print("Check: more than one patient name in these documents")
    for n in result.scans:  # one per line, for a later step that decodes scans
        print(f"Scan: {paths[n - 1].absolute()}")
    for n in result.unfinished:
        print(f"{result.documents[n - 1].unfinished}: {paths[n - 1].absolute()}")
    if result.unfinished:
        return EXIT_UNFINISHED
    return EXIT_SCANS if result.scans else 0


def main(argv=None, now=None, http=None, resolve=None, environ=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args, now or datetime.datetime.now(), http,
                   resolve or socket.getaddrinfo,
                   os.environ if environ is None else environ)
    except InputError as e:
        print(f"md-visit-docket: {e}", file=sys.stderr)
        return 1
    except (UsageError, NoModelName, EndpointNotLocal, ModelNotServed) as e:
        print(f"md-visit-docket: {e}", file=sys.stderr)
        return 2
    except EndpointUnreachable as e:
        print(f"md-visit-docket: cannot reach the model: {e}; "
              "no docket was written", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
