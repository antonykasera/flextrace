/**
 * @file ftr_rtt.h
 * @brief RTT control block, trace settings and other data for the recorder
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_RTT_H
#define FTR_RTT_H

#include <stdint.h>

/* without "used", -flto removes data that the program does not read */
#ifdef FTR_SECTION
#define FTR_PROBE_DATA __attribute__((used, section(FTR_SECTION)))
#else
#define FTR_PROBE_DATA __attribute__((used))
#endif

#ifdef FTR_NOINIT_SECTION
#define FTR_KEPT_DATA __attribute__((used, section(FTR_NOINIT_SECTION)))
#else
#define FTR_KEPT_DATA FTR_PROBE_DATA
#endif

/* layout defined by SEGGER RTT */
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

#define FTR_INFO_MAGIC 0x49525446U /* "FTRI" */
#ifdef FTR_KEEP_LATEST
#define FTR_FORMAT 5U
#else
#define FTR_FORMAT 4U
#endif

typedef struct {
  uint32_t magic;
  uint32_t format;
  uint32_t clock_hz;
  uint32_t mask; /* buffer size - 1, or 0 while the trace is stopped */
  uint32_t recovered;
} FTR_Info;

#define FTR_TASK_NAME 16U
#define FTR_QUEUE_NAME 16U /* the name, a 0 and the type */

extern FTR_Rtt ftr_rtt;
extern FTR_Info ftr_info;
extern char ftr_task_names[][FTR_TASK_NAME];
extern char ftr_queue_names[][FTR_QUEUE_NAME];

#endif /* FTR_RTT_H */
