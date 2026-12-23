# @file test_report.py
# @brief Tests for the report command
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
TOOL = os.path.join(ROOT, "tools", "flextrace")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from flextrace import capture, report  # noqa: E402
from flextrace.capture import BEGIN, END, ID_CONTROL, MARK, VALUE  # noqa: E402
from flextrace.names import Event  # noqa: E402

EVENTS = {1: Event("frame"), 2: Event("filter"), 3: Event("adc_isr"), 4: Event("sync"),
          5: Event("level", "%", -0.5)}


def record(ns, *events):
    return ns, b"".join(struct.pack("<II", t, k << 30 | i << 16 | v[0] & 0xFFFF if v else
                                    k << 30 | i << 16) for t, k, i, *v in events)


def analyze(*chunks, clock=1e6):
    return report.analyze(capture.Capture(list(chunks), clock, EVENTS))


def spans(result, *keys):
    return {e["id"]: tuple(e[k] for k in keys) for e in result["spans"]}


class Report(unittest.TestCase):
    def test_nested_spans(self):
        got = analyze(record(0, (0, BEGIN, 1), (10, BEGIN, 2), (20, BEGIN, 3), (25, END, 3),
                             (40, END, 2), (60, END, 1), (100, MARK, 4)))
        self.assertEqual(got["busy_percent"], 60)
        self.assertEqual(spans(got, "self_percent", "total_percent"),
                         {1: (30, 60), 2: (25, 30), 3: (5, 5)})

    def test_span_that_ends_inside_another(self):
        got = analyze(record(0, (0, BEGIN, 1), (10, BEGIN, 2), (30, END, 1), (60, END, 2),
                             (100, MARK, 4)))
        self.assertEqual(spans(got, "self_percent", "total_percent"), {1: (10, 30), 2: (50, 50)})

    def test_recursive_span(self):
        got = analyze(record(0, (0, BEGIN, 1), (10, BEGIN, 1), (30, END, 1), (100, END, 1)))
        self.assertEqual(spans(got, "count", "min_us", "max_us", "total_percent"),
                         {1: (2, 20, 100, 100)})

    def test_statistics(self):
        events, t = [], 0
        for n in range(1, 201):
            events += [(t, BEGIN, 1), (t + n, END, 1)]
            t += 300 + n % 2
        got = analyze(record(0, *events), clock=2e6)
        self.assertEqual(spans(got, "count", "min_us", "median_us", "p99_us", "max_us",
                               "period_min_us", "period_median_us", "period_max_us"),
                         {1: (200, 0.5, 50, 99, 100, 150, 150.5, 150.5)})

    def test_values_and_marks(self):
        got = analyze(record(0, (0, VALUE, 5, -8), (3, VALUE, 5, 2), (5, MARK, 4), (9, MARK, 4),
                             (10, MARK, 9)))
        self.assertEqual(got["values"], [{"id": 5, "name": "level", "unit": "%", "count": 2,
                                          "min": -1, "mean": 1.5, "max": 4}])
        self.assertEqual([(e["name"], e["count"], e["period_max_us"]) for e in got["marks"]],
                         [("sync", 2, 4), ("event 9", 1, None)])
        self.assertEqual((got["busy_percent"], got["spans"]), (0, []))

    def test_lost_events(self):
        got = analyze(record(0, (0, BEGIN, 1), (10, BEGIN, 2), (20, END, 2),
                             (70, MARK, ID_CONTROL, 6),
                             (70, END, 2), (80, END, 1), (100, BEGIN, 1), (110, END, 1)))
        self.assertEqual((got["lost"], got["duration_s"], got["missing_s"]),
                         (6, 110e-6, 50e-6))
        # frame is open from 0 to 20 and from 70 to 80
        self.assertEqual(spans(got, "count", "max_us", "period_max_us", "total_percent"),
                         {1: (1, 10, None, 66.667), 2: (1, 10, None, 16.667)})

    def test_buffered_events(self):
        got = analyze(record(None, (0, BEGIN, 1), (10, BEGIN, 2), (20, END, 2)),
                      record(1, (100, MARK, 4), (150, END, 1), (200, MARK, 4)))
        self.assertEqual((got["duration_s"], got["events"]), (100e-6, 3))
        self.assertEqual(spans(got, "count", "max_us", "self_percent"), {1: (0, None, 50)})

    def test_events_lost_before_the_recording(self):
        got = analyze(record(None, (0, MARK, 4), (50, MARK, ID_CONTROL, 9), (50, MARK, 4)),
                      record(1, (100, MARK, 4), (200, MARK, 4)))
        self.assertEqual((got["lost"], got["events"], got["missing_s"]), (0, 2, 0))

    def test_stopped_trace(self):
        got = analyze(record(None, (0, BEGIN, 1), (10, END, 1), (60, BEGIN, ID_CONTROL),
                             (60, BEGIN, 1), (70, MARK, 4)))
        self.assertEqual((got["lost"], got["events"], got["missing_s"]), (0, 4, 50e-6))
        self.assertEqual(spans(got, "count", "total_percent"), {1: (1, 100)})

    def test_unknown_control_event(self):
        got = analyze(record(0, (0, BEGIN, 1), (5, VALUE, ID_CONTROL, 7), (10, END, 1)))
        self.assertEqual((got["lost"], got["events"]), (0, 2))
        self.assertEqual(spans(got, "count", "max_us"), {1: (1, 10)})

    def test_spans_open_at_the_start(self):
        got = analyze(record(0, (0, MARK, 4), (40, END, 2), (100, END, 1)))
        self.assertEqual(spans(got, "count", "self_percent"), {1: (0, 60), 2: (0, 40)})

    def test_spans_are_sorted_by_self_time(self):
        out = report.text(analyze(record(0, (0, BEGIN, 1), (10, BEGIN, 2), (90, END, 2),
                                         (100, END, 1))))
        self.assertLess(out.index("filter"), out.index("frame"))

    def test_empty_captures(self):
        for chunks in ([], [record(0, (5, MARK, ID_CONTROL, 3))], [record(0, (5, BEGIN, 1))]):
            got = analyze(*chunks)
            self.assertEqual((got["duration_s"], got["busy_percent"]), (0, None))
            self.assertIn("Busy:      -\n", report.text(got) + "\n")

    def test_random_traces(self):
        rng = random.Random(1)
        for _ in range(200):
            events, t, stack = [], 0, []
            busy, own, total = 0, dict.fromkeys(EVENTS, 0), dict.fromkeys(EVENTS, 0)
            for _ in range(rng.randrange(2, 40)):
                step = rng.randrange(1, 50)
                for tick in range(step if events else 0):
                    busy += bool(stack)
                    for span in EVENTS:
                        own[span] += stack[-1:] == [span]
                        total[span] += span in stack
                t += step
                if stack and rng.random() < 0.5:
                    span = rng.choice(stack)
                    del stack[len(stack) - 1 - stack[::-1].index(span)]
                    events.append((t, END, span))
                else:
                    stack.append(rng.choice(list(EVENTS)))
                    events.append((t, BEGIN, stack[-1]))
            time = t - events[0][0]
            got = analyze(record(0, *events))
            self.assertEqual(got["busy_percent"], round(100 * busy / time, 3))
            self.assertEqual(spans(got, "self_percent", "total_percent"),
                             {span: (round(100 * own[span] / time, 3),
                                     round(100 * total[span] / time, 3))
                              for span in {e[2] for e in events}})


