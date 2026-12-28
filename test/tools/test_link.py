# @file test_link.py
# @brief Tests for recordings from a serial port and over TCP
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import binascii
import os
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "..", "tools")
sys.path.insert(0, TOOLS)
import ctrl_c  # noqa: E402
from flextrace import capture  # noqa: E402
from flextrace.capture import ID_CONTROL, MARK, VALUE  # noqa: E402
from flextrace.link import END, INFO, RECOVERED, SECOND_HALF, START, Packets  # noqa: E402

PACKETS = os.environ.get("FTR_PACKETS")
PROGRAM = os.environ.get("FTR_STREAM", PACKETS)
CLOSED = "flextrace: The connection was closed, which ended the recording.\n"


def frame(flags, sent, data=b""):
    raw = struct.pack("<BH", flags, sent) + data
    raw += binascii.crc_hqx(raw, 0xFFFF).to_bytes(2, "little")
    return b"".join(bytes([len(part) + 1]) + part for part in raw.split(b"\0")) + b"\0"


def info(sent=0, flags=0, ident=0, entry=b"", version=4, waiting=0):
    return frame(INFO | flags, sent, struct.pack("<BIH16sI", version, 1_000_000, ident, entry,
                                                 waiting))


def events(sent, *records, flags=0):
    return frame(flags, sent, b"".join(
        struct.pack("<II", t, kind << 30 | ident << 16 | value)
        for t, kind, ident, value in records))


def marks(sent, *times, flags=0):
    return events(sent, *((t, MARK, 1, 0) for t in times), flags=flags)


