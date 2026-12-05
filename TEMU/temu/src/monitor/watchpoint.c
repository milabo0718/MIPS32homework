#include "watchpoint.h"
#include "expr.h"

#define NR_WP 32

static WP wp_pool[NR_WP];
static WP *head, *free_;

void init_wp_pool() {
	int i;
	for(i = 0; i < NR_WP; i ++) {
		wp_pool[i].NO = i;
		wp_pool[i].next = &wp_pool[i + 1];
		wp_pool[i].expr[0] = '\0';
		wp_pool[i].val = 0;
	}
	wp_pool[NR_WP - 1].next = NULL;

	head = NULL;
	free_ = wp_pool;
}

WP* new_wp(void) {
	if(free_ == NULL) {
		printf("No free watchpoint available (max %d).\n", NR_WP);
		return NULL;
	}

	WP *wp = free_;
	free_ = free_->next;
	wp->next = NULL;

	/* Insert into active list ordered by NO */
	if(head == NULL || wp->NO < head->NO) {
		wp->next = head;
		head = wp;
	}
	else {
		WP *cur = head;
		while(cur->next != NULL && cur->next->NO < wp->NO) {
			cur = cur->next;
		}
		wp->next = cur->next;
		cur->next = wp;
	}

	return wp;
}

void free_wp(WP *wp) {
	if(wp == NULL) {
		return;
	}

	/* Remove wp from active list */
	if(head == wp) {
		head = head->next;
	}
	else {
		WP *cur = head;
		while(cur != NULL && cur->next != wp) {
			cur = cur->next;
		}
		if(cur == NULL) {
			return;
		}
		cur->next = wp->next;
	}

	wp->expr[0] = '\0';
	wp->val = 0;

	/* Return wp to free list ordered by NO */
	if(free_ == NULL || wp->NO < free_->NO) {
		wp->next = free_;
		free_ = wp;
	}
	else {
		WP *cur = free_;
		while(cur->next != NULL && cur->next->NO < wp->NO) {
			cur = cur->next;
		}
		wp->next = cur->next;
		cur->next = wp;
	}
}

WP* create_wp(const char *expr_str) {
	if(expr_str == NULL || expr_str[0] == '\0') {
		printf("Empty watchpoint expression.\n");
		return NULL;
	}

	if(strlen(expr_str) >= WP_EXPR_MAX_LEN) {
		printf("Watchpoint expression too long (max %d chars).\n", WP_EXPR_MAX_LEN - 1);
		return NULL;
	}

	char buf[WP_EXPR_MAX_LEN];
	strcpy(buf, expr_str);

	bool success = true;
	uint32_t val = expr(buf, &success);
	if(!success) {
		printf("Invalid watchpoint expression: '%s'\n", expr_str);
		return NULL;
	}

	WP *wp = new_wp();
	if(wp == NULL) {
		return NULL;
	}

	strcpy(wp->expr, expr_str);
	wp->val = val;
	printf("Watchpoint %d: %s (initial value = 0x%08x / %u)\n", wp->NO, wp->expr, wp->val, wp->val);
	return wp;
}

bool delete_wp(int no) {
	WP *cur = head;
	while(cur != NULL) {
		if(cur->NO == no) {
			free_wp(cur);
			printf("Watchpoint %d deleted.\n", no);
			return true;
		}
		cur = cur->next;
	}

	printf("Watchpoint %d not found.\n", no);
	return false;
}

void print_wp(void) {
	if(head == NULL) {
		printf("No watchpoints.\n");
		return;
	}

	printf("NO\tExpression\t\tValue\n");
	WP *cur = head;
	while(cur != NULL) {
		printf("%d\t%-20s\t0x%08x (%u)\n", cur->NO, cur->expr, cur->val, cur->val);
		cur = cur->next;
	}
}

bool check_wp(void) {
	bool triggered = false;
	WP *cur = head;
	while(cur != NULL) {
		bool success = true;
		uint32_t new_val = expr(cur->expr, &success);
		if(!success) {
			printf("Failed to evaluate watchpoint %d: %s\n", cur->NO, cur->expr);
		}
		else if(new_val != cur->val) {
			printf("Watchpoint %d triggered: %s\n", cur->NO, cur->expr);
			printf("  Old value = 0x%08x (%u)\n", cur->val, cur->val);
			printf("  New value = 0x%08x (%u)\n", new_val, new_val);
			cur->val = new_val;
			triggered = true;
		}
		cur = cur->next;
	}
	return triggered;
}
