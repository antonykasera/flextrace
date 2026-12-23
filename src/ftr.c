/**
 * @file ftr.c
 * @brief Writes trace events to an RTT up-buffer
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"

#ifndef FTR_DISABLE

#include "ftr_port.h"
#include "ftr_rtt.h"
#include <string.h>

#define EVENT_SIZE 8U
#define EVENT_LOST ((FTR_KIND_MARK << 30) | (FTR_ID_CONTROL << 16))
#define EVENT_UPPER ((FTR_KIND_VALUE << 30) | (FTR_ID_CONTROL << 16))

#if defined(__arm__)
_Static_assert(sizeof(FTR_Rtt) == 48U, "RTT control block layout");
#endif

/* without "used", -flto removes ftr_info */
#ifdef FTR_SECTION
#define PROBE_DATA __attribute__((used, section(FTR_SECTION)))
#else
#define PROBE_DATA __attribute__((used))
#endif

PROBE_DATA FTR_Rtt ftr_rtt;
PROBE_DATA FTR_Info ftr_info;

static uint32_t mask; /* size - 1, or 0 (no room) before ftr_init */
static uint32_t lost;

void ftr_init(uint32_t *buf, size_t size, uint32_t clock_hz) {
  FTR_ASSERT(buf != NULL);
  FTR_ASSERT(size >= 32U && size <= (1UL << 30) && (size & (size - 1U)) == 0U);
  FTR_ASSERT(clock_hz != 0U);
  uint32_t key = ftr_lock();
  ftr_clock_start();
  /* a debugger ignores the block while the ID is missing */
  memset(&ftr_rtt, 0, sizeof ftr_rtt);
  ftr_barrier();
  ftr_rtt.n_up = 1;
  ftr_rtt.up.name = "flextrace";
  ftr_rtt.up.buf = buf;
  ftr_rtt.up.size = (uint32_t)size;
  mask = (uint32_t)size - 1U;
  lost = 0U;
  ftr_info.magic = FTR_INFO_MAGIC;
  ftr_info.format = FTR_FORMAT;
  ftr_info.clock_hz = clock_hz;
  ftr_barrier();
  memcpy(ftr_rtt.id, "SEGGER RTT", 10U);
  ftr_unlock(key);
}

void ftr_tick(void) { ftr_clock_tick(); }

static uint32_t put(uint32_t wr, uint32_t time, uint32_t event) {
  uint32_t *e = &ftr_rtt.up.buf[wr / 4U];
  e[0] = time;
  e[1] = event;
  return (wr + EVENT_SIZE) & mask;
}

/* upper is the first record of a 32-bit sample, and 0 for other events */
FTR_INLINE void write_event(uint32_t upper, uint32_t event) {
  uint32_t extra = upper != 0U ? EVENT_SIZE : 0U;
  uint32_t key = ftr_lock();
  uint32_t wr = ftr_rtt.up.wr;
  uint32_t room = (ftr_rtt.up.rd - wr - 1U) & mask;
  if (room < (lost != 0U ? 2U * EVENT_SIZE : EVENT_SIZE) + extra) {
    lost += lost != UINT32_MAX;
  } else {
    uint32_t now = ftr_now();
    if (lost != 0U) {
      wr = put(wr, now, EVENT_LOST | (lost < 0xFFFFU ? lost : 0xFFFFU));
      lost = 0U;
    }
    if (upper != 0U) {
      wr = put(wr, now, upper);
    }
    wr = put(wr, now, event);
    ftr_barrier(); /* the event must be in RAM before the offset */
    ftr_rtt.up.wr = wr;
  }
  ftr_unlock(key);
}

void ftr_write(uint32_t event) { write_event(0U, event); }

void ftr_write32(uint32_t event, uint32_t value) {
  write_event(EVENT_UPPER | (value >> 16), event | (value & 0xFFFFU));
}

#endif
