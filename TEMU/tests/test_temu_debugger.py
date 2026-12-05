#!/usr/bin/env python3
"""Automated regression suite for the TEMU console debugger (Sections 3.0 - 3.4)."""

import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TEMU_DIR = Path(__file__).resolve().parent.parent
TEMU_BIN = TEMU_DIR / "build" / "temu"

LOGIC_INST_WORDS = [
    0x3C011010,  # 0x80000000: lui $at, 0x1010
    0x34211010,  # 0x80000004: ori $at, $at, 0x1010
    0x3C020101,  # 0x80000008: lui $v0, 0x0101
    0x34421111,  # 0x8000000c: ori $v0, $v0, 0x1111
    0x00224024,  # 0x80000010: and $t0, $at, $v0
    0x4A000000,  # 0x80000014: temu_trap (HIT_GOOD_TRAP)
]

DATA_WORDS = [0x11223344, 0x55667788, 0xAABBCCDD, 0xDEADBEEF]


def write_test_bins(workdir: Path, empty_data: bool = False) -> None:
    inst_bytes = b"".join(struct.pack("<I", w) for w in LOGIC_INST_WORDS)
    (workdir / "inst.bin").write_bytes(inst_bytes)
    if empty_data:
        (workdir / "data.bin").write_bytes(b"")
    else:
        data_bytes = b"".join(struct.pack("<I", w) for w in DATA_WORDS)
        (workdir / "data.bin").write_bytes(data_bytes)


def run_temu(commands: str, workdir: Path) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [str(TEMU_BIN), "logic"],
        input=commands,
        text=True,
        capture_output=True,
        cwd=str(workdir),
        timeout=15,
    )
    return proc


def assert_contains(output: str, pattern: str, msg: str) -> None:
    if pattern not in output:
        raise AssertionError(f"{msg}\nExpected substring: {pattern!r}\nActual output:\n{output}")


def assert_regex(output: str, pattern: str, msg: str) -> None:
    if re.search(pattern, output, re.MULTILINE) is None:
        raise AssertionError(f"{msg}\nExpected regex: {pattern!r}\nActual output:\n{output}")


