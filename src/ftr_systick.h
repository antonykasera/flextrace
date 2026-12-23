/**
 * @file ftr_systick.h
 * @brief Timestamps from the SysTick counter and a count of its interrupts
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_SYSTICK_H
#define FTR_SYSTICK_H

#include "ftr.h"
#include <stdint.h>

#define FTR_SYST_RVR 0xE000E014U
#define FTR_SYST_CVR 0xE000E018U
#define FTR_ICSR 0xE000ED04U
#define FTR_ICSR_PENDSTSET (1UL << 26)

static uint32_t ftr_tick_base; /* time at the last counted interrupt */
static uint32_t ftr_tick_last; /* the last timestamp */

FTR_INLINE void ftr_systick_tick(void) {
  ftr_tick_base += FTR_REG(FTR_SYST_RVR) + 1U;
}

/* called with interrupts masked */
FTR_INLINE uint32_t ftr_systick_now(void) {
  uint32_t period = FTR_REG(FTR_SYST_RVR) + 1U;
  uint32_t base = ftr_tick_base;
  uint32_t left = FTR_REG(FTR_SYST_CVR);
  if ((FTR_REG(FTR_ICSR) & FTR_ICSR_PENDSTSET) != 0U) {
    left = FTR_REG(FTR_SYST_CVR); /* the first read may precede the reload */
    base += period;
  }
  uint32_t now = base + (left != 0U ? period - left : 0U);
  /* SysTick_Handler has started and has not called ftr_tick yet */
  if (ftr_tick_last - now - 1U < period) {
    now += period;
  }
  ftr_tick_last = now;
  return now;
}

#endif /* FTR_SYSTICK_H */
