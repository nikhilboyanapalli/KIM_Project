// kim_serial.c -- KIM Telemetry via COM2
//
// Provides a dedicated serial output channel on COM2 (0x2F8) for
// sending structured telemetry data to the external Python GUI.
//
// COM1 (0x3F8) remains the normal xv6 console.
// COM2 is used ONLY for machine-readable telemetry.
//
// Telemetry line formats:
// 1. Process execution:
//    PROC:pid=N,name=S,state=S,progress=N,ticks=N\n
// 2. Interrupt event:
//    KIM:stage=N,seq=N,irq=N,press=N,rel=N,sc=0xXX,key=C,evt=N,pid=N,name=S,state=S,progress=N,eip=0xXX,scbytes=N,unrec=N\n
// 3. Stage transition:
//    KIM:stage=N,seq=N\n

#include "types.h"
#include "x86.h"
#include "defs.h"
#include "spinlock.h"

#define COM2    0x2f8

static int com2_present = 0;
static struct spinlock com2_lock;

// Initialize COM2 for telemetry output
// Mirrors xv6 uartinit() (uart.c) sequence exactly for QEMU compatibility.
void
kim_serial_init(void)
{
  initlock(&com2_lock, "com2");

  // Turn off the FIFO (same as uartinit for COM1)
  outb(COM2+2, 0);

  // 9600 baud, 8 data bits, 1 stop bit, parity off.
  outb(COM2+3, 0x80);       // Unlock divisor (DLAB on)
  outb(COM2+0, 115200/9600);// divisor low byte
  outb(COM2+1, 0);          // divisor high byte
  outb(COM2+3, 0x03);       // Lock divisor (DLAB off), 8N1
  outb(COM2+4, 0);          // MCR: no DTR/RTS/OUT2
  outb(COM2+1, 0x00);       // No interrupts from COM2

  uint lsr = inb(COM2+5);

  // Check if COM2 exists (0xFF means no device)
  if(lsr == 0xFF)
    return;

  com2_present = 1;

  // Acknowledge any pre-existing conditions
  inb(COM2+2);
  inb(COM2+0);
}

// Write a single character to COM2
static void
com2_putc(int c)
{
  int i;
  if(!com2_present)
    return;
  for(i = 0; i < 1000 && !(inb(COM2+5) & 0x20); i++)
    microdelay(10); // wait up to 10ms for TX buffer/FIFO ready
  outb(COM2+0, c);
}

// Write a null-terminated string to COM2
static void
com2_puts(char *s)
{
  while(*s)
    com2_putc(*s++);
}

// Write an integer as decimal to COM2
static void
com2_putnum(int n)
{
  char buf[12];
  int i = 0;
  int neg = 0;

  if(n < 0){
    neg = 1;
    n = -n;
  }
  if(n == 0){
    com2_putc('0');
    return;
  }
  while(n > 0){
    buf[i++] = '0' + (n % 10);
    n /= 10;
  }
  if(neg)
    com2_putc('-');
  while(--i >= 0)
    com2_putc(buf[i]);
}

// Write a hex number to COM2
static void
com2_puthex(uint n)
{
  static char hex[] = "0123456789abcdef";
  char buf[10];
  int i = 0;

  com2_puts("0x");
  if(n == 0){
    com2_puts("00");
    return;
  }
  while(n > 0){
    buf[i++] = hex[n & 0xf];
    n >>= 4;
  }
  if(i == 1)
    com2_putc('0');
  while(--i >= 0)
    com2_putc(buf[i]);
}

// Write live process execution telemetry
// Acquires com2_lock to ensure the full line is written atomically,
// preventing interleaving with interrupt-context telemetry writes.
void
kim_serial_proc(int pid, char *name, char *state, int progress, int ticks)
{
  if(!com2_present)
    return;

  acquire(&com2_lock);
  com2_puts("PROC:pid=");
  com2_putnum(pid);
  com2_puts(",name=");
  com2_puts((name && name[0]) ? name : "none");
  com2_puts(",state=");
  com2_puts((state && state[0]) ? state : "RUNNING");
  com2_puts(",progress=");
  com2_putnum(progress);
  com2_puts(",ticks=");
  com2_putnum(ticks);
  com2_putc('\n');
  release(&com2_lock);
}

