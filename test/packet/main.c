/**
 * @file main.c
 * @brief Tests for ftr_packet
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr_packet.h"
#include "ftr_queue.h"
#include "ftr_rtt.h"
#include "ftr_task.h"
#include "fu_cobs.h"
#include "fu_crc.h"
#include "test_assert.h"
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

enum {
  INFO = 0x01,
  RECOVERED = 0x10,
  SECOND_HALF = 0x20,
  END = 0x40,
  START = 0x80
};

unsigned tests_run = 0;
unsigned tests_failed = 0;
unsigned checks_failed = 0;
jmp_buf *test_trap_at = NULL;

static uint32_t clock_now;
static uint32_t buf[256];
static uint8_t packet[FTR_PACKET_SIZE];
static uint8_t raw[FTR_PACKET_SIZE];

uint32_t ftr_time(void) { return clock_now += 100U; }

void test_trap(const char *file, int line) {
  if (test_trap_at != NULL) {
    longjmp(*test_trap_at, 1);
  }
  printf("FTR_ASSERT failed at %s:%d\n", file, line);
  abort();
}

static size_t receive(void) {
  size_t n = ftr_packet(packet);
  if (n == 0U) {
    return 0U;
  }
  size_t len = 0U;
  ASSERT_EQ(n <= FTR_PACKET_SIZE, true);
  ASSERT_EQ(packet[n - 1U], 0);
  ASSERT_EQ(fu_cobs_decode(raw, packet, n - 1U, &len), true);
  ASSERT_EQ(raw[len - 2U] | raw[len - 1U] << 8,
            fu_crc16_ccitt(FU_CRC16_CCITT_INIT, raw, len - 2U));
  return len - 2U;
}

static uint32_t sent(void) { return raw[1] | (uint32_t)raw[2] << 8; }

static uint32_t name_id(void) { return raw[8] | (uint32_t)raw[9] << 8; }

static void test_before_init(void) {
  ASSERT_EQ(ftr_packet(packet), 0);
  ASSERT_TRAPS(ftr_packet(NULL));
}

static void test_events(void) {
  ftr_init(buf, sizeof buf, 72000000U);
  for (uint32_t i = 0; i < 9U; i++) {
    ftr_mark(i);
  }
  ASSERT_EQ(receive(), 30);
  ASSERT_EQ(raw[0], INFO | START);
  ASSERT_EQ(raw[3], 4);
  ASSERT_EQ(raw[4] | raw[5] << 8 | raw[6] << 16 | raw[7] << 24, 72000000);
  ASSERT_EQ(name_id(), 0);
  ASSERT_EQ(raw[26] | raw[27] << 8 | raw[28] << 16 | raw[29] << 24, 9);
  ASSERT_EQ(receive(), 59);
  ASSERT_EQ(raw[0], 0);
  ASSERT_EQ(sent(), 0);
  ASSERT_EQ(raw[3 + 8 + 6], 1);
  ASSERT_EQ(receive(), 19);
  ASSERT_EQ(sent(), 7);
  ASSERT_EQ(raw[3 + 6], 7);
  ASSERT_EQ(receive(), 0);
}

static void test_names(void) {
  ASSERT_EQ(ftr_queue_create(FTR_MUTEX), 1);
  ASSERT_EQ(ftr_task_create("control"), 1);
  ASSERT_EQ(ftr_task_create("filter"), 2);
  uint32_t seen[4], n = 0U, events = 0U;
  for (uint32_t i = 0; n < 4U && i < 40U; i++) {
    ftr_mark(1);
    ASSERT_EQ(receive() != 0U, true);
    if ((raw[0] & INFO) == 0U) {
      events++;
      continue;
    }
    ASSERT_EQ(events, n == 0U ? 6 : 8);
    events = 0U;
    seen[n++] = name_id();
    if (name_id() == 0x3D02U) {
      ASSERT_EQ(memcmp(&raw[10], "filter", 7), 0);
    }
  }
  ASSERT_EQ(n, 4);
  ASSERT_EQ(seen[0], 0x3D02);
  ASSERT_EQ(seen[1], 0x3C01);
  ASSERT_EQ(seen[2], 0x3D01);
  ASSERT_EQ(seen[3], 0x3D02);
}

static void test_second_half(void) {
  while (receive() != 0U) {
  }
  for (uint32_t i = 0; i < 6U; i++) {
    ftr_mark(1);
  }
  ftr_value32(2, 0x10002);
  ftr_mark(1);
  size_t n = receive();
  ASSERT_EQ(n, 59);
  ASSERT_EQ(raw[0] & SECOND_HALF, 0);
  n = receive();
  ASSERT_EQ(n, 19);
  ASSERT_EQ(raw[0] & SECOND_HALF, SECOND_HALF);
  ftr_mark(1);
  ASSERT_EQ(receive(), 11);
  ASSERT_EQ(raw[0] & SECOND_HALF, 0);
}

static void test_recovered(void) {
  ftr_mark(1);
  ftr_stop();
  ftr_info.recovered = 1U;
  uint32_t flags = 0U, events = 0U;
  while (receive() != 0U) {
    flags = raw[0];
    events += (flags & (INFO | END)) == 0U;
    ASSERT_EQ(flags & RECOVERED, RECOVERED);
  }
  ASSERT_EQ(events, 1);
  ASSERT_EQ(flags, RECOVERED | END);
}

static void send(void) {
  size_t n;
  while ((n = ftr_packet(packet)) != 0U) {
    fwrite(packet, 1, n, stdout);
  }
}

static void stream(void) {
  ftr_init(buf, sizeof buf, 72000000U);
  uint32_t task = ftr_task_create("control");
  ftr_task_in(task);
  for (uint32_t i = 0; i < 2000U; i++) {
    ftr_mark_arg(1, (uint16_t)i);
    ftr_value32(2, (int32_t)(i * 70000U));
    if (i % 5U == 0U) {
      send();
    }
  }
  send();
}

int main(int argc, char **argv) {
  if (argc > 1 && strcmp(argv[1], "stream") == 0) {
    stream();
    return 0;
  }
  TEST_RUN(test_before_init);
  TEST_RUN(test_events);
  TEST_RUN(test_names);
  TEST_RUN(test_second_half);
  TEST_RUN(test_recovered);
  printf("\n%u tests, %u failed, %u checks failed\n", tests_run, tests_failed,
         checks_failed);
  return tests_failed == 0U ? 0 : 1;
}
