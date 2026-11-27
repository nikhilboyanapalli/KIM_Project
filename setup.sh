#!/bin/bash
# ============================================================
# KIM — Environment Setup & Prerequisite Verification Script
# Target: Ubuntu Linux (20.04 / 22.04 / 24.04 LTS / WSL2)
# ============================================================

set -e

GOLD='\033[1;33m'
GREEN='\033[0;32m'
RED='\033[0;31m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
echo -e "${BOLD} KIM — Environment Setup & Prerequisite Verification${NC}"
echo -e "${CYAN} Checking system compiler, emulation, and Python GUI dependencies...${NC}"
echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
echo ""

ERRORS=0

check_command() {
    local cmd="$1"
    local name="$2"
    local pkg="$3"
    if command -v "$cmd" >/dev/null 2>&1; then
        echo -e "${GREEN}  ✓ $name is installed: $(command -v "$cmd")${NC}"
    else
        echo -e "${RED}  ✗ $name ($cmd) is MISSING!${NC}"
        echo -e "    → To install, run: sudo apt-get update && sudo apt-get install -y $pkg"
        ERRORS=$((ERRORS + 1))
    fi
}

# 1. Compiler and build tools
echo -e "${CYAN}[1/5] Checking Build Tools...${NC}"
check_command gcc "GCC Compiler" "build-essential gcc-multilib"
check_command make "GNU Make" "make"

# Check 32-bit compilation support (xv6 requires x86 32-bit ELF)
if command -v gcc >/dev/null 2>&1; then
    if echo 'int main(){return 0;}' | gcc -m32 -x c - -o /tmp/kim_test32 >/dev/null 2>&1; then
        rm -f /tmp/kim_test32
        echo -e "${GREEN}  ✓ 32-bit compilation (gcc -m32) supported${NC}"
    else
        echo -e "${RED}  ✗ 32-bit compilation failed! gcc-multilib is required.${NC}"
        echo -e "    → Run: sudo apt-get install -y gcc-multilib"
        ERRORS=$((ERRORS + 1))
    fi
fi
echo ""

# 2. QEMU Emulator
echo -e "${CYAN}[2/5] Checking QEMU x86 System Emulator...${NC}"
check_command qemu-system-i386 "QEMU x86 Emulator" "qemu-system-x86"
echo ""

# 3. Python 3 Environment
echo -e "${CYAN}[3/5] Checking Python 3...${NC}"
check_command python3 "Python 3" "python3 python3-pip"
if command -v python3 >/dev/null 2>&1; then
    PY_VER=$(python3 --version 2>&1)
    echo -e "${GREEN}  ✓ $PY_VER detected${NC}"
fi
echo ""

# 4. PySide6 Desktop GUI Library
echo -e "${CYAN}[4/5] Checking PySide6 (Qt6 for Python)...${NC}"
if python3 -c "import PySide6" >/dev/null 2>&1; then
    PYSIDE_VER=$(python3 -c "import PySide6; print(PySide6.__version__)" 2>/dev/null || echo "installed")
    echo -e "${GREEN}  ✓ PySide6 ($PYSIDE_VER) is installed${NC}"
else
    echo -e "${GOLD}  → PySide6 is not found in Python environment.${NC}"
    echo -e "    Attempting automatic installation via pip..."
    if pip3 install --break-system-packages PySide6 2>/dev/null || pip3 install PySide6; then
        echo -e "${GREEN}  ✓ PySide6 installed successfully!${NC}"
    else
        echo -e "${RED}  ✗ Failed to install PySide6 automatically.${NC}"
        echo -e "    → Run: pip3 install PySide6 (or: sudo apt-get install python3-pyside6)"
        ERRORS=$((ERRORS + 1))
    fi
fi
echo ""

# 5. WSLg Display & Shared Memory (if running in WSL)
echo -e "${CYAN}[5/5] Checking WSLg Display Environment...${NC}"
if grep -qi microsoft /proc/version 2>/dev/null; then
    echo -e "  WSL2 environment detected."
    if [ ! -d "/mnt/shared_memory" ] || ! mountpoint -q /mnt/shared_memory 2>/dev/null; then
        echo -e "${GOLD}  → Setting up /mnt/shared_memory (fixes WSLg [WARN:COPY MODE] display bug)...${NC}"
        sudo mkdir -p /mnt/shared_memory 2>/dev/null || true
        sudo mount -t tmpfs tmpfs /mnt/shared_memory 2>/dev/null || true
    fi
    if mountpoint -q /mnt/shared_memory 2>/dev/null; then
        echo -e "${GREEN}  ✓ /mnt/shared_memory is mounted properly${NC}"
    else
        echo -e "${GOLD}  ℹ /mnt/shared_memory check skipped (non-privileged)${NC}"
    fi
else
    echo -e "${GREEN}  ✓ Native Linux environment detected (WSL not applicable)${NC}"
fi
echo ""

# Summary
echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
if [ "$ERRORS" -eq 0 ]; then
    echo -e "${GREEN}  ✓ ALL PREREQUISITES VERIFIED! KIM is ready to build and run.${NC}"
    echo -e "  Next steps:"
    echo -e "    1. Build xv6 kernel:   make build  (or: cd xv6 && make)"
    echo -e "    2. Launch GUI & xv6:   ./run_kim.sh  (or: make run)"
    echo -e "    3. Run Test Suite:     make test"
else
    echo -e "${RED}  ✗ $ERRORS required dependency issue(s) detected. Please install them above.${NC}"
    exit 1
fi
echo -e "${GOLD}══════════════════════════════════════════════════════════════════════════════════${NC}"
