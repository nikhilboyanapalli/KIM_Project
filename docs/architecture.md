# KIM Architecture Specification

## 1. System Overview
KIM (Keyboard Interrupt Monitor) demonstrates hardware keyboard interrupt handling (IRQ1) within the MIT xv6 x86 operating system and provides real-time telemetry streaming to a native PySide6 desktop GUI.

## 2. 13-Stage Interrupt Pipeline
1. **User Input**: Physical keypress in GUI or terminal.
2. **8042 Controller**: QEMU emulates the Intel 8042 PS/2 controller receiving scan codes.
3. **IRQ1 Assertion**: Line 1 asserted by keyboard controller.
4. **IOAPIC Routing**: Intel 82093AA IOAPIC maps IRQ1 to Vector 33.
5. **CPU Entry**: x86 CPU enters via IDT[33] through vectors.S.
6. **Context Save**: alltraps in trapasm.S saves registers (pushal, ds, es, fs, gs).
7. **Trap Dispatcher**: trap() in trap.c matches T_IRQ0 + IRQ_KBD.
8. **Keyboard ISR**: kbdintr() in kbd.c records interrupted PID & EIP.
9. **Port 0x60 Read**: kbdgetc() reads scan code via inb(0x60).
10. **Key Decode**: normalmap/shiftmap decode make/break events.
11. **LAPIC EOI**: lapiceoi() acknowledges interrupt to Local APIC.
12. **Context Restore**: trapret in trapasm.S restores registers (popal).
13. **Process Resume**: iret returns to original process in the same quantum.

## 3. Communication Bridge
- **QMP (QEMU Machine Protocol)**: UNIX domain socket (`/tmp/kim_qmp.sock`) for injecting physical key events into the virtual 8042 controller.
- **COM2 Telemetry**: Dedicated serial channel at I/O port 0x2F8 (`/tmp/kim_telemetry.sock`) streaming atomic PROC, PLIST, and KIM lines at 15Hz without interrupting console I/O on COM1.
