"""The web application: who may ask, what every answer carries, and the pages."""
import datetime
import functools
import io
import ipaddress
import json
import re
import socket
import sqlite3
import subprocess
import sys
import time

from flask import Flask, Response, abort, make_response, render_template, request
from jinja2 import StrictUndefined
from werkzeug.exceptions import HTTPException, NotFound

from md_visit_docket.endpoint import is_local
from md_visit_docket.gui.review import attention, counted, find
from md_visit_docket.gui.runs import (
    CHOOSING, FORMATS, MOST_FILE_BYTES, MOST_FILES, MOST_PAGES, MOST_RUN_BYTES, MOST_RUNS, REVIEW, WARNING,
    NoRun, Refused, Runs, TooManyRuns, check_file)
from md_visit_docket.gui.words import Words
from md_visit_docket.gui.worker import Worker, is_disk_full
from md_visit_docket.pdftext import count_pages, draw_page

COOKIE = "md-visit-docket-run"
PROBE = "md-visit-docket-cookies"  # set by the page, to know that the browser keeps cookies
COOKIE_LIFE = 24 * 60 * 60  # longer than a run without use, so that a long one can be found again
MARKS = {"matches": "matches", "differs": "differs", "none": None}
SIZES = {"fit": 1500, "150": 2250, "200": 3000}  # of a page's picture: pixels on its longer side
MOST_BYTES = MOST_FILE_BYTES + 1_000_000  # of a request: a file and what goes around it

HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "img-src 'self' data:; connect-src 'self'; form-action 'self'; "
                               "base-uri 'none'; frame-ancestors 'none'",
    # With it, a browser sends an ordinary form with "Origin: null", which is refused
    # here. So every change is asked for by htmx, and app.js lets it say its origin.
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


# ---------------------------------------------------------------- who may ask

def is_own_address(text: str) -> bool:
    """Whether this is an address of this Mac at this moment. Asked each time,
    because it changes with the network: only an own address can be bound."""
    try:
        if not is_local(str(ipaddress.IPv4Address(text))):
            return False
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind((text, 0))
        return True
    except (ValueError, OSError):
        return False


def _forget_after(seconds):
    """Keep a function's answer this long."""
    def wrap(function):
        kept = []

        @functools.wraps(function)
        def asked():
            if not kept or time.monotonic() - kept[0][0] > seconds:
                kept[:] = [(time.monotonic(), function())]
            return kept[0][1]
        return asked
    return wrap


