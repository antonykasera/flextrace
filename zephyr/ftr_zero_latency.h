/**
 * @file ftr_zero_latency.h
 * @brief Sets `FTR_BASEPRI` to the level that the Zephyr kernel masks
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_ZERO_LATENCY_H
#define FTR_ZERO_LATENCY_H

#include <zephyr/arch/cpu.h>

#define FTR_BASEPRI _EXC_IRQ_DEFAULT_PRIO

#endif /* FTR_ZERO_LATENCY_H */
