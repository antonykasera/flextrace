# Trace format

A trace is a sequence of 8-byte records with no header. A record is two
little-endian 32-bit words.

| Word | Bits | Field |
| --- | --- | --- |
| 0 | 31:0 | Timestamp in ticks, wrapping at 2^32 |
| 1 | 31:30 | Kind |
| 1 | 29:16 | Event ID |
| 1 | 15:0 | Value |

| Kind | Meaning | Value |
| --- | --- | --- |
| 0 | Mark | Unsigned 16-bit argument, or 0 without one |
| 1 | Begin | Unsigned 16-bit argument, or 0 without one |
| 2 | End | 0 |
| 3 | Value | Signed 16-bit sample, or the lower 16 bits of a 32-bit sample |

| IDs | Use |
| --- | --- |
| 0x0000 to 0x3BFF | Application events |
| 0x3C00 to 0x3CFF | Queues, 0x3C00 plus the queue number |
| 0x3D00 to 0x3DFF | Tasks, 0x3D00 plus the task number |
| 0x3E00 to 0x3FEF | Interrupts, 0x3E00 plus the exception number |
| 0x3FF0 to 0x3FFD | Reserved |
| 0x3FFE | Clock changes |
| 0x3FFF | Control records |

A control record of kind 0 reports lost events. Its value is the number of
events dropped since the previous record. A value of 65535 means 65535 or more.
The timestamp is that of the next event.

A 32-bit sample takes two consecutive records with the same timestamp. The first
is a control record of kind 3 with the upper 16 bits. The second is a value
record with the ID and the lower 16 bits.

A control record of kind 1 with the value 0 marks the point where the trace
continues after it was stopped.

Control records of kind 2 hold the old name of a task or queue number that gets
another name. The value of the first record is the event ID. Eight records with
two characters per record follow. They form an entry of `ftr_task_names` or
`ftr_queue_names`. The earlier records with this ID belong to the old name.

## Clock changes

Four records with the same timestamp hold the old and the new frequency of the
timestamps in Hz:

| Record | Kind | ID | Value |
| --- | --- | --- | --- |
| 1 | 3 | 0x3FFF | Upper 16 bits of the old frequency |
| 2 | 2 | 0x3FFE | Lower 16 bits of the old frequency |
| 3 | 3 | 0x3FFF | Upper 16 bits of the new frequency |
| 4 | 1 | 0x3FFE | Lower 16 bits of the new frequency |

If the buffer is full or the trace is stopped at the time of the change, the
firmware writes the records before the next event that it records.

## Tasks

Tasks have numbers from 1 to 254. Tasks that did not get a number share the
number 0.

| Kind | Meaning | Value |
| --- | --- | --- |
| 0 | The task became ready to run | 0 |
| 1 | The task starts to run | The task that ran before |
| 2 | The task is no longer ready. Not recorded for the running task. | 0 |
| 3 | The task got a notification, or is about to wait for one | 0 for a notification, 1 for a wait |

The value of a begin record has these fields:

| Bits | Content |
| --- | --- |
| 7:0 | Number of the task that ran before, or 0xFF for the first task that runs |
| 8 | 1 if that task is still ready to run, 0 if it is blocked, suspended or deleted |

## Queues

Queues, semaphores and mutexes have numbers from 1 to 255. Those that did not
get a number are not recorded.

| Kind | Meaning | Value |
| --- | --- | --- |
| 0 | A wait or a failure, see the next table | 0 to 2 |
| 1 | An item was added, or the semaphore or mutex was given | Number of items after it |
| 2 | An item was taken, or the semaphore or mutex was taken | Number of items after it |
| 3 | The queue was reset | Number of items after it |

A value of 65535 means 65535 items or more. A mark has one of these values:

| Value | Meaning |
| --- | --- |
| 0 | The running task is about to wait until it can take an item |
| 1 | The running task is about to wait until it can add an item |
| 2 | An item was not added because the queue is full |

## Capture file

A `.ftr` file starts with a line of JSON.

| Key | Content |
| --- | --- |
| `type` | `flextrace capture`, the first key in the file |
| `format` | Version of the capture format, 5. Version 4 has no clock changes, version 3 also has no queues, version 2 also has no tasks, and version 1 also has no 32-bit samples. |
| `flextrace` | Version of the tool that wrote the file |
| `clock_hz` | Frequency of the timestamps in Hz. If the clock changed, the clock records hold the frequencies. |
| `events` | List of objects with `id`, `name`, `unit`, `scale` and `type`. The type is `queue`, `semaphore`, `mutex` or empty. |
| `program`, `core`, `recorded` | ELF file, target core, and date and time. Optional. |

