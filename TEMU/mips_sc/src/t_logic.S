#include "trap.h"
    # Expected: t0=f0f0abcd, t1=000080cd, t2=00008ff0,
    #           t3=f0f0affd, t4=f0f0243d, t5=000080c0.
    .set noat
    .globl main
    .text
main:
    lui  $t0, 0xf0f0
    ori  $t0, $t0, 0xabcd
    andi $t1, $t0, 0x80ff
    ori  $t2, $zero, 0x8ff0
    or   $t3, $t0, $t2
    xor  $t4, $t0, $t2
    and  $t5, $t1, $t2
    HIT_GOOD_TRAP
