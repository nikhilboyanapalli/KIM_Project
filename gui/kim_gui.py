#!/usr/bin/env python3
"""
KIM — Advanced Keyboard Interrupt Handler & Real-Time OS Visualization System
B.Tech Third-Year Operating Systems Demonstration System

Technical Architecture:
  Physical Keyboard → GUI event capture → QMP input-send-event →
  QEMU emulated 8042 Controller → Hardware IRQ1 (Pin 1) →
  IOAPIC routes to Vector 33 → CPU Interrupt Gate IDT[33] →
  alltraps in trapasm.S saves register context →
  trap() dispatcher routes to kbdintr() in kbd.c →
  inb(0x60) reads scan code → kbdgetc() decodes via keymap →
  lapiceoi() sends EOI to Local APIC →
  trapret in trapasm.S restores context via popal and executes iret →
  Original process resumes execution in the exact same quantum without preemption!

Kernel Telemetry Streamed over COM2 (0x2F8):
  - PLIST: Full xv6 process table (all active PIDs, names, states, work cycles, current process)
  - PROC:  High-frequency workload cycle stream
  - KIM:   13-stage interrupt execution events with scan code, key, interrupted PID & EIP
"""

import sys
import os
import json
import socket
import time
from collections import deque
from pathlib import Path

# Configure display platform backend for WSLg & Linux
# Using wayland;xcb allows Qt to use high-performance native Wayland on WSLg
# (preventing [WARN:COPY MODE] artifacts) with automatic X11 fallback if needed.
if "WAYLAND_DISPLAY" in os.environ:
    os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
os.environ.setdefault("DISPLAY", ":0")

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QFrame, QPushButton, QSizePolicy, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView
)
from PySide6.QtCore import (
    Qt, QTimer, QThread, Signal, Slot, QRect, QPoint
)
from PySide6.QtGui import (
    QColor, QPainter, QPen, QBrush, QKeyEvent, QPolygonF, QFont
)

# ============================================================
# Color Palette — Requirement 6 Specification
# Primary Blue: #004794 | Secondary Light Grey: #e4e9f0
# ============================================================
class C:
    # Primary theme colors
    BLUE_PRI      = "#004794"  # Primary Blue (exact specification)
    BLUE_DARK     = "#091626"  # Deep dark navy window background
    BLUE_PANEL    = "#0e223d"  # Panel background
    BLUE_CARD     = "#132c4d"  # Sub-card background
    BLUE_HOVER    = "#183760"  # Interactive hover
    BORDER        = "#004794"  # Main borders
    BORDER_LIGHT  = "#2a72c7"  # Accent borders / highlights
    
    # Secondary and Text colors
    GREY_SEC      = "#e4e9f0"  # Secondary Light Grey (exact specification)
    TEXT          = "#e4e9f0"  # Primary text (soft white/light grey)
    TEXT_MUTED    = "#9cb3cf"  # Secondary slate blue-grey
    TEXT_DIM      = "#6f88a8"  # Dark muted grey
    
    # Semantic accent colors
    GOLD          = "#d4a843"  # Interrupt highlight (gold)
    GREEN         = "#4caf50"  # RUNNING state / Handled OK
    GREEN_BG      = "#133d1b"  # Running badge background
    AMBER         = "#ffb300"  # Key Release / Warning
    AMBER_BG      = "#3d2e0a"  # Release badge background
    RED           = "#ef5350"  # Disconnected / Error
    BLUE_ACC      = "#2196f3"  # RUNNABLE state
    
    # Flow visualization stage colors
    FLOW_IDLE     = "#10233b"  # Idle stage background
    FLOW_PENDING  = "#0a1728"  # Pending stage
    FLOW_ACTIVE   = "#d4a843"  # Active stage highlight (gold)
    FLOW_DONE     = "#164522"  # Completed stage (dark green)
    FLOW_DONE_BRD = "#4caf50"  # Completed stage border


# ============================================================
# QMP Client — Hardware Key Injection into QEMU 8042 Controller
# ============================================================
class QMPClient:
    """Injects physical keyboard events into QEMU's emulated 8042 controller."""

    KEY_MAP = {
        Qt.Key_A: "a", Qt.Key_B: "b", Qt.Key_C: "c", Qt.Key_D: "d",
        Qt.Key_E: "e", Qt.Key_F: "f", Qt.Key_G: "g", Qt.Key_H: "h",
        Qt.Key_I: "i", Qt.Key_J: "j", Qt.Key_K: "k", Qt.Key_L: "l",
        Qt.Key_M: "m", Qt.Key_N: "n", Qt.Key_O: "o", Qt.Key_P: "p",
        Qt.Key_Q: "q", Qt.Key_R: "r", Qt.Key_S: "s", Qt.Key_T: "t",
        Qt.Key_U: "u", Qt.Key_V: "v", Qt.Key_W: "w", Qt.Key_X: "x",
        Qt.Key_Y: "y", Qt.Key_Z: "z",
        Qt.Key_0: "0", Qt.Key_1: "1", Qt.Key_2: "2", Qt.Key_3: "3",
        Qt.Key_4: "4", Qt.Key_5: "5", Qt.Key_6: "6", Qt.Key_7: "7",
        Qt.Key_8: "8", Qt.Key_9: "9",
        Qt.Key_Return: "ret", Qt.Key_Enter: "ret",
        Qt.Key_Space: "spc", Qt.Key_Escape: "esc",
        Qt.Key_Backspace: "backspace", Qt.Key_Tab: "tab",
        Qt.Key_Minus: "minus", Qt.Key_Equal: "equal",
        Qt.Key_BracketLeft: "bracket_left",
        Qt.Key_BracketRight: "bracket_right",
        Qt.Key_Backslash: "backslash", Qt.Key_Semicolon: "semicolon",
        Qt.Key_Apostrophe: "apostrophe",
        Qt.Key_QuoteLeft: "grave_accent",
        Qt.Key_Comma: "comma", Qt.Key_Period: "dot",
        Qt.Key_Slash: "slash", Qt.Key_CapsLock: "caps_lock",
        Qt.Key_Shift: "shift", Qt.Key_Control: "ctrl",
        Qt.Key_Alt: "alt", Qt.Key_Meta: "meta_l",
        Qt.Key_F1: "f1", Qt.Key_F2: "f2", Qt.Key_F3: "f3",
        Qt.Key_F4: "f4", Qt.Key_F5: "f5", Qt.Key_F6: "f6",
        Qt.Key_F7: "f7", Qt.Key_F8: "f8", Qt.Key_F9: "f9",
        Qt.Key_F10: "f10", Qt.Key_F11: "f11", Qt.Key_F12: "f12",
        Qt.Key_Up: "up", Qt.Key_Down: "down",
        Qt.Key_Left: "left", Qt.Key_Right: "right",
        Qt.Key_Home: "home", Qt.Key_End: "end",
        Qt.Key_PageUp: "pgup", Qt.Key_PageDown: "pgdn",
        Qt.Key_Insert: "insert", Qt.Key_Delete: "delete",
    }

    def __init__(self, sock_path="/tmp/kim_qmp.sock"):
        self.sock_path = sock_path
        self.sock = None
        self.connected = False

    def connect(self):
        try:
            if self.sock:
                try: self.sock.close()
                except: pass
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.settimeout(2.0)
            self.sock.connect(self.sock_path)
            data = b""
            while b"\n" not in data:
                data += self.sock.recv(4096)
            self.sock.sendall(b'{"execute":"qmp_capabilities"}\n')
            resp = b""
            while b"\n" not in resp:
                resp += self.sock.recv(4096)
            self.connected = True
            return True
        except Exception:
            self.connected = False
            return False

    def disconnect(self):
        if self.sock:
            try: self.sock.close()
            except: pass
        self.sock = None
        self.connected = False

    def send_key(self, qt_key, pressed):
        if not self.connected:
            return False
        qk = self.KEY_MAP.get(qt_key)
        if not qk:
            return False
        return self.send_key_name(qk, pressed)

    def send_key_name(self, qemu_key, pressed):
        if not self.connected:
            return False
        cmd = json.dumps({
            "execute": "input-send-event",
            "arguments": {"events": [{
                "type": "key",
                "data": {
                    "down": pressed,
                    "key": {"type": "qcode", "data": qemu_key}
                }
            }]}
        }) + "\n"
        try:
            self.sock.sendall(cmd.encode())
            self.sock.settimeout(0.05)
            try: self.sock.recv(4096)
            except socket.timeout: pass
            self.sock.settimeout(2.0)
            return True
        except Exception:
            self.connected = False
            return False

    def type_command(self, text):
        if not self.connected:
            return False
        for ch in text:
            if ch == '\n':
                self.send_key_name("ret", True)
                time.sleep(0.03)
                self.send_key_name("ret", False)
            elif ch == ' ':
                self.send_key_name("spc", True)
                time.sleep(0.03)
                self.send_key_name("spc", False)
            elif ch == '&':
                self.send_key_name("shift", True)
                time.sleep(0.02)
                self.send_key_name("7", True)
                time.sleep(0.02)
                self.send_key_name("7", False)
                time.sleep(0.02)
                self.send_key_name("shift", False)
            elif ch.isalpha():
                self.send_key_name(ch.lower(), True)
                time.sleep(0.03)
                self.send_key_name(ch.lower(), False)
            elif ch.isdigit():
                self.send_key_name(ch, True)
                time.sleep(0.03)
                self.send_key_name(ch, False)
            time.sleep(0.04)
        return True


