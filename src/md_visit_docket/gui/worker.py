"""The queue of runs and the one worker that reads them, one at a time: the PDF
library is not safe in several threads, and the model is asked one question at a time."""
import datetime
import errno
import queue
import socket
import sqlite3
import sys
import threading
from dataclasses import dataclass

import httpx

from md_visit_docket.endpoint import (
    EndpointNotLocal, EndpointUnreachable, ModelClient, ModelNotServed, check_local)
from md_visit_docket.gui.review import to_keep
from md_visit_docket.gui.runs import READING, NoRun, Run, Runs
from md_visit_docket.run import InputError, NoModelName, Source, Stopped, make_docket

# Why there is no docket, by kind. The text of the error could have a path or an address.
PROBLEMS = {InputError: "none_opened", NoModelName: "model_not_named", ModelNotServed: "model_not_served",
            EndpointUnreachable: "model_unreachable", EndpointNotLocal: "model_not_local"}
DISK_FULL, ERROR = "disk_full", "error"


@dataclass(frozen=True)
class Model:
    """Where the model is. Set when the GUI starts, and never from a page."""
    endpoint: str
    name: str | None = None
    http: httpx.Client | None = None  # in place of the network, for tests
    resolve: object = socket.getaddrinfo

    def state(self) -> str:
        """"ready" when the server lists the model, or the kind of problem."""
        if not self.name:
            return "model_not_named"
        try:
            check_local(self.endpoint, self.resolve)
            # A page waits for this, so not as long as for an answer of the model.
            with httpx.Client(timeout=10, trust_env=False) as own:
                ModelClient(self.endpoint, self.name, self.http or own).check_model()
        except tuple(PROBLEMS) as e:
            return PROBLEMS[type(e)]
        return "ready"


def is_disk_full(error: Exception) -> bool:
    return isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.EDQUOT) \
        or isinstance(error, sqlite3.Error) and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL


class Worker:
    def __init__(self, runs: Runs, model: Model):
        self.runs, self.model = runs, model
        self.pdf = threading.Lock()  # held by whoever has a PDF open
        self.reading: Run | None = None
        self._queue = queue.SimpleQueue()
        self._leaving = threading.Event()
        self._thread = threading.Thread(target=self._work, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def leave(self) -> None:
        """Stop as soon as possible, and take no other run."""
        self._leaving.set()
        self._queue.put(None)

    def wait(self, seconds: float) -> None:
        if self._thread.is_alive():
            self._thread.join(seconds)

    def put(self, run: Run) -> None:
        self._queue.put(run)

    def busy_with_another(self, run: Run) -> bool:
        reading = self.reading
        return reading is not None and reading != run

    def _work(self) -> None:
        while (run := self._queue.get()) is not None and not self._leaving.is_set():
            self.read(run)

    def read(self, run: Run) -> None:
        """Read one run to its end. Whatever happens, the next one can be read."""
        try:
            if not run.start_reading():
                return
            self.reading = run
            self._read(run)
        except NoRun:
            pass  # deleted meanwhile
        except Exception as e:
            print(f"md-visit-docket-gui: the reading failed: {type(e).__name__}", file=sys.stderr)
            self._failed(run, DISK_FULL if is_disk_full(e) else ERROR)
        finally:
            self.reading = None

    def _read(self, run: Run) -> None:
        now, state, documents = self.runs.clock, run.state, run.documents
        try:
            check_local(self.model.endpoint, self.model.resolve)
        except EndpointNotLocal:
            self._end(run, PROBLEMS[EndpointNotLocal])
            return
        except EndpointUnreachable:
            pass  # it is said if a document needs the model
        result = make_docket(
            [Source(run.copy_of(d), d["name"]) for d in documents],
            now=datetime.datetime.fromtimestamp(now()),
            visit_date=state["visit_date"], findings=bool(state["findings"]),
            endpoint=self.model.endpoint, model=self.model.name,
            http=self.model.http, resolve=self.model.resolve,
            progress=lambda p: run.report(p.document, p.stage, p.page, p.pages, p.status),
            stop=lambda: self._leaving.is_set() or run.stage != READING,
            lock=self.pdf)
        if isinstance(result.problem, Stopped):
            self._stopped(run)
            return
        self._end(run, PROBLEMS[type(result.problem)] if result.problem else None,
                  result.text, result.model, result.patients,
                  to_keep(result.documents, bool(state["findings"])))

    def _end(self, run, *what) -> None:
        if not run.end(self.runs.clock(), *what):
            self._stopped(run)

    def _stopped(self, run) -> None:
        if run.stopped(self.runs.clock()):
            self.runs.delete(run)

    def _failed(self, run, problem) -> None:
        try:
            self._end(run, problem)
        except NoRun:
            pass
        except Exception:  # the disk is so full that this cannot be written either
            run.unwritten[run.folder.name] = (problem, self.runs.clock())