The rest of the file is a sequence of chunks:

| Bytes | Content |
| --- | --- |
| 8 | Time in nanoseconds at which the host received the records, from the start of the recording. 2^64 - 1 for records that were in the buffer before the start. |
| 4 | Number of bytes that follow, a multiple of 8 |
| | Records |

The numbers are little-endian. The converter uses the times to count how often the
32-bit timestamp wrapped between two chunks.

## Buffer

The records are in RTT up-buffer 0, named `flextrace`. The control block is
the global symbol `ftr_rtt`. The firmware moves the write offset after a whole
record is in RAM, and a debugger can read a record in parts. One byte of the
buffer stays free, as RTT requires. The buffer holds `size / 8 - 1` records.

With `FTR_KEEP_LATEST`, the firmware also moves the read offset, which points to
the oldest record. A debugger reads the buffer while the trace is stopped.

## Trace settings

The global symbol `ftr_info` holds five little-endian 32-bit words. `ftr_init`
writes them before the RTT control block becomes valid. `ftr_recover` writes them
if it returns true.

| Word | Content |
| --- | --- |
| 0 | `FTRI` in ASCII |
| 1 | Format version, 4, or 5 with `FTR_KEEP_LATEST`. After a clock change, it is 6, or 7 with `FTR_KEEP_LATEST`. Version 3 has no queues, version 2 also has no tasks, and version 1 also has no 32-bit samples. |
| 2 | Frequency of the timestamps in Hz at the last event in the buffer |
| 3 | Size of the buffer minus 1, or 0 while the trace is stopped. A debugger can write 0 to stop the trace. |
| 4 | 1 if the events are from before the last reset, 0 otherwise |

## Packets

`ftr_packet` sends the trace in packets of up to 64 bytes. A packet is encoded
with [COBS](https://en.wikipedia.org/wiki/Consistent_Overhead_Byte_Stuffing) and
ends with a 0 byte. The decoded packet has these fields, in little-endian order:

| Bytes | Content |
| --- | --- |
| 1 | Type in bits 3:0, flags in bits 7:4 |
| 2 | Number of events sent before this packet, modulo 65536 |
| | Payload |
| 2 | CRC-16/CCITT-FALSE of the bytes before it |

| Flag | Meaning |
| --- | --- |
| 0x10 | The events are from before the last reset |
| 0x20 | The first record is the second half of a 32-bit sample |
| 0x40 | All events from before the last reset have been sent |
| 0x80 | First packet after a reset |

The payload of type 0 is a sequence of records. The payload of type 1 has these
fields:

| Bytes | Content |
| --- | --- |
| 1 | Format version from `ftr_info` |
| 4 | Frequency of the timestamps in Hz at the last event in the buffer |
| 2 | Event ID of a task or queue, or 0 without a name |
| 16 | Entry of `ftr_task_names` or `ftr_queue_names` |
| 4 | Number of events in the buffer |

The first packet has type 1, and another one follows after eight packets with
events. The names are sent in turn.

## Task names

The global symbol `ftr_task_names` is an array of NUL-terminated names with 16
bytes per name. The first name belongs to task 1, and unused entries are empty.
Programs without tasks do not have the symbol.

## Queue names

The global symbol `ftr_queue_names` is an array with 16 bytes per queue. An entry
holds a NUL-terminated name of up to 14 characters, and the type in the last
byte. The types are 1 for a queue, 2 for a semaphore and 3 for a mutex. The
first entry belongs to queue 1, and unused entries are 0. Programs that do not
record queues do not have the symbol.

## Event names

`FTR_NAME` and `FTR_COUNTER` add an ELF note to the section `.ftr_names`, which
is not loaded to the target. The owner of the note is `FTR` and its type is 1.
The descriptor holds these fields:

| Field | Content |
| --- | --- |
| ID | 32-bit little-endian word |
| Name | NUL-terminated UTF-8 |
| Unit | NUL-terminated UTF-8, empty for `FTR_NAME` |
| Scale | NUL-terminated decimal number, empty for `FTR_NAME` |
