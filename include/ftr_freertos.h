/**
 * @file ftr_freertos.h
 * @brief Records the task switches of FreeRTOS
 *
 * Include it at the end of `FreeRTOSConfig.h`, with `configUSE_TRACE_FACILITY`
 * set to 1. The application must not call `vTaskSetTaskNumber`, or
 * `vQueueSetQueueNumber` if `FTR_FREERTOS_QUEUES` is 1.
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_FREERTOS_H
#define FTR_FREERTOS_H

#include "ftr_task.h"

/** @cond */
#ifndef FTR_DISABLE

#if !defined(configUSE_TRACE_FACILITY) || configUSE_TRACE_FACILITY != 1
#error "ftr_freertos.h requires configUSE_TRACE_FACILITY set to 1. Include it at the end of FreeRTOSConfig.h."
#endif

#if defined(configNUMBER_OF_CORES) && configNUMBER_OF_CORES > 1
#error "ftr_freertos.h does not support configNUMBER_OF_CORES above 1."
#endif

/* The macros expand in tasks.c, where the task control block is visible. */
#define traceTASK_CREATE(tcb)                                                  \
  ((tcb)->uxTaskNumber = ftr_task_create((tcb)->pcTaskName))

#define traceTASK_DELETE(tcb)                                                  \
  do {                                                                         \
    traceTASK_SUSPEND(tcb);                                                    \
    ftr_task_delete((uint32_t)(tcb)->uxTaskNumber);                            \
  } while (0)

#define traceTASK_SUSPEND(tcb)                                                 \
  do {                                                                         \
    if ((tcb) != pxCurrentTCB) {                                               \
      ftr_task_blocked((uint32_t)(tcb)->uxTaskNumber);                         \
    }                                                                          \
  } while (0)

#define traceMOVED_TASK_TO_READY_STATE(tcb)                                    \
  ftr_task_ready((uint32_t)(tcb)->uxTaskNumber)

#define traceTASK_SWITCHED_OUT()                                               \
  ftr_task_out((uint32_t)pxCurrentTCB->uxTaskNumber,                           \
               listLIST_ITEM_CONTAINER(&pxCurrentTCB->xStateListItem) ==       \
                   &pxReadyTasksLists[pxCurrentTCB->uxPriority])

#define traceTASK_SWITCHED_IN()                                                \
  ftr_task_in((uint32_t)pxCurrentTCB->uxTaskNumber)

#if defined(FTR_FREERTOS_QUEUES) && FTR_FREERTOS_QUEUES

#include "ftr_queue.h"

/* The kernel calls these macros before it changes the count. */
#define FTR_QUEUE_TYPE(type)                                                   \
  ((type) == queueQUEUE_TYPE_BASE ? FTR_QUEUE                                  \
   : (type) == queueQUEUE_TYPE_MUTEX ||                                        \
           (type) == queueQUEUE_TYPE_RECURSIVE_MUTEX                           \
       ? FTR_MUTEX                                                             \
       : FTR_SEMAPHORE)

#define traceQUEUE_CREATE(q)                                                   \
  ((q)->uxQueueNumber = ftr_queue_create(FTR_QUEUE_TYPE((q)->ucQueueType)))

#define traceQUEUE_DELETE(q) ftr_queue_delete((uint32_t)(q)->uxQueueNumber)

#define traceQUEUE_REGISTRY_ADD(q, name)                                       \
  ftr_queue_rename((uint32_t)(q)->uxQueueNumber, name)

#define traceENTER_xQueueGenericReset(q, is_new)                               \
  do {                                                                         \
    if ((is_new) == pdFALSE) {                                                 \
      ftr_queue_set((uint32_t)(q)->uxQueueNumber, 0U);                         \
    }                                                                          \
  } while (0)

#define traceQUEUE_SEND(q)                                                     \
  ftr_queue_added((uint32_t)(q)->uxQueueNumber,                                \
                  (uint32_t)(q)->uxMessagesWaiting, (uint32_t)(q)->uxLength)
#define traceQUEUE_SEND_FROM_ISR(q) traceQUEUE_SEND(q)

#define traceQUEUE_RECEIVE(q)                                                  \
  ftr_queue_taken((uint32_t)(q)->uxQueueNumber,                                \
                  (uint32_t)(q)->uxMessagesWaiting)
#define traceQUEUE_RECEIVE_FROM_ISR(q) traceQUEUE_RECEIVE(q)

#define traceQUEUE_SEND_FAILED(q)                                              \
  ftr_queue_mark((uint32_t)(q)->uxQueueNumber, FTR_QUEUE_FULL)
#define traceQUEUE_SEND_FROM_ISR_FAILED(q) traceQUEUE_SEND_FAILED(q)

#define traceBLOCKING_ON_QUEUE_RECEIVE(q)                                      \
  ftr_queue_mark((uint32_t)(q)->uxQueueNumber, FTR_QUEUE_WAIT_TAKE)
#define traceBLOCKING_ON_QUEUE_PEEK(q) traceBLOCKING_ON_QUEUE_RECEIVE(q)
#define traceBLOCKING_ON_QUEUE_SEND(q)                                         \
  ftr_queue_mark((uint32_t)(q)->uxQueueNumber, FTR_QUEUE_WAIT_ADD)

/* Kernels before V10.4 call the notification macros without an argument. */
#define traceTASK_NOTIFY(...) ftr_task_notified((uint32_t)pxTCB->uxTaskNumber)
#define traceTASK_NOTIFY_FROM_ISR(...) traceTASK_NOTIFY()
#define traceTASK_NOTIFY_GIVE_FROM_ISR(...) traceTASK_NOTIFY()

#define traceTASK_NOTIFY_TAKE_BLOCK(...)                                       \
  ftr_task_waits((uint32_t)pxCurrentTCB->uxTaskNumber)
#define traceTASK_NOTIFY_WAIT_BLOCK(...) traceTASK_NOTIFY_TAKE_BLOCK()

#endif

#endif
/** @endcond */

#endif /* FTR_FREERTOS_H */
