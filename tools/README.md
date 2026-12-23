# flextrace

The `flextrace` command records events from a Cortex-M microcontroller while it
runs, and shows them on a timeline in [Perfetto](https://ui.perfetto.dev). The
firmware is built with the
[flextrace library](https://github.com/antonykasera/flextrace), which writes the
events to a buffer in RAM.

```sh
pipx install flextrace
flextrace record firmware.elf -t 2 --open
```

| Command | Effect |
| --- | --- |
| `flextrace record` | Records events through OpenOCD to a capture file |
| `flextrace convert` | Converts a capture to Chrome trace JSON for Perfetto |
| `flextrace report` | Prints the CPU load, the times of the spans and the ranges of the values |
| `flextrace info` | Lists the event names in a program, or the events in a capture |

The command needs Python 3.11 or later. Recording needs
[OpenOCD](https://openocd.org) 0.12 or later and a debug probe. It has been
tested with an ST-Link V2.

The [repository](https://github.com/antonykasera/flextrace#readme) describes the
options and the library, and has an example for the STM32F103 Blue Pill.
