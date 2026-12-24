/**
 * @file test_priority.c
 * @brief Tests for the interrupt priority check on simulated registers
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "test_assert.h"
#include <stdint.h>

static uint8_t read_priority(uint32_t addr);
#define FTR_REG8(addr) read_priority(addr)
#include "ftr_priority.h"

static uint32_t read_addr;
static uint8_t priority;

static uint8_t read_priority(uint32_t addr) {
  read_addr = addr;
  return priority;
}

void test_priority_registers(void) {
  priority = 0x50;
  ASSERT_EQ(ftr_priority_allows(4, 0x50), true);
  ASSERT_EQ(read_addr, 0xE000ED18U); /* SHPR1 */
  ASSERT_EQ(ftr_priority_allows(15, 0x50), true);
  ASSERT_EQ(read_addr, 0xE000ED23U); /* last byte of SHPR3 */
  ASSERT_EQ(ftr_priority_allows(16, 0x50), true);
  ASSERT_EQ(read_addr, 0xE000E400U); /* NVIC_IPR0 */
  ASSERT_EQ(ftr_priority_allows(16 + 239, 0x50), true);
  ASSERT_EQ(read_addr, 0xE000E4EFU); /* last byte of NVIC_IPR59 */
}

void test_priority_limit(void) {
  priority = 0x40;
  ASSERT_EQ(ftr_priority_allows(44, 0x50), false);
  ASSERT_EQ(ftr_priority_allows(44, 0x40), true);
  priority = 0xF0;
  ASSERT_EQ(ftr_priority_allows(44, 0x50), true);
}

void test_priority_fixed(void) {
  priority = 0xFF;
  read_addr = 0;
  ASSERT_EQ(ftr_priority_allows(0, 0x50), true);
  ASSERT_EQ(ftr_priority_allows(2, 0x50), false); /* NMI */
  ASSERT_EQ(ftr_priority_allows(3, 0x50), false); /* HardFault */
  ASSERT_EQ(read_addr, 0);
}
