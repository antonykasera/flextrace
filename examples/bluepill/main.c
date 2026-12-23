/**
 * @file main.c
 * @brief Spans, a counter and the SysTick interrupt traced on a Blue Pill
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"
#include <stdint.h>

#define REG(addr) (*(volatile uint32_t *)(addr))
#define RCC_CR REG(0x40021000U)
#define RCC_CFGR REG(0x40021004U)
#define RCC_APB2ENR REG(0x40021018U)
#define GPIOC_CRH REG(0x40011004U)
#define GPIOC_BSRR REG(0x40011010U)
#define SYST_CSR REG(0xE000E010U)
#define SYST_RVR REG(0xE000E014U)
#define SYST_CVR REG(0xE000E018U)

#define CLOCK_HZ 8000000U  /* the crystal, without the PLL */
#define LED_ON (1UL << 29) /* PC13, active low */
#define LED_OFF (1UL << 13)

enum { TICK, FRAME, FILTER, DRAW, LOAD, PEAK };
FTR_NAME(TICK, "tick");
FTR_NAME(FRAME, "frame");
FTR_NAME(FILTER, "filter");
FTR_NAME(DRAW, "draw");
FTR_COUNTER(LOAD, "load", "%", 1);
FTR_NAME(PEAK, "peak");

static uint32_t trace_buf[1024];
static volatile uint32_t ticks;

void SysTick_Handler(void) {
  ftr_tick();
  ftr_begin(TICK);
  ticks++;
  ftr_end(TICK);
}

static void wait_until(uint32_t t) {
  while ((int32_t)(ticks - t) < 0) {
  }
}

/* a delay of about n / 2 microseconds */
static void work(uint32_t n) {
  while (n-- != 0U) {
    __asm volatile("");
  }
}

int main(void) {
  RCC_CR |= 1UL << 16; /* HSEON */
  while ((RCC_CR & (1UL << 17)) == 0U) {
  }
  RCC_CFGR = 1U; /* the crystal is the system clock */
  RCC_APB2ENR |= 1UL << 4;
  GPIOC_CRH = (GPIOC_CRH & ~(0xFUL << 20)) | 2UL << 20; /* PC13 output */

  SYST_RVR = CLOCK_HZ / 1000U - 1U;
  SYST_CVR = 0U;
  SYST_CSR = 7U; /* CPU clock, interrupt, enable */
  ftr_init(trace_buf, sizeof trace_buf, CLOCK_HZ);

  for (uint32_t frame = 0;; frame++) {
    wait_until(10U * frame);
    uint32_t load = frame % 100U < 50U ? frame % 100U : 100U - frame % 100U;
    ftr_value(LOAD, (int16_t)load);
    ftr_begin(FRAME);
    GPIOC_BSRR = LED_ON;

    ftr_begin(FILTER);
    work(4000);
    ftr_end(FILTER);

    ftr_begin(DRAW);
    work(100U * load);
    ftr_end(DRAW);

    GPIOC_BSRR = LED_OFF;
    ftr_end(FRAME);
    if (load == 50U) {
      ftr_mark(PEAK);
    }
  }
}
