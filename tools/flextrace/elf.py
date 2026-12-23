# @file elf.py
# @brief Reads the sections and symbols of an ELF file
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import collections
import struct

from .errors import ToolError

SHT_SYMTAB, SHT_NOBITS = 2, 8
SHF_ALLOC, SHF_EXECINSTR = 2, 4
SHN_LORESERVE = 0xFF00
STT_OBJECT, STT_FUNC = 1, 2
MAX_VECTORS = 496  # the limit of Armv8-M Mainline


class Elf:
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
            self.functions = collections.defaultdict(list)  # {address: [name]}
            self.sizes = {}  # {address: size} of the variables
            self.symbols = self._symbols()
        except (struct.error, IndexError, UnicodeDecodeError):
            raise ToolError(f"{path} is damaged. Build it again.") from None

    def _sections(self):
        if self.wide:
            self.entry, offset = struct.unpack_from("<Q8xQ", self.data, 24)
            size, count, names = struct.unpack_from("<HHH", self.data, 58)
            layout = "<IIQQQQII"
        else:
            self.entry, offset = struct.unpack_from("<I4xI", self.data, 24)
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
                if not name or not 0 < index < SHN_LORESERVE:
                    continue
                text = self._string(strings + name)
                if info & 15 == STT_FUNC:
                    self.functions[value].append(text)
                elif info & 15 == STT_OBJECT and size:
                    self.sizes[value] = size
                if info >> 4:  # global or weak
                    symbols[text] = value, size
        return symbols

    def _string(self, at):
        end = self.data.index(b"\0", at) if at < len(self.data) else -1
        if end < 0:
            raise IndexError
        return self.data[at:end].decode()

    def section(self, name):
        """Return the contents of a section, or b"" if it is missing."""
        for s in self.sections:
            if s["name"] == name and s["type"] != SHT_NOBITS:
                return self.data[s["offset"]: s["offset"] + s["size"]]
        return b""

    def variable(self, name):
        """Return the initial contents of a global variable, or b"" if it is missing."""
        address, size = self.symbols.get(name, (0, 0))
        for s in self.sections:
            at = address - s["addr"]
            if s["flags"] & SHF_ALLOC and s["type"] != SHT_NOBITS and 0 <= at < s["size"]:
                return self.data[s["offset"] + at: s["offset"] + min(at + size, s["size"])]
        return b""

    def code(self):
        """Return the address and contents of the largest code section."""
        found = [(s["size"], s["addr"], s["offset"]) for s in self.sections
                 if s["flags"] & SHF_ALLOC and s["flags"] & SHF_EXECINSTR
                 and s["type"] != SHT_NOBITS]
        size, address, offset = max(found, default=(0, 0, 0))
        return address, self.data[offset: offset + size]

    def vectors(self):
        """Return the words of the vector table, or [] if it is not found."""
        for s in self.sections:
            if not s["flags"] & SHF_ALLOC or s["type"] == SHT_NOBITS:
                continue
            data = self.data[s["offset"]: s["offset"] + s["size"] & ~3]
            # VTOR needs a table aligned to 128 bytes. The second word is the reset handler,
            # which is also the entry point of the program.
            for at in range(-s["addr"] % 128, len(data) - 63, 128):
                if struct.unpack_from("<I", data, at + 4)[0] == self.entry | 1:
                    size = min(len(data) - at, self.sizes.get(s["addr"] + at, len(data)))
                    count = min(MAX_VECTORS, size // 4)
                    return list(struct.unpack_from(f"<{count}I", data, at))
        return []
