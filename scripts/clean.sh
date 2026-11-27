#!/bin/bash
# ============================================================
# KIM — Cleanup Script
# Removes build artifacts, image files, logs, and sockets
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
XV6_DIR="$SCRIPT_DIR/xv6"

echo "Cleaning KIM project..."

# Clean xv6
if [ -d "$XV6_DIR" ]; then
    make -C "$XV6_DIR" clean 2>/dev/null || true
    rm -f "$XV6_DIR"/*.o "$XV6_DIR"/*.d "$XV6_DIR"/*.asm "$XV6_DIR"/*.sym
    rm -f "$XV6_DIR"/*.img "$XV6_DIR"/kernel "$XV6_DIR"/mkfs
    rm -f "$XV6_DIR"/bootblock "$XV6_DIR"/entryother
    rm -f "$XV6_DIR"/initcode "$XV6_DIR"/initcode.out
    rm -f "$XV6_DIR"/_*
fi

# Clean Python caches
find "$SCRIPT_DIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "$SCRIPT_DIR" -type f -name "*.pyc" -delete 2>/dev/null || true

# Clean sockets and logs
rm -f /tmp/kim_telemetry.sock /tmp/kim_qmp.sock /tmp/kim_*.sock
rm -f "$SCRIPT_DIR"/*.log /tmp/qemu_*.log

echo "✓ KIM project cleaned successfully."
