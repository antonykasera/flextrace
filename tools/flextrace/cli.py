# @file cli.py
# @brief The flextrace command
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import argparse
import json
import sys

from . import __version__
from .chrome import convert
from .errors import ToolError
from .names import read_names


def frequency(text):
    hz = float(text)
    if not 0 < hz < float("inf"):
        raise ValueError
    return hz


def cmd_convert(args):
    names = read_names(args.names) if args.names else {}
    with open(args.capture, "rb") as f:
        data = f.read()
    if len(data) % 8:
        print(f"flextrace: {args.capture} ends in the middle of an event. "
              f"The last {len(data) % 8} bytes are ignored.", file=sys.stderr)
    text = json.dumps(convert(data, args.clock, names), separators=(",", ":"))
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        print(text)


def parser():
    ap = argparse.ArgumentParser(
        prog="flextrace", description="Host tools for flextrace, an event tracer for Cortex-M.")
    ap.add_argument("--version", action="version", version=f"flextrace {__version__}")
    sub = ap.add_subparsers(required=True, metavar="COMMAND")

    text = "Convert a capture to Chrome trace JSON, which ui.perfetto.dev opens."
    p = sub.add_parser("convert", help="convert a capture for Perfetto", description=text)
    p.add_argument("capture", help="the bytes read from the RTT buffer")
    p.add_argument("--clock", type=frequency, required=True, metavar="HZ",
                   help="frequency of the timestamps, as passed to ftr_init")
    p.add_argument("--names", metavar="FILE", help="event names, one ID and name per line")
    p.add_argument("-o", "--output", metavar="FILE",
                   help="output file (default: standard output)")
    p.set_defaults(run=cmd_convert)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        args.run(args)
    except ToolError as e:
        sys.exit(f"flextrace: {e}")
    except OSError as e:
        sys.exit(f"flextrace: {e.filename}: {e.strerror}" if e.filename else f"flextrace: {e}")
