/**
 * @file ftr.h
 * @brief Trace events in a RAM buffer that a debugger reads over SEGGER RTT
 *
 * Events can be recorded from thread mode and from interrupts, except NMI,
 * HardFault and interrupts above `FTR_BASEPRI`. Define `FTR_DISABLE` for the
 * whole build to compile the calls out.
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_H
#define FTR_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#ifndef FTR_ASSERT_FAIL
/** Handler for failed argument checks, a trap by default. */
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

#define FTR_ID_EXCEPTION 0x3E00U
#define FTR_ID_CLOCK 0x3FFEU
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
 * Used at file scope. The text is a string literal without quotation marks or
 * backslashes.
 * @{
 */

/** Name an event. */
#define FTR_NAME(id, text) FTR_NOTE(id, text, "", "")

/** Name a value and its unit. Samples are shown multiplied by scale. */
#define FTR_COUNTER(id, text, unit, scale)                                     \
  FTR_NOTE(id, text, unit, FTR_STR(scale))

/** @} */

#ifndef FTR_DISABLE

/**
 * Start an empty trace. On a core with a data cache, buf and the section
 * `FTR_SECTION` must be in non-cacheable memory.
 *
 * @param buf      must stay valid while tracing
 * @param size     bytes, a power of two from 32 to 2^30
 * @param clock_hz frequency of the timestamps, above 0
 */
void ftr_init(uint32_t *buf, size_t size, uint32_t clock_hz);

/**
 * Return true if buf holds events from before a reset. They stay in the buffer
 * for the debugger until `ftr_init` starts a new trace. Must be called before
 * the first task is created.
 *
 * @param buf      in memory that the startup code does not clear
 * @param size     same as before the reset
 * @param clock_hz same as in `ftr_init`
 */
bool ftr_recover(uint32_t *buf, size_t size, uint32_t clock_hz);

/**
 * Move up to size bytes of whole events from the buffer to dst, and return the
 * number of bytes. Must not be used while a debugger reads the buffer. With
 * `FTR_KEEP_LATEST`, the trace must be stopped.
 */
size_t ftr_read(void *dst, size_t size);

/** Stop the trace. NMI and HardFault handlers can also call it. */
void ftr_stop(void);

/** Continue a stopped trace. */
void ftr_start(void);

/**
 * Record a new frequency of the timestamps. Must be called right after the
 * change. The buffer must have at least 64 bytes.
 */
void ftr_clock(uint32_t clock_hz);

/** @cond */
void ftr_write(uint32_t event);
void ftr_write32(uint32_t event, uint32_t value);
/** @endcond */

/**
 * Count a SysTick interrupt. Must be the first call in `SysTick_Handler` if the
 * timestamps come from SysTick.
 */
void ftr_tick(void);

/**
 * Time source of the application for `FTR_CUSTOM_TIME`. It counts up, wraps at
 * 2^32 and is called with interrupts masked.
 */
uint32_t ftr_time(void);

#else

FTR_INLINE void ftr_init(uint32_t *buf, size_t size, uint32_t clock_hz) {
  (void)buf;
  (void)size;
  (void)clock_hz;
}

FTR_INLINE bool ftr_recover(uint32_t *buf, size_t size, uint32_t clock_hz) {
  (void)buf;
  (void)size;
  (void)clock_hz;
  return false;
}

FTR_INLINE size_t ftr_read(void *dst, size_t size) {
  (void)dst;
  (void)size;
  return 0U;
}

FTR_INLINE void ftr_stop(void) {}

FTR_INLINE void ftr_start(void) {}

FTR_INLINE void ftr_clock(uint32_t clock_hz) { (void)clock_hz; }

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

/** Record a point in time with an argument. */
FTR_INLINE void ftr_mark_arg(uint32_t id, uint16_t arg) {
  ftr_event(FTR_KIND_MARK, id, arg);
}

/** Open a span, closed by `ftr_end` with the same id. */
FTR_INLINE void ftr_begin(uint32_t id) { ftr_event(FTR_KIND_BEGIN, id, 0U); }

/** Open a span with an argument. */
FTR_INLINE void ftr_begin_arg(uint32_t id, uint16_t arg) {
  ftr_event(FTR_KIND_BEGIN, id, arg);
}

/** Close the last span opened with this id. */
FTR_INLINE void ftr_end(uint32_t id) { ftr_event(FTR_KIND_END, id, 0U); }

/** Record a 32-bit sample. It takes the space of two events in the buffer. */
FTR_INLINE void ftr_value32(uint32_t id, int32_t value) {
  FTR_ASSERT(id <= FTR_ID_MAX);
  ftr_write32((FTR_KIND_VALUE << 30) | (id << 16), (uint32_t)value);
}

/** Record a sample. It takes the space of two events if it exceeds 16 bits. */
FTR_INLINE void ftr_value(uint32_t id, int32_t value) {
  if ((uint32_t)value + 0x8000U <= 0xFFFFU) {
    ftr_event(FTR_KIND_VALUE, id, (uint16_t)value);
  } else {
    ftr_value32(id, value);
  }
}

/** Open a span named after the running interrupt handler. */
FTR_INLINE void ftr_isr_enter(void) { ftr_isr_event(FTR_KIND_BEGIN); }

/** Close the span opened by `ftr_isr_enter`. */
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
