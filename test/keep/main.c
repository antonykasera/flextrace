/**
 * @file main.c
 * @brief Tests for FTR_KEEP_LATEST
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"
#include "ftr_rtt.h"
#include "test_assert.h"
#include <stdlib.h>

unsigned tests_run = 0;
unsigned tests_failed = 0;
unsigned checks_failed = 0;
jmp_buf *test_trap_at = NULL;

static uint32_t clock_now;
static uint32_t ring[8]; /* holds 3 events */

uint32_t ftr_time(void) { return clock_now++; }

void test_trap(const char *file, int line) {
  printf("FTR_ASSERT failed at %s:%d\n", file, line);
  abort();
}

static uint32_t event(uint32_t kind, uint32_t id, uint32_t value) {
  return kind << 30 | id << 16 | value;
}

static uint32_t held_event(uint32_t n) {
  uint32_t rd = ftr_rtt.up.rd, held = (ftr_rtt.up.wr - rd) % 32U;
  return 8U * n < held ? ring[(rd + 8U * n) % 32U / 4U + 1U] : 0U;
}

static void test_latest_events(void) {
  ftr_mark(9);
  ftr_init(ring, sizeof ring, 1U);
  ASSERT_EQ(ftr_info.format, 5);
  ASSERT_EQ(held_event(0), 0);
  for (uint32_t n = 1; n <= 20U; n++) {
    ftr_mark(n);
    uint32_t oldest = n < 3U ? 1U : n - 2U;
    for (uint32_t i = 0; i < 4U; i++) {
      uint32_t id = oldest + i;
      ASSERT_EQ(held_event(i), id <= n ? event(0, id, 0) : 0U);
    }
  }
}

static void test_value32(void) {
  for (uint32_t before = 0; before < 8U; before++) {
    ftr_init(ring, sizeof ring, 1U);
    for (uint32_t i = 0; i < before; i++) {
      ftr_mark(1);
    }
    ftr_value32(2, 0x30004);
    uint32_t last = before == 0U ? 1U : 2U;
    ASSERT_EQ(held_event(last - 1U), event(3, 0x3FFF, 3));
    ASSERT_EQ(held_event(last), event(3, 2, 4));
    ASSERT_EQ(held_event(last + 1U), 0);
  }
}

static void test_stop(void) {
  ftr_init(ring, sizeof ring, 1U);
  for (uint32_t i = 1; i <= 4U; i++) {
    ftr_mark(i);
  }
  ftr_stop();
  ftr_mark(5);
  ASSERT_EQ(held_event(0), event(0, 2, 0));
  ASSERT_EQ(held_event(2), event(0, 4, 0));
  ftr_start();
  ftr_mark(6);
  ASSERT_EQ(held_event(0), event(0, 4, 0));
  ASSERT_EQ(held_event(1), event(1, 0x3FFF, 0));
  ASSERT_EQ(held_event(2), event(0, 6, 0));
}

int main(void) {
  TEST_RUN(test_latest_events);
  TEST_RUN(test_value32);
  TEST_RUN(test_stop);
  printf("\n%u tests, %u failed, %u checks failed\n", tests_run, tests_failed,
         checks_failed);
  return tests_failed == 0U ? 0 : 1;
}
