/**
 * @file test_trap.h
 * @brief Failed FTR_ASSERTs in host tests go to the harness
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef TEST_TRAP_H
#define TEST_TRAP_H

#include <setjmp.h>

/* Where test_trap() returns to while ASSERT_TRAPS runs, else NULL. */
extern jmp_buf *test_trap_at;

_Noreturn void test_trap(const char *file, int line);

#define FTR_ASSERT_FAIL(file, line) test_trap((file), (line))

#endif /* TEST_TRAP_H */
