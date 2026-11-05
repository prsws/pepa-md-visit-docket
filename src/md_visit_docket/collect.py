"""Build the ordered list of input PDFs (spec section 4)."""
import re
from pathlib import Path


class InputError(Exception):
    """A problem with the inputs. The command exits with code 1."""


def natural_key(name: str):
    """Sort key: case-insensitive, with digit runs compared as numbers."""
    parts = re.split(r"(\d+)", name.casefold())
    return [int(p) if p.isdigit() else p for p in parts]


def _pdfs_in(folder: Path) -> list[Path]:
    found = [
        child for child in folder.iterdir()
        if child.is_file()
        and child.suffix.lower() == ".pdf"
        and not child.name.startswith(".")
    ]
    return sorted(found, key=lambda p: natural_key(p.name))


def collect_inputs(inputs: list[str]) -> list[Path]:
    """Files in the order given; each folder expanded in place."""
    paths: list[Path] = []
    for item in inputs:
        path = Path(item)
        if path.is_dir():
            paths.extend(_pdfs_in(path))
        else:
            paths.append(path)
    if not paths:
        raise InputError("no PDF files found in the inputs")
    seen: dict[Path, Path] = {}
    for path in paths:
        resolved = path.resolve()
        if resolved in seen:
            raise InputError(f"{path}: listed more than once")
        seen[resolved] = path
    return paths
