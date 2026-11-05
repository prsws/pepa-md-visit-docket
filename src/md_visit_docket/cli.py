"""Command line for md-visit-docket. M0: arguments and --version only."""
import argparse
import sys

from md_visit_docket import __version__

DEFAULT_ENDPOINT = "http://192.168.10.5:7999/v1"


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


def main(argv=None) -> int:
    build_parser().parse_args(argv)
    print("md-visit-docket: not built yet (M0 scaffold).", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
