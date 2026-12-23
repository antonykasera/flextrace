/**
 * @file FreeRTOSConfig.h
 * @brief FreeRTOS settings for the STM32F103C8 Blue Pill
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FREERTOS_CONFIG_H
#define FREERTOS_CONFIG_H

#define configCPU_CLOCK_HZ 72000000U
#define configTICK_RATE_HZ 1000U
#define configUSE_16_BIT_TICKS 0
#define configUSE_PREEMPTION 1
#define configUSE_IDLE_HOOK 0
#define configUSE_TICK_HOOK 0
#define configMAX_PRIORITIES 4
#define configMINIMAL_STACK_SIZE 128
#define configTOTAL_HEAP_SIZE 4096
#define configMAX_TASK_NAME_LEN 16
#define configUSE_TRACE_FACILITY 1
#define configQUEUE_REGISTRY_SIZE 1
#define configASSERT(x)                                                        \
  do {                                                                         \
    if (!(x)) {                                                                \
      __builtin_trap();                                                        \
    }                                                                          \
  } while (0)

/* the STM32F1 has four priority bits, at the top of the byte */
#define configKERNEL_INTERRUPT_PRIORITY 0xF0
#define configMAX_SYSCALL_INTERRUPT_PRIORITY 0x50

#define INCLUDE_vTaskDelay 1
#define INCLUDE_vTaskSuspend 1

#define vPortSVCHandler SVC_Handler
#define xPortPendSVHandler PendSV_Handler
#define xPortSysTickHandler SysTick_Handler

#define FTR_FREERTOS_QUEUES 1
#include "ftr_freertos.h"

#endif /* FREERTOS_CONFIG_H */
