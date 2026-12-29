#!/usr/bin/env python3
"""tapboard — Zero-dependency TUI visualizer & ch57x-keyboard-tool programmer for 1189:8890 macropad."""

from __future__ import annotations

import argparse
import ctypes
import errno
import glob
import json
import os
import re
import select
import shutil
import struct
import subprocess
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

IS_WINDOWS = os.name == "nt"

try:
    import curses as _curses_mod
except ImportError:
    _curses_mod = None

# Active UI backend (real `curses` on POSIX by default, or `_AnsiCurses` on Windows / `--ansi`)
ui = _curses_mod

# Native Linux struct input_event: 64-bit timeval (or native long) + type, code, value
EVENT_STRUCT = struct.Struct("llHHi") if not IS_WINDOWS else struct.Struct("<qqHHi")

VID_HEX = "1189"
PID_HEX = "8890"

EV_KEY = 0x01
EV_REL = 0x02

REL_X = 0x00
REL_Y = 0x01
REL_HWHEEL = 0x06
REL_WHEEL = 0x08

DEFAULT_GLOB = "/dev/input/by-id/usb-1189_8890-*event*"
BASE_DIR = Path(__file__).resolve().parent
KEYMAP_PATH = BASE_DIR / "keymap.json"
CONFIG_PATH = BASE_DIR / "macropad.yaml"

ORIENTATIONS = ["normal", "upsidedown", "clockwise", "counterclockwise"]
MAX_LAYERS = 3

BIND_ORDER = [
    "K1",
    "K2",
    "K3",
    "K4",
    "K5",
    "K6",
    "KNOB_CCW",
    "KNOB_CW",
    "KNOB_PRESS",
]

EDIT_GRID = [
    # row 0
    ["K1", "K2", "K3", "KNOB_CCW"],
    # row 1
    ["K4", "K5", "K6", "KNOB_PRESS"],
    # row 2 (knob extra)
    ["K4", "K5", "K6", "KNOB_CW"],
]

EDIT_ORDER = [
    "K1", "K2", "K3",
    "K4", "K5", "K6",
    "KNOB_CCW", "KNOB_PRESS", "KNOB_CW",
]

SLOT_LABELS = {
    "K1": "Key 1 (top-left, red)",
    "K2": "Key 2 (top-mid, brown)",
    "K3": "Key 3 (top-right, brown)",
    "K4": "Key 4 (bot-left, red)",
    "K5": "Key 5 (bot-mid, brown)",
    "K6": "Key 6 (bot-right, brown)",
    "KNOB_CCW": "Knob turn CCW",
    "KNOB_CW": "Knob turn CW",
    "KNOB_PRESS": "Knob press",
}

KEY_LAYOUT = [
    ("K1", 0, 0, "red"),
    ("K2", 0, 1, "brown"),
    ("K3", 0, 2, "brown"),
    ("K4", 1, 0, "red"),
    ("K5", 1, 1, "brown"),
    ("K6", 1, 2, "brown"),
]

# Canonical modifier codes -> short tag
MOD_CODES: Dict[int, str] = {
    29: "CTRL",   # KEY_LEFTCTRL
    97: "CTRL",   # KEY_RIGHTCTRL
    42: "SHIFT",  # KEY_LEFTSHIFT
    54: "SHIFT",  # KEY_RIGHTSHIFT
    56: "ALT",    # KEY_LEFTALT
    100: "ALT",   # KEY_RIGHTALT
    125: "META",  # KEY_LEFTMETA
    126: "META",  # KEY_RIGHTMETA
}

MOD_SHORT = {
    "CTRL": "C",
    "SHIFT": "S",
    "ALT": "A",
    "META": "M",
}

# ch57x-keyboard-tool modifier aliases -> (evdev_mod_group, evdev_key_code)
CH57X_MODS: Dict[str, Tuple[str, int]] = {
    "ctrl": ("CTRL", 29),
    "shift": ("SHIFT", 42),
    "alt": ("ALT", 56),
    "opt": ("ALT", 56),
    "win": ("META", 125),
    "cmd": ("META", 125),
    "rctrl": ("CTRL", 97),
    "rshift": ("SHIFT", 54),
    "ralt": ("ALT", 100),
    "ropt": ("ALT", 100),
    "rwin": ("META", 126),
    "rcmd": ("META", 126),
}

# ch57x-keyboard-tool key name -> Linux input-event KEY_* name
CH57X_TO_LINUX_KEY: Dict[str, str] = {
    "enter": "KEY_ENTER",
    "escape": "KEY_ESC",
    "esc": "KEY_ESC",
    "backspace": "KEY_BACKSPACE",
    "tab": "KEY_TAB",
    "space": "KEY_SPACE",
    "minus": "KEY_MINUS",
    "equal": "KEY_EQUAL",
    "leftbracket": "KEY_LEFTBRACE",
    "rightbracket": "KEY_RIGHTBRACE",
    "backslash": "KEY_BACKSLASH",
    "nonushash": "KEY_102ND",
    "semicolon": "KEY_SEMICOLON",
    "quote": "KEY_APOSTROPHE",
    "grave": "KEY_GRAVE",
    "comma": "KEY_COMMA",
    "dot": "KEY_DOT",
    "slash": "KEY_SLASH",
    "capslock": "KEY_CAPSLOCK",
    "printscreen": "KEY_SYSRQ",
    "macbrightnessdown": "KEY_BRIGHTNESSDOWN",
    "macbrightnessup": "KEY_BRIGHTNESSUP",
    "insert": "KEY_INSERT",
    "home": "KEY_HOME",
    "pageup": "KEY_PAGEUP",
    "delete": "KEY_DELETE",
    "end": "KEY_END",
    "pagedown": "KEY_PAGEDOWN",
    "right": "KEY_RIGHT",
    "left": "KEY_LEFT",
    "down": "KEY_DOWN",
    "up": "KEY_UP",
    "numlock": "KEY_NUMLOCK",
    "numpadslash": "KEY_KPSLASH",
    "numpadasterisk": "KEY_KPASTERISK",
    "numpadminus": "KEY_KPMINUS",
    "numpadplus": "KEY_KPPLUS",
    "numpadenter": "KEY_KPENTER",
    "numpad1": "KEY_KP1",
    "numpad2": "KEY_KP2",
    "numpad3": "KEY_KP3",
    "numpad4": "KEY_KP4",
    "numpad5": "KEY_KP5",
    "numpad6": "KEY_KP6",
    "numpad7": "KEY_KP7",
    "numpad8": "KEY_KP8",
    "numpad9": "KEY_KP9",
    "numpad0": "KEY_KP0",
    "numpaddot": "KEY_KPDOT",
    "numpadequal": "KEY_KPEQUAL",
    "nonusbackslash": "KEY_102ND",
    "application": "KEY_COMPOSE",
    "power": "KEY_POWER",
}

CH57X_MEDIA_KEYS: Dict[str, str] = {
    "next": "KEY_NEXTSONG",
    "previous": "KEY_PREVIOUSSONG",
    "prev": "KEY_PREVIOUSSONG",
    "stop": "KEY_STOPCD",
    "play": "KEY_PLAYPAUSE",
    "mute": "KEY_MUTE",
    "volumeup": "KEY_VOLUMEUP",
    "volumedown": "KEY_VOLUMEDOWN",
    "favorites": "KEY_BOOKMARKS",
    "calculator": "KEY_CALC",
    "screenlock": "KEY_SCREENLOCK",
}

KNOB_POINTERS = [
    (0, -1, "│"),   # 12 o'clock
    (1, -1, "/"),   # 1
    (2, -1, "/"),   # 2
    (2, 0, "─"),    # 3
    (2, 1, "\\"),   # 4
    (1, 1, "\\"),   # 5
    (0, 1, "│"),    # 6
    (-1, 1, "/"),   # 7
    (-2, 1, "/"),   # 8
    (-2, 0, "─"),   # 9
    (-2, -1, "\\"), # 10
    (-1, -1, "\\"), # 11
]

FALLBACK_KEYS = {
    1: "KEY_ESC", 2: "KEY_1", 3: "KEY_2", 4: "KEY_3", 5: "KEY_4", 6: "KEY_5",
    7: "KEY_6", 8: "KEY_7", 9: "KEY_8", 10: "KEY_9", 11: "KEY_0",
    12: "KEY_MINUS", 13: "KEY_EQUAL", 14: "KEY_BACKSPACE", 15: "KEY_TAB",
    16: "KEY_Q", 17: "KEY_W", 18: "KEY_E", 19: "KEY_R", 20: "KEY_T",
    21: "KEY_Y", 22: "KEY_U", 23: "KEY_I", 24: "KEY_O", 25: "KEY_P",
    26: "KEY_LEFTBRACE", 27: "KEY_RIGHTBRACE", 28: "KEY_ENTER",
    29: "KEY_LEFTCTRL", 30: "KEY_A", 31: "KEY_S", 32: "KEY_D", 33: "KEY_F",
    34: "KEY_G", 35: "KEY_H", 36: "KEY_J", 37: "KEY_K", 38: "KEY_L",
    39: "KEY_SEMICOLON", 40: "KEY_APOSTROPHE", 41: "KEY_GRAVE",
    42: "KEY_LEFTSHIFT", 43: "KEY_BACKSLASH", 44: "KEY_Z", 45: "KEY_X",
    46: "KEY_C", 47: "KEY_V", 48: "KEY_B", 49: "KEY_N", 50: "KEY_M",
    51: "KEY_COMMA", 52: "KEY_DOT", 53: "KEY_SLASH", 54: "KEY_RIGHTSHIFT",
    55: "KEY_KPASTERISK", 56: "KEY_LEFTALT", 57: "KEY_SPACE",
    58: "KEY_CAPSLOCK", 59: "KEY_F1", 60: "KEY_F2", 61: "KEY_F3", 62: "KEY_F4",
    63: "KEY_F5", 64: "KEY_F6", 65: "KEY_F7", 66: "KEY_F8", 67: "KEY_F9",
    68: "KEY_F10", 69: "KEY_NUMLOCK", 71: "KEY_KP7", 72: "KEY_KP8",
    73: "KEY_KP9", 74: "KEY_KPMINUS", 75: "KEY_KP4", 76: "KEY_KP5",
    77: "KEY_KP6", 78: "KEY_KPPLUS", 79: "KEY_KP1", 80: "KEY_KP2",
    81: "KEY_KP3", 82: "KEY_KP0", 83: "KEY_KPDOT", 86: "KEY_102ND",
    87: "KEY_F11", 88: "KEY_F12", 96: "KEY_KPENTER", 97: "KEY_RIGHTCTRL",
    98: "KEY_KPSLASH", 99: "KEY_SYSRQ", 100: "KEY_RIGHTALT",
    102: "KEY_HOME", 103: "KEY_UP", 104: "KEY_PAGEUP", 105: "KEY_LEFT",
    106: "KEY_RIGHT", 107: "KEY_END", 108: "KEY_DOWN", 109: "KEY_PAGEDOWN",
    110: "KEY_INSERT", 111: "KEY_DELETE", 113: "KEY_MUTE",
    114: "KEY_VOLUMEDOWN", 115: "KEY_VOLUMEUP", 116: "KEY_POWER",
    117: "KEY_KPEQUAL", 125: "KEY_LEFTMETA", 126: "KEY_RIGHTMETA",
    127: "KEY_COMPOSE", 140: "KEY_CALC", 152: "KEY_SCREENLOCK",
    156: "KEY_BOOKMARKS", 163: "KEY_NEXTSONG",
    164: "KEY_PLAYPAUSE", 165: "KEY_PREVIOUSSONG", 166: "KEY_STOPCD",
    183: "KEY_F13", 184: "KEY_F14", 185: "KEY_F15", 186: "KEY_F16",
    187: "KEY_F17", 188: "KEY_F18", 189: "KEY_F19", 190: "KEY_F20",
    191: "KEY_F21", 192: "KEY_F22", 193: "KEY_F23", 194: "KEY_F24",
    224: "KEY_BRIGHTNESSDOWN", 225: "KEY_BRIGHTNESSUP",
    272: "BTN_LEFT", 273: "BTN_RIGHT", 274: "BTN_MIDDLE",
}

