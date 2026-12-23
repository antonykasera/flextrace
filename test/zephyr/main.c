/**
 * @file main.c
 * @brief Prints the thread events of a short program
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "../../src/ftr_rtt.h"
#include "ftr_task.h"
#include <zephyr/kernel.h>

#define ID_ISR 0x3E00U

enum { FIRST, LAST, TIMER };

K_THREAD_STACK_ARRAY_DEFINE(stacks, 2, 512);
static struct k_thread threads[2];
K_SEM_DEFINE(request, 0, 1);

static void expired(struct k_timer *timer) {
  ARG_UNUSED(timer);
  ftr_mark(TIMER);
}
K_TIMER_DEFINE(timer, expired, NULL);

static void worker(void *a, void *b, void *c) {
  for (;;) {
    (void)k_sem_take(&request, K_FOREVER);
  }
}

static void equal(void *a, void *b, void *c) {}

static const char *name(uint32_t task) {
  return task == 0U ? "other" : ftr_task_names[task - 1U];
}

static void print_thread(uint32_t kind, uint32_t task, uint32_t last) {
  if (kind == FTR_KIND_MARK) {
    printk("ready    %s\n", name(task));
  } else if (kind == FTR_KIND_END) {
    printk("blocked  %s\n", name(task));
  } else {
    printk("switch   %s to %s\n", name(last & 0xFFU), name(task));
    if ((last & FTR_TASK_READY) == 0U) {
      printk("         %s waits\n", name(last & 0xFFU));
    }
  }
}

static void print_events(uint32_t end) {
  const uint32_t *buf = ftr_rtt.up.buf;
  uint32_t last = buf[0], timers = 0U, interrupts = 0U, backwards = 0U;
  bool on = false;
  for (uint32_t at = 0; at < end / 4U; at += 2U) {
    uint32_t word = buf[at + 1U], id = word >> 16 & 0x3FFFU;
    backwards += (int32_t)(buf[at] - last) < 0;
    last = buf[at];
    interrupts += id >= ID_ISR;
    timers += id == TIMER;
    if (id == FIRST || id == LAST) {
      on = id == FIRST;
    } else if (on && id >= FTR_ID_TASK && id < ID_ISR) {
      print_thread(word >> 30, id - FTR_ID_TASK, word & 0xFFFFU);
    }
  }
  printk("timestamps %s, interrupts %s, timer %u\n",
         backwards == 0U ? "rise" : "fall",
         interrupts >= 2U ? "recorded" : "missing", timers);
}

static k_tid_t start(int i, k_thread_entry_t entry, int prio, const char *name) {
  k_tid_t id = k_thread_create(&threads[i], stacks[i], 512, entry, NULL, NULL,
                               NULL, prio, 0, K_FOREVER);
  (void)k_thread_name_set(id, name);
  k_thread_start(id);
  return id;
}

int main(void) {
  ftr_mark(FIRST);
  k_tid_t first = start(0, worker, -1, "worker");
  k_sem_give(&request);
  k_tid_t second = start(1, equal, 0, "a name of 16 chr");
  k_thread_suspend(second);
  k_thread_resume(second);
  k_yield();
  (void)k_thread_join(second, K_FOREVER);
  k_timer_start(&timer, K_MSEC(5), K_NO_WAIT);
  k_msleep(20);
  k_thread_abort(first);
  ftr_mark(LAST);
  print_events(ftr_rtt.up.wr);
  printk("done\n");
  return 0;
}
