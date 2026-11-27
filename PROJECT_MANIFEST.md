# Project Manifest — KIM

This manifest documents all primary components included in the KIM submission package.

## Root Directory
- **`Makefile`**: Unified project orchestrator (`make build`, `make run`, `make test`, `make code`, `make clean`).
- **`README.md`**: Complete user and evaluator guide.
- **`setup.sh`**: Automatic environment verification and dependency installation script.
- **`run_kim.sh`**: One-click launcher script managing QEMU background execution and the native desktop GUI.
- **`requirements.txt`**: Python dependencies specification (`PySide6>=6.5.0`).
- **`LICENSE`**: Open source MIT license for the project and underlying xv6 operating system.
- **`PROJECT_MANIFEST.md`**: Complete inventory of files included in the package.

## `xv6/` (Kernel & Operating System)
- **`kbd.c`**: Modified keyboard driver implementing IRQ1 interrupt service routine, scan-code decoding, bit-7 make/break detection, and ring buffer recording.
- **`kim_serial.c`**: Custom COM2 serial driver (I/O port 0x2F8) streaming telemetry lines atomically under spinlock synchronization.
- **`kbdstats.h`**: Data definitions for keyboard event telemetry, ring buffer structures, and hardware counters.
- **`trap.c`**: IDT trap dispatcher handling Vector 33 (`T_IRQ0 + IRQ_KBD`), capturing interrupted instruction pointer (`tf->eip`), and managing Local APIC EOI.
- **`proc.c`**: Kernel process management; includes `kim_send_proclist()` streaming the process table (`ptable.proc`).
- **`workload.c`**: User-space background computation process used to demonstrate live process preemption and uninterrupted continuation.
- **`init.c`**: Initial user process modified to launch the background workload process on boot.
- **`kim.c`**: Standalone in-kernel user program providing interactive interrupt statistics in the xv6 terminal.
- **`main.c`**: Kernel bootstrap sequence initializing memory, devices, and KIM serial telemetry.
- **`sysproc.c` / `syscall.c` / `syscall.h` / `user.h` / `usys.S`**: Kernel system call additions for workload progress reporting.
- **`trapasm.S`**: Assembly stubs (`alltraps`, `trapret`) for register context save and `iret` restoration.
- **`vectors.pl`**: Perl generator creating interrupt vector jump stubs including Vector 33.

## `gui/` (Desktop Application)
- **`kim_gui.py`**: Standalone native PySide6 desktop GUI implementing the 2-row 13-stage execution flow visualization, 3D mechanical keycap, live process table, and interruption timeline.

## `scripts/` (Utilities)
- **`show_kernel_code.sh`**: Interactive shell utility displaying the 5 core kernel implementation sections with syntax highlighting and line numbers.
- **`clean.sh`**: Cleanup utility removing object files, disk images, socket files, and logs.

## `docs/` (Technical Documentation)
- **`architecture.md`**: Complete hardware and software architecture specification.
- **`implementation.md`**: Kernel modifications, protocols, and data structures.
- **`testing.md`**: Test methodology and automated test case breakdown.

## `tests/` (Automated Test Suite)
- **`test_qemu.sh`**: End-to-end 32-test automated integration test suite validating kernel build, QEMU boot, QMP injection, and telemetry.
