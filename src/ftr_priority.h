/**
 * @file ftr_priority.h
 * @brief Finds the interrupts that `FTR_BASEPRI` allows to record events
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_PRIORITY_H
#define FTR_PRIORITY_H

#include "ftr.h"
#include <stdbool.h>
#include <stdint.h>

#ifndef FTR_REG8
#define FTR_REG8(addr) (*(volatile uint8_t *)(addr))
#endif

/* Addresses for exception 0. SHPR1 starts at exception 4, NVIC_IPR0 at 16. */
#define FTR_SHPR 0xE000ED14U
#define FTR_NVIC_IPR 0xE000E3F0U

/* exception is the value of IPSR, 0 in thread mode */
FTR_INLINE bool ftr_priority_allows(uint32_t exception, uint32_t limit) {
  if (exception == 0U) {
    return true;
  }
  if (exception < 4U) {
    return false;
  }
  return FTR_REG8((exception < 16U ? FTR_SHPR : FTR_NVIC_IPR) + exception) >=
         limit;
}

#endif /* FTR_PRIORITY_H */
