include mips_sc/src/Makefile.testcase

.PHONY: run clean clean-temu test

ifndef INCLUDE_DIR
INCLUDE_DIR := ./temu/include
endif
ifndef SRC_DIR
SRC_DIR := ./temu/src
endif
ifndef BUILD_DIR
BUILD_DIR := build/
endif
DEBUG := false

# Compilation flags
CC := gcc
CFLAGS := -I$(INCLUDE_DIR) -I$(INCLUDE_DIR)/cpu -I$(INCLUDE_DIR)/memory -I$(INCLUDE_DIR)/monitor -Wall -Werror
LDFLAGS := -lreadline

# Files to be compiled
SRCS := $(wildcard $(SRC_DIR)/*.c) $(wildcard $(SRC_DIR)/memory/*.c) $(wildcard $(SRC_DIR)/cpu/*.c) $(wildcard $(SRC_DIR)/monitor/*.c)
HEADERS := $(wildcard $(INCLUDE_DIR)/*.h $(INCLUDE_DIR)/*/*.h)

TEMU_TARGET := temu

ifeq ($(DEBUG), true)
CFLAGS += -g
endif

export	INCLUDE_DIR
export	SRC_DIR
export	BUILD_DIR

# ********************
# Rules of Compilation
# ********************

$(BUILD_DIR)$(TEMU_TARGET): $(SRCS) $(HEADERS)
	@mkdir -p $(BUILD_DIR)
	$(CC) $(CFLAGS) -o $@ $(SRCS) $(LDFLAGS)

run: $(BUILD_DIR)$(TEMU_TARGET)
	@./$(BUILD_DIR)$(TEMU_TARGET) $(USER_PROGRAM)

# Python starts independent builds without the parent make's jobserver descriptors.
test: export MAKEFLAGS :=
test:
	python3 tests/test_temu_debugger.py
	python3 tests/test_temu_isa.py
	python3 tests/test_temu_trace.py
	$(CC) $(CFLAGS) -o $(BUILD_DIR)test_writeback tests/test_writeback.c $(filter-out $(SRC_DIR)/main.c,$(SRCS)) $(LDFLAGS)
	$(BUILD_DIR)test_writeback

clean-temu:
	rm -f -r $(BUILD_DIR)

clean:
	rm -f -r $(BUILD_DIR)
	rm -f -r ./mips_sc/build
	rm -f log.txt trace.txt
	rm -f *.bin

