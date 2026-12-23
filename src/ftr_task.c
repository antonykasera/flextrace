/**
 * @file ftr_task.c
 * @brief Numbers and names of the tasks of an RTOS
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr_task.h"

#ifndef FTR_DISABLE

#include "ftr_port.h"
#include "ftr_rtt.h"

#ifndef FTR_TASKS
#define FTR_TASKS 16
#endif

_Static_assert(FTR_TASKS >= 1 && FTR_TASKS < 0xFF, "FTR_TASKS out of range");

/* The recorder reads whole words, which requires the alignment. */
FTR_PROBE_DATA _Alignas(4) char ftr_task_names[FTR_TASKS][FTR_TASK_NAME];
uint32_t ftr_task_last = FTR_TASK_NONE;

static uint8_t taken[FTR_TASKS];
static uint32_t next;

/* The search starts after the last number given out, which delays the reuse of
 * a number that is still in the trace. */
static uint32_t take(void) {
  uint32_t slot = next;
  for (uint32_t i = 0; i < FTR_TASKS; i++) {
    uint32_t after = slot + 1U < FTR_TASKS ? slot + 1U : 0U;
    if (taken[slot] == 0U) {
      taken[slot] = 1U;
      next = after;
      return slot + 1U;
    }
    slot = after;
  }
  return 0U;
}

uint32_t ftr_task_create(const char *name) {
  uint32_t key = ftr_lock();
  uint32_t task = take();
  ftr_unlock(key);
  ftr_task_rename(task, name);
  return task;
}

void ftr_task_rename(uint32_t task, const char *name) {
  if (task != 0U) {
    char *to = ftr_task_names[task - 1U];
    for (uint32_t i = 0; i < FTR_TASK_NAME; i++) {
      to[i] = i + 1U < FTR_TASK_NAME ? *name : '\0';
      name += *name != '\0';
    }
  }
}

void ftr_task_delete(uint32_t task) {
  if (task != 0U) {
    taken[task - 1U] = 0U;
  }
}

#endif
