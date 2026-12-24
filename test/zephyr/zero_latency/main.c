/**
 * @file main.c
 * @brief Raises two interrupts while the recorder masks interrupts
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "../../../zephyr/ftr_zero_latency.h"

#include "../../../src/ftr_port.h"
#include "../../../src/ftr_rtt.h"
#include <cmsis_core.h>
#include <zephyr/kernel.h>

#define FAST 25
#define NORMAL 26

static volatile uint32_t runs[2];

ISR_DIRECT_DECLARE(fast) {
  runs[0]++;
  return 0;
}

static void normal(const void *arg) {
  ARG_UNUSED(arg);
  runs[1]++;
}

static uint32_t recorded(uint32_t irq) {
  uint32_t n = 0U;
  for (uint32_t at = 0; at < ftr_rtt.up.wr / 4U; at += 2U) {
    uint32_t id = ftr_rtt.up.buf[at + 1U] >> 16 & 0x3FFFU;
    n += id == FTR_ID_EXCEPTION + 16U + irq;
  }
  return n;
}

int main(void) {
  IRQ_DIRECT_CONNECT(FAST, 0, fast, IRQ_ZERO_LATENCY);
  IRQ_CONNECT(NORMAL, 0, normal, NULL, 0);
  irq_enable(FAST);
  irq_enable(NORMAL);
  printk("ready\n");
  uint32_t key = ftr_lock();
  NVIC_SetPendingIRQ(FAST);
  NVIC_SetPendingIRQ(NORMAL);
  __ISB();
  uint32_t locked[2] = {runs[0], runs[1]};
  ftr_unlock(key);
  __ISB();
  printk("locked: zero-latency %u, normal %u\n", locked[0], locked[1]);
  printk("unlocked: zero-latency %u, normal %u\n", runs[0], runs[1]);
  printk("recorded: zero-latency %u, normal %u\n", recorded(FAST),
         recorded(NORMAL));
  __set_BASEPRI(0x20); /* the kernel masks from 0x40 */
  key = ftr_lock();
  uint32_t nested = __get_BASEPRI();
  ftr_unlock(key);
  uint32_t after = __get_BASEPRI();
  __set_BASEPRI(0);
  printk("nested: BASEPRI 0x%x, then 0x%x\n", nested, after);
  printk("done\n");
  return 0;
}