def test_build_zero_warnings() -> None:
    proc = subprocess.run(
        ["bash", "-c", "make clean-temu && make"],
        cwd=str(TEMU_DIR),
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"Build failed:\n{proc.stdout}\n{proc.stderr}"
    assert proc.stderr.strip() == "", f"Unexpected compiler warnings:\n{proc.stderr}"
    assert TEMU_BIN.exists(), "TEMU binary was not generated"


def test_help_eof_and_empty_data_bin() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        write_test_bins(wd, empty_data=False)

        # help lists all 9 commands
        proc = run_temu("help\nq\n", wd)
        assert proc.returncode == 0, f"Non-zero exit on help: {proc.returncode}"
        for cmd in ["help", "c", "q", "si", "info", "p", "x", "w", "d"]:
            assert_regex(proc.stdout, rf"^{cmd} - ", f"Missing '{cmd}' in help output")

        # EOF exits cleanly with code 0
        proc = run_temu("", wd)
        assert proc.returncode == 0, f"Non-zero exit on EOF: {proc.returncode}"

        # 0-byte data.bin + temu_trap log check
        write_test_bins(wd, empty_data=True)
        proc = run_temu("c\nq\n", wd)
        assert proc.returncode == 0, f"Non-zero exit with empty data.bin: {proc.returncode}"
        assert_contains(proc.stdout, "HIT GOOD TRAP", "HIT GOOD TRAP missing with empty data.bin")
        log_text = (wd / "log.txt").read_text()
        assert_contains(log_text, "temu_trap", "temu_trap assembly missing in log.txt")


def test_basic_commands() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        write_test_bins(wd)

        cmds = "\n".join([
            "info r",
            "x 6 0x80000000",
            "x 4 0x80010000",
            "si",
            "info r",
            "si 4",
            "info r",
            "si 0",
            "si abc",
            "c",
            "q",
            "",
        ])
        proc = run_temu(cmds, wd)
        assert proc.returncode == 0, f"Unexpected exit code: {proc.returncode}\n{proc.stderr}"
        out = proc.stdout

        # Initial registers & $v1 prefix
        assert_regex(out, r"^\$v1\s+0x00000000\s+0$", "$v1 register missing '$' prefix")
        assert_regex(out, r"^\$pc\s+0x80000000\s+", "Initial $pc mismatch")

        # x 6 0x80000000
        for i, word in enumerate(LOGIC_INST_WORDS):
            assert_contains(out, f"0x{0x80000000 + i * 4:08x}:  0x{word:08x}", f".text word {i} mismatch")

        # x 4 0x80010000
        for i, word in enumerate(DATA_WORDS):
            assert_contains(out, f"0x{0x80010000 + i * 4:08x}:  0x{word:08x}", f".data word {i} mismatch")

        # After si: $pc == 0x80000004, $at == 0x10100000
        assert_regex(out, r"^\$at\s+0x10100000\s+", "After si: $at mismatch")
        assert_regex(out, r"^\$pc\s+0x80000004\s+", "After si: $pc mismatch")

        # After si 4: $pc == 0x80000014, $at == 0x10101010, $v0 == 0x01011111, $t0 == 0x00001010
        assert_regex(out, r"^\$at\s+0x10101010\s+", "After si 4: $at mismatch")
        assert_regex(out, r"^\$v0\s+0x01011111\s+", "After si 4: $v0 mismatch")
        assert_regex(out, r"^\$t0\s+0x00001010\s+", "After si 4: $t0 mismatch")
        assert_regex(out, r"^\$pc\s+0x80000014\s+", "After si 4: $pc mismatch")

        # Invalid si arguments
        assert_contains(out, "Invalid argument for 'si': '0'", "si 0 should report error")
        assert_contains(out, "Invalid argument for 'si': 'abc'", "si abc should report error")

        # Final HIT GOOD TRAP
        assert_contains(out, "HIT GOOD TRAP", "c should reach HIT GOOD TRAP")


def test_expressions() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        write_test_bins(wd)

        valid_cases = [
            ("p 5 + 4 * 3 / 2 - 1", "0x0000000a (10)"),
            ("p ( 4 + 3 * ( 2 - 1 ) ) * ( 1 + 2 )", "0x00000015 (21)"),
            ("p 10 - 3 - 2", "0x00000005 (5)"),
            ("p 0x10 + 0X20", "0x00000030 (48)"),
            ("p $at + $t0", "0x10102020 (269492256)"),
            ("p $pc", "0x80000014 (2147483668)"),
            ("p $v1", "0x00000000 (0)"),
            ("p $ra", "0x00000000 (0)"),
            ("p $zero", "0x00000000 (0)"),
            ("p $1", "0x10101010 (269488144)"),
            ("p ($t0 == 0x1010) && ($at != 0)", "0x00000001 (1)"),
            ("p !0 || (1 == 2)", "0x00000001 (1)"),
            ("p !($t0 == 0x1010)", "0x00000000 (0)"),
            ("p 1 + -1", "0x00000000 (0)"),
            ("p --5", "0x00000005 (5)"),
            ("p -(3 + 2)", "0xfffffffb (4294967291)"),
            ("p *0x80000000", "0x3c011010 (1006702608)"),
            ("p *($pc - 4)", "0x00224024 (2244644)"),
            ("p *(0x80010000 + 12)", "0xdeadbeef (3735928559)"),
            ("p !*0x80000000", "0x00000000 (0)"),
        ]

        invalid_cases = [
            "p (4 + 3)) * ((2 - 1)",
            "p 10 / (3 - 3)",
            "p 1 +",
            "p $notexist",
            "p @@@",
            "p ()",
            "p )(",
            "p *0x8fffffff",
        ]

        lines = ["si 5"]
        lines.extend(cmd for cmd, _ in valid_cases)
        lines.append("x 2 $pc - 8")
        lines.extend(invalid_cases)
        lines.append("x 10 0x8fffffff")
        lines.append("q")
        lines.append("")

        proc = run_temu("\n".join(lines), wd)
        assert proc.returncode == 0, f"Unexpected exit code: {proc.returncode}\n{proc.stderr}"
        out = proc.stdout

        for cmd, expected in valid_cases:
            assert_contains(out, f"{cmd}\n{expected}", f"Expression failed: {cmd}")

        assert_contains(out, "0x8000000c:  0x34421111", "x 2 $pc - 8 word 0 mismatch")
        assert_contains(out, "0x80000010:  0x00224024", "x 2 $pc - 8 word 1 mismatch")

        for cmd in invalid_cases:
            expr_part = cmd[2:]
            assert_contains(out, f"Invalid expression: '{expr_part}'", f"Invalid expr did not report error: {cmd}")

        assert_contains(out, "Memory address out of range", "Out-of-range x did not report error")


def test_watchpoints() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        write_test_bins(wd)

        cmds = "\n".join([
            "info w",
            "w $at == 0x10101010",
            "w $pc == 0x80000010",
            "w *0x80000000",
            "info w",
            "c",
            "info r",
            "c",
            "info r",
            "d 0",
            "info w",
            "d 99",
            "w 1 / 0",
            "c",
            "c",
            "q",
            "",
        ])
        proc = run_temu(cmds, wd)
        assert proc.returncode == 0, f"Unexpected exit code: {proc.returncode}\n{proc.stderr}"
        out = proc.stdout

        # Initial info w
        assert_contains(out, "(temu) info w\nNo watchpoints.", "Initial info w mismatch")

        # Creation of 0, 1, 2
        assert_contains(out, "Watchpoint 0: $at == 0x10101010", "WP 0 creation missing")
        assert_contains(out, "Watchpoint 1: $pc == 0x80000010", "WP 1 creation missing")
        assert_contains(out, "Watchpoint 2: *0x80000000", "WP 2 creation missing")

        # First c triggers WP 0 at $pc == 0x80000008, $at == 0x10101010
        assert_contains(
            out,
            "Watchpoint 0 triggered: $at == 0x10101010\n  Old value = 0x00000000 (0)\n  New value = 0x00000001 (1)",
            "WP 0 trigger mismatch",
        )
        # Second c triggers WP 1 at $pc == 0x80000010 with $t0 == 0
        assert_contains(
            out,
            "Watchpoint 1 triggered: $pc == 0x80000010\n  Old value = 0x00000000 (0)\n  New value = 0x00000001 (1)",
            "WP 1 breakpoint trigger mismatch",
        )

        # Verify register snapshots between stops
        parts = out.split("(temu) info r\n")
        assert len(parts) == 3, f"Expected 2 info r blocks, got {len(parts) - 1}"
        stop1_regs = parts[1].split("(temu) ")[0]
        stop2_regs = parts[2].split("(temu) ")[0]
        assert_regex(stop1_regs, r"^\$pc\s+0x80000008\s+", "Stop 1 $pc should be 0x80000008")
        assert_regex(stop1_regs, r"^\$at\s+0x10101010\s+", "Stop 1 $at should be 0x10101010")
        assert_regex(stop2_regs, r"^\$pc\s+0x80000010\s+", "Stop 2 $pc should be 0x80000010")
        assert_regex(stop2_regs, r"^\$t0\s+0x00000000\s+", "Stop 2 $t0 should still be 0")

        # Deletion and error handling
        assert_contains(out, "Watchpoint 0 deleted.", "WP 0 deletion missing")
        info_w_after_del = out.split("(temu) d 0\n")[1].split("(temu) d 99\n")[0]
        assert "0\t$at == 0x10101010" not in info_w_after_del, "Deleted WP 0 still listed"
        assert "1\t$pc == 0x80000010" in info_w_after_del, "WP 1 missing after deleting WP 0"
        assert "2\t*0x80000000" in info_w_after_del, "WP 2 missing after deleting WP 0"

        assert_contains(out, "Watchpoint 99 not found.", "d 99 should report not found")
        assert_contains(out, "Invalid watchpoint expression: '1 / 0'", "w 1 / 0 should report invalid")

        # Third c: WP 1 transitions 1 -> 0; fourth c: HIT GOOD TRAP
        assert_contains(
            out,
            "Watchpoint 1 triggered: $pc == 0x80000010\n  Old value = 0x00000001 (1)\n  New value = 0x00000000 (0)",
            "WP 1 leaving breakpoint trigger mismatch",
        )
        assert_contains(out, "HIT GOOD TRAP", "Final c did not reach HIT GOOD TRAP")

        # Pool exhaustion and reuse check (32 watchpoints max)
        pool_cmds = [f"w {i}" for i in range(33)] + ["d 5", "w 1234", "q", ""]
        proc = run_temu("\n".join(pool_cmds), wd)
        assert proc.returncode == 0, "Pool exhaustion test crashed"
        assert_contains(proc.stdout, "No free watchpoint available", "33rd watchpoint should report pool full")
        assert_contains(proc.stdout, "Watchpoint 5: 1234", "Freed watchpoint 5 should be reusable")


def main() -> int:
    tests = [
        ("3.1 Build (zero warnings)", test_build_zero_warnings),
        ("3.0/3.1 Help, EOF & empty data.bin", test_help_eof_and_empty_data_bin),
        ("3.2 Basic commands (si, info r, x)", test_basic_commands),
        ("3.3 Expression evaluator (p & x EXPR)", test_expressions),
        ("3.4 Watchpoints & breakpoint simulation", test_watchpoints),
    ]
    for name, fn in tests:
        fn()
        print(f"[PASS] {name}")
    print("\nAll TEMU debugger acceptance tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
