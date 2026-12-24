BUILD = build

ARM_CC     = arm-none-eabi-gcc
ARM_SIZE   = arm-none-eabi-size
HOST_CC   ?= gcc
HOST_CXX  ?= g++
PYTHON    ?= python3

include flextrace.mk
LIB_SRCS = $(patsubst ./%,%,$(FLEXTRACE_SRCS))
LIB_HDRS = $(wildcard include/*.h)

STD  = -std=c11
WARN = -Wall -Wextra -Wshadow -Wconversion -Wsign-conversion -Wdouble-promotion -Werror
LINT = $(STD) $(WARN) -Wpedantic -fsyntax-only -Iinclude

all: check

check: host-test tool-test single-check cross examples lint

HOST_BUILD  = $(BUILD)/host-$(HOST_CC)
HOST_CFLAGS = $(STD) $(WARN) -O2 -g -Iinclude -Isrc \
              -fsanitize=address,undefined -fno-sanitize-recover=undefined
TEST_SRCS   = $(wildcard test/host/*.c)
TEST_HDRS   = $(wildcard test/host/*.h src/*.h) $(LIB_HDRS)

$(HOST_BUILD)/span.o: test/host/span.cpp $(LIB_HDRS)
	@mkdir -p $(@D)
	$(HOST_CXX) -std=c++11 $(WARN) -O2 -g -Iinclude -fno-exceptions -c $< -o $@

$(HOST_BUILD)/test_runner: $(TEST_SRCS) $(LIB_SRCS) $(TEST_HDRS) $(HOST_BUILD)/span.o
	@mkdir -p $(@D)
	$(HOST_CC) $(HOST_CFLAGS) -Itest/host -include test/host/test_trap.h \
		$(TEST_SRCS) $(LIB_SRCS) $(HOST_BUILD)/span.o -o $@

$(HOST_BUILD)/stream: test/tools/stream.c $(LIB_SRCS) $(TEST_HDRS)
	@mkdir -p $(@D)
	$(HOST_CC) $(HOST_CFLAGS) test/tools/stream.c $(LIB_SRCS) -o $@

$(HOST_BUILD)/test_keep: test/keep/main.c $(LIB_SRCS) $(TEST_HDRS)
	@mkdir -p $(@D)
	$(HOST_CC) $(HOST_CFLAGS) -DFTR_KEEP_LATEST -DFTR_NOINIT_SECTION='".noinit"' -Itest/host \
		-include test/host/test_trap.h test/keep/main.c $(LIB_SRCS) -o $@

host-test: $(HOST_BUILD)/test_runner $(HOST_BUILD)/test_keep
	./$(HOST_BUILD)/test_runner
	./$(HOST_BUILD)/test_keep

tool-test: $(HOST_BUILD)/stream
	FTR_STREAM=$(abspath $<) $(PYTHON) -B -m unittest discover -s test/tools

# a copy of ftr.h must build alone and leave no flextrace symbols
SINGLE = $(BUILD)/single

single-check:
	@mkdir -p $(SINGLE)
	cp include/ftr.h $(SINGLE)/
	$(HOST_CC) $(STD) $(WARN) -DFTR_DISABLE -I$(SINGLE) test/single/main.c -o $(SINGLE)/c
	$(HOST_CXX) -std=c++11 $(WARN) -DFTR_DISABLE -I$(SINGLE) -x c++ test/single/main.c -o $(SINGLE)/cxx
	./$(SINGLE)/c
	./$(SINGLE)/cxx
	! nm $(SINGLE)/c $(SINGLE)/cxx | grep ftr_

CPUS       = m0 m0plus m3 m4 m7 m33 m55 m3_limit m7_limit
CPU_m0     = -mcpu=cortex-m0 -mfloat-abi=soft
CPU_m0plus = -mcpu=cortex-m0plus -mfloat-abi=soft
CPU_m3     = -mcpu=cortex-m3 -mfloat-abi=soft
CPU_m4     = -mcpu=cortex-m4 -mfloat-abi=hard -mfpu=fpv4-sp-d16
CPU_m7     = -mcpu=cortex-m7 -mfloat-abi=hard -mfpu=fpv5-d16
CPU_m33    = -mcpu=cortex-m33 -mfloat-abi=hard -mfpu=fpv5-sp-d16
CPU_m55    = -mcpu=cortex-m55 -mfloat-abi=hard
CPU_m3_limit = $(CPU_m3) -DFTR_BASEPRI=0x50
CPU_m7_limit = $(CPU_m7) -DFTR_BASEPRI=0x50
CROSS_OBJS = $(foreach c,$(CPUS),$(LIB_SRCS:%.c=$(BUILD)/cross/$(c)/%.o))

define CROSS_RULE
$(BUILD)/cross/$(1)/%.o: %.c $(LIB_HDRS) $(wildcard src/*.h)
	@mkdir -p $$(@D)
	$(ARM_CC) $(CPU_$(1)) -mthumb $(STD) $(WARN) -O2 -g -Iinclude \
		-ffunction-sections -fdata-sections -c $$< -o $$@
endef
$(foreach c,$(CPUS),$(eval $(call CROSS_RULE,$(c))))

cross: $(CROSS_OBJS)

examples:
	$(MAKE) -C examples/bluepill
ifdef FREERTOS
	$(MAKE) -C examples/freertos FREERTOS=$(abspath $(FREERTOS))
endif

size: $(CROSS_OBJS)
	$(ARM_SIZE) $^

lint:
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) $(LIB_SRCS)
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) -DFTR_DISABLE $(LIB_SRCS)
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) -DFTR_CUSTOM_TIME $(LIB_SRCS)
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) -DFTR_SYSTICK_TIME $(LIB_SRCS)
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) -DFTR_KEEP_LATEST $(LIB_SRCS)
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) -DFTR_BASEPRI=0x50 -DFTR_SYSTICK_TIME $(LIB_SRCS)
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) -DFTR_NOINIT_SECTION='".noinit"' $(LIB_SRCS)
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) -DFTR_SECTION='".trace"' $(LIB_SRCS)
	$(ARM_CC) $(CPU_m3) -mthumb $(LINT) -DFTR_DISABLE_ASSERT $(LIB_SRCS)
	@for h in $(LIB_HDRS); do \
		echo "  header $$h"; \
		printf '#include "%s"\ntypedef int lint_tu;\n' $$h | \
			$(HOST_CC) $(LINT) -DconfigUSE_TRACE_FACILITY=1 -I. -x c - || exit 1; \
		printf '#include "%s"\n' $$h | \
			$(HOST_CXX) -std=c++11 $(WARN) -Wpedantic -fsyntax-only -DconfigUSE_TRACE_FACILITY=1 -I. -x c++ - || exit 1; \
	done

docs-check:
	@mkdir -p $(BUILD)/doxygen
	FLEXTRACE_VERSION=$(FLEXTRACE_VERSION) doxygen docs/Doxyfile
	@echo "API docs: build/doxygen/html/index.html"

cmake-check:
	cmake -S test/cmake -B $(BUILD)/cmake
	cmake --build $(BUILD)/cmake
	./$(BUILD)/cmake/app

include mk/packet.mk
include mk/zephyr.mk

help:
	@echo "make [check]      host-test, tool-test, single-check, cross, examples, lint"
	@echo "make host-test    C tests with ASan and UBSan (HOST_CC=clang to use clang)"
	@echo "make tool-test    tests of the flextrace command"
	@echo "make single-check ftr.h without the library, as C and C++"
	@echo "make cross        -Werror builds for Cortex-M0, M0+, M3, M4, M7, M33 and M55"
	@echo "make examples     the programs in examples/ (FREERTOS=<path> for examples/freertos)"
	@echo "make size         flash and RAM per core"
	@echo "make lint         -Wpedantic, the build options, and the headers as C and C++"
	@echo "make docs-check   Doxygen over the public headers, warnings as errors"
	@echo "make cmake-check  a CMake project that links the library"
	@echo "make packet-check FLEXLIB=<path>   ftr_packet with flexutils, on the host and for Arm"
	@echo "make zephyr-check examples/zephyr, and test/zephyr on QEMU (Cortex-M3 and M33)"
	@echo "make clean"

clean:
	rm -rf $(BUILD)

.PHONY: all check host-test tool-test single-check cross examples size lint docs-check cmake-check help clean
