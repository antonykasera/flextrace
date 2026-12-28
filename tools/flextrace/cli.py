# @file cli.py
# @brief The flextrace command
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import argparse
import collections
import io
import itertools
import json
import math
import os
import sys

from . import __version__, capture, chrome, limits, link, names, openocd, perfetto, record, report
from .elf import Elf
from .errors import ToolError
from .tracker import is_queue, is_task

NO_TRACE = "Check that src/ftr.c is linked and that FTR_DISABLE is not defined."


def has_trace(elf):
    return {"ftr_rtt", "ftr_info"} <= elf.symbols.keys()


def warn(text):
    print(f"flextrace: {text}", file=sys.stderr)


def positive(text):
    value = float(text)
    if not (math.isfinite(value) and value > 0):
        raise argparse.ArgumentTypeError(f"{text} is not a positive number")
    return value


def load(args):
    cap = capture.read(args.capture, args.clock)
    if cap.damage:
        warn(f"{args.capture} ends in the middle of a record. "
             f"The last {cap.damage} bytes are ignored.")
    if args.elf or args.names:
        # the names of tasks and queues are in the capture and not in the ELF file
        kept = {i: e for i, e in cap.events.items() if is_task(i) or is_queue(i)}
        new = names.from_elf(Elf(args.elf)) if args.elf else names.from_file(args.names)
        cap.events = kept | new
    check_clock(cap)
    return cap


def check_clock(cap):
    times = cap.clock_mismatch()
    if times:
        warn(f"The timestamps cover {times[0]:.2f} s and the recording took {times[1]:.2f} s. "
             "Check the clock_hz argument of ftr_init. "
             "On some devices the counter also stops while the core sleeps.")


def trace_json(cap):
    """Yield the parts of the JSON text of a Chrome trace."""
    events = chrome.convert(cap)
    start = '{"traceEvents":['
    while batch := list(itertools.islice(events, 1000)):
        yield start + json.dumps(batch, separators=(",", ":"))[1:-1]
        start = ","
    yield '],"displayTimeUnit":"ns"}'


def cmd_convert(args):
    cap = load(args)
    if args.output == "-":
        sys.stdout.writelines(trace_json(cap))
        print()
        return
    path = args.output or os.path.splitext(args.capture)[0] + ".json"
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(trace_json(cap))
    print(f"Wrote {path}.")
    if args.open:
        perfetto.show(trace_json(cap))


def cmd_record(args):
    elf = Elf(args.elf)
    if not has_trace(elf):
        raise ToolError(f"{elf.path} does not contain flextrace. {NO_TRACE}")
    events = names.from_elf(elf)
    until = names.find(args.until, events) if args.until else None
    if args.serial or args.tcp:
        if args.reset:
            raise ToolError("--reset needs a debug probe. Remove it, or record without --serial "
                            "and --tcp.")
        port = link.SerialPort(args.serial, args.baud) if args.serial else link.connect(args.tcp)
        packets = link.Packets(port)
        count, lost, seconds = record.record_link(packets, os.path.basename(elf.path), args.output,
                                                  events, args.seconds, until)
        if packets.reason:
            warn(packets.reason)
    else:
        if args.server:
            server = openocd.join(args.server)
        else:
            server = openocd.start(args.openocd, args.probe, args.speed, args.openocd_config)
        try:
            count, lost, seconds = record.record(elf, server, args.output, events, args.seconds,
                                                 until, args.reset)
        finally:
            server.close()
    print(f"Wrote {args.output}, {count} events"
          + (f" in {seconds:.1f} s." if seconds is not None else "."))
    if lost:
        warn(f"{lost} events were lost because the buffer was full"
             + (" or packets were damaged. " if args.serial or args.tcp else ". ")
             + "Enlarge the buffer or record fewer events.")
    cap = capture.read(args.output)
    check_clock(cap)
    if args.open:
        perfetto.show(trace_json(cap))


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
    if not has_trace(elf):
        print(f"The program does not contain flextrace. {NO_TRACE}")
    events = {i: e for i, e in names.from_elf(elf).items() if i < names.ID_EXCEPTION}
    if events:
        print(f"\n{'ID':>5}  Name")
    for ident, event in sorted(events.items()):
        print(f"{ident:>5}  {event.label()}")


def capture_info(cap):
    counts, start, ticks, lost, before = collections.Counter(), 0, 0, 0, 0
    live, clocks = False, set()
    for ns, ticks, kind, ident, value in cap.records():
        if ident != capture.ID_CONTROL:
            counts[ident] += 1
            if ns is not None and not live:
                live, start, before, lost = True, ticks, lost, 0
        elif kind == capture.MARK:
            lost += value
        elif kind == capture.VALUE:
            clocks.add(value)
    for key in ("program", "core", "recorded"):
        if key in cap.info:
            print(f"{key.capitalize() + ':':<10} {cap.info[key]}")
    print("Clock:     " + ", ".join(f"{hz / 1e6:g}" for hz in sorted(clocks or {cap.clock}))
          + " MHz")
    print(f"Duration:  {(ticks - start) / cap.clock:.3f} s")
    print(f"Events:    {counts.total()}, {lost} lost"
          + (f", {before} lost before the recording started" if before else ""))
    if cap.events or counts:
        print(f"\n{'ID':>5}  {'Events':>9}  Name")
    for ident in sorted({i for i in cap.events if i < names.ID_EXCEPTION} | counts.keys()):
        print(f"{ident:>5}  {counts[ident]:>9}  {names.lookup(ident, cap.events).label()}")


