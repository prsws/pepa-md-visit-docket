"""Try the templates on one report, without writing a docket:

    python -m md_visit_docket.templates REPORT.pdf

The screen shows only counts, pages and reasons, never names or results.
"""
import sys
from pathlib import Path

from md_visit_docket.pdftext import read_pdf
from md_visit_docket.templates import NotReadable, Reading, read_with_template


def main(argv) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        if read_pdf(Path(argv[0])).is_scan:
            print("stopped: the file is a scan", file=sys.stderr)
            return 1
        report = read_with_template(argv[0])
    except NotReadable as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # a traceback could quote a file name or page text
        print(f"stopped: {type(e).__name__}", file=sys.stderr)
        return 1
    if report is None:
        print("stopped: no template recognizes this report", file=sys.stderr)
        return 1
    if isinstance(report, Reading):
        print(f"{report.template}: sections read: {len(report.sections)}   items not read: {len(report.flagged)}")
    else:
        print(f"{report.template}: tests read: {len(report.rows)}   lines not read: {len(report.flagged)}")
        if report.notes:
            print(f"  also printed by the lab, not shown here: {len(report.notes)} lines")
    for f in report.flagged:
        print(f"  page {f['page']}: {f['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