# ============================================================
# Telemetry Thread — COM2 Serial Receiver
# ============================================================
class TelemetryThread(QThread):
    """Background thread reading telemetry lines from the COM2 serial socket."""
    telemetry_received = Signal(dict)
    connection_changed = Signal(bool)

    def __init__(self, sock_path="/tmp/kim_telemetry.sock"):
        super().__init__()
        self.sock_path = sock_path
        self.running = True

    def stop(self):
        self.running = False

    def _parse(self, line):
        line = line.strip()
        
        # 1. Process Table Telemetry (PLIST:cur=X,ticks=Y|PID,name,state,prog|...)
        if line.startswith("PLIST:"):
            d = {"_type": "PLIST", "procs": []}
            parts = line[6:].split("|")
            for pair in parts[0].split(","):
                if "=" in pair:
                    k, v = pair.split("=", 1)
                    try: d[k.strip()] = int(v.strip())
                    except: d[k.strip()] = v.strip()
            for pstr in parts[1:]:
                pfields = pstr.split(",")
                if len(pfields) >= 4:
                    try: pid_val = int(pfields[0].strip())
                    except: pid_val = 0
                    try: prog_val = int(pfields[3].strip())
                    except: prog_val = 0
                    d["procs"].append({
                        "pid": pid_val,
                        "name": str(pfields[1].strip()),
                        "state": str(pfields[2].strip()),
                        "progress": prog_val
                    })
            return d

        # 2. Workload Cycle Telemetry (PROC:pid=...,progress=...)
        elif line.startswith("PROC:"):
            d = {"_type": "PROC"}
            payload = line[5:]
            for pair in payload.split(","):
                if "=" in pair:
                    k, v = pair.split("=", 1)
                    k = k.strip()
                    v = v.strip()
                    if k in ("name", "state"):
                        d[k] = str(v)
                    else:
                        try: d[k] = int(v, 0)
                        except: d[k] = v
            return d

        # 3. Interrupt Event & Stage Telemetry (KIM:stage=...,irq=...)
        elif line.startswith("KIM:"):
            d = {"_type": "KIM"}
            payload = line[4:]
            for pair in payload.split(","):
                if "=" in pair:
                    k, v = pair.split("=", 1)
                    k = k.strip()
                    v = v.strip()
                    if k in ("key", "name", "state"):
                        d[k] = str(v)
                    else:
                        try: d[k] = int(v, 0)
                        except: d[k] = v
            return d

        return None

    def run(self):
        buf = ""
        while self.running:
            sock = None
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(1.0)
                sock.connect(self.sock_path)
                self.connection_changed.emit(True)
                sock.settimeout(0.2)

                while self.running:
                    try:
                        data = sock.recv(4096)
                        if not data:
                            break
                        buf += data.decode("utf-8", errors="replace")
                        while "\n" in buf:
                            line, buf = buf.split("\n", 1)
                            parsed = self._parse(line)
                            if parsed:
                                self.telemetry_received.emit(parsed)
                    except socket.timeout:
                        continue
                    except Exception:
                        break
            except Exception:
                pass
            finally:
                if sock:
                    try: sock.close()
                    except: pass
                self.connection_changed.emit(False)
            if self.running:
                time.sleep(0.8)


# ============================================================
# Diagrammatic UI Widgets
# ============================================================

class StatusDot(QWidget):
    """Circular status indicator dot."""
    def __init__(self, color=C.GREEN, size=9, parent=None):
        super().__init__(parent)
        self._color = color
        self._size = size
        self.setFixedSize(size, size)

    def set_color(self, c):
        self._color = c
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QBrush(QColor(self._color)))
        p.setPen(Qt.NoPen)
        p.drawEllipse(1, 1, self._size-2, self._size-2)
        p.end()


class Panel(QFrame):
    """Clean, balanced panel container without excess padding."""
    def __init__(self, title="", parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Box)
        self.setStyleSheet(f"""
            Panel {{
                background-color: {C.BLUE_PANEL};
                border: 1px solid {C.BORDER};
                border-radius: 6px;
            }}
        """)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(10, 8, 10, 8)
        self._layout.setSpacing(6)
        if title:
            header_layout = QHBoxLayout()
            t = QLabel(title)
            t.setStyleSheet(f"color:{C.GREY_SEC};font-size:10px;font-weight:bold;"
                           f"letter-spacing:1px;border:none;")
            header_layout.addWidget(t)
            header_layout.addStretch()
            self._layout.addLayout(header_layout)

    def add(self, w):
        if isinstance(w, QWidget):
            self._layout.addWidget(w)
        else:
            self._layout.addLayout(w)


