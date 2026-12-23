# flextrace changelog

## Unreleased

- First version: spans, marks and values in an RTT buffer, and the `flextrace convert` command to convert a capture to Chrome trace JSON.
- `FTR_NAME` and `FTR_COUNTER` keep the event names in the ELF file. `flextrace info` lists them.
- `flextrace record` records a capture through OpenOCD without a configuration file for the target. With `--open` it shows the trace in Perfetto.
- `FTR_SECTION` places the control block in a linker section.
- Cortex-M0, M0+ and M23 take timestamps from SysTick, with `ftr_tick()` called in the handler. `FTR_SYSTICK_TIME` selects it on other cores.
- With `FTR_DISABLE`, `ftr.h` builds without the rest of the library.
