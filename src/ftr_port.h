/**
 * @file ftr_port.h
 * @brief Interrupt masking, memory barrier and time source
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_PORT_H
#define FTR_PORT_H

#include "ftr.h"
#include <stdint.h>

#if defined(__arm__)

FTR_INLINE uint32_t ftr_lock(void) {
  uint32_t primask;
  __asm volatile("mrs %0, primask\n\tcpsid i" : "=r"(primask)::"memory");
  return primask;
}

FTR_INLINE void ftr_unlock(uint32_t primask) {
  __asm volatile("msr primask, %0" ::"r"(primask) : "memory");
}

FTR_INLINE void ftr_barrier(void) { __asm volatile("dmb" ::: "memory"); }

#else

FTR_INLINE uint32_t ftr_lock(void) { return 0U; }
FTR_INLINE void ftr_unlock(uint32_t primask) { (void)primask; }
FTR_INLINE void ftr_barrier(void) { __asm volatile("" ::: "memory"); }

#endif

#define FTR_REG(addr) (*(volatile uint32_t *)(addr))

#if defined(FTR_CUSTOM_TIME) || !defined(__arm__)

FTR_INLINE void ftr_clock_start(void) {}
FTR_INLINE void ftr_clock_tick(void) {}
FTR_INLINE uint32_t ftr_now(void) { return ftr_time(); }

#elif defined(FTR_SYSTICK_TIME) || defined(__ARM_ARCH_6M__) ||                 \
    defined(__ARM_ARCH_8M_BASE__)

#include "ftr_systick.h"

FTR_INLINE void ftr_clock_start(void) {}
FTR_INLINE void ftr_clock_tick(void) {
  uint32_t key = ftr_lock();
  ftr_systick_tick();
  ftr_unlock(key);
}
FTR_INLINE uint32_t ftr_now(void) { return ftr_systick_now(); }

#else

FTR_INLINE void ftr_clock_start(void) {
  FTR_REG(0xE000EDFCU) |= 1UL << 24; /* DEMCR.TRCENA */
#if defined(__ARM_ARCH_7EM__)
  FTR_REG(0xE0001FB0U) = 0xC5ACCE55U; /* unlock the DWT registers of the M7 */
#endif
  FTR_REG(0xE0001000U) |= 1U; /* DWT_CTRL.CYCCNTENA */
}

FTR_INLINE void ftr_clock_tick(void) {}
FTR_INLINE uint32_t ftr_now(void) { return FTR_REG(0xE0001004U); }

#endif

#endif /* FTR_PORT_H */
