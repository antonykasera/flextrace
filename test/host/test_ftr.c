/**
 * @file test_ftr.c
 * @brief Tests for the event buffer
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"
#include "ftr_rtt.h"
#include "test_assert.h"
#include <stdbool.h>
#include <string.h>

#define CLOCK 72000000U

void span_early_return(bool early);
void span_argument(void);

typedef struct {
  uint32_t time;
  uint32_t event;
} Event;

static uint32_t clock_now;
static uint32_t ring[8]; /* holds 3 events */

uint32_t ftr_time(void) { return clock_now; }

static uint32_t event(uint32_t kind, uint32_t id, uint32_t value) {
  return kind << 30 | id << 16 | value;
}

static size_t drain(Event *out, size_t max) {
  size_t n = 0;
  while (n < max && ftr_rtt.up.rd != ftr_rtt.up.wr) {
    memcpy(&out[n++], (const char *)ftr_rtt.up.buf + ftr_rtt.up.rd,
           sizeof(Event));
    ftr_rtt.up.rd = (ftr_rtt.up.rd + 8U) % ftr_rtt.up.size;
  }
  return n;
}

void test_before_init(void) {
  Event e;
  ASSERT_EQ(ftr_read(&e, sizeof e), 0);
  ftr_start();
  ftr_mark(1);
  ASSERT_EQ(ftr_rtt.up.wr, 0);
  ASSERT_EQ(ftr_rtt.id[0], 0);
  ASSERT_EQ(ftr_info.magic, 0);
}

void test_init(void) {
  memset(ring, 0xFF, sizeof ring);
  ftr_init(ring, sizeof ring, CLOCK);
  ASSERT_EQ(ring[7], 0);
  ASSERT_EQ(memcmp(ftr_rtt.id, "SEGGER RTT\0\0\0\0\0", 16), 0);
  ASSERT_EQ(ftr_rtt.n_up, 1);
  ASSERT_EQ(ftr_rtt.n_down, 0);
  ASSERT_EQ(ftr_rtt.up.buf == ring, 1);
  ASSERT_EQ(ftr_rtt.up.size, 32);
  ASSERT_EQ(ftr_rtt.up.wr, 0);
  ASSERT_EQ(ftr_rtt.up.rd, 0);
  ASSERT_EQ(memcmp(&ftr_info.magic, "FTRI", 4), 0);
  ASSERT_EQ(ftr_info.format, 4);
  ASSERT_EQ(ftr_info.clock_hz, CLOCK);
}

void test_events(void) {
  static uint32_t buf[64];
  Event e[8];
  ftr_init(buf, sizeof buf, CLOCK);
  clock_now = 100;
  ftr_begin(1);
  clock_now = 110;
  ftr_value(2, -5);
  clock_now = 120;
  ftr_mark(0);
  clock_now = 130;
  ftr_end(FTR_ID_MAX);
  ASSERT_EQ(drain(e, 8), 4);
  ASSERT_EQ(e[0].time, 100);
  ASSERT_EQ(e[0].event, event(1, 1, 0));
  ASSERT_EQ(e[1].time, 110);
  ASSERT_EQ(e[1].event, event(3, 2, 0xFFFB));
  ASSERT_EQ(e[2].time, 120);
  ASSERT_EQ(e[2].event, event(0, 0, 0));
  ASSERT_EQ(e[3].time, 130);
  ASSERT_EQ(e[3].event, event(2, 0x3BFF, 0));
}

void test_arguments(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  ftr_begin_arg(1, 0xFFFF);
  ftr_mark_arg(FTR_ID_MAX, 7);
  ASSERT_EQ(drain(e, 4), 2);
  ASSERT_EQ(e[0].event, event(1, 1, 0xFFFF));
  ASSERT_EQ(e[1].event, event(0, 0x3BFF, 7));
}

void test_value32(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  clock_now = 40;
  ftr_value32(2, 0x12345678);
  ASSERT_EQ(drain(e, 4), 2);
  ASSERT_EQ(e[0].time, 40);
  ASSERT_EQ(e[0].event, event(3, 0x3FFF, 0x1234));
  ASSERT_EQ(e[1].time, 40);
  ASSERT_EQ(e[1].event, event(3, 2, 0x5678));
  ftr_value32(FTR_ID_MAX, -2);
  ftr_value32(3, 5);
  ASSERT_EQ(drain(e, 4), 2);
  ASSERT_EQ(e[0].event, event(3, 0x3FFF, 0xFFFF));
  ASSERT_EQ(e[1].event, event(3, 0x3BFF, 0xFFFE));
}

