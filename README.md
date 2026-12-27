# tapboard

Zero-dependency Python `curses` TUI visualizer and `ch57x-keyboard-tool` programmer for the 6-key + rotary knob `1189:8890` macropad on Linux.

## Features
- Direct Linux `evdev` reader (`/dev/input/by-id/usb-1189_8890-*event*`) — isolates the macropad from laptop keyboard/mouse, works unfocused, hot-plug retry every 1.5s.
- 2D terminal board model matching the physical 2×3 switch layout (`K1`/`K4` red, `K2`/`K3`/`K5`/`K6` brown) + rotating 12-position knob dial (`↺ ◉ ↻`).
- Live press/hold + flash highlights and raw event log.
- Mouse clickable keys, knob dial (scroll wheel supported), header badges (`LIVE`/`EDIT`, layer, orientation), and footer buttons.
- Integrated `ch57x-keyboard-tool` editor, validator, and flasher (`macropad.yaml`), with automatic `keymap.json` sync and `mod+key` → `mod-key` normalization.
- Guided bind mode (`b`) for learning already-flashed boards.

## Requirements
- Linux with user in `input` group (for live reading `/dev/input/event*`).
- Python 3 (stdlib only).
- Optional for flashing: [`ch57x-keyboard-tool`](https://github.com/kriomant/ch57x-keyboard-tool) (`cargo install ch57x-keyboard-tool`).

### One-time udev rule (for flashing without `sudo`)
```bash
echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="1189", ATTR{idProduct}=="8890", MODE="0666"' | sudo tee /etc/udev/rules.d/99-ch57x-macropad.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```
Unplug and replug the macropad once.

## Run
```bash
python3 tapboard.py
```

Flags:
- `--list` — list matched input event nodes and exit
- `--glob <pattern>` — override device glob
- `--keymap <path>` — path to `keymap.json`
- `--config <path>` — path to `macropad.yaml`

## Controls
- **`LIVE`:** `e` edit | `b` bind | `v` validate | `f` flash | `c` clear `keymap.json` | `q` quit
- **`EDIT`:** arrows/`hjkl`/`Tab` move | `Enter` edit binding | `o` orientation | `[`/`]` or `1`–`3` switch layer | `+`/`-` add/remove layer | `v` validate | `f` flash | `Esc`/`e` live
- **`BIND`:** tap `K1`–`K6`, knob CCW, knob CW, knob press (`s` skip, `Esc` cancel)
- **Mouse:** click keys/knob/header badges/footer buttons; scroll wheel on knob rotates dial.
