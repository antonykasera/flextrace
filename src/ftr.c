/**
 * @file ftr.c
 * @brief Event ring behind an RTT up-buffer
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
#define EVENT_LOST ((FTR_KIND_MARK << 30) | ((FTR_ID_MAX + 1U) << 16))

#if defined(__arm__)
_Static_assert(sizeof(FTR_Rtt) == 48U, "RTT control block layout");
#endif

FTR_Rtt ftr_rtt;

static uint32_t mask; /* size - 1; 0 before ftr_init, which leaves no room */
static uint32_t lost;

void ftr_init(uint32_t *buf, size_t size) {
  FTR_ASSERT(buf != NULL);
  FTR_ASSERT(size >= 32U && size <= (1UL << 30) && (size & (size - 1U)) == 0U);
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
  ftr_barrier();
  memcpy(ftr_rtt.id, "SEGGER RTT", 10U);
  ftr_unlock(key);
}

static uint32_t put(uint32_t wr, uint32_t time, uint32_t event) {
  uint32_t *e = &ftr_rtt.up.buf[wr / 4U];
  e[0] = time;
  e[1] = event;
  return (wr + EVENT_SIZE) & mask;
}

void ftr_write(uint32_t event) {
  uint32_t key = ftr_lock();
  uint32_t wr = ftr_rtt.up.wr;
  uint32_t room = (ftr_rtt.up.rd - wr - 1U) & mask;
  if (room < (lost != 0U ? 2U * EVENT_SIZE : EVENT_SIZE)) {
    lost += lost != UINT32_MAX;
  } else {
    uint32_t now = ftr_now();
    if (lost != 0U) {
      wr = put(wr, now, EVENT_LOST | (lost < 0xFFFFU ? lost : 0xFFFFU));
      lost = 0U;
    }
    wr = put(wr, now, event);
    ftr_barrier(); /* the event reaches RAM before the offset */
    ftr_rtt.up.wr = wr;
  }
  ftr_unlock(key);
}

#endif
