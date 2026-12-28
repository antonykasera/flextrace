# @file test_convert.py
# @brief Tests for the convert and info commands
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
TOOL = os.path.join(ROOT, "tools", "flextrace")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ctrl_c  # noqa: E402
import flextrace  # noqa: E402
from flextrace import capture, chrome as fd, names, perfetto  # noqa: E402
from flextrace.elf import Elf  # noqa: E402
from flextrace.names import Event  # noqa: E402


def pack(*events):
    return b"".join(struct.pack("<II", t & 0xFFFFFFFF, k << 30 | i << 16 | v & 0xFFFF)
                    for t, k, i, v in events)


def convert(data, clock, events=None):
    return {"traceEvents": list(fd.convert(capture.Capture([(None, data)], clock, events)))}


def rows(trace):
    return [(e["ph"], e["tid"], e["ts"]) for e in trace["traceEvents"] if e["ph"] != "M"]


class Convert(unittest.TestCase):
    def test_kinds(self):
        data = pack((10, fd.BEGIN, 1, 0), (30, fd.VALUE, 2, -7),
                    (40, fd.MARK, 3, 0), (50, fd.END, 1, 0))
        trace = convert(data, 1e6, {1: Event("loop"), 2: Event("level", "%", 0.5)})
        self.assertEqual(rows(trace), [("B", 1, 0), ("C", 2, 20), ("i", 3, 30), ("E", 1, 40)])
        events = trace["traceEvents"]
        self.assertEqual([e["args"]["name"] for e in events if e["ph"] == "M"],
                         ["firmware", "loop", "level", "event 3"])
        self.assertEqual([e["args"] for e in events if e["ph"] == "C"], [{"%": -3.5}])

    def test_interrupts(self):
        tick, irq = names.ID_EXCEPTION + 15, names.ID_EXCEPTION + 44
        data = pack((0, fd.BEGIN, tick, 0), (1, fd.BEGIN, irq, 0), (2, fd.END, irq, 0),
                    (3, fd.MARK, 1, 0), (9, fd.MARK, fd.ID_CONTROL, 4))
        trace = convert(data, 1e6, {tick: Event("SysTick_Handler")})
        self.assertEqual(rows(trace), [("B", tick, 0), ("B", irq, 1), ("E", irq, 2),
                                       ("i", 1, 3), ("E", tick, 3), ("i", fd.ID_CONTROL, 9)])
        self.assertEqual([(e["pid"], e["args"]["name"]) for e in trace["traceEvents"]
                          if e["ph"] == "M"],
                         [(0, "firmware"), (1, "interrupts"), (1, "SysTick_Handler"),
                          (1, "IRQ 28"), (0, "event 1"), (0, "recording")])
        self.assertEqual({e["pid"] for e in trace["traceEvents"] if e.get("tid") in (tick, irq)},
                         {1})

    def test_arguments(self):
        data = pack((0, fd.BEGIN, 1, 0), (1, fd.END, 1, 0), (2, fd.BEGIN, 1, 0xFFFF),
                    (3, fd.MARK, 2, 7), (4, fd.VALUE, 3, 9), (4, fd.MARK, 3, 0),
                    (5, fd.END, 1, 0))
        self.assertEqual([(e["ph"], e.get("args")) for e in convert(data, 1e6)["traceEvents"]
                          if e["ph"] != "M"],
                         [("B", {"arg": 0}), ("E", None), ("B", {"arg": 65535}),
                          ("i", {"arg": 7}), ("C", {"value": 9}), ("i", None), ("E", None)])

    def test_32_bit_values(self):
        def value(t, v):
            return (t, fd.VALUE, fd.ID_CONTROL, v >> 16), (t, fd.VALUE, 2, v)
        values = 70000, -70000, 40000, 5, -1, 2**31 - 1, -2**31
        data = pack(*(r for v in values for r in value(3, v)), (4, fd.VALUE, 2, -5),
                    (5, fd.VALUE, fd.ID_CONTROL, 1), (5, fd.MARK, 1, 0), (6, fd.VALUE, 2, 9))
        trace = convert(data, 1e6, {2: Event("level", "%", 0.5)})
        self.assertEqual([e["args"]["%"] for e in trace["traceEvents"] if e["ph"] == "C"],
                         [v / 2 for v in (*values, -5, 9)])

    def test_32_bit_value_across_chunks(self):
        cap = capture.Capture([record(1, (0, fd.VALUE, fd.ID_CONTROL, 1)),
                               record(2, (0, fd.VALUE, 2, 4))], 1e6)
        self.assertEqual(list(cap.records()), [(2, 0, fd.VALUE, 2, 65540)])

    def test_time_wraps(self):
        data = pack((0xFFFFFFF0, 0, 1, 0), (0x10, 0, 1, 0), (0x08, 0, 1, 0))
        self.assertEqual([t for _, _, t in rows(convert(data, 1e6))],
                         [0, 32, 32 + 2**32 - 8])

    def test_lost_events_close_spans(self):
        data = pack((0, fd.BEGIN, 1, 0), (5, fd.BEGIN, 1, 0), (90, fd.MARK, fd.ID_CONTROL, 4),
                    (90, fd.END, 1, 0), (95, fd.BEGIN, 1, 0))
        trace = convert(data, 1e6)
        self.assertEqual(rows(trace), [("B", 1, 0), ("B", 1, 5), ("E", 1, 5), ("E", 1, 5),
                                       ("i", fd.ID_CONTROL, 90), ("B", 1, 95)])
        lost = [e for e in trace["traceEvents"] if e["name"] == "events lost"]
        self.assertEqual([(e["name"], e["s"], e["args"]) for e in lost],
                         [("events lost", "t", {"count": 4})])

    def test_reserved_control_records(self):
        data = pack((0, fd.BEGIN, 1, 0), (5, fd.END, fd.ID_CONTROL, 9),
                    (8, fd.END, 1, 0))
        self.assertEqual(rows(convert(data, 1e6)), [("B", 1, 0), ("E", 1, 8)])

    def test_restart_closes_spans(self):
        trace = convert(pack((0, fd.BEGIN, 1, 0), (5, fd.MARK, 2, 0), (90, fd.BEGIN, fd.ID_CONTROL, 0),
                             (95, fd.END, 1, 0)), 1e6)
        self.assertEqual(rows(trace), [("B", 1, 0), ("i", 2, 5), ("E", 1, 5),
                                       ("i", fd.ID_CONTROL, 90)])
        self.assertEqual(trace["traceEvents"][-1]["name"], "trace restarted")

    def test_end_without_begin(self):
        self.assertEqual(rows(convert(pack((0, fd.END, 1, 0)), 1e6)), [])


