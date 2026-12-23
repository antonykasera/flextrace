/**
 * @file startup.c
 * @brief Vector table and reset handler
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include <stdint.h>

extern uint32_t _sidata[], _sdata[], _edata[], _sbss[], _ebss[], _estack[];

int main(void);

void Reset_Handler(void) {
  uint32_t *src = _sidata;
  for (uint32_t *dst = _sdata; dst < _edata;) {
    *dst++ = *src++;
  }
  for (uint32_t *dst = _sbss; dst < _ebss;) {
    *dst++ = 0U;
  }
  main();
  for (;;) {
  }
}

static void Default_Handler(void) {
  for (;;) {
  }
}

#define WEAK __attribute__((weak, alias("Default_Handler")))
void SVC_Handler(void) WEAK;
void PendSV_Handler(void) WEAK;
void SysTick_Handler(void) WEAK;
void TIM2_IRQHandler(void) WEAK;

__attribute__((section(".isr_vector"),
               used)) static const uintptr_t vectors[16 + 29] = {
    [0] = (uintptr_t)_estack,
    [1] = (uintptr_t)Reset_Handler,
    [2 ... 10] = (uintptr_t)Default_Handler,
    [11] = (uintptr_t)SVC_Handler,
    [12 ... 13] = (uintptr_t)Default_Handler,
    [14] = (uintptr_t)PendSV_Handler,
    [15] = (uintptr_t)SysTick_Handler,
    [16 ... 16 + 27] = (uintptr_t)Default_Handler,
    [16 + 28] = (uintptr_t)TIM2_IRQHandler,
};
