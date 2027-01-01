"""The shell of the web GUI: who may ask, whose run it is, what every answer
carries, deletion and the words. Nothing here leaves this computer."""
import ast
import hashlib
import json
import os
import re
import signal
import sqlite3
import stat
import string
import subprocess
import sys
import time
from html.parser import HTMLParser
from pathlib import Path

import httpx
import pytest

import md_visit_docket
from conftest import local_resolver
from md_visit_docket.codes import REASONS, STATUSES, TRANSCRIBED
from md_visit_docket.gui import app as gui
from md_visit_docket.gui import runs as gui_runs
from md_visit_docket.gui import server
from md_visit_docket.gui.runs import (
    BUSY, IDLE, MOST_RUNS, READING, WARNING, AlreadyRunning, NoRun, NotDeleted, NotPrivate, Runs, TooManyRuns)
from md_visit_docket.gui.words import Words
from md_visit_docket.gui.worker import DISK_FULL, ERROR, PROBLEMS, Model, Worker

GUI = Path(md_visit_docket.__file__).parent / "gui"
PORT = 8765
HOST = f"localhost:{PORT}"


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def runs(tmp_path, clock):
    held = Runs(tmp_path, clock)
    yield held
    held.close()


@pytest.fixture
def app(runs, monkeypatch):
    monkeypatch.setattr(gui, "is_own_address", lambda text: text in ("127.0.0.1", "192.168.1.20"))
    monkeypatch.setattr(gui, "local_name", lambda: "invented-mac")
    return gui.create_app(runs, PORT, Worker(runs, Model("http://127.0.0.1:9/v1")))


class Browser:
    """One browser on one device. It keeps its own cookies."""
    def __init__(self, app, address="192.168.1.31", host=HOST):
        self.client, self.address, self.host = app.test_client(), address, host

    def ask(self, method, path, host=None, origin="own", address=None, data=None, **headers):
        host = self.host if host is None else host
        headers = {"Host": host, **{k.replace("_", "-"): v for k, v in headers.items()}}
        if origin == "own" and method == "POST":
            headers["Origin"] = f"http://{host}"
        elif origin not in ("own", None):
            headers["Origin"] = origin
        return self.client.open(path, method=method, headers=headers, data=data,
                                environ_overrides={"REMOTE_ADDR": address or self.address})

    def get(self, path, **options):
        return self.ask("GET", path, **options)

    def post(self, path, **options):
        return self.ask("POST", path, **options)

    def has(self, key):
        self.client.set_cookie(gui.COOKIE, key, domain="localhost")
        return self


@pytest.fixture
def browser(app):
    return Browser(app)


def refused(answer):
    return answer.status_code == 403 and "refused" in answer.text


# --- who may ask ---

@pytest.mark.parametrize("address", ["127.0.0.1", "192.168.1.31", "10.0.0.7", "172.16.0.1", "172.31.255.254"])
def test_this_mac_and_the_local_network_are_answered(browser, address):
    assert browser.get("/", address=address).status_code == 200


@pytest.mark.parametrize("address", ["8.8.8.8", "172.32.0.1", "100.64.0.1", "169.254.1.1", "2606:4700::1111", "", "x"])
def test_any_other_address_is_refused(browser, address):
    for path in ("/", "/time", "/static/app.js", "/not-there"):
        answer = browser.client.get(path, headers={"Host": HOST, "X-Forwarded-For": "192.168.1.31"},
                                    environ_overrides={"REMOTE_ADDR": address})
        assert refused(answer)


@pytest.mark.parametrize("host", [HOST, "LOCALHOST:8765", "127.0.0.1:8765", "192.168.1.20:8765", "Invented-Mac.local:8765"])
def test_its_own_names_are_answered(browser, host):
    assert browser.get("/", host=host).status_code == 200 and browser.post("/finish", host=host).status_code == 404


@pytest.mark.parametrize("host", [
    "", "localhost", "localhost:80", "localhost:8766", "example.com:8765", "localhost.example.com:8765",
    "invented-mac:8765", "other.local:8765", "192.168.1.21:8765", "0.0.0.0:8765", "[::1]:8765", "localhost:8765:8765",
    "localhost:8765, example.com", "user@localhost:8765"])
def test_any_other_host_is_refused(browser, host):
    assert refused(browser.get("/", host=host)) and refused(browser.post("/finish", host=host))