@_forget_after(60)
def local_name() -> str:
    """The name of this Mac on the local network, without ".local"."""
    try:
        found = subprocess.run(["/usr/sbin/scutil", "--get", "LocalHostName"],
                               capture_output=True, text=True, timeout=5, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        found = ""
    return (found or socket.gethostname().split(".")[0]).lower()


def own_host(host: str, port: int) -> bool:
    """Whether a request's Host is this GUI. A website could point a name of its
    own at this Mac, so a name must be "localhost" or the Mac's own."""
    name, colon, given = host.lower().partition(":")
    if given != str(port) and not (port == 80 and not colon):
        return False
    return name == "localhost" or is_own_address(name) or name == f"{local_name()}.local"


def _check_request(port: int) -> None:
    try:
        known = is_local(request.remote_addr or "")
    except ValueError:
        known = False
    host = request.headers.get("Host", "")
    if not known or not own_host(host, port):
        abort(403)
    if request.method not in ("GET", "HEAD", "OPTIONS") \
            and request.headers.get("Origin", "").lower() != f"http://{host.lower()}":
        abort(403)


# ---------------------------------------------------------------- the application

class _App(Flask):
    def log_exception(self, exc_info):
        """Only the kind: the text of an error could quote a page or a file's name."""
        print(f"md-visit-docket-gui: error: {exc_info[0].__name__}", file=sys.stderr)


def give_key(response, key: str):
    """The cookie that opens the run. Not `secure`: there is no encryption."""
    response.set_cookie(COOKIE, key, max_age=COOKIE_LIFE, httponly=True, samesite="Strict")
    return response


def _options() -> tuple[str | None, bool]:
    """The visit date and whether to include the findings, as sent."""
    date = request.form.get("visit_date", "")
    if date:
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
                raise ValueError
            datetime.date.fromisoformat(date)
        except ValueError:
            raise Refused("refused.date") from None
    return date or None, "findings" in request.form


def create_app(runs: Runs, port: int, worker: Worker, words: Words | None = None) -> Flask:
    app = _App(__name__, template_folder="pages")
    app.config["MAX_CONTENT_LENGTH"] = MOST_BYTES
    app.jinja_env.undefined = StrictUndefined
    app.jinja_env.trim_blocks = app.jinja_env.lstrip_blocks = True
    words = words or Words()
    app.jinja_env.globals.update(t=words, language=words.language)

    def current_run():
        return runs.open(request.cookies.get(COOKIE))

    def message(words_to_say: str, code: int) -> Response:
        """An error, in the form that whoever asked can show."""
        if "text/plain" in request.headers.get("Accept", ""):  # app.js, when it sends a file
            return Response(words_to_say, code, content_type="text/plain; charset=utf-8")
        piece = "HX-Request" in request.headers
        response = make_response(render_template("error_piece.html" if piece else "error.html",
                                                 message=words_to_say), code)
        if piece:  # in its own place, so that it never replaces what is on the screen
            response.headers.update({"HX-Retarget": "#problem", "HX-Reswap": "innerHTML"})
        return response

    def screen_of(run) -> dict:
        """What the templates need to show a run, or the first page when there is none."""
        state = run.state if run else {"stage": CHOOSING, "visit_date": None, "findings": 0, "problem": None}
        documents = run.documents if run else []
        screen = {CHOOSING: "choose.html", REVIEW: "review.html"}.get(state["stage"], "working.html")
        groups = []
        if state["stage"] == REVIEW:
            run.add_results(documents)
            groups = attention(documents, json.loads(state["patients"] or "[]"))
        return dict(screen=screen, run=run, state=state, documents=documents, groups=groups, back_to=None,
                    counts=counted(documents) if state["stage"] == REVIEW else None,
                    bytes=sum(d["bytes"] for d in documents),
                    formats=", ".join(f[1:].upper() for f in FORMATS), accept=",".join(FORMATS),
                    limits=dict(files=MOST_FILES, file=MOST_FILE_BYTES // 1_000_000, run=MOST_RUN_BYTES // 1_000_000,
                                pages=MOST_PAGES),
                    another=bool(run) and worker.busy_with_another(run), oob=False)

    def show(run, screen=None, **more):
        context = {**screen_of(run), **more}
        return render_template(screen or context["screen"], **context)

    def ask_first(what, saved=True, marks=0):
        """Before something that cannot be undone. saved: whether "Save docket" was
        pressed. marks: how many will be lost. In its own place: a page that refreshes
        itself does not take it away."""
        response = make_response(render_template("ask.html", what=what, saved=saved, marks=marks))
        response.headers.update({"HX-Retarget": "#ask", "HX-Reswap": "innerHTML"})
        return response

    def docket_name(state):
        return f"visit-docket-{state['visit_date']}.md" if state["visit_date"] else "visit-docket.md"

    def start_again(response):
        """An open page loads itself again, and shows what there is now."""
        response.headers["HX-Refresh"] = "true"
        return response

    def run_or_not_found():
        """Every address of a run starts here. Without its key, a run answers the
        same as one that does not exist."""
        run = current_run()
        if run is None:
            raise NoRun
        return run

    @app.before_request
    def check():
        _check_request(port)

    @app.after_request
    def add_headers(response):
        response.headers.update(HEADERS)
        if request.endpoint != "static" or response.status_code >= 400:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def show_error(error):
        key = f"error.{error.code}"
        return message(words(key if key in words.all else "error.other"), error.code)

    @app.errorhandler(Refused)
    def refused(error):
        return message(words(error.key, **error.values), 422)

    @app.errorhandler(TooManyRuns)
    def too_many_runs(error):
        return message(words("refused.too_many_runs", limit=MOST_RUNS), 422)

    @app.errorhandler(OSError)
    @app.errorhandler(sqlite3.Error)
    def disk_full(error):
        if not is_disk_full(error):
            raise error
        return message(words("refused.disk_full"), 507)

    @app.errorhandler(NoRun)
    def not_found(error):
        return start_again(show_error(NotFound()))

    @app.get("/")
    def page():
        """Opening the page is use."""
        run = current_run()
        if run:
            run.used(runs.clock())
        lost = run is None and COOKIE in request.cookies
        response = make_response(render_template("page.html", lost=lost, **screen_of(run)))
        if lost:
            response.delete_cookie(COOKIE, httponly=True, samesite="Strict")
        response.set_cookie(PROBE, "1", httponly=True, samesite="Strict")
        return response

    @app.get("/screen")
    def screen():
        """What an open page asks by itself while a run is read. It is not use."""
        run = run_or_not_found()
        return show(run, news=run.stage == REVIEW)

    # --- choosing ---

    def file_name() -> str:
        return request.form.get("name", "").rpartition("/")[2] or abort(400)

    def check_cookies():
        if COOKIE not in request.cookies and PROBE not in request.cookies:
            raise Refused("refused.cookies")

    @app.post("/files/check")
    def check_new_file():
        """Asked before a file is sent, so that one that cannot be taken is not."""
        name, size = file_name(), request.form.get("size", type=int)
        if size is None:
            abort(400)
        check_cookies()
        check_file(name, size)
        if COOKIE in request.cookies:
            run_or_not_found().check_room(name, size)
        return "", 204

    @app.post("/files")
    def new_file():
        """The first one makes the run."""
        name, sent = file_name(), request.files.get("file") or abort(400)
        check_cookies()
        if COOKIE in request.cookies:
            run_or_not_found().add(name, sent.save, runs.clock())
            return "", 204
        check_file(name, 0)
        key, run = runs.create()
        try:
            run.add(name, sent.save, runs.clock())
        except BaseException:
            runs.delete(run)
            raise
        return give_key(make_response("", 204), key)

    def list_of(run):
        """The list, and the other parts of the page that change with it."""
        return render_template("files_changed.html", **{**screen_of(run), "oob": True})

    @app.get("/files")
    def files():
        return list_of(run_or_not_found())

    @app.post("/files/<int:number>/<any(up, down, remove):what>")
    def change_list(number, what):
        run = run_or_not_found()
        if what == "remove":
            run.remove(number, runs.clock())
        else:
            run.move(number, -1 if what == "up" else 1, runs.clock())
        return list_of(run)

    @app.get("/model")
    def model():
        return render_template("model.html", model=worker.model.state(), name=worker.model.name)

    # --- reading ---

    @app.post("/read")
    def read():
        """"Read the documents", and "Run again" after that."""
        run, options = run_or_not_found(), None
        stage = run.stage
        if stage == REVIEW and "sure" not in request.form and (marks := run.marks()):
            return ask_first("read", marks=marks)
        if stage == CHOOSING:
            options = _options()
            pages = sum(count_pages(run.copy_of(d)) for d in run.documents)
            if pages > MOST_PAGES:
                raise Refused("refused.too_many_pages", pages=pages, limit=MOST_PAGES)
        run.wait_to_be_read(runs.clock(), options)
        worker.put(run)
        return show(run)

    @app.post("/cancel")
    def cancel():
        run = run_or_not_found()
        run.cancel(runs.clock())
        return show(run)

    @app.get("/time")
    def time_left():
        """What an open page asks by itself. It is not use."""
        left = run_or_not_found().time_left(runs.clock())
        return render_template("time.html", ending=left is not None and left <= WARNING)

    @app.post("/keep")
    def keep():
        run_or_not_found().used(runs.clock())
        return render_template("time.html", ending=False)

    # --- after it ---

    @app.get("/review")
    def back_to_review():
        """The button in Save and in Compare. Unlike /screen, it is use, and announces nothing."""
        run = run_or_not_found()
        run.used(runs.clock())
        return show(run, back_to=request.args.get("item", type=int))

    # --- comparing ---

    def compare(run, number, page, size):
        """An item beside a page of its source: its own page, unless another is asked for."""
        context = screen_of(run)
        found = find(context["documents"], number) if run.stage == REVIEW else None
        if found is None:
            raise Refused("refused.no_item")
        document, place = found
        items, pages = document["copied"], int(document["page_count"])
        page = page or items[place]["page"]
        if size not in SIZES or not 1 <= page <= pages:
            abort(404)
        return render_template("compare.html", **{
            **context, "d": document, "item": items[place], "place": place + 1, "items": items, "sizes": list(SIZES),
            "page": page, "pages": pages, "size": size,
            "previous": items[place - 1] if place else None,
            "next": items[place + 1] if place + 1 < len(items) else None})

    @app.get("/compare/<int:number>")
    def compare_screen(number):
        run = run_or_not_found()
        run.used(runs.clock())
        return compare(run, number, request.args.get("page", type=int), request.args.get("size", "fit"))

    @app.post("/compare/<int:number>/<any(matches, differs, none):mark>")
    def mark_item(number, mark):
        run = run_or_not_found()
        run.mark(number, MARKS[mark], runs.clock())
        return compare(run, number, request.form.get("page", type=int), request.form.get("size", "fit"))

    @app.get("/picture/<int:document>/<int:page>/<size>")
    def picture(document, page, size):
        """A page, drawn now and kept nowhere. The PDF itself is never sent."""
        run = run_or_not_found()
        found = next((d for d in run.documents if d["position"] == document), None)
        if found is None or size not in SIZES or run.stage != REVIEW:
            abort(404)
        try:
            with worker.pdf:
                drawn = draw_page(run.copy_of(found), page, SIZES[size])
        except FileNotFoundError:
            raise NoRun from None  # deleted meanwhile
        if drawn is None:
            abort(404)
        sent = io.BytesIO()
        drawn.save(sent, "PNG")
        return Response(sent.getvalue(), content_type="image/png")

    @app.post("/change")
    def change_sources():
        run = run_or_not_found()
        state = run.state
        saved, marks = bool(state["saved"] or not state["docket"]), run.marks()
        if (marks or not saved) and "sure" not in request.form:
            return ask_first("change", saved, marks)
        run.change_sources(runs.clock())
        return show(run)

    @app.get("/save")
    def save_screen():
        run = run_or_not_found()
        run.used(runs.clock())
        state = run.state
        if not state["docket"]:
            raise Refused("refused.no_docket")
        return show(run, "save.html", file=docket_name(state))

    @app.post("/save")
    def save():
        """The button. app.js then goes to /docket, which changes nothing."""
        run_or_not_found().save(runs.clock())
        response = make_response(render_template("saved.html"))
        response.headers["HX-Trigger"] = "docket-ready"
        return response

    @app.get("/docket")
    def docket():
        state = run_or_not_found().state
        if not state["docket"]:
            abort(404)
        return Response(state["docket"].encode("utf-8"), content_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{docket_name(state)}"'})

    @app.post("/finish")
    def finish():
        """While a document is read, it works as "Cancel" first."""
        run = run_or_not_found()
        if not run.state["saved"] and "sure" not in request.form:
            return ask_first("finish", saved=False)
        if not run.cancel(runs.clock(), finish=True):
            return show(run)
        runs.delete(run)
        response = start_again(make_response(""))
        response.delete_cookie(COOKIE, httponly=True, samesite="Strict")
        return response

    return app
