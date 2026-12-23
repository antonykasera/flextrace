# Cost of the trace calls

Cycles, event size and memory use of flextrace and three other recorders on an
STM32F103.

## Conditions

The board is a Blue Pill with a clone of the STM32F103C8, running at 72 MHz with
two flash wait states. The clone has a flash cache, and the timed code was in
it. ST parts have a prefetch buffer without a cache, and their figures can
differ.

The programs were built with GCC 16.2.0 and `-O2 -ffunction-sections
-fdata-sections`, and linked with `--gc-sections`. The DWT cycle counter timed
the calls, and the cost of reading it is subtracted. All recorders wrote to a
4096-byte buffer in RAM.

| Recorder | Version | Configuration |
| --- | --- | --- |
| flextrace | a85e278 | Default |
| [Tonbandgerät](https://github.com/schilkp/Tonbandgeraet) | 73aa9e4 | Streaming backend over SEGGER RTT, bare-metal port |
| [Percepio TraceRecorder](https://github.com/percepio/TraceRecorderSource) | 4.12.0 | RTT stream port, bare-metal port |
| [SEGGER SystemView](https://github.com/SEGGERMicro/SystemView) | 4.12.0 | No-OS configuration |

Other options have their default values, except that the RTT terminal buffer of
TraceRecorder and SystemView was reduced to 16 bytes. Tonbandgerät and
SystemView were linked with SEGGER RTT V8.58.

## Cycles

| Recorder | Mark | 16-bit value | 32-bit value | Span | Mark with a full buffer |
| --- | --: | --: | --: | --: | --: |
| flextrace | 62 | 61 | 75 | 122 | 45 |
| Tonbandgerät | 399 | | 452 | 773 | 514 |
| TraceRecorder | 333 | | 359 | 732 | 163 |
| SystemView | 209 | | 216 | 380 | 208 |

A span is the sum of the call that starts it and the call that ends it. When the
buffer is full, the recorders drop the event. Tonbandgerät and SystemView also
try to write a record of the lost events. The figures vary by up to three cycles
between builds of the test program.

These functions were timed:

| Recorder | Mark | Value | Span |
| --- | --- | --- | --- |
| flextrace | `ftr_mark` | `ftr_value`, `ftr_value32` | `ftr_begin`, `ftr_end` |
| Tonbandgerät | `tband_evtmarker` | `tband_valmarker` | `tband_evtmarker_begin`, `tband_evtmarker_end` |
| TraceRecorder | `xTracePrintF0` | `xTraceCounterSet` | `xTraceIntervalStart`, `xTraceIntervalStop` |
| SystemView | `SEGGER_SYSVIEW_Mark` | `SEGGER_SYSVIEW_SampleData` | `SEGGER_SYSVIEW_MarkStart`, `SEGGER_SYSVIEW_MarkStop` |

`tband_valmarker` takes a 64-bit value.

## Event size

| Recorder | Mark (bytes) | 16-bit value (bytes) | 32-bit value (bytes) | Span (bytes) |
| --- | --: | --: | --: | --: |
| flextrace | 8 | 8 | 16 | 16 |
| Tonbandgerät | 9 | | 11 | 18 |
| TraceRecorder | 16 | | 16 | 36 |
| SystemView | 6 | | 6 | 8 |

Tonbandgerät and SystemView encode numbers with a variable length. The sizes are
for an ID of 1, the value 1234 and empty texts. The timestamps of Tonbandgerät
took five bytes, which holds 2^28 to 2^35 cycles.

SystemView stores the time since the previous event. The events in the table
followed one another directly. With 1 ms between them, an event is one byte
longer and a call takes about 14 cycles more.

## Timestamps and interrupts

| Recorder | Timestamp | Interrupts masked during a call |
| --- | --- | --- |
| flextrace | 32-bit cycle counter | All |
| Tonbandgerät | 64-bit, supplied by the application | All |
| TraceRecorder | 32-bit cycle counter | All |
| SystemView | Cycles since the previous event | Priority values 2 to 15 |

For Tonbandgerät, the test program returned the 32-bit cycle counter as the
timestamp. An application that extends the counter to 64 bits adds cycles to the
calls.

With SystemView, interrupts with priority values 0 and 1 keep running during a
call and must not record events. The limit is a configuration option.

## Memory

| Recorder | Flash (bytes) | RAM without the event buffer (bytes) |
| --- | --: | --: |
| flextrace | 444 | 68 |
| Tonbandgerät | 2756 | 468 |
| TraceRecorder | 7428 | 3856 |
| SystemView | 4324 | 528 |

The figures are the difference from the same program without a recorder. The
program initializes the recorder and records a mark, a value and a span. With
flextrace, the value is recorded by `ftr_value`. The RAM does not include the
stack.

The RAM of Tonbandgerät includes a 256-byte buffer for names. The RAM of
TraceRecorder includes a table of 50 objects. Both sizes are configuration
options.
