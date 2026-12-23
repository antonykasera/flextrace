# @file chrome.py
# @brief Chrome trace JSON from trace records
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import struct

MARK, BEGIN, END, VALUE = range(4)
ID_CONTROL = 0x3FFF


def records(data):
    """Yield (ticks, kind, id, value), with ticks unwrapped and starting at 0."""
    ticks, last = 0, None
    for time, event in struct.iter_unpack("<II", data[: len(data) // 8 * 8]):
        if last is not None:
            ticks += (time - last) & 0xFFFFFFFF
        last = time
        yield ticks, event >> 30, event >> 16 & 0x3FFF, event & 0xFFFF


def convert(data, clock, names):
    """Return the capture as a Chrome trace, with one track per event ID."""
    out = [{"ph": "M", "name": "process_name", "pid": 0, "args": {"name": "firmware"}}]
    tracks, depth = set(), {}
    last_us = 0.0

    def emit(ph, ident, us, **extra):
        name = "events lost" if ident == ID_CONTROL else names.get(ident, f"event {ident}")
        if ident not in tracks:
            tracks.add(ident)
            out.append({"ph": "M", "name": "thread_name", "pid": 0, "tid": ident,
                        "args": {"name": name}})
        out.append({"name": name, "ph": ph, "pid": 0, "tid": ident, "ts": us, **extra})

    for ticks, kind, ident, value in records(data):
        us = ticks * 1e6 / clock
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
            emit("C", ident, us, args={"value": signed})
        else:
            emit("i", ident, us, s="t")
        last_us = us
    return {"traceEvents": out, "displayTimeUnit": "ns"}
