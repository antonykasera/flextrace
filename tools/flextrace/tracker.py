# @file tracker.py
# @brief Follows the running task and the open spans through a trace
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import collections
from array import array
from typing import NamedTuple

from .capture import BEGIN, END, ID_CONTROL, MARK, VALUE
from .names import EARLIER, ID_EXCEPTION, ID_QUEUE, ID_TASK

NO_TASK = 0xFF  # previous task of the first switch
STILL_READY = 0x100
RUNNING, READY = "running", "ready"
WAIT_TAKE, WAIT_ADD, FULL = range(3)  # values of a mark for a queue
NOTIFIED, WAIT_NOTIFICATION = range(2)  # values of a value record for a task


class Wait(NamedTuple):
    """The state of a task that waits for a queue, or for a notification if queue is None."""
    queue: int | None = None
    ends: int = END  # kind of the record that ends the wait


def is_queue(ident):
    return ID_QUEUE <= ident % EARLIER < ID_TASK


def is_task(ident):
    return ID_TASK <= ident % EARLIER < ID_EXCEPTION


def previous_task(value):
    """Return the task in the value of a task switch, or None for the first switch."""
    number = value & 0xFF
    return None if number == NO_TASK else ID_TASK + number + (value >> 16) * EARLIER


def is_interrupt(ident):
    return ID_EXCEPTION <= ident < ID_CONTROL


class Records:
    """A sequence of (ticks, kind, id, value) that takes 17 bytes per record."""

    def __init__(self):
        self.columns = array("Q"), array("B"), array("I"), array("i")

    def append(self, record):
        for column, field in zip(self.columns, record):
            column.append(field)

    def __iter__(self):
        return zip(*self.columns)

    @property
    def first(self):
        return self.columns[0][0]

    @property
    def last(self):
        return self.columns[0][-1]


def split(cap):
    """Return the records between gaps, the start of the recording and the events lost."""
    segments, start, lost = [], None, 0
    new = True
    for ns, ticks, kind, ident, value in cap.records():
        if ident != ID_CONTROL:
            if ns is not None and start is None:
                start, lost = ticks, 0
            if new:
                segments.append(Records())
                new = False
            segments[-1].append((ticks, kind, ident, value))
        elif kind in (MARK, BEGIN):
            new = True
            lost += value
    return segments, start or 0, lost


class Tracker:
    """Follows the states of the tasks and the open spans through records without a gap."""

    def __init__(self, records):
        self.running = next((previous_task(value) for _, kind, ident, value in records
                             if kind == BEGIN and is_task(ident)), None)
        self.states = {self.running: RUNNING} if self.running else {}
        self.reasons = {}  # {task: Wait}, for tasks that are about to wait
        self.stacks = collections.defaultdict(list)  # {task: [(id, begin)]}, the innermost last
        self._find_open_spans(records)

    def _find_open_spans(self, records):
        """Add the spans that end without a start in the records. Their begin is None."""
        start, found = self.running, collections.defaultdict(list)
        for _, kind, ident, _ in records:
            if is_task(ident):
                if kind == BEGIN:
                    self.running = ident
            elif is_queue(ident):
                continue
            elif kind == BEGIN:
                self.open(ident, True)
            elif kind == END and not self.close(ident):
                found[self.running].insert(0, (ident, None))
        self.running, self.stacks = start, found

    def open(self, ident, begin):
        self.stacks[self.running].append((ident, begin))

    def close(self, ident):
        """Remove the last span with this ID and return (task, begin), or None without one."""
        # another task can have opened the span
        for task in (self.running, *self.stacks):
            stack = self.stacks.get(task, [])
            for at in reversed(range(len(stack))):
                if stack[at][0] == ident:
                    return task, stack.pop(at)[1]
        return None

    def source(self):
        """Return the open interrupt handler, or the running task, or None."""
        stack = self.stacks.get(self.running)
        return stack[-1][0] if stack and is_interrupt(stack[-1][0]) else self.running

    def queue(self, kind, ident, value):
        if kind == MARK and value != FULL:
            self.reasons[self.running] = Wait(ident, BEGIN if value == WAIT_ADD else END)
        elif self.reasons.get(self.running) == Wait(ident, kind):
            del self.reasons[self.running]

    def task(self, kind, ident, value):
        """Apply a task record and return the changes as [(task, old state, new state)]."""
        if kind == BEGIN:
            previous = previous_task(value)
            reason = self.reasons.pop(previous, None)
            new = [] if previous is None else [
                (previous, READY if value & STILL_READY else reason)]
            new.append((ident, RUNNING))
            self.running = ident
        elif kind == VALUE:
            if value == WAIT_NOTIFICATION:
                self.reasons[ident] = Wait()
            elif self.reasons.get(ident) == Wait():
                del self.reasons[ident]
            return []
        elif kind == MARK and self.states.get(ident) not in (RUNNING, READY):
            new = [(ident, READY)]
        elif kind == END and ident in self.states:
            new = [(ident, None)]
        else:
            return []
        changes = []
        for task, state in new:
            changes.append((task, self.states.pop(task, None), state))
            if state:
                self.states[task] = state
        return changes
