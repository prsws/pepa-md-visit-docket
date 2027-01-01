"""Choose and Working: adding sources, their order, the limits, the one worker,
progress and Cancel. Invented files and a fake model only."""
import datetime
import errno
import io
import json
import re
import sqlite3
import threading
import time

import httpx
import pytest

from caparra_pages import caparra_page
from conftest import CLASSIFY_LAB, FakeModel, lab_page, local_resolver, scanned_page
from md_visit_docket import pdftext
from md_visit_docket import run as joint
from md_visit_docket.collect import natural_key
from md_visit_docket.gui import app as gui
from md_visit_docket.gui import runs as gui_runs
from md_visit_docket.gui import worker as gui_worker
from md_visit_docket.gui.runs import CHOOSING, IDLE, READING, REVIEW, STOPPING, WAITING, NoRun
from md_visit_docket.gui.worker import Model, Worker
from md_visit_docket.pdftext import count_pages
from md_visit_docket.run import Source, make_docket
from test_gui_shell import HOST, PORT, Browser, clock, files_left, runs  # noqa: F401
from test_lab_plaza_caparra import GOOD

ENDPOINT = "http://192.168.10.5:7999/v1"
HTML = '<img src=x onerror="alert(1)">&{{7*7}}.pdf'


class Gui:
    """The application with a fake model. Nothing is read until a test says so."""

    def __init__(self, runs, fake=None, name="test-model", resolve=local_resolver, http=None):
        self.runs, self.fake = runs, fake or FakeModel()
        self.worker = Worker(runs, Model(ENDPOINT, name, http or self.fake.client(), resolve))
        self.app = gui.create_app(runs, PORT, self.worker)

    def browser(self):
        return Person(self)


class Person(Browser):
    def __init__(self, made):
        super().__init__(made.app, address="127.0.0.1")
        self.gui = made
        self.get("/")

    def check(self, name, size):
        return self.post("/files/check", data={"name": name, "size": size}, Accept="text/plain")

    def send(self, name, content=b"%PDF-1.4 broken"):
        return self.post("/files", data={"name": name, "file": (io.BytesIO(content), "file")}, Accept="text/plain")

    @property
    def run(self):
        return self.gui.runs.open(self.client.get_cookie(gui.COOKIE, domain="localhost").value)

    @property
    def names(self):
        return [d["name"] for d in self.run.documents]

    def number(self, name):
        return next(d["id"] for d in self.run.documents if d["name"] == name)

    def read(self, **options):
        answer = self.post("/read", data=options, HX_Request="true")
        assert answer.status_code == 200, answer.text
        return answer

    def read_all(self, **options):
        self.read(**options)
        self.gui.worker.read(self.run)
        return self.run


@pytest.fixture
def made(runs):
    return Gui(runs)


@pytest.fixture
def person(made):
    return made.browser()


@pytest.fixture
def lab(make_pdf):
    return make_pdf("lab.pdf", caparra_page([GOOD])).read_bytes()


@pytest.fixture
def other_lab(make_pdf):
    """It needs the model, one question for its kind and one for its page."""
    return make_pdf("other.pdf").read_bytes()


def refused(answer, *words):
    assert answer.status_code == 422 and answer.content_type.startswith("text/plain")
    assert all(w in answer.text for w in words), answer.text
    return True


# --- adding sources ---

def test_the_first_file_makes_the_run(person, runs, tmp_path):
    assert files_left(tmp_path) == ["lock"] and "Add a source first" in person.get("/").text
    answer = person.send("a.pdf", b"%PDF invented")
    cookie = answer.headers["Set-Cookie"]
    assert answer.status_code == 204 and "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert (person.run.folder / "001").read_bytes() == b"%PDF invented"
    person.send("b.pdf")
    assert person.names == ["a.pdf", "b.pdf"] and len(runs._folders()) == 1
    page = person.get("/").text
    assert "2 sources" in page and "disabled" not in page and "Finish" in page


