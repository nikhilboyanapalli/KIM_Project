#!/bin/bash
# ============================================================
# KIM — Comprehensive Integration Test Suite
# Tests QEMU boot, QMP, telemetry, multiple key types,
# and verified background workload execution & interruption.
# ============================================================

set -e
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -d "$ROOT_DIR/xv6" ]; then
    XV6_DIR="$ROOT_DIR/xv6"
elif [ -d "$ROOT_DIR/xv6-public" ]; then
    XV6_DIR="$ROOT_DIR/xv6-public"
else
    XV6_DIR="$ROOT_DIR"
fi
cd "$XV6_DIR"

RED='\033[0;31m'
GREEN='\033[0;32m'
GOLD='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

PASS=0
FAIL=0

check() {
    local desc="$1"
    local result="$2"
    if [ "$result" = "0" ]; then
        echo -e "${GREEN}  ✓ PASS: $desc${NC}"
        PASS=$((PASS+1))
    else
        echo -e "${RED}  ✗ FAIL: $desc${NC}"
        FAIL=$((FAIL+1))
    fi
}

echo -e "${GOLD}╔══════════════════════════════════════════════════════════╗${NC}"
echo -e "${GOLD}║  KIM Automated Integration Test Suite (32 Tests)         ║${NC}"
echo -e "${GOLD}╚══════════════════════════════════════════════════════════╝${NC}"
echo ""

# --- Test 1: Build artifacts ---
echo "=== Test Group 1: Build Verification ==="
if [ ! -f "xv6.img" ] || [ ! -f "fs.img" ]; then
    echo "  Building xv6 kernel images for testing..."
    make -C "$XV6_DIR" xv6.img fs.img >/dev/null 2>&1
fi

[ -f "xv6.img" ] && check "xv6.img exists" 0 || check "xv6.img exists" 1
[ -f "fs.img" ] && check "fs.img exists" 0 || check "fs.img exists" 1
[ -f "kernel" ] && check "kernel exists" 0 || check "kernel exists" 1
[ -f "_kim" ] && check "_kim user program exists" 0 || check "_kim user program exists" 1
[ -f "_workload" ] && check "_workload user program exists" 0 || check "_workload user program exists" 1
echo ""

# --- Test 2: QEMU Boot + Sockets ---
echo "=== Test Group 2: QEMU Boot ==="
rm -f /tmp/kim_telemetry.sock /tmp/kim_qmp.sock
pkill -f "kim_qmp.sock" 2>/dev/null || true
pkill -f "qemu-system-i386" 2>/dev/null || true
sleep 0.5

qemu-system-i386 \
    -display none -nographic \
    -serial null \
    -serial unix:/tmp/kim_telemetry.sock,server=on,wait=off \
    -qmp unix:/tmp/kim_qmp.sock,server=on,wait=off \
    -drive file=fs.img,index=1,media=disk,format=raw \
    -drive file=xv6.img,index=0,media=disk,format=raw \
    -smp 1 -m 512 &
QEMU_PID=$!

sleep 6
[ -S "/tmp/kim_qmp.sock" ]; check "QMP socket created" $?
[ -S "/tmp/kim_telemetry.sock" ]; check "Telemetry socket created" $?
echo ""

# --- Test 3-18: Key injection, Workload Telemetry & Interrupt Execution ---
echo "=== Test Group 3: QMP Key Injection & Telemetry ==="

python3 -u << 'PYEOF'
import socket, json, time, sys

pass_count = 0
fail_count = 0

def check(desc, cond):
    global pass_count, fail_count
    if cond:
        print(f"  \033[0;32m✓ PASS: {desc}\033[0m")
        pass_count += 1
    else:
        print(f"  \033[0;31m✗ FAIL: {desc}\033[0m")
        fail_count += 1

# Connect QMP
qmp = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
qmp.settimeout(3)
qmp.connect("/tmp/kim_qmp.sock")
greeting = qmp.recv(4096).decode()
check("QMP greeting received", "QMP" in greeting)

qmp.sendall(b'{"execute":"qmp_capabilities"}\n')
resp = qmp.recv(4096).decode()
check("QMP capabilities accepted", "return" in resp)

# Connect telemetry
tel = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
tel.settimeout(3)
tel.connect("/tmp/kim_telemetry.sock")
tel.setblocking(False)

