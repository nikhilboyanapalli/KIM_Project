// workload.c -- KIM Background Workload Process
//
// A genuine CPU-bound process running continuously inside xv6.
// Performs real primality testing and periodically reports
// its verified progress counter to the kernel via workload_progress().
//
// This demonstrates:
//   1. A process actively executing CPU instructions
//   2. Receiving an IRQ1 hardware keyboard interrupt
//   3. Interrupt handler saving context, servicing IRQ1, sending EOI
//   4. Interrupt return (iret) resuming this process at the exact instruction
//   5. Process continuation confirmed by progressing execution counter

#include "types.h"
#include "stat.h"
#include "user.h"

static int
is_prime(uint n)
{
  uint i;
  if(n < 2) return 0;
  if(n == 2) return 1;
  if(n % 2 == 0) return 0;
  for(i = 3; i * i <= n; i += 2){
    if(n % i == 0)
      return 0;
  }
  return 1;
}

int
main(int argc, char *argv[])
{
  uint n = 2;
  int primes_found = 0;
  int iters = 0;

  // Initial report: registers PID and begins tracking
  workload_progress(0);

  for(;;){
    if(is_prime(n)){
      primes_found++;
    }
    n++;
    iters++;

    // Report verified progress every 200 numbers tested
    // Rate-limiting in the kernel ensures smooth ~15Hz telemetry
    if((iters % 200) == 0){
      workload_progress(primes_found);
    }
  }

  exit();
}
