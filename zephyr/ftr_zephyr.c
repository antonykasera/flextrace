/**
 * @file ftr_zephyr.c
 * @brief Starts the trace during the initialization of the Zephyr kernel
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"
#include <zephyr/init.h>
#include <zephyr/kernel.h>

BUILD_ASSERT(IS_POWER_OF_TWO(CONFIG_FLEXTRACE_BUFFER_SIZE),
             "CONFIG_FLEXTRACE_BUFFER_SIZE is not a power of two");
BUILD_ASSERT(CONFIG_FLEXTRACE_CLOCK_HZ > 0,
             "CONFIG_FLEXTRACE_CLOCK_HZ is not set");

static uint32_t buffer[CONFIG_FLEXTRACE_BUFFER_SIZE / 4];

#ifdef CONFIG_FLEXTRACE_KERNEL_TIME
uint32_t ftr_time(void) { return k_cycle_get_32(); }
#endif

static int start(void) {
  ftr_init(buffer, sizeof buffer, CONFIG_FLEXTRACE_CLOCK_HZ);
  return 0;
}

/* after the clocks and the system timer, before the first thread */
SYS_INIT(start, PRE_KERNEL_2, 99);
