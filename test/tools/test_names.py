# @file test_names.py
# @brief Tests for the names of interrupt handlers
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import contextlib
import io
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from flextrace import capture, cli, names  # noqa: E402
from flextrace.capture import BEGIN, END  # noqa: E402
from flextrace.elf import Elf  # noqa: E402
from flextrace.names import ID_EXCEPTION, Event  # noqa: E402

FLASH = 0x08000000
STACK = 0x20005000
RESET, DEFAULT, SYSTICK, ADC, DMA = range(FLASH + 0x801, FLASH + 0x851, 0x10)
FUNCTIONS = {"Reset_Handler": RESET, "Default_Handler": DEFAULT, "SysTick_Handler": SYSTICK,
             "ADC_IRQHandler": ADC, "DMA_IRQHandler": DMA}
TABLE = [STACK, RESET, DEFAULT, DEFAULT, *[0] * 7, DEFAULT, 0, 0, DEFAULT, SYSTICK,
         ADC, DEFAULT, DMA, DMA]


def program(words, symbols, address=FLASH, entry=RESET):
    """Return a 32-bit ELF file with one code section."""
    code = struct.pack(f"<{len(words)}I", *words)
    strings, table = b"\0", bytes(16)
    for name, value, size, info in symbols:
        table += struct.pack("<IIIBBH", len(strings), value, size, info, 0, 1)
        strings += name.encode() + b"\0"
    parts = [(1, 6, address, code, 0), (2, 0, 0, table, 3), (3, 0, 0, strings, 0)]
    headers, body = bytes(40), b""
    for kind, flags, addr, data, link in parts:
        headers += struct.pack("<10I", 0, kind, flags, addr, 52 + len(body), len(data), link,
                               0, 0, 0)
        body += data
    return (b"\x7fELF\x01\x01\x01" + bytes(9)
            + struct.pack("<HHIIIIIHHHHHH", 2, 40, 1, entry, 0, 52 + len(body), 0, 52, 0, 0, 40,
                          len(parts) + 1, 3) + body + headers)


def functions(info=0x12, **extra):
    return [(name, value, 0, info) for name, value in {**FUNCTIONS, **extra}.items()]


class Handlers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "t.elf")

    def elf(self, *args, **kwargs):
        with open(self.path, "wb") as f:
            f.write(program(*args, **kwargs))
        return Elf(self.path)

    def handlers(self, *args, **kwargs):
        return names.handlers(self.elf(*args, **kwargs))

    def test_handlers_of_one_exception(self):
        want = {15: "SysTick_Handler", 16: "ADC_IRQHandler"}
        for info in (0x02, 0x12, 0x22):  # local, global and weak functions
            self.assertEqual(self.handlers(TABLE, functions(info)), want)
        self.assertEqual(self.handlers(TABLE, functions(), entry=RESET - 1), want)

    def test_handler_with_two_names(self):
        self.assertEqual(self.handlers(TABLE, functions(Other=ADC)), {15: "SysTick_Handler"})

    def test_table_inside_a_section(self):
        for before, address in ((32, FLASH), (64, FLASH), (16, FLASH + 0x40)):
            got = self.handlers([0] * before + TABLE, functions(), address)
            self.assertEqual(got, {15: "SysTick_Handler", 16: "ADC_IRQHandler"})
        self.assertEqual(self.handlers([0] * 8 + TABLE, functions()), {})

    def test_table_followed_by_code(self):
        code = [SYSTICK, DMA]
        table = [("vectors", FLASH, 4 * len(TABLE), 0x01)]
        self.assertEqual(self.handlers(TABLE + code, functions()), {16: "ADC_IRQHandler"})
        self.assertEqual(self.handlers(TABLE + code, functions() + table),
                         {15: "SysTick_Handler", 16: "ADC_IRQHandler"})

    def test_zephyr_table(self):
        wrapper, uart, direct = FLASH + 0x901, FLASH + 0x911, FLASH + 0x921
        table = TABLE[:16] + [wrapper, wrapper, direct, wrapper, wrapper]
        software = [0, uart, 0, DEFAULT, 0, ADC, 1, DMA, 2, DMA, 0, SYSTICK]
        extra = functions(_isr_wrapper=wrapper, uart_isr=uart, direct_isr=direct)
        at = FLASH + 4 * len(table)
        size = [("vectors", FLASH, 4 * len(table), 0x01)]
        want = {15: "SysTick_Handler", 16: "uart_isr", 18: "direct_isr"}
        got = self.handlers(table + software, extra + size
                            + [("_sw_isr_table", at, 4 * len(software), 0x11)])
        self.assertEqual(got, want)
        got = self.handlers(table + software, extra + size + [("_sw_isr_table", at, 12, 0x11)])
        self.assertEqual(got, want)
        got = self.handlers(table, extra + size + [("_sw_isr_table", 0x20000000, 48, 0x11)])
        self.assertEqual(got, {15: "SysTick_Handler", 18: "direct_isr"})

    def test_program_without_a_table(self):
        self.assertEqual(self.handlers(TABLE, functions(), entry=ADC), {})
        self.assertEqual(self.handlers([], []), {})

    def test_largest_table(self):
        table = TABLE + [0] * (495 - len(TABLE)) + [FLASH + 0x901, FLASH + 0x911]
        got = self.handlers(table, functions(Last=FLASH + 0x901, After=FLASH + 0x911))
        self.assertEqual(got[495], "Last")
        self.assertNotIn(496, got)

    def test_default_names(self):
        for number, name in ((2, "NMI"), (15, "SysTick"), (16, "IRQ 0"), (495, "IRQ 479"),
                             (0, "event 15872"), (8, "event 15880"), (496, "event 16368")):
            self.assertEqual(names.lookup(ID_EXCEPTION + number, {}), Event(name))
        self.assertEqual(names.lookup(ID_EXCEPTION + 15, {ID_EXCEPTION + 15: Event("a")}),
                         Event("a"))
        self.assertEqual(names.lookup(7, {}), Event("event 7"))

    def info(self, path):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["info", path])
        return out.getvalue()

    def test_info(self):
        events = names.from_elf(self.elf(TABLE, functions()))
        self.assertNotIn("Handler", self.info(self.path))
        path = self.path + ".ftr"
        writer = capture.Writer(path, 1e6, events, {})
        writer.chunk(1, b"".join(struct.pack("<II", t, kind << 30 | ID_EXCEPTION + n << 16)
                                 for t, (kind, n) in enumerate(((BEGIN, 15), (END, 15),
                                                                (BEGIN, 18), (END, 18)))))
        writer.close()
        self.assertTrue(self.info(path).endswith(
            "Name\n15887          2  SysTick_Handler\n15890          2  IRQ 2\n"))
        self.assertEqual(names.find("SysTick_Handler", capture.read(path).events),
                         ID_EXCEPTION + 15)


if __name__ == "__main__":
    unittest.main()
