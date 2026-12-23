# @file capture.py
# @brief The .ftr capture file: a JSON line, then the records with arrival times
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
FORMAT = 1
CHUNK = struct.Struct("<QI")  # nanoseconds since the start, bytes that follow
BUFFERED = 2**64 - 1  # in place of the time, for records older than the recording
WRAP = 1 << 32
RECORD = 8
MAX_LATENCY = 0.05  # seconds from the target's buffer to the host


class Capture:
    """Chunks of whole records with their arrival times, and the settings of the trace."""

    def __init__(self, chunks, clock, events=None, info=None, damage=0):
        self.chunks = chunks  # [(nanoseconds or None, bytes)]
        self.clock = clock
        self.events = events or {}
        self.info = info or {}
        self.damage = damage  # bytes ignored at the end of the file

    def records(self):
        """Yield (nanoseconds or None, ticks, kind, id, value).

        The ticks are unwrapped and start at 0.
        """
        ticks, last, last_ns = 0, None, None
        for ns, data in self.chunks:
            for time, event in struct.iter_unpack("<II", data):
                if last is not None:
                    step = (time - last) % WRAP
                    if last_ns is not None and ns is not None:
                        expected = (ns - last_ns) * self.clock / 1e9
                        step += max(0, round((expected - step) / WRAP)) * WRAP
                    ticks += step
                last, last_ns = time, ns
                yield ns, ticks, event >> 30, event >> 16 & 0x3FFF, event & 0xFFFF

    def clock_mismatch(self):
        """Return (trace seconds, host seconds) if they differ by more than 1%, or None."""
        # the last record of a chunk is the closest to the arrival time
        ends = {ns: ticks for ns, ticks, *_ in self.records() if ns is not None}
        if len(ends) < 2:
            return None
        first, last = min(ends), max(ends)
        host = (last - first) / 1e9

        def delay(ns):
            return ns * self.clock / 1e9 - ends[ns]
        # a full buffer delays the first chunks, so compare the quickest one of each half
        middle = (first + last) / 2
        a = min((ns for ns in ends if ns <= middle), key=delay)
        b = min((ns for ns in ends if ns > middle), key=delay)
        drift = (delay(b) - delay(a)) / self.clock
        trace = host * (1 - drift / max((b - a) / 1e9, host / 2))
        if host < 1 or abs(trace - host) < max(MAX_LATENCY, host / 100):
            return None
        return trace, host


class Writer:
    """Writes a capture file while the trace arrives."""

    def __init__(self, path, clock, events, info):
        header = {"type": TYPE, "format": FORMAT, "flextrace": __version__, "clock_hz": clock,
                  **info, "events": [{"id": i, **e._asdict()} for i, e in sorted(events.items())]}
        self.file = open(path, "wb")
        self.file.write(json.dumps(header).encode() + b"\n")

    def chunk(self, ns, data):
        self.file.write(CHUNK.pack(BUFFERED if ns is None else ns, len(data)) + data)

    def close(self):
        self.file.close()


def read(path, clock=None):
    """Read a capture file, or the raw bytes of an RTT buffer with their clock."""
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
            raise ToolError(f"{path} has capture format {header['format']}, and this version reads "
                            f"up to {FORMAT}. Update flextrace.")
        clock = float(clock or header["clock_hz"])
        if not (math.isfinite(clock) and clock > 0):
            raise ValueError
        events = {int(e["id"]): Event(str(e["name"]), str(e["unit"]), float(e["scale"]))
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
