# KIM Verification & Testing Guide

## 1. Automated Integration Test Suite (32 Tests)
The test suite in `tests/test_qemu.sh` executes end-to-end integration testing across 4 test groups:

1. **Build Verification (5 Tests)**:
   - Verifies `kernel`, `fs.img`, `xv6.img`, `_kim`, and `_workload` build artifacts exist.
2. **QEMU Boot & Socket Creation (2 Tests)**:
   - Validates creation of QMP control socket and COM2 telemetry socket.
3. **QMP Injection, Telemetry & Key Event Handling (23 Tests)**:
   - QMP handshake and capabilities.
   - Background workload active telemetry stream (`PROC:`).
   - Real process table streaming (`PLIST:`) with multiple processes (`init`, `workload`, `sh`).
   - Single key press (A) and release (Break code bit-7 detection).
   - Numeric key ('5'), Enter key, Escape key, Backspace, Space, and Shift modifier.
   - Rapid key sequence execution and IRQ counter validation (>5).
   - Interrupted workload process PID, name, and EIP capture.
   - Verified process execution continuation after interrupts.
4. **GUI Verification (2 Tests)**:
   - Python AST syntax validity check.
   - PySide6 importability check.

## 2. Running Tests
```bash
make test
# Or directly:
bash tests/test_qemu.sh
```
All 32 tests must pass (`32 passed / 0 failed / 32 total`).
