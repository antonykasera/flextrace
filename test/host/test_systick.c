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

static uint32_t cycles;
static uint32_t entered;
static uint32_t step;
static uint32_t flag_read;

static uint32_t reg_read(uint32_t addr) {
  cycles += step;
  switch (addr) {
  case FTR_SYST_RVR:
    return PERIOD - 1U;
  case FTR_SYST_CVR:
    return (PERIOD - cycles % PERIOD) % PERIOD;
  case FTR_SYST_CSR: {
    bool flag = cycles / PERIOD != flag_read;
    flag_read = cycles / PERIOD;
    return flag ? FTR_CSR_COUNTFLAG : 0U;
  }
  default:
    return cycles / PERIOD != entered ? FTR_ICSR_PENDSTSET : 0U;
  }
}

static void start(uint32_t reads) {
  cycles = entered = flag_read = ftr_tick_base = ftr_tick_ahead = 0;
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

static uint32_t random_below(uint32_t n) {
  static uint32_t state = 1U;
  state = state * 1664525U + 1013904223U;
  return (state >> 8) % n;
}

static void check_now(uint32_t offset) {
  uint32_t before = cycles;
  uint32_t now = ftr_systick_now() - offset;
  ASSERT_EQ(now >= before && now <= cycles, true);
}

void test_systick_random_interrupts(void) {
  start(1);
  const uint32_t offset = 0U - 50U * PERIOD;
  ftr_tick_base = offset;
  for (uint32_t i = 0; i < 200000U; i++) {
    uint32_t left = PERIOD - cycles % PERIOD;
    if (cycles / PERIOD == entered) {
      cycles += random_below(4) == 0U
                    ? left - random_below(left < 8U ? left : 8U)
                    : random_below(PERIOD);
    }
    left = PERIOD - cycles % PERIOD;
    if (random_below(2) == 0U && (left > 8U || cycles / PERIOD == entered)) {
      check_now(offset);
    }
    if (cycles / PERIOD == entered) {
      continue;
    }
    entered++;
    left = PERIOD - cycles % PERIOD;
    if (left > 50U && random_below(2) == 0U) {
      cycles += random_below(left - 50U);
      check_now(offset);
      check_now(offset);
    }
    ftr_systick_tick();
    check_now(offset);
  }
}

void test_systick_flag_read_elsewhere(void) {
  start(0);
  cycles = 1010;
  ASSERT_EQ(reg_read(FTR_SYST_CSR), FTR_CSR_COUNTFLAG);
  ASSERT_EQ(ftr_systick_now(), 1010);
}

void test_systick_wrap_during_tick(void) {
  start(1);
  cycles = 1998;
  entered = 1;
  ftr_systick_tick();
  entered = 2;
  uint32_t now = ftr_systick_now();
  ASSERT_EQ(now >= 2000U && now <= cycles, true);
}
