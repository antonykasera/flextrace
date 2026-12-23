/**
 * @file main.c
 * @brief Links the library in a CMake project
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"

uint32_t ftr_time(void) { return 0; }

int main(void) {
  static uint32_t buf[64];
  ftr_init(buf, sizeof buf, 1000000U);
  ftr_mark(1);
  return 0;
}
