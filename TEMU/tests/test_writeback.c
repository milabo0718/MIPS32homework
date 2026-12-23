#include "temu.h"
#include "monitor.h"

void cpu_exec(uint32_t n);

int main(void) {
	const uint32_t words[] = {
		0x2408ffff,  /* addiu $t0, $zero, -1 */
		0x35080000,  /* ori   $t0, $t0, 0 (same value) */
		0x01080021,  /* addu  $zero, $t0, $t0 */
		0x01084826,  /* xor   $t1, $t0, $t0 (write zero) */
		0x4a000000,  /* temu_trap */
	};
	log_fp = tmpfile();
	assert(log_fp != NULL);
	cpu.pc = 0x80000000u;
	for(size_t i = 0; i < sizeof(words) / sizeof(words[0]); ++i) {
		mem_write(4 * i, 4, words[i]);
	}

	for(int i = 0; i < 2; ++i) {
		cpu_exec(1);
		assert(cpu.wb.valid && cpu.wb.index == R_T0 && cpu.wb.value == UINT32_MAX);
	}
	cpu_exec(1);
	assert(!cpu.wb.valid && cpu.gpr[R_ZERO]._32 == 0);
	cpu_exec(1);
	assert(cpu.wb.valid && cpu.wb.index == R_T1 && cpu.wb.value == 0);
	assert(cpu.pc == 0x80000010u);
	cpu_exec(1);
	assert(temu_state == END && !cpu.wb.valid);

	fclose(log_fp);
	puts("[PASS] Per-instruction register writeback");
	return 0;
}