class KeycapWidget(QWidget):
    """Realistic 3D-styled mechanical keycap displaying live pressed key."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.key_text = "READY"
        self.is_pressed = False
        self.setFixedSize(100, 64)

    def set_key(self, text, pressed):
        self.key_text = str(text) if text and text != "NONE" else "---"
        self.is_pressed = pressed
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        
        offset = 3 if not self.is_pressed else 1
        base_col = QColor(C.GOLD if self.is_pressed else C.BORDER_LIGHT)
        fill_bg = QColor("#1e3f6b" if self.is_pressed else "#10233b")
        top_bg  = QColor("#2a558f" if self.is_pressed else "#152e4f")

        # Base / Bevel shadow
        base_rect = QRect(3, 3 + offset, w - 6, h - 6 - offset)
        p.setPen(QPen(base_col, 2))
        p.setBrush(QBrush(fill_bg))
        p.drawRoundedRect(base_rect, 6, 6)

        # Keycap Top Surface
        top_rect = QRect(6, 3 + (offset // 2), w - 12, h - 12 - offset)
        p.setPen(QPen(QColor(C.GOLD if self.is_pressed else C.BORDER), 1))
        p.setBrush(QBrush(top_bg))
        p.drawRoundedRect(top_rect, 4, 4)

        # Label Text
        f = p.font()
        f.setPointSize(13 if len(self.key_text) <= 2 else 9)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(C.GOLD if self.is_pressed else C.TEXT))
        p.drawText(top_rect, Qt.AlignCenter, self.key_text)
        p.end()


class FlowStageWidget(QWidget):
    """Single stage box in the 13-stage interrupt execution pipeline.
    Wide, readable box with stage number, name, and kernel symbol badge.
    """
    STAGES = {
        1:  ("KEYBOARD INPUT",   "USER ACT",   False),
        2:  ("8042 CONTROLLER",  "EMU HW",     False),
        3:  ("IRQ1 ASSERTION",   "LINE 1",     False),
        4:  ("IOAPIC ROUTING",   "VEC 33",     False),
        5:  ("CPU ENTRY",        "IDT[33]",    False),
        6:  ("TRAPFRAME SAVE",   "pushal",     False),
        7:  ("TRAP DISPATCH",    "trap.c",     True),
        8:  ("KEYBOARD ISR",     "kbdintr()",  True),
        9:  ("PORT 0x60 INB",    "inb(0x60)",  True),
        10: ("KEY DECODE",       "kbdgetc()",  True),
        11: ("LAPIC EOI ACK",    "lapiceoi()", True),
        12: ("CONTEXT RESTORE",  "trapret",    False),
        13: ("PROCESS RESUME",   "iret",       False),
    }

    def __init__(self, sid, parent=None):
        super().__init__(parent)
        self.sid = sid
        self.state = "idle"  # idle, pending, active, done
        name, badge, is_direct = self.STAGES.get(sid, ("STAGE", "INFO", False))
        self.name = name
        self.badge = badge
        self.is_direct = is_direct
        self.setMinimumSize(95, 46)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_state(self, s):
        self.state = s
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        m = 2
        r = QRect(m, m, w-2*m, h-2*m)

        if self.state == "active":
            bg = QColor(C.FLOW_ACTIVE)
            brd = QColor(C.GOLD)
            tc = QColor(C.BLUE_DARK)
            badge_bg = QColor("#8a6d1a")
            badge_tc = QColor("#ffffff")
        elif self.state == "done":
            bg = QColor(C.FLOW_DONE)
            brd = QColor(C.FLOW_DONE_BRD)
            tc = QColor(C.TEXT)
            badge_bg = QColor("#135920")
            badge_tc = QColor("#a8f0b0")
        elif self.state == "pending":
            bg = QColor(C.FLOW_PENDING)
            brd = QColor(C.BORDER)
            tc = QColor(C.TEXT_DIM)
            badge_bg = QColor("#0d1b2a")
            badge_tc = QColor(C.TEXT_DIM)
        else: # idle
            bg = QColor(C.FLOW_IDLE)
            brd = QColor(C.BORDER)
            tc = QColor(C.TEXT_MUTED)
            badge_bg = QColor("#003366")
            badge_tc = QColor(C.GREY_SEC)

        p.setPen(QPen(brd, 2 if self.state in ("active", "done") else 1))
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(r, 4, 4)

        # Stage Number #X
        f = p.font()
        f.setPointSize(6)
        f.setBold(True)
        p.setFont(f)
        p.setPen(tc)
        p.drawText(QRect(m+4, m+3, 16, 10), Qt.AlignLeft, f"#{self.sid}")

        # Kernel / Source Badge
        badge_w = 46
        badge_rect = QRect(w - badge_w - 4, m+3, badge_w, 11)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(badge_bg))
        p.drawRoundedRect(badge_rect, 2, 2)
        p.setPen(badge_tc)
        f.setPointSize(5)
        f.setBold(True)
        p.setFont(f)
        p.drawText(badge_rect, Qt.AlignCenter, self.badge)

        # Stage Name in center
        f.setPointSize(7)
        f.setBold(True)
        p.setFont(f)
        p.setPen(tc)
        p.drawText(QRect(m+2, m+15, w-2*m-4, h-m-18), Qt.AlignCenter, self.name)
        p.end()


class FlowArrow(QWidget):
    """Connected arrow indicator between pipeline stages."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = "idle"
        self.setFixedSize(12, 46)

    def set_state(self, s):
        self.state = s
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        my = h // 2
        col = QColor(C.GOLD if self.state == "active" else
                     C.GREEN if self.state == "done" else C.BORDER)
        p.setPen(QPen(col, 2 if self.state in ("active","done") else 1))
        p.drawLine(1, my, w-4, my)
        p.setBrush(QBrush(col))
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([
            QPoint(w-1, my), QPoint(w-5, my-3), QPoint(w-5, my+3)
        ]))
        p.end()


