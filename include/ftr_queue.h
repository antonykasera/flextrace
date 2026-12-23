/**
 * @file ftr_queue.h
 * @brief Queue records, called by the RTOS headers
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_QUEUE_H
#define FTR_QUEUE_H

#include "ftr.h"

/** @cond */
#ifndef FTR_DISABLE

#ifdef __cplusplus
extern "C" {
#endif

#define FTR_ID_QUEUE 0x3C00U /* the queue number is added */

typedef enum { FTR_QUEUE = 1, FTR_SEMAPHORE, FTR_MUTEX } FTR_QueueType;

/* values of ftr_queue_mark */
#define FTR_QUEUE_WAIT_TAKE 0U
#define FTR_QUEUE_WAIT_ADD 1U
#define FTR_QUEUE_FULL 2U

/* Return the number of a new queue, or 0 when the table is full. */
uint32_t ftr_queue_create(FTR_QueueType type);

void ftr_queue_rename(uint32_t queue, const char *name);

void ftr_queue_delete(uint32_t queue);

/* A queue without a number is not recorded. */
FTR_INLINE void ftr_queue_event(uint32_t kind, uint32_t queue, uint32_t value) {
  if (queue != 0U) {
    ftr_write((kind << 30 | FTR_ID_QUEUE << 16) + (queue << 16) +
              (value < 0xFFFFU ? value : 0xFFFFU));
  }
}

/* The count is the number of items before the call. It stays the same when the
 * item in a full queue is overwritten. */
FTR_INLINE void ftr_queue_added(uint32_t queue, uint32_t count,
                                uint32_t length) {
  ftr_queue_event(FTR_KIND_BEGIN, queue, count < length ? count + 1U : count);
}

FTR_INLINE void ftr_queue_taken(uint32_t queue, uint32_t count) {
  ftr_queue_event(FTR_KIND_END, queue, count - 1U);
}

FTR_INLINE void ftr_queue_mark(uint32_t queue, uint32_t value) {
  ftr_queue_event(FTR_KIND_MARK, queue, value);
}

#ifdef __cplusplus
}
#endif

#endif
/** @endcond */

#endif /* FTR_QUEUE_H */
