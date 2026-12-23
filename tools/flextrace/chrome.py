# @file chrome.py
# @brief Converts a capture to the Chrome trace format
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

from .capture import BEGIN, END, ID_CONTROL, MARK, VALUE, signed
from .names import ID_EXCEPTION, Event, lookup


def convert(capture):
    """Return the Chrome trace of a capture, with one track per event ID.

    Interrupts go in a second process, which Perfetto shows as a separate group.
    """
    out = [{"ph": "M", "name": "process_name", "pid": 0, "args": {"name": "firmware"}}]
    tracks, depth = set(), {}
    interrupts = False
    # a record without an argument holds 0
    with_arg = {ident for _, _, kind, ident, value in capture.records()
                if kind in (MARK, BEGIN) and value}
    last_us = 0.0
    buffered = False

    def event(ident):
        if ident == ID_CONTROL:
            return Event("events lost")
        return lookup(ident, capture.events)

    def argument(ident, value):
        return {"args": {"arg": value}} if ident in with_arg else {}

    def emit(ph, ident, us, **extra):
        nonlocal interrupts
        name = event(ident).name
        pid = int(ID_EXCEPTION <= ident < ID_CONTROL)
        if pid and not interrupts:
            interrupts = True
            out.append({"ph": "M", "name": "process_name", "pid": pid,
                        "args": {"name": "interrupts"}})
        if ident not in tracks:
            tracks.add(ident)
            out.append({"ph": "M", "name": "thread_name", "pid": pid, "tid": ident,
                        "args": {"name": name}})
        out.append({"name": name, "ph": ph, "pid": pid, "tid": ident, "ts": us, **extra})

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
            emit("B", ident, us, **argument(ident, value))
        elif kind == END:
            if depth.get(ident, 0) > 0:
                depth[ident] -= 1
                emit("E", ident, us)
        elif kind == VALUE:
            _, unit, scale = event(ident)
            # Perfetto appends the key to the name of the counter
            emit("C", ident, us, args={unit or "value": signed(value) * scale})
        else:
            emit("i", ident, us, s="t", **argument(ident, value))
        last_us = us
    return {"traceEvents": out, "displayTimeUnit": "ns"}
