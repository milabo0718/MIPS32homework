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

    def check_program(self, words, expected, *, data=(), steps=None):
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
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for expr, value in checks.items():
            self.assertIn(f"p {expr}\n0x{value:08x} ({value})\n", proc.stdout)
        self.assertIn("HIT GOOD TRAP", proc.stdout)
        self.assertIn(f"at $pc = 0x{trap_pc:08x}", proc.stdout)

    def test_logic_and_sequential_pc(self):
        self.check_program([
            i_type(0x0F, 0, 8, 0x8001),  # lui $t0, 0x8001
            i_type(0x0D, 8, 8, 0xABCD),  # ori $t0, $t0, 0xabcd
            i_type(0x0D, 0, 9, 0xFF00),  # ori $t1, $zero, 0xff00
            r_type(8, 9, 10, 0x24),      # and $t2, $t0, $t1
        ], {"$t0": 0x8001ABCD, "$t1": 0xFF00, "$t2": 0xAB00, "$zero": 0})

    @unittest.skip("D2: addiu, addu and $zero write protection")
    def test_arithmetic(self):
        self.check_program([
            i_type(0x09, 0, 8, -1),  # addiu $t0, $zero, -1
            i_type(0x09, 0, 0, 9),   # addiu $zero, $zero, 9
            i_type(0x09, 0, 9, 2),   # addiu $t1, $zero, 2
            r_type(8, 9, 10, 0x21),  # addu $t2, $t0, $t1
        ], {"$zero": 0, "$t0": 0xFFFFFFFF, "$t1": 2, "$t2": 1})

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
