/**
 * @file stream.c
 * @brief Writes a short trace to standard output for test_convert.py
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"
#include "ftr_rtt.h"
#include <stdio.h>

static uint32_t clock_now = 0xFFFFFF00U;

uint32_t ftr_time(void) { return clock_now += 72U; }

int main(void) {
  static uint32_t buf[16]; /* 7 events */
  ftr_init(buf, sizeof buf, 72000000U);
  ftr_begin(1);
  ftr_value(2, -300);
  ftr_end(1);
  ftr_mark(3);
  ftr_begin(1);
  for (int i = 0; i < 10; i++) {
    ftr_mark(3);
  }
  fwrite(buf, 1, ftr_rtt.up.wr, stdout);
  ftr_rtt.up.rd = ftr_rtt.up.wr;
  uint32_t from = ftr_rtt.up.wr;
  ftr_end(1);
  fwrite((const char *)buf + from, 1, sizeof buf - from, stdout);
  fwrite(buf, 1, ftr_rtt.up.wr, stdout);
  return 0;
}
