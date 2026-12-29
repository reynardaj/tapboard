<a id="readme-top"></a>

<div align="center">

[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![License][license-shield]][license-url]

<br />
<a href="https://github.com/reynardaj/tapboard">
  <img src="assets/logo.png" alt="tapboard logo" width="112" height="112">
</a>

<h3 align="center">Tapboard</h3>

<p align="center">
  Zero-dependency terminal visualizer &amp; onboard flasher for the <code>1189:8890</code> 6-key + knob macropad.
  <br />
  <a href="#getting-started"><strong>Explore the docs »</strong></a>
  <br />
  <br />
  <a href="#about-the-project">Preview</a>
  &middot;
  <a href="https://github.com/reynardaj/tapboard/issues/new?labels=bug">Report Bug</a>
  &middot;
  <a href="https://github.com/reynardaj/tapboard/issues/new?labels=enhancement">Request Feature</a>
</p>

</div>

<details>
  <summary>Table of Contents</summary>
  <ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#built-with">Built With</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#windows-native-no-wsl">Windows (Native, No WSL)</a></li>
        <li><a href="#linux-native">Linux (Native)</a></li>
        <li><a href="#macos">macOS</a></li>
      </ul>
    </li>
    <li>
      <a href="#usage">Usage</a>
      <ul>
        <li><a href="#controls">Controls</a></li>
        <li><a href="#key-spec-cheat-sheet">Key Spec Cheat Sheet</a></li>
      </ul>
    </li>
    <li><a href="#roadmap">Roadmap</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>
</details>

---

## About The Project

```text
 TAPBOARD 1189:8890  [3/3 if]   LIVE   [L1/1]  normal

 ╭○───────────────────────────────────────────────────────○╮
 │  ┌─────────┐  ┌─────────┐  ┌─────────┐                  │
 │  │ K1    ┼ │  │ K2    ┼ │  │ K3    ┼ │      ╭─────╮     │
 │  │  LEFT   │  │   UP    │  │  C+UP   │     ╱   │   ╲    │
 │  └─────────┘  └─────────┘  └─────────┘    │    ●    │   │
 │                                            ╲       ╱    │
 │  ┌─────────┐  ┌─────────┐  ┌─────────┐      ╰─────╯     │
 │  │ K4    ┼ │  │ K5    ┼ │  │ K6    ┼ │                  │
 │  │  RIGHT  │  │  DOWN   │  │  RCTRL  │      ↺  ◉  ↻     │
 │  └─────────┘  └─────────┘  └─────────┘                  │
 ╰○───────────────────────────────────────────────────────○╯
```

`tapboard` gives your cheap CH57x (`1189:8890`) 6-key + rotary knob macropad a crisp terminal home:

* **Live 2D board view** — highlights holds, fast macro taps, and 12-position knob turns while ignoring your main keyboard.
* **Built-in flasher** — edit `K1`–`K6`, knob actions, layers, and orientation, validate, then flash straight to onboard memory via `ch57x-keyboard-tool`.
* **Auto-sync + mouse support** — click keys, knob, header badges, or footer buttons; `keymap.json` syncs automatically after flashing.
* **Zero Python dependencies** — pure stdlib (`curses`, `select`, `struct`, `json`).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Built With

[![Python][Python-badge]][Python-url]
[![Rust][Rust-badge]][Rust-url]
[![Linux][Linux-badge]][Linux-url]

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Getting Started

`tapboard` uses **Win32 Raw Input + ANSI VT100** natively on Windows, and **`evdev` + `curses`** natively on Linux — zero third-party Python packages on either OS.

### Windows (Native, No WSL)

1. **Ensure Python 3 is installed** (skip if already installed):
   ```powershell
   winget install Python.Python.3.12
   ```

2. **Install with one line** (downloads `tapboard.py` + prebuilt `ch57x-keyboard-tool.exe` into `%LOCALAPPDATA%\tapboard` and adds `tapboard` to your `PATH`):
   ```powershell
   irm https://raw.githubusercontent.com/reynardaj/tapboard/main/install.ps1 | iex
   ```

3. **Run in Windows Terminal or PowerShell:**
   ```powershell
   tapboard
   ```

