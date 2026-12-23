/**
 * @file ftr_task.h
 * @brief Task records, called by the RTOS headers
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_TASK_H
#define FTR_TASK_H

#include "ftr.h"

/** @cond */
#ifndef FTR_DISABLE

#ifdef __cplusplus
extern "C" {
#endif

#define FTR_ID_TASK 0x3D00U /* the task number is added */
#define FTR_TASK_NONE 0xFFU
#define FTR_TASK_READY 0x100U

/* the task that was switched out, with FTR_TASK_READY if it can still run */
extern uint32_t ftr_task_last;

/* Return the number of a new task, or 0 when the table is full. */
uint32_t ftr_task_create(const char *name);

void ftr_task_rename(uint32_t task, const char *name);

void ftr_task_delete(uint32_t task);

FTR_INLINE void ftr_task_event(uint32_t kind, uint32_t task, uint32_t value) {
  ftr_write((kind << 30 | FTR_ID_TASK << 16) + (task << 16) + value);
}

FTR_INLINE void ftr_task_out(uint32_t task, int ready) {
  ftr_task_last = ready ? task | FTR_TASK_READY : task;
}

FTR_INLINE void ftr_task_in(uint32_t task) {
  uint32_t last = ftr_task_last;
  if ((last & 0xFFU) != task) {
    ftr_task_event(FTR_KIND_BEGIN, task, last);
  }
}

FTR_INLINE void ftr_task_ready(uint32_t task) {
  ftr_task_event(FTR_KIND_MARK, task, 0U);
}

/* The task can no longer run. Not used for the running task. */
FTR_INLINE void ftr_task_blocked(uint32_t task) {
  ftr_task_event(FTR_KIND_END, task, 0U);
}

FTR_INLINE void ftr_task_notified(uint32_t task) {
  ftr_task_event(FTR_KIND_VALUE, task, 0U);
}

/* The running task is about to wait for a notification. */
FTR_INLINE void ftr_task_waits(uint32_t task) {
  ftr_task_event(FTR_KIND_VALUE, task, 1U);
}

#ifdef __cplusplus
}
#endif

#endif
/** @endcond */

#endif /* FTR_TASK_H */
