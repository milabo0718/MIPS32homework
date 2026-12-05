#ifndef __WATCHPOINT_H__
#define __WATCHPOINT_H__

#include "common.h"

#define WP_EXPR_MAX_LEN 128

typedef struct watchpoint {
	int NO;
	struct watchpoint *next;
	char expr[WP_EXPR_MAX_LEN];
	uint32_t val;
} WP;

WP* new_wp(void);
void free_wp(WP *wp);
WP* create_wp(const char *expr_str);
bool delete_wp(int no);
void print_wp(void);
bool check_wp(void);

#endif