FALLBACK_RELS = {
    REL_X: "REL_X",
    REL_Y: "REL_Y",
    REL_HWHEEL: "REL_HWHEEL",
    REL_WHEEL: "REL_WHEEL",
}


def load_code_names() -> Tuple[Dict[int, str], Dict[int, str]]:
    """Parse Linux input-event-codes.h for readable KEY_/BTN_/REL_ names."""
    keys = dict(FALLBACK_KEYS)
    rels = dict(FALLBACK_RELS)
    header = Path("/usr/include/linux/input-event-codes.h")
    if not header.is_file():
        return keys, rels

    pattern = re.compile(r"^#define\s+((?:KEY|BTN|REL)_[A-Z0-9_]+)\s+(0x[0-9a-fA-F]+|\d+)\b")
    try:
        for line in header.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = pattern.match(line)
            if not m:
                continue
            name, raw_val = m.group(1), m.group(2)
            val = int(raw_val, 0)
            if name.startswith("REL_"):
                rels.setdefault(val, name)
            else:
                keys.setdefault(val, name)
    except OSError:
        pass
    return keys, rels


KEY_NAMES, REL_NAMES = load_code_names()
NAME_TO_KEYCODE: Dict[str, int] = {}
for _code, _name in KEY_NAMES.items():
    NAME_TO_KEYCODE.setdefault(_name, _code)

LINUX_KEY_TO_CH57X: Dict[int, str] = {}
for _spec, _lname in {**CH57X_TO_LINUX_KEY, **CH57X_MEDIA_KEYS}.items():
    _code = NAME_TO_KEYCODE.get(_lname)
    if _code is not None and _spec not in ("esc", "previous", "opt", "cmd", "ropt", "rcmd"):
        LINUX_KEY_TO_CH57X.setdefault(_code, _spec)
for _spec, (_grp, _code) in CH57X_MODS.items():
    if _spec not in ("opt", "cmd", "ropt", "rcmd"):
        LINUX_KEY_TO_CH57X.setdefault(_code, _spec)
for _ch in "abcdefghijklmnopqrstuvwxyz0123456789":
    _code = NAME_TO_KEYCODE.get(f"KEY_{_ch.upper()}")
    if _code is not None:
        LINUX_KEY_TO_CH57X[_code] = _ch
for _n in range(1, 25):
    _code = NAME_TO_KEYCODE.get(f"KEY_F{_n}")
    if _code is not None:
        LINUX_KEY_TO_CH57X[_code] = f"f{_n}"


def short_key_name(code: int) -> str:
    raw = KEY_NAMES.get(code, f"K{code}")
    is_btn = raw.startswith("BTN_")
    name = raw
    for prefix in ("KEY_", "BTN_"):
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    if is_btn:
        btn_map = {"LEFT": "BTN_L", "RIGHT": "BTN_R", "MIDDLE": "BTN_M"}
        return btn_map.get(name, f"B_{name}")

    replacements = {
        "VOLUMEUP": "VOL+",
        "VOLUMEDOWN": "VOL-",
        "PLAYPAUSE": "PLAY",
        "NEXTSONG": "NEXT",
        "PREVIOUSSONG": "PREV",
        "STOPCD": "STOP",
        "BACKSPACE": "BKSP",
        "DELETE": "DEL",
        "INSERT": "INS",
        "PAGEUP": "PGUP",
        "PAGEDOWN": "PGDN",
        "LEFTCTRL": "LCTRL",
        "RIGHTCTRL": "RCTRL",
        "LEFTSHIFT": "LSHF",
        "RIGHTSHIFT": "RSHF",
        "LEFTALT": "LALT",
        "RIGHTALT": "RALT",
        "LEFTMETA": "LMETA",
        "RIGHTMETA": "RMETA",
    }
    return replacements.get(name, name)


def iface_tag(path: str) -> str:
    base = os.path.basename(path)
    m = re.search(r"(if\d+)", base)
    return m.group(1) if m else "if00"


def format_token_label(token: str) -> str:
    # Format: if00:KEY:46[+CTRL+SHIFT] or if03:REL:8:+
    parts = token.split(":")
    if len(parts) < 3:
        return token[:9]
    kind = parts[1]
    if kind == "KEY":
        body = parts[2]
        if "+" in body:
            code_str, *mods = body.split("+")
            mod_prefix = "".join(f"{MOD_SHORT.get(m, m[0])}+" for m in mods)
            return f"{mod_prefix}{short_key_name(int(code_str))}"[:9]
        return short_key_name(int(body))[:9]
    if kind == "REL" and len(parts) >= 4:
        code = int(parts[2])
        sign = parts[3]
        if code == REL_WHEEL:
            return f"WHL{sign}"
        if code == REL_HWHEEL:
            return f"HWL{sign}"
        return f"R{code}{sign}"
    return token[:9]


def token_to_ch57x(token: str) -> str:
    """Best-effort convert a learned evdev token into ch57x-keyboard-tool syntax."""
    parts = token.split(":")
    if len(parts) < 3:
        return "a"
    kind = parts[1]
    if kind == "REL" and len(parts) >= 4:
        code = int(parts[2])
        sign = parts[3]
        if code == REL_WHEEL:
            return "wheel(1)" if sign == "+" else "wheel(-1)"
        return "wheel(1)" if sign == "+" else "wheel(-1)"
    if kind == "KEY":
        body = parts[2]
        mods: List[str] = []
        if "+" in body:
            code_str, *raw_mods = body.split("+")
            code = int(code_str)
            mod_map = {"CTRL": "ctrl", "SHIFT": "shift", "ALT": "alt", "META": "win"}
            mods = [mod_map[m] for m in raw_mods if m in mod_map]
        else:
            code = int(body)
        if code == 272:
            return "click(left)"
        if code == 273:
            return "click(right)"
        if code == 274:
            return "click(middle)"
        key_spec = LINUX_KEY_TO_CH57X.get(code, "")
        if not key_spec:
            return "a"
        if mods:
            return "-".join(mods + [key_spec])
        return key_spec
    return "a"


def ch57x_to_token(spec: str) -> Optional[str]:
    """Best-effort convert ch57x-keyboard-tool spec into Linux evdev token."""
    s = spec.strip().lower()
    if not s:
        return None

    # Mouse wheel: wheel(-1) / wheel(1)
    m = re.fullmatch(r"wheel\(\s*([+-]?\d+)\s*\)", s)
    if m:
        amt = int(m.group(1))
        if amt == 0:
            return None
        return f"if03:REL:{REL_WHEEL}:{'+' if amt > 0 else '-'}"

    # Mouse click: click(left) / click(right) / click(middle)
    m = re.fullmatch(r"click\(\s*([a-z+]+)\s*\)", s)
    if m:
        btn = m.group(1).split("+")[0]
        btn_code = {"left": 272, "right": 273, "middle": 274}.get(btn)
        return f"if03:KEY:{btn_code}" if btn_code is not None else None

    # Media keys (emitted on if02)
    if s in CH57X_MEDIA_KEYS:
        code = NAME_TO_KEYCODE.get(CH57X_MEDIA_KEYS[s])
        return f"if02:KEY:{code}" if code is not None else None

    # Solo modifier
    if s in CH57X_MODS:
        return f"if00:KEY:{CH57X_MODS[s][1]}"

    # Chord or single standard key: e.g. ctrl-shift-p, ctrl-up, f13, minus
    parts = [p for p in s.split("-") if p]
    if not parts:
        return None
    mod_groups: Set[str] = set()
    key_part = parts[-1]
    for p in parts[:-1]:
        if p in CH57X_MODS:
            mod_groups.add(CH57X_MODS[p][0])
        else:
            return None

    code: Optional[int] = None
    if len(key_part) == 1 and key_part.isalnum():
        code = NAME_TO_KEYCODE.get(f"KEY_{key_part.upper()}")
    elif re.fullmatch(r"f([1-9]|1\d|2[0-4])", key_part):
        code = NAME_TO_KEYCODE.get(f"KEY_{key_part.upper()}")
    elif key_part in CH57X_TO_LINUX_KEY:
        code = NAME_TO_KEYCODE.get(CH57X_TO_LINUX_KEY[key_part])
    elif key_part in CH57X_MODS:
        code = CH57X_MODS[key_part][1]

    if code is None:
        return None
    if mod_groups and code not in MOD_CODES:
        return f"if00:KEY:{code}+{'+'.join(sorted(mod_groups))}"
    return f"if00:KEY:{code}"


def find_ch57x_tool() -> Optional[str]:
    found = shutil.which("ch57x-keyboard-tool")
    if found:
        return found
    exe_name = "ch57x-keyboard-tool.exe" if IS_WINDOWS else "ch57x-keyboard-tool"
    candidates = [
        BASE_DIR / exe_name,
        Path.home() / ".cargo" / "bin" / exe_name,
    ]
    if IS_WINDOWS:
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            candidates.append(Path(local_app) / "tapboard" / exe_name)
    for cand in candidates:
        if cand.is_file() and (IS_WINDOWS or os.access(cand, os.X_OK)):
            return str(cand)
    return None


def normalize_ch57x_spec(value: str) -> str:
    s = value.strip()
    if not s:
        return "a"
    # Preserve mouse actions like click(left+right) and raw codes like <110>
    if "(" not in s and "<" not in s and "+" in s:
        parts = [p.strip().lower() for p in s.split("+") if p.strip()]
        if len(parts) >= 2 and all(p in CH57X_MODS for p in parts[:-1]):
            return "-".join(parts)
    return s


@dataclass
class LayerConfig:
    k1: str = "f13"
    k2: str = "f14"
    k3: str = "f15"
    k4: str = "f16"
    k5: str = "f17"
    k6: str = "f18"
    knob_ccw: str = "volumedown"
    knob_press: str = "mute"
    knob_cw: str = "volumeup"

    def get(self, slot: str) -> str:
        return getattr(self, slot.lower())

    def set(self, slot: str, value: str) -> None:
        setattr(self, slot.lower(), normalize_ch57x_spec(value))

    def to_keymap_tokens(self) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for slot in BIND_ORDER:
            tok = ch57x_to_token(self.get(slot))
            if tok:
                out[slot] = tok
        return out