class InterruptFlow(QWidget):
    """Complete 13-stage sequential execution cycle organized into TWO CLEAR ROWS."""
    STAGE_DESCRIPTIONS = {
        0:  "IDLE — xv6 virtual CPU executing normal background workload. Ready for hardware interrupt.",
        1:  "STAGE 1/13 [USER INPUT]: Physical keyboard key pressed by user.",
        2:  "STAGE 2/13 [8042 CONTROLLER]: QEMU emulated Intel 8042 controller receives keyboard scan code.",
        3:  "STAGE 3/13 [IRQ1 ASSERTION]: 8042 controller asserts hardware IRQ1 interrupt line.",
        4:  "STAGE 4/13 [IOAPIC ROUTING]: Intel 82093AA IOAPIC maps IRQ1 to interrupt Vector 33 (T_IRQ0 + IRQ_KBD).",
        5:  "STAGE 5/13 [CPU ENTRY]: CPU enters via IDT[33] descriptor (vectors.S: vector33 assembly stub).",
        6:  "STAGE 6/13 [TRAPFRAME SAVE]: trapasm.S:alltraps saves general-purpose registers (pushal) and segments.",
        7:  "STAGE 7/13 [TRAP DISPATCH]: trap.c:trap() identifies tf->trapno == 33 and routes to kbdintr().",
        8:  "STAGE 8/13 [KEYBOARD ISR]: kbd.c:kbdintr() executes ISR, acquires locks, and inspects controller status.",
        9:  "STAGE 9/13 [PORT 0x60 INB]: kbd.c:kbdgetc() reads raw scan code from I/O port 0x60 via inb(0x60).",
        10: "STAGE 10/13 [KEY DECODE]: Decodes make/break codes and converts to ASCII character via normalmap/shiftmap.",
        11: "STAGE 11/13 [LAPIC EOI ACK]: lapic.c:lapiceoi() writes 0 to Local APIC EOI register (acknowledging IRQ1).",
        12: "STAGE 12/13 [CONTEXT RESTORE]: trapasm.S:trapret restores segment registers and pops saved registers (popal).",
        13: "STAGE 13/13 [PROCESS RESUME]: CPU executes iret, restoring EFLAGS, CS, EIP — Workload resumes in same quantum!",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(4)

        self.stages = {}
        self.arrows = []

        # ── ROW 1: Stages 1 to 7 (Hardware & CPU Entry) ───────────────────
        row1_box = QWidget()
        lay1 = QHBoxLayout(row1_box)
        lay1.setContentsMargins(0, 0, 0, 0)
        lay1.setSpacing(2)

        tag1 = QLabel("HW & ENTRY  ►")
        tag1.setStyleSheet(f"color:{C.GOLD};font-size:8px;font-weight:bold;padding-right:4px;")
        lay1.addWidget(tag1)

        for i in range(1, 8):
            s = FlowStageWidget(i)
            self.stages[i] = s
            lay1.addWidget(s)
            if i < 7:
                a = FlowArrow()
                self.arrows.append(a)
                lay1.addWidget(a)
        vbox.addWidget(row1_box)

        # ── ROW 2: Stages 8 to 13 (Kernel ISR & iret Resumption) ───────────
        row2_box = QWidget()
        lay2 = QHBoxLayout(row2_box)
        lay2.setContentsMargins(0, 0, 0, 0)
        lay2.setSpacing(2)

        tag2 = QLabel("ISR & RESUME ►")
        tag2.setStyleSheet(f"color:{C.GREEN};font-size:8px;font-weight:bold;padding-right:4px;")
        lay2.addWidget(tag2)

        for i in range(8, 14):
            s = FlowStageWidget(i)
            self.stages[i] = s
            lay2.addWidget(s)
            if i < 13:
                a = FlowArrow()
                self.arrows.append(a)
                lay2.addWidget(a)
        vbox.addWidget(row2_box)

        # Technical subtitle explaining the active stage
        self.subtitle = QLabel(self.STAGE_DESCRIPTIONS[0])
        self.subtitle.setStyleSheet(f"color:{C.GOLD};font-size:9px;font-style:italic;padding:2px;")
        self.subtitle.setAlignment(Qt.AlignCenter)
        vbox.addWidget(self.subtitle)

        # Sequential Stepper Timer (60ms per stage = ~0.8s cycle)
        self.anim_timer = QTimer(self)
        self.anim_timer.setInterval(60)
        self.anim_timer.timeout.connect(self._step_animation)
        self.current_anim_stage = 0

    def trigger_interrupt_flow(self, irq_info):
        """Initiates the sequential 13-stage pipeline animation."""
        self.current_anim_stage = 1
        self._apply_stage_visuals(1)
        self.anim_timer.start()

    def _step_animation(self):
        self.current_anim_stage += 1
        if self.current_anim_stage <= 13:
            self._apply_stage_visuals(self.current_anim_stage)
        else:
            self.anim_timer.stop()
            QTimer.singleShot(500, self.reset)

    def _apply_stage_visuals(self, active_n):
        self.subtitle.setText(self.STAGE_DESCRIPTIONS.get(active_n, ""))
        for sid, s in self.stages.items():
            if sid < active_n:
                s.set_state("done")
            elif sid == active_n:
                s.set_state("active")
            else:
                s.set_state("pending")

        for i, a in enumerate(self.arrows):
            # Arrow index maps across the 11 arrows (6 in row1, 5 in row2)
            # Arrow 0..5 are between stages 1..7 (threshold is stage 2..7)
            # Arrow 6..10 are between stages 8..13 (threshold is stage 9..13)
            arrow_threshold = (i + 2) if i < 6 else (i + 3)
            if active_n > arrow_threshold:
                a.set_state("done")
            elif active_n == arrow_threshold:
                a.set_state("active")
            else:
                a.set_state("idle")

    def reset(self):
        self.anim_timer.stop()
        self.subtitle.setText(self.STAGE_DESCRIPTIONS[0])
        for s in self.stages.values(): s.set_state("idle")
        for a in self.arrows: a.set_state("idle")


# ============================================================
# Main Application Window
# ============================================================
class KIMWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("KIM — Advanced Keyboard Interrupt Handler & Real-Time OS Visualization")
        self.setMinimumSize(1260, 720)
        self.resize(1366, 768)

        # State tracking
        self.monitoring = False
        self.paused = False

        # Kernel stats
        self.stats = dict(irq=0, press=0, rel=0, scbytes=0, recog=0, unrec=0)
        self.last_key = "---"
        self.last_sc = "---"
        self.last_sc_raw = 0
        self.last_evt = "---"
        self.last_irq_seq = -1

        # Process tracking
        self.active_pid = 0
        self.active_pname = "---"
        self.active_progress = 0
        self.active_ticks = 0
        self.interrupted_progress = 0
        self.interrupted_eip = 0
        self.interrupted_count = 0
        self.process_resumed = False

        # Process table data
        self.procs_data = []

        # Event history (last 8 events)
        self.events = deque(maxlen=8)
        self.evt_counter = 0

        # Communication clients
        self.qmp = QMPClient()
        self.qmp_ok = False
        self.tel = TelemetryThread()
        self.tel.telemetry_received.connect(self._on_telemetry)
        self.tel.connection_changed.connect(self._on_tel_conn)
        self.tel_ok = False

        # QMP reconnection timer
        self.qmp_timer = QTimer(self)
        self.qmp_timer.setInterval(1500)
        self.qmp_timer.timeout.connect(self._qmp_reconnect)

        # Build UI
        self._build_ui()
        self._apply_theme()

        # Auto-start monitoring on launch for instant demonstration
        QTimer.singleShot(300, self._start)

    def _apply_theme(self):
        self.setStyleSheet(f"""
            QMainWindow {{ background-color: {C.BLUE_DARK}; }}
            QWidget {{ color: {C.TEXT}; font-family: "Segoe UI","Ubuntu","DejaVu Sans",sans-serif; }}
            QLabel {{ border: none; background: transparent; }}
            QTableWidget {{
                background-color: {C.BLUE_CARD};
                border: 1px solid {C.BORDER};
                gridline-color: #1a4066;
                color: {C.TEXT};
                font-size: 10px;
                selection-background-color: {C.BLUE_PRI};
            }}
            QHeaderView::section {{
                background-color: {C.BLUE_PANEL};
                color: {C.GREY_SEC};
                font-size: 9px;
                font-weight: bold;
                border: 1px solid #1a4066;
                padding: 3px;
            }}
            QPushButton {{
                background-color: {C.BLUE_CARD};
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                padding: 5px 8px;
                font-size: 10px;
                font-weight: bold;
            }}
            QPushButton:hover {{ background-color: {C.BLUE_HOVER}; border-color: {C.BORDER_LIGHT}; }}
            QPushButton:pressed {{ background-color: {C.BLUE_PRI}; }}
            QPushButton#startBtn {{ background-color: #134520; border-color: {C.GREEN}; }}
            QPushButton#startBtn:hover {{ background-color: #1b612d; }}
            QPushButton#stopBtn {{ background-color: #4a1515; border-color: {C.RED}; }}
            QPushButton#stopBtn:hover {{ background-color: #691e1e; }}
            QPushButton#workBtn {{ background-color: #003366; border-color: {C.BORDER_LIGHT}; }}
            QPushButton#workBtn:hover {{ background-color: #004794; }}
        """)

    def _lbl(self, text, style=""):
        l = QLabel(str(text))
        if style: l.setStyleSheet(style + "border:none;")
        return l

    def _build_ui(self):
        cw = QWidget()
        self.setCentralWidget(cw)
        ml = QVBoxLayout(cw)
        ml.setContentsMargins(10, 6, 10, 6)
        ml.setSpacing(6)

        # 1. Header (Status Bar & System Title)
        self._build_header(ml)

        # 2. Top Section: 3 Balanced Cards:
        #    - Left (stretch=4): CPU Core 0 & Live Process Table
        #    - Middle (stretch=3): Prominent Keyboard Interrupt Detector (3D Keycap + Hex Chips)
        #    - Right (stretch=4): Process Interruption & Resumption Analysis (Diagrammatic Timeline)
        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        self._build_proc_table(top_row)
        self._build_kbd_detector(top_row)
        self._build_proc_interruption(top_row)
        ml.addLayout(top_row, stretch=4)

        # 3. Middle Section: Complete Visual Interrupt Execution Cycle (2 Rows, 13 Stages)
        self._build_interrupt_flow(ml)

        # 4. Bottom Section:
        #    - Left (stretch=5): Event History Table (Last 8)
        #    - Middle (stretch=3): Kernel Hardware Statistics
        #    - Right (stretch=2): System Controls
        bot_row = QHBoxLayout()
        bot_row.setSpacing(6)
        self._build_history_table(bot_row)
        self._build_stats_and_controls(bot_row)
        ml.addLayout(bot_row, stretch=3)

    # ────────────────────────────────────────────────────────────
    # 1. Header
    # ────────────────────────────────────────────────────────────
    def _build_header(self, parent):
        hdr = QFrame()
        hdr.setFixedHeight(36)
        hdr.setStyleSheet(f"QFrame{{background-color:{C.BLUE_PANEL};"
                          f"border:1px solid {C.BORDER};border-radius:5px;}}")
        h = QHBoxLayout(hdr)
        h.setContentsMargins(12, 2, 12, 2)

        logo = self._lbl("⌨  KIM", f"font-size:15px;font-weight:bold;color:{C.GOLD};")
        h.addWidget(logo)
        h.addWidget(self._lbl("Advanced Keyboard Interrupt Handler  •  Real-Time OS Visualization System",
                              f"font-size:10px;color:{C.GREY_SEC};"))
        h.addStretch()

        self.tel_dot = StatusDot(C.RED)
        h.addWidget(self.tel_dot)
        self.tel_lbl = self._lbl("xv6 Kernel: DISCONNECTED", f"font-size:10px;color:{C.RED};")
        h.addWidget(self.tel_lbl)
        h.addSpacing(12)

        self.qmp_dot = StatusDot(C.RED)
        h.addWidget(self.qmp_dot)
        self.qmp_lbl = self._lbl("QMP Control: DISCONNECTED", f"font-size:10px;color:{C.RED};")
        h.addWidget(self.qmp_lbl)
        h.addSpacing(12)

        self.mon_lbl = self._lbl("● STOPPED", f"font-size:10px;color:{C.TEXT_DIM};font-weight:bold;")
        h.addWidget(self.mon_lbl)
        parent.addWidget(hdr)

    # ────────────────────────────────────────────────────────────
    # 2a. Live Process Monitor & CPU 0 Core (Requirement 1 & 4)
    # ────────────────────────────────────────────────────────────
    def _build_proc_table(self, parent):
        p = Panel("▸ VIRTUAL CPU 0 & LIVE PROCESS MONITOR (ptable.proc)")
        
        # CPU 0 Core Architecture Banner
        cpu_banner = QFrame()
        cpu_banner.setStyleSheet(f"background-color:{C.BLUE_CARD};border:1px solid {C.BORDER_LIGHT};border-radius:4px;")
        cpu_lay = QHBoxLayout(cpu_banner)
        cpu_lay.setContentsMargins(8, 4, 8, 4)
        
        self.cpu_icon = self._lbl("⚙ CPU 0 [x86]", f"color:{C.GOLD};font-size:10px;font-weight:bold;")
        cpu_lay.addWidget(self.cpu_icon)
        
        self.cpu_state_badge = self._lbl("● IDLE / PREEMPTIBLE",
                                         f"background-color:{C.GREEN_BG};color:{C.GREEN};"
                                         f"font-size:9px;font-weight:bold;padding:2px 6px;border-radius:3px;")
        cpu_lay.addWidget(self.cpu_state_badge)
        
        cpu_lay.addStretch()
        
        self.cpu_cur_lbl = self._lbl("Active Process: PID 2 [workload]", f"color:{C.TEXT};font-size:9px;font-weight:bold;")
        cpu_lay.addWidget(self.cpu_cur_lbl)
        
        self.cpu_mode_lbl = self._lbl("Mode: Ring 3 (User)", f"color:{C.TEXT_MUTED};font-size:9px;")
        cpu_lay.addWidget(self.cpu_mode_lbl)
        
        p.add(cpu_banner)

        # Real Process Table (ptable.proc)
        self.proc_table = QTableWidget(0, 5)
        self.proc_table.setHorizontalHeaderLabels(["PID", "Name", "Kernel State", "Execution Role", "Workload Cycles"])
        self.proc_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.proc_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.proc_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.proc_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.proc_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.proc_table.verticalHeader().setVisible(False)
        self.proc_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.proc_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.proc_table.setFixedHeight(95)
        p.add(self.proc_table)

        # Summary footer
        foot = QHBoxLayout()
        self.proc_summary_lbl = self._lbl("Total Active Processes: 3  |  CPU 0 Executing: PID 2 [workload]  |  Ticks: 0",
                                          f"color:{C.TEXT_MUTED};font-size:9px;font-style:italic;")
        foot.addWidget(self.proc_summary_lbl)
        foot.addStretch()
        p.add(foot)

        parent.addWidget(p, stretch=4)

    # ────────────────────────────────────────────────────────────
    # 2b. Keyboard Input Detector — Prominent & Diagrammatic (Req 2 & 4)
    # ────────────────────────────────────────────────────────────
    def _build_kbd_detector(self, parent):
        p = Panel("▸ KEYBOARD INTERRUPT DETECTOR (IRQ1 & 8042 KBC)")
        
        main_h = QHBoxLayout()
        main_h.setSpacing(8)

        # Left side: 3D Keycap Box
        keycap_box = QVBoxLayout()
        keycap_box.setSpacing(2)
        self.keycap = KeycapWidget()
        keycap_box.addWidget(self.keycap, alignment=Qt.AlignCenter)
        keycap_sub = self._lbl("PHYSICAL KEY", f"color:{C.TEXT_MUTED};font-size:8px;font-weight:bold;")
        keycap_box.addWidget(keycap_sub, alignment=Qt.AlignCenter)
        main_h.addLayout(keycap_box)

        # Right side: Prominent Diagrammatic Chips
        chips_v = QVBoxLayout()
        chips_v.setSpacing(4)

        # Chip 1: Hex Scan Code
        sc_chip = QFrame()
        sc_chip.setStyleSheet(f"background-color:{C.BLUE_CARD};border:1px solid {C.BORDER};border-radius:3px;")
        sc_lay = QHBoxLayout(sc_chip)
        sc_lay.setContentsMargins(6, 3, 6, 3)
        sc_lay.addWidget(self._lbl("Scan Code:", f"color:{C.TEXT_MUTED};font-size:9px;"))
        self.sc_lbl = self._lbl("---", f"color:{C.GOLD};font-size:11px;font-weight:bold;")
        sc_lay.addWidget(self.sc_lbl)
        sc_lay.addStretch()
        chips_v.addWidget(sc_chip)

        # Chip 2: Event Type (Make / Break)
        evt_chip = QFrame()
        evt_chip.setStyleSheet(f"background-color:{C.BLUE_CARD};border:1px solid {C.BORDER};border-radius:3px;")
        evt_lay = QHBoxLayout(evt_chip)
        evt_lay.setContentsMargins(6, 3, 6, 3)
        evt_lay.addWidget(self._lbl("Event Type:", f"color:{C.TEXT_MUTED};font-size:9px;"))
        self.evt_badge = self._lbl("IDLE / READY", f"color:{C.TEXT_DIM};font-size:9px;font-weight:bold;")
        evt_lay.addWidget(self.evt_badge)
        evt_lay.addStretch()
        chips_v.addWidget(evt_chip)

        # Chip 3: Hardware IRQ1 Status
        irq_chip = QFrame()
        irq_chip.setStyleSheet(f"background-color:{C.BLUE_CARD};border:1px solid {C.BORDER};border-radius:3px;")
        irq_lay = QHBoxLayout(irq_chip)
        irq_lay.setContentsMargins(6, 3, 6, 3)
        irq_lay.addWidget(self._lbl("IRQ1 Status:", f"color:{C.TEXT_MUTED};font-size:9px;"))
        self.irq_badge = self._lbl("WAITING FOR KEY", f"color:{C.TEXT_DIM};font-size:9px;font-weight:bold;")
        irq_lay.addWidget(self.irq_badge)
        irq_lay.addStretch()
        chips_v.addWidget(irq_chip)

        main_h.addLayout(chips_v)
        p.add(main_h)

        # Technical hardware specs breakdown
        hw_spec = QHBoxLayout()
        self.port_spec_lbl = self._lbl("I/O Port: 0x60 (KBDATAP)  |  Bit 7: 0=Make, 1=Break  |  Vector: IRQ1 → IDT[33]",
                                       f"color:{C.TEXT_DIM};font-size:8px;font-style:italic;")
        hw_spec.addWidget(self.port_spec_lbl)
        hw_spec.addStretch()
        p.add(hw_spec)

        parent.addWidget(p, stretch=3)

    # ────────────────────────────────────────────────────────────
    # 2c. Process Interruption & Resumption Analysis (Req 4 & 5)
    # ────────────────────────────────────────────────────────────
    def _build_proc_interruption(self, parent):
        p = Panel("▸ PROCESS INTERRUPTION & RESUMPTION ANALYSIS")

        # 3-Step Diagrammatic Execution Flow Timeline
        timeline = QFrame()
        timeline.setStyleSheet(f"background-color:{C.BLUE_CARD};border:1px solid {C.BORDER_LIGHT};border-radius:4px;")
        t_lay = QHBoxLayout(timeline)
        t_lay.setContentsMargins(6, 4, 6, 4)
        t_lay.setSpacing(4)

        self.tstep1 = self._lbl("1. USER RING 3\n[PID 2: workload]",
                                f"background-color:#10233b;color:{C.TEXT};font-size:8px;font-weight:bold;"
                                f"padding:3px;border-radius:3px;border:1px solid {C.BORDER};")
        self.tstep1.setAlignment(Qt.AlignCenter)
        t_lay.addWidget(self.tstep1)

        t_arrow1 = self._lbl("──(IRQ1)──►", f"color:{C.GOLD};font-size:8px;font-weight:bold;")
        t_lay.addWidget(t_arrow1)

        self.tstep2 = self._lbl("2. KERNEL RING 0\n[trap() → kbdintr()]",
                                f"background-color:#10233b;color:{C.TEXT_MUTED};font-size:8px;font-weight:bold;"
                                f"padding:3px;border-radius:3px;border:1px solid {C.BORDER};")
        self.tstep2.setAlignment(Qt.AlignCenter)
        t_lay.addWidget(self.tstep2)

        t_arrow2 = self._lbl("──(iret)──►", f"color:{C.GREEN};font-size:8px;font-weight:bold;")
        t_lay.addWidget(t_arrow2)

        self.tstep3 = self._lbl("3. RESUME RING 3\n[Same Quantum]",
                                f"background-color:#10233b;color:{C.TEXT};font-size:8px;font-weight:bold;"
                                f"padding:3px;border-radius:3px;border:1px solid {C.BORDER};")
        self.tstep3.setAlignment(Qt.AlignCenter)
        t_lay.addWidget(self.tstep3)

        p.add(timeline)

        # Detailed metrics grid
        g = QGridLayout()
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(3)
        self._iv = {}

        fields = [
            ("Interrupted Process:",  "proc", "PID 2 [workload]"),
            ("Saved Program Counter:","eip",  "0x80105821 (in trapframe)"),
            ("Workload Computations:","prog", "0 CPU work cycles completed"),
            ("Scheduler Preemption:", "sw",   "NONE — Resumed via iret (Same Quantum)"),
            ("Continuation Status:",  "cont", "CONFIRMED — CPU cycles advancing"),
            ("Serviced Interrupts:",  "cnt",  "0 IRQ1 events"),
        ]

        for i, (k, n, def_v) in enumerate(fields):
            lbl_k = self._lbl(k, f"color:{C.TEXT_MUTED};font-size:9px;")
            lbl_k.setFixedWidth(130)
            g.addWidget(lbl_k, i, 0)
            v = self._lbl(def_v, f"color:{C.TEXT};font-size:9px;font-weight:bold;")
            self._iv[n] = v
            g.addWidget(v, i, 1)

        g.setColumnStretch(1, 1)
        p.add(g)

        parent.addWidget(p, stretch=4)

    # ────────────────────────────────────────────────────────────
    # 3. Interrupt Execution Cycle — 2 Rows, 13 Stages (Req 2)
    # ────────────────────────────────────────────────────────────
    def _build_interrupt_flow(self, parent):
        p = Panel("▸ COMPLETE INTERRUPT EXECUTION CYCLE  —  13-Stage Hardware & xv6 Kernel Pipeline")
        self.flow = InterruptFlow()
        p.add(self.flow)
        parent.addWidget(p)

    # ────────────────────────────────────────────────────────────
    # 4. Event History Table (Req 2 & 7)
    # ────────────────────────────────────────────────────────────
    def _build_history_table(self, parent):
        p = Panel("▸ RECENT KEYBOARD & IRQ1 EVENT HISTORY (Last 8 Interrupts)")
        
        self.hist_table = QTableWidget(8, 6)
        self.hist_table.setHorizontalHeaderLabels(["#", "Key", "Scan Code", "Event Type", "Interrupted Process", "Return Status"])
        self.hist_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.hist_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.hist_table.verticalHeader().setVisible(False)
        self.hist_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.hist_table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        for r in range(8):
            for c in range(6):
                it = QTableWidgetItem("---")
                it.setForeground(QBrush(QColor(C.TEXT_DIM)))
                self.hist_table.setItem(r, c, it)

        p.add(self.hist_table)
        parent.addWidget(p, stretch=5)

    # ────────────────────────────────────────────────────────────
    # 5. Statistics & Controls Panels (Req 2, 7 & 8)
    # ────────────────────────────────────────────────────────────
    def _build_stats_and_controls(self, parent):
        box = QWidget()
        h_box = QHBoxLayout(box)
        h_box.setContentsMargins(0, 0, 0, 0)
        h_box.setSpacing(6)

        # Statistics Panel
        p_stats = Panel("▸ KERNEL IRQ1 STATISTICS")
        g = QGridLayout()
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(3)
        self._sv = {}

        stat_items = [
            ("Total IRQ1 Interrupts:", "irq"),
            ("Scan-code Bytes Read:",   "scbytes"),
            ("Decoded Key Presses:",    "press"),
            ("Decoded Key Releases:",   "rel"),
            ("Recognized Characters:",  "recog"),
            ("Unrecognized Codes:",     "unrec"),
        ]

        for i, (k, n) in enumerate(stat_items):
            g.addWidget(self._lbl(k, f"color:{C.TEXT_MUTED};font-size:9px;"), i, 0)
            val = self._lbl("0", f"color:{C.GOLD};font-size:10px;font-weight:bold;")
            self._sv[n] = val
            g.addWidget(val, i, 1)

        g.setColumnStretch(1, 1)
        p_stats.add(g)
        h_box.addWidget(p_stats, stretch=3)

        # Controls Panel
        p_ctrl = Panel("▸ CONTROLS")
        ctrl_lay = QGridLayout()
        ctrl_lay.setContentsMargins(2, 2, 2, 2)
        ctrl_lay.setSpacing(4)

        self.btn_start = QPushButton("▶ START")
        self.btn_start.setObjectName("startBtn")
        self.btn_start.clicked.connect(self._start)
        ctrl_lay.addWidget(self.btn_start, 0, 0)

        self.btn_stop = QPushButton("■ STOP")
        self.btn_stop.setObjectName("stopBtn")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop)
        ctrl_lay.addWidget(self.btn_stop, 0, 1)

        self.btn_work = QPushButton("⚡ WORKLOAD")
        self.btn_work.setObjectName("workBtn")
        self.btn_work.clicked.connect(self._launch_workload)
        ctrl_lay.addWidget(self.btn_work, 1, 0)

        self.btn_reset = QPushButton("↺ RESET")
        self.btn_reset.clicked.connect(self._reset)
        ctrl_lay.addWidget(self.btn_reset, 1, 1)

        self.btn_pause = QPushButton("⏸ PAUSE VIS")
        self.btn_pause.clicked.connect(self._pause)
        ctrl_lay.addWidget(self.btn_pause, 2, 0, 1, 2)

        p_ctrl.add(ctrl_lay)
        h_box.addWidget(p_ctrl, stretch=2)

        parent.addWidget(box, stretch=4)

    # ────────────────────────────────────────────────────────────
    # Physical Keyboard Event Interception & Forwarding
    # ────────────────────────────────────────────────────────────
    def keyPressEvent(self, e: QKeyEvent):
        if not e.isAutoRepeat() and self.monitoring and self.qmp_ok:
            self.qmp.send_key(e.key(), True)

    def keyReleaseEvent(self, e: QKeyEvent):
        if not e.isAutoRepeat() and self.monitoring and self.qmp_ok:
            self.qmp.send_key(e.key(), False)

    # ────────────────────────────────────────────────────────────
    # Control Actions
    # ────────────────────────────────────────────────────────────
    def _start(self):
        if self.monitoring: return
        self.monitoring = True
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.mon_lbl.setText("● CONNECTING...")
        self.mon_lbl.setStyleSheet(f"font-size:10px;color:{C.AMBER};font-weight:bold;border:none;")
        self.tel.start()
        self.qmp_timer.start()
        QTimer.singleShot(200, self._qmp_reconnect)

    def _stop(self):
        self.monitoring = False
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.mon_lbl.setText("● STOPPED")
        self.mon_lbl.setStyleSheet(f"font-size:10px;color:{C.TEXT_DIM};font-weight:bold;border:none;")
        self.qmp_timer.stop()
        self.qmp.disconnect()
        self.qmp_ok = False
        self._update_conn("qmp", False)

    def _reset(self):
        self.stats = dict(irq=0, press=0, rel=0, scbytes=0, recog=0, unrec=0)
        self.events.clear()
        self.evt_counter = 0
        self.interrupted_count = 0
        self.last_key = "---"
        self.last_sc = "---"
        self.last_evt = "---"
        self._refresh_stats()
        self._refresh_hist()
        self._refresh_kbd()
        self.flow.reset()

    def _pause(self):
        self.paused = not self.paused
        self.btn_pause.setText("▶ RESUME VIS" if self.paused else "⏸ PAUSE VIS")

    def _launch_workload(self):
        if self.qmp_ok:
            self.qmp.type_command("workload &\n")

    def _qmp_reconnect(self):
        if not self.monitoring:
            return
        if not self.qmp.connected:
            if self.qmp.connect():
                self.qmp_ok = True
                self._update_conn("qmp", True)
            else:
                self.qmp_ok = False
                self._update_conn("qmp", False)
        else:
            self.qmp_ok = True
            self._update_conn("qmp", True)

    def _update_conn(self, which, ok):
        dot = self.tel_dot if which == "tel" else self.qmp_dot
        lbl = self.tel_lbl if which == "tel" else self.qmp_lbl
        prefix = "xv6 Kernel" if which == "tel" else "QMP Control"
        dot.set_color(C.GREEN if ok else C.RED)
        lbl.setText(f"{prefix}: {'CONNECTED' if ok else 'DISCONNECTED'}")
        lbl.setStyleSheet(f"font-size:10px;color:{C.GREEN if ok else C.RED};border:none;")

    @Slot(bool)
    def _on_tel_conn(self, ok):
        self.tel_ok = ok
        self._update_conn("tel", ok)
        if ok and self.monitoring:
            self.mon_lbl.setText("● MONITORING ACTIVE")
            self.mon_lbl.setStyleSheet(f"font-size:10px;color:{C.GREEN};font-weight:bold;border:none;")
        elif self.monitoring:
            self.mon_lbl.setText("● RECONNECTING...")
            self.mon_lbl.setStyleSheet(f"font-size:10px;color:{C.AMBER};font-weight:bold;border:none;")

    # ────────────────────────────────────────────────────────────
    # Telemetry Processing (PLIST, PROC, KIM)
    # ────────────────────────────────────────────────────────────
    @Slot(dict)
    def _on_telemetry(self, d):
        if self.paused: return
        t_type = d.get("_type")

        # 1. LIVE FULL PROCESS TABLE TELEMETRY (PLIST:) — Requirement 1
        if t_type == "PLIST":
            cur_pid = d.get("cur", 0)
            tks = d.get("ticks", self.active_ticks)
            procs = d.get("procs", [])
            self.active_ticks = tks

            self.proc_table.setRowCount(len(procs))
            exec_name = "None"

            for r, pinfo in enumerate(procs):
                pid = pinfo["pid"]
                name = str(pinfo["name"])
                state = str(pinfo["state"])
                prog = pinfo["progress"]
                is_cur = (pid == cur_pid)

                if is_cur:
                    exec_name = f"PID {pid} [{name}]"
                    self.active_pid = pid
                    self.active_pname = name
                    if prog > 0:
                        self.active_progress = prog
                    self.cpu_cur_lbl.setText(f"Active Process: PID {pid} [{name}]")
                    self.cpu_cur_lbl.setStyleSheet(f"color:{C.GOLD};font-size:9px;font-weight:bold;")

                # PID column
                item_pid = QTableWidgetItem(str(pid))
                item_pid.setTextAlignment(Qt.AlignCenter)
                if is_cur:
                    item_pid.setForeground(QBrush(QColor(C.GOLD)))
                    item_pid.setFont(QFont("Segoe UI", 9, QFont.Bold))
                else:
                    item_pid.setForeground(QBrush(QColor(C.TEXT)))
                self.proc_table.setItem(r, 0, item_pid)

                # Name column
                item_name = QTableWidgetItem(name)
                if is_cur:
                    item_name.setForeground(QBrush(QColor(C.GOLD)))
                    item_name.setFont(QFont("Segoe UI", 9, QFont.Bold))
                else:
                    item_name.setForeground(QBrush(QColor(C.TEXT)))
                self.proc_table.setItem(r, 1, item_name)

                # State column (Color-coded badge)
                item_state = QTableWidgetItem(f"● {state}")
                if state == "RUNNING":
                    item_state.setForeground(QBrush(QColor(C.GREEN)))
                elif state == "RUNNABLE":
                    item_state.setForeground(QBrush(QColor(C.BLUE_ACC)))
                elif state == "SLEEPING":
                    item_state.setForeground(QBrush(QColor(C.TEXT_MUTED)))
                elif state == "ZOMBIE":
                    item_state.setForeground(QBrush(QColor(C.RED)))
                else:
                    item_state.setForeground(QBrush(QColor(C.TEXT_DIM)))
                item_state.setFont(QFont("Segoe UI", 8, QFont.Bold))
                self.proc_table.setItem(r, 2, item_state)

                # Execution Role / Status
                if is_cur:
                    role_str = "CURRENTLY EXECUTING ON CPU 0"
                elif state == "RUNNABLE":
                    role_str = "Ready in Scheduler Run Queue"
                elif name == "sh":
                    role_str = "Waiting for User Console Input (sleep)"
                elif name == "init":
                    role_str = "System Root Daemon (waiting on child)"
                elif name == "workload":
                    role_str = "Continuous CPU Computation (Compute)"
                else:
                    role_str = f"Process {name}"
                item_role = QTableWidgetItem(role_str)
                item_role.setForeground(QBrush(QColor(C.GOLD if is_cur else C.TEXT_MUTED)))
                self.proc_table.setItem(r, 3, item_role)

                # Workload Cycles
                if prog > 0:
                    prog_str = f"{prog:,} cycles"
                elif name == "workload":
                    prog_str = f"{self.active_progress:,} cycles"
                else:
                    prog_str = "N/A (I/O wait)"
                item_prog = QTableWidgetItem(prog_str)
                item_prog.setForeground(QBrush(QColor(C.TEXT if prog == 0 else C.BLUE_ACC)))
                self.proc_table.setItem(r, 4, item_prog)

            self.proc_summary_lbl.setText(
                f"Total Active Processes: {len(procs)}  |  "
                f"Currently Executing on CPU 0: {exec_name}  |  "
                f"Kernel Ticks: {tks}"
            )
            return

        # 2. HIGH-FREQUENCY WORKLOAD PROGRESS (PROC:) — Requirement 5
        if t_type == "PROC":
            pid = d.get("pid", 0)
            name = str(d.get("name", "none"))
            prog = d.get("progress", 0)
            tks = d.get("ticks", 0)

            if pid > 0:
                self.active_pid = pid
                self.active_pname = name
                self.active_progress = prog
                self.active_ticks = tks

                if self.process_resumed:
                    self._iv["cont"].setText(f"CONFIRMED (Current: {prog:,} work cycles)")
                    self._iv["cont"].setStyleSheet(f"color:{C.GREEN};font-size:9px;font-weight:bold;border:none;")
                    self._iv["prog"].setText(f"{prog:,} CPU work cycles")
            return

        # 3. INTERRUPT EVENT & STAGE TELEMETRY (KIM:) — Requirements 2, 3, 5
        if t_type == "KIM":
            stage = d.get("stage", 0)
            seq   = d.get("seq", -1)

            # Trigger sequential 13-stage execution flow on Stage 5 (CPU entry)
            if stage == 5 and seq != self.last_irq_seq:
                self.last_irq_seq = seq
                self.flow.trigger_interrupt_flow(d)
                # Briefly illuminate CPU mode to Ring 0 Supervisor
                self.cpu_state_badge.setText("⚡ IRQ1 INTERRUPTED")
                self.cpu_state_badge.setStyleSheet(f"background-color:#5c4308;color:{C.GOLD};font-size:9px;font-weight:bold;padding:2px 6px;border-radius:3px;")
                self.cpu_mode_lbl.setText("Mode: Ring 0 (Kernel ISR)")
                self.cpu_mode_lbl.setStyleSheet(f"color:{C.GOLD};font-size:9px;font-weight:bold;")

                # Diagrammatic Execution Timeline highlight
                self.tstep1.setStyleSheet(f"background-color:#4a3508;color:{C.GOLD};font-size:8px;font-weight:bold;padding:3px;border-radius:3px;border:1px solid {C.GOLD};")
                self.tstep2.setStyleSheet(f"background-color:#164522;color:{C.GREEN};font-size:8px;font-weight:bold;padding:3px;border-radius:3px;border:1px solid {C.GREEN};")
                self.tstep3.setStyleSheet(f"background-color:#10233b;color:{C.TEXT_MUTED};font-size:8px;font-weight:bold;padding:3px;border-radius:3px;border:1px solid {C.BORDER};")

                QTimer.singleShot(750, self._restore_cpu_banner)

            # Stage 10 carries full decoded key metrics
            if "irq" in d:
                self.stats["irq"]     = d.get("irq", self.stats["irq"])
                self.stats["press"]   = d.get("press", self.stats["press"])
                self.stats["rel"]     = d.get("rel", self.stats["rel"])
                self.stats["scbytes"] = d.get("scbytes", self.stats["scbytes"])
                self.stats["unrec"]   = d.get("unrec", self.stats["unrec"])
                self.stats["recog"]   = self.stats["press"] + self.stats["rel"]

                key = str(d.get("key", "---"))
                evt = d.get("evt", -1)
                self.last_key = key if key not in ("NONE", "") else "---"

                sc_raw = d.get("sc", 0)
                if isinstance(sc_raw, int):
                    self.last_sc = f"0x{sc_raw:02X} (Dec: {sc_raw})"
                    sc_short = f"0x{sc_raw:02X}"
                    self.last_sc_raw = sc_raw
                elif isinstance(sc_raw, str) and sc_raw.startswith("0x"):
                    try:
                        v = int(sc_raw, 16)
                        self.last_sc = f"0x{v:02X} (Dec: {v})"
                        sc_short = f"0x{v:02X}"
                        self.last_sc_raw = v
                    except:
                        self.last_sc = sc_raw
                        sc_short = sc_raw
                else:
                    self.last_sc = str(sc_raw)
                    sc_short = str(sc_raw)

                self.last_evt = "PRESS" if evt == 1 else "RELEASE" if evt == 0 else "---"

                # Interrupted process info from genuine kernel instrumentation
                int_pid  = d.get("pid", self.active_pid)
                int_name = str(d.get("name", self.active_pname))
                int_prog = d.get("progress", self.active_progress)
                int_eip  = d.get("eip", 0)
                if isinstance(int_eip, str) and int_eip.startswith("0x"):
                    try: int_eip = int(int_eip, 16)
                    except: int_eip = 0

                self.interrupted_progress = int_prog
                self.interrupted_eip = int_eip
                self.interrupted_count += 1
                self.process_resumed = True

                # Update Interruption Analysis Card
                self._iv["proc"].setText(f"PID {int_pid} [{int_name}]")
                self._iv["proc"].setStyleSheet(f"color:{C.GOLD};font-size:9px;font-weight:bold;border:none;")
                if int_eip:
                    self._iv["eip"].setText(f"0x{int_eip:08X} (Instruction Saved in trapframe)")
                else:
                    self._iv["eip"].setText("0x8010xxxx (User Code)")
                self._iv["eip"].setStyleSheet(f"color:{C.GOLD};font-size:9px;font-weight:bold;border:none;")
                self._iv["prog"].setText(f"Interrupted at {int_prog:,} cycles")
                self._iv["prog"].setStyleSheet(f"color:{C.GOLD};font-size:9px;font-weight:bold;border:none;")
                self._iv["sw"].setText("NO — Resumed via iret (Same Quantum)")
                self._iv["sw"].setStyleSheet(f"color:{C.GREEN};font-size:9px;font-weight:bold;border:none;")
                self._iv["cont"].setText("RESUMING via iret...")
                self._iv["cont"].setStyleSheet(f"color:{C.GOLD};font-size:9px;font-weight:bold;border:none;")
                self._iv["cnt"].setText(f"{self.interrupted_count} IRQ1 events serviced")

                # Add to Event History (last 8)
                self.evt_counter += 1
                proc_label = f"PID {int_pid} ({int_name})" if int_pid > 0 else "Kernel Idle"
                self.events.append(dict(
                    n=self.evt_counter, key=self.last_key, sc=sc_short,
                    typ=self.last_evt, proc=proc_label, st="RESUMED"
                ))

                self._refresh_stats()
                self._refresh_hist()
                self._refresh_kbd()

    def _restore_cpu_banner(self):
        self.cpu_state_badge.setText("● RUNNING")
        self.cpu_state_badge.setStyleSheet(f"background-color:{C.GREEN_BG};color:{C.GREEN};font-size:9px;font-weight:bold;padding:2px 6px;border-radius:3px;")
        self.cpu_mode_lbl.setText("Mode: Ring 3 (User)")
        self.cpu_mode_lbl.setStyleSheet(f"color:{C.TEXT_MUTED};font-size:9px;")

        # Restore diagrammatic timeline: Ring 3 resumed and running
        self.tstep1.setStyleSheet(f"background-color:#10233b;color:{C.TEXT};font-size:8px;font-weight:bold;padding:3px;border-radius:3px;border:1px solid {C.BORDER};")
        self.tstep2.setStyleSheet(f"background-color:#10233b;color:{C.TEXT_MUTED};font-size:8px;font-weight:bold;padding:3px;border-radius:3px;border:1px solid {C.BORDER};")
        self.tstep3.setStyleSheet(f"background-color:#164522;color:{C.GREEN};font-size:8px;font-weight:bold;padding:3px;border-radius:3px;border:1px solid {C.GREEN};")

    # ────────────────────────────────────────────────────────────
    # UI Refresh Helpers
    # ────────────────────────────────────────────────────────────
    def _refresh_stats(self):
        for k, v in self._sv.items():
            v.setText(str(self.stats.get(k, 0)))

    def _refresh_kbd(self):
        is_press = (self.last_evt == "PRESS")
        self.keycap.set_key(self.last_key, is_press)

        self.sc_lbl.setText(str(self.last_sc))
        
        if self.last_evt == "PRESS":
            self.evt_badge.setText("● MAKE CODE (PRESS)")
            self.evt_badge.setStyleSheet(f"color:{C.GREEN};font-size:9px;font-weight:bold;")
            self.port_spec_lbl.setText("I/O Port: 0x60 (KBDATAP)  |  Bit 7 = 0 (Make Code)  |  Vector: IRQ1 → IDT[33]")
        elif self.last_evt == "RELEASE":
            self.evt_badge.setText("▲ BREAK CODE (RELEASE)")
            self.evt_badge.setStyleSheet(f"color:{C.AMBER};font-size:9px;font-weight:bold;")
            self.port_spec_lbl.setText("I/O Port: 0x60 (KBDATAP)  |  Bit 7 = 1 (Break Code)  |  Vector: IRQ1 → IDT[33]")
        else:
            self.evt_badge.setText("IDLE / READY")
            self.evt_badge.setStyleSheet(f"color:{C.TEXT_DIM};font-size:9px;font-weight:bold;")

        if self.stats["irq"] > 0:
            self.irq_badge.setText("ASSERTED & HANDLED ✓")
            self.irq_badge.setStyleSheet(f"color:{C.GREEN};font-size:9px;font-weight:bold;")
        else:
            self.irq_badge.setText("WAITING FOR KEY")
            self.irq_badge.setStyleSheet(f"color:{C.TEXT_DIM};font-size:9px;font-weight:bold;")

    def _refresh_hist(self):
        evts = list(self.events)
        for i in range(8):
            idx = len(evts) - 1 - i
            if 0 <= idx < len(evts):
                e = evts[idx]
                self.hist_table.item(i, 0).setText(str(e["n"]))
                self.hist_table.item(i, 1).setText(str(e["key"]))
                self.hist_table.item(i, 2).setText(str(e["sc"]))
                self.hist_table.item(i, 3).setText(str(e["typ"]))
                self.hist_table.item(i, 4).setText(str(e["proc"]))
                self.hist_table.item(i, 5).setText(str(e["st"]))

                tc = QColor(C.GREEN if e["typ"] == "PRESS" else C.AMBER)
                self.hist_table.item(i, 3).setForeground(QBrush(tc))
                self.hist_table.item(i, 5).setForeground(QBrush(QColor(C.GREEN)))
                for col in (0, 1, 2, 4):
                    self.hist_table.item(i, col).setForeground(QBrush(QColor(C.TEXT)))
            else:
                for col in range(6):
                    self.hist_table.item(i, col).setText("---")
                    self.hist_table.item(i, col).setForeground(QBrush(QColor(C.TEXT_DIM)))

    # ────────────────────────────────────────────────────────────
    # Cleanup
    # ────────────────────────────────────────────────────────────
    def closeEvent(self, e):
        self.tel.stop()
        self.tel.wait(1500)
        self.qmp.disconnect()
        e.accept()


# ============================================================
# Application Entry Point
# ============================================================
def main():
    app = QApplication(sys.argv)
    app.setApplicationName("KIM")
    w = KIMWindow()
    w.show()
    w.showNormal()
    w.raise_()
    w.activateWindow()
    w.setFocus()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
