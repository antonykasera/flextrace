# @file names.py
# @brief Event names from a text file
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

from .errors import ToolError


def read_names(path):
    """Return {id: name} from a file with one ID and name per line."""
    names = {}
    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            fields = line.split("#")[0].split(None, 1)
            if not fields:
                continue
            try:
                ident, name = int(fields[0], 0), fields[1].strip()
            except (ValueError, IndexError):
                raise ToolError(f"{path}:{number} is not an ID and a name. "
                                "Write it as in: 1 adc_isr") from None
            names[ident] = name
    return names
