#!/usr/bin/env python3
# @file ftr_decode.py
# @brief Convert a flextrace capture to Chrome trace JSON
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import argparse
import json
import struct
import sys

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


def read_names(path):
    names = {}
    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            fields = line.split("#")[0].split(None, 1)
            if not fields:
                continue
            try:
                ident, name = int(fields[0], 0), fields[1].strip()
            except (ValueError, IndexError):
                sys.exit(f"ftr_decode: {path}:{number} is not an ID and a name. "
                         "Write it as in: 1 adc_isr")
            names[ident] = name
    return names


def frequency(text):
    hz = float(text)
    if not 0 < hz < float("inf"):
        raise ValueError
    return hz


def main():
    ap = argparse.ArgumentParser(
        description="Convert a flextrace capture to Chrome trace JSON, which "
                    "ui.perfetto.dev opens.")
    ap.add_argument("capture", help="the bytes read from the RTT buffer")
    ap.add_argument("--clock", type=frequency, required=True, metavar="HZ",
                    help="frequency of the timestamps, the CPU clock by default")
    ap.add_argument("--names", metavar="FILE",
                    help="event names, one ID and name per line")
    ap.add_argument("-o", "--output", metavar="FILE",
                    help="output file (default: standard output)")
    args = ap.parse_args()

    try:
        names = read_names(args.names) if args.names else {}
        with open(args.capture, "rb") as f:
            data = f.read()
        if len(data) % 8:
            print(f"ftr_decode: {args.capture} ends in the middle of an event. "
                  f"The last {len(data) % 8} bytes are ignored.", file=sys.stderr)
        text = json.dumps(convert(data, args.clock, names), indent=1) + "\n"
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(text)
        else:
            sys.stdout.write(text)
    except OSError as e:
        sys.exit(f"ftr_decode: {e.filename}: {e.strerror}")


if __name__ == "__main__":
    main()
