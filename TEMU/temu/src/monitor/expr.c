#include "temu.h"

/* We use the POSIX regex functions to process regular expressions.
 * Type 'man regex' for more information about POSIX regex functions.
 */
#include <errno.h>
#include <stdlib.h>
#include <sys/types.h>
#include <regex.h>

enum {
	NOTYPE = 256,
	EQ,
	NEQ,
	AND,
	OR,
	DEC_NUM,
	HEX_NUM,
	REG,
	DEREF,
	NEG
};

static struct rule {
	char *regex;
	int token_type;
} rules[] = {
	{"[ \t]+", NOTYPE},				// spaces and tabs
	{"0[xX][0-9a-fA-F]+", HEX_NUM},	// hexadecimal number
	{"[0-9]+", DEC_NUM},			// decimal number
	{"\\$[a-zA-Z0-9]+", REG},		// register name
	{"==", EQ},						// equal
	{"!=", NEQ},					// not equal
	{"&&", AND},					// logical and
	{"\\|\\|", OR},					// logical or
	{"!", '!'},						// logical not
	{"\\+", '+'},					// plus
	{"-", '-'},						// minus or unary negate
	{"\\*", '*'},					// multiply or dereference
	{"/", '/'},						// divide
	{"\\(", '('},					// left parenthesis
	{"\\)", ')'}					// right parenthesis
};

#define NR_REGEX (sizeof(rules) / sizeof(rules[0]))

static regex_t re[NR_REGEX];

/* Rules are used for many times.
 * Therefore we compile them only once before any usage.
 */
void init_regex() {
	int i;
	char error_msg[128];
	int ret;

	for(i = 0; i < NR_REGEX; i ++) {
		ret = regcomp(&re[i], rules[i].regex, REG_EXTENDED);
		if(ret != 0) {
			regerror(ret, &re[i], error_msg, 128);
			Assert(ret == 0, "regex compilation failed: %s\n%s", error_msg, rules[i].regex);
		}
	}
}

#define MAX_TOKENS 128

typedef struct token {
	int type;
	char str[32];
} Token;

Token tokens[MAX_TOKENS];
int nr_token;

static bool make_token(char *e) {
	int position = 0;
	int i;
	regmatch_t pmatch;

	nr_token = 0;

	while(e[position] != '\0') {
		/* Try all rules one by one. */
		for(i = 0; i < NR_REGEX; i ++) {
			if(regexec(&re[i], e + position, 1, &pmatch, 0) == 0 && pmatch.rm_so == 0) {
				char *substr_start = e + position;
				int substr_len = pmatch.rm_eo;

				position += substr_len;

				if(rules[i].token_type == NOTYPE) {
					break;
				}

				if(nr_token >= MAX_TOKENS) {
					printf("Expression has too many tokens (max %d)\n", MAX_TOKENS);
					return false;
				}

				if(substr_len >= (int)sizeof(tokens[nr_token].str)) {
					printf("Token too long: %.*s\n", substr_len, substr_start);
					return false;
				}

				tokens[nr_token].type = rules[i].token_type;
				memcpy(tokens[nr_token].str, substr_start, substr_len);
				tokens[nr_token].str[substr_len] = '\0';
				nr_token ++;

				break;
			}
		}

		if(i == NR_REGEX) {
			printf("no match at position %d\n%s\n%*.s^\n", position, e, position, "");
			return false;
		}
	}

	return nr_token > 0;
}

static bool is_operand_end(int type) {
	return type == DEC_NUM || type == HEX_NUM || type == REG || type == ')';
}

static int op_precedence(int type) {
	switch(type) {
		case OR:    return 1;
		case AND:   return 2;
		case EQ:
		case NEQ:   return 3;
		case '+':
		case '-':   return 4;
		case '*':
		case '/':   return 5;
		case NEG:
		case '!':
		case DEREF: return 6;
		default:    return 0;
	}
}

static bool check_parentheses(int p, int q, bool *success) {
	int depth = 0;
	bool wrapped = (tokens[p].type == '(' && tokens[q].type == ')');
	int i;

	for(i = p; i <= q; i ++) {
		if(tokens[i].type == '(') {
			depth ++;
		}
		else if(tokens[i].type == ')') {
			depth --;
			if(depth < 0) {
				*success = false;
				return false;
			}
		}

		if(depth == 0 && i < q) {
			wrapped = false;
		}
	}

	if(depth != 0) {
		*success = false;
		return false;
	}

	return wrapped;
}

