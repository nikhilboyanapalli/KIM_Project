// kbdstats.h -- shared between kernel and user space
//
// This header defines the kbdstats structure that is filled
// in by the kernel and copied to user space via the
// getkbdstats() system call.
//
// Rule: keep this file simple -- plain C, no kernel-only types.

#ifndef _KBDSTATS_H_
#define _KBDSTATS_H_

#define KIM_HISTORY_SIZE 16

// Event types
#define KIM_EVT_PRESS    1
#define KIM_EVT_RELEASE  0

struct kbdevent {
  char key;        // Decoded character  ('A', 'B', '\n', etc.)
  int  type;       // 1 = PRESSED,  0 = RELEASED
  int  scancode;   // Raw hardware scan-code byte
};

struct kbdstats {
  int  total_irq;        // Total IRQ1 hardware interrupts counted
  int  total_press;      // Total key presses (decoded characters)
  int  total_release;    // Total key releases detected
  int  total_recognized; // Press events that produced a character
  int  total_unrecognized; // Scan codes that did not decode
  int  total_scancodes;  // Total raw scan-code bytes read from port 0x60
  char last_key;         // Most recently pressed character
  int  last_scancode;    // Scan code of the most recent key press
  int  last_event_type;  // 1=press, 0=release for the latest event

  // Interrupt flow stage tracking
  int  flow_stage;       // Current interrupt flow stage (0=idle)
  int  flow_seq;         // Sequence number (increments each IRQ1)

  // Process that was interrupted by IRQ1
  int  interrupted_pid;      // PID of process running when IRQ1 hit
  char interrupted_name[16]; // Name of that process
  int  interrupted_progress; // Workload progress when interrupted
  uint interrupted_eip;      // Instruction pointer where interrupted

  // Live workload execution monitoring
  int  workload_pid;         // PID of active workload process
  char workload_name[16];    // Name of workload process
  int  workload_progress;    // Verified progress counter (e.g. primes found)
  int  workload_ticks;       // System ticks at last progress update

  struct kbdevent history[KIM_HISTORY_SIZE];
  int history_count;     // Valid entries in history (0 to 16)
  int history_next;      // Internal ring-buffer write index
};

// Interrupt flow stages (for visualization of the complete 13-stage cycle)
#define KIM_STAGE_IDLE            0
#define KIM_STAGE_KBD_INPUT       1   // 1. User Physical Key Press
#define KIM_STAGE_8042_CTRL       2   // 2. Emulated 8042 Controller Receives Input
#define KIM_STAGE_IRQ1_GEN        3   // 3. Hardware IRQ1 Asserted
#define KIM_STAGE_IOAPIC_ROUTE    4   // 4. IOAPIC / Interrupt Controller Routes to Vector 33
#define KIM_STAGE_CPU_ENTRY       5   // 5. CPU Interrupt Entry & IDT Lookup
#define KIM_STAGE_CONTEXT_SAVE    6   // 6. Context Preserved (alltraps in trapasm.S)
#define KIM_STAGE_DISPATCHER      7   // 7. Interrupt Dispatcher (trap() in trap.c)
#define KIM_STAGE_ISR_RUNNING     8   // 8. Keyboard ISR (kbdintr() in kbd.c)
#define KIM_STAGE_SCANCODE_READ   9   // 9. Scan Code Read (inb(0x60))
#define KIM_STAGE_KEY_DECODED     10  // 10. Key Decoded (kbdgetc() / keymap)
#define KIM_STAGE_EOI_SENT        11  // 11. Interrupt Acknowledgment (lapiceoi())
#define KIM_STAGE_CONTEXT_RESTORE 12  // 12. Context Restored (trapret / popal in trapasm.S)
#define KIM_STAGE_PROCESS_RESUME  13  // 13. Original Process Resumed (iret)

#endif // _KBDSTATS_H_
