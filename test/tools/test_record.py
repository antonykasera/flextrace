# @file test_record.py
# @brief Tests for the record command
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import json
import os
import struct
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "..", "tools")
sys.path.insert(0, TOOLS)
import ctrl_c  # noqa: E402
from flextrace import capture, record  # noqa: E402
from flextrace.elf import Elf  # noqa: E402

PROGRAM = os.environ["FTR_STREAM"]
OPENOCD = os.path.join(HERE, "fake_openocd" + (".cmd" if sys.platform == "win32" else ".py"))
SYMBOLS = Elf(PROGRAM).symbols
INFO, RTT, TASKS, QUEUES = (SYMBOLS[s][0] for s in (
    "ftr_info", "ftr_rtt", "ftr_task_names", "ftr_queue_names"))
VALID = {INFO: record.MAGIC, INFO + 4: 3, INFO + 8: 72_000_000,
         RTT: 0x47474553, RTT + 32: 64, record.CPUID: 0x410FC241}


def event(ticks, ident, kind=0, value=0):
    return struct.pack("<II", ticks, kind << 30 | ident << 16 | value).hex()


class Record(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = os.path.join(tmp.name, "t.ftr")

    def start(self, *args, elf=PROGRAM, memory=VALID, **fake):
        fake = json.dumps(dict(fake, tools=TOOLS, elf=PROGRAM, memory=memory))
        return subprocess.Popen(
            [sys.executable, "-B", os.path.join(TOOLS, "flextrace"), "record", elf,
             "-o", self.output, "--openocd", OPENOCD, *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            creationflags=ctrl_c.FLAGS,
            env=dict(os.environ, FTR_FAKE=fake, PYTHONDONTWRITEBYTECODE="1"))

    def run_tool(self, *args, **fake):
        process = self.start(*args, **fake)
        out, err = process.communicate(timeout=20)
        self.assertNotIn("Traceback", err)
        return process.returncode, out, err

    def error(self, *args, **fake):
        code, _, err = self.run_tool(*args, **fake)
        self.assertEqual(code, 1, err)
        return err

    def times(self):
        cap = capture.read(self.output)
        return [(ns is not None, ticks) for ns, ticks, *_ in cap.records()], cap

    def test_buffered_and_live_events(self):
        # the buffer holds the end of an event and two whole ones
        memory = VALID | {RTT + 36: 24, RTT + 40: 4}
        first = event(9, 9)[8:] + event(10, 1) + event(20, 2)
        code, out, err = self.run_tool("--until", "tick", memory=memory,
                                       stream=[first + event(30, 1)[:6],
                                               event(30, 1)[6:] + event(40, 3) + event(50, 1)])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("on a Cortex-M4, timestamps at 72 MHz. Press Ctrl-C to stop.", out)
        self.assertIn("4 events", out)
        got, cap = self.times()
        self.assertEqual(got, [(False, 0), (False, 10), (True, 20), (True, 30)])
        self.assertEqual((cap.clock, cap.events[1].name), (72e6, "work"))
        self.assertEqual(cap.info["core"], "Cortex-M4")

    def test_gap_after_the_buffered_events(self):
        old = "".join(event(ticks, 1) for ticks in (10, 20, 30, 40))
        loss, new = event(900, 0x3FFF, 0, 7), event(900, 3) + event(910, 1)
        memory = VALID | {RTT + 36: 32}
        for stream in ([old + loss + new], [old, loss, new]):
            code, out, err = self.run_tool("-t", "0.4", memory=memory, stream=stream)
            self.assertEqual((code, err), (0, ""))
            self.assertIn(" 2 events", out)
            got, cap = self.times()
            self.assertEqual((got, cap.damage), ([(True, 0), (True, 10)], 0))
            self.assertEqual(cap.events[1].name, "work")
        self.run_tool("-t", "0.2", "--reset", memory=memory, after_reset=memory,
                      stream=[old + loss + new])
        self.assertEqual([ticks for _, ticks in self.times()[0]], [0, 10, 20, 30, 890, 890, 900])

    def test_buffered_events_without_a_gap(self):
        old, sample = event(10, 1) + event(20, 2), event(30, 0x3FFF, 3, 1) + event(30, 5, 3)
        for new, live in (("", []), (sample, [(True, 20)])):
            self.run_tool("-t", "0.2", memory=VALID | {RTT + 36: 16}, stream=[old + new])
            self.assertEqual(self.times()[0], [(False, 0), (False, 10)] + live)

    def test_events_lost_during_the_recording(self):
        _, _, err = self.run_tool("-t", "0.3", stream=[event(1, 1), event(9, 0x3FFF, 0, 4)
                                                       + event(9, 1)])
        self.assertIn("4 events were lost", err)
        self.assertEqual([ticks for _, ticks in self.times()[0]], [0, 8, 8])

    def test_buffer_that_starts_inside_a_value(self):
        upper = 0xFFFF0001
        half, rest = event(1, 5, 3), event(2, 6)
        # rd 16 and 0 are after the upper half, 12 is inside it, 20 is inside the lower half
        for rd, previous, stream in ((16, 8, half + rest), (0, 56, half + rest),
                                     (12, 8, event(1, 0x3FFF, 3, 1)[8:] + half + rest),
                                     (20, 8, half[8:] + rest)):
            memory = VALID | {RTT + 28: 0x20000000, RTT + 36: 40, RTT + 40: rd,
                              0x20000000 + previous + 4: upper}
            code, _, err = self.run_tool("-t", "0.2", memory=memory, stream=[stream])
            self.assertEqual((code, err), (0, ""))
            self.assertEqual([ident for *_, ident, _ in capture.read(self.output).records()], [6])

    def test_older_format(self):
        code, _, err = self.run_tool("-t", "0.2", memory=VALID | {INFO + 4: 1},
                                     stream=[event(1, 1)])
        self.assertEqual((code, err), (0, ""))

    def test_task_names(self):
        def table(*entries):
            data = b"".join(name.ljust(record.ENTRY, b"\0") for name in entries)
            return {TASKS + 4 * i: word
                    for i, (word,) in enumerate(struct.iter_unpack("<I", data))}
        early = VALID | table(b"control", b"", b"old")
        late = table(b"control", b"caf\xe9\xe9\xe9\xe9\xe9\xe9\xe9\xe9\xe9\xe9\xe9\xe9", b"new")
        for fake, name in (({"after_stream": late}, "new"),
                           ({"after_stream": late, "drop": True}, "new"),
                           ({"after_stream": late, "stop": True}, "old")):
            self.run_tool("-t", "0.3", memory=early, stream=[event(1, 0x3D01, 1)], **fake)
            cap = capture.read(self.output)
            got = {i: e.name for i, e in cap.events.items() if i >= 0x3D00}
            self.assertEqual((got.pop(0x3D01), got.pop(0x3D03), len(list(cap.records()))),
                             ("control", name, 1))
            self.assertEqual(got, {0x3D02: "caf" + 12 * "\ufffd"} if name == "new" else {})

    def test_queue_names(self):
        entries = b"samples".ljust(15, b"\0") + b"\1" + bytes(15) + b"\3" + b"old".ljust(16, b"\0")
        memory = VALID | {QUEUES + 4 * i: word
                          for i, (word,) in enumerate(struct.iter_unpack("<I", entries))}
        self.run_tool("-t", "0.3", memory=memory, stream=[event(1, 0x3C01, 1, 1)])
        got = {i: (e.name, e.type) for i, e in capture.read(self.output).events.items()
               if i >= 0x3C00}
        self.assertEqual(got, {0x3C01: ("samples", "queue"), 0x3C02: ("mutex 2", "mutex")})

    def test_many_late_names(self):
        tasks = b"".join(b"%-15d\0" % i for i in range(16)).replace(b" ", b"\xe9")
        queues = b"".join(b"%-14d\0\2" % i for i in range(16)).replace(b" ", b"\xe9")
        late = {start + 4 * i: word for start, data in ((TASKS, tasks), (QUEUES, queues))
                for i, (word,) in enumerate(struct.iter_unpack("<I", data))}
        self.run_tool("-t", "0.3", stream=[event(1, 1)], after_stream=late)
        got = [i for i in capture.read(self.output).events if i >= 0x3C00]
        self.assertEqual(len(got), 32)

    def test_time_and_lost_events(self):
        code, _, err = self.run_tool("-t", "0.4", stream=[event(1, 0x3FFF, 0, 9) + event(1, 1)
                                                         + event(2, 0x3FFF, 0, 5)])
        self.assertEqual(code, 0)
        self.assertIn("5 events were lost", err)

    def test_interrupt(self):
        process = self.start(stream=[event(1, 1)])
        process.stdout.readline()
        time.sleep(0.5)
        ctrl_c.send(process)
        out, err = process.communicate(timeout=20)
        self.assertEqual((process.returncode, err), (0, ""))
        self.assertEqual(len(self.times()[0]), 1)

    def test_latest_events(self):
        def word(text):
            return struct.unpack("<8I", bytes.fromhex(text))
        ring = 0x20000000
        old = event(1, 0x3FFF, 3, 1) + event(1, 5, 3) + event(2, 0x3FFF, 1) + event(3, 7)
        turned = old[16 * 2:] + old[:16 * 2]
        memory = VALID | {INFO + 4: 5, INFO + 12: 0, RTT + 28: ring, RTT + 32: 32, RTT + 36: 16,
                          RTT + 40: 24} | {ring + 4 * i: w for i, w in enumerate(word(turned))}
        code, out, err = self.run_tool(memory=memory, commands=self.output + ".log")
        self.assertEqual((code, err), (0, ""))
        with open(self.output + ".log", encoding="utf-8") as f:
            self.assertNotIn("write_memory", f.read())
        self.assertIn("Waiting for ftr_stop. Press Ctrl-C to stop.\n", out)
        self.assertIn("t.ftr, 1 events.\n", out)
        self.assertEqual([ident for *_, ident, _ in capture.read(self.output).records()],
                         [0x3FFF, 7])

    def test_latest_events_of_a_running_trace(self):
        ring = 0x20000000
        memory = VALID | {INFO + 4: 7, INFO + 12: 31, RTT + 28: ring, RTT + 32: 32, RTT + 36: 8,
                          ring: 1, ring + 4: 6 << 16}
        for stop in ("-t", "0.2"), ("Ctrl-C",):
            open(self.output + ".log", "w").close()
            process = self.start(*(stop if stop[0] == "-t" else ()), memory=memory,
                                 commands=self.output + ".log", after_stop={INFO + 8: 5})
            process.stdout.readline()
            if stop[0] == "Ctrl-C":
                time.sleep(0.5)
                ctrl_c.send(process)
            _, err = process.communicate(timeout=20)
            self.assertEqual((process.returncode, err), (0, ""))
            self.assertEqual([i for *_, i, _ in capture.read(self.output).records()], [6])
            with open(self.output + ".log", encoding="utf-8") as f:
                writes = [line.split()[1:] for line in f if line.startswith("write_memory")]
            self.assertEqual(writes, [[hex(INFO + 12), "32", "0"], [hex(RTT + 40), "32", "8"],
                                      [hex(INFO + 12), "32", "31"]])
            self.assertEqual(capture.read(self.output).clock, 5)

    def test_recovered_events(self):
        ring = 0x20000000
        for version in 4, 5:
            memory = VALID | {INFO + 4: version, INFO + 16: 1, RTT + 28: ring, RTT + 32: 32,
                              RTT + 36: 16, RTT + 40: 8, ring + 8: 1, ring + 12: 6 << 16}
            open(self.output + ".log", "w").close()
            code, out, err = self.run_tool(memory=memory, commands=self.output + ".log")
            self.assertEqual((code, err), (0, ""))
            self.assertIn("at 72 MHz. The events are from before the last reset.\n", out)
            self.assertEqual([i for *_, i, _ in capture.read(self.output).records()], [6])
            with open(self.output + ".log", encoding="utf-8") as f:
                self.assertEqual([line.split()[1:] for line in f if line.startswith("write_mem")],
                                 [[hex(RTT + 40), "32", "16"]])
            self.assertIn("have already been saved", self.error(memory=memory | {RTT + 40: 16}))

    def test_latest_events_messages(self):
        memory = VALID | {INFO + 4: 5}
        self.assertIn("Call ftr_stop", self.error("--until", "tick", memory=memory))
        self.assertIn("No events arrived", self.error(memory=memory))

    def test_clock_change(self):
        change = event(20, 0x3FFF, 3, 0x7A) + event(20, 0x3FFE, 1, 0x1200)
        code, out, err = self.run_tool("-t", "0.3", memory=VALID | {INFO + 4: 6},
                                       stream=[event(1, 1) + change + event(8020, 1)])
        self.assertEqual((code, err), (0, ""))
        self.assertIn(" 2 events in", out)
        times, _ = self.times()
        self.assertEqual(times[-1][1], 19 + 9 * 8000)

    def test_reset(self):
        code, _, err = self.run_tool("--reset", "-t", "0.3", memory=VALID | {INFO + 8: 1},
                                     after_reset=VALID, stream=[event(1, 1)])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.times()[1].clock, 72e6)
        err = self.error("--reset", memory=VALID)
        self.assertIn("has not called ftr_init", err)

    def test_lost_connection(self):
        err = self.error(stream=[event(1, 1)], drop=True)
        self.assertIn("closed the connection", err)
        self.assertEqual(len(self.times()[0]), 1)

    def test_target_messages(self):
        self.assertIn("is not " + PROGRAM, self.error(flip=1))
        self.assertIn("has not called ftr_init", self.error(memory={}))
        self.assertIn("trace format 8", self.error(memory=VALID | {INFO + 4: 8}))
        self.assertIn("clock_hz", self.error(memory=VALID | {INFO + 8: 0}))
        self.assertIn("No events arrived", self.error("-t", "0.2"))
        other = self.output + ".elf"
        with open(PROGRAM, "rb") as f, open(other, "wb") as g:
            g.write(f.read().replace(b"ftr_info", b"xyz_info"))
        self.assertIn("does not contain flextrace", self.error(elf=other))
        self.assertIn('no event named "x"', self.error("--until", "x"))

    def test_probe_messages(self):
        for log, text in (("Error: open failed", "No debug probe was found"),
                          ("", "Another program uses the debug probe"),
                          ("Error: libusb_open() failed with LIBUSB_ERROR_ACCESS", "udev rules"),
                          ("Info : Target voltage: 0.01\nError: init mode failed", "no target")):
            self.assertIn(text, self.error(log=log))
        self.assertIn("OpenOCD did not start. Error: bad file",
                      self.error("--openocd-config", "x.cfg", log="Info : a\nError: bad file"))
        self.assertIn("was not found. Install OpenOCD", self.error("--openocd", "/none/openocd"))
        self.assertIn("No OpenOCD server answered", self.error("--server", "localhost:1"))
        self.assertIn("this is version 0.11.0.", self.error(version="0.11.0"))


if __name__ == "__main__":
    unittest.main()
