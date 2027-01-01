"""One run, from the files to the docket's text (spec section 5). The command and
any other front end share it. It prints nothing and writes nothing: it reports
progress, can be asked to stop, and returns what was read."""
import contextlib
import datetime
import socket
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, ContextManager

from md_visit_docket import __version__
from md_visit_docket.classify import (
    Processed,
    needs_model,
    process_with_model,
    process_without_model,
    say_unread,
)
from md_visit_docket.codes import TRANSCRIBED, Coded, reason
from md_visit_docket.collect import InputError
from md_visit_docket.compare import different_patients, mark_same_results, same_file
from md_visit_docket.docket import Footer, Results, render
from md_visit_docket.endpoint import (
    EndpointNotLocal,
    EndpointUnreachable,
    ModelClient,
    ModelNotServed,
    check_local,
)
from md_visit_docket.pdftext import read_all


class NoModelName(Exception):
    """A document needs the model and none was named."""


class Stopped(Exception):
    """The caller asked the run to stop. Nothing that was read is returned."""


# Why the documents that need the model were not read, for the docket.
NO_MODEL = {NoModelName: reason("model_not_named"),
            ModelNotServed: reason("model_not_served"),
            EndpointUnreachable: reason("model_unreachable")}

# What is happening to a document.
WAITING = "waiting"
READING = "reading"
ASKING = "asking"  # the model
DONE = "done"


@dataclass(frozen=True)
class Source:
    """One input. The name is the one to show, which may not be the path's."""
    path: Path
    name: str


@dataclass(frozen=True)
class Progress:
    document: int     # its number in the docket
    stage: str        # WAITING, READING, ASKING or DONE
    page: int = 0     # when asking: the page, or 0 for what kind of document it is
    pages: int = 0    # when asking: how many the document has
    status: Coded = Coded()  # when done


@dataclass
class Result:
    """What a run gives back. Either `text` or `problem` is set, never both."""
    text: str | None = None  # the docket
    problem: Exception | None = None  # why there is no docket
    documents: list[Processed] = field(default_factory=list)  # in docket order
    patients: list[tuple[str, list[int]]] = field(default_factory=list)  # when they differ
    scans: list[int] = field(default_factory=list)       # numbers of documents
    unfinished: list[int] = field(default_factory=list)  # numbers of documents
    no_model: Exception | None = None  # why the model did not read all it had to
    model: str = ""  # the model that was asked, as its server calls it


@dataclass
class _Caller:
    """What the caller of a run wants to be told, asked and given."""
    progress: Callable[[Progress], None]
    stop: Callable[[], bool]
    lock: ContextManager

    def check_stop(self) -> None:
        if self.stop():
            raise Stopped("the run was stopped")

    @contextlib.contextmanager
    def opening(self, number: int):
        """Around each time a PDF is open. Nothing is reported or asked while
        the lock is held."""
        self.check_stop()
        self.progress(Progress(number, READING))
        with self.lock:
            yield
        self.progress(Progress(number, WAITING))

    def done(self, number: int, doc, processed: Processed) -> Processed:
        processed = say_unread(doc, processed)
        self.progress(Progress(number, DONE, status=processed.row.status))
        return processed


def _transcribed(processed: Processed) -> bool:
    return processed.row.status.code == TRANSCRIBED


def _read_without_model(docs, caller) -> list[Processed | None]:
    """None for each document that needs the model."""
    repeated, processed = same_file(docs), []
    for i, doc in enumerate(docs):
        result = repeated.get(i)
        if result is None:
            with caller.opening(i + 1):
                result = process_without_model(doc)
        processed.append(result and caller.done(i + 1, doc, result))
    return processed


