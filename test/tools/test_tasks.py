# @file test_tasks.py
# @brief Tests for the task records of an RTOS
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import collections
import contextlib
import io
import json
import os
import random
import struct
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from flextrace import capture, chrome, cli, names, report  # noqa: E402
from flextrace.capture import BEGIN, END, ID_CONTROL, MARK  # noqa: E402
from flextrace.names import ID_EXCEPTION, ID_TASK, Event  # noqa: E402

NONE = 0xFF
A, B, IDLE = ID_TASK + 1, ID_TASK + 2, ID_TASK + 3
IRQ = ID_EXCEPTION + 44
EVENTS = {1: Event("filter"), 2: Event("draw"), A: Event("control"), B: Event("display"),
          IDLE: Event("IDLE")}


def run(t, task, previous=NONE, ready=False):
    previous = previous if previous == NONE else previous - ID_TASK
    return t, BEGIN, task, previous | ready << 8


def record(*events, ns=0):
    return ns, b"".join(struct.pack("<II", t, k << 30 | i << 16 | (v[0] if v else 0))
                        for t, k, i, *v in events)


def analyze(*chunks):
    return report.analyze(capture.Capture(list(chunks), 1e6, EVENTS))


def figures(rows, *keys):
    return {e["id"]: tuple(e[k] for k in keys) for e in rows}