class Link(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = os.path.join(tmp.name, "t.ftr")

    def start(self, *args):
        return subprocess.Popen(
            [sys.executable, "-B", os.path.join(TOOLS, "flextrace"), "record", PROGRAM, "-o",
             self.output, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            creationflags=ctrl_c.FLAGS)

    def finish(self, process):
        out, err = process.communicate(timeout=20)
        self.assertNotIn("Traceback", err)
        return process.returncode, out, err

    def tcp(self, *args, data=(), stop=False):
        with socket.create_server(("127.0.0.1", 0)) as server:
            process = self.start("--tcp", f"127.0.0.1:{server.getsockname()[1]}", *args)
            client, _ = server.accept()
            with client:
                for part in data:
                    client.sendall(part)
                    time.sleep(0.05)
                if stop:
                    self.assertIn("Press Ctrl-C to stop.", process.stdout.readline())
                    time.sleep(0.2)
                    ctrl_c.send(process)
                if stop or args:
                    return self.finish(process)
            return self.finish(process)

    def records(self):
        return [r[2:] for r in capture.read(self.output).records()]

    def test_events_and_names(self):
        task = struct.pack("16s", b"control")
        queue = struct.pack("15sB", b"", 3)
        data = info(ident=0x3D01, entry=task) + marks(0, 5, 6) + info(2, 0, 0x3C02, queue)
        code, out, err = self.tcp(data=[data[:20], data[20:], marks(2, 9)])
        self.assertEqual((code, err), (0, CLOSED))
        self.assertIn("timestamps at 1 MHz. Press Ctrl-C to stop.\n", out)
        self.assertIn("3 events in", out)
        cap = capture.read(self.output)
        self.assertEqual([(ns is not None, t) for ns, t, *_ in cap.records()],
                         [(True, 0), (True, 1), (True, 4)])
        self.assertEqual((cap.events[0x3D01].name, cap.events[0x3C02].name,
                          cap.events[0x3C02].type), ("control", "mutex 2", "mutex"))
        self.assertEqual(cap.events[0x3D01].type, "")

    def test_events_from_before_the_recording(self):
        loss = events(3, (9, MARK, ID_CONTROL, 5), (9, MARK, 1, 0))
        for data, live in ((info(3, waiting=9) + marks(3, 9, 10), [False] * 3 + [True] * 2),
                           (loss + info(5, waiting=9) + marks(5, 10), [True] * 2)):
            code, out, err = self.tcp("-t", "0.4", data=[
                info(waiting=3) + marks(0, 4, 5, 6) + data])
            self.assertEqual((code, err), (0, ""))
            self.assertIn(f" {len(live)} events in", out)
            self.assertEqual([ns is not None for ns, *_ in capture.read(self.output).records()],
                             live)

    def test_joins_a_running_stream(self):
        half = events(65534, (7, VALUE, 5, 1), (8, MARK, 1, 0), flags=SECOND_HALF)
        code, _, err = self.tcp(data=[marks(65533, 1)[4:], half, info(0), marks(0, 9)])
        self.assertEqual((code, err), (0, CLOSED))
        self.assertEqual(self.records(), [(MARK, 1, 0), (MARK, 1, 0)])
        self.assertNotIn(0, capture.read(self.output).events)

    def test_damaged_packets(self):
        damaged = bytearray(marks(1, 2, 3))
        damaged[8] ^= 4
        half = events(3, (4, VALUE, 5, 1), (5, MARK, 1, 0), flags=SECOND_HALF)
        code, _, err = self.tcp(data=[info(), marks(0, 1), damaged, half])
        self.assertEqual(code, 0)
        self.assertIn("2 events were lost because the buffer was full or packets were damaged", err)
        self.assertEqual(self.records(), [(MARK, 1, 0), (MARK, ID_CONTROL, 2), (MARK, 1, 0)])

    def test_loss_before_an_info_packet(self):
        self.tcp(data=[info(65535), marks(65535, 1), info(3), marks(3, 9), marks(4, 9)])
        self.assertEqual(self.records(), [(MARK, 1, 0), (MARK, ID_CONTROL, 3), (MARK, 1, 0),
                                          (MARK, 1, 0)])

    def test_reset_and_closed_connection(self):
        code, _, err = self.tcp(data=[info(0, START), marks(0, 5), info(0, START), marks(0, 1)])
        self.assertEqual((code, err), (
            0, "flextrace: The target was reset, which ended the recording.\n"))
        self.assertEqual(self.records(), [(MARK, 1, 0)])
        code, _, err = self.tcp(data=[info(), marks(0, 5)])
        self.assertEqual((code, err), (0, CLOSED))
        self.assertEqual(self.records(), [(MARK, 1, 0)])

    def test_recovered_events(self):
        for last in frame(RECOVERED | END, 2), info(2) + marks(2, 1):
            code, out, err = self.tcp("-t", "60", data=[
                info(0, RECOVERED | START) + marks(0, 5, 6, flags=RECOVERED) + last])
            self.assertEqual((code, err), (0, ""))
            self.assertIn("The events are from before the last reset.\n", out)
            self.assertEqual([ns for ns, *_ in capture.read(self.output).records()], [None, None])

    def test_interrupt_and_until(self):
        code, _, err = self.tcp(data=[info() + marks(0, 5)], stop=True)
        self.assertEqual((code, err, len(self.records())), (0, "", 1))
        code, _, err = self.tcp("--until", "1", data=[info() + marks(0, 5, 6)])
        self.assertEqual((code, err, len(self.records())), (0, "", 1))

    @unittest.skipIf(sys.platform == "win32", "needs a pseudo terminal")
    def test_serial_port(self):
        import pty
        import termios
        host, device = pty.openpty()
        process = self.start("--serial", os.ttyname(device), "--baud", "230400", "-t", "0.6")
        deadline = time.monotonic() + 20
        while termios.tcgetattr(device)[4] != termios.B230400:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)
        os.write(host, info() + marks(0, 0x11, 0x0A0D, 0x1303))
        code, _, err = self.finish(process)
        os.close(host)
        os.close(device)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([t for _, t, *_ in capture.read(self.output).records()],
                         [0, 0x0A0D - 0x11, 0x1303 - 0x11])

    def test_messages(self):
        def error(*args, data=None):
            code, _, err = self.finish(self.start(*args)) if data is None else self.tcp(
                *args, data=data)
            self.assertEqual(code, 1, err)
            return err
        self.assertIn("No packets arrived", error("-t", "0.2", data=[b""]))
        self.assertIn("no valid packets", error("-t", "0.2", data=[b"text\0\0\x03\xff\xff\0"]))
        self.assertIn("trace format 9", error("-t", "0.4", data=[info(version=9)]))
        self.assertIn("No server answered", error("--tcp", "localhost:1"))
        self.assertIn("--reset needs a debug probe", error("--tcp", "localhost:1", "--reset"))
        if sys.platform == "win32":
            self.assertIn("Serial ports are not supported", error("--serial", "COM1"))
            return
        self.assertIn("is not a serial port", error("--serial", os.devnull))
        self.assertIn("/none: No such file", error("--serial", "/none"))
        self.assertIn("baud rate 7 is not", error("--serial", os.devnull, "--baud", "7"))

    @unittest.skipUnless(PACKETS, "needs the program from make packet-check")
    def test_packets_of_the_firmware(self):
        data = subprocess.check_output([PACKETS, "stream"])
        code, _, err = self.tcp(data=[data])
        self.assertEqual(code, 0, err)
        got = self.records()
        self.assertEqual([v for kind, ident, v in got if ident == 1], list(range(2000)))
        self.assertEqual([v for kind, ident, v in got if ident == 2],
                         [i * 70000 for i in range(2000)])
        self.assertEqual(capture.read(self.output).events[0x3D01].name, "control")


class ClockChanges(unittest.TestCase):
    MARK = struct.pack("<II", 0, MARK << 30 | 1 << 16)
    START = info(0), frame(0, 0, MARK), frame(0, 3, MARK * 2)  # two records are lost

    def received(self, *frames):
        class Port:
            def recv(self, _):
                return b"".join(frames)
        cap = capture.Capture(Packets(Port()).read(), 1_000_000)
        return ["lost" if (kind, ident) == (MARK, ID_CONTROL) else value if kind == VALUE else "mark"
                for *_, kind, ident, value in cap.records()]

    @staticmethod
    def settings(sent, clock, waiting):
        return frame(INFO, sent, struct.pack("<BIH16sI", 6, clock, 0, b"", waiting))

    def test_lost_change(self):
        start = [1_000_000, "mark", "lost", "mark", "mark"]
        for waiting, end in (0, [5, "mark", "mark"]), (1, ["mark", 5, "mark"]):
            self.assertEqual(self.received(*self.START, self.settings(5, 5, waiting),
                                           frame(0, 5, self.MARK * 2)), start + end)

    def test_lost_change_after_the_packet(self):
        self.assertEqual(self.received(*self.START, self.settings(5, 5, 2),
                                       frame(0, 5, self.MARK * 2)),
                         ["mark", "lost"] + ["mark"] * 4)

    def test_lost_change_and_half_a_value(self):
        self.assertEqual(self.received(*self.START, self.settings(5, 5, 2),
                                       frame(SECOND_HALF, 6, self.MARK * 3)),
                         [1_000_000, "mark", "lost", "mark", "mark", "lost", 5, "mark", "mark"])

    def test_change_that_arrived(self):
        change = capture.clock_records(0, 5)
        for frames in ([frame(0, 1, change)],
                       [frame(0, 1, change[:8]), frame(SECOND_HALF, 2, change[8:])]):
            self.assertEqual(self.received(info(0), frame(0, 0, self.MARK), *frames,
                                           frame(0, 4, self.MARK), self.settings(5, 5, 0),
                                           frame(0, 5, self.MARK)),
                             [1_000_000, "mark", 5, "lost", "mark", "mark"])

    def test_count_that_wrapped(self):
        self.assertEqual(self.received(*self.START, self.settings(5, 5, 0),
                                       frame(0, 5, self.MARK * 2),
                                       frame(0, 7, capture.clock_records(0, 7)),
                                       frame(0, 4, self.MARK * 3)),
                         [1_000_000, "mark", "lost", "mark", "mark", 5, "mark", "mark", 7,
                          "lost", "mark", "mark", "mark"])


if __name__ == "__main__":
    unittest.main()
