/**
 * @file main.c
 * @brief Builds ftr.h without the rest of the library
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"

enum { WORK = 1, LEVEL };
FTR_NAME(WORK, "work");
FTR_COUNTER(LEVEL, "level", "%", 0.1);

int main(void) {
  static uint32_t buf[64];
  if (!ftr_recover(buf, sizeof buf, 72000000U)) {
    ftr_init(buf, sizeof buf, 72000000U);
  }
  ftr_tick();
  ftr_stop();
  (void)ftr_read(buf, sizeof buf);
  ftr_start();
  ftr_clock(8000000U);
  ftr_isr_enter();
  ftr_isr_exit();
  ftr_begin(WORK);
  ftr_value(LEVEL, 5);
  ftr_value32(LEVEL, 70000);
  ftr_end(WORK);
  ftr_begin_arg(WORK, 3);
  ftr_mark_arg(WORK, 3);
  ftr_mark(FTR_ID_MAX + 1U);
#ifdef __cplusplus
  ftr::Span span(WORK);
#endif
  return 0;
}
