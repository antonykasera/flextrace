# @file names.py
# @brief Reads event names from an ELF file or a text file
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import math
import struct
from typing import NamedTuple

from .errors import ToolError

SECTION = ".ftr_names"


class Event(NamedTuple):
    name: str
    unit: str = ""
    scale: float = 1.0

    def label(self):
        return f"{self.name} [{self.unit}]" if self.unit else self.name


def from_elf(elf):
    """Return {id: Event} from the FTR_NAME and FTR_COUNTER macros in a program."""
    data, events, at = elf.section(SECTION), {}, 0
    try:
        while at < len(data):
            owner, size, _ = struct.unpack_from("<III", data, at)
            start = at + 12 + (owner + 3 & ~3)
            ident, = struct.unpack_from("<I", data, start)
            name, unit, scale, _ = data[start + 4: start + size].decode().split("\0")
            add(events, ident, parse(name, unit, scale), elf.path)
            at = start + (size + 3 & ~3)
    except (struct.error, ValueError):
        raise ToolError(f"The event names in {elf.path} are damaged. Build it again.") from None
    return events


def parse(name, unit, scale):
    try:
        factor = float(scale or 1)
    except ValueError:
        factor = math.nan
    if not math.isfinite(factor):
        raise ToolError(f'The scale of "{name}" is {scale}. '
                        "Write it as a decimal number in FTR_COUNTER.")
    return Event(name, unit, factor)


def add(events, ident, event, path):
    old = events.setdefault(ident, event)
    if old != event:
        raise ToolError(f'{path} gives event {ident} to both "{old.name}" and "{event.name}". '
                        "Change one of the IDs.")


def from_file(path):
    """Return {id: Event} from a file with one ID and name per line."""
    events = {}
    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            fields = line.split("#")[0].split(None, 1)
            if not fields:
                continue
            try:
                ident, name = int(fields[0], 0), fields[1].strip()
            except (ValueError, IndexError):
                raise ToolError(f"{path}:{number} is not an ID and a name. "
                                "Use the form `1 adc_isr`.") from None
            add(events, ident, Event(name), path)
    return events


def find(text, events):
    """Return the ID of an event given by name or number."""
    for ident, event in events.items():
        if event.name == text:
            return ident
    try:
        return int(text, 0)
    except ValueError:
        raise ToolError(f'The program has no event named "{text}". '
                        "flextrace info lists the names.") from None
