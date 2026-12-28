/**
 * @file ftr_packet.c
 * @brief Puts events, the clock and names in packets with a checksum
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ftr_packet.h"

#ifndef FTR_DISABLE

#include "ftr_rtt.h"
#include "fu_cobs.h"
#include "fu_crc.h"
#include <string.h>

#define INFO 0x01U
#define RECOVERED 0x10U
#define SECOND_HALF 0x20U
#define END 0x40U
#define START 0x80U

#define HEADER 3U
#define EVENTS (7U * 8U)
#define INFO_INTERVAL 8U
#define UPPER 0xFFFFU /* ID and kind of the first half of a 32-bit sample */

_Static_assert(FU_COBS_MAX(HEADER + EVENTS + 2U) + 1U <= FTR_PACKET_SIZE,
               "packet size");

static uint32_t sent;
static uint32_t until_info;
static uint32_t position;
static bool started;
static bool ended;
static bool half;

static size_t finish(uint8_t *dst, uint8_t *raw, uint32_t flags, size_t n) {
  flags |= ftr_info.recovered != 0U ? RECOVERED : 0U;
  flags |= started ? 0U : START;
  started = true;
  raw[0] = (uint8_t)flags;
  raw[1] = (uint8_t)sent;
  raw[2] = (uint8_t)(sent >> 8);
  uint32_t crc = fu_crc16_ccitt(FU_CRC16_CCITT_INIT, raw, n);
  raw[n] = (uint8_t)crc;
  raw[n + 1U] = (uint8_t)(crc >> 8);
  size_t len = fu_cobs_encode(dst, raw, n + 2U);
  dst[len] = 0U;
  return len + 1U;
}

static uint32_t next_name(char *entry) {
  uint32_t total = ftr_names[0].count + ftr_names[1].count;
  for (uint32_t i = 0; i < total; i++) {
    position = position + 1U < total ? position + 1U : 0U;
    uint32_t table = position < ftr_names[0].count ? 0U : 1U;
    uint32_t slot = position - table * ftr_names[0].count;
    const char *name = ftr_names[table].entries[slot];
    if (name[0] != '\0' || name[FTR_NAME_SIZE - 1U] != '\0') {
      memcpy(entry, name, FTR_NAME_SIZE);
      return ftr_names[table].id + slot + 1U;
    }
  }
  return 0U;
}

static void put_u32(uint8_t *dst, uint32_t v) {
  for (uint32_t i = 0; i < 4U; i++) {
    dst[i] = (uint8_t)(v >> (8U * i));
  }
}

static size_t info_packet(uint8_t *dst, uint8_t *raw) {
  /* read before the clock, which can change in an interrupt */
  uint32_t held = (ftr_rtt.up.wr - ftr_rtt.up.rd) & (ftr_rtt.up.size - 1U);
  raw[HEADER] = (uint8_t)ftr_info.format;
  put_u32(raw + HEADER + 1U, ftr_info.clock_hz);
  char entry[FTR_NAME_SIZE] = {0};
  uint32_t id = next_name(entry);
  raw[HEADER + 5U] = (uint8_t)id;
  raw[HEADER + 6U] = (uint8_t)(id >> 8);
  memcpy(raw + HEADER + 7U, entry, FTR_NAME_SIZE);
  put_u32(raw + HEADER + 7U + FTR_NAME_SIZE, held / 8U);
  return finish(dst, raw, INFO, HEADER + 11U + FTR_NAME_SIZE);
}

size_t ftr_packet(void *dst) {
  uint8_t raw[HEADER + EVENTS + 2U];
  FTR_ASSERT(dst != NULL);
  if (ftr_info.magic == 0U) {
    return 0U;
  }
#ifdef FTR_KEEP_LATEST
  if (ftr_info.mask != 0U) {
    return 0U;
  }
#endif
  if (until_info == 0U) {
    until_info = INFO_INTERVAL;
    return info_packet(dst, raw);
  }
  size_t n = ftr_read(raw + HEADER, EVENTS);
  if (n == 0U) {
    if (ftr_info.recovered == 0U || ended) {
      return 0U;
    }
    ended = true;
    return finish(dst, raw, END, HEADER);
  }
  until_info--;
  size_t len = finish(dst, raw, half ? SECOND_HALF : 0U, HEADER + n);
  sent += (uint32_t)n / 8U;
  uint16_t last;
  memcpy(&last, raw + HEADER + n - 2U, sizeof last);
  half = last == UPPER;
  return len;
}

#endif
