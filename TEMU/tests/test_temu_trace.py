#!/usr/bin/env python3
"""Golden Trace regression tests using raw MiniMIPS32_Lite instructions."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from temu_runner import TEMU_DIR, run_temu, write_bins
from test_temu_isa import GOOD_TRAP, i_type, r_type


class GoldenTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["make"], cwd=TEMU_DIR, check=True, timeout=30)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wd = Path(tmp.name)
        self.trace = self.wd / "trace.txt"

    def check_trace(self, words, expected, commands="c\nq\n"):
        write_bins(self.wd, [*words, GOOD_TRAP])
        proc = run_temu(commands, self.wd, "trace")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("HIT GOOD TRAP", proc.stdout)
        self.assertEqual(self.trace.read_bytes(), expected)
        return proc.stdout

    def test_delay_slot_across_stops(self):
        words = [
            i_type(0x09, 0, 8, 1),     # addiu $t0, $zero, 1
            i_type(0x04, 8, 8, 2),     # beq to 0x80000010
            i_type(0x0D, 8, 8, 0),     # delay slot writes the same value
            i_type(0x09, 0, 9, 9),     # skipped
            r_type(8, 8, 9, 0x26),     # xor writes the value zero
        ]
        expected = (b"80000000 08 00000001\n"
                    b"80000008 08 00000001\n"
                    b"80000010 09 00000000\n")
        self.check_trace(words, expected)
        self.check_trace(words, expected, "si\nsi\nsi\nsi\nsi\nq\n")
        for expr in ("$t0", "$pc == 0x80000008", "$pc == 0x80000010"):
            with self.subTest(watchpoint=expr):
                out = self.check_trace(words, expected, f"w {expr}\nc\nd 0\nc\nq\n")
                self.assertIn(f"Watchpoint 0 triggered: {expr}", out)

    def test_loads_stores_and_zero_register(self):
        self.check_trace([
            i_type(0x0F, 0, 16, 0x8001),  # lui $s0, 0x8001
            i_type(0x0D, 0, 31, 0xABCD),  # ori $ra, $zero, 0xabcd
            i_type(0x2B, 16, 31, 0),      # sw
            i_type(0x28, 16, 31, 2),      # sb
            i_type(0x23, 16, 0, 0),       # lw into $zero
            i_type(0x20, 16, 10, 1),      # lb sign-extends 0xab
            i_type(0x23, 16, 11, 0),      # lw
            r_type(10, 11, 0, 0x21),      # addu into $zero
        ], b"80000000 10 80010000\n"
           b"80000004 1f 0000abcd\n"
           b"80000014 0a ffffffab\n"
           b"80000018 0b 00cdabcd\n")

    def test_logical_writebacks(self):
        self.check_trace([
            i_type(0x09, 0, 8, -1),
            i_type(0x0C, 8, 9, 0xABCD),  # andi zero-extends its immediate
            i_type(0x0F, 0, 10, 0x1234),
            r_type(9, 10, 10, 0x25),     # or overwrites a source
        ], b"80000000 08 ffffffff\n"
           b"80000004 09 0000abcd\n"
           b"80000008 0a 12340000\n"
           b"8000000c 0a 1234abcd\n")

    def test_overflow_suppresses_only_the_failed_add(self):
        out = self.check_trace([
            i_type(0x0F, 0, 8, 0x7FFF),
            i_type(0x0D, 8, 8, 0xFFFF),
            i_type(0x09, 0, 9, 1),
            r_type(8, 9, 10, 0x20),   # signed overflow
            r_type(8, 9, 10, 0x21),   # addu wraps
            r_type(10, 10, 11, 0x20), # negative overflow
            r_type(9, 9, 11, 0x20),   # ordinary add
        ], b"80000000 08 7fff0000\n"
           b"80000004 08 7fffffff\n"
           b"80000008 09 00000001\n"
           b"80000010 0a 80000000\n"
           b"80000018 0b 00000002\n")
        self.assertEqual(out.count("Integer overflow in add"), 2)

    def test_loop_preserves_dynamic_order(self):
        self.check_trace([
            i_type(0x09, 0, 8, 2),    # loop counter
            i_type(0x09, 8, 8, -1),
            i_type(0x05, 8, 0, -2),   # bne taken once, then falls through
            i_type(0x09, 9, 9, 1),    # delay slot executes twice
            i_type(0x01, 8, 1, 2),    # bgez taken for zero
            r_type(0, 9, 10, 0, 1),   # sll in delay slot
            i_type(0x09, 0, 10, 42),  # skipped
            r_type(9, 10, 11, 4),     # sllv
        ], b"80000000 08 00000002\n"
           b"80000004 08 00000001\n"
           b"8000000c 09 00000001\n"
           b"80000004 08 00000000\n"
           b"8000000c 09 00000002\n"
           b"80000014 0a 00000004\n"
           b"8000001c 0b 00000010\n")

    def test_new_session_truncates_trace(self):
        write_bins(self.wd, [i_type(0x09, 0, 8, 1), GOOD_TRAP])
        proc = run_temu("si\n", self.wd)  # EOF before trap
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.trace.read_bytes(), b"80000000 08 00000001\n")
        self.check_trace([0], b"")  # nop and trap, no writes

    def test_open_error(self):
        self.trace.mkdir()
        write_bins(self.wd, [GOOD_TRAP])
        proc = run_temu("q\n", self.wd)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("trace.txt", proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
