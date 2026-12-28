# @file link.py
# @brief Receives the packets of ftr_packet from a serial port or over TCP
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import binascii
import os
import select
import socket
import struct
import time

from . import capture, names
from .errors import ToolError

INFO, RECOVERED, SECOND_HALF, END, START = 0x01, 0x10, 0x20, 0x40, 0x80
HEADER = struct.Struct("<BH")  # flags, number of events sent before the packet
SETTINGS = struct.Struct("<BIH16sI")  # format, clock, ID and entry of a name, events in the buffer
TIMEOUT = 0.05


class SerialPort:
    def __init__(self, path, baud):
        try:
            import termios
        except ImportError:
            raise ToolError("Serial ports are not supported on this system. Forward the port over "
                            "TCP and use --tcp.") from None
        speed = getattr(termios, f"B{baud}", None)
        if speed is None:
            raise ToolError(f"The baud rate {baud} is not supported on this system.")
        self.fd = os.open(path, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            control = termios.CS8 | termios.CREAD | termios.CLOCAL
            special = termios.tcgetattr(self.fd)[6]
            termios.tcsetattr(self.fd, termios.TCSANOW, [0, 0, control, 0, speed, speed, special])
        except termios.error:
            os.close(self.fd)
            raise ToolError(f"{path} is not a serial port.") from None

    def recv(self, size):
        if not select.select([self.fd], [], [], TIMEOUT)[0]:
            raise TimeoutError
        return os.read(self.fd, size)

    def close(self):
        os.close(self.fd)


def connect(address):
    host, _, port = address.rpartition(":")
    try:
        sock = socket.create_connection((host, int(port)), 5)
    except (ValueError, OSError, OverflowError):
        raise ToolError(f"No server answered at {address}. Pass the host and the port of the "
                        "program that sends the packets.") from None
    sock.settimeout(TIMEOUT)
    return sock


def decode(frame):
    """Return the bytes of a COBS frame without its checksum, or None if it is damaged."""
    out, at = b"", 0
    while at < len(frame):
        code = frame[at]
        out += frame[at + 1:at + code]
        at += code
        if at < len(frame):
            out += b"\0"
    data, crc = out[:-2], out[-2:]
    if len(data) < HEADER.size or binascii.crc_hqx(data, 0xFFFF).to_bytes(2, "little") != crc:
        return None
    return data


class Packets:
    """The trace from a link, with a control record where events are missing."""

    def __init__(self, port):
        self.port = port
        self.rest = b""
        self.held = []
        self.names = {}
        self.clock = self.next = None  # next is the expected number of events sent
        self.damaged = self.lost = 0
        self.recovered = False
        self.waiting = 0  # events in the buffer when the recording started
        self.current = None  # frequency at the last event received
        self.end = b""  # last record received
        self.unsure = False  # true if a clock change can be among the lost events
        self.check = None  # (number of events sent, frequency after them)
        self.finished = False
        self.reason = None  # why the recording ended before the user stopped it
        self.start = time.monotonic_ns()

    @property
    def ended(self):
        return self.finished and not self.held

    def wait_for_clock(self, seconds):
        begin = time.monotonic()
        while self.clock is None and not self.finished:
            if seconds is not None and time.monotonic() - begin > seconds:
                break
            self.held += self._receive()
        if self.clock is None:
            raise ToolError("The received data contains no valid packets. Check the baud rate and "
                            "that the firmware sends the output of ftr_packet."
                            if self.damaged else
                            "No packets arrived. Check that the firmware calls ftr_packet and "
                            "sends the result.")

    def read(self):
        """Return the records that arrived, as [(nanoseconds or None, bytes)]."""
        chunks, self.held = self.held, []
        return chunks or self._receive()

    def _receive(self):
        try:
            data = self.port.recv(1 << 16)
        except TimeoutError:
            return []
        except OSError:
            data = b""
        if not data:
            self._end("The connection was closed, which ended the recording.")
        ns = time.monotonic_ns() - self.start
        *frames, self.rest = (self.rest + data).split(b"\0")
        chunks = []
        for data in map(self._packet, frames):
            old = len(data) if self.recovered else self.waiting * capture.RECORD
            self.waiting = max(0, self.waiting - len(data) // capture.RECORD)
            chunks += [(None, data[:old]), (ns, data[old:])]
        return [(t, d) for t, d in chunks if d]

    def _end(self, reason=None):
        self.finished, self.reason = True, reason

    def _packet(self, frame):
        packet = decode(frame)
        if packet is None:
            self.damaged += 1
            return b""
        flags, sent = HEADER.unpack_from(packet)
        data = packet[HEADER.size:]
        if self.next is not None and flags & START:
            self._end("The target was reset, which ended the recording.")
        if self.recovered and not flags & RECOVERED:
            self._end()
        if self.finished:
            return b""
        first = self.next is None
        gap = 0 if first else (sent - self.next) & 0xFFFF
        self.lost += gap
        self.unsure |= gap > 0
        self.next = sent
        self.recovered = bool(flags & RECOVERED)
        if flags & INFO:
            self._settings(sent, data, first)
            return b""
        self.next = sent + len(data) // capture.RECORD
        if flags & END:
            self._end()
        if flags & SECOND_HALF and (first or self.lost):
            data = data[capture.RECORD:]
            sent += 1
        data = self._follow_clock(sent, data)
        if self.lost and data:
            mark = capture.MARK << 30 | capture.ID_CONTROL << 16 | self.lost & 0xFFFF
            data = data[:4] + struct.pack("<I", mark) + data
            self.lost = 0
        return data

    def _follow_clock(self, sent, data):
        """Add clock records to the data if a change was in a lost packet."""
        at = 0
        if self.check:
            count, clock = self.check
            at = (count - sent & 0xFFFF) * capture.RECORD
            if at < len(data):
                self.check = None
                self._note_clock(data[:at])
                if clock != self.current:
                    time, = struct.unpack_from("<I", data, at)
                    data = data[:at] + capture.clock_records(time, clock) + data[at:]
            else:
                at = 0
        self._note_clock(data[at:])
        return data

    def _note_clock(self, data):
        for kind, clock in capture.clocks([self.end, data]):
            if kind == capture.BEGIN:
                self.current = clock
        self.end = data[-capture.RECORD:] or self.end

    def _settings(self, sent, data, first):
        version, self.clock, ident, entry, waiting = SETTINGS.unpack(data)
        if first:
            self.waiting, self.current = waiting, self.clock
        if self.unsure:
            self.check, self.unsure = (sent + waiting, self.clock), False
        if version > capture.NEWEST:
            raise ToolError(capture.newer_format("The firmware uses trace format", version,
                                                 capture.NEWEST))
        if ident:
            self.names[ident] = names.from_entry(ident, entry)

    def close(self):
        self.port.close()
