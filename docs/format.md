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
| 0x0000 to 0x3CFF | Application events |
| 0x3D00 to 0x3DFF | Reserved |
| 0x3E00 to 0x3FEF | Interrupts, 0x3E00 plus the exception number |
| 0x3FF0 to 0x3FFE | Reserved |
| 0x3FFF | Control records |

A control record of kind 0 reports lost events. Its value is the number of
events dropped since the previous record. A value of 65535 means 65535 or more.
The timestamp is that of the next event.

A 32-bit sample takes two consecutive records with the same timestamp. The first
is a control record of kind 3 with the upper 16 bits. The second is a value
record with the ID and the lower 16 bits.

Control records of kinds 1 and 2 are reserved. The converter skips them.

## Capture file

A `.ftr` file starts with a line of JSON.

| Key | Content |
| --- | --- |
| `type` | `flextrace capture`, the first key in the file |
| `format` | Version of the capture format, 2. Version 1 has no 32-bit samples. |
| `flextrace` | Version of the tool that wrote the file |
| `clock_hz` | Frequency of the timestamps in Hz |
| `events` | List of objects with `id`, `name`, `unit` and `scale` |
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

## Trace settings

The global symbol `ftr_info` holds three little-endian 32-bit words. `ftr_init`
writes them before the RTT control block becomes valid.

| Word | Content |
| --- | --- |
| 0 | `FTRI` in ASCII |
| 1 | Format version, 2. Version 1 has no 32-bit samples. |
| 2 | Frequency of the timestamps in Hz |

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
