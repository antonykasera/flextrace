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
#include <stdbool.h>
#include <stdint.h>

#if defined(__arm__)

#ifdef FTR_BASEPRI

#if defined(__ARM_ARCH_6M__) || defined(__ARM_ARCH_8M_BASE__)
#error "FTR_BASEPRI requires a Cortex-M3 or later. The M0, M0+ and M23 have no BASEPRI register."
#endif

#include "ftr_priority.h"

_Static_assert((FTR_BASEPRI) > 0 && (FTR_BASEPRI) <= 0xFF,
               "FTR_BASEPRI out of range");

FTR_INLINE uint32_t ftr_lock(void) {
  uint32_t basepri;
  __asm volatile("mrs %0, basepri\n\tmsr basepri_max, %1"
#if defined(__ARM_ARCH_7EM__)
                 "\n\tisb" /* Cortex-M7 erratum 837070 */
#endif
                 : "=&r"(basepri)
                 : "r"(FTR_BASEPRI)
                 : "memory");
  return basepri;
}

FTR_INLINE void ftr_unlock(uint32_t basepri) {
  __asm volatile("msr basepri, %0" ::"r"(basepri) : "memory");
}

/* The core ignores the priority bits that it does not implement. */
FTR_INLINE bool ftr_limit_works(void) {
  uint32_t primask, basepri, limit;
  __asm volatile("mrs %0, primask\n\tcpsid i\n\tmrs %1, basepri\n\t"
                 "msr basepri, %3\n\tmrs %2, basepri\n\t"
                 "msr basepri, %1\n\tmsr primask, %0"
                 : "=&r"(primask), "=&r"(basepri), "=&r"(limit)
                 : "r"(FTR_BASEPRI)
                 : "memory");
  return limit == (FTR_BASEPRI);
}

FTR_INLINE bool ftr_may_record(void) {
  uint32_t exception;
  __asm volatile("mrs %0, ipsr" : "=r"(exception));
  return ftr_priority_allows(exception, FTR_BASEPRI);
}

#else

FTR_INLINE uint32_t ftr_lock(void) {
  uint32_t primask;
  __asm volatile("mrs %0, primask\n\tcpsid i" : "=r"(primask)::"memory");
  return primask;
}

FTR_INLINE void ftr_unlock(uint32_t primask) {
  __asm volatile("msr primask, %0" ::"r"(primask) : "memory");
}

FTR_INLINE bool ftr_limit_works(void) { return true; }
FTR_INLINE bool ftr_may_record(void) { return true; }

#endif

FTR_INLINE void ftr_barrier(void) { __asm volatile("dmb" ::: "memory"); }

#else

FTR_INLINE uint32_t ftr_lock(void) { return 0U; }
FTR_INLINE void ftr_unlock(uint32_t primask) { (void)primask; }
FTR_INLINE bool ftr_limit_works(void) { return true; }
FTR_INLINE bool ftr_may_record(void) { return true; }
FTR_INLINE void ftr_barrier(void) { __asm volatile("" ::: "memory"); }

#endif

#define FTR_REG(addr) (*(volatile uint32_t *)(addr))

#if defined(FTR_CUSTOM_TIME) || !defined(__arm__)

FTR_INLINE void ftr_clock_start(void) {}
FTR_INLINE void ftr_clock_tick(void) {}
FTR_INLINE void ftr_clock_resume(uint32_t last) { (void)last; }
FTR_INLINE uint32_t ftr_now(void) { return ftr_time(); }

#elif defined(FTR_SYSTICK_TIME) || defined(__ARM_ARCH_6M__) ||                 \
    defined(__ARM_ARCH_8M_BASE__)

#include "ftr_systick.h"

FTR_INLINE void ftr_clock_start(void) {}
FTR_INLINE void ftr_clock_tick(void) {
  FTR_ASSERT(ftr_may_record());
  uint32_t key = ftr_lock();
  ftr_systick_tick();
  ftr_unlock(key);
}
FTR_INLINE void ftr_clock_resume(uint32_t last) { ftr_systick_resume(last); }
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
FTR_INLINE void ftr_clock_resume(uint32_t last) { (void)last; }
FTR_INLINE uint32_t ftr_now(void) { return FTR_REG(0xE0001004U); }

#endif

#endif /* FTR_PORT_H */
