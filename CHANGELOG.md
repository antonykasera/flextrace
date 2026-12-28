# flextrace changelog

## v0.6.0 (2026-12-28)

- `ftr_clock()` records a new frequency of the timestamps. Perfetto and `flextrace report` show correct times before and after the change.
- Firmware that calls `ftr_clock()` has trace format 6, or 7 with `FTR_KEEP_LATEST`. The `flextrace` command must be updated to 0.6.0 to record this firmware.
- `flextrace record` writes capture format 5. Older versions of the command cannot read these files.
- An event takes 52 cycles on an STM32F103 instead of 60.
- With `FTR_BASEPRI`, interrupts above a chosen priority stay enabled while an event is written. The longest latency of such an interrupt on an STM32F103 is 19 cycles instead of 55.
- The Zephyr module has the option `CONFIG_FLEXTRACE_ZERO_LATENCY`, which keeps zero-latency interrupts enabled while an event is written.
- `flextrace info` and `flextrace report` no longer fail on Windows if the output is redirected and a name contains characters outside the code page. These characters are printed as `?`.
- On Windows, Ctrl-C stops the `flextrace` command while it waits for Perfetto to load the trace.
- With `--open`, the `flextrace` command no longer looks up the computer's host name before it opens the browser. The lookup can take 35 seconds on macOS.

## v0.5.1 (2026-12-24)

- `flextrace record` removes the events from before the recording if events were lost after them. Perfetto used to show a gap as long as the time since the previous recording.

## v0.5.0 (2026-12-24)

- With `FTR_KEEP_LATEST`, new events replace the oldest ones when the buffer is full. `flextrace record` waits for `ftr_stop()` and saves the last events before it.
- `ftr_recover()` keeps the events from before a watchdog reset or a fault. `flextrace record` saves them after the reset.
- `ftr_packet()` puts events in packets with a checksum. `flextrace record` receives them with `--serial` or `--tcp`, without a debug probe.
- `ftr_read()` moves events from the buffer to the application.
- `ftr_stop()` stops the trace and `ftr_start()` continues it. Perfetto marks the point where the trace continues.
- In Perfetto, lost events and the start of the recording are shown in a track named `recording`.
- Timestamps from SysTick are no longer one period early if an interrupt records an event before `SysTick_Handler` calls `ftr_tick()`. This affected Cortex-M0, M0+ and M23.
- With more FreeRTOS tasks than `FTR_TASKS`, the idle task had no number and the CPU load was close to 100%. The last free number is now kept for the idle task, and `flextrace report` prints a warning about tasks without a number.
- `ftr_value()` takes an `int32_t`. A sample that does not fit in 16 bits used to lose its upper bits, and is now recorded in full in the space of two events.
- Tasks and queues that use the same number one after the other have separate rows in the report and tracks in Perfetto.
- `xQueueReset` is recorded with FreeRTOS V11 or later. Perfetto used to show the items from before the reset.
- `flextrace record` no longer skips the oldest event if the buffer contained data from before `ftr_init`.
- `flextrace convert` and `flextrace report` use less memory. The conversion of 2 million events takes about 100 MB instead of 840 MB.
- The Zephyr module has the option `CONFIG_FLEXTRACE_KEEP_LATEST`.
- Firmware built with `FTR_KEEP_LATEST` has trace format 5. The `flextrace` command must be updated to 0.5.0 to record this firmware.

## v0.4.0 (2026-12-23)

- With `FTR_FREERTOS_QUEUES` set to 1, `ftr_freertos.h` also records queues, semaphores, mutexes and task notifications. Adding an item to a queue takes 77 cycles more on an STM32F103.
- Perfetto shows the number of items in a queue, the task that holds a mutex, and what a blocked task waits for.
- `flextrace report` prints the number of items added to and taken from a queue, and the time that mutexes are held. `--limits` accepts these figures.
- The largest event ID, `FTR_ID_MAX`, is now 15359 instead of 15615. Programs that use a higher ID must be changed.
- The trace format is now version 4. The `flextrace` command must be updated to 0.4.0 to record firmware built with this release.

## v0.3.0 (2026-12-23)

- `ftr_freertos.h` records the task switches of FreeRTOS. Perfetto shows when a task runs and when it waits for the CPU.
- `flextrace report` prints the CPU share of the tasks and the time from a task becoming ready until it runs. `--limits` accepts these figures.
- With FreeRTOS and Zephyr, `flextrace report` assigns a span to the task that opened it. The time of other tasks no longer counts in `Self %`.
- flextrace is now a Zephyr module. It records threads and interrupts without calls in the application.
- With Zephyr, the `flextrace` command names interrupts after their handlers, which it finds in the software interrupt table of the kernel.
- The trace format is now version 3. The `flextrace` command must be updated to 0.3.0 to record firmware built with this release.
- `flextrace record` reports an OpenOCD older than 0.12. It used to report that the target's memory could not be read.

## v0.2.0 (2026-12-23)

- `ftr_isr_enter()` and `ftr_isr_exit()` record the time spent in an interrupt handler. They take no ID.
- The `flextrace` command names interrupts after their handlers, which it finds in the vector table of the program.
- Perfetto shows interrupts in a separate group of tracks.
- `ftr_begin_arg()` and `ftr_mark_arg()` record a 16-bit argument with a span or a mark. Perfetto shows it in the details of the event.
- `ftr_value32()` records a 32-bit sample, which takes the space of two events in the buffer.
- The trace format is now version 2. The `flextrace` command must be updated to 0.2.0 to record firmware built with this release.
- In C++, `ftr::Span` records a span that closes at the end of the scope.
- `flextrace report` prints the CPU load, the times of the spans and the ranges of the values in a capture. With `--json`, it writes them as JSON.
- `flextrace report --limits` compares a report with limits in a TOML file. It exits with status 3 if one is exceeded.

## v0.1.1 (2026-12-23)

- The duration in `flextrace info` starts at the first event of the recording. It used to start at the oldest event in the buffer.
- The help and several error messages of `flextrace` are reworded.

## v0.1.0 (2026-12-23)

- First version, with spans, marks and values in an RTT buffer. `flextrace convert` writes a capture as Chrome trace JSON.
- `FTR_NAME` and `FTR_COUNTER` keep the event names in the ELF file. `flextrace info` lists them.
- `flextrace record` records a capture through OpenOCD without a configuration file for the target. With `--open` it shows the trace in Perfetto.
- `FTR_SECTION` places the control block in a linker section.
- Cortex-M0, M0+ and M23 take timestamps from SysTick, with `ftr_tick()` called in the handler. `FTR_SYSTICK_TIME` selects it on other cores.
- With `FTR_DISABLE`, `ftr.h` builds without the rest of the library.
