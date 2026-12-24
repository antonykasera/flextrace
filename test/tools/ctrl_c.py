# @file ctrl_c.py
# @brief Sends Ctrl-C to a process that a test started
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import signal
import subprocess
import sys

# the process gets its own console, because Ctrl-C reaches all processes in a console
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def send(process):
    if sys.platform == "win32":
        subprocess.run([sys.executable, "-B", __file__, str(process.pid)], check=True)
    else:
        process.send_signal(signal.SIGINT)


if sys.platform == "win32":
    import ctypes
    kernel32 = ctypes.windll.kernel32
    # enable Ctrl-C in this process and the processes it starts
    kernel32.SetConsoleCtrlHandler(None, False)
    if __name__ == "__main__":
        kernel32.FreeConsole()
        attached = kernel32.AttachConsole(int(sys.argv[1]))
        kernel32.SetConsoleCtrlHandler(None, True)
        sys.exit(not (attached and kernel32.GenerateConsoleCtrlEvent(0, 0)))
