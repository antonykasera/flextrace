/**
 * @file ftr_rtt.h
 * @brief SEGGER RTT control block with one up-buffer
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_RTT_H
#define FTR_RTT_H

#include <stdint.h>

/* SEGGER's layout, which debuggers read from RAM */
typedef struct {
  const char *name;
  uint32_t *buf;
  uint32_t size;
  volatile uint32_t wr;
  volatile uint32_t rd; /* written by the debugger */
  uint32_t flags;
} FTR_RttBuffer;

typedef struct {
  char id[16];
  int32_t n_up;
  int32_t n_down;
  FTR_RttBuffer up;
} FTR_Rtt;

extern FTR_Rtt ftr_rtt;

#endif /* FTR_RTT_H */
