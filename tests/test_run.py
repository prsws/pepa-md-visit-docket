"""The joint function: the same docket as the command, progress, stopping and
the lock. Invented files only."""
import datetime
import threading

import pytest

from aiic_pages import KNEE, aiic_page
from caparra_pages import caparra_page
from conftest import CLASSIFY_LAB, FakeModel, lab_page, local_resolver, scanned_page
from md_visit_docket import classify, cli, pdftext
from md_visit_docket.collect import InputError
from md_visit_docket.endpoint import EndpointNotLocal, EndpointUnreachable, ModelNotServed
from md_visit_docket.run import ASKING, DONE, READING, WAITING, NoModelName, Source, Stopped, make_docket
from test_lab_plaza_caparra import GOOD

NOW = datetime.datetime(2031, 3, 9, 8, 0)


def make(*paths, fake=None, names=None, **options):
    options = {"now": NOW, "endpoint": "http://192.168.10.5:7999/v1", "model": "test-model",
               "resolve": local_resolver, **options}
    sources = [Source(p, n) for p, n in zip(paths, names or [p.name for p in paths])]
    return make_docket(sources, http=(fake or FakeModel()).client(), **options)


def command(out, *paths, fake=None, options=(), model="test-model"):
    return cli.main([*map(str, paths), "-o", str(out), *options], now=NOW, http=(fake or FakeModel()).client(),
                    resolve=local_resolver, environ={"PEPA_DOCKET_MODEL": model} if model else {})


@pytest.fixture
def files(make_pdf, tmp_path):
    """One of each: templates, the model, a scan, a damaged file, a repeat and another patient."""
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-1.4 broken")
    lab = make_pdf("1.pdf", caparra_page([GOOD]))
    again = tmp_path / "again.pdf"
    again.write_bytes(lab.read_bytes())
    return [lab, make_pdf("2.pdf", aiic_page(KNEE)), make_pdf("3.pdf"), make_pdf("4.pdf", scanned_page()),
            bad, again, make_pdf("1.pdf", lab_page(title="OTRO LABORATORIO"), folder=tmp_path / "b")]


# --- the same docket ---

@pytest.mark.parametrize("fake, model, code", [
    ({}, "test-model", 5),
    ({"replies": [dict(CLASSIFY_LAB, patient_name="NADIE")], "lab_replies": ["nonsense", "nonsense"]}, "test-model", 5),
    ({"down": True}, "test-model", 5),
    ({"models": ["another"]}, "test-model", 5),
    ({}, None, 5),
])
def test_the_docket_is_the_one_the_command_writes(files, tmp_path, capsys, fake, model, code):
    out = tmp_path / "d.md"
    assert command(out, *files, fake=FakeModel(**fake), model=model,
                   options=["--findings", "--visit-date", "2031-03-10"]) == code
    written = capsys.readouterr()
    result = make(*files, fake=FakeModel(**fake), model=model, findings=True, visit_date="2031-03-10")
    assert result.problem is None and result.text.encode() == out.read_bytes()
    assert written.out.startswith("Docket written")
    shown = capsys.readouterr()
    assert shown.out == shown.err == ""  # the function itself is silent


def test_it_writes_nothing_and_leaves_the_sources_alone(files, tmp_path):
    def everything():
        return {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    before = everything()
    make(*files)
    assert everything() == before


def test_the_result_says_what_the_docket_says(files):
    result = make(*files)
    assert result.scans == [4] and result.unfinished == [5] and result.no_model is None
    assert result.patients == [("DOE, INVENTED A.", [1]), ("DOE, INVENTED A (F)", [2]), ("PERSONA DE PRUEBA", [3, 7])]
    assert len(result.documents) == len(files)
    assert [r.value for r in result.documents[2].results] == ["104", "0.9", "5.8"]
    assert result.documents[1].reading.exam == "INVENTED KNEE SERIES"


def test_the_name_shown_is_not_the_one_of_the_path(make_pdf, tmp_path):
    lab = make_pdf("001", caparra_page([GOOD]), folder=tmp_path / "run")
    copy = tmp_path / "run" / "002"
    copy.write_bytes(lab.read_bytes())
    bad = tmp_path / "run" / "003"
    bad.write_bytes(b"broken")
    text = make(lab, copy, bad, names=["blood.pdf", "blood again.pdf", "odd <b>.pdf"]).text
    assert "| 1 | blood.pdf |" in text and "## Results \u2014 blood.pdf\n" in text
    assert "the same file as document 1 (blood.pdf)" in text and "- Document 3, odd \\<b>.pdf: could not" in text
    assert "001" not in text.split("| File | SHA-256 |")[0] and str(tmp_path) not in text


# --- no docket ---

def test_when_no_file_can_be_opened_each_one_has_its_reason(tmp_path, make_empty_pdf):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"broken")
    result = make(bad, make_empty_pdf("empty.pdf"))
    assert result.text is None and isinstance(result.problem, InputError)
    assert [p.row.status for p in result.documents] == [
        "Not transcribed: could not be opened (not a PDF, or damaged)",
        "Not transcribed: could not be opened (has no pages)"]
    assert result.unfinished == [1, 2]


@pytest.mark.parametrize("fake, model, kind", [
    ({"down": True}, "test-model", EndpointUnreachable),
    ({"models": []}, "test-model", ModelNotServed),
    ({}, None, NoModelName),
])
def test_when_the_model_is_missing_and_nothing_was_read(make_pdf, fake, model, kind):
    result = make(make_pdf("1.pdf"), make_pdf("2.pdf", scanned_page()), fake=FakeModel(**fake), model=model)
    assert result.text is None and type(result.problem) is kind
    assert "needs the model" in result.documents[0].row.status and result.scans == [2]


