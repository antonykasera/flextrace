/**
 * @file test_task.c
 * @brief Tests for the task records and the FreeRTOS trace macros
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#define configUSE_TRACE_FACILITY 1
#include "ftr_freertos.h"
#include "ftr_rtt.h"
#include "test_assert.h"
#include <string.h>

#define NONE 0xFFU
#define READY 0x100U
#define SLOTS 16U

typedef struct {
  const void *container;
} ListItem_t;
typedef struct {
  ListItem_t xStateListItem;
  unsigned long uxPriority;
  unsigned long uxTaskNumber;
  char pcTaskName[24];
} TCB_t;
#define listLIST_ITEM_CONTAINER(item) ((item)->container)

static int pxReadyTasksLists[3], delayed;
static TCB_t *pxCurrentTCB;
static uint32_t buf[64];

static uint32_t event(uint32_t kind, uint32_t task, uint32_t value) {
  return kind << 30 | (0x3D00U + task) << 16 | value;
}

static uint32_t next(void) {
  if (ftr_rtt.up.rd == ftr_rtt.up.wr) {
    return 0U;
  }
  uint32_t word = buf[ftr_rtt.up.rd / 4U + 1U];
  ftr_rtt.up.rd = (ftr_rtt.up.rd + 8U) % ftr_rtt.up.size;
  return word;
}

static void create(TCB_t *tcb, const char *name, unsigned long priority) {
  memset(tcb, 0, sizeof *tcb);
  strcpy(tcb->pcTaskName, name);
  tcb->uxPriority = priority;
  traceTASK_CREATE(tcb);
  tcb->xStateListItem.container = &pxReadyTasksLists[priority];
  traceMOVED_TASK_TO_READY_STATE(tcb);
}

static void switch_to(TCB_t *tcb) {
  traceTASK_SWITCHED_OUT();
  pxCurrentTCB = tcb;
  traceTASK_SWITCHED_IN();
}

void test_freertos(void) {
  TCB_t idle, work;
  ftr_init(buf, sizeof buf, 1U);
  create(&idle, "IDLE", 0);
  create(&work, "a name of 21 letters.", 2);
  ASSERT_EQ(strcmp(ftr_task_names[0], "IDLE"), 0);
  ASSERT_EQ(strcmp(ftr_task_names[1], "a name of 21 le"), 0);
  ASSERT_EQ(next(), event(0, 1, 0));
  ASSERT_EQ(next(), event(0, 2, 0));

  pxCurrentTCB = &work;
  traceTASK_SWITCHED_IN();
  ASSERT_EQ(next(), event(1, 2, NONE));

  work.xStateListItem.container = &pxReadyTasksLists[1];
  switch_to(&idle);
  ASSERT_EQ(next(), event(1, 1, 2));
  switch_to(&idle);
  ASSERT_EQ(next(), 0);
  switch_to(&work);
  ASSERT_EQ(next(), event(1, 2, 1U | READY));

  work.xStateListItem.container = &delayed;
  traceTASK_SUSPEND(&work);
  ASSERT_EQ(next(), 0);
  traceTASK_SUSPEND(&idle);
  ASSERT_EQ(next(), event(2, 1, 0));

  traceTASK_DELETE(&work);
  ASSERT_EQ(next(), 0);
  traceTASK_DELETE(&idle);
  ASSERT_EQ(next(), event(2, 1, 0));
}

void test_task_numbers(void) {
  uint32_t first = ftr_task_create("");
  for (uint32_t i = 1; i < SLOTS; i++) {
    ASSERT_EQ(ftr_task_create("x"), (first + i - 1U) % SLOTS + 1U);
  }
  ASSERT_EQ(ftr_task_create("x"), 0);
  ASSERT_EQ(strcmp(ftr_task_names[first - 1U], ""), 0);

  ftr_task_delete(0);
  ftr_task_delete(9);
  ftr_task_delete(5);
  uint32_t a = ftr_task_create("a");
  uint32_t b = ftr_task_create("b");
  ASSERT_EQ(a + b, 14);
  ASSERT_EQ(ftr_task_create("c"), 0);
  ftr_task_delete(a);
  ftr_task_delete(b);
  ASSERT_EQ(ftr_task_create("c"), a);
  ASSERT_EQ(strcmp(ftr_task_names[a - 1U], "c"), 0);
  ASSERT_EQ(ftr_task_create("d"), b);
  ftr_task_delete(a);
  ftr_task_delete(b + 1U);
  ASSERT_EQ(ftr_task_create("e"), b + 1U);
}

void test_task_used_again(void) {
  static const char old[16] = "a name of 21 le";
  const uint32_t task = 3U;
  while (ftr_task_create("x") != 0U) {
  }
  ftr_task_delete(task);
  ftr_task_rename(task, "a name of 21 letters.");
  ftr_init(buf, sizeof buf, 1U);
  ASSERT_EQ(ftr_task_create("a name of 21 letters."), task);
  ASSERT_EQ(next(), 0);
  ftr_task_delete(task);
  ASSERT_EQ(ftr_task_create("new"), task);
  ASSERT_EQ(next(), 0xBFFF0000U | (0x3D00U + task));
  for (uint32_t i = 0; i < 16U; i += 2U) {
    ASSERT_EQ(next(),
              0xBFFF0000U | (uint32_t)old[i] | (uint32_t)old[i + 1U] << 8);
  }
  ASSERT_EQ(next(), 0);

  ftr_task_delete(1);
  ftr_task_delete(2);
  ftr_task_rename(1, "same");
  ftr_task_rename(2, "same");
  ASSERT_EQ(ftr_task_create("same"), 1);
  ASSERT_EQ(ftr_task_create("same"), 2);
  ftr_task_rename(1, "");
  ftr_task_delete(1);
  ftr_task_delete(2);
  uint32_t unnamed = ftr_task_create("");
  ftr_task_delete(unnamed);
  ASSERT_EQ(ftr_task_create(""), 3U - unnamed);
}

void test_task_rename(void) {
  uint32_t task = 2U;
  strcpy(ftr_task_names[2], "next");
  ftr_task_rename(task, "a name of 21 letters.");
  ASSERT_EQ(strcmp(ftr_task_names[1], "a name of 21 le"), 0);
  ftr_task_rename(task, "short");
  ASSERT_EQ(strcmp(ftr_task_names[1], "short"), 0);
  ASSERT_EQ(ftr_task_names[1][FTR_NAME_SIZE - 1U], 0);
  ftr_task_rename(0, "x");
  ASSERT_EQ(strcmp(ftr_task_names[2], "next"), 0);
}
