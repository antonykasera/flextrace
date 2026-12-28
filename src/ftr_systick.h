/**
 * @file ftr_systick.h
 * @brief Timestamps from SysTick
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_SYSTICK_H
#define FTR_SYSTICK_H

#include "ftr.h"
#include <stdint.h>

#define FTR_SYST_CSR 0xE000E010U
#define FTR_SYST_RVR 0xE000E014U
#define FTR_SYST_CVR 0xE000E018U
#define FTR_ICSR 0xE000ED04U
#define FTR_CSR_COUNTFLAG (1UL << 16)
#define FTR_ICSR_PENDSTSET (1UL << 26)

static uint32_t ftr_tick_base;  /* time at the last counted interrupt */
static uint32_t ftr_tick_ahead; /* 1 if the timer wrapped after that */
static uint32_t ftr_tick_period;

/* Both functions are called with interrupts masked. */
FTR_INLINE void ftr_systick_tick(void) {
  ftr_tick_period = FTR_REG(FTR_SYST_RVR) + 1U;
  ftr_tick_base += ftr_tick_period;
  (void)FTR_REG(FTR_SYST_CSR); /* clears COUNTFLAG */
  ftr_tick_ahead = (FTR_REG(FTR_ICSR) & FTR_ICSR_PENDSTSET) != 0U;
}

FTR_INLINE uint32_t ftr_systick_now(void) {
  uint32_t period = FTR_REG(FTR_SYST_RVR) + 1U;
  uint32_t left = FTR_REG(FTR_SYST_CVR);
  /* PENDSTSET is 0 while SysTick_Handler has not reached ftr_tick */
  if ((FTR_REG(FTR_ICSR) & FTR_ICSR_PENDSTSET) != 0U ||
      (FTR_REG(FTR_SYST_CSR) & FTR_CSR_COUNTFLAG) != 0U) {
    left = FTR_REG(FTR_SYST_CVR); /* the first read may precede the reload */
    ftr_tick_ahead = 1U;
  }
  return ftr_tick_base + ftr_tick_ahead * period +
         (left != 0U ? period - left : 0U);
}

/* A write to the reload value or the counter can restart the period. */
FTR_INLINE void ftr_systick_resume(uint32_t last) {
  uint32_t now = ftr_systick_now();
  uint32_t period = FTR_REG(FTR_SYST_RVR) + 1U;
  if (ftr_tick_ahead != 0U) {
    /* the pending interrupt ends a period of the old length */
    ftr_tick_base += ftr_tick_period - period;
    now += ftr_tick_period - period;
  }
  ftr_tick_period = period;
  uint32_t behind = last - now;
  if (behind < 0x80000000U) {
    ftr_tick_base += behind;
  }
}

#endif /* FTR_SYSTICK_H */
