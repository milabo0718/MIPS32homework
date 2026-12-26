#!/usr/bin/env python3
"""Comprehensive regression tests for all 17 MiniMIPS32_Lite instructions in TEMU.

Mandatory 14: ori, lui, addu, bne, lw, sw, andi, or, xor, addiu, beq, lb, sb, sll
Random 3:     add, sllv, bgez
Plus existing framework instructions: and, temu_trap
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TEMU_DIR = Path(__file__).resolve().parent.parent
TEMU_BIN = TEMU_DIR / "build" / "temu"
LD_SCRIPT = TEMU_DIR / "mips_sc" / "default.ld"
MIPS_SRC_DIR = TEMU_DIR / "mips_sc" / "src"

DEFAULT_CODESOURCERY_BIN = Path.home() / "CodeSourcery" / "Sourcery_CodeBench_Lite_for_MIPS_ELF" / "bin"


def find_toolchain() -> tuple[str, str, str]:
    prefixes = [
        str(DEFAULT_CODESOURCERY_BIN / "mips-sde-elf-"),
        "mips-sde-elf-",
        "mipsel-linux-gnu-",
    ]
    for prefix in prefixes:
        cc = shutil.which(prefix + "gcc")
        ld = shutil.which(prefix + "ld")
        objcopy = shutil.which(prefix + "objcopy")
        if cc and ld and objcopy:
            return cc, ld, objcopy
    raise RuntimeError("No MIPS32 cross-compiler found (expected mips-sde-elf-gcc or mipsel-linux-gnu-gcc)")


def assemble_and_link(asm_path: Path, workdir: Path, toolchain: tuple[str, str, str]) -> None:
    cc, ld, objcopy = toolchain
    obj = workdir / "prog.o"
    elf = workdir / "prog.elf"
    subprocess.run(
        [cc, "-mips1", "-mfp32", "-EL", "-I", str(MIPS_SRC_DIR), "-c", str(asm_path), "-o", str(obj)],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [ld, "-T", str(LD_SCRIPT), "-EL", str(obj), "-o", str(elf)],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [objcopy, "-O", "binary", "-j", ".text", str(elf), str(workdir / "inst.bin")],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [objcopy, "-O", "binary", "-j", ".data", str(elf), str(workdir / "data.bin")],
        check=True,
        capture_output=True,
        text=True,
    )


def run_temu(commands: str, workdir: Path, prog_name: str = "test") -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [str(TEMU_BIN), prog_name],
        input=commands,
        text=True,
        capture_output=True,
        cwd=str(workdir),
        timeout=15,
    )
    assert proc.returncode == 0, f"TEMU exited with {proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    return proc


def parse_regs(output: str) -> dict[str, int]:
    regs: dict[str, int] = {}
    for m in re.finditer(r"^(\$[a-z0-9]+)\s+0x([0-9a-fA-F]{8})\s+", output, re.MULTILINE):
        regs[m.group(1)] = int(m.group(2), 16)
    return regs


def test_builtin_mem_s(toolchain: tuple[str, str, str]) -> None:
    """Run mips_sc/src/mem.S and verify both intermediate lb sign-extension and final sw/lw state."""
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        assemble_and_link(MIPS_SRC_DIR / "mem.S", wd, toolchain)

        # Verify lb sign extension ($v0 == 0xffffffff) by breaking right after lb (23 instructions executed)
        # and then continuing to HIT GOOD TRAP.
        out = run_temu("w $v0 == 0xffffffff\nc\np $v0\nd 0\nc\ninfo r\nx 4 0x80010000\nq\n", wd, "mem").stdout
        assert "Watchpoint 0 triggered: $v0 == 0xffffffff" in out, f"lb sign-extension not observed:\n{out}"
        assert "HIT GOOD TRAP" in out, f"mem.S did not hit good trap:\n{out}"
        assert "0x80010000:  0xffeeddcc" in out, f"sb little-endian layout mismatch:\n{out}"
        assert "0x80010008:  0x44556677" in out, f"sw layout mismatch:\n{out}"
        regs = parse_regs(out)
        assert regs["$v0"] == 0x44556677, f"Expected $v0=0x44556677, got 0x{regs['$v0']:08x}"
        assert regs["$zero"] == 0, "$zero was modified!"


def test_arith_logic_shift_and_zero_guard(toolchain: tuple[str, str, str]) -> None:
    """Test lui, ori, andi, and, or, xor, addiu, addu, add (incl. overflow), sll, sllv, $zero guard."""
    asm = r"""
