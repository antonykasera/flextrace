# @file record.py
# @brief Records a trace from a running target
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import datetime
import os
import signal
import socket
import struct
import time

from . import capture, names, openocd
from .errors import ToolError

MAGIC = 0x49525446  # "FTRI"
ENTRY = 16  # bytes per entry in ftr_task_names and ftr_queue_names
HEADER_ROOM = 180  # bytes that an entry can take in the header of a capture
LINK_NAMES = 128  # names that fit in the header of a capture from a link
CPUID = 0xE000ED00
CORES = {0xC20: "M0", 0xC60: "M0+", 0xC21: "M1", 0xC23: "M3", 0xC24: "M4", 0xC27: "M7",
         0xD20: "M23", 0xD21: "M33", 0xD22: "M55", 0xD23: "M85", 0xD24: "M52"}

NO_EVENTS = ("No events arrived. Check that the firmware reaches its ftr_begin, ftr_mark or "
             "ftr_value calls.")


class Target:
    def __init__(self, elf, server):
        self.elf, self.server = elf, server
        self.info, self.rtt = (elf.symbols[s][0] for s in ("ftr_info", "ftr_rtt"))

    def core(self):
        part = self.server.words(CPUID, 1)[0] >> 4 & 0xFFF
        return "Cortex-" + CORES[part] if part in CORES else f"unknown, part {part:#05x}"

    def check_program(self):
        """Compare parts of the code in the ELF file with the target's memory."""
        address, code = self.elf.code()
        for at in range(0, len(code) - 63, max(64, len(code) // 16 & ~3)):
            if self.server.words(address + at, 16) != list(struct.unpack_from("<16I", code, at)):
                raise ToolError(f"The program on the target is not {self.elf.path}. "
                                "Flash it, or pass the ELF file of the program on the target.")

    def reset(self):
        self.server.run("reset halt")
        # RAM keeps the values of the last run until the startup code clears it
        self.server.run(f"write_memory {self.info:#x} 32 0")
        self.server.run(f"write_memory {self.rtt:#x} 32 0")
        self.server.run("resume")

    def wait_for_init(self, seconds=2):
        """Wait for ftr_init and return the format and the frequency of the timestamps."""
        deadline = time.monotonic() + seconds
        while True:
            magic, version, clock = self.server.words(self.info, 3)
            if magic == MAGIC and self.server.words(self.rtt, 1)[0]:
                break
            if time.monotonic() > deadline:
                raise ToolError("The firmware has not called ftr_init. Call it before the first "
                                "event, or record from the reset with --reset.")
            time.sleep(0.02)
        if version > capture.NEWEST:
            raise ToolError(capture.newer_format("The firmware uses trace format", version,
                                                 capture.NEWEST))
        if clock == 0:
            raise ToolError("The clock_hz argument of ftr_init is 0. Pass the frequency of the "
                            "timestamps.")
        return version, clock

    def clock(self):
        """Return the frequency of the timestamps at the last event in the buffer."""
        return self.server.words(self.info + 8, 1)[0]

    def recovered(self):
        # firmware older than ftr_recover has a shorter ftr_info
        return (self.elf.symbols["ftr_info"][1] >= 20
                and self.server.words(self.info + 16, 1)[0] == 1)

    def discard(self):
        """Empty the buffer. After the next reset, ftr_recover returns false."""
        wr, = self.server.words(self.rtt + 36, 1)
        self.server.run(f"write_memory {self.rtt + 40:#x} 32 {wr}")

    def slots(self):
        """Return the number of tasks and queues that can have a name."""
        return sum(self.elf.symbols.get(table, (0, 0))[1] // ENTRY
                   for table in ("ftr_task_names", "ftr_queue_names"))

    def table(self, name):
        address, size = self.elf.symbols.get(name, (0, 0))
        if size:
            words = self.server.words(address, size // 4)
            yield from enumerate(struct.iter_unpack(f"{ENTRY}s", struct.pack(f"<{size // 4}I",
                                                                             *words)), 1)

    def names(self):
        return {base + number: names.from_entry(base + number, entry)
                for name, base in (("ftr_task_names", names.ID_TASK),
                                   ("ftr_queue_names", names.ID_QUEUE))
                for number, (entry,) in self.table(name)
                if (entry[-1] in names.QUEUE_TYPES if base == names.ID_QUEUE else entry[0])}

    def pending(self):
        """Return the bytes in the buffer and the bytes to skip before the first whole event."""
        buf, size, wr, rd = self.server.words(self.rtt + 28, 4)
        if wr == rd or not size:
            return 0, 0
        skip = -rd % capture.RECORD
        # a previous recording can end between the two records of a 32-bit sample
        previous = (rd + skip - capture.RECORD) % size
        if capture.is_upper(self.server.words(buf + previous + 4, 1)[0]):
            skip += capture.RECORD
        return (wr - rd) % size, skip

    def wait_for_stop(self, seconds):
        # Ctrl-C must not interrupt a command on the Tcl port
        pressed = []
        previous = signal.signal(signal.SIGINT, lambda *_: pressed.append(True))
        try:
            begin = time.monotonic()
            while (self.server.words(self.info + 12, 1)[0] and not pressed
                   and (seconds is None or time.monotonic() - begin < seconds)):
                time.sleep(0.05)
        finally:
            signal.signal(signal.SIGINT, previous)

    def latest(self):
        """Return the records in the buffer. A running trace is stopped, read and emptied."""
        mask, = self.server.words(self.info + 12, 1)
        if mask:
            self.server.run(f"write_memory {self.info + 12:#x} 32 0")
            time.sleep(0.01)  # the firmware may be writing an event
        _, skip = self.pending()
        buf, size, wr, rd = self.server.words(self.rtt + 28, 4)
        data = struct.pack(f"<{size // 4}I", *self.server.words(buf, size // 4))
        if mask:
            self.discard()
            self.server.run(f"write_memory {self.info + 12:#x} 32 {mask}")
        return (data[rd:] + data[:wr] if wr < rd else data[rd:wr])[skip:]


class Stream:
    ended = False

    def __init__(self, target):
        server = target.server
        self.buffered, self.skip = target.pending()
        self.rest = b""
        port = openocd.free_port()
        server.run("catch {rtt stop}")
        server.run(f'rtt setup {target.rtt:#x} 24 "SEGGER RTT"')
        server.run("rtt polling_interval 1")
        server.run("rtt start")
        server.run(f"rtt server start {port} 0")
        self.server, self.port = server, port
        self.sock = socket.create_connection((server.host, port), 5)
        self.sock.settimeout(0.05)
        self.start = time.monotonic_ns()

    def read(self):
        """Return the data that arrived, as [(nanoseconds or None, bytes)]."""
        try:
            data = self.sock.recv(1 << 16)
        except socket.timeout:
            return []
        except OSError:
            data = b""
        if not data:
            raise ToolError("OpenOCD closed the connection. Check the probe's USB cable.")
        ns = time.monotonic_ns() - self.start
        skipped = min(self.skip, len(data))
        self.skip -= skipped
        self.buffered -= skipped
        data = self.rest + data[skipped:]
        whole = len(data) // capture.RECORD * capture.RECORD
        data, self.rest = data[:whole], data[whole:]
        old, self.buffered = data[:max(0, self.buffered)], self.buffered - whole
        chunks = [(None, old), (ns, data[len(old):])]
        return [(t, d) for t, d in chunks if d]

    def close(self):
        self.sock.close()
        for command in (f"rtt server stop {self.port}", "rtt stop"):
            try:
                self.server.run(command)
            except ToolError:
                pass


def record(elf, server, output, events, seconds=None, until=None, reset=False):
    """Return (events, lost, seconds), with None for the seconds under FTR_KEEP_LATEST."""
    server.check_version()
    target = Target(elf, server)
    target.check_program()
    if reset:
        target.reset()
    version, clock = target.wait_for_init()
    keep = version in capture.KEEP_LATEST
    if keep and until is not None:
        raise ToolError("--until cannot be used with FTR_KEEP_LATEST. Call ftr_stop in the "
                        "firmware after the event.")
    info = {"program": os.path.basename(elf.path), "core": target.core(),
            "recorded": now()}
    recovered = target.recovered()
    if recovered and not target.pending()[0]:
        raise ToolError("The events from before the reset have already been saved. Reset the "
                        "target to start a new trace.")
    print(f"Recording {info['program']} on a {info['core']}, timestamps at {clock / 1e6:g} MHz."
          + (" The events are from before the last reset." if recovered
             else (" Waiting for ftr_stop." if keep else "")
             + ("" if seconds else " Press Ctrl-C to stop.")), flush=True)

    if keep or recovered:
        target.wait_for_stop(seconds)
        data = target.latest()
        if not data:
            raise ToolError(NO_EVENTS)
        clock = target.clock()
        writer = capture.Writer(output, clock, {**events, **target.names()}, info)
        writer.chunk(None, data)
        writer.close()
        if recovered:
            target.discard()
        return sum(1 for _, _, _, ident, _ in capture.read(output).records()
                   if ident != capture.ID_CONTROL), 0, None

    events = {**events, **target.names()}
    return save(Stream(target), target.names, target.slots() * HEADER_ROOM, output, clock, events,
                info, seconds, until, keep_old=reset)


def record_link(packets, program, output, events, seconds=None, until=None):
    """Write a capture file from packets and return (events, lost, seconds)."""
    packets.wait_for_clock(seconds)
    print(f"Recording {program}, timestamps at {packets.clock / 1e6:g} MHz."
          + (" The events are from before the last reset." if packets.recovered else "")
          + ("" if seconds else " Press Ctrl-C to stop."), flush=True)
    info = {"program": program, "recorded": now()}
    return save(packets, lambda: packets.names, LINK_NAMES * HEADER_ROOM, output, packets.clock,
                events, info, seconds, until)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def save(stream, get_names, room, output, clock, events, info, seconds, until, keep_old=False):
    count = lost = 0
    live = False  # true after the first event recorded since the start
    writer = None
    begin = time.monotonic()
    try:
        done = False
        while not (done or stream.ended) and (
                seconds is None or time.monotonic() - begin < seconds):
            for ns, data in stream.read():
                writer = writer or capture.Writer(output, clock, events, info, room)
                if (ns is not None and not live and not keep_old
                        and capture.is_loss(struct.unpack_from("<I", data, 4)[0])):
                    # the gap can be much longer than the recording
                    writer.clear()
                    count, data = 0, data[capture.RECORD:]
                for at in range(4, len(data), capture.RECORD):
                    event, = struct.unpack_from("<I", data, at)
                    ident = event >> 16 & 0x3FFF
                    if ident < capture.ID_CLOCK:
                        count += 1
                        live = live or ns is not None
                        if ident == until and ns is not None:
                            data, done = data[:at + 4], True
                            break
                    elif capture.is_loss(event) and live:
                        lost += event & 0xFFFF
                writer.chunk(ns, data)
                if done:
                    break
    except KeyboardInterrupt:
        pass
    finally:
        if writer:
            try:
                # tasks and queues can have been created during the recording
                writer.rename({**events, **get_names()})
            except ToolError:
                pass
            writer.close()
        stream.close()
    if not count:
        raise ToolError(NO_EVENTS)
    return count, lost, time.monotonic() - begin