void test_value_ranges(void) {
  static const int32_t values[] = {32767,  -32768,    32768,
                                   -32769, INT32_MAX, INT32_MIN};
  Event e[4];
  for (uint32_t i = 0; i < 6U; i++) {
    uint32_t v = (uint32_t)values[i];
    ftr_init(ring, sizeof ring, CLOCK);
    ftr_value(3, values[i]);
    ASSERT_EQ(drain(e, 4), i < 2U ? 1 : 2);
    ASSERT_EQ(e[i < 2U ? 0 : 1].event, event(3, 3, v & 0xFFFFU));
    if (i >= 2U) {
      ASSERT_EQ(e[0].event, event(3, 0x3FFF, v >> 16));
    }
  }
}

void test_value32_lost(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  ftr_mark(1);
  ftr_mark(2);
  ftr_value32(3, 1);
  ASSERT_EQ(drain(e, 1), 1);
  ftr_value32(3, 1);
  ASSERT_EQ(drain(e, 4), 1);
  ftr_value32(3, 0x10002);
  ASSERT_EQ(drain(e, 4), 3);
  ASSERT_EQ(e[0].event, event(0, 0x3FFF, 2));
  ASSERT_EQ(e[1].event, event(3, 0x3FFF, 1));
  ASSERT_EQ(e[2].event, event(3, 3, 2));
}

void test_span(void) {
  static uint32_t buf[64];
  Event e[8];
  ftr_init(buf, sizeof buf, CLOCK);
  span_early_return(false);
  span_early_return(true);
  span_argument();
  ASSERT_EQ(drain(e, 8), 7);
  ASSERT_EQ(e[0].event, event(1, 1, 0));
  ASSERT_EQ(e[1].event, event(0, 2, 0));
  ASSERT_EQ(e[2].event, event(2, 1, 0));
  ASSERT_EQ(e[3].event, event(1, 1, 0));
  ASSERT_EQ(e[4].event, event(2, 1, 0));
  ASSERT_EQ(e[5].event, event(1, 0x3BFF, 0xFFFF));
  ASSERT_EQ(e[6].event, event(2, 0x3BFF, 0));
}

void test_isr(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  ftr_isr_enter();
  ftr_isr_exit();
  ASSERT_EQ(drain(e, 4), 2);
  ASSERT_EQ(e[0].event, event(1, 0x3E00, 0));
  ASSERT_EQ(e[1].event, event(2, 0x3E00, 0));
}

void test_wrap(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  for (uint32_t i = 0; i < 100U; i++) {
    clock_now = i;
    ftr_mark(i);
    ftr_value(i, (int16_t)i);
    ASSERT_EQ(drain(e, 4), 2);
    ASSERT_EQ(e[0].time, i);
    ASSERT_EQ(e[0].event, event(0, i, 0));
    ASSERT_EQ(e[1].event, event(3, i, i));
  }
}

void test_lost(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  for (uint32_t i = 0; i < 5U; i++) {
    clock_now = i;
    ftr_mark(i);
  }
  ASSERT_EQ(drain(e, 1), 1);
  ASSERT_EQ(e[0].event, event(0, 0, 0));
  ftr_mark(5);
  ASSERT_EQ(drain(e, 4), 2);
  ASSERT_EQ(e[1].event, event(0, 2, 0));
  clock_now = 50;
  ftr_mark(6);
  ftr_mark(7);
  ASSERT_EQ(drain(e, 4), 3);
  ASSERT_EQ(e[0].time, 50);
  ASSERT_EQ(e[0].event, event(0, 0x3FFF, 3));
  ASSERT_EQ(e[1].time, 50);
  ASSERT_EQ(e[1].event, event(0, 6, 0));
  ASSERT_EQ(e[2].event, event(0, 7, 0));
}

void test_lost_saturates(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  for (uint32_t i = 0; i < 3U + 70000U; i++) {
    ftr_mark(1);
  }
  ASSERT_EQ(drain(e, 4), 3);
  ftr_mark(2);
  ASSERT_EQ(drain(e, 4), 2);
  ASSERT_EQ(e[0].event, event(0, 0x3FFF, 0xFFFF));
}