def _read_with_model(processed, docs, start_client, caller):
    """Fill in the documents that need the model. When it is not available,
    they are marked and what was read is kept. Returns the client, if it was
    started, and why the model was not available, if it was not."""
    client = problem = None
    for i, doc in enumerate(docs):
        if processed[i] is not None:
            continue
        caller.check_stop()

        def asking(page, number=i + 1, pages=doc.page_count):
            caller.progress(Progress(number, ASKING, page, pages))
        try:
            if problem is None:
                client = client or start_client()
                processed[i] = caller.done(i + 1, doc, process_with_model(doc, client, asking))
                continue
        except tuple(NO_MODEL) as e:
            problem = e
        processed[i] = caller.done(i + 1, doc, needs_model(doc, NO_MODEL[type(problem)]))
    return client, problem


def _asked(client) -> bool:
    return client is not None and bool(client.prompt_ids)


def _text(processed, patients, unfinished, client, now, visit_date, findings) -> str:
    called = _asked(client)
    footer = Footer(
        tool_version=__version__,
        model=(client.server_model or client.model) if called else "(not called)",
        prompts=", ".join(client.prompt_ids) if called else "(none)",
        generated_at=now.strftime("%Y-%m-%d %H:%M"),
        templates=", ".join(dict.fromkeys(p.template for p in processed if p.template)),
    )
    rejected = [replace(item, document=n)
                for n, p in enumerate(processed, 1) for item in p.rejected]
    results = [Results(p.row.name, p.results, p.template, p.notice, p.reading,
                       p.notes, p.repeats, n)
               for n, p in enumerate(processed, 1) if _transcribed(p)]
    return render([p.row for p in processed], footer, visit_date,
                  rejected, results, findings, patients, unfinished)


def make_docket(sources: list[Source], *, now: datetime.datetime,
                endpoint: str, model: str | None,
                visit_date: str | None = None, findings: bool = False,
                progress: Callable[[Progress], None] = lambda progress: None,
                stop: Callable[[], bool] = lambda: False,
                lock: ContextManager | None = None,
                http=None, resolve=socket.getaddrinfo) -> Result:
    """Read the sources, in this order, and make the docket.

    now: when the run started, for the footer.
    progress: called at each step, from the thread of the run.
    stop: asked before each document, before each question to the model and its
    second try, and before the docket is made. True ends the run.
    lock: held while a PDF is open, and not while the model answers. It is
    entered once for each time a PDF is opened, so it must allow that, as
    threading.Lock does.
    http, resolve: in place of the network, for tests.

    What the run expects to go wrong comes back in `Result.problem`. An error
    raised by progress, stop or lock is not caught."""
    caller = _Caller(progress, stop, lock or contextlib.nullcontext())

    def start_client() -> ModelClient:
        """Called only when a document needs the model."""
        if not model:
            raise NoModelName("no model name, and no template recognizes every "
                             "document: use --model or set PEPA_DOCKET_MODEL")
        check_local(endpoint, resolve)  # before any connection
        client = ModelClient(endpoint, model, http, caller.check_stop)
        client.check_model()
        return client

    try:
        docs = read_all([s.path for s in sources], [s.name for s in sources], caller.opening)
        processed = _read_without_model(docs, caller)
        client, no_model = _read_with_model(processed, docs, start_client, caller)
        caller.check_stop()
    except (InputError, EndpointNotLocal, Stopped) as e:
        return Result(problem=e)
    result = Result(
        documents=processed,
        scans=[n for n, doc in enumerate(docs, 1) if doc.is_scan],
        unfinished=[n for n, p in enumerate(processed, 1) if p.unfinished],
        no_model=no_model,
        model=(client.server_model or client.model) if _asked(client) else "",
    )
    if all(doc.problem for doc in docs):
        result.problem = InputError("\n".join(f"{doc.path}: {doc.problem}" for doc in docs))
    elif no_model and not any(map(_transcribed, processed)):
        result.problem = no_model
    else:
        mark_same_results(processed)
        result.patients = different_patients(processed)
        result.text = _text(processed, result.patients, result.unfinished,
                            client, now, visit_date, findings)
    return result