// Send a complete interrupt event telemetry line
// Acquires com2_lock for atomic line output from interrupt context.
void
kim_serial_event(int stage, int seq, int irq, int press, int rel,
                 int scancode, char key, int evt, int pid, char *name,
                 char *state, int progress, uint eip,
                 int scbytes, int unrec)
{
  if(!com2_present)
    return;

  acquire(&com2_lock);
  com2_puts("KIM:stage="); com2_putnum(stage);
  com2_putc(',');
  com2_puts("seq="); com2_putnum(seq);
  com2_putc(',');
  com2_puts("irq="); com2_putnum(irq);
  com2_putc(',');
  com2_puts("press="); com2_putnum(press);
  com2_putc(',');
  com2_puts("rel="); com2_putnum(rel);
  com2_putc(',');
  com2_puts("sc="); com2_puthex((uint)scancode);
  com2_putc(',');
  com2_puts("key=");
  if(key == ' ')
    com2_puts("SPACE");
  else if(key == '\n')
    com2_puts("ENTER");
  else if(key == '\t')
    com2_puts("TAB");
  else if(key == '\b')
    com2_puts("BKSP");
  else if(key == 0x1b)
    com2_puts("ESC");
  else if(key == 0)
    com2_puts("NONE");
  else if(key >= 33 && key <= 126)
    com2_putc(key);
  else {
    com2_puts("x");
    com2_puthex((uchar)key);
  }
  com2_putc(',');
  com2_puts("evt="); com2_putnum(evt);
  com2_putc(',');
  com2_puts("pid="); com2_putnum(pid);
  com2_putc(',');
  com2_puts("name=");
  com2_puts((name && name[0]) ? name : "none");
  com2_putc(',');
  com2_puts("state=");
  com2_puts((state && state[0]) ? state : "RUNNING");
  com2_putc(',');
  com2_puts("progress="); com2_putnum(progress);
  com2_putc(',');
  com2_puts("eip="); com2_puthex(eip);
  com2_putc(',');
  com2_puts("scbytes="); com2_putnum(scbytes);
  com2_putc(',');
  com2_puts("unrec="); com2_putnum(unrec);
  com2_putc('\n');
  release(&com2_lock);
}

// Send a simple stage-only telemetry line (for intermediate stages)
// Acquires com2_lock for atomic line output.
void
kim_serial_stage(int stage, int seq)
{
  if(!com2_present)
    return;
  acquire(&com2_lock);
  com2_puts("KIM:stage=");
  com2_putnum(stage);
  com2_puts(",seq=");
  com2_putnum(seq);
  com2_putc('\n');
  release(&com2_lock);
}

// ────────────────────────────────────────────────────────────
// Process Table Streaming over COM2 (Atomic line: PLIST:...)
// ────────────────────────────────────────────────────────────
void
kim_serial_proclist_start(int cur_pid, int ticks)
{
  if(!com2_present)
    return;
  acquire(&com2_lock);
  com2_puts("PLIST:cur=");
  com2_putnum(cur_pid);
  com2_puts(",ticks=");
  com2_putnum(ticks);
}

void
kim_serial_proclist_entry(int pid, char *name, char *state, int progress)
{
  if(!com2_present)
    return;
  com2_putc('|');
  com2_putnum(pid);
  com2_putc(',');
  com2_puts((name && name[0]) ? name : "none");
  com2_putc(',');
  com2_puts((state && state[0]) ? state : "UNKNOWN");
  com2_putc(',');
  com2_putnum(progress);
}

void
kim_serial_proclist_end(void)
{
  if(!com2_present)
    return;
  com2_putc('\n');
  release(&com2_lock);
}
