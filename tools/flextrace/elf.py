# @file elf.py
# @brief Sections and symbols of an ELF file
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import struct

from .errors import ToolError

SHT_SYMTAB, SHT_NOBITS = 2, 8
SHF_ALLOC, SHF_EXECINSTR = 2, 4
SHN_LORESERVE = 0xFF00


class Elf:
    """The parts of a little-endian ELF file that the tool needs."""

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            self.data = f.read()
        if self.data[:4] != b"\x7fELF":
            raise ToolError(f"{path} is not an ELF file. "
                            "Pass the .elf or .axf file that the linker writes.")
        if self.data[5:6] != b"\x01":
            raise ToolError(f"{path} is not little-endian. flextrace reads little-endian files.")
        self.wide = self.data[4:5] == b"\x02"
        try:
            self.sections = self._sections()
            self.symbols = self._symbols()
        except (struct.error, IndexError, UnicodeDecodeError):
            raise ToolError(f"{path} is damaged. Build it again.") from None

    def _sections(self):
        if self.wide:
            offset, = struct.unpack_from("<Q", self.data, 40)
            size, count, names = struct.unpack_from("<HHH", self.data, 58)
            layout = "<IIQQQQII"
        else:
            offset, = struct.unpack_from("<I", self.data, 32)
            size, count, names = struct.unpack_from("<HHH", self.data, 46)
            layout = "<IIIIIIII"
        rows = [struct.unpack_from(layout, self.data, offset + i * size) for i in range(count)]
        keys = ("name", "type", "flags", "addr", "offset", "size", "link")
        sections = [dict(zip(keys, row)) for row in rows]
        for s in sections:
            s["name"] = self._string(sections[names]["offset"] + s["name"])
        return sections

    def _symbols(self):
        symbols = {}
        for s in self.sections:
            if s["type"] != SHT_SYMTAB:
                continue
            strings = self.sections[s["link"]]["offset"]
            step = 24 if self.wide else 16
            for at in range(s["offset"], s["offset"] + s["size"], step):
                if self.wide:
                    name, info, _, index, value, size = struct.unpack_from("<IBBHQQ", self.data, at)
                else:
                    name, value, size, info, _, index = struct.unpack_from("<IIIBBH", self.data, at)
                if name and info >> 4 and 0 < index < SHN_LORESERVE:  # defined, and not local
                    symbols[self._string(strings + name)] = value, size
        return symbols

    def _string(self, at):
        end = self.data.index(b"\0", at) if at < len(self.data) else -1
        if end < 0:
            raise IndexError
        return self.data[at:end].decode()

    def section(self, name):
        """Return the bytes of a section, or b"" without one."""
        for s in self.sections:
            if s["name"] == name and s["type"] != SHT_NOBITS:
                return self.data[s["offset"]: s["offset"] + s["size"]]
        return b""

    def code(self):
        """Return the address and the bytes of the largest section with code."""
        found = [(s["size"], s["addr"], s["offset"]) for s in self.sections
                 if s["flags"] & SHF_ALLOC and s["flags"] & SHF_EXECINSTR
                 and s["type"] != SHT_NOBITS]
        size, address, offset = max(found, default=(0, 0, 0))
        return address, self.data[offset: offset + size]
