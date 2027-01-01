"""The runs: a private folder for each, the key that opens it, and its deletion.

Everything the GUI holds is inside one folder that only the Mac's user can open.
Deleting a run is deleting its folder."""
import contextlib
import fcntl
import hashlib
import os
import secrets
import shutil
import sqlite3
import stat
import threading
import time
from dataclasses import dataclass
from pathlib import Path

NAME = "md-visit-docket-gui"  # inside the system's temporary folder
IDLE = 2 * 60 * 60   # seconds without use after which a run is deleted
WARNING = 10 * 60    # seconds before that when an open page says so
MOST_RUNS = 5        # held at once

CHOOSING, WAITING, READING, STOPPING, REVIEW = "choosing", "waiting", "reading", "stopping", "review"
BUSY = (WAITING, READING, STOPPING)  # the time in these does not count as without use

_DELETED = "deleted-"
_SCHEMA = """
create table run (
    stage text not null,
    last_used real not null,
    saved integer not null default 0,
    docket text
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


@dataclass(frozen=True)
class Run:
    folder: Path

    @contextlib.contextmanager
    def database(self):
        """One connection, closed at the end. Never makes the file again after
        the run is deleted: then it raises NoRun."""
        try:
            connection = sqlite3.connect(f"{(self.folder / 'run.sqlite').as_uri()}?mode=rw",
                                         uri=True, timeout=10)
            try:
                with connection:
                    yield connection
            finally:
                connection.close()
        except sqlite3.OperationalError:
            if self.folder.exists():
                raise
            raise NoRun from None

    def _get(self, column):
        with self.database() as db:
            return db.execute(f"select {column} from run").fetchone()[0]

    @property
    def stage(self) -> str:
        return self._get("stage")

    def used(self, now: float) -> None:
        with self.database() as db:
            db.execute("update run set last_used = ?", (now,))

    def go_to(self, stage: str, now: float) -> None:
        """The two hours start again, so they are counted from the end of a reading."""
        with self.database() as db:
            db.execute("update run set stage = ?, last_used = ?", (stage, now))

    def time_left(self, now: float) -> float | None:
        """Seconds until it is deleted. None while it waits or is being read."""
        with self.database() as db:
            stage, last_used = db.execute("select stage, last_used from run").fetchone()
        return None if stage in BUSY else last_used + IDLE - now


class Runs:
    """All the runs of this GUI. It holds the folder until `close`."""

    def __init__(self, temporary: Path, clock=time.time):
        self.clock = clock
        self._one_at_a_time = threading.Lock()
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

    def _folder_of(self, key: str) -> Path:
        return self.folder / hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()

    def create(self) -> tuple[str, Run]:
        """A new run and the key that opens it. The key itself is not kept."""
        with self._one_at_a_time:
            if len([p for p in self._folders() if not p.name.startswith(_DELETED)]) >= MOST_RUNS:
                raise TooManyRuns
            key = secrets.token_urlsafe(32)
            run = Run(self._folder_of(key))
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
        run = Run(self._folder_of(key))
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
        shutil.rmtree(gone)

    def delete_old(self) -> None:
        """The runs whose time is over, and what an earlier try could not remove."""
        for folder in self._folders():
            if folder.name.startswith(_DELETED):
                shutil.rmtree(folder, ignore_errors=True)
                continue
            try:
                left = Run(folder).time_left(self.clock())
            except (NoRun, sqlite3.Error, TypeError):
                continue  # deleted meanwhile, or still being made
            if left is not None and left <= 0:
                self.delete(Run(folder))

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