def test_an_endpoint_outside_the_network_gives_nothing(files):
    fake = FakeModel()
    result = make(*files, fake=fake, resolve=lambda host, port: [(2, 1, 6, "", ("8.8.8.8", port))])
    assert isinstance(result.problem, EndpointNotLocal) and result.text is None
    assert result.documents == [] and fake.requests == []


def test_a_file_that_is_not_there(make_pdf, tmp_path):
    result = make(make_pdf("1.pdf"), tmp_path / "gone.pdf")
    assert isinstance(result.problem, InputError) and result.text is None and result.documents == []


# --- progress ---

def told(*paths, **options):
    seen = []
    result = make(*paths, progress=seen.append, **options)
    return result, seen


def test_progress_names_the_document_and_the_page(make_pdf):
    _, seen = told(make_pdf("1.pdf", caparra_page([GOOD])), make_pdf("2.pdf", lab_page(), scanned_page(), lab_page()))
    assert [(p.document, p.stage) for p in seen[:4]] == [(1, READING), (1, WAITING), (2, READING), (2, WAITING)]
    assert [(p.document, p.stage, p.status) for p in seen[4:7]] == [
        (1, READING, ""), (1, WAITING, ""), (1, DONE, "Transcribed")]
    assert [(p.document, p.stage, p.page, p.pages) for p in seen if p.stage == ASKING] == [
        (2, ASKING, 0, 3), (2, ASKING, 1, 3), (2, ASKING, 3, 3)]  # page 2 has no text to ask about
    assert seen[-1].document == 2 and seen[-1].stage == DONE and "1 item not read" in seen[-1].status


@pytest.mark.parametrize("fake", [{}, {"down": True}])
def test_every_document_ends_as_done(files, fake):
    result, seen = told(*files, fake=FakeModel(**fake))
    last = {p.document: p for p in seen}
    assert sorted(last) == list(range(1, len(files) + 1)) and {p.stage for p in last.values()} == {DONE}
    assert all(d.row.status.startswith(last[n].status) for n, d in enumerate(result.documents, 1))


def test_an_error_of_the_caller_is_not_hidden(files):
    """A full disk, for example, while the progress is written down."""
    def full(progress):
        raise OSError("no space left")
    with pytest.raises(OSError, match="no space left"):
        make(*files, progress=full)


# --- stopping ---

def stopped_after(asked, paths, fake):
    """A run that is told to stop the time `stop` is asked after this many."""
    count = []

    def stop():
        count.append(1)
        return len(count) > asked
    return make(*paths, fake=fake, stop=stop), len(count)


def test_it_can_be_stopped_at_any_point_and_gives_nothing(files):
    files = files[:5]
    _, asked = stopped_after(10 ** 6, files, FakeModel())
    assert asked > 2 * len(files)
    for n in range(asked):
        result, times = stopped_after(n, files, FakeModel())
        assert isinstance(result.problem, Stopped) and result.text is None
        assert result.documents == result.patients == result.scans == result.unfinished == []
        assert times == n + 1  # nothing is asked again after a yes
    assert stopped_after(asked, files, FakeModel())[0].text


class StopsDuringAnswer(FakeModel):
    """Stop is asked for while the model is at this question."""
    def __init__(self, question, **options):
        super().__init__(**options)
        self.question, self.stop = question, False

    def handler(self, request):
        answer = super().handler(request)
        self.stop = self.stop or len(self.chat_bodies) == self.question
        return answer


@pytest.mark.parametrize("question, replies", [
    (1, {}),                           # the kind of document: its pages are not asked about
    (1, {"replies": ["nonsense"]}),    # the second try is not made
    (2, {}),                           # a page: the next one is not asked about
    (2, {"lab_replies": ["nonsense"]}),
    (3, {}),                           # the last question of the document
])
def test_nothing_more_is_asked_after_the_answer_in_progress(make_pdf, question, replies):
    fake = StopsDuringAnswer(question, **replies)
    result = make(make_pdf("1.pdf", lab_page(), lab_page()), make_pdf("2.pdf"), fake=fake, stop=lambda: fake.stop)
    assert isinstance(result.problem, Stopped) and len(fake.chat_bodies) == question


def test_stopping_at_the_last_answer_still_gives_nothing(make_pdf):
    fake = StopsDuringAnswer(2)
    result = make(make_pdf("1.pdf"), fake=fake, stop=lambda: fake.stop)
    assert isinstance(result.problem, Stopped) and len(fake.chat_bodies) == 2


# --- the lock ---

def test_the_lock_is_held_while_a_pdf_is_open_and_at_no_other_time(files, monkeypatch):
    lock, opened = threading.Lock(), []

    def watch(module, name):
        real = getattr(module, name)

        def watched(path):
            opened.append((name, lock.locked()))
            return real(path)
        monkeypatch.setattr(module, name, watched)
    watch(pdftext, "read_pdf")
    watch(classify, "read_with_template")

    class Model(FakeModel):
        def handler(self, request):
            assert not lock.locked()  # Compare can draw a page meanwhile
            return super().handler(request)

    def free(*_):
        assert not lock.locked()
        return False
    result = make(*files, fake=Model(), lock=lock, progress=free, stop=free)
    assert result.text and not lock.locked()
    assert [held for _, held in opened] == [True] * len(opened)
    assert {name for name, _ in opened} == {"read_pdf", "read_with_template"}


def test_the_lock_is_let_go_when_something_goes_wrong(make_pdf, monkeypatch):
    lock = threading.Lock()
    monkeypatch.setattr(pdftext, "read_pdf", lambda path: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        make(make_pdf("1.pdf"), lock=lock)
    assert not lock.locked()
