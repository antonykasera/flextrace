/**
 * @file ftr_task.c
 * @brief Numbers and names of the tasks of an RTOS
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr_task.h"

#ifndef FTR_DISABLE

#include "ftr_rtt.h"
#include "ftr_table.h"

#ifndef FTR_TASKS
#define FTR_TASKS 16
#endif

_Static_assert(FTR_TASKS >= 1 && FTR_TASKS < 0xFF, "FTR_TASKS out of range");

/* The recorder reads whole words, which requires the alignment. */
FTR_KEPT_DATA _Alignas(4) char ftr_task_names[FTR_TASKS][FTR_TASK_NAME];
uint32_t ftr_task_last = FTR_TASK_NONE;

static uint8_t taken[FTR_TASKS];
static uint32_t next;
static uint8_t cleared;

uint32_t ftr_task_create(const char *name) {
  ftr_table_clear(&cleared, ftr_task_names[0], sizeof ftr_task_names);
  uint32_t task = ftr_table_take(taken, &next, FTR_TASKS);
  ftr_task_rename(task, name);
  return task;
}

void ftr_task_rename(uint32_t task, const char *name) {
  if (task != 0U && ftr_info.recovered == 0U) {
    ftr_table_name(ftr_task_names[task - 1U], name, FTR_TASK_NAME);
  }
}

void ftr_task_delete(uint32_t task) {
  if (task != 0U) {
    taken[task - 1U] = 0U;
  }
}

#endif
