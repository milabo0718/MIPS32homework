#include "temu.h"
#include "monitor.h"
#include <stdlib.h>

#define ENTRY_START 0x80000000

char *exec_file;

void init_regex();
void init_wp_pool();
void init_ddr3();
void reset_branch_state();

FILE *log_fp = NULL;
static FILE *trace_fp;

static void init_log() {
	log_fp = fopen("log.txt", "w");
	Assert(log_fp, "Can not open 'log.txt'");

	trace_fp = fopen("trace.txt", "w");
	if(!trace_fp) {
		perror("Cannot open trace.txt");
		exit(EXIT_FAILURE);
	}
}

void trace_writeback(uint32_t pc) {
	if(!trace_fp || !cpu.wb.valid || cpu.wb.index == R_ZERO) {
		return;
	}

	/* Make the completed instruction visible even when a watchpoint stops execution. */
	if(fprintf(trace_fp, "%08x %02x %08x\n", pc, (unsigned)cpu.wb.index, cpu.wb.value) < 0
			|| fflush(trace_fp) != 0) {
		perror("Cannot write trace.txt");
		exit(EXIT_FAILURE);
	}
}

void close_monitor(void) {
	fclose(log_fp);
	if(fclose(trace_fp) != 0) {
		perror("Cannot close trace.txt");
		exit(EXIT_FAILURE);
	}
}

static void welcome() {
	printf("Welcome to TEMU!\nThe executable is %s.\nFor help, type \"help\"\n",
			exec_file);
}

void init_monitor(int argc, char *argv[]) {
	/* Perform some global initialization */

	/* Open the log file. */
	exec_file = argv[1];
	init_log();

	/* Compile the regular expressions. */
	init_regex();

	/* Initialize the watchpoint pool. */
	init_wp_pool();

	/* Display welcome message. */
	welcome();
}

static void load_entry() {
	int ret;

	FILE *fp = fopen("inst.bin", "rb");
	Assert(fp, "Can not open 'inst.bin'");
	fseek(fp, 0, SEEK_END);
	size_t file_size = ftell(fp);
	fseek(fp, 0, SEEK_SET);
	if(file_size > 0) {
		ret = fread((void *)(hw_mem + (ENTRY_START & 0x7FFFFFFF)), file_size, 1, fp);  // load .text segment to memory address 0x00000000
		assert(ret == 1);
	}
	fclose(fp);

	fp = fopen("data.bin", "rb");
	Assert(fp, "Can not open 'data.bin'");
	fseek(fp, 0, SEEK_END);
	file_size = ftell(fp);
	fseek(fp, 0, SEEK_SET);
	if(file_size > 0) {
		ret = fread((void *)(hw_mem + ((ENTRY_START + 0x10000) & 0x7FFFFFFF)), file_size, 1, fp);  // load .data segment to memory address 0x00010000
		assert(ret == 1);
	}

	fclose(fp);
}

void restart() {
	/* Perform some initialization to restart a program */

	/* Read the entry code into memory. */
	load_entry();

	/* Clear registers and branch state, then set initial PC. */
	memset(cpu.gpr, 0, sizeof(cpu.gpr));
	cpu.hi = 0;
	cpu.lo = 0;
	reset_branch_state();
	cpu.pc = ENTRY_START;

	/* Initialize DRAM. */
	init_ddr3();
}