class CommandLine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def run_tool(self, *args):
        path = os.path.join(self.dir, "t.ftr")
        writer = capture.Writer(path, 1e6, EVENTS, {"core": "Cortex-M3"})
        events = []
        for t in range(0, 4000, 1000):
            events += [(t, BEGIN, 1), (t, VALUE, 5, t // 100), (t + 100, BEGIN, 3),
                       (t + 101, END, 3), (t + 250, END, 1)]
        writer.chunk(*record(0, *events, (4000, MARK, 4)))
        writer.close()
        r = subprocess.run([sys.executable, "-B", TOOL, "report", path, *args],
                           capture_output=True, text=True)
        self.assertNotIn("Traceback", r.stderr)
        return r

    def test_text(self):
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(r.stdout, """\
Core:      Cortex-M3
Duration:  0.004 s
Events:    21, 0 lost
Busy:      25.0%

Spans    Count  Self %  Total %  Min us  Median us  P99 us  Max us
frame        4    24.9     25.0  250.00     250.00  250.00  250.00
adc_isr      4     0.1      0.1    1.00       1.00    1.00    1.00

Time between starts  Count   Min us  Median us   Max us
frame                    4  1000.00    1000.00  1000.00
adc_isr                  4  1000.00    1000.00  1000.00
sync                     1        -          -        -

Values     Count  Min  Mean  Max
level [%]      4  -15  -7.5    0
""")

    def test_json(self):
        r = self.run_tool("--json")
        got = json.loads(r.stdout)
        self.assertEqual((got["core"], got["clock_hz"], got["busy_percent"]),
                         ("Cortex-M3", 1e6, 25))
        self.assertEqual(got["spans"][0], {
            "id": 1, "name": "frame", "count": 4, "self_percent": 24.9, "total_percent": 25,
            "min_us": 250, "median_us": 250, "p99_us": 250, "max_us": 250,
            "period_min_us": 1000, "period_median_us": 1000, "period_max_us": 1000})

    def limits(self, text, *args):
        path = os.path.join(self.dir, "limits.toml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return self.run_tool("--limits", path, *args)

    def test_limits_met(self):
        r = self.limits("""
            busy_percent = 25
            lost = 0
            [frame]
            count = 4
            max_us = 250
            period_min_us = 1000
            [level]
            min = -15
            max = 0.5
            [4]
            count = 1
            """)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertTrue(r.stdout.endswith("\nLimits:    8 checked, 0 exceeded\n"))

    def test_limits_exceeded(self):
        for text, message in (
                ("busy_percent = 24.5", "busy_percent is 25, above the limit of 24.5."),
                ("[frame]\nmax_us = 249.9", "frame: max_us is 250, above the limit of 249.9."),
                ("[frame]\nperiod_min_us = 1001",
                 "frame: period_min_us is 1000, below the limit of 1001."),
                ("[frame]\ncount = 5", "frame: count is 4, below the limit of 5."),
                ("[level]\nmin = -10", "level: min is -15, below the limit of -10."),
                ("[sync]\nperiod_max_us = 1", "sync: period_max_us could not be measured. "
                                              "The recording has too few events."),
                ("[filter]\nmax_us = 9", "filter: no events were recorded.")):
            r = self.limits(text)
            self.assertEqual((r.returncode, r.stderr), (3, f"flextrace: {message}\n"))
            self.assertIn("1 checked, 1 exceeded", r.stdout)

    def test_limits_with_json(self):
        r = self.limits("[frame]\nmax_us = 1", "--json")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(json.loads(r.stdout)["lost"], 0)

    def test_limits_file_errors(self):
        for text, message in (("a = ", "is not a valid TOML file"),
                              ("load = 3", "load is not a limit. Use busy_percent, lost."),
                              ("[frame]\nmax = 1", 'limits max of "frame"'),
                              ("[frame]\nmax_ms = 1", "max_ms is not a limit"),
                              ("[frame]\nmax_us = true", "max_us is not a number"),
                              ("[frame]\nmax_us = nan", "max_us is not a number"),
                              ("[none]\nmax_us = 1", 'no event named "none"')):
            r = self.limits(text)
            self.assertEqual(r.returncode, 1, text)
            self.assertIn(message, r.stderr)


if __name__ == "__main__":
    unittest.main()
