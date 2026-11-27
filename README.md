# KIM — Advanced Keyboard Interrupt Handler & Real-Time OS Visualization System

An Operating Systems Demonstration System built on MIT xv6 (x86) and PySide6 (Qt6).

---

## 1. Project Overview

KIM (Keyboard Interrupt Monitor) demonstrates how hardware keyboard interrupts (**IRQ1**) travel from physical hardware through the interrupt controller and CPU IDT into the operating system kernel, and return safely to the interrupted user process without preemption.

### Key Capabilities
- **Genuine xv6 Kernel Instrumentation**: Hardware interrupt counts, make/break scan codes, and interrupted program counters (`tf->eip`) are captured directly in kernel space.
- **Continuous Background Workload**: A dedicated user process (`workload`) computes continually in xv6, demonstrating real interruption and instant resumption via `iret` in the exact same quantum.
- **Two-Row Sequential Execution Cycle**: An animated 13-stage pipeline detailing the exact hardware and kernel path from keystroke to resumption.
- **Live Process Table (`ptable.proc`)**: Real-time snapshot of all xv6 kernel processes (`init`, `workload`, `sh`), their execution states, and CPU roles.
- **Prominent 3D Keycap & Hardware Detector**: Visual mechanical key deflection with hex scan code chips and make/break status.

---

## 2. Directory Structure

```text
KIM_Project/
├── Makefile                # Root orchestrator: make build, make run, make test, make clean
├── README.md               # User & Evaluator Guide
├── PROJECT_MANIFEST.md     # Detailed inventory of included files
├── LICENSE                 # MIT License (covers KIM and MIT xv6)
├── requirements.txt        # Python dependencies (PySide6)
├── setup.sh                # Automated prerequisite checker and installer
├── run_kim.sh              # Single-command launcher script
│
├── xv6/                    # MIT xv6 Operating System Source Code
│   ├── kbd.c               # Modified keyboard ISR and scan-code decoder
│   ├── kim_serial.c        # COM2 serial driver for telemetry streaming
│   ├── kbdstats.h          # Telemetry and ring buffer definitions
│   ├── trap.c              # Vector 33 trap routing & Local APIC EOI
│   ├── proc.c              # Process table streaming (kim_send_proclist)
│   ├── workload.c          # User-space background compute process
│   └── ...                 # Full xv6 kernel & user utilities
│
├── gui/                    # Native Desktop Application
│   └── kim_gui.py          # PySide6 desktop GUI monitor
│
├── scripts/                # Utility Scripts
│   ├── show_kernel_code.sh # Displays kernel source code evidence for Screenshot 6
│   └── clean.sh            # Removes compiled objects, images, and sockets
│
├── docs/                   # Architectural & Technical Documentation
│   ├── architecture.md     # 13-stage pipeline & hardware routing
│   ├── implementation.md   # Kernel modifications and serial protocols
│   └── testing.md          # 32-test verification suite breakdown
│
└── tests/                  # Automated Verification Suite
    └── test_qemu.sh        # 32 automated integration tests
```

---

## 3. Prerequisites & Compatible Environment

- **Operating System**: Ubuntu Linux 20.04 / 22.04 / 24.04 LTS, Debian 11/12, or Windows WSL2 with WSLg.
- **Build Tools**: GCC with 32-bit multilib (`gcc-multilib`), GNU Make.
- **Emulator**: QEMU x86 (`qemu-system-x86` / `qemu-system-i386`).
- **Python**: Python 3.8+ with PySide6 (`pip3 install PySide6`).

---

## 4. Quick Start (Three Simple Steps)

### Step 1: Verify Environment
```bash
bash setup.sh
```
This script checks that `gcc`, `make`, `qemu-system-i386`, and `PySide6` are installed.

### Step 2: Build the Kernel
```bash
make build
```
*(Or `cd xv6 && make`)*

### Step 3: Run KIM
```bash
make run
```
*(Or `./run_kim.sh`)*

The script will launch QEMU in the background and open the native PySide6 desktop GUI.

---

## 5. Automated Testing (32/32 Tests)

To run the complete automated integration test suite:

```bash
make test
```
*(Or `bash tests/test_qemu.sh`)*

This verifies:
1. Kernel build and disk image generation.
2. QEMU boot and UNIX domain socket creation.
3. Live process table streaming with multiple genuine processes.
4. QMP hardware key injection for Alphabetic, Numeric, Enter, Escape, Backspace, Space, Shift, and Rapid keys.
5. Capture of interrupted process PID, name, and EIP.
6. Verified resumption of process execution after interrupts.

---

## 6. Screenshot 6: Kernel Source Code Evidence

To view the 5 critical kernel implementation sections with syntax highlighting and line numbers:

```bash
make code
```
*(Or `bash scripts/show_kernel_code.sh`)*

Displays the verified source code from `vectors.S`, `trapasm.S`, `trap.c`, `kbd.c`, and `lapic.c`.

---

## 7. Troubleshooting

- **GUI Window does not appear in WSL2**:
  Run `sudo mount -t tmpfs tmpfs /mnt/shared_memory` to fix the WSLg Weston shared memory bug, or restart WSL via Windows PowerShell with `wsl --shutdown`.
- **32-bit compilation error (`sys/cdefs.h missing`)**:
  Install multilib support: `sudo apt-get install -y gcc-multilib`.
