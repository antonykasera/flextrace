# @file cli.py
# @brief The flextrace command
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import argparse
import collections
import json
import math
import os
import sys

from . import __version__, capture, chrome, names
from .elf import Elf
from .errors import ToolError


def warn(text):
    print(f"flextrace: {text}", file=sys.stderr)


def frequency(text):
    hz = float(text)
    if not (math.isfinite(hz) and hz > 0):
        raise ValueError
    return hz


def load(args):
    """Read the capture named on the command line, with the names passed beside it."""
    cap = capture.read(args.capture, args.clock)
    if cap.damage:
        warn(f"{args.capture} ends in the middle of a record. "
             f"The last {cap.damage} bytes are ignored.")
    if args.elf:
        cap.events = names.from_elf(Elf(args.elf))
    elif args.names:
        cap.events = names.from_file(args.names)
    check_clock(cap)
    return cap


def check_clock(cap):
    times = cap.clock_mismatch()
    if times:
        warn(f"The timestamps cover {times[0]:.2f} s and the recording took {times[1]:.2f} s. "
             "Check the clock_hz argument of ftr_init. "
             "On some devices the counter also stops while the core sleeps.")


def trace_json(cap):
    return json.dumps(chrome.convert(cap), separators=(",", ":"))


def cmd_convert(args):
    text = trace_json(load(args))
    if args.output == "-":
        print(text)
        return
    path = args.output or os.path.splitext(args.capture)[0] + ".json"
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"Wrote {path}. Open it in https://ui.perfetto.dev.")


def cmd_info(args):
    with open(args.file, "rb") as f:
        start = f.read(len(capture.START))
    if start[:4] == b"\x7fELF":
        program_info(Elf(args.file))
    elif start == capture.START:
        args.capture = args.file
        args.clock = args.elf = args.names = None
        capture_info(load(args))
    else:
        raise ToolError(f"{args.file} is neither an ELF file nor a flextrace capture.")


def program_info(elf):
    print(f"Program:   {elf.path}")
    if not {"ftr_rtt", "ftr_info"} <= elf.symbols.keys():
        print("The program does not contain flextrace. Check that src/ftr.c is linked "
              "and that FTR_DISABLE is not defined.")
    events = names.from_elf(elf)
    if events:
        print(f"\n{'ID':>5}  Name")
    for ident, event in sorted(events.items()):
        print(f"{ident:>5}  {label(event)}")


def capture_info(cap):
    counts, ticks, lost, before = collections.Counter(), 0, 0, 0
    live = False
    for ns, ticks, kind, ident, value in cap.records():
        if ident != chrome.ID_CONTROL:
            counts[ident] += 1
            if ns is not None and not live:
                live, before, lost = True, lost, 0
        elif kind == chrome.MARK:
            lost += value
    for key in ("program", "core", "recorded"):
        if key in cap.info:
            print(f"{key.capitalize() + ':':<10} {cap.info[key]}")
    print(f"Clock:     {cap.clock / 1e6:g} MHz")
    print(f"Duration:  {ticks / cap.clock:.3f} s")
    print(f"Events:    {counts.total()}, {lost} lost"
          + (f", {before} lost before the recording started" if before else ""))
    if cap.events or counts:
        print(f"\n{'ID':>5}  {'Events':>9}  Name")
    for ident in sorted(cap.events.keys() | counts.keys()):
        event = cap.events.get(ident)
        print(f"{ident:>5}  {counts[ident]:>9}  {label(event) if event else '-'}")


def label(event):
    return f"{event.name} [{event.unit}]" if event.unit else event.name


def parser():
    ap = argparse.ArgumentParser(
        prog="flextrace", description="Host tools for flextrace, an event tracer for Cortex-M.")
    ap.add_argument("--version", action="version", version=f"flextrace {__version__}")
    sub = ap.add_subparsers(required=True, metavar="COMMAND")

    text = "Convert a capture to Chrome trace JSON, which ui.perfetto.dev opens."
    p = sub.add_parser("convert", help="convert a capture for Perfetto", description=text)
    p.add_argument("capture", help="a .ftr file, or the bytes read from the RTT buffer")
    p.add_argument("--clock", type=frequency, metavar="HZ",
                   help="frequency of the timestamps, needed for raw bytes")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--elf", metavar="FILE", help="take the event names from this program")
    group.add_argument("--names", metavar="FILE",
                       help="take the event names from a text file, one ID and name per line")
    p.add_argument("-o", "--output", metavar="FILE",
                   help="output file, or - for standard output "
                        "(default: the capture's name with .json)")
    p.set_defaults(run=cmd_convert)

    text = "Print the settings and the event names of a program or a capture."
    p = sub.add_parser("info", help="describe a program or a capture", description=text)
    p.add_argument("file", help="an ELF file or a .ftr file")
    p.set_defaults(run=cmd_info)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        args.run(args)
    except ToolError as e:
        sys.exit(f"flextrace: {e}")
    except OSError as e:
        sys.exit(f"flextrace: {e.filename}: {e.strerror}" if e.filename else f"flextrace: {e}")
