/**
 * @file main.c
 * @brief flextrace example with FreeRTOS for the STM32F103C8 Blue Pill
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "FreeRTOS.h"
#include "ftr.h"
#include "queue.h"
#include "task.h"
#include <stdint.h>

#define REG(addr) (*(volatile uint32_t *)(addr))
#define RCC_CR REG(0x40021000U)
#define RCC_CFGR REG(0x40021004U)
#define RCC_APB1ENR REG(0x4002101CU)
#define FLASH_ACR REG(0x40022000U)
#define TIM2_CR1 REG(0x40000000U)
#define TIM2_DIER REG(0x4000000CU)
#define TIM2_SR REG(0x40000010U)
#define TIM2_PSC REG(0x40000028U)
#define TIM2_ARR REG(0x4000002CU)
#define NVIC_ISER0 REG(0xE000E100U)
#define NVIC_IPR7 REG(0xE000E41CU)

#define TIM2_IRQ 28U

enum { PID, FIR, DRAW };
FTR_NAME(PID, "pid");
FTR_NAME(FIR, "fir");
FTR_NAME(DRAW, "draw");

static uint32_t trace_buf[1024];
static QueueHandle_t samples;
static TaskHandle_t filter_task;

static void work_us(uint32_t us) {
  /* about three cycles per pass */
  for (uint32_t n = us * (configCPU_CLOCK_HZ / 3000000U); n != 0U; n--) {
    __asm volatile("");
  }
}

void TIM2_IRQHandler(void) {
  static uint16_t sample;
  BaseType_t woken = pdFALSE;
  ftr_isr_enter();
  TIM2_SR = 0U;
  sample++;
  xQueueSendFromISR(samples, &sample, &woken);
  portYIELD_FROM_ISR(woken);
  ftr_isr_exit();
}

static void control(void *arg) {
  (void)arg;
  for (;;) {
    uint16_t sample;
    xQueueReceive(samples, &sample, portMAX_DELAY);
    ftr_begin(PID);
    work_us(100);
    ftr_end(PID);
    if (sample % 16U == 0U) {
      xTaskNotifyGive(filter_task);
    }
  }
}

static void filter(void *arg) {
  (void)arg;
  for (;;) {
    ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    ftr_begin(FIR);
    work_us(2000);
    ftr_end(FIR);
  }
}

static void display(void *arg) {
  (void)arg;
  for (;;) {
    vTaskDelay(pdMS_TO_TICKS(100));
    ftr_begin(DRAW);
    work_us(15000);
    ftr_end(DRAW);
  }
}

static void clock_72mhz(void) {
  RCC_CR |= 1UL << 16; /* HSEON */
  while ((RCC_CR & (1UL << 17)) == 0U) {
  }
  FLASH_ACR = 0x12U; /* two wait states, prefetch */
  /* PLL from the 8 MHz crystal times 9, APB1 at half the clock */
  RCC_CFGR = 7UL << 18 | 1UL << 16 | 4UL << 8;
  RCC_CR |= 1UL << 24; /* PLLON */
  while ((RCC_CR & (1UL << 25)) == 0U) {
  }
  RCC_CFGR |= 2U;
  while ((RCC_CFGR & 0xCU) != 8U) {
  }
}

/* The handler calls the kernel, which requires a priority value of at least
 * configMAX_SYSCALL_INTERRUPT_PRIORITY. */
static void timer_start(void) {
  RCC_APB1ENR |= 1U;
  TIM2_PSC = configCPU_CLOCK_HZ / 1000000U - 1U;
  TIM2_ARR = 999U; /* 1 ms */
  TIM2_DIER = 1U;
  NVIC_IPR7 = 0x60U;
  NVIC_ISER0 = 1UL << TIM2_IRQ;
  TIM2_CR1 = 1U;
}

int main(void) {
  clock_72mhz();
  ftr_init(trace_buf, sizeof trace_buf, configCPU_CLOCK_HZ);
  samples = xQueueCreate(4, sizeof(uint16_t));
  vQueueAddToRegistry(samples, "samples");
  xTaskCreate(control, "control", configMINIMAL_STACK_SIZE, NULL, 3, NULL);
  xTaskCreate(filter, "filter", configMINIMAL_STACK_SIZE, NULL, 2,
              &filter_task);
  xTaskCreate(display, "display", configMINIMAL_STACK_SIZE, NULL, 1, NULL);
  timer_start();
  vTaskStartScheduler();
}
