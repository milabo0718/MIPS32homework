#ifndef __MONITOR_H__
#define __MONITOR_H__

#include <stdint.h>

enum { STOP, RUNNING, END };
extern int temu_state;

void init_monitor(int argc, char *argv[]);
void trace_writeback(uint32_t pc);
void close_monitor(void);

#endif
