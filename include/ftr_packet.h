/**
 * @file ftr_packet.h
 * @brief Trace packets for a serial port, USB or a network
 *
 * Copyright (c) 2026 Antony Kasera
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef FTR_PACKET_H
#define FTR_PACKET_H

#include "ftr.h"

#ifdef __cplusplus
extern "C" {
#endif

/** Size of the buffer for a packet in bytes. */
#define FTR_PACKET_SIZE 64U

/**
 * Move events from the buffer to a packet for `flextrace record`, and return
 * its length, or 0 without events to send. Must not be used while a debugger
 * reads the buffer.
 *
 * @param dst `FTR_PACKET_SIZE` bytes
 */
size_t ftr_packet(void *dst);

#ifdef __cplusplus
}
#endif

#endif /* FTR_PACKET_H */