#include "trap.h"
    .set noat
    .set noreorder
    .globl main
    .text
main:
    # $zero write protection
    lui   $zero, 0xffff
    ori   $zero, $zero, 0x1234
    addiu $zero, $zero, 99

    # lui, ori, andi (zero-extended imm)
    lui   $t0, 0x1234
    ori   $t0, $t0, 0xabcd       # $t0 = 0x1234abcd
    andi  $t1, $t0, 0xf0f0       # $t1 = 0x0000a0c0 (upper 16 bits cleared!)

    # and, or, xor
    lui   $t2, 0x0f0f
    ori   $t2, $t2, 0x0f0f       # $t2 = 0x0f0f0f0f
    and   $t3, $t0, $t2          # $t3 = 0x02040b0d
    or    $t4, $t0, $t2          # $t4 = 0x1f3fafcf
    xor   $t5, $t0, $t2          # $t5 = 0x1d3ba4c2

    # addiu (sign-extended imm) and addu (wrapping)
    addiu $s0, $zero, -1         # $s0 = 0xffffffff
    addiu $s1, $zero, -32768     # $s1 = 0xffff8000
    addiu $s2, $s0, 2            # $s2 = 0x00000001 (wrap)
    lui   $s3, 0x7fff
    ori   $s3, $s3, 0xffff       # $s3 = 0x7fffffff (INT32_MAX)
    addu  $s4, $s3, $s2          # $s4 = 0x80000000 (addu wraps without trap)

    # add (signed, no overflow and overflow cases)
    addiu $a0, $zero, 100
    addiu $a1, $zero, -42
    add   $s5, $a0, $a1          # $s5 = 58 (0x0000003a)
    addiu $s6, $zero, 0x1234     # sentinel value before overflow
    add   $s6, $s3, $s2          # INT32_MAX + 1 -> overflow! $s6 must stay 0x1234
    addiu $s7, $zero, 0x5678     # sentinel value before negative overflow
    add   $s7, $s4, $s4          # INT32_MIN + INT32_MIN -> overflow! $s7 must stay 0x5678

    # sll and sllv (verify operand order and 5-bit shift mask)
    ori   $t6, $zero, 0x000f     # value to shift = 0x0000000f
    sll   $t7, $t6, 4            # $t7 = 0x000000f0
    sll   $t8, $t6, 28           # $t8 = 0xf0000000
    addiu $a2, $zero, 36         # 36 & 0x1f == 4
    sllv  $t9, $t6, $a2          # $t9 = 0x0000000f << 4 = 0x000000f0
    addiu $a3, $zero, 31         # shift by 31
    sllv  $v0, $s2, $a3          # $v0 = 1 << 31 = 0x80000000
    sll   $zero, $t6, 4          # $zero must stay 0

    HIT_GOOD_TRAP