def test_on_port_80_browsers_leave_the_port_out(runs):
    browser = Browser(gui.create_app(runs, 80, Worker(runs, Model("http://127.0.0.1:9/v1"))), host="localhost")
    assert browser.get("/").status_code == 200 and browser.post("/finish").status_code == 404
    assert refused(browser.get("/", host="localhost:8765"))


def test_an_own_address_is_looked_up_each_time():
    assert gui.is_own_address("127.0.0.1")
    for other in ("192.0.2.1", "8.8.8.8", "0.0.0.0", "", "localhost", "0177.0.0.1", "127.1"):
        assert not gui.is_own_address(other)


@pytest.mark.parametrize("origin", [None, "", "null", "http://example.com", "https://localhost:8765", "http://localhost",
                                    "http://localhost:8766", "http://192.168.1.20:8765", "http://localhost:8765/"])
def test_a_change_from_another_site_is_refused(browser, runs, origin):
    key, _ = runs.create()
    browser.has(key)
    assert refused(browser.post("/finish", origin=origin)) and refused(browser.post("/keep", origin=origin))
    assert runs.open(key)


# --- whose run it is ---

def test_without_its_key_a_run_is_as_if_it_did_not_exist(app, runs):
    key, run = runs.create()
    other, _ = runs.create()
    assert "Finish" in Browser(app).has(key).get("/").text
    name = run.folder.name
    for wrong in (None, "", "x", name, key[:-1], key + "a", "../" + name, "\u00e9", key.swapcase()):
        stranger = Browser(app)
        if wrong is not None:
            stranger.has(wrong)
        assert "Finish" not in stranger.get("/").text
        if wrong is not None:
            stranger.has(wrong)  # the first page took it away
        for answer in (stranger.get("/time"), stranger.post("/keep"), stranger.post("/finish")):
            assert answer.status_code == 404 and "Not found." in answer.text and answer.headers["HX-Refresh"] == "true"
    Browser(app).has(other).post("/finish", data={"sure": "1"})
    assert runs.open(key) and not runs.open(other)


def test_the_key_is_long_and_only_its_fingerprint_is_kept(runs, tmp_path):
    key, run = runs.create()
    assert len(key) >= 43 and runs.create()[0] != key  # 256 bits
    assert run.folder.name == hashlib.sha256(key.encode()).hexdigest()
    for path in tmp_path.rglob("*"):
        assert key not in path.name and (path.is_dir() or key.encode() not in path.read_bytes())


def test_the_cookie(app, runs):
    with app.test_request_context():
        cookie = gui.give_key(app.response_class(), runs.create()[0]).headers["Set-Cookie"]
    assert {"HttpOnly", "SameSite=Strict", "Path=/", "Max-Age=86400"} <= set(cookie.split("; "))
    assert "Secure" not in cookie and "Domain" not in cookie


def test_a_browser_that_lost_its_run_is_told_once(browser, runs):
    assert "no run to show" not in browser.get("/").text
    key, run = runs.create()
    browser.has(key)
    runs.delete(run)
    assert "no run to show" in browser.get("/").text and "no run to show" not in browser.get("/").text


def test_no_more_runs_than_the_limit(runs):
    made = [runs.create() for _ in range(MOST_RUNS)]
    with pytest.raises(TooManyRuns):
        runs.create()
    runs.delete(made[0][1])
    assert runs.create()


# --- what every answer carries ---

def answers(browser, runs):
    browser.has(runs.create()[0])
    yield from (browser.get(p) for p in ("/", "/time", "/static/app.js", "/static/app.css", "/static/not-there",
                                         "/not-there", "/finish", "/static/../app.py"))
    yield from (browser.get("/", host="example.com"), browser.get("/", address="8.8.8.8"), browser.ask("PUT", "/"),
                browser.ask("HEAD", "/"), browser.post("/keep"), browser.post("/finish"), browser.post("/keep"))


def test_every_answer_has_the_headers(browser, runs):
    for answer in answers(browser, runs):
        policy = dict(part.strip().partition(" ")[::2] for part in answer.headers["Content-Security-Policy"].split(";"))
        assert policy == {"default-src": "'none'", "script-src": "'self'", "style-src": "'self'",
                          "img-src": "'self' data:", "connect-src": "'self'", "form-action": "'self'",
                          "base-uri": "'none'", "frame-ancestors": "'none'"}
        assert answer.headers["X-Content-Type-Options"] == "nosniff"
        assert answer.headers["Referrer-Policy"] == "no-referrer"
        if answer.request.path.startswith("/static/") and answer.status_code == 200:
            assert answer.headers["Cache-Control"] == "no-cache"
        else:
            assert answer.headers["Cache-Control"] == "no-store"


