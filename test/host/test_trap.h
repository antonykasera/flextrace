/**
 * @file test_trap.h
 * @brief Sends failed asserts to the test harness
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef TEST_TRAP_H
#define TEST_TRAP_H

#include <setjmp.h>

/* set while ASSERT_TRAPS runs */
extern jmp_buf *test_trap_at;

_Noreturn void test_trap(const char *file, int line);

#define FTR_ASSERT_FAIL(file, line) test_trap((file), (line))

#endif /* TEST_TRAP_H */
