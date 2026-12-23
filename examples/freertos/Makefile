# flextrace example with FreeRTOS for the STM32F103C8 Blue Pill
#
#     make FREERTOS=<path>    build freertos.elf with this copy of FreeRTOS-Kernel
#     make flash              program the board through an ST-Link
#     make trace              record two seconds and open them in Perfetto

FREERTOS ?= FreeRTOS-Kernel
ifeq ($(wildcard $(FREERTOS)/tasks.c),)
$(error $(FREERTOS) does not contain the FreeRTOS kernel. Pass its folder as FREERTOS=<path>)
endif

FTR = ../..
include $(FTR)/flextrace.mk

BOARD  = ../bluepill
PORT   = $(FREERTOS)/portable/GCC/ARM_CM3
KERNEL = $(addprefix $(FREERTOS)/,tasks.c queue.c list.c portable/MemMang/heap_1.c) $(PORT)/port.c

CFLAGS = -mcpu=cortex-m3 -mthumb -std=c11 -O2 -g -Wall -Wextra -Werror \
         -ffunction-sections -fdata-sections -ffreestanding \
         -I. -I$(FREERTOS)/include -I$(PORT) $(FLEXTRACE_CFLAGS)
LDFLAGS = -T $(BOARD)/linker.ld -nostartfiles --specs=nano.specs -Wl,--gc-sections
SRCS = main.c $(BOARD)/startup.c $(KERNEL) $(FLEXTRACE_SRCS)

freertos.elf: $(SRCS) FreeRTOSConfig.h $(BOARD)/linker.ld $(wildcard $(FTR)/include/*.h $(FTR)/src/*.h)
	arm-none-eabi-gcc $(CFLAGS) $(SRCS) $(LDFLAGS) -o $@
	arm-none-eabi-size $@

flash: freertos.elf
	openocd -f interface/stlink.cfg -f target/stm32f1x.cfg \
		-c "program $< verify reset exit"

trace: freertos.elf
	python3 $(FTR)/tools/flextrace record $< -t 2 --open

.PHONY: flash trace