def test_an_error_inside_shows_only_its_kind(app, browser, capsys):
    @app.get("/fails")
    def fails():
        raise ValueError("PRIVATE NAME")
    answer = browser.get("/fails")
    shown = capsys.readouterr()
    assert answer.status_code == 500 and "PRIVATE" not in answer.text and "no-store" in answer.headers["Cache-Control"]
    assert shown.out == "" and shown.err == "md-visit-docket-gui: error: ValueError\n"


def test_an_error_answer_to_htmx_is_a_piece_and_not_a_page(browser):
    assert browser.get("/not-there", HX_Request="true").text.strip() == '<p role="alert">Not found.</p>'


class Page(HTMLParser):
    """What a page asks for, and its scripts and styles."""
    def __init__(self, text):
        super().__init__()
        self.asked, self.tags, self.attributes = [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self.attributes += [name for name, _ in attrs]
        self.asked += [value for name, value in attrs
                       if name in ("src", "href", "action", "hx-get", "hx-post", "srcset", "data", "poster")]


def test_no_page_asks_another_host_or_holds_a_script(browser, runs, clock):
    browser.has(runs.create()[0])
    texts = [browser.get("/").text, browser.get("/not-there").text]
    clock.now += IDLE - 60
    texts.append(browser.get("/time").text)
    for text in texts:
        page = Page(text)
        assert "form" not in [tag for tag, _ in page.tags]  # browsers would send it without its origin
        assert all(a.startswith("/") and not a.startswith("//") or a == "data:," for a in page.asked)
        assert not [a for a in page.attributes if a == "style" or a.startswith(("on", "hx-on"))]
        assert all(attrs.get("src") for tag, attrs in page.tags if tag == "script")
        assert "style" not in [tag for tag, _ in page.tags] and "js:" not in text
    assert 'translate="no"' in texts[0] and "notranslate" in texts[0]
    for sheet in ("app.css", "pico-2.1.1.min.css"):
        text = (GUI / "static" / sheet).read_text()
        assert "@import" not in text and all(u.startswith("data:") for u in re.findall(r"url\(['\"]?([^)]*)", text))


@pytest.mark.parametrize("name, sha256", [
    ("htmx-4.0.2.min.js", "fd25ba3fe5e44768756f23862a6daa4f928192199a121e825e882e719bc8aabd"),
    ("pico-2.1.1.min.css", "fbc9a63fc9fc9f72d12fd7fc9806e11fa9f77ae4f9cad146b27003a1119ba3db")])
def test_the_copies_in_the_package_are_the_published_ones(browser, name, sha256):
    assert hashlib.sha256((GUI / "static" / name).read_bytes()).hexdigest() == sha256
    assert browser.get(f"/static/{name}").status_code == 200 and name in browser.get("/").text
    assert (GUI / "static" / f"{name.split('-')[0]}-LICENSE.txt").exists()


def test_everything_that_is_not_python_is_in_the_package_list():
    import tomllib
    listed = tomllib.loads((GUI.parents[2] / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]
    found = {p for pattern in listed["md_visit_docket.gui"] for p in GUI.glob(pattern)}
    assert found == {p for p in GUI.rglob("*") if p.is_file() and p.suffix not in (".py", ".pyc")}


# --- deletion ---

def files_left(folder):
    return sorted(p.name for p in (folder / gui_runs.NAME).rglob("*"))


def test_finish_deletes_the_run_and_its_cookie(browser, runs, tmp_path):
    key, run = runs.create()
    (run.folder / "001").write_bytes(b"an uploaded copy")
    answer = browser.has(key).post("/finish", data={"sure": "1"})
    assert answer.status_code == 200 and answer.headers["HX-Refresh"] == "true" and answer.text == ""
    assert "Max-Age=0" in answer.headers["Set-Cookie"] and files_left(tmp_path) == ["lock"]


def test_two_hours_without_use(browser, runs, clock, tmp_path):
    key, _ = runs.create()
    browser.has(key)
    for _ in range(3):  # each page opened starts them again
        clock.now += IDLE - 1
        assert "Finish" in browser.get("/").text
    for _ in range(10):  # an open page that asks by itself does not
        clock.now += IDLE / 10
        answer = browser.get("/time", HX_Request="true")
    assert answer.headers["HX-Refresh"] == "true" and files_left(tmp_path) == ["lock"]
    assert "no run to show" in browser.get("/").text


def test_it_is_deleted_also_with_no_page_open(runs, clock, tmp_path):
    runs.create()
    clock.now += IDLE - 1
    runs.delete_old()
    assert len(files_left(tmp_path)) == 3
    clock.now += 1
    runs.delete_old()
    assert files_left(tmp_path) == ["lock"]


def test_the_warning_and_keep_it(browser, runs, clock):
    browser.has(runs.create()[0])
    clock.now += IDLE - WARNING - 1
    assert browser.get("/time").text.strip() == ""
    clock.now += 1
    assert "Keep it" in browser.get("/time").text
    assert browser.post("/keep").text.strip() == "" and browser.get("/time").text.strip() == ""
    clock.now += IDLE - 1
    assert browser.get("/time").status_code == 200 and "Keep it" in browser.get("/time").text


@pytest.mark.parametrize("stage", BUSY)
def test_a_long_reading_is_not_cut_off(browser, runs, clock, stage):
    key, run = runs.create()
    browser.has(key)
    with run.database() as db:
        db.execute("update run set stage = ?", (stage,))
    clock.now += 5 * IDLE
    runs.delete_old()
    assert browser.get("/time").text.strip() == "" and runs.open(key)
    with run.database() as db:
        db.execute("update run set stage = ?", (READING,))
    run.end(clock(), None)  # the two hours start when it ends
    clock.now += IDLE - 1
    assert runs.open(key)
    clock.now += 1
    assert runs.open(key) is None


def test_a_run_deleted_during_a_request(app, browser, runs):
    key, run = runs.create()
    browser.has(key)

    @app.get("/gone")
    def gone():
        runs.delete(run)
        return run.stage
    answer = browser.get("/gone")
    assert answer.status_code == 404 and answer.headers["HX-Refresh"] == "true"
    with pytest.raises(NoRun):
        run.used(0)
    assert not run.folder.exists()  # nothing makes it again
    runs.delete(run)  # twice does no harm


def test_what_a_crash_left_is_deleted_at_the_next_start(tmp_path, clock):
    first = Runs(tmp_path, clock)
    _, run = first.create()
    (run.folder / "001").write_bytes(b"an uploaded copy")
    (first.folder / "deleted-0123").mkdir()
    (first.folder / "someone's file").write_text("not made by the GUI")
    os.close(first._lock)  # as when the program dies
    second = Runs(tmp_path, clock)
    assert files_left(tmp_path) == ["lock", "someone's file"]
    second.close()


def test_a_full_disk_leaves_no_half_made_run(runs, tmp_path, monkeypatch):
    def full(*_, **__):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(gui_runs.sqlite3, "connect", full)
    with pytest.raises(sqlite3.OperationalError):
        runs.create()
    assert files_left(tmp_path) == ["lock"]


def test_it_never_says_deleted_when_something_is_left(runs, monkeypatch, capsys, tmp_path):
    runs.create()
    monkeypatch.setattr(gui_runs.shutil, "rmtree", lambda *_, **__: None)
    monkeypatch.setattr(gui_runs.time, "sleep", lambda _: None)
    with pytest.raises(NotDeleted):
        runs.delete_all()

    def serve(*_):
        raise server.CannotClean("not everything")
    monkeypatch.setattr(server, "serve", serve)
    code, shown = command(capsys, tmp_path)
    monkeypatch.undo()
    assert code == 1 and "not everything" in shown.err and "was deleted" not in shown.out


def test_everything_is_private_to_the_user(runs):
    _, run = runs.create()
    for folder in (runs.folder, run.folder):
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert stat.S_IMODE((runs.folder / "lock").stat().st_mode) == 0o600


def test_only_one_at_a_time(runs, tmp_path):
    key, _ = runs.create()
    with pytest.raises(AlreadyRunning):
        Runs(tmp_path)
    assert runs.open(key)  # the second one deleted nothing


@pytest.mark.parametrize("make_it", [
    lambda path, other: path.symlink_to(other), lambda path, other: path.write_text("a file"),
    lambda path, other: path.mkdir(mode=0o755)])
def test_a_folder_that_is_not_private_is_not_touched(tmp_path, make_it):
    other = tmp_path / "other"
    (other / ("a" * 64)).mkdir(parents=True)
    other.chmod(0o700)
    make_it(tmp_path / gui_runs.NAME, other)
    with pytest.raises(NotPrivate):
        Runs(tmp_path)
    assert (other / ("a" * 64)).exists()


# --- the command ---

def start(tmp_path, port, *options):
    """The real command in a process of its own, on this computer's own address only."""
    code = ("import sys; from md_visit_docket.gui.server import main; "
            "sys.exit(main(sys.argv[2:], environ={}, host='127.0.0.1', temporary=sys.argv[1]))")
    return subprocess.Popen([sys.executable, "-c", code, str(tmp_path), "--port", str(port),
                             "--endpoint", "http://127.0.0.1:9/v1", *options],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


@pytest.fixture
def free_port():
    import socket
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def until_it_answers(url):
    for _ in range(100):
        try:
            return httpx.get(url, trust_env=False)
        except httpx.TransportError:
            time.sleep(0.05)
    raise AssertionError("it did not start")


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_stopping_it_deletes_everything(tmp_path, free_port, number):
    process = start(tmp_path, free_port)
    try:
        answer = until_it_answers(f"http://localhost:{free_port}/")
        assert answer.status_code == 200 and "Server" not in answer.headers
        left = tmp_path / gui_runs.NAME / ("a" * 64)
        left.mkdir()
        (left / "001").write_bytes(b"an uploaded copy")
        second = start(tmp_path, free_port)
        assert second.wait(10) == 1 and "already running" in second.stderr.read() and left.exists()
        process.send_signal(number)
        out, err = process.communicate(timeout=10)
    finally:
        process.kill()
    assert process.returncode == 0 and files_left(tmp_path) == ["lock"] and err == ""
    assert out.splitlines() == [f"On this Mac: http://localhost:{free_port}",
                                "Ctrl+C stops it and deletes everything it holds.",
                                "Stopped. Everything it held was deleted."]


def test_after_a_forced_stop_the_next_start_cleans(tmp_path, free_port):
    process = start(tmp_path, free_port)
    until_it_answers(f"http://localhost:{free_port}/")
    left = tmp_path / gui_runs.NAME / ("b" * 64)
    left.mkdir()
    process.kill()
    process.communicate()
    assert left.exists()
    Runs(tmp_path).close()
    assert files_left(tmp_path) == ["lock"]


def command(capsys, tmp_path, *argv, **options):
    code = server.main([*argv], environ=options.pop("environ", {}), host="127.0.0.1", temporary=tmp_path,
                       **{"resolve": local_resolver, **options})
    return code, capsys.readouterr()


@pytest.mark.parametrize("main, others, expected", [
    ("192.168.1.20", ["192.168.1.20", "192.168.2.30"], ["192.168.1.20", "192.168.2.30"]),  # cable and Wi-Fi
    ("192.168.2.30", ["192.168.1.20", "192.168.2.30"], ["192.168.2.30", "192.168.1.20"]),  # the main one is first
    ("192.168.1.20", ["192.168.1.20"], ["192.168.1.20"]),
    (None, ["192.168.1.20"], ["192.168.1.20"]),
    ("203.0.113.7", ["169.254.1.2", "127.0.0.1", "10.0.0.5"], ["10.0.0.5"]),  # only what is on a local network
    (None, [], []),
])
def test_every_address_at_home_is_shown(monkeypatch, capsys, main, others, expected):
    monkeypatch.setattr(server, "_main_address", lambda: main)
    monkeypatch.setattr(server, "_cable_and_wifi", lambda: others)
    addresses = server._network_addresses()
    assert addresses == expected
    server._say_where(addresses, PORT)
    words = ["On another device at home", "If that one does not open there"]
    assert capsys.readouterr().out.splitlines() == [
        f"On this Mac: http://{HOST}", *(f"{w}: http://{a}:{PORT}" for w, a in zip(words, expected))]


def test_without_the_list_of_connections_the_main_address_is_shown(monkeypatch):
    def refused():
        raise OSError
    monkeypatch.setattr(server, "_main_address", lambda: "192.168.1.20")
    monkeypatch.setattr(server, "_cable_and_wifi", refused)
    assert server._network_addresses() == ["192.168.1.20"]


def test_each_connection_found_is_an_address_of_this_computer():
    assert all(gui.is_own_address(a) or not server.is_local(a) for a in server._cable_and_wifi())


def test_a_port_in_use(capsys, tmp_path):
    import socket
    before = signal.getsignal(signal.SIGINT)
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        code, shown = command(capsys, tmp_path, "--port", str(taken.getsockname()[1]))
    assert code == 1 and "--port" in shown.err and shown.out == ""
    assert signal.getsignal(signal.SIGINT) == before and files_left(tmp_path) == ["lock"]


@pytest.mark.parametrize("where", ["option", "environment"])
def test_an_endpoint_outside_the_network_does_not_start(capsys, tmp_path, where):
    url = "https://api.example.com/v1"
    code, shown = command(capsys, tmp_path, *(["--endpoint", url] if where == "option" else []),
                          environ={"PEPA_DOCKET_ENDPOINT": url} if where == "environment" else {},
                          resolve=lambda host, port: [(2, 1, 6, "", ("8.8.8.8", port))])
    assert code == 2 and "not on the local network" in shown.err and list(tmp_path.iterdir()) == []


def test_without_the_optional_part_it_says_how_to_install_it(capsys, tmp_path, monkeypatch):
    real = server.importlib.util.find_spec
    monkeypatch.setattr(server.importlib.util, "find_spec", lambda name: None if name == "flask" else real(name))
    code, shown = command(capsys, tmp_path)
    assert code == 2 and "pip install -e '.[gui]'" in shown.err


def test_the_command_line_part_does_not_need_flask():
    code = "import sys; import md_visit_docket.cli, md_visit_docket.gui.server; print('flask' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout == "False\n"


@pytest.mark.parametrize("port", ["0", "65536", "x"])
def test_a_port_that_is_not_one(capsys, port):
    with pytest.raises(SystemExit) as stop:
        server.main(["--port", port])
    assert stop.value.code == 2 and "invalid port value" in capsys.readouterr().err


# --- the words ---

WORDS = Words().all
TEMPLATES = sorted((GUI / "pages").glob("*.html"))


def test_every_status_and_reason_has_its_words():
    for kind, table in (("status", {**STATUSES, TRANSCRIBED: ""}), ("reason", REASONS)):
        assert {k.removeprefix(f"{kind}.") for k in WORDS if k.startswith(f"{kind}.")} == set(table)
        for code, text in table.items():
            fields = {f for _, f, _, _ in string.Formatter().parse(text) if f}
            given = {f for _, f, _, _ in string.Formatter().parse(WORDS[f"{kind}.{code}"]) if f}
            assert given <= fields, code


def test_no_page_has_words_of_its_own():
    for path in TEMPLATES:
        text = re.sub(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}", "", path.read_text(), flags=re.DOTALL)
        seen = []

        class Look(HTMLParser):
            def handle_data(self, data):
                seen.append(data)

            def handle_starttag(self, tag, attrs):
                seen.extend(v for k, v in attrs if k in ("title", "alt", "placeholder", "value", "label", "aria-label"))
        Look().feed(text)
        assert not re.search(r"[^\W\d_]", "".join(filter(None, seen))), path.name


def test_every_problem_and_refusal_has_its_words():
    for kind in (*PROBLEMS.values(), DISK_FULL, ERROR):
        assert f"problem.{kind}" in WORDS
    for kind in (*PROBLEMS.values(), "ready"):
        assert f"model.{kind}" in WORDS or kind == "none_opened"
    asked = {key for path in GUI.glob("*.py") for key in re.findall(r'"(refused\.[a-z_]+)"', path.read_text())}
    assert asked == {key for key in WORDS if key.startswith("refused.")}


def test_every_word_asked_for_is_in_the_file():
    asked = {key for path in TEMPLATES for key in re.findall(r"""\bt\("([^"]+)"[,)]""", path.read_text())}
    assert asked and asked <= set(WORDS)
    code = ast.parse((GUI / "app.py").read_text())
    called = {n.args[0].value for n in ast.walk(code) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
              and n.func.id == "words" and isinstance(n.args[0], ast.Constant)}
    assert called <= set(WORDS)


def test_one_and_many(tmp_path):
    words = Words()
    words.all = {"files": {"one": "{count} file", "other": "{count} files"}}
    assert [words("files", count=n) for n in (0, 1, 2)] == ["0 files", "1 file", "2 files"]


def test_the_words_file_has_each_key_once():
    pairs = []
    json.loads((GUI / "words" / "en.json").read_text(), object_pairs_hook=lambda p: pairs.append(p) or dict(p))
    assert all(len({k for k, _ in p}) == len(p) for p in pairs)
