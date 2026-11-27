#include "types.h"
#include "defs.h"
#include "param.h"
#include "memlayout.h"
#include "mmu.h"
#include "proc.h"
#include "x86.h"
#include "traps.h"
#include "spinlock.h"
#include "kbdstats.h"

// Interrupt descriptor table (shared by all CPUs).
struct gatedesc idt[256];
extern uint vectors[];  // in vectors.S: array of 256 entry pointers
struct spinlock tickslock;
uint ticks;

// KIM: external stats for telemetry flow tracking
extern struct kbdstats kim_stats;
extern struct spinlock kim_lock;

void
tvinit(void)
{
  int i;

  for(i = 0; i < 256; i++)
    SETGATE(idt[i], 0, SEG_KCODE<<3, vectors[i], 0);
  SETGATE(idt[T_SYSCALL], 1, SEG_KCODE<<3, vectors[T_SYSCALL], DPL_USER);

  initlock(&tickslock, "time");
}

void
idtinit(void)
{
  lidt(idt, sizeof(idt));
}

//PAGEBREAK: 41
void
trap(struct trapframe *tf)
{
  if(tf->trapno == T_SYSCALL){
    if(myproc()->killed)
      exit();
    myproc()->tf = tf;
    syscall();
    if(myproc()->killed)
      exit();
    return;
  }

  switch(tf->trapno){
  case T_IRQ0 + IRQ_TIMER:
    if(cpuid() == 0){
      acquire(&tickslock);
      ticks++;
      wakeup(&ticks);
      release(&tickslock);
      kim_send_proclist();
    }
    lapiceoi();
    break;
  case T_IRQ0 + IRQ_IDE:
    ideintr();
    lapiceoi();
    break;
  case T_IRQ0 + IRQ_IDE+1:
    // Bochs generates spurious IDE1 interrupts.
    break;
  case T_IRQ0 + IRQ_KBD:
    // KIM: Save interrupted instruction pointer
    acquire(&kim_lock);
    kim_stats.interrupted_eip = tf->eip;
    release(&kim_lock);

    // KIM: Stages 5, 6, 7:
    //   Stage 5 - CPU has entered interrupt path via IDT[33]
    //   Stage 6 - Context saved by alltraps (trapasm.S)
    //   Stage 7 - trap() dispatcher matched T_IRQ0 + IRQ_KBD
    kim_serial_stage(KIM_STAGE_CPU_ENTRY, kim_stats.flow_seq + 1);
    kim_serial_stage(KIM_STAGE_CONTEXT_SAVE, kim_stats.flow_seq + 1);
    kim_serial_stage(KIM_STAGE_DISPATCHER, kim_stats.flow_seq + 1);

    // Call the keyboard interrupt handler (executes Stage 8, 9, 10)
    kbdintr();

    // KIM: Stage 11 - Send EOI to LAPIC
    acquire(&kim_lock);
    kim_stats.flow_stage = KIM_STAGE_EOI_SENT;
    release(&kim_lock);
    kim_serial_stage(KIM_STAGE_EOI_SENT, kim_stats.flow_seq);

    lapiceoi();

    // KIM: Stage 12, 13 - Context restore & process resume
    //   trapret in trapasm.S: popal, iret
    kim_serial_stage(KIM_STAGE_CONTEXT_RESTORE, kim_stats.flow_seq);
    kim_serial_stage(KIM_STAGE_PROCESS_RESUME, kim_stats.flow_seq);

    acquire(&kim_lock);
    kim_stats.flow_stage = KIM_STAGE_IDLE;
    release(&kim_lock);
    break;
  case T_IRQ0 + IRQ_COM1:
    uartintr();
    lapiceoi();
    break;
  case T_IRQ0 + 7:
  case T_IRQ0 + IRQ_SPURIOUS:
    cprintf("cpu%d: spurious interrupt at %x:%x\n",
            cpuid(), tf->cs, tf->eip);
    lapiceoi();
    break;

  //PAGEBREAK: 13
  default:
    if(myproc() == 0 || (tf->cs&3) == 0){
      // In kernel, it must be our mistake.
      cprintf("unexpected trap %d from cpu %d eip %x (cr2=0x%x)\n",
              tf->trapno, cpuid(), tf->eip, rcr2());
      panic("trap");
    }
    // In user space, assume process misbehaved.
    cprintf("pid %d %s: trap %d err %d on cpu %d "
            "eip 0x%x addr 0x%x--kill proc\n",
            myproc()->pid, myproc()->name, tf->trapno,
            tf->err, cpuid(), tf->eip, rcr2());
    myproc()->killed = 1;
  }

  // Force process exit if it has been killed and is in user space.
  // (If it is still executing in the kernel, let it keep running
  // until it gets to the regular system call return.)
  if(myproc() && myproc()->killed && (tf->cs&3) == DPL_USER)
    exit();

  // Force process to give up CPU on clock tick.
  // If interrupts were on while locks held, would need to check nlock.
  if(myproc() && myproc()->state == RUNNING &&
     tf->trapno == T_IRQ0+IRQ_TIMER)
    yield();

  // Check if the process has been killed since we yielded
  if(myproc() && myproc()->killed && (tf->cs&3) == DPL_USER)
    exit();
}
