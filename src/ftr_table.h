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

static inline void ftr_table_register(FTR_Names *table,
                                      char (*entries)[FTR_NAME_SIZE],
                                      uint32_t count, uint32_t id) {
#ifdef FTR_NOINIT_SECTION
  /* The names are random after power-up, and the host would list them. */
  if (table->count == 0U && ftr_info.recovered == 0U) {
    memset(entries, 0, count * FTR_NAME_SIZE);
  }
#endif
  table->entries = entries;
  table->count = count;
  table->id = id;
}

static inline void ftr_table_name(char *to, const char *name, uint32_t size) {
  for (uint32_t i = 0; i < size; i++) {
    to[i] = i + 1U < size ? *name : '\0';
    name += *name != '\0';
  }
}

/* Write the old entry to the trace if its number gets another name or type. */
static inline void ftr_table_keep_name(uint32_t id, const char *entry,
                                       const char *name, char type) {
  if (entry[0] == '\0' && entry[FTR_NAME_SIZE - 1U] == '\0') {
    return;
  }
  if (strncmp(entry, name, FTR_NAME_SIZE - 1U) != 0 ||
      entry[FTR_NAME_SIZE - 1U] != type) {
    ftr_write_name(id, entry);
  }
}

#endif /* FTR_TABLE_H */
