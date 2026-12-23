# flextrace on an STM32F103C8 Blue Pill, without a HAL.
#
#     make          build bluepill.elf
#     make flash    program the board through an ST-Link
#     make trace    record two seconds and open them in Perfetto

FTR = ../..
include $(FTR)/flextrace.mk

CFLAGS = -mcpu=cortex-m3 -mthumb -std=c11 -O2 -g -Wall -Wextra -Werror \
         -ffunction-sections -fdata-sections -ffreestanding $(FLEXTRACE_CFLAGS)
LDFLAGS = -T linker.ld -nostartfiles --specs=nano.specs -Wl,--gc-sections
SRCS = main.c startup.c $(FLEXTRACE_SRCS)

bluepill.elf: $(SRCS) linker.ld $(FTR)/include/ftr.h $(wildcard $(FTR)/src/*.h)
	arm-none-eabi-gcc $(CFLAGS) $(SRCS) $(LDFLAGS) -o $@
	arm-none-eabi-size $@

flash: bluepill.elf
	openocd -f interface/stlink.cfg -f target/stm32f1x.cfg \
		-c "program $< verify reset exit"

trace: bluepill.elf
	python3 $(FTR)/tools/flextrace record $< -t 2 --open

.PHONY: flash trace