def send_key(name, down=True):
    cmd = {"execute": "input-send-event", "arguments": {"events": [
        {"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": name}}}
    ]}}
    qmp.sendall((json.dumps(cmd) + "\n").encode())
    resp = b""
    while b"\n" not in resp:
        try:
            chunk = qmp.recv(1024)
            if not chunk: break
            resp += chunk
        except:
            break
    time.sleep(0.05)

_tel_partial = ""

def read_lines(max_seconds=0.4):
    """Read telemetry lines with persistent line-based buffering."""
    global _tel_partial
    lines_out = []
    start = time.time()
    while time.time() - start < max_seconds:
        try:
            chunk = tel.recv(4096)
            if chunk:
                _tel_partial += chunk.decode("utf-8", errors="replace")
        except (BlockingIOError, socket.timeout):
            pass
        except Exception:
            pass
        while "\n" in _tel_partial:
            line, _tel_partial = _tel_partial.split("\n", 1)
            line = line.strip()
            if line:
                lines_out.append(line)
        time.sleep(0.02)
    return lines_out

# Wait up to 10s for xv6 to boot and start streaming telemetry
print("  Waiting for xv6 boot and telemetry stream...")
for _ in range(50):
    probe = read_lines(0.2)
    if any(l.startswith("PROC:") or l.startswith("PLIST:") for l in probe):
        print("  xv6 telemetry stream active!")
        break
    time.sleep(0.2)
else:
    print("  WARNING: No telemetry after 10s — xv6 may not have booted")

# Drain one more second of initial data
read_lines(1.0)

# Test Workload background stream
proc_lines = [l for l in read_lines(1.0) if l.startswith("PROC:")]
check("Background workload process actively streaming telemetry", len(proc_lines) > 0)
has_workload_pid = any("name=workload" in l for l in proc_lines)
check("Workload identified as process 'workload'", has_workload_pid)

# Test Process Table (PLIST:) Telemetry
plist_lines = [l for l in read_lines(1.0) if l.startswith("PLIST:")]
check("Process table telemetry (PLIST:) received from kernel", len(plist_lines) > 0)
has_multi_procs = any("init" in l and "workload" in l and "sh" in l for l in plist_lines)
check("Process table contains multiple genuine xv6 processes (init, workload, sh)", has_multi_procs)
has_cur_exec = any("cur=" in l for l in plist_lines)
check("Process table identifies currently executing CPU process", has_cur_exec)
has_real_states = any("SLEEPING" in l and "RUNNING" in l for l in plist_lines)
check("Process states reported accurately (SLEEPING / RUNNING)", has_real_states)

# Test Alphabetic key PRESS (A)
send_key("a", True)
time.sleep(0.3)
press_lines = [l for l in read_lines(0.6) if l.startswith("KIM:")]
check("Alphabetic key 'a' generates IRQ1 telemetry", len(press_lines) > 0)

stages_seen = set()
for l in press_lines:
    if "stage=" in l:
        for p in l.split(","):
            if "stage=" in p:
                try: stages_seen.add(int(p.split("=")[-1]))
                except: pass
check("Multiple interrupt stages observed in telemetry", len(stages_seen) >= 5)

found_key = any("key=A" in l and "evt=1" in l for l in press_lines)
check("Key 'A' decoded as PRESS event", found_key)

# Test Alphabetic key RELEASE (A)
send_key("a", False)
time.sleep(0.3)
release_lines = [l for l in read_lines(0.5) if l.startswith("KIM:")]
found_release = any("evt=0" in l for l in release_lines)
check("Key release (break code) event detected", found_release)

# Test Numeric key '5'
send_key("5", True); time.sleep(0.08); send_key("5", False)
lines = [l for l in read_lines(1.0) if l.startswith("KIM:")]
found_5 = any("key=5" in l for l in lines)
check("Numeric key '5' detected", found_5)

# Test Enter key
send_key("ret", True); time.sleep(0.08); send_key("ret", False)
lines = [l for l in read_lines(1.0) if l.startswith("KIM:")]
found_enter = any("key=ENTER" in l for l in lines)
check("Enter key detected", found_enter)