@dataclass
class MacropadConfig:
    orientation: str = "normal"
    layers: List[LayerConfig] = field(default_factory=lambda: [LayerConfig()])

    def to_yaml(self) -> str:
        lines = [
            f"orientation: {self.orientation}",
            "rows: 2",
            "columns: 3",
            "knobs: 1",
            "layers:",
        ]
        for layer in self.layers:
            lines.extend([
                "  - buttons:",
                f"      - [{_yaml_scalar(layer.k1)}, {_yaml_scalar(layer.k2)}, {_yaml_scalar(layer.k3)}]",
                f"      - [{_yaml_scalar(layer.k4)}, {_yaml_scalar(layer.k5)}, {_yaml_scalar(layer.k6)}]",
                "    knobs:",
                f"      - ccw: {_yaml_scalar(layer.knob_ccw)}",
                f"        press: {_yaml_scalar(layer.knob_press)}",
                f"        cw: {_yaml_scalar(layer.knob_cw)}",
            ])
        return "\n".join(lines) + "\n"


def _yaml_scalar(val: str) -> str:
    val = val.strip()
    if any(ch in val for ch in (":", "#", "[", "]", "{", "}", ",")) or val.startswith("<"):
        if val.startswith("<") and val.endswith(">"):
            return f'"{val}"'
        return json.dumps(val)
    return val


def _unquote(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        return val[1:-1]
    return val


def _split_inline_list(raw: str) -> List[str]:
    inner = raw.strip()
    if inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1]
    return [_unquote(item) for item in inner.split(",") if item.strip()]


def parse_ch57x_yaml(text: str) -> MacropadConfig:
    """Parse the constrained 2x3 + 1 knob YAML format produced for ch57x-keyboard-tool."""
    orientation = "normal"
    layers: List[LayerConfig] = []
    cur: Optional[LayerConfig] = None
    in_buttons = False
    button_rows: List[List[str]] = []

    def finalize_layer() -> None:
        nonlocal cur, button_rows
        if cur is None:
            return
        flat = [item for row in button_rows for item in row]
        if len(flat) >= 6:
            cur.k1, cur.k2, cur.k3, cur.k4, cur.k5, cur.k6 = flat[:6]
        layers.append(cur)
        cur = None
        button_rows = []

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("orientation:"):
            val = _unquote(stripped.split(":", 1)[1])
            if val in ORIENTATIONS:
                orientation = val
        elif stripped.startswith("- buttons:"):
            finalize_layer()
            cur = LayerConfig()
            in_buttons = True
        elif stripped == "knobs:" and cur is not None:
            in_buttons = False
        elif in_buttons and stripped.startswith("- ["):
            button_rows.append(_split_inline_list(stripped[2:]))
        elif cur is not None and not in_buttons:
            m = re.match(r"^(?:-\s+)?(ccw|press|cw):\s*(.+)$", stripped)
            if m:
                field_name, raw_val = m.group(1), m.group(2)
                val = _unquote(raw_val)
                if field_name == "ccw":
                    cur.knob_ccw = val
                elif field_name == "press":
                    cur.knob_press = val
                elif field_name == "cw":
                    cur.knob_cw = val

    finalize_layer()
    if not layers:
        layers = [LayerConfig()]
    return MacropadConfig(orientation=orientation, layers=layers)


def load_or_seed_config(config_path: Path, keymap: Dict[str, str]) -> MacropadConfig:
    if config_path.is_file():
        try:
            return parse_ch57x_yaml(config_path.read_text(encoding="utf-8"))
        except OSError:
            pass
    layer = LayerConfig()
    if keymap:
        for slot in BIND_ORDER:
            tok = keymap.get(slot)
            if tok:
                layer.set(slot, token_to_ch57x(tok))
    return MacropadConfig(orientation="normal", layers=[layer])


def save_config(config_path: Path, config: MacropadConfig) -> None:
    config_path.write_text(config.to_yaml(), encoding="utf-8")


@dataclass
class DeviceHandle:
    path: str
    iface: str
    fd: int
    held_mods: Set[str]
    buf: bytes = b""


