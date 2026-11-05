"""M1: building the input list (spec section 4)."""
import pytest

from md_visit_docket.collect import InputError, collect_inputs, natural_key


def _names(paths):
    return [p.name for p in paths]


def test_natural_key_orders_numbers_as_numbers():
    names = ["10-xray.pdf", "2-labs.pdf", "1-Referral.pdf", "B.pdf", "a.pdf"]
    assert sorted(names, key=natural_key) == [
        "1-Referral.pdf", "2-labs.pdf", "10-xray.pdf", "a.pdf", "B.pdf"]


def test_folder_in_natural_order(make_pdf, tmp_path):
    folder = tmp_path / "visit"
    for name in ("10-x.pdf", "2-x.pdf", "1-x.PDF"):
        make_pdf(name, folder=folder)
    assert _names(collect_inputs([str(folder)])) == [
        "1-x.PDF", "2-x.pdf", "10-x.pdf"]


def test_files_keep_the_order_given(make_pdf):
    c, a, b = make_pdf("c.pdf"), make_pdf("a.pdf"), make_pdf("b.pdf")
    assert _names(collect_inputs([str(c), str(a), str(b)])) == [
        "c.pdf", "a.pdf", "b.pdf"]


def test_folder_expands_in_place(make_pdf, tmp_path):
    first = make_pdf("z-first.pdf")
    folder = tmp_path / "visit"
    make_pdf("2.pdf", folder=folder)
    make_pdf("1.pdf", folder=folder)
    last = make_pdf("a-last.pdf")
    assert _names(collect_inputs([str(first), str(folder), str(last)])) == [
        "z-first.pdf", "1.pdf", "2.pdf", "a-last.pdf"]


def test_folder_skips_subfolders_hidden_files_and_non_pdfs(make_pdf, tmp_path):
    folder = tmp_path / "visit"
    make_pdf("keep.pdf", folder=folder)
    make_pdf("inner.pdf", folder=folder / "sub")
    make_pdf(".hidden.pdf", folder=folder)
    (folder / "notes.txt").write_text("not a pdf")
    assert _names(collect_inputs([str(folder)])) == ["keep.pdf"]


def test_same_file_twice_is_an_error(make_pdf):
    a = make_pdf("a.pdf")
    with pytest.raises(InputError, match="listed more than once"):
        collect_inputs([str(a), str(a.parent / "." / "a.pdf")])


def test_file_and_its_folder_is_an_error(make_pdf, tmp_path):
    folder = tmp_path / "visit"
    a = make_pdf("a.pdf", folder=folder)
    with pytest.raises(InputError, match="listed more than once"):
        collect_inputs([str(a), str(folder)])


def test_empty_folder_is_an_error(tmp_path):
    folder = tmp_path / "empty"
    folder.mkdir()
    with pytest.raises(InputError, match="no PDF files"):
        collect_inputs([str(folder)])
