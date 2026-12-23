/**
 * @file ftr_table.h
 * @brief Numbers and names for the objects of an RTOS
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_TABLE_H
#define FTR_TABLE_H

#include "ftr.h"
#include "ftr_port.h"
#include "ftr_rtt.h"
#include <string.h>

/* Starting after the last number delays the reuse of a number. */
static inline uint32_t ftr_table_take(uint8_t *taken, uint32_t *next,
                                      uint32_t count) {
  uint32_t number = 0U;
  uint32_t key = ftr_lock();
  uint32_t slot = *next;
  for (uint32_t i = 0; i < count && number == 0U; i++) {
    uint32_t after = slot + 1U < count ? slot + 1U : 0U;
    if (taken[slot] == 0U) {
      taken[slot] = 1U;
      *next = after;
      number = slot + 1U;
    }
    slot = after;
  }
  ftr_unlock(key);
  return number;
}

/* The names are random after power-up, and the host would list them. */
static inline void ftr_table_clear(uint8_t *cleared, char *names, size_t size) {
#ifdef FTR_NOINIT_SECTION
  if (*cleared == 0U && ftr_info.recovered == 0U) {
    *cleared = 1U;
    memset(names, 0, size);
  }
#else
  (void)cleared;
  (void)names;
  (void)size;
#endif
}

static inline void ftr_table_name(char *to, const char *name, uint32_t size) {
  for (uint32_t i = 0; i < size; i++) {
    to[i] = i + 1U < size ? *name : '\0';
    name += *name != '\0';
  }
}

#endif /* FTR_TABLE_H */