class Report(unittest.TestCase):
    def test_tasks(self):
        got = analyze(record(run(0, IDLE), (10, MARK, A), run(12, A, IDLE, True),
                             (20, BEGIN, IRQ), (25, END, IRQ), run(40, IDLE, A), (60, MARK, A),
                             run(64, A, IDLE, True), run(100, IDLE, A)))
        self.assertEqual(figures(got["tasks"], "count", "self_percent", "total_percent",
                                 "median_us", "max_us", "wait_median_us", "wait_max_us"),
                         {A: (2, 59, 64, 28, 36, 2, 4),
                          IDLE: (3, 36, 36, 12, 24, None, None)})
        self.assertEqual(got["busy_percent"], 64)

    def test_interrupt_in_the_idle_task(self):
        got = analyze(record(run(0, IDLE), (20, BEGIN, IRQ), (30, END, IRQ), (100, MARK, 1)))
        self.assertEqual(got["busy_percent"], 10)
        self.assertEqual(figures(got["tasks"], "self_percent", "total_percent"), {IDLE: (90, 100)})

    def test_preempted_span(self):
        got = analyze(record(run(0, B), (10, BEGIN, 2), (20, MARK, A), run(20, A, B, True),
                             (25, BEGIN, 1), (35, END, 1), run(40, B, A), (60, END, 2),
                             (100, MARK, 9)))
        self.assertEqual(figures(got["spans"], "self_percent", "total_percent", "max_us"),
                         {1: (10, 10, 10), 2: (30, 50, 50)})
        self.assertEqual(figures(got["tasks"], "count", "wait_max_us"), {A: (1, 0), B: (2, None)})

    def test_one_span_in_two_tasks(self):
        got = analyze(record(run(0, B), (0, BEGIN, 1), run(10, A, B, True), (10, BEGIN, 1),
                             (30, END, 1), run(30, B, A), (100, END, 1)))
        self.assertEqual(figures(got["spans"], "count", "min_us", "max_us", "self_percent",
                                 "total_percent"), {1: (2, 20, 100, 100, 100)})

    def test_span_that_ends_in_another_task(self):
        got = analyze(record(run(0, B), (0, BEGIN, 1), run(10, A, B), (30, END, 1), (40, MARK, 9)))
        self.assertEqual(figures(got["spans"], "count", "max_us", "total_percent"),
                         {1: (1, 30, 75)})

    def test_span_opened_before_the_recording(self):
        got = analyze(record((0, MARK, 9), run(20, B, A), (30, END, 2), (100, MARK, 9)))
        self.assertEqual(figures(got["spans"], "self_percent", "total_percent"), {2: (10, 30)})

    def test_running_task_at_the_start(self):
        got = analyze(record((0, BEGIN, 1), (30, END, 1), run(40, IDLE, A), (100, MARK, 9)))
        self.assertEqual(figures(got["tasks"], "count", "total_percent", "max_us"),
                         {A: (0, 40, None), IDLE: (1, 60, None)})
        self.assertEqual(got["busy_percent"], 40)

    def test_buffered_records(self):
        got = analyze(record(run(0, IDLE), (4, MARK, A), ns=None),
                      record(run(10, A, IDLE, True), run(30, IDLE, A), (110, MARK, 9)))
        self.assertEqual(figures(got["tasks"], "count", "total_percent", "max_us", "wait_max_us"),
                         {A: (1, 20, 20, None), IDLE: (1, 80, None, None)})

    def test_deleted_and_suspended_tasks(self):
        got = analyze(record(run(0, IDLE), (10, MARK, A), (25, END, A), (28, END, B),
                             (50, MARK, A), run(53, A, IDLE, True), run(60, IDLE, A)))
        self.assertEqual(figures(got["tasks"], "count", "max_us", "wait_median_us", "wait_max_us"),
                         {A: (1, 7, 3, 3), IDLE: (2, 53, None, None)})

    def test_ready_again_before_the_switch(self):
        got = analyze(record(run(0, A), (5, MARK, A), run(10, B, A, True), run(20, A, B)))
        self.assertEqual(figures(got["tasks"], "count", "max_us", "wait_max_us"),
                         {A: (2, 10, None), B: (1, 10, None)})

    def test_tasks_without_a_number(self):
        got = analyze(record(run(0, IDLE), run(10, ID_TASK, IDLE), run(25, IDLE, ID_TASK),
                             (100, MARK, 9)))
        self.assertEqual(figures(got["tasks"], "name", "count", "total_percent"),
                         {ID_TASK: ("other tasks", 1, 15), IDLE: ("IDLE", 2, 85)})

    def test_lost_switches(self):
        got = analyze(record(run(0, A), (10, MARK, B), (20, MARK, 9), (50, MARK, ID_CONTROL, 6),
                             (50, MARK, 9), run(60, IDLE, B), run(70, B, IDLE)))
        self.assertEqual((got["duration_s"], got["missing_s"]), (70e-6, 30e-6))
        self.assertEqual(figures(got["tasks"], "count", "total_percent", "wait_max_us"),
                         {A: (1, 50, None), B: (1, 25, None), IDLE: (1, 25, None)})

    def test_text(self):
        out = report.text(analyze(record(run(0, IDLE), (10, MARK, A), run(12, A, IDLE, True),
                                         run(40, IDLE, A), (100, MARK, 1))))
        self.assertIn("""\
Tasks    Runs  Self %  Total %  Median us  Max us  Median wait us  Max wait us
IDLE        2    72.0     72.0      12.00   12.00               -            -
control     1    28.0     28.0      28.00   28.00            2.00         2.00
""", out)

    def test_random_schedules(self):
        rng = random.Random(1)
        for _ in range(200):
            events, t, running = [run(0, A)], 0, A
            stacks = collections.defaultdict(list)
            own, total, busy = collections.Counter(), collections.Counter(), 0
            for _ in range(rng.randrange(2, 60)):
                step = rng.randrange(1, 50)
                t += step
                stack = stacks[running]
                busy += step * (bool(stack) or running != IDLE)
                total[running] += step
                own[running] += step * (IRQ not in stack)
                if stack:
                    own[stack[-1]] += step
                for span in {s for stack in stacks.values() for s in stack}:
                    total[span] += step
                if stack and (stack[-1] == IRQ or rng.random() < 0.4):
                    events.append((t, END, stack.pop()))
                elif rng.random() < 0.5:
                    task = rng.choice([x for x in (A, B, IDLE) if x != running])
                    events.append(run(t, task, running, rng.random() < 0.5))
                    running = task
                else:
                    stack.append(rng.choice([running - ID_TASK, 10 + running - ID_TASK, IRQ]))
                    events.append((t, BEGIN, stack[-1]))
            if rng.random() < 0.5 and any(e[2] in (B, IDLE) for e in events):
                events[0] = (0, MARK, 9)
            got = analyze(record(*events))
            self.assertEqual(got["busy_percent"], round(100 * busy / t, 3))
            for row in got["tasks"] + got["spans"]:
                self.assertEqual((row["self_percent"], row["total_percent"]),
                                 (round(100 * own[row["id"]] / t, 3),
                                  round(100 * total[row["id"]] / t, 3)))


def name_records(t, ident, name, pieces=8):
    data = name.ljust(16, b"\0")
    return [(t, END, ID_CONTROL, ident)] + [
        (t, END, ID_CONTROL, data[i] | data[i + 1] << 8) for i in range(0, 2 * pieces, 2)]


