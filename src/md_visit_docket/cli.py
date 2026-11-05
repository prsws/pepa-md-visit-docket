"""Command line for md-visit-docket. M1: documents only, no model calls."""
import argparse
import datetime
import sys
from pathlib import Path

from md_visit_docket import __version__
from md_visit_docket.collect import InputError, collect_inputs
from md_visit_docket.docket import (
    STATUS_MODEL_NOT_CALLED,
    STATUS_NO_TEXT_LAYER,
    DocumentRow,
    Footer,
    render,
    write_docket,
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
    if output.exists() and not args.force:
        raise UsageError(f"{output}: already exists; add --force to replace it")
    return output


def _document_rows(docs) -> list[DocumentRow]:
    rows = []
    for doc in docs:
        status = (STATUS_MODEL_NOT_CALLED if doc.has_text_layer
                  else STATUS_NO_TEXT_LAYER)
        rows.append(DocumentRow(name=doc.name, pages=doc.page_count,
                                status=status, sha256=doc.sha256))
    return rows


def run(args, now: datetime.datetime) -> int:
    output = _check_usage(args)
    paths = collect_inputs(args.inputs)
    if any(p.resolve() == output.resolve() for p in paths):
        raise UsageError(f"{output}: the docket cannot be one of the inputs")
    docs = read_all(paths)
    footer = Footer(tool_version=__version__, model="(not called)",
                    prompts="(none)", generated_at=now.strftime("%Y-%m-%d %H:%M"))
    write_docket(output, render(_document_rows(docs), footer, args.visit_date))
    print(f"Docket written: {output} ({len(docs)} documents)")
    return 0


def main(argv=None, now: datetime.datetime | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args, now or datetime.datetime.now())
    except InputError as e:
        print(f"md-visit-docket: {e}", file=sys.stderr)
        return 1
    except UsageError as e:
        print(f"md-visit-docket: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
