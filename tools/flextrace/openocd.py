# @file openocd.py
# @brief Access to the target through OpenOCD's Tcl port
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import socket
import subprocess
import tempfile
import time

from .errors import ToolError

HOST = "127.0.0.1"
END = b"\x1a"  # terminates commands and replies on the Tcl port

PROBES = {
    "stlink": ("interface/stlink-dap.cfg", "dapdirect_swd"),
    "cmsis-dap": ("interface/cmsis-dap.cfg", "swd"),
    "jlink": ("interface/jlink.cfg", "swd"),
}

# a generic target, which needs no config file for the chip
TARGET = ["swd newdap chip cpu -expected-id 0",
          "dap create chip.dap -chain-position chip.cpu",
          "target create chip.cpu cortex_m -dap chip.dap"]

IN_USE = ("Another program uses the debug probe. Close it, or pass the Tcl port of a running "
          "OpenOCD with --server.")
NO_TARGET = "The debug probe found no target. Check the wiring and the power."

# text in OpenOCD's log and the message for it, checked in this order
FAILURES = {
    "LIBUSB_ERROR_ACCESS": "The current user has no access to the debug probe. Install the udev "
                           "rules that come with OpenOCD.",
    "LIBUSB_ERROR_BUSY": IN_USE,
    "Resource busy": IN_USE,
    "Target voltage": NO_TARGET,          # ST-Link
    "CMSIS-DAP: Interface": NO_TARGET,
    "VTarget": NO_TARGET,                 # J-Link
}


class OpenOcd:
    """A connection to OpenOCD. close() also stops the server if process is given."""

    def __init__(self, host, port, process=None):
        self.process = process
        self.host = host
        self.sock = socket.create_connection((host, port), 5)
        self.sock.settimeout(20)

    def run(self, command):
        reply = self._send(f'format "%d %s" [catch {{{command}}} m] $m')
        status, _, text = reply.partition(" ")
        if status != "0":
            raise ToolError(f"OpenOCD could not run `{command}`. {text}".rstrip())
        return text

    def _send(self, command):
        try:
            self.sock.sendall(command.encode() + END)
            reply = b""
            while not reply.endswith(END):
                part = self.sock.recv(65536)
                if not part:
                    raise OSError
                reply += part
        except OSError:
            raise ToolError("The connection to OpenOCD was lost. "
                            "Check the probe's USB cable.") from None
        return reply[:-1].decode(errors="replace")

    def check_version(self):
        # read_memory was added in 0.12
        if not self.run("info commands read_memory"):
            version = self.run("version").split()[3]
            raise ToolError(f"OpenOCD 0.12 or later is required, and this is version {version}. "
                            "Update OpenOCD, or pass the path of a newer one with --openocd.")

    def words(self, address, count):
        try:
            return [int(w, 0) for w in self.run(f"read_memory {address:#x} 32 {count}").split()]
        except ToolError:
            raise ToolError(f"The target's memory at {address:#010x} could not be read. Check the "
                            "wiring and the power, or lower the SWD clock with --speed.") from None

    def close(self):
        if self.process is not None:
            try:
                self.sock.sendall(b"shutdown" + END)
                self.process.wait(3)
            except (OSError, subprocess.TimeoutExpired):
                stop(self.process)
        self.sock.close()


def stop(process):
    process.terminate()
    try:
        process.wait(3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def free_port():
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def join(address):
    """Connect to a running server at HOST:PORT."""
    host, _, port = address.rpartition(":")
    try:
        return OpenOcd(host or HOST, int(port))
    except (ValueError, OSError, OverflowError):
        raise ToolError(f"No OpenOCD server answered at {address}. Pass the host and the port "
                        "that its tcl_port command sets, 6666 by default.") from None


def start(program="openocd", probe=None, speed=4000, configs=()):
    """Start OpenOCD. Without a probe name, try the known probes in turn."""
    if configs:
        return launch(program, [a for c in configs for a in ("-f", c)])
    for name in [probe] if probe else PROBES:
        interface, transport = PROBES[name]
        commands = [f"transport select {transport}", f"adapter speed {speed}", *TARGET]
        try:
            return launch(program, ["-f", interface, *(a for c in commands for a in ("-c", c))])
        except StartError as e:
            for text, message in FAILURES.items():
                if text in e.log:
                    raise ToolError(message) from None
            if "Error:" not in e.log:  # an ST-Link that is in use logs no error
                raise ToolError(IN_USE) from None
    raise ToolError("No debug probe was found. Connect an ST-Link, a CMSIS-DAP probe or a J-Link.")


class StartError(ToolError):
    def __init__(self, log):
        errors = [line for line in log.splitlines() if line.startswith("Error")]
        super().__init__("OpenOCD did not start. " + (errors[0] if errors else log.strip()))
        self.log = log


def launch(program, args):
    port = free_port()
    command = [program, *args, "-c", "gdb_port disabled", "-c", "telnet_port disabled",
               "-c", f"tcl_port {port}"]
    with tempfile.TemporaryFile() as log:
        try:
            # Ctrl-C would also stop OpenOCD in the same session, or process group on Windows
            process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except FileNotFoundError:
            raise ToolError(f"{program} was not found. Install OpenOCD 0.12 or later, or pass its "
                            "path with --openocd.") from None
        deadline = time.monotonic() + 15
        while process.poll() is None and time.monotonic() < deadline:
            try:
                server = OpenOcd(HOST, port, process)
            except OSError:
                time.sleep(0.05)
                continue
            try:
                server.run("targets")
                return server
            except ToolError:
                server.close()
        if process.poll() is None:
            stop(process)
        log.seek(0)
        raise StartError(log.read().decode(errors="replace"))
