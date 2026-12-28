/**
 * @file test_main.c
 * @brief Runs the host tests
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "test_assert.h"
#include <stdlib.h>

unsigned tests_run = 0;
unsigned tests_failed = 0;
unsigned checks_failed = 0;
jmp_buf *test_trap_at = NULL;

void test_trap(const char *file, int line) {
  if (test_trap_at != NULL) {
    longjmp(*test_trap_at, 1);
  }
  printf("FTR_ASSERT failed at %s:%d\n", file, line);
  fflush(stdout);
  abort();
}

void test_before_init(void);
void test_init(void);
void test_events(void);
void test_arguments(void);
void test_value32(void);
void test_value_ranges(void);
void test_value32_lost(void);
void test_span(void);
void test_isr(void);
void test_wrap(void);
void test_lost(void);
void test_lost_saturates(void);
void test_stop(void);
void test_stop_with_a_full_buffer(void);
void test_clock(void);
void test_clock_after_a_loss(void);
void test_clock_with_a_full_buffer(void);
void test_clock_while_stopped(void);
void test_clock_change_dropped(void);
void test_partial_read(void);
void test_read(void);
void test_read_after_a_partial_read(void);
void test_asserts(void);
void test_priority_registers(void);
void test_priority_limit(void);
void test_priority_fixed(void);
void test_systick_pending(void);
void test_systick_reload_between_reads(void);
void test_systick_before_tick(void);
void test_systick_random_interrupts(void);
void test_systick_flag_read_elsewhere(void);
void test_systick_wrap_during_tick(void);
void test_systick_restart(void);
void test_systick_change_after_tick(void);
void test_systick_change_while_pending(void);
void test_freertos(void);
void test_task_numbers(void);
void test_task_used_again(void);
void test_task_rename(void);
void test_queues(void);
void test_queue_numbers(void);
void test_notifications(void);

int main(void) {
  TEST_RUN(test_before_init);
  TEST_RUN(test_init);
  TEST_RUN(test_events);
  TEST_RUN(test_arguments);
  TEST_RUN(test_value32);
  TEST_RUN(test_value_ranges);
  TEST_RUN(test_value32_lost);
  TEST_RUN(test_span);
  TEST_RUN(test_isr);
  TEST_RUN(test_wrap);
  TEST_RUN(test_lost);
  TEST_RUN(test_lost_saturates);
  TEST_RUN(test_stop);
  TEST_RUN(test_stop_with_a_full_buffer);
  TEST_RUN(test_clock);
  TEST_RUN(test_clock_after_a_loss);
  TEST_RUN(test_clock_with_a_full_buffer);
  TEST_RUN(test_clock_while_stopped);
  TEST_RUN(test_clock_change_dropped);
  TEST_RUN(test_partial_read);
  TEST_RUN(test_read);
  TEST_RUN(test_read_after_a_partial_read);
  TEST_RUN(test_asserts);
  TEST_RUN(test_priority_registers);
  TEST_RUN(test_priority_limit);
  TEST_RUN(test_priority_fixed);
  TEST_RUN(test_systick_pending);
  TEST_RUN(test_systick_reload_between_reads);
  TEST_RUN(test_systick_before_tick);
  TEST_RUN(test_systick_random_interrupts);
  TEST_RUN(test_systick_flag_read_elsewhere);
  TEST_RUN(test_systick_wrap_during_tick);
  TEST_RUN(test_systick_restart);
  TEST_RUN(test_systick_change_after_tick);
  TEST_RUN(test_systick_change_while_pending);
  TEST_RUN(test_freertos);
  TEST_RUN(test_task_numbers);
  TEST_RUN(test_task_used_again);
  TEST_RUN(test_task_rename);
  TEST_RUN(test_queues);
  TEST_RUN(test_queue_numbers);
  TEST_RUN(test_notifications);
  printf("\n%u tests, %u failed, %u checks failed\n", tests_run, tests_failed,
         checks_failed);
  return tests_failed == 0U ? 0 : 1;
}