void test_stop(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  clock_now = 5;
  ftr_mark(1);
  ftr_stop();
  ASSERT_EQ(ftr_info.mask, 0);
  ftr_mark(2);
  ftr_value32(3, 1);
  ftr_start();
  ASSERT_EQ(ftr_info.mask, 31);
  ftr_start();
  ftr_mark(4);
  ASSERT_EQ(drain(e, 4), 3);
  ASSERT_EQ(e[0].event, event(0, 1, 0));
  ASSERT_EQ(e[1].time, 5);
  ASSERT_EQ(e[1].event, event(1, 0x3FFF, 0));
  ASSERT_EQ(e[2].event, event(0, 4, 0));
}

void test_stop_with_a_full_buffer(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  for (uint32_t i = 0; i < 5U; i++) {
    ftr_mark(i);
  }
  ftr_stop();
  ftr_mark(5);
  ftr_start();
  ASSERT_EQ(drain(e, 4), 3);
  ftr_mark(6);
  ASSERT_EQ(drain(e, 4), 2);
  ASSERT_EQ(e[0].event, event(0, 0x3FFF, 3));
  ASSERT_EQ(e[1].event, event(0, 6, 0));
}

static void check_clock(const Event *e, uint32_t time, uint32_t old,
                        uint32_t new) {
  const uint32_t events[] = {
      event(3, 0x3FFF, old >> 16), event(2, 0x3FFE, old & 0xFFFFU),
      event(3, 0x3FFF, new >> 16), event(1, 0x3FFE, new & 0xFFFFU)};
  for (uint32_t i = 0; i < 4U; i++) {
    ASSERT_EQ(e[i].time, time);
    ASSERT_EQ(e[i].event, events[i]);
  }
}

void test_clock(void) {
  static uint32_t buf[16]; /* holds 7 events */
  Event e[8];
  ftr_init(buf, sizeof buf, CLOCK);
  ftr_clock(CLOCK);
  ASSERT_EQ(ftr_info.format, 4);
  clock_now = 7;
  ftr_mark(1);
  ftr_clock(32768);
  ASSERT_EQ(ftr_info.format, 6);
  ASSERT_EQ(ftr_info.clock_hz, 32768);
  ftr_mark(2);
  ASSERT_EQ(drain(e, 8), 6);
  check_clock(&e[1], 7, CLOCK, 32768);
  ASSERT_EQ(e[5].event, event(0, 2, 0));
  ftr_init(buf, sizeof buf, CLOCK);
  ASSERT_EQ(ftr_info.format, 4);
}

void test_clock_after_a_loss(void) {
  static uint32_t buf[16];
  Event e[8];
  ftr_init(buf, sizeof buf, CLOCK);
  for (uint32_t i = 0; i < 8U; i++) {
    ftr_mark(1);
  }
  ASSERT_EQ(drain(e, 8), 7);
  ftr_clock(1000000);
  ASSERT_EQ(drain(e, 8), 0);
  ftr_mark(2);
  ASSERT_EQ(drain(e, 8), 6);
  ASSERT_EQ(e[0].event, event(0, 0x3FFF, 1));
  check_clock(&e[1], clock_now, CLOCK, 1000000);
}

void test_clock_with_a_full_buffer(void) {
  static uint32_t buf[16];
  Event e[8];
  for (uint32_t before = 3; before <= 9U; before++) {
    uint32_t dropped = before > 7U ? before - 7U : 0U;
    ftr_init(buf, sizeof buf, CLOCK);
    for (uint32_t i = 0; i < before; i++) {
      ftr_mark(1);
    }
    ftr_clock(1000000);
    if (before == 3U) {
      ASSERT_EQ(drain(e, 8), 7);
      check_clock(&e[3], clock_now, CLOCK, 1000000);
      continue;
    }
    ASSERT_EQ(ftr_info.clock_hz, CLOCK);
    ftr_clock(8000000);
    ASSERT_EQ(drain(e, 1), 1);
    ftr_mark(2);
    ASSERT_EQ(drain(e, 8), before - dropped - 1U);
    clock_now++;
    ftr_value32(3, 0x10002);
    ASSERT_EQ(ftr_info.clock_hz, 8000000);
    ASSERT_EQ(drain(e, 8), 7);
    ASSERT_EQ(e[0].event, event(0, 0x3FFF, (dropped != 0U ? dropped : 1U) + 1U));
    check_clock(&e[1], clock_now, CLOCK, 8000000);
    ASSERT_EQ(e[5].event, event(3, 0x3FFF, 1));
    ASSERT_EQ(e[6].event, event(3, 3, 2));
  }
}

