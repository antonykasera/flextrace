/**
 * @file ftr_threads.c
 * @brief Records the threads and interrupts of Zephyr
 *
 * Implements the callbacks of CONFIG_TRACING_USER.
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr_task.h"
#include <zephyr/kernel.h>
#include <zephyr/kernel_structs.h>
#include <zephyr/tracing/tracing.h>

#define NOT_READY                                                              \
  (_THREAD_PENDING | _THREAD_SLEEPING | _THREAD_DEAD | _THREAD_DUMMY |         \
   _THREAD_SUSPENDED)

static struct k_thread *threads[FTR_TASKS];
static uint32_t running;

static const char *name_of(struct k_thread *thread) {
#ifdef CONFIG_THREAD_NAME
  return thread->name;
#else
  ARG_UNUSED(thread);
  return "";
#endif
}

static uint32_t find(const struct k_thread *thread) {
  for (uint32_t i = 0; i < FTR_TASKS; i++) {
    if (threads[i] == thread) {
      return i + 1U;
    }
  }
  return 0U;
}

/* On Cortex-M the kernel does not report the creation of main and idle, which
 * get their number here. */
static uint32_t number(struct k_thread *thread) {
  uint32_t task = find(thread);
  if (task == 0U) {
    task = ftr_task_create(name_of(thread));
    if (task != 0U) {
      threads[task - 1U] = thread;
    }
  }
  return task;
}

void sys_trace_thread_create_user(struct k_thread *thread) {
  (void)number(thread);
}

void sys_trace_thread_name_set_user(struct k_thread *thread) {
  ftr_task_rename(find(thread), name_of(thread));
}

void sys_trace_k_thread_sched_abort_user(struct k_thread *thread) {
  uint32_t task = find(thread);
  if (thread != _current) {
    ftr_task_blocked(task);
  }
  if (task != 0U) {
    threads[task - 1U] = NULL;
    ftr_task_delete(task);
  }
}

void sys_trace_k_thread_suspend_exit_user(struct k_thread *thread) {
  if (thread != _current &&
      (thread->base.thread_state & _THREAD_SUSPENDED) != 0U) {
    ftr_task_blocked(number(thread));
  }
}

void sys_trace_thread_sched_ready_user(struct k_thread *thread) {
  ftr_task_ready(number(thread));
}

void sys_trace_thread_switched_out_user(void) {
  ftr_task_out(running, (_current->base.thread_state & NOT_READY) == 0U);
}

void sys_trace_thread_switched_in_user(void) {
  running = number(_current);
  ftr_task_in(running);
}

void sys_trace_isr_enter_user(void) { ftr_isr_enter(); }

void sys_trace_isr_exit_user(void) { ftr_isr_exit(); }
