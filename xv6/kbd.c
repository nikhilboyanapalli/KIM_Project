#include "types.h"
#include "x86.h"
#include "defs.h"
#include "kbd.h"
#include "param.h"
#include "spinlock.h"
#include "mmu.h"
#include "proc.h"
#include "kbdstats.h"

// ============================================================
// KIM - Keyboard Interrupt Monitor
// Kernel-level keyboard interrupt statistics & telemetry
//
// HOW IT WORKS:
//   Every time a key is pressed or released, the keyboard
//   hardware sends an interrupt signal (IRQ1) to the CPU.
//   The CPU calls kbdintr() below. We count those calls,
//   decode what key was pressed or released, record events
//   in a ring buffer, and emit structured telemetry to COM2
//   for the external GUI to consume.
//
// INTERRUPT FLOW STAGES:
//   1 = IRQ_RECEIVED    - Hardware interrupt arrived
//   2 = CPU_ENTRY       - CPU entered interrupt handler
//   3 = CONTEXT_SAVE    - Registers saved (by trapasm.S)
//   4 = ISR_RUNNING     - Interrupt service routine executing
//   5 = SCANCODE_READ   - Scan code read from port 0x60
//   6 = KEY_DECODED     - Scan code decoded to character
//   7 = EOI_SENT        - End-of-interrupt sent to LAPIC
//   8 = ISR_DONE        - ISR finished
//   9 = CONTEXT_RESTORE - Registers being restored
//  10 = PROCESS_RESUME  - Original process resuming
// ============================================================

// The single global stats instance -- lives in kernel memory
struct kbdstats kim_stats;

// Spinlock so the interrupt handler and system-call handler
// never corrupt the stats at the same time
struct spinlock kim_lock;

// kiminit() -- called once at kernel boot from main.c
void
kiminit(void)
{
  initlock(&kim_lock, "kim");
  // kim_stats is zeroed automatically (global variable)
}

// kim_record_event() -- add one event to the ring buffer.
// MUST be called with kim_lock held.
static void
kim_record_event(char key, int type, int scancode)
{
  int idx;
  idx = kim_stats.history_next % KIM_HISTORY_SIZE;
  kim_stats.history[idx].key      = key;
  kim_stats.history[idx].type     = type;
  kim_stats.history[idx].scancode = scancode;
  kim_stats.history_next++;
  if(kim_stats.history_count < KIM_HISTORY_SIZE)
    kim_stats.history_count++;
}

// Helper: get the name of the character for special keys
static char
normalize_key(char c)
{
  if(c >= 'a' && c <= 'z')
    return c - 'a' + 'A';
  return c;
}

// ============================================================
// kbdgetc() -- read one scan code from the keyboard hardware
// and decode it into a character.
// This is called from kbdintr() on every IRQ1.
// We added KIM stat tracking here with minimal changes.
// ============================================================
int
kbdgetc(void)
{
  static uint shift;
  static uchar *charcode[4] = {
    normalmap, shiftmap, ctlmap, ctlmap
  };
  uint st, data, c;

  st = inb(KBSTATP);
  if((st & KBS_DIB) == 0)
    return -1;
  data = inb(KBDATAP);  // Read the raw scan code from hardware

  // KIM: count every raw scan-code byte
  acquire(&kim_lock);
  kim_stats.total_scancodes++;
  kim_stats.flow_stage = KIM_STAGE_SCANCODE_READ;
  release(&kim_lock);

  // Emit telemetry: scancode read stage
  kim_serial_stage(KIM_STAGE_SCANCODE_READ, kim_stats.flow_seq);

  if(data == 0xE0){
    // E0 prefix: next byte is an extended key code
    shift |= E0ESC;
    return 0;
  } else if(data & 0x80){
    // Bit 7 set means KEY RELEASED (break code)
    int raw = data;
    data = (shift & E0ESC ? data : data & 0x7F);
    shift &= ~(shiftcode[data] | E0ESC);

    // Decode which key was released using normalmap
    uchar relc = normalmap[data];
    char nkey = normalize_key((char)relc);
    if(relc == NO)
      nkey = '?';

    // KIM: count the release event
    acquire(&kim_lock);
    kim_stats.total_release++;
    kim_stats.last_event_type = KIM_EVT_RELEASE;
    kim_stats.flow_stage = KIM_STAGE_KEY_DECODED;
    kim_record_event(nkey, KIM_EVT_RELEASE, raw);
    release(&kim_lock);

    // Emit full telemetry for release event
    kim_serial_event(KIM_STAGE_KEY_DECODED, kim_stats.flow_seq,
                     kim_stats.total_irq, kim_stats.total_press,
                     kim_stats.total_release, raw, nkey,
                     KIM_EVT_RELEASE, kim_stats.interrupted_pid,
                     kim_stats.interrupted_name,
                     "RUNNING",
                     kim_stats.interrupted_progress,
                     kim_stats.interrupted_eip,
                     kim_stats.total_scancodes,
                     kim_stats.total_unrecognized);

    return 0;
  } else if(shift & E0ESC){
    // Extended key: set bit 7 so table lookup works
    data |= 0x80;
    shift &= ~E0ESC;
  }

  // Decode the scan code into a character using the key maps
  shift |= shiftcode[data];
  shift ^= togglecode[data];
  c = charcode[shift & (CTL | SHIFT)][data];
  if(shift & CAPSLOCK){
    if('a' <= c && c <= 'z')
      c += 'A' - 'a';
    else if('A' <= c && c <= 'Z')
      c += 'a' - 'A';
  }

  // KIM: if the scan code decoded to a real character, count a press
  if(c != 0 && c != NO){
    char keych = normalize_key((char)c);

    acquire(&kim_lock);
    kim_stats.total_press++;
    kim_stats.total_recognized++;
    kim_stats.last_key      = keych;
    kim_stats.last_scancode = (int)data;
    kim_stats.last_event_type = KIM_EVT_PRESS;
    kim_stats.flow_stage = KIM_STAGE_KEY_DECODED;
    kim_record_event(keych, KIM_EVT_PRESS, (int)data);
    release(&kim_lock);

    // Emit full telemetry for press event
    kim_serial_event(KIM_STAGE_KEY_DECODED, kim_stats.flow_seq,
                     kim_stats.total_irq, kim_stats.total_press,
                     kim_stats.total_release, (int)data, keych,
                     KIM_EVT_PRESS, kim_stats.interrupted_pid,
                     kim_stats.interrupted_name,
                     "RUNNING",
                     kim_stats.interrupted_progress,
                     kim_stats.interrupted_eip,
                     kim_stats.total_scancodes,
                     kim_stats.total_unrecognized);
  } else {
    // Unrecognized scan code
    acquire(&kim_lock);
    kim_stats.total_unrecognized++;
    kim_stats.flow_stage = KIM_STAGE_KEY_DECODED;
    release(&kim_lock);
  }

  return c;
}