"""
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        src = wd / "arith.S"
        src.write_text(asm)
        assemble_and_link(src, wd, toolchain)
        out = run_temu("c\ninfo r\nq\n", wd, "arith").stdout
        assert "HIT GOOD TRAP" in out, f"Did not reach HIT GOOD TRAP:\n{out}"
        assert out.count("Integer overflow in add") == 2, f"Expected 2 add overflow notices:\n{out}"
        regs = parse_regs(out)

        expected = {
            "$zero": 0x00000000,
            "$t0": 0x1234ABCD,
            "$t1": 0x0000A0C0,
            "$t2": 0x0F0F0F0F,
            "$t3": 0x02040B0D,
            "$t4": 0x1F3FAFCF,
            "$t5": 0x1D3BA4C2,
            "$s0": 0xFFFFFFFF,
            "$s1": 0xFFFF8000,
            "$s2": 0x00000001,
            "$s3": 0x7FFFFFFF,
            "$s4": 0x80000000,
            "$s5": 58,
            "$s6": 0x00001234,
            "$s7": 0x00005678,
            "$t7": 0x000000F0,
            "$t8": 0xF0000000,
            "$t9": 0x000000F0,
            "$v0": 0x80000000,
        }
        for reg, val in expected.items():
            assert regs[reg] == val, f"{reg}: expected 0x{val:08x}, got 0x{regs[reg]:08x}"


def test_memory_negative_offsets_and_sign_ext(toolchain: tuple[str, str, str]) -> None:
    """Test lb, lw, sb, sw with positive & negative offsets and positive/negative byte sign-extension."""
    asm = r"""
#include "trap.h"
    .set noat
    .set noreorder
    .globl main
    .text
main:
    lui   $s0, 0x8001
    addiu $s1, $s0, 0x20         # $s1 = 0x80010020

    # sw with negative offset (-4 -> 0x8001001c)
    lui   $t0, 0x807f
    ori   $t0, $t0, 0xfe01       # $t0 = 0x807ffe01
    sw    $t0, -4($s1)           # [0x8001001c] = 0x01, [1d] = 0xfe, [1e] = 0x7f, [1f] = 0x80

    # lb sign-extension checks (positive and negative bytes)
    lb    $t1, -4($s1)           # 0x01 -> 0x00000001
    lb    $t2, -3($s1)           # 0xfe -> 0xfffffffe
    lb    $t3, -2($s1)           # 0x7f -> 0x0000007f
    lb    $t4, -1($s1)           # 0x80 -> 0xffffff80

    # sb overwrite single byte & lw full word back
    addiu $t5, $zero, 0xaa
    sb    $t5, -3($s1)           # [0x8001001d] = 0xaa -> word becomes 0x807faa01
    lw    $t6, -4($s1)           # $t6 = 0x807faa01

    # Load into $zero must not change $zero
    lw    $zero, -4($s1)
    lb    $zero, -1($s1)

    HIT_GOOD_TRAP
"""
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        src = wd / "mem_edge.S"
        src.write_text(asm)
        assemble_and_link(src, wd, toolchain)
        out = run_temu("c\ninfo r\nq\n", wd, "mem_edge").stdout
        assert "HIT GOOD TRAP" in out, f"Did not reach HIT GOOD TRAP:\n{out}"
        regs = parse_regs(out)
        expected = {
            "$zero": 0x00000000,
            "$t1": 0x00000001,
            "$t2": 0xFFFFFFFE,
            "$t3": 0x0000007F,
            "$t4": 0xFFFFFF80,
            "$t6": 0x807FAA01,
        }
        for reg, val in expected.items():
            assert regs[reg] == val, f"{reg}: expected 0x{val:08x}, got 0x{regs[reg]:08x}"


def test_branches_and_delay_slot(toolchain: tuple[str, str, str]) -> None:
    """Test beq, bne, bgez: taken/not-taken, negative loop offset, signed boundaries, and delay slot."""
    asm = r"""
#include "trap.h"
    .set noat
    .set noreorder
    .globl main
    .text
main:
    # 1. beq taken + non-nop delay slot must execute!
    addiu $t0, $zero, 5
    addiu $t1, $zero, 5
    addiu $s0, $zero, 0
    beq   $t0, $t1, beq_ok
    addiu $s0, $s0, 1            # delay slot -> $s0 = 1
    addiu $s0, $s0, 100          # skipped!
beq_ok:
    # 2. beq not taken
    addiu $t1, $zero, 6
    beq   $t0, $t1, fail
    addiu $s0, $s0, 2            # delay slot -> $s0 = 3

    # 3. bne taken + backward loop summing 5 + 4 + 3 + 2 + 1 = 15
    addiu $t2, $zero, 5
    addiu $s1, $zero, 0
