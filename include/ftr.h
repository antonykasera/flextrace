/**
 * @file ftr.h
 * @brief Trace events in a RAM buffer that a debugger reads over SEGGER RTT
 *
 * Events can be recorded from thread mode and from interrupts, except NMI and
 * HardFault. When the buffer is full, new events are dropped and the trace
 * records how many were lost. Define `FTR_DISABLE` for the whole build to
 * compile the calls out.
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

#ifndef FTR_ASSERT_FAIL
/**
 * Handler for failed argument checks, a trap by default. Define
 * `FTR_DISABLE_ASSERT` to compile the checks out.
 */
#define FTR_ASSERT_FAIL(file, line) __builtin_trap()
#endif

/** Largest event ID. */
#define FTR_ID_MAX 0x3BFFU

/** @cond */
#define FTR_INLINE static inline __attribute__((always_inline))

#if defined(FTR_DISABLE_ASSERT) || defined(FTR_DISABLE)
#define FTR_ASSERT(cond) ((void)0)
#else
#define FTR_ASSERT(cond)                                                       \
  do {                                                                         \
    if (!(cond)) {                                                             \
      FTR_ASSERT_FAIL(__FILE__, __LINE__);                                     \
    }                                                                          \
  } while (0)
#endif

#define FTR_ID_EXCEPTION 0x3E00U /* the exception number is added */
#define FTR_ID_CONTROL 0x3FFFU
#define FTR_KIND_MARK 0U
#define FTR_KIND_BEGIN 1U
#define FTR_KIND_END 2U
#define FTR_KIND_VALUE 3U

#ifdef __cplusplus
#define FTR_STATIC_ASSERT static_assert
#else
#define FTR_STATIC_ASSERT _Static_assert
#endif

#define FTR_STR_(x) #x
#define FTR_STR(x) FTR_STR_(x)

#if defined(__ELF__) && !defined(FTR_DISABLE)
/* The text goes in a basic asm statement, where % has no special meaning. */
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
 * Used at file scope. The ID is an enumerator, a macro or an integer literal.
 * The text is a string literal without quotation marks or backslashes. It is
 * stored in the ELF file and is not loaded to the target.
 * @{
 */

/** Name an event. */
#define FTR_NAME(id, text) FTR_NOTE(id, text, "", "")

/**
 * Name a value and its unit. Samples are multiplied by scale, a decimal number,
 * for display.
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
 * `FTR_SECTION` must be in non-cacheable memory.
 *
 * @param buf      must stay valid while tracing
 * @param size     bytes, a power of two from 32 to 2^30; holds size / 8 - 1
 *                 events, and later events are dropped, or replace the oldest
 *                 ones if `FTR_KEEP_LATEST` is defined
 * @param clock_hz frequency of the timestamps, above 0; the CPU clock with the
 *                 DWT counter, the SysTick clock with SysTick
 */
void ftr_init(uint32_t *buf, size_t size, uint32_t clock_hz);

/**
 * Stop the trace. Events are discarded until `ftr_start`. Can be called from
 * all handlers, including NMI and HardFault.
 */
void ftr_stop(void);

/** Continue a trace after `ftr_stop`. The events in the buffer are kept. */
void ftr_start(void);

/** @cond */
void ftr_write(uint32_t event);
void ftr_write32(uint32_t event, uint32_t value);
/** @endcond */

/**
 * Count a SysTick interrupt. Must be the first call in `SysTick_Handler` on
 * Armv6-M and Armv8-M Baseline, or when `FTR_SYSTICK_TIME` is defined. It has
 * no effect with other time sources.
 */
void ftr_tick(void);

/**
 * Time source supplied by the application when `FTR_CUSTOM_TIME` is defined. It
 * must count up at a fixed rate and wrap at 2^32. It is called with interrupts
 * masked.
 */
uint32_t ftr_time(void);

#else

FTR_INLINE void ftr_init(uint32_t *buf, size_t size, uint32_t clock_hz) {
  (void)buf;
  (void)size;
  (void)clock_hz;
}

FTR_INLINE void ftr_stop(void) {}

FTR_INLINE void ftr_start(void) {}

FTR_INLINE void ftr_tick(void) {}

FTR_INLINE void ftr_write(uint32_t event) { (void)event; }

FTR_INLINE void ftr_write32(uint32_t event, uint32_t value) {
  (void)event;
  (void)value;
}

#endif

/** @cond */
FTR_INLINE void ftr_event(uint32_t kind, uint32_t id, uint16_t value) {
  FTR_ASSERT(id <= FTR_ID_MAX);
  ftr_write((kind << 30) | (id << 16) | value);
}

FTR_INLINE void ftr_isr_event(uint32_t kind) {
  uint32_t exception = 0U;
#if defined(__arm__) && !defined(FTR_DISABLE)
  __asm volatile("mrs %0, ipsr" : "=r"(exception));
#endif
  ftr_write((kind << 30 | FTR_ID_EXCEPTION << 16) + (exception << 16));
}
/** @endcond */

/** Record a point in time. */
FTR_INLINE void ftr_mark(uint32_t id) { ftr_event(FTR_KIND_MARK, id, 0U); }

/** Record a point in time with an argument, such as an index or a length. */
FTR_INLINE void ftr_mark_arg(uint32_t id, uint16_t arg) {
  ftr_event(FTR_KIND_MARK, id, arg);
}

/** Open a span, closed by `ftr_end` with the same id. */
FTR_INLINE void ftr_begin(uint32_t id) { ftr_event(FTR_KIND_BEGIN, id, 0U); }

/** Open a span with an argument. `ftr_end` closes it. */
FTR_INLINE void ftr_begin_arg(uint32_t id, uint16_t arg) {
  ftr_event(FTR_KIND_BEGIN, id, arg);
}

/** Close the last span opened with this id. */
FTR_INLINE void ftr_end(uint32_t id) { ftr_event(FTR_KIND_END, id, 0U); }

/** Record a sample. */
FTR_INLINE void ftr_value(uint32_t id, int16_t value) {
  ftr_event(FTR_KIND_VALUE, id, (uint16_t)value);
}

/** Record a 32-bit sample. It takes the space of two events in the buffer. */
FTR_INLINE void ftr_value32(uint32_t id, int32_t value) {
  FTR_ASSERT(id <= FTR_ID_MAX);
  ftr_write32((FTR_KIND_VALUE << 30) | (id << 16), (uint32_t)value);
}

/**
 * Open a span for the running interrupt handler. The span is shown under the
 * name of the handler.
 */
FTR_INLINE void ftr_isr_enter(void) { ftr_isr_event(FTR_KIND_BEGIN); }

/** Close the span opened by `ftr_isr_enter` in the same handler. */
FTR_INLINE void ftr_isr_exit(void) { ftr_isr_event(FTR_KIND_END); }

#ifdef __cplusplus
}

namespace ftr {

/** Span that closes at the end of the scope. */
class Span {
public:
  /** Open the span with an optional argument. */
  explicit Span(uint32_t id, uint16_t arg = 0U) : id_(id) {
    ftr_begin_arg(id, arg);
  }
  ~Span() { ftr_end(id_); }

  Span(const Span &) = delete;
  Span &operator=(const Span &) = delete;

private:
  uint32_t id_;
};

} // namespace ftr
#endif

#endif /* FTR_H */