void test_clock_while_stopped(void) {
  static uint32_t buf[16];
  Event e[8];
  ftr_init(buf, sizeof buf, CLOCK);
  ftr_mark(1);
  ftr_stop();
  ftr_clock(5);
  ASSERT_EQ(ftr_info.clock_hz, CLOCK);
  ASSERT_EQ(drain(e, 8), 1);
  ftr_start();
  ASSERT_EQ(ftr_info.clock_hz, 5);
  ASSERT_EQ(drain(e, 8), 5);
  check_clock(e, clock_now, CLOCK, 5);
  ASSERT_EQ(e[4].event, event(1, 0x3FFF, 0));
  ftr_stop();
  ftr_start();
  ASSERT_EQ(drain(e, 8), 1);
}

void test_clock_change_dropped(void) {
  static uint32_t buf[16];
  Event e[8];
  ftr_init(buf, sizeof buf, CLOCK);
  ftr_stop();
  ftr_clock(5);
  ftr_clock(CLOCK);
  ftr_start();
  ASSERT_EQ(drain(e, 8), 1);
  ftr_stop();
  ftr_clock(5);
  ftr_init(buf, sizeof buf, CLOCK);
  ftr_stop();
  ftr_start();
  ASSERT_EQ(drain(e, 8), 1);
  ASSERT_EQ(ftr_info.clock_hz, CLOCK);
}

void test_partial_read(void) {
  ftr_init(ring, sizeof ring, CLOCK);
  ftr_mark(1);
  ftr_mark(2);
  ftr_mark(3);
  ftr_rtt.up.rd = 7;
  ftr_mark(4);
  ASSERT_EQ(ftr_rtt.up.wr, 0);
  ftr_mark(5); /* byte 7 is still unread */
  ASSERT_EQ(ftr_rtt.up.wr, 0);
}

void test_read(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  ASSERT_EQ(ftr_read(e, sizeof e), 0);
  uint32_t written = 0, seen = 0;
  for (size_t size = 0; size < 40U; size++) {
    while (written < seen + 3U) {
      clock_now = 1000U + written;
      ftr_mark_arg(1, (uint16_t)written++);
    }
    size_t want = size < 24U ? size / 8U : 3U;
    memset(e, 0xAA, sizeof e);
    ASSERT_EQ(ftr_read(e, size), 8U * want);
    for (size_t i = 0; i < want; i++, seen++) {
      ASSERT_EQ(e[i].time, 1000U + seen);
      ASSERT_EQ(e[i].event, event(0, 1, seen));
    }
    ASSERT_EQ(e[want].time, 0xAAAAAAAA);
  }
}

void test_read_after_a_partial_read(void) {
  Event e[4];
  ftr_init(ring, sizeof ring, CLOCK);
  ftr_mark(1);
  ftr_mark(2);
  ftr_rtt.up.rd = 1;
  ASSERT_EQ(ftr_read(e, sizeof e), 8);
  ASSERT_EQ(e[0].event, event(0, 2, 0));
  ftr_mark(3);
  ftr_mark(4);
  ftr_rtt.up.rd = 25;
  ASSERT_EQ(ftr_read(e, sizeof e), 0);
  ASSERT_EQ(ftr_rtt.up.rd, 0);
}

void test_asserts(void) {
  ASSERT_TRAPS(ftr_read(NULL, 8));
  ASSERT_TRAPS(ftr_init(NULL, 32, CLOCK));
  ASSERT_TRAPS(ftr_init(ring, 16, CLOCK));
  ASSERT_TRAPS(ftr_init(ring, 48, CLOCK));
  ASSERT_TRAPS(ftr_init(ring, sizeof ring, 0));
  ftr_init(ring, sizeof ring, CLOCK);
  ASSERT_TRAPS(ftr_clock(1));
  static uint32_t buf[16];
  ftr_init(buf, sizeof buf, CLOCK);
  ASSERT_TRAPS(ftr_clock(0));
  ASSERT_TRAPS(ftr_mark(FTR_ID_MAX + 1U));
  ASSERT_TRAPS(ftr_value32(FTR_ID_MAX + 1U, 0));
}
