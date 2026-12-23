# Security policy

flextrace is before 1.0. Security fixes are made against the latest release.

A security issue is a read or write outside the trace buffer, undefined
behaviour on arguments the header allows, or a capture file that makes the
`flextrace` command do more than fail. Report other faults as normal issues.

Please do not open a public issue for a security problem. Report it privately:

- On GitHub: [report a vulnerability](https://github.com/antonykasera/flextrace/security/advisories/new)
- By email: <antonykasera.dev@gmail.com>

Include the flextrace version, the target, the compiler and a small program or
capture file that shows the problem.
