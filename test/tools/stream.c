/**
 * @file stream.c
 * @brief Writes a short trace for test_convert.py
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"
#include "ftr_rtt.h"
#include <stdio.h>

enum { WORK = 1, LEVEL };
#define TICK 3

FTR_NAME(WORK, "work");
FTR_COUNTER(LEVEL, "level", "%", 0.1);
FTR_NAME(TICK, "tick");

static uint32_t clock_now = 0xFFFFFF00U;

uint32_t ftr_time(void) { return clock_now += 72U; }

int main(void) {
  static uint32_t buf[16]; /* holds 7 events */
  ftr_init(buf, sizeof buf, 72000000U);
  ftr_begin(WORK);
  ftr_value(LEVEL, -300);
  ftr_value32(LEVEL, -70000);
  ftr_end(WORK);
  ftr_mark(TICK);
  ftr_begin(WORK);
  for (int i = 0; i < 10; i++) {
    ftr_mark(TICK);
  }
  fwrite(buf, 1, ftr_rtt.up.wr, stdout);
  ftr_rtt.up.rd = ftr_rtt.up.wr;
  uint32_t from = ftr_rtt.up.wr;
  ftr_end(WORK);
  fwrite((const char *)buf + from, 1, sizeof buf - from, stdout);
  fwrite(buf, 1, ftr_rtt.up.wr, stdout);
  return 0;
}
