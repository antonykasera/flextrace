# @file test_convert.py
# @brief Tests for the convert command, on hand-packed events and on ftr.c's output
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

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
TOOL = os.path.join(ROOT, "tools", "flextrace")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import flextrace  # noqa: E402
from flextrace import chrome as fd  # noqa: E402


def pack(*events):
    return b"".join(struct.pack("<II", t & 0xFFFFFFFF, k << 30 | i << 16 | v & 0xFFFF)
                    for t, k, i, v in events)


def rows(trace):
    return [(e["ph"], e["tid"], e["ts"]) for e in trace["traceEvents"] if e["ph"] != "M"]


class Convert(unittest.TestCase):
    def test_kinds(self):
        data = pack((10, fd.BEGIN, 1, 0), (30, fd.VALUE, 2, -7),
                    (40, fd.MARK, 3, 0), (50, fd.END, 1, 0))
        trace = fd.convert(data, 1e6, {1: "loop"})
        self.assertEqual(rows(trace), [("B", 1, 0), ("C", 2, 20), ("i", 3, 30), ("E", 1, 40)])
        events = trace["traceEvents"]
        self.assertEqual([e["args"]["name"] for e in events if e["ph"] == "M"],
                         ["firmware", "loop", "event 2", "event 3"])
        self.assertEqual([e["args"] for e in events if e["ph"] == "C"], [{"value": -7}])

    def test_time_wraps(self):
        data = pack((0xFFFFFFF0, 0, 1, 0), (0x10, 0, 1, 0), (0x08, 0, 1, 0))
        self.assertEqual([t for _, _, t in rows(fd.convert(data, 1e6, {}))],
                         [0, 32, 32 + 2**32 - 8])

    def test_lost_events_close_spans(self):
        data = pack((0, fd.BEGIN, 1, 0), (5, fd.BEGIN, 1, 0), (90, fd.MARK, fd.ID_CONTROL, 4),
                    (90, fd.END, 1, 0), (95, fd.BEGIN, 1, 0))
        trace = fd.convert(data, 1e6, {})
        self.assertEqual(rows(trace), [("B", 1, 0), ("B", 1, 5), ("E", 1, 5), ("E", 1, 5),
                                       ("i", fd.ID_CONTROL, 90), ("B", 1, 95)])
        lost = [e for e in trace["traceEvents"] if e["name"] == "events lost"]
        self.assertEqual([(e["name"], e["s"], e["args"]) for e in lost],
                         [("events lost", "t", {"count": 4})])

    def test_reserved_control_records(self):
        data = pack((0, fd.BEGIN, 1, 0), (5, fd.VALUE, fd.ID_CONTROL, 9),
                    (8, fd.END, 1, 0))
        self.assertEqual(rows(fd.convert(data, 1e6, {})), [("B", 1, 0), ("E", 1, 8)])

    def test_end_without_begin(self):
        self.assertEqual(rows(fd.convert(pack((0, fd.END, 1, 0)), 1e6, {})), [])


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

    def run_tool(self, *args):
        return subprocess.run([sys.executable, "-B", TOOL, "convert", *args],
                              capture_output=True, text=True)

    def test_names_and_output(self):
        out = os.path.join(self.dir, "out.json")
        r = self.run_tool(self.file("t.bin", pack((0, 0, 1, 0))), "--clock", "72e6", "--names",
                          self.file("n.txt", b"# comment\n\n0x1 main loop # note\n"), "-o", out)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        with open(out, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["traceEvents"][2]["name"], "main loop")

    def test_partial_event(self):
        r = self.run_tool(self.file("t.bin", pack((0, 0, 1, 0)) + b"abc"), "--clock", "1e6")
        self.assertEqual(r.returncode, 0)
        self.assertIn("3 bytes are ignored", r.stderr)

    def test_errors(self):
        good = self.file("t.bin", b"")
        for args in ([good, "--clock", "0"], [good, "--clock", "nan"],
                     [good + "x", "--clock", "1"],
                     [good, "--clock", "1", "--names", self.file("n.txt", b"adc 1\n")]):
            r = self.run_tool(*args)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertNotIn("Traceback", r.stderr)


class Library(unittest.TestCase):
    def test_version(self):
        with open(os.path.join(ROOT, "include", "ftr_version.h"), encoding="utf-8") as f:
            self.assertIn(f"#define FLEXTRACE_VERSION \"{flextrace.__version__}\"", f.read())

    def test_stream(self):
        data = subprocess.run([os.environ["FTR_STREAM"]], capture_output=True, check=True).stdout
        trace = fd.convert(data, 72e6, {})
        self.assertEqual(rows(trace), [
            ("B", 1, 0), ("C", 2, 1), ("E", 1, 2), ("i", 3, 3), ("B", 1, 4),
            ("i", 3, 5), ("i", 3, 6), ("E", 1, 6), ("i", fd.ID_CONTROL, 7)])
        args = [e["args"] for e in trace["traceEvents"] if e["ph"] in "Ci" and "args" in e]
        self.assertEqual(args, [{"value": -300}, {"count": 8}])


if __name__ == "__main__":
    unittest.main()
