#!/usr/bin/env python3
# @file fake_openocd.py
# @brief A fake OpenOCD for test_record.py
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import json
import os
import re
import socket
import struct
import sys
import time

FAKE = json.loads(os.environ["FTR_FAKE"])
sys.path.insert(0, FAKE["tools"])
from flextrace.elf import Elf  # noqa: E402

memory = {int(address): word for address, word in FAKE.get("memory", {}).items()}
after_reset, after_stream, after_stop = ({int(address): word for address, word in FAKE.get(key, {}).items()}
                             for key in ("after_reset", "after_stream", "after_stop"))
start, code = Elf(FAKE["elf"]).code()
for i, word in enumerate(struct.unpack_from(f"<{len(code) // 4}I", code)):
    memory[start + 4 * i] = word ^ FAKE.get("flip", 0)
rtt = None


def run(command):
    global rtt
    print(command, flush=True)
    if "commands" in FAKE:
        with open(FAKE["commands"], "a", encoding="utf-8") as f:
            f.write(command + "\n")
    words = command.split()
    if words[:2] == ["info", "commands"]:
        return "" if "version" in FAKE else words[2]
    if words[0] == "version":
        return f"Open On-Chip Debugger {FAKE['version']} (2022-01-01)"
    if words[0] == "read_memory":
        address = int(words[1], 0)
        return " ".join(hex(memory.get(address + 4 * i, 0)) for i in range(int(words[3])))
    if words[0] == "write_memory":
        memory[int(words[1], 0)] = int(words[3], 0)
        if words[3] == "0":
            memory.update(after_stop)
    if words[0] == "resume":
        memory.update(after_reset)
    if words[:3] == ["rtt", "server", "start"]:
        rtt = socket.create_server(("127.0.0.1", int(words[3])))
    return ""


def send_events():
    client, _ = rtt.accept()
    for data in FAKE.get("stream", []):
        client.sendall(bytes.fromhex(data))
        time.sleep(0.05)
    if FAKE.get("drop"):
        client.close()
    return client


print(FAKE.get("log", ""), file=sys.stderr)
if FAKE.get("log") is not None:
    sys.exit(1)
port = int(re.search(r"tcl_port (\d+)", " ".join(sys.argv)).group(1))
sock, _ = socket.create_server(("127.0.0.1", port)).accept()
pending = b""
while part := sock.recv(4096):
    pending += part
    while b"\x1a" in pending:
        text, pending = pending.split(b"\x1a", 1)
        if text == b"shutdown":
            sys.exit()
        command = re.fullmatch(r'format "%d %s" \[catch \{(.*)\} m\] \$m', text.decode()).group(1)
        sock.sendall(f"0 {run(command)}".encode() + b"\x1a")
        if command.startswith("rtt server start"):
            events = send_events()
            memory.update(after_stream)
            if FAKE.get("stop"):
                sys.exit()
