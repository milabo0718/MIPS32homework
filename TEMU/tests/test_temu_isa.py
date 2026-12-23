#!/usr/bin/env python3
"""Machine-code tests for MiniMIPS32_Lite. No cross-compiler required."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from temu_runner import TEMU_DIR, run_temu, write_bins

ENTRY = 0x80000000
GOOD_TRAP = 0x4A000000


def field(value, bits):
    if not 0 <= value < (1 << bits):
        raise ValueError(f"{value} does not fit in {bits} unsigned bits")
    return value


def i_type(opcode, rs, rt, imm):
    if not -0x8000 <= imm <= 0xFFFF:
        raise ValueError(f"invalid 16-bit immediate: {imm}")
    return (field(opcode, 6) << 26 | field(rs, 5) << 21 |
            field(rt, 5) << 16 | (imm & 0xFFFF))


def r_type(rs, rt, rd, funct, shamt=0):
    return (field(rs, 5) << 21 | field(rt, 5) << 16 | field(rd, 5) << 11 |
            field(shamt, 5) << 6 | field(funct, 6))


class EncodingTests(unittest.TestCase):
    def test_known_words(self):
        self.assertEqual(r_type(1, 2, 8, 0x24), 0x00224024)     # and
        self.assertEqual(r_type(0, 8, 9, 0, 31), 0x00084FC0)   # sll
        self.assertEqual(i_type(0x09, 0, 8, -1), 0x2408FFFF)   # addiu
        self.assertEqual(i_type(0x2B, 16, 8, 4), 0xAE080004)   # sw
        self.assertEqual(i_type(0x01, 8, 1, -2), 0x0501FFFE)   # bgez

    def test_little_endian_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp)
            write_bins(wd, [i_type(0x0F, 0, 8, 0x8001), GOOD_TRAP], [0x11223344])
            self.assertEqual((wd / "inst.bin").read_bytes(), bytes.fromhex("0180083c 0000004a"))
            self.assertEqual((wd / "data.bin").read_bytes(), bytes.fromhex("44332211"))


class InstructionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["make"], cwd=TEMU_DIR, check=True, timeout=30)

    def check_program(self, words, expected, *, data=(), steps=None, assembly=None):
        # Stop before the trap so the PC and register snapshot describe the same step.
        trap_pc = ENTRY + 4 * len(words)
        checks = {"$pc": trap_pc, **expected}
        commands = [f"si {len(words) if steps is None else steps}"]
        commands.extend(f"p {expr}" for expr in checks)
        commands.extend(["si", "q", ""])
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp)
            write_bins(wd, [*words, GOOD_TRAP], data)
            proc = run_temu("\n".join(commands), wd, "isa")
            log = (wd / "log.txt").read_text().splitlines()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for expr, value in checks.items():
            self.assertIn(f"p {expr}\n0x{value:08x} ({value})\n", proc.stdout)
        self.assertIn("HIT GOOD TRAP", proc.stdout)
        self.assertIn(f"at $pc = 0x{trap_pc:08x}", proc.stdout)
        if assembly is not None:
            # Each log line begins with a virtual PC and four instruction bytes.
            self.assertEqual(len(log), len(assembly) + 1)
            for i, inst in enumerate([*assembly, "temu_trap"]):
                fields = log[i].split()
                self.assertEqual(fields[0], f"{ENTRY + 4 * i:08x}:")
                self.assertEqual(" ".join(fields[5:]), inst)

    def test_logic_and_sequential_pc(self):
        self.check_program([
            i_type(0x0F, 0, 8, 0x8001),  # lui $t0, 0x8001
            i_type(0x0D, 8, 8, 0xABCD),  # ori $t0, $t0, 0xabcd
            i_type(0x0D, 0, 9, 0xFF00),  # ori $t1, $zero, 0xff00
            r_type(8, 9, 10, 0x24),      # and $t2, $t0, $t1
        ], {"$t0": 0x8001ABCD, "$t1": 0xFF00, "$t2": 0xAB00, "$zero": 0})

    def test_logical_operations(self):
        self.check_program([
            i_type(0x0F, 0, 8, 0xF0F0),
            i_type(0x0D, 8, 8, 0xABCD),
            i_type(0x0C, 8, 9, 0x80FF),
            i_type(0x0D, 0, 10, 0x8FF0),
            r_type(8, 10, 11, 0x25),
            r_type(8, 10, 12, 0x26),
            r_type(9, 10, 13, 0x24),
        ], {
            "$t0": 0xF0F0ABCD, "$t1": 0x80CD, "$t2": 0x8FF0,
            "$t3": 0xF0F0AFFD, "$t4": 0xF0F0243D, "$t5": 0x80C0,
        }, assembly=[
            "lui $t0, 0xf0f0", "ori $t0, $t0, 0xabcd", "andi $t1, $t0, 0x80ff",
            "ori $t2, $zero, 0x8ff0", "or $t3, $t0, $t2", "xor $t4, $t0, $t2",
            "and $t5, $t1, $t2",
        ])

    def test_arithmetic(self):
        self.check_program([
            i_type(0x09, 0, 8, -1),  # addiu $t0, $zero, -1
            i_type(0x09, 0, 0, 9),   # addiu $zero, $zero, 9
            i_type(0x09, 0, 9, 2),   # addiu $t1, $zero, 2
            r_type(8, 9, 10, 0x21),  # addu $t2, $t0, $t1
            i_type(0x0F, 0, 11, 0x7FFF),
            i_type(0x0D, 11, 11, 0xFFFF),
            r_type(10, 11, 11, 0x20),  # signed overflow leaves rd unchanged
        ], {"$zero": 0, "$t0": 0xFFFFFFFF, "$t1": 2, "$t2": 1, "$t3": 0x7FFFFFFF},
            assembly=[
                "addiu $t0, $zero, -1", "addiu $zero, $zero, 9", "addiu $t1, $zero, 2",
                "addu $t2, $t0, $t1", "lui $t3, 0x7fff", "ori $t3, $t3, 0xffff",
                "add $t3, $t2, $t3",
            ])

    def test_addiu_boundaries(self):
        self.check_program([
            i_type(0x09, 0, 8, -32768),
            i_type(0x09, 0, 9, 32767),
            i_type(0x09, 8, 10, 32767),
            i_type(0x09, 10, 10, 1),
        ], {"$t0": 0xFFFF8000, "$t1": 0x7FFF, "$t2": 0})

    def test_zero_destination(self):
        for name, word in [
            ("lui", i_type(0x0F, 0, 0, 1)),
            ("ori", i_type(0x0D, 8, 0, 2)),
            ("andi", i_type(0x0C, 8, 0, 1)),
            ("addiu", i_type(0x09, 8, 0, 1)),
            ("and", r_type(8, 8, 0, 0x24)),
            ("or", r_type(8, 0, 0, 0x25)),
            ("xor", r_type(8, 0, 0, 0x26)),
            ("add", r_type(8, 8, 0, 0x20)),
            ("addu", r_type(8, 8, 0, 0x21)),
        ]:
            with self.subTest(instruction=name):
                self.check_program([
                    i_type(0x0D, 0, 8, 1), word, r_type(0, 8, 9, 0x21),
                ], {"$zero": 0, "$0": 0, "$t0": 1, "$t1": 1})

    @unittest.skip("D3: sb, lb, lw and sw")
    def test_memory(self):
        self.check_program([
            i_type(0x0F, 0, 16, 0x8001),  # lui $s0, 0x8001
            i_type(0x0D, 0, 8, 0xFF80),   # ori $t0, $zero, 0xff80
            i_type(0x28, 16, 8, 1),       # sb $t0, 1($s0)
            i_type(0x20, 16, 9, 1),       # lb $t1, 1($s0)
            i_type(0x23, 16, 10, 0),      # lw $t2, 0($s0)
            i_type(0x2B, 16, 10, 4),      # sw $t2, 4($s0)
        ], {"$t1": 0xFFFFFF80, "$t2": 0x11228044, "*0x80010004": 0x11228044},
            data=[0x11223344, 0])

    @unittest.skip("D4: taken beq without a delay slot")
    def test_branch(self):
        self.check_program([
            i_type(0x04, 0, 0, 1),  # beq $zero, $zero, +1
            i_type(0x0D, 0, 8, 1),  # skipped
            i_type(0x0D, 0, 9, 2),  # branch target
        ], {"$t0": 0, "$t1": 2}, steps=2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
