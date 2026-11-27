#include "types.h"
#include "x86.h"
#include "defs.h"
#include "date.h"
#include "param.h"
#include "memlayout.h"
#include "mmu.h"
#include "proc.h"
#include "kbdstats.h"  // KIM: for struct kbdstats size in argptr()

int
sys_fork(void)
{
  return fork();
}

int
sys_exit(void)
{
  exit();
  return 0;  // not reached
}

int
sys_wait(void)
{
  return wait();
}

int
sys_kill(void)
{
  int pid;

  if(argint(0, &pid) < 0)
    return -1;
  return kill(pid);
}

int
sys_getpid(void)
{
  return myproc()->pid;
}

int
sys_sbrk(void)
{
  int addr;
  int n;

  if(argint(0, &n) < 0)
    return -1;
  addr = myproc()->sz;
  if(growproc(n) < 0)
    return -1;
  return addr;
}

int
sys_sleep(void)
{
  int n;
  uint ticks0;

  if(argint(0, &n) < 0)
    return -1;
  acquire(&tickslock);
  ticks0 = ticks;
  while(ticks - ticks0 < n){
    if(myproc()->killed){
      release(&tickslock);
      return -1;
    }
    sleep(&ticks, &tickslock);
  }
  release(&tickslock);
  return 0;
}

// return how many clock tick interrupts have occurred
// since start.
int
sys_uptime(void)
{
  uint xticks;

  acquire(&tickslock);
  xticks = ticks;
  release(&tickslock);
  return xticks;
}

// KIM: system call -- copy keyboard interrupt statistics to user space.
// getkbdstats() (in kbd.c) fills a local struct, then we use
// copyout() to safely transfer it into the user process's address space.
int
sys_getkbdstats(void)
{
  struct kbdstats tmp;
  int uaddr;

  // argint gets the user-space pointer as an integer address
  if(argint(0, &uaddr) < 0)
    return -1;

  // Fill tmp with a snapshot of the kernel stats
  getkbdstats(&tmp);

  // copyout() safely copies from kernel memory to user address space
  if(copyout(myproc()->pgdir, (uint)uaddr, &tmp, sizeof(tmp)) < 0)
    return -1;
  return 0;
}

// KIM: system call -- report workload progress counter
int
sys_workload_progress(void)
{
  int val;
  if(argint(0, &val) < 0)
    return -1;
  return set_workload_progress(val);
}
