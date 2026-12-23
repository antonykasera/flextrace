/**
 * @file ftr.h
 * @brief Timestamped trace events in a RAM ring, read over SEGGER RTT
 *
 * Events are 8 bytes. They can be recorded from thread mode and from
 * interrupts, except NMI and HardFault, which PRIMASK does not mask. When the
 * ring is full, new events are dropped, and the trace records how many were
 * lost. Define `FTR_DISABLE` for the whole build to compile the calls out.
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_H
#define FTR_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/** static inline with the always_inline attribute. */
#define FTR_INLINE static inline __attribute__((always_inline))

/**
 * @name Asserts
 * Programmer errors trap. Define `FTR_ASSERT_FAIL` to report them instead, or
 * `FTR_DISABLE_ASSERT` to compile the checks out.
 * @{
 */

#ifndef FTR_ASSERT_FAIL
/** Called on a failed assert; traps unless defined first. */
#define FTR_ASSERT_FAIL(file, line) __builtin_trap()
#endif
#if defined(FTR_DISABLE_ASSERT) || defined(FTR_DISABLE)
/** Calls `FTR_ASSERT_FAIL` when cond is false. */
#define FTR_ASSERT(cond) ((void)0)
#else
/** Calls `FTR_ASSERT_FAIL` when cond is false. */
#define FTR_ASSERT(cond)                                                       \
  do {                                                                         \
    if (!(cond)) {                                                             \
      FTR_ASSERT_FAIL(__FILE__, __LINE__);                                     \
    }                                                                          \
  } while (0)
#endif

/** @} */

/** Largest event ID; the format reserves the IDs above it. */
#define FTR_ID_MAX 0x3CFFU

/** @cond */
#define FTR_ID_CONTROL 0x3FFFU
#define FTR_KIND_MARK 0U
#define FTR_KIND_BEGIN 1U
#define FTR_KIND_END 2U
#define FTR_KIND_VALUE 3U
/** @endcond */

/** @cond */
#ifdef __cplusplus
#define FTR_STATIC_ASSERT static_assert
#else
#define FTR_STATIC_ASSERT _Static_assert
#endif

#define FTR_STR_(x) #x
#define FTR_STR(x) FTR_STR_(x)

#if defined(__ELF__) && !defined(FTR_DISABLE)
/* "i" needs extended asm, which would read a % in the text as an operand */
#define FTR_NOTE(id, text, unit, scale)                                        \
  __attribute__((used, section(".text.ftr_name"))) static void ftr_name_##id(  \
      void) {                                                                  \
    __asm volatile(".pushsection .ftr_names,\"\",%%note\n\t"                   \
                   ".balign 4\n\t.4byte 4, 2f-1f, 1\n\t.asciz \"FTR\"\n"       \
                   "1:\t.4byte %c0\n\t.popsection" ::"i"(id));                 \
    __asm volatile(".pushsection .ftr_names,\"\",%note\n\t"                    \
                   ".asciz \"" text "\"\n\t.asciz \"" unit "\"\n\t"            \
                   ".asciz \"" scale "\"\n2:\t.balign 4\n\t.popsection");      \
  }                                                                            \
  FTR_STATIC_ASSERT((uint32_t)(id) <= FTR_ID_MAX, "event ID above FTR_ID_MAX")
#else
#define FTR_NOTE(id, text, unit, scale)                                        \
  FTR_STATIC_ASSERT((uint32_t)(id) <= FTR_ID_MAX, "event ID above FTR_ID_MAX")
#endif
/** @endcond */

/**
 * @name Event names
 * Placed at file scope. The text goes to a section of the ELF file that is not
 * loaded to the target. It must be a string literal without quotation marks or
 * backslashes.
 * @{
 */

/** Name an event; id is an enumerator, a macro or an integer literal. */
#define FTR_NAME(id, text) FTR_NOTE(id, text, "", "")

/**
 * Name a value, with its unit and the decimal number that converts a sample to
 * that unit.
 */
#define FTR_COUNTER(id, text, unit, scale)                                     \
  FTR_NOTE(id, text, unit, FTR_STR(scale))

/** @} */

#ifndef FTR_DISABLE

/**
 * Start an empty trace. Events recorded before the first call are discarded.
 *
 * On Armv7-M and Armv8-M Mainline this also starts the DWT cycle counter,
 * without resetting it. On a core with a data cache, buf and the section
 * `FTR_SECTION` must be in non-cacheable memory. A debugger reads past the
 * cache.
 *
 * @param buf      storage; must stay valid while tracing
 * @param size     bytes, a power of two from 32 to 2^30; holds size / 8 - 1
 *                 events
 * @param clock_hz frequency of the timestamps, above 0; the CPU clock with the
 *                 DWT counter, the SysTick clock with SysTick
 */
void ftr_init(uint32_t *buf, size_t size, uint32_t clock_hz);

/** @cond */
void ftr_write(uint32_t event);
/** @endcond */

/**
 * Count a SysTick interrupt. Called first in `SysTick_Handler` when timestamps
 * come from SysTick, which is the source on Armv6-M and Armv8-M Baseline, or
 * with `FTR_SYSTICK_TIME` defined. It has no effect with other sources.
 */
void ftr_tick(void);

/**
 * Supplied by the application when `FTR_CUSTOM_TIME` is defined. It returns a
 * count that rises at a fixed rate and wraps at 2^32, and it runs with
 * interrupts masked.
 */
uint32_t ftr_time(void);

#else

FTR_INLINE void ftr_init(uint32_t *buf, size_t size, uint32_t clock_hz) {
  (void)buf;
  (void)size;
  (void)clock_hz;
}

FTR_INLINE void ftr_tick(void) {}

FTR_INLINE void ftr_write(uint32_t event) { (void)event; }

#endif

/** @cond */
FTR_INLINE void ftr_event(uint32_t kind, uint32_t id, uint16_t value) {
  FTR_ASSERT(id <= FTR_ID_MAX);
  ftr_write((kind << 30) | (id << 16) | value);
}
/** @endcond */

/** Record a point in time. */
FTR_INLINE void ftr_mark(uint32_t id) { ftr_event(FTR_KIND_MARK, id, 0U); }

/** Open a span; the matching `ftr_end` has the same id. */
FTR_INLINE void ftr_begin(uint32_t id) { ftr_event(FTR_KIND_BEGIN, id, 0U); }

/** Close the span opened last with this id. */
FTR_INLINE void ftr_end(uint32_t id) { ftr_event(FTR_KIND_END, id, 0U); }

/** Record a sample of a signal. */
FTR_INLINE void ftr_value(uint32_t id, int16_t value) {
  ftr_event(FTR_KIND_VALUE, id, (uint16_t)value);
}

#ifdef __cplusplus
}
#endif

#endif /* FTR_H */
