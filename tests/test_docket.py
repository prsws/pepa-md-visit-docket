"""M1: the docket's Markdown (spec section 10)."""
from md_visit_docket.codes import status
from md_visit_docket.docket import (
    NOT_PRINTED,
    DocumentRow,
    Footer,
    RejectedItem,
    cell,
    render,
    write_docket,
)

FOOTER = Footer(tool_version="0.1.0", model="(not called)", prompts="(none)",
                generated_at="2026-11-05 11:40")


def _rows():
    return [
        DocumentRow(name="01-labs.pdf", pages=3, status="Transcribed",
                    sha256="a" * 64),
        DocumentRow(name="02-scan.pdf", pages=1, status=status("scan_no_text"),
                    sha256="b" * 64),
    ]


def test_title_with_and_without_visit_date():
    assert render(_rows(), FOOTER, "2026-11-12").startswith(
        "# Visit docket — 2026-11-12\n")
    assert render(_rows(), FOOTER).startswith("# Visit docket\n")


def test_banner_and_sections_in_order():
    text = render(_rows(), FOOTER)
    order = ["> Machine-transcribed", "## Documents", "## Rejected",
             "None.", "\n---\n", "| File | SHA-256 |"]
    positions = [text.index(marker) for marker in order]
    assert positions == sorted(positions)


def test_document_rows_spell_out_every_cell():
    text = render(_rows(), FOOTER)
    assert (f"| 1 | 01-labs.pdf | {NOT_PRINTED} | {NOT_PRINTED} "
            f"| {NOT_PRINTED} | 3 | Transcribed |") in text
    assert (f"| 2 | 02-scan.pdf | {NOT_PRINTED} | {NOT_PRINTED} "
            f"| {NOT_PRINTED} | 1 | {status('scan_no_text')} |") in text
    for line in text.splitlines():
        assert "|  |" not in line
        assert "| - |" not in line


def test_footer_lists_version_model_prompts_time_and_every_hash():
    text = render(_rows(), FOOTER)
    assert ("Tool v0.1.0 · Model: (not called) · Prompts: (none) "
            "· Generated 2026-11-05 11:40 (local time)") in text
    assert f"| 01-labs.pdf | {'a' * 64} |" in text
    assert f"| 02-scan.pdf | {'b' * 64} |" in text


def test_cell_escapes_pipes_and_flattens_lines():
    assert cell("a|b") == "a\\|b"
    assert cell("two\nlines") == "two lines"
    assert cell("") == NOT_PRINTED
    row = DocumentRow(name="odd|name.pdf", pages=1, status="Transcribed",
                      sha256="c" * 64)
    text = render([row], FOOTER)
    line = next(l for l in text.splitlines() if l.startswith("| 1 |"))
    assert line.count(" | ") + 2 == 8  # seven cells, pipes inside escaped


def test_write_leaves_no_temporary_file(tmp_path):
    target = tmp_path / "docket.md"
    write_docket(target, "hello\n")
    assert target.read_text() == "hello\n"
    assert [p.name for p in tmp_path.iterdir()] == ["docket.md"]


def test_rejected_items_become_a_table():
    items = [RejectedItem("01-labs.pdf", "1", 'Patient name "JOSE"',
                          "not found on page 1"),
             RejectedItem("02|x.pdf", "1", "Classification",
                          "model output invalid")]
    text = render(_rows(), FOOTER, rejected=items)
    section = text[text.index("## Rejected"):text.index("\n---\n")]
    assert "None." not in section
    assert "| File | Page | What | Reason |" in section
    assert ('| 01-labs.pdf | 1 | Patient name "JOSE" '
            '| not found on page 1 |') in section
    assert "| 02\\|x.pdf | 1 | Classification | model output invalid |" in section
