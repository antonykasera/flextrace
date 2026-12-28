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

#define RTT_ID "SEGGER RTT"
#define EVENT_SIZE 8U
#define EVENT_LOST ((FTR_KIND_MARK << 30) | (FTR_ID_CONTROL << 16))
#define EVENT_START ((FTR_KIND_BEGIN << 30) | (FTR_ID_CONTROL << 16))
#define EVENT_NAME ((FTR_KIND_END << 30) | (FTR_ID_CONTROL << 16))
#define EVENT_UPPER ((FTR_KIND_VALUE << 30) | (FTR_ID_CONTROL << 16))
#define EVENT_OLD_CLOCK ((FTR_KIND_END << 30) | (FTR_ID_CLOCK << 16))
#define EVENT_NEW_CLOCK ((FTR_KIND_BEGIN << 30) | (FTR_ID_CLOCK << 16))
#define CLOCK_SIZE (4U * EVENT_SIZE)

#if defined(__arm__)
_Static_assert(sizeof(FTR_Rtt) == 48U, "RTT control block layout");
#endif

FTR_KEPT_DATA FTR_Rtt ftr_rtt;
/* The startup code must clear ftr_info, because its mask enables the writer. */
FTR_PROBE_DATA FTR_Info ftr_info;
FTR_Names ftr_names[2];

static uint32_t clock;
/* set while a clock change is not recorded yet. The linker can drop write_clock
   from programs that do not call ftr_clock. */
static void (*write_change)(void);
static FTR_KEPT_DATA uint32_t changed_clock; /* 0 without a clock change */

#ifndef FTR_KEEP_LATEST
static uint32_t lost;
#endif

static void set_info(uint32_t clock_hz, uint32_t mask, uint32_t recovered) {
  ftr_info.format = FTR_FORMAT;
  ftr_info.clock_hz = clock_hz;
  ftr_info.mask = mask;
  ftr_info.recovered = recovered;
  ftr_barrier();
  ftr_info.magic = FTR_INFO_MAGIC;
}

void ftr_init(uint32_t *buf, size_t size, uint32_t clock_hz) {
  FTR_ASSERT(buf != NULL);
  FTR_ASSERT(size >= 32U && size <= (1UL << 30) && (size & (size - 1U)) == 0U);
  FTR_ASSERT(clock_hz != 0U);
  FTR_ASSERT(ftr_limit_works());
  uint32_t key = ftr_lock();
  ftr_clock_start();
  buf[size / 4U - 1U] = 0U; /* the recorder also reads the previous event */
  /* a debugger ignores the block while the ID is missing */
  memset(&ftr_rtt, 0, sizeof ftr_rtt);
  ftr_barrier();
  ftr_rtt.n_up = 1;
  ftr_rtt.up.name = "flextrace";
  ftr_rtt.up.buf = buf;
  ftr_rtt.up.size = (uint32_t)size;
#ifndef FTR_KEEP_LATEST
  lost = 0U;
#endif
  write_change = NULL;
  changed_clock = 0U;
  set_info(clock_hz, (uint32_t)size - 1U, 0U);
  ftr_barrier();
  memcpy(ftr_rtt.id, RTT_ID, sizeof RTT_ID);
  ftr_unlock(key);
}

bool ftr_recover(uint32_t *buf, size_t size, uint32_t clock_hz) {
  uint32_t wr = ftr_rtt.up.wr;
  uint32_t rd = ftr_rtt.up.rd;
  if (memcmp(ftr_rtt.id, RTT_ID, sizeof RTT_ID) != 0 || ftr_rtt.up.buf != buf ||
      ftr_rtt.up.size != size || wr >= size || rd >= size || wr == rd) {
    return false;
  }
  set_info(changed_clock != 0U ? changed_clock : clock_hz, 0U, 1U);
  if (changed_clock != 0U) {
    ftr_info.format = FTR_FORMAT_CLOCK;
  }
  return true;
}

void ftr_tick(void) { ftr_clock_tick(); }

static uint32_t put(uint32_t mask, uint32_t wr, uint32_t time, uint32_t event) {
  uint32_t *e = &ftr_rtt.up.buf[wr / 4U];
  uint32_t next = (wr + EVENT_SIZE) & mask;
#ifdef FTR_KEEP_LATEST
  if (next == ftr_rtt.up.rd) {
    ftr_rtt.up.rd = (next + EVENT_SIZE) & mask;
  }
#endif
  e[0] = time;
  e[1] = event;
  return next;
}

#ifndef FTR_KEEP_LATEST
/* out of line, because it would make the normal case slower */
static __attribute__((noinline, cold)) void
write_after_loss(uint32_t upper, uint32_t event, uint32_t key) {
  uint32_t mask = ftr_info.mask;
  uint32_t wr = ftr_rtt.up.wr;
  uint32_t room = (ftr_rtt.up.rd - wr - 1U) & mask;
  if (room < (upper != 0U ? 3U : 2U) * EVENT_SIZE +
                 (write_change != NULL ? CLOCK_SIZE : 0U)) {
    if (mask != 0U) {
      lost += lost != UINT32_MAX;
    }
  } else {
    uint32_t now = ftr_now();
    wr = put(mask, wr, now, EVENT_LOST | (lost < 0xFFFFU ? lost : 0xFFFFU));
    lost = 0U;
    if (write_change != NULL) {
      ftr_barrier();
      ftr_rtt.up.wr = wr;
      write_change();
      wr = ftr_rtt.up.wr;
      now = ftr_now();
    }
    if (upper != 0U) {
      wr = put(mask, wr, now, upper);
    }
    wr = put(mask, wr, now, event);
    ftr_barrier();
    ftr_rtt.up.wr = wr;
  }
  ftr_unlock(key);
}
#endif