def record(ns, *events):
    return ns, pack(*events)


class Capture(unittest.TestCase):
    def ticks(self, *chunks, clock=1e6):
        return [r[1] for r in capture.Capture(list(chunks), clock).records()]

    def test_wraps_between_chunks(self):
        wrap = 2**32
        for ticks in (5, wrap - 9, wrap + 5, 3 * wrap + 5):
            for late in (0, 20_000_000):
                got = self.ticks(record(0, (100, 0, 1, 0)),
                                 record(ticks * 1000 + late, (100 + ticks, 0, 1, 0)))
                self.assertEqual(got, [0, ticks])

    def test_buffered_records(self):
        cap = capture.Capture([record(None, (5, 0, 1, 0)), record(9, (7, 0, 1, 0))], 1e6)
        self.assertEqual([(e["name"], e["ts"]) for e in fd.convert(cap)
                          if e["ph"] == "i"],
                         [("event 1", 0), ("recording started", 2), ("event 1", 2)])

    def test_clock_mismatch(self):
        def mismatch(hz):
            return capture.Capture([record(None, (0, 0, 1, 0)), record(0, (5, 0, 1, 0)),
                                    record(2 * 10**9, (5 + hz * 2, 0, 1, 0))], 1e6
                                   ).clock_mismatch()
        self.assertIsNone(mismatch(1_000_000))
        self.assertIsNone(mismatch(1_020_000))
        self.assertEqual(mismatch(8_000_000), (16, 2))

    def test_clock_with_a_full_buffer(self):
        def mismatch(hz, backlog=200):
            # the recording starts with a full buffer and catches up in 0.4 s
            chunks = [record(ms * 10**6, ((ms - max(0, backlog - ms // 2)) * hz // 1000, 0, 1, 0))
                      for ms in range(backlog, 2000 + backlog, 10)]
            return capture.Capture(chunks, 1e6).clock_mismatch()
        self.assertIsNone(mismatch(1_000_000))
        for hz in (900_000, 1_100_000):
            trace, host = mismatch(hz)
            self.assertAlmostEqual(trace / host, hz / 1e6, delta=0.02)


def clock_change(t, old, new):
    return [(t, kind, ident, value) for clock, change in ((old, fd.END), (new, fd.BEGIN))
            for kind, ident, value in ((fd.VALUE, fd.ID_CONTROL, clock >> 16),
                                       (change, fd.ID_CLOCK, clock))]


class ClockChanges(unittest.TestCase):
    EVENTS = [(0, fd.MARK, 1, 0), (1000, fd.MARK, 1, 0), *clock_change(3000, 1_000_000, 100_000),
              (3100, fd.MARK, 1, 0), *clock_change(3200, 100_000, 4_000_000),
              (7202, fd.MARK, 1, 0)]

    def times(self, data, clock):
        return [(e["ph"], e["ts"]) for e in convert(data, clock)["traceEvents"]
                if e["ph"] != "M"]

    def test_times(self):
        for clock in 4_000_000, 1_000_000, 123_457:
            got = self.times(pack(*self.EVENTS), clock)
            self.assertEqual([ph for ph, _ in got], list("CiiCiCi"))
            for (_, us), expected in zip(got, (0, 0, 1000, 3000, 4000, 5000, 6000.5)):
                self.assertAlmostEqual(us, expected, places=3)

    def test_counter(self):
        trace = convert(pack(*self.EVENTS), 1e6)["traceEvents"]
        self.assertEqual([e["args"] for e in trace if e["ph"] == "C"],
                         [{"MHz": 1.0}, {"MHz": 0.1}, {"MHz": 4.0}])
        self.assertIn("clock", [e["args"]["name"] for e in trace if e["ph"] == "M"])

    def test_change_cut_at_the_start(self):
        for cut, expected in (1, (0, 0, 1000, 2000, 3000.5)), (3, (0, 1000, 2000, 3000.5)):
            got = self.times(pack(*self.EVENTS[2 + cut:]), 4_000_000)
            self.assertEqual(len(got), len(expected))
            for (_, us), want in zip(got, expected):
                self.assertAlmostEqual(us, want, places=3)

    def test_change_in_two_chunks(self):
        data = pack(*self.EVENTS)
        for cut in range(8, len(data), 8):
            cap = capture.Capture([(None, data[:cut]), (None, data[cut:])], 2e6)
            self.assertEqual([t // 4 for _, t, *_ in cap.records()],
                             [0, 0, 1000, 3000, 4000, 5000, 6000])

    def test_wraps(self):
        for old, new, ticks in (1_000_000, 100_000_000, 10**10), (100_000_000, 1_000_000, 10**8):
            chunks = [(0, pack((0, fd.MARK, 1, 0), *clock_change(0, old, new))),
                      (100 * 10**9, pack((ticks, fd.MARK, 1, 0)))]
            cap = capture.Capture(chunks, old)
            *_, last = cap.records()
            self.assertEqual(last[1] / cap.clock, 100)

    def test_frequency_of_zero(self):
        got = self.times(pack((0, fd.MARK, 1, 0), *clock_change(5, 0, 0), (9, fd.MARK, 1, 0)), 1e6)
        self.assertEqual(got, [("i", 0), ("i", 9)])


class CommandLine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def file(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def run_tool(self, *args, command="convert"):
        return subprocess.run([sys.executable, "-B", TOOL, command, *args],
                              capture_output=True, text=True)

    def capture(self, *chunks, **info):
        path = os.path.join(self.dir, "t.ftr")
        writer = capture.Writer(path, 1e6, {1: Event("loop"), 2: Event("level", "%", 0.1)}, info)
        for ns, data in chunks:
            writer.chunk(ns, data)
        writer.close()
        return path

    def test_capture_file(self):
        path = self.capture(record(None, (0, 0, 1, 0)), record(5, (2, fd.VALUE, 2, 30)))
        cap = capture.read(path)
        self.assertEqual(cap.chunks, [record(None, (0, 0, 1, 0)), record(5, (2, 3, 2, 30))])
        self.assertEqual((cap.info["format"], cap.clock, cap.damage), (5, 1e6, 0))
        self.assertEqual(cap.events[2], Event("level", "%", 0.1))

    def test_cut_capture_file(self):
        path = self.capture(record(1, (0, 0, 1, 0)), record(5, (2, 0, 1, 0)))
        with open(path, "rb") as f:
            data = f.read()
        for cut in range(1, len(data)):
            with open(path, "wb") as f:
                f.write(data[:-cut])
            try:
                self.assertLess(len(capture.read(path, 1e6).chunks), 3)
            except flextrace.errors.ToolError:
                self.assertGreater(cut, 2 * 20)

    def test_info(self):
        r = self.run_tool(self.capture(record(1, (0, 0, 1, 0), (9, 0, 7, 0),
                                              (9, 0, fd.ID_CONTROL, 4)), core="Cortex-M3"),
                          command="info")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(r.stdout, """\
Core:      Cortex-M3
Clock:     1 MHz
Duration:  0.000 s
Events:    2, 4 lost

   ID     Events  Name
    1          1  loop
    2          0  level [%]
    7          1  event 7
""")

    def test_names_outside_the_code_page(self):
        path = self.capture(record(1, (0, 0, 1, 0)))
        names_file = self.file("n.txt", "1 R \u2126\n".encode())
        r = subprocess.run([sys.executable, "-B", TOOL, "report", path, "--names", names_file],
                           capture_output=True, text=True,
                           env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn("\nR ?", r.stdout)

    def test_info_of_events_lost_before_the_recording(self):
        r = self.run_tool(self.capture(record(None, (0, 0, 1, 0)),
                                       record(1, (9, 0, fd.ID_CONTROL, 4), (9, 0, 1, 0)),
                                       record(2, (12, 0, fd.ID_CONTROL, 3), (12, 0, 1, 0))),
                          command="info")
        self.assertIn("Events:    3, 3 lost, 4 lost before the recording started\n", r.stdout)

    def test_info_duration_starts_with_the_recording(self):
        early, late = record(None, (0, 0, 1, 0)), record(1, (5_000_000, 0, 1, 0),
                                                         (7_000_000, 0, 1, 0))
        for chunks, seconds in (([early, late], "2.000"), ([late], "2.000"),
                                ([record(None, (0, 0, 1, 0), (3_000_000, 0, 1, 0))], "3.000")):
            r = self.run_tool(self.capture(*chunks), command="info")
            self.assertIn(f"Duration:  {seconds} s\n", r.stdout)

    def test_info_of_clock_changes(self):
        r = self.run_tool(self.capture((None, pack(*ClockChanges.EVENTS))), command="info")
        self.assertIn("Clock:     0.1, 1, 4 MHz\n", r.stdout)
        self.assertIn("Duration:  0.006 s\nEvents:    4, 0 lost\n", r.stdout)

    def test_info_of_program(self):
        r = self.run_tool(os.environ["FTR_STREAM"], command="info")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn("    1  work\n    2  level [%]\n    3  tick\n", r.stdout)
        self.assertNotIn("does not contain", r.stdout)

    def test_info_of_other_files(self):
        r = self.run_tool(self.file("t.bin", b"abc"), command="info")
        self.assertIn("is neither an ELF file nor a flextrace capture", r.stderr)

    def test_damaged_program(self):
        with open(os.environ["FTR_STREAM"], "rb") as f:
            data = f.read()
        for size in (4, 6, 40, 200, len(data) // 2, len(data) - 100):
            r = self.run_tool(self.file("t.elf", data[:size]), command="info")
            self.assertNotEqual(r.returncode, 0, size)
            self.assertNotIn("Traceback", r.stderr)

    def test_names_and_output(self):
        out = os.path.join(self.dir, "out.json")
        r = self.run_tool(self.file("t.bin", pack((0, 0, 1, 0))), "--clock", "72e6", "--names",
                          self.file("n.txt", b"# comment\n\n0x1 main loop # note\n"), "-o", out)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        with open(out, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["traceEvents"][2]["name"], "main loop")

    def test_open(self):
        page = self.file("page.py", b"""
import sys, urllib.request
url = sys.argv[1].partition("#!/?url=")[2]
with urllib.request.urlopen(url) as r:
    print(r.headers["Access-Control-Allow-Origin"], r.read().decode())
""")
        process = self.open_page(page)
        out, err = process.communicate(timeout=20)
        self.assertEqual((process.returncode, err), (0, ""))
        self.assertIn('https://ui.perfetto.dev {"', out)

    def test_server_without_a_name_lookup(self):
        with mock.patch("socket.getfqdn", side_effect=AssertionError):
            perfetto.Server(("127.0.0.1", 0), perfetto.Handler).server_close()

    def test_interrupt_while_waiting_for_the_page(self):
        process = self.open_page(self.file("page.py", b""))
        while "Waiting for Perfetto" not in process.stdout.readline():
            self.assertIsNone(process.poll())
        ctrl_c.send(process)
        _, err = process.communicate(timeout=20)
        self.assertEqual((process.returncode, err), (130, ""))

    def open_page(self, page):
        browser = f"{sys.executable} {page} %s".replace("\\", "/")
        process = subprocess.Popen(
            [sys.executable, "-B", TOOL, "convert", "--open", "--clock", "1e6",
             self.file("t.bin", pack((0, 0, 1, 0)))], stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, creationflags=ctrl_c.FLAGS,
            env=dict(os.environ, BROWSER=browser))
        self.addCleanup(process.kill)
        return process

    def test_partial_event(self):
        r = self.run_tool(self.file("t.bin", pack((0, 0, 1, 0)) + b"abc"), "--clock", "1e6")
        self.assertEqual(r.returncode, 0)
        self.assertIn("3 bytes are ignored", r.stderr)

    def test_errors(self):
        good = self.file("t.bin", b"")
        for args in ([good, "--clock", "0"], [good, "--clock", "nan"],
                     [good + "x", "--clock", "1"], [good],
                     [good, "--clock", "1", "--names", self.file("n.txt", b"adc 1\n")]):
            r = self.run_tool(*args)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertNotIn("Traceback", r.stderr)


class Library(unittest.TestCase):
    def test_version(self):
        with open(os.path.join(ROOT, "include", "ftr_version.h"), encoding="utf-8") as f:
            self.assertIn(f"#define FLEXTRACE_VERSION \"{flextrace.__version__}\"", f.read())

    @unittest.skipUnless(sys.platform == "linux", "runs a Linux program")
    def test_stream(self):
        program = os.environ["FTR_STREAM"]
        data = subprocess.run([program], capture_output=True, check=True).stdout
        trace = convert(data, 72e6, names.from_elf(Elf(program)))
        self.assertEqual(rows(trace), [
            ("B", 1, 0), ("C", 2, 1), ("C", 2, 2), ("E", 1, 3), ("i", 3, 4),
            ("B", 1, 5), ("E", 1, 5), ("i", fd.ID_CONTROL, 6)])
        args = [e["args"] for e in trace["traceEvents"] if e["ph"] in "Ci" and "args" in e]
        self.assertEqual(args, [{"%": -30}, {"%": -7000}, {"count": 10}])


if __name__ == "__main__":
    unittest.main()
