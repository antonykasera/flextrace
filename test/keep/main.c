/**
 * @file main.c
 * @brief Tests for FTR_KEEP_LATEST and ftr_recover
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"
#include "ftr_queue.h"
#include "ftr_rtt.h"
#include "ftr_task.h"
#include "test_assert.h"
#include <stdlib.h>
#include <string.h>

unsigned tests_run = 0;
unsigned tests_failed = 0;
unsigned checks_failed = 0;
jmp_buf *test_trap_at = NULL;

static uint32_t clock_now;
static uint32_t ring[8]; /* holds 3 events */

uint32_t ftr_time(void) { return clock_now++; }

void test_trap(const char *file, int line) {
  if (test_trap_at != NULL) {
    longjmp(*test_trap_at, 1);
  }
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

static bool reset_and_recover(void) {
  memset(&ftr_info, 0, sizeof ftr_info);
  return ftr_recover(ring, sizeof ring, 7U);
}

static void test_recover(void) {
  ftr_init(ring, sizeof ring, 1U);
  ASSERT_EQ(reset_and_recover(), false);
  ftr_init(ring, sizeof ring, 1U);
  for (uint32_t i = 1; i <= 5U; i++) {
    ftr_mark(i);
  }
  ASSERT_EQ(reset_and_recover(), true);
  ASSERT_EQ(memcmp(&ftr_info.magic, "FTRI", 4), 0);
  ASSERT_EQ(ftr_info.format, 5);
  ASSERT_EQ(ftr_info.clock_hz, 7);
  ASSERT_EQ(ftr_info.recovered, 1);
  ftr_mark(6);
  ftr_start();
  ftr_mark(7);
  ASSERT_EQ(held_event(0), event(0, 3, 0));
  ASSERT_EQ(held_event(2), event(0, 5, 0));
  ASSERT_EQ(reset_and_recover(), true);
  uint32_t out[2];
  ASSERT_EQ(ftr_read(out, sizeof out), 8);
  ASSERT_EQ(out[1], event(0, 3, 0));
  ftr_init(ring, sizeof ring, 1U);
  ASSERT_EQ(ftr_info.recovered, 0);
  ftr_mark(8);
  ASSERT_EQ(held_event(0), event(0, 8, 0));
}

static void test_clock(void) {
  static uint32_t buf[16]; /* holds 7 events */
  ftr_init(buf, sizeof buf, 1U);
  for (uint32_t i = 1; i <= 5U; i++) {
    ftr_mark(i);
  }
  ftr_clock(0x50003U);
  ASSERT_EQ(ftr_info.format, 7);
  ASSERT_EQ(ftr_info.clock_hz, 0x50003);
  uint32_t out[14];
  ftr_stop();
  ftr_clock(9U);
  ASSERT_EQ(ftr_info.clock_hz, 0x50003);
  memset(&ftr_info, 0, sizeof ftr_info);
  ASSERT_EQ(ftr_recover(buf, sizeof buf, 1U), true);
  ASSERT_EQ(ftr_info.format, 7);
  ASSERT_EQ(ftr_info.clock_hz, 0x50003);
  ASSERT_EQ(ftr_read(out, sizeof out), 56);
  ASSERT_EQ(out[1], event(0, 3, 0));
  ASSERT_EQ(out[7], event(3, 0x3FFF, 0));
  ASSERT_EQ(out[9], event(2, 0x3FFE, 1));
  ASSERT_EQ(out[11], event(3, 0x3FFF, 5));
  ASSERT_EQ(out[13], event(1, 0x3FFE, 3));
  ftr_init(buf, sizeof buf, 1U);
  ftr_mark(1);
  ASSERT_EQ(ftr_recover(buf, sizeof buf, 1U), true);
  ASSERT_EQ(ftr_info.format, 5);
  ASSERT_EQ(ftr_info.clock_hz, 1);
}

static void test_recover_rejects(void) {
  static uint32_t other[8];
  ftr_init(ring, sizeof ring, 1U);
  ftr_mark(1);
  const FTR_Rtt good = ftr_rtt;
  ASSERT_EQ(ftr_recover(other, sizeof ring, 1U), false);
  ASSERT_EQ(ftr_recover(ring, sizeof ring / 2U, 1U), false);
  ftr_rtt.up.wr = 32U;
  ASSERT_EQ(reset_and_recover(), false);
  ftr_rtt = good;
  ftr_rtt.up.rd = 32U;
  ASSERT_EQ(reset_and_recover(), false);
  ftr_rtt = good;
  ftr_rtt.id[9] = 'X';
  ASSERT_EQ(reset_and_recover(), false);
  ASSERT_EQ(ftr_info.magic, 0);
  ftr_start();
  ASSERT_EQ(ftr_info.mask, 0);
  ftr_rtt = good;
  ASSERT_EQ(reset_and_recover(), true);
}

static void test_names(void) {
  memset(ftr_task_names, 'x', 16U * FTR_NAME_SIZE);
  memset(ftr_queue_names, 'x', 16U * FTR_NAME_SIZE);
  ftr_info.recovered = 0U;
  ASSERT_EQ(ftr_task_create("a"), 1);
  ASSERT_EQ(ftr_task_create("b"), 2);
  ASSERT_EQ(ftr_queue_create(FTR_MUTEX), 1);
  ASSERT_EQ(ftr_queue_create(FTR_QUEUE), 2);
  ASSERT_EQ(ftr_task_names[0][0], 'a');
  ASSERT_EQ(ftr_task_names[15][15], 0);
  ASSERT_EQ(ftr_queue_names[0][15], FTR_MUTEX);
  ASSERT_EQ(ftr_queue_names[15][0], 0);
  ftr_info.recovered = 1U;
  ftr_task_names[2][0] = 'x';
  ftr_queue_names[2][0] = 'x';
  ASSERT_EQ(ftr_task_create("late"), 3);
  ASSERT_EQ(ftr_queue_create(FTR_MUTEX), 3);
  ftr_queue_rename(3U, "late");
  ASSERT_EQ(ftr_task_names[2][0], 'x');
  ASSERT_EQ(ftr_queue_names[2][0], 'x');
  ASSERT_EQ(ftr_queue_names[2][15], 0);
}

static void test_idle_task(void) {
  ftr_info.recovered = 0U;
  uint32_t tasks = 0U;
  while (ftr_task_create("idler") != 0U) {
    tasks++;
  }
  ASSERT_EQ(tasks, 12); /* 3 of 16 numbers are used by test_names */
  uint32_t idle = ftr_task_create("IDLE");
  ASSERT_EQ(idle != 0U, true);
  ftr_task_delete(1);
  ASSERT_EQ(ftr_task_create("last"), 1);
}

static void test_read(void) {
  uint32_t out[8];
  memset(&ftr_info, 0, sizeof ftr_info);
  memset(&ftr_rtt, 0x55, sizeof ftr_rtt);
  ASSERT_EQ(ftr_read(out, sizeof out), 0);
  ftr_init(ring, sizeof ring, 1U);
  for (uint32_t i = 1; i <= 5U; i++) {
    ftr_mark(i);
  }
  ASSERT_TRAPS(ftr_read(out, sizeof out));
  ftr_stop();
  ASSERT_EQ(ftr_read(out, 16), 16);
  ASSERT_EQ(out[1], event(0, 3, 0));
  ASSERT_EQ(ftr_read(out, sizeof out), 8);
  ASSERT_EQ(out[1], event(0, 5, 0));
  ASSERT_EQ(ftr_read(out, sizeof out), 0);
  ASSERT_EQ(reset_and_recover(), false);
}

int main(void) {
  TEST_RUN(test_latest_events);
  TEST_RUN(test_value32);
  TEST_RUN(test_stop);
  TEST_RUN(test_recover);
  TEST_RUN(test_clock);
  TEST_RUN(test_recover_rejects);
  TEST_RUN(test_names);
  TEST_RUN(test_idle_task);
  TEST_RUN(test_read);
  printf("\n%u tests, %u failed, %u checks failed\n", tests_run, tests_failed,
         checks_failed);
  return tests_failed == 0U ? 0 : 1;
}
