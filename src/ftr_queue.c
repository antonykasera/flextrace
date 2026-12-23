/**
 * @file ftr_queue.c
 * @brief Numbers, names and types of the queues of an RTOS
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr_queue.h"

#ifndef FTR_DISABLE

#include "ftr_rtt.h"
#include "ftr_table.h"

#ifndef FTR_QUEUES
#define FTR_QUEUES 16
#endif

_Static_assert(FTR_QUEUES >= 1 && FTR_QUEUES <= 0xFF,
               "FTR_QUEUES out of range");

#define TYPE (FTR_QUEUE_NAME - 1U)

FTR_KEPT_DATA _Alignas(4) char ftr_queue_names[FTR_QUEUES][FTR_QUEUE_NAME];

static uint8_t taken[FTR_QUEUES];
static uint32_t next;
static uint8_t cleared;

uint32_t ftr_queue_create(FTR_QueueType type) {
  ftr_table_clear(&cleared, ftr_queue_names[0], sizeof ftr_queue_names);
  uint32_t queue = ftr_table_take(taken, &next, FTR_QUEUES);
  ftr_queue_rename(queue, "");
  if (queue != 0U && ftr_info.recovered == 0U) {
    ftr_queue_names[queue - 1U][TYPE] = (char)type;
  }
  return queue;
}

void ftr_queue_rename(uint32_t queue, const char *name) {
  if (queue != 0U && ftr_info.recovered == 0U) {
    ftr_table_name(ftr_queue_names[queue - 1U], name, TYPE);
  }
}

void ftr_queue_delete(uint32_t queue) {
  if (queue != 0U) {
    taken[queue - 1U] = 0U;
  }
}

#endif
