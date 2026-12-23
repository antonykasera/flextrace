# @file capture.py
# @brief Reads and writes .ftr capture files
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import json
import math
import struct

from . import __version__
from .errors import ToolError
from .names import Event

TYPE = "flextrace capture"
START = b'{"type": "flextrace capture"'
FORMAT = 4
CHUNK = struct.Struct("<QI")  # arrival time in nanoseconds, number of bytes
BUFFERED = 2**64 - 1  # arrival time of records from before the recording
WRAP = 1 << 32
RECORD = 8
MAX_LATENCY = 0.05  # seconds that a record may take to reach the host
MARK, BEGIN, END, VALUE = range(4)
ID_CONTROL = 0x3FFF


def is_upper(event):
    """Return whether word 1 of a record holds the upper 16 bits of a 32-bit sample."""
    return event >> 16 == VALUE << 14 | ID_CONTROL


def signed(value, bits):
    return value - (1 << bits) if value >> (bits - 1) else value


class Capture:
    """The records of a trace, in chunks with their arrival times."""

    def __init__(self, chunks, clock, events=None, info=None, damage=0):
        self.chunks = chunks  # [(nanoseconds or None, bytes)]
        self.clock = clock
        self.events = events or {}
        self.info = info or {}
        self.damage = damage  # bytes ignored at the end of the file

    def records(self):
        """Yield (nanoseconds or None, ticks, kind, id, value).

        The ticks are unwrapped and start at 0. The two records of a 32-bit
        sample are joined.
        """
        ticks, last, last_ns, upper = 0, None, None, None
        for ns, data in self.chunks:
            for time, event in struct.iter_unpack("<II", data):
                if last is not None:
                    step = (time - last) % WRAP
                    if last_ns is not None and ns is not None:
                        expected = (ns - last_ns) * self.clock / 1e9
                        step += max(0, round((expected - step) / WRAP)) * WRAP
                    ticks += step
                last, last_ns = time, ns
                kind, ident, value = event >> 30, event >> 16 & 0x3FFF, event & 0xFFFF
                if is_upper(event):
                    upper = value
                    continue
                if kind == VALUE:
                    value = signed(value, 16) if upper is None else signed(upper << 16 | value, 32)
                upper = None
                yield ns, ticks, kind, ident, value

    def clock_mismatch(self):
        """Return (trace seconds, host seconds) if they differ by more than 1%, or None."""
        # keep the last record of a chunk, which is the closest to the arrival time
        ends = {ns: ticks for ns, ticks, *_ in self.records() if ns is not None}
        if len(ends) < 2:
            return None
        first, last = min(ends), max(ends)
        host = (last - first) / 1e9

        def delay(ns):
            return ns * self.clock / 1e9 - ends[ns]
        # A full buffer delays the first chunks. Compare the quickest chunks of the two halves.
        middle = (first + last) / 2
        a = min((ns for ns in ends if ns <= middle), key=delay)
        b = min((ns for ns in ends if ns > middle), key=delay)
        drift = (delay(b) - delay(a)) / self.clock
        trace = host * (1 - drift / max((b - a) / 1e9, host / 2))
        if host < 1 or abs(trace - host) < max(MAX_LATENCY, host / 100):
            return None
        return trace, host


class Writer:
    def __init__(self, path, clock, events, info, spare=0):
        """Create the file, with spare bytes in the header for names found later."""
        self.header = {"type": TYPE, "format": FORMAT, "flextrace": __version__,
                       "clock_hz": clock, **info}
        line = self._line(events)
        self.room = len(line) + spare
        self.file = open(path, "wb")
        self.file.write(line.ljust(self.room) + b"\n")

    def _line(self, events):
        rows = [{"id": i, **e._asdict()} for i, e in sorted(events.items())]
        return json.dumps({**self.header, "events": rows}).encode()

    def rename(self, events):
        """Replace the names in the header."""
        line = self._line(events)
        if len(line) <= self.room:
            self.file.seek(0)
            self.file.write(line.ljust(self.room))
            self.file.seek(0, 2)

    def chunk(self, ns, data):
        self.file.write(CHUNK.pack(BUFFERED if ns is None else ns, len(data)) + data)

    def close(self):
        self.file.close()


def read(path, clock=None):
    """Read a capture file, or raw bytes of the RTT buffer. Raw bytes need the clock."""
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(START):
        if clock is None:
            raise ToolError(f"{path} is not a flextrace capture. If it holds the bytes of the "
                            "RTT buffer, pass the frequency of the timestamps with --clock.")
        used = len(data) // RECORD * RECORD
        return Capture([(None, data[:used])], clock, damage=len(data) - used)

    line, _, body = data.partition(b"\n")
    try:
        header = json.loads(line)
        if header["format"] > FORMAT:
            raise ToolError(f"{path} has capture format {header['format']}, and this version of "
                            f"flextrace reads formats up to {FORMAT}. Update flextrace.")
        clock = float(clock or header["clock_hz"])
        if not (math.isfinite(clock) and clock > 0):
            raise ValueError
        events = {int(e["id"]): Event(str(e["name"]), str(e["unit"]), float(e["scale"]),
                                    str(e.get("type", "")))
                  for e in header["events"]}
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ToolError(f"{path} is damaged. Record it again.") from None

    chunks, at = [], 0
    while at + CHUNK.size <= len(body):
        ns, size = CHUNK.unpack_from(body, at)
        if size % RECORD or at + CHUNK.size + size > len(body):
            break
        at += CHUNK.size
        chunks.append((None if ns == BUFFERED else ns, body[at: at + size]))
        at += size
    return Capture(chunks, clock, events, header, len(body) - at)