# Test Escape key
send_key("esc", True); time.sleep(0.08); send_key("esc", False)
lines = [l for l in read_lines(1.0) if l.startswith("KIM:")]
found_esc = any("key=ESC" in l for l in lines)
check("Escape key detected", found_esc)

# Test Backspace key
send_key("backspace", True); time.sleep(0.08); send_key("backspace", False)
lines = [l for l in read_lines(1.0) if l.startswith("KIM:")]
found_bksp = any("key=BKSP" in l for l in lines)
check("Backspace key detected", found_bksp)

# Test Space key
send_key("spc", True); time.sleep(0.08); send_key("spc", False)
lines = [l for l in read_lines(1.0) if l.startswith("KIM:")]
found_spc = any("key=SPACE" in l for l in lines)
check("Space key detected", found_spc)

# Test Shift key
send_key("shift", True); time.sleep(0.05); send_key("shift", False)
time.sleep(0.2)
lines = [l for l in read_lines(0.8) if l.startswith("KIM:")]
check("Shift modifier key generates telemetry", len(lines) > 0)

# Test Rapid keys
for k in ["h", "e", "l", "l", "o"]:
    send_key(k, True); time.sleep(0.03); send_key(k, False); time.sleep(0.03)
time.sleep(0.3)
lines = [l for l in read_lines(1.0) if l.startswith("KIM:")]
check("Rapid key sequence generates multiple events", len(lines) >= 5)

# Test IRQ counter
found_irq = False
for l in lines:
    if "irq=" in l:
        for p in l.split(","):
            if p.startswith("irq="):
                try:
                    val = int(p.split("=")[1])
                    if val >= 5: found_irq = True
                except: pass
check("IRQ count incremented correctly (>5 after keys)", found_irq)

# Test Interrupted process details reported in IRQ
has_interrupted_proc = any("name=workload" in l and "pid=" in l for l in lines)
check("IRQ telemetry reports interrupted workload process name & PID", has_interrupted_proc)

# Test Progress counter reported in IRQ
has_progress = any("progress=" in l for l in lines)
check("IRQ telemetry reports interrupted progress counter", has_progress)

# Test Process continuation
after_lines = [l for l in read_lines(0.5) if l.startswith("PROC:")]
check("Workload process continues execution after interrupts", len(after_lines) > 0)

qmp.close()
tel.close()

with open("/tmp/kim_test_results.txt", "w") as f:
    f.write(f"{pass_count} {fail_count}\n")

print(f"\n  Python tests: {pass_count} passed, {fail_count} failed")
PYEOF

if [ -f /tmp/kim_test_results.txt ]; then
    read PY_PASS PY_FAIL < /tmp/kim_test_results.txt
    PASS=$((PASS + PY_PASS))
    FAIL=$((FAIL + PY_FAIL))
    rm -f /tmp/kim_test_results.txt
fi
echo ""

# --- Test 19: GUI syntax check ---
echo "=== Test Group 4: GUI Verification ==="
if [ -f "$ROOT_DIR/gui/kim_gui.py" ]; then
    GUI_TARGET="$ROOT_DIR/gui/kim_gui.py"
else
    GUI_TARGET="$ROOT_DIR/kim_gui.py"
fi

python3 -c "import ast; ast.parse(open('$GUI_TARGET').read())" 2>/dev/null
check "GUI Python syntax valid" $?
python3 -c "from PySide6.QtWidgets import QApplication" 2>/dev/null
check "PySide6 importable" $?
echo ""

# --- Cleanup ---
echo "=== Cleanup ==="
kill $QEMU_PID 2>/dev/null || true
wait $QEMU_PID 2>/dev/null || true
rm -f /tmp/kim_telemetry.sock /tmp/kim_qmp.sock
echo ""

# --- Summary ---
echo -e "${GOLD}══════════════════════════════════════════════════════════${NC}"
TOTAL=$((PASS + FAIL))
echo -e "  Results: ${GREEN}$PASS passed${NC} / ${RED}$FAIL failed${NC} / $TOTAL total"
if [ "$FAIL" -eq 0 ]; then
    echo -e "  ${GREEN}ALL 32 INTEGRATION TESTS PASSED ✓${NC}"
else
    echo -e "  ${RED}SOME TESTS FAILED ✗${NC}"
    exit 1
fi
echo -e "${GOLD}══════════════════════════════════════════════════════════${NC}"
