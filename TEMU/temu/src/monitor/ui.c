#include "monitor.h"
#include "expr.h"
#include "watchpoint.h"
#include "temu.h"

#include <errno.h>
#include <limits.h>
#include <stdlib.h>
#include <readline/readline.h>
#include <readline/history.h>

void cpu_exec(uint32_t);

void display_reg();

static char *skip_spaces(char *s) {
	if(s == NULL) {
		return NULL;
	}
	while(*s == ' ' || *s == '\t') {
		s ++;
	}
	return s;
}

/* We use the `readline' library to provide more flexibility to read from stdin. */
char* rl_gets() {
	static char *line_read = NULL;

	if (line_read) {
		free(line_read);
		line_read = NULL;
	}

	line_read = readline("(temu) ");

	if (line_read && *line_read) {
		add_history(line_read);
	}

	return line_read;
}

static int cmd_c(char *args) {
	cpu_exec(-1);
	return 0;
}

static int cmd_q(char *args) {
	return -1;
}

static int cmd_si(char *args) {
	char *p = skip_spaces(args);
	if(p == NULL || *p == '\0') {
		cpu_exec(1);
		return 0;
	}

	errno = 0;
	char *endptr = NULL;
	long long n = strtoll(p, &endptr, 10);
	if(endptr == p || errno != 0 || n <= 0 || n > UINT32_MAX) {
		printf("Invalid argument for 'si': '%s'. Usage: si [N] (N > 0)\n", p);
		return 0;
	}
	endptr = skip_spaces(endptr);
	if(*endptr != '\0') {
		printf("Invalid argument for 'si': '%s'. Usage: si [N] (N > 0)\n", p);
		return 0;
	}

	cpu_exec((uint32_t)n);
	return 0;
}

static int cmd_info(char *args) {
	char *p = skip_spaces(args);
	if(p == NULL || *p == '\0') {
		printf("Missing subcommand. Usage: info r | info w\n");
		return 0;
	}

	char *end = p;
	while(*end != '\0' && *end != ' ' && *end != '\t') {
		end ++;
	}
	char *trailing = skip_spaces(end);
	if(*trailing != '\0') {
		printf("Too many arguments for 'info'. Usage: info r | info w\n");
		return 0;
	}

	size_t len = (size_t)(end - p);
	if(len == 1 && *p == 'r') {
		display_reg();
	}
	else if(len == 1 && *p == 'w') {
		print_wp();
	}
	else {
		printf("Unknown info subcommand '%.*s'. Usage: info r | info w\n", (int)len, p);
	}
	return 0;
}

static int cmd_x(char *args) {
	char *p = skip_spaces(args);
	if(p == NULL || *p == '\0') {
		printf("Usage: x N EXPR\n");
		return 0;
	}

	errno = 0;
	char *endptr = NULL;
	long long n = strtoll(p, &endptr, 10);
	if(endptr == p || errno != 0 || n <= 0 || (*endptr != ' ' && *endptr != '\t')) {
		printf("Invalid count for 'x'. Usage: x N EXPR (N > 0)\n");
		return 0;
	}

	char *expr_str = skip_spaces(endptr);
	if(*expr_str == '\0') {
		printf("Missing address expression. Usage: x N EXPR\n");
		return 0;
	}

	bool success = true;
	uint32_t vaddr = expr(expr_str, &success);
	if(!success) {
		printf("Invalid address expression: '%s'.\n", expr_str);
		return 0;
	}

	uint32_t paddr = vaddr & 0x7fffffff;
	if(n > HW_MEM_SIZE / 4 || (uint64_t)paddr + (uint64_t)n * 4 > HW_MEM_SIZE) {
		printf("Memory address out of range: 0x%08x (physical 0x%08x, count %lld)\n", vaddr, paddr, n);
		return 0;
	}

	long long i;
	for(i = 0; i < n; i ++) {
		uint32_t data = mem_read(paddr + (uint32_t)i * 4, 4);
		printf("0x%08x:  0x%08x\n", vaddr + (uint32_t)i * 4, data);
	}
	return 0;
}

static int cmd_p(char *args) {
	char *p = skip_spaces(args);
	if(p == NULL || *p == '\0') {
		printf("Usage: p EXPR\n");
		return 0;
	}

	bool success = true;
	uint32_t val = expr(p, &success);
	if(!success) {
		printf("Invalid expression: '%s'\n", p);
		return 0;
	}

	printf("0x%08x (%u)\n", val, val);
	return 0;
}

static int cmd_w(char *args) {
	char *p = skip_spaces(args);
	if(p == NULL || *p == '\0') {
		printf("Usage: w EXPR\n");
		return 0;
	}

	create_wp(p);
	return 0;
}

static int cmd_d(char *args) {
	char *p = skip_spaces(args);
	if(p == NULL || *p == '\0') {
		printf("Usage: d N\n");
		return 0;
	}

	errno = 0;
	char *endptr = NULL;
	long no = strtol(p, &endptr, 10);
	if(endptr == p || errno != 0 || no < 0 || no > INT_MAX) {
		printf("Invalid watchpoint number: '%s'. Usage: d N\n", p);
		return 0;
	}
	endptr = skip_spaces(endptr);
	if(*endptr != '\0') {
		printf("Invalid watchpoint number: '%s'. Usage: d N\n", p);
		return 0;
	}

	delete_wp((int)no);
	return 0;
}

static int cmd_help(char *args);

static struct {
	char *name;
	char *description;
	int (*handler) (char *);
} cmd_table [] = {
	{ "help", "Display informations about all supported commands", cmd_help },
	{ "c", "Continue the execution of the program", cmd_c },
	{ "q", "Exit TEMU", cmd_q },
	{ "si", "Step through N instructions (default 1)", cmd_si },
	{ "info", "Print register state (info r) or watchpoint info (info w)", cmd_info },
	{ "p", "Evaluate an expression", cmd_p },
	{ "x", "Examine N 4-byte words of memory starting at EXPR", cmd_x },
	{ "w", "Set a watchpoint on EXPR", cmd_w },
	{ "d", "Delete watchpoint N", cmd_d }
};

#define NR_CMD (sizeof(cmd_table) / sizeof(cmd_table[0]))

static int cmd_help(char *args) {
	/* extract the first argument */
	char *arg = strtok(NULL, " ");
	int i;

	if(arg == NULL) {
		/* no argument given */
		for(i = 0; i < NR_CMD; i ++) {
			printf("%s - %s\n", cmd_table[i].name, cmd_table[i].description);
		}
	}
	else {
		for(i = 0; i < NR_CMD; i ++) {
			if(strcmp(arg, cmd_table[i].name) == 0) {
				printf("%s - %s\n", cmd_table[i].name, cmd_table[i].description);
				return 0;
			}
		}
		printf("Unknown command '%s'\n", arg);
	}
	return 0;
}

void ui_mainloop() {
	while(1) {
		char *str = rl_gets();
		if(str == NULL) { return; }
		char *str_end = str + strlen(str);

		/* extract the first token as the command */
		char *cmd = strtok(str, " ");
		if(cmd == NULL) { continue; }

		/* treat the remaining string as the arguments,
		 * which may need further parsing
		 */
		char *args = cmd + strlen(cmd) + 1;
		if(args >= str_end) {
			args = NULL;
		}

		int i;
		for(i = 0; i < NR_CMD; i ++) {
			if(strcmp(cmd, cmd_table[i].name) == 0) {
				if(cmd_table[i].handler(args) < 0) { return; }
				break;
			}
		}

		if(i == NR_CMD) { printf("Unknown command '%s'\n", cmd); }
	}
}
