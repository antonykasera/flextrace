# Contributing

Bug reports, fixes and new features are welcome. For a bug fix, open a pull
request with a test that fails before the fix. For a new function or a change
to the API or the trace format, open an issue first.

## Building and testing

The checks need `make`, a host C and C++ compiler, `arm-none-eabi-gcc` with
newlib, Python 3.11, Doxygen and CMake.

```sh
make
make host-test HOST_CC=clang
make docs-check
make cmake-check
```

## What a change needs

- C11 with no allocation and no new dependencies, formatted with the
  repository's `.clang-format`.
- A short Doxygen comment on public functions, and tests in `test/host/` or
  `test/tools/`.

A change to the record format updates `src/ftr.c`, `tools/flextrace/` and
`docs/format.md` in the same commit. A change that users notice gets a line
under `## Unreleased` in `CHANGELOG.md`.

Keep commits to one concern, with a subject in the form `feat: ...`,
`fix: ...`, `test: ...` or `docs: ...`.

## License

Contributions are accepted under Apache-2.0 only. By opening a pull request you
agree that your contribution is licensed under the Apache License 2.0, and that
you have the right to license it so.
