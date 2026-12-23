# @file chrome.py
# @brief Converts a capture to the Chrome trace format
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import collections

from .capture import BEGIN, END, ID_CONTROL, MARK, VALUE
from .names import Event, lookup
from .tracker import Tracker, is_interrupt, is_task, split

FIRMWARE, INTERRUPTS, TASKS = range(3)  # processes, which Perfetto shows as groups
PROCESSES = "firmware", "interrupts", "tasks"


def convert(capture):
    """Return the Chrome trace of a capture, with one track per event ID.

    A span used by several tasks has one track per task.
    """
    out, processes, tracks = [], set(), set()
    segments = split(capture)[0]
    # a record without an argument holds 0
    with_arg = {ident for records in segments for _, kind, ident, value in records
                if kind in (MARK, BEGIN) and value}
    shared = shared_spans(segments)
    segments = iter(segments)
    tracker = None
    last_us = 0.0
    buffered = False

    def event(ident):
        if ident == ID_CONTROL:
            return Event("events lost")
        return lookup(ident, capture.events)

    def argument(ident, value):
        return {"args": {"arg": value}} if ident in with_arg else {}

    def process(pid):
        if pid not in processes:
            processes.add(pid)
            out.append({"ph": "M", "name": "process_name", "pid": pid,
                        "args": {"name": PROCESSES[pid]}})

    def emit(ph, ident, us, task=None, name=None, **extra):
        pid = TASKS if is_task(ident) else INTERRUPTS if is_interrupt(ident) else FIRMWARE
        tid, track = ident, event(ident).name
        if task and ident in shared:
            tid, track = task << 16 | ident, f"{track} ({event(task).name})"
        process(pid)
        if tid not in tracks:
            tracks.add(tid)
            out.append({"ph": "M", "name": "thread_name", "pid": pid, "tid": tid,
                        "args": {"name": track}})
        out.append({"name": name or event(ident).name, "ph": ph, "pid": pid, "tid": tid,
                    "ts": us, **extra})

    process(FIRMWARE)
    for ns, ticks, kind, ident, value in capture.records():
        us = ticks * 1e6 / capture.clock
        if buffered and ns is not None:
            out.append({"name": "recording started", "ph": "i", "pid": FIRMWARE, "ts": us,
                        "s": "g"})
        buffered = ns is None
        if ident == ID_CONTROL:
            if kind != MARK:
                continue
            if tracker:
                # the ends of open spans may be among the lost events
                for task, stack in tracker.stacks.items():
                    for span, begin in reversed(stack):
                        if begin:
                            emit("E", span, last_us, task)
                for task, state in tracker.states.items():
                    emit("E", task, last_us, name=state)
                tracker = None
            emit("i", ident, us, s="t", args={"count": value})
            last_us = us
            continue
        if tracker is None:
            tracker = Tracker(next(segments))
            for task, state in tracker.states.items():
                emit("B", task, us, name=state)
        if is_task(ident):
            for task, old, new in tracker.task(kind, ident, value):
                if old:
                    emit("E", task, us, name=old)
                if new:
                    emit("B", task, us, name=new)
        elif kind == BEGIN:
            tracker.open(ident, True)
            emit("B", ident, us, tracker.running, **argument(ident, value))
        elif kind == END:
            task, begin = tracker.close(ident)
            if begin:
                emit("E", ident, us, task)
        elif kind == VALUE:
            _, unit, scale = event(ident)
            # Perfetto appends the key to the name of the counter
            emit("C", ident, us, args={unit or "value": value * scale})
        else:
            emit("i", ident, us, s="t", **argument(ident, value))
        last_us = us
    return {"traceEvents": out, "displayTimeUnit": "ns"}


def shared_spans(segments):
    """Return the IDs of the spans that more than one task starts."""
    owners = collections.defaultdict(set)
    for records in segments:
        running = Tracker(records).running
        for _, kind, ident, _ in records:
            if kind == BEGIN and is_task(ident):
                running = ident
            elif kind == BEGIN and not is_interrupt(ident):
                owners[ident].add(running)
    return {ident for ident, tasks in owners.items() if len(tasks) > 1}
