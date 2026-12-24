# Make fragment for projects that use flextrace:
#
#     include lib/flextrace/flextrace.mk
#
#     CFLAGS += $(FLEXTRACE_CFLAGS)
#     SRCS   += $(FLEXTRACE_SRCS)
#
# With FLEXTRACE_PACKETS := 1 before the include, the sources contain ftr_packet,
# which needs flexutils.

ifndef FLEXTRACE_MK
FLEXTRACE_MK := 1

FLEXTRACE_ROOT := $(patsubst %/,%,$(dir $(lastword $(MAKEFILE_LIST))))

FLEXTRACE_VERSION := $(shell awk '/define FLEXTRACE_VERSION_(MAJOR|MINOR|PATCH) / \
  { printf "%s%s", s, $$3 + 0; s = "." }' $(FLEXTRACE_ROOT)/include/ftr_version.h)

FLEXTRACE_CFLAGS := -I$(FLEXTRACE_ROOT)/include
FLEXTRACE_SRCS   := $(addprefix $(FLEXTRACE_ROOT)/src/,ftr.c ftr_queue.c ftr_task.c \
                    $(if $(filter 1,$(FLEXTRACE_PACKETS)),ftr_packet.c))

endif