class InputHub:
    def __init__(self, pattern: str) -> None:
        self.pattern = pattern
        self.handles: Dict[int, DeviceHandle] = {}
        self._last_scan = 0.0
        self.expected_count = 0
        self.scan(force=True)

    def scan(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_scan < 1.5:
            return
        self._last_scan = now

        paths = sorted(glob.glob(self.pattern))
        self.expected_count = len(paths)
        open_paths = {h.path for h in self.handles.values()}
        for path in paths:
            if path in open_paths:
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
            self.handles[fd] = DeviceHandle(path=path, iface=iface_tag(path), fd=fd, held_mods=set())

    def close_fd(self, fd: int) -> None:
        handle = self.handles.pop(fd, None)
        if handle is not None:
            try:
                os.close(handle.fd)
            except OSError:
                pass

    def close_all(self) -> None:
        for fd in list(self.handles):
            self.close_fd(fd)

    def poll(self, timeout: float = 0.03) -> List[Tuple[DeviceHandle, int, int, int]]:
        self.scan()
        if not self.handles:
            time.sleep(timeout)
            return []

        try:
            readable, _, _ = select.select(list(self.handles.keys()), [], [], timeout)
        except (OSError, ValueError):
            return []

        events: List[Tuple[DeviceHandle, int, int, int]] = []
        size = EVENT_STRUCT.size
        for fd in readable:
            handle = self.handles.get(fd)
            if handle is None:
                continue
            try:
                chunk = os.read(fd, size * 64)
            except BlockingIOError:
                continue
            except OSError as exc:
                if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    continue
                self.close_fd(fd)
                continue

            if not chunk:
                self.close_fd(fd)
                continue

            data = handle.buf + chunk
            usable = (len(data) // size) * size
            handle.buf = data[usable:]
            for offset in range(0, usable, size):
                _sec, _usec, ev_type, code, value = EVENT_STRUCT.unpack_from(data, offset)
                events.append((handle, ev_type, code, value))
        return events


# --- Windows Raw Input backend (zero dependencies, via stdlib ctypes) ---

WIN_VK_TO_EVDEV: Dict[int, int] = {
    0x08: 14, 0x09: 15, 0x0D: 28, 0x1B: 1, 0x20: 57,
    0x21: 104, 0x22: 109, 0x23: 107, 0x24: 102,
    0x25: 105, 0x26: 103, 0x27: 106, 0x28: 108,
    0x2C: 99, 0x2D: 110, 0x2E: 111,
    0x30: 11, 0x31: 2, 0x32: 3, 0x33: 4, 0x34: 5, 0x35: 6, 0x36: 7, 0x37: 8, 0x38: 9, 0x39: 10,
    0x41: 30, 0x42: 48, 0x43: 46, 0x44: 32, 0x45: 18, 0x46: 33, 0x47: 34, 0x48: 35, 0x49: 23,
    0x4A: 36, 0x4B: 37, 0x4C: 38, 0x4D: 50, 0x4E: 49, 0x4F: 24, 0x50: 25, 0x51: 16, 0x52: 19,
    0x53: 31, 0x54: 20, 0x55: 22, 0x56: 47, 0x57: 17, 0x58: 45, 0x59: 21, 0x5A: 44,
    0x5B: 125, 0x5C: 126, 0x5D: 127,
    0x60: 82, 0x61: 79, 0x62: 80, 0x63: 81, 0x64: 75, 0x65: 76, 0x66: 77, 0x67: 71, 0x68: 72, 0x69: 73,
    0x6A: 55, 0x6B: 78, 0x6D: 74, 0x6E: 83, 0x6F: 98,
    0x70: 59, 0x71: 60, 0x72: 61, 0x73: 62, 0x74: 63, 0x75: 64, 0x76: 65, 0x77: 66, 0x78: 67, 0x79: 68,
    0x7A: 87, 0x7B: 88,
    0x7C: 183, 0x7D: 184, 0x7E: 185, 0x7F: 186, 0x80: 187, 0x81: 188, 0x82: 189, 0x83: 190,
    0x84: 191, 0x85: 192, 0x86: 193, 0x87: 194,
    0x90: 69, 0x14: 58,
    0xA0: 42, 0xA1: 54, 0xA2: 29, 0xA3: 97, 0xA4: 56, 0xA5: 100,
    0xAD: 113, 0xAE: 114, 0xAF: 115, 0xB0: 163, 0xB1: 165, 0xB2: 166, 0xB3: 164,
    0xBA: 39, 0xBB: 13, 0xBC: 51, 0xBD: 12, 0xBE: 52, 0xBF: 53, 0xC0: 41,
    0xDB: 26, 0xDC: 43, 0xDD: 27, 0xDE: 40, 0xE2: 86,
}

# Consumer Control HID Usage ID -> Linux evdev keycode
CONSUMER_USAGE_TO_EVDEV: Dict[int, int] = {
    0x00B5: 163,  # Scan Next Track
    0x00B6: 165,  # Scan Previous Track
    0x00B7: 166,  # Stop
    0x00CD: 164,  # Play/Pause
    0x00E2: 113,  # Mute
    0x00E9: 115,  # Volume Increment
    0x00EA: 114,  # Volume Decrement
    0x0192: 140,  # Calculator
    0x019E: 152,  # Screen Lock
    0x018A: 156,  # Bookmarks / Favorites
}


def win_vk_to_evdev(vk: int, flags: int) -> Optional[int]:
    e0 = bool(flags & 0x0002)  # RI_KEY_E0
    if vk == 0x11:  # VK_CONTROL
        return 97 if e0 else 29
    if vk == 0x12:  # VK_MENU (Alt)
        return 100 if e0 else 56
    if vk == 0x10:  # VK_SHIFT
        return 42
    if vk == 0x0D and e0:  # Numpad Enter
        return 96
    return WIN_VK_TO_EVDEV.get(vk)


def win_iface_tag(dev_path: str) -> str:
    m = re.search(r"mi_(\d+)", dev_path, re.IGNORECASE)
    if m:
        return f"if{int(m.group(1)):02d}"
    return "if00"


def _is_target_win_device(dev_path: str) -> bool:
    low = dev_path.lower()
    return f"vid_{VID_HEX}" in low and f"pid_{PID_HEX}" in low


class WinRawInputHub:
    """Zero-dependency Windows Raw Input listener filtered to VID_1189&PID_8890."""

    def __init__(self) -> None:
        from ctypes import wintypes

        self.wintypes = wintypes
        self.user32 = ctypes.windll.user32
        self.kernel32 = ctypes.windll.kernel32
        self.handles: Dict[int, DeviceHandle] = {}
        self.dev_names: Dict[int, str] = {}
        self.expected_count = 0
        self._last_scan = 0.0
        self._pending: List[Tuple[DeviceHandle, int, int, int]] = []
        self._consumer_active: Dict[int, Set[int]] = {}
        self._hwnd = None
        self._wndproc_ref = None
        self._setup_types()
        self._create_window_and_register()
        self.scan(force=True)

    def _setup_types(self) -> None:
        wt = self.wintypes
        u = self.user32

        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        self._WNDPROC = WNDPROC
        self._LRESULT = LRESULT

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [
                ("style", wt.UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE),
                ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE),
                ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR),
            ]

        class RAWINPUTDEVICE(ctypes.Structure):
            _fields_ = [
                ("usUsagePage", wt.USHORT),
                ("usUsage", wt.USHORT),
                ("dwFlags", wt.DWORD),
                ("hwndTarget", wt.HWND),
            ]

        class RAWINPUTDEVICELIST(ctypes.Structure):
            _fields_ = [
                ("hDevice", wt.HANDLE),
                ("dwType", wt.DWORD),
            ]

        class RAWINPUTHEADER(ctypes.Structure):
            _fields_ = [
                ("dwType", wt.DWORD),
                ("dwSize", wt.DWORD),
                ("hDevice", wt.HANDLE),
                ("wParam", wt.WPARAM),
            ]

        class RAWKEYBOARD(ctypes.Structure):
            _fields_ = [
                ("MakeCode", wt.USHORT),
                ("Flags", wt.USHORT),
                ("Reserved", wt.USHORT),
                ("VKey", wt.USHORT),
                ("Message", wt.UINT),
                ("ExtraInformation", wt.ULONG),
            ]

        class RAWMOUSE(ctypes.Structure):
            _fields_ = [
                ("usFlags", wt.USHORT),
                ("_pad", wt.USHORT),
                ("usButtonFlags", wt.USHORT),
                ("usButtonData", ctypes.c_short),
                ("ulRawButtons", wt.ULONG),
                ("lLastX", wt.LONG),
                ("lLastY", wt.LONG),
                ("ulExtraInformation", wt.ULONG),
            ]

        self._WNDCLASSW = WNDCLASSW
        self._RAWINPUTDEVICE = RAWINPUTDEVICE
        self._RAWINPUTDEVICELIST = RAWINPUTDEVICELIST
        self._RAWINPUTHEADER = RAWINPUTHEADER
        self._RAWKEYBOARD = RAWKEYBOARD
        self._RAWMOUSE = RAWMOUSE

        u.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        u.DefWindowProcW.restype = LRESULT
        u.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
        u.RegisterClassW.restype = wt.ATOM
        u.CreateWindowExW.argtypes = [
            wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
        ]
        u.CreateWindowExW.restype = wt.HWND
        u.DestroyWindow.argtypes = [wt.HWND]
        u.DestroyWindow.restype = wt.BOOL
        u.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wt.UINT, wt.UINT]
        u.RegisterRawInputDevices.restype = wt.BOOL
        u.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT), wt.UINT]
        u.GetRawInputData.restype = wt.UINT
        u.GetRawInputDeviceInfoW.argtypes = [wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT)]
        u.GetRawInputDeviceInfoW.restype = wt.UINT
        u.GetRawInputDeviceList.argtypes = [ctypes.POINTER(RAWINPUTDEVICELIST), ctypes.POINTER(wt.UINT), wt.UINT]
        u.GetRawInputDeviceList.restype = wt.UINT
        u.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
        u.PeekMessageW.restype = wt.BOOL
        u.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
        u.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]

    def _create_window_and_register(self) -> None:
        wt = self.wintypes
        u = self.user32
        hinst = self.kernel32.GetModuleHandleW(None)
        cls_name = f"TapboardRawInput_{os.getpid()}"

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == 0x00FF:  # WM_INPUT
                self._on_wm_input(lparam)
                return 0
            return u.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = self._WNDPROC(wndproc)
        wc = self._WNDCLASSW()
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        u.RegisterClassW(ctypes.byref(wc))

        hwnd_message = ctypes.c_void_p(-3).value
        self._hwnd = u.CreateWindowExW(
            0, cls_name, "tapboard", 0, 0, 0, 0, 0,
            hwnd_message, None, hinst, None,
        )
        if not self._hwnd:
            raise RuntimeError("CreateWindowExW failed for Raw Input")

        ridev_inputsink = 0x00000100
        devices = (self._RAWINPUTDEVICE * 3)(
            self._RAWINPUTDEVICE(0x01, 0x06, ridev_inputsink, self._hwnd),  # Keyboard
            self._RAWINPUTDEVICE(0x01, 0x02, ridev_inputsink, self._hwnd),  # Mouse / Wheel
            self._RAWINPUTDEVICE(0x0C, 0x01, ridev_inputsink, self._hwnd),  # Consumer Control
        )
        u.RegisterRawInputDevices(devices, 3, ctypes.sizeof(self._RAWINPUTDEVICE))

    def _device_name(self, hdev: int) -> str:
        if hdev in self.dev_names:
            return self.dev_names[hdev]
        wt = self.wintypes
        size = wt.UINT(0)
        ridi_devicename = 0x20000007
        self.user32.GetRawInputDeviceInfoW(hdev, ridi_devicename, None, ctypes.byref(size))
        if size.value == 0:
            self.dev_names[hdev] = ""
            return ""
        buf = ctypes.create_unicode_buffer(size.value + 1)
        res = self.user32.GetRawInputDeviceInfoW(hdev, ridi_devicename, buf, ctypes.byref(size))
        name = buf.value if res != 0xFFFFFFFF else ""
        self.dev_names[hdev] = name
        return name

    def _handle_for(self, hdev: int) -> Optional[DeviceHandle]:
        if not hdev:
            return None
        name = self._device_name(hdev)
        if not _is_target_win_device(name):
            return None
        handle = self.handles.get(name)
        if handle is None:
            handle = DeviceHandle(path=name, iface=win_iface_tag(name), fd=int(hdev), held_mods=set())
            self.handles[name] = handle
        else:
            handle.fd = int(hdev)
        return handle

    def _on_wm_input(self, lparam: int) -> None:
        wt = self.wintypes
        rid_input = 0x10000003
        hdr_size = ctypes.sizeof(self._RAWINPUTHEADER)
        size = wt.UINT(0)
        self.user32.GetRawInputData(lparam, rid_input, None, ctypes.byref(size), hdr_size)
        if size.value < hdr_size:
            return
        buf = ctypes.create_string_buffer(size.value)
        got = self.user32.GetRawInputData(lparam, rid_input, buf, ctypes.byref(size), hdr_size)
        if got == 0xFFFFFFFF or got < hdr_size:
            return

        hdr = self._RAWINPUTHEADER.from_buffer_copy(buf.raw[:hdr_size])
        hdev = int(hdr.hDevice or 0)
        handle = self._handle_for(hdev)
        if handle is None:
            return

        payload = buf.raw[hdr_size:got]
        if hdr.dwType == 1 and len(payload) >= ctypes.sizeof(self._RAWKEYBOARD):  # RIM_TYPEKEYBOARD
            kb = self._RAWKEYBOARD.from_buffer_copy(payload[:ctypes.sizeof(self._RAWKEYBOARD)])
            ev_code = win_vk_to_evdev(int(kb.VKey), int(kb.Flags))
            if ev_code is not None:
                is_up = bool(kb.Flags & 0x0001)  # RI_KEY_BREAK
                self._pending.append((handle, EV_KEY, ev_code, 0 if is_up else 1))

        elif hdr.dwType == 0 and len(payload) >= ctypes.sizeof(self._RAWMOUSE):  # RIM_TYPEMOUSE
            ms = self._RAWMOUSE.from_buffer_copy(payload[:ctypes.sizeof(self._RAWMOUSE)])
            bf = int(ms.usButtonFlags)
            btn_events = (
                (0x0001, 272, 1), (0x0002, 272, 0),  # Left
                (0x0004, 273, 1), (0x0008, 273, 0),  # Right
                (0x0010, 274, 1), (0x0020, 274, 0),  # Middle
            )
            for flag, code, val in btn_events:
                if bf & flag:
                    self._pending.append((handle, EV_KEY, code, val))
            if bf & 0x0400 and ms.usButtonData != 0:  # RI_MOUSE_WHEEL
                self._pending.append((handle, EV_REL, REL_WHEEL, 1 if ms.usButtonData > 0 else -1))
            if bf & 0x0800 and ms.usButtonData != 0:  # RI_MOUSE_HWHEEL
                self._pending.append((handle, EV_REL, REL_HWHEEL, 1 if ms.usButtonData > 0 else -1))

        elif hdr.dwType == 2 and len(payload) >= 8:  # RIM_TYPEHID (Consumer Control)
            dw_size_hid, dw_count = struct.unpack_from("<II", payload, 0)
            raw_data = payload[8:]
            cur_codes: Set[int] = set()
            for i in range(dw_count):
                start = i * dw_size_hid
                rep = raw_data[start:start + dw_size_hid]
                if len(rep) >= 2:
                    # Common consumer reports: [usage_lo, usage_hi] or [report_id, usage_lo, usage_hi]
                    usage = int.from_bytes(rep[1:3], "little") if len(rep) >= 3 and rep[0] in (1, 2, 3, 4) else int.from_bytes(rep[0:2], "little")
                    ev_code = CONSUMER_USAGE_TO_EVDEV.get(usage)
                    if ev_code is not None:
                        cur_codes.add(ev_code)
            prev_codes = self._consumer_active.get(hdev, set())
            for code in sorted(cur_codes - prev_codes):
                self._pending.append((handle, EV_KEY, code, 1))
            for code in sorted(prev_codes - cur_codes):
                self._pending.append((handle, EV_KEY, code, 0))
            self._consumer_active[hdev] = cur_codes

    def list_devices(self) -> List[Tuple[str, str]]:
        wt = self.wintypes
        count = wt.UINT(0)
        entry_size = ctypes.sizeof(self._RAWINPUTDEVICELIST)
        self.user32.GetRawInputDeviceList(None, ctypes.byref(count), entry_size)
        if count.value == 0:
            return []
        arr = (self._RAWINPUTDEVICELIST * count.value)()
        got = self.user32.GetRawInputDeviceList(arr, ctypes.byref(count), entry_size)
        if got == 0xFFFFFFFF:
            return []
        out: List[Tuple[str, str]] = []
        for i in range(got):
            hdev = int(arr[i].hDevice or 0)
            name = self._device_name(hdev)
            if _is_target_win_device(name):
                out.append((win_iface_tag(name), name))
        return sorted(out)

    def scan(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_scan < 1.5:
            return
        self._last_scan = now
        found = self.list_devices()
        self.expected_count = len(found)
        live_paths = {p for _if, p in found}
        for key in list(self.handles):
            if key not in live_paths:
                self.handles.pop(key, None)
        for iface, path in found:
            if path not in self.handles:
                self.handles[path] = DeviceHandle(path=path, iface=iface, fd=0, held_mods=set())

    def poll(self, timeout: float = 0.03) -> List[Tuple[DeviceHandle, int, int, int]]:
        self.scan()
        wt = self.wintypes
        msg = wt.MSG()
        deadline = time.monotonic() + timeout
        while True:
            while self.user32.PeekMessageW(ctypes.byref(msg), self._hwnd, 0, 0, 1):
                self.user32.TranslateMessage(ctypes.byref(msg))
                self.user32.DispatchMessageW(ctypes.byref(msg))
            if self._pending or time.monotonic() >= deadline:
                break
            time.sleep(0.005)
        events = self._pending
        self._pending = []
        return events

    def close_all(self) -> None:
        if self._hwnd:
            try:
                self.user32.DestroyWindow(self._hwnd)
            except Exception:
                pass
            self._hwnd = None
        self.handles.clear()


# --- Zero-dependency ANSI VT100 curses-compatible screen (Windows + `--ansi`) ---

class _AnsiCurses:
    COLOR_BLACK = 0
    COLOR_RED = 1
    COLOR_GREEN = 2
    COLOR_YELLOW = 3
    COLOR_BLUE = 4
    COLOR_MAGENTA = 5
    COLOR_CYAN = 6
    COLOR_WHITE = 7

    A_BOLD = 1 << 16
    A_DIM = 1 << 17
    A_REVERSE = 1 << 18

    KEY_LEFT = 0x101
    KEY_RIGHT = 0x102
    KEY_UP = 0x103
    KEY_DOWN = 0x104
    KEY_ENTER = 0x105
    KEY_BACKSPACE = 0x106
    KEY_BTAB = 0x107
    KEY_MOUSE = 0x108

    BUTTON1_PRESSED = 0x0002
    BUTTON1_CLICKED = 0x0004
    BUTTON1_DOUBLE_CLICKED = 0x0008
    BUTTON4_PRESSED = 0x10000
    BUTTON5_PRESSED = 0x200000

    class error(Exception):
        pass

    def __init__(self) -> None:
        self._pairs: Dict[int, Tuple[int, int]] = {0: (-1, -1)}
        self._last_mouse: Tuple[int, int, int, int, int] = (0, 0, 0, 0, 0)

    def start_color(self) -> None:
        pass

    def use_default_colors(self) -> None:
        pass

    def init_pair(self, pair_id: int, fg: int, bg: int) -> None:
        self._pairs[pair_id] = (fg, bg)

    def color_pair(self, pair_id: int) -> int:
        return pair_id & 0xFF

    def curs_set(self, visibility: int) -> None:
        sys.stdout.write("\x1b[?25h" if visibility else "\x1b[?25l")
        sys.stdout.flush()

    def mousemask(self, mask: int) -> Tuple[int, int]:
        return (mask, 0)

    def mouseinterval(self, interval: int) -> int:
        return interval

    def getmouse(self) -> Tuple[int, int, int, int, int]:
        return self._last_mouse

    def _sgr_for_attr(self, attr: int) -> str:
        parts = ["0"]
        pair_id = attr & 0xFF
        fg, bg = self._pairs.get(pair_id, (-1, -1))
        if fg >= 0:
            parts.append(str(30 + fg))
        if bg >= 0:
            parts.append(str(40 + bg))
        if attr & self.A_BOLD:
            parts.append("1")
        if attr & self.A_DIM:
            parts.append("2")
        if attr & self.A_REVERSE:
            parts.append("7")
        return f"\x1b[{';'.join(parts)}m"

    def wrapper(self, fn) -> None:
        scr = AnsiScreen(self)
        scr.enter()
        try:
            fn(scr)
        finally:
            scr.exit()


class AnsiScreen:
    def __init__(self, compat: _AnsiCurses) -> None:
        self.compat = compat
        self._buf: List[List[Tuple[str, int]]] = []
        self._prev: List[str] = []
        self._h = 24
        self._w = 80
        self._old_termios = None
        self._old_con_mode = None
        self._key_queue: deque[int] = deque()
        self.erase()

    def enter(self) -> None:
        if IS_WINDOWS:
            try:
                k32 = ctypes.windll.kernel32
                handle = k32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
                mode = ctypes.c_uint32(0)
                if k32.GetConsoleMode(handle, ctypes.byref(mode)):
                    self._old_con_mode = (handle, mode.value)
                    k32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
            except Exception:
                pass
        else:
            try:
                import termios, tty
                fd = sys.stdin.fileno()
                self._old_termios = termios.tcgetattr(fd)
                tty.setraw(fd)
            except Exception:
                self._old_termios = None
        sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[?1000h\x1b[?1006h\x1b[2J")
        sys.stdout.flush()

    def exit(self) -> None:
        sys.stdout.write("\x1b[0m\x1b[?1006l\x1b[?1000l\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()
        if IS_WINDOWS and self._old_con_mode is not None:
            try:
                handle, val = self._old_con_mode
                ctypes.windll.kernel32.SetConsoleMode(handle, val)
            except Exception:
                pass
        elif self._old_termios is not None:
            try:
                import termios
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._old_termios)
            except Exception:
                pass

    def nodelay(self, flag: bool) -> None:
        pass

    def keypad(self, flag: bool) -> None:
        pass

    def getmaxyx(self) -> Tuple[int, int]:
        sz = shutil.get_terminal_size((80, 24))
        return max(1, sz.lines), max(1, sz.columns)

    def erase(self) -> None:
        h, w = self.getmaxyx()
        self._h, self._w = h, w
        self._buf = [[(" ", 0) for _ in range(w)] for _ in range(h)]

    def addstr(self, y: int, x: int, text: str, attr: int = 0) -> None:
        if y < 0 or y >= self._h:
            return
        row = self._buf[y]
        for i, ch in enumerate(text):
            cx = x + i
            if 0 <= cx < self._w:
                row[cx] = (ch, attr)

    def refresh(self) -> None:
        lines: List[str] = []
        for y in range(self._h):
            out = [f"\x1b[{y + 1};1H"]
            cur_attr: Optional[int] = None
            for ch, attr in self._buf[y]:
                if attr != cur_attr:
                    out.append(self.compat._sgr_for_attr(attr))
                    cur_attr = attr
                out.append(ch)
            out.append("\x1b[0m")
            lines.append("".join(out))
        if lines != self._prev:
            changed = [ln for i, ln in enumerate(lines) if i >= len(self._prev) or ln != self._prev[i]]
            sys.stdout.write("".join(changed))
            sys.stdout.flush()
            self._prev = lines

    def _read_posix_seq(self) -> None:
        fd = sys.stdin.fileno()
        if not select.select([fd], [], [], 0)[0]:
            return
        raw = os.read(fd, 128).decode("utf-8", "ignore")
        i = 0
        while i < len(raw):
            ch = raw[i]
            if ch == "\x1b":
                rest = raw[i:]
                if rest.startswith("\x1b[<"):
                    m = re.match(r"\x1b\[<(\d+);(\d+);(\d+)([Mm])", rest)
                    if m:
                        btn, mx, my, kind = int(m.group(1)), int(m.group(2)) - 1, int(m.group(3)) - 1, m.group(4)
                        if kind == "M":
                            bstate = 0
                            if btn == 0:
                                bstate = self.compat.BUTTON1_PRESSED
                            elif btn == 64:
                                bstate = self.compat.BUTTON4_PRESSED
                            elif btn == 65:
                                bstate = self.compat.BUTTON5_PRESSED
                            if bstate:
                                self.compat._last_mouse = (0, mx, my, 0, bstate)
                                self._key_queue.append(self.compat.KEY_MOUSE)
                        i += m.end()
                        continue
                if rest.startswith("\x1b[A"):
                    self._key_queue.append(self.compat.KEY_UP); i += 3; continue
                if rest.startswith("\x1b[B"):
                    self._key_queue.append(self.compat.KEY_DOWN); i += 3; continue
                if rest.startswith("\x1b[C"):
                    self._key_queue.append(self.compat.KEY_RIGHT); i += 3; continue
                if rest.startswith("\x1b[D"):
                    self._key_queue.append(self.compat.KEY_LEFT); i += 3; continue
                if rest.startswith("\x1b[Z"):
                    self._key_queue.append(self.compat.KEY_BTAB); i += 3; continue
                self._key_queue.append(27)
                i += 1
            elif ch in ("\r", "\n"):
                self._key_queue.append(10); i += 1
            elif ch in ("\x7f", "\b"):
                self._key_queue.append(self.compat.KEY_BACKSPACE); i += 1
            else:
                self._key_queue.append(ord(ch)); i += 1

    def _read_windows_keys(self) -> None:
        import msvcrt
        while msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0") and msvcrt.kbhit():
                code = msvcrt.getwch()
                mapping = {
                    "H": self.compat.KEY_UP,
                    "P": self.compat.KEY_DOWN,
                    "K": self.compat.KEY_LEFT,
                    "M": self.compat.KEY_RIGHT,
                }
                if code in mapping:
                    self._key_queue.append(mapping[code])
            elif ch in ("\r", "\n"):
                self._key_queue.append(10)
            elif ch == "\x08":
                self._key_queue.append(self.compat.KEY_BACKSPACE)
            elif ch == "\x03":
                raise KeyboardInterrupt
            else:
                self._key_queue.append(ord(ch))

    def getch(self) -> int:
        if not self._key_queue:
            if IS_WINDOWS:
                self._read_windows_keys()
            else:
                self._read_posix_seq()
        return self._key_queue.popleft() if self._key_queue else -1


def load_keymap(path: Path) -> Dict[str, str]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {str(k): str(v) for k, v in raw.items() if k in BIND_ORDER and v}
    except (OSError, json.JSONDecodeError):
        pass
    return {}


def save_keymap(path: Path, keymap: Dict[str, str]) -> None:
    path.write_text(json.dumps(keymap, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_key_token(iface: str, code: int, held_mods: Set[str]) -> str:
    if code in MOD_CODES or not held_mods:
        return f"{iface}:KEY:{code}"
    mods = "+".join(sorted(held_mods))
    return f"{iface}:KEY:{code}+{mods}"


def run_ch57x_command(tool: Optional[str], args: List[str], timeout: float = 10.0) -> Tuple[bool, str]:
    if not tool:
        hint = "run install.ps1" if IS_WINDOWS else "cargo install ch57x-keyboard-tool"
        return False, f"ch57x-keyboard-tool not found ({hint})"
    try:
        res = subprocess.run(
            [tool, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "ch57x-keyboard-tool timed out"
    except OSError as exc:
        return False, f"exec error: {exc}"

    output = (res.stdout + "\n" + res.stderr).strip()
    if res.returncode == 0:
        return True, output or "ok"

    if IS_WINDOWS and any(k in output for k in ("UsbDk", "Access denied", "NotFound", "Entity not found", "not supported")):
        return False, "USB access fail — install UsbDk (github.com/daynix/UsbDk/releases) & replug"

    if "Access denied" in output or "insufficient permissions" in output:
        return False, "USB access denied — add udev rule 99-ch57x-macropad.rules & replug"

    # Keep shortest decisive line
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    detail = lines[-1] if lines else f"exit {res.returncode}"
    return False, detail


class MacropadTUI:
    def __init__(
        self,
        stdscr: object,
        hub: InputHub,
        keymap_path: Path,
        config_path: Path = CONFIG_PATH,
    ) -> None:
        self.stdscr = stdscr
        self.hub = hub
        self.keymap_path = keymap_path
        self.config_path = config_path
        self.ch57x_tool = find_ch57x_tool()

        self.keymap: Dict[str, str] = load_keymap(keymap_path)  # slot -> evdev token
        self.token_to_slots: Dict[str, List[str]] = {}
        self._rebuild_index()

        self.config: MacropadConfig = load_or_seed_config(config_path, self.keymap)
        self.active_layer = 0

        # Live visual state
        self.pressed_slots: Set[str] = set()
        self.active_key_to_slots: Dict[Tuple[str, int], List[str]] = {}
        self.flash_until: Dict[str, float] = {}
        self.knob_angle: int = 0
        self.last_event_text: str = "waiting for input..."
        self.event_log: deque[str] = deque(maxlen=6)

        # Modes: "live" | "bind" | "edit" | "edit_input"
        self.mode = "live"
        self.bind_index = 0
        self.pending_mod: Optional[Tuple[str, float]] = None

        # Edit state
        self.edit_index = 0
        self.edit_buf = ""

        # Mouse hitboxes: (y1, x1, y2, x2, kind, value)
        self.hitboxes: List[Tuple[int, int, int, int, str, str]] = []

        # Status banner
        self.status_msg = ""
        self.status_kind = "ok"  # "ok" | "warn"
        self.status_until = 0.0

        self._init_colors()

    def _init_colors(self) -> None:
        ui.start_color()
        ui.use_default_colors()
        self.C_FRAME = 1
        self.C_RED_IDLE = 2
        self.C_RED_ACT = 3
        self.C_BROWN_IDLE = 4
        self.C_BROWN_ACT = 5
        self.C_KNOB_IDLE = 6
        self.C_KNOB_CW = 7
        self.C_KNOB_CCW = 8
        self.C_KNOB_PRESS = 9
        self.C_DIM = 10
        self.C_BIND = 11
        self.C_OK = 12
        self.C_WARN = 13
        self.C_EDIT = 14

        ui.init_pair(self.C_FRAME, ui.COLOR_WHITE, -1)
        ui.init_pair(self.C_RED_IDLE, ui.COLOR_RED, -1)
        ui.init_pair(self.C_RED_ACT, ui.COLOR_WHITE, ui.COLOR_RED)
        ui.init_pair(self.C_BROWN_IDLE, ui.COLOR_YELLOW, -1)
        ui.init_pair(self.C_BROWN_ACT, ui.COLOR_BLACK, ui.COLOR_YELLOW)
        ui.init_pair(self.C_KNOB_IDLE, ui.COLOR_CYAN, -1)
        ui.init_pair(self.C_KNOB_CW, ui.COLOR_BLACK, ui.COLOR_CYAN)
        ui.init_pair(self.C_KNOB_CCW, ui.COLOR_BLACK, ui.COLOR_MAGENTA)
        ui.init_pair(self.C_KNOB_PRESS, ui.COLOR_BLACK, ui.COLOR_GREEN)
        ui.init_pair(self.C_DIM, ui.COLOR_WHITE, -1)
        ui.init_pair(self.C_BIND, ui.COLOR_BLACK, ui.COLOR_CYAN)
        ui.init_pair(self.C_OK, ui.COLOR_GREEN, -1)
        ui.init_pair(self.C_WARN, ui.COLOR_RED, -1)
        ui.init_pair(self.C_EDIT, ui.COLOR_BLACK, ui.COLOR_WHITE)

    def _rebuild_index(self) -> None:
        idx: Dict[str, List[str]] = {}
        for slot, token in self.keymap.items():
            idx.setdefault(token, []).append(slot)
        self.token_to_slots = idx

    def _set_status(self, msg: str, duration: float = 2.5, kind: str = "ok") -> None:
        self.status_msg = msg
        self.status_kind = kind
        self.status_until = time.monotonic() + duration

    @property
    def cur_layer(self) -> LayerConfig:
        self.active_layer = max(0, min(self.active_layer, len(self.config.layers) - 1))
        return self.config.layers[self.active_layer]

    def _start_bind(self) -> None:
        self.mode = "bind"
        self.bind_index = 0
        self.pending_mod = None
        self.pressed_slots.clear()
        self.active_key_to_slots.clear()
        for h in self.hub.handles.values():
            h.held_mods.clear()
        self._set_status("Bind mode: tap each physical control (s=skip, Esc=cancel)", 999.0)

    def _commit_bind(self, token: str) -> None:
        slot = BIND_ORDER[self.bind_index]
        for other_slot in [k for k, v in self.keymap.items() if v == token and k != slot]:
            del self.keymap[other_slot]
        self.keymap[slot] = token
        self._rebuild_index()
        self.flash_until[slot] = time.monotonic() + 0.35
        self.pending_mod = None
        self.bind_index += 1
        if self.bind_index >= len(BIND_ORDER):
            self.mode = "live"
            save_keymap(self.keymap_path, self.keymap)
            self._set_status(f"Saved {len(self.keymap)} bindings to {self.keymap_path.name}", 3.0)

    def _skip_bind(self) -> None:
        self.pending_mod = None
        self.bind_index += 1
        if self.bind_index >= len(BIND_ORDER):
            self.mode = "live"
            save_keymap(self.keymap_path, self.keymap)
            self._set_status(f"Saved {len(self.keymap)} bindings to {self.keymap_path.name}", 3.0)

    def _cancel_bind(self) -> None:
        self.mode = "live"
        self.pending_mod = None
        self.keymap = load_keymap(self.keymap_path)
        self._rebuild_index()
        self._set_status("Bind cancelled", 2.0)

    def _validate_config(self) -> bool:
        save_config(self.config_path, self.config)
        ok, msg = run_ch57x_command(self.ch57x_tool, ["validate", str(self.config_path)], timeout=5.0)
        if ok:
            self._set_status(f"Valid: {self.config_path.name}", 3.0, "ok")
        else:
            self._set_status(f"Invalid: {msg}", 5.0, "warn")
        return ok

    def _flash_config(self) -> bool:
        save_config(self.config_path, self.config)
        ok, msg = run_ch57x_command(self.ch57x_tool, ["validate", str(self.config_path)], timeout=5.0)
        if not ok:
            self._set_status(f"Validate fail: {msg}", 5.0, "warn")
            return False

        self._set_status("Flashing to 1189:8890...", 10.0, "ok")
        self.render()
        ok, msg = run_ch57x_command(self.ch57x_tool, ["upload", str(self.config_path)], timeout=10.0)
        if not ok:
            self._set_status(f"Flash fail: {msg}", 6.0, "warn")
            return False

        # Auto-sync keymap.json from the active layer so live highlighting matches immediately
        synced = self.cur_layer.to_keymap_tokens()
        if synced:
            self.keymap.update(synced)
            save_keymap(self.keymap_path, self.keymap)
            self._rebuild_index()
        self._set_status(f"Flashed & synced L{self.active_layer + 1} ({len(synced)} slots)!", 4.0, "ok")
        return True

    def _move_edit_cursor(self, direction: str) -> None:
        slot = EDIT_ORDER[self.edit_index]
        # Find slot coords in EDIT_GRID
        cur_r, cur_c = 0, 0
        for r, row in enumerate(EDIT_GRID):
            for c, cell in enumerate(row):
                if cell == slot:
                    cur_r, cur_c = r, c
                    break
            else:
                continue
            break

        if direction == "next":
            self.edit_index = (self.edit_index + 1) % len(EDIT_ORDER)
            return
        if direction == "prev":
            self.edit_index = (self.edit_index - 1) % len(EDIT_ORDER)
            return
        if direction == "left":
            cur_c = max(0, cur_c - 1)
        elif direction == "right":
            cur_c = min(3, cur_c + 1)
        elif direction == "up":
            cur_r = max(0, cur_r - 1)
        elif direction == "down":
            cur_r = min(2, cur_r + 1)
        target = EDIT_GRID[cur_r][cur_c]
        self.edit_index = EDIT_ORDER.index(target)

    def _match_slots(self, iface: str, code: int, held_mods: Set[str]) -> List[str]:
        tok = build_key_token(iface, code, held_mods)
        if tok in self.token_to_slots:
            return self.token_to_slots[tok]
        base = f"{iface}:KEY:{code}"
        if base in self.token_to_slots:
            return self.token_to_slots[base]
        return []

    def handle_input_event(self, handle: DeviceHandle, ev_type: int, code: int, value: int) -> None:
        now = time.monotonic()
        stamp = time.strftime("%H:%M:%S")

        if ev_type == EV_KEY:
            mod_name = MOD_CODES.get(code)
            key_label = short_key_name(code)
            state_txt = {0: "UP", 1: "DN", 2: "RP"}.get(value, str(value))

            if value == 1:
                if mod_name:
                    handle.held_mods.add(mod_name)
                token = build_key_token(handle.iface, code, handle.held_mods)
                self.event_log.appendleft(f"{stamp} {handle.iface} KEY  {key_label:<8} {state_txt}  [{token}]")
                self.last_event_text = f"{handle.iface} {key_label} {state_txt}"

                if self.mode == "bind":
                    if mod_name:
                        self.pending_mod = (token, now + 0.35)
                    else:
                        self._commit_bind(token)
                    return

                slots = self._match_slots(handle.iface, code, handle.held_mods)
                if slots:
                    self.active_key_to_slots[(handle.iface, code)] = slots
                    for slot in slots:
                        self.pressed_slots.add(slot)
                        self.flash_until[slot] = now + 0.22
                        if slot == "KNOB_CW":
                            self.knob_angle = (self.knob_angle + 1) % len(KNOB_POINTERS)
                        elif slot == "KNOB_CCW":
                            self.knob_angle = (self.knob_angle - 1) % len(KNOB_POINTERS)

            elif value == 0:
                if mod_name:
                    handle.held_mods.discard(mod_name)
                self.event_log.appendleft(f"{stamp} {handle.iface} KEY  {key_label:<8} {state_txt}")
                if self.mode == "bind":
                    if mod_name and self.pending_mod and self.pending_mod[0] == f"{handle.iface}:KEY:{code}":
                        self._commit_bind(self.pending_mod[0])
                    return

                slots = self.active_key_to_slots.pop((handle.iface, code), [])
                for slot in slots:
                    self.pressed_slots.discard(slot)

        elif ev_type == EV_REL:
            if code in (11, 12) or value == 0:
                return
            sign = "+" if value > 0 else "-"
            rel_label = REL_NAMES.get(code, f"REL_{code}")
            token = f"{handle.iface}:REL:{code}:{sign}"
            self.event_log.appendleft(f"{stamp} {handle.iface} REL  {rel_label:<8} {value:+d}  [{token}]")
            self.last_event_text = f"{handle.iface} {rel_label} {value:+d}"

            if self.mode == "bind":
                self._commit_bind(token)
                return

            slots = self.token_to_slots.get(token, [])
            if slots:
                for slot in slots:
                    self.flash_until[slot] = now + 0.26
                    if slot == "KNOB_CW":
                        self.knob_angle = (self.knob_angle + 1) % len(KNOB_POINTERS)
                    elif slot == "KNOB_CCW":
                        self.knob_angle = (self.knob_angle - 1) % len(KNOB_POINTERS)
            elif code == REL_WHEEL:
                if value > 0:
                    self.knob_angle = (self.knob_angle + 1) % len(KNOB_POINTERS)
                    self.flash_until["KNOB_CW"] = now + 0.22
                else:
                    self.knob_angle = (self.knob_angle - 1) % len(KNOB_POINTERS)
                    self.flash_until["KNOB_CCW"] = now + 0.22

    def _is_active(self, slot: str, now: float) -> bool:
        return slot in self.pressed_slots or self.flash_until.get(slot, 0.0) > now

    def _safe_add(self, y: int, x: int, text: str, attr: int = 0) -> None:
        max_y, max_x = self.stdscr.getmaxyx()
        if y < 0 or y >= max_y or x >= max_x:
            return
        if x < 0:
            text = text[-x:]
            x = 0
        limit = max_x - x
        if limit <= 0:
            return
        if len(text) > limit:
            text = text[:limit]
        try:
            self.stdscr.addstr(y, x, text, attr)
        except ui.error:
            pass

    def _slot_display_label(self, slot: str) -> str:
        if self.mode in ("edit", "edit_input"):
            return self.cur_layer.get(slot)[:9]
        tok = self.keymap.get(slot)
        return format_token_label(tok) if tok else "---"

    def _add_hit(self, y1: int, x1: int, y2: int, x2: int, kind: str, value: str) -> None:
        self.hitboxes.append((y1, x1, y2, x2, kind, value))

    def _hit_test(self, my: int, mx: int) -> Optional[Tuple[str, str]]:
        for y1, x1, y2, x2, kind, value in reversed(self.hitboxes):
            if y1 <= my <= y2 and x1 <= mx <= x2:
                return kind, value
        return None

    def _cycle_orientation(self) -> None:
        idx = (ORIENTATIONS.index(self.config.orientation) + 1) % len(ORIENTATIONS)
        self.config.orientation = ORIENTATIONS[idx]
        save_config(self.config_path, self.config)
        self._set_status(f"Orientation: {self.config.orientation}", 2.0)

    def _add_layer(self) -> None:
        if len(self.config.layers) < MAX_LAYERS:
            self.config.layers.append(LayerConfig())
            self.active_layer = len(self.config.layers) - 1
            save_config(self.config_path, self.config)
            self._set_status(f"Added layer L{self.active_layer + 1}", 2.0)

    def _del_layer(self) -> None:
        if len(self.config.layers) > 1:
            self.config.layers.pop()
            self.active_layer = min(self.active_layer, len(self.config.layers) - 1)
            save_config(self.config_path, self.config)
            self._set_status(f"Removed last layer ({len(self.config.layers)} left)", 2.0)

    def _clear_keymap(self) -> None:
        self.keymap.clear()
        self._rebuild_index()
        if self.keymap_path.exists():
            self.keymap_path.unlink()
        self._set_status("Keymap cleared", 2.0)

    def render(self) -> None:
        now = time.monotonic()
        self.stdscr.erase()
        self.hitboxes.clear()
        max_y, max_x = self.stdscr.getmaxyx()

        min_w, min_h = 62, 22
        if max_x < min_w or max_y < min_h:
            self._safe_add(0, 0, f"Terminal too small ({max_x}x{max_y}). Need >= {min_w}x{min_h}.", ui.A_BOLD)
            self.stdscr.refresh()
            return

        # Header
        conn = len(self.hub.handles)
        exp = max(self.hub.expected_count, 3)
        conn_attr = ui.color_pair(self.C_OK if conn > 0 else self.C_WARN) | ui.A_BOLD
        self._safe_add(0, 1, "TAPBOARD 1189:8890", ui.A_BOLD)
        self._safe_add(0, 21, f"[{conn}/{exp} if]", conn_attr)

        if self.mode == "bind":
            mode_txt, mode_pair = " BIND ", self.C_BIND
        elif self.mode in ("edit", "edit_input"):
            mode_txt, mode_pair = " EDIT ", self.C_EDIT
        else:
            mode_txt, mode_pair = " LIVE ", self.C_OK
        self._safe_add(0, 31, mode_txt, ui.color_pair(mode_pair) | ui.A_BOLD)
        self._add_hit(0, 31, 0, 31 + len(mode_txt) - 1, "action", "toggle_edit")

        layer_txt = f"[L{self.active_layer + 1}/{len(self.config.layers)}]"
        self._safe_add(0, 39, layer_txt, ui.color_pair(self.C_FRAME) | ui.A_BOLD)
        self._add_hit(0, 39, 0, 39 + len(layer_txt) - 1, "action", "next_layer")

        orient_txt = self.config.orientation[:11]
        self._safe_add(0, 47, orient_txt, ui.color_pair(self.C_DIM) | ui.A_DIM)
        self._add_hit(0, 47, 0, 47 + len(orient_txt) - 1, "action", "cycle_orient")

        # Center board horizontally
        board_w = 59
        board_h = 13
        bx = max(1, (max_x - board_w) // 2)
        by = 2

        # Outer translucent acrylic chassis with 4 corner screws
        self._safe_add(by, bx, "╭○" + "─" * (board_w - 4) + "○╮", ui.color_pair(self.C_FRAME) | ui.A_DIM)
        for ry in range(by + 1, by + board_h - 1):
            self._safe_add(ry, bx, "│", ui.color_pair(self.C_FRAME) | ui.A_DIM)
            self._safe_add(ry, bx + board_w - 1, "│", ui.color_pair(self.C_FRAME) | ui.A_DIM)
        self._safe_add(by + board_h - 1, bx, "╰○" + "─" * (board_w - 4) + "○╯", ui.color_pair(self.C_FRAME) | ui.A_DIM)

        edit_slot = EDIT_ORDER[self.edit_index] if self.mode in ("edit", "edit_input") else None
        bind_slot = BIND_ORDER[self.bind_index] if self.mode == "bind" else None

        # 2x3 mechanical switches
        for slot, row, col, kind in KEY_LAYOUT:
            kx = bx + 3 + col * 13
            ky = by + 2 + row * 5
            active = self._is_active(slot, now)
            selected = edit_slot == slot
            target = bind_slot == slot

            if kind == "red":
                idle_pair, act_pair = self.C_RED_IDLE, self.C_RED_ACT
            else:
                idle_pair, act_pair = self.C_BROWN_IDLE, self.C_BROWN_ACT

            if active:
                border_attr = ui.color_pair(act_pair) | ui.A_BOLD
                fill_attr = ui.color_pair(act_pair) | ui.A_BOLD
            elif target:
                border_attr = ui.color_pair(self.C_BIND) | ui.A_BOLD
                fill_attr = ui.color_pair(self.C_BIND) | ui.A_BOLD
            elif selected:
                border_attr = ui.color_pair(self.C_EDIT) | ui.A_BOLD
                fill_attr = ui.color_pair(self.C_EDIT) | ui.A_BOLD
            else:
                border_attr = ui.color_pair(idle_pair)
                fill_attr = ui.color_pair(idle_pair) | ui.A_DIM

            label = self._slot_display_label(slot)
            stem = "█" if active else ("▸" if selected else "┼")

            self._safe_add(ky, kx, "┌─────────┐", border_attr)
            self._safe_add(ky + 1, kx, "│", border_attr)
            self._safe_add(ky + 1, kx + 1, f" {slot}    {stem} ", fill_attr)
            self._safe_add(ky + 1, kx + 10, "│", border_attr)
            self._safe_add(ky + 2, kx, "│", border_attr)
            self._safe_add(ky + 2, kx + 1, f"{label:^9}", fill_attr if not active else border_attr)
            self._safe_add(ky + 2, kx + 10, "│", border_attr)
            self._safe_add(ky + 3, kx, "└─────────┘", border_attr)
            self._add_hit(ky, kx, ky + 3, kx + 10, "slot", slot)

        # Rotary encoder knob (right side)
        nx = bx + 44
        ny = by + 3
        ccw_act = self._is_active("KNOB_CCW", now)
        cw_act = self._is_active("KNOB_CW", now)
        prs_act = self._is_active("KNOB_PRESS", now)

        if prs_act:
            knob_attr = ui.color_pair(self.C_KNOB_PRESS) | ui.A_BOLD
        elif cw_act:
            knob_attr = ui.color_pair(self.C_KNOB_CW) | ui.A_BOLD
        elif ccw_act:
            knob_attr = ui.color_pair(self.C_KNOB_CCW) | ui.A_BOLD
        elif bind_slot in ("KNOB_CCW", "KNOB_CW", "KNOB_PRESS"):
            knob_attr = ui.color_pair(self.C_BIND) | ui.A_BOLD
        elif edit_slot in ("KNOB_CCW", "KNOB_CW", "KNOB_PRESS"):
            knob_attr = ui.color_pair(self.C_EDIT) | ui.A_BOLD
        else:
            knob_attr = ui.color_pair(self.C_KNOB_IDLE)

        self._safe_add(ny, nx + 2, "╭─────╮", knob_attr)
        self._safe_add(ny + 1, nx + 1, "╱       ╲", knob_attr)
        self._safe_add(ny + 2, nx, "│    ●    │", knob_attr)
        self._safe_add(ny + 3, nx + 1, "╲       ╱", knob_attr)
        self._safe_add(ny + 4, nx + 2, "╰─────╯", knob_attr)
        self._add_hit(ny, nx, ny + 4, nx + 10, "knob", "KNOB_PRESS")

        dx, dy, glyph = KNOB_POINTERS[self.knob_angle]
        self._safe_add(ny + 2 + dy, nx + 5 + dx, glyph, knob_attr | ui.A_BOLD)

        def knob_sub_attr(slot: str, is_act: bool, act_pair: int) -> int:
            if is_act:
                return ui.color_pair(act_pair) | ui.A_BOLD
            if bind_slot == slot:
                return ui.color_pair(self.C_BIND) | ui.A_BOLD
            if edit_slot == slot:
                return ui.color_pair(self.C_EDIT) | ui.A_BOLD
            return ui.color_pair(self.C_DIM) | ui.A_DIM

        self._safe_add(ny + 6, nx + 1, " ↺ ", knob_sub_attr("KNOB_CCW", ccw_act, self.C_KNOB_CCW))
        self._add_hit(ny + 6, nx + 1, ny + 6, nx + 3, "slot", "KNOB_CCW")
        self._safe_add(ny + 6, nx + 4, " ◉ ", knob_sub_attr("KNOB_PRESS", prs_act, self.C_KNOB_PRESS))
        self._add_hit(ny + 6, nx + 4, ny + 6, nx + 6, "slot", "KNOB_PRESS")
        self._safe_add(ny + 6, nx + 7, " ↻ ", knob_sub_attr("KNOB_CW", cw_act, self.C_KNOB_CW))
        self._add_hit(ny + 6, nx + 7, ny + 6, nx + 9, "slot", "KNOB_CW")

        # Status / Prompt line
        sy = by + board_h
        if self.mode == "bind":
            slot = BIND_ORDER[self.bind_index]
            prompt = f" Press {SLOT_LABELS[slot]} ({self.bind_index + 1}/{len(BIND_ORDER)})  [s] skip  [Esc] cancel "
            self._safe_add(sy, bx, prompt, ui.color_pair(self.C_BIND) | ui.A_BOLD)
        elif self.mode == "edit_input":
            slot = EDIT_ORDER[self.edit_index]
            prompt = f" {slot} ({SLOT_LABELS[slot]}): {self.edit_buf}_ "
            self._safe_add(sy, bx, prompt, ui.color_pair(self.C_EDIT) | ui.A_BOLD)
        elif self.mode == "edit":
            slot = EDIT_ORDER[self.edit_index]
            cur_val = self.cur_layer.get(slot)
            if self.status_msg and now < self.status_until:
                pair = self.C_WARN if self.status_kind == "warn" else self.C_OK
                self._safe_add(sy, bx, self.status_msg, ui.color_pair(pair) | ui.A_BOLD)
            else:
                self._safe_add(sy, bx, f" {slot}: {cur_val}   (Enter=set, e.g. ctrl-c, f13, volumedown)", ui.color_pair(self.C_DIM))
        elif self.status_msg and now < self.status_until:
            pair = self.C_WARN if self.status_kind == "warn" else self.C_OK
            self._safe_add(sy, bx, self.status_msg, ui.color_pair(pair) | ui.A_BOLD)
        elif not self.keymap:
            self._safe_add(sy, bx, "No keymap loaded. [b] bind  [e] edit & flash.", ui.color_pair(self.C_DIM) | ui.A_DIM)
        else:
            self._safe_add(sy, bx, f"Last: {self.last_event_text}", ui.color_pair(self.C_DIM))

        # Event log or Knob Edit summary
        ly = sy + 2
        if self.mode in ("edit", "edit_input"):
            hdr = f"─ {self.config_path.name} (L{self.active_layer + 1}) "
            self._safe_add(ly - 1, bx, hdr + "─" * max(0, board_w - len(hdr)), ui.color_pair(self.C_FRAME) | ui.A_DIM)
            self._safe_add(ly, bx + 1, f"Row 1:  K1={self.cur_layer.k1:<11} K2={self.cur_layer.k2:<11} K3={self.cur_layer.k3}")
            self._safe_add(ly + 1, bx + 1, f"Row 2:  K4={self.cur_layer.k4:<11} K5={self.cur_layer.k5:<11} K6={self.cur_layer.k6}")
            self._safe_add(ly + 2, bx + 1, f"Knob :  ↺={self.cur_layer.knob_ccw:<12} ◉={self.cur_layer.knob_press:<12} ↻={self.cur_layer.knob_cw}")
            tool_status = "ready" if self.ch57x_tool else "missing (cargo install ch57x-keyboard-tool)"
            self._safe_add(ly + 4, bx + 1, f"Tool :  {tool_status}", ui.A_DIM)
        else:
            self._safe_add(ly - 1, bx, "─ Events " + "─" * (board_w - 9), ui.color_pair(self.C_FRAME) | ui.A_DIM)
            for i, line in enumerate(self.event_log):
                if ly + i >= max_y - 1:
                    break
                attr = ui.A_BOLD if i == 0 else ui.A_DIM
                self._safe_add(ly + i, bx + 1, line, attr)

        # Footer controls (clickable buttons)
        if self.mode == "edit_input":
            buttons = [("[Enter] save", "save_input"), ("[Esc] cancel", "escape")]
            sep = "   "
        elif self.mode == "edit":
            buttons = [
                ("Enter set", "enter_input"),
                ("o orient", "cycle_orient"),
                ("+ lyr", "add_layer"),
                ("- lyr", "del_layer"),
                ("v valid", "validate"),
                ("f flash", "flash"),
                ("Esc live", "escape"),
            ]
            sep = " | "
        elif self.mode == "bind":
            buttons = [("[s] skip", "skip"), ("[Esc] cancel", "escape")]
            sep = "   "
        else:
            buttons = [
                ("[e] edit", "toggle_edit"),
                ("[b] bind", "bind"),
                ("[v] valid", "validate"),
                ("[f] flash", "flash"),
                ("[c] clear", "clear"),
                ("[q] quit", "quit"),
            ]
            sep = "  "

        fx = 1
        fy = max_y - 1
        for i, (label, action) in enumerate(buttons):
            if i > 0:
                self._safe_add(fy, fx, sep, ui.A_REVERSE)
                fx += len(sep)
            self._safe_add(fy, fx, label, ui.A_REVERSE)
            self._add_hit(fy, fx, fy, fx + len(label) - 1, "action", action)
            fx += len(label)

        right_tag = f" {self.config_path.name} " if self.mode in ("edit", "edit_input") else f" {self.keymap_path.name} "
        if fx + len(right_tag) + 2 < max_x:
            self._safe_add(fy, max_x - len(right_tag) - 1, right_tag, ui.A_DIM)

        self.stdscr.refresh()

    def _run_action(self, action: str) -> bool:
        """Execute UI button action. Returns False to quit."""
        if action == "quit":
            return False
        if action == "toggle_edit":
            if self.mode == "live":
                self.mode = "edit"
                self.status_until = 0.0
            elif self.mode in ("edit", "edit_input"):
                self.mode = "live"
        elif action == "bind":
            self._start_bind()
        elif action == "validate":
            self._validate_config()
        elif action == "flash":
            self._flash_config()
        elif action == "clear":
            self._clear_keymap()
        elif action == "cycle_orient":
            self._cycle_orientation()
        elif action == "next_layer":
            self.active_layer = (self.active_layer + 1) % len(self.config.layers)
        elif action == "add_layer":
            self._add_layer()
        elif action == "del_layer":
            self._del_layer()
        elif action == "enter_input":
            if self.mode == "edit":
                slot = EDIT_ORDER[self.edit_index]
                self.edit_buf = self.cur_layer.get(slot)
                self.mode = "edit_input"
        elif action == "save_input":
            if self.mode == "edit_input":
                slot = EDIT_ORDER[self.edit_index]
                self.cur_layer.set(slot, self.edit_buf)
                save_config(self.config_path, self.config)
                self.mode = "edit"
                self._set_status(f"Set {slot} = {self.cur_layer.get(slot)} (press f to flash)", 3.0)
        elif action == "skip":
            if self.mode == "bind":
                self._skip_bind()
        elif action == "escape":
            if self.mode == "bind":
                self._cancel_bind()
            elif self.mode == "edit_input":
                self.mode = "edit"
            elif self.mode == "edit":
                self.mode = "live"
        return True

    def _handle_mouse(self) -> bool:
        try:
            _id, mx, my, _mz, bstate = ui.getmouse()
        except ui.error:
            return True

        hit = self._hit_test(my, mx)
        if not hit:
            return True
        kind, value = hit

        # Scroll wheel over knob rotates visually
        if kind in ("knob", "slot") and value.startswith("KNOB_"):
            if bstate & getattr(curses, "BUTTON4_PRESSED", 0):
                self.knob_angle = (self.knob_angle + 1) % len(KNOB_POINTERS)
                self.flash_until["KNOB_CW"] = time.monotonic() + 0.25
                return True
            if bstate & getattr(curses, "BUTTON5_PRESSED", 0):
                self.knob_angle = (self.knob_angle - 1) % len(KNOB_POINTERS)
                self.flash_until["KNOB_CCW"] = time.monotonic() + 0.25
                return True

        click_mask = ui.BUTTON1_PRESSED | ui.BUTTON1_CLICKED | ui.BUTTON1_DOUBLE_CLICKED
        if not (bstate & click_mask):
            return True

        if kind == "action":
            return self._run_action(value)

        if kind in ("slot", "knob"):
            slot = value
            if self.mode == "live":
                self.edit_index = EDIT_ORDER.index(slot)
                self.mode = "edit"
                self.status_until = 0.0
                self.flash_until[slot] = time.monotonic() + 0.18
            elif self.mode == "edit":
                if EDIT_ORDER[self.edit_index] == slot or (bstate & ui.BUTTON1_DOUBLE_CLICKED):
                    self.edit_index = EDIT_ORDER.index(slot)
                    self.edit_buf = self.cur_layer.get(slot)
                    self.mode = "edit_input"
                else:
                    self.edit_index = EDIT_ORDER.index(slot)
            elif self.mode == "edit_input":
                self.edit_index = EDIT_ORDER.index(slot)
                self.edit_buf = self.cur_layer.get(slot)
        return True

    def _handle_key(self, ch: int) -> bool:
        """Handle terminal key. Returns False to quit."""
        if ch == ui.KEY_MOUSE:
            return self._handle_mouse()

        if self.mode == "bind":
            if ch == 27:
                return self._run_action("escape")
            elif ch in (ord("s"), ord("S")):
                return self._run_action("skip")
            return True

        if self.mode == "edit_input":
            if ch == 27:  # Esc
                return self._run_action("escape")
            elif ch in (10, 13, ui.KEY_ENTER):
                return self._run_action("save_input")
            elif ch in (ui.KEY_BACKSPACE, 127, 8):
                self.edit_buf = self.edit_buf[:-1]
            elif 32 <= ch <= 126 and len(self.edit_buf) < 28:
                self.edit_buf += chr(ch)
            return True

        if self.mode == "edit":
            if ch in (27, ord("e"), ord("E")):
                return self._run_action("escape")
            elif ch in (ord("q"), ord("Q")):
                return False
            elif ch in (ui.KEY_LEFT, ord("h")):
                self._move_edit_cursor("left")
            elif ch in (ui.KEY_RIGHT, ord("l")):
                self._move_edit_cursor("right")
            elif ch in (ui.KEY_UP, ord("k")):
                self._move_edit_cursor("up")
            elif ch in (ui.KEY_DOWN, ord("j")):
                self._move_edit_cursor("down")
            elif ch == 9:  # Tab
                self._move_edit_cursor("next")
            elif ch == ui.KEY_BTAB:
                self._move_edit_cursor("prev")
            elif ch in (10, 13, ui.KEY_ENTER):
                return self._run_action("enter_input")
            elif ch in (ord("o"), ord("O")):
                return self._run_action("cycle_orient")
            elif ch == ord("["):
                self.active_layer = max(0, self.active_layer - 1)
            elif ch == ord("]"):
                self.active_layer = min(len(self.config.layers) - 1, self.active_layer + 1)
            elif ch in (ord("1"), ord("2"), ord("3")):
                idx = int(chr(ch)) - 1
                if idx < len(self.config.layers):
                    self.active_layer = idx
            elif ch == ord("+"):
                return self._run_action("add_layer")
            elif ch == ord("-"):
                return self._run_action("del_layer")
            elif ch in (ord("v"), ord("V")):
                return self._run_action("validate")
            elif ch in (ord("f"), ord("F")):
                return self._run_action("flash")
            return True

        # LIVE mode
        if ch in (ord("q"), ord("Q")):
            return False
        elif ch in (ord("e"), ord("E")):
            return self._run_action("toggle_edit")
        elif ch in (ord("b"), ord("B")):
            return self._run_action("bind")
        elif ch in (ord("v"), ord("V")):
            return self._run_action("validate")
        elif ch in (ord("f"), ord("F")):
            return self._run_action("flash")
        elif ch in (ord("c"), ord("C")):
            return self._run_action("clear")
        return True

    def run(self) -> None:
        ui.curs_set(0)
        self.stdscr.nodelay(True)
        self.stdscr.keypad(True)
        try:
            mask = ui.BUTTON1_PRESSED | ui.BUTTON4_PRESSED | ui.BUTTON5_PRESSED
            ui.mousemask(mask)
            ui.mouseinterval(0)
        except ui.error:
            pass

        while True:
            ch = self.stdscr.getch()
            if ch != -1:
                if not self._handle_key(ch):
                    break

            if self.mode == "bind" and self.pending_mod:
                tok, expire = self.pending_mod
                if time.monotonic() >= expire:
                    self._commit_bind(tok)

            for handle, ev_type, code, value in self.hub.poll(timeout=0.03):
                self.handle_input_event(handle, ev_type, code, value)

            self.render()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="tapboard — TUI visualizer & ch57x programmer for 1189:8890 macropad.")
    p.add_argument("--glob", dest="pattern", default=DEFAULT_GLOB, help="Input event device glob (Linux)")
    p.add_argument("--keymap", type=Path, default=KEYMAP_PATH, help="Path to keymap JSON")
    p.add_argument("--config", type=Path, default=CONFIG_PATH, help="Path to ch57x YAML config")
    p.add_argument("--ansi", action="store_true", help="Force zero-dependency ANSI VT100 renderer")
    p.add_argument("--list", action="store_true", help="List matching input devices and exit")
    return p.parse_args()


def main() -> int:
    global ui
    args = parse_args()
    if args.list:
        if IS_WINDOWS:
            hub = WinRawInputHub()
            try:
                found = hub.list_devices()
            finally:
                hub.close_all()
            if not found:
                print(f"No devices matched VID_{VID_HEX}&PID_{PID_HEX}", file=sys.stderr)
                return 1
            for tag, path in found:
                print(f"{tag}: {path}")
            return 0
        paths = sorted(glob.glob(args.pattern))
        if not paths:
            print(f"No devices matched: {args.pattern}", file=sys.stderr)
            return 1
        for path in paths:
            print(f"{iface_tag(path)}: {path} -> {os.path.realpath(path)}")
        return 0

    if args.ansi or _curses_mod is None:
        ui = _AnsiCurses()
    else:
        ui = _curses_mod

    hub = WinRawInputHub() if IS_WINDOWS else InputHub(args.pattern)
    try:
        ui.wrapper(lambda scr: MacropadTUI(scr, hub, args.keymap, args.config).run())
    except KeyboardInterrupt:
        pass
    finally:
        hub.close_all()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
