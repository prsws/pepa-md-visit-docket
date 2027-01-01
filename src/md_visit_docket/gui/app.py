"""The web application: who may ask, what every answer carries, and the pages."""
import functools
import ipaddress
import socket
import subprocess
import sys
import time

from flask import Flask, abort, make_response, render_template, request
from jinja2 import StrictUndefined
from werkzeug.exceptions import HTTPException, NotFound

from md_visit_docket.endpoint import is_local
from md_visit_docket.gui.runs import NoRun, WARNING, Runs
from md_visit_docket.gui.words import Words

COOKIE = "md-visit-docket-run"
COOKIE_LIFE = 24 * 60 * 60  # longer than a run without use, so that a long one can be found again
MOST_BYTES = 64 * 1024  # of a request; nothing is uploaded yet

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


def create_app(runs: Runs, port: int, words: Words | None = None) -> Flask:
    app = _App(__name__, template_folder="pages")
    app.config["MAX_CONTENT_LENGTH"] = MOST_BYTES
    app.jinja_env.undefined = StrictUndefined
    app.jinja_env.trim_blocks = app.jinja_env.lstrip_blocks = True
    words = words or Words()
    app.jinja_env.globals.update(t=words, language=words.language)

    def current_run():
        return runs.open(request.cookies.get(COOKIE))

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
        response = error.get_response()
        response.data = render_template(
            "error_piece.html" if "HX-Request" in request.headers else "error.html",
            message=words(key if key in words.all else "error.other"))
        response.content_type = "text/html; charset=utf-8"
        return response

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
        response = make_response(render_template("choose.html", run=run, lost=lost))
        if lost:
            response.delete_cookie(COOKIE, httponly=True, samesite="Strict")
        return response

    @app.get("/time")
    def time_left():
        """What an open page asks by itself. It is not use."""
        left = run_or_not_found().time_left(runs.clock())
        return render_template("time.html", ending=left is not None and left <= WARNING)

    @app.post("/keep")
    def keep():
        run_or_not_found().used(runs.clock())
        return render_template("time.html", ending=False)

    @app.post("/finish")
    def finish():
        runs.delete(run_or_not_found())
        response = start_again(make_response(""))
        response.delete_cookie(COOKIE, httponly=True, samesite="Strict")
        return response

    return app
