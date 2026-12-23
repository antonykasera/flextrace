# @file report.py
# @brief Computes CPU shares, times and value ranges from a capture
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import collections

from .capture import BEGIN, END, MARK, VALUE
from .names import Event, lookup
from .tracker import RUNNING, Tracker, is_interrupt, is_task, split

COUNT = ("Count", "count", "d")
IDLE = "idle"  # name of the idle task in lower case


def analyze(cap):
    """Return the figures of a capture as a dictionary for JSON."""
    segments, start, lost = split(cap)
    trace = Trace(start, [i for i, e in cap.events.items()
                          if is_task(i) and e.name.lower() == IDLE])
    for segment in segments:
        trace.add(segment)
    end = segments[-1][-1][0] if segments else start

    def us(ticks):
        return round(ticks * 1e6 / cap.clock, 3)

    def seconds(ticks):
        return round(ticks / cap.clock, 6)

    def percent(ticks):
        return round(100 * ticks / trace.time, 3) if trace.time else None

    def name(ident):
        return {"id": ident, "name": lookup(ident, cap.events).name}

    def stats(times, **ranks):
        times = sorted(times)
        return {key: us(times[-(-q * len(times) // 100) - 1 if q else 0]) if times else None
                for key, q in ranks.items()}

    def period(kind, ident):
        return stats(trace.periods[kind, ident], period_min_us=0, period_median_us=50,
                     period_max_us=100)

    spans = [{**name(ident), "count": len(trace.times[ident]),
              "self_percent": percent(trace.own[ident]),
              "total_percent": percent(trace.total[ident]),
              **stats(trace.times[ident], min_us=0, median_us=50, p99_us=99, max_us=100),
              **period(BEGIN, ident)} for ident in sorted(trace.total)
             if not is_task(ident)]
    tasks = [{**name(ident), "count": count, "self_percent": percent(trace.own[ident]),
              "total_percent": percent(trace.total[ident]),
              **stats(trace.times[ident], median_us=50, max_us=100),
              **stats(trace.waits[ident], wait_median_us=50, wait_p99_us=99, wait_max_us=100)}
             for ident, count in sorted(trace.runs.items())]
    marks = [{**name(ident), "count": count, **period(MARK, ident)}
             for ident, count in sorted(trace.marks.items())]
    values = []
    for ident, samples in sorted(trace.values.items()):
        event = lookup(ident, cap.events)
        low, high = sorted((min(samples) * event.scale, max(samples) * event.scale))
        mean = sum(samples) / len(samples) * event.scale
        values.append({**name(ident), "unit": event.unit, "count": len(samples),
                       **{key: float(f"{x:.9g}") + 0 for key, x in
                          (("min", low), ("mean", mean), ("max", high))}})
    return {**{key: cap.info[key] for key in ("program", "core", "recorded") if key in cap.info},
            "clock_hz": cap.clock, "duration_s": seconds(end - start),
            "missing_s": seconds(end - start - trace.time), "events": trace.events, "lost": lost,
            "busy_percent": percent(trace.busy), "tasks": tasks, "spans": spans, "marks": marks,
            "values": values}


class Trace:
    """Sums over the records from the start of the recording, in ticks."""

    def __init__(self, start, idle):
        self.start, self.idle = start, idle
        self.time = self.busy = self.events = 0
        # Tasks and spans share these tables because their IDs differ.
        self.total, self.own, self.marks, self.runs = (collections.Counter() for _ in range(4))
        self.times, self.waits, self.periods, self.values = (
            collections.defaultdict(list) for _ in range(4))

    def add(self, records):
        """Add records with no lost events between them."""
        tracker = Tracker(records)
        starts, since = {}, {}
        last = max(records[0][0], self.start)
        for ticks, kind, ident, value in records:
            if ticks > last:
                self.interval(tracker, ticks - last)
                last = ticks
            live = ticks >= self.start
            self.events += live
            if is_task(ident):
                for task, old, new in tracker.task(kind, ident, value):
                    begin = since.pop(task, None)
                    if live and begin is not None and new == RUNNING:
                        self.waits[task].append(ticks - begin)
                    elif live and begin is not None and old == RUNNING:
                        self.times[task].append(ticks - begin)
                    # Preemption leaves a task ready, which does not count as a wait.
                    if live and (new == RUNNING or kind == MARK):
                        since[task] = ticks
                    self.runs[task] += live and new == RUNNING
                continue
            if kind == BEGIN:
                tracker.open(ident, ticks if live else None)
            elif kind == END:
                begin = tracker.close(ident)[1]
                if begin is not None:
                    self.times[ident].append(ticks - begin)
            if not live:
                continue
            if kind == VALUE:
                self.values[ident].append(value)
            elif kind == MARK:
                self.marks[ident] += 1
            else:
                self.total[ident] += 0
            if kind in (MARK, BEGIN):
                if (kind, ident) in starts:
                    self.periods[kind, ident].append(ticks - starts[kind, ident])
                starts[kind, ident] = ticks

    def interval(self, tracker, ticks):
        self.time += ticks
        task = tracker.running
        spans = [span for span, _ in tracker.stacks[task]]
        if spans or task not in (None, *self.idle):
            self.busy += ticks
        if spans:
            self.own[spans[-1]] += ticks
        if task:
            self.total[task] += ticks
            if not any(map(is_interrupt, spans)):
                self.own[task] += ticks
        for span in {span for stack in tracker.stacks.values() for span, _ in stack}:
            self.total[span] += ticks


def text(report):
    """Return a report as text with one table per kind of event."""
    lines = [f"{key.capitalize() + ':':<10} {report[key]}"
             for key in ("program", "core", "recorded") if key in report]
    lines += [f"Duration:  {report['duration_s']:.3f} s"
              + (f", {report['missing_s']:.3f} s missing" if report["missing_s"] else ""),
              f"Events:    {report['events']}, {report['lost']} lost",
              f"Busy:      {number(report['busy_percent'], '.1f', '%')}"]
    tasks, spans = (sorted(report[kind], key=lambda e: -(e["self_percent"] or 0))
                    for kind in ("tasks", "spans"))
    lines += table("Tasks", tasks, ("Runs", "count", "d"), ("Self %", "self_percent", ".1f"),
                   ("Total %", "total_percent", ".1f"), ("Median us", "median_us", ".2f"),
                   ("Max us", "max_us", ".2f"), ("Median wait us", "wait_median_us", ".2f"),
                   ("Max wait us", "wait_max_us", ".2f"))
    lines += table("Spans", spans, COUNT, ("Self %", "self_percent", ".1f"),
                   ("Total %", "total_percent", ".1f"), ("Min us", "min_us", ".2f"),
                   ("Median us", "median_us", ".2f"), ("P99 us", "p99_us", ".2f"),
                   ("Max us", "max_us", ".2f"))
    lines += table("Time between starts", spans + report["marks"], COUNT,
                   ("Min us", "period_min_us", ".2f"), ("Median us", "period_median_us", ".2f"),
                   ("Max us", "period_max_us", ".2f"))
    values = [{**e, "name": Event(e["name"], e["unit"]).label()} for e in report["values"]]
    lines += table("Values", values, COUNT, ("Min", "min", "g"), ("Mean", "mean", ".4g"),
                   ("Max", "max", "g"))
    return "\n".join(lines)


def table(title, events, *columns):
    if not events:
        return []
    rows = [[title, *(heading for heading, _, _ in columns)]]
    rows += [[event["name"], *(number(event[key], style) for _, key, style in columns)]
             for event in events]
    widths = [max(map(len, column)) for column in zip(*rows)]
    return [""] + ["  ".join([row[0].ljust(widths[0])]
                             + [cell.rjust(w) for cell, w in zip(row[1:], widths[1:])])
                   for row in rows]


def number(value, style, unit=""):
    return "-" if value is None else format(value, style) + unit
