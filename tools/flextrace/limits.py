# @file limits.py
# @brief Checks a report against a file of limits
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import math
import tomllib

from . import names
from .errors import ToolError

LOWER = {"count", "min_us", "period_min_us", "min"}  # the other limits are upper limits
GLOBAL = ("busy_percent", "lost")
EVENT = ("count", "self_percent", "total_percent", "min_us", "median_us", "p99_us", "max_us",
         "period_min_us", "period_median_us", "period_max_us", "wait_median_us", "wait_p99_us",
         "wait_max_us", "min", "mean", "max", "taken", "failed", "max_items", "hold_median_us",
         "hold_max_us", "waits")


def check(report, path, events):
    """Return the number of limits in a file and the messages for those exceeded."""
    count, failures = 0, []

    def compare(name, key, value, limit):
        nonlocal count
        count += 1
        if value is None:
            failures.append(f"{name}{key} could not be measured. "
                            "The recording has too few events.")
        elif value < limit if key in LOWER else value > limit:
            side = "below" if key in LOWER else "above"
            failures.append(f"{name}{key} is {value:.10g}, {side} the limit of {limit:.10g}.")

    for title, table in read(path).items():
        if not isinstance(table, dict):
            compare("", title, report[title], table)
            continue
        ident = names.find(title, events)
        rows = [e for kind in ("spans", "marks", "values", "tasks", "queues", "mutexes")
                for e in report[kind] if e["id"] == ident]
        for key, limit in table.items():
            row = next((e for e in rows if key in e), None)
            if row:
                compare(f"{title}: ", key, row[key], limit)
            elif rows:
                raise ToolError(f'{path} limits {key} of "{title}", which has no such figure. '
                                "flextrace report --json shows the figures of an event.")
        if not rows:
            count += len(table)
            failures.append(f"{title}: no events were recorded.")
    return count, failures


def read(path):
    """Return the limits in a TOML file, with one table per event."""
    try:
        with open(path, "rb") as f:
            limits = tomllib.load(f)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise ToolError(f"{path} is not a valid TOML file. {e}") from None
    for title, table in limits.items():
        entries, known = (table, EVENT) if isinstance(table, dict) else ({title: table}, GLOBAL)
        for key, limit in entries.items():
            if key not in known:
                raise ToolError(f"{path}: {key} is not a limit. "
                                f"Use {', '.join(known)}.")
            if type(limit) not in (int, float) or not math.isfinite(limit):
                raise ToolError(f"{path}: the value of {key} is not a number.")
    return limits
