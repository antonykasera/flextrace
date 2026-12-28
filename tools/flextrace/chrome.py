# @file chrome.py
# @brief Converts a capture to the Chrome trace format
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import collections
import functools

from .capture import BEGIN, END, ID_CLOCK, ID_CONTROL, MARK, VALUE
from .names import Event, lookup
from .tracker import FULL, NOTIFIED, Tracker, Wait, is_interrupt, is_queue, is_task, split

FIRMWARE, INTERRUPTS, TASKS, QUEUES = range(4)  # processes, which Perfetto shows as groups
PROCESSES = "firmware", "interrupts", "tasks", "queues"


def convert(capture):
    """Yield the events of a Chrome trace, with one track per event ID."""
    out, processes, tracks = [], set(), set()
    segments = split(capture)[0]
    # a record without an argument holds 0
    with_arg = {ident for records in segments for _, kind, ident, value in records
                if kind in (MARK, BEGIN) and value}
    shared = shared_spans(segments)
    segments = iter(segments)
    tracker = None
    held = {}  # {mutex: name of the task that holds it}
    last_us = 0.0
    buffered = False

    @functools.cache
    def event(ident):
        if ident == ID_CONTROL:
            return Event("recording")
        if ident == ID_CLOCK:
            return Event("clock")
        return lookup(ident, capture.events)

    def label(state):
        if not isinstance(state, Wait):
            return state
        if state.queue is None:
            return "waits for a notification"
        space = "space in " if state.ends == BEGIN else ""
        return f"waits for {space}{event(state.queue).name}"

    def argument(ident, value):
        return {"args": {"arg": value}} if ident in with_arg else {}

    def process(pid):
        if pid not in processes:
            processes.add(pid)
            out.append({"ph": "M", "name": "process_name", "pid": pid,
                        "args": {"name": PROCESSES[pid]}})

    def emit(ph, ident, us, task=None, name=None, **extra):
        pid = (TASKS if is_task(ident) else INTERRUPTS if is_interrupt(ident)
               else QUEUES if is_queue(ident) else FIRMWARE)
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
        yield from out
        out.clear()
        us = ticks * 1e6 / capture.clock
        if buffered and ns is not None:
            emit("i", ID_CONTROL, us, name="recording started", s="t")
        buffered = ns is None
        if ident == ID_CONTROL:
            if kind == VALUE:
                emit("C", ID_CLOCK, us, args={"MHz": value / 1e6})
            if kind not in (MARK, BEGIN):
                continue
            if tracker:
                # the ends of open spans may be in the gap
                for task, stack in tracker.stacks.items():
                    for span, begin in reversed(stack):
                        if begin:
                            emit("E", span, last_us, task)
                for task, state in tracker.states.items():
                    emit("E", task, last_us, name=label(state))
                for mutex, holder in held.items():
                    emit("E", mutex, last_us, name=holder)
                tracker, held = None, {}
            if kind == MARK:
                emit("i", ident, us, name="events lost", s="t", args={"count": value})
            else:
                emit("i", ident, us, name="trace restarted", s="t")
            last_us = us
            continue
        if tracker is None:
            tracker = Tracker(next(segments))
            for task, state in tracker.states.items():
                emit("B", task, us, name=state)
        if is_queue(ident):
            tracker.queue(kind, ident, value)
            if kind == MARK:
                if value == FULL:
                    emit("i", ident, us, s="t", name=f"{event(ident).name} is full")
            elif event(ident).type != "mutex":
                emit("C", ident, us, args={"items": value})
            elif kind == END:
                held[ident] = event(tracker.running).name if tracker.running else "taken"
                emit("B", ident, us, name=held[ident])
            elif ident in held:
                emit("E", ident, us, name=held.pop(ident))
        elif is_task(ident):
            if kind == VALUE and value == NOTIFIED:
                source = tracker.source()
                emit("i", ident, us, s="t", name="notified",
                     **({"args": {"by": event(source).name}} if source else {}))
            for task, old, new in tracker.task(kind, ident, value):
                if old:
                    emit("E", task, us, name=label(old))
                if new:
                    emit("B", task, us, name=label(new))
        elif kind == BEGIN:
            tracker.open(ident, True)
            emit("B", ident, us, tracker.running, **argument(ident, value))
        elif kind == END:
            task, begin = tracker.close(ident)
            if begin:
                emit("E", ident, us, task)
        elif kind == VALUE:
            _, unit, scale, _ = event(ident)
            # Perfetto appends the key to the name of the counter
            emit("C", ident, us, args={unit or "value": value * scale})
        else:
            emit("i", ident, us, s="t", **argument(ident, value))
        last_us = us
    yield from out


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
