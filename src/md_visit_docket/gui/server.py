"""The command that starts the web GUI, `md-visit-docket-gui`."""
import argparse
import fcntl
import importlib.util
import logging
import os
import signal
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

from md_visit_docket import __version__
from md_visit_docket.cli import DEFAULT_ENDPOINT
from md_visit_docket.endpoint import EndpointNotLocal, EndpointUnreachable, check_local, is_local

DEFAULT_PORT = 8765
EVERYWHERE = "0.0.0.0"  # every IPv4 address of this Mac; app.py refuses who is not on the local network
ADDRESS_OF = 0xC0206921  # macOS, SIOCGIFADDR: asks the system for the IPv4 address of a connection
LOOK_EVERY = 30  # seconds between two looks for runs whose time is over


class CannotStart(Exception):
    """Exit code 1."""


class CannotClean(Exception):
    """Exit code 1. It stopped, and something is left."""


def _port(text: str) -> int:
    port = int(text)
    if not 1 <= port <= 65535:
        raise ValueError
    return port


_port.__name__ = "port"  # argparse shows it: "invalid port value"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md-visit-docket-gui",
        description="Use md-visit-docket in a browser, from any computer or tablet on the local "
                    "network. There is no login: anyone on that network can open it while it runs.")
    parser.add_argument("--port", type=_port, default=DEFAULT_PORT, metavar="N",
                        help=f"port to listen on (default: {DEFAULT_PORT})")
    parser.add_argument("--endpoint", metavar="URL",
                        help="model endpoint base URL (default: $PEPA_DOCKET_ENDPOINT, "
                             f"else {DEFAULT_ENDPOINT})")
    parser.add_argument("--model", metavar="NAME",
                        help="model name as llama-swap knows it (default: $PEPA_DOCKET_MODEL)")
    parser.add_argument("--version", action="version", version=f"md-visit-docket-gui {__version__}")
    return parser


def _main_address() -> str | None:
    """The address this Mac itself would use on the network. Nothing is sent."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 9))
            return probe.getsockname()[0]
    except OSError:
        return None


def _cable_and_wifi() -> list[str]:
    """The address of each cable or Wi-Fi connection ("en0", "en7") that has one."""
    found = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        for _, name in socket.if_nameindex():
            if not name.startswith("en"):
                continue
            try:
                answer = fcntl.ioctl(probe, ADDRESS_OF, struct.pack("16s16x", name.encode()))
            except OSError:  # not connected
                continue
            found.append(socket.inet_ntoa(answer[20:24]))
    return found


def _network_addresses() -> list[str]:
    """The addresses other devices at home can use, the main one first. A Mac can be on
    two networks, by cable and by Wi-Fi, and a tablet may reach only one of them."""
    try:
        others = _cable_and_wifi()
    except OSError:
        others = []
    return [a for a in dict.fromkeys([_main_address(), *others])
            if a and is_local(a) and not a.startswith("127.")]


def _say_where(addresses: list[str], port: int) -> None:
    print(f"On this Mac: http://localhost:{port}")
    for address in addresses:
        words = "On another device at home" if address == addresses[0] else "If that one does not open there"
        print(f"{words}: http://{address}:{port}")


class _KindOnly(logging.Handler):
    """What the web server has to say, without texts that could quote something."""
    def emit(self, record):
        kind = record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else record.levelname.lower()
        print(f"md-visit-docket-gui: web server: {kind}", file=sys.stderr)


def _delete_old_runs(runs, stopped: threading.Event) -> None:
    while not stopped.wait(LOOK_EVERY):
        try:
            runs.delete_old()
        except Exception as e:  # tried again at the next look
            print(f"md-visit-docket-gui: could not delete an old run: {type(e).__name__}", file=sys.stderr)


def _stop(*_):
    raise SystemExit(0)


def serve(port: int, host: str, temporary: Path, model, clock) -> None:
    """Listen until it is told to stop, and delete everything then."""
    import waitress

    from md_visit_docket.gui.app import MOST_BYTES, create_app
    from md_visit_docket.gui.runs import AlreadyRunning, NotDeleted, NotPrivate, Runs
    from md_visit_docket.gui.worker import Worker

    signals = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)  # Ctrl+C, a request to stop, a closed terminal
    try:
        runs = Runs(temporary, clock)
    except AlreadyRunning:
        raise CannotStart("it is already running on this Mac") from None
    except NotPrivate as e:
        raise CannotStart(f"{e}: this folder is not private to this user, so it is not used. "
                          "Look at what it is, and remove it") from None
    except NotDeleted as e:
        raise CannotStart(f"{e}: what an earlier run left here could not be deleted. Delete it by hand") from None
    except OSError as e:
        raise CannotStart(f"its temporary folder cannot be used: {type(e).__name__}") from None
    stopped, before, worker = threading.Event(), {}, Worker(runs, model)
    try:
        before = {number: signal.signal(number, _stop) for number in signals}
        logger = logging.getLogger("waitress")
        logger.handlers, logger.propagate = [_KindOnly(logging.WARNING)], False
        try:
            server = waitress.create_server(
                create_app(runs, port, worker), host=host, port=port, ident=None, threads=8,
                max_request_body_size=MOST_BYTES + 10_000_000)  # so that the application refuses it first
        except OSError:
            raise CannotStart(f"port {port} is in use or not allowed; try another with --port") from None
        worker.start()
        threading.Thread(target=_delete_old_runs, args=(runs, stopped), daemon=True).start()
        _say_where(_network_addresses() if host == EVERYWHERE else [], port)
        print("Ctrl+C stops it and deletes everything it holds.", flush=True)
        server.run()
    finally:
        for number in signals:  # a second Ctrl+C must not interrupt the deletion
            signal.signal(number, signal.SIG_IGN)
        stopped.set()
        worker.leave()
        try:
            runs.close()
        except NotDeleted as e:
            raise CannotClean(f"{e}: not everything here could be deleted. Delete it by hand") from None
        worker.wait(5)  # a page being read; an answer of the model is not waited for
        for number, handler in before.items():
            signal.signal(number, handler)


def main(argv=None, environ=None, resolve=socket.getaddrinfo, host=EVERYWHERE, temporary=None,
         http=None, clock=time.time) -> int:
    args = build_parser().parse_args(argv)
    environ = os.environ if environ is None else environ
    missing = [name for name in ("flask", "waitress") if importlib.util.find_spec(name) is None]
    if missing:
        print("md-visit-docket-gui: the web part is not installed. In the project's folder: "
              ".venv/bin/pip install -e '.[gui]'", file=sys.stderr)
        return 2
    endpoint = args.endpoint or environ.get("PEPA_DOCKET_ENDPOINT") or DEFAULT_ENDPOINT
    try:
        check_local(endpoint, resolve)
    except EndpointNotLocal as e:
        print(f"md-visit-docket-gui: {e}", file=sys.stderr)
        return 2
    except EndpointUnreachable:
        pass  # the model may be off now; documents with a template do not need it
    from md_visit_docket.gui.worker import Model
    model = Model(endpoint, args.model or environ.get("PEPA_DOCKET_MODEL"), http, resolve)
    try:
        serve(args.port, host, Path(temporary or tempfile.gettempdir()), model, clock)
    except (CannotStart, CannotClean) as e:
        print(f"md-visit-docket-gui: {e}", file=sys.stderr)
        return 1
    except SystemExit:
        pass
    print("Stopped. Everything it held was deleted.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
