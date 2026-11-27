#!/bin/bash
# ============================================================
# KIM — Screenshot 6: Kernel Implementation Code Display
# Prints the 5 verified xv6 kernel interrupt stages with
# exact line numbers and color-coded headers for presentation.
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -d "$SCRIPT_DIR/../xv6" ]; then
    XV6_DIR="$SCRIPT_DIR/../xv6"
elif [ -d "$SCRIPT_DIR/xv6" ]; then
    XV6_DIR="$SCRIPT_DIR/xv6"
elif [ -d "$SCRIPT_DIR/xv6-public" ]; then
    XV6_DIR="$SCRIPT_DIR/xv6-public"
else
    XV6_DIR="$SCRIPT_DIR"
fi
cd "$XV6_DIR"

CYAN='\033[0;36m'
GOLD='\033[1;33m'
GREEN='\033[0;32m'
BLUE='\033[1;34m'
PURPLE='\033[0;35m'
BOLD='\033[1m'
NC='\033[0m'

clear 2>/dev/null || true
echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
echo -e "${BOLD} KIM — Screenshot 6: Interrupt Handler & xv6 Kernel Implementation${NC}"
echo -e "${CYAN} Verified Source Evidence: vectors.S, trapasm.S, trap.c, kbd.c, lapic.c${NC}"
echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
echo ""

# ────────────────────────────────────────────────────────────
# 1. INTERRUPT ENTRY & DISPATCHING
# ────────────────────────────────────────────────────────────
echo -e "${BLUE}┌── [1] INTERRUPT VECTOR 33 & DISPATCHING ─────────────────────────────────────────${NC}"
echo -e "${BLUE}│   Files: vectors.S (lines 162-166)  |  trapasm.S (lines 4-21)  |  trap.c (lines 72-87)${NC}"
echo -e "${BLUE}└──────────────────────────────────────────────────────────────────────────────────${NC}"
echo -e "${PURPLE}/* vectors.S — CPU Interrupt Vector 33 Entry Stub */${NC}"
if [ -f "vectors.S" ]; then
    sed -n '162,166p' vectors.S | nl -ba -v 162
else
    echo "  (vectors.S will be generated automatically during make)"
fi
echo ""
echo -e "${PURPLE}/* trapasm.S — Context Preservation (pushal, segment registers) */${NC}"
sed -n '4,22p' trapasm.S | nl -ba -v 4
echo ""
echo -e "${PURPLE}/* trap.c — Interrupt Dispatcher routing Vector 33 to kbdintr() */${NC}"
sed -n '72,87p' trap.c | nl -ba -v 72
echo ""

# ────────────────────────────────────────────────────────────
# 2. KEYBOARD INTERRUPT HANDLING (ISR)
# ────────────────────────────────────────────────────────────
echo -e "${GREEN}┌── [2] KEYBOARD INTERRUPT SERVICE ROUTINE (ISR) ──────────────────────────────────${NC}"
echo -e "${GREEN}│   File: kbd.c (lines 235-257)${NC}"
echo -e "${GREEN}└──────────────────────────────────────────────────────────────────────────────────${NC}"
echo -e "${PURPLE}/* kbd.c: kbdintr() — Called on hardware IRQ1 */${NC}"
sed -n '235,257p' kbd.c | nl -ba -v 235
echo ""

# ────────────────────────────────────────────────────────────
# 3. SCAN-CODE READING & KEYBOARD DECODING
# ────────────────────────────────────────────────────────────
echo -e "${GOLD}┌── [3] SCAN-CODE READING & MAKE/BREAK DECODING ───────────────────────────────────${NC}"
echo -e "${GOLD}│   File: kbd.c (lines 80-128)${NC}"
echo -e "${GOLD}└──────────────────────────────────────────────────────────────────────────────────${NC}"
echo -e "${PURPLE}/* kbd.c: kbdgetc() — inb(0x60), make/break bit 7 detection & normalmap lookup */${NC}"
sed -n '80,128p' kbd.c | nl -ba -v 80
echo ""

# ────────────────────────────────────────────────────────────
# 4. EVENT RECORDING (KERNEL RING BUFFER)
# ────────────────────────────────────────────────────────────
echo -e "${CYAN}┌── [4] EVENT RECORDING IN KERNEL RING BUFFER ─────────────────────────────────────${NC}"
echo -e "${CYAN}│   File: kbd.c (lines 48-65)  |  kbdstats.h${NC}"
echo -e "${CYAN}└──────────────────────────────────────────────────────────────────────────────────${NC}"
echo -e "${PURPLE}/* kbd.c: kim_record_event() — Atomic event storage under kim_lock */${NC}"
sed -n '48,65p' kbd.c | nl -ba -v 48
echo ""

# ────────────────────────────────────────────────────────────
# 5. INTERRUPT ACKNOWLEDGMENT & RESUMPTION
# ────────────────────────────────────────────────────────────
echo -e "${BLUE}┌── [5] INTERRUPT ACKNOWLEDGMENT (EOI) & PROCESS RESUMPTION ───────────────────────${NC}"
echo -e "${BLUE}│   Files: lapic.c (lines 109-114)  |  trap.c (lines 90-105)  |  trapasm.S (lines 24-32)${NC}"
echo -e "${BLUE}└──────────────────────────────────────────────────────────────────────────────────${NC}"
echo -e "${PURPLE}/* lapic.c: lapiceoi() — Local APIC End-of-Interrupt register write */${NC}"
sed -n '109,114p' lapic.c | nl -ba -v 109
echo ""
echo -e "${PURPLE}/* trapasm.S: trapret — Restore registers (popal) and iret (resumes same process) */${NC}"
sed -n '24,32p' trapasm.S | nl -ba -v 24
echo ""
echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}✓ All 5 Kernel Implementation Sections Ready for Screenshot 6 Capture${NC}"
echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