def test_a_name_is_only_text(person, runs, tmp_path):
    for name in (HTML, "../../etc/x.pdf", "a\\b.pdf", "é ñ.PDF", "{name}.pdf", "%s%n.pdf"):
        assert person.send(name).status_code == 204
    assert sorted(p.name for p in person.run.folder.iterdir()) == ["001", "002", "003", "004", "005", "006", "run.sqlite"]
    assert "x.pdf" in person.names and HTML in person.names
    page = person.get("/").text
    assert "<img" not in page and "&lt;img src=x" in page and "{{7*7}}" in page
    answer = person.check("<b>.txt", 1)
    assert refused(answer, "<b>.txt") and answer.headers["X-Content-Type-Options"] == "nosniff"
    for path in runs.folder.rglob("*"):
        assert path.stat().st_mode & 0o077 == 0 or path.parent != runs.folder  # the run's folder is closed


def test_they_are_sorted_until_one_is_moved(person):
    for name in ("10-x.pdf", "2-x.pdf", "B.pdf", "a.pdf"):
        person.send(name)
    assert person.names == ["2-x.pdf", "10-x.pdf", "a.pdf", "B.pdf"]
    person.post(f"/files/{person.number('B.pdf')}/up")
    person.send("1-x.pdf")
    assert person.names == ["2-x.pdf", "10-x.pdf", "B.pdf", "a.pdf", "1-x.pdf"]
    person.post(f"/files/{person.number('2-x.pdf')}/up")
    person.post(f"/files/{person.number('1-x.pdf')}/down")
    person.post(f"/files/{person.number('2-x.pdf')}/down")
    assert person.names == ["10-x.pdf", "2-x.pdf", "B.pdf", "a.pdf", "1-x.pdf"]
    assert [d["position"] for d in person.run.documents] == [1, 2, 3, 4, 5]


def test_removing_one_deletes_its_copy_and_its_number_is_not_used_again(person):
    for name in ("a.pdf", "b.pdf"):
        person.send(name)
    answer = person.post(f"/files/{person.number('b.pdf')}/remove")
    assert "1 source," in answer.text and not (person.run.folder / "002").exists()
    person.send("c.pdf")
    assert (person.run.folder / "003").exists() and person.names == ["a.pdf", "c.pdf"]
    assert person.post("/files/99/remove").status_code == 200 and person.post("/files/1/else").status_code == 404


def test_a_name_with_a_raised_number_can_be_sorted():
    assert sorted(["²3.pdf", "²1.pdf"], key=natural_key) == ["²1.pdf", "²3.pdf"]


@pytest.mark.parametrize("name", ["a.txt", "a.pdf.exe", "pdf", "a.docx"])
def test_another_format_is_refused(person, runs, name):
    assert refused(person.check(name, 1), name, "PDF") and refused(person.send(name), name, "PDF")
    assert runs._folders() == []


def test_a_file_too_big(person, runs, monkeypatch):
    assert refused(person.check("big.pdf", 50_000_001), "big.pdf", "50 MB")
    assert person.check("big.pdf", 50_000_000).status_code == 204
    monkeypatch.setattr(gui_runs, "MOST_FILE_BYTES", 10)
    assert refused(person.send("big.pdf", b"x" * 11), "big.pdf") and runs._folders() == []
    assert person.send("fits.pdf", b"x" * 10).status_code == 204
    assert refused(person.send("big.pdf", b"x" * 11), "big.pdf") and files_in(person) == ["001", "run.sqlite"]


def files_in(person):
    return sorted(p.name for p in person.run.folder.iterdir())


def test_a_request_above_everything_is_refused(made, person):
    made.app.config["MAX_CONTENT_LENGTH"] = 1000
    answer = person.send("big.pdf", b"x" * 2000)
    assert answer.status_code == 413 and "too big" in answer.text and "Content-Security-Policy" in answer.headers


def test_too_many_files_or_too_much_in_all(person, monkeypatch):
    monkeypatch.setattr(gui_runs, "MOST_FILES", 2)
    for name in ("a.pdf", "b.pdf"):
        person.send(name)
    assert refused(person.check("c.pdf", 1), "c.pdf", "2 sources") and refused(person.send("c.pdf"), "c.pdf", "2 sources")
    monkeypatch.setattr(gui_runs, "MOST_FILES", 50)
    assert refused(person.check("c.pdf", 300_000_000), "c.pdf") is True
    monkeypatch.setattr(gui_runs, "MOST_FILE_BYTES", 400_000_000)
    assert refused(person.check("c.pdf", 300_000_000), "c.pdf", "300 MB") and person.names == ["a.pdf", "b.pdf"]


