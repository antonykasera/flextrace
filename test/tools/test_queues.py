# @file test_queues.py
# @brief Tests for the queue and notification records of an RTOS
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from flextrace import capture, chrome, names  # noqa: E402
from flextrace.capture import BEGIN, END, ID_CONTROL, MARK, VALUE  # noqa: E402
from flextrace.names import ID_EXCEPTION, ID_QUEUE, ID_TASK, Event  # noqa: E402
from flextrace.tracker import FULL, NOTIFIED, WAIT_ADD, WAIT_NOTIFICATION, WAIT_TAKE  # noqa: E402

NONE = 0xFF
A, B, IDLE = ID_TASK + 1, ID_TASK + 2, ID_TASK + 3
QUEUE, MUTEX, SEM = ID_QUEUE + 1, ID_QUEUE + 2, ID_QUEUE + 3
IRQ = ID_EXCEPTION + 44
EVENTS = {1: Event("filter"), A: Event("control"), B: Event("display"), IDLE: Event("IDLE"),
          QUEUE: Event("samples", type="queue"), MUTEX: Event("bus", type="mutex"),
          SEM: Event("ready", type="semaphore")}


def run(t, task, previous=NONE, ready=False):
    previous = previous if previous == NONE else previous - ID_TASK
    return t, BEGIN, task, previous | ready << 8


def record(*events, ns=0):
    return ns, b"".join(struct.pack("<II", t, k << 30 | i << 16 | (v[0] if v else 0))
                        for t, k, i, *v in events)


def load(*chunks):
    return capture.Capture(list(chunks), 1e6, EVENTS)


class Convert(unittest.TestCase):
    def convert(self, pid, *chunks):
        return [(e["ph"], e["tid"], e["ts"], e["name"], *e.get("args", {}).items())
                for e in chrome.convert(load(*chunks))["traceEvents"]
                if e["pid"] == pid and e["ph"] != "M"]

    def test_queue(self):
        got = self.convert(chrome.QUEUES, record(
            (0, BEGIN, QUEUE, 1), (3, END, QUEUE, 0), (4, MARK, QUEUE, WAIT_TAKE),
            (5, MARK, QUEUE, FULL)))
        self.assertEqual(got, [("C", QUEUE, 0, "samples", ("items", 1)),
                               ("C", QUEUE, 3, "samples", ("items", 0)),
                               ("i", QUEUE, 5, "samples is full")])

    def test_mutex(self):
        got = self.convert(chrome.QUEUES, record(
            (0, BEGIN, MUTEX, 1), (1, END, MUTEX, 0), (2, BEGIN, MUTEX, 1), run(3, A),
            (4, END, MUTEX, 0), run(5, B, A, True), (6, MARK, ID_CONTROL, 2), (7, BEGIN, MUTEX, 1),
            (8, END, MUTEX, 0), (9, BEGIN, MUTEX, 1), (10, MARK, ID_CONTROL, 1)))
        self.assertEqual(got, [
            ("B", MUTEX, 1, "taken"), ("E", MUTEX, 2, "taken"), ("B", MUTEX, 4, "control"),
            ("E", MUTEX, 5, "control"), ("B", MUTEX, 8, "taken"),
            ("E", MUTEX, 9, "taken")])

    def test_waits(self):
        got = self.convert(chrome.TASKS, record(
            run(0, A), (1, MARK, QUEUE, WAIT_TAKE), run(2, IDLE, A), (3, MARK, A),
            run(4, A, IDLE, True), (5, MARK, QUEUE, WAIT_ADD), run(6, IDLE, A), (7, END, A),
            (8, MARK, A), run(9, A, IDLE, True), (10, VALUE, A, WAIT_NOTIFICATION),
            run(11, IDLE, A), (12, MARK, ID_CONTROL, 1), (13, MARK, 9)))
        self.assertEqual([e for e in got if e[1] == A], [
            ("B", A, 0, "running"), ("E", A, 2, "running"), ("B", A, 2, "waits for samples"),
            ("E", A, 3, "waits for samples"), ("B", A, 3, "ready"), ("E", A, 4, "ready"),
            ("B", A, 4, "running"), ("E", A, 6, "running"),
            ("B", A, 6, "waits for space in samples"), ("E", A, 7, "waits for space in samples"),
            ("B", A, 8, "ready"), ("E", A, 9, "ready"), ("B", A, 9, "running"),
            ("E", A, 11, "running"), ("B", A, 11, "waits for a notification"),
            ("E", A, 11, "waits for a notification")])

    def test_waits_that_did_not_happen(self):
        for wait, end in (((1, MARK, QUEUE, FULL), (2, MARK, 1)),
                          ((1, MARK, QUEUE, WAIT_TAKE), (2, END, QUEUE, 0)),
                          ((1, MARK, QUEUE, WAIT_ADD), (2, BEGIN, QUEUE, 1)),
                          ((1, VALUE, A, WAIT_NOTIFICATION), (2, VALUE, A, NOTIFIED))):
            got = self.convert(chrome.TASKS, record(run(0, A), wait, end, run(5, IDLE, A)))
            self.assertEqual([e[3] for e in got if e[1] == A and e[0] == "B"], ["running"])
        for other in ((2, BEGIN, QUEUE, 1), (2, END, SEM, 0), (2, MARK, QUEUE, FULL),
                      (2, VALUE, A, NOTIFIED), (2, VALUE, B, NOTIFIED)):
            got = self.convert(chrome.TASKS, record(
                run(0, A), (1, MARK, QUEUE, WAIT_TAKE), other, run(5, IDLE, A)))
            self.assertIn(("B", A, 5, "waits for samples"), got)

    def test_preempted_before_the_wait(self):
        got = self.convert(chrome.TASKS, record(
            run(0, A), (1, MARK, QUEUE, WAIT_TAKE), run(2, B, A, True), run(3, A, B),
            run(5, IDLE, A)))
        self.assertEqual([e[2:4] for e in got if e[1] == A and e[0] == "B"],
                         [(0, "running"), (2, "ready"), (3, "running")])

    def test_notifications(self):
        got = self.convert(chrome.TASKS, record(
            (0, VALUE, A, NOTIFIED), run(1, B), (2, VALUE, A, NOTIFIED), (3, BEGIN, IRQ),
            (4, VALUE, A, NOTIFIED), (5, END, IRQ), (6, BEGIN, 1), (7, VALUE, A, NOTIFIED)))
        self.assertEqual([e for e in got if e[0] == "i"], [
            ("i", A, 0, "notified"), ("i", A, 2, "notified", ("by", "display")),
            ("i", A, 4, "notified", ("by", "IRQ 28")), ("i", A, 7, "notified", ("by", "display"))])


class Names(unittest.TestCase):
    def test_default_names(self):
        self.assertEqual(names.lookup(ID_QUEUE + 4, {}).name, "queue 4")
        self.assertEqual(names.lookup(ID_QUEUE - 1, {}).name, f"event {ID_QUEUE - 1}")

    def test_types_in_a_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "t.ftr")
            capture.Writer(path, 1e6, EVENTS, {}).close()
            self.assertEqual(capture.read(path).events, EVENTS)


if __name__ == "__main__":
    unittest.main()
