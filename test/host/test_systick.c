/**
 * @file test_systick.c
 * @brief Tests for SysTick time on a simulated counter
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "test_assert.h"
#include <stdbool.h>
#include <stdint.h>

static uint32_t reg_read(uint32_t addr);
#define FTR_REG(addr) reg_read(addr)
#include "ftr_systick.h"

#define PERIOD 1000U

static uint32_t cycles;  /* true time; the counter reaches 0 at multiples */
static uint32_t entered; /* interrupts whose handler has started */
static uint32_t step;    /* cycles per register read */

static uint32_t reg_read(uint32_t addr) {
  cycles += step;
  switch (addr) {
  case FTR_SYST_RVR:
    return PERIOD - 1U;
  case FTR_SYST_CVR:
    return (PERIOD - cycles % PERIOD) % PERIOD;
  default:
    return cycles / PERIOD != entered ? FTR_ICSR_PENDSTSET : 0U;
  }
}

static void start(uint32_t reads) {
  cycles = entered = ftr_tick_base = ftr_tick_last = 0;
  step = reads;
}

void test_systick_pending(void) {
  start(0);
  for (uint32_t t = 0; t < 5U * PERIOD; t++) {
    cycles = t;
    ASSERT_EQ(ftr_systick_now(), t);
    if (t % PERIOD == 700U && entered < t / PERIOD) {
      entered++;
      ftr_systick_tick();
      ASSERT_EQ(ftr_systick_now(), t);
    }
  }
}

void test_systick_reload_between_reads(void) {
  start(1);
  uint32_t last = 0;
  for (uint32_t i = 0; i < 20U * PERIOD; i++) {
    uint32_t before = cycles;
    uint32_t now = ftr_systick_now();
    ASSERT_EQ(now > before && now <= cycles, true);
    ASSERT_EQ(now > last, true);
    last = now;
    if (cycles / PERIOD != entered) {
      entered++;
      ftr_systick_tick();
    }
  }
}

void test_systick_before_tick(void) {
  start(0);
  cycles = 900;
  ASSERT_EQ(ftr_systick_now(), 900);
  cycles = 1010;
  entered = 1;
  ASSERT_EQ(ftr_systick_now(), 1010);
  cycles = 1020;
  ASSERT_EQ(ftr_systick_now(), 1020);
  ftr_systick_tick();
  ASSERT_EQ(ftr_systick_now(), 1020);
}

void test_systick_long_gap(void) {
  start(0);
  ftr_tick_last = 5;
  ftr_tick_base = 0x90000000U;
  ASSERT_EQ(ftr_systick_now(), 0x90000000U);
  ftr_tick_base = 0U - PERIOD;
  cycles = 1;
  ASSERT_EQ(ftr_systick_now(), 1U - PERIOD);
  ftr_systick_tick();
  ASSERT_EQ(ftr_systick_now(), 1);
}