def test_the_limits_are_the_ones_decided():
    assert (gui_runs.MOST_FILES, gui_runs.MOST_FILE_BYTES, gui_runs.MOST_RUN_BYTES, gui_runs.MOST_PAGES) == \
        (50, 50_000_000, 300_000_000, 500)


def test_too_many_pages(person, make_pdf, monkeypatch):
    monkeypatch.setattr(gui, "MOST_PAGES", 3)
    for name in ("a.pdf", "b.pdf"):
        person.send(name, make_pdf(name, lab_page(), lab_page()).read_bytes())
    answer = person.post("/read", HX_Request="true")
    assert answer.status_code == 422 and "4 pages" in answer.text and "limit is 3" in answer.text
    assert answer.headers["HX-Retarget"] == "#problem" and person.run.stage == CHOOSING
    person.post(f"/files/{person.number('a.pdf')}/remove")
    person.read()


def test_pages_of_a_file_that_cannot_be_opened_are_not_counted(tmp_path, make_encrypted_pdf, make_pdf):
    (tmp_path / "bad.pdf").write_bytes(b"broken")
    assert count_pages(tmp_path / "bad.pdf") == count_pages(make_encrypted_pdf("x.pdf", "secret", "owner")) == 0
    assert count_pages(make_pdf("two.pdf", lab_page(), lab_page())) == 2


def test_more_runs_than_the_limit(made, person, runs, monkeypatch):
    monkeypatch.setattr(gui_runs, "MOST_RUNS", 1)
    runs.create()
    assert refused(person.send("a.pdf"), "already holds")


def test_a_browser_that_refuses_cookies(made, runs):
    stranger = Browser(made.app)
    for path, data in (("/files/check", {"name": "a.pdf", "size": 1}),
                       ("/files", {"name": "a.pdf", "file": (io.BytesIO(b"x"), "file")})):
        assert refused(stranger.post(path, data=data, Accept="text/plain"), "cookies")
    assert runs._folders() == []


def test_a_file_sent_to_a_run_that_was_deleted(person, runs):
    person.send("a.pdf")
    runs.delete(person.run)
    assert person.check("b.pdf", 1).status_code == person.send("b.pdf").status_code == 404
    assert runs._folders() == []  # it does not start another one in silence


def test_a_full_disk_while_a_file_is_sent(person, monkeypatch):
    person.send("a.pdf")

    def full(*_):
        raise OSError(errno.ENOSPC, "No space left on device", "/a/private/path")
    monkeypatch.setattr("werkzeug.datastructures.FileStorage.save", full)
    answer = person.send("b.pdf")
    assert answer.status_code == 507 and answer.text == "The Mac's disk is full." and person.names == ["a.pdf"]


def test_another_error_while_a_file_is_sent_says_nothing_of_it(person, monkeypatch, capsys):
    def fails(*_):
        raise OSError(errno.EIO, "PRIVATE", "/a/private/path")
    monkeypatch.setattr("werkzeug.datastructures.FileStorage.save", fails)
    answer = person.send("b.pdf")
    assert answer.status_code == 500 and "PRIVATE" not in answer.text + "".join(capsys.readouterr())


@pytest.mark.parametrize("data", [{}, {"name": "a.pdf"}, {"name": "/", "size": "1"}, {"name": "a.pdf", "size": "x"}])
def test_a_request_with_something_missing(person, data):
    assert person.post("/files/check", data=data).status_code == 400
    assert person.post("/files", data=data).status_code == 400


def test_without_the_key_nothing_of_a_run_is_reached(made, person):
    person.send("a.pdf")
    stranger = made.browser()
    answers = [stranger.get(p) for p in ("/screen", "/files")]
    answers += [stranger.post(p) for p in ("/files/1/up", "/files/1/remove", "/read", "/cancel")]
    assert all(a.status_code == 404 and "a.pdf" not in a.text for a in answers) and person.names == ["a.pdf"]


