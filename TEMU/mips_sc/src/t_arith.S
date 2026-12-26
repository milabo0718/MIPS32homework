#include "trap.h"
    # Expected: zero=0, t0=ffffffff, t1=2, t2=1, t3=7fffffff.
    # Signed add overflows, so t3 is unchanged and no trace entry is emitted.
    .set noat
    .globl main
    .text
main:
    addiu $t0, $zero, -1
    addiu $zero, $zero, 9
    addiu $t1, $zero, 2
    addu  $t2, $t0, $t1
    lui   $t3, 0x7fff
    ori   $t3, $t3, 0xffff
    add   $t3, $t2, $t3
    HIT_GOOD_TRAP
