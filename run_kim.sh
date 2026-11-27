#!/bin/bash
# ============================================================
# KIM — Main Launcher Script
# One-click execution of xv6 OS in QEMU with real-time GUI
# ============================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
XV6_DIR="$SCRIPT_DIR/xv6"
GUI_SCRIPT="$SCRIPT_DIR/gui/kim_gui.py"

TELEMETRY_SOCK="/tmp/kim_telemetry.sock"
QMP_SOCK="/tmp/kim_qmp.sock"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
GOLD='\033[1;33m'
BLUE='\033[1;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

cleanup() {
    echo ""
    echo -e "${BLUE}Cleaning up KIM processes and sockets...${NC}"
    if [ -n "$QEMU_PID" ]; then
        kill "$QEMU_PID" 2>/dev/null || true
        wait "$QEMU_PID" 2>/dev/null || true
    fi
    rm -f "$TELEMETRY_SOCK" "$QMP_SOCK"
    echo -e "${GREEN}✓ KIM shutdown cleanly.${NC}"
}
trap cleanup EXIT

echo -e "${GOLD}╔══════════════════════════════════════════════════════════════════════════════════╗${NC}"
echo -e "${GOLD}║  KIM — Advanced Keyboard Interrupt Handler & Real-Time OS Visualization System   ║${NC}"
echo -e "${GOLD}╚══════════════════════════════════════════════════════════════════════════════════╝${NC}"
echo ""

# --- Step 1: Check required commands ---
echo -e "${CYAN}[1/4] Verifying execution environment...${NC}"
for cmd in gcc make qemu-system-i386 python3; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo -e "${RED}  ✗ Required command '$cmd' is not installed! Run ./setup.sh first.${NC}"
        exit 1
    fi
done

if ! python3 -c "import PySide6" >/dev/null 2>&1; then
    echo -e "${RED}  ✗ PySide6 is missing! Run: pip3 install PySide6 or ./setup.sh${NC}"
    exit 1
fi
echo -e "${GREEN}  ✓ Environment verified${NC}"
echo ""

# --- Step 2: Build xv6 kernel if needed ---
echo -e "${CYAN}[2/4] Checking xv6 kernel build status...${NC}"
cd "$XV6_DIR"

NEED_BUILD=0
if [ ! -f "fs.img" ] || [ ! -f "xv6.img" ] || [ ! -f "kernel" ]; then
    NEED_BUILD=1
else
    for src in *.c *.h *.S Makefile; do
        if [ "$src" -nt "xv6.img" ] 2>/dev/null; then
            NEED_BUILD=1
            break
        fi
    done
fi

if [ "$NEED_BUILD" -eq 1 ]; then
    echo -e "  Building xv6 kernel and user disk images..."
    make -C "$XV6_DIR"
    echo -e "${GREEN}  ✓ xv6 kernel build successful${NC}"
else
    echo -e "${GREEN}  ✓ xv6 kernel is up to date${NC}"
fi
echo ""

# --- Step 3: Start QEMU in background ---
echo -e "${CYAN}[3/4] Launching xv6 kernel in QEMU...${NC}"

# Clean old sockets and any lingering QEMU instances
pkill -f "kim_qmp.sock" 2>/dev/null || true
sleep 0.3
rm -f "$TELEMETRY_SOCK" "$QMP_SOCK"

# COM1 = null (console output)
# COM2 = telemetry channel (sends PROC, PLIST, KIM events to GUI)
# QMP  = control socket (GUI injects keyboard hardware events into 8042 controller)
qemu-system-i386 \
    -display none -nographic \
    -serial null \
    -serial unix:${TELEMETRY_SOCK},server=on,wait=off \
    -qmp unix:${QMP_SOCK},server=on,wait=off \
    -drive file=fs.img,index=1,media=disk,format=raw \
    -drive file=xv6.img,index=0,media=disk,format=raw \
    -smp 1 -m 512 &
QEMU_PID=$!
echo -e "  QEMU running (PID: $QEMU_PID)"

# Wait for sockets
echo -e "  Connecting communication channels..."
for i in $(seq 1 20); do
    if [ -S "$QMP_SOCK" ] && [ -S "$TELEMETRY_SOCK" ]; then
        echo -e "${GREEN}  ✓ Telemetry and QMP channels connected${NC}"
        break
    fi
    sleep 0.5
done

if [ ! -S "$QMP_SOCK" ] || [ ! -S "$TELEMETRY_SOCK" ]; then
    echo -e "${RED}  ✗ QEMU failed to initialize communication sockets!${NC}"
    exit 1
fi
echo ""

# --- Step 4: Launch Desktop GUI ---
echo -e "${CYAN}[4/4] Launching Native Desktop GUI...${NC}"
echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
echo -e "${GOLD}  KIM is running!                                                                 ${NC}"
echo -e "${GOLD}  → Focus the GUI window and press physical keys to trigger IRQ1 interrupts       ${NC}"
echo -e "${GOLD}  → Observe live xv6 process execution, IRQ1 handling, and instant resumption     ${NC}"
echo -e "${GOLD}  → Close the GUI window to exit                                                  ${NC}"
echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
echo ""

cd "$SCRIPT_DIR"

# Ensure /mnt/shared_memory is mounted if on WSL to prevent display glitches
if grep -qi microsoft /proc/version 2>/dev/null; then
    if ! mountpoint -q /mnt/shared_memory 2>/dev/null; then
        sudo mount -t tmpfs tmpfs /mnt/shared_memory 2>/dev/null || true
    fi
fi

python3 "$GUI_SCRIPT" || true
