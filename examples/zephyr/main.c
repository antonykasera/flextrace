/**
 * @file main.c
 * @brief flextrace example with Zephyr
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"
#include <zephyr/kernel.h>

enum { PID, FIR, DRAW };
FTR_NAME(PID, "pid");
FTR_NAME(FIR, "fir");
FTR_NAME(DRAW, "draw");

K_MSGQ_DEFINE(samples, sizeof(uint16_t), 4, 2);
K_SEM_DEFINE(filter_ready, 0, 1);

static void sample(struct k_timer *timer) {
  static uint16_t count;
  ARG_UNUSED(timer);
  count++;
  (void)k_msgq_put(&samples, &count, K_NO_WAIT);
}
K_TIMER_DEFINE(sample_timer, sample, NULL);

static void control(void *a, void *b, void *c) {
  k_timer_start(&sample_timer, K_MSEC(1), K_MSEC(1));
  for (;;) {
    uint16_t count;
    (void)k_msgq_get(&samples, &count, K_FOREVER);
    ftr_begin(PID);
    k_busy_wait(100);
    ftr_end(PID);
    if (count % 16U == 0U) {
      k_sem_give(&filter_ready);
    }
  }
}

static void filter(void *a, void *b, void *c) {
  for (;;) {
    (void)k_sem_take(&filter_ready, K_FOREVER);
    ftr_begin(FIR);
    k_busy_wait(2000);
    ftr_end(FIR);
  }
}

static void display(void *a, void *b, void *c) {
  for (;;) {
    k_msleep(100);
    ftr_begin(DRAW);
    k_busy_wait(15000);
    ftr_end(DRAW);
  }
}

K_THREAD_DEFINE(control_thread, 512, control, NULL, NULL, NULL, 1, 0, 0);
K_THREAD_DEFINE(filter_thread, 512, filter, NULL, NULL, NULL, 2, 0, 0);
K_THREAD_DEFINE(display_thread, 512, display, NULL, NULL, NULL, 3, 0, 0);
