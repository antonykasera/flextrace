# flextrace

[![CI](https://github.com/antonykasera/flextrace/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/antonykasera/flextrace/actions/workflows/ci.yml?query=branch%3Amain)
[![Release](https://img.shields.io/github/v/release/antonykasera/flextrace)](https://github.com/antonykasera/flextrace/releases/latest)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

Event tracing for Cortex-M microcontrollers. The firmware records timestamped
events in a RAM buffer, and a debug probe reads them over SEGGER RTT while the
core runs. Without a probe, the application can send them over USB, a UART or a
network. The `flextrace` command shows them on a timeline in
[Perfetto](https://ui.perfetto.dev). Written in C11 with no allocation.

## Quick start

The example in `examples/bluepill` runs on an STM32F103C8 Blue Pill without a
HAL. It needs arm-none-eabi-gcc, OpenOCD 0.12, Python 3.11 and an ST-Link.

```sh
cd examples/bluepill
make flash
make trace
```

`make trace` records two seconds and opens them in Perfetto. The trace shows a
10 ms frame with two spans of work inside it, a counter, and the 1 ms SysTick
interrupt.

## Usage

```c
#include "ftr.h"
#include "stm32f1xx.h"

enum { TRACE_LOOP = 1, TRACE_LEVEL };
FTR_NAME(TRACE_LOOP, "loop");
FTR_COUNTER(TRACE_LEVEL, "level", "%", 1);

static uint32_t trace_buf[512];
static volatile uint32_t ticks;

void SysTick_Handler(void) {
  ftr_isr_enter();
  ticks++;
  ftr_isr_exit();
}

int main(void) {
  SysTick_Config(SystemCoreClock / 1000); /* 1 ms */
  ftr_init(trace_buf, sizeof trace_buf, SystemCoreClock);
  for (uint32_t t = 0;; t++) {
    while (ticks == t) {
    }
    ftr_begin(TRACE_LOOP);
    ftr_value(TRACE_LEVEL, (int16_t)(t % 100));
    ftr_end(TRACE_LOOP);
  }
}
```

With the firmware running, install the command, record two seconds of events and
open them in Perfetto:

```sh
pipx install flextrace
flextrace record firmware.elf -t 2 --open
```

Events with the same ID share a track. Interrupts are in a separate group of
tracks. The recording is saved in `trace.ftr`.

## Recording

`flextrace record` starts [OpenOCD](https://openocd.org), finds the control block
from the ELF file and reads the events while the program runs. It needs no
configuration file for the target. The probe can be an ST-Link, a CMSIS-DAP
probe or a J-Link. It has been tested with an ST-Link V2.

| Option | Effect |
| --- | --- |
| `-t S` | Stops after `S` seconds. Without it, Ctrl-C stops the recording. |
| `--until EVENT` | Stops at the first event with this name or ID |
| `--reset` | Resets the target and records from the start of the program |
| `--speed KHZ` | Sets the SWD clock, 4000 by default |
| `--openocd-config FILE` | Uses an OpenOCD file for the probe and the target |
| `--server HOST:PORT` | Uses an OpenOCD that is already running, through its Tcl port |

A recording starts with the events already in the buffer. If the buffer was full
and later events were lost, `flextrace record` removes the events from before the
gap. With `--reset`, it keeps them because they show the start of the program.

`--open` serves the trace on port 9001 of the local host, and Perfetto loads it
in the browser. The trace is not uploaded. `flextrace convert` writes a
recording as a JSON file for Perfetto:

```sh
flextrace convert trace.ftr -o trace.json
```

### Latest events

If `FTR_KEEP_LATEST` is defined for the whole build, new events replace the
oldest ones when the buffer is full. The application stops the trace when a
fault occurs, and the buffer then holds the events that led to it:

```c
void HardFault_Handler(void) {
  ftr_stop();
  for (;;) {
  }
}
```

`flextrace record` waits for `ftr_stop` and saves the events in the buffer. It
can also be started after the fault. With `-t` or Ctrl-C, it saves the events of
a trace that is still running, and the trace continues with an empty buffer. The
`--until` option is not supported.

### Events from before a reset

`ftr_recover` keeps the events of a program that was reset by a watchdog or a
fault handler. The buffer must be in RAM that the startup code does not clear:

```c
static uint32_t trace_buf[1024] __attribute__((section(".noinit")));

void trace_start(void) {
  if (!ftr_recover(trace_buf, sizeof trace_buf, SystemCoreClock)) {
    ftr_init(trace_buf, sizeof trace_buf, SystemCoreClock);
  }
}
```

Define `FTR_KEEP_LATEST` and set `FTR_NOINIT_SECTION` to `".noinit"` for the whole
build. The control block and the names of tasks and queues are then placed in
that section. The linker script needs an output section for it after `.bss`:

```
.noinit (NOLOAD) :
{
  *(.noinit*)
} > RAM
```

If `ftr_recover` returns true, the buffer keeps the old events and new events are
discarded. `flextrace record` saves the old events, and the next reset starts a
new trace. With `--reset`, it discards them and records a new trace.

Call `ftr_recover` before the first task is created. The events are lost when the
RAM loses power. `ftr_recover` has been tested on an STM32F103.

### Recording without a debug probe

`ftr_packet` puts events in packets that the application sends over a UART, USB
or a network. It needs flexutils from
[flexlib](https://github.com/antonykasera/flexlib).

```c
#include "ftr_packet.h"

void trace_poll(void) {
  uint8_t packet[FTR_PACKET_SIZE];
  size_t n;
  while ((n = ftr_packet(packet)) != 0U) {
    uart_write(packet, n);
  }
}
```

To add `ftr_packet` to the build, set `FLEXTRACE_PACKETS` to 1 before
`flextrace.mk` is included, or before `add_subdirectory` in CMake.

```sh
flextrace record firmware.elf --serial /dev/ttyACM0 -t 2 --open
flextrace record firmware.elf --tcp 192.168.1.20:5000 -t 2 --open
```

| Option | Effect |
| --- | --- |
| `--serial PORT` | Receives packets from a serial port, on Linux and macOS |
| `--baud RATE` | Sets the baud rate of the serial port, 115200 by default |
| `--tcp HOST:PORT` | Receives packets from a TCP server |

The packets also contain the clock and the names of tasks and queues. A checksum
detects damaged packets, and Perfetto shows how many events were lost with them.
The recording ends when the target is reset. Recordings over USB have been tested
with an STM32F103 and Linux.

With `FTR_KEEP_LATEST`, `ftr_packet` returns 0 until the trace is stopped. After
`ftr_recover` has returned true, the packets contain the events from before the
reset. When `ftr_packet` returns 0, `ftr_init` can start a new trace.

`ftr_read` returns the events without packets and needs no other library.
`convert` and `report` read these bytes from a file with `--clock`, the frequency
of the timestamps:

```sh
flextrace convert trace.bin --clock 72000000 --elf firmware.elf --open
```

If a byte is missing from the file, the events after it cannot be read. Tasks and
queues are shown by number. With `FTR_KEEP_LATEST`, call `ftr_stop` before
`ftr_read`.

`ftr_packet` and `ftr_read` must not be used while a debug probe records.

## Reports

`flextrace report` prints the CPU load and the times in a recording. The program
in `examples/bluepill` gives this output:

```
$ flextrace report trace.ftr
Program:   bluepill.elf
Core:      Cortex-M3
Recorded:  2026-12-24T02:20:21+03:00
Duration:  9.991 s
Events:    26987, 0 lost
Busy:      25.9%

Spans            Count  Self %  Total %   Min us  Median us   P99 us   Max us
filter             999    15.2     15.3  1527.25    1527.25  1527.25  1527.25
draw               999     9.6      9.7     8.12     964.88  1921.88  1921.88
SysTick_Handler   9992     0.9      0.9     8.88       8.88     8.88    10.38
frame              999     0.2     25.2  1558.62    2515.38  3472.38  3472.38

Time between starts  Count      Min us   Median us      Max us
filter                 999     9999.75    10000.00    10000.25
draw                   999     9999.75    10000.00    10000.25
SysTick_Handler       9992      999.00     1000.00     1001.00
frame                  999     9999.75    10000.00    10000.25
peak                    10  1000000.00  1000000.00  1000000.00

Values    Count  Min    Mean  Max
load [%]    999    0  25.017   50
```

| Figure | Meaning |
| --- | --- |
| Busy | Share of the recording in which a span is open |
| Count | Spans that start and end in the recording, or number of events |
| Self % | Share of the recording spent in a span, without the spans and interrupts inside it |
| Total % | Share of the recording in which the span is open |
| P99 us | Time that 99% of the spans do not exceed |

`Busy` is the CPU load if all the work runs in spans and the idle loop is outside
them. When events are lost or the trace is stopped, the gap is left out of the
shares and the times.

The shares assume that spans nest. The tasks of [FreeRTOS](#freertos) and the
threads of [Zephyr](#zephyr) are recorded, and spans are followed per task. With
another RTOS, a task switch inside a span makes the shares wrong.

With `--json`, the report is printed as JSON for scripts.

### Limits

`--limits` compares a report with a TOML file, and the command exits with status
3 if a limit is exceeded. A test on the target can use it to catch code that
became slower.

```toml
busy_percent = 40
lost = 0

[filter]
max_us = 1600

[SysTick_Handler]
max_us = 12
period_max_us = 1010
```

```
$ flextrace record bluepill.elf -t 2
$ flextrace report trace.ftr --limits limits.toml
```

A table is named after an event, by its name or ID. An event with limits that is
missing from the recording also fails the check.

| Limit | Applies to |
| --- | --- |
| `busy_percent`, `lost` | The recording, at the top of the file |
| `self_percent`, `total_percent` | Spans and tasks |
| `min_us`, `median_us`, `p99_us`, `max_us` | Length of spans. Tasks have `median_us` and `max_us`, for the length of a run. |
| `wait_median_us`, `wait_p99_us`, `wait_max_us` | Time that tasks wait for the CPU. Mutexes have `wait_max_us`, for the time that tasks wait for the mutex. |
| `taken`, `failed`, `max_items` | Queues and semaphores |
| `hold_median_us`, `hold_max_us`, `waits` | Mutexes |
| `period_min_us`, `period_median_us`, `period_max_us` | Time between the starts of spans, or between marks |
| `min`, `mean`, `max` | Values |
| `count` | Number of events, runs of a task, items added to a queue, or times a mutex was taken |

`count`, `min`, `min_us` and `period_min_us` are lower limits. The others are
upper limits.

## API

| Function | Records | Perfetto shows |
| --- | --- | --- |
| `ftr_begin(id)`, `ftr_end(id)` | The start and end of a span | A slice |
| `ftr_isr_enter()`, `ftr_isr_exit()` | The start and end of an interrupt handler | A slice |
| `ftr_mark(id)` | A point in time | An instant |
| `ftr_begin_arg(id, arg)` | The start of a span, with an argument | A slice with the argument in its details |
| `ftr_mark_arg(id, arg)` | A point in time, with an argument | An instant with the argument in its details |
| `ftr_value(id, value)` | A sample | A counter |
| `ftr_value32(id, value)` | A sample, in the space of two events | A counter |

`ftr_init(buf, size, clock_hz)` starts the trace. `clock_hz` is the frequency of
the timestamps, which is the CPU clock with the DWT counter. If it changes later,
call `ftr_clock` as described in [Clock changes](#clock-changes). IDs run from 0
to `FTR_ID_MAX` (15359).

`ftr_isr_enter` goes at the start of an interrupt handler and `ftr_isr_exit` at
the end. They read the exception number from the core and take no ID.

The argument is a `uint16_t`, such as an index or a length. `ftr_end` closes a
span opened with `ftr_begin_arg`. If the arguments of an event are all 0,
Perfetto does not show them.

A sample is an `int32_t`. `ftr_value` takes the space of one event for a sample
that fits in 16 bits, and of two events for others. `ftr_value32` takes the space
of two events.

In C++, `ftr::Span` opens a span that closes at the end of the scope. It takes
the ID and an optional argument.

```cpp
int32_t halve(int32_t x) {
  ftr::Span span(TRACE_HALVE);
  if (x < 0) {
    return 0;
  }
  return x / 2;
}
```

`ftr_start` and the functions that record events can be called from thread mode
and from interrupts, except NMI and HardFault. They mask interrupts while they
write an event, as described in [Interrupt latency](#interrupt-latency).

`ftr_stop()` stops the trace and `ftr_start()` continues it. The events in between
are discarded, and Perfetto shows a mark where the trace continues. All handlers
can call `ftr_stop`, including NMI and HardFault.

When the buffer is full, new events are dropped. The next event that fits is
preceded by a record of how many were lost, and the converter marks the gap on
the timeline. With `FTR_KEEP_LATEST`, new events replace the oldest ones, as
described in [Latest events](#latest-events). The record format is in
[docs/format.md](docs/format.md).

## Event names

| Macro | Names |
| --- | --- |
| `FTR_NAME(id, "text")` | An event |
| `FTR_COUNTER(id, "text", "unit", scale)` | A value, multiplied by `scale` for display |

The macros go at file scope in a C or C++ file. The ID is an enumerator, a macro
or an integer. The names are stored in the ELF file and are not loaded to the
target. They take no flash when the program is linked with `--gc-sections`.

Interrupts are named after their handlers, which `flextrace` finds in the vector
table of the ELF file. An interrupt without a handler of its own in that table
is shown by number, such as `IRQ 28`.

`flextrace info firmware.elf` lists the names in a program. With `--names`,
`convert` reads them from a text file with one ID and name per line.

## Timestamps

| Core | Source |
| --- | --- |
| Cortex-M3, M4, M7, M33, M55 | DWT cycle counter, started by `ftr_init` |
| Cortex-M0, M0+, M23 | SysTick |

With SysTick, the application calls `ftr_tick()` as the first statement of its
`SysTick_Handler`. `clock_hz` is the frequency at which SysTick counts. If the
handler is delayed for longer than a SysTick period, the timestamps fall behind by
the missed periods.

With `FTR_CUSTOM_TIME`, timestamps come from `uint32_t ftr_time(void)`, which
the application defines. Projects that stop SysTick can use it.

The 32-bit timestamps wrap after 59 seconds at 72 MHz. A recording also holds
the arrival times of the events, which the converter uses to restore longer
gaps. In raw bytes from the RTT buffer, a longer gap appears shorter on the
timeline.

The DWT counter stops while the core sleeps in WFI on some devices.

On a Cortex-M7 or M55 with the data cache enabled, the probe can read data that
the cache has not written back. Place the buffer in non-cacheable memory, and
set `FTR_SECTION` to a linker section in such memory.

### Clock changes

`ftr_clock(clock_hz)` records a new frequency of the timestamps. The application
calls it right after the change, because the time between the two is converted
with the old frequency:

```c
void run_at_8_mhz(void) {
  set_cpu_clock(8000000);
  ftr_clock(8000000);
}
```

Perfetto and `flextrace report` then show correct times before and after the
change. Perfetto also shows the frequency as a counter. The buffer must have at
least 64 bytes.

If the buffer is full, the change is recorded with the next event that fits. The
time between the last event before the gap and this event is converted with the
old frequency.

With SysTick, mask interrupts from the change until `ftr_clock` returns. A new
reload value restarts the SysTick period, and up to one period is missing from
the timeline.

`ftr_clock` has been tested on an STM32F103 and an STM32F405.

## Interrupt latency

By default, all interrupts are masked while an event is written. With
`FTR_BASEPRI`, interrupts above a chosen priority stay enabled, such as the
current loop of a motor controller. Define it for the whole build:

```make
CFLAGS += -DFTR_BASEPRI=0x50
```

The value is written to the `BASEPRI` register, which has the priority in its
upper bits. On a device with four priority bits, `0x50` is priority 5 in
`NVIC_SetPriority`.

Interrupts with a lower priority value than `FTR_BASEPRI` are not delayed. They
can call `ftr_stop`, but must not record events or call `ftr_start` or
`ftr_tick`. An assertion fails if they do, or if the device does not implement
all bits of the value.

With FreeRTOS, use the value of `configMAX_SYSCALL_INTERRUPT_PRIORITY`. The
Cortex-M0, M0+ and M23 have no `BASEPRI` register, and the build fails on them if
`FTR_BASEPRI` is defined.

The time from a timer event to the start of its interrupt handler was measured
on a clone of the STM32F103C8 at 72 MHz. Meanwhile, the main loop and another
interrupt recorded events.

| Build | Shortest (cycles) | Longest (cycles) |
| --- | --: | --: |
| Default | 14 | 55 |
| `FTR_BASEPRI` | 14 | 19 |

The interrupt had the highest priority. With `FTR_BASEPRI`, an event takes up to
5 cycles more in the main loop and 19 cycles more in an interrupt handler.

## FreeRTOS

`ftr_freertos.h` records which task runs and which tasks are ready to run.
Include it at the end of `FreeRTOSConfig.h`:

```c
#define configUSE_TRACE_FACILITY 1
#include "ftr_freertos.h"
```

Call `ftr_init` before the scheduler starts. In Perfetto, a task has a track
that shows when it was running, and when it was ready while another task had the
CPU. The names come from `xTaskCreate` and are cut after 15 characters.

The header defines the FreeRTOS trace macros for tasks, and the application must
not call `vTaskSetTaskNumber`. Kernels that run on several cores are not
supported. It has been tested with FreeRTOS V10.3.1, V10.5.1 and V11.1.0.

The example in `examples/freertos` runs on a Blue Pill and needs a copy of
[FreeRTOS-Kernel](https://github.com/FreeRTOS/FreeRTOS-Kernel):

```sh
cd examples/freertos
make flash FREERTOS=<path>
make trace FREERTOS=<path>
```

The report has a table of the tasks:

```
Busy:      37.8%

Tasks    Runs  Self %  Total %  Median us  Max us  Median wait us  Max wait us
IDLE     7332    62.2     62.8     881.01  881.01               -            -
filter   1873    12.6     12.7     877.06  881.00           13.36        13.36
display  1494    12.5     12.6     881.01  881.01           46.85      2321.53
control  9992    11.9     11.9     118.99  125.12            4.35         4.35
```

| Figure | Meaning |
| --- | --- |
| Busy | Share of the recording outside the idle task, or in an interrupt handler with trace calls |
| Runs | Number of times the task was switched in |
| Self % | Share of the recording in which the task ran, without the interrupts inside it |
| Total % | Share of the recording in which the task was switched in |
| Median us | Length of a run, until the next task switch |
| Median wait us | Time from the task becoming ready until it runs. The waits of a preempted task are not included. |

Spans belong to the task that opened them. Their `Self %` does not include the
time of other tasks, while their length and `Total %` do.

With the header, a task switch takes 85 cycles more and making a task ready
takes 46 more. This was measured with FreeRTOS V11.1.0 under the conditions in
[Performance](#performance). The task records add about 700 bytes of flash and
310 bytes of RAM.

Up to 16 tasks have a name, or the number set with `FTR_TASKS`. The last free
number is kept for the idle task. Other tasks are shown together as `other
tasks`, and `flextrace report` prints a warning. A task that is deleted and
created again keeps its row.

### Queues, mutexes and notifications

Queues, semaphores, mutexes and task notifications are recorded if
`FTR_FREERTOS_QUEUES` is 1:

```c
#define configUSE_TRACE_FACILITY 1
#define configQUEUE_REGISTRY_SIZE 8
#define FTR_FREERTOS_QUEUES 1
#include "ftr_freertos.h"
```

| Object | Perfetto shows |
| --- | --- |
| Queue, semaphore | A counter with the number of items, and an instant when an item is not added because the queue is full |
| Mutex | A slice while it is held, with the name of the task |
| Notification | An instant on the track of the task, with the sender in its details |
| Blocked task | A slice with the reason, such as `waits for samples` |

The names come from `vQueueAddToRegistry` and are cut after 14 characters.
`configQUEUE_REGISTRY_SIZE` is the number of queues and mutexes that can have a
name. The others are shown by type and number, such as `mutex 2`.

The report has a table of the queues and semaphores, and one of the mutexes. The
example has one queue and no mutex:

```
Queues   Added  Taken  Failed  Max items
samples   9992   9992       0          1
```

| Figure | Meaning |
| --- | --- |
| Added, Taken | Number of items added and taken, or times a semaphore was given and taken |
| Failed | Items that were not added because the queue was full, or times a semaphore was given at its maximum count |
| Max items | Largest number of items in the queue |
| Count | Number of times the mutex was taken |
| Median hold us | Time from taking the mutex until it is given |
| Waits | Number of times a task was blocked on the mutex |
| Max wait us | Longest time that a task was blocked on the mutex |

Event groups are not recorded, and neither are calls of `xQueuePeek` or failed
attempts to take an item. `xQueueReset` is recorded with FreeRTOS V11 or later.
Stream buffers appear as the notifications that they send. The application must
not call `vQueueSetQueueNumber`.

With the option, adding an item takes 68 cycles more, taking one takes 70 more
and a notification takes 61 more. This was measured with FreeRTOS V11.1.0 under
the conditions in [Performance](#performance). The option adds 516 bytes of flash
and 276 bytes of RAM to the example.

Up to 16 queues, semaphores and mutexes are recorded, or the number set with
`FTR_QUEUES`. The number of a deleted queue is used again.

### SysTick timestamps

On a Cortex-M0, M0+ or M23, the application defines the SysTick handler and
calls the kernel from it:

```c
void xPortSysTickHandler(void);

void SysTick_Handler(void) {
  ftr_tick();
  xPortSysTickHandler();
}
```

`FreeRTOSConfig.h` must not define `xPortSysTickHandler` as `SysTick_Handler`.
Some ports, such as the Cortex-M0 port of V11.1.0, define `SysTick_Handler`
themselves. For these ports, add this line to `FreeRTOSConfig.h` and place the
handler in a file that does not include `FreeRTOS.h`:

```c
#define SysTick_Handler xPortSysTickHandler
```

## Zephyr

The repository is a Zephyr module. It records which thread runs, which threads
are ready and the time spent in interrupts. Add its directory to
`ZEPHYR_EXTRA_MODULES` in the `CMakeLists.txt` of the application:

```cmake
list(APPEND ZEPHYR_EXTRA_MODULES ${CMAKE_CURRENT_SOURCE_DIR}/lib/flextrace)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
```

Then enable it in `prj.conf`:

```
CONFIG_TRACING=y
CONFIG_TRACING_USER=y
CONFIG_FLEXTRACE=y
```

The trace starts during the initialization of the kernel, and the application
does not call `ftr_init`. Threads have a track in Perfetto and a row in the
report, as described for [FreeRTOS](#freertos). The names come from
`K_THREAD_DEFINE` or `k_thread_name_set` and are cut after 15 characters.

```sh
west build -b <board> lib/flextrace/examples/zephyr
west flash
flextrace record build/zephyr/zephyr.elf -t 2 --open
```

| Option | Effect |
| --- | --- |
| `CONFIG_FLEXTRACE_BUFFER_SIZE` | Size of the event buffer, 4096 bytes by default |
| `CONFIG_FLEXTRACE_KEEP_LATEST` | Replaces the oldest events when the buffer is full, off by default |
| `CONFIG_FLEXTRACE_ZERO_LATENCY` | Keeps zero-latency interrupts enabled while an event is written, off by default. These interrupts are not recorded. |
| `CONFIG_FLEXTRACE_THREADS` | Records threads and interrupts, on by default with `CONFIG_TRACING_USER` |
| `CONFIG_FLEXTRACE_MAX_THREADS` | Number of threads with a name, 16 by default |
| `CONFIG_FLEXTRACE_KERNEL_TIME` | Takes timestamps from `k_cycle_get_32`, on by default for cores without a DWT counter |
| `CONFIG_FLEXTRACE_CLOCK_HZ` | Frequency of the timestamps. It has to be set if the system timer is not SysTick. |
| `CONFIG_FLEXTRACE_ASSERT` | Checks the arguments of the trace calls, on by default |

The module defines the callbacks of `CONFIG_TRACING_USER` for threads and
interrupts, and the application must not define them. Kernels with `CONFIG_SMP`
or `CONFIG_USE_SWITCH` are not supported. Interrupts that share a handler
function are shown by number.

On STM32, the module selects `CONFIG_STM32_ENABLE_DEBUG_SLEEP_STOP`, which keeps
the core readable while the idle thread sleeps. The current in sleep modes is
then higher.

The module has been tested with Zephyr v4.5.0 on an STM32F103, and in QEMU for
the Cortex-M3 and M33.

On a clone of the STM32F103 at 72 MHz with six threads, a context switch takes
about 250 cycles more than without tracing. A further thread adds about 9
cycles. Tracing takes 2.1 KB of flash, and 1.5 KB of RAM in addition to the
buffer. The figures include the callbacks of the kernel, and Zephyr was built
with its default optimization for size.

## Performance

The calls were timed on a clone of the STM32F103C8 at 72 MHz, built with
`-O2 -fdata-sections`. The clone has a flash cache, and the code was in it.

| Build | Buffer | `ftr_begin`, `ftr_end`, `ftr_mark`, `ftr_value` (cycles) | `ftr_value32` (cycles) |
| --- | --- | --: | --: |
| Default | Has space | 52 | 74 |
| Default | Full, the event is dropped | 40 | 47 |
| `FTR_KEEP_LATEST` | Has space | 50 | 68 |
| `FTR_KEEP_LATEST` | Full, the oldest event is replaced | 57 | 75 |

`ftr_read` takes 203 cycles for eight events, and `ftr_packet` takes 1,940 cycles
for a packet of seven events. A UART at 115,200 baud carries up to 1,200 events
per second in packets.

[docs/results.md](docs/results.md) has the flash and RAM use, and the same
measurements for three other recorders.

The SWD clock limits how fast the probe can read. An ST-Link V2 read 19,900
events per second at 4 MHz, and 7,600 at 1 MHz. OpenOCD reads up to 1024 bytes
at a time, and the buffer must hold the events recorded between two reads.

## Configuration

Define these macros for the whole build:

| Macro | Effect |
| --- | --- |
| `FTR_DISABLE` | Compiles the trace calls out |
| `FTR_KEEP_LATEST` | Replaces the oldest events when the buffer is full. See [Latest events](#latest-events). |
| `FTR_BASEPRI` | Keeps interrupts above a priority enabled while an event is written. See [Interrupt latency](#interrupt-latency). |
| `FTR_SYSTICK_TIME` | Takes timestamps from SysTick on cores with a DWT counter |
| `FTR_CUSTOM_TIME` | Takes timestamps from the application's `ftr_time` |
| `FTR_SECTION` | Linker section of the control block, such as `".dtcm"`, `.bss` by default |
| `FTR_NOINIT_SECTION` | Linker section for data that a reset must not clear. See [Events from before a reset](#events-from-before-a-reset). |
| `FTR_TASKS` | Number of tasks with a name, 16 by default and at most 254 |
| `FTR_QUEUES` | Number of queues, semaphores and mutexes that are recorded, 16 by default and at most 255 |
| `FTR_ASSERT_FAIL(file, line)` | Called when an assertion fails, a trap by default |
| `FTR_DISABLE_ASSERT` | Compiles the assertions out |

## Installation

Add the repository as a submodule pinned to a release, then use one of the build
files. [docs/cubemx.md](docs/cubemx.md) has the steps for an STM32CubeMX project.

```sh
git submodule add https://github.com/antonykasera/flextrace.git lib/flextrace
git -C lib/flextrace checkout v0.6.0
```

Make:

```make
include lib/flextrace/flextrace.mk
CFLAGS += $(FLEXTRACE_CFLAGS)
SRCS   += $(FLEXTRACE_SRCS)
```

CMake:

```cmake
set(FLEXTRACE_DEFINES FTR_CUSTOM_TIME)   # optional
add_subdirectory(lib/flextrace)
target_link_libraries(app PRIVATE flextrace::flextrace)
```

The library needs a GCC or clang compiler. The `flextrace` command needs Python
3.11 or later, and OpenOCD 0.12 or later to record. It also runs from a checkout
without being installed, as `python3 lib/flextrace/tools/flextrace`.

The tests of the command run on Linux, Windows and macOS. Recordings with a debug
probe have been tested on Linux.

A project can keep a copy of `include/ftr.h` and define `FTR_DISABLE` to build
without the rest of flextrace. The trace calls then compile to no code.

## Testing

```sh
make               # host tests, command tests, Arm builds, lint
make docs-check    # Doxygen, output in build/doxygen/html
make cmake-check   # a CMake project that links the library
make zephyr-check  # the Zephyr module in QEMU
make packet-check FLEXLIB=<path>   # ftr_packet with flexutils
```

`make zephyr-check` needs `qemu-system-arm`, uv, CMake and Ninja. It downloads
Zephyr to `build/zephyr` on the first run.

`make help` lists the other targets. Changes are listed in
[CHANGELOG.md](CHANGELOG.md).

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
