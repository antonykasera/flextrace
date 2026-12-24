# @file names.py
# @brief Reads event names from an ELF file or a text file
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import collections
import math
import struct
from typing import NamedTuple

from .elf import MAX_VECTORS
from .errors import ToolError

SECTION = ".ftr_names"
ID_QUEUE = 0x3C00
ID_TASK = 0x3D00
ID_EXCEPTION = 0x3E00
EARLIER = 0x10000  # added to an ID per earlier task or queue with the same number
QUEUE_TYPES = {1: "queue", 2: "semaphore", 3: "mutex"}
EXCEPTIONS = {2: "NMI", 3: "HardFault", 4: "MemManage", 5: "BusFault", 6: "UsageFault",
              7: "SecureFault", 11: "SVCall", 12: "DebugMonitor", 14: "PendSV", 15: "SysTick"}


class Event(NamedTuple):
    name: str
    unit: str = ""
    scale: float = 1.0
    type: str = ""  # queue, semaphore or mutex

    def label(self):
        return f"{self.name} [{self.unit}]" if self.unit else self.name


def from_elf(elf):
    """Return {id: Event} from the names in a program and the handlers in its vector table."""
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
    for number, name in handlers(elf).items():
        events.setdefault(ID_EXCEPTION + number, Event(name))
    return events


def handlers(elf):
    """Return {exception number: name} for the handlers used by a single exception."""
    vectors = elf.vectors()
    # Zephyr sends interrupts through _isr_wrapper, which calls the function in this table.
    table = elf.variable("_sw_isr_table")
    for number, (_, address) in enumerate(struct.iter_unpack("<II", table[:len(table) & ~7]), 16):
        if number < len(vectors) and "_isr_wrapper" in elf.functions.get(vectors[number], []):
            vectors[number] = address
    uses = collections.Counter(vectors)
    found = {}
    for number, address in enumerate(vectors[2:], 2):
        functions = elf.functions.get(address, [])
        if len(functions) == 1 and uses[address] == 1:
            found[number] = functions[0]
    return found


def from_entry(ident, entry):
    """Return the event for 16 bytes of ftr_task_names or ftr_queue_names."""
    name = entry.split(b"\0")[0].decode(errors="replace")
    if ident >= ID_TASK:
        return Event(name or f"task {ident - ID_TASK}")
    kind = QUEUE_TYPES.get(entry[-1], "queue")
    return Event(name or f"{kind} {ident - ID_QUEUE}", type=kind)


def lookup(ident, events):
    """Return the event with this ID, or one with a default name."""
    number = ident - ID_EXCEPTION
    if ident in events:
        return events[ident]
    if number in EXCEPTIONS:
        return Event(EXCEPTIONS[number])
    if ID_QUEUE <= ident < ID_TASK:
        return Event(f"queue {ident - ID_QUEUE}", type="queue")
    if ID_TASK <= ident < ID_EXCEPTION:
        return Event(f"task {ident - ID_TASK}" if ident > ID_TASK else "other tasks")
    return Event(f"IRQ {number - 16}" if 16 <= number < MAX_VECTORS else f"event {ident}")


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
    found = [ident for ident, event in events.items() if event.name == text]
    if len(found) > 1:
        raise ToolError(f'"{text}" is the name of events {", ".join(map(str, found))}. '
                        "Pass one of the numbers.")
    if found:
        return found[0]
    try:
        return int(text, 0)
    except ValueError:
        raise ToolError(f'The program has no event named "{text}". '
                        "flextrace info lists the names.") from None