class UsedNumbers(unittest.TestCase):
    def test_rows_per_name(self):
        got = analyze(record(run(0, B), run(10, A, B), run(30, B, A), *name_records(40, A, b"a=<="),
                             run(50, A, B), run(60, B, A), *name_records(70, A, b"one"),
                             run(80, A, B), run(120, B, A), *name_records(130, A, b"a=<="),
                             run(140, A, B), run(145, B, A)))
        rows = {(e["name"], e["runs"] if "runs" in e else e["count"]): e["total_percent"]
                for e in got["tasks"] if e["name"] != "display"}
        self.assertEqual({k: round(v * 145 / 100) for k, v in rows.items()},
                         {("a=<=", 2): 60, ("one", 1): 10, ("control", 1): 5})
        self.assertEqual({e["name"]: e["max_us"] for e in got["tasks"] if e["name"] != "display"},
                         {"a=<=": 40, "one": 10, "control": 5})

    def test_name_cut_by_lost_events(self):
        for pieces, cut in (2, "abcd"), (0, "task 1"):
            got = analyze(record(run(0, A), run(10, B, A), *name_records(20, A, b"abcdef", pieces),
                                 (30, MARK, ID_CONTROL, 6), run(30, A, B), run(40, B, A),
                                 *name_records(50, A, b"abcdefghijklmno"), run(60, A, B),
                                 run(70, B, A)))
            self.assertEqual({e["name"] for e in got["tasks"]},
                             {cut, "abcdefghijklmno", "control", "display"})

    def test_names_that_are_not_in_the_table(self):
        got = analyze(record(run(0, ID_TASK + 9), *name_records(5, ID_TASK + 9, b"old"),
                             run(10, A), run(20, ID_TASK + 9, A), run(30, A, ID_TASK + 9)))
        self.assertEqual({e["name"] for e in got["tasks"]}, {"old", "control", "task 9"})

    def test_name_without_its_start(self):
        for skip in range(1, 9):
            got = analyze(record(*name_records(0, A, b"abc")[skip:], (5, MARK, 0), run(10, A),
                                 run(20, B, A)))
            self.assertEqual({e["name"] for e in got["tasks"]}, {"control", "display"})
            self.assertEqual([e["name"] for e in got["marks"]], ["event 0"])
            got = analyze(record(*name_records(0, A, b"abc")[skip:], run(2, B), run(4, A, B),
                                 *name_records(5, B, b"old"), run(10, B, A)))
            self.assertEqual({e["name"] for e in got["tasks"]}, {"old", "control", "display"})

    def test_perfetto(self):
        cap = capture.Capture([record(run(0, A), run(10, B, A), *name_records(20, A, b"old"),
                                      run(30, A, B), run(40, B, A))], 1e6, EVENTS)
        tracks = {e["args"]["name"] for e in chrome.convert(cap) if e["name"] == "thread_name"}
        self.assertEqual(tracks, {"old", "control", "display"})


