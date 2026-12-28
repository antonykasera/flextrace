# @file capture.py
# @brief Reads and writes .ftr capture files
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import collections
import json
import math
import struct

from . import __version__
from .errors import ToolError
from .names import EARLIER, ID_EXCEPTION, ID_QUEUE, ID_TASK, Event, from_entry

TYPE = "flextrace capture"
START = b'{"type": "flextrace capture"'
FORMAT = 5
KEEP_LATEST = 5, 7  # formats of firmware built with FTR_KEEP_LATEST
NEWEST = 7  # format of firmware
CHUNK = struct.Struct("<QI")  # arrival time in nanoseconds, number of bytes
BUFFERED = 2**64 - 1  # arrival time of records from before the recording
WRAP = 1 << 32
RECORD = 8
MAX_LATENCY = 0.05  # seconds that a record may take to reach the host
MARK, BEGIN, END, VALUE = range(4)
ID_CLOCK = 0x3FFE
ID_CONTROL = 0x3FFF
NAME_PATTERN = struct.pack("<H", END << 14 | ID_CONTROL)
CLOCK_PATTERNS = [struct.pack("<H", kind << 14 | ID_CLOCK) for kind in (BEGIN, END)]


def newer_format(subject, version, known):
    return (f"{subject} {version}, and this version of flextrace reads formats up to {known}. "
            "Update flextrace.")


def is_upper(event):
    """Return whether word 1 of a record holds the upper 16 bits of a 32-bit sample."""
    return event >> 16 == VALUE << 14 | ID_CONTROL


def is_loss(event):
    """Return whether word 1 of a record reports lost events."""
    return event >> 16 == MARK << 14 | ID_CONTROL


def clock_records(time, clock):
    """Return the records for a new frequency of the timestamps."""
    return struct.pack("<IIII", time, (VALUE << 14 | ID_CONTROL) << 16 | clock >> 16,
                       time, (BEGIN << 14 | ID_CLOCK) << 16 | clock & 0xFFFF)


def clocks(chunks):
    """Yield (kind, frequency) of the clock records. BEGIN has the new frequency."""
    end = b""
    for data in chunks:
        # a record of a 32-bit value can be at the end of the previous chunk
        data = end + data
        end = data[-RECORD:]
        if any(pattern in data for pattern in CLOCK_PATTERNS):
            upper = None
            for _, event in struct.iter_unpack("<II", data):
                if event >> 16 & 0x3FFF == ID_CLOCK and upper is not None:
                    clock = upper << 16 | event & 0xFFFF
                    if clock:
                        yield event >> 30, clock
                upper = event & 0xFFFF if is_upper(event) else None


def signed(value, bits):
    return value - (1 << bits) if value >> (bits - 1) else value


class NameRecords:
    """Finds the names in the control records. An ID is followed by 8 records of 2 characters."""

    def __init__(self):
        self.left, self.entry = 0, None

    def starts(self, event):
        """Return whether word 1 of a record is the ID, and collect the characters in entry."""
        if event >> 16 != END << 14 | ID_CONTROL:
            if is_loss(event):
                self.left = 0
            return False
        if self.left:
            self.left -= 1
            self.entry += (event & 0xFFFF).to_bytes(2, "little")
            return False
        # the first records of a name can be missing at the start of a capture
        if not ID_QUEUE <= event & 0xFFFF < ID_EXCEPTION:
            return False
        self.left, self.entry = 8, bytearray()
        return True


class Capture:
    def __init__(self, chunks, clock, events=None, info=None, damage=0):
        self.chunks = chunks  # [(nanoseconds or None, bytes)]
        self.clock = clock
        self.events = events or {}
        self.info = info or {}
        self.damage = damage  # bytes ignored at the end of the file
        self.earlier = self._earlier_names()
        self.first_clock = clock
        self.changes = list(clocks(data for _, data in chunks))
        if self.changes:
            kind, old = self.changes[0]
            if kind == END:
                self.first_clock = old
            # the highest frequency keeps the resolution of the timestamps
            self.clock = max(self.first_clock, *(new for _, new in self.changes))

    def _earlier_names(self):
        """Return {id: [number of the name per use of the ID]} and add the names to events."""
        entries, names = collections.defaultdict(list), NameRecords()
        if any(NAME_PATTERN in data for _, data in self.chunks):
            for _, data in self.chunks:
                for _, event in struct.iter_unpack("<II", data):
                    if names.starts(event):
                        entries[event & 0xFFFF].append(names.entry)
        for ident, old in entries.items():
            entries[ident] = [from_entry(ident, bytes(e.ljust(16, b"\0"))) for e in old]
        numbers = {}
        for ident, old in entries.items():
            uses = {self.events.get(ident): 0}
            numbers[ident] = [uses.setdefault(event, len(uses)) for event in old] + [0]
            self.events |= {ident + EARLIER * n: event for event, n in uses.items() if n}
        return numbers

    def records(self):
        """Yield (nanoseconds or None, unwrapped ticks, kind, id, value).

        The ticks have the frequency self.clock. If the clock changes, the frequencies are
        yielded as values of ID_CONTROL.
        """
        ticks, last, last_ns, upper = 0, None, None, None
        clock, changed_at, counted = self.first_clock, 0, 0
        uses = {ident: iter(numbers) for ident, numbers in self.earlier.items()}
        current = {ident: next(numbers) for ident, numbers in uses.items()}
        names = NameRecords()
        for ns, data in self.chunks:
            for time, event in struct.iter_unpack("<II", data):
                if last is None:
                    if self.changes:
                        yield ns, 0, VALUE, ID_CONTROL, clock
                else:
                    step = (time - last) % WRAP
                    if last_ns is not None and ns is not None:
                        expected = (ns - last_ns) * clock / 1e9
                        step += max(0, round((expected - step) / WRAP)) * WRAP
                    counted += step
                    ticks = changed_at + (counted if clock == self.clock else
                                          round(counted * self.clock / clock))
                last, last_ns = time, ns
                kind, ident, value = event >> 30, event >> 16 & 0x3FFF, event & 0xFFFF
                if is_upper(event):
                    upper = value
                    continue
                if ident == ID_CLOCK:
                    if kind == BEGIN and upper is not None and (upper or value):
                        clock, changed_at, counted = upper << 16 | value, ticks, 0
                        yield ns, ticks, VALUE, ID_CONTROL, clock
                    upper = None
                    continue
                if kind == VALUE:
                    value = signed(value, 16) if upper is None else signed(upper << 16 | value, 32)
                upper = None
                if current:
                    if names.starts(event):
                        current[value] = next(uses[value])
                    elif kind == BEGIN and ID_TASK <= ident < ID_EXCEPTION:
                        value |= current.get(ID_TASK + (value & 0xFF), 0) << 16
                    ident += EARLIER * current.get(ident, 0)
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
        line = self._line(events)
        if len(line) <= self.room:
            self.file.seek(0)
            self.file.write(line.ljust(self.room))
            self.file.seek(0, 2)

    def clear(self):
        """Remove the chunks that have been written."""
        self.file.seek(self.room + 1)
        self.file.truncate()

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
            raise ToolError(newer_format(f"{path} has capture format", header["format"], FORMAT))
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
