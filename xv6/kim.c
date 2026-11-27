// kim.c -- KIM Keyboard Interrupt Monitor
//
// User-space monitoring program for xv6.
// Reads live keyboard hardware interrupt statistics from the kernel
// via the getkbdstats() system call and displays an aligned dashboard.
//
// Usage:
//   kim        -- Runs live monitoring (press 'Q' to exit)
//   kim 10     -- Runs for 10 update cycles and exits

#include "types.h"
#include "stat.h"
#include "user.h"
#include "kbdstats.h"

#define DISPLAY_MAX_EVENTS 8

// Print given number of spaces
static void
pad_spaces(int count)
{
  while(count-- > 0)
    printf(1, " ");
}

// Print integer padded to a fixed column width
static void
print_num_padded(int num, int width)
{
  int temp = num;
  int digits = 0;
  if(temp <= 0)
    digits = 1;
  while(temp > 0){
    digits++;
    temp /= 10;
  }
  printf(1, "%d", num);
  pad_spaces(width - digits);
}

// Print string padded to a fixed column width
static void
print_str_padded(const char *s, int width)
{
  int len = 0;
  const char *p = s;
  while(*p++){
    len++;
  }
  printf(1, "%s", s);
  pad_spaces(width - len);
}

// Return human-readable label for keys
static char *
key_name(char c)
{
  uchar uc = (uchar)c;
  if(c == '\n')  return "ENTER";
  if(c == ' ')   return "SPACE";
  if(c == '\t')  return "TAB";
  if(c == '\b')  return "BACKSPACE";
  if(c == 0)     return "---";
  if(uc < 32 || uc > 126) return "SPECIAL";
  return 0; // printable character
}

// Render the KIM monitoring dashboard (fits inside 21 lines)
static void
print_stats(struct kbdstats *s)
{
  int i, idx, count, start_offset;
  char *name;

  // Clear screen and position cursor at top-left:
  // \f triggers VGA buffer reset in cgaputc and ANSI clear in serial
  printf(1, "\f");

  printf(1, "-----------------------------------------\n");
  printf(1, "       KIM - KEYBOARD INTERRUPT MONITOR  \n");
  printf(1, "-----------------------------------------\n");
  printf(1, "STATUS             : RUNNING\n");
  printf(1, "TOTAL IRQ1         : %d\n", s->total_irq);
  printf(1, "KEY PRESSES        : %d\n", s->total_press);
  printf(1, "KEY RELEASES       : %d\n", s->total_release);
  printf(1, "RECOGNIZED EVENTS  : %d\n", s->total_recognized);

  if(s->last_key != 0){
    name = key_name(s->last_key);
    if(name)
      printf(1, "LATEST KEY         : %s (0x%x)\n", name, s->last_scancode);
    else
      printf(1, "LATEST KEY         : %c (0x%x)\n", s->last_key, s->last_scancode);
  } else {
    printf(1, "LATEST KEY         : --- (---)\n");
  }

  printf(1, "-----------------------------------------\n");
  printf(1, "RECENT EVENTS (newest at bottom):\n");
  printf(1, "EVENT       KEY        TYPE\n");

  if(s->history_count == 0){
    printf(1, "(no keyboard events recorded yet)\n");
  } else {
    // Show up to the last DISPLAY_MAX_EVENTS events
    count = s->history_count;
    start_offset = 0;
    if(count > DISPLAY_MAX_EVENTS){
      start_offset = count - DISPLAY_MAX_EVENTS;
      count = DISPLAY_MAX_EVENTS;
    }

    int base = s->history_next - s->history_count + start_offset;
    for(i = 0; i < count; i++){
      idx = (base + i) % KIM_HISTORY_SIZE;
      name = key_name(s->history[idx].key);

      // Print EVENT index
      print_num_padded(start_offset + i + 1, 12);

      // Print KEY column
      if(name){
        print_str_padded(name, 11);
      } else if(s->history[idx].key != 0){
        char buf[2];
        buf[0] = s->history[idx].key;
        buf[1] = 0;
        print_str_padded(buf, 11);
      } else {
        print_str_padded("?", 11);
      }

      // Print TYPE column
      if(s->history[idx].type == 1)
        printf(1, "PRESSED\n");
      else
        printf(1, "RELEASED\n");
    }
  }

  printf(1, "-----------------------------------------\n");
  printf(1, "Press keys to test | Press 'Q' to quit\n");
  printf(1, "-----------------------------------------\n");
}

int
main(int argc, char *argv[])
{
  struct kbdstats stats;
  int updates = 0;
  int max_updates = 0;
  int last_irq = -1;
  int initial_presses;

  if(argc > 1){
    max_updates = atoi(argv[1]);
  }

  if(getkbdstats(&stats) < 0){
    printf(1, "kim: getkbdstats() failed\n");
    exit();
  }
  initial_presses = stats.total_press;

  while(1){
    if(getkbdstats(&stats) < 0){
      printf(1, "kim: getkbdstats() failed\n");
      exit();
    }

    // ONLY redraw the screen when a new interrupt has occurred
    // or on initial launch! This eliminates all flickering and scrolling.
    if(stats.total_irq != last_irq){
      print_stats(&stats);
      last_irq = stats.total_irq;
      updates++;

      if(max_updates > 0 && updates >= max_updates){
        break;
      }
    }

    // If 'Q' was pressed on the keyboard after kim started, exit cleanly
    if(stats.total_press > initial_presses &&
       (stats.last_key == 'Q' || stats.last_key == 'q')){
      break;
    }

    sleep(5); // poll every 50ms for snappy response to keypresses
  }

  printf(1, "\nKIM monitor stopped. Returned to shell.\n");
  exit();
}
