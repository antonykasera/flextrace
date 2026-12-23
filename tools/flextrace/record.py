# @file record.py
# @brief Records a trace from a running target
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import datetime
import os
import socket
import struct
import time

from . import capture, openocd
from .errors import ToolError

MAGIC, FORMAT = 0x49525446, 1  # "FTRI"
CPUID = 0xE000ED00
CORES = {0xC20: "M0", 0xC60: "M0+", 0xC21: "M1", 0xC23: "M3", 0xC24: "M4", 0xC27: "M7",
         0xD20: "M23", 0xD21: "M33", 0xD22: "M55", 0xD23: "M85", 0xD24: "M52"}
ID_CONTROL = 0x3FFF


class Target:
    """The flextrace symbols of a program and the memory behind them."""

    def __init__(self, elf, server):
        self.elf, self.server = elf, server
        self.info, self.rtt = (elf.symbols[s][0] for s in ("ftr_info", "ftr_rtt"))

    def core(self):
        part = self.server.words(CPUID, 1)[0] >> 4 & 0xFFF
        return "Cortex-" + CORES[part] if part in CORES else f"unknown, part {part:#05x}"

    def check_program(self):
        """Compare samples of the program's code with the target's memory."""
        address, code = self.elf.code()
        for at in range(0, len(code) - 63, max(64, len(code) // 16 & ~3)):
            if self.server.words(address + at, 16) != list(struct.unpack_from("<16I", code, at)):
                raise ToolError(f"The program on the target is not {self.elf.path}. "
                                "Flash it, or pass the ELF file of the program on the target.")

    def reset(self):
        self.server.run("reset halt")
        # the values from the last run stay in RAM until the startup code clears them
        self.server.run(f"write_memory {self.info:#x} 32 0")
        self.server.run(f"write_memory {self.rtt:#x} 32 0")
        self.server.run("resume")

    def wait_for_init(self, seconds=2):
        """Return the timestamp frequency once ftr_init has run."""
        deadline = time.monotonic() + seconds
        while True:
            magic, version, clock = self.server.words(self.info, 3)
            if magic == MAGIC and self.server.words(self.rtt, 1)[0]:
                break
            if time.monotonic() > deadline:
                raise ToolError("The firmware has not called ftr_init. Call it before the first "
                                "event, or record from the reset with --reset.")
            time.sleep(0.02)
        if version != FORMAT:
            raise ToolError(f"The firmware uses trace format {version}, and this version reads "
                            f"format {FORMAT}. Use the same release of the library and the tool.")
        if clock == 0:
            raise ToolError("The clock_hz argument of ftr_init is 0. Pass the frequency of the "
                            "timestamps.")
        return clock

    def pending(self):
        """Return (bytes in the buffer, offset of the read position in a record)."""
        size, wr, rd = self.server.words(self.rtt + 32, 3)
        return (wr - rd) % size if size else 0, rd % capture.RECORD


class Stream:
    """The trace as chunks of whole records with their arrival times."""

    def __init__(self, target):
        server = target.server
        self.buffered, offset = target.pending()
        self.skip = -offset % capture.RECORD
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
        """Return [(nanoseconds or None, bytes)] for the data that arrived."""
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
    """Write a capture file and return (events, lost, seconds)."""
    target = Target(elf, server)
    target.check_program()
    if reset:
        target.reset()
    clock = target.wait_for_init()
    info = {"program": os.path.basename(elf.path), "core": target.core(),
            "recorded": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    print(f"Recording {info['program']} on a {info['core']}, timestamps at {clock / 1e6:g} MHz."
          + ("" if seconds else " Press Ctrl-C to stop."), flush=True)

    stream = Stream(target)
    count = lost = 0
    live = False  # events lost before the first live one were lost before the recording
    writer = None
    begin = time.monotonic()
    try:
        done = False
        while not done and (seconds is None or time.monotonic() - begin < seconds):
            for ns, data in stream.read():
                writer = writer or capture.Writer(output, clock, events, info)
                for at in range(4, len(data), capture.RECORD):
                    event, = struct.unpack_from("<I", data, at)
                    ident, kind = event >> 16 & 0x3FFF, event >> 30
                    if ident != ID_CONTROL:
                        count += 1
                        live = live or ns is not None
                        if ident == until and ns is not None:
                            data, done = data[:at + 4], True
                            break
                    elif kind == 0 and live:
                        lost += event & 0xFFFF
                writer.chunk(ns, data)
                if done:
                    break
    except KeyboardInterrupt:
        pass
    finally:
        if writer:
            writer.close()
        stream.close()
    if not count:
        raise ToolError("No events arrived. Check that the firmware reaches its ftr_begin, "
                        "ftr_mark or ftr_value calls.")
    return count, lost, time.monotonic() - begin


def find_event(text, events):
    """Return the ID of an event given by name or by number."""
    for ident, event in events.items():
        if event.name == text:
            return ident
    try:
        return int(text, 0)
    except ValueError:
        raise ToolError(f'The program has no event named "{text}". '
                        "flextrace info lists the names.") from None