loop_bne:
    addu  $s1, $s1, $t2
    addiu $t2, $t2, -1
    bne   $t2, $zero, loop_bne
    nop

    # 4. bgez signed boundary checks:
    #    a) 0 >= 0 -> taken
    addiu $s2, $zero, 0
    bgez  $zero, bgez_zero_ok
    addiu $s2, $s2, 1            # delay slot -> $s2 = 1
    addiu $s2, $s2, 100          # skipped!
bgez_zero_ok:
    #    b) 0x7fffffff >= 0 -> taken
    lui   $t3, 0x7fff
    ori   $t3, $t3, 0xffff
    bgez  $t3, bgez_pos_ok
    addiu $s2, $s2, 2            # delay slot -> $s2 = 3
    addiu $s2, $s2, 100          # skipped!
bgez_pos_ok:
    #    c) 0x80000000 < 0 -> NOT taken (signed check!)
    lui   $t4, 0x8000
    bgez  $t4, fail
    addiu $s2, $s2, 4            # delay slot -> $s2 = 7
    #    d) -1 < 0 -> NOT taken
    addiu $t5, $zero, -1
    bgez  $t5, fail
    addiu $s2, $s2, 8            # delay slot -> $s2 = 15

    # 5. bgez backward countdown loop (3, 2, 1, 0 -> runs 4 iterations, ends at $t6 = -1)
    addiu $t6, $zero, 3
    addiu $s3, $zero, 0
loop_bgez:
    addiu $s3, $s3, 1
    addiu $t6, $t6, -1
    bgez  $t6, loop_bgez
    nop

    addiu $v0, $zero, 1          # success flag
    HIT_GOOD_TRAP

fail:
    addiu $v0, $zero, 0xdead
    HIT_GOOD_TRAP
"""
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        src = wd / "branch.S"
        src.write_text(asm)
        assemble_and_link(src, wd, toolchain)

        # Also test single-stepping right across a taken branch + delay slot
        step_cmds = "\n".join(["si"] * 6 + ["info r", "c", "info r", "q", ""])
        out = run_temu(step_cmds, wd, "branch").stdout
        assert "HIT GOOD TRAP" in out, f"Did not reach HIT GOOD TRAP:\n{out}"

        # Check final registers (second info r block)
        parts = out.split("(temu) info r\n")
        assert len(parts) == 3, f"Expected 2 info r blocks, got {len(parts) - 1}"
        mid_regs = parse_regs(parts[1].split("(temu) ")[0])
        # After 5 instrs (3 setup + beq + delay slot addiu $s0,1) + 1st instr at beq_ok (addiu $t1,6):
        # $s0 must be 1 (delay slot executed, skipped +100), $t1 must be 6!
        assert mid_regs["$s0"] == 1, f"Single-step delay slot failed: $s0={mid_regs['$s0']}"
        assert mid_regs["$t1"] == 6, f"Single-step branch target failed: $t1={mid_regs['$t1']}"

        final_regs = parse_regs(parts[2].split("(temu) ")[0])
        expected = {
            "$s0": 3,
            "$s1": 15,
            "$s2": 15,
            "$s3": 4,
            "$t6": 0xFFFFFFFF,
            "$v0": 1,
        }
        for reg, val in expected.items():
            assert final_regs[reg] == val, f"{reg}: expected 0x{val:08x}, got 0x{final_regs[reg]:08x}"


def main() -> int:
    toolchain = find_toolchain()
    tests = [
        ("Built-in mem.S (lui/ori/nop/sb/lb/sw/lw)", test_builtin_mem_s),
        ("Arith/Logic/Shift (lui/ori/andi/and/or/xor/addiu/addu/add/sll/sllv)", test_arith_logic_shift_and_zero_guard),
        ("Memory edge cases (lb/lw/sb/sw, neg offsets, sign-ext)", test_memory_negative_offsets_and_sign_ext),
        ("Branches & delay slot (beq/bne/bgez, loops, si step)", test_branches_and_delay_slot),
    ]
    for name, fn in tests:
        fn(toolchain)
        print(f"[PASS] {name}")
    print("\nAll 17 MiniMIPS32_Lite instruction tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
