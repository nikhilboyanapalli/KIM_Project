# KIM Implementation Details

## 1. Kernel Components Modified
- **`kbd.c`**: Implements `kim_record_event()` with atomic spinlock protection, records interrupted process PID/name, decodes make/break codes, and calls `kim_serial_event()`.
- **`kim_serial.c`**: Custom COM2 driver on I/O port 0x2F8. Implements serialized atomic line streaming for `PROC:`, `PLIST:`, and `KIM:` messages under `com2_lock`.
- **`kbdstats.h`**: Data structures for `struct kbdstats` and `struct kbdevent` circular ring buffer.
- **`trap.c`**: Intercepts Vector 33 (`T_IRQ0 + IRQ_KBD`), records interrupted `tf->eip`, emits stage transition telemetry, and calls `lapiceoi()`.
- **`proc.c`**: Implements `kim_send_proclist()`, scanning `ptable.proc` and streaming active process states (`RUNNING`, `SLEEPING`, `RUNNABLE`, `ZOMBIE`) over COM2 at 5Hz.
- **`main.c`**: Initializes COM2 serial telemetry port and KIM subsystems at boot.
- **`workload.c`**: Background CPU-bound computation process running in user space (Ring 3), continuously calculating and reporting execution cycles.
- **`init.c`**: Automatically forks and execs `workload` on system boot.

## 2. Telemetry Protocol Specifications
1. **`PROC:pid=N,name=S,state=S,progress=N,ticks=N`**
   - High-frequency process workload execution counter stream.
2. **`PLIST:cur=PID,ticks=N|PID,name,state,progress|...`**
   - Atomic process table snapshot showing all active xv6 tasks.
3. **`KIM:stage=N,seq=N,irq=N,press=N,rel=N,sc=HEX,key=C,evt=N,pid=N,name=S,state=S,progress=N,eip=HEX,scbytes=N,unrec=N`**
   - Comprehensive event record emitted on key press/release.