static uint32_t eval_reg(const char *name, bool *success) {
	int i;

	if(strcmp(name, "$pc") == 0) {
		return cpu.pc;
	}

	for(i = 0; i < 32; i ++) {
		if(strcmp(name, regfile[i]) == 0) {
			return reg_w(i);
		}
	}

	/* Also support numeric register names $0 ~ $31 */
	if(name[0] == '$' && name[1] >= '0' && name[1] <= '9') {
		char *endptr = NULL;
		errno = 0;
		long idx = strtol(name + 1, &endptr, 10);
		if(errno == 0 && *endptr == '\0' && idx >= 0 && idx < 32) {
			return reg_w((int)idx);
		}
	}

	printf("Unknown register '%s'\n", name);
	*success = false;
	return 0;
}

static uint32_t eval(int p, int q, bool *success) {
	if(!*success) {
		return 0;
	}

	if(p > q) {
		*success = false;
		return 0;
	}

	if(p == q) {
		char *endptr = NULL;
		unsigned long long val;

		switch(tokens[p].type) {
			case DEC_NUM:
				errno = 0;
				val = strtoull(tokens[p].str, &endptr, 10);
				if(errno != 0 || *endptr != '\0' || val > UINT32_MAX) {
					printf("Invalid decimal number '%s'\n", tokens[p].str);
					*success = false;
					return 0;
				}
				return (uint32_t)val;
			case HEX_NUM:
				errno = 0;
				val = strtoull(tokens[p].str, &endptr, 16);
				if(errno != 0 || *endptr != '\0' || val > UINT32_MAX) {
					printf("Invalid hexadecimal number '%s'\n", tokens[p].str);
					*success = false;
					return 0;
				}
				return (uint32_t)val;
			case REG:
				return eval_reg(tokens[p].str, success);
			default:
				*success = false;
				return 0;
		}
	}

	if(check_parentheses(p, q, success)) {
		return eval(p + 1, q - 1, success);
	}
	if(!*success) {
		return 0;
	}

	/* Find dominant operator outside all parentheses */
	int op = -1;
	int min_prec = 100;
	int depth = 0;
	int i;

	for(i = p; i <= q; i ++) {
		if(tokens[i].type == '(') {
			depth ++;
			continue;
		}
		if(tokens[i].type == ')') {
			depth --;
			continue;
		}
		if(depth != 0) {
			continue;
		}

		int prec = op_precedence(tokens[i].type);
		if(prec == 0) {
			continue;
		}

		if(prec == 6) {
			/* Unary operators are right-associative: pick the leftmost */
			if(prec < min_prec) {
				min_prec = prec;
				op = i;
			}
		}
		else {
			/* Binary operators are left-associative: pick the rightmost */
			if(prec <= min_prec) {
				min_prec = prec;
				op = i;
			}
		}
	}

	if(op == -1) {
		*success = false;
		return 0;
	}

	if(min_prec == 6) {
		if(op != p) {
			*success = false;
			return 0;
		}
		uint32_t val = eval(p + 1, q, success);
		if(!*success) {
			return 0;
		}
		switch(tokens[op].type) {
			case NEG:
				return (uint32_t)(0u - val);
			case '!':
				return !val;
			case DEREF: {
				uint32_t paddr = val & 0x7fffffff;
				if(paddr > HW_MEM_SIZE - 4) {
					printf("Dereference address out of range: 0x%08x (physical 0x%08x)\n", val, paddr);
					*success = false;
					return 0;
				}
				return mem_read(paddr, 4);
			}
			default:
				*success = false;
				return 0;
		}
	}

	uint32_t val1 = eval(p, op - 1, success);
	if(!*success) {
		return 0;
	}
	uint32_t val2 = eval(op + 1, q, success);
	if(!*success) {
		return 0;
	}

	switch(tokens[op].type) {
		case '+': return val1 + val2;
		case '-': return val1 - val2;
		case '*': return val1 * val2;
		case '/':
			if(val2 == 0) {
				printf("Division by zero\n");
				*success = false;
				return 0;
			}
			return val1 / val2;
		case EQ:  return val1 == val2;
		case NEQ: return val1 != val2;
		case AND: return val1 && val2;
		case OR:  return val1 || val2;
		default:
			*success = false;
			return 0;
	}
}

uint32_t expr(char *e, bool *success) {
	if(e == NULL || !make_token(e)) {
		*success = false;
		return 0;
	}

	int i;
	for(i = 0; i < nr_token; i ++) {
		if(tokens[i].type == '*' && (i == 0 || !is_operand_end(tokens[i - 1].type))) {
			tokens[i].type = DEREF;
		}
		else if(tokens[i].type == '-' && (i == 0 || !is_operand_end(tokens[i - 1].type))) {
			tokens[i].type = NEG;
		}
	}

	*success = true;
	return eval(0, nr_token - 1, success);
}
