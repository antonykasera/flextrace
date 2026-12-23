/**
 * @file span.cpp
 * @brief Functions that open an ftr::Span, called by test_ftr.c
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr.h"

extern "C" {
void span_early_return(bool early);
void span_argument(void);
}

void span_early_return(bool early) {
  ftr::Span span(1);
  if (early) {
    return;
  }
  ftr_mark(2);
}

void span_argument(void) { ftr::Span span(FTR_ID_MAX, 0xFFFF); }