def cmd_report(args):
    cap = load(args)
    result = report.analyze(cap)
    print(json.dumps(result, indent=2) if args.json else report.text(result))
    if any(task["id"] == names.ID_TASK for task in result["tasks"]):
        warn("Some tasks have no number and are shown as other tasks. If the idle task is one of "
             "them, the CPU load is too high. Increase FTR_TASKS.")
    if args.limits:
        count, failures = limits.check(result, args.limits, cap.events)
        for failure in failures:
            warn(failure)
        if not args.json:
            print(f"\nLimits:    {count} checked, {len(failures)} exceeded")
        if failures:
            sys.exit(3)


def capture_arguments(p):
    p.add_argument("capture", help="a .ftr file, or the bytes read from the RTT buffer")
    p.add_argument("--clock", type=positive, metavar="HZ",
                   help="frequency of the timestamps, needed for raw bytes")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--elf", metavar="FILE", help="take the event names from this program")
    group.add_argument("--names", metavar="FILE",
                       help="take the event names from a text file, one ID and name per line")


def parser():
    ap = argparse.ArgumentParser(
        prog="flextrace", description="Host tools for flextrace, an event tracer for Cortex-M.")
    ap.add_argument("--version", action="version", version=f"flextrace {__version__}")
    sub = ap.add_subparsers(required=True, metavar="COMMAND")

    text = ("Record events from a running target through a debug probe and OpenOCD, or from a "
            "serial port or a TCP server. The target keeps running unless --reset is given.")
    p = sub.add_parser("record", help="record events from a target", description=text)
    p.add_argument("elf", help="the ELF file of the program on the target")
    p.add_argument("-o", "--output", metavar="FILE", default="trace.ftr",
                   help="capture file (default: %(default)s)")
    p.add_argument("-t", "--seconds", type=positive, metavar="S",
                   help="stop after this time (default: stop on Ctrl-C)")
    p.add_argument("--until", metavar="EVENT", help="stop at this event, given by name or ID")
    p.add_argument("--reset", action="store_true", help="reset the target first")
    p.add_argument("--open", action="store_true",
                   help="open the recording in Perfetto")
    p.add_argument("--probe", choices=openocd.PROBES,
                   help="debug probe (default: the first one found)")
    p.add_argument("--speed", type=int, default=4000, metavar="KHZ",
                   help="SWD clock (default: %(default)s)")
    p.add_argument("--openocd", metavar="PATH", default="openocd", help="the OpenOCD program")
    p.add_argument("--openocd-config", metavar="FILE", action="append", default=[],
                   help="OpenOCD file for the probe and the target, "
                        "in place of --probe and --speed (can be repeated)")
    p.add_argument("--server", metavar="HOST:PORT",
                   help="use the Tcl port of an OpenOCD that is already running")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--serial", metavar="PORT",
                       help="receive packets of ftr_packet from this serial port")
    group.add_argument("--tcp", metavar="HOST:PORT",
                       help="receive packets of ftr_packet from this server")
    p.add_argument("--baud", type=int, default=115200, metavar="RATE",
                   help="baud rate of the serial port (default: %(default)s)")
    p.set_defaults(run=cmd_record)

    text = "Convert a capture to Chrome trace JSON, which ui.perfetto.dev opens."
    p = sub.add_parser("convert", help="convert a capture for Perfetto", description=text)
    capture_arguments(p)
    p.add_argument("-o", "--output", metavar="FILE",
                   help="output file, or - for standard output "
                        "(default: the capture's name with .json)")
    p.add_argument("--open", action="store_true",
                   help="open the trace in Perfetto")
    p.set_defaults(run=cmd_convert)

    text = "Print the CPU load, the times of the spans and the ranges of the values in a capture."
    p = sub.add_parser("report", help="print the times and the CPU load in a capture",
                       description=text)
    capture_arguments(p)
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p.add_argument("--limits", metavar="FILE",
                   help="compare the report with the limits in a TOML file, "
                        "and exit with status 3 if one is exceeded")
    p.set_defaults(run=cmd_report)

    text = "Print the settings and the event names of a program or a capture."
    p = sub.add_parser("info", help="describe a program or a capture", description=text)
    p.add_argument("file", help="an ELF file or a .ftr file")
    p.set_defaults(run=cmd_info)
    return ap


def main(argv=None):
    # on Windows, redirected output uses a code page that lacks most characters
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    args = parser().parse_args(argv)
    try:
        args.run(args)
    except KeyboardInterrupt:
        sys.exit(130)
    except ToolError as e:
        sys.exit(f"flextrace: {e}")
    except OSError as e:
        sys.exit(f"flextrace: {e.filename}: {e.strerror}" if e.filename else f"flextrace: {e}")
