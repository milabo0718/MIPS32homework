"""Shared binary image writer and console runner for TEMU tests."""

import struct
import subprocess
from pathlib import Path
from typing import Iterable

TEMU_DIR = Path(__file__).resolve().parent.parent
TEMU_BIN = TEMU_DIR / "build" / "temu"


def write_bins(workdir: Path, instructions: Iterable[int], data: Iterable[int] = ()) -> None:
    for name, words in (("inst.bin", instructions), ("data.bin", data)):
        (workdir / name).write_bytes(b"".join(struct.pack("<I", word) for word in words))


def run_temu(commands: str, workdir: Path, program: str = "logic") -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(TEMU_BIN), program],
        input=commands,
        text=True,
        capture_output=True,
        cwd=workdir,
        timeout=15,
    )