// getkbdstats() -- declared in defs.h, called by sys_getkbdstats in sysproc.c
// Copies the current kim_stats into a temporary buffer, returned via *out.
// sysproc.c then uses copyout() to send it to user space.
int
getkbdstats(void *out)
{
  struct kbdstats *dst = (struct kbdstats *)out;

  acquire(&kim_lock);
  *dst = kim_stats;
  release(&kim_lock);
  return 0;
}

// kim_dump() -- called directly from interrupt context when Ctrl+K is pressed.
// This is the active kernel-level handler demonstration.
void
kim_dump(void)
{
  char buf[2];
  acquire(&kim_lock);
  cprintf("\n[KIM KERNEL INTERRUPT HANDLER (Ctrl+K)]\n");
  cprintf("  Total IRQ1 Interrupts : %d\n", kim_stats.total_irq);
  cprintf("  Total Scan-Code Bytes : %d\n", kim_stats.total_scancodes);
  cprintf("  Total Key Presses     : %d\n", kim_stats.total_press);
  cprintf("  Total Key Releases    : %d\n", kim_stats.total_release);
  cprintf("  Recognized Events     : %d\n", kim_stats.total_recognized);
  cprintf("  Unrecognized Codes    : %d\n", kim_stats.total_unrecognized);
  cprintf("  Latest Scan Code      : 0x%x\n", kim_stats.last_scancode);
  if(kim_stats.last_key >= 32 && kim_stats.last_key <= 126){
    buf[0] = kim_stats.last_key;
    buf[1] = 0;
    cprintf("  Latest Key Character  : %s\n", buf);
  }
  cprintf("---------------------------------------\n$ ");
  release(&kim_lock);
}

// kbdintr() -- called by trap.c every time IRQ1 fires.
// IRQ1 is the hardware keyboard interrupt line.
void
kbdintr(void)
{
  struct proc *p;

  // KIM: Stage 4 - ISR is now running
  // Record which process was interrupted
  p = myproc();
  acquire(&kim_lock);
  kim_stats.total_irq++;
  kim_stats.flow_seq++;
  kim_stats.flow_stage = KIM_STAGE_ISR_RUNNING;
  if(p){
    kim_stats.interrupted_pid = p->pid;
    safestrcpy(kim_stats.interrupted_name, p->name, 16);
  } else {
    kim_stats.interrupted_pid = 0;
    kim_stats.interrupted_name[0] = 0;
  }
  kim_stats.interrupted_progress = kim_stats.workload_progress;
  release(&kim_lock);

  // Emit telemetry: ISR running
  kim_serial_stage(KIM_STAGE_ISR_RUNNING, kim_stats.flow_seq);

  // Pass to the console input handler (original behaviour preserved)
  // This calls kbdgetc() which reads scan codes and decodes keys
  consoleintr(kbdgetc);
}

// set_workload_progress() -- called by sys_workload_progress
// Records verified workload progress counter in kernel stats and
// streams live process execution telemetry to COM2 for the GUI.
int
set_workload_progress(int val)
{
  static uint last_report_ticks = 0;
  struct proc *p = myproc();
  uint now;

  acquire(&kim_lock);
  if(p){
    kim_stats.workload_pid = p->pid;
    safestrcpy(kim_stats.workload_name, p->name, 16);
  }
  kim_stats.workload_progress = val;
  kim_stats.workload_ticks = ticks;
  now = ticks;
  release(&kim_lock);

  // Rate-limit serial telemetry to ~15 Hz (every 6 ticks = 60ms)
  // to avoid serial buffer overflow while keeping display responsive
  if(now - last_report_ticks >= 6 || last_report_ticks == 0){
    last_report_ticks = now;
    kim_serial_proc(p ? p->pid : 0,
                    p ? p->name : "none",
                    "RUNNING",
                    val,
                    now);
  }
  return 0;
}
