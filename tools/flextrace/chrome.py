# @file chrome.py
# @brief Converts a capture to the Chrome trace format
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

from .names import Event

MARK, BEGIN, END, VALUE = range(4)
ID_CONTROL = 0x3FFF


def convert(capture):
    """Return the Chrome trace of a capture, with one track per event ID."""
    out = [{"ph": "M", "name": "process_name", "pid": 0, "args": {"name": "firmware"}}]
    tracks, depth = set(), {}
    last_us = 0.0
    buffered = False

    def event(ident):
        if ident == ID_CONTROL:
            return Event("events lost")
        return capture.events.get(ident) or Event(f"event {ident}")

    def emit(ph, ident, us, **extra):
        name = event(ident).name
        if ident not in tracks:
            tracks.add(ident)
            out.append({"ph": "M", "name": "thread_name", "pid": 0, "tid": ident,
                        "args": {"name": name}})
        out.append({"name": name, "ph": ph, "pid": 0, "tid": ident, "ts": us, **extra})

    for ns, ticks, kind, ident, value in capture.records():
        us = ticks * 1e6 / capture.clock
        if buffered and ns is not None:
            out.append({"name": "recording started", "ph": "i", "pid": 0, "ts": us, "s": "g"})
        buffered = ns is None
        if ident == ID_CONTROL:
            if kind != MARK:
                continue
            # the ends of open spans may be among the lost events
            for span, n in depth.items():
                for _ in range(n):
                    emit("E", span, last_us)
            depth.clear()
            emit("i", ident, us, s="t", args={"count": value})
        elif kind == BEGIN:
            depth[ident] = depth.get(ident, 0) + 1
            emit("B", ident, us)
        elif kind == END:
            if depth.get(ident, 0) > 0:
                depth[ident] -= 1
                emit("E", ident, us)
        elif kind == VALUE:
            signed = value - 0x10000 if value & 0x8000 else value
            _, unit, scale = event(ident)
            # Perfetto appends the key to the name of the counter
            emit("C", ident, us, args={unit or "value": signed * scale})
        else:
            emit("i", ident, us, s="t")
        last_us = us
    return {"traceEvents": out, "displayTimeUnit": "ns"}
