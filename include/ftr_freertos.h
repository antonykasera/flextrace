/**
 * @file ftr_freertos.h
 * @brief Records the task switches of FreeRTOS
 *
 * Include it at the end of `FreeRTOSConfig.h`. It requires
 * `configUSE_TRACE_FACILITY` set to 1 and a kernel on one core, and it defines
 * the FreeRTOS trace macros for task creation, deletion, suspension, switches
 * and the ready state. The application must not call `vTaskSetTaskNumber`.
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

#endif
/** @endcond */

#endif /* FTR_FREERTOS_H */