/* upper is 0 except for 32-bit samples */
FTR_INLINE void write_event(uint32_t upper, uint32_t event) {
  FTR_ASSERT(ftr_may_record());
  uint32_t key = ftr_lock();
  uint32_t mask = ftr_info.mask;
  uint32_t wr = ftr_rtt.up.wr;
#ifdef FTR_KEEP_LATEST
  if (mask != 0U) {
    uint32_t now = ftr_now();
#else
  uint32_t extra = upper != 0U ? EVENT_SIZE : 0U;
  uint32_t room = (ftr_rtt.up.rd - wr - 1U) & mask;
  if (room < EVENT_SIZE + extra) {
    if (mask != 0U) {
      lost += lost != UINT32_MAX;
    }
  } else if (lost != 0U) {
    write_after_loss(upper, event, key);
    return;
  } else {
    uint32_t now = ftr_now();
#endif
    if (upper != 0U) {
      wr = put(mask, wr, now, upper);
    }
    wr = put(mask, wr, now, event);
    ftr_barrier(); /* the event must be in RAM before the offset */
    ftr_rtt.up.wr = wr;
  }
  ftr_unlock(key);
}

void ftr_write(uint32_t event) { write_event(0U, event); }

void ftr_write32(uint32_t event, uint32_t value) {
  write_event(EVENT_UPPER | (value >> 16), event | (value & 0xFFFFU));
}

void ftr_write_name(uint32_t id, const char *entry) {
  uint32_t key = ftr_lock();
  ftr_write(EVENT_NAME | id);
  for (uint32_t i = 0; i < FTR_NAME_SIZE; i += 2U) {
    ftr_write(EVENT_NAME | (uint32_t)(uint8_t)entry[i] |
              (uint32_t)(uint8_t)entry[i + 1U] << 8);
  }
  ftr_unlock(key);
}

size_t ftr_read(void *dst, size_t size) {
  FTR_ASSERT(dst != NULL);
  if (ftr_info.magic == 0U) {
    return 0U;
  }
#ifdef FTR_KEEP_LATEST
  FTR_ASSERT(ftr_info.mask == 0U);
#endif
  uint32_t mask = ftr_rtt.up.size - 1U;
  /* a debugger can leave the offset inside an event */
  uint32_t rd = (ftr_rtt.up.rd + EVENT_SIZE - 1U) & ~(EVENT_SIZE - 1U) & mask;
  uint32_t wr = ftr_rtt.up.wr;
  size_t n = 0U;
  ftr_barrier();
  for (; rd != wr && size - n >= EVENT_SIZE; n += EVENT_SIZE) {
    /* with -ffreestanding, memcpy would be a call */
    __builtin_memcpy((char *)dst + n, &ftr_rtt.up.buf[rd / 4U], EVENT_SIZE);
    rd = (rd + EVENT_SIZE) & mask;
  }
  ftr_barrier();
  ftr_rtt.up.rd = rd;
  return n;
}

void ftr_stop(void) { ftr_info.mask = 0U; }

static void write_clock(void) {
  uint32_t mask = ftr_info.mask;
  uint32_t wr = ftr_rtt.up.wr;
  if (mask == 0U) {
    return;
  }
#ifndef FTR_KEEP_LATEST
  if (lost != 0U || ((ftr_rtt.up.rd - wr - 1U) & mask) < CLOCK_SIZE) {
    lost += lost == 0U; /* the next event that fits also records the clock */
    return;
  }
#endif
  uint32_t now = ftr_now();
  uint32_t clock_hz = ftr_info.clock_hz;
  uint32_t event = EVENT_OLD_CLOCK;
  for (uint32_t i = 0; i < 2U; i++) {
    wr = put(mask, wr, now, EVENT_UPPER | clock_hz >> 16);
    wr = put(mask, wr, now, event | (clock_hz & 0xFFFFU));
    clock_hz = clock;
    event = EVENT_NEW_CLOCK;
  }
  ftr_info.format = FTR_FORMAT_CLOCK;
  ftr_info.clock_hz = changed_clock = clock;
  write_change = NULL;
  ftr_barrier();
  ftr_rtt.up.wr = wr;
}

void ftr_clock(uint32_t clock_hz) {
  FTR_ASSERT(clock_hz != 0U);
  FTR_ASSERT(ftr_rtt.up.size >= 2U * CLOCK_SIZE);
  FTR_ASSERT(ftr_may_record());
  uint32_t key = ftr_lock();
  uint32_t last = (ftr_rtt.up.wr - EVENT_SIZE) & (ftr_rtt.up.size - 1U);
  ftr_clock_resume(ftr_rtt.up.buf[last / 4U]);
  clock = clock_hz;
  write_change = NULL;
  if (clock_hz != ftr_info.clock_hz) {
    write_change = write_clock;
    write_clock();
  }
  ftr_unlock(key);
}

void ftr_start(void) {
  uint32_t key = ftr_lock();
  if (ftr_info.mask == 0U && ftr_info.magic != 0U && ftr_info.recovered == 0U) {
    ftr_info.mask = ftr_rtt.up.size - 1U;
    if (write_change != NULL) {
      write_change();
    }
    ftr_write(EVENT_START);
  }
  ftr_unlock(key);
}

#endif