# --- options and the model's state ---

def test_the_options_reach_the_docket_and_stay(person, lab):
    person.send("lab.pdf", lab)
    run = person.read_all(visit_date="2031-03-10", findings="on")
    assert run.state["docket"].startswith("# Visit docket \u2014 2031-03-10") and run.state["findings"] == 1
    person.post("/read")  # "Run again" has no options to send
    assert run.state["visit_date"] == "2031-03-10"
    person.post("/cancel")
    page = person.get("/").text
    assert 'value="2031-03-10"' in page and "checked" in page


@pytest.mark.parametrize("date", ["2031-02-30", "20310310", "2031-W10-1", "soon", "2031-03-10 "])
def test_a_date_that_is_not_one(person, date):
    person.send("a.pdf")
    answer = person.post("/read", data={"visit_date": date}, HX_Request="true")
    assert answer.status_code == 422 and "not a date" in answer.text and person.run.stage == CHOOSING


def elsewhere(host, port):
    return [(2, 1, 6, "", ("8.8.8.8", port))]


@pytest.mark.parametrize("options, words", [
    ({}, "Model: test-model"), ({"name": None}, "No model was named"),
    ({"fake": FakeModel(models=["another"])}, "does not have the model test-model"),
    ({"fake": FakeModel(down=True)}, "cannot be reached"),
    ({"resolve": elsewhere}, "not on the local network")])
def test_the_models_state(runs, options, words):
    person = Gui(runs, **options).browser()
    assert words not in person.get("/").text  # the page does not wait for it
    answer = person.get("/model").text
    assert words in answer and ENDPOINT not in answer
    assert ("can still be read" in answer) == (words not in ("Model: test-model", "not on the local network"))


# --- reading ---

def test_nothing_to_read(person, runs):
    key, run = runs.create()
    person.has(key)
    answer = person.post("/read", HX_Request="true")
    assert answer.status_code == 422 and "Add a source" in answer.text


def test_the_docket_is_the_one_of_the_joint_function(person, made, clock, tmp_path, lab, other_lab, make_pdf):
    files = {"2.pdf": lab, "10.pdf": other_lab, "scan.pdf": make_pdf("s.pdf", scanned_page()).read_bytes(),
             "bad.pdf": b"broken", "z.pdf": lab, HTML: other_lab + b"\n"}
    paths = {}
    for i, (name, content) in enumerate(files.items()):
        person.send(name, content)
        paths[name] = tmp_path / f"own{i}"
        paths[name].write_bytes(content)
    run = person.read_all(findings="on")
    expected = make_docket([Source(paths[n], n) for n in person.names], now=datetime.datetime.fromtimestamp(clock()),
                           endpoint=ENDPOINT, model="test-model", findings=True, http=FakeModel().client(),
                           resolve=local_resolver)
    assert run.state["docket"] == expected.text and run.state["problem"] is None and run.stage == REVIEW
    assert [d["status"]["code"] for d in run.documents] == [d.row.status.code for d in expected.documents]
    assert all((run.folder / f"{d['id']:03d}").read_bytes() == files[d["name"]] for d in run.documents)
    page = person.get("/").text
    for words in ("no text layer (scanned)", "could not be opened (not a PDF, or damaged)", "the same file as document"):
        assert words in page
    assert "<img" not in page


def test_two_files_with_the_same_name(person, lab, other_lab):
    person.send("labs.pdf", lab)
    person.send("labs.pdf", other_lab)
    run = person.read_all()
    assert "labs.pdf (document 2)" in run.state["docket"] and len(run.documents) == 2
    assert [d["status"]["code"] for d in run.documents] == ["transcribed", "transcribed"]