> **Live visualizer works immediately** — no drivers, no admin, no WSL.
> **For flashing (`f`) only:** install [UsbDk](https://github.com/daynix/UsbDk/releases) once and replug the macropad.
>
> <details>
> <summary>Alternative: Windows via WSL2 + usbipd-win</summary>
>
> ```powershell
> # PowerShell (Admin)
> winget install --interactive --exact dorssel.usbipd-win
> usbipd list
> usbipd bind --busid <BUSID>
>
> # PowerShell (Normal)
> usbipd attach --wsl --busid <BUSID>
> ```
> Then run the Linux steps inside WSL2.
> </details>

---

### Linux (Native)

1. **Clone the repo:**
   ```bash
   git clone https://github.com/reynardaj/tapboard.git
   cd tapboard
   ```

2. **Ensure input access** (skip if already in `input` group):
   ```bash
   sudo usermod -aG input $USER   # log out/in after
   ```

3. **Optional — enable flashing without `sudo`:**
   ```bash
   cargo install ch57x-keyboard-tool
   echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="1189", ATTR{idProduct}=="8890", MODE="0666"' | sudo tee /etc/udev/rules.d/99-ch57x-macropad.rules
   sudo udevadm control --reload-rules && sudo udevadm trigger
   ```
   Unplug and replug the macropad once.

4. **Run:**
   ```bash
   python3 tapboard.py
   ```

---

### macOS

> The live `/dev/input` visualizer is **Linux-only** (no `evdev` on macOS). You can still **program the macropad natively** on macOS using the same YAML layout (`macropad.example.yaml`), or run `tapboard.py` inside a Linux VM with USB passthrough.

```bash
git clone https://github.com/reynardaj/tapboard.git
cd tapboard
cargo install ch57x-keyboard-tool
cp macropad.example.yaml macropad.yaml
ch57x-keyboard-tool validate macropad.yaml
ch57x-keyboard-tool upload macropad.yaml
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Usage

| OS | Live Visualizer | Flash Onboard Memory |
| :--- | :--- | :--- |
| **Windows** | `tapboard` (native Win32 Raw Input + ANSI VT100) | Press `f` in TUI (needs UsbDk once) |
| **Linux** | `python3 tapboard.py` | Press `f` in TUI (auto-syncs `keymap.json`) |
| **macOS** | Via Linux VM with USB passthrough | `ch57x-keyboard-tool upload macropad.yaml` |

**Useful flags:**
```bash
python3 tapboard.py --list                # list matched 1189:8890 input devices
python3 tapboard.py --ansi                # force zero-dependency ANSI VT100 renderer
python3 tapboard.py --keymap custom.json  # custom live keymap path
python3 tapboard.py --config custom.yaml  # custom ch57x YAML path
```

**First-time setup inside `tapboard`:**
1. Already flashed? Press **`b`** and tap `K1`→`K6`, knob CCW, knob CW, knob press to bind `keymap.json`.
2. Want to reprogram? Press **`e`** (or click any key), hit **`Enter`** to edit, **`v`** to validate, **`f`** to flash & auto-sync.
3. Keys mapped to the wrong physical corner? Press **`o`** (or click `orientation`) and re-flash (**`f`**).

### Controls

| Mode | Keys / Actions |
| :--- | :--- |
| **LIVE** | `e` edit &middot; `b` bind &middot; `v` validate &middot; `f` flash &middot; `c` clear map &middot; `q` quit |
| **EDIT** | `arrows`/`hjkl`/`Tab` move &middot; `Enter` set &middot; `o` orientation &middot; `[`/`]` or `1`–`3` layer &middot; `+`/`-` add/remove layer &middot; `v` valid &middot; `f` flash &middot; `Esc` live |
| **BIND** | Tap each control in order &middot; `s` skip &middot; `Esc` cancel |
| **Mouse** | Click keys, knob (`↺ ◉ ↻`), header badges, and footer buttons; scroll wheel over knob rotates dial |

### Key Spec Cheat Sheet

`tapboard` auto-converts `ctrl+c` → `ctrl-c` when saving (mouse specs stay intact).

* **Keys:** `a`–`z`, `0`–`9`, `f1`–`f24`, `left`, `right`, `up`, `down`, `minus`, `equal`, `enter`, `space`, `escape`
* **Chords:** `ctrl-c`, `ctrl-shift-p`, `alt-tab`, `win-e`, `rctrl`
* **Media:** `volumedown`, `volumeup`, `mute`, `play`, `next`, `prev`, `stop`
* **Mouse:** `click(left)`, `click(right)`, `wheel(-1)`, `wheel(1)`

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Roadmap

- [x] Live 2D terminal visualizer for `1189:8890`
- [x] Integrated `ch57x-keyboard-tool` editor, validator, and flasher
- [x] Clickable mouse UI + scroll wheel knob support
- [x] Native Windows backend (Win32 Raw Input + ANSI VT100 + `install.ps1` one-liner)
- [ ] Prebuilt single-file Windows `.exe` via GitHub Actions
- [ ] LED backlight mode selector (`ch57x-keyboard-tool led`)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## License

No license file yet — consider adding MIT or Unlicense before accepting outside contributions.

## Acknowledgments

* [Best-README-Template](https://github.com/othneildrew/Best-README-Template) by Othneil Drew
* [ch57x-keyboard-tool](https://github.com/kriomant/ch57x-keyboard-tool) for CH57x onboard flashing

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
[contributors-shield]: https://img.shields.io/github/contributors/reynardaj/tapboard.svg?style=for-the-badge
[contributors-url]: https://github.com/reynardaj/tapboard/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/reynardaj/tapboard.svg?style=for-the-badge
[forks-url]: https://github.com/reynardaj/tapboard/network/members
[stars-shield]: https://img.shields.io/github/stars/reynardaj/tapboard.svg?style=for-the-badge
[stars-url]: https://github.com/reynardaj/tapboard/stargazers
[issues-shield]: https://img.shields.io/github/issues/reynardaj/tapboard.svg?style=for-the-badge
[issues-url]: https://github.com/reynardaj/tapboard/issues
[license-shield]: https://img.shields.io/badge/license-none-lightgrey.svg?style=for-the-badge
[license-url]: https://github.com/reynardaj/tapboard
[Python-badge]: https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white
[Python-url]: https://www.python.org/
[Rust-badge]: https://img.shields.io/badge/ch57x--tool-000000?style=for-the-badge&logo=rust&logoColor=white
[Rust-url]: https://github.com/kriomant/ch57x-keyboard-tool
[Linux-badge]: https://img.shields.io/badge/evdev-FCC624?style=for-the-badge&logo=linux&logoColor=black
[Linux-url]: https://www.kernel.org/
