"""The runs: a private folder for each, the key that opens it, and its deletion.

Everything the GUI holds is inside one folder that only the Mac's user can open.
Deleting a run is deleting its folder."""
import contextlib
import fcntl
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import stat
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from md_visit_docket.codes import Coded
from md_visit_docket.collect import natural_key

NAME = "md-visit-docket-gui"  # inside the system's temporary folder
IDLE = 2 * 60 * 60   # seconds without use after which a run is deleted
WARNING = 10 * 60    # seconds before that when an open page says so
MOST_RUNS = 5        # held at once

CHOOSING, WAITING, READING, STOPPING, REVIEW = "choosing", "waiting", "reading", "stopping", "review"
BUSY = (WAITING, READING, STOPPING)  # the time in these does not count as without use

MOST_FILES = 50           # in a run
MOST_FILE_BYTES = 50_000_000
MOST_RUN_BYTES = 300_000_000
MOST_PAGES = 500          # in a run
FORMATS = (".pdf",)       # by the end of the name; what a file holds is looked at when it is read

_DELETED = "deleted-"
_SCHEMA = """
create table run (
    stage text not null,
    last_used real not null,
    saved integer not null default 0,
    visit_date text,
    findings integer not null default 0,
    moved integer not null default 0,    -- the user has chosen an order
    finishing integer not null default 0, -- delete it as soon as its reading stops
    problem text,                        -- why there is no docket, by kind
    docket text,
    model text,                          -- the one that was asked, if any
    patients text                        -- the names and their documents, when they differ, as JSON
);
create table document (
    id integer primary key autoincrement, -- its copy is the file with this number
    position integer not null,            -- its number in the docket, from 1
    name text not null,
    bytes integer not null,
    stage text,                           -- of its reading
    page integer not null default 0,
    pages integer not null default 0,
    status text,                          -- code and details, as JSON
    patient text, service_date text, origin text, page_count text, template text,
    outline text                          -- of a reading: what is said of each part, as JSON
);
create table item (                       -- everything copied that the docket shows
    id integer primary key autoincrement, -- in the order of the docket, and never used again
    document integer not null,            -- its position
    page integer not null,
    kind text not null,                   -- heading, note, row or section
    fields text not null,                 -- as printed, as JSON
    mark text                             -- by the user: matches, differs, or nothing yet
);
create table rejected (
    id integer primary key,
    document integer not null,
    page text not null,
    what text not null,
    reason text not null                  -- code and details, as JSON
);
"""


class NotPrivate(Exception):
    """The folder is not one that only this user can open. Nothing in it is touched."""


class AlreadyRunning(Exception):
    """Another GUI holds the folder."""


class NotDeleted(Exception):
    """Something of a run could not be removed."""


class TooManyRuns(Exception):
    """As many runs are held as the GUI allows."""


class NoRun(Exception):
    """The run was deleted."""


class Refused(Exception):
    """Something the user asked for cannot be done. `key` is of the words that say
    why, and `values` what varies in them."""

    def __init__(self, key: str, **values):
        super().__init__(key)
        self.key, self.values = key, values


def private_folder(temporary: Path) -> Path:
    """The GUI's folder, made if it is not there. Its name is fixed, so someone
    else could have made it first: it is checked before anything in it is
    used or deleted."""
    folder = temporary / NAME
    with contextlib.suppress(FileExistsError):
        folder.mkdir(mode=0o700)
    found = folder.lstat()
    if not stat.S_ISDIR(found.st_mode) or found.st_uid != os.getuid() \
            or stat.S_IMODE(found.st_mode) != 0o700:
        raise NotPrivate(folder)
    return folder


def pack(status: Coded) -> str:
    """A status for the database: its code and what varies, without its text."""
    def plain(value):
        return {"code": value.code, "details": {k: plain(v) for k, v in value.details.items()}} \
            if isinstance(value, Coded) else value
    return json.dumps(plain(status))


