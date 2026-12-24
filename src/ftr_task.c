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
#include <stdbool.h>
#include <string.h>

#ifndef FTR_TASKS
#define FTR_TASKS 16
#endif

_Static_assert(FTR_TASKS >= 1 && FTR_TASKS < 0xFF, "FTR_TASKS out of range");

/* The recorder reads whole words, which requires the alignment. */
FTR_KEPT_DATA _Alignas(4) char ftr_task_names[FTR_TASKS][FTR_NAME_SIZE];
uint32_t ftr_task_last = FTR_TASK_NONE;

static uint8_t taken[FTR_TASKS];
static uint32_t next;

static bool is_idle(const char *name) {
  static const char idle[] = "idle";
  uint32_t i = 0U;
  while (i < 4U && (name[i] | 0x20) == idle[i]) {
    i++;
  }
  return i == 4U && name[i] == '\0';
}

static uint32_t free_numbers(void) {
  uint32_t n = 0U;
  for (uint32_t i = 0; i < FTR_TASKS; i++) {
    n += taken[i] == 0U;
  }
  return n;
}

/* A task that is created again gets the number that it had. */
static uint32_t take_again(const char *name) {
  uint32_t task = 0U;
  uint32_t key = ftr_lock();
  for (uint32_t i = 0; i < FTR_TASKS && task == 0U; i++) {
    if (taken[i] == 0U && name[0] != '\0' &&
        strncmp(ftr_task_names[i], name, FTR_NAME_SIZE - 1U) == 0) {
      taken[i] = 1U;
      task = i + 1U;
    }
  }
  ftr_unlock(key);
  return task;
}

uint32_t ftr_task_create(const char *name) {
  static bool idle_exists;
  ftr_table_register(&ftr_names[0], ftr_task_names, FTR_TASKS, FTR_ID_TASK);
  bool idle = is_idle(name);
  /* Without a number, the idle task would count as CPU load. */
  if (!idle && !idle_exists && free_numbers() <= 1U) {
    return 0U;
  }
  idle_exists |= idle;
  uint32_t task = take_again(name);
  if (task == 0U) {
    task = ftr_table_take(taken, &next, FTR_TASKS);
  }
  if (task != 0U) {
    ftr_table_keep_name(FTR_ID_TASK + task, ftr_task_names[task - 1U], name,
                        '\0');
  }
  ftr_task_rename(task, name);
  return task;
}

void ftr_task_rename(uint32_t task, const char *name) {
  if (task != 0U && ftr_info.recovered == 0U) {
    ftr_table_name(ftr_task_names[task - 1U], name, FTR_NAME_SIZE);
  }
}

void ftr_task_delete(uint32_t task) {
  if (task != 0U) {
    taken[task - 1U] = 0U;
  }
}

#endif