class Convert(unittest.TestCase):
    def convert(self, *chunks):
        return list(chrome.convert(capture.Capture(list(chunks), 1e6, EVENTS)))

    def tasks(self, events):
        return [(e["ph"], e["tid"], e["ts"], e["name"]) for e in events
                if e["pid"] == chrome.TASKS and e["ph"] != "M"]

    def test_states(self):
        got = self.convert(record(run(0, IDLE), (10, MARK, A), run(12, A, IDLE, True),
                                  run(40, IDLE, A), (50, MARK, A), (55, END, A)))
        self.assertEqual(self.tasks(got), [
            ("B", IDLE, 0, "running"), ("B", A, 10, "ready"), ("E", IDLE, 12, "running"),
            ("B", IDLE, 12, "ready"), ("E", A, 12, "ready"), ("B", A, 12, "running"),
            ("E", A, 40, "running"), ("E", IDLE, 40, "ready"), ("B", IDLE, 40, "running"),
            ("B", A, 50, "ready"), ("E", A, 55, "ready")])
        self.assertEqual([(e["pid"], e["args"]["name"]) for e in got if e["ph"] == "M"],
                         [(0, "firmware"), (2, "tasks"), (2, "IDLE"), (2, "control")])

    def test_lost_switches(self):
        got = self.convert(record(run(0, A), (10, BEGIN, 1), (20, MARK, ID_CONTROL, 6),
                                  (30, MARK, 9), run(40, IDLE, B)))
        self.assertEqual(self.tasks(got), [
            ("B", A, 0, "running"), ("E", A, 10, "running"), ("B", B, 30, "running"),
            ("E", B, 40, "running"), ("B", IDLE, 40, "running")])

    def test_span_tracks(self):
        got = self.convert(record((0, BEGIN, 1), (1, END, 1), run(2, B), (3, BEGIN, 1),
                                  (3, BEGIN, 2), run(10, A, B, True), (12, BEGIN, 1),
                                  (15, END, 2), (20, END, 1), run(30, B, A), (40, END, 1)))
        spans = [e for e in got if e["pid"] == chrome.FIRMWARE]
        track = {e["tid"]: e["args"]["name"] for e in spans if e["name"] == "thread_name"}
        self.assertEqual([(e["ph"], e["ts"], e["name"], track[e["tid"]]) for e in spans
                          if e["ph"] != "M"], [
            ("B", 0, "filter", "filter"), ("E", 1, "filter", "filter"),
            ("B", 3, "filter", "filter (display)"), ("B", 3, "draw", "draw"),
            ("B", 12, "filter", "filter (control)"), ("E", 15, "draw", "draw"),
            ("E", 20, "filter", "filter (control)"), ("E", 40, "filter", "filter (display)")])

    def test_span_that_ends_in_another_task(self):
        got = self.convert(record(run(0, B), (1, BEGIN, 1), run(2, A, B), (3, END, 1),
                                  (4, BEGIN, 1), (5, END, 1)))
        self.assertEqual([(e["ph"], e["ts"], e["tid"] >> 16) for e in got
                          if e["pid"] == chrome.FIRMWARE and e["ph"] != "M"],
                         [("B", 1, B), ("E", 3, B), ("B", 4, A), ("E", 5, A)])

    def test_span_before_the_first_switch(self):
        got = self.convert(record((0, BEGIN, 1), (1, END, 1), run(2, B, A), run(5, A, B),
                                  (6, BEGIN, 1), (7, END, 1)))
        self.assertEqual({e["tid"] for e in got if e["pid"] == chrome.FIRMWARE and "tid" in e},
                         {1})

    def test_interrupts_have_one_track(self):
        got = self.convert(record(run(0, A), (1, BEGIN, IRQ), (2, END, IRQ), run(3, B, A),
                                  (4, BEGIN, IRQ), (5, END, IRQ)))
        self.assertEqual({e["tid"] for e in got if e["pid"] == chrome.INTERRUPTS
                          and "tid" in e}, {IRQ})


class Names(unittest.TestCase):
    def test_default_names(self):
        self.assertEqual(names.lookup(ID_TASK, {}), Event("other tasks"))
        self.assertEqual(names.lookup(ID_TASK + 16, {}), Event("task 16"))

    def test_two_events_with_one_name(self):
        events = {1: Event("control"), 7: Event("sync"), A: Event("control")}
        self.assertEqual(names.find("sync", events), 7)
        self.assertEqual(names.find(str(A), events), A)
        with self.assertRaisesRegex(names.ToolError, f'"control" is the name of events 1, {A}'):
            names.find("control", events)


class CommandLine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "t.ftr")

    def write(self, events, renamed=None, spare=0):
        writer = capture.Writer(self.path, 1e6, events, {}, spare)
        if renamed:
            writer.rename(renamed)
        writer.chunk(*record(run(0, IDLE), (10, MARK, A), run(15, A, IDLE, True), (20, BEGIN, 1),
                             (30, END, 1), run(100, IDLE, A)))
        writer.close()

    def run_tool(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main([args[0], self.path, *args[1:]])
        return out.getvalue()

    def file(self, name, text):
        path = self.path + name
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_names_file_keeps_the_task_names(self):
        self.write(EVENTS)
        got = json.loads(self.run_tool("report", "--json", "--names",
                                       self.file(".txt", f"1 fir\n{IDLE} spare\n")))
        self.assertEqual([e["name"] for e in got["spans"] + got["tasks"]],
                         ["fir", "control", "spare"])

    def test_limits(self):
        self.write(EVENTS)
        limits = self.file(".toml", "[control]\nwait_max_us = 5\nmax_us = 85\ncount = 1\n")
        self.assertIn("Limits:    3 checked, 0 exceeded", self.run_tool("report", "--limits", limits))

    def test_renamed_events(self):
        few = {1: Event("filter")}
        for old, new, spare, want in ((few, EVENTS, 400, EVENTS), (few, EVENTS, 10, few),
                                      (EVENTS, few, 0, few)):
            self.write(old, new, spare)
            cap = capture.read(self.path)
            self.assertEqual((cap.events, cap.damage, len(list(cap.records()))), (want, 0, 6))

    def test_info(self):
        self.write(EVENTS)
        self.assertIn(f"{A}          2  control\n", self.run_tool("info"))


if __name__ == "__main__":
    unittest.main()