@dataclass(frozen=True)
class Run:
    folder: Path
    # What could not be written in a run's own database, because the disk is full:
    # folder name -> (kind of problem, when). Shared by all the runs.
    unwritten: dict = field(default_factory=dict, compare=False, repr=False)

    @contextlib.contextmanager
    def database(self):
        """One connection and one change, all or nothing, closed at the end. Never
        makes the file again after the run is deleted: then it raises NoRun."""
        try:
            connection = sqlite3.connect(f"{(self.folder / 'run.sqlite').as_uri()}?mode=rw",
                                         uri=True, timeout=10, isolation_level=None)
            connection.row_factory = sqlite3.Row
            try:
                # From the start, so that what is read does not change before it is written.
                connection.execute("begin immediate")
                with connection:
                    yield connection
            finally:
                connection.close()
        except sqlite3.OperationalError:
            if self.folder.exists():
                raise
            raise NoRun from None

    @property
    def state(self) -> dict:
        """The `run` row."""
        with self.database() as db:
            state = dict(db.execute("select * from run").fetchone())
        if self.folder.name in self.unwritten:
            problem, when = self.unwritten[self.folder.name]
            state.update(stage=REVIEW, problem=problem, docket=None, last_used=max(when, state["last_used"]))
        return state

    @property
    def stage(self) -> str:
        return self.state["stage"]

    @property
    def documents(self) -> list[dict]:
        """In the order of the docket."""
        with self.database() as db:
            rows = [dict(row) for row in db.execute("select * from document order by position")]
        for row in rows:
            for name in ("status", "outline"):
                row[name] = json.loads(row[name]) if row[name] else None
        return rows

    def add_results(self, documents: list[dict]) -> None:
        """Put in each of these documents what was read in it."""
        with self.database() as db:
            items = [dict(row) for row in db.execute("select * from item order by id")]
            rejected = [dict(row) for row in db.execute("select * from rejected order by id")]
        by_number = {d["position"]: d for d in documents}
        for d in documents:
            d.update(copied=[], rejected=[])
        for item in items:
            by_number[item["document"]]["copied"].append({**item, "fields": json.loads(item["fields"])})
        for item in rejected:
            by_number[item["document"]]["rejected"].append({**item, "reason": json.loads(item["reason"])})
        for d in documents:
            d["rejected_count"] = len(d["rejected"])

    def _stage(self, db) -> str:
        if self.folder.name in self.unwritten:
            return REVIEW
        return db.execute("select stage from run").fetchone()[0]

    def used(self, now: float) -> None:
        if self.folder.name in self.unwritten:
            self.unwritten[self.folder.name] = (self.unwritten[self.folder.name][0], now)
            return
        with self.database() as db:
            db.execute("update run set last_used = ?", (now,))

    def time_left(self, now: float) -> float | None:
        """Seconds until it is deleted. None while it waits or is being read."""
        state = self.state
        return None if state["stage"] in BUSY else state["last_used"] + IDLE - now

    # --- choosing ---

    def copy_of(self, document: dict) -> Path:
        """Where the uploaded copy is. Never made from the file's name."""
        return self.folder / f"{document['id']:03d}"

    def _only_when_choosing(self, db) -> None:
        if self._stage(db) != CHOOSING:
            raise Refused("refused.not_choosing")

    def check_room(self, name: str, size: int) -> None:
        """Whether one more file fits."""
        with self.database() as db:
            self._check_room(db, name, size)

    def _check_room(self, db, name, size):
        self._only_when_choosing(db)
        count, total = db.execute("select count(*), coalesce(sum(bytes), 0) from document").fetchone()
        if count >= MOST_FILES:
            raise Refused("refused.too_many_files", name=name, limit=MOST_FILES)
        if total + size > MOST_RUN_BYTES:
            raise Refused("refused.run_too_big", name=name, limit=MOST_RUN_BYTES // 1_000_000)

    def add(self, name: str, save, now: float) -> None:
        """One more file. save: given a path, writes the copy there."""
        arriving = self.folder / f"arriving-{secrets.token_hex(8)}"
        try:
            save(arriving)
            arriving.chmod(0o600)
            size = arriving.stat().st_size
            check_file(name, size)
            with self.database() as db:
                self._check_room(db, name, size)
                last = db.execute("select coalesce(max(position), 0) from document").fetchone()[0]
                new = db.execute("insert into document (position, name, bytes) values (?, ?, ?)",
                                 (last + 1, name, size)).lastrowid
                if not db.execute("select moved from run").fetchone()[0]:
                    rows = db.execute("select id, name from document order by position").fetchall()
                    self._number(db, [r["id"] for r in sorted(rows, key=lambda r: natural_key(r["name"]))])
                db.execute("update run set last_used = ?", (now,))
                arriving.rename(self.copy_of({"id": new}))
        except FileNotFoundError:
            if self.folder.exists():
                raise
            raise NoRun from None
        finally:
            arriving.unlink(missing_ok=True)

    @staticmethod
    def _number(db, ids) -> None:
        for position, number in enumerate(ids, 1):
            db.execute("update document set position = ? where id = ?", (position, number))

    def move(self, number: int, steps: int, now: float) -> None:
        """Up with -1 and down with 1. At the end of the list, nothing changes."""
        with self.database() as db:
            self._only_when_choosing(db)
            ids = [row["id"] for row in db.execute("select id from document order by position")]
            if number in ids:
                place = ids.index(number)
                ids.insert(max(0, place + steps), ids.pop(place))
                self._number(db, ids)
                db.execute("update run set moved = 1")
            db.execute("update run set last_used = ?", (now,))

    def remove(self, number: int, now: float) -> None:
        with self.database() as db:
            self._only_when_choosing(db)
            db.execute("delete from document where id = ?", (number,))
            self._number(db, [row["id"] for row in db.execute("select id from document order by position")])
            db.execute("update run set last_used = ?", (now,))
        self.copy_of({"id": number}).unlink(missing_ok=True)

    # --- reading ---

    def wait_to_be_read(self, now: float, options: tuple[str | None, bool] | None) -> None:
        """options: visit date and findings; None keeps the ones of the last time."""
        with self.database() as db:
            if self._stage(db) not in (CHOOSING, REVIEW):
                raise Refused("refused.not_choosing")
            if not db.execute("select count(*) from document").fetchone()[0]:
                raise Refused("refused.no_files")
            if options:
                db.execute("update run set visit_date = ?, findings = ?", options)
            self._forget(db)
            db.execute("update run set stage = ?, last_used = ?", (WAITING, now))
        self.unwritten.pop(self.folder.name, None)

    @staticmethod
    def _forget(db) -> None:
        """Nothing that an earlier reading left is shown."""
        db.execute("update document set stage = null, page = 0, pages = 0, status = null, patient = null, "
                   "service_date = null, origin = null, page_count = null, template = null, outline = null")
        db.execute("delete from item")
        db.execute("delete from rejected")
        db.execute("update run set problem = null, docket = null, model = null, patients = null, saved = 0")

    def start_reading(self) -> bool:
        """False when it is no longer waiting: it was cancelled meanwhile."""
        with self.database() as db:
            return db.execute("update run set stage = ? where stage = ?", (READING, WAITING)).rowcount == 1

    def report(self, number: int, stage: str, page: int, pages: int, status: Coded) -> None:
        with self.database() as db:
            db.execute("update document set stage = ?, page = ?, pages = ?, status = ? where position = ?",
                       (stage, page, pages, pack(status) if status else None, number))

    def cancel(self, now: float, finish: bool = False) -> bool:
        """Back to choosing, or "stopping" until the reading stops. With `finish`
        it is deleted then. True when nothing is being read, so it can be now."""
        with self.database() as db:
            stage = self._stage(db)
            if stage == REVIEW:
                return True
            db.execute("update run set last_used = ?", (now,))
            if stage in (READING, STOPPING):
                db.execute("update run set stage = ?, finishing = max(finishing, ?)", (STOPPING, finish))
                return False
            if stage == WAITING:
                self._forget(db)
                db.execute("update run set stage = ?", (CHOOSING,))
            return True

    def stopped(self, now: float) -> bool:
        """The reading was cancelled, and has stopped. True when the user also
        pressed "Finish": then it has to be deleted."""
        with self.database() as db:
            self._forget(db)
            db.execute("update run set stage = ?, last_used = ?", (CHOOSING, now))
            return bool(db.execute("select finishing from run").fetchone()[0])

    def end(self, now: float, problem: str | None, docket: str | None = None, model: str = "",
            patients=(), documents=()) -> bool:
        """The reading ended. False when it was cancelled just before: then nothing
        is kept. The two hours without use start here.
        documents: from `review.to_keep`."""
        with self.database() as db:
            if db.execute("select stage from run").fetchone()[0] != READING:
                return False
            for number, d in enumerate(documents, 1):
                db.execute("update document set status = ?, patient = ?, service_date = ?, origin = ?, page_count = ?, "
                           "template = ?, outline = ? where position = ?",
                           (pack(d["status"]), d["patient"], d["service_date"], d["origin"], d["page_count"],
                            d["template"], d["outline"] and json.dumps(d["outline"]), number))
                db.executemany("insert into item (document, page, kind, fields) values (?, ?, ?, ?)",
                               [(number, page, kind, json.dumps(fields)) for page, kind, fields in d["items"]])
                db.executemany("insert into rejected (document, page, what, reason) values (?, ?, ?, ?)",
                               [(number, page, what, pack(reason)) for page, what, reason in d["rejected"]])
            db.execute("update run set stage = ?, problem = ?, docket = ?, model = ?, patients = ?, last_used = ?",
                       (REVIEW, problem, docket, model, json.dumps(patients), now))
            return True

    # --- after it ---

    def save(self, now: float) -> None:
        """"Save docket" was pressed. Whether the file is safe cannot be known."""
        with self.database() as db:
            if self._stage(db) != REVIEW or not db.execute("select docket from run").fetchone()[0]:
                raise Refused("refused.no_docket")
            db.execute("update run set saved = 1, last_used = ?", (now,))

    def mark(self, number: int, mark: str | None, now: float) -> None:
        """What the user says of one copy. Nothing else changes."""
        with self.database() as db:
            if not db.execute("update item set mark = ? where id = ?", (mark, number)).rowcount:
                raise Refused("refused.no_item")
            db.execute("update run set last_used = ?", (now,))

    def marks(self) -> int:
        """How many items have one."""
        with self.database() as db:
            return db.execute("select count(mark) from item").fetchone()[0]

    def change_sources(self, now: float) -> None:
        """Back to choosing, with the files and the options. What was read is dropped."""
        with self.database() as db:
            if self._stage(db) != REVIEW:
                raise Refused("refused.not_choosing")
            self._forget(db)
            db.execute("update run set stage = ?, last_used = ?", (CHOOSING, now))
        self.unwritten.pop(self.folder.name, None)


def check_file(name: str, size: int) -> None:
    """Whether a file can be taken at all, whatever the run already has."""
    if not name.lower().endswith(FORMATS):
        raise Refused("refused.format", name=name, formats=", ".join(f[1:].upper() for f in FORMATS))
    if size > MOST_FILE_BYTES:
        raise Refused("refused.file_too_big", name=name, limit=MOST_FILE_BYTES // 1_000_000)


class Runs:
    """All the runs of this GUI. It holds the folder until `close`."""

    def __init__(self, temporary: Path, clock=time.time):
        self.clock = clock
        self._one_at_a_time = threading.Lock()
        self._unwritten = {}
        self.folder = private_folder(temporary)
        self._lock = os.open(self.folder / "lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(self._lock)
            raise AlreadyRunning from None
        self.delete_all()  # what a crash or a power cut left

    def _folders(self) -> list[Path]:
        """Only what this program makes: a run's folder, or one half deleted."""
        return [p for p in self.folder.iterdir() if p.is_dir() and not p.is_symlink() and (
            p.name.startswith(_DELETED) or len(p.name) == 64 and not set(p.name) - set("0123456789abcdef"))]

    def _run_of(self, key: str) -> Run:
        return Run(self.folder / hashlib.sha256(key.encode("utf-8", "replace")).hexdigest(), self._unwritten)

    def create(self) -> tuple[str, Run]:
        """A new run and the key that opens it. The key itself is not kept."""
        with self._one_at_a_time:
            if len([p for p in self._folders() if not p.name.startswith(_DELETED)]) >= MOST_RUNS:
                raise TooManyRuns
            key = secrets.token_urlsafe(32)
            run = self._run_of(key)
            run.folder.mkdir(mode=0o700)
        try:
            with contextlib.closing(sqlite3.connect(run.folder / "run.sqlite")) as db, db:
                db.executescript(_SCHEMA)
                db.execute("insert into run (stage, last_used) values (?, ?)", (CHOOSING, self.clock()))
        except BaseException:  # a full disk, for example: no half-made run is left
            shutil.rmtree(run.folder, ignore_errors=True)
            raise
        return key, run

    def open(self, key: str | None) -> Run | None:
        """The run this key opens. None when there is none, or its time is over."""
        if not key:
            return None
        run = self._run_of(key)
        try:
            left = run.time_left(self.clock())
        except NoRun:
            return None
        if left is not None and left <= 0:
            self.delete(run)
            return None
        return run

    def delete(self, run: Run) -> None:
        """It stops being a run at once, and then its files are removed."""
        gone = self.folder / f"{_DELETED}{secrets.token_hex(8)}"
        try:
            run.folder.rename(gone)
        except FileNotFoundError:
            return  # someone else deleted it
        finally:
            self._unwritten.pop(run.folder.name, None)
        shutil.rmtree(gone)

    def delete_old(self) -> None:
        """The runs whose time is over, and what an earlier try could not remove."""
        for folder in self._folders():
            if folder.name.startswith(_DELETED):
                shutil.rmtree(folder, ignore_errors=True)
                continue
            try:
                run = Run(folder, self._unwritten)
                left = run.time_left(self.clock())
            except (NoRun, sqlite3.Error, TypeError):
                continue  # deleted meanwhile, or still being made
            if left is not None and left <= 0:
                self.delete(run)

    def delete_all(self) -> None:
        """A request may be deleting or writing at the same moment, so it looks again."""
        for _ in range(5):
            for folder in self._folders():
                shutil.rmtree(folder, ignore_errors=True)
            if not self._folders():
                return
            time.sleep(0.1)
        raise NotDeleted(self.folder)

    def close(self) -> None:
        try:
            self.delete_all()
        finally:
            os.close(self._lock)  # lets another GUI start
