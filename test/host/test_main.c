/**
 * @file test_main.c
 * @brief Host-side test runner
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
void test_wrap(void);
void test_lost(void);
void test_lost_saturates(void);
void test_partial_read(void);
void test_asserts(void);

int main(void) {
  TEST_RUN(test_before_init);
  TEST_RUN(test_init);
  TEST_RUN(test_events);
  TEST_RUN(test_wrap);
  TEST_RUN(test_lost);
  TEST_RUN(test_lost_saturates);
  TEST_RUN(test_partial_read);
  TEST_RUN(test_asserts);
  printf("\n%u tests, %u failed, %u checks failed\n", tests_run, tests_failed,
         checks_failed);
  return tests_failed == 0U ? 0 : 1;
}
