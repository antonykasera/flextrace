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
#define FTR_FORMAT_CLOCK (FTR_FORMAT + 2U) /* after a clock change */

typedef struct {
  uint32_t magic;
  uint32_t format;
  volatile uint32_t clock_hz; /* of the last event in the buffer */
  uint32_t mask; /* buffer size - 1, or 0 while the trace is stopped */
  uint32_t recovered;
} FTR_Info;

#define FTR_NAME_SIZE 16U /* a queue has its type in the last byte */

/* filled in when the first task or queue is created */
typedef struct {
  char (*entries)[FTR_NAME_SIZE];
  uint32_t count;
  uint32_t id;
} FTR_Names;

extern FTR_Rtt ftr_rtt;
extern FTR_Info ftr_info;
extern FTR_Names ftr_names[2];

void ftr_write_name(uint32_t id, const char *entry);

extern char ftr_task_names[][FTR_NAME_SIZE];
extern char ftr_queue_names[][FTR_NAME_SIZE];

#endif /* FTR_RTT_H */
