/**
 * @file test_assert.h
 * @brief Host-side unit-test harness
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef TEST_ASSERT_H
#define TEST_ASSERT_H

#include "test_trap.h"
#include <stdint.h>
#include <stdio.h>

extern unsigned tests_run;
extern unsigned tests_failed;
extern unsigned checks_failed;

#define ASSERT_EQ(actual, expected)                                            \
  do {                                                                         \
    int64_t _a = (int64_t)(actual);                                            \
    int64_t _e = (int64_t)(expected);                                          \
    if (_a != _e) {                                                            \
      checks_failed++;                                                         \
      printf("  FAIL %s:%d: %s == %s  (got 0x%llX, want 0x%llX)\n", __FILE__,  \
             __LINE__, #actual, #expected, (unsigned long long)_a,             \
             (unsigned long long)_e);                                          \
    }                                                                          \
  } while (0)

/* Passes when stmt fails an FTR_ASSERT. */
#define ASSERT_TRAPS(stmt)                                                     \
  do {                                                                         \
    jmp_buf _j;                                                                \
    test_trap_at = &_j;                                                        \
    if (setjmp(_j) == 0) {                                                     \
      stmt;                                                                    \
      checks_failed++;                                                         \
      printf("  FAIL %s:%d: no assert in %s\n", __FILE__, __LINE__, #stmt);    \
    }                                                                          \
    test_trap_at = NULL;                                                       \
  } while (0)

#define TEST_RUN(fn)                                                           \
  do {                                                                         \
    unsigned _before = checks_failed;                                          \
    tests_run++;                                                               \
    fn();                                                                      \
    tests_failed += checks_failed != _before;                                  \
    printf("%s %s\n", checks_failed != _before ? "FAIL" : "PASS", #fn);        \
  } while (0)

#endif /* TEST_ASSERT_H */