def test_progress_says_the_document_and_the_page(person, made, make_pdf, lab, monkeypatch):
    person.send("1.pdf", lab)
    person.send("2.pdf", make_pdf("2.pdf", lab_page(), lab_page()).read_bytes())
    seen = []
    real = gui_runs.Run.report

    def report(run, *what):
        real(run, *what)
        seen.append(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", person.get("/screen").text)))
    monkeypatch.setattr(gui_runs.Run, "report", report)
    answer = person.read()
    assert 'hx-trigger="every 2s"' in answer.text and "can be closed" in answer.text and "0 of 2 done" in answer.text
    made.worker.read(person.run)
    text = "\n".join(seen)
    for words in ("1 1.pdf Reading", "1 of 2 done", "2 2.pdf Asking the model what kind", "2 2.pdf Asking the model (page 1 of 2)",
                  "2 2.pdf Asking the model (page 2 of 2)", "2 of 2 done", "1 1.pdf Transcribed"):
        assert words in text
    over = person.get("/screen").text
    assert "every 2s" not in over and "The reading ended" in over


@pytest.mark.parametrize("options, problem", [
    ({"name": None}, "model_not_named"), ({"fake": FakeModel(models=["another"])}, "model_not_served"),
    ({"fake": FakeModel(down=True)}, "model_unreachable")])
def test_the_model_is_missing(runs, options, problem, lab, other_lab):
    person = Gui(runs, **options).browser()
    person.send("other.pdf", other_lab)
    run = person.read_all()
    assert run.state["problem"] == problem and run.state["docket"] is None
    page = person.get("/").text
    assert "There is no docket to save" in page and "Run again" in page and "needs the model" in page
    person.post("/finish")
    person = Gui(runs, **options).browser()  # and with something that does not need it
    person.send("lab.pdf", lab)
    person.send("other.pdf", other_lab)
    run = person.read_all()
    assert run.state["problem"] is None and "needs the model" in run.state["docket"]


def test_only_files_that_cannot_be_opened(person):
    person.send("a.pdf")
    run = person.read_all()
    assert run.state["problem"] == "none_opened" and "None of the sources could be opened" in person.get("/").text


def test_the_endpoint_is_checked_again_before_each_run(runs, lab):
    made = Gui(runs, resolve=elsewhere)
    person = made.browser()
    person.send("lab.pdf", lab)
    run = person.read_all()
    assert run.state["problem"] == "model_not_local" and run.state["docket"] is None and made.fake.requests == []


def test_run_again_reads_from_the_start(runs, other_lab):
    fake = FakeModel(down=True)
    person = Gui(runs, fake).browser()
    person.send("other.pdf", other_lab)
    person.read_all()
    fake.down = False
    answer = person.post("/read")
    assert "needs the model" not in answer.text and person.run.state["problem"] is None
    person.gui.worker.read(person.run)
    assert person.run.state["docket"]


def test_the_sources_cannot_change_while_they_are_read(person):
    person.send("a.pdf")
    person.read()
    assert refused(person.check("b.pdf", 1), "cannot be changed") and refused(person.send("b.pdf"), "cannot be changed")
    for path in ("/files/1/up", "/files/1/remove", "/read"):
        assert person.post(path).status_code == 422
    assert files_in(person) == ["001", "run.sqlite"]


# --- cancel, finish and two runs ---

class SlowModel(FakeModel):
    """It answers a question to copy a page only when the test lets it."""

    def __init__(self, **options):
        super().__init__(**options)
        self.asked, self.go_on = threading.Event(), threading.Event()

    def handler(self, request):
        if b"You are copying lab results" in request.content:
            self.asked.set()
            assert self.go_on.wait(10)
        return super().handler(request)


def until(condition):
    for _ in range(500):
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("it did not happen")


@pytest.fixture
def slow(runs):
    made = Gui(runs, SlowModel())
    made.worker.start()
    yield made
    made.fake.go_on.set()
    made.worker.leave()
    made.worker.wait(10)


def test_cancel_during_an_answer(slow, other_lab, make_pdf):
    person = slow.browser()
    person.send("1.pdf", make_pdf("1.pdf", caparra_page([GOOD])).read_bytes())
    person.send("2.pdf", make_pdf("2.pdf", lab_page(), lab_page()).read_bytes())
    person.read(visit_date="2031-03-10")
    assert slow.fake.asked.wait(10)
    answer = person.post("/cancel")
    assert "Stopping" in answer.text and "up to 10 minutes" in answer.text and "Cancel<" not in answer.text
    assert person.run.stage == STOPPING
    slow.fake.go_on.set()
    until(lambda: person.run.stage == CHOOSING)
    page = person.get("/screen").text
    assert "1.pdf" in page and "2.pdf" in page and "Transcribed" not in page and "every 2s" not in page
    assert person.run.state["docket"] is None and all(d["status"] is None for d in person.run.documents)
    assert len(slow.fake.lab_bodies) == 1  # the second page was not asked about
    person.read()
    until(lambda: person.run.stage == REVIEW)
    assert person.run.state["docket"]


def test_cancel_during_a_document(person, made, lab, monkeypatch):
    person.send("1.pdf", lab)
    person.send("2.pdf", lab + b"\n")
    real = gui_runs.Run.report
    monkeypatch.setattr(gui_runs.Run, "report", lambda run, *what: (real(run, *what), person.post("/cancel"))[0])
    run = person.read_all()
    assert run.stage == CHOOSING and run.state["docket"] is None and person.names == ["1.pdf", "2.pdf"]


def test_cancel_as_the_reading_ends(person, made, lab, monkeypatch):
    person.send("1.pdf", lab)
    real = gui_worker.make_docket

    def ends(*args, **options):
        result = real(*args, **options)
        person.post("/cancel")
        return result
    monkeypatch.setattr(gui_worker, "make_docket", ends)
    run = person.read_all()
    assert run.stage == CHOOSING and run.state["docket"] is None


def test_cancel_while_waiting(person, made, lab):
    person.send("1.pdf", lab)
    person.read()
    assert "Read the documents" in person.post("/cancel").text and person.run.stage == CHOOSING
    made.worker.read(person.run)  # its turn comes, and it is passed over
    assert person.run.stage == CHOOSING


def test_finish_during_an_answer(slow, other_lab, tmp_path):
    person = slow.browser()
    person.send("1.pdf", other_lab)
    person.read()
    assert slow.fake.asked.wait(10)
    answer = person.post("/finish", data={"sure": "1"})
    assert answer.status_code == 200 and "everything will be deleted" in answer.text and "HX-Refresh" not in answer.headers
    slow.fake.go_on.set()
    until(lambda: files_left(tmp_path) == ["lock"])
    assert person.get("/screen").headers["HX-Refresh"] == "true" and "no run to show" in person.get("/").text


def test_finish_at_any_other_moment_deletes_at_once(person, lab, tmp_path):
    person.send("1.pdf", lab)
    person.read()
    assert person.run.stage == WAITING and person.post("/finish", data={"sure": "1"}).headers["HX-Refresh"] == "true"
    assert files_left(tmp_path) == ["lock"]


def test_a_second_run_waits_and_neither_sees_the_other(slow, other_lab, lab):
    first, second = slow.browser(), slow.browser()
    first.send("first.pdf", other_lab)
    second.send("second.pdf", lab)
    first.read()
    assert slow.fake.asked.wait(10)
    second.read()
    page = second.get("/screen").text
    assert "Waiting for another run to end" in page and "first.pdf" not in page and "1 of" not in page
    assert "second.pdf" not in first.get("/screen").text and "another run" not in first.get("/screen").text
    assert second.run.stage == WAITING
    assert not slow.worker.pdf.locked()  # so that Compare can draw a page while the model answers
    slow.fake.go_on.set()
    until(lambda: second.run.stage == REVIEW)
    assert first.run.stage == REVIEW and "first.pdf" not in second.run.state["docket"]


def test_the_pdf_library_is_used_only_with_the_lock(person, made, lab, other_lab, monkeypatch):
    held = []
    for module, name in ((pdftext, "read_pdf"), (joint, "process_without_model")):
        real = getattr(module, name)
        monkeypatch.setattr(module, name, lambda *a, real=real: (held.append(made.worker.pdf.locked()), real(*a))[1])
    person.send("1.pdf", lab)
    person.send("2.pdf", other_lab)
    person.read_all()
    assert held == [True] * 4 and not made.worker.pdf.locked()


def test_a_long_reading_goes_on_with_the_window_closed(slow, clock, runs, other_lab):
    person = slow.browser()
    person.send("1.pdf", other_lab)
    person.read()
    assert slow.fake.asked.wait(10)
    clock.now += 3 * IDLE
    runs.delete_old()
    slow.fake.go_on.set()
    until(lambda: person.run.stage == REVIEW)
    clock.now += IDLE - 1
    for _ in range(3):
        assert person.get("/screen").status_code == 200  # the page by itself is not use
    clock.now += 1
    assert person.get("/screen").status_code == 404


# --- when it fails ---

def test_an_error_in_the_reading(person, made, lab, monkeypatch, capsys):
    person.send("1.pdf", lab)

    def fails(*_, **__):
        raise ValueError("PRIVATE NAME")
    monkeypatch.setattr(gui_worker, "make_docket", fails)
    run = person.read_all()
    assert run.state["problem"] == "error" and "something failed" in person.get("/").text and "Not read" in person.get("/").text
    assert capsys.readouterr().err == "md-visit-docket-gui: the reading failed: ValueError\n"
    monkeypatch.undo()


def full_error():
    error = sqlite3.OperationalError("database or disk is full")
    error.sqlite_errorcode = sqlite3.SQLITE_FULL
    return error


@pytest.mark.parametrize("writes_again", [True, False])
def test_a_full_disk_while_reading(person, made, clock, runs, lab, monkeypatch, tmp_path, writes_again):
    person.send("1.pdf", lab)
    person.read()

    def full(*_, **__):
        raise full_error()
    with monkeypatch.context() as patch:
        patch.setattr(gui_runs.Run, "report", full)
        if not writes_again:
            patch.setattr(gui_runs.Run, "end", full)
        made.worker.read(person.run)
    assert person.run.stage == REVIEW and "disk is full" in person.get("/").text
    person.read_all()  # there is room again
    assert person.run.state["docket"] and "disk is full" not in person.get("/").text
    with monkeypatch.context() as patch:
        patch.setattr(gui_runs.Run, "report", full)
        patch.setattr(gui_runs.Run, "end", full)
        person.read_all()
    if writes_again:
        clock.now += IDLE
        runs.delete_old()  # it does not stay forever
    else:
        assert person.post("/finish", data={"sure": "1"}).headers["HX-Refresh"] == "true"
    assert files_left(tmp_path) == ["lock"]


def test_the_worker_goes_on_after_a_run_that_fails_or_is_deleted(slow, runs, lab, monkeypatch):
    slow.fake.go_on.set()
    gone, person = slow.browser(), slow.browser()
    gone.send("1.pdf", lab)
    run = gone.run
    runs.delete(run)
    slow.worker.put(run)
    person.send("2.pdf", lab)
    person.read()
    until(lambda: person.run.stage == REVIEW)
    with pytest.raises(NoRun):
        run.state


def test_stopping_the_gui_during_an_answer_deletes_everything(slow, runs, other_lab, tmp_path):
    person = slow.browser()
    person.send("1.pdf", other_lab)
    person.read()
    assert slow.fake.asked.wait(10)
    slow.worker.leave()
    runs.delete_all()
    assert files_left(tmp_path) == ["lock"]
    slow.fake.go_on.set()
    slow.worker.wait(10)
    assert files_left(tmp_path) == ["lock"] and not slow.worker._thread.is_alive()


def test_nothing_private_is_printed_or_put_in_an_address(person, made, capfd, other_lab):
    person.send("PRIVATE.pdf", other_lab)
    person.read_all()
    shown = capfd.readouterr()
    assert shown.out == shown.err == ""
    page = person.get("/").text + person.get("/screen").text + person.get("/files").text
    for address in re.findall(r'(?:hx-get|hx-post|href|src|action)="([^"]*)"', page):
        assert "PRIVATE" not in address and "PERSONA" not in address


def test_the_program_decides_by_the_kind_and_never_keeps_the_text_of_an_error(person, made, runs):
    person.send("a.pdf")
    run = person.read_all()
    with run.database() as db:
        kept = json.dumps([tuple(r) for table in ("run", "document") for r in db.execute(f"select * from {table}")])
    assert str(run.folder) not in kept and ENDPOINT not in kept


def test_every_kind_of_problem_of_the_joint_function_is_known():
    assert set(joint.NO_MODEL) < set(gui_worker.PROBLEMS)
