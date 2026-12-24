/**
 * @file test_queue.c
 * @brief Tests for the queue records and the FreeRTOS trace macros
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#define configUSE_TRACE_FACILITY 1
#define FTR_FREERTOS_QUEUES 1
#include "ftr_freertos.h"
#include "ftr_rtt.h"
#include "test_assert.h"
#include <string.h>

#define SLOTS 16U
#define pdFALSE 0
#define pdTRUE 1

enum {
  queueQUEUE_TYPE_BASE,
  queueQUEUE_TYPE_MUTEX,
  queueQUEUE_TYPE_COUNTING_SEMAPHORE,
  queueQUEUE_TYPE_BINARY_SEMAPHORE,
  queueQUEUE_TYPE_RECURSIVE_MUTEX
};

typedef struct {
  unsigned long uxMessagesWaiting;
  unsigned long uxLength;
  unsigned long uxQueueNumber;
  uint8_t ucQueueType;
} Queue_t;
typedef struct {
  unsigned long uxTaskNumber;
} TCB_t;

static uint32_t buf[64];

static uint32_t next(void) {
  if (ftr_rtt.up.rd == ftr_rtt.up.wr) {
    return 0U;
  }
  uint32_t word = buf[ftr_rtt.up.rd / 4U + 1U];
  ftr_rtt.up.rd = (ftr_rtt.up.rd + 8U) % ftr_rtt.up.size;
  return word;
}

static uint32_t event(uint32_t kind, const Queue_t *q, uint32_t value) {
  return kind << 30 | (0x3C00U + (uint32_t)q->uxQueueNumber) << 16 | value;
}

static Queue_t create(uint8_t type, unsigned long length) {
  Queue_t q = {0, length, 99, type};
  traceQUEUE_CREATE(&q);
  return q;
}

static const char *entry(const Queue_t *q) {
  return ftr_queue_names[q->uxQueueNumber - 1U];
}

void test_queues(void) {
  ftr_init(buf, sizeof buf, 1U);
  Queue_t queue = create(queueQUEUE_TYPE_BASE, 70000);
  Queue_t *q = &queue;
  traceQUEUE_REGISTRY_ADD(q, "a name of 21 letters.");
  ASSERT_EQ(strcmp(entry(q), "a name of 21 l"), 0);
  ASSERT_EQ(entry(q)[15], FTR_QUEUE);

  traceQUEUE_SEND(q);
  ASSERT_EQ(next(), event(1, q, 1));
  q->uxMessagesWaiting = 5;
  traceQUEUE_SEND_FROM_ISR(q);
  ASSERT_EQ(next(), event(1, q, 6));
  traceQUEUE_RECEIVE(q);
  ASSERT_EQ(next(), event(2, q, 4));
  traceQUEUE_RECEIVE_FROM_ISR(q);
  ASSERT_EQ(next(), event(2, q, 4));
  q->uxMessagesWaiting = 65534;
  traceQUEUE_SEND(q);
  ASSERT_EQ(next(), event(1, q, 65535));
  q->uxMessagesWaiting = 65536;
  traceQUEUE_SEND(q);
  ASSERT_EQ(next(), event(1, q, 65535));
  q->uxLength = 1;
  q->uxMessagesWaiting = 1;
  traceQUEUE_SEND(q);
  ASSERT_EQ(next(), event(1, q, 1));

  traceENTER_xQueueGenericReset(q, pdFALSE);
  ASSERT_EQ(next(), event(3, q, 0));
  traceENTER_xQueueGenericReset(q, pdTRUE);
  ASSERT_EQ(next(), 0);
  traceBLOCKING_ON_QUEUE_RECEIVE(q);
  ASSERT_EQ(next(), event(0, q, 0));
  traceBLOCKING_ON_QUEUE_PEEK(q);
  ASSERT_EQ(next(), event(0, q, 0));
  traceBLOCKING_ON_QUEUE_SEND(q);
  ASSERT_EQ(next(), event(0, q, 1));
  traceQUEUE_SEND_FAILED(q);
  ASSERT_EQ(next(), event(0, q, 2));
  traceQUEUE_SEND_FROM_ISR_FAILED(q);
  ASSERT_EQ(next(), event(0, q, 2));
  traceQUEUE_DELETE(q);
  ASSERT_EQ(next(), 0);
}

void test_queue_numbers(void) {
  static const char types[] = {FTR_QUEUE, FTR_MUTEX, FTR_SEMAPHORE,
                               FTR_SEMAPHORE, FTR_MUTEX};
  Queue_t q[SLOTS];
  for (uint8_t i = 0; i < SLOTS; i++) {
    q[i] = create(i % 5U, 1);
    ASSERT_EQ(q[i].uxQueueNumber, (q[0].uxQueueNumber + i - 1U) % SLOTS + 1U);
    ASSERT_EQ(entry(&q[i])[0], '\0');
    ASSERT_EQ(entry(&q[i])[15], types[i % 5U]);
  }

  ftr_init(buf, sizeof buf, 1U);
  Queue_t extra = create(queueQUEUE_TYPE_BASE, 1), *none = &extra;
  char before[SLOTS][FTR_NAME_SIZE];
  memcpy(before, ftr_queue_names, sizeof before);
  ASSERT_EQ(none->uxQueueNumber, 0);
  traceQUEUE_REGISTRY_ADD(none, "x");
  traceQUEUE_SEND(none);
  traceQUEUE_DELETE(none);
  ASSERT_EQ(next(), 0);
  ASSERT_EQ(memcmp(before, ftr_queue_names, sizeof before), 0);

  traceQUEUE_REGISTRY_ADD(&q[3], "old");
  for (uint32_t i = 0; i < SLOTS; i++) {
    traceQUEUE_DELETE(&q[i]);
  }
  for (uint32_t i = 0; i < SLOTS; i++) {
    ftr_init(buf, sizeof buf, 1U);
    q[i] = create(queueQUEUE_TYPE_BASE, 1);
    ASSERT_EQ(entry(&q[i])[0], '\0');
    ASSERT_EQ(next(), i == 0U || i == 5U || i == 10U || i == 15U
                          ? 0U
                          : 0xBFFF3C00U + (uint32_t)q[i].uxQueueNumber);
  }
  for (uint32_t i = 0; i < SLOTS; i++) {
    traceQUEUE_DELETE(&q[i]);
  }
}

void test_notifications(void) {
  TCB_t task = {3}, *pxTCB = &task, *pxCurrentTCB = &task;
  const uint32_t id = 0xC0000000U | 0x3D03U << 16;
  ftr_init(buf, sizeof buf, 1U);
  traceTASK_NOTIFY();
  traceTASK_NOTIFY_FROM_ISR(0);
  traceTASK_NOTIFY_GIVE_FROM_ISR(0);
  for (int i = 0; i < 3; i++) {
    ASSERT_EQ(next(), id);
  }
  traceTASK_NOTIFY_TAKE_BLOCK();
  traceTASK_NOTIFY_WAIT_BLOCK(0);
  ASSERT_EQ(next(), id | 1U);
  ASSERT_EQ(next(), id | 1U);
  ASSERT_EQ(next(), 0);
}
